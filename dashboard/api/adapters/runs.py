"""Backtest run registry: a run = one engine subprocess

    uv run --no-sync python -m src.backtest.event_driven --strategy S --config C --seed N --snapshot ID --out dashboard/var/runs/<run_id>

On exit the engine's ``summary.json`` is parsed into the registry; the per-run artifacts (fills / orders / positions /
settlements / pnl_daily parquet written by ``Result.write``) are the dashboard's OWN outputs under ``dashboard/var``
and are read back for the run pages. Everything here is player-side PnL: UNVALIDATED.
"""
from __future__ import annotations

import json
import math
import re
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from dashboard.api.adapters.store import frame_columns, json_value
from dashboard.api.jobs import JobRunner
from dashboard.api.registry import Registry, utcnow

ARTIFACTS = ("fills", "orders", "positions", "settlements")
STAT_KEYS = ("net_pnl", "gross_pnl", "costs_paid", "fees", "turnover", "n_fills", "n_orders", "n_rejected", "n_bars")
_NAME = re.compile(r"^[A-Za-z0-9_]+$")


def sharpe_annual(pnl: np.ndarray) -> float | None:
    """mean / std (ddof 1) * sqrt(252) of the daily PnL series (scale-free, so dollars are fine)."""
    if len(pnl) < 2:
        return None
    sd = float(np.std(pnl, ddof=1))
    if sd == 0 or not math.isfinite(sd):
        return None
    return float(np.mean(pnl) / sd * math.sqrt(252))


def pnl_series(pnl_daily: pd.Series) -> dict[str, list[Any]]:
    pnl = pnl_daily.to_numpy(dtype="float64")
    cum = np.cumsum(pnl)
    peak = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    dd = cum - peak
    dates = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in pnl_daily.index]
    return {"dates": dates, "pnl": pnl.tolist(), "cum": cum.tolist(), "drawdown": dd.tolist()}


def read_pnl_daily(out_dir: Path) -> pd.Series:
    p = out_dir / "pnl_daily.parquet"
    df = pd.read_parquet(p)
    s = df["pnl"] if "pnl" in df else df.iloc[:, 0]
    return s.sort_index()


class RunsService:
    def __init__(self, settings: Any, registry: Registry, jobs: JobRunner, manifests: Any) -> None:
        self.s = settings
        self.reg = registry
        self.jobs = jobs
        self.manifests = manifests
        self.dir = settings.var / "runs"
        self.dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ create
    def validate(self, strategy: str, config_path: str) -> Path:
        if not _NAME.match(strategy) or not (self.s.repo / "src" / "strategies" / strategy / "strategy.py").is_file():
            raise ValueError(f"unknown strategy {strategy!r} (expected a dir src/strategies/<name>/strategy.py)")
        from dashboard.api.adapters.configs import safe_path

        return safe_path(self.s.repo, config_path, ("configs",), (".yaml", ".yml"))

    def create(self, strategy: str, config_path: str, seed: int, snapshot_id: str | None, origin: str = "ui") -> dict[str, str]:
        cfg = self.validate(strategy, config_path)
        rel_cfg = cfg.relative_to(self.s.repo.resolve()).as_posix()
        from src.backtest.event_driven import ENGINE_VERSION, config_hash, load_config

        try:
            chash: str | None = config_hash(load_config(cfg))
        except Exception:
            chash = None
        if snapshot_id is None and self.manifests.current is not None:
            snapshot_id = self.manifests.current.snapshot_id
        if snapshot_id is None:
            ids = self.manifests.ids()
            snapshot_id = ids[-1] if ids else None
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        run_id = f"{ts}-{strategy}-s{seed}-{uuid.uuid4().hex[:4]}"
        out = self.dir / run_id
        argv = self.argv(strategy, rel_cfg, seed, snapshot_id, out)
        env = {"EVAL_WS": str(self.s.eval_ws)} if self.s.eval_ws else {}
        self.reg.insert_run({"run_id": run_id, "strategy": strategy, "config_path": rel_cfg, "config_hash": chash,
                             "snapshot_id": snapshot_id, "seed": int(seed), "engine_version": ENGINE_VERSION,
                             "state": "queued", "out_dir": str(out), "origin": origin})
        job_id = self.jobs.submit("backtest", argv, run_id, cwd=self.s.repo, env=env, on_exit=self._on_exit)
        self.reg.update_run(run_id, job_id=job_id)
        j = self.reg.get_job(job_id)
        if j and j["state"] == "running":
            self.reg.update_run(run_id, state="running", started_at=j["started_at"])
        return {"run_id": run_id, "job_id": job_id}

    def argv(self, strategy: str, config: str, seed: int, snapshot_id: str | None, out: Path) -> list[str]:
        if self.s.run_argv_override:
            return [a.format(strategy=strategy, config=config, seed=seed, snapshot=snapshot_id or "", out=str(out))
                    for a in self.s.run_argv_override]
        uv = shutil.which("uv")
        head = [uv, "run", "--no-sync", "python"] if uv else [sys.executable]
        tail = ["-m", "src.backtest.event_driven", "--strategy", strategy, "--config", config, "--seed", str(seed),
                "--out", str(out)]
        if snapshot_id:
            tail += ["--snapshot", snapshot_id]
        return [*head, *tail]

    def _on_exit(self, job_id: str, rc: int | None, state: str) -> None:
        run = self.reg.run_by_job(job_id)
        if run is None:
            return
        job = self.reg.get_job(job_id) or {}
        fields: dict[str, Any] = {"finished_at": utcnow(), "started_at": run.get("started_at") or job.get("started_at")}
        if fields["started_at"]:
            fields["wall_s"] = round((datetime.fromisoformat(fields["finished_at"])
                                      - datetime.fromisoformat(fields["started_at"])).total_seconds(), 1)
        out = Path(run["out_dir"])
        summ = out / "summary.json"
        if state == "succeeded" and summ.is_file():
            s = json.loads(summ.read_text())
            fields.update(state="succeeded", stats=self._stats(s, out), config_hash=s.get("config_hash") or run.get("config_hash"),
                          snapshot_id=s.get("snapshot_id") or run.get("snapshot_id"),
                          engine_version=s.get("engine_version") or run.get("engine_version"))
        else:
            fields["state"] = "cancelled" if state == "cancelled" else "failed"
            tail = self.jobs.tail(job_id, 5)
            fields["error"] = (f"exit {rc}: " + " | ".join(tail))[:2000] if state != "cancelled" else "cancelled"
        self.reg.update_run(run["run_id"], **fields)

    @staticmethod
    def _stats(summary: dict[str, Any], out: Path) -> dict[str, Any]:
        st = summary.get("stats") or {}
        stats = {k: st.get(k) for k in STAT_KEYS}
        try:
            s = read_pnl_daily(out)
            stats["sharpe_annual"] = sharpe_annual(s.to_numpy(dtype="float64"))
            dd = pnl_series(s)["drawdown"]
            stats["max_drawdown"] = float(min(dd)) if dd else 0.0
        except (OSError, KeyError, ValueError):
            stats["sharpe_annual"] = stats["max_drawdown"] = None
        return stats

    # ------------------------------------------------------------------ read
    def summary(self, run: dict[str, Any]) -> dict[str, Any]:
        state = run["state"]
        if state in ("queued", "running") and run.get("job_id"):
            j = self.reg.get_job(run["job_id"])
            if j and j["state"] == "running" and state == "queued":
                state = "running"
                self.reg.update_run(run["run_id"], state="running", started_at=j["started_at"])
                run["started_at"] = j["started_at"]
        return {"run_id": run["run_id"], "strategy": run["strategy"], "config_path": run["config_path"],
                "config_hash": run.get("config_hash"), "snapshot_id": run.get("snapshot_id"), "seed": int(run["seed"]),
                "engine_version": run.get("engine_version"), "state": state, "started_at": run.get("started_at"),
                "finished_at": run.get("finished_at"), "out_dir": self._rel(run["out_dir"]), "stats": run.get("stats"),
                "origin": run["origin"], "job_id": run.get("job_id"), "wall_s": run.get("wall_s"), "error": run.get("error")}

    def _rel(self, p: str) -> str:
        try:
            return Path(p).relative_to(self.s.repo).as_posix()
        except ValueError:
            return p

    def get(self, run_id: str) -> dict[str, Any]:
        run = self.reg.get_run(run_id)
        if run is None:
            raise KeyError(run_id)
        return run

    def detail(self, run_id: str) -> dict[str, Any]:
        run = self.get(run_id)
        out = self.summary(run)
        p = Path(run["out_dir"]) / "summary.json"
        summ = json.loads(p.read_text()) if p.is_file() else None
        st = (summ or {}).get("stats") or {}
        out.update(summary=summ, timing=(summ or {}).get("timing"), pnl_by_instrument=st.get("pnl_by_instrument"),
                   costs_by_instrument=st.get("costs_by_instrument"), final_positions=st.get("final_positions"))
        return out

    def pnl(self, run_id: str) -> dict[str, Any]:
        run = self.get(run_id)
        out = Path(run["out_dir"])
        if not (out / "pnl_daily.parquet").is_file():
            raise FileNotFoundError(f"run {run_id} has no pnl_daily.parquet (state {run['state']})")
        return pnl_series(read_pnl_daily(out))

    def artifact(self, run_id: str, name: str, offset: int, limit: int, instrument: str | None) -> dict[str, Any]:
        if name not in ARTIFACTS:
            raise KeyError(name)
        run = self.get(run_id)
        p = Path(run["out_dir"]) / f"{name}.parquet"
        if not p.is_file():
            raise FileNotFoundError(f"run {run_id} has no {name}.parquet (state {run['state']})")
        df = pd.read_parquet(p)
        if df.index.name is not None or not isinstance(df.index, pd.RangeIndex):
            df = df.reset_index()
        if instrument and "instrument" in df:
            df = df[df["instrument"] == instrument]
        total = len(df)
        page = df.iloc[offset: offset + limit]
        cols = [page[c].tolist() for c in page.columns]
        items = [{str(c): json_value(v) for c, v in zip(page.columns, row)} for row in zip(*cols)] if cols else []
        return {"items": items, "total": total, "offset": offset, "limit": limit, "columns": frame_columns(df)}

    def cost_split(self, run_id: str) -> dict[str, float]:
        run = self.get(run_id)
        p = Path(run["out_dir"]) / "fills.parquet"
        if not p.is_file():
            return {"half_spread": 0.0, "impact": 0.0, "fees": 0.0}
        f = pd.read_parquet(p, columns=["half_spread", "impact", "fees"])
        return {k: float(math.fsum(f[k].astype(float).tolist())) for k in ("half_spread", "impact", "fees")}
