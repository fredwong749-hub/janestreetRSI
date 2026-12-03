"""INFRA-A-000005: the macro release calendar as canonical table ``macro_events``.

Reader (row counts, instrument ids, event_ts / time_known, 60-day ASSUMED lead), Store.as_of
visibility, and append-only behaviour on the new table.
"""
from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

import pandas as pd
import pytest

from src.data.store import DuplicateKeyError, Store
from src.etl import ingest as ing

RAW = ing.DEFAULT_RAW
needs_raw = pytest.mark.skipif(not (RAW / "macro" / "SHA256SUMS").exists(), reason="raw macro store not present")
MACRO_PARTS = ["macro_events/instrument=MACRO.FOMC", "macro_events/instrument=MACRO.CPI", "macro_events/instrument=MACRO.NFP"]


@pytest.fixture(scope="module")
def macro() -> pd.DataFrame:
    if not (RAW / "macro" / "SHA256SUMS").exists():
        pytest.skip("raw macro store not present")
    return ing.read_macro_calendar(RAW)


@pytest.fixture()
def macro_store(canonical_root: Path, tmp_path: Path) -> Store:
    """Writable copy of only the macro_events partitions."""
    dst = tmp_path / "canonical"
    for rel in MACRO_PARTS:
        shutil.copytree(canonical_root / rel, dst / rel)
    for p in dst.rglob("*"):
        if p.is_dir():
            p.chmod(0o755)
    return Store(dst)


def _hashes(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*.parquet")}


# ----------------------------------------------------------------------------- reader


@needs_raw
def test_row_counts_and_instruments(macro: pd.DataFrame) -> None:
    assert len(macro) == 566
    assert macro["instrument_id"].value_counts().to_dict() == {"MACRO.NFP": 210, "MACRO.CPI": 210, "MACRO.FOMC": 146}
    assert (macro["source"] == "macro.release_calendar").all()
    assert macro["source_seq"].tolist() == list(range(566))


@needs_raw
def test_scheduled_counts_per_year(macro: pd.DataFrame) -> None:
    year = macro["event_ts"].dt.tz_convert("America/New_York").dt.year
    sched = macro[macro["scheduled"]]
    counts = sched.groupby([year[sched.index], sched["event"]]).size().unstack()
    for y in range(2008, 2025):
        assert counts.loc[y, "FOMC_DECISION"] == (7 if y == 2020 else 8), y
        assert counts.loc[y, "CPI"] == 12 and counts.loc[y, "NFP"] == 12, y
    unsched = macro[~macro["scheduled"]]
    assert (unsched["event"] == "FOMC_DECISION").all()
    assert sorted(unsched["event_ts"].dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")) == [
        "2008-01-22", "2008-03-11", "2008-10-08", "2010-05-09", "2019-10-11", "2020-03-03", "2020-03-15"]


@needs_raw
def test_event_ts_and_time_known(macro: pd.DataFrame) -> None:
    ny = macro["event_ts"].dt.tz_convert("America/New_York")
    known = macro["time_known"]
    assert known.sum() == 562 and (~known).sum() == 4
    assert macro.loc[~known, "time_et"].isna().all() and (ny[~known].dt.strftime("%H:%M") == "00:00").all()
    assert (ny[known].dt.strftime("%H:%M") == macro.loc[known, "time_et"]).all()
    nfp = macro[macro["event"] == "NFP"]
    assert (nfp["event_ts"].dt.tz_convert("America/New_York").dt.strftime("%H:%M") == "08:30").all()
    # DST: 08:30 ET is 13:30Z in winter and 12:30Z in summer
    jan = nfp[nfp["event_ts"].dt.strftime("%Y-%m-%d") == "2008-01-04"]
    jun = nfp[nfp["event_ts"].dt.strftime("%Y-%m-%d") == "2025-06-06"]
    assert jan["event_ts"].iloc[0] == pd.Timestamp("2008-01-04T13:30Z")
    assert jun["event_ts"].iloc[0] == pd.Timestamp("2025-06-06T12:30Z")
    assert macro.loc[macro["event"] == "FOMC_DECISION", "reference_period"].isna().all()
    assert (macro.loc[macro["event"] != "FOMC_DECISION", "reference_period"].str.fullmatch(r"\d{4}-\d{2}")).all()
    assert macro["event_ts"].max() <= ing.CUTOFF


@needs_raw
def test_assumed_60_day_lead(macro: pd.DataFrame) -> None:
    release_date = macro["event_ts"].dt.tz_convert("America/New_York").dt.normalize().dt.tz_localize(None).dt.tz_localize("UTC")
    sched = macro["scheduled"]
    assert (macro.loc[sched, "event_time"] == (release_date - pd.Timedelta(days=60))[sched]).all()
    assert (macro.loc[sched, "available_ts"] == macro.loc[sched, "event_time"]).all()
    assert (macro["knowledge_from"] == macro["available_ts"]).all() and (macro["valid_from"] == macro["event_time"]).all()
    # unscheduled statements: no lead; unknown time -> available at the next NY midnight
    un = macro[~sched]
    assert (un["event_time"] == un["event_ts"]).all()
    assert (un.loc[un["time_known"], "available_ts"] == un.loc[un["time_known"], "event_ts"]).all()
    assert (un.loc[~un["time_known"], "available_ts"] - un.loc[~un["time_known"], "event_ts"] == pd.Timedelta(days=1)).all()
    assert (un["available_ts"] >= un["event_time"]).all()
    assert ing.MACRO_SCHEDULE_LEAD == pd.Timedelta(days=60)
    assert ing.SOURCES["macro.release_calendar"].kind == "ASSUMED"


def _write_macro(tmp: Path, body: str) -> Path:
    raw = tmp / "raw"
    (raw / "macro").mkdir(parents=True)
    (raw / "macro" / "macro_calendar_2026-11-12.csv").write_text("date,time_et,event,reference_period,scheduled,source_url\n" + body)
    return raw


@pytest.mark.parametrize("body", [
    "2020-11-05,14:00,PMI,,true,u\n",            # unknown event type
    "2020-11-05,2pm,FOMC_DECISION,,true,u\n",    # bad time
    "2020-11-05,14:00,FOMC_DECISION,,yes,u\n",   # bad boolean
    "2025-07-01,14:00,FOMC_DECISION,,true,u\n",  # after the public cutoff
])
def test_reader_rejects_bad_rows(tmp_path: Path, body: str) -> None:
    with pytest.raises(ValueError):
        ing.read_macro_calendar(_write_macro(tmp_path, body))


def test_reader_rejects_wrong_columns(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    (raw / "macro").mkdir(parents=True)
    (raw / "macro" / "macro_calendar_2026-11-12.csv").write_text("date,event\n2020-11-05,CPI\n")
    with pytest.raises(ValueError):
        ing.read_macro_calendar(raw)


# ----------------------------------------------------------------------------- Store.as_of visibility


@needs_raw
def test_store_lists_macro_instruments(store: Store) -> None:
    assert "macro_events" in store.tables()
    ids = store.instruments("macro_events")
    assert {"MACRO.CPI", "MACRO.FOMC", "MACRO.NFP"} <= set(ids)
    # INFRA-A-000016: the only other ids are the ALFRED release calendars (tests/test_macro_alfred.py)
    assert set(ids) - {"MACRO.CPI", "MACRO.FOMC", "MACRO.NFP"} <= {v[1] for v in ing.ALFRED_RELEASES.values()}


@needs_raw
def test_event_visible_60_days_ahead_not_before(store: Store) -> None:
    d = pd.Timestamp("2024-03-20T18:00Z")  # FOMC decision 2024-03-20 14:00 EDT
    def rows(T: str) -> pd.DataFrame:
        df = store.as_of(T, "MACRO.FOMC", ["event_ts", "scheduled"], table="macro_events")
        return df[df["event_ts"] == d]
    assert len(rows("2024-02-01T00:00Z")) == 1 and bool(rows("2024-02-01T00:00Z")["scheduled"].iloc[0])
    assert rows("2023-12-01T00:00Z").empty
    assert rows("2024-01-19T23:59:59Z").empty          # one second before the assumed publication
    assert len(rows("2024-01-20T00:00Z")) == 1         # D - 60 days 00:00 UTC (2024 is a leap year)
    # the schedule view at T carries nothing beyond T + 60 days
    at = store.as_of("2024-02-01T00:00Z", None, ["event_ts"], table="macro_events")
    assert at["event_ts"].max() <= pd.Timestamp("2024-04-01T00:00Z") + pd.Timedelta(days=1)
    assert at["event_ts"].max() > pd.Timestamp("2024-02-01T00:00Z")


@needs_raw
def test_unscheduled_statement_not_visible_before_it_happens(store: Store) -> None:
    """2020-03-15 17:00 ET emergency cut: invisible that morning, visible after 21:00Z; the blank-time
    2008-10-08 statement becomes visible only at the next NY midnight."""
    def seen(T: str, day: str) -> bool:
        df = store.as_of(T, "MACRO.FOMC", ["event_ts", "scheduled"], table="macro_events")
        return bool((df["event_ts"].dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d") == day).any())
    assert not seen("2020-03-15T12:00Z", "2020-03-15") and seen("2020-03-15T21:00Z", "2020-03-15")
    assert not seen("2020-03-14T00:00Z", "2020-03-15")
    assert not seen("2008-10-08T20:00Z", "2008-10-08") and seen("2008-10-09T04:00Z", "2008-10-08")
    assert seen("2020-03-14T00:00Z", "2020-04-29")  # the scheduled April meeting is already on the calendar


@needs_raw
def test_macro_rows_only_through_their_table(store: Store) -> None:
    df = store.as_of("2020-06-01T00:00Z", ["MACRO.CPI", "VIX"], ["event", "close"])
    assert set(df["instrument_id"]) == {"MACRO.CPI", "VIX"}
    assert df.loc[df["instrument_id"] == "MACRO.CPI", "event"].eq("CPI").all()
    assert df.loc[df["instrument_id"] == "MACRO.CPI", "close"].isna().all()
    assert df.loc[df["instrument_id"] == "VIX", "event"].isna().all()


# ----------------------------------------------------------------------------- append-only


@needs_raw
def test_macro_files_read_only_and_duplicate_rejected(macro_store: Store) -> None:
    f = next(macro_store.root.rglob("*.parquet"))
    assert (f.stat().st_mode & 0o222) == 0
    rows = macro_store.as_of("2021-01-01T00:00Z", "MACRO.NFP", table="macro_events").tail(2)
    before = _hashes(macro_store.root)
    with pytest.raises(DuplicateKeyError):
        macro_store.append(rows)
    assert _hashes(macro_store.root) == before
    for verb in ("update", "delete", "overwrite"):
        with pytest.raises(AttributeError):
            getattr(macro_store, verb)


@needs_raw
def test_macro_correction_is_new_version_old_files_untouched(macro_store: Store) -> None:
    """A rescheduled release is a correction: a new row with supersedes_seq and a later knowledge_from."""
    s = macro_store
    T0 = pd.Timestamp("2021-01-01T00:00Z")
    old = s.as_of(T0, "MACRO.CPI", table="macro_events").iloc[[-1]].copy()
    before = _hashes(s.root)
    k = pd.Timestamp("2021-01-15T00:00Z")
    new_ts = old["event_ts"] + pd.Timedelta(days=1)
    corr = old.assign(event_ts=new_ts, source_seq=10_000_000, supersedes_seq=old["source_seq"].astype("Int64"),
                      knowledge_from=k, available_ts=k)
    assert s.append(corr) == 1
    after = _hashes(s.root)
    assert all(after[x] == v for x, v in before.items()) and len(after) == len(before) + 1
    assert s.as_of(T0, "MACRO.CPI", table="macro_events").iloc[-1]["event_ts"] == old["event_ts"].iloc[0]
    v1 = s.as_of("2021-02-01T00:00Z", "MACRO.CPI", table="macro_events")
    hit = v1[v1["event_time"] == old["event_time"].iloc[0]]
    assert len(hit) == 1 and hit["event_ts"].iloc[0] == new_ts.iloc[0] and hit["source_seq"].iloc[0] == 10_000_000
    # appended file is read-only too
    newest = max(s.root.rglob("*.parquet"), key=lambda p: p.stat().st_mtime)
    assert (newest.stat().st_mode & 0o222) == 0 and os.access(newest, os.R_OK)


@needs_raw
def test_future_macro_rows_do_not_change_as_of(macro_store: Store) -> None:
    T = pd.Timestamp("2022-03-01T00:00Z")
    before = macro_store.as_of(T, None, None, table="macro_events")
    extra = before.tail(5).copy()
    extra["event_time"] = extra["event_time"] + pd.DateOffset(years=100)
    for c in ("available_ts", "valid_from", "knowledge_from"):
        extra[c] = extra["event_time"]
    extra["event_ts"] = extra["event_ts"] + pd.DateOffset(years=100)
    extra["source_seq"] = extra["source_seq"] + 10_000_000
    assert macro_store.append(extra) == 5
    pd.testing.assert_frame_equal(macro_store.as_of(T, None, None, table="macro_events"), before)
