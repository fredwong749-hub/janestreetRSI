"""Ingest: time-zone/DST handling, delay rules, instrument mapping, A11 reproducibility."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from src.data.store import Store
from src.etl import ingest as ing

RAW = ing.DEFAULT_RAW
needs_raw = pytest.mark.skipif(not (RAW / "SHA256SUMS").exists(), reason="raw store not present")


def _write_spx(tmp: Path, lines: list[str]) -> Path:
    raw = tmp / "raw"
    p = raw / ing.SOURCES["hf.thillsss.spx_1m"].raw_files
    p.parent.mkdir(parents=True)
    p.write_text("datetime,open,high,low,close\n" + "\n".join(lines) + "\n")
    return raw


@pytest.mark.parametrize(
    "local, utc",
    [
        ("2020-03-06 08:30:00", "2020-03-06T14:30:00Z"),  # CST (UTC-6)
        ("2020-03-09 08:30:00", "2020-03-09T13:30:00Z"),  # CDT (UTC-5), first Monday after spring-forward
        ("2020-10-30 15:00:00", "2020-10-30T20:00:00Z"),  # last CDT Friday
        ("2020-11-02 08:30:00", "2020-11-02T14:30:00Z"),  # first CST Monday after fall-back
        ("2008-01-02 08:30:00", "2008-01-02T14:30:00Z"),
    ],
)
def test_spx_central_time_to_utc(tmp_path: Path, local: str, utc: str) -> None:
    raw = _write_spx(tmp_path, [f"{local},1,2,0.5,1.5"])
    df = ing.read_spx_1m(raw)
    assert df["event_time"].iloc[0] == pd.Timestamp(utc)
    assert df["available_ts"].iloc[0] - df["event_time"].iloc[0] == pd.Timedelta(seconds=61)
    assert df["knowledge_from"].iloc[0] == df["available_ts"].iloc[0]
    assert str(df["event_time"].dtype) == "datetime64[us, UTC]"


def test_spx_nonexistent_local_time_raises(tmp_path: Path) -> None:
    raw = _write_spx(tmp_path, ["2020-03-08 02:30:00,1,2,0.5,1.5"])  # does not exist in US/Central
    with pytest.raises(Exception):
        ing.read_spx_1m(raw)


def test_ceil_floor_us() -> None:
    s = pd.Series(pd.to_datetime(["2020-01-01T00:00:00.000000001Z", "2020-01-01T00:00:00.000001999Z"]))
    assert ing._ceil_us(s).tolist() == [pd.Timestamp("2020-01-01T00:00:00.000001Z"), pd.Timestamp("2020-01-01T00:00:00.000002Z")]
    assert ing._floor_us(s).tolist() == [pd.Timestamp("2020-01-01T00:00:00Z"), pd.Timestamp("2020-01-01T00:00:00.000001Z")]


def test_snapshot_id_formula() -> None:
    import hashlib
    files = {"b/x.parquet": "bb", "a/y.parquet": "aa"}
    body = "aa  a/y.parquet\nbb  b/x.parquet\nCODE"
    assert ing.snapshot_id_for(files, "CODE") == hashlib.sha256(body.encode()).hexdigest()


@needs_raw
def test_vx_stats_symbol_maps_to_cboe_expiry() -> None:
    months = ing.vx_contract_months(RAW)
    ts = pd.Series(pd.to_datetime(["2018-11-06T00:00:00Z", "2019-12-30T00:00:00Z", "2020-03-15T00:00:00Z"]))
    ids = ing._stats_instrument_ids(pd.Series(["VX/X8", "VX/F0", "VX/J0"]), ts, months)
    assert ids.tolist() == ["VX.F.2018-11-21", "VX.F.2020-01-22", "VX.F.2020-04-15"]


@needs_raw
def test_cboe_vx_zero_means_missing(store: Store) -> None:
    df = store.as_of("2019-03-01T00:00:00Z", "VX.F.2019-11-20", ["open", "settle"], table="futures_daily")
    first = df.iloc[0]
    assert pd.isna(first["open"]) and first["settle"] == pytest.approx(18.075)


@needs_raw
def test_rebuild_reproduces_snapshot_id(tmp_path: Path, canonical_root: Path) -> None:
    """A11: rebuilding from raw with the same code gives byte-identical files and the same id."""
    m = ing.ingest(RAW, tmp_path / "canonical", tmp_path / "snapshots")
    snaps = canonical_root.parent / "snapshots"
    existing = {p.stem: json.loads(p.read_text()) for p in snaps.glob("*.json")}
    assert m["snapshot_id"] in existing, "workspace canonical was built by different code; re-run ingest --rebuild"
    assert m["files"] == existing[m["snapshot_id"]]["files"]
    assert (tmp_path / "snapshots" / f"{m['snapshot_id']}.json").exists()
    with pytest.raises(SystemExit):
        ing.ingest(RAW, tmp_path / "canonical", tmp_path / "snapshots")  # refuses to clobber without --rebuild
