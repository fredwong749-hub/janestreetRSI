"""The one access layer to canonical facts: a process-wide ``src.data.store.Store``.

DESIGN §1.1: the backend never opens ``data/canonical`` parquet itself. Fact rows come only from
``Store.as_of``; instrument lists come from the snapshot manifest (``ManifestService``), not from the filesystem.
"""
from __future__ import annotations

import math
import threading
import time
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import numpy as np
import pandas as pd

from src.data.schema import CONTRACT_COLUMNS, TABLES

MAX_INSTRUMENTS = 20
MAX_LIMIT = 5000
#: coverage rows per year are counted through Store.as_of only for instruments up to this many rows
COVERAGE_MAX_ROWS = 2_000_000
#: far after every fact's knowledge_from (all canonical knowledge/valid periods end at FAR_FUTURE = 2200-01-01)
AS_OF_ALL = "2199-12-31T00:00:00Z"


def json_value(v: Any) -> Any:
    """A pandas / numpy / arrow scalar as a JSON-safe value (timestamps ISO-8601 UTC, NaN/NA -> null)."""
    if v is None:
        return None
    if isinstance(v, (pd.Timestamp, datetime)):
        if pd.isna(v):
            return None
        ts = pd.Timestamp(v)
        if ts.tzinfo is None:
            ts = ts.tz_localize("UTC")
        return ts.tz_convert("UTC").isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else f
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, (bytes, bytearray)):
        return v.hex()
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v


def frame_columns(df: pd.DataFrame) -> list[dict[str, str]]:
    return [{"name": str(c), "dtype": str(df[c].dtype)} for c in df.columns]


def frame_rows(df: pd.DataFrame) -> list[list[Any]]:
    cols = [df[c].tolist() for c in df.columns]
    return [[json_value(v) for v in row] for row in zip(*cols)] if cols else []


class StoreService:
    def __init__(self, root: Any, snapshots: Any, cache_mb: float) -> None:
        self.root = root
        self.snapshots_dir = snapshots
        self.cache_mb = cache_mb
        self._store = None
        self._lock = threading.Lock()
        self._coverage: dict[tuple[str, str], list[dict[str, int]]] = {}

    @property
    def store(self) -> Any:
        if self._store is None:
            with self._lock:
                if self._store is None:
                    from src.data.store import Store

                    self._store = Store(self.root, self.snapshots_dir, cache_mb=self.cache_mb)
        return self._store

    def available(self) -> bool:
        try:
            return self.store is not None
        except FileNotFoundError:
            return False

    def as_of(self, table: str, as_of: str, instruments: list[str], fields: list[str] | None,
              limit: int, start: str | None, end: str | None) -> dict[str, Any]:
        """``Store.as_of(T, instruments, fields, table=)``, then an event_time window and a row cap.

        Without ``start`` the LAST ``limit`` rows are returned (the latest facts visible at T); with ``start`` the
        first ``limit`` rows from it."""
        spec = TABLES[table]
        if fields is not None:
            bad = [f for f in fields if f not in spec.value_columns]
            if bad:
                raise KeyError(f"unknown fields for {table}: {bad}")
        t0 = time.perf_counter()
        df = self.store.as_of(as_of, instruments, fields, table=table)
        if start is not None:
            df = df[df["event_time"] >= _ts(start)]
        if end is not None:
            df = df[df["event_time"] <= _ts(end)]
        total = len(df)
        truncated = total > limit
        if truncated:
            df = df.iloc[:limit] if start is not None else df.iloc[-limit:]
        elapsed = (time.perf_counter() - t0) * 1000
        return {"columns": frame_columns(df), "rows": frame_rows(df), "truncated": truncated,
                "elapsed_ms": round(elapsed, 1), "total_rows": total}

    def coverage_rows(self, table: str, instrument: str) -> list[dict[str, int]]:
        """Rows per event_time year of one instrument, counted from ``Store.as_of`` (contract columns only)."""
        key = (table, instrument)
        hit = self._coverage.get(key)
        if hit is None:
            df = self.store.as_of(AS_OF_ALL, [instrument], [], table=table)
            years = pd.DatetimeIndex(df["event_time"]).year
            vc = pd.Series(years).value_counts().sort_index()
            hit = [{"year": int(y), "rows": int(n)} for y, n in vc.items()]
            self._coverage[key] = hit
        return hit


def _ts(s: str) -> pd.Timestamp:
    t = pd.Timestamp(s)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def contract_columns() -> list[dict[str, str]]:
    from src.data.schema import CONTRACT_FIELDS

    return [{"name": f.name, "dtype": str(f.type)} for f in CONTRACT_FIELDS]


__all__ = ["StoreService", "json_value", "frame_columns", "frame_rows", "contract_columns", "CONTRACT_COLUMNS",
           "MAX_INSTRUMENTS", "MAX_LIMIT", "COVERAGE_MAX_ROWS"]
