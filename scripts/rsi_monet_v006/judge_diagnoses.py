"""RSI-MONET-001: diagnoses of three dev-D findings (unscored; reads only the engine's own outputs and Store.as_of).

1. ``roll``: run a non-candidate GRID member (default k 0.5) with ``event_driven._roll`` wrapped (no engine edit) and
   log every held roll of ES.c.0: outgoing/incoming bar label, session_phase, position; stops at the first raise.
2. ``cost2x``: the judge's D2 check, reproduced: first 15 sessions at 1x and at the judge's 2x costs yaml (every
   linear number x2, same rule as eval/checks/d_strategy._scaled_costs_yaml); derived 2x (gross - 2 x actual costs) vs
   the real 2x run, day by day and fill by fill.
3. ``marks``: the engine's settlement marks of the D12 example legs vs the options_daily rows (Store.as_of).

    PYTHONPATH=. .venv/bin/python scripts/rsi_monet_v006/judge_diagnoses.py {roll|cost2x|marks} --out <json>
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

import pandas as pd
import yaml

from src.backtest import event_driven as ed
from src.strategies.rsi_monet_v006 import strategy as stg

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = "0cd7bc2ce8551492551d64275733b4917ee3560b13ac86c1a4ddfdbe905ff4eb"
CONFIG = ROOT / "configs/backtest_rsi_monet_v006.yaml"


def scaled_costs(k: float, dst: Path) -> Path:
    cfg = yaml.safe_load((ROOT / "configs/costs.yaml").read_text())
    for inst in cfg["instruments"].values():
        for b in inst["half_spread_ticks"].values():
            b["value"] = float(b["value"]) * k
        for b in inst["fees_per_contract_per_side"].values():
            b["value"] = float(b["value"]) * k
        for b in (inst.get("half_spread_premium_frac") or {}).values():
            b["value"] = float(b["value"]) * k
        if isinstance(inst.get("quote_half_spread_mult"), dict):
            inst["quote_half_spread_mult"]["value"] = float(inst["quote_half_spread_mult"]["value"]) * k
    st = cfg["impact"]["sqrt_toth"]; st["Y_gate"] = float(st["Y_gate"]) * k; st["Y_sensitivity"] = float(st["Y_sensitivity"]) * k
    al = cfg["impact"]["almgren2005"]; al["gamma"] = float(al["gamma"]) * k; al["eta"] = float(al["eta"]) * k
    cfg["version"] = f"{cfg['version']}#x{k:g}"
    dst.write_text(yaml.safe_dump(cfg, sort_keys=False))
    return dst


def cfg_file(end: str | None, costs: Path | None, dst: Path) -> Path:
    c = yaml.safe_load(CONFIG.read_text())
    if end:
        c["end"] = end
    if costs:
        c["costs"] = {"path": str(costs), "version": yaml.safe_load(costs.read_text())["version"]}
    dst.write_text(yaml.safe_dump(c, sort_keys=False))
    return dst


def do_roll(k: float, scratch: Path) -> dict:
    log: list[dict] = []
    orig = ed._roll

    def wrapped(rs, fm, inst, old, old_cid, new, new_cid, adv, sigma):
        rec = {"inst": inst, "pos": int(rs.acct.pos[inst]), "old_cid": int(old_cid), "new_cid": int(new_cid),
               "old_event_time": str(old["event_time"]), "old_phase": old["session_phase"],
               "new_event_time": str(new["event_time"]), "new_phase": new["session_phase"]}
        try:
            orig(rs, fm, inst, old, old_cid, new, new_cid, adv, sigma)
            rec["ok"] = True
        except Exception as exc:  # noqa: BLE001 - logged, then re-raised
            rec["ok"] = False; rec["error"] = f"{type(exc).__name__}: {exc}"
            log.append(rec)
            raise
        log.append(rec)

    ed._roll = wrapped
    err = None
    try:
        ed.run(stg.STRATEGY({"k_quantile": k}), SNAPSHOT, str(CONFIG), 1)
    except Exception as exc:  # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
    finally:
        ed._roll = orig
    return {"k_quantile": k, "rolls": log, "error": err}


def cost_frame(r) -> pd.Series:
    f = r.fills
    c = sum(f[x].astype(float) for x in ("half_spread", "impact", "fees") if x in f.columns)
    d = pd.to_datetime(f["ts"], utc=True).dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")
    return c.groupby(d).sum()


def do_cost2x(scratch: Path) -> dict:
    pre = ed.run(stg.STRATEGY(copy.deepcopy(stg.CANDIDATE)), SNAPSHOT, str(cfg_file("2020-02-07", None, scratch / "cfg_pre.yaml")), 1)
    idx = pre.pnl_daily.index[:15]   # == the full run's first 15 pnl days (same start)
    end = str(pd.Timestamp(idx[-1]).date())
    c1 = cfg_file(end, None, scratch / "cfg_1x.yaml")
    c2 = cfg_file(end, scaled_costs(2.0, scratch / "costs_x2.yaml"), scratch / "cfg_2x.yaml")
    r1 = ed.run(stg.STRATEGY(copy.deepcopy(stg.CANDIDATE)), SNAPSHOT, str(c1), 1)
    r2 = ed.run(stg.STRATEGY(copy.deepcopy(stg.CANDIDATE)), SNAPSHOT, str(c2), 1)
    cols = [c for c in ("ts", "instrument", "side", "qty", "price", "half_spread", "impact", "fees", "cost_as_cash",
                        "liquidity", "tag") if c in r1.fills.columns]
    f1, f2 = r1.fills[cols].reset_index(drop=True), r2.fills[cols].reset_index(drop=True)
    same_shape = len(f1) == len(f2) and (f1[["ts", "instrument", "qty"]].astype(str).values == f2[["ts", "instrument", "qty"]].astype(str).values).all()
    rows = []
    if same_shape:
        for i in range(len(f1)):
            a, b = f1.iloc[i], f2.iloc[i]
            ratios = {}
            for c in ("half_spread", "impact", "fees", "cost_as_cash"):
                if c in cols:
                    x, y = float(a[c]), float(b[c])
                    if abs(y - 2 * x) > 1e-6:
                        ratios[c] = [x, y]
            dp = float(b["price"]) - float(a["price"])
            if ratios:
                rows.append({"i": i, "ts": str(a["ts"]), "instrument": a["instrument"], "qty": float(a["qty"]),
                             "side": str(a.get("side")), "price_1x": float(a["price"]), "price_2x": float(b["price"]),
                             "dprice": dp, "nonlinear": ratios, "tag": str(a.get("tag")), "liq": str(a.get("liquidity"))})
    p1 = r1.pnl_daily.astype(float); p2 = r2.pnl_daily.astype(float)
    days = []
    for d in p1.index:
        key = pd.Timestamp(d).strftime("%Y-%m-%d")
        cst = float(cost_frame(r1).get(key, 0.0))
        derived = float(p1[d]) - cst
        days.append({"date": key, "net_1x": float(p1[d]), "cost_1x": cst, "derived_2x": derived,
                     "actual_2x": float(p2.get(d, float("nan"))), "diff": derived - float(p2.get(d, float("nan")))})
    return {"window_end": end, "fills_1x": len(f1), "fills_2x": len(f2), "same_fill_shape": bool(same_shape),
            "nonlinear_fills": rows[:40], "n_nonlinear_fills": len(rows), "days": days,
            "orders_1x": r1.orders["status"].value_counts().to_dict(), "orders_2x": r2.orders["status"].value_counts().to_dict(),
            "settlements_cols": list(r1.settlements.columns)}


def do_marks(scratch: Path) -> dict:
    from src.data.store import Store
    c1 = cfg_file("2020-01-24", None, scratch / "cfg_marks.yaml")
    r = ed.run(stg.STRATEGY(copy.deepcopy(stg.CANDIDATE)), SNAPSHOT, str(c1), 1)
    legs = ["SPXO.SPX.2020-02-21.C.3250", "SPXO.SPX.2020-02-21.P.3275", "SPXO.SPX.2020-02-21.C.3400"]
    s = r.settlements
    out = {"settlement_cols": list(s.columns)}
    st = Store(str(ROOT / "data/canonical"))
    for leg in legs:
        ss = s[s["instrument"].astype(str) == leg].copy()
        ss["ts"] = ss["ts"].astype(str)
        rows = st.as_of(pd.Timestamp("2020-01-25", tz="UTC"), [leg], None, table="options_daily")
        keep = [c for c in ("event_time", "available_ts", "open", "high", "low", "close", "volume", "settle") if c in rows.columns]
        rows = rows[keep].copy()
        for c in ("event_time", "available_ts"):
            if c in rows.columns:
                rows[c] = rows[c].astype(str)
        out[leg] = {"engine": ss.to_dict("records"), "store": rows.tail(10).to_dict("records")}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["roll", "cost2x", "marks"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--k-quantile", type=float, default=0.5)
    ap.add_argument("--scratch", default="/tmp")
    a = ap.parse_args()
    sc = Path(a.scratch)
    res = {"roll": lambda: do_roll(a.k_quantile, sc), "cost2x": lambda: do_cost2x(sc), "marks": lambda: do_marks(sc)}[a.what]()
    Path(a.out).write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps(res, indent=1, default=str)[:6000])


if __name__ == "__main__":
    main()
