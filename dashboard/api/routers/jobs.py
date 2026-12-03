"""Jobs: subprocess jobs (engine runs) with log tails and SSE (DESIGN §4 Jobs)."""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, Request
from sse_starlette.sse import EventSourceResponse

from dashboard.api.jobs import TERMINAL
from dashboard.api.models import JobDetail, JobInfo, OkResult
from dashboard.api.services import Services, svc

router = APIRouter(prefix="/api/jobs", tags=["jobs"])
SSE = {200: {"content": {"text/event-stream": {}}, "description": "Server-sent events: log | state"}}


def job_info(j: dict[str, Any]) -> dict[str, Any]:
    return {"job_id": j["job_id"], "kind": j["kind"], "state": j["state"], "started_at": j.get("started_at"),
            "finished_at": j.get("finished_at"), "ref": j.get("ref"), "returncode": j.get("returncode")}


@router.get("", response_model=list[JobInfo])
def jobs(s: Services = Depends(svc)) -> list[dict[str, Any]]:
    return [job_info(j) for j in s.registry.list_jobs()]


@router.get("/{job_id}", response_model=JobDetail)
def job(job_id: str, s: Services = Depends(svc)) -> dict[str, Any]:
    j = s.registry.get_job(job_id)
    if j is None:
        raise KeyError(job_id)
    return {**job_info(j), "log_tail": s.jobs.tail(job_id), "argv": j.get("argv")}


@router.post("/{job_id}/cancel", response_model=OkResult)
def cancel(job_id: str, s: Services = Depends(svc)) -> dict[str, Any]:
    return {"ok": s.jobs.cancel(job_id)}


@router.get("/{job_id}/stream", responses=SSE)
async def stream(job_id: str, request: Request, s: Services = Depends(svc)) -> EventSourceResponse:
    path = s.jobs.log_path(job_id)

    async def gen():
        pos, last_state, buf = 0, None, ""
        while True:
            if await request.is_disconnected():
                break
            j = s.registry.get_job(job_id) or {}
            if j.get("state") != last_state:
                last_state = j.get("state")
                yield {"event": "state", "data": str(last_state)}
            try:
                with path.open("rb") as fh:
                    fh.seek(pos)
                    chunk = fh.read()
                    pos = fh.tell()
            except OSError:
                chunk = b""
            if chunk:
                buf += chunk.decode("utf-8", "replace")
                *lines, buf = buf.split("\n")
                for line in lines:
                    yield {"event": "log", "data": line}
            elif last_state in TERMINAL:
                if buf:
                    yield {"event": "log", "data": buf}
                break
            await asyncio.sleep(0.5)

    return EventSourceResponse(gen(), ping=15)
