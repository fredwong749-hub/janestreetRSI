"""C3 idempotent replay (duplicate ExecIDs, resends, full-log replay, drop-copy rebuild) and the
position keeper (positions/cash only from fills)."""
from __future__ import annotations

import inspect
import json
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from src.oms.audit import AuditLog
from src.oms.position_keeper import PositionKeeper
from src.oms.replay import (
    Oms, RecoveryPending, SimVenue, fill_discrepancies, random_session, rebuild_from_drop_copy, rebuild_order,
    replay_messages, replay_records, restore, with_resends,
)
from src.oms.state_machine import Applied, Duplicate, Rejected
from src.oms.types import FillDelta, Order, OrdType, Side, message_from_dict

FIX = Path(__file__).parent / "fixtures" / "oms_core" / "golden_session.json"
PROPS = settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow], derandomize=True)


def _clock():
    n = [0]

    def tick() -> int:
        n[0] += 1
        return n[0]
    return tick


def test_golden_session_hand_computed() -> None:
    g = json.loads(FIX.read_text())
    oms = Oms(AuditLog(clock=_clock()))
    for o in g["orders"]:
        oms.submit(Order.from_dict(o))
    outcomes = []
    for d in g["messages"]:
        r = oms.on_report(message_from_dict(d))
        outcomes.append({Applied: "applied", Duplicate: "duplicate", Rejected: "rejected"}[type(r)])
    exp = g["expected"]
    snap = oms.snapshot()
    assert outcomes == exp["outcomes"]
    assert snap.positions == exp["positions"]
    assert snap.cash == {k: Decimal(v) for k, v in exp["cash"].items()}
    assert snap.orders == {k: tuple(v) for k, v in exp["orders"].items()}
    # full-log replay and drop-copy rebuild agree with the live OMS
    assert replay_records(oms.audit.records()).snapshot() == snap
    dc = rebuild_from_drop_copy([message_from_dict(d) for d in g["messages"]])
    assert dc.snapshot().money() == snap.money()


@PROPS
@given(st.integers(0, 100_000), st.sampled_from([0, 4]), st.floats(0.0, 1.0))
def test_c3_resends_full_replay_and_drop_copy_identical(seed: int, rej: int, rate: float) -> None:
    orders, v, msgs = random_session(seed, n_orders=5, n_actions=60, reject_every=rej)
    truth = v.truth()
    clean = replay_messages(orders, msgs)
    noisy = replay_messages(orders, with_resends(msgs, seed, rate) + v.resend_from(0),
                            audit=AuditLog(clock=_clock()))
    assert clean.snapshot() == truth
    assert noisy.snapshot() == truth
    assert fill_discrepancies(noisy, v) == (0, 0)              # 0 double fills, 0 lost fills
    assert replay_records(noisy.audit.records()).snapshot() == truth
    assert rebuild_from_drop_copy(v.drop_copy).snapshot() == truth
    assert rebuild_from_drop_copy(with_resends(v.drop_copy, seed + 1, 1.0)).snapshot() == truth
    # positions keeper: one applied delta key per live/dead fill event, no key twice
    keys = noisy.positions.applied_keys
    assert len(keys) == len(set(keys))


def test_restart_mid_stream_replays_then_continues() -> None:
    orders, v, msgs = random_session(7, n_orders=6, n_actions=90)
    log = AuditLog(clock=_clock())
    oms = Oms(log)
    for o in orders:
        oms.submit(o)
    half = len(msgs) // 2
    for m in msgs[:half]:
        oms.on_report(m)
    oms2 = restore(log)                       # process restart
    assert oms2.snapshot() == oms.snapshot()
    for m in msgs[half - 5:]:                 # broker resends a little overlap
        oms2.on_report(m)
    assert oms2.snapshot() == v.truth()
    assert log.verify().ok


def test_rebuild_every_order_from_its_own_audit_records() -> None:
    orders, v, msgs = random_session(11, n_orders=6, n_actions=120)
    log = AuditLog(clock=_clock())
    oms = replay_messages(orders, with_resends(msgs, 3), audit=log)
    for root, st_ in oms.book.states().items():
        assert rebuild_order(log.records(), root) == st_
        assert rebuild_order(log.records(), st_.cl_ord_id) == st_   # by the latest id of the chain too


def test_oms_commands_and_guard() -> None:
    log = AuditLog(clock=_clock())
    oms = Oms(log)
    o = Order("A", "ES", Side.BUY, 5, OrdType.LIMIT, Decimal(5000))
    oms.submit(o)
    v = SimVenue()
    oms.on_report(v.accept(o))
    assert oms.request_cancel("A") == "A"
    assert oms.request_replace("A", "A2", 3, Decimal("5000.25")) == "A"
    with pytest.raises(KeyError):
        oms.request_cancel("nope")
    assert oms.mark_unknown("test") == ["A"] and oms.blocked
    n = len(log)
    for cmd in (lambda: oms.submit(Order("B", "ES", Side.BUY, 1, OrdType.MARKET)), lambda: oms.request_cancel("A"),
                lambda: oms.request_replace("A", "A3", 2, None)):
        with pytest.raises(RecoveryPending):
            cmd()
    assert len(log) == n                       # refused commands leave no trace and reach no venue
    oms.status_query("A")
    oms.confirm("A")
    assert not oms.blocked and oms.unknown == frozenset()
    kinds = [r.kind for r in log.records()]
    assert kinds == ["new_order", "report", "cancel_request", "replace_request", "session_down", "status_query",
                     "status_confirmed"]
    oms.mark_unknown("again")
    oms.resolve("A", "manual")
    rebuilt = replay_records(log.records())
    assert rebuilt.snapshot() == oms.snapshot() and not rebuilt.blocked


# ----------------------------------------------------------------------- position keeper


def test_position_keeper_only_from_fills() -> None:
    pk = PositionKeeper({"ES": Decimal(50)})
    d = FillDelta("X1:+X1", "ES", 2, Decimal("5000.25"), "A")
    assert pk.apply(d) is True
    assert pk.apply(d) is False                 # same delta key never applied twice
    pk.apply(FillDelta("H1:-X1", "ES", -2, Decimal("5000.25"), "A"))
    pk.apply(FillDelta("X2:+X2", "VX", -3, Decimal("20.05"), "B"))
    assert pk.position("ES") == 0 and pk.position("VX") == -3
    assert pk.positions() == {"VX": -3}
    assert pk.cash("ES") == Decimal(0) and pk.cash("VX") == Decimal("60.15") and pk.cash() == Decimal("60.15")
    assert pk.cash_by_instrument() == {"VX": Decimal("60.15")}
    assert PositionKeeper.from_deltas([d]).cash() == Decimal("-10000.50")
    with pytest.raises(TypeError):
        pk.apply(("ES", 5))  # type: ignore[arg-type]
    pk.positions()["VX"] = 99                    # reads are copies
    assert pk.position("VX") == -3
    public = {n for n, _ in inspect.getmembers(PositionKeeper) if not n.startswith("_")}
    assert public == {"apply", "from_deltas", "position", "positions", "cash", "cash_by_instrument", "applied_keys"}
    with pytest.raises(AttributeError):
        pk.qty = {}  # type: ignore[attr-defined]


def test_positions_follow_busts_and_corrections() -> None:
    v = SimVenue()
    o = Order("A", "ES", Side.SELL, 10, OrdType.LIMIT, Decimal(5000))
    oms = Oms()
    oms.submit(o)
    oms.on_report(v.accept(o))
    oms.on_report(v.fill("A", 4, Decimal(5000)))
    k = list(v.o("A").fills)[0]
    oms.on_report(v.correct("A", k, 3, Decimal("5001.00")))
    assert oms.positions.position("ES") == -3 and oms.positions.cash("ES") == Decimal("15003.00")
    oms.on_report(v.bust("A", k))
    assert oms.positions.position("ES") == 0 and oms.positions.cash("ES") == 0
    assert oms.snapshot() == v.truth()
