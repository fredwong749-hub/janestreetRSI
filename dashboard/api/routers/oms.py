"""Execution / OMS: lifecycle model, candidate contract, paper sessions with SSE (DESIGN §4 Execution / OMS)."""
from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from sse_starlette.sse import EventSourceResponse

from dashboard.api.adapters.oms import audit_rows, candidate_info, oms_model
from dashboard.api.models import (
    AuditVerify, CancelResult, OkResult, OmsCandidate, OmsModel, OrderCreate, OrderCreated, PagedRows, SessionCreate,
    SessionCreated, SessionInfo,
)
from dashboard.api.services import ApiError, Services, svc

router = APIRouter(prefix="/api/oms", tags=["oms"])
SSE = {200: {"content": {"text/event-stream": {}}, "description": "Server-sent events"}}


@router.get("/model", response_model=OmsModel)
def model(s: Services = Depends(svc)) -> dict[str, Any]:
    return oms_model(s.settings.repo)


@router.get("/candidate", response_model=OmsCandidate)
def candidate(s: Services = Depends(svc)) -> dict[str, Any]:
    return candidate_info(s.settings.repo, s.settings.catalog)


@router.post("/sessions", response_model=SessionCreated, status_code=201)
def create_session(body: SessionCreate | None = None, s: Services = Depends(svc)) -> dict[str, str]:
    body = body or SessionCreate()
    return {"session_id": s.oms.create(body.seed, body.ref_prices)}


@router.get("/sessions", response_model=list[SessionInfo])
def sessions(s: Services = Depends(svc)) -> list[dict[str, Any]]:
    return s.oms.list()


@router.get("/sessions/{sid}", response_model=SessionInfo)
def session(sid: str, s: Services = Depends(svc)) -> dict[str, Any]:
    return s.oms.info(sid)


def _live(s: Services, sid: str):
    try:
        return s.oms.get(sid)
    except KeyError:
        s.oms.audit_path(sid)  # 404 if it never existed
        raise ApiError(409, "session_archived", f"session {sid} is archived (server restarted); start a new one") from None


@router.post("/sessions/{sid}/orders", response_model=OrderCreated, status_code=201)
def submit(sid: str, body: OrderCreate, s: Services = Depends(svc)) -> dict[str, Any]:
    if body.type == "limit" and body.limit_price is None:
        raise ApiError(422, "validation_error", "limit orders need limit_price")
    if body.type == "market" and body.limit_price is not None:
        raise ApiError(422, "validation_error", "market orders must not carry limit_price")
    return _live(s, sid).submit(body.instrument, body.side, body.qty, body.type, body.limit_price, body.tag)


@router.post("/sessions/{sid}/orders/{oid}/cancel", response_model=CancelResult)
def cancel(sid: str, oid: str, s: Services = Depends(svc)) -> dict[str, Any]:
    return _live(s, sid).cancel(oid)


@router.post("/sessions/{sid}/kill", response_model=OkResult)
def kill(sid: str, s: Services = Depends(svc)) -> dict[str, Any]:
    return _live(s, sid).kill()


def _page(items: list[dict[str, Any]], offset: int, limit: int, columns: list[str]) -> dict[str, Any]:
    return {"items": items[offset: offset + limit], "total": len(items), "offset": offset, "limit": limit,
            "columns": [{"name": c, "dtype": "object"} for c in columns]}


@router.get("/sessions/{sid}/orders", response_model=PagedRows)
def orders(sid: str, offset: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=5000), s: Services = Depends(svc)) -> dict[str, Any]:
    sess = _live(s, sid)
    with sess.lock:
        rows = [dict(r) for r in sess.orders.values()]
    cols = ["order_id", "instrument", "side", "qty", "type", "limit_price", "tag", "accepted", "status", "filled_qty",
            "avg_px", "submitted_at"]
    return _page(rows, offset, limit, cols)


@router.get("/sessions/{sid}/fills", response_model=PagedRows)
def fills(sid: str, offset: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=5000), s: Services = Depends(svc)) -> dict[str, Any]:
    sess = _live(s, sid)
    with sess.lock:
        rows = [dict(r) for r in sess.fills]
    return _page(rows, offset, limit, ["order_id", "instrument", "side", "qty", "price", "ts"])


@router.get("/sessions/{sid}/audit", response_model=PagedRows)
def audit(sid: str, offset: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=5000), s: Services = Depends(svc)) -> dict[str, Any]:
    rows = audit_rows(s.oms.audit_path(sid))
    return _page(rows, offset, limit, ["seq", "ts_ns", "kind", "payload", "prev_hash", "hash"])


@router.get("/sessions/{sid}/audit/verify", response_model=AuditVerify)
def verify(sid: str, s: Services = Depends(svc)) -> dict[str, Any]:
    return s.oms.verify(sid)


@router.get("/sessions/{sid}/stream", responses=SSE)
async def stream(sid: str, request: Request, since: int = 0, s: Services = Depends(svc)) -> EventSourceResponse:
    sess = _live(s, sid)

    async def gen():
        cur = max(0, since)
        while True:
            if await request.is_disconnected():
                break
            evs = sess.events[cur:]
            for e in evs:
                yield {"event": e["type"], "id": str(e["n"]), "data": json.dumps(e["data"], default=str)}
            cur += len(evs)
            await asyncio.sleep(0.25)

    return EventSourceResponse(gen(), ping=15)
