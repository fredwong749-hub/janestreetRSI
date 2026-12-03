"""The single read path into canonical data: ``Store.as_of``.

Design rules (CLAUDE.md iron rule 3, Rubric A1-A4/A7/A11):

* The only public way to obtain fact rows is :meth:`Store.as_of` -- every read is bound to an
  as-of time ``T``. There is no "read everything" method.
* The store is append-only. :meth:`Store.append` adds new fact rows (new files only; existing
  parquet files are never opened for writing and are chmod 0444). Corrections are new rows with
  ``supersedes_seq`` set; the superseded version drops out of ``as_of(T)`` for every T at or after
  the correction's knowledge_from (its knowledge period is closed logically at read time; the
  stored knowledge_to is what as_of reports, since the closure is not known at earlier T). There is no update/delete API; attribute access to such verbs raises
  :class:`AppendOnlyViolation`.
* Root-relative only: ``Store(root)`` works on any copy of a canonical directory.
* Bounded memory: loaded (table, instrument) slices live in an LRU cache with a byte budget
  (``HARNESS_STORE_CACHE_MB``, default 3072; or ``Store(..., cache_mb=)``). Eviction is invisible
  to callers: a re-read yields the same frame, so ``as_of`` results never depend on the budget.

Usage::

    from src.data.store import Store
    s = Store("data/canonical")
    df = s.as_of("2020-03-16T14:31:00Z", ["SPX", "VX.F.2020-04-15"], ["close", "settle"])
"""

from __future__ import annotations

import json
import os
import re
import threading
from collections import OrderedDict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from src.data.schema import (
    CONTRACT_COLUMNS,
    FAR_FUTURE,
    KEY_COLUMNS,
    PARTITION_INSTRUMENT,
    PARTITION_SERIES,
    PARTITION_YEAR,
    SERIES_PARTITIONED,
    SUPERSEDES,
    TABLES,
    TIME_COLUMNS,
    conform,
)

_FORBIDDEN = re.compile(r"update|delete|overwrite|rewrite|truncate|drop|replace|upsert|merge|remove|purge|set_", re.I)
_PART_RE = re.compile(r"^part-(\d{6})")
#: Slice-cache budget (MB) when neither ``Store(cache_mb=)`` nor ``HARNESS_STORE_CACHE_MB`` is given.
DEFAULT_CACHE_MB = 3072
CACHE_ENV = "HARNESS_STORE_CACHE_MB"


class AppendOnlyViolation(AttributeError):
    """Raised for any attempt to mutate existing facts (UPDATE/DELETE/overwrite...)."""


class DuplicateKeyError(ValueError):
    """Raised when an append would duplicate an (instrument_id, event_time, source_seq) key."""


def _to_ts(T: object) -> pd.Timestamp:
    ts = pd.Timestamp(T)  # type: ignore[arg-type]
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")  # naive input is interpreted as UTC (documented)
    return ts.tz_convert("UTC")


def _ts_us(ts: pd.Timestamp) -> np.int64:
    """Comparable int64 microseconds; sub-us parts are truncated (floor), which can only hide rows."""
    return np.int64(ts.value // 1000)


@dataclass
class _Slice:
    """In-memory, read-only view of one (table, instrument): sorted by (event_time, source, source_seq)."""

    frame: pd.DataFrame
    event_us: np.ndarray  # sorted
    visible_from_us: np.ndarray  # max(event_time, available_ts, valid_from, knowledge_from)
    visible_to_us: np.ndarray  # min(valid_to, logical knowledge_to)
    nbytes: int = 0  # arrow buffer bytes of the loaded table + the three int64 index arrays


@dataclass
class _SeriesSlice:
    """One series partition (``<table>/series=<key>``) of a series-partitioned table, in memory.

    Rows sorted by (instrument_id, event_time, source, source_seq); ``bounds[inst] = (start, end)`` is the
    instrument's contiguous row range, so a per-instrument :class:`_Slice` is a zero-copy view."""

    frame: pd.DataFrame
    event_us: np.ndarray
    visible_from_us: np.ndarray
    visible_to_us: np.ndarray
    inst_codes: np.ndarray  # int32 code of each row's instrument (index into ``names``)
    names: list[str]  # sorted instrument ids of the series
    bounds: dict[str, tuple[int, int]]
    nbytes: int = 0

    @property
    def code_of(self) -> dict[str, int]:
        got = self.__dict__.get("_code_of")
        if got is None:
            got = self.__dict__["_code_of"] = {n: i for i, n in enumerate(self.names)}
        return got

    def view(self, inst: str) -> _Slice:
        s, e = self.bounds.get(inst, (0, 0))
        return _Slice(frame=self.frame.iloc[s:e], event_us=self.event_us[s:e],
                      visible_from_us=self.visible_from_us[s:e], visible_to_us=self.visible_to_us[s:e])


class _SliceCache:
    """LRU of :class:`_Slice` keyed by (table, instrument) under a byte budget.

    ``put`` evicts least-recently-used entries until the total fits; a single slice larger than
    the whole budget is kept alone (the hot path would otherwise re-read parquet on every call).
    Not thread-safe by itself: :class:`Store` serialises access through its lock.
    """

    def __init__(self, budget_bytes: int) -> None:
        self.budget_bytes = max(int(budget_bytes), 0)
        self._entries: OrderedDict[tuple[str, str], _Slice | _SeriesSlice] = OrderedDict()
        self.total_bytes = 0
        self.hits = 0
        self.misses = 0
        self.evictions = 0

    def __len__(self) -> int:
        return len(self._entries)

    def __contains__(self, key: tuple[str, str]) -> bool:
        return key in self._entries

    def get(self, key: tuple[str, str]) -> _Slice | _SeriesSlice | None:
        sl = self._entries.get(key)
        if sl is None:
            self.misses += 1
            return None
        self._entries.move_to_end(key)
        self.hits += 1
        return sl

    def put(self, key: tuple[str, str], sl: _Slice | _SeriesSlice) -> None:
        self.pop(key)
        self._entries[key] = sl
        self.total_bytes += sl.nbytes
        while self.total_bytes > self.budget_bytes and len(self._entries) > 1:
            _, old = self._entries.popitem(last=False)
            self.total_bytes -= old.nbytes
            self.evictions += 1

    def pop(self, key: tuple[str, str]) -> None:
        old = self._entries.pop(key, None)
        if old is not None:
            self.total_bytes -= old.nbytes

    def clear(self) -> None:
        self._entries.clear()
        self.total_bytes = 0

    def stats(self) -> dict[str, int]:
        return {"entries": len(self._entries), "bytes": self.total_bytes, "budget_bytes": self.budget_bytes,
                "hits": self.hits, "misses": self.misses, "evictions": self.evictions}


def _cache_budget_bytes(cache_mb: float | None) -> int:
    if cache_mb is None:
        raw = os.environ.get(CACHE_ENV)
        cache_mb = float(raw) if raw not in (None, "") else DEFAULT_CACHE_MB
    return int(float(cache_mb) * 2**20)


class Store:
    """Bitemporal canonical store rooted at ``root`` (= ``<workspace>/data/canonical``)."""

    def __init__(
        self,
        root: str | os.PathLike[str] = "data/canonical",
        snapshots_dir: str | os.PathLike[str] | None = None,
        *,
        cache_mb: float | None = None,
    ) -> None:
        """``cache_mb``: slice-cache budget in MB; default ``$HARNESS_STORE_CACHE_MB`` or 3072."""
        object.__setattr__(self, "_root", Path(root).expanduser().resolve())
        snaps = Path(snapshots_dir) if snapshots_dir is not None else self._root.parent / "snapshots"
        object.__setattr__(self, "_snapshots_dir", snaps.expanduser().resolve())
        object.__setattr__(self, "_cache", _SliceCache(_cache_budget_bytes(cache_mb)))
        object.__setattr__(self, "_index", {})  # table -> frozenset(instrument ids); refreshed on append
        object.__setattr__(self, "_empties", {})
        object.__setattr__(self, "_lock", threading.RLock())
        if not self._root.is_dir():
            raise FileNotFoundError(f"canonical root {self._root} does not exist; run `uv run python -m src.etl.ingest`")

    # ------------------------------------------------------------------ guards
    def __getattr__(self, name: str) -> object:
        if _FORBIDDEN.search(name):
            raise AppendOnlyViolation(f"Store is append-only: '{name}' is not supported (append a correction instead)")
        raise AttributeError(name)

    def __setattr__(self, name: str, value: object) -> None:
        raise AppendOnlyViolation("Store attributes are read-only")

    # ------------------------------------------------------------------ metadata (no fact rows)
    @property
    def root(self) -> Path:
        return self._root

    def tables(self) -> list[str]:
        return sorted(p.name for p in self._root.iterdir() if p.is_dir() and p.name in TABLES)

    def instruments(self, table: str | None = None) -> list[str]:
        tables = [table] if table else self.tables()
        out: set[str] = set()
        for t in tables:
            out |= self._instrument_set(t)
        return sorted(out)

    def _instrument_set(self, table: str) -> frozenset[str]:
        got = self._index.get(table)
        if got is None:
            d = self._root / table
            if table in SERIES_PARTITIONED:
                got = frozenset(i for key in self._series_keys(table) for i in self._series_instruments(table, key))
            else:
                names = (p.name.split("=", 1)[1] for p in d.iterdir() if p.name.startswith(f"{PARTITION_INSTRUMENT}=")) if d.is_dir() else ()
                got = frozenset(names)
            self._index[table] = got
        return got

    def _series_keys(self, table: str) -> list[str]:
        d = self._root / table
        if not d.is_dir():
            return []
        return sorted(p.name.split("=", 1)[1] for p in d.iterdir() if p.name.startswith(f"{PARTITION_SERIES}="))

    def _series_instruments(self, table: str, key: str) -> list[str]:
        """Instrument ids stored in one series partition (metadata: the instrument_id column only, cached)."""
        ck = ("__series__", table, key)
        got = self._index.get(ck)
        if got is None:
            files = sorted((self._root / table / f"{PARTITION_SERIES}={key}").glob(f"{PARTITION_YEAR}=*/part-*.parquet"))
            ids: set[str] = set()
            for f in files:
                ids.update(pc.unique(pq.read_table(f, columns=["instrument_id"]).column("instrument_id")).to_pylist())
            got = sorted(ids)
            self._index[ck] = got
        return got

    def _cache_stats(self) -> dict[str, int]:
        """Slice-cache counters: entries, bytes, budget_bytes, hits, misses, evictions (diagnostics only)."""
        with self._lock:
            return self._cache.stats()

    def snapshots(self) -> list[str]:
        """Snapshot ids with a manifest in the snapshots dir, oldest first (by manifest created_at)."""
        d = self._snapshots_dir
        if not d.is_dir():
            return []
        found: list[tuple[str, str]] = []
        for p in d.glob("*.json"):
            try:
                m = json.loads(p.read_text())
            except (OSError, json.JSONDecodeError):
                continue
            if m.get("snapshot_id") == p.stem:
                found.append((str(m.get("created_at", "")), p.stem))
        return [sid for _, sid in sorted(found)]

    # ------------------------------------------------------------------ the read path
    def as_of(
        self,
        T: object,
        instruments: str | Iterable[str] | None = None,
        fields: str | Sequence[str] | None = None,
        *,
        table: str | None = None,
    ) -> pd.DataFrame:
        """Facts visible at ``T``: knowledge_from <= T < knowledge_to, valid_from <= T < valid_to,
        event_time <= T and available_ts <= T.

        ``instruments=None`` -> all instruments; ``fields=None`` -> all value columns. The nine
        contract columns are always returned first. Rows are ordered by (instrument_id,
        event_time, source, source_seq) with a fresh RangeIndex, so equal visible facts give a
        byte-identical frame.
        """
        t = _to_ts(T)
        t_us = _ts_us(t)
        if isinstance(instruments, str):
            instruments = [instruments]
        if isinstance(fields, str):
            fields = [fields]
        tables = [table] if table else self._table_list()
        if table and table not in TABLES:
            raise KeyError(f"unknown table {table!r}")
        wanted = None if instruments is None else sorted(set(instruments))
        parts: list[pd.DataFrame] = []
        value_cols: list[str] = []
        for tb in tables:
            spec = TABLES[tb]
            avail = self._instrument_set(tb)
            names = sorted(avail) if wanted is None else [i for i in wanted if i in avail]
            if not names:
                continue
            cols = list(spec.value_columns) if fields is None else [f for f in fields if f in spec.value_columns]
            for c in cols:
                if c not in value_cols:
                    value_cols.append(c)
            if tb in SERIES_PARTITIONED and len(names) > 1:
                parts.extend(self._series_parts(tb, names, t_us, cols))
                continue
            for inst in names:
                sl = self._slice(tb, inst)
                p = int(np.searchsorted(sl.event_us, t_us, side="right"))
                if p == 0:
                    continue
                mask = (sl.visible_from_us[:p] <= t_us) & (sl.visible_to_us[:p] > t_us)
                if not mask.any():
                    continue
                parts.append(sl.frame.iloc[:p].loc[mask, [*CONTRACT_COLUMNS, *cols]])
        if fields is not None:
            known = {c for tb in tables for c in TABLES[tb].value_columns} | set(CONTRACT_COLUMNS)
            bad = [f for f in fields if f not in known]
            if bad:
                raise KeyError(f"unknown fields {bad}")
        out_cols = [*CONTRACT_COLUMNS, *value_cols]
        if not parts:
            return self._empty(out_cols, tables)
        out = pd.concat(parts, ignore_index=True) if len(parts) > 1 else parts[0].reset_index(drop=True)
        out = out.reindex(columns=out_cols)
        if len(parts) > 1 and not _parts_in_key_order(parts):
            out = out.sort_values(["instrument_id", "event_time", "source", "source_seq"], kind="mergesort", ignore_index=True)
        _compact_arrow_columns(out)
        return out

    def _series_parts(self, tb: str, names: list[str], t_us: np.int64, cols: list[str]) -> list[pd.DataFrame]:
        """Visible rows of many instruments of a series-partitioned table: one vectorised mask per series
        (instead of one per instrument). Each part is sorted by (instrument_id, event_time, source, source_seq)
        and the parts come in ascending series order."""
        fn = SERIES_PARTITIONED[tb]
        by_key: dict[str, list[str]] = {}
        for inst in names:
            by_key.setdefault(fn(inst), []).append(inst)
        out: list[pd.DataFrame] = []
        for key in sorted(by_key):
            ss = self._series_slice(tb, key)
            mask = (ss.event_us <= t_us) & (ss.visible_from_us <= t_us) & (ss.visible_to_us > t_us)
            want = by_key[key]
            if len(want) < len(ss.names):
                codes = np.fromiter((ss.code_of[i] for i in want if i in ss.code_of), dtype=np.int32)
                mask &= np.isin(ss.inst_codes, codes)
            if mask.any():
                out.append(ss.frame.loc[mask, [*CONTRACT_COLUMNS, *cols]])
        return out

    def _table_list(self) -> list[str]:
        got = self._index.get("__tables__")
        if got is None:
            got = tuple(self.tables())
            self._index["__tables__"] = got
        return list(got)

    def _empty(self, cols: list[str], tables: list[str]) -> pd.DataFrame:
        key = (tuple(cols), tuple(tables))
        if key not in self._empties:
            self._empties[key] = self._build_empty(cols, tables)
        return self._empties[key].copy()

    def _build_empty(self, cols: list[str], tables: list[str]) -> pd.DataFrame:
        schema_fields: dict[str, pa.Field] = {}
        for tb in tables:
            for f in TABLES[tb].schema:
                schema_fields.setdefault(f.name, f)
        arrays = {c: pa.nulls(0, schema_fields[c].type if c in schema_fields else pa.null()) for c in cols}
        return pa.table(arrays).to_pandas(types_mapper=_types_mapper)

    # ------------------------------------------------------------------ append-only write path
    def append(self, df: pd.DataFrame, *, table: str | None = None) -> int:
        """Append new fact rows. Rows are routed to tables by their ``source`` (or ``table=``).

        Raises :class:`DuplicateKeyError` if any (instrument_id, event_time, source_seq) key already
        exists (in the store or within ``df``). A row with ``supersedes_seq`` set is a correction of
        the row with that source_seq (same instrument_id and source) and must have a strictly later
        knowledge_from. Existing files are never modified; each call writes new part files.
        """
        from src.etl.ingest import SOURCE_ALT_TABLES, SOURCES  # local import: registry lives with the ETL

        if df.empty:
            return 0
        df = df.reset_index(drop=True)
        if table is not None:
            routes = pd.Series([table] * len(df))
        else:
            unknown = sorted(set(df["source"].astype(str)) - set(SOURCES))
            if unknown:
                raise ValueError(f"unknown sources {unknown}; pass table=")
            routes = df["source"].astype(str).map(lambda s: SOURCES[s].table)
            # one source feeding two tables (OPRA cbbo: options_quotes_1m and its options_quotes_marks copy):
            # a row with a non-null routing column (``sample``) belongs to the second table
            for src, (alt, col) in SOURCE_ALT_TABLES.items():
                if col in df.columns:
                    alt_rows = (df["source"].astype(str) == src).to_numpy() & df[col].notna().to_numpy()
                    routes = routes.where(~alt_rows, alt)
        written = 0
        with self._lock:
            for tb in sorted(set(routes)):
                sub = df[routes.to_numpy() == tb]
                spec = TABLES[tb]
                extra = [c for c in sub.columns if c not in spec.columns]
                if any(sub[c].notna().any() for c in extra):
                    raise ValueError(f"{tb}: non-null values in columns {[c for c in extra if sub[c].notna().any()]} that are not part of the table schema")
                sub = sub.drop(columns=extra).reset_index(drop=True)
                arrow = conform(sub, tb)  # type/tz/null validation
                checked = arrow.to_pandas(types_mapper=_types_mapper)
                self._validate_append(tb, checked)
                written += self._write_new_parts(tb, checked)
        return written

    def _validate_append(self, tb: str, df: pd.DataFrame) -> None:
        if ((df["valid_to"] <= df["valid_from"]) | (df["knowledge_to"] <= df["knowledge_from"])).any():
            raise ValueError(f"{tb}: empty or negative valid/knowledge period")
        if df.duplicated(list(KEY_COLUMNS)).any():
            raise DuplicateKeyError(f"{tb}: duplicate keys inside the appended frame")
        for inst, g in df.groupby("instrument_id", sort=True):
            existing = self._slice(tb, str(inst)).frame if self._has(tb, str(inst)) else None
            if existing is None or existing.empty:
                if g["supersedes_seq"].notna().any():
                    raise ValueError(f"{tb}/{inst}: correction of a row that does not exist")
                continue
            ek = pd.MultiIndex.from_frame(existing[["event_time", "source_seq"]])
            nk = pd.MultiIndex.from_frame(g[["event_time", "source_seq"]])
            if nk.isin(ek).any():
                raise DuplicateKeyError(f"{tb}/{inst}: (instrument_id, event_time, source_seq) already exists")
            corr = g[g["supersedes_seq"].notna()]
            if not corr.empty:
                prior = existing.set_index(["source", "source_seq"])["knowledge_from"]
                for row in corr.itertuples(index=False):
                    key = (row.source, int(row.supersedes_seq))
                    if key not in prior.index:
                        raise ValueError(f"{tb}/{inst}: supersedes unknown row {key}")
                    if not row.knowledge_from > prior.loc[key]:
                        raise ValueError(f"{tb}/{inst}: correction must have knowledge_from > prior version's")

    def _has(self, tb: str, inst: str) -> bool:
        if tb in SERIES_PARTITIONED:
            return inst in self._instrument_set(tb)
        return (self._root / tb / f"{PARTITION_INSTRUMENT}={inst}").is_dir()

    def _write_new_parts(self, tb: str, df: pd.DataFrame) -> int:
        df = df.sort_values(["instrument_id", "event_time", "source", "source_seq"], kind="mergesort", ignore_index=True)
        years = df["event_time"].dt.year
        n = 0
        fn = SERIES_PARTITIONED.get(tb)
        if fn is not None:  # series layout: rows of one file sorted by (event_time, instrument_id, source, source_seq)
            pkey = df["instrument_id"].astype(str).map(fn)
            df = df.assign(_pkey=pkey.to_numpy()).sort_values(
                ["_pkey", "event_time", "instrument_id", "source", "source_seq"], kind="mergesort", ignore_index=True)
            years = df["event_time"].dt.year
            groups = df.groupby([df["_pkey"], years], sort=True)
            col = PARTITION_SERIES
        else:
            groups = df.groupby([df["instrument_id"], years], sort=True)
            col = PARTITION_INSTRUMENT
        for (key, year), g in groups:
            d = self._root / tb / f"{col}={key}" / f"{PARTITION_YEAR}={int(year):04d}"
            d.mkdir(parents=True, exist_ok=True)
            nums = [int(m.group(1)) for p in d.glob("part-*.parquet") if (m := _PART_RE.match(p.name))]
            path = d / f"part-{(max(nums) + 1 if nums else 0):06d}.parquet"
            with open(path, "xb") as fh:  # 'x': never clobber an existing file
                pq.write_table(conform(g.drop(columns=["_pkey"], errors="ignore").reset_index(drop=True), tb), fh, compression="zstd")
            os.chmod(path, 0o444)
            n += len(g)
            self._cache.pop((tb, f"{col}={key}" if fn is not None else str(key)))
        self._index.clear()
        return n

    # ------------------------------------------------------------------ internal loading
    def _slice(self, tb: str, inst: str) -> _Slice:
        fn = SERIES_PARTITIONED.get(tb)
        if fn is not None:
            return self._series_slice(tb, fn(inst)).view(inst)
        key = (tb, inst)
        with self._lock:
            sl = self._cache.get(key)
            if sl is None:
                sl = self._load_slice(tb, inst)
                self._cache.put(key, sl)
            return sl

    def _series_slice(self, tb: str, key: str) -> _SeriesSlice:
        ck = (tb, f"{PARTITION_SERIES}={key}")
        with self._lock:
            ss = self._cache.get(ck)
            if ss is None:
                ss = self._load_series(tb, key)
                self._cache.put(ck, ss)
            return ss  # type: ignore[return-value]

    def _load_series(self, tb: str, key: str) -> _SeriesSlice:
        """Read one series partition into memory, sorted by (instrument_id, event_time, source, source_seq)."""
        d = self._root / tb / f"{PARTITION_SERIES}={key}"
        files = sorted(d.glob(f"{PARTITION_YEAR}=*/part-*.parquet"))
        schema = TABLES[tb].schema
        tbl = pa.concat_tables([pq.read_table(f, schema=schema) for f in files]) if files else schema.empty_table()
        nbytes = int(tbl.nbytes)
        if tbl.num_rows:
            order = pc.sort_indices(tbl, sort_keys=[("instrument_id", "ascending"), ("event_time", "ascending"),
                                                    ("source", "ascending"), ("source_seq", "ascending")])
            tbl = tbl.take(order)  # arrow sort is stable and byte-wise on strings (= pandas' order for arrow strings)
        frame = tbl.to_pandas(types_mapper=_types_mapper)
        us = {c: tbl.column(c).cast(pa.int64()).to_numpy() for c in TIME_COLUMNS}
        enc = pc.dictionary_encode(tbl.column("instrument_id").combine_chunks()) if tbl.num_rows else None
        del tbl
        if enc is not None:
            # dictionary order is first appearance = sorted order here, so codes are ascending and contiguous
            names = [str(x) for x in enc.dictionary.to_pylist()]
            codes = enc.indices.to_numpy().astype(np.int32)
            starts = np.searchsorted(codes, np.arange(len(names)), side="left")
            ends = np.searchsorted(codes, np.arange(len(names)), side="right")
            bounds = {n: (int(s), int(e)) for n, s, e in zip(names, starts, ends)}
            ev = us["event_time"]
            vis_from = np.maximum.reduce([ev, us["available_ts"], us["valid_from"], us["knowledge_from"]])
            vis_to = np.minimum.reduce([us["valid_to"], us["knowledge_to"], _superseded_at_us(frame)])
        else:
            names, codes, bounds = [], np.empty(0, np.int32), {}
            ev = vis_from = vis_to = np.empty(0, np.int64)
        nbytes += int(ev.nbytes) * 3 + int(codes.nbytes)
        return _SeriesSlice(frame=frame, event_us=ev, visible_from_us=vis_from, visible_to_us=vis_to,
                            inst_codes=codes, names=names, bounds=bounds, nbytes=nbytes)

    def _load_slice(self, tb: str, inst: str) -> _Slice:
        """Read one (table, instrument) from parquet into a sorted, indexed :class:`_Slice` (pure: no cache)."""
        d = self._root / tb / f"{PARTITION_INSTRUMENT}={inst}"
        files = sorted(d.glob(f"{PARTITION_YEAR}=*/part-*.parquet"))
        schema = TABLES[tb].schema
        if files:
            tbl = pa.concat_tables([pq.read_table(f, schema=schema) for f in files])  # one chunk per part file
        else:
            tbl = schema.empty_table()
        nbytes = int(tbl.nbytes)
        frame = tbl.to_pandas(types_mapper=_types_mapper)
        # int64 microseconds straight from the arrow buffers (no pandas astype round trip)
        us = {c: tbl.column(c).cast(pa.int64()).to_numpy() for c in TIME_COLUMNS}
        del tbl  # numeric buffers are now numpy copies; string buffers are shared with the frame
        if len(frame):
            if not _in_key_order(frame, us["event_time"]):  # ingest writes sorted parts; only appended parts can interleave
                frame = frame.sort_values(["event_time", "source", "source_seq"], kind="mergesort", ignore_index=True)
                us = {c: _us(frame[c]) for c in TIME_COLUMNS}
            ev = us["event_time"]
            vis_from = np.maximum.reduce([ev, us["available_ts"], us["valid_from"], us["knowledge_from"]])
            vis_to = np.minimum.reduce([us["valid_to"], us["knowledge_to"], _superseded_at_us(frame)])
        else:
            ev = vis_from = vis_to = np.empty(0, np.int64)
        # the cached frame is never handed out: as_of returns .loc copies
        nbytes += int(ev.nbytes) + int(vis_from.nbytes) + int(vis_to.nbytes)
        return _Slice(frame=frame, event_us=ev, visible_from_us=vis_from, visible_to_us=vis_to, nbytes=nbytes)


def _parts_in_key_order(parts: list[pd.DataFrame]) -> bool:
    """True iff the concatenation of ``parts`` (each already sorted by the output key) is sorted, i.e. every
    part's last (instrument_id, event_time, source, source_seq) is <= the next part's first one."""
    def key(df: pd.DataFrame, i: int) -> tuple[str, int, str, int]:
        r = df.iloc[i]
        return (str(r["instrument_id"]), int(r["event_time"].value), str(r["source"]), int(r["source_seq"]))
    return all(key(a, len(a) - 1) <= key(b, 0) for a, b in zip(parts, parts[1:]))


def _us(col: pd.Series) -> np.ndarray:
    return col.astype("datetime64[us, UTC]").astype("int64").to_numpy()


def _in_key_order(frame: pd.DataFrame, ev: np.ndarray) -> bool:
    """True iff rows are already sorted by (event_time, source, source_seq), i.e. a stable sort would be
    the identity. Only event_time ties are compared on the string key (byte-wise UTF-8 order, the order
    pandas uses for arrow-backed strings)."""
    if len(ev) < 2:
        return True
    d = np.diff(ev)
    if (d < 0).any():
        return False
    ties = np.flatnonzero(d == 0)
    if ties.size == 0:
        return True
    src = frame["source"].array
    a, b = src.take(ties), src.take(ties + 1)
    lt = np.asarray(a < b, dtype=bool)
    eq = np.asarray(a == b, dtype=bool)
    seq = frame["source_seq"].to_numpy(dtype="int64")
    return bool(np.all(lt | (eq & (seq[ties] <= seq[ties + 1]))))


def _compact_arrow_columns(df: pd.DataFrame) -> None:
    """Rebuild every arrow-backed column in place as one freshly allocated chunk: exact-size buffers,
    offset 0, validity bitmap only when nulls exist. Masking/slicing the cached slice can hand back a
    zero-copy view whose buffers (and bitmap presence) depend on rows *outside* the visible window;
    the values are equal either way, but the Arrow IPC/parquet bytes of equal as_of frames must not
    depend on the rest of the store (A4) or on cache state."""
    for c in df.columns:
        ext = df[c].array
        if not isinstance(ext, pd.arrays.ArrowExtensionArray):
            continue
        arr = pa.array(ext)
        chunks = arr.chunks if isinstance(arr, pa.ChunkedArray) else [arr]
        a = pa.concat_arrays(chunks) if chunks else pa.array([], type=arr.type)  # concat copies to exact size
        if a.null_count == 0 and a.buffers()[0] is not None:
            a = pa.Array.from_buffers(a.type, len(a), [None, *a.buffers()[1:]], null_count=0)
        df[c] = pd.array(a, dtype=ext.dtype)


def _types_mapper(t: pa.DataType) -> object | None:
    """Stable pandas dtypes: nullable ints, plain float64, arrow-backed ``string`` for text (one arrow
    buffer per column instead of one Python object per row), datetime64[us, UTC]."""
    if pa.types.is_integer(t):
        return pd.Int64Dtype() if t == pa.int64() else pd.Int32Dtype() if t == pa.int32() else None
    if pa.types.is_string(t) or pa.types.is_large_string(t):
        return pd.StringDtype("pyarrow")
    if pa.types.is_date32(t):
        return pd.ArrowDtype(pa.date32())  # one arrow buffer, not one datetime.date object per row
    return None


def _superseded_at_us(frame: pd.DataFrame) -> np.ndarray:
    """Logical end of each version's knowledge period: the earliest knowledge_from of any row that
    supersedes it (int64 us; FAR_FUTURE when never superseded).

    Used ONLY for the visibility mask. The as_of output keeps the stored knowledge_to: as of T a
    visible row's correction is by definition not yet known, so reporting its closing time would
    leak the future (caught by the A4 perturbation test)."""
    far = np.int64(FAR_FUTURE.value // 1000)
    out = np.full(len(frame), far, dtype=np.int64)
    if frame.empty or frame["supersedes_seq"].isna().all():
        return out
    corr = frame[frame["supersedes_seq"].notna()]
    closing = corr.groupby([corr["instrument_id"].astype(str), corr["source"].astype(str),
                            corr["supersedes_seq"].astype("int64")])["knowledge_from"].min()
    idx = pd.MultiIndex.from_arrays([frame["instrument_id"].astype(str), frame["source"].astype(str),
                                     frame["source_seq"].astype("int64")])
    close_at = closing.reindex(idx)
    has = close_at.notna().to_numpy()
    out[has] = close_at[has].astype("datetime64[us, UTC]").astype("int64").to_numpy()
    return out


__all__ = ["Store", "AppendOnlyViolation", "DuplicateKeyError", "FAR_FUTURE", "SUPERSEDES"]
