"""GET /api/overview/agents: the Orca hub proxy (live agents only, 2 s cache, tolerant of the hub being down)."""
from __future__ import annotations

import pytest

from dashboard.api.routers import overview as ov

ACTIVITY = {
    "agents": [
        {"name": "idle-one", "status": "idle", "kind": "worktree", "age": 50.0, "cpu": 0.0, "rss_mb": 300,
         "tx": {"last_tool": "Bash", "last_tool_arg": "ls", "last_text": "done", "title": "t1"}},
        {"name": "busy", "status": "working", "kind": "worktree", "age": 3.0, "cpu": 20.5, "rss_mb": 400,
         "tx": {"last_tool": "Edit", "last_text": "x" * 1000}, "orca": {"title": "DASH-UX-003"}},
        {"name": "dead", "status": "gone", "kind": "worktree", "age": 9.0},
    ]
}


@pytest.fixture(autouse=True)
def fresh_cache(monkeypatch):
    monkeypatch.setattr(ov, "_hub_cache", {"t": -1e18, "v": None})


def test_agents_live_only_sorted_and_clipped(client, monkeypatch):
    calls = []
    monkeypatch.setattr(ov, "hub_fetch", lambda url: calls.append(url) or ACTIVITY)
    r = client.get("/api/overview/agents")
    assert r.status_code == 200
    d = r.json()
    assert d["available"] is True and d["error"] is None
    assert [a["name"] for a in d["agents"]] == ["busy", "idle-one"]  # gone dropped, working first
    busy = d["agents"][0]
    assert busy["task"] == "DASH-UX-003" and busy["last_tool"] == "Edit" and busy["cpu"] == 20.5
    assert len(busy["last_text"]) == ov.TEXT_MAX and busy["last_text"].endswith("…")
    # cached for 2 s: a second call does not hit the hub
    client.get("/api/overview/agents")
    assert len(calls) == 1


def test_agents_hub_down_is_not_an_error(client, monkeypatch):
    def boom(url):
        raise ConnectionRefusedError("[Errno 111] Connection refused")

    monkeypatch.setattr(ov, "hub_fetch", boom)
    r = client.get("/api/overview/agents")
    assert r.status_code == 200
    d = r.json()
    assert d["available"] is False and d["agents"] == [] and "Connection refused" in d["error"]


def test_cache_expires(client, monkeypatch):
    n = {"k": 0}

    def fetch(url):
        n["k"] += 1
        return ACTIVITY

    monkeypatch.setattr(ov, "hub_fetch", fetch)
    client.get("/api/overview/agents")
    ov._hub_cache["t"] -= ov.HUB_CACHE_S + 0.1
    client.get("/api/overview/agents")
    assert n["k"] == 2
