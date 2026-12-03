"""RSI-MONET-001 diagnostics: the strategy's own signal s for every NYSE session in [start, end] (no labels, no PnL).

Same code path as the engine strategy (ctx_adapter.Forecaster at each D's trading cutoff on Store.as_of). Output: a
CSV with date, s, h_rth, iv2_cc, spot, iv_method, chain_date, explore (h1s1 explore-zone membership).

    PYTHONPATH=. .venv/bin/python scripts/rsi_monet_v006/signals.py --start 2010-01-04 --end 2023-12-29 --out <csv>
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import pandas as pd

from src.data.store import Store
from src.strategies.rsi_monet_v006 import ctx_adapter as ca

ROOT = Path(__file__).resolve().parents[2]
ZONES = Path.home() / "quant/harness-eval/eval/rsi/zones/h1s1/explore.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2010-01-04")
    ap.add_argument("--end", default="2023-12-29")
    ap.add_argument("--out", required=True)
    ap.add_argument("--store", default=str(ROOT / "data/canonical"))
    a = ap.parse_args()
    explore = {s["date"] for s in json.loads(ZONES.read_text())["samples"]}
    st = Store(a.store)
    fc = ca.Forecaster()
    days = [d for d in fc.cal.known_at(pd.Timestamp(a.end).date())
            if pd.Timestamp(a.start).date() <= d <= pd.Timestamp(a.end).date()]
    rows, t0 = [], time.time()
    for i, d in enumerate(days):
        o = fc.forecast(ca.StoreSource(st, ca.trading_cutoff(d)), d)
        iv = o["stages"]["implied_var"]
        rows.append({"date": d.isoformat(), "s": o["s"], "h_rth": o["h_rth"], "iv2_cc": o["iv2_cc"], "spot": o["spot"],
                     "iv_method": iv["iv_method"], "chain_date": iv["chain_date"],
                     "explore": d.isoformat() in explore})
        if i % 250 == 0:
            print(f"{i}/{len(days)} {d} {time.time() - t0:.0f}s", flush=True)
    pd.DataFrame(rows).to_csv(a.out, index=False)
    print(f"wrote {len(rows)} rows -> {a.out}")


if __name__ == "__main__":
    main()
