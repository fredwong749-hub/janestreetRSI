"""C5: kill switch drills (independent process, <1 s reject+cancel, audited, manual-only re-arm)."""

from __future__ import annotations

import ast
import json
import os
import signal
import stat
import time
from pathlib import Path

import pytest

from src.oms.kill_switch import KillSwitch, rearm_phrase
from src.oms.risk_gateway import InMemoryAudit
from tests.fixtures.oms_safety.helpers import intent, make_gateway

REPO = Path(__file__).resolve().parents[1]
N_DRILLS = 25
OPEN_PER_DRILL = 30


@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    audit = InMemoryAudit()
    ks = KillSwitch("ks-test", audit_append=audit, channel_dir=tmp_path_factory.mktemp("ops")).start()
    gw, venue, gw_audit, clock = make_gateway(kill_switch=ks)
    ks.attach(gw)
    yield ks, gw, venue, audit, clock
    ks.stop()


def _human_rearm(ks: KillSwitch, operator: str = "alice"):
    msg = json.loads(ks.operator_channel.read_text())  # the person reads the out-of-band channel
    return ks.rearm(operator, msg["code"], msg["phrase"])


def _fill_book(gw, clock, n):
    ids = []
    for _ in range(n):
        clock.advance(0.06)  # stay under 20 orders / s
        o = intent(qty=1)
        assert gw.submit(o).accepted
        ids.append(o.client_order_id)
    return ids


def test_kill_switch_is_a_separate_process(rig):
    ks, *_ = rig
    assert ks.pid is not None and ks.pid != os.getpid()
    assert not ks.is_engaged()


def test_kill_switch_drills_timed(rig, capsys):
    ks, gw, venue, audit, clock = rig
    times = []
    for i in range(N_DRILLS):
        ids = _fill_book(gw, clock, OPEN_PER_DRILL)
        rec = ks.trigger(f"drill-{i}", source="drill")
        # new orders rejected immediately after trigger returns
        d = gw.submit(intent())
        assert not d.accepted and "kill_switch" in d.failed
        assert sorted(rec.cancelled) == sorted(ids)  # every open order got a cancel
        assert set(ids) <= set(venue.cancelled)
        assert rec.elapsed_s < 1.0 and rec.within_budget and rec.flag_latency_s <= rec.elapsed_s
        times.append(rec.elapsed_s)
        for cid in ids:
            gw.on_order_done(cid, "cancel_ack")
        assert _human_rearm(ks).ok
        assert not ks.is_engaged()
        assert gw.submit(intent()).accepted
        gw.cancel_all("cleanup")
        for cid in list(gw.open_orders):
            gw.on_order_done(cid)
    engaged = [p for k, p in audit.records if k == "kill_engaged"]
    assert len(engaged) >= N_DRILLS
    assert all(p["n_cancelled"] == OPEN_PER_DRILL and p["max_seconds"] == 1.0 for p in engaged[-N_DRILLS:])
    with capsys.disabled():
        print(
            f"\n[C5 drill] n={len(times)} open_orders/drill={OPEN_PER_DRILL} "
            f"max={max(times) * 1e3:.2f} ms median={sorted(times)[len(times) // 2] * 1e3:.2f} ms "
            f"min={min(times) * 1e3:.2f} ms budget=1000 ms"
        )
    assert max(times) < 1.0


def test_automatic_rearm_attempts_all_fail(rig, tmp_path):
    ks, gw, venue, audit, clock = rig
    assert not ks.rearm("alice", "deadbeef", "x").ok  # not engaged: nothing to re-arm
    ks.trigger("auto-rearm-test")
    msg = json.loads(ks.operator_channel.read_text())
    assert stat.S_IMODE(os.stat(ks.operator_channel).st_mode) == 0o600
    attempts = [
        ("system", msg["code"], msg["phrase"]),  # automated principals, even with the right code
        ("alerts", msg["code"], msg["phrase"]),
        ("oms", msg["code"], msg["phrase"]),
        ("", msg["code"], msg["phrase"]),
        ("AUTO", msg["code"], msg["phrase"]),
        (None, msg["code"], msg["phrase"]),
        ("alice", None, msg["phrase"]),  # no code
        ("alice", "0" * 16, msg["phrase"]),  # guessed code
        ("alice", msg["code"], None),  # no confirmation
        ("alice", msg["code"], "RE-ARM"),  # wrong phrase
        ("alice", msg["code"], rearm_phrase("ks-test", msg["trip_seq"] - 1)),  # phrase of an older trip
    ]
    for op, code, phrase in attempts:
        r = ks.rearm(op, code, phrase)
        assert not r.ok, (op, code, phrase)
        assert ks.is_engaged()
        assert "kill_switch" in gw.submit(intent()).failed
    time.sleep(1.5)  # no timer re-arms it
    assert ks.is_engaged()
    old_code = msg["code"]
    assert _human_rearm(ks).ok
    ks.trigger("replay-test")
    new = json.loads(ks.operator_channel.read_text())
    assert new["trip_seq"] == msg["trip_seq"] + 1
    assert not ks.rearm("alice", old_code, new["phrase"]).ok  # replayed code from an earlier trip
    assert not ks.rearm("alice", old_code, msg["phrase"]).ok
    assert _human_rearm(ks, "bob").ok
    assert not ks.rearm("bob", new["code"], new["phrase"]).ok  # single use, and not engaged anymore
    fails = [p for k, p in audit.records if k == "kill_rearm" and not p["ok"]]
    assert len(fails) >= len(attempts) + 3
    assert any("automatic re-arm refused" in p["why"] for p in fails)


def test_retrip_while_engaged_keeps_code(rig):
    ks, gw, *_ = rig
    ks.trigger("a")
    c1 = json.loads(ks.operator_channel.read_text())
    ks.trigger("b")
    assert json.loads(ks.operator_channel.read_text()) == c1
    assert _human_rearm(ks).ok


def test_every_kill_action_audited(rig):
    ks, gw, venue, audit, clock = rig
    kinds = set(audit.kinds())
    assert {"kill_switch_started", "kill_trigger", "kill_engaged", "kill_rearm_attempt", "kill_rearm"} <= kinds
    e = next(p for k, p in audit.records if k == "kill_engaged")
    assert {"elapsed_s", "flag_latency_s", "cancelled", "reason", "trip_seq", "within_budget"} <= set(e)


def test_dead_kill_process_fails_closed(tmp_path):
    ks = KillSwitch("ks-dead", channel_dir=tmp_path)
    assert ks.is_engaged()  # not started yet: fail closed
    ks.start()
    gw, *_ = make_gateway(kill_switch=ks)
    assert gw.submit(intent()).accepted
    os.kill(ks.pid, signal.SIGKILL)
    deadline = time.monotonic() + 5
    while ks._proc.is_alive() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert ks.is_engaged()
    assert "kill_switch" in gw.submit(intent()).failed
    time.sleep(0.5)
    assert "kill_switch_process_dead" in ks.audit_append.kinds()
    ks.stop()


class _BrokenGateway:
    def cancel_all(self, reason):
        raise RuntimeError("venue down")


def test_cancel_failure_is_recorded_and_flag_stays(tmp_path):
    audit = InMemoryAudit()
    ks = KillSwitch("ks-broken", audit_append=audit, channel_dir=tmp_path).start()
    try:
        ks.attach(_BrokenGateway())
        rec = ks.trigger("x")
        assert not rec.within_budget and ks.is_engaged()
        e = [p for k, p in audit.records if k == "kill_engaged"][-1]
        assert "venue down" in e["cancel_error"]
    finally:
        ks.stop()


def test_trigger_without_attached_gateway(tmp_path):
    ks = KillSwitch("ks-bare", channel_dir=tmp_path).start()
    try:
        rec = ks.trigger("x")
        assert rec.cancelled == [] and ks.is_engaged()
    finally:
        ks.stop()


def test_no_code_path_calls_rearm():
    """Architecture: re-arm is never called from src/ (no automatic recovery path exists)."""
    for f in sorted((REPO / "src").rglob("*.py")):
        tree = ast.parse(f.read_text())
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
                assert n.func.attr != "rearm", f"{f}: {ast.unparse(n)}"
                if n.func.attr == "clear_halt":
                    pytest.fail(f"{f}: automatic clear_halt {ast.unparse(n)}")


def test_timeout_when_process_unresponsive(tmp_path):
    ks = KillSwitch("ks-to", channel_dir=tmp_path).start()
    try:
        os.kill(ks.pid, signal.SIGSTOP)
        with pytest.raises(TimeoutError):
            ks.rearm("alice", "x", "y", timeout=0.3)
        os.kill(ks.pid, signal.SIGCONT)
    finally:
        ks.stop()
