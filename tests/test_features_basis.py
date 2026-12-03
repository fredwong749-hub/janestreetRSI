"""INFRA-A-000019: F2-BASIS-FULL / F4 features (src/features/basis.py, src/features/xasset.py).

Synthetic-frame unit tests per feature (roll at > 14 days, tau around expiry, the q-hat window, the rate's PIT rule),
A12-style parity on 20 random timestamps per feature through src/features/runtime.py, and future-row perturbation
invariance on a writable copy of the store.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.features import basis as B
from src.features import runtime as rt
from src.features import xasset as X

NEW = ("es_basis_full_bpw", "es_calspread_minus_r_bpw", "es_basis_full_bpw_chg4", "xasset_iv_gap")
NY = "America/New_York"


def _ny(d: str, hhmm: str) -> pd.Timestamp:
    return pd.Timestamp(f"{d} {hhmm}").tz_localize(NY).tz_convert("UTC")


def _bar(inst: str, d: str, hhmm: str, close: float) -> dict:
    t = _ny(d, hhmm)
    return {"instrument_id": inst, "event_time": t, "available_ts": t + pd.Timedelta(seconds=61), "close": close}


def _rate(d: str, pct: float, avail: pd.Timestamp | None = None) -> dict:
    t = pd.Timestamp(d, tz="UTC")
    av = avail if avail is not None else _ny((t + pd.offsets.BDay(1)).strftime("%Y-%m-%d"), "16:15")
    return {"instrument_id": B.RATE_ID, "event_time": t, "available_ts": av, "rate_pct": pct}


def _div(ex: str, amt: float) -> dict:
    t = pd.Timestamp(ex, tz="UTC")
    return {"instrument_id": B.SPY_ID, "event_time": t, "available_ts": t, "amount": amt, "action_type": "cash_dividend"}


DIVS = [_div("2019-06-21", 1.43), _div("2019-09-20", 1.38), _div("2019-12-20", 1.57), _div("2020-03-20", 1.41),
        _div("2020-06-19", 1.37), _div("2020-09-18", 1.34), _div("2020-12-18", 1.58)]


def _frame(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    for c in ("event_time", "available_ts"):
        df[c] = pd.to_datetime(df[c], utc=True).astype("datetime64[us, UTC]")
    return df.sort_values("event_time", kind="mergesort").reset_index(drop=True)


def _world(days: dict[str, tuple[float, float | None, float | None]], rates: list[dict] | None = None) -> pd.DataFrame:
    """days: NY date -> (S, F front, F next) at 15:59 ET (None = no ES bar); front/next by the >14-day rule."""
    rows = []
    for d, (s, f1, f2) in days.items():
        rows.append(_bar("SPX", d, "15:58", s - 1.0))
        rows.append(_bar("SPX", d, "15:59", s))
        e1, e2 = B.front_next(np.datetime64(d, "D"))
        if f1 is not None:
            rows.append(_bar(f"ES.F.{e1}", d, "15:59", f1))
            rows.append(_bar(f"ES.F.{e1}", d, "15:58", f1 + 7.0))   # a different minute must not be used
        if f2 is not None:
            rows.append(_bar(f"ES.F.{e2}", d, "15:59", f2))
    rows += rates if rates is not None else [_rate(x.strftime("%Y-%m-%d"), 0.08) for x in pd.bdate_range("2020-12-01", "2021-03-31")]
    rows += DIVS
    return _frame(rows)


def _hand_b(S: float, F: float, d: str, e1: str, rate_pct: float, div_pts: float) -> float:
    tau_days = (pd.Timestamp(e1) - pd.Timestamp(d)).days
    r = -np.log(1 - rate_pct / 100 * 91 / 360) * 365 / 91
    qtau = -np.log(1 - div_pts / S)
    return 1e4 * (np.log(F / S) - r * tau_days / 365 + qtau) / (tau_days / 7)


# --------------------------------------------------------------------------------------------- registry contract
def test_new_entries_registered_with_a12_keys_and_lookbacks() -> None:
    reg = rt.registry()
    for n in NEW:
        e = reg[n]
        for k in ("name", "owner", "version", "module", "function", "instruments", "inputs", "horizon",
                  "lookback_seconds", "available_at_rule", "output"):
            assert k in e, (n, k)
        assert e["owner"] == "f2-basis" and e["version"] == 1 and callable(rt.function(n))
        assert all({"table", "instrument", "fields"} <= set(i) for i in e["inputs"])
    lb = {"es_basis_full_bpw": B.LB_BASIS, "es_calspread_minus_r_bpw": B.LB_CAL, "es_basis_full_bpw_chg4": B.LB_CHG,
          "xasset_iv_gap": X.LB}
    for n, td in lb.items():
        assert reg[n]["lookback_seconds"] == int(td.total_seconds()), n
    # the functions' internal windows fit inside the registered lookbacks
    assert B.BAR_WINDOW["basis"] <= B.LB_CAL <= B.LB_BASIS and B.BAR_WINDOW["chg"] <= B.LB_CHG
    assert B.LB_BASIS >= pd.Timedelta(days=B.STALE_DAYS + 2 + B.YEAR_SHIFT + B.ACCRUAL_MAX)
    assert B.LB_CHG >= B.LB_BASIS + pd.Timedelta(days=B.CHG_DAYS + B.CHG_SLACK)
    assert {i["table"] for i in reg["es_basis_full_bpw"]["inputs"]} == {"bars_1m", "rates_daily", "corporate_actions"}
    assert [i["instrument"] for i in reg["xasset_iv_gap"]["inputs"]] == [X.LEAD, *X.RECEIVERS]


# --------------------------------------------------------------------------------------------- roll / tau / rate / q-hat
def test_roll_rule_is_strictly_more_than_14_days() -> None:
    e = np.datetime64("2021-03-19")
    assert B.front_next(e - np.timedelta64(15, "D")) == (e, np.datetime64("2021-06-18"))
    assert B.front_next(e - np.timedelta64(14, "D")) == (np.datetime64("2021-06-18"), np.datetime64("2021-09-17"))
    assert B.front_next(e) == (np.datetime64("2021-06-18"), np.datetime64("2021-09-17"))
    # holiday-adjusted expiry (Juneteenth 2026 -> Thursday 2026-06-18) comes from the calendar, not from the data
    assert B.front_next(np.datetime64("2026-05-01"))[0] == np.datetime64("2026-06-18")


def test_bill_conversion() -> None:
    assert B.bill_cc(0.0) == 0.0
    r = B.bill_cc(5.0)
    assert r == pytest.approx(-np.log(1 - 0.05 * 91 / 360) * 365 / 91) and 0.0509 < r < 0.0512


def test_div_points_accrual_and_exdate_windows() -> None:
    divs = B.Inputs(_frame(DIVS), pd.Timestamp("2021-06-01", tz="UTC"), B.LB_BASIS, B.BAR_WINDOW["basis"], True).divs
    day = lambda s: int(np.datetime64(s, "D").astype(int))  # noqa: E731
    # window inside one quarter: share of the 2020-03-20 distribution (period 2019-12-20 .. 2020-03-20, 91 days)
    got = B.div_points(divs, day("2020-01-09"), day("2020-03-19"))
    assert got == pytest.approx(10 * 1.41 * 70 / 91)
    # window across an ex-date: tail of one quarter + head of the next (period 2020-03-20 .. 2020-06-19, 91 days)
    got = B.div_points(divs, day("2020-03-01"), day("2020-04-30"))
    assert got == pytest.approx(10 * (1.41 * 19 / 91 + 1.37 * 41 / 91))
    # the literal ex-date reading counts whole distributions
    assert B.div_points(divs, day("2020-01-09"), day("2020-03-19"), "exdate") == 0.0
    assert B.div_points(divs, day("2020-03-01"), day("2020-04-30"), "exdate") == pytest.approx(14.1)
    # not covered -> NaN (before the first accrual period)
    assert np.isnan(B.div_points(divs, day("2019-01-01"), day("2019-03-01")))


def test_basis_hand_computed_tau_rate_pit_and_qhat() -> None:
    d = "2021-01-08"                          # front 2021-03-19 (70 days), next 2021-06-18
    ev = _world({"2021-01-07": (3790.0, 3795.0, 3790.0), d: (3800.0, 3810.0, 3805.0)})
    T = _ny(d, "16:00:01")
    got = B.es_basis_full_bpw(ev, T)
    # the rate of 2021-01-07 is published 2021-01-08 16:15 ET (after the 15:59 bar + 61 s) -> 2021-01-06's rate is used
    div = 10 * 1.41 * 70 / 91                 # window (2020-01-09, 2020-03-19] inside the 2020-03-20 quarter
    assert got == pytest.approx(_hand_b(3800.0, 3810.0, d, "2021-03-19", 0.08, div), rel=1e-12)
    st = B.state_at(B.Inputs(ev, T, B.LB_BASIS, B.BAR_WINDOW["basis"], True), np.datetime64(d))
    assert st["tau_days"] == 70 and st["F1"] == 3810.0 and st["S"] == 3800.0
    # stable over the weekend: a newer rate visible on Monday morning does not change session d's state
    assert B.es_basis_full_bpw(ev, _ny("2021-01-11", "09:00")) == got
    # before the 15:59 bar is visible (16:00:00 ET) the value is the previous session's
    prev = B.es_basis_full_bpw(ev, _ny(d, "16:00:00"))
    assert prev == pytest.approx(_hand_b(3790.0, 3795.0, "2021-01-07", "2021-03-19", 0.08, 10 * 1.41 * 71 / 91), rel=1e-12)


def test_rate_published_after_the_bar_is_not_used() -> None:
    d = "2021-01-08"
    T = _ny(d, "16:00:01")
    rates = [_rate("2021-01-05", 0.08), _rate("2021-01-06", 0.08),
             _rate("2021-01-07", 9.0)]                       # published 2021-01-08 16:15 ET: after the decision
    base = B.es_basis_full_bpw(_world({d: (3800.0, 3810.0, 3805.0)}, rates), T)
    assert base == pytest.approx(_hand_b(3800.0, 3810.0, d, "2021-03-19", 0.08, 10 * 1.41 * 70 / 91), rel=1e-12)
    # even handed to f directly and even when T is days later, session d keeps the rate visible at its bar
    late = B.es_basis_full_bpw(_world({d: (3800.0, 3810.0, 3805.0)}, rates), _ny("2021-01-12", "12:00"))
    assert late == base
    # a rate row whose available_ts is after T is ignored even if it sits in the frame
    early = [_rate("2021-01-06", 9.0, avail=T + pd.Timedelta(seconds=1)), _rate("2021-01-05", 0.08)]
    assert B.es_basis_full_bpw(_world({d: (3800.0, 3810.0, 3805.0)}, early), T) == pytest.approx(base, rel=1e-12)
    # stale rate (> 10 days before d) -> NaN
    assert np.isnan(B.es_basis_full_bpw(_world({d: (3800.0, 3810.0, 3805.0)}, [_rate("2020-12-20", 0.08)]), T))


def test_strict_minute_no_fallback_and_roll_switches_contract() -> None:
    # ES front bar missing at 15:59 -> NaN (no earlier day, no other minute)
    ev = _world({"2021-01-07": (3790.0, 3795.0, 3790.0), "2021-01-08": (3800.0, None, 3805.0)})
    assert np.isnan(B.es_basis_full_bpw(ev, _ny("2021-01-08", "16:30")))
    # 2021-03-05 is exactly 14 days before the March expiry -> the June contract is the front, tau = 105 days
    d = "2021-03-05"
    ev = _world({d: (3840.0, 3830.0, 3825.0)})
    st = B.state_at(B.Inputs(ev, _ny(d, "16:30"), B.LB_BASIS, B.BAR_WINDOW["basis"], True), np.datetime64(d))
    assert st["tau_days"] == 105 and st["F1"] == 3830.0
    # 2021-03-04 (15 days) still uses March: provide only a June bar -> NaN
    rows = [_bar("SPX", "2021-03-04", "15:59", 3840.0), _bar("ES.F.2021-06-18", "2021-03-04", "15:59", 3830.0)]
    ev = _frame(rows + [_rate("2021-03-02", 0.05)] + DIVS)
    assert np.isnan(B.es_basis_full_bpw(ev, _ny("2021-03-04", "16:30")))
    # session more than 10 days before T -> NaN
    ev = _world({"2021-01-08": (3800.0, 3810.0, 3805.0)})
    assert np.isnan(B.es_basis_full_bpw(ev, _ny("2021-01-19", "12:00")))


def test_calspread_hand_computed() -> None:
    d = "2021-01-08"
    ev = _world({d: (3800.0, 3810.0, 3802.0)})
    got = B.es_calspread_minus_r_bpw(ev, _ny(d, "16:00:01"))
    r = -np.log(1 - 0.0008 * 91 / 360) * 365 / 91
    want = 1e4 * 7 / 365 * ((np.log(3802.0) - np.log(3810.0)) / (91 / 365) - r)
    assert got == pytest.approx(want, rel=1e-12)
    assert np.isnan(B.es_calspread_minus_r_bpw(_world({d: (3800.0, 3810.0, None)}), _ny(d, "16:00:01")))


def test_chg4_is_difference_of_two_states() -> None:
    days = {"2021-01-08": (3800.0, 3810.0, 3805.0), "2021-01-11": (3790.0, 3801.0, 3796.0),
            "2021-02-05": (3880.0, 3887.0, 3880.0)}
    ev = _world(days)
    T = _ny("2021-02-05", "16:30")
    inp = B.Inputs(ev, T, B.LB_CHG, B.BAR_WINDOW["chg"], True)
    want = B.state_at(inp, np.datetime64("2021-02-05"))["b_bpw"] - B.state_at(inp, np.datetime64("2021-01-08"))["b_bpw"]
    assert B.es_basis_full_bpw_chg4(ev, T) == pytest.approx(want, rel=1e-12) and np.isfinite(want)
    # d4 must be on or before d - 28 days: with only 2021-01-11 before (25 days) -> NaN
    ev = _world({"2021-01-11": days["2021-01-11"], "2021-02-05": days["2021-02-05"]})
    assert np.isnan(B.es_basis_full_bpw_chg4(ev, T))


def test_extra_history_and_rows_past_T_change_nothing() -> None:
    d = "2021-01-08"
    T = _ny(d, "16:00:01")
    ev = _world({"2021-01-07": (3790.0, 3795.0, 3790.0), d: (3800.0, 3810.0, 3805.0)})
    base = {f: getattr(B, f)(ev, T) for f in ("es_basis_full_bpw", "es_calspread_minus_r_bpw")}
    future = _world({"2021-01-11": (9000.0, 1.0, 2.0), "2021-01-12": (1.0, 9000.0, 3.0)}, [_rate("2021-01-08", 50.0)])
    future = future[future["instrument_id"] != B.SPY_ID]
    future = pd.concat([future, _frame([_div("2021-01-11", 99.0)])], ignore_index=True)   # a future ex-date
    old = _world({"2019-06-03": (2700.0, 2690.0, 2680.0)}, [_rate("2019-05-31", 2.3)])
    old = old[old["instrument_id"] != B.SPY_ID]
    more = _frame(pd.concat([ev, future, old], ignore_index=True).to_dict("records"))
    for f, v in base.items():
        assert getattr(B, f)(more, T) == v, f


# --------------------------------------------------------------------------------------------- xasset
def _idx(inst: str, d: str, close: float) -> dict:
    t = pd.Timestamp(d, tz="UTC")
    return {"instrument_id": inst, "event_time": t, "available_ts": _ny(d, "16:30"), "close": close}


def test_xasset_iv_gap_hand_computed_and_nan_rules() -> None:
    v = {"VIX": 20.0, "OVX": 35.0, "GVZ": 15.0, "VXTLT": 14.0, "VXEEM": 22.0}
    rows = [_idx(k, "2021-01-07", x) for k, x in v.items()] + [_idx(k, "2021-01-08", 2 * x) for k, x in v.items()]
    ev = _frame(rows)
    want = np.log(20.0) - np.mean(np.log([35.0, 15.0, 14.0, 22.0]))
    assert X.xasset_iv_gap(ev, _ny("2021-01-07", "17:00")) == pytest.approx(want, rel=1e-12)
    # 2021-01-08 rows are visible only from 16:30 ET
    assert X.xasset_iv_gap(ev, _ny("2021-01-08", "16:29")) == pytest.approx(want, rel=1e-12)
    want2 = np.log(40.0) - np.mean(np.log([70.0, 30.0, 28.0, 44.0]))
    assert X.xasset_iv_gap(ev, _ny("2021-01-08", "16:30")) == pytest.approx(want2, rel=1e-12)
    # a receiver missing on the latest VIX date -> NaN (no forward fill)
    ev2 = _frame([r for r in rows if not (r["instrument_id"] == "VXEEM" and r["event_time"].day == 8)])
    assert np.isnan(X.xasset_iv_gap(ev2, _ny("2021-01-08", "17:00")))
    assert np.isnan(X.xasset_iv_gap(ev, _ny("2021-01-25", "17:00")))       # nothing within 10 days


# --------------------------------------------------------------------------------------------- A12-style (real store)
@pytest.fixture()
def _use_store(store):
    rt.configure(store)
    yield
    rt.configure(None)


def _eq(a: float, b: float) -> bool:
    return a == b or (np.isnan(a) and np.isnan(b))


@pytest.mark.usefixtures("_use_store")
def test_a12_parity_20_random_timestamps_per_new_feature() -> None:
    """offline (all visible history) == online (registered lookback) on 20 random T per feature, T drawn over the
    first input table's span as the judge does (bars_1m from 2008, index_daily from 1990)."""
    rng = np.random.default_rng(20261119)
    spans = {"bars_1m": ("2008-03-01", "2025-06-30"), "index_daily": ("1990-02-01", "2025-06-30")}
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


SCRATCH = ["bars_1m/instrument=SPX/year=2020", "bars_1m/instrument=ES.F.2020-03-20",
           "bars_1m/instrument=ES.F.2020-06-19", "bars_1m/instrument=ES.F.2020-09-18",
           "rates_daily/instrument=RATES.USD.TBILL.3M", "corporate_actions/instrument=ETF.SPY",
           *[f"index_daily/instrument={k}" for k in ("VIX", "OVX", "GVZ", "VXTLT", "VXEEM")]]


def test_future_rows_do_not_change_new_features(canonical_root: Path, store, tmp_path: Path) -> None:
    dst = tmp_path / "canonical"
    for rel in SCRATCH:
        if not (canonical_root / rel).exists():
            pytest.skip(f"{rel} not in this canonical layer")
        shutil.copytree(canonical_root / rel, dst / rel)
    for p in dst.rglob("*"):
        if p.is_dir():
            p.chmod(0o755)
    from src.data.store import Store
    scratch = Store(dst)
    T = pd.Timestamp("2020-03-13 21:30", tz="UTC")          # Friday 2020-03-13 17:30 ET (EDT)
    rt.configure(scratch)
    try:
        before = {n: rt.offline(n, T, reg_inst) for n, reg_inst in
                  (("es_basis_full_bpw", "ES"), ("es_calspread_minus_r_bpw", "ES"), ("es_basis_full_bpw_chg4", "ES"),
                   ("xasset_iv_gap", "VIX"))}
        assert all(np.isfinite(v) for v in before.values()), before
        shift = pd.Timedelta(days=3)
        for tbl, inst, cols in (("bars_1m", "SPX", ["close"]), ("bars_1m", "ES.F.2020-06-19", ["close"]),
                                ("rates_daily", B.RATE_ID, None), ("corporate_actions", B.SPY_ID, None),
                                ("index_daily", "VIX", None)):
            extra = store.as_of(T, inst, None, table=tbl)
            extra = extra.tail(200 if tbl == "bars_1m" else 3).copy()
            # move the rows to just after T (keeping each row's available_ts - event_time delay)
            sh = (T - pd.to_datetime(extra["event_time"], utc=True).min()).ceil("D") + shift
            extra["event_time"] = extra["event_time"] + sh
            for c in ("available_ts", "valid_from", "knowledge_from"):
                extra[c] = extra[c] + sh
            for c in ("close", "rate_pct", "amount"):
                if c in extra:
                    extra[c] = extra[c] * 3
            extra["source_seq"] = extra["source_seq"] + 30_000_000
            assert (pd.to_datetime(extra["available_ts"], utc=True) > T).all()
            scratch.append(extra, table=tbl)
        # a rate row dated before T but published after T (the PIT case) is invisible too
        r = store.as_of(T, B.RATE_ID, None, table="rates_daily").tail(1).copy()
        r["available_ts"] = r["knowledge_from"] = T + pd.Timedelta(seconds=1)
        r["rate_pct"] = 25.0
        r["source_seq"] = r["source_seq"] + 40_000_000
        scratch.append(r, table="rates_daily")
        for n, v in before.items():
            inst = "VIX" if n == "xasset_iv_gap" else "ES"
            assert rt.offline(n, T, inst) == v == rt.online(n, T, inst), n
    finally:
        rt.configure(None)
