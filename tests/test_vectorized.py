"""Vectorized screener: causal shift, costs, screening-only flag."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.backtest.costs import CostModel
from src.backtest.vectorized import screen, signals_from_store

YAML = "configs/costs.yaml"


def test_known_answer_buy_and_hold_float_costs():
    ret = pd.Series([0.0, 0.01, -0.02, 0.03, 0.01])
    sig = pd.Series([1.0] * 5)
    out = screen(sig, ret, 0.0, lag=1)
    # position is 0 on bar 0 (nothing before it), 1 afterwards
    assert out["screening_only"] is True and out["status"] == "UNVALIDATED"
    assert out["total_pnl"] == pytest.approx(0.01 - 0.02 + 0.03 + 0.01)
    assert out["frictionless"] and out["n_trades"] == 1
    out2 = screen(sig, ret, 0.001, lag=1)
    assert out2["total_pnl"] == pytest.approx(0.03 - 0.001)         # one entry of 1.0 units
    assert not out2["frictionless"]


def test_signal_never_earns_own_bar():
    # perfect-foresight signal = sign of the SAME bar's return; with the shift it must NOT profit
    rng = np.random.default_rng(0)
    ret = pd.Series(rng.standard_normal(5000) * 0.01)
    sig = np.sign(ret)
    out = screen(sig, ret, 0.0)
    assert abs(out["sharpe_gross"]) < 1.0
    assert (out["gross_pnl"] - (sig.shift(1).fillna(0) * ret)).abs().max() < 1e-15
    with pytest.raises(ValueError):
        screen(sig, ret, 0.0, lag=0)


def test_future_perturbation_does_not_change_past_pnl():
    rng = np.random.default_rng(1)
    ret = pd.Series(rng.standard_normal(300) * 0.01)
    sig = pd.Series(rng.choice([-1.0, 0.0, 1.0], 300))
    a = screen(sig, ret, 0.0002)["pnl"]
    sig2 = sig.copy(); sig2.iloc[200:] = -sig2.iloc[200:]
    b = screen(sig2, ret, 0.0002)["pnl"]
    assert a.iloc[:201].equals(b.iloc[:201])


def test_cost_cliff_monotone():
    rng = np.random.default_rng(2)
    ret = pd.Series(rng.standard_normal(4000) * 0.01 + 0.0002)
    sig = pd.Series(rng.choice([0.0, 1.0], 4000))
    s = screen(sig, ret, 0.0005)["sharpe_by_cost_multiple"]
    assert s[1.0] > s[2.0] > s[3.0]


def _market(n, adv=50000.0):
    idx = pd.date_range("2024-07-01 14:00", periods=n, freq="min", tz="UTC")
    return idx, pd.DataFrame({"price": 5000.0, "adv": adv, "sigma": 0.01, "session_phase": "rth_mid"}, index=idx)


def test_costmodel_mode_usd_and_frictionless():
    m = CostModel.from_yaml(YAML)
    idx, mk = _market(6)
    ret = pd.Series([0.0, 0.001, 0.001, -0.002, 0.001, 0.0], index=idx)
    sig = pd.Series([2.0, 2.0, 2.0, 0.0, 0.0, 0.0], index=idx)
    out = screen(sig, ret, m, market=mk)
    assert out["n_trades"] == 2 and out["cost"].sum() > 0
    assert out["gross_pnl"].iloc[1] == pytest.approx(2 * 5000.0 * 50 * 0.001)
    f = screen(sig, ret, m.frictionless(), market=mk)
    assert f["cost"].sum() == 0 and f["frictionless"]
    assert f["total_pnl"] > out["total_pnl"]
    with pytest.raises(ValueError):
        screen(sig, ret, m)                                          # market required
    big = pd.Series([6000.0] * 6, index=idx)
    with pytest.raises(Exception):
        screen(big, ret, m, market=mk)                               # above the participation cap


def test_signals_from_store_is_causal(store):
    T = pd.to_datetime(["2024-03-04 15:00", "2024-03-04 16:00"], utc=True)
    seen = []

    def fn(df):
        seen.append(df["event_time"].max())
        return float(df["close"].iloc[-1] > df["close"].iloc[0])

    s = signals_from_store(store, list(T), fn, "ES.c.0", ["close"])
    assert len(s) == 2 and all(x <= t for x, t in zip(seen, T))
