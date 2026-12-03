"""F3-000006r R3 step 2: one engine run per member (rules 59e9b9f on card d286e63). Reads the decisions written by
``f3_000006r_k1.py`` (scratchpad pickle; every input asserted <= the decision clock there), builds the order lists, runs
``event_driven.run`` with quote fills and saves the Result frames to the scratchpad for ``f3_000006r_book.py``.
Usage: ``uv run python f3_000006r_run.py G0|G1|G2 [--smoke]`` (one member per process: RAM).
"""
from __future__ import annotations

import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quote_lib as Q  # noqa: E402
import wing_lib as W  # noqa: E402
import quote_book as B  # noqa: E402

DEC = W.SCRATCH / "f3_000006r_decisions.pkl"


def cycles_for(member: str, dec: dict) -> list[B.Cycle]:
    out = []
    for T, d in sorted(dec.items()):
        if member == "G2" and not (d["sig2_band_D"] - d["har_fc"] > 0):
            continue
        legs = d["legs_h2"] if member == "G1" else d["legs_h1"]
        L = [(B.opt_id(T, l.cp, l.K), l.sign * l.qty, l.kind, l.kind == "short", l.cp, l.K) for l in legs]
        out.append(B.Cycle(T, d["D"], d["E"], L, float(d["sigma_atm_q"])))
    return out


def main() -> None:
    member = sys.argv[1]
    smoke = "--smoke" in sys.argv
    with DEC.open("rb") as fh:
        dec = pickle.load(fh)["dec"]
    base, _, _ = W.load_all2()
    cyc = cycles_for(member, dec)
    start, end = "2020-01-02", "2025-06-20"
    if smoke:
        cyc = [c for c in cyc if pd.Timestamp("2024-06-01") <= c.T <= pd.Timestamp("2024-08-16")]
        start, end = "2024-05-01", "2024-08-16"
    sess = base.sess[(base.sess >= start) & (base.sess <= end)]
    close_mod = {d: int(m) for d, m in base.last_mod.items() if pd.Timestamp(start) <= d <= pd.Timestamp(end)}
    del base
    res, strat, cfg, wall, rss = B.run_book(cyc, list(sess), close_mod, start, end)
    out = W.SCRATCH / f"f3_000006r_{member}{'_smoke' if smoke else ''}.pkl"
    with out.open("wb") as fh:
        pickle.dump({"pnl_daily": res.pnl_daily, "fills": res.fills, "settlements": res.settlements, "orders": res.orders,
                     "stats": res.stats, "config_hash": res.config_hash, "snapshot_id": res.snapshot_id,
                     "engine_version": res.engine_version, "digest": res.digest(), "log": strat.log,
                     "cycles": cyc, "wall": wall, "rss_gb": rss, "n_instruments": len(cfg["instruments"])}, fh)
    print(f"{member}: wall {wall:.0f} s, peak RSS {rss:.2f} GB, instruments {len(cfg['instruments'])}, net "
          f"{res.stats['net_pnl']:.0f}, fills {len(res.fills)}, quotes {res.stats.get('quotes')}, log late "
          f"{strat.log['late_decisions']}, cancelled {len(strat.log['cancelled'])}, hedge days {strat.log['hedge_days']}")


if __name__ == "__main__":
    main()
