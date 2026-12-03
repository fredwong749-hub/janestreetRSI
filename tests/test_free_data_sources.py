"""INFRA-A-000007: three free sources behind Store.as_of.

* ``index_daily`` gains the Cboe index histories (VVIX, VIX3M, VIX9D, VIX6M, VIX1D, SKEW);
* ``macro_surprises`` holds the FRBSF Bauer-Swanson FOMC surprises (two sheet vintages);
* ``positioning_weekly`` holds the CFTC TFF futures-only ES / VIX rows with the release-day rule.

Reader row counts and date ranges (raw/<source>/PROVENANCE.md), the CFTC release rule (a Tuesday row is
invisible on Wednesday and visible on Friday 15:31 ET), the FOMC-date join, the overlap agreement, append-only
on the new tables, the extract vs the yearly originals, and the two registered features.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.data.store import DuplicateKeyError, Store
from src.etl import ingest as ing
from src.features import runtime as fr

RAW = ing.DEFAULT_RAW
needs_raw = pytest.mark.skipif(not (RAW / "cftc" / "SHA256SUMS").exists(), reason="raw free-data sources not present")
NEW_PARTS = ["index_daily/instrument=VIX9D", "index_daily/instrument=VIX3M", "macro_surprises", "positioning_weekly"]


def _hashes(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*.parquet")}


@pytest.fixture(scope="module")
def indices() -> pd.DataFrame:
    if not (RAW / "cboe_indices" / "SHA256SUMS").exists():
        pytest.skip("raw cboe_indices not present")
    return ing.read_cboe_indices(RAW)


@pytest.fixture(scope="module")
def surprises() -> pd.DataFrame:
    if not (RAW / "frbsf" / "SHA256SUMS").exists():
        pytest.skip("raw frbsf not present")
    return ing.read_macro_surprises(RAW)


@pytest.fixture(scope="module")
def tff() -> pd.DataFrame:
    if not (RAW / "cftc" / "SHA256SUMS").exists():
        pytest.skip("raw cftc not present")
    return ing.read_cftc_tff(RAW)


@pytest.fixture()
def new_store(canonical_root: Path, tmp_path: Path) -> Store:
    """Writable copy of only the new partitions (plus VIX9D/VIX3M)."""
    dst = tmp_path / "canonical"
    for rel in NEW_PARTS:
        shutil.copytree(canonical_root / rel, dst / rel)
    for p in dst.rglob("*"):
        if p.is_dir():
            p.chmod(0o755)
    return Store(dst)


# ----------------------------------------------------------------------------- Cboe index histories


@needs_raw
def test_cboe_index_counts_and_ranges(indices: pd.DataFrame) -> None:
    """Row counts, first and last dates from raw/cboe_indices/PROVENANCE.md."""
    exp = {"VVIX": (4800, "2006-03-06"), "VIX3M": (3969, "2009-09-18"), "VIX9D": (3643, "2011-01-04"),
           "SKEW": (8923, "1990-01-02"), "VIX1D": (784, "2022-05-13"), "VIX6M": (4401, "2008-01-02")}
    # INFRA-A-000016: the reader also returns the cboe_indices_ext/ instruments (tests/test_cboe_indices_ext.py)
    assert set(indices["instrument_id"]) == set(exp) | set(ing.CBOE_INDEX_EXT_INSTRUMENTS)
    for inst, (n, first) in exp.items():
        sub = indices[indices["instrument_id"] == inst]
        assert len(sub) == n and sub["event_time"].is_monotonic_increasing, inst
        assert sub["event_time"].iloc[0] == pd.Timestamp(first, tz="UTC") and sub["event_time"].iloc[-1] == pd.Timestamp("2025-06-30T00:00Z")
        assert sub["source_seq"].tolist() == list(range(n))
    assert (indices["source"] == "cboe.index_history").all() and indices["event_time"].max() <= ing.CUTOFF
    assert (indices["available_ts"].dt.tz_convert("America/New_York").dt.strftime("%H:%M") == "16:30").all()
    assert (indices["available_ts"] - indices["event_time"]).dt.total_seconds().isin([73800, 77400]).all()


@needs_raw
def test_cboe_flat_rows_documented_not_dropped(indices: pd.DataFrame) -> None:
    note = ing.READER_NOTES["cboe.index_history"]
    flat = (indices["open"] == indices["close"]) & (indices["high"] == indices["close"]) & (indices["low"] == indices["close"])
    counts = flat.groupby(indices["instrument_id"]).sum().to_dict()
    counts = {k: v for k, v in counts.items() if k in ing.CBOE_INDEX_INSTRUMENTS}
    assert counts == {"VVIX": 4800, "SKEW": 8923, "VIX6M": 1488, "VIX9D": 722, "VIX1D": 222, "VIX3M": 0}
    assert note["VIX6M"]["last_flat_date"] == "2013-11-26" and note["VIX9D"]["last_flat_date"] == "2013-11-15"
    assert note["VIX1D"]["last_flat_date"] == "2023-03-31" and note["VIX3M"]["last_flat_date"] is None
    assert note["VVIX"]["close_only"] and note["SKEW"]["close_only"] and not note["VIX6M"]["close_only"]
    # the one OHLC violation (VIX6M 2019-07-05, low above open/close) is quarantined by the generic rule, nothing else
    clean, q = ing.split_quarantine(indices[indices["instrument_id"].isin(ing.CBOE_INDEX_INSTRUMENTS)], RAW)
    assert len(q) == 1 and q["instrument_id"].iloc[0] == "VIX6M" and q["reason"].iloc[0] == "low_above_open_close"
    assert q["raw_row_ref"].iloc[0] == "cboe_indices/VIX6M_History.csv#row=2896"
    assert len(clean) == int(indices["instrument_id"].isin(ing.CBOE_INDEX_INSTRUMENTS).sum()) - 1


def test_cboe_reader_rejects_unknown_index_and_columns(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    (raw / "cboe_indices").mkdir(parents=True)
    (raw / "cboe_indices" / "VXTLT_History.csv").write_text("DATE,VXTLT\n01/02/2020,10\n")
    with pytest.raises(ValueError, match="unexpected Cboe index"):
        ing.read_cboe_indices(raw)
    (raw / "cboe_indices" / "VXTLT_History.csv").unlink()
    (raw / "cboe_indices" / "VVIX_History.csv").write_text("DATE,OPEN,CLOSE\n01/02/2020,10,11\n")
    with pytest.raises(ValueError, match="unexpected columns"):
        ing.read_cboe_indices(raw)
    (raw / "cboe_indices" / "VVIX_History.csv").write_text("DATE,VVIX\n01/03/2020,10\n01/02/2020,11\n")
    with pytest.raises(ValueError, match="strictly increasing"):
        ing.read_cboe_indices(raw)


@needs_raw
def test_cboe_indices_in_store_pit(store: Store) -> None:
    assert {"VVIX", "VIX3M", "VIX9D", "VIX6M", "VIX1D", "SKEW", "VIX"} <= set(store.instruments("index_daily"))
    # VIX9D 2024-03-01 (EST): visible from 21:30Z, not at 21:29:59Z; the VIX row is untouched
    def rows(T: str) -> pd.DataFrame:
        df = store.as_of(T, ["VIX9D", "VIX"], ["close"], table="index_daily")
        return df[df["event_time"] == pd.Timestamp("2024-03-01T00:00Z")]
    assert set(rows("2024-03-01T21:29:59Z")["instrument_id"]) == set()
    assert set(rows("2024-03-01T21:30:00Z")["instrument_id"]) == {"VIX", "VIX9D"}
    vv = store.as_of("2025-07-01T00:00Z", "VVIX", ["open", "high", "low", "close"], table="index_daily")
    assert len(vv) == 4800 and (vv[["open", "high", "low"]].to_numpy() == vv[["close"]].to_numpy()).all()
    assert vv["close"].iloc[-1] == 89.74
    v6 = store.as_of("2025-07-01T00:00Z", "VIX6M", ["close"], table="index_daily")
    assert len(v6) == 4400 and not (v6["event_time"] == pd.Timestamp("2019-07-05T00:00Z")).any()


# ----------------------------------------------------------------------------- FRBSF surprises


@needs_raw
def test_surprises_counts_and_pit(surprises: pd.DataFrame) -> None:
    u = surprises[surprises["instrument_id"] == "MPS.FOMC"]
    o = surprises[surprises["instrument_id"] == "MPS.FOMC@original"]
    assert len(u) == 361 and len(o) == 323 and len(surprises) == 684
    assert (u["source"] == "frbsf.mps_fomc_update_2023").all() and (o["source"] == "frbsf.mps_fomc_original").all()
    ny = u["event_time"].dt.tz_convert("America/New_York")
    assert ny.iloc[0].strftime("%Y-%m-%d %H:%M") == "1988-02-04 11:30" and ny.iloc[-1].strftime("%Y-%m-%d %H:%M") == "2023-12-13 14:00"
    assert o["event_time"].dt.tz_convert("America/New_York").iloc[-1].strftime("%Y-%m-%d") == "2019-12-11"
    # availability: max(15:00 ET, announcement + 30 min); all announcements are in the window [07:00, 17:00] ET
    floor = ny.dt.normalize() + pd.Timedelta(hours=15)
    exp = pd.concat([floor, ny + pd.Timedelta(minutes=30)], axis=1).max(axis=1).dt.tz_convert("UTC")
    assert (u["available_ts"] == exp.astype("datetime64[us, UTC]")).all()
    assert (u["available_ts"] >= u["event_time"] + pd.Timedelta(minutes=30)).all()
    d = (u["available_ts"] - u["event_time"]).dt.total_seconds()
    assert d.min() == 1800 and d.median() == 3600 and d.max() == 28800
    cut = u[ny.dt.strftime("%Y-%m-%d %H:%M") == "2020-03-15 17:00"]   # Sunday emergency cut: available 17:30 ET
    assert len(cut) == 1 and cut["available_ts"].iloc[0] == pd.Timestamp("2020-03-15T21:30Z") and bool(cut["unscheduled"].iloc[0])
    assert u["unscheduled"].sum() == 68 and u["highlighted"].sum() == 3
    assert u["vintage"].str.startswith("frbsf-2024-10-11").all() and o["vintage"].str.startswith("frbsf-2022-08-15").all()
    # NA -> null, numbers kept at full precision
    assert u["ff1"].isna().sum() == 243 and u["mps_orth"].isna().sum() == 13 and u["mps"].isna().sum() == 1
    assert u["mps"].iloc[-1] == pytest.approx(-0.08186079481065965)
    assert surprises["event_time"].max() <= ing.CUTOFF


@needs_raw
def test_surprises_fomc_calendar_join(surprises: pd.DataFrame) -> None:
    note = ing.READER_NOTES["frbsf.mps_fomc_update_2023"]
    assert note["calendar_start"] == "2008-01-22"
    up = note["update_2023"]
    assert (up["rows_from_calendar_start"], up["matched_calendar_rows"]) == (137, 133)
    assert up["surprise_dates_not_in_calendar"] == ["2020-03-19", "2020-03-23", "2020-03-31", "2020-08-27"]
    assert up["calendar_fomc_dates_without_surprise"] == ["2010-05-09"]
    orig = note["original"]
    assert (orig["rows_from_calendar_start"], orig["matched_calendar_rows"]) == (100, 100)
    u = surprises[surprises["instrument_id"] == "MPS.FOMC"]
    pre = u["event_time"] < pd.Timestamp("2008-01-01T00:00Z")
    assert u.loc[pre, "calendar_event_ts"].isna().all() and u.loc[pre, "calendar_scheduled"].isna().all()
    assert u.loc[~pre, "calendar_event_ts"].notna().sum() == 133
    # matched rows: the calendar instant is the same decision (same New-York date; same minute for the 14:00 rows)
    m = u[u["calendar_event_ts"].notna()]
    same_day = m["calendar_event_ts"].dt.tz_convert("America/New_York").dt.date == m["event_time"].dt.tz_convert("America/New_York").dt.date
    assert same_day.all()
    assert (m.loc[m["announcement_time_et"] == "2:00pm", "calendar_event_ts"] == m.loc[m["announcement_time_et"] == "2:00pm", "event_time"]).all()
    assert m["calendar_scheduled"].sum() == 127 and (~m["calendar_scheduled"].astype(bool)).sum() == 6


@needs_raw
def test_surprises_overlap_agreement_between_sheets(surprises: pd.DataFrame) -> None:
    ov = ing.READER_NOTES["frbsf.mps_fomc_update_2023"]["overlap"]
    assert (ov["rows_common"], ov["rows_update_only"], ov["rows_original_only"]) == (323, 38, 0)
    cols = ov["columns"]
    # the raw futures changes are the same inputs (float formatting aside); the PCA-based MPS is re-estimated
    assert cols["ed1"]["compared"] == 323 and cols["ed1"]["max_abs_diff"] < 0.1
    assert cols["nfp_surp"]["max_abs_diff"] == 0 and cols["bcom_3m"]["max_abs_diff"] < 1e-12
    assert cols["mps"]["max_abs_diff"] < 0.05 and cols["mps"]["within_1e-6"] == 0
    assert all(v["null_in_one_only"] == 0 for v in cols.values())


def test_surprise_time_parser() -> None:
    s = pd.Series(["2:00pm", "11:30am", "12:30pm", "12:05am", "5:00pm"])
    assert ing._parse_time_ampm(s).tolist() == [14 * 60, 11 * 60 + 30, 12 * 60 + 30, 5, 17 * 60]
    with pytest.raises(ValueError, match="unparseable"):
        ing._parse_time_ampm(pd.Series(["14:00"]))


@needs_raw
def test_surprises_in_store_pit(store: Store) -> None:
    assert store.instruments("macro_surprises") == ["MPS.FOMC", "MPS.FOMC@original"]
    # 2022-06-15 decision 14:00 EDT = 18:00Z: visible from 15:00 EDT = 19:00Z, not a second before
    def hit(T: str, inst: str = "MPS.FOMC") -> pd.DataFrame:
        df = store.as_of(T, inst, ["mps", "calendar_event_ts"], table="macro_surprises")
        return df[df["event_time"] == pd.Timestamp("2022-06-15T18:00Z")]
    assert hit("2022-06-15T18:59:59Z").empty and len(hit("2022-06-15T19:00:00Z")) == 1
    assert hit("2022-06-15T19:00:00Z")["calendar_event_ts"].iloc[0] == pd.Timestamp("2022-06-15T18:00Z")
    # the 2020-03-15 17:00 ET cut: visible from 21:30Z
    cut = pd.Timestamp("2020-03-15T21:00Z")
    at = store.as_of("2020-03-15T21:29:59Z", "MPS.FOMC", ["mps"], table="macro_surprises")
    assert not (at["event_time"] == cut).any()
    at = store.as_of("2020-03-15T21:30:00Z", "MPS.FOMC", ["mps"], table="macro_surprises")
    assert (at["event_time"] == cut).sum() == 1
    # the original sheet is a separate instrument; a plain MPS.FOMC read never returns it
    df = store.as_of("2025-01-01T00:00Z", "MPS.FOMC", ["vintage"], table="macro_surprises")
    assert len(df) == 361 and df["vintage"].str.startswith("frbsf-2024-10-11").all()
    # cross-table read with the calendar
    both = store.as_of("2022-07-01T00:00Z", ["MPS.FOMC", "MACRO.FOMC"], ["mps", "event_ts"])
    assert set(both["instrument_id"]) == {"MPS.FOMC", "MACRO.FOMC"}
    assert both.loc[both["instrument_id"] == "MACRO.FOMC", "mps"].isna().all()


# ----------------------------------------------------------------------------- CFTC release rule


@pytest.mark.parametrize("as_of,release,why", [
    ("2022-05-24", "2022-05-27", "plain week: Friday"),
    ("2024-01-16", "2024-01-19", "MLK Monday before the as-of date: no delay"),
    ("2024-05-28", "2024-05-31", "Memorial Day Monday: no delay"),
    ("2024-06-18", "2024-06-24", "Juneteenth Wednesday -> next Monday"),
    ("2024-07-02", "2024-07-08", "Independence Day Thursday -> next Monday"),
    ("2024-11-26", "2024-12-02", "Thanksgiving Thursday -> next Monday"),
    ("2024-12-24", "2024-12-30", "Christmas Wednesday -> next Monday"),
    ("2024-12-31", "2025-01-06", "New Year Wednesday -> next Monday"),
    ("2020-12-21", "2020-12-28", "Monday as-of, Christmas Friday -> next Monday"),
    ("2021-12-21", "2021-12-27", "Christmas Saturday observed Friday -> next Monday"),
    ("2023-07-03", "2023-07-10", "Monday as-of, July 4 Tuesday after the as-of date -> next Monday"),
    ("2013-10-08", "2013-11-08", "2013 shutdown embargo"),
    ("2013-10-29", "2013-11-08", "2013 shutdown embargo (last report)"),
    ("2018-12-24", "2019-03-15", "2018-19 shutdown embargo"),
    ("2019-03-05", "2019-03-15", "2018-19 shutdown embargo (last report)"),
    ("2019-03-12", "2019-03-15", "first normal release after the embargo"),
])
def test_cftc_release_day_rule(as_of: str, release: str, why: str) -> None:
    got = ing.cftc_release_days(pd.Series([pd.Timestamp(as_of)]))
    assert got.iloc[0] == pd.Timestamp(release), why
    ts = ing.cftc_release_ts(pd.Series([pd.Timestamp(as_of)]))
    assert ts.iloc[0].tz_convert("America/New_York").strftime("%Y-%m-%d %H:%M") == f"{release} 15:30"


def test_cftc_release_rule_rejects_weekend_and_skips_holiday_monday() -> None:
    with pytest.raises(ValueError, match="weekend"):
        ing.cftc_release_days(pd.Series([pd.Timestamp("2024-01-13")]))
    # a Friday holiday followed by a Monday holiday: next business day is the Tuesday (synthetic: Christmas
    # Friday 2026-12-25 and no Monday holiday -> Monday; the loop is exercised through the holiday set)
    assert ing.cftc_release_days(pd.Series([pd.Timestamp("2026-12-22")])).iloc[0] == pd.Timestamp("2026-12-28")
    assert ing.cftc_release_days(pd.Series([], dtype="datetime64[ns]")).empty


@needs_raw
def test_cftc_counts_ranges_and_types(tff: pd.DataFrame) -> None:
    """Per code counts and date ranges from raw/cftc/PROVENANCE.md; 87 typed columns + source_file."""
    assert len(tff) == 2732 and (tff["source"] == "cftc.tff_futures_only").all()
    exp = {"CFTC.ES": (994, "2006-06-13"), "CFTC.VX": (953, "2006-08-29"), "CFTC.ES_CONS": (785, "2010-06-15")}
    for inst, (n, first) in exp.items():
        sub = tff[tff["instrument_id"] == inst]
        assert len(sub) == n and sub["event_time"].min() == pd.Timestamp(first, tz="UTC") and sub["event_time"].max() == pd.Timestamp("2025-06-24T00:00Z")
    assert tff["event_time"].dt.day_of_week.value_counts().to_dict() == {1: 2703, 0: 27, 2: 2}
    assert (tff["report_date"] == tff["event_time"]).all()
    assert tff["as_of_date_in_form_yymmdd"].str.fullmatch(r"\d{6}").all()
    assert tff["cftc_contract_market_code"].map(ing.TFF_INSTRUMENTS).eq(tff["instrument_id"]).all()
    # integer counts, nullable traders ('.' in the yearly files), float percentages
    assert str(tff["open_interest_all"].dtype) in ("int64", "Int64") and tff["open_interest_all"].notna().all()
    assert tff["traders_other_rept_spread_all"].isna().sum() == 286 and tff["change_in_open_interest_all"].isna().sum() == 6
    assert tff["pct_of_oi_dealer_long_all"].dtype == "float64" and tff["conc_net_le_8_tdr_short_all"].between(0, 100).all()
    assert (tff["futonly_or_combined"] == "FutOnly").all() and tff["source_file"].str.endswith(".txt").all()
    last = tff[(tff["instrument_id"] == "CFTC.ES") & (tff["event_time"] == pd.Timestamp("2025-06-24T00:00Z"))].iloc[0]
    assert (last["open_interest_all"], last["dealer_positions_long_all"], last["dealer_positions_short_all"]) == (1886352, 137756, 746446)
    assert last["pct_of_oi_dealer_short_all"] == 39.6 and last["traders_tot_all"] == 435 and last["conc_gross_le_4_tdr_long_all"] == 11.1
    # the "no identity" row of the combined file (six-decimal integers) parses to the same ints
    first = tff[(tff["instrument_id"] == "CFTC.ES") & (tff["event_time"] == pd.Timestamp("2006-06-13T00:00Z"))].iloc[0]
    assert first["open_interest_all"] == 2042655 and pd.isna(first["change_in_open_interest_all"]) and first["traders_tot_all"] == 254


@needs_raw
def test_cftc_availability_is_the_release(tff: pd.DataFrame) -> None:
    rel = ing.cftc_release_ts(tff["event_time"].dt.tz_localize(None))
    assert (tff["available_ts"] == rel.astype("datetime64[us, UTC]")).all()
    delay = (tff["available_ts"] - tff["event_time"]).dt.total_seconds()
    assert delay.min() == 246600 and delay.median() == 329400                # Wed as-of -> Fri; Tue 00:00Z -> Fri 15:30 EDT
    assert (tff["available_ts"].dt.tz_convert("America/New_York").dt.strftime("%H:%M") == "15:30").all()
    assert (tff["available_ts"].dt.tz_convert("America/New_York").dt.day_of_week <= 4).all()
    note = ing.READER_NOTES["cftc.tff_futures_only"]
    assert note["rows_delayed_past_friday"] == 239 and note["delay_days"]["max"] == pytest.approx(81.8125)
    assert ing.SOURCES["cftc.tff_futures_only"].kind == "ASSUMED"


@needs_raw
def test_cftc_tuesday_row_invisible_wednesday_visible_friday_1531(store: Store) -> None:
    """The point of the table: Tuesday 2022-05-24 positions are not visible on Wednesday, nor on Friday 15:29
    ET, and are visible on Friday 15:31 ET (EDT -> 19:31Z)."""
    tue = pd.Timestamp("2022-05-24T00:00Z")
    def latest(T: str) -> pd.Timestamp:
        df = store.as_of(T, "CFTC.ES", ["open_interest_all"], table="positioning_weekly")
        return df["event_time"].max()
    assert latest("2022-05-25T12:00Z") == tue - pd.Timedelta(days=7)
    assert latest("2022-05-27T19:29:00Z") == tue - pd.Timedelta(days=7)
    assert latest("2022-05-27T19:31:00Z") == tue
    # holiday week: Thanksgiving 2024 report (Tue 11-26) not visible Friday 11-29, visible Monday 12-02 15:31 EST
    assert latest("2024-11-29T21:00Z") == pd.Timestamp("2024-11-19T00:00Z")
    assert latest("2024-12-02T20:31Z") == pd.Timestamp("2024-11-26T00:00Z")
    # 2018-19 shutdown: the 2018-12-24 report is unseen until 2019-03-15 15:30 EDT (19:30Z)
    assert latest("2019-03-15T19:29Z") == pd.Timestamp("2018-12-18T00:00Z") and latest("2019-03-15T19:31Z") == pd.Timestamp("2019-03-12T00:00Z")
    assert store.instruments("positioning_weekly") == ["CFTC.ES", "CFTC.ES_CONS", "CFTC.VX"]


@needs_raw
def test_cftc_extract_matches_yearly_original() -> None:
    """The judge-side extract row for every 2024 ES/VIX report equals the CFTC yearly text file."""
    orig = RAW / "cftc" / "extracted" / "fut_fin_txt_2024" / "FinFutYY.txt"
    with orig.open(newline="", encoding="latin-1") as fh:
        rows = list(csv.reader(fh))
    header = [h.strip() for h in rows[0]]
    assert len(header) == 87 and header[2] == "Report_Date_as_YYYY-MM-DD"
    keep = [[v.strip() for v in r] for r in rows[1:] if r[3].strip() in ing.TFF_INSTRUMENTS]
    assert len(keep) == 159
    ext = pd.read_csv(RAW / "cftc" / "tff_futures_only_ES_VIX.csv", dtype=str, keep_default_na=False)
    ext = ext[ext["source_file"] == "fut_fin_txt_2024/FinFutYY.txt"]
    assert len(ext) == 159
    by_key = {(r[3], r[2]): r for r in keep}
    for _, e in ext.iterrows():
        o = by_key[(e["CFTC_Contract_Market_Code"], e["Report_Date_as_YYYY-MM-DD"])]
        assert list(e.iloc[:87]) == o


def test_cftc_reader_rejects_bad_input(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    (raw / "cftc").mkdir(parents=True)
    from src.data.schema import TFF_COLUMNS
    cols = [c for c, _ in TFF_COLUMNS]
    hdr = ",".join(["Market_and_Exchange_Names", "As_of_Date_In_Form_YYMMDD", "Report_Date_as_YYYY-MM-DD"] + cols[3:] + ["source_file"])
    row = {c: "1" for c in cols}
    row.update({"market_and_exchange_names": "X", "as_of_date_in_form_yymmdd": "250701", "report_date": "2025-07-01",
                "cftc_contract_market_code": "13874A", "cftc_market_code": "CME", "cftc_region_code": "00",
                "cftc_commodity_code": "138", "contract_units": "u", "cftc_contract_market_code_quotes": "13874A",
                "cftc_market_code_quotes": "CME", "cftc_commodity_code_quotes": "138", "cftc_subgroup_code": "F20",
                "futonly_or_combined": "FutOnly", "source_file": "f.txt"})
    p = raw / "cftc" / "tff_futures_only_ES_VIX.csv"

    def write(*rows: dict[str, str]) -> None:
        p.write_text(hdr + "\n" + "".join(",".join(r[c] for c in [*cols, "source_file"]) + "\n" for r in rows))

    write(row)
    with pytest.raises(ValueError, match="cutoff"):
        ing.read_cftc_tff(raw)
    row.update({"as_of_date_in_form_yymmdd": "200623", "report_date": "2020-06-23", "cftc_contract_market_code": "13874U"})
    write(row)
    with pytest.raises(ValueError, match="unexpected CFTC contract codes"):
        ing.read_cftc_tff(raw)
    row.update({"cftc_contract_market_code": "13874A", "open_interest_all": "1.5"})
    write(row)
    with pytest.raises(ValueError, match="non-integer"):
        ing.read_cftc_tff(raw)
    row["open_interest_all"] = "1"
    write(row, row)
    with pytest.raises(ValueError, match="duplicate"):
        ing.read_cftc_tff(raw)
    row["as_of_date_in_form_yymmdd"] = "200624"
    write(row)
    with pytest.raises(ValueError, match="disagree"):
        ing.read_cftc_tff(raw)
    row["as_of_date_in_form_yymmdd"] = "200623"
    write(row)
    ok = ing.read_cftc_tff(raw)
    assert len(ok) == 1 and ok["available_ts"].iloc[0] == pd.Timestamp("2020-06-26T19:30Z")
    p.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError, match="unexpected columns"):
        ing.read_cftc_tff(raw)


# ----------------------------------------------------------------------------- append-only on the new tables


@needs_raw
@pytest.mark.parametrize("table,inst", [("macro_surprises", "MPS.FOMC"), ("positioning_weekly", "CFTC.VX"), ("index_daily", "VIX9D")])
def test_new_tables_append_only(new_store: Store, table: str, inst: str) -> None:
    s = new_store
    f = next(p for p in s.root.rglob("*.parquet") if f"instrument={inst}" in p.as_posix())
    assert (f.stat().st_mode & 0o222) == 0
    T0 = pd.Timestamp("2021-01-01T00:00Z")
    rows = s.as_of(T0, inst, table=table).tail(2)
    before = _hashes(s.root)
    with pytest.raises(DuplicateKeyError):
        s.append(rows)
    assert _hashes(s.root) == before
    for verb in ("update", "delete", "overwrite"):
        with pytest.raises(AttributeError):
            getattr(s, verb)
    # a correction is a new version in a new file; the old version stays visible at earlier T
    old = rows.iloc[[-1]].copy()
    k = pd.Timestamp("2021-01-15T00:00Z")
    corr = old.assign(source_seq=10_000_000, supersedes_seq=old["source_seq"].astype("Int64"), knowledge_from=k, available_ts=k)
    assert s.append(corr) == 1
    after = _hashes(s.root)
    assert all(after[x] == v for x, v in before.items()) and len(after) == len(before) + 1
    v0 = s.as_of(T0, inst, table=table)
    assert v0.iloc[-1]["source_seq"] == old["source_seq"].iloc[0]
    v1 = s.as_of("2021-02-01T00:00Z", inst, table=table)
    hit = v1[v1["event_time"] == old["event_time"].iloc[0]]
    assert len(hit) == 1 and hit["source_seq"].iloc[0] == 10_000_000
    # future rows do not change the past
    T = pd.Timestamp("2022-03-01T00:00Z")
    base = s.as_of(T, inst, table=table)
    extra = base.tail(3).copy()
    for c in ("event_time", "available_ts", "valid_from", "knowledge_from"):
        extra[c] = extra[c] + pd.DateOffset(years=100)
    extra["source_seq"] = extra["source_seq"] + 20_000_000
    assert s.append(extra) == 3
    pd.testing.assert_frame_equal(s.as_of(T, inst, table=table), base)


# ----------------------------------------------------------------------------- features (A12)


@pytest.fixture()
def feature_store(store: Store):
    fr.configure(store)
    yield store
    fr.configure(None)


@needs_raw
def test_vix_term_state_hand_computed(feature_store: Store) -> None:
    st = feature_store
    T = pd.Timestamp("2024-03-04T12:00Z")   # Monday noon: the latest visible rows are Friday 2024-03-01
    df = st.as_of(T, ["VIX9D", "VIX3M"], ["close"], table="index_daily")
    d = df[df["event_time"] == pd.Timestamp("2024-03-01T00:00Z")].set_index("instrument_id")["close"]
    exp = d["VIX9D"] / d["VIX3M"]
    assert fr.offline("vix_term_state", T, "VIX9D") == exp == fr.online("vix_term_state", T, "VIX9D")
    # before the close of 2024-03-01 the value is Thursday's
    T2 = pd.Timestamp("2024-03-01T21:00Z")
    d2 = st.as_of(T2, ["VIX9D", "VIX3M"], ["close"], table="index_daily")
    d2 = d2[d2["event_time"] == pd.Timestamp("2024-02-29T00:00Z")].set_index("instrument_id")["close"]
    assert fr.offline("vix_term_state", T2, "VIX9D") == d2["VIX9D"] / d2["VIX3M"]
    assert math.isnan(fr.offline("vix_term_state", "2010-06-01T00:00Z", "VIX9D"))   # VIX9D starts 2011


@needs_raw
def test_cftc_dealer_net_es_hand_computed(feature_store: Store) -> None:
    T = pd.Timestamp("2025-06-30T00:00Z")   # last report 2025-06-24, released Fri 06-27
    assert fr.offline("cftc_dealer_net_es", T, "CFTC.ES") == 137756 - 746446 == fr.online("cftc_dealer_net_es", T, "CFTC.ES")
    # Wednesday after the as-of Tuesday: still the previous report
    st = feature_store
    prev = st.as_of("2025-06-25T12:00Z", "CFTC.ES", ["dealer_positions_long_all", "dealer_positions_short_all"], table="positioning_weekly").iloc[-1]
    assert prev["event_time"] == pd.Timestamp("2025-06-17T00:00Z")
    assert fr.offline("cftc_dealer_net_es", "2025-06-25T12:00Z", "CFTC.ES") == float(prev["dealer_positions_long_all"] - prev["dealer_positions_short_all"])
    assert math.isnan(fr.offline("cftc_dealer_net_es", "2006-06-16T00:00Z", "CFTC.ES"))   # first release 2006-06-16 15:30 ET


@needs_raw
@pytest.mark.parametrize("name,inst,lo,hi", [("vix_term_state", "VIX9D", "2010-06-01", "2025-07-01"),
                                              ("cftc_dealer_net_es", "CFTC.ES", "2006-06-01", "2025-07-01")])
def test_new_features_offline_online_parity(feature_store: Store, name: str, inst: str, lo: str, hi: str) -> None:
    rng = np.random.default_rng(7)
    a, b = pd.Timestamp(lo, tz="UTC"), pd.Timestamp(hi, tz="UTC")
    defined = 0
    for q in rng.uniform(0, 1, 300):
        T = a + (b - a) * float(q)
        x, y = fr.offline(name, T, inst), fr.online(name, T, inst)
        assert (math.isnan(x) and math.isnan(y)) or x == y, (name, T, x, y)
        defined += not math.isnan(x)
    assert defined > 200


@needs_raw
def test_new_features_unchanged_by_future_rows(new_store: Store) -> None:
    fr.configure(new_store)
    try:
        samples = [("vix_term_state", pd.Timestamp("2023-05-10T15:00Z"), "VIX9D"),
                   ("cftc_dealer_net_es", pd.Timestamp("2023-05-10T15:00Z"), "CFTC.ES")]
        before = [fr.offline(n, T, i) for n, T, i in samples]
        for table in ("index_daily", "positioning_weekly"):
            full = new_store.as_of("2100-01-01T00:00Z", None, None, table=table)
            pert = full.tail(50).copy()
            for c in ("event_time", "available_ts", "valid_from", "knowledge_from"):
                pert[c] = pert[c] + pd.Timedelta(days=36500)
            pert["source_seq"] = pert["source_seq"] + 10**9
            new_store.append(pert)
        after = [fr.offline(n, T, i) for n, T, i in samples]
        assert before == after and not any(math.isnan(x) for x in before)
    finally:
        fr.configure(None)


# ----------------------------------------------------------------------------- manifest


@needs_raw
def test_manifest_records_new_sources_and_keeps_old_files(canonical_root: Path) -> None:
    snaps = canonical_root.parent / "snapshots"
    ms = sorted((json.loads(p.read_text()) for p in snaps.glob("*.json") if not p.name.endswith(".recon.json")),
                key=lambda m: m["created_at"])
    new = ms[-1]
    for s in ("cboe.index_history", "frbsf.mps_fomc_update_2023", "frbsf.mps_fomc_original", "cftc.tff_futures_only"):
        e = new["sources"][s]
        assert e["kind"] == "ASSUMED" and "assumed_delay_seconds" in e and e["note"] and e["delay_seconds"]["min"] >= 0
    assert new["sources"]["cftc.tff_futures_only"]["delay_seconds"]["min"] >= 2.85 * 86400
    assert new["sources"]["frbsf.mps_fomc_update_2023"]["delay_seconds"]["min"] >= 1800
    assert set(new["tables"]) >= {"macro_surprises", "positioning_weekly"}
    assert new["tables"]["positioning_weekly"]["rows_by_instrument"] == {"CFTC.ES": 994, "CFTC.ES_CONS": 785, "CFTC.VX": 953}
    assert new["tables"]["macro_surprises"]["rows_by_instrument"] == {"MPS.FOMC": 361, "MPS.FOMC@original": 323}
    assert new["tables"]["index_daily"]["rows_by_instrument"]["VIX6M"] == 4400 and new["tables"]["index_daily"]["rows_by_instrument"]["VIX"] == 8913
    rf = set(new["raw_files"])
    assert {"cboe_indices/VVIX_History.csv", "frbsf/monetary-policy-surprises-data.xlsx", "frbsf/mps_fomc_original.csv",
            "cftc/tff_futures_only_ES_VIX.csv", "cftc/extracted/fut_fin_txt_2024/FinFutYY.txt", "cftc/PROVENANCE.md"} <= rf
    # the previous manifest's files are all unchanged (append-only at the file level)
    prev = next((m for m in reversed(ms[:-1]) if m["snapshot_id"] != new["snapshot_id"]), None)
    if prev is not None and "positioning_weekly" not in prev["tables"]:
        assert all(new["files"].get(f) == h for f, h in prev["files"].items())
