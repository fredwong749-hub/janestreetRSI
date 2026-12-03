"""INFRA-A-000017: the vol agent's L1 features in features/registry.yaml (docs/architecture/09 §5 V1).

Synthetic-frame unit tests per feature, one-implementation equality with src/volagent, and an A12-style parity probe
(offline == online through src/features/runtime.py on random timestamps of the real store, plus future perturbation).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.features import har, implied, realised
from src.features import runtime as rt
from src.features.rv import rv_rth_30m

NEW = ("rs_neg_share_5d", "jump_share_22d", "rq_ratio", "overnight_share_22d", "rv_1010_1d", "rv_1010_5d",
       "rv_1010_22d", "rv_ratio_d_m", "har4_log_fc_1d", "skew_index", "mfiv_h", "vrp_gap_h")
NY = "America/New_York"


# --------------------------------------------------------------------------------------------- synthetic SPX bars
def _sessions(dates: list[str], seed: int = 0, drop: dict | None = None, vol: float = 4e-4) -> pd.DataFrame:
    """RTH 1-minute bars 09:30..15:59 ET (390 bars) for each NY date; random-walk closes, open = previous close."""
    rng = np.random.default_rng(seed)
    rows, px = [], 100.0
    for d in dates:
        t = pd.date_range(pd.Timestamp(d + " 09:30").tz_localize(NY), periods=390, freq="1min").tz_convert("UTC")
        px *= float(np.exp(rng.normal(0, 3 * vol)))      # overnight gap
        r = rng.normal(0, vol, 390)
        c = px * np.exp(np.cumsum(r))
        o = np.r_[px, c[:-1]]
        px = float(c[-1])
        rows.append(pd.DataFrame({"event_time": t, "open": o, "close": c, "session_phase": "rth"}))
    b = pd.concat(rows, ignore_index=True)
    if drop:
        for d, hhmm in drop.items():
            ts = pd.Timestamp(f"{d} {hhmm}").tz_localize(NY).tz_convert("UTC")
            b = b[b["event_time"] != ts]
    return b.reset_index(drop=True)


DATES = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2021-01-04", periods=40)]


def _at(d: str, hhmm: str) -> pd.Timestamp:
    return pd.Timestamp(f"{d} {hhmm}").tz_localize(NY).tz_convert("UTC")


# --------------------------------------------------------------------------------------------- registry contract
def test_new_entries_registered_with_a12_keys() -> None:
    reg = rt.registry()
    for n in NEW:
        e = reg[n]
        for k in ("name", "owner", "version", "module", "function", "instruments", "inputs", "horizon",
                  "lookback_seconds", "available_at_rule", "output"):
            assert k in e, (n, k)
        assert e["owner"] == "volagent" and e["version"] == 1 and callable(rt.function(n))
        assert all({"table", "instrument", "fields"} <= set(i) for i in e["inputs"])
    # declared inputs = what runtime._fetch reads
    for n, fields in rt.SPX_BAR_FIELDS.items():
        assert reg[n]["inputs"] == [{"table": "bars_1m", "instrument": "SPX", "fields": fields}]
    assert reg["mfiv_h"]["inputs"][0]["fields"] == rt.SPXW_FIELDS
    assert [i["table"] for i in reg["vrp_gap_h"]["inputs"]] == ["options_eod", "bars_1m"]
    # lookbacks equal the module constants the functions mask with
    lb = {"rs_neg_share_5d": realised.LB_5D, "jump_share_22d": realised.LB_22D, "rq_ratio": realised.LB_1D,
          "overnight_share_22d": realised.LB_22D, "rv_1010_1d": har.LB_1D, "rv_1010_5d": har.LB_5D,
          "rv_1010_22d": har.LB_22D, "rv_ratio_d_m": har.LB_22D, "har4_log_fc_1d": har.LB_HAR,
          "skew_index": implied.LB_INDEX, "mfiv_h": implied.LB_CHAIN, "vrp_gap_h": har.LB_HAR}
    for n, td in lb.items():
        assert reg[n]["lookback_seconds"] == int(td.total_seconds()), n


# --------------------------------------------------------------------------------------------- realised
def _hand(b: pd.DataFrame, d: str) -> dict:
    s = b[pd.to_datetime(b["event_time"]).dt.tz_convert(NY).dt.strftime("%Y-%m-%d") == d].sort_values("event_time")
    r = np.diff(np.log(s["close"].to_numpy()))
    return {"rv": float(np.sum(r ** 2)), "neg": float(np.sum(r[r < 0] ** 2)), "r4": float(np.sum(r ** 4)), "n": len(r),
            "bv": float(np.pi / 2 * np.sum(np.abs(r[1:]) * np.abs(r[:-1]))), "open": float(s["open"].iloc[0]),
            "close": float(s["close"].iloc[-1])}


def test_realised_hand_computed() -> None:
    b = _sessions(DATES[:30])
    T = _at(DATES[29], "16:30")
    h = [_hand(b, d) for d in DATES[:30]]
    want_neg = sum(x["neg"] for x in h[-5:]) / sum(x["rv"] for x in h[-5:])
    assert realised.rs_neg_share_5d(b, T) == pytest.approx(want_neg, rel=1e-12)
    js = 1 - sum(x["bv"] for x in h[-22:]) / sum(x["rv"] for x in h[-22:])
    assert realised.jump_share_22d(b, T) == pytest.approx(min(max(js, 0.0), 1.0), rel=1e-12, abs=1e-15)
    assert realised.rq_ratio(b, T) == pytest.approx(np.sqrt(h[-1]["n"] / 3 * h[-1]["r4"]) / h[-1]["rv"], rel=1e-12)
    ron = [np.log(h[i]["open"] / h[i - 1]["close"]) ** 2 for i in range(len(h) - 22, len(h))]
    tot = [h[i]["rv"] + ron[k] for k, i in enumerate(range(len(h) - 22, len(h)))]
    assert realised.overnight_share_22d(b, T) == pytest.approx(sum(ron) / sum(tot), rel=1e-12)


def test_realised_session_counts_only_once_complete_and_strict_windows() -> None:
    b = _sessions(DATES[:30])
    last = DATES[29]
    # at 15:59 the last session is still running: the value uses the 5 sessions before it
    before = realised.rs_neg_share_5d(b, _at(last, "15:59"))
    assert before == pytest.approx(realised.rs_neg_share_5d(b[b["event_time"] < _at(last, "00:00")], _at(DATES[28], "17:00")))
    assert realised.rs_neg_share_5d(b, _at(last, "16:01:01")) != before
    # fewer sessions than the window -> NaN; empty -> NaN
    assert np.isnan(realised.jump_share_22d(b[b["event_time"] < _at(DATES[20], "00:00")], _at(DATES[20], "00:00")))
    assert np.isnan(realised.rq_ratio(b.iloc[:0], _at(last, "17:00")))
    # a short session (< 150 bars) is not in the calendar
    short = b[~((b["event_time"] >= _at(last, "11:00")) & (b["event_time"] < _at(last, "17:00")))]
    assert realised.rq_ratio(short, _at(last, "17:00")) == pytest.approx(realised.rq_ratio(b, _at(DATES[28], "17:00")))


def test_realised_extra_history_and_future_rows_change_nothing() -> None:
    b = _sessions(DATES)
    T = _at(DATES[35], "12:00")
    for f in (realised.rs_neg_share_5d, realised.jump_share_22d, realised.overnight_share_22d, realised.rq_ratio):
        full = f(b, T)
        assert f(b[b["event_time"] >= T - pd.Timedelta(days=45)], T) == full
        wild = b[b["event_time"] > T].assign(close=lambda x: x["close"] * 3)
        assert f(pd.concat([b[b["event_time"] <= T], wild]), T) == full


def test_registry_equals_volagent_on_session_stats() -> None:
    """One implementation: the registry value at the next session's open equals the vol-agent matrix value of D."""
    from src.volagent import features as VF

    b = _sessions(DATES)
    base = realised.session_stats(b)
    base = base[base["n_bars"] >= realised.MIN_BARS]
    X = VF.compute(base.assign(SKEW=np.nan), ["neg_semivar_share_5d", "jump_share_22d", "on_share_22d"])
    for i in (25, 30, 38):
        D, nxt = DATES[i], DATES[i + 1]
        T = _at(nxt, "09:30")
        assert realised.rs_neg_share_5d(b, T) == pytest.approx(X.loc[D, "neg_semivar_share_5d"], rel=1e-12)
        assert realised.jump_share_22d(b, T) == pytest.approx(X.loc[D, "jump_share_22d"], rel=1e-12, abs=1e-15)
        assert realised.overnight_share_22d(b, T) == pytest.approx(X.loc[D, "on_share_22d"], rel=1e-12)


# --------------------------------------------------------------------------------------------- chain / HAR4
def test_chain_window_hand_computed_with_overnight_gap() -> None:
    b = _sessions(DATES[:3])
    d0, d1 = DATES[1], DATES[2]
    T = _at(d1, "10:01:01")
    s = b.sort_values("event_time")
    loc = pd.to_datetime(s["event_time"]).dt.tz_convert(NY)
    w = s[((loc.dt.strftime("%Y-%m-%d") == d0) & (loc.dt.hour * 60 + loc.dt.minute >= 600))
          | ((loc.dt.strftime("%Y-%m-%d") == d1) & (loc.dt.hour * 60 + loc.dt.minute <= 600))]
    r = np.diff(np.log(w["close"].to_numpy()))   # includes the overnight gap as ONE return
    assert har.rv_1010_1d(b, T) == pytest.approx(float(np.sum(r ** 2)), rel=1e-12)
    # one second earlier the 10:00 bar is not visible: d* is the previous session
    assert har.rv_1010_1d(b, T - pd.Timedelta(seconds=1)) == pytest.approx(
        har.chain_table(b, _at(d0, "10:01:01"), har.LB_1D)["Y"].iloc[-1], rel=1e-12)


def test_chain_missing_10_bar_nans_two_windows_and_missing_close() -> None:
    b = _sessions(DATES[:6], drop={DATES[2]: "10:00"})
    ch = har.chain_table(b, _at(DATES[5], "17:00"), har.LB_1D)
    assert np.isnan(ch.loc[DATES[2], "Y"]) and np.isnan(ch.loc[DATES[3], "Y"])
    assert np.isfinite(ch.loc[DATES[4], "Y"]) and np.isfinite(ch.loc[DATES[1], "Y"])
    # missing 16:00-ish closing print: the overnight return starts at the last available bar
    b2 = _sessions(DATES[:3], drop={DATES[1]: "15:59"})
    s = b2.sort_values("event_time")
    loc = pd.to_datetime(s["event_time"]).dt.tz_convert(NY)
    mod = loc.dt.hour * 60 + loc.dt.minute
    w = s[((loc.dt.strftime("%Y-%m-%d") == DATES[1]) & (mod >= 600)) | ((loc.dt.strftime("%Y-%m-%d") == DATES[2]) & (mod <= 600))]
    t = w["event_time"].to_numpy()
    r = np.diff(np.log(w["close"].to_numpy()))
    keep = (np.diff(t) == np.timedelta64(60, "s")) | (np.diff(t) > np.timedelta64(3600, "s"))  # minute steps + the gap
    assert har.rv_1010_1d(b2, _at(DATES[2], "10:01:01")) == pytest.approx(float(np.sum(r[keep] ** 2)), rel=1e-12)


def test_o_d_equals_registered_rv_rth_30m_on_visible_bars() -> None:
    b = _sessions(DATES[:4])
    ch = har.chain_table(b, _at(DATES[3], "17:00"), har.LB_1D)
    for d in DATES[1:4]:
        T = _at(d, "10:01:01")
        visible = b[b["event_time"] + pd.Timedelta(seconds=61) <= T]
        assert ch.loc[d, "O"] == pytest.approx(rv_rth_30m(visible, T), rel=1e-12)


def test_har_means_and_ratio() -> None:
    b = _sessions(DATES)
    T = _at(DATES[35], "12:00")
    y = har.chain_table(b, T, har.LB_22D)["Y"].to_numpy()
    assert har.rv_1010_5d(b, T) == pytest.approx(y[-5:].mean(), rel=1e-12)
    assert har.rv_1010_22d(b, T) == pytest.approx(y[-22:].mean(), rel=1e-12)
    assert har.rv_ratio_d_m(b, T) == pytest.approx(np.log(y[-1]) - np.log(y[-22:].mean()), rel=1e-12)
    gap = _sessions(DATES, drop={DATES[30]: "10:00"})
    assert np.isnan(har.rv_1010_22d(gap, T)) and np.isnan(har.rv_1010_5d(gap, _at(DATES[34], "12:00")))
    assert np.isfinite(har.rv_1010_5d(gap, _at(DATES[36], "12:00")))  # windows 32..36
    assert np.isnan(har.har4_log_fc_1d(b, T))       # 40 sessions << 1,000 pairs


def test_har4_log_ols_golden_against_hand_numpy() -> None:
    rng = np.random.default_rng(7)
    n = 120
    ly = np.empty(n)
    ly[0] = -9.0
    for i in range(1, n):
        ly[i] = -9.0 * 0.4 + 0.6 * ly[i - 1] + rng.normal(0, 0.3)
    idx = pd.date_range("2020-01-01", periods=n, freq="D")
    ch = pd.DataFrame({"Y": np.exp(ly), "O": np.exp(ly + rng.normal(0, 0.2, n))}, index=idx)
    got = har.har4_log_forecast(ch, window=60)
    X = har.har_design(ch)
    lX = np.log(X.to_numpy())
    y = np.r_[lX[1:, 0], np.nan]
    ok = np.flatnonzero(np.isfinite(lX).all(1) & np.isfinite(y))[-60:]
    A = np.column_stack([np.ones(60), lX[ok]])
    beta = np.linalg.lstsq(A, y[ok], rcond=None)[0]
    s2 = np.mean((y[ok] - A @ beta) ** 2)
    assert got == pytest.approx(float(np.exp(np.r_[1.0, lX[-1]] @ beta + s2 / 2)), rel=1e-12)
    assert np.isnan(har.har4_log_forecast(ch.iloc[:70], window=60))   # 70 rows -> 48 complete pairs
    assert har.har4_log_forecast(ch, window=60) == got                 # deterministic


# --------------------------------------------------------------------------------------------- implied
def test_skew_index_latest_row_in_window() -> None:
    ev = pd.DataFrame({"instrument_id": ["SKEW", "SKEW", "VIX"],
                       "event_time": pd.to_datetime(["2021-01-04", "2021-01-05", "2021-01-06"], utc=True),
                       "close": [130.0, 141.0, 25.0]})
    assert implied.skew_index(ev, pd.Timestamp("2021-01-07", tz="UTC")) == pytest.approx(4.1)
    assert np.isnan(implied.skew_index(ev, pd.Timestamp("2021-02-01", tz="UTC")))     # older than 10 days
    assert np.isnan(implied.skew_index(ev.iloc[:0], pd.Timestamp("2021-01-07", tz="UTC")))


def _bs(S: float, K: np.ndarray, tau: float, sig: float, cp: str) -> np.ndarray:
    from scipy.stats import norm
    d1 = (np.log(S / K) + 0.5 * sig ** 2 * tau) / (sig * np.sqrt(tau))
    d2 = d1 - sig * np.sqrt(tau)
    return S * norm.cdf(d1) - K * norm.cdf(d2) if cp == "C" else K * norm.cdf(-d2) - S * norm.cdf(-d1)


def _chain_rows(D: str, E: str, S: float, sig: float, src: str = "optionsdx.options_eod", bump: float = 0.0) -> pd.DataFrame:
    tau = implied.tau_years(pd.Timestamp(D, tz="UTC"), pd.Timestamp(E))
    K = np.arange(S * 0.5, S * 1.5 + 1e-9, 5.0)
    rows = []
    for cp in ("C", "P"):
        p = _bs(S, K, tau, sig, cp) + bump
        rows.append(pd.DataFrame({"instrument_id": [f"SPXO.SPXW.{E}.{cp}.{k:g}" for k in K],
                                  "event_time": pd.Timestamp(D, tz="UTC"), "strike": K, "cp_flag": cp,
                                  "bid": np.where(p > 0.05, p - 0.025, 0.0), "ask": p + 0.025, "source": src,
                                  "source_seq": 1}))
    return pd.concat(rows, ignore_index=True)


def test_mfiv_recovers_black_scholes_variance_and_picks_next_expiry() -> None:
    ev = pd.concat([_chain_rows("2021-03-01", "2021-03-03", 4000.0, 0.20), _chain_rows("2021-03-01", "2021-03-05", 4000.0, 0.40),
                    _chain_rows("2021-02-26", "2021-03-03", 4000.0, 0.60)], ignore_index=True)
    T = pd.Timestamp("2021-03-02 15:00", tz="UTC")
    got = implied.mfiv_h(ev, T)          # D = 03-01 (latest), E = 03-03 (next after D), sigma 0.20
    assert np.exp(got) == pytest.approx(0.04, rel=0.05)
    # the quote date itself is the latest visible date: an expiry on D is skipped (strictly after D)
    with np.errstate(divide="ignore", invalid="ignore"):   # tau = 0 in the synthetic pricer
        same_day = _chain_rows("2021-03-01", "2021-03-01", 4000.0, 0.9)
    assert implied.mfiv_h(pd.concat([ev, same_day]), T) == got
    # a duplicate (contract, D) from another source loses to optionsdx
    dup = _chain_rows("2021-03-01", "2021-03-03", 4000.0, 0.20, src="hdn.options_eod", bump=50.0)
    assert implied.mfiv_h(pd.concat([dup, ev]), T) == got
    assert np.isnan(implied.mfiv_h(ev, pd.Timestamp("2021-04-01", tz="UTC")))      # chain older than 10 days
    assert np.isnan(implied.mfiv_h(ev.iloc[:0], T))


def test_model_free_variance_truncates_after_two_zero_bids() -> None:
    q = pd.DataFrame({"K": [80, 85, 90, 95, 100, 100, 105, 110, 115, 120], "cp": list("PPPPPCCCCC"),
                      "bid": [0.5, 0.0, 0.0, 1.0, 3.0, 3.0, 1.0, 0.4, 0.0, 0.2],
                      "mid": [0.6, np.nan, np.nan, 1.1, 3.1, 3.1, 1.1, 0.5, np.nan, 0.3]}).astype({"K": float})
    v = implied.model_free_variance(q, 0.1)
    # puts: 95 taken, 90 and 85 zero -> stop (80 dropped); too few OTM puts -> NaN
    assert np.isnan(v)
    q.loc[1, ["bid", "mid"]] = [0.2, 0.3]           # now 95, 85 (90 skipped), 80
    v = implied.model_free_variance(q, 0.1)
    K = np.array([80, 85, 95, 100, 105, 110, 120.0])
    Q = np.array([0.6, 0.3, 1.1, 3.1, 1.1, 0.5, 0.3])
    dK = np.r_[K[1] - K[0], 0.5 * (K[2:] - K[:-2]), K[-1] - K[-2]]
    assert v == pytest.approx((2 / 0.1) * np.sum(dK / K ** 2 * Q), rel=1e-12)   # F = K0 = 100


def test_vrp_gap_combines_the_two_legs() -> None:
    b = _sessions(DATES)
    opt = _chain_rows("2021-02-24", "2021-02-26", 4000.0, 0.2)
    ev = pd.concat([b.assign(instrument_id="SPX"), opt], ignore_index=True)
    T = _at(DATES[-1], "12:00")
    assert np.isnan(implied.vrp_gap_h(ev, T))       # HAR4 needs 1,000 pairs
    import src.features.har as H
    orig = H.har4_log_fc_1d
    try:
        H.har4_log_fc_1d = lambda e, t: 1e-4          # type: ignore[assignment]
        assert implied.vrp_gap_h(ev, T) == pytest.approx(implied.mfiv_h(opt, T) - np.log(252 * 1e-4), rel=1e-12)
    finally:
        H.har4_log_fc_1d = orig


# --------------------------------------------------------------------------------------------- A12-style parity (real store)
@pytest.fixture()
def _use_store(store):
    rt.configure(store)
    yield
    rt.configure(None)


def _eq(a: float, b: float) -> bool:
    return a == b or (np.isnan(a) and np.isnan(b))


@pytest.mark.usefixtures("_use_store")
def test_a12_parity_20_random_timestamps_per_new_feature() -> None:
    """offline (all visible history) == online (registered lookback) on 20 random T per feature. T is drawn over the
    whole input table span for bar / index features and inside one quarter for the option features (series slices
    are loaded whole; the judge's A12 draws over the full options_eod span with 4 workers)."""
    rng = np.random.default_rng(20261116)
    spans = {"bars_1m": ("2008-03-01", "2025-06-30"), "index_daily": ("1990-02-01", "2025-06-30"),
             "options_eod": ("2016-02-01", "2016-04-30")}
    reg = rt.registry()
    defined = {}
    for n in NEW:
        lo, hi = (pd.Timestamp(x, tz="UTC").value for x in spans[reg[n]["inputs"][0]["table"]])
        inst = reg[n]["instruments"][0]
        defined[n] = 0
        for v in rng.integers(lo, hi, 20):
            T = pd.Timestamp(int(v), tz="UTC")
            a, b = rt.offline(n, T, inst), rt.online(n, T, inst)
            assert _eq(a, b), (n, T, a, b)
            defined[n] += not np.isnan(a)
    assert all(k > 0 for k in defined.values()), defined


def test_future_rows_do_not_change_new_bar_features(scratch_store, store) -> None:
    T = pd.Timestamp("2020-03-16 15:00", tz="UTC")
    rt.configure(scratch_store)
    try:
        names = ("rs_neg_share_5d", "jump_share_22d", "overnight_share_22d", "rq_ratio", "rv_1010_22d", "rv_ratio_d_m")
        before = {n: rt.offline(n, T, "SPX") for n in names}
        assert all(np.isfinite(v) for v in before.values()), before
        extra = store.as_of(T + pd.Timedelta(days=2), "SPX", None, table="bars_1m")
        extra = extra[extra["event_time"] > T].head(500).copy()
        extra["event_time"] = extra["event_time"] + pd.Timedelta(days=200)
        for c in ("available_ts", "valid_from", "knowledge_from"):
            extra[c] = extra["event_time"] + pd.Timedelta(seconds=61)
        extra["close"] = extra["close"] * 3
        extra["source_seq"] = extra["source_seq"] + 20_000_000
        scratch_store.append(extra, table="bars_1m")
        for n in names:
            assert rt.offline(n, T, "SPX") == before[n] == rt.online(n, T, "SPX"), n
    finally:
        rt.configure(None)
