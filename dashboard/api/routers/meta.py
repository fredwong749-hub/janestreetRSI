"""Meta: health (DESIGN §4 Meta). The OpenAPI schema is FastAPI's default ``/openapi.json``."""
from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from dashboard.api.models import Health
from dashboard.api.services import Services, svc

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/health", response_model=Health)
def health(s: Services = Depends(svc)) -> dict[str, Any]:
    m = s.manifests
    return {"ok": m.error is None, "snapshot_id": m.current.snapshot_id if m.current else None,
            "store_root": str(s.settings.canonical), "uptime_s": round(time.time() - s.started, 1),
            "manifest_ready": m.ready}


@router.get("/openapi.json", include_in_schema=False)
def openapi_alias(request: Request) -> JSONResponse:
    """``/api/openapi.json``: the same schema as FastAPI's ``/openapi.json``."""
    return JSONResponse(request.app.openapi())
