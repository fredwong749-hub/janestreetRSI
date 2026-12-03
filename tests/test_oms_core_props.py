"""C1 / C2 property tests (hypothesis, >=1000 examples each).

Legal sequences come from SimVenue (an exchange model written independently of the state machine);
illegal ones are (a) legal streams with a guaranteed-illegal mutation injected and (b) arbitrary
type-correct ExecutionReports. Oracle for "0 illegal transitions applied": every Applied result must
be an edge of TRANSITIONS, carry report fields equal to the new state, and satisfy every invariant;
every Rejected result must leave the state untouched.
"""
from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from src.oms.replay import Oms, SimVenue, drive, make_orders
from src.oms.state_machine import (
    CANCEL_REJECT, TRANSITIONS, Applied, Duplicate, OrderBook, OrderState, Rejected, check_invariants, normalize,
)
from src.oms.types import TERMINAL, ExecType, ExecutionReport, Message, OrderCancelReject, OrdStatus, Side

E, S = ExecType, OrdStatus
PROPS = settings(max_examples=1000, deadline=None, suppress_health_check=[HealthCheck.too_slow],
                 derandomize=True)

actions = st.lists(st.tuples(st.integers(0, 1 << 16), st.integers(0, 1 << 16), st.integers(0, 1 << 16)),
                   min_size=1, max_size=40)
sessions = st.tuples(st.integers(0, 10_000), st.integers(1, 5), actions, st.sampled_from([0, 0, 3]))


def legal_stream(seed: int, n: int, acts: list, reject_every: int, pending_new_ack: bool = False
                 ) -> tuple[list, SimVenue, list[Message]]:
    orders = make_orders(n, seed)
    v = SimVenue(pending_new_ack=pending_new_ack)
    return orders, v, drive(v, orders, acts, reject_every)


def key_of(m: Message) -> str:
    return CANCEL_REJECT if isinstance(m, OrderCancelReject) else normalize(m.exec_type)


def assert_applied_is_legal(r: Applied) -> None:
    b, a, m = r.before, r.after, r.message
    assert a.ord_status in TRANSITIONS[b.ord_status][key_of(m)]
    assert m.ord_status == a.ord_status
    if isinstance(m, ExecutionReport):
        assert (m.order_qty, m.cum_qty, m.leaves_qty) == (a.order_qty, a.cum_qty, a.leaves_qty)
    assert check_invariants(a) == []


def exact_avg(s: OrderState) -> Fraction:
    cum = sum(f.qty for f in s.fills)
    return sum((Fraction(f.qty) * Fraction(f.px) for f in s.fills), Fraction(0)) / cum if cum else Fraction(0)


def assert_quantity_invariants(b: OrderState, a: OrderState, key: str) -> None:
    """C2, checked independently of the module's own check_invariants."""
    if a.ord_status in TERMINAL:
        assert a.leaves_qty == 0
        assert a.cum_qty <= a.order_qty
    else:
        assert a.cum_qty + a.leaves_qty == a.order_qty
    if a.ord_status is S.FILLED:
        assert a.cum_qty == a.order_qty
    if key not in (E.TRADE_CORRECT, E.TRADE_CANCEL):
        assert a.cum_qty >= b.cum_qty
    assert a.cum_qty == sum(f.qty for f in a.fills)
    assert abs(Fraction(a.avg_px) - exact_avg(a)) <= Fraction(1, 2 * 10**10)


# ------------------------------------------------------------------------------- C1


@PROPS
@given(sessions)
def test_c1_legal_sequences_all_applied_and_match_venue(sess) -> None:
    seed, n, acts, rej = sess
    orders, v, msgs = legal_stream(seed, n, acts, rej)
    oms = Oms()
    for o in orders:
        oms.submit(o)
    for m in msgs:
        r = oms.on_report(m)
        assert isinstance(r, Applied), r
        assert_applied_is_legal(r)
    assert oms.snapshot() == v.truth()


def _mutants(m: ExecutionReport, salt: int) -> list[ExecutionReport]:
    """Guaranteed-illegal variants of ``m`` evaluated against the state *before* m."""
    d = 1 + salt % 5
    fresh = f"MUT{salt}"
    others = [s for s in S if s is not m.ord_status]
    out = [
        replace(m, exec_id=fresh, ord_status=others[salt % len(others)]),
        replace(m, exec_id=fresh, cum_qty=m.cum_qty + d),
        replace(m, exec_id=fresh, leaves_qty=m.leaves_qty + d),
        replace(m, exec_id=fresh, avg_px=m.avg_px + Decimal(d)),
    ]
    if m.exec_type not in (E.REPLACED, E.RESTATED):
        out.append(replace(m, exec_id=fresh, order_qty=m.order_qty + d, leaves_qty=m.leaves_qty + d))
    return out


@PROPS
@given(sessions, st.integers(0, 1 << 20), st.integers(0, 1 << 20))
def test_c1_injected_illegal_reports_rejected_state_unchanged(sess, pos, salt) -> None:
    seed, n, acts, rej = sess
    orders, v, msgs = legal_stream(seed, n, acts, rej)
    ers = [i for i, m in enumerate(msgs) if isinstance(m, ExecutionReport)]
    j = ers[pos % len(ers)]
    target = msgs[j]
    book = OrderBook()
    for o in orders:
        book.add(o)
    for i, m in enumerate(msgs):
        if i == j:
            mut = _mutants(target, salt)[salt % len(_mutants(target, salt))]
            before = book.states()
            r = book.apply(mut)
            assert isinstance(r, Rejected), (mut, r)
            assert book.states() == before
        r = book.apply(m)
        assert isinstance(r, Applied), r
        if i == j and target.exec_type not in (E.TRADE_CORRECT, E.RESTATED, E.ORDER_STATUS):
            # the same report re-sent under a fresh ExecID is never a legal second event
            before = book.states()
            r2 = book.apply(replace(target, exec_id=f"RE{salt}", poss_dup=False))
            assert isinstance(r2, Rejected), r2
            assert book.states() == before
    assert {k: s.summary() for k, s in book.states().items()} == v.truth().orders


ids = st.sampled_from(["C0", "C1", "C2", "C0.r9", "Z"])
garbage = st.builds(
    ExecutionReport,
    exec_id=st.sampled_from([f"G{i}" for i in range(12)]),
    exec_type=st.sampled_from(list(ExecType)),
    ord_status=st.sampled_from(list(OrdStatus)),
    cl_ord_id=ids,
    instrument=st.sampled_from(["ES", "VX"]),
    side=st.sampled_from(list(Side)),
    order_qty=st.integers(-2, 35),
    cum_qty=st.integers(-2, 35),
    leaves_qty=st.integers(-2, 35),
    avg_px=st.sampled_from([Decimal(0), Decimal(20), Decimal(5000), Decimal("19.95")]),
    last_qty=st.integers(-1, 35),
    last_px=st.none() | st.sampled_from([Decimal(20), Decimal(5000), Decimal("-1")]),
    orig_cl_ord_id=st.none() | ids,
    exec_ref_id=st.none() | st.sampled_from(["X1", "X2", "X3", "X5", "G1", "G2"]),
    price=st.none() | st.sampled_from([Decimal(20), Decimal(5000)]),
)
cxl_garbage = st.builds(OrderCancelReject, cl_ord_id=ids, orig_cl_ord_id=ids,
                        ord_status=st.sampled_from(list(OrdStatus)), response_to=st.sampled_from(["1", "2"]))


@PROPS
@given(st.integers(0, 10_000), actions, st.lists(garbage | cxl_garbage, min_size=1, max_size=30))
def test_c1_random_reports_never_apply_illegal_transition(seed, acts, junk) -> None:
    orders, v, msgs = legal_stream(seed, 3, acts[:8], 0)
    book = OrderBook()
    for o in orders:
        book.add(o)
    for m in msgs:
        book.apply(m)
    for m in junk:
        before = book.states()
        r = book.apply(m)
        if isinstance(r, Applied):
            assert_applied_is_legal(r)
            changed = {k for k in before if before[k] != book.states()[k]}
            assert changed <= {r.after.root_cl_ord_id}
        else:
            assert book.states() == before, r
        for s in book.states().values():
            assert check_invariants(s) == []


# ------------------------------------------------------------------------------- C2


@PROPS
@given(sessions)
def test_c2_quantity_invariants_under_fuzz_with_busts_and_corrections(sess) -> None:
    seed, n, acts, rej = sess
    orders, v, msgs = legal_stream(seed, n, acts, rej)
    book = OrderBook()
    for o in orders:
        book.add(o)
    for m in msgs:
        r = book.apply(m)
        assert isinstance(r, Applied)
        assert_quantity_invariants(r.before, r.after, key_of(m))
    for k, s in book.states().items():
        assert s.avg_px == Decimal(v.truth().orders[k][4])


@PROPS
@given(sessions, st.integers(0, 1 << 20))
def test_c2_duplicates_and_resends_never_move_quantities(sess, salt) -> None:
    seed, n, acts, rej = sess
    orders, v, msgs = legal_stream(seed, n, acts, rej)
    book = OrderBook()
    for o in orders:
        book.add(o)
    for i, m in enumerate(msgs):
        book.apply(m)
        if (i + salt) % 3 == 0:
            before = book.states()
            r = book.apply(replace(m, poss_dup=True) if isinstance(m, ExecutionReport) else m)
            assert isinstance(r, Duplicate) and r.identical
            assert book.states() == before


# ------------------------------------------------------------------------------- INFRA-C-000006: Pending New acks on
# The same C1 / C2 properties with the venue sending the FIX 4.4 Pending New ack (A) before every New / Rejected.


@PROPS
@given(sessions)
def test_c1_legal_sequences_with_pending_new_acks_all_applied_and_match_venue(sess) -> None:
    seed, n, acts, rej = sess
    orders, v, msgs = legal_stream(seed, n, acts, rej, pending_new_ack=True)
    assert sum(isinstance(m, ExecutionReport) and m.exec_type is E.PENDING_NEW for m in msgs) == n
    oms = Oms()
    for o in orders:
        oms.submit(o)
    for m in msgs:
        r = oms.on_report(m)
        assert isinstance(r, Applied), r
        assert_applied_is_legal(r)
    assert oms.snapshot() == v.truth()


@PROPS
@given(sessions, st.integers(0, 1 << 20), st.integers(0, 1 << 20))
def test_c1_injected_illegal_reports_with_pending_new_acks_rejected(sess, pos, salt) -> None:
    seed, n, acts, rej = sess
    orders, v, msgs = legal_stream(seed, n, acts, rej, pending_new_ack=True)
    ers = [i for i, m in enumerate(msgs) if isinstance(m, ExecutionReport)]
    j = ers[pos % len(ers)]
    book = OrderBook()
    for o in orders:
        book.add(o)
    for i, m in enumerate(msgs):
        if i == j:
            muts = _mutants(m, salt)
            before = book.states()
            r = book.apply(muts[salt % len(muts)])
            assert isinstance(r, Rejected), r
            assert book.states() == before
        assert isinstance(book.apply(m), Applied)


@PROPS
@given(sessions, st.integers(0, 1 << 20))
def test_c2_invariants_and_duplicates_with_pending_new_acks(sess, salt) -> None:
    seed, n, acts, rej = sess
    orders, v, msgs = legal_stream(seed, n, acts, rej, pending_new_ack=True)
    book = OrderBook()
    for o in orders:
        book.add(o)
    for i, m in enumerate(msgs):
        r = book.apply(m)
        assert isinstance(r, Applied)
        assert_quantity_invariants(r.before, r.after, key_of(m))
        if (i + salt) % 3 == 0:
            before = book.states()
            d = book.apply(replace(m, poss_dup=True) if isinstance(m, ExecutionReport) else m)
            assert isinstance(d, Duplicate) and d.identical
            assert book.states() == before
    for k, s in book.states().items():
        assert s.avg_px == Decimal(v.truth().orders[k][4])
