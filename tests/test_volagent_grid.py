"""VOL-ML-001: the manifest-first grid runner - cap enforcement, study fit log, determinism, outputs."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

pytest.importorskip("xgboost")

from src.volagent import grid as G  # noqa: E402
from src.volagent import payoffs as PY  # noqa: E402

CONFIGS = Path(__file__).resolve().parents[1] / "src" / "volagent" / "configs.yaml"


def synth_inputs(n: int = 420, seed: int = 3) -> G.Inputs:
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2012-01-02", periods=n)
    X = pd.DataFrame(rng.normal(size=(n, 5)), index=idx, columns=["a", "b", "c", "d", "e"])
    X.iloc[::17, 2] = np.nan
    y1 = 0.6 * X["a"].fillna(0) - 0.4 + rng.normal(0, 0.5, n)
    y2 = -0.5 * X["b"].fillna(0) + rng.normal(0, 0.7, n)
    Y = pd.DataFrame({"t1_vrp22": y1, "t2_vrp5": y2, "t3_absret_bucket": 0.0}, index=idx)
    Y.iloc[-23:, 0] = np.nan
    Y.iloc[-6:, 1] = np.nan
    pays = {}
    for k in PY.PAYOFFS:
        g = -100 * np.r_[y1.to_numpy()[1:], 0.0] + rng.normal(0, 50, n)
        pays[k] = pd.DataFrame({"gross": g, "cost": np.full(n, 20.0), "valid": rng.uniform(size=n) > 0.05}, index=idx)
    return G.Inputs(X, Y, pays, {"core": ["a", "b", "c"], "full": ["a", "b", "c", "d", "e"]}, dict(PY.HOLD),
                    {"base": {"snapshot_id": "synthetic"}})


def small_cfg(n_conf: int = 2) -> dict:
    cfg = G.load_configs(CONFIGS)
    cfg = copy.deepcopy(cfg)
    for c in cfg["configs"]:
        c["hyperparams"]["n_estimators"] = 20
    cfg["configs"] = [cfg["configs"][0], cfg["configs"][8]][:n_conf]
    return cfg


def test_shipped_configs_are_exactly_16_and_valid():
    cfg = G.load_configs(CONFIGS)
    assert len(cfg["configs"]) == 16 == cfg["max_configs"]
    assert len({G.config_hash(c) for c in cfg["configs"]}) == 16
    spec = G.model_spec(cfg["configs"][0], "3.4.1", 2)
    assert spec["kind"] == "xgboost" and spec["library"] == "xgboost==3.4.1" and spec["seed"] == 11
    assert set(spec) == {"kind", "library", "hyperparams", "target", "seed"}


def test_runner_refuses_more_than_16(tmp_path):
    cfg = yaml.safe_load(CONFIGS.read_text())
    extra = copy.deepcopy(cfg["configs"][0])
    extra["id"] = "C17"
    extra["seed"] = 13
    cfg["configs"].append(extra)
    p = tmp_path / "c17.yaml"
    p.write_text(yaml.safe_dump(cfg))
    with pytest.raises(G.GridRefused, match="17 configurations"):
        G.load_configs(p)
    with pytest.raises(G.GridRefused):
        G.main(["--configs", str(p), "--out", str(tmp_path / "o")])
    cfg["max_configs"] = 20
    p.write_text(yaml.safe_dump(cfg))
    with pytest.raises(G.GridRefused, match="> 16"):
        G.load_configs(p)


def test_study_fit_log_cap_counts_distinct_configs(tmp_path):
    cfg = G.load_configs(CONFIGS)
    out = tmp_path / "study"
    out.mkdir()
    with (out / "fit_log.jsonl").open("w") as fh:
        for i in range(10):
            fh.write(json.dumps({"config_hash": f"old{i}", "config_id": f"X{i}"}) + "\n")
    with pytest.raises(G.GridRefused, match="26 distinct"):
        G.check_study_cap(cfg, out)
    # re-running the same 16 configurations does not grow N
    (out / "fit_log.jsonl").write_text("".join(json.dumps({"config_hash": G.config_hash(c)}) + "\n" for c in cfg["configs"]))
    assert len(G.check_study_cap(cfg, out)) == 16


def test_two_runs_byte_identical_and_outputs(tmp_path):
    inp = synth_inputs()
    cfg = small_cfg()
    outs = []
    for k in range(2):
        out = tmp_path / f"run{k}"
        hm, man = G.run_study(cfg, "configs.yaml", out, inp, workers=2, executor="process")
        outs.append(out)
    a, b = (o / "heatmap.json" for o in outs)
    assert a.read_bytes() == b.read_bytes()
    pa = pd.read_parquet(outs[0] / "oos_predictions.parquet")
    pb = pd.read_parquet(outs[1] / "oos_predictions.parquet")
    pd.testing.assert_frame_equal(pa, pb)
    assert pa.shape == (len(inp.X), 2 * 5)
    assert pa.notna().all().all()                   # every row predicted once per path (OOS)
    hm = json.loads(a.read_text())
    man = json.loads((outs[0] / "manifest.json").read_text())
    assert man["status"] == "complete" and man["n_configs_fitted"] == 2
    assert man["configs"][0]["model_spec"]["kind"] == "xgboost"
    assert all(q["leakage_count"] == 0 for q in hm["prediction_quality"])
    assert {c["col"] for c in hm["cells"]} == {f"{k}@{m}x" for k in PY.PAYOFFS for m in (0, 1, 2)}
    assert len(hm["path_cells"]) == 2 * 4 * 3 * 5
    assert 0.0 <= hm["pbo"]["all"]["pbo"] <= 1.0 and "n16" in hm["dsr"]
    assert hm["label"].startswith("EXPLORATION")
    assert (outs[0] / "summary.md").read_text().startswith("# VOL-ML-001")
    log = (outs[0] / "fit_log.jsonl").read_text().splitlines()
    assert len(log) == 2


def test_inline_equals_process(tmp_path):
    inp = synth_inputs(300)
    cfg = small_cfg(1)
    h1, _ = G.run_study(cfg, "c.yaml", tmp_path / "p", inp, workers=1, executor="process")
    h2, _ = G.run_study(cfg, "c.yaml", tmp_path / "i", inp, workers=1, executor="inline")
    assert json.dumps(h1["cells"]) == json.dumps(h2["cells"])


def test_positions_mapping():
    q = G.positions(np.array([-0.3, 0.2, np.nan, 0.0]))
    assert q.tolist() == [1.0, -1.0, 0.0, -1.0]
