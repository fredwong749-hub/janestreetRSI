"""Backtest: engine / costs / risk, strategies, run registry, judge gate history (DESIGN §4 Backtest)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from dashboard.api.adapters.configs import config_file
from dashboard.api.adapters.engine import engine_info
from dashboard.api.models import (
    ConfigFile, EngineInfo, GateFile, GateItemSeries, Paged, PagedRows, RunCreate, RunCreated, RunDetail, RunPnl,
    RunSummary,
)
from dashboard.api.services import ApiError, Services, svc

router = APIRouter(prefix="/api/backtest", tags=["backtest"])


@router.get("/engine", response_model=EngineInfo)
def engine(s: Services = Depends(svc)) -> dict[str, Any]:
    return engine_info(s.settings.repo)


@router.get("/config", response_model=ConfigFile)
def config(path: str, s: Services = Depends(svc)) -> dict[str, Any]:
    return config_file(s.settings.repo, path)


@router.get("/runs", response_model=Paged[RunSummary])
def runs(strategy: str | None = None, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=1000),
         s: Services = Depends(svc)) -> dict[str, Any]:
    rows, total = s.registry.list_runs(strategy, offset, limit)
    return {"items": [s.runs.summary(r) for r in rows], "total": total, "offset": offset, "limit": limit}


@router.post("/runs", response_model=RunCreated, status_code=201)
def create_run(body: RunCreate, s: Services = Depends(svc)) -> dict[str, str]:
    if body.snapshot_id is not None:
        try:
            s.manifests.path_of(body.snapshot_id)
        except KeyError as e:
            raise ApiError(404, "unknown_snapshot", f"no manifest {body.snapshot_id!r}") from e
    return s.runs.create(body.strategy, body.config_path, body.seed, body.snapshot_id, origin="ui")


@router.get("/runs/{run_id}", response_model=RunDetail)
def run(run_id: str, s: Services = Depends(svc)) -> dict[str, Any]:
    return s.runs.detail(run_id)


@router.get("/runs/{run_id}/pnl", response_model=RunPnl)
def run_pnl(run_id: str, s: Services = Depends(svc)) -> dict[str, Any]:
    return s.runs.pnl(run_id)


def _artifact(name: str):
    def handler(run_id: str, offset: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=5000),
                instrument: str | None = None, s: Services = Depends(svc)) -> dict[str, Any]:
        return s.runs.artifact(run_id, name, offset, limit, instrument)

    handler.__name__ = f"run_{name}"
    return handler


for _name in ("fills", "orders", "positions", "settlements"):
    router.add_api_route(f"/runs/{{run_id}}/{_name}", _artifact(_name), methods=["GET"], response_model=PagedRows,
                         name=f"run_{_name}", summary=f"Paged {_name} of a run (engine artifact)")


@router.get("/gates", response_model=list[GateFile])
def gates(s: Services = Depends(svc)) -> list[dict[str, Any]]:
    return s.gates.files()


@router.get("/gates/items", response_model=GateItemSeries)
def gate_items(item: str, limit: int | None = Query(None, ge=1, le=1000), s: Services = Depends(svc)) -> dict[str, Any]:
    return {"item": item, "points": s.gates.item_series(item, limit)}


@router.get("/gates/{file}", response_model=dict[str, Any])
def gate(file: str, s: Services = Depends(svc)) -> dict[str, Any]:
    return s.gates.get(file)
