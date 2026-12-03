"""L2-MODULE order-only smoke (brief section 2, step 3; H2 rule 5: every Store.as_of here is at T <= 2017-12-31
23:59:59 UTC, enforced below on the config's end). Runs configs/backtest_l2_smoke_2015_2017.yaml through the engine
and prints ORDERS and FILLS only (ts, instrument, side, qty, price, tag), the order / fill counts per instrument, the
first weekly decision with a valid z, the number of roll-week exits, the contract list, and the count of weekly
decision instants at which the strategy's ctx feature path equals the registry runtime's value (ruling 3 check:
counts, never a value). NO PnL, return, Sharpe, regression or K-line number is computed or printed: the result's
pnl / positions / summary are never read; orders.parquet and fills.parquet are written to --out (scratch) only.
Usage: uv run python docs/knowledge/F3/scripts/l2_smoke_orders.py --size-mult 1.0 --out <scratch dir> [--check-feature N]
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))
from src.backtest.event_driven import _default_store, _first_visible_index, run  # noqa: E402
from src.etl import sessions as ses  # noqa: E402
from src.features import runtime  # noqa: E402
from src.strategies.l2_vx_second_fwdvar import strategy as mod  # noqa: E402

CAP = pd.Timestamp("2017-12-31T23:59:59Z")       # H2 rule 5 (this task): no store read after it
CONFIG = REPO / "configs" / "backtest_l2_smoke_2015_2017.yaml"
NY = "America/New_York"
COLS_O = ["submit_ts", "instrument", "side", "qty", "tag", "status", "reason"]
COLS_F = ["ts", "instrument", "side", "qty", "price", "tag"]


class _AsOf:
    """A ctx-like data handle bound to one instant (the feature path calls as_of without lookback and the
    point-in-time listing ctx.instruments, here served by the engine's own first-visible index, INFRA-B-000014)."""

    def __init__(self, store: Any, T: pd.Timestamp, snapshot_id: str, indexes: dict[str, Any]) -> None:
        self.store, self.T, self.snapshot_id, self.indexes = store, T, snapshot_id, indexes

    def as_of(self, instruments: Any, fields: Any, table: str | None = None, lookback: Any = None) -> pd.DataFrame:
        assert lookback is None and self.T <= CAP
        return self.store.as_of(self.T, instruments, fields, table=table)

    def instruments(self, table: str, prefix: str | None = None) -> list[str]:
        fv = self.indexes.get(table)
        if fv is None:
            fv = self.indexes[table] = _first_visible_index(self.store, table, self.snapshot_id)
        return fv.visible(self.T.value // 1000, prefix)


def _table(df: pd.DataFrame, cols: list[str]) -> str:
    if not len(df):
        return "(none)"
    d = df[cols].copy()
    for c in ("submit_ts", "ts"):
        if c in d:
            d[c] = pd.to_datetime(d[c], utc=True).dt.strftime("%Y-%m-%d %H:%M:%S")
    if "price" in d:
        d["price"] = d["price"].map(lambda v: f"{v:.4f}")
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(v) for v in r) + " |" for r in d.itertuples(index=False)]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--size-mult", type=float, default=1.0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--config", default=str(CONFIG))
    ap.add_argument("--check-feature", type=int, default=0, help="weekly instants to compare ctx path vs runtime (0 = skip)")
    a = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(a.config).read_text(encoding="utf-8"))
    end = pd.Timestamp(str(cfg["end"]), tz="UTC") + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
    if end > CAP:
        raise SystemExit(f"config end {cfg['end']} is after the H2 rule-5 cap {CAP.date()}: refused")
    store = _default_store()
    snap = store.snapshots()[-1]
    contracts = [e["name"] for e in cfg["instruments"] if isinstance(e, dict)]
    print(f"# L2 smoke: config {Path(a.config).name}, window {cfg['start']}..{cfg['end']}, size_mult {a.size_mult}, "
          f"snapshot {snap[:12]}, {len(contracts)} VX.F contracts ({contracts[0]} .. {contracts[-1]})")
    if a.check_feature:
        days = ses.trading_days("SPX", str(cfg["start"]), str(cfg["end"]))
        inst = mod.decision_instants(days)[: a.check_feature]
        feat = mod.FwdvarSecondFeature()
        eq = nan_both = mismatch = 0
        indexes: dict[str, Any] = {}
        t0 = time.perf_counter()
        for T in inst:
            obs = feat.observe(_AsOf(store, T, snap, indexes), T, set(contracts))
            ref = runtime.online(mod.FEATURE, T, "VX")
            v = float(obs["dev"])
            if np.isnan(v) and np.isnan(ref):
                nan_both += 1
            elif v == ref:
                eq += 1
            else:
                mismatch += 1
        print(f"\n## feature path check (ruling 3): {len(inst)} weekly instants {inst[0].date()}..{inst[-1].date()}: "
              f"equal {eq}, both NaN {nan_both}, mismatch {mismatch}; {(time.perf_counter() - t0) / len(inst):.2f} s per "
              f"instant (ctx path + runtime)")
    s = mod.STRATEGY(size_mult=a.size_mult)
    t0 = time.perf_counter()
    res = run(s, snap, a.config, 1, store=store)
    wall = time.perf_counter() - t0
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    res.orders.to_parquet(out / "orders.parquet")
    res.fills.to_parquet(out / "fills.parquet")
    o, f = res.orders, res.fills.sort_values("ts", kind="mergesort").reset_index(drop=True)
    print(f"\nengine wall {wall / 60:.1f} min; n_orders {len(o)}, n_fills {len(f)}, n_rejected {int(res.stats['n_rejected'])}, "
          f"n_roll_held {int(res.stats['n_roll_held'])}, n_expiry_settled {int(res.stats['n_expiry_settled'])}")
    w = mod.DIAG[s.diag_id]["weekly"]
    valid = [r for r in w if r["z"] == r["z"]]
    first_valid = valid[0]["date"] if valid else None
    first_250 = next((r["date"] for r in w if r["n_hist"] >= mod.MIN_Z_SESSIONS), None)
    n_roll = sum(1 for r in w if r["roll_week"])
    n_roll_exit_held = 0
    prev: dict[str, int] = {}
    for r in w:
        if r["roll_week"] and prev:
            n_roll_exit_held += 1
        prev = r["vx_target"]
    actions = pd.Series([r["action"] for r in w]).value_counts().to_dict()
    print(f"weekly decisions {len(w)} ({w[0]['date']}..{w[-1]['date']}); first weekly decision with >= 250 valid values: "
          f"{first_250}; first weekly decision with a valid z: {first_valid}; weekly decisions with a valid z: {len(valid)}; "
          f"roll-week decisions {n_roll}; roll-week exits (a contract held at the roll-week decision) {n_roll_exit_held}; "
          f"actions {actions}")
    print(f"first hedge decision (>= {mod.MIN_HEDGE_WEEKS} pairs): {next((r['date'] for r in w if r['beta'] is not None), None)}")
    print("\n## orders / fills per instrument\n")
    oc = o.groupby("instrument").size().rename("orders")
    fc = f.groupby("instrument").size().rename("fills")
    print(_table(pd.concat([oc, fc], axis=1).fillna(0).astype(int).reset_index().rename(columns={"index": "instrument"}),
                 ["instrument", "orders", "fills"]))
    print(f"\n## first 20 orders\n\n{_table(o.head(20), COLS_O)}")
    print(f"\n## last 20 orders\n\n{_table(o.tail(20), COLS_O)}")
    print(f"\n## first 20 fills\n\n{_table(f.head(20), COLS_F)}")
    print(f"\n## last 20 fills\n\n{_table(f.tail(20), COLS_F)}")
    print(f"\nrun dir {out}: {sorted(p.name for p in out.iterdir())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
