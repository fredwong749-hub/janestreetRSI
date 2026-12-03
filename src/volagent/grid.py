"""Manifest-first XGBoost grid of the volatility agent (VOL-ML-001, EXPLORATION).

Run::

    uv sync --extra ml
    uv run python -m src.volagent.cache                     # once: base inputs via Store.as_of (~80 s)
    uv run python -m src.volagent.grid --configs src/volagent/configs.yaml --out research/2026-11-15-vol-agent/

Order of operations (each step before the next):

1. read ``configs.yaml``; refuse > ``max_configs`` (16) entries, and refuse a run whose distinct configurations
   together with those already in ``<out>/fit_log.jsonl`` would exceed it;
2. build / load the cached inputs (feature matrix, targets, payoff rows) and compute the unconditional payoff
   baselines and the base-edge flags (no model involved: the F1-000003 rule);
3. write ``manifest.json`` with status ``pre-fit`` (configs, model_spec per the F4 contract, rules, versions,
   snapshot, code sha) and append every configuration to ``fit_log.jsonl``;
4. fit: one process per configuration (``ProcessPoolExecutor``, XGBoost ``nthread`` fixed), CPCV 6 groups / k = 2 /
   5-session embargo with the project's splitter; each split refits on its purged training rows only;
5. evaluate the OOS predictions on every path: signed payoff P&L at 0x / 1x / 2x costs-1.4.0, block Sharpe,
   hit rate, trades, turnover; CSCV PBO, DSR (N = 16 configs and N = all config x payoff variants), MinBTL;
6. write ``heatmap.json`` (deterministic: no timestamps), ``oos_predictions.parquet``, ``summary.md`` and the
   final ``manifest.json`` (wall time, RSS).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import multiprocessing
import os
import platform
import resource
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from src.backtest.stats.cpcv import assemble_paths, cpcv_splits, group_bounds, leakage_count, n_paths
from src.backtest.stats.dsr import dsr, effective_trials, sample_moments
from src.backtest.stats.minbtl import max_trials_for_length, min_backtest_length_years
from src.backtest.stats.pbo import cscv_pbo
from src.volagent import payoffs as PY
from src.volagent import targets as TG
from src.volagent.stats import block_sharpe, blocks

REPO = Path(__file__).resolve().parents[2]
LABEL = ("EXPLORATION - not a scored trial, not a ledger entry. Out-of-sample (CPCV) numbers on an EOD stand-in "
         "(mark-free, no impact term); every PnL is UNVALIDATED. Sole legitimate use: choosing ONE spec to "
         "pre-register later (coordinator's decision), with n_configs_fitted = every configuration listed here.")
REQUIRED = ("id", "target", "feature_set", "seed", "hyperparams")


class GridRefused(ValueError):
    """Raised when a configs file or the study's fit log would break the configuration cap."""


# ------------------------------------------------------------------------------------------- configs / manifest
def load_configs(path: str | Path) -> dict:
    cfg = yaml.safe_load(Path(path).read_text())
    cap = int(cfg.get("max_configs", 16))
    if cap > 16:
        raise GridRefused(f"max_configs {cap} > 16: the study cap is 16 fitted configurations")
    confs = cfg.get("configs") or []
    if len(confs) > cap:
        raise GridRefused(f"{len(confs)} configurations listed > cap {cap}: refusing to fit anything")
    ids = [c.get("id") for c in confs]
    if len(set(ids)) != len(ids):
        raise GridRefused("duplicate configuration ids")
    for c in confs:
        miss = [k for k in REQUIRED if k not in c]
        if miss:
            raise GridRefused(f"configuration {c.get('id')} lacks {miss}")
        if c["target"] not in TG.FITTED:
            raise GridRefused(f"configuration {c['id']}: target {c['target']} is not a fitted target {TG.FITTED}")
    cfg["max_configs"] = cap
    return cfg


def config_hash(c: dict) -> str:
    key = {k: c[k] for k in ("target", "feature_set", "seed", "hyperparams")}
    return hashlib.sha256(json.dumps(key, sort_keys=True, default=str).encode()).hexdigest()[:16]


def model_spec(c: dict, xgb_version: str, nthread: int) -> dict:
    hp = dict(c["hyperparams"])
    hp["nthread"] = nthread
    return {"kind": "xgboost", "library": f"xgboost=={xgb_version}", "hyperparams": hp, "target": c["target"],
            "seed": int(c["seed"])}


def read_fit_log(out: Path) -> list[dict]:
    p = out / "fit_log.jsonl"
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text().splitlines() if line.strip()]


def check_study_cap(cfg: dict, out: Path) -> list[str]:
    """Distinct configuration hashes the study will have fitted after this run (refuses above the cap)."""
    seen = {r["config_hash"] for r in read_fit_log(out)}
    new = {config_hash(c) for c in cfg["configs"]}
    union = sorted(seen | new)
    if len(union) > cfg["max_configs"]:
        raise GridRefused(f"this run would bring the study to {len(union)} distinct fitted configurations "
                          f"(> {cfg['max_configs']}; {len(seen)} already in fit_log.jsonl): refusing")
    return union


def code_sha() -> dict:
    try:
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "src/volagent"], cwd=REPO, capture_output=True,
                               text=True, check=True).stdout.strip()
        return {"commit": sha, "src_volagent_dirty": bool(dirty)}
    except (OSError, subprocess.CalledProcessError):
        return {"commit": None, "src_volagent_dirty": None}


def src_tree_sha() -> str:
    h = hashlib.sha256()
    for p in sorted((REPO / "src" / "volagent").glob("*")):
        if p.is_file() and p.suffix in (".py", ".yaml"):
            h.update(p.name.encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def versions() -> dict:
    import xgboost

    out = {"python": platform.python_version(), "xgboost": xgboost.__version__, "numpy": np.__version__,
           "pandas": pd.__version__}
    try:
        import sklearn
        out["scikit-learn"] = sklearn.__version__
    except ImportError:   # pragma: no cover
        out["scikit-learn"] = None
    return out


# ------------------------------------------------------------------------------------------- inputs
@dataclass
class Inputs:
    X: pd.DataFrame                    # rows = decision dates, all feature columns
    Y: pd.DataFrame                    # target columns
    pays: dict[str, pd.DataFrame]      # payoff -> gross / cost / valid per decision date
    feature_sets: dict[str, list[str]]
    hold: dict[str, int]
    meta: dict


def build_inputs(window: tuple[str, str], var_dir: Path | None = None, rebuild: bool = False) -> Inputs:
    """Feature matrix, targets and payoff rows over ``window`` from the cached base inputs (Store.as_of-derived)."""
    from src.volagent import cache
    from src.volagent import features as FT

    d = var_dir or cache.VAR
    if rebuild or not cache.path("features", d).exists():
        base, X = FT.build(d)
        Y = TG.compute(base)
        pays = PY.compute_all(cache.read("chain", d), base, cache.read("set", d)["set"])
        cache.write("features", X, d)
        cache.write("targets", Y, d)
        for k, v in pays.items():
            cache.write(f"payoff_{k}", v[["gross", "cost", "valid"]], d)
    X = cache.read("features", d)
    Y = cache.read("targets", d)
    pays = {k: cache.read(f"payoff_{k}", d) for k in PY.PAYOFFS}
    lo, hi = pd.Timestamp(window[0]), pd.Timestamp(window[1])
    keep = (X.index >= lo) & (X.index <= hi)
    meta = {"base": cache.base_meta(d) if (d / "base_meta.json").exists() else {}}
    return Inputs(X[keep], Y.reindex(X.index[keep]), {k: v.reindex(X.index[keep]) for k, v in pays.items()},
                  FT.FEATURE_SETS, dict(PY.HOLD), meta)


# ------------------------------------------------------------------------------------------- worker
_W: dict = {}


def peak_rss_gb() -> float:
    """This process's own peak RSS: VmHWM from /proc (ru_maxrss survives fork + exec, so a spawned worker would
    report its parent's peak); falls back to ru_maxrss off Linux."""
    try:
        with open("/proc/self/status") as fh:          # process metadata, not data
            for line in fh:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1]) / 1e6
    except OSError:   # pragma: no cover
        pass
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6


def _init_worker(X: np.ndarray, cols: list[str], Y: dict[str, np.ndarray], fsets: dict[str, list[str]]) -> None:
    _W.update({"X": X, "cols": cols, "Y": Y, "fsets": fsets})


def fit_config(c: dict, cpcv: dict, nthread: int) -> dict:
    """Fit one configuration on every CPCV split; return the OOS predictions per path (P x n)."""
    import xgboost as xgb

    t0 = time.time()
    X, cols, y = _W["X"], _W["cols"], _W["Y"][c["target"]]
    use = [cols.index(f) for f in _W["fsets"][c["feature_set"]]]
    Xs = np.ascontiguousarray(X[:, use], dtype=np.float32)
    n = len(y)
    t1 = TG.t1_index(n, c["target"])
    G, k, emb = int(cpcv["n_groups"]), int(cpcv["k"]), int(cpcv["embargo"])
    splits = cpcv_splits(t1, G, k, emb)
    hp = dict(c["hyperparams"])
    rounds = int(hp.pop("n_estimators"))
    params = {"max_depth": int(hp.pop("max_depth")), "eta": float(hp.pop("learning_rate")),
              "subsample": float(hp.pop("subsample")), "colsample_bytree": float(hp.pop("colsample_bytree")),
              "min_child_weight": float(hp.pop("min_child_weight")), "lambda": float(hp.pop("reg_lambda")),
              "objective": hp.pop("objective"), "tree_method": hp.pop("tree_method"),
              "nthread": int(nthread), "seed": int(c["seed"]), "verbosity": 0}
    if hp:
        raise ValueError(f"unknown hyperparameters {sorted(hp)}")
    split_pred = {}
    gain = np.zeros(len(use))
    n_train = []
    for s in splits:
        tr = s.train_idx[np.isfinite(y[s.train_idx])]
        n_train.append(int(len(tr)))
        dtr = xgb.DMatrix(Xs[tr], label=y[tr], missing=np.nan, feature_names=[f"f{i}" for i in range(len(use))])
        bst = xgb.train(params, dtr, num_boost_round=rounds)
        p = np.full(n, np.nan)
        dte = xgb.DMatrix(Xs[s.test_idx], missing=np.nan, feature_names=[f"f{i}" for i in range(len(use))])
        p[s.test_idx] = bst.predict(dte)
        split_pred[s.split_id] = p
        for kf, v in bst.get_score(importance_type="gain").items():
            gain[int(kf[1:])] += v
    P = n_paths(G, k)
    pred = np.full((P, n), np.nan)
    bounds = group_bounds(n, G)
    for p, path in enumerate(assemble_paths(splits, G, k)):
        for sid, g in path:
            lo, hi = bounds[g]
            pred[p, lo:hi] = split_pred[sid][lo:hi]
    names = _W["fsets"][c["feature_set"]]
    imp = sorted(zip(names, (gain / max(len(splits), 1)).tolist()), key=lambda t: (-t[1], t[0]))
    return {"id": c["id"], "pred": pred, "importance": imp[:10], "n_splits": len(splits),
            "leakage": int(leakage_count(splits, t1)), "n_train_median": int(np.median(n_train)),
            "wall_s": time.time() - t0, "pid": os.getpid(),
            "rss_gb": peak_rss_gb()}


def run_fits(cfg: dict, inp: Inputs, max_workers: int, executor: str = "process") -> list[dict]:
    X = inp.X.to_numpy(np.float64)
    cols = list(inp.X.columns)
    Y = {t: inp.Y[t].to_numpy(np.float64) for t in TG.FITTED}
    args = (X, cols, Y, inp.feature_sets)
    confs = cfg["configs"]
    if executor == "inline":
        _init_worker(*args)
        return [fit_config(c, cfg["cpcv"], cfg["nthread"]) for c in confs]
    ctx = multiprocessing.get_context("spawn")       # no fork of a multi-threaded parent (XGBoost / BLAS threads)
    with ProcessPoolExecutor(max_workers=max_workers, mp_context=ctx, initializer=_init_worker, initargs=args) as ex:
        futs = [ex.submit(fit_config, c, cfg["cpcv"], cfg["nthread"]) for c in confs]
        return [f.result() for f in futs]


# ------------------------------------------------------------------------------------------- evaluation
def _r(x: float | None, nd: int = 6) -> float | None:
    if x is None or not np.isfinite(x):
        return None
    return round(float(x), nd)


def _round_tree(v):
    if isinstance(v, dict):
        return {k: _round_tree(x) for k, x in v.items()}
    if isinstance(v, (float, np.floating)):
        return _r(float(v), 4)
    return v


def positions(pred: np.ndarray) -> np.ndarray:
    """+1 = short the payoff (prediction < 0: realised below implied), -1 = long, 0 = no prediction."""
    return np.where(np.isfinite(pred), np.where(pred < 0, 1.0, -1.0), 0.0)


def path_pnl(pred: np.ndarray, pay: pd.DataFrame, m: float) -> tuple[np.ndarray, np.ndarray]:
    q = positions(pred)
    valid = pay["valid"].to_numpy(bool)
    g = np.nan_to_num(pay["gross"].to_numpy(float))
    c = np.nan_to_num(pay["cost"].to_numpy(float))
    traded = valid & (q != 0)
    return np.where(traded, q * g - np.abs(q) * m * c, 0.0), traded


def evaluate(cfg: dict, inp: Inputs, fits: list[dict]) -> dict:
    mults = [float(m) for m in cfg["cost_multiples"]]
    confs = {c["id"]: c for c in cfg["configs"]}
    fits = sorted(fits, key=lambda f: f["id"])
    payinfo, base_edge = {}, {}
    for k, pay in inp.pays.items():
        bl = PY.baseline_lines(pay, inp.hold[k], tuple(mults))
        best_side = "short" if (bl["short_0x"]["sr"] or -9) >= (bl["long_0x"]["sr"] or -9) else "long"
        t0 = bl[f"{best_side}_0x"]["nw_t"]
        base_edge[k] = bool(t0 is not None and np.isfinite(t0) and t0 >= 2.0)
        payinfo[k] = {"descr": PY.DESCR[k], "hold_sessions": inp.hold[k], "base_edge": base_edge[k],
                      "gross_0x_best_side": best_side,
                      "baselines": {kk: _round_tree(vv) for kk, vv in bl.items()}}
    rows, cells, path_cells, quality = [], [], [], []
    series_1x: dict[tuple[str, str], np.ndarray] = {}
    for f in fits:
        c = confs[f["id"]]
        rows.append({"config_id": c["id"], "target": c["target"], "feature_set": c["feature_set"],
                     "max_depth": int(c["hyperparams"]["max_depth"]), "seed": int(c["seed"]),
                     "group": f"{c['target']} / {c['feature_set']}", "config_hash": config_hash(c)})
        y = inp.Y[c["target"]].to_numpy(float)
        cors, signs = [], []
        for p in range(f["pred"].shape[0]):
            ok = np.isfinite(y) & np.isfinite(f["pred"][p])
            cors.append(float(np.corrcoef(f["pred"][p][ok], y[ok])[0, 1]) if ok.sum() > 2 else float("nan"))
            signs.append(float((np.sign(f["pred"][p][ok]) == np.sign(y[ok])).mean()) if ok.any() else float("nan"))
        frac_short = float(np.mean(positions(f["pred"]) > 0))
        yv = y[np.isfinite(y)]
        quality.append({"config_id": c["id"], "y_negative_rate": _r(float((yv < 0).mean()), 4),
                        "oos_corr_mean": _r(np.nanmean(cors), 4),
                        "oos_sign_hit_mean": _r(np.nanmean(signs), 4), "frac_short": _r(frac_short, 4),
                        "importance_top10": [[n, _r(v, 3)] for n, v in f["importance"]],
                        "leakage_count": f["leakage"], "n_splits": f["n_splits"],
                        "n_train_median": f["n_train_median"]})
        for k, pay in inp.pays.items():
            for m in mults:
                srs, hits, ntr, turn, pnls = [], [], [], [], []
                for p in range(f["pred"].shape[0]):
                    pnl, traded = path_pnl(f["pred"][p], pay, m)
                    sr, _ = block_sharpe(pnl, inp.hold[k])
                    srs.append(sr)
                    hits.append(float((pnl[traded] > 0).mean()) if traded.any() else float("nan"))
                    ntr.append(int(traded.sum()))
                    q = positions(f["pred"][p])
                    turn.append(float(np.mean(np.abs(np.diff(q))) / 2.0))
                    pnls.append(pnl)
                    path_cells.append({"row": c["id"], "col": f"{k}@{m:g}x", "path": p, "sr": _r(sr, 4)})
                avg = np.mean(pnls, axis=0)
                sr_avg, _ = block_sharpe(avg, inp.hold[k])
                if m == 1.0:
                    series_1x[(c["id"], k)] = avg
                cells.append({"row": c["id"], "col": f"{k}@{m:g}x", "payoff": k, "cost_mult": m,
                              "sr_mean": _r(np.nanmean(srs), 4), "sr_min": _r(np.nanmin(srs), 4),
                              "sr_max": _r(np.nanmax(srs), 4), "sr_paths": [_r(s, 4) for s in srs],
                              "sr_path_avg_series": _r(sr_avg, 4), "hit": _r(np.nanmean(hits), 4),
                              "n_trades": int(round(np.mean(ntr))), "turnover": _r(np.mean(turn), 4),
                              "mean_usd_per_trade": _r(float(np.sum(avg) / max(np.mean(ntr), 1)), 2),
                              "informational": not base_edge[k]})
    ids = [r["config_id"] for r in rows]
    # ---- PBO (CSCV, 16 blocks) on path-averaged daily 1x net P&L
    pbo = {}
    for k in inp.pays:
        M = np.column_stack([series_1x[(i, k)] for i in ids])
        pbo[k] = _pbo(M)
    Mall = np.column_stack([series_1x[(i, k)] for k in inp.pays for i in ids])
    pbo["all"] = _pbo(Mall)
    # ---- best / worst cells at 1x and DSR
    one = [c for c in cells if c["cost_mult"] == 1.0 and c["sr_mean"] is not None]
    best = max(one, key=lambda c: (c["sr_mean"], c["row"], c["payoff"]))
    worst = min(one, key=lambda c: (c["sr_mean"], c["row"], c["payoff"]))
    dsr_out = _dsr(best, series_1x, ids, inp, len(cfg["configs"]))
    years = (inp.X.index[-1] - inp.X.index[0]).days / 365.25
    sr_b = best["sr_mean"]
    minbtl = {"years_available": _r(years, 2), "n_configs": len(cfg["configs"]), "n_strategy_variants": len(one),
              "max_trials_at_sr_0.5": max_trials_for_length(years, 0.5),
              "minbtl_years_best_n16": _r(min_backtest_length_years(len(cfg["configs"]), sr_b), 2) if sr_b and sr_b > 0 else None,
              "minbtl_years_best_n_all": _r(min_backtest_length_years(len(one), sr_b), 2) if sr_b and sr_b > 0 else None,
              "max_trials_at_best_sr": max_trials_for_length(years, sr_b) if sr_b and sr_b > 0 else 1}
    qualify = _qualify(cells, base_edge, pbo, dsr_out)
    columns = [{"key": f"{k}@{m:g}x", "payoff": k, "cost_mult": m, "base_edge": base_edge[k]} for k in inp.pays for m in mults]
    return {"label": LABEL, "study": cfg.get("study"), "n_configs_fitted": len(cfg["configs"]),
            "n_strategy_variants": len(one), "cost_version": PY.cost_params().version,
            "impact_note": "no sqrt / Almgren impact term: EOD chains carry no reliable volume (INFRA-A-000014)",
            "window": [str(inp.X.index[0].date()), str(inp.X.index[-1].date())], "n_rows": int(len(inp.X)),
            "cpcv": cfg["cpcv"], "mapping": cfg.get("mapping"), "base_edge_rule": cfg.get("base_edge_rule"),
            "qualify_rule": cfg.get("qualify_rule"), "payoffs": payinfo, "rows": rows, "columns": columns,
            "cells": cells, "path_cells": path_cells, "prediction_quality": quality, "pbo": pbo, "dsr": dsr_out,
            "minbtl": minbtl, "best_1x": best, "worst_1x": worst, "qualify": qualify}


def _pbo(M: np.ndarray) -> dict:
    if M.shape[1] < 2:
        return {"pbo": None, "n_configs": int(M.shape[1]), "note": "PBO needs >= 2 configurations"}
    r = cscv_pbo(M, n_blocks=16)
    return {"pbo": _r(r.pbo, 4), "n_configs": r.n_configs, "n_combinations": r.n_combinations,
            "logit_median": _r(float(np.median(r.logits)), 4),
            "oos_sr_of_is_winner_median": _r(float(np.median(r.oos_sr_winner)), 4)}


def _dsr(best: dict, series: dict, ids: list[str], inp: Inputs, n_conf: int) -> dict:
    k = best["payoff"]
    h = inp.hold[k]
    b = blocks(series[(best["row"], k)], h)
    sr_pp, skew, kurt, n_obs = sample_moments(b)
    ppy = 252.0 / h
    sr_ann = sr_pp * math.sqrt(ppy)
    srs16 = np.array([block_sharpe(series[(i, k)], h)[0] for i in ids])
    srs_all = np.array([block_sharpe(series[(i, kk)], inp.hold[kk])[0] for kk in inp.pays for i in ids])
    out = {"cell": f"{best['row']} {k}@1x", "sr_ann_path_avg_series": _r(sr_ann, 4), "n_obs_blocks": n_obs,
           "skew": _r(skew, 4), "kurt": _r(kurt, 4)}
    for tag, N, arr in (("n16", n_conf, srs16), ("n_all", len(srs_all), srs_all)):
        var = float(np.nanvar(arr, ddof=1))
        try:
            d, sr0 = dsr(sr_ann, n_obs, N, var, skew, kurt, periods_per_year=ppy)
            out[tag] = {"N": N, "var_sr_ann": _r(var, 5), "sr0_ann": _r(sr0 * math.sqrt(ppy), 4), "dsr": _r(d, 4)}
        except ValueError as e:   # pragma: no cover - degenerate moments
            out[tag] = {"N": N, "error": str(e)}
    M = np.column_stack([blocks(series[(i, k)], h) for i in ids])
    nh, rho = effective_trials(M)
    out["effective_trials_payoff"] = {"N_hat": _r(nh, 3), "rho_bar": _r(rho, 3)}
    return out


def _qualify(cells: list[dict], base_edge: dict, pbo: dict, dsr_out: dict) -> dict:
    by = {(c["row"], c["payoff"], c["cost_mult"]): c for c in cells}
    cands = []
    for (row, k, m), c in by.items():
        if m != 1.0:
            continue
        two = by.get((row, k, 2.0))
        reasons = []
        if not base_edge[k]:
            reasons.append("no base edge")
        if not (c["sr_mean"] is not None and c["sr_mean"] >= 0.5):
            reasons.append("mean-path SR@1x < 0.5")
        if not all(s is not None and s > 0 for s in c["sr_paths"]):
            reasons.append("a path SR@1x <= 0")
        if not (two and two["sr_mean"] is not None and two["sr_mean"] > 0):
            reasons.append("SR@2x <= 0")
        if (pbo.get(k) or {}).get("pbo") is None or pbo[k]["pbo"] > 0.5:
            reasons.append("PBO > 0.5")
        if dsr_out["cell"] != f"{row} {k}@1x" or (dsr_out.get("n16") or {}).get("dsr", 0) < 0.95:
            reasons.append("DSR(N=16) < 0.95 or not the best cell")
        cands.append({"cell": f"{row} {k}@1x", "passes": not reasons, "fails": reasons})
    passing = [c["cell"] for c in cands if c["passes"]]
    return {"passing": passing, "n_checked": len(cands),
            "verdict": (f"candidate(s): {passing}" if passing else "nothing qualifies under the pre-committed rule")}


# ------------------------------------------------------------------------------------------- outputs
def write_json(p: Path, obj: dict) -> None:
    p.write_text(json.dumps(obj, indent=1, sort_keys=False, default=str) + "\n")


def summary_md(hm: dict, man: dict) -> str:
    L = [f"# VOL-ML-001 vol-agent XGBoost grid: summary (auto-generated by src/volagent/grid.py)", "",
         f"> **{hm['label']}**", "",
         f"Window {hm['window'][0]} .. {hm['window'][1]} ({hm['n_rows']} decision sessions), CPCV {hm['cpcv']}, "
         f"n_configs_fitted = **{hm['n_configs_fitted']}**, strategy variants evaluated = {hm['n_strategy_variants']} "
         f"(configs x payoffs), costs {hm['cost_version']} ({hm['impact_note']}).", "",
         "## Unconditional baselines (no model; F1-000003 rule)", "",
         "| payoff | trades | short SR 0x | short t 0x | short SR 1x | long SR 0x | long SR 1x | base edge |",
         "|---|---|---|---|---|---|---|---|"]
    for k, p in hm["payoffs"].items():
        b = p["baselines"]
        L.append(f"| {k}: {p['descr']} | {b['n_trades']} | {b['short_0x']['sr']} | {b['short_0x']['nw_t']} | "
                 f"{b['short_1x']['sr']} | {b['long_0x']['sr']} | {b['long_1x']['sr']} | "
                 f"{'YES' if p['base_edge'] else 'no base edge'} |")
    L += ["", "## Heat map at 1x (mean OOS block Sharpe over the 5 CPCV paths; min path in brackets)", "",
          "| config | target | features | depth | seed | " + " | ".join(f"{k}@1x" for k in hm["payoffs"]) + " |",
          "|---|---|---|---|---|" + "---|" * len(hm["payoffs"])]
    by = {(c["row"], c["col"]): c for c in hm["cells"]}
    for r in hm["rows"]:
        vals = []
        for k in hm["payoffs"]:
            c = by[(r["config_id"], f"{k}@1x")]
            vals.append(f"{c['sr_mean']} [{c['sr_min']}]" + (" (info)" if c["informational"] else ""))
        L.append(f"| {r['config_id']} | {r['target']} | {r['feature_set']} | {r['max_depth']} | {r['seed']} | " + " | ".join(vals) + " |")
    b, w = hm["best_1x"], hm["worst_1x"]
    L += ["", f"Best cell at 1x: **{b['row']} {b['col']}** SR {b['sr_mean']} (paths {b['sr_paths']}), hit {b['hit']}, "
          f"trades {b['n_trades']}. Worst: {w['row']} {w['col']} SR {w['sr_mean']}, hit {w['hit']}, trades {w['n_trades']}.", "",
          "## Multiplicity", "",
          f"* PBO (CSCV, 16 blocks, path-averaged daily 1x P&L): " + ", ".join(f"{k} {v['pbo']}" for k, v in hm["pbo"].items()),
          f"* DSR of the best cell ({hm['dsr']['cell']}): N=16 -> {hm['dsr'].get('n16')}, N=all variants -> {hm['dsr'].get('n_all')}",
          f"* MinBTL: {hm['minbtl']}",
          f"* Pre-committed qualify rule: {hm['qualify_rule']}",
          f"* **Verdict: {hm['qualify']['verdict']}**", "",
          "## Prediction quality (OOS, mean over paths)", "",
          "| config | corr(pred, y) | sign hit | base rate y<0 | frac short | top features (gain) |", "|---|---|---|---|---|---|"]
    for q in hm["prediction_quality"]:
        L.append(f"| {q['config_id']} | {q['oos_corr_mean']} | {q['oos_sign_hit_mean']} | {q['y_negative_rate']} | {q['frac_short']} | "
                 + ", ".join(n for n, _ in q["importance_top10"][:5]) + " |")
    L += ["", f"Run: grid wall {man.get('wall_s', {}).get('fit')} s for the fits, RSS {man.get('rss')}.", ""]
    return "\n".join(L)


def run_study(cfg: dict, configs_path: str, out: Path, inp: Inputs, workers: int | None = None,
              executor: str = "process", t_inputs: float = 0.0) -> tuple[dict, dict]:
    """Steps 3-6 of the module docstring on already-built inputs; returns (heatmap, manifest)."""
    t_start = time.time()
    out.mkdir(parents=True, exist_ok=True)
    union = check_study_cap(cfg, out)
    ver = versions()
    workers = workers or max(1, min(len(cfg["configs"]), (os.cpu_count() or 2) // max(cfg["nthread"], 1)))
    man = {"study": cfg.get("study"), "label": LABEL, "status": "pre-fit",
           "configs_file": os.path.relpath(configs_path, REPO) if Path(configs_path).is_absolute() else configs_path,
           "n_configs_fitted": len(union), "max_configs": cfg["max_configs"], "code": code_sha(),
           "src_volagent_tree_sha256": src_tree_sha(), "versions": ver,
           "snapshot_id": inp.meta.get("base", {}).get("snapshot_id"), "base_inputs": inp.meta.get("base"),
           "window": cfg["window"], "cpcv": cfg["cpcv"], "cost_version": PY.cost_params().version,
           "cost_multiples": cfg["cost_multiples"], "mapping": cfg.get("mapping"),
           "base_edge_rule": cfg.get("base_edge_rule"), "qualify_rule": cfg.get("qualify_rule"),
           "feature_matrix": {"rows": int(inp.X.shape[0]), "columns": int(inp.X.shape[1]),
                              "sets": {k: len(v) for k, v in inp.feature_sets.items()}},
           "feature_sets": inp.feature_sets,
           "configs": [{"id": c["id"], "feature_set": c["feature_set"], "config_hash": config_hash(c),
                        "model_spec": model_spec(c, ver["xgboost"], cfg["nthread"])} for c in cfg["configs"]],
           "executor": {"kind": executor, "max_workers": workers, "xgboost_nthread": cfg["nthread"],
                        "cpu_count": os.cpu_count()}}
    write_json(out / "manifest.json", man)
    run_id = hashlib.sha256(f"{time.time()}-{os.getpid()}".encode()).hexdigest()[:12]
    with (out / "fit_log.jsonl").open("a") as fh:
        for c in cfg["configs"]:
            fh.write(json.dumps({"run_id": run_id, "config_id": c["id"], "config_hash": config_hash(c),
                                 "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                 "src_volagent_tree_sha256": man["src_volagent_tree_sha256"]}) + "\n")
    t0 = time.time()
    fits = run_fits(cfg, inp, workers, executor)
    t_fit = time.time() - t0
    t0 = time.time()
    hm = evaluate(cfg, inp, fits)
    t_eval = time.time() - t0
    write_json(out / "heatmap.json", hm)
    pred_rows = []
    for f in sorted(fits, key=lambda f: f["id"]):
        for p in range(f["pred"].shape[0]):
            pred_rows.append(pd.Series(f["pred"][p], index=inp.X.index, name=f"{f['id']}_p{p}"))
    pd.concat(pred_rows, axis=1).astype(np.float32).to_parquet(out / "oos_predictions.parquet")
    workers_rss: dict[int, float] = {}
    for f in fits:
        workers_rss[f["pid"]] = max(workers_rss.get(f["pid"], 0.0), f["rss_gb"])
    parent = peak_rss_gb()
    extra = sum(v for k, v in workers_rss.items() if k != os.getpid())
    man.update({"status": "complete", "run_id": run_id,
                "wall_s": {"inputs": round(t_inputs, 1), "fit": round(t_fit, 1), "evaluate": round(t_eval, 1),
                           "total": round(time.time() - t_start + t_inputs, 1),
                           "per_config": {f["id"]: round(f["wall_s"], 2) for f in fits}},
                "rss": {"parent_peak_gb": round(parent, 3), "n_worker_processes": len(workers_rss),
                        "worker_peak_gb_max": round(max(workers_rss.values()), 3),
                        "total_bound_gb": round(parent + extra, 3)},
                "outputs": ["heatmap.json", "oos_predictions.parquet", "summary.md", "fit_log.jsonl"]})
    write_json(out / "manifest.json", man)
    notes = out / "notes.md"                          # hand-written reading of the run, appended verbatim
    (out / "summary.md").write_text(summary_md(hm, man) + ("\n" + notes.read_text() if notes.exists() else ""))
    return hm, man


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--configs", default="src/volagent/configs.yaml")
    ap.add_argument("--out", default="research/2026-11-15-vol-agent")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--rebuild", action="store_true", help="rebuild the cached feature matrix / payoffs")
    ap.add_argument("--executor", choices=("process", "inline"), default="process")
    a = ap.parse_args(argv)
    cfg = load_configs(a.configs)
    out = Path(a.out)
    check_study_cap(cfg, out)                         # refuse before building anything
    t0 = time.time()
    inp = build_inputs(tuple(cfg["window"]), rebuild=a.rebuild)
    hm, man = run_study(cfg, a.configs, out, inp, a.workers, a.executor, t_inputs=time.time() - t0)
    print(json.dumps({"best_1x": {k: hm["best_1x"][k] for k in ("row", "col", "sr_mean", "hit", "n_trades")},
                      "pbo": hm["pbo"], "dsr": hm["dsr"], "qualify": hm["qualify"]["verdict"],
                      "wall_s": man["wall_s"], "rss": man["rss"]}, indent=1))
    return 0


if __name__ == "__main__":   # pragma: no cover
    sys.exit(main())
