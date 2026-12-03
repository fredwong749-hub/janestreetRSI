"""INFRA-A-000012: ``options_quotes_1m`` and ``options_quotes_marks`` (Databento OPRA SPX.OPT cbbo-1m) behind
``Store.as_of``.

Reader on the one-day development sample (counts, quarantine, marks), the workspace layer (manifest counts, purchased
days, coverage, point in time at 09:31 / 16:15 ET, marks == the 1m rows they copy, layouts, slice-cache footprint of a
contract read) and append-only behaviour on a scratch copy.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.data.schema import TABLES, option_series, partition_key
from src.data.store import AppendOnlyViolation, DuplicateKeyError, Store
from src.etl import ingest as ing
from tests.conftest import frame_bytes

Q1M, MARKS = ing.QUOTE_TABLE, ing.MARKS_TABLE
SAMPLE = Path.home() / "quant" / "data" / "samples" / "opra_spx_cbbo-1m_sample_2020-01-17.parquet"
DAY0 = "2020-01-17"                       # first purchased day (EST: 09:31 ET = 14:31 UTC, 16:15 ET = 21:15 UTC)
CONTRACT = "SPXO.SPX.2020-03-20.P.3200"
LADDER = "SPXO.SPX.2020-02-21."
OPEN_UTC, CLOSE_UTC = pd.Timestamp(f"{DAY0}T14:31:00Z"), pd.Timestamp(f"{DAY0}T21:15:00Z")
SEC = pd.Timedelta(seconds=1)


# ---------------------------------------------------------------- reader on the development sample
@pytest.fixture(scope="module")
def sample_build(tmp_path_factory: pytest.TempPathFactory) -> dict:
    if not SAMPLE.exists():
        pytest.skip("development sample not on this machine")
    base = tmp_path_factory.mktemp("cbbo_sample")
    raw = base / "raw"
    (raw / "databento").mkdir(parents=True)
    (raw / ing.SOURCES[ing.QUOTE_SOURCE].raw_files).symlink_to(SAMPLE)
    quarantined: list[pd.DataFrame] = []
    marks = ing.build_opra_quotes(raw, base / "canonical", base / "spill", quarantined)
    return {"base": base, "marks": marks, "quarantine": pd.concat(quarantined, ignore_index=True),
            "note": json.loads(json.dumps(ing.READER_NOTES[ing.QUOTE_SOURCE], default=str))}


def test_sample_reader_counts(sample_build: dict) -> None:
    n = sample_build["note"]
    assert n["rows_raw"] == 1_841_130 and n["rows_null_symbol_dropped"] == 0 and n["roots_dropped"] == {}
    assert n["quarantine_by_reason"] == {"nonpositive_ask": 29}   # one deep put (2022-12 1000P) with an empty book
    t1, tm = n["tables"][Q1M], n["tables"][MARKS]
    assert t1["rows"] == 1_841_130 - 29 and t1["contracts"] == 4546 and t1["files"] == 4546
    assert (tm["rows"], tm["open"], tm["close"]) == (9091, 4545, 4546)   # the empty-book put has no 09:31 sample
    assert n["days_purchased"] == [DAY0] and n["publisher_ids_kept"] == {"30": 1_841_130}
    d = n["per_day"][DAY0]
    assert (d["sample_minutes"], d["first_sample_et"], d["last_sample_et"]) == (405, "09:31", "16:15")
    assert d["no_bid"] == 38_064 and d["locked"] == 0 and d["contracts"] == 4546
    assert n["rows_off_minute_boundary"] == 0 and n["rows_outside_0931_1615_et"] == 0
    q = sample_build["quarantine"]
    assert len(q) == 29 and set(q["instrument_id"]) == {"SPXO.SPX.2022-12-16.P.1000"} and (q["ask"] == 0).all()


def test_sample_files_and_marks(sample_build: dict) -> None:
    root = sample_build["base"] / "canonical" / Q1M
    f = root / f"instrument={CONTRACT}" / "year=2020" / "part-000000.parquet"
    t = pq.read_table(f)
    assert t.schema.remove_metadata().equals(TABLES[Q1M].schema) and t.num_rows == 405
    ev = t.column("event_time").cast(pa.int64()).to_numpy()
    assert (np.diff(ev) == 60_000_000).all()
    enc = pq.ParquetFile(f).metadata.row_group(0).column(1).encodings
    assert "DELTA_BINARY_PACKED" in enc
    df = t.to_pandas()
    assert df["days_to_expiry"].unique().tolist() == [63] and df["strike"].unique().tolist() == [3200.0]
    mk = sample_build["marks"]
    one = mk[mk["instrument_id"] == CONTRACT].sort_values("event_time")
    assert one["sample"].tolist() == ["open", "close"]
    assert one["event_time"].tolist() == [OPEN_UTC, CLOSE_UTC]
    src = df.set_index("event_time").loc[[OPEN_UTC, CLOSE_UTC]]
    for c in ("bid", "ask", "bid_size", "ask_size", "source_seq"):
        assert one[c].tolist() == src[c].tolist(), c


# ---------------------------------------------------------------- the workspace layer
@pytest.fixture(scope="module")
def manifest(canonical_root: Path) -> dict:
    snaps = canonical_root.parent / "snapshots"
    ms = [json.loads(p.read_text()) for p in snaps.glob("*.json") if not p.name.endswith(".recon.json")]
    m = max(ms, key=lambda x: x["created_at"])
    if ing.QUOTE_SOURCE not in m["sources"]:
        pytest.skip("workspace layer has no quote tables")
    return m


def test_manifest_counts_and_days(manifest: dict) -> None:
    src = manifest["sources"][ing.QUOTE_SOURCE]
    r = src["reader"]
    assert src["kind"] == "ASSUMED" and src["delay_seconds"]["min"] == src["delay_seconds"]["max"] == 1.0
    assert src["tables"] == {Q1M: manifest["tables"][Q1M]["rows"], MARKS: manifest["tables"][MARKS]["rows"]}
    assert r["tables"][Q1M]["rows"] == manifest["tables"][Q1M]["rows"]
    assert r["tables"][Q1M]["files"] == manifest["tables"][Q1M]["files"]
    assert r["tables"][MARKS]["rows"] == manifest["tables"][MARKS]["rows"]
    assert r["rows_raw"] == (manifest["tables"][Q1M]["rows"] + r["rows_quarantined"] + r["rows_null_symbol_dropped"]
                             + r["rows_other_root_dropped"] + r["rows_after_cutoff_dropped"])
    days = r["days_purchased"]
    assert days == sorted(days) and days[0] == DAY0 and r["n_days_purchased"] == len(days) == len(r["per_day"])
    assert all(d["first_sample_et"] >= "08:00" and d["last_sample_et"] <= "17:01" for d in r["per_day"].values())
    # the regular 405-sample grid until 2025-01-21; the 2025 vendor sampling change after it (contract amendment)
    grid = [d for d in days if d <= "2025-01-21"]
    assert r["regular_grid_days"] == grid
    assert all(d["marks_open"] + d["marks_close"] > 0 for d in r["per_day"].values())
    assert manifest["tables"][MARKS]["partitioning"] == "series"
    assert manifest["raw_files"][r["raw_file"]]          # sha256 from raw/SHA256SUMS
    cov = r["coverage"]
    assert cov["purchased_days_not_cycle_days"] == []
    # full file: 244,588 / 244,589; the miss is SPXO.SPX.2021-11-19.C.4715, an options_daily trade on its own AM
    # expiration date (the vendor lists no quotes for a contract on its expiry day)
    assert cov["traded_fraction"] >= 0.9999 and cov["listed_fraction"] >= 0.999
    if len(days) > 1:   # the full purchase (the one-day sample cannot cover the 66 cycle pairs)
        assert cov["cycle_pairs_missing"] == [] and cov["cycle_pairs_with_quotes"] == cov["cycle_pairs_in_window"] == 66


def test_quote_sample_visible_one_second_after_its_minute(store: Store) -> None:
    for table in (Q1M, MARKS):
        before = store.as_of(OPEN_UTC, CONTRACT, ["bid", "ask"], table=table)
        assert len(before) == 0, table
        at = store.as_of(OPEN_UTC + SEC, CONTRACT, ["bid", "ask"], table=table)
        assert at["event_time"].tolist() == [OPEN_UTC] and (at["available_ts"] == OPEN_UTC + SEC).all(), table
        assert len(store.as_of(OPEN_UTC + SEC - pd.Timedelta(microseconds=1), CONTRACT, [], table=table)) == 0
    # 16:15 ET close sample
    c0 = store.as_of(CLOSE_UTC, CONTRACT, ["sample"], table=MARKS)
    c1 = store.as_of(CLOSE_UTC + SEC, CONTRACT, ["sample"], table=MARKS)
    assert c0["sample"].tolist() == ["open"] and c1["sample"].tolist() == ["open", "close"]
    q = store.as_of(CLOSE_UTC + SEC, CONTRACT, ["bid"], table=Q1M)
    q = q[q["event_time"].dt.strftime("%Y-%m-%d") == DAY0]
    assert len(q) == 405 and q["event_time"].iloc[-1] == CLOSE_UTC


def test_ladder_at_0931_equals_marks(store: Store) -> None:
    ids = [i for i in store.instruments(MARKS) if i.startswith(LADDER)]
    assert len(ids) > 100
    T = OPEN_UTC + SEC
    q = store.as_of(T, ids, ["bid", "ask", "bid_size", "ask_size", "last_price", "strike"], table=Q1M)
    mk = store.as_of(T, ids, ["bid", "ask", "bid_size", "ask_size", "last_price", "strike", "sample"], table=MARKS)
    q = q[q["event_time"] == OPEN_UTC].reset_index(drop=True)
    mk = mk[mk["event_time"] == OPEN_UTC].reset_index(drop=True)
    # ids listed later (the full layer) have no row that day; every contract quoted at 09:31 has its open mark
    assert (mk["sample"] == "open").all() and len(q) == len(mk) > 100
    pd.testing.assert_frame_equal(q, mk.drop(columns=["sample"]))
    assert ((q["ask"] > 0) & (q["bid"] >= 0) & (q["bid"] <= q["ask"])).all()


def test_contract_read_caches_only_that_contract(canonical_root: Path) -> None:
    s = Store(canonical_root)
    df = s.as_of(CLOSE_UTC + SEC, CONTRACT, None, table=Q1M)
    assert len(df) == 405
    st = s._cache_stats()
    assert st["entries"] == 1 and st["bytes"] < 4 << 20   # one contract (~0.2 MB/day), never a series-day (~45 MB)


def test_files_layout_and_order(canonical_root: Path) -> None:
    d = canonical_root / Q1M
    assert partition_key(Q1M, CONTRACT) == ("instrument", CONTRACT)
    files = sorted(d.glob(f"instrument={LADDER}*/year=*/part-*.parquet"))
    assert files
    for f in files[:50]:
        t = pq.read_table(f, columns=["instrument_id", "event_time", "source_seq"])
        ev = t.column("event_time").cast(pa.int64()).to_numpy()
        assert (np.diff(ev) > 0).all() and set(t.column("instrument_id").to_pylist()) == {f.parts[-3].split("=", 1)[1]}
    for f in sorted((canonical_root / MARKS).rglob("*.parquet")):
        t = pq.read_table(f, columns=["instrument_id", "event_time", "sample"])
        assert (np.diff(t.column("event_time").cast(pa.int64()).to_numpy()) >= 0).all(), f
        assert {option_series(i) for i in t.column("instrument_id").unique().to_pylist()} == {f.parts[-3].split("=", 1)[1]}
        assert set(t.column("sample").unique().to_pylist()) <= {"open", "close"}


def test_append_only_on_scratch_copy(canonical_root: Path, tmp_path: Path) -> None:
    dst = tmp_path / "canonical"
    shutil.copytree(canonical_root / Q1M / f"instrument={CONTRACT}", dst / Q1M / f"instrument={CONTRACT}")
    key = option_series(CONTRACT)
    shutil.copytree(canonical_root / MARKS / f"series={key}", dst / MARKS / f"series={key}")
    for p in dst.rglob("*"):
        if p.is_dir():
            p.chmod(0o755)
    before = {p: p.read_bytes() for p in dst.rglob("*.parquet")}
    s = Store(dst)
    T = CLOSE_UTC + SEC
    with pytest.raises(AppendOnlyViolation):
        s.delete_rows  # noqa: B018
    rows = s.as_of(T, CONTRACT, None, table=Q1M)
    with pytest.raises(DuplicateKeyError):
        s.append(rows.iloc[:1], table=Q1M)
    snap = frame_bytes(s.as_of(T, CONTRACT, None, table=Q1M))
    # a correction of the 09:31 sample, known from T + 1 h: invisible at T, replaces the old version afterwards
    corr = rows.iloc[[0]].copy()
    corr["supersedes_seq"] = corr["source_seq"].astype("Int64")
    corr["source_seq"] = corr["source_seq"] + 10**12
    corr["knowledge_from"] = T + pd.Timedelta(hours=1)
    corr["ask"] = corr["ask"] + 0.05
    s.append(corr)   # routed by source to options_quotes_1m (no `sample` value)
    assert frame_bytes(s.as_of(T, CONTRACT, None, table=Q1M)) == snap
    later = s.as_of(T + pd.Timedelta(hours=2), CONTRACT, ["ask"], table=Q1M)
    assert len(later) == len(rows) and later["source_seq"].max() == corr["source_seq"].iloc[0]
    # a marks correction is routed to options_quotes_marks by its `sample` value
    mk = s.as_of(T, CONTRACT, None, table=MARKS).iloc[[1]].copy()
    mk["supersedes_seq"] = mk["source_seq"].astype("Int64")
    mk["source_seq"] = mk["source_seq"] + 10**12
    mk["knowledge_from"] = T + pd.Timedelta(hours=1)
    s.append(mk)
    assert s.as_of(T + pd.Timedelta(hours=2), CONTRACT, ["sample"], table=MARKS)["source_seq"].max() == mk["source_seq"].iloc[0]
    assert all(p.read_bytes() == b for p, b in before.items())   # existing files untouched
