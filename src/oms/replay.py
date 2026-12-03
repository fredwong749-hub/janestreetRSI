"""Event-sourced OMS engine, a venue simulator, and the replay / drop-copy rebuild paths.

- ``Oms``: OrderBook + PositionKeeper + AuditLog. Commands and every inbound message are logged
  before/after they take effect; positions move only through state-machine fill deltas.
- ``SimVenue``: an independent model of the exchange side (written without the OMS state machine)
  that emits legal ExecutionReports, answers OrderStatusRequests and keeps a drop copy.
- ``drive`` / ``random_session``: deterministic legal activity for fuzzing and drills.
- ``replay_records`` (full audit-log replay), ``rebuild_from_drop_copy``, ``rebuild_order``.
"""
from __future__ import annotations

import random
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal
from fractions import Fraction
from typing import Any

from src.oms.audit import AuditLog, AuditRecord, reconstruct_records
from src.oms.position_keeper import PositionKeeper
from src.oms.state_machine import Applied, Duplicate, OrderBook, OrderState, Rejected, Result
from src.oms.types import (
    TERMINAL, ExecType, ExecutionReport, Message, Order, OrderCancelReject, OrdStatus, OrdType, Side,
    message_from_dict,
)

E = ExecType
S = OrdStatus


class RecoveryPending(RuntimeError):
    """A command was attempted while some order's state is unknown (status query outstanding)."""


@dataclass(frozen=True)
class Snapshot:
    positions: dict[str, int]
    cash: dict[str, Decimal]
    orders: dict[str, tuple[str, int, int, int, str]]          # root -> (OrdStatus, qty, cum, leaves, avg_px)
    live_fills: dict[str, tuple[tuple[str, int, str], ...]]     # root -> ((exec key, qty, px), ...)

    def money(self) -> tuple[dict[str, int], dict[str, Decimal]]:
        return self.positions, self.cash


def _outcome(res: Result) -> tuple[str, str]:
    if isinstance(res, Applied):
        return "applied", ""
    if isinstance(res, Duplicate):
        return "duplicate", "" if res.identical else "conflicting_duplicate"
    return "rejected", f"{res.reason.value}: {res.detail}"


class Oms:
    def __init__(self, audit: AuditLog | None = None, multipliers: dict[str, Decimal] | None = None,
                 auto_create: bool = False) -> None:
        self.book = OrderBook(auto_create)
        self.positions = PositionKeeper(multipliers)
        self.audit = audit
        self._unknown: set[str] = set()

    # -- logging / guard -------------------------------------------------------------------
    def _log(self, kind: str, payload: dict[str, Any]) -> None:
        if self.audit is not None:
            self.audit.append(kind, payload)

    @property
    def unknown(self) -> frozenset[str]:
        return frozenset(self._unknown)

    @property
    def blocked(self) -> bool:
        return bool(self._unknown)

    def _guard(self) -> None:
        if self._unknown:
            raise RecoveryPending(f"status query outstanding for {sorted(self._unknown)}")

    def _live(self, cl_ord_id: str) -> OrderState:
        m = self.book.get(cl_ord_id)
        if m is None:
            raise KeyError(cl_ord_id)
        return m.state

    # -- commands ----------------------------------------------------------------------------
    def submit(self, order: Order) -> None:
        self._guard()
        self.book.add(order)
        self._log("new_order", {"order": order.to_dict()})

    def request_cancel(self, cl_ord_id: str) -> str:
        self._guard()
        st = self._live(cl_ord_id)
        self._log("cancel_request", {"cl_ord_id": st.cl_ord_id})
        return st.cl_ord_id

    def request_replace(self, cl_ord_id: str, new_cl_ord_id: str, qty: int, price: Decimal | None) -> str:
        self._guard()
        st = self._live(cl_ord_id)
        self._log("replace_request", {"cl_ord_id": st.cl_ord_id, "new_cl_ord_id": new_cl_ord_id, "qty": qty,
                                      "price": price})
        return st.cl_ord_id

    # -- recovery hooks (allowed while blocked) -----------------------------------------------
    def mark_unknown(self, reason: str) -> list[str]:
        """Connection lost / restart: every non-terminal order becomes unknown until status-queried."""
        ids = sorted(k for k, s in self.book.states().items() if not s.is_terminal)
        self._unknown |= set(ids)
        self._log("session_down", {"reason": reason, "unknown": ids})
        return ids

    def status_query(self, root: str) -> str:
        st = self._live(root)
        self._log("status_query", {"cl_ord_id": st.cl_ord_id, "root": st.root_cl_ord_id})
        return st.cl_ord_id

    def confirm(self, root: str) -> None:
        self._unknown.discard(root)
        self._log("status_confirmed", {"cl_ord_id": root})

    def resolve(self, root: str, resolution: str) -> None:
        self._unknown.discard(root)
        self._log("recovery_resolved", {"cl_ord_id": root, "resolution": resolution})

    # -- inbound -----------------------------------------------------------------------------
    def on_report(self, m: Message) -> Result:
        res = self.book.apply(m)
        outcome, reason = _outcome(res)
        self._log("report", {"message": m.to_dict(), "outcome": outcome, "reason": reason})
        if isinstance(res, Applied):
            for d in res.deltas:
                self.positions.apply(d)
        return res

    # -- views -------------------------------------------------------------------------------
    def state(self, cl_ord_id: str) -> OrderState:
        return self._live(cl_ord_id)

    def snapshot(self) -> Snapshot:
        states = self.book.states()
        return Snapshot(
            self.positions.positions(), self.positions.cash_by_instrument(),
            {k: s.summary() for k, s in sorted(states.items())},
            {k: tuple(sorted((f.key, f.qty, str(f.px)) for f in s.fills)) for k, s in sorted(states.items())},
        )


# ---------------------------------------------------------------------------------------------
# replay / rebuild


def replay_records(records: Iterable[AuditRecord], multipliers: dict[str, Decimal] | None = None) -> Oms:
    """Rebuild an Oms from an audit log (commands, reports, recovery markers) without re-logging."""
    oms = Oms(None, multipliers)
    for r in records:
        p = r.payload
        if r.kind == "new_order":
            oms.book.add(Order.from_dict(p["order"]))
        elif r.kind == "report":
            oms.on_report(message_from_dict(p["message"]))
        elif r.kind == "session_down":
            oms._unknown |= set(p["unknown"])
        elif r.kind in ("status_confirmed", "recovery_resolved"):
            oms._unknown.discard(p["cl_ord_id"])
    return oms


def restore(audit: AuditLog, multipliers: dict[str, Decimal] | None = None) -> Oms:
    """OMS restart: rebuild from the log and keep appending to the same log."""
    oms = replay_records(audit.records(), multipliers)
    oms.audit = audit
    return oms


def replay_messages(orders: Sequence[Order], messages: Iterable[Message], audit: AuditLog | None = None,
                    multipliers: dict[str, Decimal] | None = None) -> Oms:
    oms = Oms(audit, multipliers)
    for o in orders:
        oms.submit(o)
    for m in messages:
        oms.on_report(m)
    return oms


def rebuild_from_drop_copy(messages: Iterable[Message], multipliers: dict[str, Decimal] | None = None) -> Oms:
    """Positions/cash from the drop-copy stream alone (orders inferred from their first report)."""
    oms = Oms(None, multipliers, auto_create=True)
    for m in messages:
        oms.on_report(m)
    return oms


def rebuild_order(records: Iterable[AuditRecord], cl_ord_id: str) -> OrderState:
    """Full state of one order from only its own audit records."""
    oms = replay_records(reconstruct_records(records, cl_ord_id))
    return oms.state(cl_ord_id)


def fill_discrepancies(oms: Oms, venue: SimVenue) -> tuple[int, int]:
    """(double, lost): live fills the OMS holds that the venue does not / venue fills the OMS lacks."""
    mine = {(k, f) for k, fs in oms.snapshot().live_fills.items() for f in fs}
    truth = {(k, f) for k, fs in venue.truth().live_fills.items() for f in fs}
    dup_keys = sum(len(m.state.fills) - len({f.key for f in m.state.fills}) for m in oms.book.machines().values())
    return len(mine - truth) + dup_keys, len(truth - mine)


# ---------------------------------------------------------------------------------------------
# venue simulator

_AVG_Q = Decimal("1e-10")
_VCTX = Context(prec=60, rounding=ROUND_HALF_EVEN)

#: Deterministic answers of ``SimVenue.request_cancel`` / ``request_replace`` (INFRA-C-000005).
CANCEL_MODES: tuple[str, ...] = ("immediate", "pending", "reject", "late_partial_fill", "late_full_fill")


@dataclass
class _VOrder:
    root: str
    cl: str
    chain: list[str]
    instrument: str
    side: Side
    qty: int
    price: Decimal | None
    status: OrdStatus
    fills: dict[str, list[Any]] = field(default_factory=dict)   # key -> [qty, px, refs:set]
    pending: tuple[str, str | None, int | None, Decimal | None] | None = None
    log: list[Message] = field(default_factory=list)

    @property
    def cum(self) -> int:
        return sum(q for q, _, _ in self.fills.values())

    @property
    def avg(self) -> Decimal:
        cum = self.cum
        if cum == 0:
            return Decimal(0)
        fr = sum((Fraction(q) * Fraction(p) for q, p, _ in self.fills.values()), Fraction(0)) / cum
        return _VCTX.divide(Decimal(fr.numerator), Decimal(fr.denominator)).quantize(_AVG_Q, context=_VCTX)

    @property
    def done(self) -> bool:
        return self.status in TERMINAL


class SimVenue:
    """Exchange-side model. Every public action returns the message it sent (kept in ``sent`` and in
    ``drop_copy``: the simulated drop-copy session carries 35=8 and 35=9). Status answers are not copied."""

    def __init__(self, exec_prefix: str = "X", *, pending_new_ack: bool = False) -> None:
        self._prefix = exec_prefix
        self._n = 0
        # INFRA-C-000006: with ``pending_new_ack`` the venue sends the FIX 4.4 Pending New ack (35=8 150=A
        # 39=A) before its first answer to a new order (New or Rejected). The A acks take ExecIDs from their
        # own series (``<prefix>A<k>``) and do not advance the main counter, so removing them from a stream
        # gives back, byte for byte, the stream the venue sends with the flag off (the default).
        self.pending_new_ack = pending_new_ack
        self._n_a = 0
        self.orders: dict[str, _VOrder] = {}
        self._route: dict[str, str] = {}
        self.sent: list[Message] = []
        self.drop_copy: list[Message] = []
        # request-level API (INFRA-C-000005): requests for orders the exchange has not acknowledged yet
        # are queued until the New ack; requests it will not act on are listed in ``refused``.
        self._queued: dict[str, tuple[str, tuple[Any, ...]]] = {}
        self.refused: list[tuple[str, str, str]] = []  # (cl_ord_id, request, why)

    def _eid(self) -> str:
        self._n += 1
        return f"{self._prefix}{self._n}"

    def o(self, cl: str) -> _VOrder:
        return self.orders[self._route[cl]]

    def knows(self, cl: str) -> bool:
        return cl in self._route

    def _settle(self, o: _VOrder) -> None:
        """Re-derive the status after a quantity change (same precedence FIX uses)."""
        if o.status in (S.CANCELED, S.EXPIRED, S.REJECTED):
            return
        if o.cum == o.qty:
            o.status, o.pending = S.FILLED, None
        elif o.pending is not None:
            o.status = S.PENDING_CANCEL if o.pending[0] == "cancel" else S.PENDING_REPLACE
        else:
            o.status = S.NEW if o.cum == 0 else S.PARTIALLY_FILLED

    def _er(self, o: _VOrder, et: ExecType, *, cl: str | None = None, orig: str | None = None, last_qty: int = 0,
            last_px: Decimal | None = None, ref: str | None = None, record: bool = True, text: str = "",
            eid: str | None = None) -> ExecutionReport:
        leaves = 0 if o.status in TERMINAL else o.qty - o.cum
        r = ExecutionReport(exec_id=eid or (self._eid() if record else f"S{self._prefix}{self._n}"), exec_type=et,
                            ord_status=o.status, cl_ord_id=cl or o.cl, instrument=o.instrument, side=o.side,
                            order_qty=o.qty, cum_qty=o.cum, leaves_qty=leaves, avg_px=o.avg, last_qty=last_qty,
                            last_px=last_px, orig_cl_ord_id=orig, exec_ref_id=ref, price=o.price,
                            transact_time=self._n, text=text)
        if record:
            o.log.append(r)
            self.sent.append(r)
            self.drop_copy.append(r)
        return r

    # -- order entry ---------------------------------------------------------------------------
    def _pending_new(self, o: _VOrder, final: OrdStatus) -> None:
        """Emit the Pending New ack for ``o`` when the venue is configured to, then set its real status."""
        if self.pending_new_ack:
            o.status = S.PENDING_NEW
            self._n_a += 1
            self._er(o, E.PENDING_NEW, eid=f"{self._prefix}A{self._n_a}")
        o.status = final

    @property
    def n_pending_new_acks(self) -> int:
        """How many Pending New acks were sent (always 0 with the flag off)."""
        return self._n_a

    def accept(self, order: Order) -> ExecutionReport:
        o = _VOrder(order.cl_ord_id, order.cl_ord_id, [order.cl_ord_id], order.instrument, order.side, order.qty,
                    order.limit_price, S.NEW)
        self.orders[o.root] = o
        self._route[o.cl] = o.root
        self._pending_new(o, S.NEW)
        ack = self._er(o, E.NEW)
        queued = self._queued.pop(o.cl, None)
        if queued is not None:  # a cancel / replace that arrived before this ack is processed now
            getattr(self, queued[0])(o.cl, *queued[1])
        return ack

    def reject(self, order: Order, text: str = "venue reject") -> ExecutionReport:
        o = _VOrder(order.cl_ord_id, order.cl_ord_id, [order.cl_ord_id], order.instrument, order.side, order.qty,
                    order.limit_price, S.REJECTED)
        self.orders[o.root] = o
        self._route[o.cl] = o.root
        self._pending_new(o, S.REJECTED)
        if self._queued.pop(o.cl, None) is not None:
            self.refused.append((o.cl, "queued_request", "order rejected"))
        return self._er(o, E.REJECTED, text=text)

    # -- executions ----------------------------------------------------------------------------
    def fill(self, cl: str, qty: int, px: Decimal) -> ExecutionReport:
        o = self.o(cl)
        assert not o.done and o.status is not S.PENDING_NEW and 0 < qty <= o.qty - o.cum
        eid = self._eid()
        o.fills[eid] = [qty, px, {eid}]
        self._settle(o)
        return self._er(o, E.TRADE, last_qty=qty, last_px=px, eid=eid)

    def bust(self, cl: str, ref: str) -> ExecutionReport:
        o = self.o(cl)
        key = next(k for k, v in o.fills.items() if ref in v[2])
        del o.fills[key]
        self._settle(o)
        return self._er(o, E.TRADE_CANCEL, ref=ref)

    def correct(self, cl: str, ref: str, qty: int, px: Decimal) -> ExecutionReport:
        o = self.o(cl)
        key = next(k for k, v in o.fills.items() if ref in v[2])
        assert 0 < qty and o.cum - o.fills[key][0] + qty <= o.qty
        eid = self._eid()
        o.fills[key][0], o.fills[key][1] = qty, px
        o.fills[key][2].add(eid)
        self._settle(o)
        return self._er(o, E.TRADE_CORRECT, last_qty=qty, last_px=px, ref=ref, eid=eid)

    # -- cancel / replace ----------------------------------------------------------------------
    def pending_cancel(self, cl: str) -> ExecutionReport:
        o = self.o(cl)
        assert o.status in (S.NEW, S.PARTIALLY_FILLED)
        o.pending = ("cancel", None, None, None)
        self._settle(o)
        return self._er(o, E.PENDING_CANCEL)

    def cancel(self, cl: str) -> ExecutionReport:
        o = self.o(cl)
        assert not o.done
        o.status, o.pending = S.CANCELED, None
        return self._er(o, E.CANCELED)

    def expire(self, cl: str) -> ExecutionReport:
        o = self.o(cl)
        assert not o.done
        o.status, o.pending = S.EXPIRED, None
        return self._er(o, E.EXPIRED)

    def reject_cancel(self, cl: str, response_to: str = "1") -> OrderCancelReject:
        o = self.o(cl)
        req = o.pending[1] if (o.pending and o.pending[1]) else f"{o.cl}.cxl{self._eid()}"  # unique request id
        o.pending = None
        self._settle(o)
        m = OrderCancelReject(req, o.cl, o.status, response_to, "too late / refused")
        o.log.append(m)
        self.sent.append(m)
        self.drop_copy.append(m)
        return m

    def pending_replace(self, cl: str, new_cl: str, qty: int, px: Decimal | None) -> ExecutionReport:
        o = self.o(cl)
        assert o.status in (S.NEW, S.PARTIALLY_FILLED) and new_cl not in self._route
        o.pending = ("replace", new_cl, qty, px)
        self._settle(o)
        return self._er(o, E.PENDING_REPLACE, cl=new_cl, orig=o.cl)

    def replace(self, cl: str, new_cl: str | None = None, qty: int | None = None,
                px: Decimal | None = None) -> ExecutionReport:
        o = self.o(cl)
        if o.pending is not None and o.pending[0] == "replace":
            _, new_cl, qty, px = o.pending
        assert new_cl is not None and qty is not None and new_cl not in self._route
        assert o.status in (S.NEW, S.PARTIALLY_FILLED, S.PENDING_REPLACE) and qty >= max(o.cum, 1)
        orig = o.cl
        o.cl, o.qty, o.pending = new_cl, qty, None
        if px is not None:
            o.price = px
        o.chain.append(new_cl)
        self._route[new_cl] = o.root
        self._settle(o)
        return self._er(o, E.REPLACED, orig=orig)

    def restate(self, cl: str, qty: int) -> ExecutionReport:
        o = self.o(cl)
        assert o.status in (S.NEW, S.PARTIALLY_FILLED) and qty > o.cum
        o.qty = qty
        return self._er(o, E.RESTATED)

    # -- request-level cancel / replace (INFRA-C-000005) ---------------------------------------
    # What an OMS sends is a REQUEST; which acks / rejects come back is the exchange's choice. ``mode``
    # picks a deterministic answer so every path of the state machine's pending edges can be driven,
    # including the race where a fill lands after the request was sent. None of the primitives above
    # change, so ``random_session`` / ``drive`` streams stay byte-identical.

    def _race_px(self, o: _VOrder) -> Decimal:
        return o.price if o.price is not None else (Decimal(5000) if o.instrument.startswith("ES") else Decimal(20))

    def _late_fill(self, o: _VOrder, partial: bool) -> ExecutionReport:
        leaves = o.qty - o.cum
        q = max(1, leaves // 2) if partial and leaves > 1 else leaves
        return self.fill(o.cl, q, self._race_px(o))

    def request_cancel(self, cl: str, mode: str = "immediate") -> list[Message]:
        """OrderCancelRequest for the chain ``cl`` belongs to. Answers by ``mode``:

        ``immediate``          Canceled (4)
        ``pending``            PendingCancel (6), Canceled (4)
        ``reject``             PendingCancel (6), 35=9 (too late / refused; the order keeps working)
        ``late_partial_fill``  PendingCancel (6), a partial fill (F) on the old order, Canceled (4) with CumQty > 0
        ``late_full_fill``     PendingCancel (6), a fill (F) that completes the order, 35=9 with OrdStatus Filled

        An unknown ClOrdID (the New ack is still on the wire) queues the request until :meth:`accept`.
        A finished order answers 35=9. A cancel while another request is pending coalesces into one
        Canceled (the earlier request's answer); in ``reject`` mode it is refused (listed in ``refused``)."""
        if mode not in CANCEL_MODES:
            raise ValueError(f"unknown cancel mode {mode!r}")
        if not self.knows(cl):
            self._queued[cl] = ("request_cancel", (mode,))
            return []
        o = self.o(cl)
        start = len(self.sent)
        if o.done:
            self.reject_cancel(o.cl)
        elif o.pending is not None:
            if mode == "reject":
                self.refused.append((o.cl, "cancel", "request already pending"))
            else:
                self.cancel(o.cl)
        elif mode == "immediate":
            self.cancel(o.cl)
        else:
            self.pending_cancel(o.cl)
            if mode == "pending":
                self.cancel(o.cl)
            elif mode == "reject":
                self.reject_cancel(o.cl)
            else:
                self._late_fill(o, partial=(mode == "late_partial_fill"))
                if o.done:
                    self.reject_cancel(o.cl)  # filled before the cancel was processed: 35=9, OrdStatus Filled
                else:
                    self.cancel(o.cl)
        return self.sent[start:]

    def request_replace(self, cl: str, new_cl: str, qty: int, px: Decimal | None, mode: str = "immediate") -> list[Message]:
        """OrderCancelReplaceRequest: new OrderQty ``qty`` and (limit orders) price ``px`` under ``new_cl``.

        ``immediate``          Replaced (5)
        ``pending``            PendingReplace (E), Replaced (5)
        ``reject``             PendingReplace (E), 35=9 (CxlRejResponseTo 2; the order keeps working)
        ``late_partial_fill``  PendingReplace (E), a partial fill (F) on the old order, then Replaced (5) if the
                               requested qty still covers CumQty, else 35=9
        ``late_full_fill``     PendingReplace (E), a fill (F) that completes the order, 35=9 with OrdStatus Filled

        Unknown ClOrdID: queued until the New ack. Finished order, duplicate new ClOrdID or a qty below
        what is already filled: 35=9 at once. A replace while a request is pending is refused (no message)."""
        if mode not in CANCEL_MODES:
            raise ValueError(f"unknown replace mode {mode!r}")
        if not self.knows(cl):
            self._queued[cl] = ("request_replace", (new_cl, qty, px, mode))
            return []
        o = self.o(cl)
        start = len(self.sent)
        if o.done or new_cl in self._route or qty < max(o.cum, 1):
            self.reject_cancel(o.cl, "2")
        elif o.pending is not None:
            self.refused.append((o.cl, "replace", "request already pending"))
        elif mode == "immediate":
            self.replace(o.cl, new_cl, qty, px)
        else:
            self.pending_replace(o.cl, new_cl, qty, px)
            if mode == "pending":
                self.replace(o.cl)
            elif mode == "reject":
                self.reject_cancel(o.cl, "2")
            else:
                self._late_fill(o, partial=(mode == "late_partial_fill"))
                if o.done or qty < max(o.cum, 1):
                    self.reject_cancel(o.cl, "2")  # too late, or the requested qty no longer covers CumQty
                else:
                    self.replace(o.cl)
        return self.sent[start:]

    # -- status / resend ---------------------------------------------------------------------
    def status(self, cl: str) -> ExecutionReport | None:
        """OrderStatusRequest answer (ExecType I); None = unknown order (FIX OrdRejReason 5)."""
        if not self.knows(cl):
            return None
        return self._er(self.o(cl), E.ORDER_STATUS, record=False)

    def resend_from(self, seq: int) -> list[Message]:
        """FIX ResendRequest/gap fill: every message sent with sequence index >= ``seq`` (PossDup=Y)."""
        return [replace(m, poss_dup=True) if isinstance(m, ExecutionReport) else m for m in self.sent[seq:]]

    def truth(self) -> Snapshot:
        pos: dict[str, int] = {}
        cash: dict[str, Decimal] = {}
        orders, fills = {}, {}
        for k, o in sorted(self.orders.items()):
            leaves = 0 if o.status in TERMINAL else o.qty - o.cum
            orders[k] = (str(o.status), o.qty, o.cum, leaves, str(o.avg))
            fills[k] = tuple(sorted((key, q, str(p)) for key, (q, p, _) in o.fills.items()))
            for q, p, _ in o.fills.values():
                sq = q * o.side.sign
                pos[o.instrument] = pos.get(o.instrument, 0) + sq
                cash[o.instrument] = cash.get(o.instrument, Decimal(0)) - Decimal(sq) * p
        return Snapshot({k: v for k, v in sorted(pos.items()) if v}, {k: v for k, v in sorted(cash.items()) if v},
                        orders, fills)

    # -- random legal activity ---------------------------------------------------------------
    def legal_ops(self, cl: str) -> list[str]:
        o = self.o(cl)
        ops: list[str] = []
        st = o.status
        if st in (S.NEW, S.PARTIALLY_FILLED):
            ops += ["fill", "pending_cancel", "cancel", "pending_replace", "replace", "expire", "restate",
                    "reject_cancel"]
        elif st is S.PENDING_CANCEL:
            ops += ["fill", "cancel", "expire", "reject_cancel"]
        elif st is S.PENDING_REPLACE:
            ops += ["fill", "cancel", "expire", "reject_replace"]
            if o.pending is not None and (o.pending[2] or 0) >= max(o.cum, 1):
                ops.append("replace")  # a pending replace below CumQty can only be refused
        elif st is S.FILLED:
            ops += ["reject_cancel"]
        if o.fills:
            ops += ["bust", "correct"]
        return ops

    def do(self, cl: str, op: str, x: int) -> Message:
        """Run legal op ``op`` on order ``cl`` with parameter seed ``x`` (any int)."""
        o = self.o(cl)
        tick = Decimal("0.25") if o.instrument.startswith("ES") else Decimal("0.05")
        base = Decimal(5000) if o.instrument.startswith("ES") else Decimal(20)
        px = base + tick * (x % 41 - 20)
        if op == "fill":
            return self.fill(cl, 1 + x % (o.qty - o.cum), px)
        if op in ("bust", "correct"):
            keys = list(o.fills)
            refs = sorted(o.fills[keys[x % len(keys)]][2])
            ref = refs[x % len(refs)]
            if op == "bust":
                return self.bust(cl, ref)
            fq = o.fills[keys[x % len(keys)]][0]
            room = o.qty - o.cum + fq
            return self.correct(cl, ref, 1 + (x // 7) % room, px)
        if op in ("replace", "pending_replace"):
            # ClOrdIDs are unique per request (FIX); A acks are not counted so the flag cannot move an id
            new_cl = f"{o.root}.r{len(self.sent) - self._n_a}"
            qty = max(o.cum, 1) + x % 15
            if o.price is None:
                px = None  # market orders carry no price
            if op == "replace":
                return self.replace(cl, None if o.pending else new_cl, None if o.pending else qty, px)
            return self.pending_replace(cl, new_cl, qty, px)
        if op == "restate":
            return self.restate(cl, o.cum + 1 + x % 15)
        if op == "reject_replace":
            return self.reject_cancel(cl, "2")
        return getattr(self, op)(cl)


def drive(venue: SimVenue, orders: Sequence[Order], actions: Iterable[tuple[int, int, int]],
          reject_every: int = 0) -> list[Message]:
    """Deterministic legal activity: each order is acked (or rejected when ``reject_every`` divides its
    index+1), then each action ``(i, op, x)`` runs legal op ``op % n`` on order ``i % n``.
    Returns the messages in send order."""
    start = len(venue.sent)
    for k, od in enumerate(orders):
        if reject_every and (k + 1) % reject_every == 0:
            venue.reject(od)
        else:
            venue.accept(od)
    roots = [od.cl_ord_id for od in orders]
    for i, op, x in actions:
        if not roots:
            break
        cl = venue.o(roots[i % len(roots)]).cl
        ops = venue.legal_ops(cl)
        if ops:
            venue.do(cl, ops[op % len(ops)], x)
    return venue.sent[start:]


def make_orders(n: int, seed: int = 0, prefix: str = "C") -> list[Order]:
    rng = random.Random(seed)
    out = []
    for k in range(n):
        inst = rng.choice(["ES", "VX"])
        px = Decimal(5000) if inst == "ES" else Decimal(20)
        mkt = rng.random() < 0.2
        out.append(Order(f"{prefix}{k}", inst, rng.choice([Side.BUY, Side.SELL]), rng.randint(1, 30),
                         OrdType.MARKET if mkt else OrdType.LIMIT, None if mkt else px))
    return out


def random_session(seed: int, n_orders: int = 6, n_actions: int = 80, reject_every: int = 0, *,
                   pending_new_ack: bool = False) -> tuple[list[Order], SimVenue, list[Message]]:
    """A seeded legal session: (orders, venue, messages in send order). ``pending_new_ack`` configures the
    venue to send the Pending New ack (A) before each New / Rejected ack; the other messages are unchanged."""
    rng = random.Random(seed)
    orders = make_orders(n_orders, seed)
    venue = SimVenue(pending_new_ack=pending_new_ack)
    actions = [(rng.randrange(1 << 16), rng.randrange(1 << 16), rng.randrange(1 << 16)) for _ in range(n_actions)]
    msgs = drive(venue, orders, actions, reject_every)
    return orders, venue, msgs


def with_resends(messages: Sequence[Message], seed: int, rate: float = 0.3) -> list[Message]:
    """Inject duplicate ExecutionReports (PossDup=Y, same ExecID) at random later points."""
    rng = random.Random(seed)
    out: list[Message] = []
    pending: list[ExecutionReport] = []
    for m in messages:
        out.append(m)
        if isinstance(m, ExecutionReport) and rng.random() < rate:
            pending.append(replace(m, poss_dup=True))
        while pending and rng.random() < 0.5:
            out.append(pending.pop(rng.randrange(len(pending))))
    out += pending
    return out
