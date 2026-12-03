"""C6 disconnect / restart / reject-storm / duplicate-fill-storm drills."""
from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from src.oms.audit import AuditLog
from src.oms.recovery import (
    SCENARIOS, SimSession, drill, evaluate, query_before_action_violations, recover,
)
from src.oms.replay import Oms, RecoveryPending, SimVenue
from src.oms.types import Order, OrdStatus, OrdType, Side

O = lambda cl, q=5: Order(cl, "ES", Side.BUY, q, OrdType.LIMIT, Decimal(5000))  # noqa: E731


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_drill_scenarios_all_seeds(scenario: str) -> None:
    for seed in range(40):
        r = drill(scenario, seed)
        assert r.passed, r
        assert r.status_queried >= r.unknown_orders
        assert (r.lost_orders, r.double_orders, r.lost_fills, r.double_fills) == (0, 0, 0, 0)


def test_drill_rejects_unknown_scenario() -> None:
    with pytest.raises(ValueError):
        drill("meteor")


def test_lost_ack_and_lost_order_resolved_by_status_query() -> None:
    s = SimSession()
    s.submit(O("A"))
    s.venue_do("A", 0, 2)                    # some fill
    s.oms.submit(O("B"))
    s.venue.accept(O("B"))                   # venue has B, ack never arrives
    s.disconnect(drain=False)
    s.venue.fill("A", 1, Decimal(5000))      # fills while down
    s.oms.submit(O("L"))                     # NewOrderSingle written, venue never got it
    rep = s.reconnect()
    assert rep.ok and set(rep.queried) == {"A", "B", "L"}
    assert rep.unknown_at_venue == ["L"]
    assert s.oms.state("L").ord_status is OrdStatus.REJECTED
    assert s.oms.state("B").ord_status is OrdStatus.NEW
    assert s.oms.snapshot().money() == s.venue.truth().money()
    recs = s.oms.audit.records()
    assert query_before_action_violations(recs) == []
    first_down = next(i for i, r in enumerate(recs) if r.kind == "session_down")
    after = [r.kind for r in recs[first_down:]]
    assert after.index("status_query") < after.index("status_confirmed")
    assert after.count("status_query") >= 3 and "new_order" not in after


def test_commands_blocked_until_every_unknown_order_resolved() -> None:
    s = SimSession()
    s.submit(O("A"))
    s.disconnect()
    s.connected = True
    s.oms.mark_unknown("disconnect")
    with pytest.raises(RecoveryPending):
        s.submit(O("B"))
    assert "B" not in s.venue.orders                   # nothing reached the venue
    rep = recover(s.oms, s.venue, s.received_seq)
    assert rep.confirmed == ["A"] and not s.oms.blocked
    s.submit(O("B"))
    assert s.oms.state("B").ord_status is OrdStatus.NEW


def test_unresolvable_order_stays_blocked() -> None:
    """Venue has never heard of an order the OMS believes is live: escalate, keep trading blocked."""
    oms = Oms(AuditLog())
    o = O("A")
    oms.submit(o)
    v_real = SimVenue()
    oms.on_report(v_real.accept(o))
    oms.mark_unknown("disconnect")
    rep = recover(oms, SimVenue(), 0)
    assert rep.unresolved == ["A"] and not rep.ok and oms.blocked
    with pytest.raises(RecoveryPending):
        oms.submit(O("B"))


def test_status_mismatch_after_gap_fill_is_unresolved() -> None:
    oms = Oms(AuditLog())
    o = O("A")
    oms.submit(o)
    v = SimVenue()
    oms.on_report(v.accept(o))
    oms.mark_unknown("x")
    v2 = SimVenue()                    # a venue whose state cannot be reached by the gap fill
    v2.accept(o)
    v2.fill("A", 2, Decimal(5000))
    v2.sent.clear()
    rep = recover(oms, v2, 0)
    assert rep.unresolved == ["A"]


def test_violation_detector_flags_commands_during_unknown() -> None:
    log = AuditLog()
    log.append("new_order", {"order": O("A").to_dict()})
    log.append("session_down", {"reason": "x", "unknown": ["A"]})
    log.append("new_order", {"order": O("B").to_dict()})          # action before status query
    log.append("status_confirmed", {"cl_ord_id": "A"})            # confirmed without a query
    v = query_before_action_violations(log.records())
    assert len(v) == 2 and "new_order while ['A'] unknown" in v[0] and "without a status query" in v[1]


def test_evaluate_counts_double_and_lost() -> None:
    s = SimSession()
    s.submit(O("A"))
    s.venue.accept(O("ROGUE"))         # an order the OMS never sent (double/unknown order at venue)
    r = evaluate(s, "manual", 0)
    assert r.double_orders == 1 and r.lost_orders == 1 and not r.passed


def test_reject_storm_no_resubmission() -> None:
    s = SimSession()
    for k in range(50):
        s.submit(O(f"R{k}"), "reject", copies=4)
    snap = s.oms.snapshot()
    assert all(v[0] == str(OrdStatus.REJECTED) for v in snap.orders.values()) and len(snap.orders) == 50
    news = [r for r in s.oms.audit.records() if r.kind == "new_order"]
    assert len(news) == 50                       # one command per order, never resubmitted
    reports = [r for r in s.oms.audit.records() if r.kind == "report"]
    assert sum(r.payload["outcome"] == "applied" for r in reports) == 50
    assert sum(r.payload["outcome"] == "duplicate" for r in reports) == 150


def test_dup_fill_storm_resend_everything_twice() -> None:
    s = SimSession()
    for k in range(5):
        s.submit(O(f"D{k}", 20))
    for k in range(60):
        s.venue_do(f"D{k % 5}", k, k * 7, copies=5)
    for _ in range(2):
        for m in s.venue.resend_from(0):
            s.oms.on_report(replace(m, poss_dup=True) if hasattr(m, "poss_dup") else m)
    assert s.oms.snapshot() == s.venue.truth()
