"""C12: one expect test per edge of the OrdStatus transition table, every non-edge rejected, and an
expect test for every RejectReason the state machine can return."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal

import pytest

import src.oms.state_machine as sm
from src.oms.replay import SimVenue
from src.oms.state_machine import (
    CANCEL_REJECT, TRANSITIONS, Applied, Duplicate, DuplicateClOrdID, OrderBook, OrderStateMachine, Rejected,
    RejectReason, check_invariants, check_step, transition, transition_triples,
)
from src.oms.types import (
    ExecType, ExecutionReport, Message, Order, OrderCancelReject, OrdStatus, OrdType, Side,
)

E, S = ExecType, OrdStatus
PX = Decimal("5000.25")
P2 = Decimal("4999.75")
ORDER = Order("A", "ES", Side.BUY, 10, OrdType.LIMIT, PX)


def ok(m: OrderStateMachine, msg: Message) -> Applied:
    r = m.apply(msg)
    assert isinstance(r, Applied), r
    return r


def setup(status: OrdStatus, fills: tuple[int, ...] = (), pr_qty: int = 8) -> tuple[SimVenue, OrderStateMachine]:
    """A venue and a machine both in ``status`` with the given live fills."""
    v, m = SimVenue(), OrderStateMachine(ORDER)
    if status is S.PENDING_NEW:
        return v, m
    if status is S.REJECTED:
        ok(m, v.reject(ORDER))
        return v, m
    ok(m, v.accept(ORDER))
    for q in fills:
        ok(m, v.fill("A", q, PX))
    if status is S.PENDING_CANCEL:
        ok(m, v.pending_cancel("A"))
    elif status is S.PENDING_REPLACE:
        ok(m, v.pending_replace("A", "A2", pr_qty, P2))
    elif status is S.CANCELED:
        ok(m, v.cancel("A"))
    elif status is S.EXPIRED:
        ok(m, v.expire("A"))
    assert m.state.ord_status is status
    return v, m


def ref(v: SimVenue, i: int = 0) -> str:
    return list(v.o("A").fills)[i]


def manual_status(m: OrderStateMachine) -> ExecutionReport:
    s = m.state
    return ExecutionReport("S1", E.ORDER_STATUS, s.ord_status, s.cl_ord_id, s.instrument, s.side, s.order_qty,
                           s.cum_qty, s.leaves_qty, s.avg_px)


def pn_ack(m: OrderStateMachine) -> ExecutionReport:
    """FIX 4.4 ExecType=A / OrdStatus=A acknowledgement of a still-pending new order."""
    s = m.state
    return ExecutionReport("PN1", E.PENDING_NEW, S.PENDING_NEW, s.cl_ord_id, s.instrument, s.side, s.order_qty,
                           s.cum_qty, s.leaves_qty, s.avg_px)


def cxl_rej(m: OrderStateMachine, status: OrdStatus) -> OrderCancelReject:
    return OrderCancelReject("A.cxl", m.state.cl_ord_id, status)


Act = Callable[[SimVenue, OrderStateMachine], Message]
CR = CANCEL_REJECT

# (from, event, to) -> (fills to set up, action producing the message)
CASES: dict[tuple[OrdStatus, str, OrdStatus], tuple[tuple[int, ...], Act]] = {
    (S.PENDING_NEW, E.PENDING_NEW, S.PENDING_NEW): ((), lambda v, m: pn_ack(m)),
    (S.PENDING_NEW, E.NEW, S.NEW): ((), lambda v, m: v.accept(ORDER)),
    (S.PENDING_NEW, E.REJECTED, S.REJECTED): ((), lambda v, m: v.reject(ORDER)),
    (S.PENDING_NEW, E.ORDER_STATUS, S.PENDING_NEW): ((), lambda v, m: manual_status(m)),
    (S.PENDING_NEW, CR, S.PENDING_NEW): ((), lambda v, m: cxl_rej(m, S.PENDING_NEW)),

    (S.NEW, E.TRADE, S.PARTIALLY_FILLED): ((), lambda v, m: v.fill("A", 3, PX)),
    (S.NEW, E.TRADE, S.FILLED): ((), lambda v, m: v.fill("A", 10, PX)),
    (S.NEW, E.PENDING_CANCEL, S.PENDING_CANCEL): ((), lambda v, m: v.pending_cancel("A")),
    (S.NEW, E.PENDING_REPLACE, S.PENDING_REPLACE): ((), lambda v, m: v.pending_replace("A", "A2", 8, P2)),
    (S.NEW, E.CANCELED, S.CANCELED): ((), lambda v, m: v.cancel("A")),
    (S.NEW, E.REPLACED, S.NEW): ((), lambda v, m: v.replace("A", "A2", 8, P2)),
    (S.NEW, E.EXPIRED, S.EXPIRED): ((), lambda v, m: v.expire("A")),
    (S.NEW, E.RESTATED, S.NEW): ((), lambda v, m: v.restate("A", 12)),
    (S.NEW, E.ORDER_STATUS, S.NEW): ((), lambda v, m: v.status("A")),
    (S.NEW, CR, S.NEW): ((), lambda v, m: v.reject_cancel("A")),

    (S.PARTIALLY_FILLED, E.TRADE, S.PARTIALLY_FILLED): ((3,), lambda v, m: v.fill("A", 2, P2)),
    (S.PARTIALLY_FILLED, E.TRADE, S.FILLED): ((3,), lambda v, m: v.fill("A", 7, P2)),
    (S.PARTIALLY_FILLED, E.PENDING_CANCEL, S.PENDING_CANCEL): ((3,), lambda v, m: v.pending_cancel("A")),
    (S.PARTIALLY_FILLED, E.PENDING_REPLACE, S.PENDING_REPLACE):
        ((3,), lambda v, m: v.pending_replace("A", "A2", 8, P2)),
    (S.PARTIALLY_FILLED, E.CANCELED, S.CANCELED): ((3,), lambda v, m: v.cancel("A")),
    (S.PARTIALLY_FILLED, E.REPLACED, S.PARTIALLY_FILLED): ((3,), lambda v, m: v.replace("A", "A2", 8, P2)),
    (S.PARTIALLY_FILLED, E.REPLACED, S.FILLED): ((3,), lambda v, m: v.replace("A", "A2", 3, P2)),
    (S.PARTIALLY_FILLED, E.EXPIRED, S.EXPIRED): ((3,), lambda v, m: v.expire("A")),
    (S.PARTIALLY_FILLED, E.RESTATED, S.PARTIALLY_FILLED): ((3,), lambda v, m: v.restate("A", 12)),
    (S.PARTIALLY_FILLED, E.TRADE_CORRECT, S.PARTIALLY_FILLED):
        ((3,), lambda v, m: v.correct("A", ref(v), 4, P2)),
    (S.PARTIALLY_FILLED, E.TRADE_CORRECT, S.FILLED): ((3,), lambda v, m: v.correct("A", ref(v), 10, P2)),
    (S.PARTIALLY_FILLED, E.TRADE_CANCEL, S.NEW): ((3,), lambda v, m: v.bust("A", ref(v))),
    (S.PARTIALLY_FILLED, E.TRADE_CANCEL, S.PARTIALLY_FILLED): ((3, 2), lambda v, m: v.bust("A", ref(v))),
    (S.PARTIALLY_FILLED, E.ORDER_STATUS, S.PARTIALLY_FILLED): ((3,), lambda v, m: v.status("A")),
    (S.PARTIALLY_FILLED, CR, S.PARTIALLY_FILLED): ((3,), lambda v, m: v.reject_cancel("A")),

    (S.FILLED, E.TRADE_CORRECT, S.PARTIALLY_FILLED): ((10,), lambda v, m: v.correct("A", ref(v), 5, PX)),
    (S.FILLED, E.TRADE_CORRECT, S.FILLED): ((10,), lambda v, m: v.correct("A", ref(v), 10, P2)),
    (S.FILLED, E.TRADE_CANCEL, S.NEW): ((10,), lambda v, m: v.bust("A", ref(v))),
    (S.FILLED, E.TRADE_CANCEL, S.PARTIALLY_FILLED): ((4, 6), lambda v, m: v.bust("A", ref(v, 1))),
    (S.FILLED, E.ORDER_STATUS, S.FILLED): ((10,), lambda v, m: v.status("A")),
    (S.FILLED, CR, S.FILLED): ((10,), lambda v, m: v.reject_cancel("A")),

    (S.PENDING_CANCEL, E.TRADE, S.PENDING_CANCEL): ((3,), lambda v, m: v.fill("A", 2, PX)),
    (S.PENDING_CANCEL, E.TRADE, S.FILLED): ((3,), lambda v, m: v.fill("A", 7, PX)),
    (S.PENDING_CANCEL, E.CANCELED, S.CANCELED): ((3,), lambda v, m: v.cancel("A")),
    (S.PENDING_CANCEL, E.EXPIRED, S.EXPIRED): ((3,), lambda v, m: v.expire("A")),
    (S.PENDING_CANCEL, E.TRADE_CORRECT, S.PENDING_CANCEL): ((3,), lambda v, m: v.correct("A", ref(v), 4, PX)),
    (S.PENDING_CANCEL, E.TRADE_CORRECT, S.FILLED): ((3,), lambda v, m: v.correct("A", ref(v), 10, PX)),
    (S.PENDING_CANCEL, E.TRADE_CANCEL, S.PENDING_CANCEL): ((3,), lambda v, m: v.bust("A", ref(v))),
    (S.PENDING_CANCEL, E.ORDER_STATUS, S.PENDING_CANCEL): ((3,), lambda v, m: v.status("A")),
    (S.PENDING_CANCEL, CR, S.NEW): ((), lambda v, m: v.reject_cancel("A")),
    (S.PENDING_CANCEL, CR, S.PARTIALLY_FILLED): ((3,), lambda v, m: v.reject_cancel("A")),

    (S.PENDING_REPLACE, E.TRADE, S.PENDING_REPLACE): ((3,), lambda v, m: v.fill("A", 2, PX)),
    (S.PENDING_REPLACE, E.TRADE, S.FILLED): ((3,), lambda v, m: v.fill("A", 7, PX)),
    (S.PENDING_REPLACE, E.REPLACED, S.NEW): ((), lambda v, m: v.replace("A")),
    (S.PENDING_REPLACE, E.REPLACED, S.PARTIALLY_FILLED): ((3,), lambda v, m: v.replace("A")),
    (S.PENDING_REPLACE, E.CANCELED, S.CANCELED): ((3,), lambda v, m: v.cancel("A")),
    (S.PENDING_REPLACE, E.EXPIRED, S.EXPIRED): ((3,), lambda v, m: v.expire("A")),
    (S.PENDING_REPLACE, E.TRADE_CORRECT, S.PENDING_REPLACE): ((3,), lambda v, m: v.correct("A", ref(v), 4, PX)),
    (S.PENDING_REPLACE, E.TRADE_CORRECT, S.FILLED): ((3,), lambda v, m: v.correct("A", ref(v), 10, PX)),
    (S.PENDING_REPLACE, E.TRADE_CANCEL, S.PENDING_REPLACE): ((3,), lambda v, m: v.bust("A", ref(v))),
    (S.PENDING_REPLACE, E.ORDER_STATUS, S.PENDING_REPLACE): ((3,), lambda v, m: v.status("A")),
    (S.PENDING_REPLACE, CR, S.NEW): ((), lambda v, m: v.reject_cancel("A", "2")),
    (S.PENDING_REPLACE, CR, S.PARTIALLY_FILLED): ((3,), lambda v, m: v.reject_cancel("A", "2")),

    (S.CANCELED, E.TRADE_CORRECT, S.CANCELED): ((3,), lambda v, m: v.correct("A", ref(v), 4, PX)),
    (S.CANCELED, E.TRADE_CANCEL, S.CANCELED): ((3,), lambda v, m: v.bust("A", ref(v))),
    (S.CANCELED, E.ORDER_STATUS, S.CANCELED): ((3,), lambda v, m: v.status("A")),
    (S.CANCELED, CR, S.CANCELED): ((3,), lambda v, m: v.reject_cancel("A")),

    (S.EXPIRED, E.TRADE_CORRECT, S.EXPIRED): ((3,), lambda v, m: v.correct("A", ref(v), 4, PX)),
    (S.EXPIRED, E.TRADE_CANCEL, S.EXPIRED): ((3,), lambda v, m: v.bust("A", ref(v))),
    (S.EXPIRED, E.ORDER_STATUS, S.EXPIRED): ((3,), lambda v, m: v.status("A")),
    (S.EXPIRED, CR, S.EXPIRED): ((3,), lambda v, m: v.reject_cancel("A")),

    (S.REJECTED, E.ORDER_STATUS, S.REJECTED): ((), lambda v, m: v.status("A")),
    (S.REJECTED, CR, S.REJECTED): ((), lambda v, m: v.reject_cancel("A")),
}
# PENDING_REPLACE -> REPLACED -> FILLED needs a pending replace whose qty equals CumQty
PR_FILLED = (S.PENDING_REPLACE, E.REPLACED, S.FILLED)


def test_every_table_edge_has_an_expect_case() -> None:
    assert set(CASES) | {PR_FILLED} == set(transition_triples())
    assert len(transition_triples()) == len(CASES) + 1


@pytest.mark.parametrize("edge", sorted(CASES, key=str), ids=lambda e: f"{e[0].name}-{getattr(e[1], 'name', e[1])}-{e[2].name}")
def test_transition_expect(edge: tuple[OrdStatus, str, OrdStatus]) -> None:
    frm, key, to = edge
    fills, act = CASES[edge]
    v, m = setup(frm, fills)
    msg = act(v, m)
    if isinstance(msg, ExecutionReport) and key != CR:
        assert sm.normalize(msg.exec_type) == key
    r = ok(m, msg)
    assert (r.before.ord_status, r.after.ord_status) == (frm, to)
    assert check_invariants(r.after) == []
    if isinstance(msg, ExecutionReport):
        assert (msg.ord_status, msg.cum_qty, msg.leaves_qty) == (to, r.after.cum_qty, r.after.leaves_qty)


def test_transition_expect_pending_replace_to_filled() -> None:
    v, m = setup(S.PENDING_REPLACE, (3,), pr_qty=3)
    r = ok(m, v.replace("A"))
    assert (r.after.ord_status, r.after.order_qty, r.after.leaves_qty, r.after.cl_ord_id) == (S.FILLED, 3, 0, "A2")


STATES_WITH_FILLS = {S.PENDING_NEW: (), S.NEW: (), S.PARTIALLY_FILLED: (3,), S.FILLED: (10,),
                     S.PENDING_CANCEL: (3,), S.PENDING_REPLACE: (3,), S.CANCELED: (3,), S.EXPIRED: (3,),
                     S.REJECTED: ()}
NON_EDGES = [(s, e) for s in STATES_WITH_FILLS for e in ExecType if sm.normalize(e) not in TRANSITIONS[s]
             and not (e in (E.PARTIAL_FILL, E.FILL) and E.TRADE in TRANSITIONS[s])]


@pytest.mark.parametrize("pair", NON_EDGES, ids=lambda p: f"{p[0].name}-{p[1].name}")
def test_non_edge_rejected_state_unchanged(pair: tuple[OrdStatus, ExecType]) -> None:
    st, et = pair
    v, m = setup(st, STATES_WITH_FILLS[st])
    s = m.state
    repl = et in (E.REPLACED, E.PENDING_REPLACE)
    msg = ExecutionReport("BAD1", et, st, "Z" if repl else s.cl_ord_id, "ES", Side.BUY, s.order_qty, s.cum_qty,
                          s.leaves_qty, s.avg_px, last_qty=1, last_px=PX, orig_cl_ord_id=s.cl_ord_id if repl else None,
                          exec_ref_id=s.fills[0].key if s.fills else None)
    r = m.apply(msg)
    assert isinstance(r, Rejected) and r.reason is RejectReason.ILLEGAL_TRANSITION, r
    assert m.state == s and "BAD1" not in m.seen_keys


def test_unreachable_status_has_no_edges() -> None:
    s = replace(setup(S.NEW)[1].state, ord_status=S.DONE_FOR_DAY)
    msg = ExecutionReport("Q", E.ORDER_STATUS, S.DONE_FOR_DAY, "A", "ES", Side.BUY, 10, 0, 10, Decimal(0))
    r = transition(s, msg)
    assert isinstance(r, Rejected) and r.reason is RejectReason.ILLEGAL_TRANSITION
    assert "unreachable status DONE_FOR_DAY" in check_invariants(s)


# ---------------------------------------------------------------------------- reasons

def fill_msg(m: OrderStateMachine, eid: str = "F1", q: int = 3, px: Decimal | None = PX, **kw) -> ExecutionReport:
    s = m.state
    cum = s.cum_qty + q
    base = dict(exec_id=eid, exec_type=E.TRADE, ord_status=S.FILLED if cum == s.order_qty else S.PARTIALLY_FILLED,
                cl_ord_id=s.cl_ord_id, instrument="ES", side=Side.BUY, order_qty=s.order_qty, cum_qty=cum,
                leaves_qty=s.order_qty - cum, avg_px=PX if px is not None else Decimal(0), last_qty=q, last_px=px)
    base.update(kw)
    return ExecutionReport(**base)


def rejected(m: OrderStateMachine, msg: Message, reason: RejectReason) -> Rejected:
    before = m.state
    r = m.apply(msg)
    assert isinstance(r, Rejected) and r.reason is reason, r
    assert m.state == before
    return r


def test_reason_wrong_order() -> None:
    v, m = setup(S.NEW)
    rejected(m, fill_msg(m, instrument="VX"), RejectReason.WRONG_ORDER)
    rejected(m, fill_msg(m, side=Side.SELL), RejectReason.WRONG_ORDER)
    rejected(m, fill_msg(m, cl_ord_id="OTHER"), RejectReason.WRONG_ORDER)
    rep = ExecutionReport("R1", E.REPLACED, S.NEW, "A", "ES", Side.BUY, 8, 0, 8, Decimal(0), orig_cl_ord_id="A")
    rejected(m, rep, RejectReason.WRONG_ORDER)  # new ClOrdID reuses an id of the chain
    rejected(m, replace(rep, cl_ord_id="A9", orig_cl_ord_id="Q"), RejectReason.WRONG_ORDER)
    rejected(m, OrderCancelReject("x", "nobody", S.NEW), RejectReason.WRONG_ORDER)


def test_reason_ord_status_and_qty_and_avgpx_mismatch() -> None:
    v, m = setup(S.NEW)
    rejected(m, fill_msg(m, ord_status=S.FILLED), RejectReason.ORD_STATUS_MISMATCH)
    rejected(m, fill_msg(m, cum_qty=4), RejectReason.QTY_MISMATCH)
    rejected(m, fill_msg(m, leaves_qty=6), RejectReason.QTY_MISMATCH)
    rejected(m, fill_msg(m, order_qty=11, leaves_qty=8), RejectReason.QTY_MISMATCH)
    rejected(m, fill_msg(m, avg_px=PX + Decimal("0.01")), RejectReason.AVGPX_MISMATCH)
    ok(m, fill_msg(m, avg_px=PX + Decimal("0.0000005")))  # inside venue-rounding tolerance
    assert m.state.avg_px == PX  # stored value is the recomputed one, not the reported one
    rejected(m, cxl_rej(m, S.NEW), RejectReason.ORD_STATUS_MISMATCH)


def test_reason_bad_fill_and_overfill() -> None:
    v, m = setup(S.NEW)
    rejected(m, fill_msg(m, q=0), RejectReason.BAD_FILL)
    rejected(m, fill_msg(m, px=None), RejectReason.BAD_FILL)
    rejected(m, fill_msg(m, q=11, ord_status=S.FILLED, cum_qty=11, leaves_qty=0), RejectReason.OVERFILL)
    ok(m, v.fill("A", 6, PX))
    k = ref(v)
    corr = ExecutionReport("G1", E.TRADE_CORRECT, S.PARTIALLY_FILLED, "A", "ES", Side.BUY, 10, 6, 4, PX,
                           last_qty=0, last_px=PX, exec_ref_id=k)
    rejected(m, corr, RejectReason.BAD_FILL)
    rejected(m, replace(corr, last_qty=5, last_px=None), RejectReason.BAD_FILL)
    rejected(m, replace(corr, last_qty=11, cum_qty=11), RejectReason.OVERFILL)
    rejected(m, replace(corr, last_qty=5, exec_ref_id="nope"), RejectReason.UNKNOWN_EXEC_REF)
    rejected(m, replace(corr, exec_type=E.TRADE_CANCEL, exec_ref_id=None), RejectReason.UNKNOWN_EXEC_REF)


def test_reason_bad_order_qty() -> None:
    v, m = setup(S.PARTIALLY_FILLED, (4,))
    s = m.state
    rep = ExecutionReport("R1", E.REPLACED, S.FILLED, "A2", "ES", Side.BUY, 3, 4, 0, s.avg_px, orig_cl_ord_id="A")
    rejected(m, rep, RejectReason.BAD_ORDER_QTY)
    rejected(m, replace(rep, order_qty=0), RejectReason.BAD_ORDER_QTY)
    rst = ExecutionReport("D1", E.RESTATED, S.FILLED, "A", "ES", Side.BUY, 4, 4, 0, s.avg_px)
    rejected(m, rst, RejectReason.BAD_ORDER_QTY)


def test_reason_status_mismatch_for_order_status() -> None:
    v, m = setup(S.NEW)
    st = v.status("A")
    v.fill("A", 2, PX)  # venue moved on; OMS missed it
    rejected(m, v.status("A"), RejectReason.STATUS_MISMATCH)
    ok(m, st)


def test_fix42_exec_type_consistency() -> None:
    v, m = setup(S.NEW)
    rejected(m, fill_msg(m, exec_type=E.FILL), RejectReason.ILLEGAL_TRANSITION)          # '2' but not filled
    rejected(m, fill_msg(m, q=10, exec_type=E.PARTIAL_FILL), RejectReason.ILLEGAL_TRANSITION)  # '1' but filled
    ok(m, fill_msg(m, exec_type=E.PARTIAL_FILL))
    ok(m, fill_msg(m, "F2", q=7, exec_type=E.FILL))
    assert m.state.ord_status is S.FILLED


def test_invariant_violation_is_rejected_not_applied(monkeypatch: pytest.MonkeyPatch) -> None:
    v, m = setup(S.NEW)
    v2, m2 = setup(S.NEW)
    monkeypatch.setattr(sm, "check_invariants", lambda s: ["injected"])
    r = rejected(m, v.fill("A", 2, PX), RejectReason.INVARIANT_VIOLATION)
    assert "injected" in r.detail
    rejected(m2, v2.reject_cancel("A"), RejectReason.INVARIANT_VIOLATION)


def test_check_invariants_and_step_detect_bad_states() -> None:
    v, m = setup(S.PARTIALLY_FILLED, (3,))
    s = m.state
    assert check_invariants(s) == []
    bad = [
        replace(s, order_qty=0), replace(s, cum_qty=4), replace(s, leaves_qty=6), replace(s, avg_px=Decimal(1)),
        replace(s, ord_status=S.NEW), replace(s, ord_status=S.FILLED), replace(s, ord_status=S.CANCELED),
        replace(s, fills=(replace(s.fills[0], qty=0),), cum_qty=0, leaves_qty=10, avg_px=Decimal(0)),
        replace(s, cl_ord_id="X"), replace(s, cum_qty=11, leaves_qty=-1, fills=(replace(s.fills[0], qty=11),)),
        replace(s, ord_status=S.PENDING_CANCEL, order_qty=3, leaves_qty=0),
    ]
    for b in bad:
        assert check_invariants(b), b
    filled = replace(s, ord_status=S.FILLED, cum_qty=3, order_qty=3, leaves_qty=0)
    assert check_invariants(filled) == []
    assert s.cum_notional == 3 * PX and not s.is_terminal and filled.is_terminal
    assert "cum_qty decreased without G/H" in check_step(s, replace(s, cum_qty=0), E.TRADE)
    assert "order_qty changed without replace/restate" in check_step(s, replace(s, order_qty=9), E.TRADE)
    assert "left a terminal state" in check_step(replace(s, ord_status=S.CANCELED), s, E.TRADE)
    f = setup(S.FILLED, (4, 6))[1].state
    reopened = replace(f, ord_status=S.PARTIALLY_FILLED, cum_qty=4, leaves_qty=6, fills=f.fills[:1])
    assert check_step(f, reopened, E.TRADE_CANCEL) == []


def test_inconsistent_input_state_cannot_produce_off_table_edge() -> None:
    """transition() is total: even a hand-built inconsistent state never yields an edge outside the table."""
    s = setup(S.PARTIALLY_FILLED, (3,))[1].state
    weird = replace(s, ord_status=S.NEW)  # NEW but with a live fill
    rep = ExecutionReport("R1", E.REPLACED, S.PARTIALLY_FILLED, "A2", "ES", Side.BUY, 8, 3, 5, PX,
                          orig_cl_ord_id="A", price=P2)
    r = transition(weird, rep)
    assert isinstance(r, Rejected) and r.reason is RejectReason.ILLEGAL_TRANSITION


# ---------------------------------------------------------------------------- dedupe / book

def test_duplicate_exec_id_is_noop() -> None:
    v, m = setup(S.NEW)
    f = v.fill("A", 3, PX)
    ok(m, f)
    s = m.state
    d = m.apply(replace(f, poss_dup=True))
    assert isinstance(d, Duplicate) and d.identical and m.state == s
    d2 = m.apply(replace(f, last_qty=1, cum_qty=4))  # same ExecID, different content
    assert isinstance(d2, Duplicate) and not d2.identical and m.state == s
    cr = v.reject_cancel("A")
    ok(m, cr)
    assert isinstance(m.apply(cr), Duplicate)
    assert isinstance(m.apply(v.status("A")), Applied)  # status answers are never de-duplicated
    assert isinstance(m.apply(v.status("A")), Applied)


def test_rejected_report_does_not_consume_exec_id() -> None:
    v, m = setup(S.NEW)
    f = v.fill("A", 3, PX)
    rejected(m, replace(f, cum_qty=9), RejectReason.QTY_MISMATCH)
    ok(m, f)


def test_book_routing_dedupe_and_auto_create() -> None:
    b = OrderBook()
    b.add(ORDER)
    with pytest.raises(DuplicateClOrdID):
        b.add(ORDER)
    v = SimVenue()
    assert isinstance(b.apply(v.accept(ORDER)), Applied)
    assert isinstance(b.apply(v.pending_replace("A", "A2", 8, P2)), Applied)
    assert isinstance(b.apply(v.replace("A")), Applied)
    assert b.get("A2") is b.get("A") and b.states()["A"].cl_ord_id == "A2"
    f = v.fill("A2", 2, PX)
    assert isinstance(b.apply(f), Applied)
    assert isinstance(b.apply(f), Duplicate)
    assert isinstance(b.apply(v.status("A2")), Applied)
    r = b.apply(replace(f, cl_ord_id="NOPE"))
    assert isinstance(r, Rejected) and r.reason is RejectReason.UNKNOWN_ORDER and r.state is None
    other = Order("B", "ES", Side.BUY, 5, OrdType.LIMIT, PX)
    b.add(other)
    v.accept(other)
    stolen = replace(f, cl_ord_id="B", orig_cl_ord_id=None)  # an ExecID already owned by order A
    r = b.apply(stolen)
    assert isinstance(r, Rejected) and r.reason is RejectReason.WRONG_ORDER
    assert set(b.machines()) == {"A", "B"}

    dc = OrderBook(auto_create=True)
    for msg in v.drop_copy:
        assert isinstance(dc.apply(msg), Applied)
    assert dc.states()["A"].summary() == b.states()["A"].summary()
    mkt = Order("M", "VX", Side.SELL, 2, OrdType.MARKET)
    assert isinstance(dc.apply(v.accept(mkt)), Applied)
    assert dc.states()["M"].limit_price is None
    assert isinstance(dc.apply(v.replace("M", "M2", 3)), Applied)  # market order: no price on the replace
    assert dc.states()["M"].limit_price is None and dc.states()["M"].order_qty == 3
    lone = v.fill("M", 1, Decimal(20))
    assert isinstance(OrderBook(auto_create=True).apply(lone), Rejected)  # fills alone cannot create an order


def test_table_is_read_only_and_reachable() -> None:
    with pytest.raises(TypeError):
        TRANSITIONS[S.NEW] = {}  # type: ignore[index]
    targets = {t for _, _, t in transition_triples()} | {S.PENDING_NEW}
    assert targets == set(TRANSITIONS)
