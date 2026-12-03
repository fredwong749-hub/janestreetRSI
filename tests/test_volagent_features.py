"""VOL-ML-001: feature library (pure functions, point-in-time), session stats, surface helpers, targets."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from src.volagent import data as D
from src.volagent import features as FT
from src.volagent import surface as SF
from src.volagent import targets as TG


def synth_base(n: int = 90, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2015-01-05", periods=n)
    close = 2000 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    open_ = close * np.exp(rng.normal(0, 0.003, n))
    hi = np.maximum(open_, close) * (1 + rng.uniform(0, 0.01, n))
    lo = np.minimum(open_, close) * (1 - rng.uniform(0, 0.01, n))
    rv = rng.uniform(0.5e-4, 2e-4, n)
    bv = rv * rng.uniform(0.8, 1.0, n)
    neg = rv * rng.uniform(0.3, 0.7, n)
    b = pd.DataFrame({"open": open_, "high": hi, "low": lo, "close": close, "rv": rv, "bv": bv, "rs_neg": neg,
                      "rs_pos": rv - neg, "VIX": rng.uniform(12, 30, n), "VIX9D": rng.uniform(10, 30, n),
                      "VIX3M": rng.uniform(14, 28, n), "VIX6M": rng.uniform(15, 27, n), "VVIX": rng.uniform(80, 120, n),
                      "SKEW": rng.uniform(115, 150, n), "vx0": rng.uniform(13, 30, n), "vx1": rng.uniform(14, 31, n),
                      "atm30": rng.uniform(0.1, 0.3, n), "atm7": rng.uniform(0.08, 0.35, n),
                      "rr25": rng.uniform(-0.08, -0.02, n), "bf25": rng.uniform(0, 0.01, n), "rq30": rng.normal(0, 0.01, n),
                      "dte_spx": rng.integers(1, 30, n).astype(float), "fomc": rng.uniform(0, 40, n),
                      "cpi": rng.uniform(0, 30, n), "nfp": rng.uniform(0, 30, n), "dow_next": idx.day_of_week.to_numpy(float)},
                     index=idx)
    return b


def test_registry_complete_and_documented():
    assert len(FT.REGISTRY) == 45
    for f in FT.F:
        assert f.name and f.family in ("realised", "implied", "vx", "surface", "calendar")
        assert f.inputs and f.lookback >= 1 and f.available_at_rule
    assert set(FT.FEATURE_SETS["core"]) < set(FT.FEATURE_SETS["full"])
    assert len(FT.FEATURE_SETS["core"]) == 34


@pytest.mark.parametrize("name", sorted(FT.REGISTRY))
def test_every_feature_is_point_in_time_and_pure(name):
    """Perturbing rows after i never changes the value at i; lookback is honoured; same input -> same output."""
    b = synth_base()
    f = FT.REGISTRY[name]
    v = f.fn(b).astype(float)
    assert len(v) == len(b)
    pd.testing.assert_series_equal(v, f.fn(b.copy()).astype(float))
    i = 75
    b2 = b.copy()
    num = b2.select_dtypes("number").columns
    b2.loc[b2.index[i + 1]:, num] = b2.loc[b2.index[i + 1]:, num] * 1.37 + 0.5
    v2 = f.fn(b2).astype(float)
    np.testing.assert_allclose(v.iloc[: i + 1].to_numpy(), v2.iloc[: i + 1].to_numpy(), equal_nan=True)
    # history older than the lookback does not matter
    b3 = b.copy()
    cut = i - f.lookback - 1
    b3.loc[: b3.index[cut], num] = b3.loc[: b3.index[cut], num] * 0.77 + 0.1
    np.testing.assert_allclose(f.fn(b3).astype(float).iloc[i], v.iloc[i], equal_nan=True, rtol=1e-12)
    assert np.isfinite(v.iloc[i])


def test_exact_values():
    b = synth_base()
    i = 40
    rv22 = b["rv"].iloc[i - 21: i + 1].mean() * 252
    assert FT.REGISTRY["rv_22d_log"].fn(b).iloc[i] == pytest.approx(math.log(rv22))
    assert FT.REGISTRY["vrp_vix_rv22"].fn(b).iloc[i] == pytest.approx(math.log((b["VIX"].iloc[i] / 100) ** 2) - math.log(rv22))
    assert FT.REGISTRY["vx_term_slope"].fn(b).iloc[i] == pytest.approx(b["vx1"].iloc[i] - b["vx0"].iloc[i])
    pk = (math.log(b["high"].iloc[i] / b["low"].iloc[i]) ** 2) / (4 * math.log(2))
    pk_m = np.mean([(math.log(b["high"].iloc[j] / b["low"].iloc[j]) ** 2) / (4 * math.log(2)) for j in range(i - 21, i + 1)])
    assert pk > 0 and FT.REGISTRY["parkinson_22d_log"].fn(b).iloc[i] == pytest.approx(math.log(pk_m * 252))
    assert FT.REGISTRY["r_on_d"].fn(b).iloc[i] == pytest.approx(math.log(b["open"].iloc[i] / b["close"].iloc[i - 1]))


def test_spx_session_stats_tiny_frame():
    t0 = pd.Timestamp("2015-03-02 14:30", tz="UTC")
    ts = [t0 + pd.Timedelta(minutes=k) for k in (0, 1, 2, 4)]      # minute 3 missing: that return is dropped
    c = np.array([100.0, 101.0, 100.0, 102.0])
    bars = pd.DataFrame({"event_time": ts, "available_ts": [t + pd.Timedelta(seconds=61) for t in ts], "open": c,
                         "high": c + 0.5, "low": c - 0.5, "close": c, "session_phase": ["rth"] * 4})
    s = D.spx_session_stats(bars)
    r1, r2 = math.log(101 / 100), math.log(100 / 101)
    assert len(s) == 1
    assert s["rv"].iloc[0] == pytest.approx(r1 ** 2 + r2 ** 2)
    assert s["bv"].iloc[0] == pytest.approx(math.pi / 2 * abs(r1) * abs(r2))
    assert s["rs_neg"].iloc[0] == pytest.approx(r2 ** 2) and s["rs_pos"].iloc[0] == pytest.approx(r1 ** 2)
    assert s["open"].iloc[0] == 100 and s["close"].iloc[0] == 102 and s["high"].iloc[0] == 102.5


def synth_chain(date: str, S: float = 2000.0, sig: float = 0.2, r: float = 0.02, exps=((0, 30), (0, 58), (1, 7), (1, 3))):
    rows = []
    d = pd.Timestamp(date)
    for root, dte in exps:
        tau = SF.tau_years(dte, root)
        F = S * math.exp(r * tau)
        DF = math.exp(-r * tau)
        for K in np.arange(1800, 2205, 5.0):
            for cp in (0, 1):
                p = SF.bs_price(F, K, tau, sig, cp == 0, DF)
                dl = SF.bs_delta(S, K, tau, sig, cp == 0, F)
                rows.append({"date": d, "root": root, "exp": d + pd.Timedelta(days=dte), "cp": cp, "K": K,
                             "bid": max(p - 0.1, 0.05) if p > 0.2 else np.nan, "ask": p + 0.1, "und": S, "delta": dl,
                             "iv": sig, "src": 0})
    return pd.DataFrame(rows)


def test_surface_on_flat_black_scholes_chain():
    ch = synth_chain("2016-05-02")
    st = SF.surface_stats(ch, pd.Timestamp("2016-05-02"))
    assert st["atm30"] == pytest.approx(0.2, abs=1e-6)
    assert st["atm7"] == pytest.approx(0.2, abs=1e-6)
    assert st["rr25"] == pytest.approx(0.0, abs=1e-9) and st["bf25"] == pytest.approx(0.0, abs=1e-9)
    assert st["rq30"] == pytest.approx(0.02, abs=2e-3)


def test_parity_forward_recovers_forward():
    K = np.arange(1900, 2101, 10.0)
    F, DF = 2010.0, 0.99
    c = np.array([SF.bs_price(F, k, 0.1, 0.2, True, DF) for k in K])
    p = np.array([SF.bs_price(F, k, 0.1, 0.2, False, DF) for k in K])
    f, df = SF.parity_forward(K, c, p, 2000.0)
    assert f == pytest.approx(F, rel=1e-9) and df == pytest.approx(DF, rel=1e-9)
    assert all(np.isnan(SF.parity_forward(K[:3], c[:3], p[:3], 2000.0)))


def test_next_event_days_respects_visibility():
    macro = pd.DataFrame({"kind": ["FOMC", "FOMC"],
                          "event_ts": pd.to_datetime(["2015-03-18 18:00", "2015-04-29 18:00"], utc=True),
                          "available_ts": pd.to_datetime(["2015-01-17", "2015-04-20"], utc=True), "scheduled": [True, True]})
    dec = pd.DatetimeIndex(pd.to_datetime(["2015-03-10 13:30", "2015-03-19 13:30", "2015-04-21 13:30"], utc=True))
    out = FT.next_event_days(dec, macro, "FOMC")
    assert out[0] == pytest.approx(8 + 4.5 / 24)
    assert np.isnan(out[1])            # the April meeting's schedule row is not visible yet on 03-19
    assert out[2] == pytest.approx(8 + 4.5 / 24)


def test_check_availability_raises_on_late_input():
    b = synth_base(30)
    b["decision_ts"] = D.decision_ts(b.index)
    b["avail_spx"] = b["decision_ts"] - pd.Timedelta(hours=17)
    b["avail_VIX"] = b["decision_ts"] - pd.Timedelta(hours=17)
    FT.check_availability(b, ["rv_d_log", "vix_log_var"])
    b.loc[b.index[5], "avail_VIX"] = b["decision_ts"].iloc[5] + pd.Timedelta(minutes=1)
    with pytest.raises(AssertionError):
        FT.check_availability(b, ["vix_log_var"])


def test_decision_ts_is_next_session_open():
    idx = pd.DatetimeIndex(["2015-07-02", "2015-07-06"])         # July 3 holiday
    dts = D.decision_ts(idx)
    assert dts[0] == pd.Timestamp("2015-07-06 13:30", tz="UTC")


def test_targets_alignment():
    b = synth_base(60)
    Y = TG.compute(b)
    i = 10
    r = np.log(b["close"] / b["close"].shift(1))
    rv22 = (r.iloc[i + 2: i + 24] ** 2).sum() * 252 / 22
    assert Y["t1_vrp22"].iloc[i] == pytest.approx(math.log(rv22 / b["atm30"].iloc[i + 1] ** 2))
    rv5 = (r.iloc[i + 2: i + 7] ** 2).sum() * 252 / 5
    assert Y["t2_vrp5"].iloc[i] == pytest.approx(math.log(rv5 / b["atm7"].iloc[i + 1] ** 2))
    assert Y["t1_vrp22"].iloc[-23:].isna().all() and Y["t2_vrp5"].iloc[-6:].isna().all()
    assert set(Y["t3_absret_bucket"].dropna().unique()) <= {0.0, 1.0, 2.0}
    assert (TG.t1_index(100, "t1_vrp22")[:3] == [23, 24, 25]).all()


# ------------------------------------------------------------------------------- real-store PIT probes (optional)
def _real_store():
    try:
        st = D.store()
    except FileNotFoundError:
        return None
    return st if "index_daily" in st.tables() and "futures_daily" in st.tables() else None


@pytest.mark.skipif(_real_store() is None, reason="canonical store not linked into this workspace")
def test_real_store_probe_matches_registered_feature_and_as_of():
    from src.data import futures_calendar as fc
    from src.features.term_structure import vx_term_slope

    st = _real_store()
    vx = D.load_vx(st)
    idx = D.load_index(st)
    for day in ("2016-03-15", "2020-03-16", "2022-10-13"):
        d = pd.Timestamp(day)
        T = D.decision_ts(pd.DatetimeIndex([d, d + pd.Timedelta(days=1)]))[0]
        rows = fc.cboe_rows(st, T)
        assert vx_term_slope(rows, T) == pytest.approx(vx.loc[d, "vx1"] - vx.loc[d, "vx0"])
        v = st.as_of(T, "VIX", ["close"], table="index_daily")
        assert float(v["close"].iloc[-1]) == pytest.approx(idx.loc[d, "VIX"])
        assert pd.Timestamp(v["event_time"].iloc[-1]).tz_localize(None).normalize() == d
