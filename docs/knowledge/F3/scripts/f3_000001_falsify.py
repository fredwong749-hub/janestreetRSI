"""F3-000001 falsification (debate R3, Lead). Reads ONLY through src.data.store.Store.as_of (via f3_lib). Not a
backtest, not a strategy, not a registered feature: a Store-only stand-in for the Critic's R2 (b) test. All numbers
are UNVALIDATED and are never PnL claims.

Rule under test (Proposer R1, Critic R2 (b)): on each Friday settle D (last trade date of the ISO week), target
contract T_D = nearest Cboe VX.F.<expiry> with >= MIN_TD XNYS/VX trade dates from the Monday fill date to expiry;
daily roll r_D = (settle_T - VIX_D) / trade dates from D to expiry (VIX points per day); sigma20 = std of T_D's last
20 same-contract daily log settle changes; N_D = floor(0.10 * 1e6 / sqrt(252) / (sigma20 * settle * 1000)), capped
at 10 % of T_D's 20-day ADV (NaN sigma -> N = 0, counted). Positions, weekly, Monday open -> next Monday open:
  A (naked):     -N if r > theta else 0, theta in {0, 0.05, 0.10}; 'uncond' = always -N; 'twosided' = +N if r < -theta
  B (calendar):  A plus +N in the next-later contract; 'B_uncond' = unconditional calendar spread (benchmark)
  B_spread:      B sized on the spread's own 20-day sigma (Critic R2 (d) item 3, the revision candidate)
A target switch = close old + open new, each paying one side's cost. Costs: $80 (rth_open: 1.5 ticks + $1.70) and
$52 (rth_mid: 1 tick + $1.70) per contract per side, at 1x/2x/3x. Same-contract PnL only (never a calendar-spread
jump): open(fill)->settle(fill), settle->settle, settle(prev)->open(exit). Sensitivity: Monday-settle execution.
D12 share table per week of the short leg: carry accrued under a static curve = -pos * r_D * td_held * 1000;
spot = pos * 1000 * (VIX_{D'} - VIX_D); curve = remainder; hedge = long-leg PnL; costs.

Usage:
  uv run python docs/knowledge/F3/scripts/f3_000001_falsify.py > docs/knowledge/F3/scripts/f3_000001_falsify_out.md
Memory < 1 GB, wall ~1-2 min.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import f3_lib as L  # noqa: E402

BASE = 1e6
VOL_TARGET = 0.10
DAILY_RISK = VOL_TARGET * BASE / np.sqrt(252)      # 6,299 USD per day
MIN_TD = 10
SIGMA_DAYS = 20
ADV_DAYS = 20
CAP = 0.10
THETAS = [0.0, 0.05, 0.10]
COSTS = {"c80": 80.0, "c52": 52.0}
START = pd.Timestamp("2013-05-20")
STRESS = dict(L.STRESS)
STRESS["2015-08 China deval"] = ("2015-08-17", "2015-09-04")
STRESS = dict(sorted(STRESS.items()))


def td_between(days: pd.DatetimeIndex, a: pd.Timestamp, b: pd.Timestamp) -> int:
    """Number of VX trade dates in (a, b]."""
    return int(((days > a) & (days <= b)).sum())


def build(st):
    p = L.vx_panel(st)
    p = p[p["day"] >= START]
    days = pd.DatetimeIndex(sorted(p["day"].unique()))
    vix = L.vix(st).reindex(days)
    p = L.held_returns(p)
    p["dlog"] = np.log(p["settle"]) - np.log(p["settle_prev"])
    g = p.groupby("contract")
    p["sigma20"] = g["dlog"].transform(lambda x: x.rolling(SIGMA_DAYS, min_periods=SIGMA_DAYS).std(ddof=1))
    p["adv20"] = g["volume"].transform(lambda x: x.rolling(ADV_DAYS, min_periods=1).mean())
    return p.sort_values(["day", "expiry"]).reset_index(drop=True), days, vix


def weekly_schedule(days: pd.DatetimeIndex):
    """(decision D = last trade date of the ISO week, fill = first trade date after D, exit = next week's fill)."""
    wk = pd.Series(days, index=days).groupby(days.to_period("W")).last()
    dec = [pd.Timestamp(x) for x in wk.values]
    out = []
    for i in range(len(dec) - 1):
        fill = days[days > dec[i]][0]
        exits = days[days > dec[i + 1]]
        if len(exits) == 0:
            break
        out.append((dec[i], fill, exits[0], dec[i + 1]))
    return out


def by_day(p: pd.DataFrame) -> dict:
    return {d: g for d, g in p.groupby("day")}


def target(rows: pd.DataFrame, days, fill: pd.Timestamp):
    rows = rows[rows["settle"].notna()]
    ok = rows[[td_between(days, fill, e) >= MIN_TD for e in rows["expiry"]]]
    if ok.empty:
        return None, None
    t = ok.iloc[0]
    later = rows[rows["expiry"] > t["expiry"]]
    return t, (later.iloc[0] if not later.empty else None)


def leg(cmap: dict, contract: str, fill: pd.Timestamp, exit_: pd.Timestamp, exec_: str) -> pd.Series:
    """Daily PnL in USD per LONG contract from the fill to the exit (open->open, or settle->settle if exec_='settle')."""
    c = cmap[contract]
    seg = c.loc[fill:exit_]
    if fill not in seg.index or exit_ not in seg.index or seg["settle"].isna().any():
        return pd.Series(dtype=float)
    s = seg["settle"]
    pnl = pd.Series(0.0, index=seg.index)
    mid = seg.index[(seg.index > fill) & (seg.index < exit_)]
    pnl.loc[mid] = s.loc[mid].to_numpy() - s.shift(1).loc[mid].to_numpy()
    if exec_ == "open":
        if pd.isna(seg["open"].loc[fill]) or pd.isna(seg["open"].loc[exit_]):
            return pd.Series(dtype=float)
        pnl.loc[fill] = s.loc[fill] - seg["open"].loc[fill]
        pnl.loc[exit_] = seg["open"].loc[exit_] - s.shift(1).loc[exit_]
    else:  # enter at the fill settle, exit at the settle before the exit date
        pnl.loc[fill] = 0.0
        pnl.loc[exit_] = 0.0
    return pnl * L.PV


def simulate(p, days, vix, sched, theta, config: str, mode: str, exec_: str = "open") -> dict:
    """config: 'A' | 'B' | 'B_spread'; mode: 'carry' | 'uncond' | 'twosided'."""
    dmap = by_day(p)
    cmap = {c: g.set_index("day").sort_index() for c, g in p.groupby("contract")}
    gross = pd.Series(0.0, index=days)
    cost_fills = pd.Series(0.0, index=days)   # number of contract-sides traded, by fill date
    rec = []
    prev_book: dict = {}
    for d, fill, exit_, d_next in sched:
        if d not in dmap:
            continue
        t, nx = target(dmap[d], days, fill)
        if t is None:
            continue
        td_exp = td_between(days, d, t["expiry"])
        r = (t["settle"] - vix.loc[d]) / td_exp if td_exp > 0 and pd.notna(vix.loc[d]) else np.nan
        sig = t["sigma20"]
        n_raw = int(np.floor(DAILY_RISK / (sig * t["settle"] * L.PV))) if pd.notna(sig) and sig > 0 else 0
        if config == "B_spread" and nx is not None:
            # 20-day std of the daily change of (front - next) spread of the SAME two contracts, in points
            a = cmap[t["contract"]]["settle"]; b = cmap[nx["contract"]]["settle"]
            sp = (a - b).loc[:d].dropna().diff().dropna().tail(SIGMA_DAYS)
            n_raw = int(np.floor(DAILY_RISK / (sp.std(ddof=1) * L.PV))) if len(sp) == SIGMA_DAYS and sp.std(ddof=1) > 0 else 0
        cap = int(np.floor(CAP * t["adv20"])) if pd.notna(t["adv20"]) else n_raw
        n = min(n_raw, cap)
        if mode == "carry":
            side = -1 if (pd.notna(r) and r > theta) else 0
        elif mode == "uncond":
            side = -1
        else:
            side = -1 if (pd.notna(r) and r > theta) else (+1 if (pd.notna(r) and r < -theta) else 0)
        pos = n * side
        legs = []
        if pos != 0:
            s_pnl = leg(cmap, t["contract"], fill, exit_, exec_)
            if not s_pnl.empty:
                legs.append((t["contract"], pos, s_pnl))
                if config in ("B", "B_spread") and nx is not None:
                    l_pnl = leg(cmap, nx["contract"], fill, exit_, exec_)
                    if not l_pnl.empty:
                        legs.append((nx["contract"], -pos, l_pnl))
                    else:
                        legs = []   # no hedge available -> stay flat (counted as n=0 week)
        book = {c: q for c, q, _ in legs}
        traded = sum(abs(book.get(c, 0) - prev_book.get(c, 0)) for c in set(book) | set(prev_book))
        for c, q, s in legs:
            gross.loc[s.index] += q * s
        cost_fills.loc[fill] += traded
        prev_book = book
        td_held = td_between(days, d, d_next)
        short_g = float(legs[0][1] * legs[0][2].sum()) if legs else 0.0
        hedge_g = float(legs[1][1] * legs[1][2].sum()) if len(legs) > 1 else 0.0
        carry = float(-pos * r * td_held * L.PV) if (legs and pd.notna(r)) else 0.0
        dvix = vix.loc[d_next] - vix.loc[d] if (pd.notna(vix.loc[d_next]) and pd.notna(vix.loc[d])) else np.nan
        spot = float(pos * L.PV * dvix) if (legs and pd.notna(dvix)) else 0.0
        rec.append({"d": d, "fill": fill, "contract": t["contract"], "dte_td": td_exp, "r": r, "sigma20": sig, "n_raw": n_raw,
                    "cap": cap, "n": n, "side": side, "pos": pos, "traded": traded, "short_g": short_g, "hedge_g": hedge_g,
                    "carry": carry, "spot": spot, "curve": short_g - carry - spot, "on": int(bool(legs))})
    # close the last book at the end (cost only)
    pnl = {"gross": gross}
    for k, v in COSTS.items():
        pnl[k] = gross - cost_fills * v
    return {"pnl": pnl, "cost_fills": cost_fills, "rec": pd.DataFrame(rec)}


def stats(gross: pd.Series, net: pd.Series, rec: pd.DataFrame, fills: pd.Series) -> dict:
    o = {"sharpe_gross": L.sharpe(gross), "sharpe_net": L.sharpe(net), "vol_ann": float(net.std(ddof=1) * np.sqrt(252) / BASE)}
    sc = L.rescale_to_vol(net, BASE, VOL_TARGET)
    o["dd10_full"] = L.max_dd(sc, BASE)
    o["dd_raw_full"] = L.max_dd(net, BASE)
    for w, (a, b) in STRESS.items():
        seg = sc.loc[a:b]; raw = net.loc[a:b]
        o[f"pnl10_{w[:7]}"] = float(seg.sum() / BASE)
        o[f"dd10_{w[:7]}"] = L.max_dd(seg, BASE) if len(seg) else np.nan
        o[f"pnlraw_{w[:7]}"] = float(raw.sum() / BASE)
    nz = net[net != 0]
    o["skew"] = float(nz.skew()) if len(nz) > 10 else np.nan
    q = nz / BASE
    o["es975_1d"] = float(-q[q <= q.quantile(0.025)].mean()) if len(q) > 40 else np.nan
    o["worst_day"] = float(net.min() / BASE)
    tot = net.sum()
    o["top5_share"] = float(net.nlargest(5).sum() / tot) if tot > 0 else np.nan
    yr = net.groupby(net.index.year).sum()
    o["pos_years_of13"] = int((yr > 0).sum())
    o["weeks"] = int(len(rec)); o["weeks_on"] = int(rec["on"].sum()) if len(rec) else 0
    yrs = len(rec) / 52 if len(rec) else np.nan
    o["flips_per_year"] = float((rec["side"].diff().fillna(0) != 0).sum() / yrs) if len(rec) else np.nan
    on = rec[rec["on"] == 1]
    o["switches_per_year"] = float(((on["contract"] != on["contract"].shift()) & on["contract"].shift().notna()).sum() / yrs) if len(on) else np.nan
    o["fills_per_year"] = float(fills.sum() / yrs) if len(rec) else np.nan   # contract-sides
    o["n_zero_share"] = float((rec["n"] == 0).mean()) if len(rec) else np.nan
    o["n_median"] = float(on["n"].median()) if len(on) else np.nan
    o["n_max"] = int(on["n"].max()) if len(on) else 0
    g = float(on["short_g"].sum()) if len(on) else np.nan
    if len(on) and g != 0:
        o["carry_share"] = float(on["carry"].sum() / g); o["spot_share"] = float(on["spot"].sum() / g)
        o["curve_share"] = float(on["curve"].sum() / g); o["hedge_over_short"] = float(on["hedge_g"].sum() / g)
    return o


def main() -> None:
    st = L.store()
    p, days, vix = build(st)
    sched = weekly_schedule(days)
    years = (days[-1] - days[0]).days / 365.25
    print(f"# F3-000001 falsification output (Store.as_of only; as-of {L.CUTOFF.date()}; sample {days[0].date()} .. "
          f"{days[-1].date()} = {years:.2f} y; {len(sched)} weekly decisions)\n")
    print("All numbers UNVALIDATED (Store stand-in, not the engine). Net = after the named cost column at 1x unless stated.\n")
    runs = {}
    runs["A_uncond"] = simulate(p, days, vix, sched, None, "A", "uncond")
    runs["B_uncond"] = simulate(p, days, vix, sched, None, "B", "uncond")
    runs["Bsp_uncond"] = simulate(p, days, vix, sched, None, "B_spread", "uncond")
    for th in THETAS:
        runs[f"A_th{th}"] = simulate(p, days, vix, sched, th, "A", "carry")
        runs[f"B_th{th}"] = simulate(p, days, vix, sched, th, "B", "carry")
        runs[f"Bsp_th{th}"] = simulate(p, days, vix, sched, th, "B_spread", "carry")
        runs[f"A2s_th{th}"] = simulate(p, days, vix, sched, th, "A", "twosided")
    runs["A_longbw_th0"] = simulate(p, days, vix, sched, 0.0, "A", "twosided")
    runs["A_longbw_th0"]["pnl"] = None  # placeholder replaced below
    # long-only-in-backwardation: twosided minus carry (positions differ only on r<0 weeks) -> simulate directly
    def long_only(th):
        two, car = runs[f"A2s_th{th}"], runs[f"A_th{th}"]
        g = two["pnl"]["gross"] - car["pnl"]["gross"]
        rec = two["rec"].copy(); rec["on"] = (rec["side"] == 1).astype(int); rec["side"] = (rec["side"] == 1).astype(int)
        fills = two["cost_fills"] - car["cost_fills"]
        fills = fills.clip(lower=0)
        pnl = {"gross": g}
        for k, v in COSTS.items():
            pnl[k] = g - fills * v
        return {"pnl": pnl, "cost_fills": fills, "rec": rec}
    runs["A_longbw_th0"] = long_only(0.0)
    runs["A_settle_uncond"] = simulate(p, days, vix, sched, None, "A", "uncond", exec_="settle")
    runs["A_settle_th0"] = simulate(p, days, vix, sched, 0.0, "A", "carry", exec_="settle")

    rows = {}
    for name, r in runs.items():
        for ck in COSTS:
            rows[f"{name}|{ck}"] = stats(r["pnl"]["gross"], r["pnl"][ck], r["rec"], r["cost_fills"])
    tbl = pd.DataFrame(rows).T
    c80 = tbl[[i.endswith("|c80") for i in tbl.index]]
    c52 = tbl[[i.endswith("|c52") for i in tbl.index]]
    cols1 = ["sharpe_gross", "sharpe_net", "vol_ann", "dd_raw_full", "dd10_full", "skew", "es975_1d", "worst_day", "top5_share", "pos_years_of13"]
    print("## Headline at $80/side (rth_open bucket)\n"); print(L.fmt(c80[cols1], "{:.3f}"))
    print("\n## Headline at $52/side (rth_mid bucket)\n"); print(L.fmt(c52[["sharpe_net", "dd10_full", "top5_share", "pos_years_of13"]], "{:.3f}"))
    cols3 = ["weeks", "weeks_on", "flips_per_year", "switches_per_year", "fills_per_year", "n_zero_share", "n_median", "n_max"]
    print("\n## Activity (config x theta; same for both cost columns)\n"); print(L.fmt(c80[cols3], "{:.2f}"))
    cols4 = ["carry_share", "spot_share", "curve_share", "hedge_over_short"]
    print("\n## D12 share table of the SHORT leg's gross PnL (carry accrued under a static curve / spot = -N*dVIX / curve = remainder; hedge leg over short leg)\n")
    print(L.fmt(c80[cols4], "{:.3f}"))
    cols5 = [c for c in tbl.columns if c.startswith("pnl10_")] + [c for c in tbl.columns if c.startswith("dd10_2")]
    print("\n## Stress windows, 10%-vol-rescaled net ($80): window PnL (fraction of base) and max DD inside the window\n"); print(L.fmt(c80[cols5], "{:.3f}"))
    cols6 = [c for c in tbl.columns if c.startswith("pnlraw_")]
    print("\n## Stress windows, RAW net ($80) PnL as sized (fraction of $1M base)\n"); print(L.fmt(c80[cols6], "{:.3f}"))
    print("\n## Net Sharpe at 1x / 2x / 3x of each cost column\n")
    m = {}
    for name, r in runs.items():
        g = r["pnl"]["gross"]
        for ck, cv in COSTS.items():
            m[f"{name}|{ck}"] = {f"{k}x": L.sharpe(g - k * r["cost_fills"] * cv) for k in (1, 2, 3)}
    print(L.fmt(pd.DataFrame(m).T, "{:.3f}"))
    print("\n## Yearly net Sharpe ($80): theta rules minus the unconditional benchmark of the same config (K3)\n")
    def ysh(s): return s.groupby(s.index.year).apply(L.sharpe)
    yd = {}
    for cfg, bench in [("A", "A_uncond"), ("B", "B_uncond"), ("Bsp", "Bsp_uncond")]:
        base = ysh(runs[bench]["pnl"]["c80"])
        yd[f"{bench}"] = base
        for th in THETAS:
            yd[f"{cfg}_th{th}-uncond"] = ysh(runs[f"{cfg}_th{th}"]["pnl"]["c80"]) - base
    print(L.fmt(pd.DataFrame(yd), "{:.2f}"))
    print("\n## Yearly net PnL ($80, fraction of base)\n")
    yp = {n: runs[n]["pnl"]["c80"].groupby(runs[n]["pnl"]["c80"].index.year).sum() / BASE for n in ["A_uncond", "A_th0.0", "A_th0.1", "B_uncond", "B_th0.0", "B_th0.1", "Bsp_th0.0", "A2s_th0.0", "A_longbw_th0"]}
    print(L.fmt(pd.DataFrame(yp), "{:.3f}"))
    print("\n## Weekly SHORT target return by r-decile (USD per contract, gross, unconditional, no sizing); t = mean/se\n")
    rec = runs["A_uncond"]["rec"]; rec = rec[(rec["on"] == 1) & rec["r"].notna()].copy()
    rec["short_pc"] = rec["short_g"] / rec["pos"] * -1 * -1  # pos = -n: short_g = -n*leg -> per short contract = short_g / n
    rec["short_pc"] = rec["short_g"] / rec["n"]
    rec["dec"] = pd.qcut(rec["r"], 10, labels=False, duplicates="drop")
    g = rec.groupby("dec").agg(n=("r", "size"), r_lo=("r", "min"), r_hi=("r", "max"), mean=("short_pc", "mean"),
                               t=("short_pc", lambda x: x.mean() / x.std(ddof=1) * np.sqrt(len(x))), hit=("short_pc", lambda x: (x > 0).mean()))
    print(L.fmt(g, "{:.3f}"))
    neg = rec[rec["r"] < 0]["short_pc"]; pos_ = rec[rec["r"] > 0]["short_pc"]
    print(f"\nr<0 weeks: n {len(neg)}, mean short USD/contract {neg.mean():.0f}, t {neg.mean()/neg.std(ddof=1)*np.sqrt(len(neg)):.2f}; "
          f"r>0 weeks: n {len(pos_)}, mean {pos_.mean():.0f}, t {pos_.mean()/pos_.std(ddof=1)*np.sqrt(len(pos_)):.2f}")
    print("r stats:", rec["r"].describe().round(3).to_dict())
    print("share of weeks r>0:", round(float((rec['r'] > 0).mean()), 3), "r>0.05:", round(float((rec['r'] > 0.05).mean()), 3), "r>0.10:", round(float((rec['r'] > 0.10).mean()), 3))
    print("\n## Sizing diagnostics (A_uncond): n_raw vs ADV cap\n")
    a = runs["A_uncond"]["rec"]
    print("n_raw quantiles:", a["n_raw"].quantile([0.1, 0.5, 0.9, 1.0]).to_dict(), "| cap quantiles:", a["cap"].quantile([0.1, 0.5, 0.9]).to_dict(),
          "| weeks cap binds:", int((a["n_raw"] > a["cap"]).sum()), "| sigma20 NaN weeks:", int(a["sigma20"].isna().sum()))
    print("largest-N weeks:", a.nlargest(5, "n")[["d", "contract", "r", "sigma20", "n"]].to_string(index=False))
    print("\n## 2018-02 and 2020-03 week by week (A_th0.0, as sized; USD)\n")
    for w in ["2018-01-29", "2020-02-14"]:
        seg = runs["A_th0.0"]["rec"]; seg = seg[(seg["d"] >= pd.Timestamp(w)) & (seg["d"] <= pd.Timestamp(w) + pd.Timedelta(days=40))]
        print(seg[["d", "contract", "r", "sigma20", "n", "side", "short_g", "carry", "spot", "curve"]].round(3).to_string(index=False)); print()
    segB = runs["B_th0.0"]["rec"]; segB = segB[(segB["d"] >= pd.Timestamp("2018-01-29")) & (segB["d"] <= pd.Timestamp("2018-02-16"))]
    print("B_th0.0 2018-02:", segB[["d", "n", "short_g", "hedge_g"]].round(0).to_string(index=False))
    segB = runs["B_th0.0"]["rec"]; segB = segB[(segB["d"] >= pd.Timestamp("2020-02-14")) & (segB["d"] <= pd.Timestamp("2020-03-20"))]
    print("B_th0.0 2020-03:", segB[["d", "n", "short_g", "hedge_g"]].round(0).to_string(index=False))


if __name__ == "__main__":
    main()
