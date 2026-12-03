"""Disconnect / restart recovery: every order in unknown state is status-queried before any new action.

Protocol (``recover``):
1. ``Oms.mark_unknown`` (on disconnect or restart) flags every non-terminal order unknown; while any
   order is unknown the Oms refuses all commands (``RecoveryPending``) but still processes inbound
   messages.
2. For each unknown order: OrderStatusRequest (logged ``status_query``) -> the venue's ExecType=I answer
   is run through the state machine. Match -> ``status_confirmed``.
3. Mismatch -> sequence-level gap fill (``SimVenue.resend_from(last received seq)``; ExecID de-dup
   makes the resend harmless), then a second status query. Match -> confirmed; else ``unresolved``
   (the order stays unknown, trading stays blocked, escalate). If no order needed it, the gap fill
   still runs at the end so messages for already-terminal orders (busts, corrections) are not lost.
4. Venue does not know the order (FIX OrdRejReason 5) and the OMS still has it PendingNew: the order
   never reached the venue -> resolved locally as Rejected (``recovery_resolved``). Never auto-resubmit:
   resubmission is a new strategy decision, so recovery cannot create a double order.

``SimSession`` wires one Oms to one SimVenue with a droppable link; ``drill`` runs the C6 scenarios
and ``query_before_action_violations`` audits the log for the C6 ordering rule.
"""
from __future__ import annotations

import random
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import Decimal

from src.oms.audit import AuditLog, AuditRecord
from src.oms.replay import Oms, SimVenue, fill_discrepancies, make_orders, restore, with_resends
from src.oms.state_machine import Applied
from src.oms.types import ExecType, ExecutionReport, Message, Order, OrdStatus

COMMAND_KINDS = frozenset({"new_order", "cancel_request", "replace_request"})
SCENARIOS = ("disconnect", "restart", "reject_storm", "dup_fill_storm")


@dataclass
class RecoveryReport:
    queried: list[str] = field(default_factory=list)
    confirmed: list[str] = field(default_factory=list)
    resynced: list[str] = field(default_factory=list)
    unknown_at_venue: list[str] = field(default_factory=list)
    unresolved: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.unresolved


def _local_reject(oms: Oms, root: str) -> ExecutionReport:
    s = oms.state(root)
    return ExecutionReport(exec_id=f"OMS-UNKNOWN-AT-VENUE-{s.cl_ord_id}", exec_type=ExecType.REJECTED,
                           ord_status=OrdStatus.REJECTED, cl_ord_id=s.cl_ord_id, instrument=s.instrument,
                           side=s.side, order_qty=s.order_qty, cum_qty=0, leaves_qty=0, avg_px=Decimal(0),
                           price=s.limit_price, text="unknown at venue after OrderStatusRequest")


def recover(oms: Oms, venue: SimVenue, received_seq: int, deliver: Callable[[Message], object] | None = None) -> RecoveryReport:
    """Resolve every unknown order (see module doc). ``received_seq`` = venue messages already received
    (gap-fill start). ``deliver`` overrides how a message reaches the Oms (default ``oms.on_report``)."""
    on = deliver or oms.on_report
    rep = RecoveryReport()
    gap_filled = False
    for root in sorted(oms.unknown):
        rep.queried.append(root)
        st = venue.status(oms.status_query(root))
        if st is None:
            if oms.state(root).ord_status is OrdStatus.PENDING_NEW and isinstance(on(_local_reject(oms, root)), Applied):
                oms.resolve(root, "unknown_at_venue")
                rep.unknown_at_venue.append(root)
            else:
                rep.unresolved.append(root)
            continue
        if isinstance(on(st), Applied):
            oms.confirm(root)
            rep.confirmed.append(root)
            continue
        if not gap_filled:
            for m in venue.resend_from(received_seq):
                on(m)
            gap_filled = True
        st = venue.status(oms.status_query(root))
        if st is not None and isinstance(on(st), Applied):
            oms.confirm(root)
            rep.resynced.append(root)
        else:
            rep.unresolved.append(root)
    if not gap_filled:  # messages for orders that were terminal (e.g. a bust) still need the gap fill
        for m in venue.resend_from(received_seq):
            on(m)
    return rep


def query_before_action_violations(records: Iterable[AuditRecord]) -> list[str]:
    """C6 audit: after each ``session_down`` no command may be logged until every unknown order was
    status-queried and confirmed/resolved, and no order is confirmed without a prior query."""
    out: list[str] = []
    pending: set[str] = set()
    queried: set[str] = set()
    for r in records:
        p = r.payload
        if r.kind == "session_down":
            pending |= set(p["unknown"])
            queried -= set(p["unknown"])
        elif r.kind == "status_query":
            queried.add(p.get("root", p["cl_ord_id"]))
        elif r.kind in ("status_confirmed", "recovery_resolved"):
            if p["cl_ord_id"] in pending and p["cl_ord_id"] not in queried:
                out.append(f"seq {r.seq}: {p['cl_ord_id']} resolved without a status query")
            pending.discard(p["cl_ord_id"])
        elif r.kind in COMMAND_KINDS and pending:
            out.append(f"seq {r.seq}: {r.kind} while {sorted(pending)} unknown")
    return out


class SimSession:
    """One Oms <-> one SimVenue over a link that can drop. Messages sent while down are lost on the
    wire (the venue keeps them for gap fill). ``received_seq`` is the persisted inbound sequence."""

    def __init__(self, oms: Oms | None = None, venue: SimVenue | None = None) -> None:
        self.oms = oms or Oms(AuditLog(clock=_counter()))
        self.venue = venue or SimVenue()
        self.connected = True
        self.received_seq = 0
        self.reports: list[RecoveryReport] = []

    def _pump(self, copies: int = 1) -> None:
        if not self.connected:  # lost on the wire; recovered later by gap fill from received_seq
            return
        new = self.venue.sent[self.received_seq:]
        for m in new:
            for _ in range(copies):
                self.oms.on_report(m)
        self.received_seq = len(self.venue.sent)

    def submit(self, order: Order, venue_action: str = "accept", copies: int = 1) -> None:
        """``venue_action``: accept | reject | lost (the NewOrderSingle never reaches the venue)."""
        self.oms.submit(order)
        if self.connected and venue_action != "lost":
            (self.venue.accept if venue_action == "accept" else self.venue.reject)(order)
        self._pump(copies)

    def venue_do(self, root: str, op: int, x: int, copies: int = 1) -> None:
        cl = self.venue.o(root).cl
        ops = self.venue.legal_ops(cl)
        if ops:
            self.venue.do(cl, ops[op % len(ops)], x)
        self._pump(copies)

    def disconnect(self, drain: bool = True) -> None:
        """Drop the link; ``drain=False`` loses whatever the venue sent since the last pump."""
        if drain:
            self._pump()
        self.connected = False

    def reconnect(self, reason: str = "disconnect") -> RecoveryReport:
        self.connected = True
        self.oms.mark_unknown(reason)
        rep = recover(self.oms, self.venue, self.received_seq)
        self.received_seq = len(self.venue.sent)
        self.reports.append(rep)
        return rep

    def restart(self) -> RecoveryReport:
        """OMS process dies and restarts from its audit log (link reconnects with it)."""
        assert self.oms.audit is not None
        self.oms = restore(self.oms.audit)
        return self.reconnect("restart")


def _counter():
    n = [0]

    def tick() -> int:
        n[0] += 1
        return n[0]
    return tick


@dataclass(frozen=True)
class DrillResult:
    scenario: str
    seed: int
    n_orders: int
    queried_before_action: bool
    violations: tuple[str, ...]
    status_queried: int
    unknown_orders: int
    lost_orders: int
    double_orders: int
    lost_fills: int
    double_fills: int
    positions_match: bool
    unresolved: int
    audit_ok: bool

    @property
    def passed(self) -> bool:
        return (self.queried_before_action and self.status_queried >= self.unknown_orders and self.lost_orders == 0
                and self.double_orders == 0 and self.lost_fills == 0 and self.double_fills == 0
                and self.positions_match and self.unresolved == 0 and self.audit_ok)


def evaluate(session: SimSession, scenario: str, seed: int) -> DrillResult:
    oms, venue = session.oms, session.venue
    assert oms.audit is not None
    recs = oms.audit.records()
    viol = query_before_action_violations(recs)
    unknown = sum(len(r.payload["unknown"]) for r in recs if r.kind == "session_down")
    queried = sum(1 for r in recs if r.kind == "status_query")
    mine, truth = oms.snapshot(), venue.truth()
    lost_orders = len(set(truth.orders) - set(mine.orders))
    lost_orders += sum(1 for k, v in mine.orders.items()
                       if (k in truth.orders and truth.orders[k] != v)
                       or (k not in truth.orders and v[0] != str(OrdStatus.REJECTED)))
    new_cmds = Counter(r.payload["order"]["cl_ord_id"] for r in recs if r.kind == "new_order")
    double_orders = sum(c - 1 for c in new_cmds.values()) + len(set(truth.orders) - set(new_cmds))
    dbl, lost = fill_discrepancies(oms, venue)
    return DrillResult(scenario, seed, len(new_cmds), not viol, tuple(viol), queried, unknown, lost_orders,
                       double_orders, lost, dbl, mine.money() == truth.money(),
                       sum(len(r.unresolved) for r in session.reports), oms.audit.verify().ok)


def drill(scenario: str, seed: int = 0, n_orders: int = 8, n_actions: int = 60) -> DrillResult:
    """Run one C6 scenario end to end and score it. Deterministic in ``seed``."""
    if scenario not in SCENARIOS:
        raise ValueError(f"scenario must be one of {SCENARIOS}")
    rng = random.Random(seed)
    s = SimSession()
    orders = make_orders(n_orders, seed)
    roots = [o.cl_ord_id for o in orders]

    def activity(n: int, copies: int = 1) -> None:
        for _ in range(n):
            live = [r for r in roots if s.venue.knows(r)]
            if live:
                s.venue_do(rng.choice(live), rng.randrange(1 << 16), rng.randrange(1 << 16), copies)

    def post_recovery_action() -> None:  # the first new action after recovery must succeed
        s.submit(Order(f"P{seed}-{len(s.oms.book.machines())}", "ES", orders[0].side, 1,
                       limit_price=Decimal(5000)))

    if scenario in ("disconnect", "restart"):
        half = n_orders // 2
        for o in orders[:half]:
            s.submit(o, "reject" if rng.random() < 0.15 else "accept")
        activity(n_actions // 2)
        s.submit(orders[half], "lost")                      # NewOrderSingle lost on the wire
        s.oms.submit(orders[half + 1])
        s.venue.accept(orders[half + 1])                    # venue got it, ...
        s.disconnect(drain=False)                           # ... but the ack is lost
        activity(n_actions // 2)                            # venue keeps trading while we are down
        rep = s.reconnect() if scenario == "disconnect" else s.restart()
        assert rep.ok, rep
        for o in orders[half + 2:]:
            s.submit(o)
        activity(n_actions // 4)
        post_recovery_action()
    elif scenario == "reject_storm":
        for k, o in enumerate(orders):
            if k == n_orders // 2:
                s.disconnect()
                s.reconnect()
            s.submit(o, "reject", copies=3)
        post_recovery_action()
    else:  # dup_fill_storm
        for o in orders:
            s.submit(o, copies=3)
        activity(n_actions // 2, copies=3)
        s.disconnect()
        activity(n_actions // 2)
        s.reconnect()
        for m in with_resends(s.venue.resend_from(0), seed, rate=1.0):  # full replay storm
            s.oms.on_report(m)
        post_recovery_action()
    s._pump()
    return evaluate(s, scenario, seed)
