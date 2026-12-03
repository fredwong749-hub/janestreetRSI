"""Warehouse: tables, instruments, coverage, as-of query, sources, snapshots, raw receipt (DESIGN §4 Warehouse)."""
from __future__ import annotations

import json
from typing import Any

import numpy as np
from fastapi import APIRouter, Depends, Query

from dashboard.api.adapters.store import COVERAGE_MAX_ROWS, contract_columns
from dashboard.api.models import (
    AsOfRequest, AsOfResponse, Coverage, InstrumentRows, Paged, RawInfo, SnapshotDetail, SnapshotDiff, SnapshotSummary,
    SourceInfo, TableDetail, TableSummary,
)
from dashboard.api.services import ApiError, Services, svc

router = APIRouter(prefix="/api/data", tags=["warehouse"])

PIT_RULE = ("as_of(T) returns the rows with knowledge_from <= T < knowledge_to, valid_from <= T < valid_to, "
            "event_time <= T and available_ts <= T (closed-open on both axes, SQL:2011); knowledge_from = available_ts, "
            "valid_from = event_time, valid_to = knowledge_to = 2200-01-01 unless a correction (supersedes_seq) closes it "
            "(docs/infra/store.md 'Time semantics').")


def _table_sources(comp: Any, table: str) -> list[str]:
    out = []
    for name, s in comp.sources.items():
        if s.get("table") == table or table in (s.get("tables") or {}):
            out.append(name)
    return sorted(out)


def table_summary(comp: Any, name: str) -> dict[str, Any]:
    from src.data.schema import TABLES

    spec = TABLES[name]
    ti = comp.tables.get(name)
    return {
        "name": name, "description": spec.description, "rows": ti.rows if ti else 0,
        "instruments": int(len(ti.instruments)) if ti else 0, "files": ti.files if ti else 0,
        "partitioning": "series" if ti is not None and ti.partitioning == "series" else "instrument",
        "series": ti.series if ti is not None and ti.partitioning == "series" else None,
        "value_columns": [{"name": f.name, "dtype": str(f.type), "nullable": bool(f.nullable)} for f in spec.value_fields],
        "contract_columns": contract_columns(), "sources": _table_sources(comp, name),
    }


def _table(s: Services, name: str) -> Any:
    from src.data.schema import TABLES

    comp = s.need_manifest()
    if name not in TABLES:
        raise ApiError(404, "unknown_table", f"unknown table {name!r}")
    return comp


@router.get("/tables", response_model=list[TableSummary])
def tables(s: Services = Depends(svc)) -> list[dict[str, Any]]:
    from src.data.schema import TABLES

    comp = s.need_manifest()
    return [table_summary(comp, t) for t in sorted(TABLES) if t in comp.tables]


@router.get("/tables/{name}", response_model=TableDetail)
def table_detail(name: str, s: Services = Depends(svc)) -> dict[str, Any]:
    comp = _table(s, name)
    out = table_summary(comp, name)
    delay = []
    for src in out["sources"]:
        e = comp.sources[src]
        delay.append({"source": src, "kind": e.get("kind", "ASSUMED"), "seconds": e.get("delay_seconds"),
                      "assumed_delay_seconds": e.get("assumed_delay_seconds")})
    out.update(pit_rule=PIT_RULE, delay=delay)
    return out


@router.get("/tables/{name}/instruments", response_model=Paged[InstrumentRows])
def instruments(name: str, q: str | None = None, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=5000),
                s: Services = Depends(svc)) -> dict[str, Any]:
    comp = _table(s, name)
    ti = comp.tables.get(name)
    if ti is None:
        return {"items": [], "total": 0, "offset": offset, "limit": limit}
    idx = np.arange(len(ti.instruments))
    if q:
        ql = q.lower()
        idx = np.array([i for i, x in enumerate(ti.instruments) if ql in x.lower()], dtype=np.int64)
    page = idx[offset: offset + limit]
    items = [{"instrument_id": str(ti.instruments[i]), "rows": int(ti.rows_by_instrument[i])} for i in page]
    return {"items": items, "total": int(len(idx)), "offset": offset, "limit": limit}


@router.get("/tables/{name}/coverage", response_model=Coverage)
def coverage(name: str, instrument: str, s: Services = Depends(svc)) -> dict[str, Any]:
    """Years from the manifest's file list (files per year of the instrument's partition); rows per year through
    ``Store.as_of`` for instruments up to 2,000,000 rows (else null)."""
    from src.data.schema import partition_key

    comp = _table(s, name)
    ti = comp.tables.get(name)
    n = ti.rows_of(instrument) if ti else None
    if n is None:
        raise ApiError(404, "unknown_instrument", f"{instrument!r} is not in {name} (manifest {comp.snapshot_id[:12]})")
    _, key = partition_key(name, instrument)
    files = ti.files_by_key_year.get(key, {})
    rows_by_year: dict[int, int] = {}
    rows_source = "manifest files only (instrument above the Store coverage cap)"
    if n <= COVERAGE_MAX_ROWS and s.store.available():
        rows_by_year = {r["year"]: r["rows"] for r in s.store.coverage_rows(name, instrument)}
        rows_source = "Store.as_of"
    years = sorted(set(files) | set(rows_by_year))
    return {"instrument_id": instrument, "rows_source": rows_source,
            "years": [{"year": y, "rows": rows_by_year.get(y) if rows_source == "Store.as_of" else None,
                       "files": files.get(y)} for y in years]}


@router.post("/tables/{name}/as_of", response_model=AsOfResponse)
def as_of(name: str, body: AsOfRequest, s: Services = Depends(svc)) -> dict[str, Any]:
    comp = _table(s, name)
    ti = comp.tables.get(name)
    unknown = [i for i in body.instruments if ti is None or not ti.has(i)]
    if unknown:
        raise ApiError(404, "unknown_instrument", f"not in {name} per the manifest: {unknown[:5]}")
    if not s.store.available():
        raise ApiError(503, "store_unavailable", f"canonical root {s.settings.canonical} has no tables")
    try:
        return s.store.as_of(name, body.as_of, body.instruments, body.fields, body.limit or 1000, body.start, body.end)
    except KeyError as e:
        raise ApiError(400, "bad_fields", str(e)) from e
    except (ValueError, TypeError) as e:
        raise ApiError(400, "bad_request", str(e)) from e


@router.get("/sources", response_model=list[SourceInfo])
def sources(s: Services = Depends(svc)) -> list[dict[str, Any]]:
    comp = s.need_manifest()
    out = []
    for name, e in sorted(comp.sources.items()):
        tbls = e.get("tables")
        out.append({"name": name, "kind": e.get("kind", ""), "table": e.get("table", ""),
                    "tables": sorted(tbls) if isinstance(tbls, dict) else tbls, "rows": int(e.get("rows", 0)),
                    "raw_files": str(e.get("raw_files", "")), "note": str(e.get("note", "")),
                    "delay_seconds": e.get("delay_seconds"), "assumed_delay_seconds": e.get("assumed_delay_seconds")})
    return out


@router.get("/snapshots", response_model=list[SnapshotSummary])
def snapshots(s: Services = Depends(svc)) -> list[dict[str, Any]]:
    """Every manifest in the snapshots dir, oldest first (by created_at, the order of Store.snapshots())."""
    return s.manifests.summaries()


@router.get("/snapshots/diff", response_model=SnapshotDiff)
def snapshot_diff(a: str, b: str, s: Services = Depends(svc)) -> dict[str, Any]:
    ca, cb = s.manifests.get(a, keep_files=True), s.manifests.get(b, keep_files=True)
    out = []
    for t in sorted(set(ca.tables) | set(cb.tables)):
        ta, tb = ca.tables.get(t), cb.tables.get(t)
        ia = ta.instruments if ta is not None else np.array([], dtype=object)
        ib = tb.instruments if tb is not None else np.array([], dtype=object)
        sa, sb = set(ia.tolist()), set(ib.tolist())
        out.append({"name": t, "rows_a": ta.rows if ta else None, "rows_b": tb.rows if tb else None,
                    "instruments_added": len(sb - sa), "instruments_removed": len(sa - sb)})
    fa, fb = ca.files_digest or {}, cb.files_digest or {}
    changed = sum(1 for k in set(fa) | set(fb) if fa.get(k) != fb.get(k))
    return {"tables": out, "files_changed": changed}


@router.get("/snapshots/{snapshot_id}", response_model=SnapshotDetail)
def snapshot(snapshot_id: str, s: Services = Depends(svc)) -> dict[str, Any]:
    c = s.manifests.get(snapshot_id)
    out = c.summary()
    q = c.quarantine or {}
    out.update(quarantine={"rows": int(q.get("rows", 0)), "by_source": q.get("by_source") or {}},
               explained_gaps=len(c.explained_gaps), sources=sorted(c.sources))
    return out


@router.get("/raw", response_model=RawInfo)
def raw(s: Services = Depends(svc)) -> dict[str, Any]:
    root = s.settings.raw_root
    p = root / "CUTOFF.json"
    if not p.is_file():
        raise ApiError(404, "no_cutoff", f"{p} not found")
    d = json.loads(p.read_text())
    srcs = d.get("sources") or {}
    items = [{"path": k, **{f: v.get(f) for f in ("sha256_full", "rows_kept", "rows_dropped", "public_file", "added")
                            if isinstance(v, dict)}} for k, v in sorted(srcs.items())] if isinstance(srcs, dict) else []
    sums = root / "SHA256SUMS"
    n = sum(1 for line in sums.read_text().splitlines() if line.strip()) if sums.is_file() else 0
    return {"cutoff_utc": d.get("cutoff_utc"), "generated_at": d.get("generated_at"), "sources": items,
            "sha256sums_lines": n, "notes": [str(x) for x in d.get("notes") or []]}
