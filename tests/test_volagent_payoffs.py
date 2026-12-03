"""VOL-ML-001: mark-free option payoffs on synthetic chains (exact numbers), cost model, baselines."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from src.volagent import payoffs as PY
from src.volagent import surface as SF

CP = PY.CostParams("test", opt_fee_side=1.5, opt_mult=100.0, es_side=10.0, es_mult=50.0)


def chain_rows(date, S, specs, sig=0.2, spread=0.2, strikes=None):
    """specs: [(root, expiry)]; Black-Scholes mids, vendor delta/iv present, flat spread."""
    rows = []
    d = pd.Timestamp(date)
    strikes = np.arange(1800, 2205, 5.0) if strikes is None else strikes
    for root, exp in specs:
        e = pd.Timestamp(exp)
        dte = (e - d).days
        tau = SF.tau_years(dte, root)
        for K in strikes:
            for cp in (0, 1):
                p = SF.bs_price(S, K, tau, sig, cp == 0)
                rows.append({"date": d, "root": root, "exp": e, "cp": cp, "K": K,
                             "bid": p - spread / 2 if p > spread else np.nan, "ask": p + spread / 2, "und": S,
                             "delta": SF.bs_delta(S, K, tau, sig, cp == 0), "iv": sig, "src": 0})
    return rows


def test_cost_params_from_costs_yaml():
    c = PY.cost_params()
    assert c.version == "costs-1.4.0"
    assert c.opt_fee_side == pytest.approx(0.83 + 0.05 + 0.65)
    assert c.es_side == pytest.approx(0.75 * 0.25 * 50 + 1.38 + 0.10 + 0.85)
    assert c.opt_mult == 100 and c.es_mult == 50


def test_p2_weekly_straddle_exact():
    # D = Mon 2017-03-06, E = Tue 03-07, SPXW Friday 03-10 settles at the SPX close of 03-10
    dates = pd.DatetimeIndex(["2017-03-06", "2017-03-07", "2017-03-08", "2017-03-09", "2017-03-10"])
    close = np.array([2000.0, 2000.0, 2010.0, 2020.0, 2030.0])
    rows = chain_rows("2017-03-07", 2000.0, [(1, "2017-03-10")])
    out = PY.p2_weekly(PY.Chain(pd.DataFrame(rows)), dates.to_numpy(), close, CP)
    assert out["valid"].iloc[0] and not out["valid"].iloc[-1]
    K = out["K"].iloc[0]
    assert K == 2000.0
    tau = SF.tau_years(3, 1)
    prem = SF.bs_price(2000, 2000, tau, 0.2, True) + SF.bs_price(2000, 2000, tau, 0.2, False)
    assert out["gross"].iloc[0] == pytest.approx(100 * (prem - 30.0))
    assert out["cost"].iloc[0] == pytest.approx(100 * 0.2 + 2 * 1.5)       # two half spreads of 0.1 + 2 fees


def test_p3_put_spread_exact_and_settlement():
    dates = pd.DatetimeIndex(["2017-03-06", "2017-03-07"])
    rows = chain_rows("2017-03-07", 2000.0, [(0, "2017-04-21")], strikes=np.arange(1500, 2205, 5.0))
    settle = pd.Series([1900.0], index=pd.DatetimeIndex(["2017-04-21"]))
    out = PY.p3_putspread(PY.Chain(pd.DataFrame(rows)), dates.to_numpy(), settle, CP)
    assert out["valid"].iloc[0]
    K1, K2 = out["K"].iloc[0], out["K2"].iloc[0]
    assert K2 < K1 < 2000
    tau = SF.tau_years(45, 0)
    assert abs(SF.bs_delta(2000, K1, tau, 0.2, False) + 0.25) < 0.01
    assert abs(SF.bs_delta(2000, K2, tau, 0.2, False) + 0.10) < 0.01
    m1, m2 = SF.bs_price(2000, K1, tau, 0.2, False), SF.bs_price(2000, K2, tau, 0.2, False)
    pay = max(K1 - 1900, 0) - max(K2 - 1900, 0)
    assert out["gross"].iloc[0] == pytest.approx(100 * ((m1 - m2) - pay))
    assert out["cost"].iloc[0] == pytest.approx(100 * 0.2 + 3.0)


def test_p1_hedged_straddle_with_constant_spot_is_pure_decay():
    """Spot never moves -> hedge P&L 0; gross = 100 x (entry mid - exit mid); ES cost = traded delta only."""
    days = pd.bdate_range("2017-03-06", periods=P1_N, freq="B")
    exp = "2017-05-19"
    rows = []
    for d in days[1:]:
        rows += chain_rows(d, 2000.0, [(0, exp)], strikes=np.arange(1900, 2105, 5.0))
    ch = PY.Chain(pd.DataFrame(rows))
    close = np.full(len(days), 2000.0)
    out = PY.p1_straddle(ch, days.to_numpy(), close, CP)
    assert out["valid"].iloc[0]
    E, X = days[1], pd.Timestamp(out["exit"].iloc[0])
    assert X == days[1 + PY.P1_HOLD]
    t0, t1 = SF.tau_years((pd.Timestamp(exp) - E).days, 0), SF.tau_years((pd.Timestamp(exp) - X).days, 0)
    st = lambda t: SF.bs_price(2000, 2000, t, 0.2, True) + SF.bs_price(2000, 2000, t, 0.2, False)  # noqa: E731
    assert out["gross"].iloc[0] == pytest.approx(100 * (st(t0) - st(t1)), rel=1e-9)
    # hedge trades: initial |delta|, daily changes (small: ATM straddle delta drifts with tau), unwind
    assert out["cost"].iloc[0] > 100 * 0.4 + 4 * 1.5


P1_N = 26


def test_p1_hedge_sign_offsets_the_short_straddle_delta():
    """A one-day spot jump after entry: the hedge (long straddle delta units) gains when S rises with positive delta."""
    days = pd.bdate_range("2017-03-06", periods=P1_N, freq="B")
    exp = "2017-05-19"
    rows = []
    for j, d in enumerate(days[1:], start=1):
        S = 2000.0 if j == 1 else 2050.0
        rows += chain_rows(d, S, [(0, exp)], strikes=np.arange(1850, 2205, 5.0))
    ch = PY.Chain(pd.DataFrame(rows))
    close = np.array([2000.0, 2000.0] + [2050.0] * (P1_N - 2))
    out = PY.p1_straddle(ch, days.to_numpy(), close, CP)
    tau = SF.tau_years((pd.Timestamp(exp) - days[1]).days, 0)
    K = out["K"].iloc[0]
    h0 = SF.bs_delta(2000, K, tau, 0.2, True) + SF.bs_delta(2000, K, tau, 0.2, False)
    tx = SF.tau_years((pd.Timestamp(exp) - pd.Timestamp(out["exit"].iloc[0])).days, 0)
    entry = SF.bs_price(2000, K, tau, 0.2, True) + SF.bs_price(2000, K, tau, 0.2, False)
    exitm = SF.bs_price(2050, K, tx, 0.2, True) + SF.bs_price(2050, K, tx, 0.2, False)
    assert out["gross"].iloc[0] == pytest.approx(100 * (entry - exitm) + h0 * 50 * 100, rel=1e-9)


def test_p4_strip_weights_and_runs():
    dates = pd.DatetimeIndex(["2017-03-06", "2017-03-07", "2017-03-08", "2017-03-09", "2017-03-10"])
    close = np.array([2000.0, 2000.0, 2000.0, 2000.0, 2000.0])
    rows = []
    for d in dates[1:]:
        rows += chain_rows(d, 2000.0, [(1, "2017-03-10")], strikes=np.arange(1900, 2105, 5.0))
    out = PY.p4_strip(PY.Chain(pd.DataFrame(rows)), dates.to_numpy(), close, CP)
    assert out["valid"].iloc[0] and out["n_strikes"].iloc[0] >= 4
    # spot unchanged, settles at 2000: the strip keeps (part of) its premium net of the ATM call's intrinsic 0
    assert out["gross"].iloc[0] > 0
    # option legs: 2 lots x half spread 0.1 x 100 + 2 lots x fee; plus a small ES hedge cost (strip delta != 0)
    assert 100 * 0.1 * 2 + 2 * 1.5 < out["cost"].iloc[0] < 100 * 0.1 * 2 + 2 * 1.5 + 10.0 * 2 * 0.5


def test_invalid_rows_when_quotes_one_sided():
    dates = pd.DatetimeIndex(["2017-03-06", "2017-03-07", "2017-03-10"])
    rows = pd.DataFrame(chain_rows("2017-03-07", 2000.0, [(1, "2017-03-10")]))
    rows["bid"] = np.nan
    out = PY.p2_weekly(PY.Chain(rows), dates.to_numpy(), np.array([2000.0, 2000.0, 2000.0]), CP)
    assert not out["valid"].any()


def test_baseline_lines_symmetry():
    idx = pd.bdate_range("2015-01-01", periods=200)
    rng = np.random.default_rng(1)
    pay = pd.DataFrame({"gross": rng.normal(10, 50, 200), "cost": np.full(200, 5.0), "valid": True}, index=idx)
    bl = PY.baseline_lines(pay, 5)
    assert bl["short_0x"]["sr"] == pytest.approx(-bl["long_0x"]["sr"])
    assert bl["short_1x"]["mean_usd"] == pytest.approx(pay["gross"].mean() - 5)
    assert bl["long_1x"]["mean_usd"] == pytest.approx(-pay["gross"].mean() - 5)
    assert math.isfinite(bl["short_0x"]["nw_t"]) and "post-2016" in bl["eras"]
