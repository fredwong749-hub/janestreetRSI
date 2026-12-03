"""Order state machine driven by FIX ExecType (150), with OrdStatus (39) cross-checked.

One machine per order chain. ``transition(state, msg)`` is a pure function: it returns
``Applied`` (new state + position deltas) or ``Rejected`` (typed reason, state unchanged).
An illegal report is never applied. ``OrderStateMachine`` adds ExecID de-duplication
(a repeated ExecID, or a repeated cancel reject for the same request ClOrdID, is a no-op
``Duplicate``). ``OrderBook`` routes messages to machines by
ClOrdID / OrigClOrdID.

Transition rule: the pair (current OrdStatus, ExecType) must be a key of ``TRANSITIONS``; the
resulting OrdStatus is computed from quantities (``expected_status``) and must be in the
table's allowed set AND equal the report's OrdStatus; the report's OrderQty/CumQty/LeavesQty/
AvgPx must equal the recomputed values. Then ``check_invariants`` and ``check_step`` run on the
candidate state; any violation turns the report into a rejection (defence in depth).

Simplifications (documented in docs/infra/oms_core.md): cancel requests keep the order's
ClOrdID (only replaces change it); ExecType D (Restated) may only change OrderQty/Price and
keeps the order working; a fill before the New ack is illegal (resend the ack first).
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from src.oms.types import (
    PENDING, TERMINAL, ExecType, ExecutionReport, FillDelta, Message, Order, OrderCancelReject,
    OrdStatus, OrdType, Side, TimeInForce,
)

E = ExecType
S = OrdStatus

#: Pseudo-key for OrderCancelReject (35=9) in the transition table.
CANCEL_REJECT: Final = "CANCEL_REJECT"
#: The normalized trade key: ExecType 1, 2 and F all map to it.
TRADE: Final = E.TRADE

AVG_PX_QUANTUM: Final = Decimal("1e-10")
#: Max |reported AvgPx - recomputed AvgPx| accepted (venue rounding); recomputed value is stored.
AVG_PX_TOL: Final = Decimal("1e-6")
_CTX: Final = Context(prec=60, rounding=ROUND_HALF_EVEN)

def _fs(*xs: OrdStatus) -> frozenset[OrdStatus]:
    return frozenset(xs)


#: current OrdStatus -> {ExecType (normalized) or CANCEL_REJECT -> allowed resulting OrdStatus}.
#: Anything not listed is illegal.
TRANSITIONS: Final[Mapping[OrdStatus, Mapping[str, frozenset[OrdStatus]]]] = MappingProxyType({
    S.PENDING_NEW: MappingProxyType({
        E.PENDING_NEW: _fs(S.PENDING_NEW),  # FIX 4.4 ExecType=A ack: status and quantities unchanged
        E.NEW: _fs(S.NEW),
        E.REJECTED: _fs(S.REJECTED),
        E.ORDER_STATUS: _fs(S.PENDING_NEW),
        CANCEL_REJECT: _fs(S.PENDING_NEW),
    }),
    S.NEW: MappingProxyType({
        TRADE: _fs(S.PARTIALLY_FILLED, S.FILLED),
        E.PENDING_CANCEL: _fs(S.PENDING_CANCEL),
        E.PENDING_REPLACE: _fs(S.PENDING_REPLACE),
        E.CANCELED: _fs(S.CANCELED),
        E.REPLACED: _fs(S.NEW),
        E.EXPIRED: _fs(S.EXPIRED),
        E.RESTATED: _fs(S.NEW),
        E.ORDER_STATUS: _fs(S.NEW),
        CANCEL_REJECT: _fs(S.NEW),
    }),
    S.PARTIALLY_FILLED: MappingProxyType({
        TRADE: _fs(S.PARTIALLY_FILLED, S.FILLED),
        E.PENDING_CANCEL: _fs(S.PENDING_CANCEL),
        E.PENDING_REPLACE: _fs(S.PENDING_REPLACE),
        E.CANCELED: _fs(S.CANCELED),
        E.REPLACED: _fs(S.PARTIALLY_FILLED, S.FILLED),
        E.EXPIRED: _fs(S.EXPIRED),
        E.RESTATED: _fs(S.PARTIALLY_FILLED),
        E.TRADE_CORRECT: _fs(S.PARTIALLY_FILLED, S.FILLED),
        E.TRADE_CANCEL: _fs(S.NEW, S.PARTIALLY_FILLED),
        E.ORDER_STATUS: _fs(S.PARTIALLY_FILLED),
        CANCEL_REJECT: _fs(S.PARTIALLY_FILLED),
    }),
    S.FILLED: MappingProxyType({
        E.TRADE_CORRECT: _fs(S.PARTIALLY_FILLED, S.FILLED),
        E.TRADE_CANCEL: _fs(S.NEW, S.PARTIALLY_FILLED),
        E.ORDER_STATUS: _fs(S.FILLED),
        CANCEL_REJECT: _fs(S.FILLED),
    }),
    S.PENDING_CANCEL: MappingProxyType({
        TRADE: _fs(S.PENDING_CANCEL, S.FILLED),
        E.CANCELED: _fs(S.CANCELED),
        E.EXPIRED: _fs(S.EXPIRED),
        E.TRADE_CORRECT: _fs(S.PENDING_CANCEL, S.FILLED),
        E.TRADE_CANCEL: _fs(S.PENDING_CANCEL),
        E.ORDER_STATUS: _fs(S.PENDING_CANCEL),
        CANCEL_REJECT: _fs(S.NEW, S.PARTIALLY_FILLED),
    }),
    S.PENDING_REPLACE: MappingProxyType({
        TRADE: _fs(S.PENDING_REPLACE, S.FILLED),
        E.REPLACED: _fs(S.NEW, S.PARTIALLY_FILLED, S.FILLED),
        E.CANCELED: _fs(S.CANCELED),
        E.EXPIRED: _fs(S.EXPIRED),
        E.TRADE_CORRECT: _fs(S.PENDING_REPLACE, S.FILLED),
        E.TRADE_CANCEL: _fs(S.PENDING_REPLACE),
        E.ORDER_STATUS: _fs(S.PENDING_REPLACE),
        CANCEL_REJECT: _fs(S.NEW, S.PARTIALLY_FILLED),
    }),
    S.CANCELED: MappingProxyType({
        E.TRADE_CORRECT: _fs(S.CANCELED),
        E.TRADE_CANCEL: _fs(S.CANCELED),
        E.ORDER_STATUS: _fs(S.CANCELED),
        CANCEL_REJECT: _fs(S.CANCELED),
    }),
    S.EXPIRED: MappingProxyType({
        E.TRADE_CORRECT: _fs(S.EXPIRED),
        E.TRADE_CANCEL: _fs(S.EXPIRED),
        E.ORDER_STATUS: _fs(S.EXPIRED),
        CANCEL_REJECT: _fs(S.EXPIRED),
    }),
    S.REJECTED: MappingProxyType({
        E.ORDER_STATUS: _fs(S.REJECTED),
        CANCEL_REJECT: _fs(S.REJECTED),
    }),
})


def transition_triples() -> list[tuple[OrdStatus, str, OrdStatus]]:
    """Every (from, event, to) edge of the table, in a stable order (C12 expect-test index)."""
    return [(f, k, t) for f, row in TRANSITIONS.items() for k, tos in row.items() for t in sorted(tos)]


class RejectReason(StrEnum):
    UNKNOWN_ORDER = "unknown_order"
    WRONG_ORDER = "wrong_order"
    ILLEGAL_TRANSITION = "illegal_transition"
    ORD_STATUS_MISMATCH = "ord_status_mismatch"
    QTY_MISMATCH = "qty_mismatch"
    AVGPX_MISMATCH = "avgpx_mismatch"
    BAD_FILL = "bad_fill"
    OVERFILL = "overfill"
    UNKNOWN_EXEC_REF = "unknown_exec_ref"
    BAD_ORDER_QTY = "bad_order_qty"
    STATUS_MISMATCH = "status_mismatch"
    INVARIANT_VIOLATION = "invariant_violation"


@dataclass(frozen=True, slots=True)
class Fill:
    """A live fill. ``key`` = ExecID of the original trade; ``ref_ids`` = ExecIDs a G/H may cite."""

    key: str
    qty: int
    px: Decimal
    ref_ids: frozenset[str]


@dataclass(frozen=True, slots=True)
class OrderState:
    root_cl_ord_id: str
    cl_ord_id: str
    chain: tuple[str, ...]
    instrument: str
    side: Side
    order_qty: int
    limit_price: Decimal | None
    ord_status: OrdStatus
    cum_qty: int
    leaves_qty: int
    avg_px: Decimal
    fills: tuple[Fill, ...] = ()

    @property
    def cum_notional(self) -> Decimal:
        return notional(self.fills)

    @property
    def is_terminal(self) -> bool:
        return self.ord_status in TERMINAL

    def summary(self) -> tuple[str, int, int, int, str]:
        return (str(self.ord_status), self.order_qty, self.cum_qty, self.leaves_qty, str(self.avg_px))


@dataclass(frozen=True, slots=True)
class Applied:
    before: OrderState
    after: OrderState
    message: Message
    deltas: tuple[FillDelta, ...] = ()


@dataclass(frozen=True, slots=True)
class Duplicate:
    exec_id: str  # the de-dup key (ExecID, or 35=9:<ClOrdID> for a cancel reject)
    state: OrderState
    identical: bool  # False = same ExecID, different content (venue defect; still not applied)


@dataclass(frozen=True, slots=True)
class Rejected:
    reason: RejectReason
    detail: str
    state: OrderState | None
    message: Message


Result = Applied | Duplicate | Rejected


def initial_state(order: Order) -> OrderState:
    return OrderState(order.cl_ord_id, order.cl_ord_id, (order.cl_ord_id,), order.instrument, order.side,
                      order.qty, order.limit_price, S.PENDING_NEW, 0, order.qty, Decimal(0))


def notional(fills: tuple[Fill, ...]) -> Decimal:
    total = Decimal(0)
    for f in fills:
        total = _CTX.add(total, _CTX.multiply(Decimal(f.qty), f.px))
    return total


def avg_px(fills: tuple[Fill, ...]) -> Decimal:
    """Qty-weighted mean of live fills, quantized to ``AVG_PX_QUANTUM`` (half-even); 0 if none."""
    cum = sum(f.qty for f in fills)
    if cum == 0:
        return Decimal(0)
    return _CTX.divide(notional(fills), Decimal(cum)).quantize(AVG_PX_QUANTUM, context=_CTX)


def normalize(et: ExecType) -> ExecType:
    return TRADE if et in (E.PARTIAL_FILL, E.FILL, E.TRADE) else et


def _derived(cum: int, qty: int) -> OrdStatus:
    if cum == 0:
        return S.NEW
    return S.FILLED if cum == qty else S.PARTIALLY_FILLED


_FIXED: Final = {E.NEW: S.NEW, E.REJECTED: S.REJECTED, E.CANCELED: S.CANCELED, E.EXPIRED: S.EXPIRED,
                 E.PENDING_CANCEL: S.PENDING_CANCEL, E.PENDING_REPLACE: S.PENDING_REPLACE}


def expected_status(cur: OrdStatus, key: str, cum: int, qty: int) -> OrdStatus:
    """The one OrdStatus a report of event ``key`` must carry, given the post-report quantities."""
    if key in _FIXED:
        return _FIXED[key]  # type: ignore[index]
    if key in (E.ORDER_STATUS, E.PENDING_NEW):  # status report / Pending New ack: nothing changes
        return cur
    if key == CANCEL_REJECT:
        return _derived(cum, qty) if cur in PENDING else cur
    # quantity-changing events: trade, G, H, replaced, restated
    if cur in (S.CANCELED, S.EXPIRED):
        return cur
    if cum == qty:
        return S.FILLED
    if cur in PENDING and key != E.REPLACED:
        return cur
    return _derived(cum, qty)


def check_invariants(s: OrderState) -> list[str]:
    """Static invariants of one state. Empty list = all hold."""
    v: list[str] = []
    cum = sum(f.qty for f in s.fills)
    if s.order_qty <= 0:
        v.append("order_qty<=0")
    if any(f.qty <= 0 for f in s.fills):
        v.append("non-positive live fill")
    if cum != s.cum_qty:
        v.append(f"cum_qty {s.cum_qty} != sum(fills) {cum}")
    if not 0 <= s.cum_qty <= s.order_qty:
        v.append(f"cum_qty {s.cum_qty} outside [0, {s.order_qty}]")
    if s.ord_status in TERMINAL:
        if s.leaves_qty != 0:
            v.append("leaves_qty != 0 in terminal state")
    elif s.cum_qty + s.leaves_qty != s.order_qty:
        v.append(f"cum+leaves {s.cum_qty}+{s.leaves_qty} != order_qty {s.order_qty}")
    if s.avg_px != avg_px(s.fills):
        v.append(f"avg_px {s.avg_px} != weighted mean {avg_px(s.fills)}")
    st = s.ord_status
    if st in (S.NEW, S.PENDING_NEW, S.REJECTED) and s.cum_qty != 0:
        v.append(f"{st.name} with cum_qty {s.cum_qty}")
    if st is S.PARTIALLY_FILLED and not 0 < s.cum_qty < s.order_qty:
        v.append("PARTIALLY_FILLED without 0<cum<qty")
    if st is S.FILLED and s.cum_qty != s.order_qty:
        v.append("FILLED with cum != order_qty")
    if st in PENDING and s.cum_qty >= s.order_qty:
        v.append("pending state with nothing left")
    if st not in TRANSITIONS:
        v.append(f"unreachable status {st.name}")
    if s.cl_ord_id != s.chain[-1] or s.root_cl_ord_id != s.chain[0]:
        v.append("chain inconsistent")
    return v


def check_step(before: OrderState, after: OrderState, key: str) -> list[str]:
    """Invariants across one applied transition."""
    v: list[str] = []
    if after.cum_qty < before.cum_qty and key not in (E.TRADE_CORRECT, E.TRADE_CANCEL):
        v.append("cum_qty decreased without G/H")
    if after.order_qty != before.order_qty and key not in (E.REPLACED, E.RESTATED):
        v.append("order_qty changed without replace/restate")
    if before.is_terminal and not after.is_terminal and not (
            before.ord_status is S.FILLED and key in (E.TRADE_CORRECT, E.TRADE_CANCEL)):
        v.append("left a terminal state")
    if after.ord_status not in TRANSITIONS[before.ord_status].get(key, ()):
        v.append(f"edge {before.ord_status.name} -{key}-> {after.ord_status.name} not in table")
    return v


def _find(fills: tuple[Fill, ...], ref: str | None) -> int | None:
    for i, f in enumerate(fills):
        if ref is not None and ref in f.ref_ids:
            return i
    return None


def fill_deltas(before: OrderState, after: OrderState, cause: str) -> tuple[FillDelta, ...]:
    """Position deltas implied by the change in live fills (trade, bust, correct)."""
    old = {f.key: f for f in before.fills}
    new = {f.key: f for f in after.fills}
    sign = after.side.sign
    out: list[FillDelta] = []
    for k, f in old.items():
        n = new.get(k)
        if n is None or (n.qty, n.px) != (f.qty, f.px):
            out.append(FillDelta(f"{cause}:-{k}", after.instrument, -sign * f.qty, f.px, after.root_cl_ord_id))
    for k, f in new.items():
        o = old.get(k)
        if o is None or (o.qty, o.px) != (f.qty, f.px):
            out.append(FillDelta(f"{cause}:+{k}", after.instrument, sign * f.qty, f.px, after.root_cl_ord_id))
    return tuple(out)


def transition(s: OrderState, m: Message) -> Applied | Rejected:
    """Pure: apply one message to one order state, or reject it with the state unchanged."""
    if isinstance(m, OrderCancelReject):
        return _cancel_reject(s, m)

    def rej(reason: RejectReason, detail: str) -> Rejected:
        return Rejected(reason, detail, s, m)

    key = normalize(m.exec_type)
    if m.instrument != s.instrument or m.side != s.side:
        return rej(RejectReason.WRONG_ORDER, "instrument/side differ from the order")
    if key in (E.REPLACED, E.PENDING_REPLACE):
        if m.orig_cl_ord_id != s.cl_ord_id or m.cl_ord_id in s.chain:
            return rej(RejectReason.WRONG_ORDER, "replace must cite the live ClOrdID and a fresh new ClOrdID")
    elif m.cl_ord_id != s.cl_ord_id:
        return rej(RejectReason.WRONG_ORDER, f"ClOrdID {m.cl_ord_id} is not the live id {s.cl_ord_id}")
    allowed = TRANSITIONS.get(s.ord_status, {}).get(key)
    if allowed is None:
        return rej(RejectReason.ILLEGAL_TRANSITION, f"{key.name} not allowed in {s.ord_status.name}")

    order_qty, price, fills, cl, chain = s.order_qty, s.limit_price, s.fills, s.cl_ord_id, s.chain
    if key is TRADE:
        if m.last_qty <= 0 or m.last_px is None:
            return rej(RejectReason.BAD_FILL, "trade needs LastQty>0 and LastPx")
        if m.last_qty > s.leaves_qty:
            return rej(RejectReason.OVERFILL, f"LastQty {m.last_qty} > LeavesQty {s.leaves_qty}")
        fills = fills + (Fill(m.exec_id, m.last_qty, m.last_px, frozenset({m.exec_id})),)
    elif key in (E.TRADE_CANCEL, E.TRADE_CORRECT):
        i = _find(fills, m.exec_ref_id)
        if i is None:
            return rej(RejectReason.UNKNOWN_EXEC_REF, f"ExecRefID {m.exec_ref_id} is not a live fill")
        if key is E.TRADE_CANCEL:
            fills = fills[:i] + fills[i + 1:]
        else:
            if m.last_qty <= 0 or m.last_px is None:
                return rej(RejectReason.BAD_FILL, "correction needs LastQty>0 and LastPx")
            f = fills[i]
            fills = fills[:i] + (Fill(f.key, m.last_qty, m.last_px, f.ref_ids | {m.exec_id}),) + fills[i + 1:]
            if sum(x.qty for x in fills) > order_qty:
                return rej(RejectReason.OVERFILL, "correction pushes CumQty above OrderQty")
    elif key in (E.REPLACED, E.RESTATED):
        if m.order_qty <= 0 or m.order_qty < s.cum_qty or (key is E.RESTATED and m.order_qty == s.cum_qty):
            return rej(RejectReason.BAD_ORDER_QTY, f"new OrderQty {m.order_qty} vs CumQty {s.cum_qty}")
        order_qty = m.order_qty
        if m.price is not None:
            price = m.price
        if key is E.REPLACED:
            cl, chain = m.cl_ord_id, chain + (m.cl_ord_id,)

    cum = sum(f.qty for f in fills)
    expected = expected_status(s.ord_status, key, cum, order_qty)
    if expected not in allowed:
        return rej(RejectReason.ILLEGAL_TRANSITION,
                   f"{key.name} in {s.ord_status.name} would give {expected.name}")
    if (m.exec_type is E.FILL and expected is not S.FILLED) or (m.exec_type is E.PARTIAL_FILL and expected is S.FILLED):
        return rej(RejectReason.ILLEGAL_TRANSITION, "FIX 4.2 ExecType 1/2 disagrees with the fill outcome")
    leaves = 0 if expected in TERMINAL else order_qty - cum
    avg = avg_px(fills)
    mismatch: tuple[RejectReason, str] | None = None
    if m.ord_status != expected:
        mismatch = (RejectReason.ORD_STATUS_MISMATCH, f"OrdStatus {m.ord_status.name} != expected {expected.name}")
    elif (m.order_qty, m.cum_qty, m.leaves_qty) != (order_qty, cum, leaves):
        mismatch = (RejectReason.QTY_MISMATCH,
                    f"(38,14,151)=({m.order_qty},{m.cum_qty},{m.leaves_qty}) != ({order_qty},{cum},{leaves})")
    elif abs(m.avg_px - avg) > AVG_PX_TOL:
        mismatch = (RejectReason.AVGPX_MISMATCH, f"AvgPx {m.avg_px} != {avg}")
    if mismatch is not None:
        reason = RejectReason.STATUS_MISMATCH if key is E.ORDER_STATUS else mismatch[0]
        return rej(reason, mismatch[1])

    new = replace(s, cl_ord_id=cl, chain=chain, order_qty=order_qty, limit_price=price, ord_status=expected,
                  cum_qty=cum, leaves_qty=leaves, avg_px=avg, fills=fills)
    return _finish(s, new, m, key, fill_deltas(s, new, m.exec_id))


def _finish(s: OrderState, new: OrderState, m: Message, key: str, deltas: tuple[FillDelta, ...]) -> Applied | Rejected:
    """Defence in depth: re-check every invariant on the candidate state before it is applied."""
    bad = check_invariants(new) + check_step(s, new, key)
    if bad:
        return Rejected(RejectReason.INVARIANT_VIOLATION, "; ".join(bad), s, m)
    return Applied(s, new, m, deltas)


def _cancel_reject(s: OrderState, m: OrderCancelReject) -> Applied | Rejected:
    if m.orig_cl_ord_id not in s.chain and m.cl_ord_id not in s.chain:
        return Rejected(RejectReason.WRONG_ORDER, "cancel reject for another order", s, m)
    expected = expected_status(s.ord_status, CANCEL_REJECT, s.cum_qty, s.order_qty)
    if m.ord_status != expected:
        return Rejected(RejectReason.ORD_STATUS_MISMATCH,
                        f"OrdStatus {m.ord_status.name} != expected {expected.name}", s, m)
    new = replace(s, ord_status=expected, leaves_qty=0 if expected in TERMINAL else s.order_qty - s.cum_qty)
    return _finish(s, new, m, CANCEL_REJECT, ())


class OrderStateMachine:
    """One order chain: state + ExecIDs already applied."""

    def __init__(self, order: Order) -> None:
        self._state = initial_state(order)
        self._seen: dict[str, Message] = {}

    @property
    def state(self) -> OrderState:
        return self._state

    @property
    def seen_keys(self) -> frozenset[str]:
        return frozenset(self._seen)

    def apply(self, m: Message) -> Result:
        key = dedupe_key(m)
        if key is not None:
            prior = self._seen.get(key)
            if prior is not None:
                return Duplicate(key, self._state, _same(prior, m))
        res = transition(self._state, m)
        if isinstance(res, Applied) and key is not None:
            self._state = res.after
            self._seen[key] = m
        elif isinstance(res, Applied):
            self._state = res.after
        return res


def dedupe_key(m: Message) -> str | None:
    """ExecID for execution reports; ``35=9:<request ClOrdID>`` for cancel rejects (each cancel/replace
    request has its own ClOrdID, so a resent reject is recognised); None for status answers (ExecType I),
    which change nothing and may legitimately repeat."""
    if isinstance(m, OrderCancelReject):
        return f"35=9:{m.cl_ord_id}"
    return None if m.exec_type is E.ORDER_STATUS else m.exec_id


def _same(a: Message, b: Message) -> bool:
    if isinstance(a, ExecutionReport) and isinstance(b, ExecutionReport):
        return replace(a, poss_dup=False) == replace(b, poss_dup=False)
    return a == b


class DuplicateClOrdID(ValueError):
    pass


def order_from_report(m: ExecutionReport) -> Order:
    """Order implied by a report's own fields (drop-copy rebuild without the command log)."""
    if m.price is None:
        return Order(m.cl_ord_id, m.instrument, m.side, m.order_qty, OrdType.MARKET, None, TimeInForce.DAY)
    return Order(m.cl_ord_id, m.instrument, m.side, m.order_qty, OrdType.LIMIT, m.price, TimeInForce.DAY)


class OrderBook:
    """All order chains; routes by ClOrdID, falling back to OrigClOrdID. ExecIDs de-duplicated book-wide.

    ``auto_create=True`` (drop-copy rebuild) creates a chain from the first New/Rejected report of an
    unknown ClOrdID."""

    def __init__(self, auto_create: bool = False) -> None:
        self.auto_create = auto_create
        self._machines: dict[str, OrderStateMachine] = {}
        self._route: dict[str, str] = {}
        self._exec_owner: dict[str, str] = {}

    def add(self, order: Order) -> OrderStateMachine:
        if order.cl_ord_id in self._route:
            raise DuplicateClOrdID(order.cl_ord_id)
        m = OrderStateMachine(order)
        self._machines[order.cl_ord_id] = m
        self._route[order.cl_ord_id] = order.cl_ord_id
        return m

    def get(self, cl_ord_id: str) -> OrderStateMachine | None:
        root = self._route.get(cl_ord_id)
        return None if root is None else self._machines[root]

    def machines(self) -> Mapping[str, OrderStateMachine]:
        return MappingProxyType(self._machines)

    def states(self) -> dict[str, OrderState]:
        return {k: m.state for k, m in self._machines.items()}

    def _route_msg(self, m: Message) -> OrderStateMachine | None:
        mach = self.get(m.cl_ord_id)
        if mach is None and m.orig_cl_ord_id is not None:
            mach = self.get(m.orig_cl_ord_id)
        return mach

    def apply(self, m: Message) -> Result:
        mach = self._route_msg(m)
        if mach is None and self.auto_create and isinstance(m, ExecutionReport) \
                and m.exec_type in (E.NEW, E.REJECTED) and m.orig_cl_ord_id is None and m.order_qty > 0:
            mach = self.add(order_from_report(m))
        if mach is None:
            return Rejected(RejectReason.UNKNOWN_ORDER, f"no order for {m.cl_ord_id}", None, m)
        key = dedupe_key(m)
        owner = None if key is None else self._exec_owner.get(key)
        if owner is not None and owner != mach.state.root_cl_ord_id:
            return Rejected(RejectReason.WRONG_ORDER, f"{key} belongs to order {owner}", mach.state, m)
        res = mach.apply(m)
        if isinstance(res, Applied):
            if key is not None:
                self._exec_owner[key] = res.after.root_cl_ord_id
            for c in res.after.chain:
                self._route.setdefault(c, res.after.root_cl_ord_id)
        return res
