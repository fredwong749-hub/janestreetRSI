"""Seed the run registry with real engine runs of the three toy strategies (origin "seed").

    uv run python -m dashboard.api.seed [--timeout-min 20]

Runs one at a time (clean wall times), each through the runs adapter (= the same subprocess as POST /api/backtest/runs).
A run exceeding the timeout is cancelled and recorded as such. Prints one JSON line per run.
"""
from __future__ import annotations

import argparse
import json
import time

from dashboard.api.services import Services
from dashboard.api.settings import Settings

SEEDS = (("toy_fixed", "configs/backtest_toy.yaml"), ("toy_mixed", "configs/backtest_toy_mixed.yaml"),
         ("infra_d_toy", "configs/backtest_infra_d_toy.yaml"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeout-min", type=float, default=20.0)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args(argv)
    s = Services.build(Settings.from_env())
    s.jobs.max_concurrent = 1
    s.manifests.load()
    rc = 0
    for strategy, cfg in SEEDS:
        t0 = time.monotonic()
        ids = s.runs.create(strategy, cfg, a.seed, None, origin="seed")
        state = s.jobs.wait(ids["job_id"], timeout=a.timeout_min * 60)
        if state not in ("succeeded", "failed", "cancelled"):
            s.jobs.cancel(ids["job_id"])
            state = s.jobs.wait(ids["job_id"], timeout=60)
            s.registry.update_run(ids["run_id"], error=f"cancelled after the {a.timeout_min:g} min seed cap")
        run = s.registry.get_run(ids["run_id"]) or {}
        rc |= 0 if run.get("state") == "succeeded" else 1
        print(json.dumps({"run_id": ids["run_id"], "strategy": strategy, "config": cfg, "state": run.get("state"),
                          "wall_s": run.get("wall_s"), "seed_loop_s": round(time.monotonic() - t0, 1),
                          "net_pnl": (run.get("stats") or {}).get("net_pnl"),
                          "sharpe_annual": (run.get("stats") or {}).get("sharpe_annual"), "error": run.get("error")}),
              flush=True)
    s.registry.close()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
