"""Run registry with a stub engine subprocess, jobs (cancel, SSE), OMS paper sessions, engine introspection."""
from __future__ import annotations

import sys
import time

import pytest
from fastapi.testclient import TestClient

from dashboard.api.adapters.runs import pnl_series, sharpe_annual
from dashboard.api.main import create_app


def _wait_run(c, run_id: str, timeout: float = 30.0) -> dict:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        r = c.get(f"/api/backtest/runs/{run_id}").json()
        if r["state"] in ("succeeded", "failed", "cancelled"):
            return r
        time.sleep(0.1)
    raise AssertionError(f"run {run_id} did not finish")


def test_engine_info(client):
    e = client.get("/api/backtest/engine").json()
    assert e["engine_version"] == "1.3.0" and e["costs"]["version"].startswith("costs-") and len(e["costs"]["sha256"]) == 64
    st = {s["name"]: s for s in e["strategies"]}
    assert {"toy_fixed", "toy_mixed", "infra_d_toy"} <= set(st)
    assert st["infra_d_toy"]["has_grid"] and st["infra_d_toy"]["grid_size"] == 3 and st["infra_d_toy"]["candidate"]["size"] == 1
    assert st["toy_fixed"]["default_config"] == "configs/backtest_toy.yaml"
    assert any(c["path"] == "configs/risk.yaml" for c in e["configs"])
    cfg = client.get("/api/backtest/config", params={"path": "configs/backtest_toy.yaml"}).json()
    assert "ES.c.0" in cfg["yaml"] and len(cfg["sha256"]) == 64
    assert client.get("/api/backtest/config", params={"path": "../TRIAL_LEDGER.jsonl"}).status_code == 403


def test_run_lifecycle_with_stub_engine(client):
    r = client.post("/api/backtest/runs", json={"strategy": "toy_fixed", "config_path": "configs/backtest_toy.yaml", "seed": 7})
    assert r.status_code == 201, r.text
    ids = r.json()
    run = _wait_run(client, ids["run_id"])
    assert run["state"] == "succeeded", run
    assert run["origin"] == "ui" and run["seed"] == 7 and run["label"] == "UNVALIDATED"
    st = run["stats"]
    assert st["net_pnl"] == -125.0 and st["n_fills"] == 2 and st["max_drawdown"] == -225.0
    assert st["sharpe_annual"] == pytest.approx(sharpe_annual([100.0, -50.0, 25.0, -200.0]))
    assert run["pnl_by_instrument"] == {"ES.c.0": -125.0} and run["wall_s"] is not None
    p = client.get(f"/api/backtest/runs/{ids['run_id']}/pnl").json()
    assert p["dates"] == ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]
    assert p["cum"] == [100.0, 50.0, 75.0, -125.0] and p["drawdown"] == [0.0, -50.0, -25.0, -225.0]
    f = client.get(f"/api/backtest/runs/{ids['run_id']}/fills", params={"limit": 1}).json()
    assert f["total"] == 2 and len(f["items"]) == 1 and any(c["name"] == "half_spread" for c in f["columns"])
    assert client.get(f"/api/backtest/runs/{ids['run_id']}/orders").json()["total"] == 1
    lst = client.get("/api/backtest/runs", params={"strategy": "toy_fixed"}).json()
    assert lst["total"] == 1 and lst["items"][0]["run_id"] == ids["run_id"]
    pnl = client.get("/api/pnl/runs", params={"ids": ids["run_id"]}).json()
    assert "UNVALIDATED" in pnl["banner"]
    one = pnl["runs"][0]
    assert one["costs"] == {"half_spread": 12.5, "impact": 2.0, "fees": 4.0} and one["drawdown_max"] == -225.0
    j = client.get(f"/api/jobs/{ids['job_id']}").json()
    assert j["kind"] == "backtest" and j["state"] == "succeeded" and any("stub engine running" in x for x in j["log_tail"])
    with client.stream("GET", f"/api/jobs/{ids['job_id']}/stream") as s:
        body = "".join(s.iter_text())
    assert "event: state" in body and "stub engine running" in body
    o = client.get("/api/overview").json()
    assert any("1 runs in the dashboard registry: toy_fixed" in b for b in o["banners"])


def test_run_validation(client):
    assert client.post("/api/backtest/runs", json={"strategy": "../x", "config_path": "configs/backtest_toy.yaml"}).status_code == 400
    assert client.post("/api/backtest/runs", json={"strategy": "toy_fixed", "config_path": "src/x.yaml"}).status_code == 403
    assert client.post("/api/backtest/runs", json={"strategy": "toy_fixed", "config_path": "configs/backtest_toy.yaml",
                                                   "snapshot_id": "f" * 64}).status_code == 404
    assert client.get("/api/backtest/runs/nope").status_code == 404


def test_failed_and_cancelled_runs(settings, tmp_path):
    stub = settings.run_argv_override[1]
    s = settings.with_(run_argv_override=(sys.executable, stub, "{out}", "--fail"))
    app = create_app(s)
    with TestClient(app) as c:
        app.state.svc.manifests.wait(30)
        rid = c.post("/api/backtest/runs", json={"strategy": "toy_fixed", "config_path": "configs/backtest_toy.yaml"}).json()["run_id"]
        run = _wait_run(c, rid)
        assert run["state"] == "failed" and "exit 3" in run["error"]
    slow = tmp_path / "slow.py"
    slow.write_text("import time\nprint('sleeping', flush=True)\ntime.sleep(60)\n")
    app = create_app(settings.with_(run_argv_override=(sys.executable, str(slow)), var=tmp_path / "var2"))
    with TestClient(app) as c:
        app.state.svc.manifests.wait(30)
        ids = c.post("/api/backtest/runs", json={"strategy": "toy_mixed", "config_path": "configs/backtest_toy_mixed.yaml"}).json()
        time.sleep(0.5)
        assert c.post(f"/api/jobs/{ids['job_id']}/cancel").json() == {"ok": True}
        run = _wait_run(c, ids["run_id"])
        assert run["state"] == "cancelled"
        assert c.get(f"/api/jobs/{ids['job_id']}").json()["state"] == "cancelled"
        assert c.post(f"/api/jobs/{ids['job_id']}/cancel").json() == {"ok": False}


def test_registry_orphan_recovery(settings):
    from dashboard.api.services import Services

    svc = Services.build(settings)
    svc.registry.insert_job({"job_id": "j-orphan", "kind": "backtest", "state": "running", "ref": "r", "argv": ["x"],
                             "log_path": str(settings.var / "jobs" / "j-orphan.log"), "pid": 999_999_999, "cwd": "/", "env": {}})
    assert svc.jobs.recover() == 1
    assert svc.registry.get_job("j-orphan")["state"] == "failed"
    svc.registry.close()


def test_pnl_series_math():
    import pandas as pd

    s = pd.Series([1.0, -3.0, 1.0], index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]))
    assert pnl_series(s)["drawdown"] == [0.0, -3.0, -2.0]
    assert sharpe_annual([1.0]) is None and sharpe_annual([1.0, 1.0]) is None


def test_oms_model_and_candidate(client):
    m = client.get("/api/oms/model").json()
    assert "PENDING_NEW" in m["states"] and set(m["terminal"]) == {"FILLED", "CANCELED", "REJECTED", "EXPIRED"}
    assert {"from": "NEW", "event": "CANCELED", "to": "CANCELED"} in m["transitions"]
    names = [c["name"] for c in m["risk_checks"]]
    assert names[0] == "trading_enabled" and "price_collar" in names and len(names) == 14
    assert m["limits"]["version"].startswith("risk-") and m["exec_algos"] == ["twap", "vwap", "pov"]
    assert m["fix_tags"]["cl_ord_id"] == 11
    c = client.get("/api/oms/candidate").json()
    assert {f["field"] for f in c["contract"]} >= {"trial_id", "strategy", "config", "tail_hedge", "attribution"}
    assert "build_id" in c["deploy_gate"]["fields"] and "mac" in c["enable_ticket"]["fields"]


def test_oms_session_flow(client):
    sid = client.post("/api/oms/sessions", json={"seed": 1}).json()["session_id"]
    r = client.post(f"/api/oms/sessions/{sid}/orders", json={"instrument": "ES", "side": "BUY", "qty": 3, "type": "market"}).json()
    assert r["risk_decision"]["ok"] and r["status"] == "FILLED"
    rest = client.post(f"/api/oms/sessions/{sid}/orders",
                       json={"instrument": "ES", "side": "BUY", "qty": 1, "type": "limit", "limit_price": 3990.0}).json()
    assert rest["status"] == "NEW"
    bad = client.post(f"/api/oms/sessions/{sid}/orders",
                      json={"instrument": "ES", "side": "BUY", "qty": 1, "type": "limit", "limit_price": 5000.0}).json()
    assert not bad["risk_decision"]["ok"]
    assert next(c for c in bad["risk_decision"]["checks"] if c["name"] == "price_collar")["ok"] is False
    assert client.post(f"/api/oms/sessions/{sid}/orders", json={"instrument": "ES", "side": "BUY", "qty": 1,
                                                                 "type": "limit"}).status_code == 422
    assert client.post(f"/api/oms/sessions/{sid}/orders/{rest['order_id']}/cancel").json() == {"ok": True, "status": "CANCELED"}
    info = client.get(f"/api/oms/sessions/{sid}").json()
    assert info["positions"] == [{"instrument": "ES", "qty": 3, "avg_px": 4000.0}] and info["n_fills"] == 1
    assert info["cash"] == -3 * 4000.0 * 50 and info["state"] == "trading"
    assert client.get(f"/api/oms/sessions/{sid}/orders").json()["total"] == 3
    assert client.get(f"/api/oms/sessions/{sid}/fills").json()["items"][0]["price"] == 4000.0
    audit = client.get(f"/api/oms/sessions/{sid}/audit", params={"limit": 500}).json()
    assert audit["items"][0]["kind"] == "wiring_built" and audit["total"] == info["audit_head"]["seq"] + 1
    v = client.get(f"/api/oms/sessions/{sid}/audit/verify").json()
    assert v["ok"] and v["n"] == audit["total"] and v["head_hash"] == info["audit_head"]["hash"]
    assert client.post(f"/api/oms/sessions/{sid}/kill").json() == {"ok": True}
    after = client.post(f"/api/oms/sessions/{sid}/orders", json={"instrument": "ES", "side": "SELL", "qty": 1, "type": "market"}).json()
    assert not after["risk_decision"]["ok"]
    assert client.get(f"/api/oms/sessions/{sid}").json()["kill_switch"] == {"armed": True, "triggered": True}
    assert any(s["session_id"] == sid for s in client.get("/api/oms/sessions").json())
    assert client.get("/api/oms/sessions/s-0000000000").status_code == 404


def test_oms_audit_tamper_detected(client, settings):
    sid = client.post("/api/oms/sessions", json={}).json()["session_id"]
    client.post(f"/api/oms/sessions/{sid}/orders", json={"instrument": "ES", "side": "BUY", "qty": 1, "type": "market"})
    p = settings.var / "oms" / sid / "audit.jsonl"
    lines = p.read_text().splitlines()
    lines[3] = lines[3].replace('"kind":"', '"kind":"x', 1)
    p.write_text("\n".join(lines) + "\n")
    v = client.get(f"/api/oms/sessions/{sid}/audit/verify").json()
    assert not v["ok"] and v["first_bad_seq"] == 3
