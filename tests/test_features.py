"""Rubric A12 (player side): feature registry, offline/online parity, future perturbation."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.data import futures_calendar as fc
from src.features import runtime as rt
from src.features.macro import days_to_next_fomc
from src.features.rv import rv_rth_30m
from src.features.term_structure import vx_term_slope


@pytest.fixture(autouse=True)
def _use_store(store):
    rt.configure(store)
    yield
    rt.configure(None)


def test_registry_entries_complete() -> None:
    reg = rt.registry()
    assert set(reg) == {"rv_rth_30m", "vx_term_slope", "days_to_next_fomc", "vix_term_state", "cftc_dealer_net_es",
                        "spx_option_volume_total",
                        # vol-agent L1 features (INFRA-A-000017, tests/test_features_volreg.py)
                        "rs_neg_share_5d", "jump_share_22d", "rq_ratio", "overnight_share_22d", "rv_1010_1d",
                        "rv_1010_5d", "rv_1010_22d", "rv_ratio_d_m", "har4_log_fc_1d", "skew_index", "mfiv_h",
                        "vrp_gap_h",
                        # F2-BASIS-FULL / F4 features (INFRA-A-000019, tests/test_features_basis.py)
                        "es_basis_full_bpw", "es_calspread_minus_r_bpw", "es_basis_full_bpw_chg4", "xasset_iv_gap",
                        # T1 forward-variance features (INFRA-A-000020, tests/test_features_fwdvar.py)
                        "vx_fwdvar_dev_front", "vx_fwdvar_dev_second"}
    for e in reg.values():
        assert all(k in e for k in rt.REQUIRED_KEYS) and callable(rt.function(e["name"]))


def _bars(closes: list[float], start: str = "2020-03-16 14:00") -> pd.DataFrame:
    t = pd.date_range(start, periods=len(closes), freq="1min", tz="UTC")  # 10:00 ET (EDT) = RTH
    return pd.DataFrame({"event_time": t, "close": closes})


def test_rv_hand_computed_and_drops_gaps_and_nonrth() -> None:
    b = _bars([100.0, 101.0, 100.0, 102.0])
    T = pd.Timestamp("2020-03-16 14:10", tz="UTC")
    want = sum(np.log(x) ** 2 for x in (101 / 100, 100 / 101, 102 / 100))
    assert rv_rth_30m(b, T) == pytest.approx(want, rel=1e-12)
    gap = b.drop(index=1)  # minute missing: the bridging return is dropped, not interpolated
    assert rv_rth_30m(gap, T) == pytest.approx(np.log(102 / 100) ** 2)
    old = _bars([100.0, 110.0], "2020-03-16 12:00")  # before the window
    assert np.isnan(rv_rth_30m(old, T))
    pre = _bars([100.0, 110.0], "2020-03-16 12:00")  # 08:00 ET pre-open, inside window, not RTH
    assert np.isnan(rv_rth_30m(pre, pd.Timestamp("2020-03-16 12:05", tz="UTC")))
    assert np.isnan(rv_rth_30m(b.iloc[:0], T))


def test_vx_term_slope_hand_computed() -> None:
    from tests.test_futures_calendar import _rows
    rows = _rows()
    T = pd.Timestamp("2020-01-16", tz="UTC")
    assert vx_term_slope(rows[rows["event_time"] <= T], T) == pytest.approx(32 - 23)  # c1 C@32 - c0 B@23
    assert np.isnan(vx_term_slope(rows.iloc[:0], T))


def _macro(rows: list[tuple[str, bool]]) -> pd.DataFrame:
    return pd.DataFrame({"event_ts": pd.to_datetime([r[0] for r in rows], utc=True), "scheduled": [r[1] for r in rows]})


def test_days_to_next_fomc_hand_computed() -> None:
    T = pd.Timestamp("2020-03-10 12:00", tz="UTC")
    ev = _macro([("2020-01-29 19:00Z", True), ("2020-03-15 21:00Z", False), ("2020-03-18 18:00Z", True), ("2020-04-29 18:00Z", True)])
    assert days_to_next_fomc(ev, T) == pytest.approx(8 + 6 / 24)  # 2020-03-18 18:00Z, not the unscheduled 03-15
    assert np.isnan(days_to_next_fomc(ev, pd.Timestamp("2020-04-29 18:00Z")))  # event_ts == T is not ahead
    assert np.isnan(days_to_next_fomc(ev.iloc[:0], T))
    assert np.isnan(days_to_next_fomc(ev[~ev["scheduled"]], T))


def test_days_to_next_fomc_store_values(store) -> None:
    # 2024-03-20 14:00 EDT decision: on the calendar from 2024-01-20, so at 2024-02-01 it is 48.75 days ahead
    assert rt.offline("days_to_next_fomc", "2024-02-01 00:00Z", "MACRO.FOMC") == pytest.approx(48.75)
    assert rt.online("days_to_next_fomc", "2024-02-01 00:00Z", "MACRO.FOMC") == pytest.approx(48.75)
    # 2024-01-31 decision is still ahead on 2024-01-19 (its own lead) and the March one is not yet visible
    assert rt.offline("days_to_next_fomc", "2024-01-19 00:00Z", "MACRO.FOMC") == pytest.approx(12 + 19 / 24)
    # the 2020 cancellation (March 17-18): after 2020-01-29 the next scheduled decision is 2020-04-29, more
    # than 60 days out -> NaN on 2020-02-01, 59.75 days on 2020-03-01 (visible from 2020-02-29)
    assert np.isnan(rt.offline("days_to_next_fomc", "2020-02-01 00:00Z", "MACRO.FOMC"))
    assert rt.offline("days_to_next_fomc", "2020-03-01 00:00Z", "MACRO.FOMC") == pytest.approx(59.75)
    # before the first calendar entry (2008-01-30, on the calendar from 2007-12-01)
    assert np.isnan(rt.offline("days_to_next_fomc", "2007-11-30 00:00Z", "MACRO.FOMC"))
    assert rt.offline("days_to_next_fomc", "2007-12-01 00:00Z", "MACRO.FOMC") == pytest.approx(60 + 19.25 / 24)


def _sample(n: int, seed: int) -> list[tuple[str, pd.Timestamp, str]]:
    rng = np.random.default_rng(seed)
    lo, hi = pd.Timestamp("2013-02-01", tz="UTC").value, pd.Timestamp("2025-06-30", tz="UTC").value
    out = []
    for k in range(n):
        T = pd.Timestamp(int(rng.integers(lo, hi)), tz="UTC").floor("1min")
        if k % 2 == 0:  # bias half of the samples into US trading hours, where rv is defined
            T = T.normalize() + pd.Timedelta(hours=14, minutes=int(rng.integers(0, 420)))
        name, inst = ("rv_rth_30m", "SPX") if k % 3 else ("vx_term_slope", "VX")
        out.append((name, T, inst))
    return out


def test_offline_online_parity_1000_samples() -> None:
    n_defined = {"rv_rth_30m": 0, "vx_term_slope": 0, "days_to_next_fomc": 0}
    samples = _sample(1000, 20261110)
    samples += [("days_to_next_fomc", T, "MACRO.FOMC") for _, T, _ in _sample(300, 20261111)]
    for name, T, inst in samples:
        a, b = rt.offline(name, T, inst), rt.online(name, T, inst)
        assert (a == b) or (np.isnan(a) and np.isnan(b)), (name, T, a, b)
        n_defined[name] += not np.isnan(a)
    assert n_defined["rv_rth_30m"] > 100 and n_defined["vx_term_slope"] > 100 and n_defined["days_to_next_fomc"] > 200


def test_vx_term_slope_equals_full_continuous_series_difference(store) -> None:
    for T in pd.to_datetime(["2016-05-18 22:00", "2019-12-20 23:00", "2024-08-05 15:00", "2025-06-27 23:00"], utc=True):
        c0 = fc.continuous_series("VX", 0, "unadjusted", as_of=T, store=store)
        c1 = fc.continuous_series("VX", 1, "unadjusted", as_of=T, store=store)
        want = float(c1["settle"].iloc[-1] - c0["settle"].iloc[-1])
        got = rt.offline("vx_term_slope", T, "VX")
        assert got == want or (np.isnan(got) and np.isnan(want))


def test_future_rows_appended_do_not_change_features(scratch_store, store) -> None:
    """Perturbation probe: rewrite every bar after T in a writable copy; as-of-T output is unchanged."""
    T = pd.Timestamp("2020-03-16 15:00", tz="UTC")
    rt.configure(scratch_store)
    before = rt.offline("rv_rth_30m", T, "SPX")
    extra = store.as_of(T + pd.Timedelta(days=1), "SPX", None, table="bars_1m")
    extra = extra[extra["event_time"] > T].head(50).copy()
    # a future row (event_time/available_ts > T) with a wild close, appended as a new fact
    extra["event_time"] = extra["event_time"] + pd.Timedelta(days=400)
    for c in ("available_ts", "valid_from", "knowledge_from"):
        extra[c] = extra["event_time"] + pd.Timedelta(seconds=61)
    extra["close"] = extra["close"] * 3
    extra["source_seq"] = extra["source_seq"] + 10_000_000
    scratch_store.append(extra, table="bars_1m")
    assert rt.offline("rv_rth_30m", T, "SPX") == before
    assert rt.online("rv_rth_30m", T, "SPX") == before
