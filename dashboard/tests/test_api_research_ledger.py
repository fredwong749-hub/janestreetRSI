"""Research / backtest-gates / pnl-judge / ledger endpoints (real repo files) + ledger chain verification."""
from __future__ import annotations

import json

import pytest

from dashboard.api.adapters.ledger import LedgerService, verify_records
from dashboard.tests.conftest import REAL_LEDGER, ledger_lines


def test_hypotheses_pool_and_detail(client):
    pool = client.get("/api/research/hypotheses").json()
    ids = [h["id"] for h in pool]
    assert {"F1-000001", "F1-000003r", "F2-000010", "F3-000006r", "F3-000014"} <= set(ids) and len(ids) >= 29
    assert all(h["status"] == "killed" for h in pool)
    assert [h["id"] for h in client.get("/api/research/hypotheses", params={"family": "F1"}).json()] == \
        ["F1-000001", "F1-000002", "F1-000003", "F1-000003r"]
    d = client.get("/api/research/hypotheses/F3-000013").json()
    assert d["killed_on"] == "2026-11-15" and d["trials_spent"] == 0 and d["cause_class"][0] == "no-mechanism"
    assert d["files"]["card"].endswith("hypothesis_F3-000013.md") and d["files"]["outputs"]
    assert d["fields"]["hypothesis_id"] == "F3-000013" and d["kill_record"]["id"] == "F3-000013"
    assert d["markdown"]["card"].startswith("# Hypothesis card F3-000013")
    whole = next(ln for ln in d["lines"] if ln["sample"] == "whole" and ln["source"] and "killed" in ln["source"])
    assert whole["value"] == 0.47 and whole["verdict"] == "FAIL"
    r = client.get("/api/research/hypotheses/F3-000006r").json()
    assert r["files"]["debate"].endswith("debate_2026-11-13_F3-000006.md") and r["killed_on"] == "2026-11-13"
    assert client.get("/api/research/hypotheses/F9-999999").status_code == 404


def test_heatmap_and_ranking(client):
    h = client.get("/api/research/heatmap").json()
    assert [c["sample"] for c in h["columns"]] == ["whole", "post2016", "ex2020", "ex2022", "clause"]
    assert len(h["cells"]) == 5 * len(h["rows"])
    cell = next(c for c in h["cells"] if c["row"] == "F3-000007" and c["col"] == "clause")
    assert cell["value"] == -4.44 and cell["verdict"] == "PASS"       # pass iff t <= -2
    cell = next(c for c in h["cells"] if c["row"] == "F3-000013" and c["col"] == "ex2022")
    assert cell["value"] == 1.39 and cell["verdict"] == "FAIL" and "F3-000013.md" in cell["source"]
    rk = client.get("/api/research/ranking").json()
    assert "No model has passed Gate 0" in rk["banner"] and all(i["gate0"] == "not reached" for i in rk["items"])
    vals = [i["k1_t"] for i in rk["items"]]
    assert vals[-1] is None and vals[0] is not None


def test_features_sweeps_md(client):
    f = client.get("/api/research/features").json()
    assert f and all("module_exists" in x for x in f) and f[0]["name"] == "rv_rth_30m" and f[0]["module_exists"]
    sw = client.get("/api/research/sweeps").json()
    assert any(n["note_id"] == "R-Peer-003" for s in sw for n in s["notes"])
    assert client.get("/api/research/md", params={"path": "docs/knowledge/F3/README.md"}).status_code == 200
    for bad in ("../../../etc/passwd", "configs/costs.yaml", ".venv/x.md", "/etc/passwd"):
        assert client.get("/api/research/md", params={"path": bad}).status_code in (403, 404), bad
    assert client.get("/api/research/ml").json()["candidates"] == []


def test_gates_items_and_judge(client):
    g = client.get("/api/backtest/gates").json()
    assert g == sorted(g, key=lambda x: (x["ts"], x["file"]))
    full = [x for x in g if set("ABCD") <= set(x["components"])]
    assert full and full[-1]["components"]["A"]["total"] == 14
    s = client.get("/api/backtest/gates/items", params={"item": "A3"}).json()
    assert s["item"] == "A3" and s["points"] and s["points"] == sorted(s["points"], key=lambda p: p["ts"])
    doc = client.get(f"/api/backtest/gates/{full[-1]['file']}").json()
    assert "components" in doc
    assert client.get("/api/backtest/gates/..%2Fx.json").status_code == 404
    j = client.get("/api/pnl/judge").json()
    assert j["file"] and "D2" in j and "D9" in j and isinstance(j["raw_metrics"], dict)


def test_ledger_endpoints_on_fixture(client):
    v = client.get("/api/ledger/verify").json()
    assert v == {"ok": True, "n": 4, "head_seq": 3, "head_hash": v["head_hash"], "first_bad_seq": None, "error": None,
                 "n_trials": 0, "n_scored": 0}
    page = client.get("/api/ledger", params={"family": "F3", "limit": 2}).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    assert client.get("/api/ledger/0").json()["kind"] == "genesis"
    assert client.get("/api/ledger/99").status_code == 404


def test_ledger_tamper_detection(tmp_path):
    recs = ledger_lines(4)
    assert verify_records(recs)["ok"]
    bad = json.loads(json.dumps(recs))
    bad[2]["payload"]["note"] = "edited"
    r = verify_records(bad)
    assert not r["ok"] and r["first_bad_seq"] == 2 and "hash mismatch" in r["error"]
    dropped = recs[:2] + recs[3:]
    r = verify_records(dropped)
    assert not r["ok"] and r["first_bad_seq"] == 2
    p = tmp_path / "L.jsonl"
    p.write_text("".join(json.dumps(x) + "\n" for x in recs) + "{not json\n")
    v = LedgerService(p).verify()
    assert not v["ok"] and "malformed" in v["error"]


def test_scored_trials_counting():
    from dashboard.api.adapters.ledger import scored_trials

    recs = [{"kind": "prereg", "family": "F3", "trial_id": "F3-1"}, {"kind": "prereg", "family": "INFRA-A", "trial_id": "I-1"},
            {"kind": "prereg", "family": "F2", "trial_id": "F2-1"}, {"kind": "gate", "family": "F3", "trial_id": "F3-1"},
            {"kind": "gate", "family": "INFRA-A", "trial_id": "I-1"}]
    assert scored_trials(recs) == {"n_trials": 2, "n_scored": 1}


@pytest.mark.skipif(not REAL_LEDGER.is_file(), reason="no real ledger on this machine")
def test_real_ledger_chain_verifies():
    v = LedgerService(REAL_LEDGER).verify()
    assert v["ok"], v["error"]
    assert v["n"] >= 165 and v["n_scored"] == 0
