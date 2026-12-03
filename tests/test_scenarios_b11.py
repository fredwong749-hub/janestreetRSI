"""B11: scenario tests. Every expectation below is computed BY HAND from the fixture numbers in
src/backtest/scenarios.py (the arithmetic is in the comments) and compared with the engine's output.

A scenario that exposes missing engine behaviour is ``xfail(strict=True)`` (``ENGINE_GAPS``) and reported to the
orchestrator; the expectation is NOT bent to the engine. The held-roll scenarios pass since INFRA-B-000004 (roll legs
at the last / first print, docs/infra/engine.md 'Rolls'); the expiry scenario passes since INFRA-B-000005 (final
cash settlement at the SOQ, 'Expiry'). ``ENGINE_GAPS`` is empty today.
"""
from __future__ import annotations

import pytest

from src.backtest.scenarios import _eq, list_scenarios, run_scenario

HAND = {
    # buy 1 VX.c.0 on bar 13:30 (now 13:31:01) -> open of bar 13:32 = 14.60; roll out of F1 at its last print 15.00,
    # into F2 at its first print 16.30; last close 16.50:  (15.00-14.60)*1000 + (16.50-16.30)*1000 = 400 + 200 = 600
    "vx_monthly_roll": {"net_pnl": 600.0, "final_position": 1, "n_roll_held": 1},
    # buy 1 VX.F.2024-03-20 -> 14.60; final settlement at the SOQ 15.35 = one settlement fill (sell 1 at 15.35 at the
    # end of the contract's last bar, 11:02 + 1 min): (15.35-14.60)*1000 = 750, position 0
    "vx_expiry_soq": {"net_pnl": 750.0, "final_position": 0,
                      "fills": [("2024-03-19T13:32", "buy", 1, 14.60), ("2024-03-20T11:03", "sell", 1, 15.35)]},
    # buy 1 ES.c.0 -> 5152; roll ESH4 out at 5162, ESM4 in at 5215, last close 5220: (5162-5152)*50 + (5220-5215)*50
    # = 500 + 250 = 750
    "es_quarterly_roll": {"net_pnl": 750.0, "final_position": 1, "n_roll_held": 1},
    # buy fills on the 09:30 opening print 5105 + (12.50 spread + 2.553 impact)/50 = 5105.30106 (impact
    # 0.01*sqrt(1/1e6)*5106*50); sell at 5110 - (12.50 + 2.5545)/50 = 5109.69891 (impact 0.01*0.001*5109*50);
    # fees 2.33 per side; pnl = (5109.69891-5105.30106)*50 - 4.66 = 219.8925 - 4.66 = 215.2325
    "opening_auction": {"net_pnl": 215.2325, "final_position": 0, "fees": 4.66,
                        "fills": [("2024-03-04T14:30", "buy", 1, 5105.30106), ("2024-03-04T14:33", "sell", 1, 5109.69891)]},
    # buy before a 5-minute no-bar halt fills on the reopening bar 15:08 at 5095; the sell sent into 12 'halt' bars
    # expires after max_wait_bars = 10; final close 5093: (5093-5095)*50 = -100
    "trading_halt": {"net_pnl": -100.0, "final_position": 1, "order_status": ["filled", "expired"],
                     "fills": [("2024-03-04T15:08", "buy", 1, 5095.0)]},
    # buy -> 6002; 2024-11-29 settles at the 13:00 ET early close (12:59 bar close 6005): (6005-6002)*50 = 150;
    # 2024-12-02 settles 6025: (6025-6005)*50 = 1000; net 1150
    "cme_early_close": {"net_pnl": 1150.0, "final_position": 1, "fills": [("2024-11-29T17:57", "buy", 1, 6002.0)],
                        "settlements": [("2024-11-29T17:59", 6005.0), ("2024-12-02T14:32", 6025.0)],
                        "pnl_daily": {"2024-11-29": 150.0, "2024-12-02": 1000.0}},
    # INFRA-B-000006, one book over bars_1m (ES.c.0, 60 s) and futures_daily (VX.F.2024-11-20, 86400 s, Cboe-style
    # rows visible the next day 14:00 UTC). (a) buy 1 VX decided on the ES bar 11-18 14:30 (now 14:31:01): eligible
    # from the first VX row labelled >= 14:31:01 = 11-19 00:00 UTC; it fills at that row's open 16.50 when the row is
    # visible (11-20 14:00), fill ts = the 11-19 session open 08:30 CST = 14:30 UTC; 11-19 settles on the row at
    # 16.70 (15:00 CST = 21:00 UTC): (16.70 - 16.50) * 1000 = 200. (b) buy 1 ES decided on the VX 11-19 event (now
    # 11-20 14:00): first ES bar labelled >= 14:00 = 11-20 14:30, fills 5950; ES 11-20 settles 5955: 250.
    # (c) the 11-20 VX row is the expiry row: the sell sent on it expires (contract_expired); final settlement sells 1
    # at the SOQ 17.00 at the 11-20 settle time: (17.00 - 16.70) * 1000 = 300 -> 11-20 = 550; ES stays long.
    # (d) ES 11-21 settles 5962: 350; early close 11-29 settles at the 17:59 bar 5975: 650; 12-02 5995: 1000.
    # net 2750 = VX 500 + ES 2250; 11-15 / 11-18 carry zero settlements.
    "mixed_es_vx_daily": {"net_pnl": 2750.0, "final_positions": {"ES.c.0": 1}, "n_expiry_settled": 1,
                          "pnl_by_instrument": {"ES.c.0": 2250.0, "VX.F.2024-11-20": 500.0},
                          "fills_by_instrument": [("2024-11-19T14:30", "VX.F.2024-11-20", "buy", 1, 16.50),
                                                  ("2024-11-20T14:30", "ES.c.0", "buy", 1, 5950.0),
                                                  ("2024-11-20T21:00", "VX.F.2024-11-20", "sell", 1, 17.00)],
                          "order_status": ["filled", "filled", "expired"],
                          "settlements_by_instrument": [("2024-11-15T21:00", "VX.F.2024-11-20", 16.05, "daily"),
                                                        ("2024-11-18T14:31", "ES.c.0", 5902.0, "daily"),
                                                        ("2024-11-18T21:00", "VX.F.2024-11-20", 16.25, "daily"),
                                                        ("2024-11-19T21:00", "VX.F.2024-11-20", 16.70, "daily"),
                                                        ("2024-11-20T14:31", "ES.c.0", 5955.0, "daily"),
                                                        ("2024-11-20T21:00", "VX.F.2024-11-20", 17.00, "expiry"),
                                                        ("2024-11-21T14:30", "ES.c.0", 5962.0, "daily"),
                                                        ("2024-11-29T17:59", "ES.c.0", 5975.0, "daily"),
                                                        ("2024-12-02T14:30", "ES.c.0", 5995.0, "daily")],
                          "pnl_daily": {"2024-11-15": 0.0, "2024-11-18": 0.0, "2024-11-19": 200.0, "2024-11-20": 550.0,
                                        "2024-11-21": 350.0, "2024-11-29": 650.0, "2024-12-02": 1000.0}},
}

ENGINE_GAPS: dict[str, str] = {}


def test_list_scenarios_covers_the_rubric() -> None:
    assert list_scenarios() == list(HAND)


def _params():
    for n in HAND:
        marks = [pytest.mark.xfail(strict=True, reason=ENGINE_GAPS[n])] if n in ENGINE_GAPS else []
        yield pytest.param(n, marks=marks, id=n)


@pytest.mark.parametrize("name", list(HAND))
def test_module_expectation_equals_hand_computation(name, tmp_path) -> None:
    """The expectation shipped in scenarios.py is the hand computation above (guards against an expectation that
    was silently derived from the engine)."""
    r = run_scenario(name, tmp_path)
    assert _eq(r["expected"], HAND[name]), (r["expected"], HAND[name])
    assert set(r["actual"]) == set(HAND[name])


@pytest.mark.parametrize("name", list(_params()))
def test_engine_equals_hand_computation(name, tmp_path) -> None:
    r = run_scenario(name, tmp_path)
    assert r["match"] is True, f"{name}: expected {r['expected']} actual {r['actual']}"
    assert _eq(r["actual"], HAND[name])


def test_expiry_scenario_settles_at_the_soq_into_the_expiry_date(tmp_path) -> None:
    """The final settlement is a settlements row of kind 'expiry' at the SOQ and lands in the expiry date's pnl_daily:
    03-19 daily settlement 14.80 -> (14.80-14.60)*1000 = 200; 03-20 SOQ (15.35-14.80)*1000 = 550."""
    soq = run_scenario("vx_expiry_soq", tmp_path / "c")["actual_full"]
    assert soq["settlements"] == [("2024-03-19T13:34", 14.80), ("2024-03-20T11:03", 15.35)]
    assert _eq(soq["pnl_daily"], {"2024-03-19": 200.0, "2024-03-20": 550.0})
    assert soq["n_roll_held"] == 0 and soq["order_status"] == ["filled"]


def test_roll_scenarios_log_the_two_roll_legs_at_the_boundary_prints(tmp_path) -> None:
    """The roll is two fills (order_id 0, tag 'roll'): out of the old contract at its last print, into the new one
    at its first print; the position is carried over unchanged and the calendar spread is not PnL."""
    vx = run_scenario("vx_monthly_roll", tmp_path / "a")["actual_full"]
    assert vx["fills"] == [("2024-03-19T13:32", "buy", 1, 14.60), ("2024-03-20T11:02", "sell", 1, 15.00),
                           ("2024-03-21T13:30", "buy", 1, 16.30)]
    es = run_scenario("es_quarterly_roll", tmp_path / "b")["actual_full"]
    assert es["fills"] == [("2024-03-14T13:32", "buy", 1, 5152.0), ("2024-03-15T12:02", "sell", 1, 5162.0),
                           ("2024-03-18T13:30", "buy", 1, 5215.0)]


def test_scenarios_write_only_under_tmp(tmp_path) -> None:
    run_scenario("trading_halt", tmp_path)
    assert (tmp_path / "trading_halt" / "canonical" / "bars_1m").is_dir()


def test_unknown_scenario_raises(tmp_path) -> None:
    with pytest.raises(KeyError):
        run_scenario("nope", tmp_path)
