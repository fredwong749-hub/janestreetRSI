"""C4 (INFRA-C-000005): the gateway's per-order ``cancel`` / ``replace``, the pending-request exposure rule,
``resolve_pending`` and the re-pricing of an open order through ``sync_open_order``. Lives next to the other
safety tests so ``pytest tests/test_oms_safety_*.py --cov=src/oms --cov-branch`` keeps risk_gateway.py at 100%."""
from __future__ import annotations

import pytest

from src.oms.risk_gateway import OrderIntent, RiskDecision, SimVenue, risk_decision_payload
from tests.fixtures.oms_safety.helpers import intent, limits, make_gateway

ES_MULT = 50.0


def _kinds(audit) -> list[str]:
    return [k for k, _ in audit.records]


def _last(audit, kind: str) -> dict:
    return [p for k, p in audit.records if k == kind][-1]


# ------------------------------------------------------------------------------------ cancel
def test_cancel_one_open_order_goes_through_cancel_all_and_is_audited():
    gw, venue, audit, clock = make_gateway()
    a, b = intent(qty=5), intent(qty=6)
    assert gw.submit(a).accepted and gw.submit(b).accepted
    d = gw.cancel(a.client_order_id, "strategy done")
    assert d.accepted and d.failed == () and [c.name for c in d.checks] == ["open_order", "no_cancel_pending"]
    assert venue.cancelled == [a.client_order_id]                       # only that order
    assert gw.pending_requests == {a.client_order_id: "cancel"} and gw.open_orders == {a.client_order_id: 5.0, b.client_order_id: 6.0}
    rd = _last(audit, "risk_decision")
    assert (rd["action"], rd["decision"], rd["check"], rd["cl_ord_id"], rd["reason"]) == ("cancel", "accept", "all", a.client_order_id, "strategy done")
    assert _kinds(audit)[-3:] == ["risk_decision", "pending_state", "cancel_sent"]  # pending_state: INFRA-C-000006 journal and _last(audit, "cancel_sent")["client_order_ids"] == [a.client_order_id]
    # a second cancel while the first is pending is refused locally (no second message)
    d2 = gw.cancel(a.client_order_id)
    assert not d2.accepted and d2.failed == ("no_cancel_pending",) and venue.cancelled == [a.client_order_id]
    # the venue answers: the flag clears, a new cancel may go
    assert gw.resolve_pending(a.client_order_id, "cancel_reject") is True and gw.pending_requests == {}
    assert _last(audit, "pending_resolved") == {"client_order_id": a.client_order_id, "request": "cancel", "outcome": "cancel_reject"}
    assert gw.resolve_pending(a.client_order_id, "again") is False and gw.resolve_pending("nope", "x") is False
    assert gw.cancel(a.client_order_id).accepted and venue.cancelled == [a.client_order_id] * 2


def test_cancel_unknown_or_finished_order_is_refused_and_audited():
    gw, venue, audit, clock = make_gateway()
    d = gw.cancel("ghost")
    assert not d.accepted and d.failed == ("open_order",)
    assert venue.cancelled == []
    rd = _last(audit, "risk_decision")
    assert rd["action"] == "cancel" and rd["decision"] == "reject" and rd["check"] == "open_order" and rd["intent"]["instrument"] == ""
    o = intent(qty=2)
    gw.submit(o)
    gw.on_order_done(o.client_order_id)
    assert not gw.cancel(o.client_order_id).accepted


def test_cancel_is_allowed_with_trading_disabled_kill_engaged_or_halted():
    class Engaged:
        def is_engaged(self):
            return True
    gw, venue, audit, clock = make_gateway()
    o = intent(qty=3)
    assert gw.submit(o).accepted
    gw.disable_trading("eod")
    gw.halt("ALERT:test", "alerts")
    gw.kill_switch = Engaged()
    assert not gw.submit(intent(qty=1)).accepted
    assert gw.cancel(o.client_order_id).accepted and venue.cancelled == [o.client_order_id]
    assert not gw.replace(o.client_order_id, new_qty=2).accepted  # a replace IS a new exposure: blocked like a new order


def test_cancel_all_marks_every_order_pending_and_narrows_with_only():
    gw, venue, audit, clock = make_gateway()
    ids = [gw.submit(intent(qty=1)).client_order_id for _ in range(3)]
    assert gw.cancel_all("drill", only=(ids[1], "ghost")) == [ids[1]] and venue.cancelled == [ids[1]]
    assert gw.cancel_all("kill") == ids and venue.cancelled == [ids[1]] + ids
    assert gw.pending_requests == {i: "cancel" for i in ids}
    assert not gw.cancel(ids[0]).accepted and not gw.replace(ids[0], new_qty=2).accepted
    assert _kinds(audit).count("cancel_all") == 1 and _kinds(audit).count("cancel_sent") == 1


def test_cancel_rollback_when_the_venue_raises():
    gw, venue, audit, clock = make_gateway()
    o = intent(qty=1)
    gw.submit(o)

    def boom(cid):
        raise RuntimeError("link down")
    venue.cancel_order = boom
    with pytest.raises(RuntimeError):
        gw.cancel(o.client_order_id)
    assert gw.pending_requests == {} and _kinds(audit)[-1] == "cancel_not_sent"
    assert "RuntimeError" in _last(audit, "cancel_not_sent")["error"]


# ------------------------------------------------------------------------------------ replace
def test_replace_is_checked_as_a_new_exposure_and_routed_with_a_fresh_id():
    gw, venue, audit, clock = make_gateway()
    o = intent(qty=10, px=4000.0)
    assert gw.submit(o).accepted
    clock.advance(1.0)
    d = gw.replace(o.client_order_id, new_qty=12, new_limit=4001.0, reason="chase")
    assert d.accepted and d.client_order_id == o.client_order_id
    names = [c.name for c in d.checks]
    assert names[:2] == ["open_order", "no_request_pending"] and names[-1] == "replace_qty"
    assert {"max_order_qty", "max_notional", "price_collar", "position_limit", "rate_limit", "capital", "daily_loss"} <= set(names)
    assert d.check("max_order_qty").value == 12.0 and d.check("price_collar").value == 1.0
    assert d.check("position_limit").value == 10 + 12                # old order still counts while the replace is pending
    assert d.check("capital").value == (10 * 4000 + 12 * 4001) * ES_MULT
    assert d.check("replace_qty").limit == 0.0
    new_cid = f"{o.client_order_id}.r1"
    assert venue.replaced == [(o.client_order_id, new_cid, 12.0, 4001.0)] and venue.sent == [o]
    assert gw.pending_requests == {o.client_order_id: "replace"}
    rd = _last(audit, "risk_decision")
    assert (rd["action"], rd["cl_ord_id"], rd["client_order_id"], rd["new_cl_ord_id"]) == ("replace", o.client_order_id, new_cid, new_cid)
    assert rd["intent"]["qty"] == 12 and rd["intent"]["limit_price"] == 4001.0 and rd["decision"] == "accept"
    assert _kinds(audit)[-1] == "order_replace_routed"
    assert _last(audit, "order_replace_routed") == {"client_order_id": o.client_order_id, "new_client_order_id": new_cid, "qty": 12.0, "price": 4001.0}
    # pending exposure = the larger of old and requested: a new order sees 12 (not 10, not 22)
    assert gw.exposure("ES", "BUY") == 12.0
    clock.advance(1.0)
    d2 = gw.submit(intent(qty=1))
    assert d2.check("position_limit").value == 13.0 and d2.check("capital").value == (12 * 4001 + 1 * 4000) * ES_MULT
    # the rate limit counted the replace as an order
    assert d2.check("rate_limit").value == 1  # window moved on; see test below for the count inside the window
    # second replace while pending is refused; cancel is allowed (cancel supersedes)
    d3 = gw.replace(o.client_order_id, new_qty=11)
    assert not d3.accepted and d3.failed == ("no_request_pending",) and len(venue.replaced) == 1
    assert gw.cancel(o.client_order_id).accepted and gw.pending_requests == {o.client_order_id: "cancel"}


def test_replace_counts_in_the_rate_window():
    gw, venue, audit, clock = make_gateway(limits(rate_limit={"max_orders": 2, "window_seconds": 1.0}))
    o = intent(qty=1)
    assert gw.submit(o).accepted
    d = gw.replace(o.client_order_id, new_qty=2)
    assert d.accepted and d.check("rate_limit").value == 2
    assert gw.submit(intent(qty=1)).failed == ("rate_limit",)


def test_replace_smaller_keeps_old_exposure_until_the_venue_answers_then_reprices():
    gw, venue, audit, clock = make_gateway()
    o = intent(qty=10, px=4000.0)
    gw.submit(o)
    gw.on_fill(o.client_order_id, 4, 4000.0)                         # 6 left, 4 filled
    d = gw.replace(o.client_order_id, new_qty=7, new_limit=3990.0)   # 3 would be left at 3990
    assert d.accepted and d.check("replace_qty") .limit == 4.0
    assert gw.exposure("ES", "BUY") == 6.0                             # max(6, 3)
    assert gw._capital_in_use()[0] == 4 * 4000 * ES_MULT + 6 * 4000 * ES_MULT
    # venue: Replaced -> the wiring resolves the pending flag, then syncs the replaced order (qty 7, px 3990, leaves 3)
    assert gw.resolve_pending(o.client_order_id, "replaced")
    replaced = OrderIntent(o.client_order_id, "ES", "BUY", 7, "LIMIT", 3990.0)
    assert gw.sync_open_order(replaced, 3) is True
    assert gw.open_orders == {o.client_order_id: 3.0} and gw.exposure("ES", "BUY") == 3.0
    assert gw._capital_in_use()[0] == 4 * 4000 * ES_MULT + 3 * 3990 * ES_MULT   # re-priced (backlog item 2)
    upd = _last(audit, "open_order_updated")
    assert upd == {"client_order_id": o.client_order_id, "leaves": 3.0, "qty": 7.0, "price": 3990.0, "prev_qty": 10.0, "prev_price": 4000.0}
    # a sync that changes nothing but leaves writes no update record
    n = _kinds(audit).count("open_order_updated")
    assert gw.sync_open_order(replaced, 2) and _kinds(audit).count("open_order_updated") == n
    # explicit price wins; a market order keeps its entry price unless one is given
    assert gw.sync_open_order(replaced, 2, price=3995.0) and gw._open[o.client_order_id].price == 3995.0
    m = intent(ord_type="MARKET", qty=2)
    gw.submit(m)
    assert gw.sync_open_order(m, 2) and gw._open[m.client_order_id].price == 4000.0
    assert gw.sync_open_order(m, 2, price=4100.0) and gw._open[m.client_order_id].price == 4100.0


def test_replace_qty_must_cover_the_filled_quantity_and_other_refusals():
    gw, venue, audit, clock = make_gateway()
    o = intent(qty=10, px=4000.0)
    gw.submit(o)
    gw.on_fill(o.client_order_id, 4, 4000.0)
    d = gw.replace(o.client_order_id, new_qty=3)
    assert not d.accepted and d.failed == ("replace_qty",) and d.check("replace_qty").limit == 4.0 and venue.replaced == []
    assert gw.pending_requests == {}
    assert not gw.replace(o.client_order_id, new_qty=float("nan")).accepted
    assert gw.replace(o.client_order_id, new_qty=4).accepted            # == filled: the venue will answer Filled
    gw.resolve_pending(o.client_order_id, "replaced")
    # unknown order
    d = gw.replace("ghost", new_qty=1)
    assert not d.accepted and d.failed == ("open_order",) and _last(audit, "risk_decision")["action"] == "replace"
    assert _last(audit, "risk_decision")["new_qty"] == 1 and _last(audit, "risk_decision")["cl_ord_id"] == "ghost"
    # limit breaches at the new size / price are the same checks as for a new order
    p = intent(qty=10, px=4000.0)
    gw.submit(p)
    clock.advance(1.0)
    assert gw.replace(p.client_order_id, new_qty=51).failed == ("max_order_qty",)
    assert gw.replace(p.client_order_id, new_limit=4300.0).failed == ("price_collar",)
    assert "order_sanity" in gw.replace(p.client_order_id, new_qty=2.5).failed
    # explicit new id that collides with an open order / the order itself
    q = intent(qty=1)
    gw.submit(q)
    assert "duplicate_client_order_id" in gw.replace(p.client_order_id, new_qty=9, new_client_order_id=q.client_order_id).failed
    assert "duplicate_client_order_id" in gw.replace(p.client_order_id, new_qty=9, new_client_order_id=p.client_order_id).failed
    assert gw.replace(p.client_order_id, new_qty=9, new_client_order_id="custom-1").accepted
    assert venue.replaced[-1] == (p.client_order_id, "custom-1", 9.0, 4000.0)


def test_replace_market_order_and_keep_price_when_only_qty_changes():
    gw, venue, audit, clock = make_gateway()
    m = intent(ord_type="MARKET", qty=2)
    gw.submit(m)
    d = gw.replace(m.client_order_id, new_qty=3)
    assert d.accepted and venue.replaced[-1] == (m.client_order_id, f"{m.client_order_id}.r1", 3.0, None)
    assert gw._open[m.client_order_id].pending_replace == (f"{m.client_order_id}.r1", 3.0, 4000.0)  # priced at the reference
    gw.resolve_pending(m.client_order_id, "replaced")
    assert not gw.replace(m.client_order_id, new_limit=4000.0).accepted  # a market order cannot gain a limit price
    lim = intent(qty=4, px=4002.0)
    gw.submit(lim)
    d = gw.replace(lim.client_order_id, new_qty=5)
    assert d.accepted and venue.replaced[-1][3] == 4002.0 and d.check("price_collar").value == 2.0


def test_replace_rollback_when_the_venue_raises():
    gw, venue, audit, clock = make_gateway()
    o = intent(qty=1)
    gw.submit(o)

    def boom(*a):
        raise RuntimeError("recovery pending")
    venue.replace_order = boom
    with pytest.raises(RuntimeError):
        gw.replace(o.client_order_id, new_qty=2)
    assert gw.pending_requests == {} and _kinds(audit)[-1] == "replace_not_sent" and gw.exposure("ES", "BUY") == 1.0


def test_working_exposure_never_below_either_side_of_a_pending_replace():
    gw, venue, audit, clock = make_gateway()
    o = intent(qty=10, px=4000.0)
    gw.submit(o)
    gw.on_fill(o.client_order_id, 2, 4000.0)
    gw.replace(o.client_order_id, new_qty=20, new_limit=4100.0)
    op = gw._open[o.client_order_id]
    assert op.working() == (18.0, 18 * 4100.0)
    op.leaves = 9.0                                                    # a sync while pending (another fill) only lowers leaves
    assert op.working() == (max(9.0, 20 - 1), max(9 * 4000.0, 19 * 4100.0))
    gw.resolve_pending(o.client_order_id, "cancel_reject")
    assert op.working() == (9.0, 9 * 4000.0)


def test_payload_schema_with_action_and_root_id():
    dec = risk_decision_payload(OrderIntent("r.r1", "ES", "BUY", 2, "LIMIT", 4000.0), RiskDecision("r", True, ()),
                                limits_version="v", limits_hash="h", gateway_clock=1.0, action="replace", cl_ord_id="r",
                                extra={"new_cl_ord_id": "r.r1"})
    assert (dec["action"], dec["cl_ord_id"], dec["client_order_id"], dec["new_cl_ord_id"], dec["check"]) == ("replace", "r", "r.r1", "r.r1", "all")
    plain = risk_decision_payload(OrderIntent("n", "ES", "BUY", 1, "LIMIT", 4000.0), RiskDecision("n", True, ()),
                                  limits_version="v", limits_hash="h", gateway_clock=1.0)
    assert plain["action"] == "new" and plain["cl_ord_id"] == "n"


def test_sim_venue_records_replaces():
    v = SimVenue()
    v.replace_order("a", "a.r1", 3.0, None)
    assert v.replaced == [("a", "a.r1", 3.0, None)] and v.sent == [] and v.cancelled == []
