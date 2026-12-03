"""System dashboard backend (DASH-API-001): ``uv run uvicorn dashboard.api.main:app --port 8765``.

Contract: research/2026-11-15-dashboard/DESIGN.md §4 (prefix ``/api``; errors ``{error: {code, message}}``); the
generated schema is committed as ``dashboard/api/openapi.json`` (``uv run python -m dashboard.api.export_openapi``).
When ``dashboard/web/dist`` exists it is served at ``/`` (``spa.py``: deep links fall back to ``index.html``).
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from dashboard.api.models import ErrorResponse
from dashboard.api.routers import backtest, data, etl, jobs, ledger, meta, oms, overview, pnl, research, rsi
from dashboard.api.services import ApiError, Services
from dashboard.api.settings import Settings
from dashboard.api.spa import mount_spa

API_VERSION = "1.0.0"


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def create_app(settings: Settings | None = None) -> FastAPI:
    s = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        services = Services.build(s)
        app.state.svc = services
        services.jobs.recover()
        if s.background_manifest:
            services.manifests.start()
        yield
        services.registry.close()

    responses = {k: {"model": ErrorResponse} for k in (400, 403, 404, 409, 422, 500, 503)}
    app = FastAPI(title="quant-vol-rsi system dashboard API", version=API_VERSION, lifespan=lifespan,
                  description="Read-mostly API over the player repo (Store.as_of, manifests, knowledge forest, ledger, "
                              "gates, engine runs, OMS paper sessions). All PnL is UNVALIDATED.", responses=responses)

    @app.exception_handler(ApiError)
    async def api_error(_: Request, e: ApiError) -> JSONResponse:
        return _err(e.status, e.code, e.message)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, e: StarletteHTTPException) -> JSONResponse:
        return _err(e.status_code, "http_" + str(e.status_code), str(e.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, e: RequestValidationError) -> JSONResponse:
        msg = "; ".join(f"{'.'.join(str(x) for x in err.get('loc', ()))}: {err.get('msg')}" for err in e.errors())
        return _err(422, "validation_error", msg)

    @app.exception_handler(KeyError)
    async def key_error(_: Request, e: KeyError) -> JSONResponse:
        return _err(404, "not_found", f"not found: {e.args[0] if e.args else e}")

    @app.exception_handler(PermissionError)
    async def perm_error(_: Request, e: PermissionError) -> JSONResponse:
        return _err(403, "forbidden", str(e))

    @app.exception_handler(FileNotFoundError)
    async def fnf_error(_: Request, e: FileNotFoundError) -> JSONResponse:
        return _err(404, "not_found", str(e))

    @app.exception_handler(ValueError)
    async def value_error(_: Request, e: ValueError) -> JSONResponse:
        return _err(400, "bad_request", str(e))

    for r in (overview, data, etl, research, backtest, oms, pnl, ledger, jobs, meta, rsi):
        app.include_router(r.router)

    # the built SPA (npm run build) at / with client-side routing; checked once at startup (restart after a build)
    mount_spa(app, s.repo / "dashboard" / "web" / "dist")
    return app


app = create_app()


def openapi_path() -> Path:
    return Path(__file__).resolve().parent / "openapi.json"
