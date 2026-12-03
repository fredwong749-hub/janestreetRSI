"""F2-000012 unscored economics (after prereg seq 230): CANDIDATE 1x / 0x / 2x, G1 1x; per-meeting table; D10 lines.
Engine runs through the frozen engine on the main checkout's canonical store (store_root override, snapshot 0cd7bc2c).
Everything printed here is UNVALIDATED; the judge's numbers are the scored ones."""
from __future__ import annotations

import datetime as dt
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from src.backtest.event_driven import run
from src.data.store import Store
from src.strategies.f2_prefomc_vix_gate import strategy as mod

NY = mod.NY
WS = Path("/home/fredw/orca/workspaces/quant-vol-rsi/prawn")
SCR = Path(__file__).resolve().parent
RUNS = SCR / "runs"
SNAP = "0cd7bc2ce8551492551d64275733b4917ee3560b13ac86c1a4ddfdbe905ff4eb"
STORE = "/home/fredw/quant/quant-vol-rsi/data/canonical"
BASE = 1_000_000.0
PV = 50.0
out_lines: list[str] = []


def out(s: str = "") -> None:
    print(s, flush=True)
    out_lines.append(s)


def costs_x2() -> Path:
    c = yaml.safe_load((WS / "configs/costs.yaml").read_text())
    c["version"] = "costs-1.4.0#x2"
    for inst in c["instruments"].values():
        for b in inst.get("half_spread_ticks", {}).values():
            if isinstance(b, dict) and "value" in b:
                b["value"] *= 2
        for b in inst.get("fees_per_contract_per_side", {}).values():
            if isinstance(b, dict) and "value" in b:
                b["value"] *= 2
    c["impact"]["sqrt_toth"]["Y_gate"] *= 2
    c["impact"]["sqrt_toth"]["Y_sensitivity"] *= 2
    c["impact"]["almgren2005"]["gamma"] *= 2
    c["impact"]["almgren2005"]["eta"] *= 2
    p = SCR / "costs_x2.yaml"
    p.write_text(yaml.safe_dump(c, sort_keys=False))
    return p


def do_run(name: str, params: dict | None, *, frictionless: bool = False, costs_path: Path | None = None) -> dict:
    d = RUNS / name
    if (d / "stats.json").exists():
        return json.load(open(d / "stats.json"))
    cfg = yaml.safe_load((WS / "configs/backtest_f2_prefomc_vix_gate.yaml").read_text())
    cfg["store_root"] = STORE
    if frictionless:
        cfg["frictionless"] = True
    if costs_path is not None:
        cfg["costs"] = {"path": str(costs_path), "version": "costs-1.4.0#x2"}
    t0 = time.time()
    res = run(mod.STRATEGY(params), SNAP, cfg, 1)
    d.mkdir(parents=True, exist_ok=True)
    res.pnl_daily.to_frame("pnl").to_parquet(d / "pnl_daily.parquet")
    res.fills.to_parquet(d / "fills.parquet")
    res.orders.to_parquet(d / "orders.parquet")
    st = {k: v for k, v in res.stats.items() if isinstance(v, (int, float, str, bool, list, dict)) or v is None}
    st["_elapsed_s"] = round(time.time() - t0, 1)
    json.dump(st, open(d / "stats.json", "w"), default=str, indent=1)
    out(f"run {name}: {st['_elapsed_s']} s, n_bars {st.get('n_bars')}, n_fills {st.get('n_fills')}, n_orders {st.get('n_orders')}, "
        f"n_rejected {st.get('n_rejected')}, n_roll_held {st.get('n_roll_held')}, net {st.get('net_pnl'):.2f}, gross {st.get('gross_pnl'):.2f}, "
        f"costs {st.get('costs_paid'):.2f}, fees {st.get('fees'):.2f}")
    return st


def load(name: str) -> tuple[pd.Series, pd.DataFrame, pd.DataFrame]:
    d = RUNS / name
    pnl = pd.read_parquet(d / "pnl_daily.parquet")["pnl"]
    return pnl, pd.read_parquet(d / "fills.parquet"), pd.read_parquet(d / "orders.parquet")


def sharpe(x: pd.Series) -> float:
    x = x.astype(float)
    return float(x.mean() / x.std(ddof=1) * np.sqrt(252)) if x.std(ddof=1) > 0 else float("nan")


def rescale_dd(pnl: pd.Series) -> tuple[float, float]:
    r = pnl / BASE
    k = 0.10 / np.sqrt(252) / r.std(ddof=1)
    eq = (k * r).cumsum()
    dd = (eq - eq.cummax()).min()
    return float(k), float(-dd)


def stats_block(label: str, pnl: pd.Series, fills: pd.DataFrame) -> dict:
    pnl = pnl.sort_index()
    idx = pd.to_datetime(pnl.index)
    cost = fills.assign(day=fills["ts"].dt.tz_convert(NY).dt.date)
    cost["c"] = cost["half_spread"] + cost["impact"] + cost["fees"]
    cday = cost.groupby("day")["c"].sum()
    cday.index = pd.to_datetime(cday.index)
    gross = pnl.copy()
    gross.index = idx
    gross = gross.add(cday.reindex(idx).fillna(0.0), fill_value=0.0)
    net = pnl.copy()
    net.index = idx
    yrs = len(net) / 252
    k, dd10 = rescale_dd(net)
    top5 = float(net.nlargest(5).sum() / net.sum()) if net.sum() != 0 else float("nan")
    by_year = net.groupby(idx.year).agg(["sum", "size"])
    ok = by_year[by_year["size"] >= 60]
    pos_years = int((ok["sum"] > 0).sum())
    active = net[net != 0]
    r = {"label": label, "n_days": len(net), "years": round(yrs, 2), "net_total": float(net.sum()), "gross_total": float(gross.sum()),
         "costs_total": float(cday.sum()), "net_SR": sharpe(net), "gross_SR": sharpe(gross), "t_HLZ": sharpe(net) * np.sqrt(yrs),
         "k_lots_10pct": k, "DD10": dd10, "top5_share": top5, "pos_years": f"{pos_years}/{len(ok)}",
         "n_active_days": int((net != 0).sum()), "active_skew": float(active.skew()) if len(active) > 2 else float("nan"),
         "worst_day": float(net.min()), "worst_day_date": str(net.idxmin().date()), "best_day": float(net.max())}
    out(f"| {label} | {len(net)} | {yrs:.2f} | {net.sum():,.0f} | {gross.sum():,.0f} | {cday.sum():,.0f} | {r['net_SR']:.3f} | {r['gross_SR']:.3f} | "
        f"{r['t_HLZ']:.2f} | {k:.1f} | {dd10:.1%} | {top5:.1%} | {r['pos_years']} | {r['n_active_days']} | {r['active_skew']:.2f} | {net.min():,.0f} ({net.idxmin().date()}) |")
    r["by_year"] = {int(y): (float(s), int(n)) for y, (s, n) in by_year.iterrows()}
    return r


def meetings_table(cal: mod.Calendar, st: Store) -> pd.DataFrame:
    T = pd.Timestamp("2025-06-30T23:59:59Z")
    rows = st.as_of(T, "MACRO.FOMC", ["event_ts", "scheduled", "time_known"], table="macro_events")
    vix = st.as_of(T, "VIX", ["close"], table="index_daily")
    recs = []
    for ts in mod.scheduled_decisions(rows):
        t = ts.tz_convert(NY)
        d = t.date()
        if not (dt.date(2010, 6, 1) <= d <= dt.date(2025, 6, 30)):
            continue
        v, med = mod.gate_value(cal, vix, d)
        gm, _ = mod.gate_open(mod.CANDIDATE, v, med)
        gl, _ = mod.gate_open(mod.GRID[1], v, med)
        recs.append({"decision": d, "m": t.strftime("%H:%M"), "entry": cal.shift(d, -1), "t2": cal.shift(d, -2), "V": v, "med252": med,
                     "gated_median": gm, "gated_level": gl})
    return pd.DataFrame(recs).set_index("decision")


def per_meeting(name: str, mt: pd.DataFrame, flag: str) -> pd.DataFrame:
    _, fills, _ = load(name)
    f = fills.sort_values("ts").copy()
    f["day"] = f["ts"].dt.tz_convert(NY).dt.date
    f["minute"] = f["ts"].dt.tz_convert(NY).dt.strftime("%H:%M")
    f["c"] = f["half_spread"] + f["impact"] + f["fees"]
    buys = f[f["side"] == "buy"].set_index("day")
    sells = f[f["side"] == "sell"].set_index("day")
    recs = []
    for d, r in mt.iterrows():
        if not r[flag]:
            continue
        b = buys.loc[[r["entry"]]] if r["entry"] in buys.index else None
        s = sells.loc[[d]] if d in sells.index else None
        if b is None or s is None:
            recs.append({"decision": d, "status": "no_fill_pair", "n_buy": 0 if b is None else len(b), "n_sell": 0 if s is None else len(s)})
            continue
        qty = float(b["qty"].sum())
        bp_, sp_ = float((b["price"] * b["qty"]).sum() / qty), float((s["price"] * s["qty"]).sum() / float(s["qty"].sum()))
        cost = float(b["c"].sum() + s["c"].sum())
        net = PV * qty * (sp_ - bp_) - float(b["fees"].sum() + s["fees"].sum() + b["cost_as_cash"].sum() + s["cost_as_cash"].sum())
        recs.append({"decision": d, "status": "ok", "entry_fill": f"{r['entry']} {b['minute'].iloc[0]}", "exit_fill": f"{d} {s['minute'].iloc[0]}",
                     "qty": qty, "buy_px": bp_, "sell_px": sp_, "ret_bp": 1e4 * np.log(sp_ / bp_), "gross_$": net + cost, "cost_$": cost, "net_$": net,
                     "late_exit": s["minute"].iloc[0] != _expected_exit(r["m"]), "late_entry": b["minute"].iloc[0] != _expected_entry(r["m"])})
    return pd.DataFrame(recs).set_index("decision")


def _expected_entry(m: str) -> str:
    h, mi = map(int, m.split(":"))
    t = h * 60 + mi + 1
    return f"{t // 60:02d}:{t % 60:02d}"


def _expected_exit(m: str) -> str:
    h, mi = map(int, m.split(":"))
    t = h * 60 + mi - 1
    return f"{t // 60:02d}:{t % 60:02d}"


def main() -> None:
    RUNS.mkdir(exist_ok=True)
    x2 = costs_x2()
    out("# F2-000012 unscored economics (engine runs, main-checkout store, snapshot 0cd7bc2c; UNVALIDATED)\n")
    do_run("cand_1x", None)
    do_run("g1_1x", mod.GRID[1])
    do_run("cand_0x", None, frictionless=True)
    do_run("cand_2x", None, costs_path=x2)
    out("\n## Series statistics (returns = pnl_daily / 1,000,000; SR annualised sqrt(252); t_HLZ = SR x sqrt(years); DD10 at the 10 % whole-series rescale; top-5 share of net total; positive years of years with >= 60 days)\n")
    out("| run | days | years | net $ | gross $ | costs $ | net SR | gross SR | t_HLZ | k lots@10% | DD10 | top-5 | +years | active days | active skew | worst day |")
    out("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    res = {}
    for name in ("cand_1x", "g1_1x", "cand_0x", "cand_2x"):
        pnl, fills, _ = load(name)
        res[name] = stats_block(name, pnl, fills)
    # split 2010-23 vs 2024-25 (candidate 1x)
    out("\n## Candidate 1x by period\n")
    out("| period | days | net $ | net SR | t_HLZ | active days |")
    out("|---|---|---|---|---|---|")
    pnl, fills, orders = load("cand_1x")
    idx = pd.to_datetime(pnl.index)
    for lab, a, b in (("2010-06..2023-12", "2010-01-01", "2023-12-31"), ("2024-01..2025-06", "2024-01-01", "2025-12-31"),
                      ("2010-06..2015-12", "2010-01-01", "2015-12-31"), ("2016-01..2025-06", "2016-01-01", "2025-12-31")):
        s = pnl[(idx >= a) & (idx <= b)]
        yrs = len(s) / 252
        out(f"| {lab} | {len(s)} | {s.sum():,.0f} | {sharpe(s):.3f} | {sharpe(s) * np.sqrt(yrs):.2f} | {int((s != 0).sum())} |")
    out("\n## Candidate 1x net by calendar year\n")
    out("| year | days | net $ |")
    out("|---|---|---|")
    for y, (s, n) in res["cand_1x"]["by_year"].items():
        out(f"| {y} | {n} | {s:,.0f} |")
    # correlation of the two grid members' daily series (D4 near-duplicate line)
    p1, _, _ = load("cand_1x")
    p2, _, _ = load("g1_1x")
    both = pd.concat([p1, p2], axis=1, keys=["cand", "g1"]).fillna(0.0)
    out(f"\ncorr(daily net, CANDIDATE vs G1) = {both['cand'].corr(both['g1']):.4f} (judge near-duplicate line 0.98)")
    # per-meeting
    cal = mod.Calendar()
    st = Store(STORE)
    mt = meetings_table(cal, st)
    mt.to_csv(SCR / "meetings_gates.csv")
    out(f"\n## Meetings: {len(mt)} scheduled; gated (median, CANDIDATE) {int(mt['gated_median'].sum())} (record F2-000003 G2: 59 of 120); gated (level 20, G1) {int(mt['gated_level'].sum())}; both {int((mt['gated_median'] & mt['gated_level']).sum())}; NaN median {int(mt['med252'].isna().sum())}")
    out("gated by year (median / level): " + str({int(y): (int(g.gated_median.sum()), int(g.gated_level.sum())) for y, g in mt.groupby(pd.to_datetime(mt.index).year)}))
    pm = per_meeting("cand_1x", mt, "gated_median")
    pm.to_csv(SCR / "per_meeting_cand_1x.csv")
    okm = pm[pm["status"] == "ok"]
    out(f"\n## Per-meeting, CANDIDATE 1x: {len(okm)} filled windows, {int((pm['status'] != 'ok').sum())} without a fill pair; late entries {int(okm['late_entry'].sum())}, late exits {int(okm['late_exit'].sum())}")
    out(f"mean window return {okm['ret_bp'].mean():.1f} bp (sd {okm['ret_bp'].std(ddof=1):.1f}, t {okm['ret_bp'].mean() / okm['ret_bp'].std(ddof=1) * np.sqrt(len(okm)):.2f}, iid); "
        f"mean net ${okm['net_$'].mean():,.0f}, mean cost ${okm['cost_$'].mean():,.2f} per meeting; hit rate {float((okm['net_$'] > 0).mean()):.0%}")
    for lab, a, b in (("2010-23", dt.date(2010, 1, 1), dt.date(2023, 12, 31)), ("2024-25", dt.date(2024, 1, 1), dt.date(2025, 12, 31))):
        w = okm[(okm.index >= a) & (okm.index <= b)]
        if len(w):
            out(f"  {lab}: n {len(w)}, mean {w['ret_bp'].mean():.1f} bp, net ${w['net_$'].sum():,.0f}")
    out("\n| decision | m | t2 | V | med252 | gated med | gated lvl | entry fill | exit fill | ret bp | gross $ | cost $ | net $ |")
    out("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for d, r in mt.iterrows():
        if d in okm.index:
            q = okm.loc[d]
            out(f"| {d} | {r['m']} | {r['t2']} | {r['V']:.2f} | {r['med252']:.2f} | {int(r['gated_median'])} | {int(r['gated_level'])} | {q['entry_fill']} | {q['exit_fill']} | {q['ret_bp']:.1f} | {q['gross_$']:,.0f} | {q['cost_$']:.2f} | {q['net_$']:,.0f} |")
        else:
            out(f"| {d} | {r['m']} | {r['t2']} | {r['V']:.2f} | {r['med252']:.2f} | {int(r['gated_median'])} | {int(r['gated_level'])} | | | | | | |")
    # cost anatomy (candidate 1x)
    fc = fills.copy()
    out(f"\n## Cost anatomy, CANDIDATE 1x ({len(fc)} fills): half_spread ${fc['half_spread'].sum():,.0f}, impact ${fc['impact'].sum():,.0f}, fees ${fc['fees'].sum():,.0f}, "
        f"cost_as_cash ${fc['cost_as_cash'].sum():,.0f}; per contract-side: half_spread {fc['half_spread'].sum() / fc['qty'].sum():.2f}, impact {fc['impact'].sum() / fc['qty'].sum():.2f}, fees {fc['fees'].sum() / fc['qty'].sum():.2f}")
    out(f"orders: {len(orders)}; status counts {orders['status'].value_counts().to_dict()}")
    (SCR / "econ_out.md").write_text("\n".join(out_lines) + "\n")


if __name__ == "__main__":
    main()
