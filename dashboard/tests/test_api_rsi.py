"""GET /api/rsi/{architecture,evolution,live,journal} (DASH-RSI-001) on a fixture player / judge / critic tree."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from dashboard.api.adapters import rsi as rsi_mod
from dashboard.api.adapters.rsi import dedupe_procs, parse_eval_argv, tasks_ts
from dashboard.api.routers import overview as ov
from dashboard.api.routers import rsi as rsi_router


def _w(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(obj if isinstance(obj, str) else json.dumps(obj, indent=1))


def _version(root: Path, vid: str, parent: str | None, rev: str = "H1", title: str = "t") -> None:
    _w(root / "rsi" / "versions" / vid / "version.json",
       {"id": vid, "parent": parent, "title": title, "hypothesis": f"hyp {vid}", "changes": [{"what": "x"}],
        "expected_change": {"strata": ["event"], "share": 0.5}, "created": "2026-11-16", "author": "RSI-ROUND-001",
        "rules_revision": rev})


def _summary(cmd: str, vid: str, passed: bool, mean: float, ts: str) -> dict:
    return {"command": cmd, "version": vid, "parent": "v001", "verdict": {"rule": cmd, "passed": passed, "reason": "r"},
            "n": 1202, "stats": {"mean": mean, "se": 0.006, "t": mean / 0.006}, "ts": ts}


def journal_lines(recs: list[dict]) -> str:
    out, prev = [], ""
    for i, r in enumerate(recs, 1):
        ln = json.dumps({"seq": i, "ts": f"2026-11-17T0{i}:00:00+00:00", "prev_sha": prev, **r}, sort_keys=True)
        prev = hashlib.sha256(ln.encode()).hexdigest()
        out.append(ln)
    return "\n".join(out) + "\n"


@pytest.fixture()
def tree(tmp_path: Path, monkeypatch):
    player, judge, critic = tmp_path / "player", tmp_path / "judge", tmp_path / "critic"
    _version(player, "v001", None, title="HAR-RV baseline")
    _version(player, "r-bar", "v001", title="reference bar")
    _version(player, "v002", "v001", title="log-linear HAR x IV2")
    _version(player, "v003", "v001", title="killed at early")
    runs = player / "rsi" / "runs"
    _w(runs / "r-bar" / "explore_summary.json", _summary("explore", "r-bar", True, 0.0173, "2026-11-16T17:35:49+00:00"))
    _w(runs / "v002" / "smoke_summary.json",
       {"command": "smoke", "version": "v002", "passed": True, "n": 17, "ts": "2026-11-16T17:52:31+00:00",
        "lint": {"ok": True, "errors": [], "changed_stages": ["combine"]},
        "identical": {"reason": "16/17 target outputs changed"}})
    _w(runs / "v002" / "explore_summary.json", _summary("explore", "v002", True, 0.0302, "2026-11-17T04:17:43+00:00"))
    _w(runs / "v002" / "decide_line.json",
       {"command": "decide", "version": "v002", "champion": "v001", "stage": "full", "verdict": {"passed": True},
        "line": "decide v002 vs champion v001: PASS (full) n=1020 d=0.05084 se=0.0154 d/se=3.31 d_vs_bar=0.011"})
    _w(runs / "v003" / "smoke_summary.json", {"command": "smoke", "version": "v003", "passed": True, "n": 17,
                                              "lint": {"ok": True}, "ts": "2026-11-17T05:00:00+00:00"})
    _w(player / "rsi" / "journal.jsonl", journal_lines([
        {"version": "v003", "parent": "v001", "champion": "v001", "status": "rejected:early", "hypothesis": "h3",
         "what_happened": "early d/se -2.1", "lesson": "level only", "rules_revision": "H1"}]))
    _w(player / "rsi" / "HARNESS_REVISIONS.md",
       "# Harness revisions\n\n## H1 — information metric first (2026-11-16)\n\n**Status:** adopted by the human; built.\n")
    _w(player / "rsi" / "noise.json", {"version": "v001", "split_id": "h1s1", "zone": "explore", "n": 60,
                                      "se_by_n": {"60": 0.0}, "deterministic": True, "ts": "x", "runs": [1, 2]})
    _w(player / "TASKS.md", "# TASKS\n\n- **2026-11-16 20:40 ROUND 1 (v002, parent v001):** lint OK; smoke 16/17; "
                            "early PASS (d/se 1.0); explore PASS d 0.0302\n- **2026-11-16 07:20 build:** other\n")
    for z, n in (("explore", 1202), ("decide", 1023), ("gate", 1195)):
        _w(judge / "eval" / "rsi" / "zones" / "h1s1" / f"{z}.json",
           {"n": n, "strata": {"event": 1, "quiet": n - 1}, "samples": [{"date": "SECRET-DATE"}], "zone": z})
    _w(judge / "eval" / "rsi" / "zones" / "h1s1" / "test_tail.json", {"n": 374, "sealed": True, "dates": ["SECRET-DATE"]})
    _w(critic / "v002_visibility.json", {"version": "v002", "critic": "RSI-CRITIC-001", "result": "PASS (visibility)",
                                         "identifiable": "17/17", "ts": "2026-11-16T18:55:00+00:00"})
    monkeypatch.setenv("DASH_RSI_PLAYER", str(player))
    monkeypatch.setenv("DASH_RSI_JUDGE", str(judge))
    monkeypatch.setenv("DASH_RSI_CRITIC", str(critic))
    monkeypatch.setattr(rsi_router, "_svc_by_repo", {})
    monkeypatch.setattr(rsi_router, "_hub", {"t": -1e18, "v": None})
    monkeypatch.setattr(rsi_mod, "proc_lister", lambda: [
        {"pid": 11, "command": "rerun", "version": "v002", "champion": None, "elapsed_s": 42.0, "argv": "python -m eval.rsi rerun", "pids": [11]}])
    monkeypatch.setattr(ov, "hub_fetch", lambda url: {
        "agents": [{"name": "rsi-round-001", "status": "idle", "age": 9.0, "tx": {"model": "claude-opus-5-5"}},
                   {"name": "JaneStreet-RSI", "status": "working", "age": 1.0, "tx": {"model": "claude-fable-5-1"}},
                   {"name": "old", "status": "gone"}],
        "messages": [{"id": i, "ts": f"t{i}", "sender": "rsi-round-001" if i % 2 else "JaneStreet-RSI",
                      "recipient": "all", "type": "status", "text": f"m{i}", "reply_to": None} for i in range(1, 61)]})
    return player


def test_live_round_steps_processes_agents_messages(client, tree):
    d = client.get("/api/rsi/live").json()
    r = d["round"]
    assert r["version"] == "v002" and d["champion"] == "v001"
    st = {s["id"]: s for s in r["steps"]}
    assert [s["id"] for s in r["steps"]] == rsi_mod.STEP_IDS
    assert st["lint"]["state"] == "pass" and st["smoke"]["state"] == "pass"
    assert st["visibility"]["state"] == "pass" and st["visibility"]["source"] == "v002_visibility.json"
    assert st["early"]["state"] == "pass" and st["early"]["source"] == "TASKS.md" and st["early"]["line"].endswith(")")
    assert st["early"]["ts"] == "2026-11-17T04:40:00+00:00"  # PST wall clock → UTC
    assert st["decide"]["state"] == "pass" and "d=0.05084" in st["decide"]["line"]
    assert st["rerun"]["state"] == "running" and st["rerun"]["elapsed_s"] == 42.0
    assert st["gate"]["state"] == "pending" and r["current_step"] == "rerun"
    assert d["processes"][0]["command"] == "rerun"
    assert [a["name"] for a in d["agents"]] == ["JaneStreet-RSI", "rsi-round-001"]
    assert d["agents"][1]["role"] == "proposer" and d["agents"][1]["last_message"]["text"] == "m59"
    assert len(d["messages"]) == 50 and d["messages"][0]["id"] == 60 and d["messages"][0]["from"] == "JaneStreet-RSI"
    assert d["hub"]["available"] is True and d["tasks"][0].startswith("**2026-11-16 20:40 ROUND 1")


def test_live_hub_down_is_not_an_error(client, tree, monkeypatch):
    def boom(url):
        raise ConnectionRefusedError("refused")

    monkeypatch.setattr(ov, "hub_fetch", boom)
    d = client.get("/api/rsi/live").json()
    assert d["hub"]["available"] is False and "refused" in d["hub"]["error"] and d["agents"] == [] and d["messages"] == []
    assert d["round"]["version"] == "v002"


def test_evolution_status_score_edges(client, tree):
    d = client.get("/api/rsi/evolution").json()
    n = {x["id"]: x for x in d["nodes"]}
    assert n["v001"]["status"] == "champion" and n["r-bar"]["status"] == "reference"
    assert n["v001"]["current_step"] is None and n["r-bar"]["current_step"] is None and n["v002"]["current_step"] == "rerun"
    assert n["v002"]["status"] == "undecided" and n["v003"]["status"] == "rejected"
    assert n["v003"]["journal_status"] == "rejected:early" and n["v003"]["lesson"] == "level only"
    v3 = {s["id"]: s["state"] for s in n["v003"]["steps"]}
    assert v3["early"] == "fail" and v3["explore"] == "skipped" and v3["record"] == "pass"
    assert n["v002"]["score"] == {"d": 0.05084, "zone": "decide", "vs": "v001", "t": None}
    assert n["r-bar"]["score"]["zone"] == "explore" and n["r-bar"]["score"]["d"] == pytest.approx(0.0173)
    assert d["revisions"][0]["id"] == "H1" and set(d["revisions"][0]["versions"]) == {"v001", "r-bar", "v002", "v003"}
    assert {"from": "v001", "to": "v002", "accepted": False} in d["edges"]
    assert d["noise"]["n"] == 60 and "runs" not in d["noise"]


def test_architecture_loops_zones_events(client, tree):
    d = client.get("/api/rsi/architecture").json()
    assert [o["id"] for o in d["outer"]] == ["auditor", "proposal", "decision", "engineer", "harness"]
    assert d["outer"][-1]["label"] == "Harness H1" and "1 under H1" in d["outer"][0]["lines"][0]
    inner = {s["id"]: s for s in d["inner"]}
    assert inner["rerun"]["current"] == [{"version": "v002", "state": "running"}]
    assert inner["smoke"]["count"] == 2 and inner["early"]["count"] == 2 and inner["decide"]["count"] == 1
    z = {r["id"]: r for r in d["zones"]}
    assert z["explore"]["n"] == 1202 and z["decide"]["n"] == 1023 and z["gate"]["n"] == 1195
    assert z["test"]["n"] == 374 and z["test"]["sealed"] is True and z["live"]["n"] is None
    assert "SECRET-DATE" not in json.dumps(d)  # zone sample lists are never returned
    ev = [(e["version"], e["step"], e["zone"]) for e in d["events"]]
    assert ("v002", "decide", "decide") in ev and ("v002", "rerun", "decide") in ev and ("r-bar", "explore", "explore") in ev
    assert d["chain"]["version"] == "v002"
    assert [c["kind"] for c in d["chain"]["nodes"]][:3] == ["version", "proposer", "critic"]


def test_journal_chain_verify(client, tree):
    d = client.get("/api/rsi/journal").json()
    assert d["verify"]["ok"] is True and d["records"][0]["version"] == "v003"
    p = tree / "rsi" / "journal.jsonl"
    p.write_text(p.read_text().replace("level only", "edited"))
    d = client.get("/api/rsi/journal").json()
    assert d["verify"]["ok"] is True  # editing the only line keeps its own prev_sha; append one and edit the first
    lines = p.read_text().splitlines()
    rec2 = {"seq": 2, "prev_sha": hashlib.sha256(lines[0].encode()).hexdigest(), "version": "v004", "status": "eliminated"}
    p.write_text(lines[0].replace("edited", "edited again") + "\n" + json.dumps(rec2) + "\n")
    assert client.get("/api/rsi/journal").json()["verify"]["ok"] is False


def test_empty_tree_is_not_an_error(client, tmp_path, monkeypatch):
    monkeypatch.setenv("DASH_RSI_PLAYER", str(tmp_path / "nothing"))
    monkeypatch.setenv("DASH_RSI_JUDGE", str(tmp_path / "nothing"))
    monkeypatch.setenv("DASH_RSI_CRITIC", str(tmp_path / "nothing"))
    monkeypatch.setattr(rsi_router, "_svc_by_repo", {})
    monkeypatch.setattr(rsi_router, "_hub", {"t": -1e18, "v": None})
    monkeypatch.setattr(rsi_mod, "proc_lister", lambda: [])
    monkeypatch.setattr(ov, "hub_fetch", lambda url: {"agents": [], "messages": []})
    for ep in ("architecture", "evolution", "live", "journal"):
        assert client.get(f"/api/rsi/{ep}").status_code == 200, ep
    a = client.get("/api/rsi/architecture").json()
    assert {r["id"]: r["n"] for r in a["zones"]}["explore"] == 1202  # H1 fallback counts
    assert client.get("/api/rsi/live").json()["round"] is None


def test_parse_eval_argv_and_dedupe():
    py = "/x/.venv/bin/python"
    assert parse_eval_argv([py, "-m", "eval.rsi", "decide", "--player", "/p", "--version", "v002", "--json"]) == {
        "command": "decide", "version": "v002", "champion": None}
    assert parse_eval_argv([py, "-m", "eval.rsi.gate", "--version=v002", "--champion", "v001"]) == {
        "command": "gate", "version": "v002", "champion": "v001"}
    assert parse_eval_argv(["uv", "run", "python", "-m", "eval.rsi", "decide"]) is None  # wrappers do not count
    assert parse_eval_argv([py, "-m", "pytest"]) is None
    rows = dedupe_procs([{"pid": 5, "command": "rerun", "version": "v2", "champion": None},
                         {"pid": 4, "command": "rerun", "version": "v2", "champion": None}])
    assert len(rows) == 1 and rows[0]["pid"] == 4 and rows[0]["pids"] == [4, 5]
    assert tasks_ts("2026-11-16 20:40") == "2026-11-17T04:40:00+00:00"


def test_proc_scan_on_a_fake_proc(tmp_path):
    root = tmp_path / "proc"
    (root / "123").mkdir(parents=True)
    (root / "uptime").write_text("1000.0 50.0\n")
    (root / "123" / "cmdline").write_bytes(b"\0".join([b"/v/bin/python3", b"-m", b"eval.rsi", b"explore", b"--version", b"v009"]) + b"\0")
    import os
    hz = os.sysconf("SC_CLK_TCK")
    fields = ["S"] + ["0"] * 18 + [str(int(900 * hz))]  # field 22 (starttime) = 900 s after boot
    (root / "123" / "stat").write_text("123 (python3) " + " ".join(fields) + " 0 0\n")
    (root / "self").mkdir()
    p = rsi_mod._proc_list(root)
    assert len(p) == 1 and p[0]["command"] == "explore" and p[0]["version"] == "v009"
    assert p[0]["elapsed_s"] == pytest.approx(100.0)
