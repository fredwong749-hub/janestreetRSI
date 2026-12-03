"""INFRA-C-000003 wiring: golden end-to-end session on ONE object graph (core + safety, one hash chain)."""
from __future__ import annotations

import math
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from src.oms import recon as recon_mod
from src.oms.alerts import Alert, AlertManager
from src.oms.audit import AuditLog, AuditRecord, record_hash
from src.oms.deploy_gate import Approval, DeployGate, DeployManifest, NodeReport
from src.oms.replay import RecoveryPending, SimVenue, rebuild_order
from src.oms.risk_gateway import OrderIntent, RiskDecision, CheckResult, RiskLimits, risk_decision_payload
from src.oms.state_machine import Applied, Rejected
from src.oms.types import ExecType, ExecutionReport, Order, OrdStatus, OrdType, Side
from src.oms.wiring import (
    OMS_DEPLOY_FILES, RISK_YAML_REL, LockedAuditLog, OmsVenueBridge, SafetyAuditAdapter, SimExchangeLink, WiredOms,
    deploy_relpaths, exec_records_from_log, exec_records_from_messages, intent_to_order,
    sha256_of, state_to_intent,
)
from tests.fixtures.oms_safety.helpers import FakeClock


def limits() -> RiskLimits:
    return RiskLimits.from_yaml()


def ticket(w: WiredOms | None = None):
    """A deploy-gate ticket whose ``deploy_gate`` record lands in the wired chain."""
    m = DeployManifest(build_id="t", files={}, nodes=("n1",), approvals=(Approval("alice", "deployer"), Approval("bob", "reviewer")))
    d = DeployGate(audit_append=None if w is None else w.audit_append).authorize(m, [NodeReport("n1", "t", {}, {})])
    assert d.ok, d.problems
    return d.ticket

REPO = Path(__file__).resolve().parents[1]
D = Decimal


def _counter():
    n = [0]

    def tick() -> int:
        n[0] += 1
        return n[0]
    return tick


def build(clock: FakeClock | None = None, link: SimExchangeLink | None = None, *, enabled: bool = True,
          lim: RiskLimits | None = None) -> tuple[WiredOms, SimExchangeLink, FakeClock]:
    clock = clock or FakeClock()
    link = link or SimExchangeLink()
    w = WiredOms.build(AuditLog(clock=_counter()), lim or limits(), link, clock=clock)
    w.gateway.set_reference_price("ES", 4000.0)
    w.gateway.set_reference_price("VX", 20.0)
    if enabled:
        w.enable_trading(ticket(w))
    return w, link, clock


def I(cid: str, side: str = "BUY", qty: float = 10, inst: str = "ES", ot: str = "LIMIT", px: float | None = 4000.0) -> OrderIntent:  # noqa: E743
    if ot == "MARKET":
        px = None
    return OrderIntent(cid, inst, side, qty, ot, px)


def kinds(w: WiredOms) -> list[str]:
    return [r.kind for r in w.audit.records()]


# ------------------------------------------------------------------------------------ golden session
def test_golden_session_submit_fill_positions_recon_audit() -> None:
    w, link, clock = build()
    v = link.venue
    # submit -> gateway accept -> core book (PendingNew) -> exchange accept
    d = w.submit(I("o1", "BUY", 10))
    assert d.accepted and d.failed == ()
    assert w.state("o1").ord_status is OrdStatus.PENDING_NEW
    assert [o.cl for o in v.orders.values()] == ["o1"]
    assert w.gateway.open_orders == {"o1": 10.0}
    assert w.pump() == 1 and w.state("o1").ord_status is OrdStatus.NEW
    # partial fill: keeper position and gateway view move together
    v.fill("o1", 4, D("4000.25"))
    w.pump()
    assert w.state("o1").ord_status is OrdStatus.PARTIALLY_FILLED
    assert w.oms.positions.position("ES") == 4 and w.gateway.positions["ES"] == 4.0
    assert w.gateway.open_orders == {"o1": 6.0}
    # a bust RAISES leaves again (on_fill could not express this; sync_open_order can)
    busted = v.bust("o1", "X2")
    w.pump()
    assert busted.exec_type is ExecType.TRADE_CANCEL
    assert w.oms.positions.position("ES") == 0 and w.gateway.positions["ES"] == 0.0
    assert w.gateway.open_orders == {"o1": 10.0}
    v.fill("o1", 10, D("4000.50"))
    w.pump()
    assert w.state("o1").ord_status is OrdStatus.FILLED and w.gateway.open_orders == {}
    assert w.oms.positions.position("ES") == 10 and w.gateway.positions["ES"] == 10.0
    # the position limit check sees the post-fill position (C4 feed): ES max_position 200
    clock.advance(1.0)
    d2 = w.submit(I("o2", "BUY", 50))
    assert d2.accepted and d2.check("position_limit").value == 60.0
    w.pump()
    v.fill("o2", 20, D("4001"))
    w.pump()
    clock.advance(1.0)
    d3 = w.submit(I("o3", "BUY", 50))  # 30 held + 30 open same side + 50 = 110
    assert d3.accepted and d3.check("position_limit").value == 110.0
    w.pump()
    v.cancel("o3")
    w.pump()
    assert w.state("o3").ord_status is OrdStatus.CANCELED and "o3" not in w.gateway.open_orders
    # positions / cash exactly as the exchange sees them
    snap = w.snapshot()
    assert snap.positions == v.truth().positions == {"ES": 30}
    assert snap.cash == v.truth().cash
    # three-way recon: OMS (audit log) vs drop copy vs statement (here: the drop copy) -> clean except review
    wr = w.reconcile("2025-06-27", v.drop_copy, exec_records_from_messages(v.drop_copy, w.root_of),
                     statement_positions=v.truth().positions)
    assert wr.keeper_matches and not wr.report.breaks
    assert {i.kind for i in wr.report.review_items} == {"BUST"}  # the bust is listed by all three sources
    acks = {i.item_id: "seen, venue bust X2 confirmed" for i in wr.report.review_items}
    so = w.sign_off(wr, "alice", acks)
    assert so.operator == "alice"
    # ONE chain: commands, reports, risk decisions, recon, sign-off, deploy records all verify together
    ks = kinds(w)
    for k in ("wiring_built", "deploy_gate", "trading_enable_attempt", "trading_enabled", "risk_decision", "order_routed",
              "new_order", "report", "gateway_sync", "recon_report", "recon_keeper_check", "recon_signoff"):
        assert k in ks, k
    assert w.audit.verify().ok
    for root in ("o1", "o2", "o3"):
        assert rebuild_order(w.audit.records(), root) == w.state(root)
    rd = [r for r in w.audit.records() if r.kind == "risk_decision"]
    assert all({"cl_ord_id", "check", "limit_value", "observed", "decision"} <= r.payload.keys() for r in rd)
    assert all(r.payload["decision"] == "accept" and r.payload["check"] == "all" for r in rd)
    assert rd[0].payload["limit_value"]["max_order_qty"] == 50.0 and rd[0].payload["limits_hash"] == w.gateway.limits.config_hash


def test_rejected_intent_never_reaches_book_or_venue() -> None:
    w, link, _ = build()
    d = w.submit(I("big", "BUY", 51))  # ES max_order_qty 50
    assert not d.accepted and "max_order_qty" in d.failed
    assert w.oms.book.get("big") is None and link.venue.orders == {} and link.venue.sent == []
    assert "new_order" not in kinds(w) and "order_routed" not in kinds(w)
    rec = [r for r in w.audit.records() if r.kind == "risk_decision"][-1]
    assert rec.payload["decision"] == "reject" and rec.payload["check"] == "max_order_qty"
    assert rec.payload["limit_value"] == 50.0 and rec.payload["observed"] == 51.0 and rec.payload["cl_ord_id"] == "big"
    # a NaN price is rejected AND audited (the chain is canonical JSON; non-finite floats are stringified)
    d2 = w.submit(I("nan", "BUY", 1, px=math.nan))
    assert not d2.accepted and "order_sanity" in d2.failed
    assert w.audit.records()[-1].payload["intent"]["limit_price"] == "nan"
    assert w.audit.verify().ok
    # disabled gateway: nothing routes, nothing is booked
    w2, link2, _ = build(enabled=False)
    assert not w2.submit(I("x")).accepted and link2.venue.sent == [] and w2.oms.book.states() == {}


def test_venue_reject_frees_gateway_view_and_books_rejected() -> None:
    link = SimExchangeLink(reject=lambda o: o.cl_ord_id.startswith("bad"))
    w, link, _ = build(link=link)
    assert w.submit(I("bad1")).accepted  # the gateway accepted; the exchange refuses
    w.pump()
    assert w.state("bad1").ord_status is OrdStatus.REJECTED
    assert w.gateway.open_orders == {} and w.oms.positions.positions() == {}


def test_market_order_and_vx_multiplier_paths() -> None:
    w, link, clock = build()
    d = w.submit(I("m1", "SELL", 3, "VX", "MARKET"))
    assert d.accepted
    o = w.state("m1")
    assert o.limit_price is None and o.side is Side.SELL
    w.pump()
    link.venue.fill("m1", 3, D("20.05"))
    w.pump()
    assert w.oms.positions.position("VX") == -3 and w.gateway.positions["VX"] == -3.0
    assert state_to_intent(o) == OrderIntent("m1", "VX", "SELL", 3.0, "MARKET", None)


# ------------------------------------------------------------------------------------ audit chain (C8)
def test_single_chain_tamper_detected_and_kill_record_present() -> None:
    w, link, clock = build()
    w.submit(I("a"))
    w.pump()
    w.submit(I("b", qty=5))
    w.pump()
    ids = w.cancel_all("EOD", actor="alice")
    assert sorted(ids) == ["a", "b"] and sorted(link.cancels) == ["a", "b"]
    w.pump()
    assert all(w.state(x).ord_status is OrdStatus.CANCELED for x in ("a", "b"))
    assert w.gateway.open_orders == {}
    ks = kinds(w)
    assert {"risk_decision", "report", "kill", "cancel_request", "cancel_all"} <= set(ks)
    kill = [r for r in w.audit.records() if r.kind == "kill"][-1].payload
    assert kill == {"action": "cancel_all", "actor": "alice", "reason": "EOD", "cl_ord_ids": ["a", "b"]}
    assert w.audit.verify().ok
    recs = list(w.audit.records())
    # edit a middle record (the risk decision) -> the whole chain fails there
    i = next(k for k, r in enumerate(recs) if r.kind == "risk_decision")
    bad = replace(recs[i], payload={**recs[i].payload, "decision": "accept", "limit_value": 999})
    from src.oms.audit import verify_records
    res = verify_records(recs[:i] + [bad] + recs[i + 1:])
    assert not res.ok and res.first_bad_seq == i
    # the kill record reconstructs with each order it cancelled
    assert any(r.kind == "kill" for r in w.audit.reconstruct("a"))
    assert rebuild_order(w.audit.records(), "a") == w.state("a")


def test_cancel_all_failure_is_logged_loudly() -> None:
    w, link, _ = build()
    w.submit(I("a"))
    w.pump()
    w.oms.mark_unknown("link lost")  # recovery pending: the core refuses commands
    with pytest.raises(RecoveryPending):
        w.cancel_all("KILL_SWITCH:test")
    last = w.audit.records()[-1]
    assert last.kind == "kill" and last.payload["action"] == "cancel_all_failed" and "RecoveryPending" in last.payload["error"]
    assert w.audit.verify().ok


def test_submit_while_recovery_pending_is_not_sent() -> None:
    w, link, clock = build()
    w.submit(I("a"))
    w.pump()
    w.oms.mark_unknown("disconnect")
    clock.advance(1)
    with pytest.raises(RecoveryPending):
        w.submit(I("b"))
    assert "b" not in link.venue.orders  # the bridge raised before send_new; nothing left the process
    assert w.gateway.open_orders == {"a": 10.0}  # the facade removed the never-sent order from the gateway view
    assert w.audit.records()[-1].kind == "order_done" and w.audit.records()[-1].payload["why"] == "not_sent:recovery_pending"


# ------------------------------------------------------------------------------------ recon (C7)
def _statement_from(v: SimVenue, w: WiredOms) -> list[recon_mod.ExecRecord]:
    return exec_records_from_messages(v.drop_copy, w.root_of)


def test_recon_injected_break_blocks_signoff_and_halts_via_alerts() -> None:
    w, link, clock = build()
    v = link.venue
    for k in range(3):
        clock.advance(0.1)
        w.submit(I(f"r{k}", qty=5))
    w.pump()
    v.fill("r0", 5, D("4000")); v.fill("r1", 2, D("4001")); v.fill("r2", 5, D("3999.75"))
    w.pump()
    stmt = _statement_from(v, w)
    # statement disagrees on one quantity and misses one trade
    stmt[0] = replace(stmt[0], qty=4.0)
    del stmt[-1]
    wr = w.reconcile("2025-06-27", v.drop_copy, stmt, statement_positions={"ES": 11})
    assert wr.report.breaks and wr.report.signoff_blocked and not wr.clean
    assert {"QTY_MISMATCH", "MISSING_IN_STATEMENT", "POSITION_MISMATCH"} <= wr.report.kinds()
    with pytest.raises(recon_mod.SignOffBlocked):
        w.sign_off(wr, "alice")
    am = AlertManager(w.gateway, audit_append=w.audit_append, clock=clock)
    am.check_recon(wr.report)
    clock.advance(1)
    d = w.submit(I("after"))
    assert not d.accepted and "halt" in d.failed and "after" not in v.orders
    assert {"alert", "halt", "recon_report", "recon_signoff"} <= set(kinds(w)) and w.audit.verify().ok
    w.gateway.clear_halt("ALERT:RECON_BREAK:2025-06-27", "bob")
    clock.advance(1)
    assert w.submit(I("after2")).accepted


def test_recon_keeper_disagreement_blocks_signoff() -> None:
    w, link, _ = build()
    v = link.venue
    w.submit(I("k", qty=5))
    w.pump()
    v.fill("k", 5, D("4000"))
    w.pump()
    # the keeper is only moved by state-machine deltas; a foreign delta simulates a corrupted keeper
    from src.oms.types import FillDelta
    w.oms.positions.apply(FillDelta("ghost", "ES", 1, D("4000"), "k"))
    wr = w.reconcile("2025-06-27", v.drop_copy, _statement_from(v, w))
    assert not wr.report.items and not wr.keeper_matches and not wr.clean
    with pytest.raises(recon_mod.SignOffBlocked):
        w.sign_off(wr, "alice")
    assert w.audit.records()[-1].kind == "recon_signoff" and w.audit.records()[-1].payload["ok"] is False
    # drop copy may also be given as ExecRecords
    wr2 = w.reconcile("2025-06-27", _statement_from(v, w), _statement_from(v, w))
    assert not wr2.report.items


def test_exec_record_conversion_covers_corrections_and_ignores_non_trades() -> None:
    v = SimVenue()
    o = Order("c1", "ES", Side.BUY, 5, OrdType.LIMIT, D("4000"))
    v.accept(o)
    v.fill("c1", 2, D("4000"))
    v.correct("c1", "X2", 3, D("4000.5"))
    v.status("c1")
    recs = exec_records_from_messages(v.sent)
    assert [r.exec_type for r in recs] == ["F", "G"] and recs[1].ref_exec_id == "X2" and recs[1].qty == 3.0
    log = AuditLog(clock=_counter())
    from src.oms.replay import Oms
    oms = Oms(log)
    oms.submit(o)
    for m in v.sent:
        oms.on_report(m)
    oms.on_report(v.sent[1])  # duplicate -> not applied -> not in the OMS leg
    assert [r.exec_id for r in exec_records_from_log(log.records())] == ["X2", "X3"]


# ------------------------------------------------------------------------------------ restart / recovery (C6)
def test_restart_rebuilds_book_positions_and_gateway_view_from_single_log() -> None:
    log = AuditLog(clock=_counter())
    link = SimExchangeLink()
    clock = FakeClock()
    w = WiredOms.build(log, limits(), link, clock=clock)
    w.gateway.set_reference_price("ES", 4000.0)
    w.enable_trading(ticket())
    v = link.venue
    for k in range(4):
        clock.advance(0.1)
        w.submit(I(f"s{k}", qty=8, ot="MARKET" if k == 3 else "LIMIT"))
    w.pump()
    v.fill("s0", 8, D("4000")); v.fill("s1", 3, D("4000.25")); v.cancel("s2")
    w.pump()
    v.fill("s1", 1, D("4000.5"))                 # sent while we are down: lost until recovery
    before = w.snapshot()
    # --- restart from the SAME log --------------------------------------------------------------
    w2 = WiredOms.restore(log, limits(), link, clock=clock, ref_prices={"ES": 4000.0})
    assert w2.snapshot() == before
    assert w2.oms.positions.positions() == {"ES": 11} and w2.gateway.positions["ES"] == 11.0
    assert w2.gateway.open_orders == {"s1": 5.0, "s3": 8.0}      # working orders only, leaves from the book
    assert not w2.gateway.trading_enabled                         # needs a fresh deploy ticket (C9)
    rep = w2.recover("restart")
    assert rep.ok and sorted(rep.queried) == ["s1", "s3"] and not w2.oms.blocked
    assert w2.state("s1").cum_qty == 4 and w2.gateway.open_orders == {"s1": 4.0, "s3": 8.0}
    assert w2.gateway.positions["ES"] == 12.0
    from src.oms.recovery import query_before_action_violations
    assert query_before_action_violations(log.records()) == []
    assert log.verify().ok
    w2.enable_trading(ticket())
    clock.advance(1)
    d = w2.submit(I("post", qty=1))
    assert d.accepted and d.check("position_limit").value == 12 + 4 + 8 + 1
    # the whole day, both processes, is one chain and every order rebuilds from it
    for root in ("s0", "s1", "s2", "s3", "post"):
        assert rebuild_order(log.records(), root) == w2.state(root)
    assert "wiring_restored" in kinds(w2)


def test_restore_without_reference_price_fails_closed() -> None:
    log = AuditLog(clock=_counter())
    link = SimExchangeLink()
    w = WiredOms.build(log, limits(), link, clock=FakeClock())
    w.gateway.set_reference_price("ES", 4000.0)
    w.enable_trading(ticket())
    w.submit(I("mk", qty=2, ot="MARKET"))
    w.pump()
    w2 = WiredOms.restore(log, limits(), link, clock=FakeClock())   # no ref price for the open market order
    assert w2.gateway.open_orders == {} and "UNPRICED_OPEN_ORDER:mk" in w2.gateway.halts
    w2.gateway.set_reference_price("ES", 4000.0)
    w2.enable_trading(ticket())
    d = w2.submit(I("x"))
    assert not d.accepted and "halt" in d.failed


def test_build_with_kill_switch_attaches_it_to_the_facade() -> None:
    class FakeSwitch:
        switch_id, pid, engaged = "fake", 1, False
        def __init__(self): self.cancel = None; self.audit_append = None
        def attach(self, gw): self.cancel = gw.cancel_all
        def is_engaged(self): return self.engaged
    ks = FakeSwitch()
    w, link, clock = build()
    w2 = WiredOms.build(AuditLog(clock=_counter()), limits(), SimExchangeLink(), kill_switch=ks, clock=clock)
    assert ks.audit_append is w2.audit_append and ks.cancel == w2.cancel_all and w2.gateway.kill_switch is ks
    assert kinds(w2)[-1] == "kill_switch_attached" and [r for r in w2.audit.records() if r.kind == "wiring_built"][0].payload["kill_switch"]
    ks.engaged = True
    assert "kill_switch" in w2.submit(I("x")).failed
    w3 = WiredOms.build(AuditLog(clock=_counter()), limits(), SimExchangeLink())  # default (monotonic) gateway clock
    assert w3.gateway.clock is not clock


def test_pump_and_recover_need_a_sim_link() -> None:
    class Dead:
        def send_new(self, o): pass
        def send_cancel(self, c): pass
    w = WiredOms.build(AuditLog(clock=_counter()), limits(), Dead(), clock=FakeClock())
    with pytest.raises(TypeError):
        w.pump()
    with pytest.raises(TypeError):
        w.recover()


# ------------------------------------------------------------------------------------ deploy gate (C9)
def _manifest(root: Path, build_id: str = "b1") -> DeployManifest:
    return DeployManifest.build(root, deploy_relpaths(), build_id=build_id, nodes=("oms-1",),
                                approvals=(Approval("alice", "deployer"), Approval("bob", "reviewer")))


def test_enable_requires_ticket_for_this_manifest_and_matching_risk_hash(tmp_path: Path) -> None:
    assert set(deploy_relpaths()) == set(OMS_DEPLOY_FILES)
    m = _manifest(REPO)
    gate = DeployGate()
    good = gate.authorize(m, [NodeReport.from_dir("oms-1", REPO, deploy_relpaths(), build_id="b1", flags={})])
    assert good.ok
    assert m.files[RISK_YAML_REL] == sha256_of(REPO / RISK_YAML_REL)
    # a node whose risk.yaml differs from the reviewed one -> no ticket -> trading cannot be enabled
    node = tmp_path / "node"
    for rel in deploy_relpaths():
        (node / rel).parent.mkdir(parents=True, exist_ok=True)
        (node / rel).write_bytes((REPO / rel).read_bytes())
    (node / RISK_YAML_REL).write_text((REPO / RISK_YAML_REL).read_text().replace("max_order_qty: 50", "max_order_qty: 5000"))
    bad = gate.authorize(m, [NodeReport.from_dir("oms-1", node, deploy_relpaths(), build_id="b1", flags={})])
    assert not bad.ok and bad.ticket is None and any(RISK_YAML_REL in p for p in bad.problems)
    w, link, _ = build(enabled=False)
    with pytest.raises(PermissionError):
        w.enable_trading(bad.ticket, m)
    assert not w.gateway.trading_enabled
    # a ticket for ANOTHER manifest is refused for this one
    other = gate.authorize(_manifest(REPO, "b2"), [NodeReport.from_dir("oms-1", REPO, deploy_relpaths(), build_id="b2", flags={})])
    with pytest.raises(PermissionError, match="not issued for this manifest"):
        w.enable_trading(other.ticket, m)
    assert not w.gateway.trading_enabled
    # limits loaded from a different risk.yaml than the manifest hashes -> refused even with a valid ticket
    alt = tmp_path / "risk_alt.yaml"
    alt.write_text((REPO / RISK_YAML_REL).read_text().replace("max_order_qty: 50", "max_order_qty: 49"))
    w3 = WiredOms.build(AuditLog(clock=_counter()), RiskLimits.from_yaml(alt), SimExchangeLink(), clock=FakeClock())
    with pytest.raises(PermissionError, match="risk.yaml in manifest"):
        w3.enable_trading(good.ticket, m)
    assert not w3.gateway.trading_enabled
    # limits built from a dict (no file hash) cannot be enabled against a manifest at all
    from tests.fixtures.oms_safety.helpers import limits as dict_limits
    w4 = WiredOms.build(AuditLog(clock=_counter()), dict_limits(), SimExchangeLink(), clock=FakeClock())
    with pytest.raises(PermissionError, match="no config hash"):
        w4.enable_trading(good.ticket, m)
    # the right ticket for the right manifest with matching limits
    good2 = gate.authorize(m, [NodeReport.from_dir("oms-1", REPO, deploy_relpaths(), build_id="b1", flags={})])
    w.enable_trading(good2.ticket, m)
    assert w.gateway.trading_enabled
    en = [r for r in w.audit.records() if r.kind == "trading_enabled"][-1].payload
    assert en["manifest_digest"] == m.digest() and en["limits_hash"] == w.gateway.limits.config_hash
    assert w.audit.verify().ok


# ------------------------------------------------------------------------------------ adapters / units
def test_intent_to_order_and_audit_adapter_units() -> None:
    o = intent_to_order(OrderIntent("c", "ES", "SELL", 3.0, "LIMIT", 4000.25))
    assert o == Order("c", "ES", Side.SELL, 3, OrdType.LIMIT, D("4000.25"))
    assert intent_to_order(OrderIntent("c", "VX", "BUY", 1.0, "MARKET", None)).ord_type is OrdType.MARKET
    log = LockedAuditLog(AuditLog(clock=_counter()))
    a = SafetyAuditAdapter(log)
    a("free_kind", {"x": float("inf"), "s": {"b", "a"}, "t": (1, 2), "d": D("1.5"), "obj": object()})
    p = log.records()[-1].payload
    assert p["x"] == "inf" and p["s"] == ["a", "b"] and p["t"] == [1, 2] and p["d"] == "1.5" and p["obj"].startswith("<object")
    assert len(log) == 1 and log.head() == log.log.head()
    with pytest.raises(ValueError):
        a("Bad Kind", {})  # the core's kind rule still applies through the adapter
    with pytest.raises(ValueError):
        a("risk_decision", {"client_order_id": "q"})  # and so does the core's required-keys rule


def test_risk_decision_schema_is_the_core_schema_and_raw_append_works() -> None:
    """The judge wires RiskGateway(audit_append=AuditLog.append) directly (oms_safety.md): no adapter needed."""
    log = AuditLog(clock=_counter())
    from src.oms.risk_gateway import RiskGateway, SimVenue as GwSimVenue
    gw = RiskGateway(limits(), GwSimVenue(), audit_append=log.append, clock=FakeClock())
    gw.set_reference_price("ES", 4000.0)
    gw.enable_trading(ticket())
    assert gw.submit(I("ok", qty=1)).accepted
    assert not gw.submit(I("big", qty=51)).accepted
    assert not gw.submit(I("nan", qty=1, px=math.nan)).accepted   # non-finite floats are stringified, not a crash
    rd = [r.payload for r in log.records() if r.kind == "risk_decision"]
    assert [p["decision"] for p in rd] == ["accept", "reject", "reject"]
    assert rd[0]["check"] == "all" and rd[0]["limit_value"]["max_order_qty"] == 50.0 and rd[0]["observed"]["max_order_qty"] == 1.0
    assert (rd[1]["check"], rd[1]["limit_value"], rd[1]["observed"], rd[1]["cl_ord_id"]) == ("max_order_qty", 50.0, 51.0, "big")
    assert rd[2]["check"] == "order_sanity" and rd[2]["intent"]["limit_price"] == "nan"
    assert all(p["limits_hash"] == gw.limits.config_hash and p["limits_version"] == gw.limits.version for p in rd)
    assert log.verify().ok
    # the schema function itself, on a hand-built decision
    dec = RiskDecision("q", False, (CheckResult("a", True, 1, 2), CheckResult("b", False, 9, 3), CheckResult("c", False, 0, 0)))
    p = risk_decision_payload(I("q"), dec, limits_version="v", limits_hash="h", gateway_clock=1.0)
    assert (p["cl_ord_id"], p["decision"], p["check"], p["limit_value"], p["observed"]) == ("q", "reject", "b", 3, 9)
    assert {"cl_ord_id", "check", "limit_value", "observed", "decision"} <= p.keys()


def test_bridge_is_the_only_object_that_defines_venue_methods_and_never_calls_them() -> None:
    import ast
    tree = ast.parse((REPO / "src" / "oms" / "wiring.py").read_text())
    calls = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert not calls & {"submit_new_order", "cancel_order", "replace_order"}
    assert "__venue" not in (REPO / "src" / "oms" / "wiring.py").read_text()
    defs = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert {"submit_new_order", "cancel_order", "replace_order"} <= defs


def test_bridge_books_before_sending_and_cancel_logs_request() -> None:
    from src.oms.replay import Oms
    log = AuditLog(clock=_counter())
    link = SimExchangeLink()
    b = OmsVenueBridge(Oms(log), link)
    b.submit_new_order(OrderIntent("z", "ES", "BUY", 1.0, "LIMIT", 4000.0))
    assert b.oms.state("z").ord_status is OrdStatus.PENDING_NEW and "z" in link.venue.orders
    b.cancel_order("z")
    assert [r.kind for r in log.records()] == ["new_order", "cancel_request"] and link.cancels == ["z"]
    # cancel of an unknown / finished / never-sent order
    with pytest.raises(KeyError):
        b.cancel_order("nope")
    for m in link.venue.sent:  # the New ack, then the cancel the exchange sent on that request
        assert isinstance(b.oms.on_report(m), Applied)
    assert b.oms.state("z").ord_status is OrdStatus.CANCELED
    b.cancel_order("z")                 # finished at the venue: the link answers with a 35=9, not a cancel
    assert isinstance(link.venue.sent[-1], type(link.venue.drop_copy[-1])) and link.venue.sent[-1].to_dict()["msg_type"] == "9"
    b.oms.submit(Order("lost", "ES", Side.BUY, 1, OrdType.LIMIT, D("4000")))
    b.cancel_order("lost")              # never reached the exchange: nothing to cancel there
    assert link.cancels[-1] == "lost"
