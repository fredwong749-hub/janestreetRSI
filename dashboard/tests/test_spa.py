"""The built SPA is served at / with client-side routing (DESIGN §5); /api stays JSON."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dashboard.api.main import create_app
from dashboard.api.spa import IMMUTABLE, NO_CACHE, mount_spa
from dashboard.api.settings import Settings

INDEX = "<!doctype html><div id=root></div>"


def _dist(tmp: Path) -> Path:
    d = tmp / "dist"
    (d / "assets").mkdir(parents=True)
    (d / "index.html").write_text(INDEX)
    (d / "assets" / "index-abc123.js").write_text("console.log(1)")
    return d


@pytest.fixture()
def spa(settings: Settings, tmp_path: Path):
    """The real app (routes + error handlers, fake data root) with a fake build mounted instead of any real one."""
    app = create_app(settings)
    app.router.routes[:] = [r for r in app.router.routes if getattr(r, "name", "") != "web"]
    assert mount_spa(app, _dist(tmp_path))
    with TestClient(app) as c:
        yield c


def test_spa_root_deep_links_and_assets(spa: TestClient) -> None:
    c = spa
    for path in ("/", "/research/F3-000012", "/backtest/runs/20261115T160439-toy_fixed-s1-e528", "/data/tables/options_eod"):
        r = c.get(path)
        assert r.status_code == 200, path
        assert r.text == INDEX and r.headers["content-type"].startswith("text/html")
        assert r.headers["cache-control"] == NO_CACHE
    a = c.get("/assets/index-abc123.js")
    assert a.status_code == 200 and a.headers["cache-control"] == IMMUTABLE
    assert c.get("/assets/missing-000.js").status_code == 404  # a missing asset is not an app route


def test_spa_does_not_swallow_api_404s(spa: TestClient) -> None:
    c = spa
    for path in ("/api/no-such-endpoint", "/api"):
        r = c.get(path)
        assert r.status_code == 404, path
        assert set(r.json()["error"]) == {"code", "message"}
    assert c.get("/api/health").json()["ok"] is True  # API routes win over the mount


def test_no_build_no_mount(tmp_path: Path) -> None:
    app = FastAPI()
    assert mount_spa(app, tmp_path / "missing") is False
    assert not any(getattr(r, "name", "") == "web" for r in app.routes)
