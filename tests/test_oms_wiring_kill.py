"""INFRA-C-000003 wiring: the kill switch (separate process) drives the CORE book through the gateway,
and its records land in the same hash chain as commands, reports and risk decisions."""
from __future__ import annotations

import json
from decimal import Decimal

import pytest

from src.oms.audit import AuditLog
from src.oms.deploy_gate import Approval, DeployGate, DeployManifest, NodeReport
from src.oms.kill_switch import KillSwitch
from src.oms.replay import rebuild_order
from src.oms.risk_gateway import OrderIntent, RiskLimits
from src.oms.types import OrdStatus
from src.oms.wiring import SimExchangeLink, WiredOms
from tests.fixtures.oms_safety.helpers import FakeClock

N_OPEN = 12


def _counter():
    n = [0]

    def tick() -> int:
        n[0] += 1
        return n[0]
    return tick


def _ticket(w: WiredOms):
    m = DeployManifest(build_id="k", files={}, nodes=("n1",), approvals=(Approval("alice", "deployer"), Approval("bob", "reviewer")))
    d = DeployGate(audit_append=w.audit_append).authorize(m, [NodeReport("n1", "k", {}, {})])
    assert d.ok
    return d.ticket


@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    log = AuditLog(clock=_counter())
    link = SimExchangeLink()
    clock = FakeClock()
    w = WiredOms.build(log, RiskLimits.from_yaml(), link, clock=clock)
    ks = KillSwitch("ks-wired", audit_append=w.audit_append, channel_dir=tmp_path_factory.mktemp("ops")).start()
    w.attach_kill_switch(ks)  # one adapter, one chain; gateway reads the flag; listener -> w.cancel_all
    w.gateway.set_reference_price("ES", 4000.0)
    w.enable_trading(_ticket(w))
    yield w, ks, link, clock
    ks.stop()


def _open_orders(w: WiredOms, clock: FakeClock, n: int, prefix: str) -> list[str]:
    ids = []
    for k in range(n):
        clock.advance(0.06)
        cid = f"{prefix}{k}"
        assert w.submit(OrderIntent(cid, "ES", "BUY", 1, "LIMIT", 4000.0)).accepted
        ids.append(cid)
    w.pump()
    assert all(w.state(c).ord_status is OrdStatus.NEW for c in ids)
    return ids


def _human_rearm(ks: KillSwitch):
    msg = json.loads(ks.operator_channel.read_text())
    return ks.rearm("alice", msg["code"], msg["phrase"])


def test_kill_drill_cancels_every_open_order_in_the_core_book(rig):
    w, ks, link, clock = rig
    ids = _open_orders(w, clock, N_OPEN, "k")
    link.venue.fill("k0", 1, Decimal("4000"))  # one of them fills before the kill
    w.pump()
    assert w.state("k0").ord_status is OrdStatus.FILLED
    open_before = sorted(w.gateway.open_orders)
    assert open_before == sorted(ids[1:])
    rec = ks.trigger("drill-wired", source="drill")
    assert sorted(rec.cancelled) == open_before and rec.within_budget and rec.elapsed_s < 1.0
    assert sorted(link.cancels[-len(open_before):]) == open_before
    # new orders are refused at once
    clock.advance(1)
    d = w.submit(OrderIntent("after-kill", "ES", "BUY", 1, "LIMIT", 4000.0))
    assert not d.accepted and "kill_switch" in d.failed and "after-kill" not in link.venue.orders
    # the exchange's cancels flow back through on_report: every open order is CANCELED in the core book
    w.pump()
    for c in ids[1:]:
        assert w.state(c).ord_status is OrdStatus.CANCELED, c
    assert w.state("k0").ord_status is OrdStatus.FILLED and w.gateway.open_orders == {}
    assert w.oms.positions.positions() == {"ES": 1}
    # ONE chain: kill_trigger / kill (core contract) / kill_engaged / cancel_request / report / risk_decision
    kinds = [r.kind for r in w.audit.records()]
    for k in ("kill_switch_started", "kill_trigger", "kill", "kill_engaged", "cancel_all", "cancel_request", "report", "risk_decision"):
        assert k in kinds, k
    kill = [r for r in w.audit.records() if r.kind == "kill"][-1].payload
    assert kill["action"] == "cancel_all" and kill["actor"] == "kill_switch" and sorted(kill["cl_ord_ids"]) == open_before
    engaged = [r for r in w.audit.records() if r.kind == "kill_engaged"][-1].payload
    assert engaged["n_cancelled"] == len(open_before) and engaged["within_budget"] and engaged["max_seconds"] == 1.0
    assert w.audit.verify().ok
    for c in ids:
        assert rebuild_order(w.audit.records(), c) == w.state(c)
        assert any(r.kind == "kill" for r in w.audit.reconstruct(c)) == (c != "k0")


def test_automatic_rearm_fails_and_human_rearm_restores_trading(rig):
    w, ks, link, clock = rig
    assert ks.is_engaged()
    msg = json.loads(ks.operator_channel.read_text())
    assert not ks.rearm("system", msg["code"], msg["phrase"]).ok
    assert not ks.rearm("alice", "0000", msg["phrase"]).ok
    assert ks.is_engaged()
    assert _human_rearm(ks).ok and not ks.is_engaged()
    clock.advance(1)
    assert w.submit(OrderIntent("post-rearm", "ES", "BUY", 1, "LIMIT", 4000.0)).accepted
    w.pump()
    assert w.state("post-rearm").ord_status is OrdStatus.NEW
    kinds = [r.kind for r in w.audit.records()]
    assert kinds.count("kill_rearm_attempt") >= 3 and "kill_rearm" in kinds and w.audit.verify().ok


def test_repeated_drills_stay_within_budget(rig):
    w, ks, link, clock = rig
    for i in range(5):
        ids = _open_orders(w, clock, 6, f"d{i}-")
        rec = ks.trigger(f"drill-{i}", source="drill")
        assert sorted(rec.cancelled) == sorted(ids + (["post-rearm"] if i == 0 else [])) and rec.within_budget
        w.pump()
        assert all(w.state(c).ord_status is OrdStatus.CANCELED for c in ids)
        assert _human_rearm(ks).ok
        clock.advance(1)
    assert w.gateway.open_orders == {} and w.audit.verify().ok
