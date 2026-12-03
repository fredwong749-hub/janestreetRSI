"""Property tests (hypothesis): OHLC invariants hold for any input (Rubric A6).

For every output bar: low <= min(open, close) <= max(open, close) <= high, all prices > 0,
volume >= 0; plus conservation (in-session volume and event counts are preserved) and
no bar outside the session; every bar's ``session_phase`` equals ``classify_session`` at
its start, and exactly the rows classified ``halt``/``closed`` are dropped.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from src.etl.bar_builder import build_bars_with_report
from src.etl.sessions import INSTRUMENTS, TRADABLE_PHASES, classify_sessions, get_session

FREQS = ["1m", "5m", "15m", "30m", "1h", "1d"]
# A handful of structurally different trade dates: normal, DST Mondays, early closes,
# US-holiday mornings booked to the next trade date (10:30 and 12:00 CT halt eras, one before a
# weekend), expiries, R1-R3 halt regimes.
DATES = ["2011-03-01", "2013-11-29", "2015-03-20", "2019-06-04", "2021-04-02", "2022-03-15",
         "2024-03-11", "2024-11-04", "2024-11-28", "2024-11-29", "2024-12-20", "2024-12-24",
         "2024-11-20", "2024-12-25", "2013-01-21", "2014-07-04"]

price = st.floats(min_value=0.01, max_value=1e6, allow_nan=False, allow_infinity=False)
any_float = st.floats(allow_nan=True, allow_infinity=True, width=64)


def _check_invariants(bars: pd.DataFrame, inst: str) -> None:
    if bars.empty:
        return
    o, h, lo, c, v = (bars[k].to_numpy() for k in ("open", "high", "low", "close", "volume"))
    assert (lo <= np.minimum(o, c)).all()
    assert (np.minimum(o, c) <= np.maximum(o, c)).all()
    assert (np.maximum(o, c) <= h).all()
    assert (lo > 0).all() and (h > 0).all() and (o > 0).all() and (c > 0).all()
    assert (v >= 0).all()
    assert bars["ts"].is_monotonic_increasing and not bars["ts"].duplicated().any()
    assert (bars["n_events"] >= 1).all()
    phases = bars["session_phase"].to_numpy()
    assert (classify_sessions(inst, bars["ts"]) == phases).all()
    for td, ts, ph in zip(bars["trade_date"], bars["ts"], phases):
        s = get_session(inst, td)
        assert s is not None and ph not in ("halt", "closed")
        if ph in TRADABLE_PHASES:
            assert s.open <= ts < s.close
        else:   # SPX vendor prints outside the index session: never counted as expected
            assert inst == "SPX" and ph in ("pre_open", "post_close")


def _n_untradable_closed(inst: str, ts: pd.Series) -> int:
    if len(ts) == 0:
        return 0
    return int(np.isin(classify_sessions(inst, ts), ("halt", "closed")).sum())


@st.composite
def bar_input(draw):
    inst = draw(st.sampled_from(INSTRUMENTS))
    day = draw(st.sampled_from(DATES))
    anchor = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=8)
    n = draw(st.integers(min_value=0, max_value=60))
    offsets = draw(st.lists(st.integers(0, 40 * 60), min_size=n, max_size=n, unique=True))
    rows = []
    for off in offsets:
        a, b = draw(price), draw(price)
        lo = min(a, b) * draw(st.floats(0.5, 1.0))
        hi = max(a, b) * draw(st.floats(1.0, 2.0))
        lo = max(lo, 1e-9)
        vol = draw(st.integers(0, 10**9))
        rows.append((anchor + pd.Timedelta(minutes=off), a, hi, lo, b, vol))
    df = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"])
    if df.empty:
        df["ts"] = pd.DatetimeIndex([], tz="UTC")
    return inst, df


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(bar_input(), st.sampled_from(FREQS))
def test_invariants_from_valid_bars(inp, freq):
    inst, df = inp
    bars, rep = build_bars_with_report(df, freq, inst)
    _check_invariants(bars, inst)
    assert rep.n_rejected == 0
    # conservation: every in-session row lands in exactly one bar
    assert int(bars["n_events"].sum()) + rep.n_outside_session == len(df)
    assert rep.n_outside_session == _n_untradable_closed(inst, df["ts"])
    inside_vol = int(bars["volume"].sum()) if len(bars) else 0
    assert inside_vol <= int(df["volume"].sum()) if len(df) else inside_vol == 0
    if len(bars):
        assert bars["high"].max() <= df["high"].max()
        assert bars["low"].min() >= df["low"].min()


@st.composite
def tick_input(draw):
    inst = draw(st.sampled_from(INSTRUMENTS))
    day = draw(st.sampled_from(DATES))
    anchor = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=8)
    n = draw(st.integers(min_value=1, max_value=80))
    us = draw(st.lists(st.integers(0, 40 * 3600 * 10**6), min_size=n, max_size=n))
    p = draw(st.lists(price, min_size=n, max_size=n))
    sz = draw(st.lists(st.integers(0, 10**6), min_size=n, max_size=n))
    ts = [anchor + pd.Timedelta(microseconds=u) for u in us]
    return inst, pd.DataFrame({"ts": ts, "price": p, "size": sz})


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(tick_input(), st.sampled_from(FREQS))
def test_invariants_from_ticks(inp, freq):
    inst, df = inp
    bars, rep = build_bars_with_report(df, freq, inst)
    _check_invariants(bars, inst)
    assert int(bars["n_events"].sum()) + rep.n_outside_session == len(df)
    assert rep.n_outside_session == _n_untradable_closed(inst, df["ts"])
    # high/low are actual traded prices
    if len(bars):
        assert set(bars["high"]).issubset(set(df["price"]))
        assert set(bars["low"]).issubset(set(df["price"]))


@st.composite
def garbage_input(draw):
    """Arbitrary (possibly invalid) OHLCV rows: NaN, inf, <=0, crossed high/low, neg volume."""
    inst = draw(st.sampled_from(INSTRUMENTS))
    day = draw(st.sampled_from(DATES))
    anchor = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=8)
    n = draw(st.integers(min_value=1, max_value=40))
    offsets = draw(st.lists(st.integers(0, 40 * 60), min_size=n, max_size=n, unique=True))
    rows = [(anchor + pd.Timedelta(minutes=o), draw(any_float), draw(any_float), draw(any_float),
             draw(any_float), draw(st.floats(-1e6, 1e6) | st.just(float("nan"))))
            for o in offsets]
    return inst, pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"])


@settings(max_examples=200, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(garbage_input(), st.sampled_from(FREQS))
def test_invariants_for_any_input(inp, freq):
    inst, df = inp
    # default policy: invalid rows are refused loudly
    try:
        build_bars_with_report(df, freq, inst)
    except ValueError as e:
        assert "invalid input rows" in str(e)
    # drop policy: invalid rows are removed and counted; output still satisfies invariants
    bars, rep = build_bars_with_report(df, freq, inst, on_invalid="drop")
    _check_invariants(bars, inst)
    assert rep.n_rejected + rep.n_outside_session + int(bars["n_events"].sum()) == len(df)
