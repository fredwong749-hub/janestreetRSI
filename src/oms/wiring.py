"""Wiring of the two OMS halves into ONE object graph (INFRA-C-000003; Rubric C end to end).

Core (INFRA-C-000001): ``types``, ``state_machine``, ``position_keeper``, ``audit``, ``replay``,
``recovery``. Safety (INFRA-C-000002): ``risk_gateway``, ``kill_switch``, ``exec_algos``, ``recon``,
``alerts``, ``deploy_gate``. Neither half imports the other; this module is the only place that knows
both. It is glue: no transition table, limit or formula lives here.

Object graph (see docs/infra/oms_wiring.md)::

    strategy / exec_algos.submit_schedule
        │ OrderIntent
        ▼
    WiredOms.submit ──► RiskGateway.submit ──(accepted only)──► OmsVenueBridge.submit_new_order
                               │ audit_append = SafetyAuditAdapter        │ core Order
                               ▼                                          ▼
                        LockedAuditLog (ONE hash chain)  ◄──── replay.Oms.submit (book + new_order record)
                               ▲                                          │
    KillSwitch / AlertManager / DeployGate / recon ────────────────────────┤ ExchangeLink.send_new
                                                                          ▼
    WiredOms.on_report ◄── ExecutionReport / OrderCancelReject ◄── exchange (replay.SimVenue in paper)
        │ replay.Oms.on_report (state machine, position keeper, report record)
        └─► gateway view sync: positions <- PositionKeeper, open leaves <- OrderBook

The single entry point for a new order is :meth:`WiredOms.submit`; for a per-order cancel / replace
:meth:`WiredOms.cancel` / :meth:`WiredOms.replace` (INFRA-C-000005), which only call the gateway; the
single entry point for an inbound message is :meth:`WiredOms.on_report`. The only calls to
``submit_new_order`` / ``cancel_order`` / ``replace_order`` in ``src/`` stay inside
:class:`src.oms.risk_gateway.RiskGateway` (AST tests in ``tests/test_oms_safety_gateway.py`` and
``tests/test_oms_wiring_cancel_replace.py``); the bridge *defines* those methods and never calls them,
and the facade never talks to the bridge, the link, the venue or the core command API directly.
"""
from __future__ import annotations

import hashlib
import math
import threading
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any

from src.oms import recon as recon_mod
from src.oms.audit import AuditLog, AuditRecord
from src.oms.recovery import RecoveryReport, recover
from src.oms.replay import CANCEL_MODES, Oms, RecoveryPending, SimVenue, restore
from src.oms.risk_gateway import DEFAULT_COSTS_PATH, DEFAULT_RISK_PATH, OrderIntent, RiskDecision, RiskGateway, RiskLimits
from src.oms.state_machine import Applied, OrderState, Result
from src.oms.types import ExecType, ExecutionReport, Message, Order, OrderCancelReject, OrdType, Side, message_from_dict

REPO = Path(__file__).resolve().parents[2]

#: Everything a deploy manifest / node report must hash for the OMS (C9): both halves, this wiring,
#: and the two config files whose numbers the gateway and the exec algos read.
OMS_DEPLOY_FILES: tuple[str, ...] = (
    "src/oms/__init__.py", "src/oms/types.py", "src/oms/state_machine.py", "src/oms/position_keeper.py",
    "src/oms/audit.py", "src/oms/replay.py", "src/oms/recovery.py", "src/oms/risk_gateway.py",
    "src/oms/kill_switch.py", "src/oms/exec_algos.py", "src/oms/recon.py", "src/oms/alerts.py",
    "src/oms/deploy_gate.py", "src/oms/wiring.py", "configs/risk.yaml", "configs/costs.yaml",
)
RISK_YAML_REL = "configs/risk.yaml"
COSTS_YAML_REL = "configs/costs.yaml"

_TRADE_TYPES = {ExecType.TRADE: "F", ExecType.PARTIAL_FILL: "F", ExecType.FILL: "F",
                ExecType.TRADE_CORRECT: "G", ExecType.TRADE_CANCEL: "H"}
_SIDE_OUT = {Side.BUY: "BUY", Side.SELL: "SELL"}
#: Execution reports that answer a cancel / replace request (the gateway's pending flag is cleared on them,
#: on a 35=9, and when the order ends). A fill while the request is pending does NOT clear it.
_REQUEST_ANSWERS = {ExecType.CANCELED: "canceled", ExecType.REPLACED: "replaced", ExecType.EXPIRED: "expired",
                    ExecType.REJECTED: "rejected"}


# ---------------------------------------------------------------------------------------------
# type adapters (OrderIntent <-> Order, messages -> recon ExecRecord)


def intent_to_order(intent: OrderIntent) -> Order:
    """Gateway-accepted ``OrderIntent`` (floats) -> core ``Order`` (int qty, Decimal price)."""
    px = None if intent.limit_price is None else Decimal(repr(float(intent.limit_price)))
    return Order(intent.client_order_id, intent.instrument, Side.BUY if intent.side == "BUY" else Side.SELL,
                 int(intent.qty), OrdType.LIMIT if intent.ord_type == "LIMIT" else OrdType.MARKET, px)


def state_to_intent(state: OrderState) -> OrderIntent:
    """The intent the gateway tracks for an order chain (keyed by the ROOT ClOrdID)."""
    lp = None if state.limit_price is None else float(state.limit_price)
    return OrderIntent(state.root_cl_ord_id, state.instrument, _SIDE_OUT[state.side], float(state.order_qty),
                       "MARKET" if lp is None else "LIMIT", lp)


def exec_records_from_messages(messages: Iterable[Message], root_of: Callable[[str], str] | None = None
                               ) -> list[recon_mod.ExecRecord]:
    """Trades (F/1/2), corrections (G) and busts (H) of a message stream as recon ``ExecRecord``s.
    ``order_id`` is the chain's root ClOrdID when ``root_of`` is given, else the message's ClOrdID."""
    out: list[recon_mod.ExecRecord] = []
    for m in messages:
        if not isinstance(m, ExecutionReport) or m.exec_type not in _TRADE_TYPES:
            continue
        et = _TRADE_TYPES[m.exec_type]
        oid = root_of(m.cl_ord_id) if root_of is not None else m.cl_ord_id
        out.append(recon_mod.ExecRecord(m.exec_id, oid, m.instrument, _SIDE_OUT[m.side], float(m.last_qty),
                                        0.0 if m.last_px is None else float(m.last_px), et, m.exec_ref_id))
    return out


def exec_records_from_log(records: Iterable[AuditRecord], root_of: Callable[[str], str] | None = None
                          ) -> list[recon_mod.ExecRecord]:
    """The OMS leg of the three-way recon: every APPLIED trade/correction/bust in the audit log."""
    msgs = [message_from_dict(r.payload["message"]) for r in records
            if r.kind == "report" and r.payload.get("outcome") == "applied"]
    return exec_records_from_messages(msgs, root_of)


# ---------------------------------------------------------------------------------------------
# audit: one chain, thread-safe, and the safety payload contract mapped onto the core contract


class LockedAuditLog:
    """``AuditLog`` proxy whose ``append`` is serialised (the kill-switch listener appends from its own
    thread). Everything else is delegated. Holds only a leaf lock: ``append`` never calls out."""

    def __init__(self, log: AuditLog) -> None:
        self.log = log
        self._lock = threading.RLock()

    def append(self, kind: str, payload: dict[str, Any]) -> AuditRecord:
        with self._lock:
            return self.log.append(kind, payload)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.log, name)

    def __len__(self) -> int:
        return len(self.log)


def _clean(x: Any) -> Any:
    """Make a safety-module payload canonical-JSON safe: non-finite floats become strings, sets become
    sorted lists, nested containers are copied."""
    if isinstance(x, float):
        return x if math.isfinite(x) else repr(x)
    if isinstance(x, (Decimal, Enum, str, int, bool)) or x is None:
        return x
    if isinstance(x, Mapping):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (set, frozenset)):
        return sorted(_clean(v) for v in x)
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    return repr(x)


class SafetyAuditAdapter:
    """The ``audit_append(kind, payload)`` callable handed to every safety module. Appends to the core
    chain after making the payload canonical-JSON safe. The ``risk_decision`` schema itself is
    ``risk_gateway.risk_decision_payload`` (already in the core ``audit.REQUIRED`` form), so the raw
    ``AuditLog.append`` works too; this adapter adds the lock and the cleaning."""

    def __init__(self, log: LockedAuditLog) -> None:
        self.log = log

    def __call__(self, kind: str, payload: dict[str, Any]) -> None:
        self.log.append(kind, _clean(payload))


# ---------------------------------------------------------------------------------------------
# the venue side: gateway -> core book -> exchange link


class ExchangeLink:
    """Outbound half of the exchange session. ``send_new`` carries a core ``Order`` to the exchange,
    ``send_cancel`` a cancel for the chain's live ClOrdID, ``send_replace`` a cancel/replace (new ClOrdID,
    OrderQty, limit price). Inbound reports come back through :meth:`WiredOms.on_report`."""

    def send_new(self, order: Order) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def send_cancel(self, cl_ord_id: str) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def send_replace(self, cl_ord_id: str, new_cl_ord_id: str, qty: int, price: Decimal | None) -> None:  # pragma: no cover
        raise NotImplementedError


class SimExchangeLink(ExchangeLink):
    """Paper exchange: wraps ``replay.SimVenue``. A new order is accepted unless ``reject(order)`` says
    otherwise. Cancels and replaces go to ``SimVenue.request_cancel`` / ``request_replace`` with the answer
    mode chosen by ``cancel_mode(cl_ord_id)`` / ``replace_mode(cl_ord_id)`` (default ``immediate``:
    Canceled / Replaced at once, 35=9 for a finished order; see ``replay.CANCEL_MODES`` for the pending,
    reject and late-fill races). Reports accumulate in ``venue.sent`` and are delivered by
    :meth:`WiredOms.pump`."""

    def __init__(self, venue: SimVenue | None = None, reject: Callable[[Order], bool] | None = None, *,
                 cancel_mode: Callable[[str], str] | None = None, replace_mode: Callable[[str], str] | None = None) -> None:
        self.venue = venue or SimVenue()
        self.reject = reject or (lambda _o: False)
        self.cancel_mode = cancel_mode or (lambda _c: "immediate")
        self.replace_mode = replace_mode or (lambda _c: "immediate")
        self.cancels: list[str] = []
        self.replaces: list[tuple[str, str, int, Decimal | None]] = []

    def send_new(self, order: Order) -> None:
        (self.venue.reject if self.reject(order) else self.venue.accept)(order)

    def send_cancel(self, cl_ord_id: str) -> None:
        self.cancels.append(cl_ord_id)
        self.venue.request_cancel(cl_ord_id, self.cancel_mode(cl_ord_id))

    def send_replace(self, cl_ord_id: str, new_cl_ord_id: str, qty: int, price: Decimal | None) -> None:
        self.replaces.append((cl_ord_id, new_cl_ord_id, qty, price))
        self.venue.request_replace(cl_ord_id, new_cl_ord_id, qty, price, self.replace_mode(cl_ord_id))


class OmsVenueBridge:
    """The ``VenueAdapter`` the gateway holds. Books every accepted order in the core ``Oms`` (the
    ``new_order`` record) before it goes to the exchange link; cancels are logged as ``cancel_request``
    and replaces as ``replace_request`` and forwarded with the chain's live ClOrdID. Defines
    ``submit_new_order`` / ``cancel_order`` / ``replace_order`` and never calls them."""

    def __init__(self, oms: Oms, link: ExchangeLink) -> None:
        self.oms = oms
        self.link = link

    def submit_new_order(self, intent: OrderIntent) -> None:
        order = intent_to_order(intent)
        self.oms.submit(order)  # raises RecoveryPending while any order is unknown: nothing is sent
        self.link.send_new(order)

    def cancel_order(self, client_order_id: str) -> None:
        live = self.oms.request_cancel(client_order_id)  # RecoveryPending / KeyError propagate (loud)
        self.link.send_cancel(live)

    def replace_order(self, client_order_id: str, new_client_order_id: str, qty: float, limit_price: float | None) -> None:
        px = None if limit_price is None else Decimal(repr(float(limit_price)))
        live = self.oms.request_replace(client_order_id, new_client_order_id, int(qty), px)  # logged before it is sent
        self.link.send_replace(live, new_client_order_id, int(qty), px)


# ---------------------------------------------------------------------------------------------
# facade


@dataclass(frozen=True)
class WiredRecon:
    report: recon_mod.ReconReport
    keeper_positions: dict[str, float]
    keeper_matches: bool

    @property
    def clean(self) -> bool:
        return not self.report.items and self.keeper_matches


class WiredOms:
    """One object graph: core ``Oms`` + ``RiskGateway`` + one audit chain. Build with :meth:`build`
    (fresh day) or :meth:`restore` (restart from the log)."""

    def __init__(self, oms: Oms, gateway: RiskGateway, audit: LockedAuditLog, link: ExchangeLink,
                 bridge: OmsVenueBridge, adapter: SafetyAuditAdapter) -> None:
        self.oms = oms
        self.gateway = gateway
        self._audit = audit
        self.link = link
        self.bridge = bridge
        self.audit_append = adapter  # the ONE audit_append every safety component uses
        self.received_seq = 0
        self.recovery_reports: list[RecoveryReport] = []

    # -- construction ------------------------------------------------------------------------
    @classmethod
    def build(cls, audit: AuditLog, limits: RiskLimits, link: ExchangeLink, *, kill_switch: Any = None,
              clock: Callable[[], float] | None = None, multipliers: Mapping[str, Decimal] | None = None,
              costs_path: str | Path = DEFAULT_COSTS_PATH) -> WiredOms:
        locked = LockedAuditLog(audit)
        oms = Oms(locked, dict(multipliers or {}))  # type: ignore[arg-type]
        return cls._assemble(oms, locked, limits, link, kill_switch, clock, costs_path)

    @classmethod
    def restore(cls, audit: AuditLog, limits: RiskLimits, link: ExchangeLink, *, kill_switch: Any = None,
                clock: Callable[[], float] | None = None, multipliers: Mapping[str, Decimal] | None = None,
                ref_prices: Mapping[str, float] | None = None, costs_path: str | Path = DEFAULT_COSTS_PATH
                ) -> WiredOms:
        """Restart: rebuild book + positions from the single log, then rebuild the gateway's view from
        them. Trading stays DISABLED until a fresh deploy ticket (C9) and recovery (C6) ran."""
        locked = LockedAuditLog(audit)
        oms = restore(locked, dict(multipliers or {}))  # type: ignore[arg-type]
        w = cls._assemble(oms, locked, limits, link, kill_switch, clock, costs_path)
        for inst, px in (ref_prices or {}).items():
            w.gateway.set_reference_price(inst, px)
        w.received_seq = sum(1 for r in audit.records() if r.kind == "report")
        for _root, st in sorted(oms.book.states().items()):
            w._sync_gateway(st, "restore")
        # INFRA-C-000006: a cancel / replace the venue had not answered before the restart is still pending
        for root, (pc, pr) in sorted(pending_from_log(audit.records(), w.root_of).items()):
            w.gateway.restore_pending(root, pc, pr)
        w.audit_append("wiring_restored", {"orders": len(oms.book.states()), "positions": oms.positions.positions(),
                                           "unknown": sorted(oms.unknown)})
        return w

    @classmethod
    def _assemble(cls, oms: Oms, locked: LockedAuditLog, limits: RiskLimits, link: ExchangeLink, kill_switch: Any,
                  clock: Callable[[], float] | None, costs_path: str | Path) -> WiredOms:
        adapter = SafetyAuditAdapter(locked)
        bridge = OmsVenueBridge(oms, link)
        kw: dict[str, Any] = {"kill_switch": kill_switch, "audit_append": adapter, "costs_path": costs_path}
        if clock is not None:
            kw["clock"] = clock
        gw = RiskGateway(limits, bridge, **kw)
        w = cls(oms, gw, locked, link, bridge, adapter)
        adapter("wiring_built", {"limits_version": limits.version, "limits_hash": limits.config_hash,
                                 "costs_hash": sha256_of(costs_path), "kill_switch": kill_switch is not None})
        if kill_switch is not None:
            w.attach_kill_switch(kill_switch)
        return w

    def attach_kill_switch(self, kill_switch: Any) -> None:
        """Wire a (started) ``KillSwitch``: the gateway reads its flag on every order, its listener's
        cancel_all drives the core book through the gateway, and its records go into the one chain."""
        kill_switch.audit_append = self.audit_append
        kill_switch.attach(self)
        self.gateway.kill_switch = kill_switch
        self.audit_append("kill_switch_attached", {"switch_id": getattr(kill_switch, "switch_id", None),
                                                   "pid": getattr(kill_switch, "pid", None)})

    # -- views -------------------------------------------------------------------------------
    @property
    def audit(self) -> AuditLog:
        return self._audit.log

    def state(self, cl_ord_id: str) -> OrderState:
        return self.oms.state(cl_ord_id)

    def root_of(self, cl_ord_id: str) -> str:
        m = self.oms.book.get(cl_ord_id)
        return cl_ord_id if m is None else m.state.root_cl_ord_id

    def snapshot(self):
        return self.oms.snapshot()

    # -- enable (C9) -------------------------------------------------------------------------
    def enable_trading(self, ticket: Any, manifest: Any = None) -> None:
        """Enable through the deploy-gate ticket. With the manifest given, the ticket must be the one
        issued for it and the manifest's risk.yaml hash must be the hash the gateway's limits were
        loaded from (a limits file that differs from what was reviewed cannot be enabled)."""
        if manifest is not None:
            why = []
            if manifest.digest() != getattr(ticket, "manifest_digest", None):
                why.append("ticket was not issued for this manifest")
            want, have = manifest.files.get(RISK_YAML_REL), self.gateway.limits.config_hash
            if want is not None and not have:
                why.append("loaded limits carry no config hash (not loaded from a risk.yaml file)")
            elif want is not None and want != have:
                why.append(f"risk.yaml in manifest {want[:12]} != loaded limits {have[:12]}")
            if why:
                self.audit_append("trading_enable_attempt", {"ok": False, "detail": "; ".join(why),
                                                             "build_id": getattr(ticket, "build_id", None)})
                raise PermissionError("trading enable refused: " + "; ".join(why))
        self.gateway.enable_trading(ticket)
        self.audit_append("trading_enabled", {"build_id": ticket.build_id, "manifest_digest": ticket.manifest_digest,
                                              "limits_version": self.gateway.limits.version,
                                              "limits_hash": self.gateway.limits.config_hash})

    # -- order entry (C4) --------------------------------------------------------------------
    def submit(self, intent: OrderIntent) -> RiskDecision:
        """THE entry point for a new order: gateway -> (accepted only) bridge -> core book -> exchange.
        If the core refuses to book it (recovery pending) nothing was sent: the gateway's working-order
        view is told so and the refusal propagates."""
        try:
            return self.gateway.submit(intent)
        except RecoveryPending:
            self.gateway.on_order_done(intent.client_order_id, "not_sent:recovery_pending")
            raise

    def cancel(self, cl_ord_id: str, reason: str = "strategy") -> RiskDecision:
        """THE entry point for a per-order cancel (INFRA-C-000005): any id of the chain -> the gateway's
        ``cancel`` (open-order / no-cancel-pending checks, audited) -> bridge (core ``cancel_request``) ->
        exchange. The answer (Canceled, a late fill then Canceled, or a 35=9) comes back through
        :meth:`on_report`. A core refusal (recovery pending) propagates after the gateway rolled back."""
        return self.gateway.cancel(self.root_of(cl_ord_id), reason)

    def replace(self, cl_ord_id: str, *, new_qty: float | None = None, new_limit: float | None = None,
                reason: str = "strategy") -> RiskDecision:
        """THE entry point for a per-order replace: any id of the chain -> the gateway's ``replace`` (every
        new-order check at the new size / price while the old order still counts, audited) -> bridge (core
        ``replace_request`` under a fresh ClOrdID) -> exchange. Replaced / 35=9 come back through
        :meth:`on_report`, which re-prices the gateway's exposure to the replaced order."""
        return self.gateway.replace(self.root_of(cl_ord_id), new_qty=new_qty, new_limit=new_limit, reason=reason)

    def cancel_all(self, reason: str, actor: str = "kill_switch") -> list[str]:
        """Cancel every open order through the gateway (the kill-switch listener calls this). Logged as a
        core ``kill`` record (C8) next to the kill switch's own ``kill_engaged`` record."""
        try:
            ids = self.gateway.cancel_all(reason)
        except Exception as e:
            self._audit.append("kill", {"action": "cancel_all_failed", "actor": actor, "reason": reason,
                                        "error": f"{type(e).__name__}: {e}"})
            raise
        self._audit.append("kill", {"action": "cancel_all", "actor": actor, "reason": reason, "cl_ord_ids": ids})
        return ids

    # -- inbound (C1-C3, C4 feed) ------------------------------------------------------------
    def on_report(self, m: Message) -> Result:
        """THE entry point for an inbound 35=8 / 35=9: core state machine + positions, then the gateway's
        view (positions from the keeper, open leaves from the book)."""
        res = self.oms.on_report(m)
        if isinstance(res, Applied):
            self._sync_gateway(res.after, m.__class__.__name__, m)
        return res

    def pump(self) -> int:
        """Paper only: deliver every report the sim exchange sent since the last pump."""
        venue = getattr(self.link, "venue", None)
        if venue is None:
            raise TypeError("pump() needs a SimExchangeLink")
        new = venue.sent[self.received_seq:]
        for m in new:
            self.on_report(m)
        self.received_seq = len(venue.sent)
        return len(new)

    def _sync_gateway(self, st: OrderState, cause: str, m: Message | None = None) -> None:
        gw = self.gateway
        pos = float(self.oms.positions.position(st.instrument))
        if gw.positions.get(st.instrument, 0.0) != pos:
            gw.positions[st.instrument] = pos
        root = st.root_cl_ord_id
        leaves = 0 if st.is_terminal else st.leaves_qty
        answer = _request_answer(m, st)
        if answer is not None:
            gw.resolve_pending(root, answer)  # before the sync: the replaced size / price then takes over
        ok = gw.sync_open_order(state_to_intent(st), float(leaves))
        if not ok:
            gw.halt(f"UNPRICED_OPEN_ORDER:{root}", source="wiring")  # fail closed until a human clears it
        self.audit_append("gateway_sync", {"cl_ord_id": root, "instrument": st.instrument, "ord_status": str(st.ord_status),
                                           "position": pos, "leaves": leaves, "cause": cause, "ok": ok})

    # -- recovery (C6) -----------------------------------------------------------------------
    def recover(self, reason: str = "restart") -> RecoveryReport:
        """Mark every working order unknown, then status-query each one (core protocol) with the
        answers routed through :meth:`on_report` so the gateway's view follows."""
        venue = getattr(self.link, "venue", None)
        if venue is None:
            raise TypeError("recover() needs a SimExchangeLink")
        self.oms.mark_unknown(reason)
        rep = recover(self.oms, venue, self.received_seq, deliver=self.on_report)
        self.received_seq = len(venue.sent)
        self.recovery_reports.append(rep)
        return rep

    # -- recon (C7) --------------------------------------------------------------------------
    def oms_exec_records(self) -> list[recon_mod.ExecRecord]:
        return exec_records_from_log(self.audit.records(), self.root_of)

    def reconcile(self, trade_date: str, dropcopy: Iterable[Message] | Sequence[recon_mod.ExecRecord],
                  statement: Iterable[recon_mod.ExecRecord], *, opening_positions: Mapping[str, float] | None = None,
                  statement_positions: Mapping[str, float] | None = None) -> WiredRecon:
        """Three-way: OMS book (audit-log trades) vs drop copy (messages or records) vs statement, plus the
        position keeper against the book-derived positions. Audited as ``recon_report`` in the chain."""
        dc = list(dropcopy)
        dc_records = dc if all(isinstance(x, recon_mod.ExecRecord) for x in dc) else exec_records_from_messages(dc, self.root_of)
        rep = recon_mod.reconcile(trade_date, self.oms_exec_records(), dc_records, list(statement),  # type: ignore[arg-type]
                                  opening_positions=opening_positions, statement_positions=statement_positions,
                                  audit_append=self.audit_append)
        keeper = {k: float(v) for k, v in self.oms.positions.positions().items()}
        book_pos = {k: v for k, v in rep.positions["oms"].items() if v != 0.0}
        ok = keeper == book_pos
        self.audit_append("recon_keeper_check", {"trade_date": trade_date, "keeper": keeper, "book": book_pos, "ok": ok})
        return WiredRecon(rep, keeper, ok)

    def sign_off(self, wr: WiredRecon, operator: str, acknowledged: Mapping[str, str] | None = None) -> recon_mod.SignOff:
        if not wr.keeper_matches:
            self.audit_append("recon_signoff", {"trade_date": wr.report.trade_date, "operator": operator, "ok": False,
                                                "why": ["position keeper != book positions"]})
            raise recon_mod.SignOffBlocked("position keeper disagrees with the order book")
        return recon_mod.sign_off(wr.report, operator, acknowledged, audit_append=self.audit_append)


def pending_from_log(records: Iterable[AuditRecord], root_of: Callable[[str], str]
                     ) -> dict[str, tuple[bool, tuple[str, float, float] | None]]:
    """The gateway's pending cancel / replace flags as the journal leaves them (INFRA-C-000006):
    ``{root: (pending_cancel, pending_replace)}`` for every order whose last word is "pending".

    The last ``pending_state`` record of an order is its state (the gateway writes one on every set, rollback,
    resolve and restore). An APPLIED report that answers a request (Canceled / Replaced / Expired / Rejected or
    a 35=9) also clears it, the same rule ``_sync_gateway`` follows: this covers a crash between the core's
    ``report`` record and the gateway's ``pending_state`` record, so an answer is never waited for twice.
    Whether the order is still open is the gateway's business (``restore_pending`` skips closed orders)."""
    out: dict[str, tuple[bool, tuple[str, float, float] | None]] = {}
    for r in records:
        p = r.payload
        if r.kind == "pending_state":
            pr = p["pending_replace"]
            out[p["client_order_id"]] = (bool(p["pending_cancel"]),
                                         None if pr is None else (str(pr[0]), float(pr[1]), float(pr[2])))
        elif r.kind == "report" and p.get("outcome") == "applied":
            m = message_from_dict(p["message"])
            if isinstance(m, OrderCancelReject) or (isinstance(m, ExecutionReport) and m.exec_type in _REQUEST_ANSWERS):
                live = m.orig_cl_ord_id if isinstance(m, OrderCancelReject) else m.cl_ord_id  # 35=9 ClOrdID = request id
                out[root_of(live)] = (False, None)
    return {k: v for k, v in out.items() if v != (False, None)}


def _request_answer(m: Message | None, st: OrderState) -> str | None:
    """How an applied message ends a pending cancel / replace: the answering ExecType, a 35=9, or the order
    reaching a terminal state; None for anything else (a fill while pending keeps the request pending)."""
    if isinstance(m, OrderCancelReject):
        return "cancel_reject"
    if isinstance(m, ExecutionReport) and m.exec_type in _REQUEST_ANSWERS:
        return _REQUEST_ANSWERS[m.exec_type]
    return "terminal" if st.is_terminal else None


def sha256_of(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def deploy_relpaths() -> list[str]:
    """Files a manifest / node report should cover for the OMS; every one exists in this repo."""
    return [p for p in OMS_DEPLOY_FILES if (REPO / p).is_file()]


__all__ = [
    "OMS_DEPLOY_FILES", "RISK_YAML_REL", "COSTS_YAML_REL", "DEFAULT_RISK_PATH", "CANCEL_MODES", "LockedAuditLog", "SafetyAuditAdapter",
    "ExchangeLink", "SimExchangeLink", "OmsVenueBridge", "WiredOms", "WiredRecon",
    "intent_to_order", "state_to_intent", "pending_from_log", "exec_records_from_messages", "exec_records_from_log", "deploy_relpaths",
    "sha256_of",
]
