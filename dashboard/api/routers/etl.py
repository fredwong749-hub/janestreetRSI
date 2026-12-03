"""ETL: stage DAG, quarantine explorer, explained gaps, recon report, build history (DESIGN §4 ETL)."""
from __future__ import annotations

import json
import re
from typing import Any

import yaml
from fastapi import APIRouter, Depends, Query

from dashboard.api.adapters.gates import hms_to_s
from dashboard.api.adapters.quarantine import rules_for
from dashboard.api.adapters.recon import read_recon
from dashboard.api.models import Build, Gap, Paged, PagedRows, Pipeline, QuarantineSummary, Recon
from dashboard.api.services import ApiError, Services, svc

router = APIRouter(prefix="/api/etl", tags=["etl"])


@router.get("/pipeline", response_model=Pipeline)
def pipeline(s: Services = Depends(svc)) -> dict[str, Any]:
    cat = yaml.safe_load((s.settings.catalog / "pipeline.yaml").read_text())
    comp = s.manifests.current
    srcs = []
    for name, reader in sorted((cat.get("readers") or {}).items()):
        e = (comp.sources.get(name) if comp else None) or {}
        srcs.append({"name": name, "reader": reader, "table": e.get("table", ""), "rows": int(e.get("rows", 0))})
    return {"stages": cat["stages"], "edges": cat["edges"], "sources": srcs}


@router.get("/quarantine/summary", response_model=QuarantineSummary)
def quarantine_summary(s: Services = Depends(svc)) -> dict[str, Any]:
    comp = s.need_manifest()
    q = comp.quarantine or {}
    by = q.get("by_source") or {}
    flat = [{"source": src, "reason": r, "rows": int(n)} for src, rs in sorted(by.items()) for r, n in sorted(rs.items())]
    return {"rows": int(q.get("rows", 0)), "rows_salvaged": int(q.get("rows_salvaged_as_no_trade", 0)),
            "by_source": flat, "rules": rules_for(by)}


@router.get("/quarantine/rows", response_model=PagedRows)
def quarantine_rows(source: str | None = None, reason: str | None = None, table: str | None = None,
                    offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=2000),
                    s: Services = Depends(svc)) -> dict[str, Any]:
    if not s.quarantine.exists():
        raise ApiError(404, "no_quarantine", f"{s.settings.quarantine_file} not found")
    return s.quarantine.rows(source, reason, table, offset, limit)


@router.get("/gaps", response_model=Paged[Gap])
def gaps(instrument: str | None = None, kind: str | None = None, offset: int = Query(0, ge=0),
         limit: int = Query(100, ge=1, le=5000), s: Services = Depends(svc)) -> dict[str, Any]:
    comp = s.need_manifest()
    rows = comp.explained_gaps
    if instrument:
        rows = [g for g in rows if g.get("instrument") == instrument]
    if kind:
        rows = [g for g in rows if g.get("kind") == kind]
    page = rows[offset: offset + limit]
    items = [{"instrument": str(g.get("instrument", "")), "date": str(g.get("date", "")), "kind": str(g.get("kind", "")),
              "reason": str(g.get("reason", "")), "source": str(g.get("source", "")),
              "booked_to_trade_date": g.get("booked_to_trade_date"), "notes": g.get("notes")} for g in page]
    return {"items": items, "total": len(rows), "offset": offset, "limit": limit}


@router.get("/recon", response_model=Recon)
def recon(s: Services = Depends(svc)) -> dict[str, Any]:
    comp = s.need_manifest()
    return read_recon(s.settings.snapshots, comp.snapshot_id)


_ADOPT_RE = re.compile(r"(\d+:\d{2}(?::\d{2})?) wall, ([\d.]+) GB peak RSS")
_SID_RE = re.compile(r"snapshot ([0-9a-f]{12,64})")


@router.get("/builds", response_model=list[Build])
def builds(s: Services = Depends(svc)) -> list[dict[str, Any]]:
    """Canonical rebuilds: wall / peak RSS from ledger ``adopt`` payloads (INFRA-A) and from gate rebuild logs."""
    out = []
    for r in s.ledger.records():
        if r.get("kind") != "adopt" or not str(r.get("family", "")).startswith("INFRA-A"):
            continue
        txt = json.dumps(r.get("payload", {}), ensure_ascii=False)
        m = _ADOPT_RE.search(txt)
        sid = _SID_RE.search(txt)
        if not m and not sid:
            continue
        out.append({"ts": r["ts"], "snapshot_id": sid.group(1) if sid else None, "trigger": f"adopt {r.get('trial_id', '')}",
                    "wall_s": hms_to_s(m.group(1)) if m else None, "peak_rss_gb": float(m.group(2)) if m else None,
                    "source": "ledger", "ref": f"TRIAL_LEDGER.jsonl seq {r['seq']}"})
    out.extend(s.gates.rebuild_logs())
    out.sort(key=lambda x: x["ts"])
    return out
