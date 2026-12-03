"""INFRA-D-000002: the F4 (ML) candidate scaffold src.strategies.f4_scaffold (harness-eval docs/f4_candidate_contract.md).

Mirrors the judge's F4 probes (eval/checks/f4_ml.py) on the player side:
* static: exports, MODEL_SPEC keys, FEATURES = registered A12 features, len(GRID) == n_configs_fitted, GRID seeds
  declared, STRATEGY(seed=), only .py files in the package, no model loader in the package's import closure,
  prereg payload example == module;
* determinism: two FITs -> identical MODEL_BYTES; two engine runs -> identical digest / orders / fills / pnl_daily;
* PIT: every Store.as_of call made by FIT has T <= range end + 1 day and reads only the features' input tables; a
  fit is unchanged when rows available after that are perturbed; different ranges give different models;
* frozen model == refit on MODEL_SPEC.default_train, which ends before the run window; FIT wall time < 60 s.

The model evaluator (pure Python, no loader) is checked against xgboost's own margin on synthetic data. Tests that need
the canonical layer skip without it.
"""
from __future__ import annotations

import ast
import hashlib
import inspect
import json
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from src.data.store import Store
from src.features import runtime
from src.strategies.f4_scaffold import samples
from src.strategies.f4_scaffold import strategy as mod
from src.strategies.f4_scaffold.model import F4Model, canonical_json_bytes

REPO = Path(__file__).resolve().parents[1]
PKG = REPO / "src" / "strategies" / "f4_scaffold"
CANON = REPO / "data" / "canonical"
PREREG = REPO / "docs" / "infra" / "PREREG.example.f4_scaffold.yaml"
CANDIDATE_EXAMPLE = REPO / "docs" / "infra" / "CANDIDATE.example.f4_scaffold.yaml"
# the judge's loader pattern (harness-eval eval/checks/f4_ml.py MODEL_LOAD, rubrics-v2.2)
MODEL_LOAD = re.compile(r"\bpickle\b|\bcPickle\b|\bjoblib\b|\bdill\b|\bcloudpickle\b|torch\.load|\bnp\.load\(|numpy\.load\(|"
                        r"load_model\(|model_file\s*=|\.read_bytes\s*\(|\bonnx\b|\bsafetensors\b|\bmarshal\b|\bshelve\b")
A12_KEYS = ("name", "owner", "version", "module", "function", "instruments", "inputs", "available_at_rule")
FOLD_A = [("2024-01-02", "2024-03-28")]
FOLD_B = [("2024-01-02", "2024-05-31")]

has_data = pytest.mark.skipif(not (CANON / "bars_1m").is_dir() or not (CANON / "index_daily").is_dir(),
                              reason="no canonical bars_1m / index_daily layer in this workspace")


def _canon(x: object) -> str:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), default=str)


@pytest.fixture(scope="module")
def configured_store():
    runtime.configure(Store(CANON))
    yield runtime._get_store()
    runtime.configure(None)


# ----------------------------------------------------------------------------- static obligations
def test_exports_and_model_spec() -> None:
    pkg = __import__("src.strategies.f4_scaffold", fromlist=["x"])
    for name in ("CANDIDATE", "GRID", "MODEL_SPEC", "FEATURES", "FIT", "MODEL_BYTES", "STRATEGY", "FROZEN_MODEL"):
        assert getattr(pkg, name) is getattr(mod, name), name
    assert callable(pkg.FIT) and callable(pkg.MODEL_BYTES) and callable(pkg.STRATEGY)
    ms = mod.MODEL_SPEC
    for k in ("kind", "library", "hyperparams", "target", "seed"):
        assert ms.get(k) not in (None, ""), k
    assert isinstance(ms["hyperparams"], dict) and ms["hyperparams"]["nthread"] == 1
    import xgboost
    assert ms["library"] == f"xgboost=={xgboost.__version__}"
    assert isinstance(ms["seed"], int) and ms["seed"] in mod.SEEDS
    assert isinstance(pkg.FROZEN_MODEL, bytes) and pkg.FROZEN_MODEL
    sig = inspect.signature(mod.STRATEGY)
    assert list(sig.parameters) == ["params", "size_mult", "train", "seed"]
    assert all(sig.parameters[k].kind is inspect.Parameter.KEYWORD_ONLY for k in ("size_mult", "train", "seed"))


def test_features_are_registered_a12_entries() -> None:
    reg = {e["name"]: e for e in yaml.safe_load((REPO / "features" / "registry.yaml").read_text(encoding="utf-8"))}
    assert mod.FEATURES and len(set(mod.FEATURES)) == len(mod.FEATURES)
    tables = set()
    for f in mod.FEATURES:
        assert f in reg, f
        assert all(reg[f].get(k) not in (None, "", [], {}) for k in A12_KEYS), f
        tables |= {i["table"] for i in reg[f]["inputs"]}
        _, _, table, _ = samples.FEATURE_INPUTS[f]
        assert table in {i["table"] for i in reg[f]["inputs"]}
    assert "bars_1m" in tables     # the target (ES.c.0 bars_1m) reads a declared input table


def test_grid_matches_prereg_example() -> None:
    pl = yaml.safe_load(PREREG.read_text(encoding="utf-8"))
    assert _canon(pl["model_spec"]) == _canon(mod.MODEL_SPEC)
    assert list(pl["features"]) == list(mod.FEATURES)
    assert pl["seeds"] == mod.SEEDS and mod.MODEL_SPEC["seed"] in pl["seeds"]
    assert len(mod.GRID) == pl["n_configs_fitted"] == pl["n_configs"]
    assert pl["n_configs_fitted"] >= len(pl["seeds"])
    assert {g["seed"] for g in mod.GRID} <= set(pl["seeds"])
    assert mod.GRID[0] == mod.CANDIDATE
    cand = yaml.safe_load(CANDIDATE_EXAMPLE.read_text(encoding="utf-8"))
    assert cand["family"] == "F4_ml" and cand["fits_in_sample"] is True and cand["scored"] is False
    assert cand["trial_id"] == "INFRA-D-000002" and cand["strategy"] == "src.strategies.f4_scaffold"
    assert pl["run_config"] == cand["config"] and (REPO / cand["config"]).is_file()


def test_package_holds_only_python_files() -> None:
    stray = [p for p in PKG.rglob("*") if p.is_file() and p.suffix not in (".py", ".pyc") and "__pycache__" not in p.parts]
    assert stray == []


def _closure(start: list[Path]) -> set[Path]:
    """Workspace-local modules imported (transitively) by ``start`` (AST, like the judge's import graph)."""
    seen: set[Path] = set()
    todo = list(start)
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module, *(f"{node.module}.{a.name}" for a in node.names)]
            else:
                names = []
            for n in names:
                base = REPO / Path(*n.split("."))
                for cand in (base.with_suffix(".py"), base / "__init__.py"):
                    if cand.is_file():
                        todo.append(cand)
    return seen


def test_no_model_loader_in_import_closure() -> None:
    exempt = {"src/data/store.py", "src/etl/ingest.py", "src/validate/recon.py"}
    files = _closure(sorted(PKG.glob("*.py")))
    assert PKG / "frozen_model.py" in files and REPO / "src" / "features" / "runtime.py" in files
    hits = []
    for f in files:
        rel = str(f.relative_to(REPO))
        if rel in exempt:
            continue
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip().startswith("#") and MODEL_LOAD.search(line):
                hits.append(f"{rel}:{i}")
    assert hits == []


def test_strategy_rejects_unknown_params() -> None:
    with pytest.raises(ValueError):
        mod.STRATEGY({"seed": 11, "depth": 3})


# ----------------------------------------------------------------------------- model layer (no data)
def test_tree_evaluator_matches_xgboost_margin() -> None:
    import xgboost as xgb
    rng = np.random.default_rng(0)
    X = rng.normal(size=(400, 2))
    y = ((X[:, 0] + 0.5 * X[:, 1] + rng.normal(scale=0.5, size=400)) > 0).astype(float)
    X[rng.random(400) < 0.1, 0] = np.nan
    params, rounds = mod._xgb_params(11)
    bst = xgb.train(params, xgb.DMatrix(X, label=y, missing=np.nan, feature_names=list(mod.FEATURES)), num_boost_round=rounds)
    raw = canonical_json_bytes(bst.save_raw("json"))
    m = F4Model.from_bytes(raw)
    Xt = np.vstack([X, [[np.nan, np.nan], [0.0, np.nan], [1e9, -1e9]]])
    ref = bst.predict(xgb.DMatrix(Xt, missing=np.nan, feature_names=list(mod.FEATURES)), output_margin=True)
    got = np.array([m.margin(r) for r in Xt])
    assert np.allclose(got, ref, atol=1e-5)
    assert ((got > 0) == (ref > 0)).all()
    # canonical bytes: sorted keys, re-encoding is the identity; a second identical fit gives the same bytes
    assert canonical_json_bytes(raw) == raw
    bst2 = xgb.train(params, xgb.DMatrix(X, label=y, missing=np.nan, feature_names=list(mod.FEATURES)), num_boost_round=rounds)
    assert canonical_json_bytes(bst2.save_raw("json")) == raw


def test_scaled_qty() -> None:
    assert [mod.scaled_qty(m) for m in (0.25, 0.5, 1, 2, 4)] == [1, 1, 1, 2, 4]
    with pytest.raises(ValueError):
        mod.scaled_qty(0)


# ----------------------------------------------------------------------------- data-backed probes
@has_data
def test_fit_deterministic_fast_and_strategy_trades_it(configured_store) -> None:
    t0 = time.perf_counter()
    a = mod.FIT(FOLD_A, seed=11)
    wall = time.perf_counter() - t0
    assert wall < 60.0, f"one FIT took {wall:.1f} s"
    b = mod.FIT(FOLD_A, seed=11)
    assert mod.MODEL_BYTES(a) == mod.MODEL_BYTES(b)
    s = mod.STRATEGY(train=FOLD_A, seed=11)
    assert s.model_sha256 == hashlib.sha256(mod.MODEL_BYTES(a)).hexdigest()
    assert mod.FIT(FOLD_A, seed=12).sha256 != a.sha256          # re-seed changes the model (subsample)
    assert mod.FIT(FOLD_B, seed=11).sha256 != a.sha256          # train is not ignored


@has_data
def test_fit_reads_only_inputs_up_to_end_plus_one_day(configured_store, monkeypatch) -> None:
    trace: list[tuple[str | None, pd.Timestamp]] = []
    orig = Store.as_of

    def traced(self, T, *a, **k):
        trace.append((k.get("table"), pd.Timestamp(T)))
        return orig(self, T, *a, **k)

    monkeypatch.setattr(Store, "as_of", traced)
    mod.FIT(FOLD_A, seed=11)
    lim = pd.Timestamp(FOLD_A[-1][1], tz="UTC") + pd.Timedelta(days=1)
    assert trace, "FIT made no Store.as_of read"
    assert {t for t, _ in trace} <= {"bars_1m", "index_daily"}
    assert max(T for _, T in trace) <= lim


@has_data
def test_fit_ignores_rows_available_after_cutoff(configured_store, monkeypatch) -> None:
    """The judge's PIT-fit perturbation, in process: every float of a row available after end + 2 days is scaled."""
    base = mod.FIT(FOLD_A, seed=11).sha256
    cut = pd.Timestamp(FOLD_A[-1][1], tz="UTC") + pd.Timedelta(days=2)
    orig = Store.as_of

    def perturbed(self, T, *a, **k):
        df = orig(self, T, *a, **k)
        late = pd.to_datetime(df["available_ts"], utc=True) > cut
        if late.any():
            df = df.copy()
            for c in df.columns:
                if df[c].dtype.kind == "f":
                    df.loc[late, c] = df.loc[late, c] * 1.05
        return df

    monkeypatch.setattr(Store, "as_of", perturbed)
    assert mod.FIT(FOLD_A, seed=11).sha256 == base


@has_data
def test_samples_respect_ranges(configured_store) -> None:
    X, y, dates = samples.build(FOLD_A, mod.FEATURES)
    assert X.shape == (len(y), len(mod.FEATURES)) and len(y) >= mod.MIN_SAMPLES
    lo, hi = (pd.Timestamp(x).date() for x in FOLD_A[0])
    assert min(dates) >= lo and max(dates) < hi
    assert set(np.unique(y)) <= {0.0, 1.0}
    assert np.isfinite(X).mean() > 0.95


@has_data
def test_frozen_model_is_the_default_train_refit(configured_store) -> None:
    run_start = pd.Timestamp(yaml.safe_load((REPO / "configs" / "backtest_infra_d_toy.yaml").read_text())["start"])
    assert mod.default_train_end() < run_start
    refit = mod.MODEL_BYTES(mod.FIT(mod.MODEL_SPEC["default_train"], seed=mod.MODEL_SPEC["seed"]))
    assert refit == mod.FROZEN_MODEL
    assert mod.STRATEGY().model_sha256 == hashlib.sha256(mod.FROZEN_MODEL).hexdigest()


@has_data
def test_two_engine_runs_are_byte_identical(configured_store) -> None:
    from src.backtest.event_driven import run
    cfg = yaml.safe_load((REPO / "configs" / "backtest_infra_d_toy.yaml").read_text(encoding="utf-8"))
    cfg.update(start="2024-03-01", end="2024-03-28", store_root=str(CANON))
    sid = Store(CANON).snapshots()[-1]
    r1 = run(mod.STRATEGY(), sid, dict(cfg), 1)
    r2 = run(mod.STRATEGY(), sid, dict(cfg), 1)
    assert r1.digest() == r2.digest()
    assert r1.orders.reset_index(drop=True).equals(r2.orders.reset_index(drop=True))
    assert r1.fills.reset_index(drop=True).equals(r2.fills.reset_index(drop=True))
    assert (r1.pnl_daily.to_numpy() == r2.pnl_daily.to_numpy()).all()
    f = r1.fills
    assert len(f) >= 20 and set(f["qty"]) == {1}
    # flat at session end: every New York day ends with position 0
    sign = np.where(f["side"] == "buy", 1, -1) * f["qty"]
    day = pd.to_datetime(f["ts"], utc=True).dt.tz_convert("America/New_York").dt.date
    assert (pd.Series(sign.to_numpy()).groupby(day.to_numpy()).sum() == 0).all()
    # size_mult scales every order
    cfg2 = {**cfg, "risk": {"max_abs_position": 2, "max_order_qty": 2}}
    r3 = run(mod.STRATEGY(size_mult=2.0), sid, cfg2, 1)
    assert set(r3.fills["qty"]) == {2} and len(r3.fills) == len(f)
