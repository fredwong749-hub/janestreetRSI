"""INFRA-A-000016 (a): the 23 Cboe index histories of ``raw/cboe_indices_ext/`` in ``index_daily`` (source
``cboe.index_history``) behind ``Store.as_of``.

Unit level (tiny synthetic CSVs): the instrument list against INGEST-PLAN row 7, OHLC and close-only (flat-row) files
from both directories, the overlap rule (the ``cboe_indices/`` file wins; the ext copy is compared on common dates and
not stored), refusals, the OHLC quarantine, the ASSUMED 16:30 America/New_York availability (EST and EDT) and
``Store.as_of`` visibility. Workspace layer (skipped when the newest manifest predates the ext files): rows per
instrument, the quarantined row, delays and the informational recon block.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.data.store import Store
from src.etl import ingest as ing

SRC = "cboe.index_history"
TABLE = "index_daily"

PRIMARY = {
    "VVIX": "DATE,VVIX\n01/04/2021,120.5\n01/05/2021,118.25\n",
    "SKEW": "DATE,SKEW\n01/04/2021,130.1\n01/05/2021,131.2\n01/06/2021,129.9\n",
}
EXT = {
    # OHLC; the 07/01/2021 row is EDT; the 07/02 row has a zero price (quarantined)
    "VXN": ("DATE,OPEN,HIGH,LOW,CLOSE\n01/04/2021,30.1,31.0,29.5,30.5\n01/05/2021,30.5,30.5,30.5,30.5\n"
            "07/01/2021,20.0,21.0,19.5,20.5\n07/02/2021,0.0,21.0,19.5,20.5\n"),
    # close-only -> flat rows
    "OVX": "DATE,OVX\n01/04/2021,40.25\n01/05/2021,41.0\n",
    "PUT": "DATE,PUT\n01/04/2021,2100.5\n",
    # an overlapping copy of a primary file: one common date differs, one date only here
    "SKEW": "DATE,SKEW\n01/04/2021,130.1\n01/05/2021,131.3\n01/07/2021,128.0\n",
}


def make_raw(root: Path, primary: dict[str, str] | None = None, ext: dict[str, str] | None = None) -> Path:
    raw = root / "raw"
    for d, files in (("cboe_indices", PRIMARY if primary is None else primary), ("cboe_indices_ext", EXT if ext is None else ext)):
        (raw / d).mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            (raw / d / f"{name}_History.csv").write_text(text)
    return raw


@pytest.fixture()
def rows(tmp_path: Path) -> pd.DataFrame:
    return ing.read_cboe_indices(make_raw(tmp_path))


# ---------------------------------------------------------------- instrument list
def test_ext_instruments_match_the_plan() -> None:
    plan = {"VXN", "RVX", "VXD", "VXTLT", "OVX", "GVZ", "VXEEM", "VXEFA", "VXEWZ", "VXFXI", "VXSLV", "VXHYG", "VXAPL",
            "VXAZN", "VXGOG", "VXIBM", "VXGS", "PUT", "BXM", "WPUT", "BXMW", "CNDR", "CLL"}
    assert set(ing.CBOE_INDEX_EXT_INSTRUMENTS) == plan and len(ing.CBOE_INDEX_EXT_INSTRUMENTS) == 23
    assert not plan & set(ing.CBOE_INDEX_INSTRUMENTS)
    spec = ing.SOURCES[SRC]
    assert spec.table == TABLE and spec.kind == "ASSUMED"
    assert "cboe_indices_ext/PROVENANCE.md" in spec.extra_files


# ---------------------------------------------------------------- reader
def test_rows_ohlc_close_only_and_overlap(rows: pd.DataFrame) -> None:
    n = rows.groupby("instrument_id").size().to_dict()
    assert n == {"VVIX": 2, "SKEW": 3, "VXN": 4, "OVX": 2, "PUT": 1}      # the ext SKEW file is not stored
    assert (rows["source"] == SRC).all()
    skew = rows[rows["instrument_id"] == "SKEW"]
    assert skew["_raw_file"].eq("cboe_indices/SKEW_History.csv").all()
    assert skew["close"].tolist() == [130.1, 131.2, 129.9]
    ovx = rows[rows["instrument_id"] == "OVX"]
    assert (ovx["open"] == ovx["close"]).all() and (ovx["high"] == ovx["close"]).all() and (ovx["low"] == ovx["close"]).all()
    vxn = rows[rows["instrument_id"] == "VXN"].reset_index(drop=True)
    assert vxn.loc[0, ["open", "high", "low", "close"]].tolist() == [30.1, 31.0, 29.5, 30.5]
    assert vxn["_raw_file"].eq("cboe_indices_ext/VXN_History.csv").all()
    assert vxn["source_seq"].tolist() == [0, 1, 2, 3]
    note = ing.READER_NOTES[SRC]
    assert note["OVX"]["close_only"] and note["OVX"]["flat_rows"] == 2
    assert not note["VXN"]["close_only"] and note["VXN"]["flat_rows"] == 1 and note["VXN"]["last_flat_date"] == "2021-01-05"
    ov = note["overlap"]
    assert set(ov) == {"SKEW"}
    s = ov["SKEW"]
    assert (s["common_dates"], s["only_primary"], s["only_ext"], s["equal_exact"]) == (2, 1, 1, 1)
    assert s["equality_rate"] == 0.5 and s["max_abs_diff"] == pytest.approx(0.1)
    assert s["ext"] == "cboe_indices_ext/SKEW_History.csv"


def test_no_overlap_gives_empty_block(tmp_path: Path) -> None:
    ing.read_cboe_indices(make_raw(tmp_path, ext={"GVZ": "DATE,GVZ\n01/04/2021,20.0\n"}))
    assert ing.READER_NOTES[SRC]["overlap"] == {}


def test_primary_only_still_works(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    (raw / "cboe_indices").mkdir(parents=True)
    (raw / "cboe_indices" / "VVIX_History.csv").write_text(PRIMARY["VVIX"])
    df = ing.read_cboe_indices(raw)
    assert df["instrument_id"].unique().tolist() == ["VVIX"]


def test_refusals(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unexpected Cboe index 'VXFOO'"):
        ing.read_cboe_indices(make_raw(tmp_path / "a", ext={"VXFOO": "DATE,VXFOO\n01/04/2021,1.0\n"}))
    # an ext-only name is not accepted in the primary directory
    with pytest.raises(ValueError, match="unexpected Cboe index 'VXN'"):
        ing.read_cboe_indices(make_raw(tmp_path / "b", primary={"VXN": EXT["VXN"]}, ext={}))
    with pytest.raises(ValueError, match="unexpected columns"):
        ing.read_cboe_indices(make_raw(tmp_path / "c", ext={"GVZ": "DATE,CLOSE\n01/04/2021,1.0\n"}))
    with pytest.raises(ValueError, match="strictly increasing"):
        ing.read_cboe_indices(make_raw(tmp_path / "d", ext={"GVZ": "DATE,GVZ\n01/05/2021,1.0\n01/04/2021,1.0\n"}))
    raw = tmp_path / "e" / "raw"
    (raw / "cboe_indices_ext").mkdir(parents=True)
    (raw / "cboe_indices_ext" / "GVZ_History.csv").write_text("DATE,GVZ\n01/04/2021,1.0\n")
    with pytest.raises(FileNotFoundError):
        ing.read_cboe_indices(raw)


def test_quarantine_zero_price(rows: pd.DataFrame) -> None:
    clean, q = ing.split_quarantine(rows)
    assert len(q) == 1
    r = q.iloc[0]
    assert (r["instrument_id"], r["reason"], r["raw_row_ref"]) == ("VXN", "nonpositive_price", "cboe_indices_ext/VXN_History.csv#row=3")
    assert len(clean) == len(rows) - 1


def test_available_ts_est_and_edt(rows: pd.DataFrame) -> None:
    vxn = rows[rows["instrument_id"] == "VXN"].reset_index(drop=True)
    assert vxn.loc[0, "event_time"] == pd.Timestamp("2021-01-04T00:00Z")
    assert vxn.loc[0, "available_ts"] == pd.Timestamp("2021-01-04T21:30Z")      # 16:30 EST
    assert vxn.loc[2, "available_ts"] == pd.Timestamp("2021-07-01T20:30Z")      # 16:30 EDT
    delay = (rows["available_ts"] - rows["event_time"]).dt.total_seconds()
    assert set(delay) == {73_800.0, 77_400.0}


def test_store_point_in_time(tmp_path: Path, rows: pd.DataFrame) -> None:
    clean, _ = ing.split_quarantine(rows)
    canon = tmp_path / "canonical"
    ing.write_partitions(clean.drop(columns=["_raw_file"]), TABLE, canon)
    st = Store(canon)
    assert {"VXN", "OVX", "PUT"} <= set(st.instruments(TABLE))
    at = pd.Timestamp("2021-01-04T21:30Z")
    before = st.as_of(at - pd.Timedelta(microseconds=1), "OVX", ["close"], table=TABLE)
    assert before.empty
    now = st.as_of(at, "OVX", ["close"], table=TABLE)
    assert now["close"].tolist() == [40.25]


# ---------------------------------------------------------------- the workspace layer
@pytest.fixture(scope="module")
def manifest(canonical_root: Path) -> dict:
    snaps = canonical_root.parent / "snapshots"
    ms = [json.loads(p.read_text()) for p in snaps.glob("*.json") if not p.name.endswith(".recon.json")]
    if not ms:
        pytest.skip("no manifest")
    m = max(ms, key=lambda x: x["created_at"])
    if "VXN" not in m["tables"].get(TABLE, {}).get("rows_by_instrument", {}):
        pytest.skip("newest manifest predates the cboe_indices_ext files")
    return m


#: rows per ext instrument on the public cut (CUTOFF_ENTRY rows_kept); VXHYG loses its 2017-10-30 zero row
WS_ROWS = {"BXMW": 3265, "BXM": 5853, "CLL": 4196, "CNDR": 9827, "GVZ": 3967, "OVX": 3967, "PUT": 4659, "RVX": 3966,
           "VXAPL": 3636, "VXAZN": 3636, "VXD": 3969, "VXEEM": 3590, "VXEFA": 4397, "VXEWZ": 3590, "VXFXI": 2744,
           "VXGOG": 3636, "VXGS": 3636, "VXHYG": 1611, "VXIBM": 3636, "VXN": 3975, "VXSLV": 2775, "VXTLT": 5395,
           "WPUT": 4881}


def test_workspace_counts(manifest: dict) -> None:
    rows = manifest["tables"][TABLE]["rows_by_instrument"]
    assert {k: rows[k] for k in WS_ROWS} == WS_ROWS
    assert sum(WS_ROWS.values()) == 94_808 - 1
    note = manifest["sources"][SRC]["reader"]
    assert note["overlap"] == {}
    assert note["VXEFA"]["flat_rows"] == 1385 and note["VXTLT"]["close_only"]
    assert manifest["quarantine"]["by_source"][SRC] == {"low_above_open_close": 1, "nonpositive_price": 1}
    assert sum(k.startswith("cboe_indices_ext/") and k.endswith("_History.csv") for k in manifest["raw_files"]) == 23
    d = manifest["sources"][SRC]["delay_seconds"]
    assert d["min"] == 73_800 and d["max"] == 77_400


def test_workspace_recon_and_values(canonical_root: Path, manifest: dict, store: Store) -> None:
    rep = json.loads((canonical_root.parent / "snapshots" / f"{manifest['snapshot_id']}.recon.json").read_text())
    assert rep["informational"]["cboe_indices_vs_ext_overlap"]["instruments"] == {}
    r = store.as_of("2020-03-17T00:00Z", ["VXN", "OVX", "PUT"], ["close"], table=TABLE)
    assert np.isfinite(r["close"]).all() and r["event_time"].max() < pd.Timestamp("2020-03-17T00:00Z")
    last = r.groupby("instrument_id")["event_time"].max()
    assert (last == pd.Timestamp("2020-03-16T00:00Z")).all()
