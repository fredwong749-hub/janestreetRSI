"""Process-wide service container (one per app) and the API error type."""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from fastapi import Request

from dashboard.api.adapters.gates import GatesService
from dashboard.api.adapters.knowledge import KnowledgeService
from dashboard.api.adapters.ledger import LedgerService
from dashboard.api.adapters.manifests import ManifestService
from dashboard.api.adapters.oms import OmsService
from dashboard.api.adapters.quarantine import QuarantineService
from dashboard.api.adapters.runs import RunsService
from dashboard.api.adapters.store import StoreService
from dashboard.api.jobs import JobRunner
from dashboard.api.registry import Registry
from dashboard.api.settings import Settings


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


@dataclass
class Services:
    settings: Settings
    manifests: ManifestService
    store: StoreService
    quarantine: QuarantineService
    ledger: LedgerService
    gates: GatesService
    knowledge: KnowledgeService
    registry: Registry
    jobs: JobRunner
    runs: RunsService
    oms: OmsService
    started: float = field(default_factory=time.time)

    @classmethod
    def build(cls, s: Settings) -> Services:
        s.var.mkdir(parents=True, exist_ok=True)
        manifests = ManifestService(s.snapshots, s.var)
        reg = Registry(s.registry_db)
        jobs = JobRunner(reg, s.var, max_concurrent=int(os.environ.get("DASH_MAX_JOBS", "2")))
        return cls(
            settings=s, manifests=manifests,
            store=StoreService(s.canonical, s.snapshots, s.store_cache_mb),
            quarantine=QuarantineService(s.quarantine_file), ledger=LedgerService(s.ledger_path),
            gates=GatesService(s.gates_dir), knowledge=KnowledgeService(s.repo, s.catalog),
            registry=reg, jobs=jobs, runs=RunsService(s, reg, jobs, manifests), oms=OmsService(s.repo, s.var, s.catalog),
        )

    def need_manifest(self):  # -> Compact
        m = self.manifests
        if not m.ready or m.current is None:
            msg = m.error or "snapshot manifest is still being parsed (background thread); retry shortly"
            raise ApiError(503, "manifest_not_ready" if not m.error else "manifest_error", msg)
        return m.current


def svc(request: Request) -> Services:
    return request.app.state.svc
