"""The committed OpenAPI schema is current; DESIGN §4 paths exist; src/ never imports dashboard/."""
from __future__ import annotations

import re

from dashboard.api.export_openapi import render
from dashboard.api.main import openapi_path
from dashboard.api.settings import REPO_DEFAULT

DESIGN_PATHS = [
    ("get", "/api/overview"), ("get", "/api/data/tables"), ("get", "/api/data/tables/{name}"),
    ("get", "/api/data/tables/{name}/instruments"), ("get", "/api/data/tables/{name}/coverage"),
    ("post", "/api/data/tables/{name}/as_of"), ("get", "/api/data/sources"), ("get", "/api/data/snapshots"),
    ("get", "/api/data/snapshots/{snapshot_id}"), ("get", "/api/data/snapshots/diff"), ("get", "/api/data/raw"),
    ("get", "/api/etl/pipeline"), ("get", "/api/etl/quarantine/summary"), ("get", "/api/etl/quarantine/rows"),
    ("get", "/api/etl/gaps"), ("get", "/api/etl/recon"), ("get", "/api/etl/builds"),
    ("get", "/api/research/hypotheses"), ("get", "/api/research/hypotheses/{hid}"), ("get", "/api/research/heatmap"),
    ("get", "/api/research/ranking"), ("get", "/api/research/features"), ("get", "/api/research/ml"),
    ("get", "/api/research/sweeps"), ("get", "/api/research/md"), ("get", "/api/research/volagent"),
    ("get", "/api/backtest/engine"), ("get", "/api/backtest/config"), ("get", "/api/backtest/runs"),
    ("post", "/api/backtest/runs"), ("get", "/api/backtest/runs/{run_id}"), ("get", "/api/backtest/runs/{run_id}/pnl"),
    ("get", "/api/backtest/runs/{run_id}/fills"), ("get", "/api/backtest/runs/{run_id}/orders"),
    ("get", "/api/backtest/runs/{run_id}/positions"), ("get", "/api/backtest/runs/{run_id}/settlements"),
    ("get", "/api/backtest/gates"), ("get", "/api/backtest/gates/{file}"), ("get", "/api/backtest/gates/items"),
    ("get", "/api/oms/model"), ("get", "/api/oms/candidate"), ("post", "/api/oms/sessions"), ("get", "/api/oms/sessions"),
    ("get", "/api/oms/sessions/{sid}"), ("post", "/api/oms/sessions/{sid}/orders"),
    ("post", "/api/oms/sessions/{sid}/orders/{oid}/cancel"), ("post", "/api/oms/sessions/{sid}/kill"),
    ("get", "/api/oms/sessions/{sid}/orders"), ("get", "/api/oms/sessions/{sid}/fills"),
    ("get", "/api/oms/sessions/{sid}/audit"), ("get", "/api/oms/sessions/{sid}/audit/verify"),
    ("get", "/api/oms/sessions/{sid}/stream"), ("get", "/api/pnl/runs"), ("get", "/api/pnl/judge"),
    ("get", "/api/ledger"), ("get", "/api/ledger/verify"), ("get", "/api/ledger/{seq}"),
    ("get", "/api/jobs"), ("get", "/api/jobs/{job_id}"), ("get", "/api/jobs/{job_id}/stream"),
    ("post", "/api/jobs/{job_id}/cancel"), ("get", "/api/health"),
]


def test_openapi_committed_and_current():
    p = openapi_path()
    assert p.is_file(), "run: uv run python -m dashboard.api.export_openapi"
    assert p.read_text() == render(), "dashboard/api/openapi.json is stale: uv run python -m dashboard.api.export_openapi"


def test_every_design_path_is_in_the_schema():
    import json

    paths = json.loads(render())["paths"]
    missing = [(m, p) for m, p in DESIGN_PATHS if p not in paths or m not in paths[p]]
    assert not missing, missing


def test_error_shape_documented():
    import json

    schemas = json.loads(render())["components"]["schemas"]
    assert set(schemas["ErrorResponse"]["properties"]) == {"error"}
    assert set(schemas["ErrorBody"]["properties"]) == {"code", "message"}


def test_src_never_imports_dashboard():
    pat = re.compile(r"^\s*(from|import)\s+dashboard\b", re.M)
    hits = [p.relative_to(REPO_DEFAULT).as_posix() for p in (REPO_DEFAULT / "src").rglob("*.py") if pat.search(p.read_text())]
    assert not hits, hits


def test_dashboard_never_reads_canonical_parquet_directly():
    """DESIGN §1.1: fact rows only via Store.as_of; no parquet reader is pointed at data/canonical."""
    bad = []
    for p in (REPO_DEFAULT / "dashboard" / "api").rglob("*.py"):
        txt = p.read_text()
        if "canonical" in txt and re.search(r"(pq\.read_table|read_parquet|ds\.dataset)\([^)]*canonical", txt):
            bad.append(p.name)
    assert not bad, bad
