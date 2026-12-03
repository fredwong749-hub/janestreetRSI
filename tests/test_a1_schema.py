"""A1: schema contract (columns / types / tz / partition layout / manifest)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from src.data.schema import CONTRACT_COLUMNS, FAR_FUTURE, PARTITION_SERIES, SERIES_PARTITIONED, TABLES, TIME_COLUMNS
from tests.conftest import canonical_files
from src.etl.ingest import SOURCE_ALT_TABLES, SOURCES, snapshot_id_for

REQUIRED = ["instrument_id", "event_time", "available_ts", "valid_from", "valid_to",
            "knowledge_from", "knowledge_to", "source", "source_seq"]


def test_contract_columns_match_rubric() -> None:
    assert list(CONTRACT_COLUMNS) == REQUIRED
    for spec in TABLES.values():
        assert list(spec.schema.names[:9]) == REQUIRED
        for c in TIME_COLUMNS:
            t = spec.schema.field(c).type
            assert pa.types.is_timestamp(t) and t.tz == "UTC"


def test_every_canonical_file_has_the_table_schema(canonical_root: Path) -> None:
    files = canonical_files(canonical_root)
    assert files
    for f in files:
        rel = f.relative_to(canonical_root)
        table, inst_part, year_part = rel.parts[0], rel.parts[1], rel.parts[2]
        schema = pq.read_schema(f)
        assert schema.remove_metadata().equals(TABLES[table].schema), f
        t = pq.read_table(f, columns=["instrument_id", "event_time", "source"])
        # unique values in arrow (336 M quote rows: never one Python object per row)
        insts = set(pc.unique(t.column("instrument_id")).to_pylist())
        col, key = inst_part.split("=", 1)
        if table in SERIES_PARTITIONED:  # several instruments per file, all of the directory's series
            assert col == PARTITION_SERIES and insts and {SERIES_PARTITIONED[table](i) for i in insts} == {key}, f
        else:
            assert col == "instrument" and insts == {key}, f
        years = set(pc.unique(pc.year(t.column("event_time"))).to_pylist())
        assert years == {int(year_part.split("=", 1)[1])}, f
        assert set(pc.unique(t.column("source")).to_pylist()) <= {s for s, v in SOURCES.items()
                                                        if v.table == table or SOURCE_ALT_TABLES.get(s, ("",))[0] == table}


def test_as_of_output_contract(store) -> None:
    df = store.as_of("2021-06-01T20:00:00Z", ["SPX", "VIX", "VX.F.2021-06-16", "ES.c.0"])
    assert list(df.columns[:9]) == REQUIRED
    for c in TIME_COLUMNS:
        assert str(df[c].dtype) == "datetime64[us, UTC]"
    assert set(df["instrument_id"]) == {"SPX", "VIX", "VX.F.2021-06-16", "ES.c.0"}
    assert (df["valid_to"] == FAR_FUTURE).all() and (df["knowledge_to"] == FAR_FUTURE).all()
    narrow = store.as_of("2021-06-01T20:00:00Z", "VIX", ["close"])
    assert list(narrow.columns) == [*REQUIRED, "close"]


def test_manifest_contract(canonical_root: Path) -> None:
    snaps = canonical_root.parent / "snapshots"
    manifests = [json.loads(p.read_text()) for p in sorted(snaps.glob("*.json")) if not p.name.endswith(".recon.json")]
    assert manifests
    m = max(manifests, key=lambda x: x["created_at"])
    for k in ("snapshot_id", "created_at", "code_sha", "files", "tables", "sources"):
        assert k in m
    # the newest manifest describes the files on disk
    on_disk = {p.relative_to(canonical_root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
               for p in canonical_root.rglob("*.parquet")}
    assert m["files"] == on_disk
    assert m["snapshot_id"] == snapshot_id_for(m["files"], m["code_sha"])
    assert (snaps / f"{m['snapshot_id']}.json").exists()
    # every source in the data has a REAL/ASSUMED latency record (A13 groundwork)
    used = set()
    for f in canonical_files(canonical_root):
        used |= set(pc.unique(pq.read_table(f, columns=["source"]).column("source")).to_pylist())
    assert used == set(m["sources"])
    for s, rec in m["sources"].items():
        assert rec["kind"] in ("REAL", "ASSUMED")
        assert set(rec["delay_seconds"]) >= {"p50", "p90", "p99", "max"}
        if rec["kind"] == "ASSUMED":
            assert "assumed_delay_seconds" in rec and rec["note"]
        assert rec["delay_seconds"]["min"] >= 0
    for table, rec in m["tables"].items():
        assert rec["rows"] == sum(rec["rows_by_instrument"].values())
