"""GET /api/research/volagent (VOL-ML-001): the EXPLORATION heat map from research/2026-11-15-vol-agent/."""
from __future__ import annotations

import dataclasses
import json

from fastapi.testclient import TestClient

from dashboard.api.main import create_app
from dashboard.api.routers.research import VOLAGENT_DIR


def test_volagent_reads_committed_heatmap(client, settings):
    r = client.get("/api/research/volagent")
    assert r.status_code == 200
    d = r.json()
    raw = json.loads((settings.repo / VOLAGENT_DIR / "heatmap.json").read_text())
    assert d["available"] and d["label"].startswith("EXPLORATION")
    assert d["n_configs_fitted"] == raw["n_configs_fitted"] == 16
    hm = d["heatmap"]
    assert len(hm["rows"]) == 16 and len(hm["columns"]) == len(raw["columns"])
    assert len(hm["cells"]) == len(raw["cells"])
    for c in hm["cells"]:
        mult = c["col"].split("@")[1]
        if mult != "1x":
            assert c["verdict"] == "NA"
        else:
            assert c["verdict"] == ("PASS" if c["value"] is not None and c["value"] >= 0.5 else "FAIL")
    assert {b["payoff"] for b in d["baselines"]} == set(raw["payoffs"])
    p1 = next(b for b in d["baselines"] if b["payoff"] == "P1")
    assert p1["base_edge"] is raw["payoffs"]["P1"]["base_edge"] and "short_0x" in p1["lines"] and "post-2016" in p1["eras"]
    assert d["pbo"]["all"]["pbo"] == raw["pbo"]["all"]["pbo"] and "n16" in d["dsr"]
    assert d["minbtl"]["max_trials_at_sr_0.5"] == raw["minbtl"]["max_trials_at_sr_0.5"]
    assert all(c["col"].endswith(("#p0", "#p1", "#p2", "#p3", "#p4")) for c in d["path_heatmap"]["cells"])
    assert d["run"]["status"] == "complete" and d["run"]["rss"]["total_bound_gb"] < 8


def test_volagent_missing_files(settings, tmp_path):
    s = dataclasses.replace(settings, repo=tmp_path, background_manifest=False)
    with TestClient(create_app(s)) as c:
        d = c.get("/api/research/volagent").json()
    assert d["available"] is False and d["heatmap"] is None and d["baselines"] == []


def test_volagent_round2_block(client, settings):
    """VOL-ML-002: the round-2 exit/rehedge heat map arrives as the second block in ``rounds``."""
    d = client.get("/api/research/volagent").json()
    r2 = next(r for r in d["rounds"] if r["id"] == "round2")
    raw = json.loads((settings.repo / "research/2026-11-16-vol-round2/run/heatmap.json").read_text())
    assert r2["available"] and r2["label"].startswith("EXPLORATION") and r2["title"].startswith("Round 2")
    assert r2["n_configs"] == 6 and r2["n_cumulative"] == 70 and r2["blocks"]["H22"] == 22
    hm = r2["heatmap"]
    assert [x["id"] for x in hm["rows"]] == ["G1", "G2", "G3", "G4", "G5", "G6"]
    assert len(hm["columns"]) == 3 + 6
    assert len(hm["cells"]) == 6 * 3 + 6 * 6
    for c in hm["cells"]:
        if c["col"] == "SR@1x":
            assert c["verdict"] == ("PASS" if c["value"] is not None and c["value"] >= 0.5 else "FAIL")
        elif c["col"] == "SR@2x":
            assert c["verdict"] == ("PASS" if c["value"] is not None and c["value"] >= 0.3 else "FAIL")
        elif c["col"] == "SR@0x":
            assert c["verdict"] == "NA"
    g1 = next(x for x in r2["decomposition"] if x["config"] == "G1")
    assert round(g1["gross"], 2) == 635.40 and round(g1["cost"], 2) == 466.08
    assert r2["g1_reproduction"]["reproduced"] is True
    assert r2["verdict"] == raw["qualify"]["verdict"] and len(r2["rules"]) == 8
    assert r2["run"]["status"] == "complete"


def test_volagent_round2_missing(settings, tmp_path):
    s = dataclasses.replace(settings, repo=tmp_path, background_manifest=False)
    with TestClient(create_app(s)) as c:
        d = c.get("/api/research/volagent").json()
    assert [r["available"] for r in d["rounds"]] == [False]
