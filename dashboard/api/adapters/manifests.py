"""Snapshot manifests (``data/snapshots/<id>.json``): parsed once, kept compact.

The newest manifest is 84 MB (729k option contracts listed). It is parsed ONCE in a background thread at startup
and reduced to what the endpoints need (tables / rows / instruments / rows_by_instrument / series / files per
instrument-year, sources, quarantine, explained gaps, retention); the raw dict is dropped. Until that is done
``ready`` is False and the manifest-backed endpoints answer 503. Older manifests are parsed lazily (LRU of 3);
the per-snapshot list summaries are cached on disk under ``dashboard/var`` keyed by (name, size, mtime).

"Newest" = largest ``created_at`` (read from the first 4 KB of each file, so the list never parses 200 MB of JSON);
``Store.snapshots()`` orders by the same key.
"""
from __future__ import annotations

import gc
import json
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

_CREATED_RE = re.compile(r'"created_at"\s*:\s*"([^"]*)"')
_PART_RE = re.compile(r"^(?P<table>[^/]+)/(?P<pkey>instrument|series)=(?P<key>[^/]+)/year=(?P<year>\d{4})/")


@dataclass
class TableInfo:
    name: str
    rows: int
    files: int
    partitioning: str
    series: list[str] | None
    #: sorted instrument ids and their row counts (numpy keeps 729k entries small)
    instruments: np.ndarray
    rows_by_instrument: np.ndarray
    #: (partition key -> {year: files}) for instrument / series partitions
    files_by_key_year: dict[str, dict[int, int]] = field(default_factory=dict)

    def rows_of(self, inst: str) -> int | None:
        i = int(np.searchsorted(self.instruments, inst))
        if i < len(self.instruments) and self.instruments[i] == inst:
            return int(self.rows_by_instrument[i])
        return None

    def has(self, inst: str) -> bool:
        return self.rows_of(inst) is not None


@dataclass
class Compact:
    snapshot_id: str
    path: str
    size_bytes: int
    header: dict[str, Any]          # every scalar top-level key (created_at, code_sha, git_head, build_mode, ...)
    tables: dict[str, TableInfo]
    sources: dict[str, Any]
    quarantine: dict[str, Any]
    explained_gaps: list[dict[str, Any]]
    retention: dict[str, Any]
    n_files: int
    raw_files: dict[str, str]
    files_digest: dict[str, str] | None = None  # relpath -> sha256 (kept only for diff, lazily)

    def summary(self) -> dict[str, Any]:
        h = self.header
        return {"snapshot_id": self.snapshot_id, "created_at": h.get("created_at"), "code_sha": h.get("code_sha"),
                "git_head": h.get("git_head"), "build_mode": h.get("build_mode"), "cutoff_used": h.get("cutoff_used"),
                "rows_by_table": {t: ti.rows for t, ti in self.tables.items()}, "files": self.n_files,
                "size_bytes": self.size_bytes}


def rss_mb() -> tuple[float, float]:
    """(current VmRSS, peak VmHWM) of this process in MB (Linux /proc; 0 elsewhere)."""
    cur = peak = 0.0
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                cur = int(line.split()[1]) / 1024
            elif line.startswith("VmHWM:"):
                peak = int(line.split()[1]) / 1024
    except OSError:
        pass
    return round(cur, 1), round(peak, 1)


def created_at_of(path: Path) -> str | None:
    try:
        with path.open("rb") as fh:
            head = fh.read(4096).decode("utf-8", "replace")
    except OSError:
        return None
    m = _CREATED_RE.search(head)
    return m.group(1) if m else None


def manifest_files(snapshots: Path) -> list[Path]:
    """Manifests (not ``*.recon.json``) whose stem is a 64-hex id, oldest first by created_at."""
    if not snapshots.is_dir():
        return []
    out = []
    for p in snapshots.glob("*.json"):
        if p.name.endswith(".recon.json") or not re.fullmatch(r"[0-9a-f]{64}", p.stem):
            continue
        out.append((created_at_of(p) or "", p.name, p))
    return [p for _, _, p in sorted(out)]


def compact_from_dict(m: dict[str, Any], path: Path, keep_files: bool = False) -> Compact:
    files: dict[str, str] = m.get("files") or {}
    by_table_key_year: dict[str, dict[str, dict[int, int]]] = {}
    for rel in files:
        mm = _PART_RE.match(rel)
        if not mm:
            continue
        d = by_table_key_year.setdefault(mm["table"], {}).setdefault(mm["key"], {})
        y = int(mm["year"])
        d[y] = d.get(y, 0) + 1
    tables: dict[str, TableInfo] = {}
    for name, t in (m.get("tables") or {}).items():
        rbi: dict[str, int] = t.get("rows_by_instrument") or {}
        insts = sorted(rbi) if rbi else sorted(t.get("instruments") or [])
        tables[name] = TableInfo(
            name=name, rows=int(t.get("rows", 0)), files=int(t.get("files", 0)),
            partitioning=str(t.get("partitioning", "instrument")), series=t.get("series"),
            instruments=np.array(insts, dtype=object),
            rows_by_instrument=np.array([int(rbi.get(i, 0)) for i in insts], dtype=np.int64),
            files_by_key_year=by_table_key_year.get(name, {}),
        )
    header = {k: v for k, v in m.items() if not isinstance(v, (dict, list))}
    return Compact(
        snapshot_id=str(m.get("snapshot_id", path.stem)), path=str(path), size_bytes=path.stat().st_size,
        header=header, tables=tables, sources=m.get("sources") or {}, quarantine=m.get("quarantine") or {},
        explained_gaps=list(m.get("explained_gaps") or []), retention=m.get("retention") or {},
        n_files=len(files), raw_files=m.get("raw_files") or {}, files_digest=dict(files) if keep_files else None,
    )


class ManifestService:
    def __init__(self, snapshots: Path, var: Path) -> None:
        self.snapshots = snapshots
        self.var = var
        self.ready = False
        self.error: str | None = None
        self.current: Compact | None = None
        self.parse_seconds: float | None = None
        self.parse_rss_mb: dict[str, float] | None = None
        self._lock = threading.RLock()
        self._lru: OrderedDict[str, Compact] = OrderedDict()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------------ startup
    def start(self) -> None:
        self._thread = threading.Thread(target=self.load, name="manifest-loader", daemon=True)
        self._thread.start()

    def wait(self, timeout: float | None = None) -> bool:
        if self._thread is not None:
            self._thread.join(timeout)
        return self.ready

    def load(self) -> None:
        try:
            files = manifest_files(self.snapshots)
            if not files:
                raise FileNotFoundError(f"no snapshot manifest in {self.snapshots}")
            newest = files[-1]
            t0 = time.perf_counter()
            rss0, peak0 = rss_mb()
            m = json.loads(newest.read_text())
            comp = compact_from_dict(m, newest)
            del m
            gc.collect()
            rss1, peak1 = rss_mb()
            with self._lock:
                self.current = comp
                self.parse_seconds = round(time.perf_counter() - t0, 3)
                self.parse_rss_mb = {"before": rss0, "after": rss1, "peak_before": peak0, "peak_after": peak1}
                self.ready = True
        except Exception as e:  # surfaced through /api/health and the 503 body
            self.error = f"{type(e).__name__}: {e}"

    # ------------------------------------------------------------------ lookups
    def ids(self) -> list[str]:
        return [p.stem for p in manifest_files(self.snapshots)]

    def path_of(self, snapshot_id: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{64}", snapshot_id):
            raise KeyError(snapshot_id)
        p = self.snapshots / f"{snapshot_id}.json"
        if not p.is_file():
            raise KeyError(snapshot_id)
        return p

    def get(self, snapshot_id: str, keep_files: bool = False) -> Compact:
        cur = self.current
        if cur is not None and cur.snapshot_id == snapshot_id and (not keep_files or cur.files_digest is not None):
            return cur
        with self._lock:
            c = self._lru.get(snapshot_id)
            if c is not None and (not keep_files or c.files_digest is not None):
                self._lru.move_to_end(snapshot_id)
                return c
        p = self.path_of(snapshot_id)
        c = compact_from_dict(json.loads(p.read_text()), p, keep_files=keep_files)
        with self._lock:
            self._lru[snapshot_id] = c
            while len(self._lru) > 3:
                self._lru.popitem(last=False)
        return c

    def summaries(self) -> list[dict[str, Any]]:
        """Per-snapshot list summaries, oldest first; disk-cached by (name, size, mtime)."""
        cache_path = self.var / "manifest_summaries.json"
        try:
            cache = json.loads(cache_path.read_text())
        except (OSError, json.JSONDecodeError):
            cache = {}
        out, dirty = [], False
        for p in manifest_files(self.snapshots):
            st = p.stat()
            key = f"{p.name}|{st.st_size}|{int(st.st_mtime)}"
            hit = cache.get(key)
            if hit is None:
                if self.current is not None and self.current.snapshot_id == p.stem:
                    hit = self.current.summary()
                else:
                    hit = compact_from_dict(json.loads(p.read_text()), p).summary()
                cache[key] = hit
                dirty = True
            out.append(hit)
        if dirty:
            try:
                self.var.mkdir(parents=True, exist_ok=True)
                cache_path.write_text(json.dumps(cache))
            except OSError:
                pass
        return out
