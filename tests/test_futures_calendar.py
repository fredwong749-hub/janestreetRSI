"""Rubric A8/A9 (player side): VX expiry calendar, continuous splices, contract-universe PIT."""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.data import futures_calendar as fc
from src.etl.ingest import DEFAULT_RAW

VX_DIR = DEFAULT_RAW / "cboe" / "VX_contracts"
RAW_FILES = sorted(VX_DIR.glob("VX_*.csv")) if VX_DIR.is_dir() else []
needs_raw = pytest.mark.skipif(not RAW_FILES, reason="raw Cboe VX files not available")


# ---------------------------------------------------------------- vx_expiry
@needs_raw
def test_vx_expiry_matches_every_raw_file_name() -> None:
    exp = [dt.date.fromisoformat(re.search(r"(\d{4}-\d{2}-\d{2})", p.name).group(1)) for p in RAW_FILES]
    assert len(exp) >= 159
    bad = []
    for e in exp:
        y, m = fc.contract_month(e)  # label derived from the file's expiry
        if fc.vx_expiry(y, m) != e:
            bad.append((e, fc.vx_expiry(y, m)))
    assert not bad
    # the 159 contract months are consecutive: 2013-01 .. 2026-03 and every one matches
    months = sorted(fc.contract_month(e) for e in exp)
    assert months[0] == (2013, 1) and months[-1] == (2026, 3) and len(set(months)) == len(months)


def test_vx_expiry_rule_cases_and_months_without_file() -> None:
    assert fc.vx_expiry(2020, 4) == dt.date(2020, 4, 15)  # 3rd Fri of May = 05-15, minus 30 days
    assert fc.vx_expiry(2022, 2) == dt.date(2022, 2, 16)  # 3rd Fri of Mar = 03-18
    assert fc.vx_expiry(2018, 12) == dt.date(2018, 12, 19)  # Dec contract, 3rd Fri of Jan = 01-18
    assert fc.vx_expiry(2014, 12) == dt.date(2014, 12, 17)
    # Good Friday 2022-04-15 is the 3rd Friday of April: 30 days before 04-14 = Tue 03-15
    assert fc.vx_expiry(2022, 3) == dt.date(2022, 3, 15)
    # months beyond the last raw file (2026-03) still work
    assert fc.vx_expiry(2026, 9).weekday() == 2
    with pytest.raises(ValueError):
        fc.vx_expiry(2020, 13)


# ---------------------------------------------------------------- splice, hand computed
def _rows() -> pd.DataFrame:
    """Three contracts A (exp 2020-01-15), B (exp 2020-02-19), C (exp 2020-03-18)."""
    def r(cid: str, day: str, settle: float | None) -> dict:
        return {"instrument_id": f"VX.F.{cid}", "event_time": pd.Timestamp(day, tz="UTC"),
                "close": settle, "settle": np.nan if settle is None else settle}
    rows = [
        r("2020-01-15", "2020-01-13", 10), r("2020-01-15", "2020-01-14", 11), r("2020-01-15", "2020-01-15", 12),
        r("2020-02-19", "2020-01-13", 20), r("2020-02-19", "2020-01-14", 21), r("2020-02-19", "2020-01-15", 22),
        r("2020-02-19", "2020-01-16", 23), r("2020-02-19", "2020-02-18", 24), r("2020-02-19", "2020-02-19", 25),
        r("2020-03-18", "2020-01-14", 30), r("2020-03-18", "2020-01-15", 31), r("2020-03-18", "2020-01-16", 32),
        r("2020-03-18", "2020-02-18", 35), r("2020-03-18", "2020-02-19", 36),
    ]
    return pd.DataFrame(rows)


def test_splice_front_month_hand_computed() -> None:
    rows = _rows()
    # c0 days: 01-13 A10, 01-14 A11, 01-15 B22 (A expired that day), 01-16 B23, 02-18 B24, 02-19 C36
    u = fc.splice(rows, 0, "unadjusted")
    assert list(u["contract_id"].str[-10:]) == ["2020-01-15"] * 2 + ["2020-02-19"] * 3 + ["2020-03-18"]
    assert u["settle"].tolist() == [10, 11, 22, 23, 24, 36]
    assert u["adj_settle"].tolist() == u["settle"].tolist()
    # roll 1: old=A@01-14=11, new=B@01-15=22 (+11, x2); roll 2: old=B@02-18=24, new=C@02-19=36 (+12, x1.5)
    a = fc.splice(rows, 0, "absolute")
    assert a["adj_settle"].tolist() == pytest.approx([10 + 11 + 12, 11 + 11 + 12, 22 + 12, 23 + 12, 24 + 12, 36])
    q = fc.splice(rows, 0, "ratio")
    assert q["adj_settle"].tolist() == pytest.approx([10 * 2 * 1.5, 11 * 2 * 1.5, 22 * 1.5, 23 * 1.5, 24 * 1.5, 36])


def test_splice_second_month_and_empty_and_nan_roll() -> None:
    rows = _rows()
    c1 = fc.splice(rows, 1, "unadjusted")  # 2nd eligible: 01-13 B, 01-14 B, 01-15 C, 01-16 C, 02-18 C; 02-19 only C
    assert c1["settle"].tolist() == [20, 21, 31, 32, 35]
    assert fc.splice(rows, 5, "absolute").empty
    # missing settle on the new contract at a roll: no adjustment, row retained
    r2 = rows.copy()
    r2.loc[(r2.instrument_id == "VX.F.2020-02-19") & (r2.event_time == pd.Timestamp("2020-01-15", tz="UTC")), "settle"] = np.nan
    a = fc.splice(r2, 0, "absolute")
    assert len(a) == 6 and np.isnan(a["settle"].iloc[2])
    assert a["adj_settle"].iloc[0] == pytest.approx(10 + 12)  # only the second roll adjusts
    with pytest.raises(ValueError):
        fc.splice(rows, 0, "bogus")


def _naive(rows: pd.DataFrame, n: int, method: str) -> pd.DataFrame:
    """Independent loop implementation of the contract roll/adjust rules (for cross-checking)."""
    r = rows.copy()
    r["expiry"] = pd.to_datetime(r["instrument_id"].str[5:]).dt.date
    r["day"] = pd.to_datetime(r["event_time"], utc=True).dt.date
    recs = []
    for day, g in r.groupby("day"):
        el = g[g["expiry"] > day].sort_values("expiry")
        if len(el) > n:
            recs.append((day, el.iloc[n]["instrument_id"], float(el.iloc[n]["settle"])))
    s = [x[2] for x in recs]
    adj = list(s)
    if method != "unadjusted":
        for i in range(len(recs) - 1, 0, -1):
            if recs[i][1] != recs[i - 1][1]:
                new, old = s[i], s[i - 1]
                if not (np.isfinite(new) and np.isfinite(old)):
                    continue
                for j in range(i):
                    if method == "absolute":
                        adj[j] += new - old
                    elif old != 0 and new != 0:
                        adj[j] *= new / old
    return pd.DataFrame({"day": [x[0] for x in recs], "adj": adj})


@pytest.mark.parametrize("method", fc.METHODS)
def test_splice_matches_naive_on_real_cboe_rows(store, method: str) -> None:
    rows = fc.cboe_rows(store, "2100-01-01")
    got = fc.splice(rows, 0, method)
    sub = rows[pd.to_datetime(rows["event_time"], utc=True) < pd.Timestamp("2015-06-01", tz="UTC")]
    ref = _naive(sub, 0, method)
    g = fc.splice(sub, 0, method)
    assert len(g) == len(ref) and np.allclose(g["adj_settle"], ref["adj"], rtol=1e-9, equal_nan=True)
    assert len(got) > 3000 and got["event_time"].is_monotonic_increasing
    assert list(got.columns) == ["event_time", "contract_id", "close", "settle", "adj_settle"]


def test_continuous_series_is_point_in_time(store) -> None:
    full = fc.continuous_series("VX", 0, "unadjusted", as_of="2100-01-01", store=store)
    T = pd.Timestamp("2019-06-12 23:00", tz="UTC")
    part = fc.continuous_series("VX", 0, "unadjusted", as_of=T, store=store)
    assert part["event_time"].max() <= T and len(part) < len(full)
    both = part.merge(full, on="event_time", suffixes=("_p", "_f"))
    assert len(both) == len(part)
    assert (both["contract_id_p"] == both["contract_id_f"]).all()


# ---------------------------------------------------------------- A8(2) / A9
@needs_raw
def test_final_settlement_row_is_cboe_last_row(store) -> None:
    rows = fc.cboe_rows(store, "2100-01-01")
    rows = rows.assign(day=pd.to_datetime(rows["event_time"], utc=True).dt.date)
    for p in RAW_FILES:
        raw = pd.read_csv(p)
        cid = f"VX.F.{re.search(r'(\d{4}-\d{2}-\d{2})', p.name).group(1)}"
        g = rows[rows["instrument_id"] == cid]
        last = g.sort_values("day").iloc[-1]
        assert last["day"] == pd.to_datetime(raw["Trade Date"].iloc[-1]).date()
        assert last["settle"] == pytest.approx(float(raw["Settle"].iloc[-1])) or raw["Settle"].iloc[-1] == 0


@needs_raw
def test_contract_universe_pit_complete_at_40_random_dates(store) -> None:
    first: dict[str, dt.date] = {}
    for p in RAW_FILES:
        e = re.search(r"(\d{4}-\d{2}-\d{2})", p.name).group(1)
        first[f"VX.F.{e}"] = pd.to_datetime(pd.read_csv(p)["Trade Date"].iloc[0]).date()
    days = sorted(set(first.values()))
    rng = np.random.default_rng(20261110)
    for i in rng.integers(30, len(days) - 1, size=40):
        d = days[int(i)]
        T = pd.Timestamp(d, tz="UTC") + pd.Timedelta(hours=23)
        got = set(store.as_of(T, None, [], table="futures_daily")["instrument_id"])
        want = {c for c, f in first.items() if f <= d - dt.timedelta(days=2) and dt.date.fromisoformat(c[5:]) > d}
        assert want <= got, (d, sorted(want - got))
