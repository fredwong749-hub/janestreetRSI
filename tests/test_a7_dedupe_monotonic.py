"""A7: no duplicate (instrument_id, event_time, source_seq) keys; event_time monotonic per partition."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from src.data.schema import TABLES
from tests.conftest import partition_dirs


def test_partitions_sorted_and_unique(canonical_root: Path) -> None:
    """Vectorised (the quote table has 336 M rows in 87 k partitions): event_time monotonic inside every file, year
    files of a partition in order, and no (instrument_id, event_time, source_seq) key twice inside a partition."""
    n_files = 0
    for table in TABLES:
        for inst_dir in partition_dirs(canonical_root, table):
            codes, evs, seqs = [], [], []
            last_max = None
            for f in sorted(inst_dir.glob("year=*/part-*.parquet")):
                t = pq.read_table(f, columns=["instrument_id", "event_time", "source_seq"])
                ev = t.column("event_time").cast(pa.int64()).to_numpy()
                assert (np.diff(ev) >= 0).all(), f"non-monotonic event_time in {f}"
                if last_max is not None and len(ev):
                    assert ev[0] >= last_max, f"year partitions out of order at {f}"
                if len(ev):
                    last_max = ev[-1]
                codes.append(t.column("instrument_id"))
                evs.append(ev)
                seqs.append(t.column("source_seq").to_numpy())
                n_files += 1
            if not evs:
                continue
            ids = pc.dictionary_encode(pa.chunked_array([c for col in codes for c in col.chunks]).combine_chunks())
            code = ids.indices.to_numpy().astype(np.int64)
            ev, seq = np.concatenate(evs), np.concatenate(seqs)
            o = np.lexsort((seq, ev, code))
            same = (np.diff(code[o]) == 0) & (np.diff(ev[o]) == 0) & (np.diff(seq[o]) == 0)
            assert not same.any(), f"duplicate (instrument_id, event_time, source_seq) keys in {inst_dir}"
    assert n_files > 100


def test_bar_sources_strictly_increasing(canonical_root: Path) -> None:
    """For bar/daily/quote sources one row per (instrument, source, event_time)."""
    for table in ("bars_1m", "index_daily", "futures_daily", "options_daily", "options_quotes_1m", "options_quotes_marks",
                  "options_eod", "rates_daily"):
        for f in [f for d in partition_dirs(canonical_root, table) for f in sorted(d.glob("year=*/part-*.parquet"))]:
            t = pq.read_table(f, columns=["instrument_id", "event_time", "source"])
            if pc.count_distinct(t.column("instrument_id")).as_py() <= 1 and pc.count_distinct(t.column("source")).as_py() <= 1:
                assert (np.diff(t.column("event_time").cast(pa.int64()).to_numpy()) > 0).all(), f   # sorted by event_time
                continue
            assert not t.to_pandas().duplicated(["instrument_id", "source", "event_time"]).any(), f
