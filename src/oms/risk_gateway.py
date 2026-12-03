"""Synchronous, in-path pre-trade risk gateway (Rubric C4; SEC Rule 15c3-5 checklist).

Architecture rule: :meth:`RiskGateway.submit` is the ONLY code path that reaches a venue's
``submit_new_order``, :meth:`RiskGateway.cancel_all` the only one that reaches ``cancel_order`` (the
per-order :meth:`RiskGateway.cancel` narrows it to one id) and :meth:`RiskGateway.replace` the only one
that reaches ``replace_order``. The venue adapter is held in a name-mangled private attribute and
``tests/test_oms_safety_gateway.py`` proves (AST scan + runtime spy) that nothing else in ``src/``
calls them. A rejected order never leaves the process.

Per-order cancel / replace (INFRA-C-000005): a cancel only reduces risk, so it needs no limit check
(it is refused only for an order the gateway does not hold as open, or one whose cancel is already
pending). A replace is risk-checked as a NEW exposure at the new size / price (every check above,
same order) while the old order still counts as working: between the request and the venue's answer
the order's exposure is the larger of the old and the requested working quantity (no exposure leak);
the venue's ``Replaced`` ack, delivered through ``sync_open_order`` / ``resolve_pending``, then
re-prices it to the replaced order.

Checks, in order (every decision is audited with the value AND the limit used):

====================  =====================================================================
trading_enabled       trading was enabled with a ticket from :mod:`src.oms.deploy_gate`
kill_switch           the kill switch is not engaged (fails closed if its process is dead)
halt                  no critical alert halt is active (:mod:`src.oms.alerts`)
order_sanity          side, order type, positive whole-contract qty, positive finite limit
known_instrument      the instrument has a costs.yaml table AND a risk.yaml limit entry
restricted_list       instrument not restricted
reference_price       a reference price exists (fail closed without one)
max_order_qty         qty <= max_order_qty
max_notional          qty * price * multiplier <= max_order_notional_usd
price_collar          |limit - ref| <= price_collar_frac * ref
position_limit        |position + same-side open qty + qty| <= max_position
rate_limit            accepted orders in (now - window, now] + 1 <= max_orders
capital               gross |positions| + open orders + this order notional <= max_capital_usd
daily_loss            -daily_pnl <= daily_loss_limit_usd
====================  =====================================================================

Boundaries: every limit is inclusive (value == limit passes, limit + epsilon rejects).
"""

from __future__ import annotations

import hashlib
import math
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol, Sequence

import yaml

REPO = Path(__file__).resolve().parents[2]
DEFAULT_RISK_PATH = REPO / "configs" / "risk.yaml"
DEFAULT_COSTS_PATH = REPO / "configs" / "costs.yaml"

SIDES = ("BUY", "SELL")
ORD_TYPES = ("LIMIT", "MARKET")

# Principals that are machines, not people. Re-arming the kill switch, clearing a halt and signing off
# reconciliation all refuse these names: an automatic recovery is never allowed.
AUTOMATED_PRINCIPALS = frozenset(
    {"", "system", "auto", "automatic", "oms", "gateway", "alerts", "kill_switch", "scheduler", "cron", "bot", "strategy"}
)

AuditAppend = Callable[[str, dict], None]


def is_human_principal(name: Any) -> bool:
    return isinstance(name, str) and name.strip().lower() not in AUTOMATED_PRINCIPALS


class InMemoryAudit:
    """Default audit sink: an append-only in-memory list of ``(kind, payload)``."""

    def __init__(self) -> None:
        self.records: list[tuple[str, dict]] = []

    def __call__(self, kind: str, payload: dict) -> None:
        self.records.append((kind, dict(payload)))

    def kinds(self) -> list[str]:
        return [k for k, _ in self.records]


# --------------------------------------------------------------------------------------------- types
@dataclass(frozen=True)
class OrderIntent:
    """A new-order request from a strategy or an exec algo (wired to the core OMS types later)."""

    client_order_id: str
    instrument: str
    side: str  # "BUY" | "SELL"
    qty: float  # whole contracts, > 0
    ord_type: str = "LIMIT"  # "LIMIT" | "MARKET"
    limit_price: float | None = None
    ts: float = 0.0  # caller's event time (UTC epoch seconds); audit only, the gateway uses its own clock


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    value: Any = None
    limit: Any = None
    detail: str = ""


@dataclass(frozen=True)
class RiskDecision:
    client_order_id: str
    accepted: bool
    checks: tuple[CheckResult, ...]

    @property
    def failed(self) -> tuple[str, ...]:
        return tuple(c.name for c in self.checks if not c.passed)

    def check(self, name: str) -> CheckResult:
        for c in self.checks:
            if c.name == name:
                return c
        raise KeyError(name)


class VenueAdapter(Protocol):
    """Downstream order path (FIX session / simulator). Only the gateway may hold one."""

    def submit_new_order(self, order: OrderIntent) -> None: ...

    def cancel_order(self, client_order_id: str) -> None: ...

    def replace_order(self, client_order_id: str, new_client_order_id: str, qty: float, limit_price: float | None) -> None: ...


class SimVenue:
    """Simulated venue: records what reached it."""

    def __init__(self) -> None:
        self.sent: list[OrderIntent] = []
        self.cancelled: list[str] = []
        self.replaced: list[tuple[str, str, float, float | None]] = []

    def submit_new_order(self, order: OrderIntent) -> None:
        self.sent.append(order)

    def cancel_order(self, client_order_id: str) -> None:
        self.cancelled.append(client_order_id)

    def replace_order(self, client_order_id: str, new_client_order_id: str, qty: float, limit_price: float | None) -> None:
        self.replaced.append((client_order_id, new_client_order_id, qty, limit_price))


class KillSwitchView(Protocol):
    def is_engaged(self) -> bool: ...


# --------------------------------------------------------------------------------------------- limits
@dataclass(frozen=True)
class InstrumentLimits:
    max_order_qty: float
    max_position: float
    multiplier: float


@dataclass(frozen=True)
class RiskLimits:
    version: str
    instruments: Mapping[str, InstrumentLimits]
    max_order_notional: float
    price_collar_frac: float
    rate_max_orders: int
    rate_window_s: float
    restricted: frozenset[str]
    max_capital: float
    daily_loss_limit: float
    config_hash: str = ""
    raw: Mapping[str, Any] = field(default_factory=dict, compare=False, repr=False)

    @classmethod
    def from_yaml(cls, path: str | Path = DEFAULT_RISK_PATH, costs_path: str | Path = DEFAULT_COSTS_PATH) -> "RiskLimits":
        p = Path(path)
        cfg = yaml.safe_load(p.read_text())
        return cls.from_dict(cfg, costs_path=costs_path, config_hash=hashlib.sha256(p.read_bytes()).hexdigest())

    @classmethod
    def from_dict(cls, cfg: Mapping[str, Any], *, costs_path: str | Path = DEFAULT_COSTS_PATH, config_hash: str = "") -> "RiskLimits":
        costs = yaml.safe_load(Path(costs_path).read_text())
        inst: dict[str, InstrumentLimits] = {}
        for key, lim in cfg["instruments"].items():
            mult = float(costs["instruments"][key]["multiplier"])  # single source: costs.yaml
            inst[key] = InstrumentLimits(float(lim["max_order_qty"]), float(lim["max_position"]), mult)
        rl = cfg["rate_limit"]
        return cls(
            version=str(cfg["version"]),
            instruments=inst,
            max_order_notional=float(cfg["max_order_notional_usd"]),
            price_collar_frac=float(cfg["price_collar_frac"]),
            rate_max_orders=int(rl["max_orders"]),
            rate_window_s=float(rl["window_seconds"]),
            restricted=frozenset(str(x) for x in (cfg.get("restricted") or ())),
            max_capital=float(cfg["max_capital_usd"]),
            daily_loss_limit=float(cfg["daily_loss_limit_usd"]),
            config_hash=config_hash,
            raw=dict(cfg),
        )


def resolve_instrument_key(instrument: str, costs_cfg: Mapping[str, Any]) -> str | None:
    """costs.yaml key for an instrument string, using the same match rules as ``CostModel.instrument_cfg``."""
    for name, c in costs_cfg["instruments"].items():
        for m in c["match"]:
            if instrument == m or (m.endswith(".") and instrument.startswith(m)):
                return str(name)
    return None


def _finite_pos(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0


def _json_safe(x: Any) -> Any:
    """Non-finite floats become strings so the core audit log (canonical JSON, allow_nan=False) accepts the record."""
    if isinstance(x, float) and not math.isfinite(x):
        return repr(x)
    if isinstance(x, dict):
        return {k: _json_safe(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_json_safe(v) for v in x]
    return x


def risk_decision_payload(intent: OrderIntent, dec: RiskDecision, *, limits_version: str, limits_hash: str, gateway_clock: float,
                          action: str = "new", cl_ord_id: str | None = None, extra: Mapping[str, Any] | None = None) -> dict:
    """THE audit schema of a risk decision (INFRA-C-000003), shared by this gateway, the core audit log
    (``audit.REQUIRED["risk_decision"]`` = cl_ord_id, check, limit_value, observed, decision) and the wiring.

    One record per decision. ``checks`` keeps every check's ``value`` AND ``limit``. The binding check is
    the first failed one: ``check`` is its name, ``limit_value`` its limit and ``observed`` its value.
    An accepted decision has ``check = "all"`` with ``limit_value`` / ``observed`` as ``{name: limit}`` /
    ``{name: value}`` over every check. ``decision`` is ``accept`` | ``reject``.

    ``action`` is ``new`` | ``cancel`` | ``replace`` (INFRA-C-000005). For a replace, ``intent`` is the
    replacement (new ClOrdID, new size / price) and ``cl_ord_id`` the chain's root id, so the record is
    found by ``AuditLog.reconstruct(root)``; ``extra`` adds request details (``new_cl_ord_id``, ...)."""
    checks = [asdict(c) for c in dec.checks]
    failed = [c for c in checks if not c["passed"]]
    if failed:
        check, limit_value, observed = failed[0]["name"], failed[0]["limit"], failed[0]["value"]
    else:
        check = "all"
        limit_value = {c["name"]: c["limit"] for c in checks}
        observed = {c["name"]: c["value"] for c in checks}
    return _json_safe(
        {
            "client_order_id": intent.client_order_id,
            "cl_ord_id": intent.client_order_id if cl_ord_id is None else cl_ord_id,
            "action": action,
            "intent": asdict(intent),
            "accepted": dec.accepted,
            "decision": "accept" if dec.accepted else "reject",
            "failed": list(dec.failed),
            "check": check,
            "limit_value": limit_value,
            "observed": observed,
            "checks": checks,
            "limits_version": limits_version,
            "limits_hash": limits_hash,
            "gateway_clock": gateway_clock,
            **dict(extra or {}),
        }
    )


@dataclass
class _Open:
    intent: OrderIntent
    leaves: float
    price: float  # price used for exposure (limit or reference at entry)
    key: str
    pending_cancel: bool = False
    pending_replace: tuple[str, float, float] | None = None  # (new client_order_id, requested qty, exposure price)

    def working(self) -> tuple[float, float]:
        """(working qty, working notional per unit multiplier) the gateway counts for this order: the larger of
        the current leaves and the leaves a pending replace would create (fail closed until the venue answers)."""
        qty, notional = self.leaves, self.leaves * self.price
        if self.pending_replace is not None:
            _, new_qty, new_px = self.pending_replace
            filled = max(0.0, float(self.intent.qty) - self.leaves)
            new_leaves = max(0.0, new_qty - filled)
            qty, notional = max(qty, new_leaves), max(notional, new_leaves * new_px)
        return qty, notional


def _placeholder_intent(client_order_id: str) -> OrderIntent:
    """Intent recorded for a cancel / replace decision on an order the gateway does not hold."""
    return OrderIntent(client_order_id, "", "", 0.0, "LIMIT", None)


# --------------------------------------------------------------------------------------------- gateway
class RiskGateway:
    """In-path pre-trade gateway. Starts with trading DISABLED until a deploy-gate ticket arrives."""

    def __init__(
        self,
        limits: RiskLimits,
        venue: VenueAdapter,
        *,
        kill_switch: KillSwitchView | None = None,
        audit_append: AuditAppend | None = None,
        clock: Callable[[], float] = time.monotonic,
        costs_path: str | Path = DEFAULT_COSTS_PATH,
    ) -> None:
        self.limits = limits
        self.__venue = venue  # private: the only send path is submit()
        self.kill_switch = kill_switch
        self.audit_append: AuditAppend = audit_append if audit_append is not None else InMemoryAudit()
        self.clock = clock
        self._costs_cfg = yaml.safe_load(Path(costs_path).read_text())
        self._enabled = False
        self._enabled_build: str | None = None
        self._halts: dict[str, str] = {}  # reason -> source
        self._accepted_ts: deque[float] = deque()
        self.positions: dict[str, float] = {}
        self.ref_prices: dict[str, float] = {}
        self.ref_price_ts: dict[str, float] = {}
        self.daily_pnl: float = 0.0
        self._open: dict[str, _Open] = {}
        self._replace_seq = 0
        # submit/cancel_all are serialised: the kill-switch listener thread cancels under the same lock,
        # so an order that passed its checks before the flag was set is always in the cancel snapshot.
        self._lock = threading.RLock()

    # ---- state feeds -------------------------------------------------------------------------
    def set_reference_price(self, instrument: str, price: float, ts: float | None = None) -> None:
        self.ref_prices[instrument] = float(price)
        self.ref_price_ts[instrument] = self.clock() if ts is None else float(ts)

    def set_daily_pnl(self, pnl: float) -> None:
        self.daily_pnl = float(pnl)

    def set_position(self, instrument: str, qty: float) -> None:
        """Seed a position (from the position keeper at start of day)."""
        self.positions[instrument] = float(qty)
        self.audit_append("position_seeded", {"instrument": instrument, "qty": float(qty)})

    @property
    def open_orders(self) -> dict[str, float]:
        return {k: o.leaves for k, o in self._open.items()}

    @property
    def pending_requests(self) -> dict[str, str]:
        """Open orders with a cancel / replace request the venue has not answered: ``{id: "cancel" | "replace"}``."""
        return {k: ("cancel" if o.pending_cancel else "replace") for k, o in self._open.items()
                if o.pending_cancel or o.pending_replace is not None}

    def exposure(self, instrument: str, side: str) -> float:
        """Working quantity the gateway counts for ``instrument`` / ``side`` (pending replaces included)."""
        return sum(o.working()[0] for o in self._open.values()
                   if o.intent.instrument == instrument and o.intent.side == side)

    # ---- enable / halt -----------------------------------------------------------------------
    @property
    def trading_enabled(self) -> bool:
        return self._enabled

    def enable_trading(self, ticket: Any) -> None:
        from src.oms.deploy_gate import verify_ticket  # local import: deploy_gate never imports us

        ok, why = verify_ticket(ticket)
        self.audit_append("trading_enable_attempt", {"ok": ok, "detail": why, "build_id": getattr(ticket, "build_id", None)})
        if not ok:
            raise PermissionError(f"trading enable refused: {why}")
        self._enabled = True
        self._enabled_build = ticket.build_id

    def disable_trading(self, reason: str) -> None:
        self._enabled = False
        self.audit_append("trading_disabled", {"reason": reason})

    @property
    def halts(self) -> dict[str, str]:
        return dict(self._halts)

    def halt(self, reason: str, source: str) -> None:
        self._halts[reason] = source
        self.audit_append("halt", {"reason": reason, "source": source})

    def clear_halt(self, reason: str, operator: str) -> None:
        if not is_human_principal(operator):
            self.audit_append("halt_clear_refused", {"reason": reason, "operator": operator})
            raise PermissionError(f"halt {reason!r} can only be cleared by a named human, not {operator!r}")
        self._halts.pop(reason, None)
        self.audit_append("halt_cleared", {"reason": reason, "operator": operator})

    # ---- the checks --------------------------------------------------------------------------
    def _kill_engaged(self) -> bool:
        if self.kill_switch is None:
            return False
        try:
            return bool(self.kill_switch.is_engaged())
        except Exception:  # an unreadable kill switch is an engaged kill switch
            return True

    def _evaluate(self, o: OrderIntent, now: float) -> tuple[list[CheckResult], str | None, float]:
        L = self.limits
        out: list[CheckResult] = [
            CheckResult("trading_enabled", self._enabled, self._enabled, True, self._enabled_build or "no deploy ticket"),
            CheckResult("kill_switch", not self._kill_engaged(), self._kill_engaged(), False),
            CheckResult("halt", not self._halts, sorted(self._halts), [], ";".join(sorted(self._halts))),
        ]
        problems = []
        if o.side not in SIDES:
            problems.append(f"side {o.side!r}")
        if o.ord_type not in ORD_TYPES:
            problems.append(f"ord_type {o.ord_type!r}")
        if not (_finite_pos(o.qty) and float(o.qty).is_integer()):
            problems.append(f"qty {o.qty!r} is not a positive whole number of contracts")
        if o.ord_type == "LIMIT" and not _finite_pos(o.limit_price):
            problems.append(f"limit_price {o.limit_price!r}")
        if o.ord_type == "MARKET" and o.limit_price is not None:
            problems.append("market order carries a limit price")
        out.append(CheckResult("order_sanity", not problems, "; ".join(problems) or "ok", "well-formed"))
        if problems:
            return out, None, 0.0

        key = resolve_instrument_key(o.instrument, self._costs_cfg)
        lim = L.instruments.get(key) if key is not None else None
        out.append(CheckResult("known_instrument", lim is not None, key, sorted(L.instruments)))
        if lim is None or key is None:
            return out, None, 0.0

        restricted = o.instrument in L.restricted or key in L.restricted
        out.append(CheckResult("restricted_list", not restricted, o.instrument, sorted(L.restricted)))

        ref = self.ref_prices.get(o.instrument)
        out.append(CheckResult("reference_price", ref is not None, ref, "present"))
        if ref is None:
            return out, key, 0.0

        qty = float(o.qty)
        px = float(o.limit_price) if o.ord_type == "LIMIT" else ref
        out.append(CheckResult("max_order_qty", qty <= lim.max_order_qty, qty, lim.max_order_qty))

        notional = qty * px * lim.multiplier
        out.append(CheckResult("max_notional", notional <= L.max_order_notional, notional, L.max_order_notional))

        dev = abs(px - ref)
        band = L.price_collar_frac * ref
        out.append(CheckResult("price_collar", dev <= band, dev, band, f"ref={ref} frac={L.price_collar_frac}"))

        sgn = 1.0 if o.side == "BUY" else -1.0
        same_side = self.exposure(o.instrument, o.side)
        projected = self.positions.get(o.instrument, 0.0) + sgn * (same_side + qty)
        out.append(CheckResult("position_limit", abs(projected) <= lim.max_position, abs(projected), lim.max_position))

        while self._accepted_ts and self._accepted_ts[0] <= now - L.rate_window_s:
            self._accepted_ts.popleft()
        n = len(self._accepted_ts) + 1
        out.append(CheckResult("rate_limit", n <= L.rate_max_orders, n, L.rate_max_orders, f"window={L.rate_window_s}s"))

        cap_used, missing = self._capital_in_use()
        capital = cap_used + notional
        out.append(
            CheckResult(
                "capital",
                not missing and capital <= L.max_capital,
                capital,
                L.max_capital,
                f"no reference price for held {sorted(missing)}" if missing else "",
            )
        )

        loss = -self.daily_pnl
        out.append(CheckResult("daily_loss", loss <= L.daily_loss_limit, loss, L.daily_loss_limit))
        return out, key, px

    def _capital_in_use(self) -> tuple[float, set[str]]:
        total, missing = 0.0, set()
        for inst, pos in self.positions.items():
            if pos == 0:
                continue
            key = resolve_instrument_key(inst, self._costs_cfg)
            ref = self.ref_prices.get(inst)
            if ref is None or key is None or key not in self.limits.instruments:
                missing.add(inst)
                continue
            total += abs(pos) * ref * self.limits.instruments[key].multiplier
        for x in self._open.values():
            total += x.working()[1] * self.limits.instruments[x.key].multiplier
        return total, missing

    def _decide(self, intent: OrderIntent, *, dry_run: bool) -> tuple[RiskDecision, str | None, float]:
        now = self.clock()
        checks, key, px = self._evaluate(intent, now)
        dec = RiskDecision(intent.client_order_id, all(c.passed for c in checks), tuple(checks))
        if intent.client_order_id in self._open and dec.accepted:
            dup = CheckResult("duplicate_client_order_id", False, intent.client_order_id, "unique")
            dec = RiskDecision(intent.client_order_id, False, dec.checks + (dup,))
        self.audit_append(
            "risk_check" if dry_run else "risk_decision",
            risk_decision_payload(intent, dec, limits_version=self.limits.version, limits_hash=self.limits.config_hash, gateway_clock=now),
        )
        return dec, key, px

    def check(self, intent: OrderIntent) -> RiskDecision:
        """Dry run: evaluate and audit, never route."""
        with self._lock:
            return self._decide(intent, dry_run=True)[0]

    def submit(self, intent: OrderIntent) -> RiskDecision:
        """The single send path. Rejected orders never reach the venue."""
        with self._lock:
            dec, key, px = self._decide(intent, dry_run=False)
            if not dec.accepted:
                return dec
            assert key is not None
            self._accepted_ts.append(self.clock())
            self._open[intent.client_order_id] = _Open(intent, float(intent.qty), px, key)
            self.__venue.submit_new_order(intent)
            self.audit_append("order_routed", {"client_order_id": intent.client_order_id})
            return dec

    # ---- lifecycle feeds ---------------------------------------------------------------------
    def on_fill(self, client_order_id: str, qty: float, price: float) -> None:
        with self._lock:
            o = self._open.get(client_order_id)
            if o is None:
                self.audit_append("fill_unknown_order", {"client_order_id": client_order_id, "qty": qty, "price": price})
                return
            q = min(float(qty), o.leaves)
            sgn = 1.0 if o.intent.side == "BUY" else -1.0
            self.positions[o.intent.instrument] = self.positions.get(o.intent.instrument, 0.0) + sgn * q
            o.leaves -= q
            if o.leaves <= 0:
                del self._open[client_order_id]
            self.audit_append("fill", {"client_order_id": client_order_id, "qty": q, "price": float(price)})

    def on_order_done(self, client_order_id: str, why: str = "cancelled") -> None:
        with self._lock:
            if self._open.pop(client_order_id, None) is not None:
                self.audit_append("order_done", {"client_order_id": client_order_id, "why": why})

    def sync_open_order(self, intent: OrderIntent, leaves: float, price: float | None = None) -> bool:
        """Wiring feed (OMS book -> the gateway's view of working orders; added by INFRA-C-000003).

        Sets ``leaves`` for a known order (a bust, correction, replace or restate can RAISE it, which
        ``on_fill`` cannot express), registers an unknown one (restart rebuild from the audit log; it
        needs a limit price, an explicit ``price`` or a reference price), and forgets it at
        ``leaves <= 0``. Never touches positions and never routes anything. False = an unknown order
        could not be priced (the caller must fail closed).

        For a known order the stored intent follows ``intent`` (a replaced / restated order carries its
        new OrderQty) and the exposure price follows ``price`` or, for a limit order, the intent's limit
        price (INFRA-C-000005: the exposure is re-priced after an accepted replace). A market order keeps
        its entry price unless ``price`` is given."""
        with self._lock:
            cid = intent.client_order_id
            o = self._open.get(cid)
            if leaves <= 0:
                self.on_order_done(cid, "synced_leaves_0")
                return True
            if o is not None:
                new_px = o.price
                if price is not None:
                    new_px = float(price)
                elif intent.ord_type == "LIMIT" and _finite_pos(intent.limit_price):
                    new_px = float(intent.limit_price)  # type: ignore[arg-type]
                if (new_px, float(intent.qty)) != (o.price, float(o.intent.qty)):
                    self.audit_append("open_order_updated", {"client_order_id": cid, "leaves": float(leaves),
                                                             "qty": float(intent.qty), "price": new_px,
                                                             "prev_qty": float(o.intent.qty), "prev_price": o.price})
                o.intent, o.leaves, o.price = intent, float(leaves), new_px
                return True
            key = resolve_instrument_key(intent.instrument, self._costs_cfg)
            px = price
            if px is None:
                px = intent.limit_price if intent.ord_type == "LIMIT" else self.ref_prices.get(intent.instrument)
            if key is None or key not in self.limits.instruments or not _finite_pos(px):
                self.audit_append("open_order_sync_refused", {"client_order_id": cid, "instrument": intent.instrument, "price": px})
                return False
            self._open[cid] = _Open(intent, float(leaves), float(px), key)
            self.audit_append("open_order_synced", {"client_order_id": cid, "leaves": float(leaves), "price": float(px)})
            return True

    # ---- pending-request journal (INFRA-C-000006) ----------------------------------------------
    def _journal_pending(self, client_order_id: str, o: _Open, cause: str) -> None:
        """Write the order's full pending state to the audit chain. Called on EVERY change of
        ``pending_cancel`` / ``pending_replace`` (set, rollback, resolve, restore), so the last
        ``pending_state`` record of an order is its pending state; see :func:`pending_from_records`."""
        self.audit_append("pending_state", {"client_order_id": client_order_id, "pending_cancel": o.pending_cancel,
                                            "pending_replace": None if o.pending_replace is None else list(o.pending_replace),
                                            "cause": cause})

    def restore_pending(self, client_order_id: str, pending_cancel: bool,
                        pending_replace: tuple[str, float, float] | None) -> bool:
        """Restart feed: put back a pending cancel / replace flag read from the journal (after the open orders
        were re-synced). Idempotent: restoring the state an order already has writes nothing and returns
        False. An order the gateway does not hold as open is skipped (``pending_restore_skipped``)."""
        with self._lock:
            o = self._open.get(client_order_id)
            if o is None:
                self.audit_append("pending_restore_skipped", {"client_order_id": client_order_id,
                                                              "why": "not an open order"})
                return False
            if (o.pending_cancel, o.pending_replace) == (pending_cancel, pending_replace):
                return False
            o.pending_cancel, o.pending_replace = pending_cancel, pending_replace
            self._journal_pending(client_order_id, o, "restored")
            return True

    def resolve_pending(self, client_order_id: str, outcome: str) -> bool:
        """Wiring feed: the venue answered the order's cancel / replace request (``Canceled``, ``Replaced``,
        a 35=9, or the order ended). Clears the pending flag so the exposure follows the synced leaves
        again and a new request may be made. Returns whether a request was pending."""
        with self._lock:
            o = self._open.get(client_order_id)
            if o is None or not (o.pending_cancel or o.pending_replace is not None):
                return False
            kind = "cancel" if o.pending_cancel else "replace"
            o.pending_cancel, o.pending_replace = False, None
            self._journal_pending(client_order_id, o, f"resolved:{outcome}")
            self.audit_append("pending_resolved", {"client_order_id": client_order_id, "request": kind, "outcome": outcome})
            return True

    def cancel_all(self, reason: str, *, only: Sequence[str] | None = None) -> list[str]:
        """Send a cancel for every open order (always allowed: cancels only reduce risk). ``only`` narrows
        it to those ids (the per-order :meth:`cancel` path); this is the ONE place that reaches the
        venue's ``cancel_order`` (AST rule), with or without ``only``."""
        with self._lock:
            ids = list(self._open) if only is None else [c for c in only if c in self._open]
            for cid in ids:
                o = self._open[cid]
                if not o.pending_cancel:
                    o.pending_cancel = True
                    self._journal_pending(cid, o, "cancel_requested")  # journaled before the request leaves
                self.__venue.cancel_order(cid)
            self.audit_append("cancel_all" if only is None else "cancel_sent",
                              {"reason": reason, "client_order_ids": ids, "n": len(ids)})
            return ids

    # ---- per-order cancel / replace (INFRA-C-000005) -----------------------------------------
    def cancel(self, client_order_id: str, reason: str = "strategy") -> RiskDecision:
        """Cancel ONE open order. No limit check (a cancel only reduces risk; it works with the kill switch
        engaged or trading disabled), but the order must be one the gateway holds as open and must not
        already have a cancel pending. Audited as a ``risk_decision`` with ``action = cancel``; the venue
        call goes through :meth:`cancel_all`."""
        with self._lock:
            now = self.clock()
            o = self._open.get(client_order_id)
            checks = (
                CheckResult("open_order", o is not None, client_order_id, "open", "" if o else "not an open order"),
                CheckResult("no_cancel_pending", o is None or not o.pending_cancel, client_order_id, "none pending"),
            )
            dec = RiskDecision(client_order_id, all(c.passed for c in checks), checks)
            self.audit_append("risk_decision", risk_decision_payload(
                o.intent if o is not None else _placeholder_intent(client_order_id), dec, limits_version=self.limits.version,
                limits_hash=self.limits.config_hash, gateway_clock=now, action="cancel", extra={"reason": reason}))
            if not dec.accepted:
                return dec
            assert o is not None
            try:
                self.cancel_all(reason, only=(client_order_id,))
            except Exception as e:
                o.pending_cancel = False
                self._journal_pending(client_order_id, o, "cancel_not_sent")
                self.audit_append("cancel_not_sent", {"client_order_id": client_order_id, "error": f"{type(e).__name__}: {e}"})
                raise
            return dec

    def replace(self, client_order_id: str, *, new_qty: float | None = None, new_limit: float | None = None,
                new_client_order_id: str | None = None, reason: str = "strategy") -> RiskDecision:
        """Replace ONE open order's size and / or limit price. Risk-checked as a NEW order of the new size /
        price (every check of :meth:`submit`, in the same order, plus ``replace_qty``: the new OrderQty must
        cover what is already filled) while the old order still counts as working. Accepted: the order is
        marked pending-replace (its exposure becomes the larger of old and new until the venue answers)
        and the request goes to the venue's ``replace_order`` (the only call site). Refused if the gateway
        does not hold the order as open or a cancel / replace is already pending."""
        with self._lock:
            now = self.clock()
            o = self._open.get(client_order_id)
            pre = [
                CheckResult("open_order", o is not None, client_order_id, "open", "" if o else "not an open order"),
                CheckResult("no_request_pending", o is None or not (o.pending_cancel or o.pending_replace is not None),
                            client_order_id, "none pending"),
            ]
            if o is None or not all(c.passed for c in pre):
                dec = RiskDecision(client_order_id, False, tuple(pre))
                self.audit_append("risk_decision", risk_decision_payload(
                    o.intent if o is not None else _placeholder_intent(client_order_id), dec, limits_version=self.limits.version,
                    limits_hash=self.limits.config_hash, gateway_clock=now, action="replace",
                    extra={"reason": reason, "new_qty": new_qty, "new_limit": new_limit}))
                return dec
            base = o.intent
            self._replace_seq += 1
            new_cid = new_client_order_id or f"{client_order_id}.r{self._replace_seq}"
            qty = base.qty if new_qty is None else new_qty
            px = base.limit_price if new_limit is None else new_limit
            intent = OrderIntent(new_cid, base.instrument, base.side, qty, base.ord_type, px, base.ts)
            checks, key, px_used = self._evaluate(intent, now)
            filled = max(0.0, float(base.qty) - o.leaves)
            qty_ok = isinstance(qty, (int, float)) and not isinstance(qty, bool) and math.isfinite(qty) and qty >= filled
            checks.append(CheckResult("replace_qty", qty_ok, qty, filled, "new OrderQty must cover the filled quantity"))
            if new_cid in self._open or new_cid == client_order_id:
                checks.append(CheckResult("duplicate_client_order_id", False, new_cid, "unique"))
            dec = RiskDecision(client_order_id, all(c.passed for c in pre + checks), tuple(pre + checks))
            self.audit_append("risk_decision", risk_decision_payload(
                intent, dec, limits_version=self.limits.version, limits_hash=self.limits.config_hash, gateway_clock=now,
                action="replace", cl_ord_id=client_order_id,
                extra={"reason": reason, "new_cl_ord_id": new_cid, "new_qty": new_qty, "new_limit": new_limit}))
            if not dec.accepted:
                return dec
            assert key is not None
            self._accepted_ts.append(self.clock())
            o.pending_replace = (new_cid, float(qty), px_used)
            self._journal_pending(client_order_id, o, "replace_requested")  # journaled before the request leaves
            wire_px = None if intent.ord_type == "MARKET" else float(px)  # type: ignore[arg-type]
            try:
                self.__venue.replace_order(client_order_id, new_cid, float(qty), wire_px)
            except Exception as e:
                o.pending_replace = None
                self._journal_pending(client_order_id, o, "replace_not_sent")
                self.audit_append("replace_not_sent", {"client_order_id": client_order_id, "new_client_order_id": new_cid,
                                                       "error": f"{type(e).__name__}: {e}"})
                raise
            self.audit_append("order_replace_routed", {"client_order_id": client_order_id, "new_client_order_id": new_cid,
                                                       "qty": float(qty), "price": wire_px})
            return dec
