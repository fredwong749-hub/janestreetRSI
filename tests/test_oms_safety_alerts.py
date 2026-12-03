"""C11: critical alerts (recon break, stale market data, loss limit) halt new orders in 100% of injected cases."""

from __future__ import annotations

import json
import random

import pytest

from src.oms.alerts import CRITICAL_KINDS, Alert, AlertManager
from src.oms.recon import ExecRecord, reconcile
from tests.fixtures.oms_safety.helpers import FIXTURES, FakeClock, intent, make_gateway

DAY = json.loads((FIXTURES / "recon_clean_day.json").read_text())


def _rig():
    clock = FakeClock()
    gw, venue, audit, _ = make_gateway(clock=clock)
    notes = []
    am = AlertManager(gw, audit_append=audit, notifiers=[notes.append], clock=clock)
    return gw, venue, audit, clock, am, notes


def _halted(gw) -> bool:
    d = gw.submit(intent())
    return not d.accepted and "halt" in d.failed


def _recon(mutate=None):
    feeds = {s: [dict(t) for t in DAY["trades"]] for s in ("oms", "dropcopy", "statement")}
    if mutate:
        mutate(feeds)
    return reconcile(DAY["trade_date"], *[[ExecRecord.from_dict(d) for d in feeds[s]] for s in feeds],
                     opening_positions=DAY["opening_positions"], statement_positions=DAY["closing_positions"])


@pytest.mark.parametrize("kind", sorted(CRITICAL_KINDS))
@pytest.mark.parametrize("given_sev", ["CRITICAL", "WARNING", "INFO"])
def test_critical_kind_always_halts_even_if_mislabelled(kind, given_sev):
    gw, venue, audit, clock, am, notes = _rig()
    assert gw.submit(intent()).accepted
    a = am.raise_alert(Alert(kind, given_sev, "injected"))
    assert a.severity == "CRITICAL"
    assert _halted(gw) and len(venue.sent) == 1
    assert notes and notes[0].kind == kind


def test_unknown_severity_is_treated_as_critical():
    gw, *_, am, _ = _rig()
    am.raise_alert(Alert("SOMETHING", "LOUD", "x"))
    assert _halted(gw)


def test_non_critical_alert_does_not_halt():
    gw, *_, am, _ = _rig()
    am.raise_alert(Alert("SLOW_DISK", "WARNING", "x"))
    assert gw.submit(intent()).accepted


def test_halt_happens_even_if_notifier_fails():
    gw, venue, audit, clock, *_ = _rig()

    def boom(a):
        raise ConnectionError("smtp down")

    am = AlertManager(gw, audit_append=audit, notifiers=[boom], clock=clock)
    am.raise_alert(Alert("LOSS_LIMIT", "CRITICAL", "x"))
    assert _halted(gw)
    assert "alert_notify_failed" in audit.kinds()


def test_halt_persists_until_human_clears():
    gw, venue, audit, clock, am, _ = _rig()
    a = am.raise_alert(Alert("STALE_MARKET_DATA", "CRITICAL", "x", "ES"))
    clock.advance(3600)
    assert _halted(gw)
    with pytest.raises(PermissionError):
        gw.clear_halt(a.halt_reason, "alerts")
    gw.clear_halt(a.halt_reason, "alice")
    gw.set_reference_price("ES", 4000.0)
    assert gw.submit(intent()).accepted


def test_stale_market_data_boundary():
    gw, venue, audit, clock, am, _ = _rig()  # refs set at clock.t; stale after 5.0 s
    clock.advance(5.0)
    assert am.check_market_data() == [] and gw.submit(intent()).accepted
    clock.advance(1e-6)
    out = am.check_market_data()
    assert {a.key for a in out} == {"ES", "VX"} and _halted(gw)


def test_missing_market_data_is_stale():
    gw, *_, am, _ = _rig()
    out = am.check_market_data(["VX.F.2025-07-16"])
    assert len(out) == 1 and _halted(gw)


def test_recon_break_halts_and_review_only_does_not():
    gw, *_, am, _ = _rig()
    assert am.check_recon(_recon()) == []
    t0 = DAY["trades"][0]

    def correction(feeds):
        for s in feeds:
            feeds[s].append({"exec_id": f"C-{s}", "exec_type": "G", "ref_exec_id": t0["exec_id"], "order_id": t0["order_id"],
                             "instrument": t0["instrument"], "side": t0["side"], "qty": t0["qty"], "price": t0["price"] + 0.25})

    out = am.check_recon(_recon(correction))
    assert out[0].severity == "WARNING" and gw.submit(intent()).accepted
    out = am.check_recon(_recon(lambda f: f["dropcopy"].pop(3)))
    assert out[0].kind == "RECON_BREAK" and _halted(gw)


def test_loss_limit_boundary():
    gw, *_, am, _ = _rig()
    assert am.check_daily_loss(-250_000.0) == [] and gw.submit(intent()).accepted
    out = am.check_daily_loss(-250_000.01)
    assert out[0].kind == "LOSS_LIMIT" and _halted(gw)


def test_injected_critical_alerts_halt_100pct():
    """Randomised injection campaign across the three monitors: every injected case halts new orders."""
    rng = random.Random(11)
    n = halted = 0
    for _ in range(300):
        gw, venue, audit, clock, am, _ = _rig()
        kind = rng.choice(["stale", "missing_ref", "recon", "loss"])
        if kind == "stale":
            clock.advance(5.0 + rng.uniform(1e-6, 100))
            am.check_market_data()
        elif kind == "missing_ref":
            am.check_market_data([f"VX.F.2025-0{rng.randint(7, 9)}-16"])
        elif kind == "recon":
            src = rng.choice(["oms", "dropcopy", "statement"])
            i = rng.randrange(len(DAY["trades"]))
            am.check_recon(_recon(lambda f: f[src].pop(i)))
        else:
            am.check_daily_loss(-250_000.0 - rng.uniform(0.01, 1e6))
        n += 1
        halted += _halted(gw)
        assert len(venue.sent) == 0
    assert n == 300 and halted == n
