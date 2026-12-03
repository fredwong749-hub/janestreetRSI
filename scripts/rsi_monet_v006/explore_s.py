"""RSI-MONET-001: the explore-zone distribution of the trading signal s (k preregistration; no PnL, no labels).

For every h1s1 explore date D (eval/rsi/zones/h1s1/explore.json of the frozen judge, read-only), v006 is run at D's
trading cutoff through the strategy's own ctx adapter (src/strategies/rsi_monet_v006/ctx_adapter.py) on
Store.as_of(cutoff); s = ln h_rth - ln((1 - phi) IV2_cc). Writes docs/knowledge/RSI-R/explore_s.json: per-date s, the
quantiles of |s| at the preregistered levels, and the sign shares. Reads nothing after D's cutoff.

    PYTHONPATH=. .venv/bin/python scripts/rsi_monet_v006/explore_s.py [--zones <explore.json>] [--out <json>]
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd

from src.data.store import Store
from src.strategies.rsi_monet_v006 import ctx_adapter as ca

ZONES = Path.home() / "quant/harness-eval/eval/rsi/zones/h1s1/explore.json"
LEVELS = (0.5, 0.75, 0.9)        # source: preregistered k set (docs/knowledge/RSI-R/RSI-R-000001.md)
ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zones", default=str(ZONES))
    ap.add_argument("--out", default=str(ROOT / "docs/knowledge/RSI-R/explore_s.json"))
    ap.add_argument("--store", default=str(ROOT / "data/canonical"))
    a = ap.parse_args()
    z = json.loads(Path(a.zones).read_text())
    dates = sorted({s["date"] for s in z["samples"]})
    st = Store(a.store)
    fc = ca.Forecaster()
    rows = []
    t0 = time.time()
    for i, d in enumerate(dates):
        T = ca.trading_cutoff(d)
        o = fc.forecast(ca.StoreSource(st, T), d)
        iv = o["stages"]["implied_var"]
        rows.append({"date": d, "s": o["s"], "h_rth": o["h_rth"], "iv2_cc": o["iv2_cc"],
                     "iv_method": iv["iv_method"], "iv_expiry": iv["iv_expiry"], "iv_tau": iv["iv_tau"],
                     "chain_date": iv["chain_date"], "used_iv": bool(o["stages"]["combine"]["used_iv"])})
        if i % 100 == 0:
            print(f"{i}/{len(dates)} {d} s={o['s']:.4f} {time.time() - t0:.0f}s", flush=True)
    s = np.array([r["s"] for r in rows], float)
    fin = s[np.isfinite(s)]
    absq = {str(q): float(np.quantile(np.abs(fin), q)) for q in LEVELS}
    out = {"split_id": z.get("split_id"), "zone": "explore", "n_dates": len(dates), "n_finite": int(len(fin)),
           "cutoff_rule": "scheduled NYSE close of D (16:00 / 13:00 ET), IV2 from the D-1 16:00 chain",
           "abs_s_quantiles": absq,
           "s_mean": float(fin.mean()), "s_sd": float(fin.std(ddof=1)), "s_median": float(np.median(fin)),
           "share_s_neg": float((fin < 0).mean()),
           "share_long": {q: float((fin > k).mean()) for q, k in absq.items()},
           "share_short": {q: float((fin < -k).mean()) for q, k in absq.items()},
           "rows": rows}
    Path(a.out).write_text(json.dumps(out, indent=1, default=lambda x: None if isinstance(x, float) and math.isnan(x) else x) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))


if __name__ == "__main__":
    main()
