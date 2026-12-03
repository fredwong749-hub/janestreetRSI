"""INFRA-A-000016 (b): ALFRED release calendars -> ``macro_events`` (source ``alfred.release_dates``).

Unit level (tiny synthetic CSV): the release-id map against INGEST-PLAN row 5 (no ISM; ids disjoint from the macro
calendar), refusals, scope / duplicate / weekend rules, the standard release times (incl. the M3 advance report) in
EST and EDT, the ASSUMED 60-day schedule lead, ``Store.as_of`` visibility, the public cutoff, the A10 reference lists
and the recon helper, and that ``days_to_next_fomc`` still sees only MACRO.FOMC. Workspace layer (skipped when the
newest manifest predates the source): rows per instrument, quarantine and the informational recon block.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from src.data.store import Store
from src.etl import ingest as ing
from src.features.macro import days_to_next_fomc
from src.validate import recon

SRC = ing.ALFRED_SOURCE
TABLE = "macro_events"
NAMES = {**{k: v[3] for k, v in ing.ALFRED_RELEASES.items()}, **{k: v[1] for k, v in ing.ALFRED_RECON_RELEASES.items()},
         **ing.ALFRED_IGNORED_RELEASES}
HEADER = "release_id,release_name,release_date\n"


def line(rid: int, date: str) -> str:
    name = NAMES[rid]
    return f'{rid},"{name}",{date}\n' if "," in name else f"{rid},{name},{date}\n"


ROWS = [
    (53, "2007-12-20"),   # before scope
    (53, "2021-01-28"),   # GDP, EST
    (53, "2021-07-29"),   # GDP, EDT
    (53, "2021-07-29"),   # duplicate -> dropped
    (53, "2021-08-29"),   # Sunday -> quarantine
    (95, "2021-02-04"),   # M3 full report 10:00
    (95, "2021-02-25"),   # M3 advance durable goods 08:30
    (13, "2021-02-17"),   # INDPRO 09:15
    (10, "2021-01-13"), (10, "2021-02-10"),      # CPI reference
    (50, "2021-01-08"),                          # NFP reference
    (101, "2021-01-27"), (101, "2021-01-28"),    # FOMC press release reference
    (18, "2021-01-04"),                          # H.15: ignored
]


def make_raw(root: Path, rows: list[tuple[int, str]] = ROWS, text: str | None = None) -> Path:
    raw = root / "raw"
    (raw / "alfred").mkdir(parents=True)
    body = text if text is not None else HEADER + "".join(line(r, d) for r, d in rows)
    (raw / "alfred" / "alfred_release_dates_public.csv").write_text(body)
    return raw


@pytest.fixture()
def built(tmp_path: Path) -> tuple[Path, list[pd.DataFrame], Store, int]:
    raw = make_raw(tmp_path)
    canon = tmp_path / "canonical"
    canon.mkdir()
    q: list[pd.DataFrame] = []
    n = ing.build_alfred_macro(raw, canon, q)
    return canon, q, Store(canon), n


# ---------------------------------------------------------------- release map
def test_release_map_matches_the_plan() -> None:
    ids = {v[1] for v in ing.ALFRED_RELEASES.values()}
    assert ids == {"MACRO.GDP", "MACRO.PCE", "MACRO.PPI", "MACRO.RETAIL", "MACRO.INDPRO", "MACRO.JOLTS",
                   "MACRO.CLAIMS", "MACRO.UMICH", "MACRO.HOUSING", "MACRO.M3"}
    assert not any("ISM" in i for i in ids)
    assert not ids & set(ing.MACRO_INSTRUMENTS.values())
    assert {v[0] for v in ing.ALFRED_RECON_RELEASES.values()} == set(ing.MACRO_INSTRUMENTS.values())
    assert {k: v[2] for k, v in ing.ALFRED_RELEASES.items()} == {
        53: "08:30", 54: "08:30", 46: "08:30", 9: "08:30", 13: "09:15", 192: "10:00", 180: "08:30", 91: "10:00",
        27: "08:30", 95: "10:00"}
    spec = ing.SOURCES[SRC]
    assert (spec.table, spec.kind) == (TABLE, "ASSUMED") and "alfred/PROVENANCE.md" in spec.extra_files


def test_reader_refusals(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="columns"):
        ing.read_alfred_dates(make_raw(tmp_path / "a", text="rid,name,date\n53,x,2021-01-28\n"))
    with pytest.raises(ValueError, match="unknown release ids"):
        ing.read_alfred_dates(make_raw(tmp_path / "b", text=HEADER + "999,ISM Manufacturing,2021-01-04\n"))
    with pytest.raises(ValueError, match="unexpected release names"):
        ing.read_alfred_dates(make_raw(tmp_path / "c", text=HEADER + "53,Something Else,2021-01-28\n"))
    with pytest.raises(ValueError):
        ing.read_alfred_dates(make_raw(tmp_path / "d", text=HEADER + "53,Gross Domestic Product,01/28/2021\n"))


def test_absent_source(tmp_path: Path) -> None:
    (tmp_path / "raw").mkdir()
    assert ing.build_alfred_macro(tmp_path / "raw", tmp_path / "out", []) == 0
    assert ing.READER_NOTES[SRC] == {"present": False}


# ---------------------------------------------------------------- build
def test_rows_times_and_lead(built) -> None:
    _, _, st, n = built
    df = st.as_of("2199-01-01T00:00Z", None, None, table=TABLE).sort_values(["instrument_id", "event_ts"], ignore_index=True)
    assert n == 5 and len(df) == 5
    assert df["instrument_id"].tolist() == ["MACRO.GDP", "MACRO.GDP", "MACRO.INDPRO", "MACRO.M3", "MACRO.M3"]
    assert df["event"].tolist() == ["GDP", "GDP", "INDPRO", "M3", "M3"]
    assert df["event_ts"].tolist() == [pd.Timestamp(x) for x in (
        "2021-01-28T13:30Z",    # 08:30 EST
        "2021-07-29T12:30Z",    # 08:30 EDT
        "2021-02-17T14:15Z",    # 09:15 EST
        "2021-02-04T15:00Z",    # M3 full report 10:00 EST
        "2021-02-25T13:30Z",    # M3 advance (day >= 15) 08:30 EST
    )]
    assert df["time_et"].tolist() == ["08:30", "08:30", "09:15", "10:00", "08:30"]
    assert not df["time_known"].any() and df["scheduled"].all() and df["reference_period"].isna().all()
    assert df["source_url"].iloc[0] == "https://alfred.stlouisfed.org/release/downloaddates?rid=53&ff=txt"
    assert (df["source"] == SRC).all()
    day = df["event_ts"].dt.tz_convert("America/New_York").dt.normalize().dt.tz_localize(None)
    assert (df["event_time"] == (day - pd.Timedelta(days=60)).dt.tz_localize("UTC")).all()
    assert (df["available_ts"] == df["event_time"]).all()
    assert df["source_seq"].iloc[0] == 53 * 100_000 + 1


def test_scope_duplicates_quarantine_and_note(built) -> None:
    _, q, _, _ = built
    (qq,) = q
    assert qq["reason"].tolist() == ["weekend_release_date"] and qq["instrument_id"].tolist() == ["MACRO.GDP"]
    assert qq["raw_row_ref"].tolist() == ["alfred/alfred_release_dates_public.csv#row=4"]
    assert qq["table"].tolist() == [TABLE]
    note = ing.READER_NOTES[SRC]
    assert (note["rows_raw"], note["rows_before_scope"], note["duplicates_dropped"], note["rows_kept"],
            note["rows_quarantined"]) == (len(ROWS), 1, 1, 5, 1)
    g = note["instruments"]["MACRO.GDP"]
    assert (g["rows"], g["duplicates_dropped"], g["quarantined"]) == (2, 1, 1)
    assert note["instruments"]["MACRO.M3"]["time_et_counts"] == {"08:30": 1, "10:00": 1}
    assert note["instruments"]["MACRO.CLAIMS"]["rows"] == 0
    assert note["a10_reference_dates"] == {"MACRO.CPI": ["2021-01-13", "2021-02-10"], "MACRO.FOMC": ["2021-01-27", "2021-01-28"],
                                           "MACRO.NFP": ["2021-01-08"]}


def test_store_point_in_time(built) -> None:
    _, _, st, _ = built
    lead = pd.Timestamp("2021-01-28") - pd.Timedelta(days=60)
    at = lead.tz_localize("UTC")
    assert st.as_of(at - pd.Timedelta(microseconds=1), "MACRO.GDP", ["event_ts"], table=TABLE).empty
    now = st.as_of(at, "MACRO.GDP", ["event_ts"], table=TABLE)
    assert now["event_ts"].tolist() == [pd.Timestamp("2021-01-28T13:30Z")]


def test_public_cutoff_refuses_later_rows(tmp_path: Path) -> None:
    raw = make_raw(tmp_path, rows=[(53, "2025-06-26"), (53, "2025-07-30")])
    with pytest.raises(ValueError, match="public cutoff"):
        ing.build_alfred_macro(raw, tmp_path / "out", [])
    raw = make_raw(tmp_path / "ref", rows=[(10, "2025-07-15")])
    with pytest.raises(ValueError, match="public cutoff"):
        ing.build_alfred_macro(raw, tmp_path / "out2", [])


def test_alfred_release_time_m3_rule() -> None:
    d = pd.Series(pd.to_datetime(["2021-03-04", "2021-03-14", "2021-03-15", "2021-03-26"]))
    assert ing.alfred_release_time(95, d).tolist() == ["10:00", "10:00", "08:30", "08:30"]
    assert ing.alfred_release_time(192, d).tolist() == ["10:00"] * 4


# ---------------------------------------------------------------- calendar + feature + A10
CAL = ("date,time_et,event,reference_period,scheduled,source_url\n"
       "2021-01-08,08:30,NFP,2020-12,true,u\n2021-01-13,08:30,CPI,2020-12,true,u\n"
       "2021-01-27,14:00,FOMC_DECISION,,true,u\n2021-03-17,14:00,FOMC_DECISION,,true,u\n")


@pytest.fixture()
def with_calendar(tmp_path: Path, built) -> tuple[Store, dict]:
    canon, _, _, _ = built
    raw = tmp_path / "rawcal"
    (raw / "macro").mkdir(parents=True)
    (raw / "macro" / "macro_calendar_2026-11-12.csv").write_text(CAL)
    cal = ing.read_macro_calendar(raw)
    ing.write_partitions(cal, TABLE, canon)
    manifest = {"sources": {SRC: {"reader": ing.READER_NOTES[SRC]}}}
    return Store(canon), manifest


def test_days_to_next_fomc_ignores_new_types(with_calendar) -> None:
    st, _ = with_calendar
    T = pd.Timestamp("2021-01-20T00:00Z")
    ev = st.as_of(T, "MACRO.FOMC", ["event_ts", "scheduled"], table=TABLE)
    assert set(ev["instrument_id"]) == {"MACRO.FOMC"}
    assert days_to_next_fomc(ev, T) == pytest.approx(7 + 19 / 24)


def test_compare_release_dates() -> None:
    r = recon.compare_release_dates(["2021-01-13", "2021-02-10", "2021-03-10"], ["2021-01-13", "2021-02-10", "2021-02-12"])
    assert r["window"] == ["2021-01-13", "2021-02-12"]
    assert (r["calendar_dates"], r["alfred_dates"], r["common"], r["only_calendar"], r["only_alfred"]) == (2, 3, 2, 0, 1)
    assert r["equality_rate"] == 1.0 and r["only_alfred_dates"] == ["2021-02-12"]
    s = recon.compare_release_dates(["2013-01-30", "2014-04-30"], ["2008-12-16", "2014-04-29", "2014-04-30"], "2014-04-03")
    assert s["window"] == ["2014-04-03", "2014-04-30"] and s["equality_rate"] == 1.0
    assert recon.compare_release_dates([], ["2021-01-01"])["equality_rate"] is None


def test_reconcile_alfred_synthetic(with_calendar, tmp_path: Path) -> None:
    st, manifest = with_calendar
    r = recon.reconcile_alfred(st, manifest)
    assert r is not None and r["gate"] is False
    p = r["pairs"]
    assert p["MACRO.CPI"]["equality_rate"] == 1.0 and p["MACRO.NFP"]["equality_rate"] == 1.0
    # window ends at ALFRED's last FOMC date (01-28): the 03-17 decision is outside it
    assert p["MACRO.FOMC"]["common"] == 1 and p["MACRO.FOMC"]["only_alfred"] == 1
    assert f"MACRO.FOMC from {recon.ALFRED_FOMC_DENSE_FROM}" in p
    assert recon.reconcile_alfred(st, None) is None
    (tmp_path / "empty").mkdir()
    assert recon.reconcile_alfred(Store(tmp_path / "empty"), manifest) is None


# ---------------------------------------------------------------- the workspace layer
@pytest.fixture(scope="module")
def manifest(canonical_root: Path) -> dict:
    snaps = canonical_root.parent / "snapshots"
    ms = [json.loads(p.read_text()) for p in snaps.glob("*.json") if not p.name.endswith(".recon.json")]
    if not ms:
        pytest.skip("no manifest")
    m = max(ms, key=lambda x: x["created_at"])
    if SRC not in m["sources"]:
        pytest.skip("newest manifest predates the ALFRED source")
    return m


#: rows per instrument from 2008-01-01 (2 duplicates dropped: RETAIL, JOLTS; 1 Sunday PPI date quarantined)
WS_ROWS = {"MACRO.GDP": 241, "MACRO.PCE": 214, "MACRO.PPI": 224, "MACRO.RETAIL": 222, "MACRO.INDPRO": 225,
           "MACRO.JOLTS": 179, "MACRO.CLAIMS": 846, "MACRO.UMICH": 210, "MACRO.HOUSING": 416, "MACRO.M3": 434}


def test_workspace_counts(manifest: dict) -> None:
    rows = manifest["tables"][TABLE]["rows_by_instrument"]
    assert {k: rows[k] for k in WS_ROWS} == WS_ROWS
    src = manifest["sources"][SRC]
    assert src["rows"] == sum(WS_ROWS.values()) == 3211 and src["kind"] == "ASSUMED"
    assert src["delay_seconds"]["min"] == 0 and src["delay_seconds"]["max"] == 0
    assert manifest["quarantine"]["by_source"][SRC] == {"weekend_release_date": 1}
    assert {"MACRO.CPI", "MACRO.NFP", "MACRO.FOMC"} <= set(rows)          # the calendar rows are untouched
    assert "alfred/alfred_release_dates_public.csv" in manifest["raw_files"]


def test_workspace_recon(canonical_root: Path, manifest: dict) -> None:
    rep = json.loads((canonical_root.parent / "snapshots" / f"{manifest['snapshot_id']}.recon.json").read_text())
    p = rep["informational"]["macro_calendar_vs_alfred"]["pairs"]
    assert p["MACRO.CPI"]["equality_rate"] == 1.0 and p["MACRO.CPI"]["common"] == 210
    assert p["MACRO.NFP"]["equality_rate"] == 1.0 and p["MACRO.NFP"]["common"] == 210
    dense = p[f"MACRO.FOMC from {recon.ALFRED_FOMC_DENSE_FROM}"]
    assert dense["only_calendar_dates"] == ["2020-03-15"]                 # the Sunday emergency cut
    assert not rep["unexplained"]
