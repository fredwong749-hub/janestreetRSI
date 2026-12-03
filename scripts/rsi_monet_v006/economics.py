"""RSI-MONET-001 economics of the ENGINE run (diagnostics next to the judge's verdict; the judge's numbers are the score).

Runs the event-driven engine once on the candidate (or ``--k-quantile``; ``--k-quantile 0`` = the UNSCORED baseline
"short whenever s < 0", i.e. the unconditional short on 95 % of days, which separates the signal from the variance risk
premium) and reports: gross / net / 2x Sharpe (costs linear in the per-fill half_spread + impact + fees, the judge's
convention), cost anatomy by leg (options vs ES hedge; half spread, impact, fees), and the daily book P&L by |s|
bucket of the decision it belongs to (the P&L settled on session t belongs to the decision of the previous session).

    PYTHONPATH=. .venv/bin/python scripts/rsi_monet_v006/economics.py --signals <csv> --out <json> [--k-quantile 0.75]
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from src.backtest.event_driven import run
from src.strategies.rsi_monet_v006 import ctx_adapter as ca
from src.strategies.rsi_monet_v006 import strategy as stg

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = "0cd7bc2ce8551492551d64275733b4917ee3560b13ac86c1a4ddfdbe905ff4eb"
CONFIG = ROOT / "configs/backtest_rsi_monet_v006.yaml"


def sr(x: np.ndarray) -> float | None:
    sd = x.std(ddof=1)
    return float(x.mean() / sd * math.sqrt(252)) if sd > 0 else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--signals", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--k-quantile", type=float, default=float(stg.CANDIDATE["k_quantile"]))
    a = ap.parse_args()
    if a.k_quantile == 0.0:
        stg.K_BY_QUANTILE[0.0] = 0.0          # UNSCORED baseline only (not in GRID)
    t0 = time.time()
    r = run(stg.STRATEGY({"k_quantile": a.k_quantile}), SNAPSHOT, str(CONFIG), 1)
    wall = time.time() - t0
    cash0 = float(yaml.safe_load(CONFIG.read_text())["initial_cash"])
    net = r.pnl_daily.astype(float)
    net.index = pd.to_datetime(net.index).strftime("%Y-%m-%d")
    f = r.fills.copy()
    f["date"] = pd.to_datetime(f["ts"], utc=True).dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")
    f["leg"] = np.where(f["instrument"].astype(str).str.startswith("SPXO"), "options", "es_hedge")
    for c in ("half_spread", "impact", "fees", "cost_as_cash"):
        f[c] = f[c].astype(float) if c in f.columns else 0.0
    f["cost"] = f["half_spread"] + f["impact"] + f["fees"]
    cday = f.groupby("date")["cost"].sum().reindex(net.index, fill_value=0.0)
    gross = net + cday
    ret = {m: (gross - m * cday).to_numpy() / cash0 for m in (0, 1, 2, 3)}
    anat = f.groupby("leg")[["half_spread", "impact", "fees", "cost_as_cash"]].sum().round(2).to_dict("index")
    sig = pd.read_csv(a.signals).set_index("date")
    k = stg.K_BY_QUANTILE[a.k_quantile]
    cal = ca.Calendar.from_payload(ca.calendar_payload())
    sess = sorted(d.isoformat() for d in cal.known_at(pd.Timestamp("2023-12-29").date()))
    prev = {sess[i]: sess[i - 1] for i in range(1, len(sess))}
    dec = pd.Series({t: prev.get(t) for t in net.index})
    s_dec = dec.map(sig["s"])
    buckets = [(0, stg.K_BY_QUANTILE[0.5]), (stg.K_BY_QUANTILE[0.5], stg.K_BY_QUANTILE[0.75]),
               (stg.K_BY_QUANTILE[0.75], stg.K_BY_QUANTILE[0.9]), (stg.K_BY_QUANTILE[0.9], math.inf)]
    by = []
    for lo, hi in buckets:
        m = (s_dec.abs() >= lo) & (s_dec.abs() < hi) & (s_dec.abs() > k)
        g = gross[m.to_numpy()]
        by.append({"abs_s": [lo, hi], "n_days": int(m.sum()), "hit_gross": float((g > 0).mean()) if len(g) else None,
                   "mean_gross": float(g.mean()) if len(g) else None,
                   "mean_cost": float(cday[m.to_numpy()].mean()) if len(g) else None})
    ex = dec.map(sig["explore"]).fillna(False).astype(bool).to_numpy()
    out = {"k_quantile": a.k_quantile, "k": k, "scored": a.k_quantile in (0.5, 0.75, 0.9),
           "engine_wall_s": round(wall, 1), "n_days": int(len(net)), "fills": int(len(f)),
           "fills_by_leg": f["leg"].value_counts().to_dict(),
           "orders_status": r.orders["status"].value_counts().to_dict(),
           "sr_gross_0x": sr(ret[0]), "sr_net_1x": sr(ret[1]), "sr_2x": sr(ret[2]), "sr_3x": sr(ret[3]),
           "total_gross": float(gross.sum()), "total_net": float(net.sum()), "total_cost": float(cday.sum()),
           "cost_anatomy_usd": anat,
           "by_abs_s_of_decision": by,
           "explore_split_net_1x": {"explore": {"n": int(ex.sum()), "sr": sr(ret[1][ex]), "total": float(net[ex].sum())},
                                    "not_explore": {"n": int((~ex).sum()), "sr": sr(ret[1][~ex]), "total": float(net[~ex].sum())}},
           "by_year_net": {y: float(v) for y, v in net.groupby(net.index.str[:4]).sum().items()},
           "digest": r.digest()}
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
