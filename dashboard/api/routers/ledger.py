"""Ledger & audits: records, chain verification (DESIGN §4 Ledger / audits). Read-only."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from dashboard.api.models import LedgerRecord, LedgerVerify, Paged
from dashboard.api.services import Services, svc

router = APIRouter(prefix="/api/ledger", tags=["ledger"])


@router.get("", response_model=Paged[LedgerRecord])
def records(kind: str | None = None, family: str | None = None, trial_id: str | None = None,
            offset: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=5000), s: Services = Depends(svc)) -> dict[str, Any]:
    rows = s.ledger.query(kind, family, trial_id)
    return {"items": rows[offset: offset + limit], "total": len(rows), "offset": offset, "limit": limit}


@router.get("/verify", response_model=LedgerVerify)
def verify(s: Services = Depends(svc)) -> dict[str, Any]:
    return s.ledger.verify()


@router.get("/{seq}", response_model=LedgerRecord)
def record(seq: int, s: Services = Depends(svc)) -> dict[str, Any]:
    recs = s.ledger.records()
    if not 0 <= seq < len(recs):
        raise KeyError(f"ledger seq {seq}")
    return recs[seq]
