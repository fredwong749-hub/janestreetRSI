"""F2-000009 falsification (Lead, debate 9 R3). Store.as_of only (through f2_lib / f2_daily_panel / f2_state_panel).
NOT a backtest, NOT a score: an engine stand-in (positions held settle-to-settle at the 15:59 ET ES.c.0 close within
contract, state changes applied at the close of the release day = the first NYSE close at or after the CFTC
available_ts, roll legs on the vendor roll, configs/costs.yaml per-side $14.21 rth_close, ASSUMED). All numbers
UNVALIDATED. Thresholds: the Critic's R2 (b) of debate 9 (debate_parts/d9_r2_critic.md, commit e7cdd08), copied into
KILL_RULE / kill() below BEFORE the first run; the Proposer's R1 lines (commit 8e70085) are lines 1-5, 8.

State: for CFTC.ES row k (sorted by avail_ts, event_time) s_k = dealer net / open interest; z_k = (s_k - mean) / sd of
the 104 preceding rows (all visible at a_k). The daily state z(d) = z of the latest row with avail_ts <= 15:59 ET of
NYSE day d (f2_state_panel.signal_asof: avail_ts only, never the Tuesday as-of date). pos(d) = rule(z(d-1)).
Books (1 lot): G0 = +1 if z >= 1, -1 if z <= -1 else 0 (dealer); G1 = sign(z) (dealer, always in); G2 = the G0 rule on
the leveraged-fund net/OI z with the sign reversed; controls LAG4 (G0 on z of 4 reports earlier), AM (G0 on the
asset-manager z, sign reversed), LA (G0 with the Tuesday as-of date as the signal day: LOOK-AHEAD, diagnostic only),
W52 (52-row window), EXP (G1 with the expanding mean, Eq. 20 form), CONS (G0 on CFTC.ES_CONS).
Weekly regressions: at each signal day D_k (the NYSE close that first sees row k; backlog rows collapse to the last),
R_k = sum of r_es over D_k+1 .. D_{k+1}; R_k = a + b z_k (HAC 5); joint with z_{k-4}.
"""
from __future__ import annotations

import datetime as dt
import resource
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import f2_lib as L  # noqa: E402
import f2_000007_falsify as F7  # noqa: E402  (statistics / stand-in helpers; its main() is not run)
import f2_state_panel as SP  # noqa: E402

BASE = 1_000_000.0
PV = 50.0
SIDE = F7.SIDE
WIN = 104
ERAS = {"2010-17": ("2010-06-08", "2017-12-31"), "2018-25": ("2018-01-01", "2025-06-30"), "2014-25": ("2014-01-01", "2025-06-30"),
        "2010-25": ("2010-06-08", "2025-06-30"), "2010-13": ("2010-06-08", "2013-12-31"), "2014-18": ("2014-01-01", "2018-12-31"), "2019-25": ("2019-01-01", "2025-06-30")}
OUT = Path(__file__).with_name("f2_000009_falsify_out.md")
_lines: list[str] = []


def P(s: str = "") -> None:
    print(s)
    _lines.append(s)


# ---- KILL rule: copied from the Critic's R2 (b) of debate 9 (commit e7cdd08) BEFORE the first run ----
KILL_RULE = (
    "KILL(G0) = ANY of: (1) b(dealer z, 2014-25) <= 0 OR t < 2.0, OR b(2010-25) <= 0 OR t < 2.0; (2) t(b - b4, 2010-25) < 2.0; "
    "(3) gross $ per round trip of G0 on 2014-25 < 10 bp of the median lot notional; (4) book alpha (daily net-1x PnL / notional on r_es, HAC 5): "
    "t < 2.0 on 2014-25 OR on 2010-25; (5) b(dealer z, 2018-25) <= 0; (6) SR_net1 < 0.773; (7) SR_net2 < 0.3 OR SR_net3 <= 0; (8) DD10 > 15 %; "
    "(9) ES97.5(active) > 3.0 sd(active); (10) top-5 > 25 % OR positive years < 10 of 16; (11) DSR_judge < 0.95 at N = 3. "
    "REVISE = KILL(G0) AND some V in {G1 (lines 1-2 on the same dealer b), G2 (lines 1-2 on the lev-fund z with the reversed sign)} has every clause "
    "false AND DSR(V) >= 0.95. PASS = KILL(G0) false.")


def kill(d: dict) -> tuple[bool, list[str]]:
    c = [
        ("1 b(2014-25) <= 0 or t < 2, or b(2010-25) <= 0 or t < 2", d["b_2014-25"] <= 0 or d["t_2014-25"] < 2.0 or d["b_2010-25"] <= 0 or d["t_2010-25"] < 2.0),
        ("2 t(b - b_lag4, 2010-25) < 2", d["t_vs_lag4"] < 2.0),
        ("3 gross per round trip (2014-25) < 10 bp", d["bp_per_rt_2014-25"] < 10.0),
        ("4 alpha t(2014-25) < 2 or alpha t(2010-25) < 2", d["t_a_2014-25"] < 2.0 or d["t_a_2010-25"] < 2.0),
        ("5 b(2018-25) <= 0", d["b_2018-25"] <= 0),
        ("6 SR_net1 < 0.773", d["SR_net1"] < 0.773),
        ("7 SR_net2 < 0.3 or SR_net3 <= 0", d["SR_net2"] < 0.3 or d["SR_net3"] <= 0),
        ("8 DD10 > 15%", d["DD10"] > 0.15),
        ("9 ES97.5(active) > 3 sd(active)", d["ES975_over_sd"] > 3.0),
        ("10 top5 > 25% or pos_years < 10", d["top5_share"] > 0.25 or d["pos_years"] < 10),
        ("11 DSR < 0.95", d["DSR"] < 0.95),
    ]
    return any(v for _, v in c), [f"{k}: {'TRUE' if v else 'false'}" for k, v in c]


def add_z(c: pd.DataFrame, inst: str, col: str, win: int | None, name: str) -> pd.DataFrame:
    """z-score of ``col`` against the preceding ``win`` rows (expanding when win is None, min 104) of ``inst``; rows are in
    (avail_ts, event_time) order, so every row in the window is visible when the current row is."""
    x = c[c["instrument_id"] == inst].sort_values(["avail_ts", "event_time"]).copy()
    s = x[col]
    if win is None:
        m, sd = s.shift(1).expanding(WIN).mean(), s.shift(1).expanding(WIN).std(ddof=1)
    else:
        m, sd = s.shift(1).rolling(win).mean(), s.shift(1).rolling(win).std(ddof=1)
    x[name] = (s - m) / sd
    x[name + "_lag4"] = x[name].shift(4)
    return x


def close_ts(days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(days + pd.Timedelta(hours=15, minutes=59)).tz_localize(L.NY).tz_convert("UTC")


def daily_state(x: pd.DataFrame, inst: str, cols: list[str], days: pd.DatetimeIndex, lookahead: bool = False) -> pd.DataFrame:
    y = x.copy()
    if lookahead:   # DIAGNOSTIC ONLY: pretend the Tuesday row is visible at the Tuesday's close
        y["avail_ts"] = pd.DatetimeIndex(y["asof_date"] + pd.Timedelta(hours=15, minutes=59)).tz_localize(L.NY).tz_convert("UTC")
        y = y.sort_values(["avail_ts", "event_time"])
    out = pd.DataFrame(index=days)
    ts = close_ts(days)
    for col in cols:
        s = SP.signal_asof(y, inst, col, ts)
        out[col] = s[col].to_numpy()
        out["asof_date"] = s["asof_date"].to_numpy()
        out["avail_ts"] = s["avail_ts"].to_numpy()
        assert (pd.DatetimeIndex(out["avail_ts"].dropna()).tz_convert("UTC") <= ts[out["avail_ts"].notna()]).all(), "a row was used before its avail_ts"
    out["staleness_d"] = (out.index - pd.DatetimeIndex(out["asof_date"])).days
    return out


def rule_ext(z: pd.Series, thr: float = 1.0) -> pd.Series:
    return pd.Series(np.where(z >= thr, 1.0, np.where(z <= -thr, -1.0, 0.0)), index=z.index).where(z.notna(), 0.0)


def weekly(es: pd.DataFrame, st_daily: pd.DataFrame, zcol: str) -> pd.DataFrame:
    """One row per signal day (the day the visible row changes): z at that close, R = sum r_es over the following days
    up to and including the next signal day."""
    chg = st_daily["asof_date"].ne(st_daily["asof_date"].shift()) & st_daily["asof_date"].notna()
    sig = st_daily.index[chg]
    r = es["r_es"].fillna(0.0)
    cr = r.cumsum()
    loc = pd.Series(np.arange(len(es)), index=es.index)
    rows = []
    for a, b in zip(sig[:-1], sig[1:]):
        ia, ib = loc[a], loc[b]
        rows.append({"D": a, "z": st_daily.at[a, zcol], "z_lag4": st_daily.at[a, zcol + "_lag4"], "R": float(cr.iloc[ib] - cr.iloc[ia]), "ndays": ib - ia,
                     "staleness_d": st_daily.at[a, "staleness_d"]})
    return pd.DataFrame(rows).set_index("D")


def reg(w: pd.DataFrame, era: str, lag: bool = False) -> dict:
    a, b = ERAS[era]
    x = w.loc[a:b].dropna(subset=["z"] + (["z_lag4"] if lag else []))
    cols = [np.ones(len(x)), x["z"].to_numpy()] + ([x["z_lag4"].to_numpy()] if lag else [])
    bb, t, V = F7.hac_ols(x["R"].to_numpy(), np.column_stack(cols), 5)
    d = {"n": len(x), "a_bp": 1e4 * bb[0], "b_bp/sd": 1e4 * bb[1], "t_b": float(t[1])}
    if lag:
        d["b4_bp/sd"], d["t_b4"] = 1e4 * bb[2], float(t[2])
        se = np.sqrt(V[1, 1] + V[2, 2] - 2 * V[1, 2])
        d["t(b-b4)"] = float((bb[1] - bb[2]) / se) if se > 0 else np.nan
    return d


def rt_stats(v: pd.DataFrame, es: pd.DataFrame, era: str) -> dict:
    a, b = ERAS[era]
    x = v.loc[a:b]
    chg = (x["pos"] - x["pos"].shift(1).fillna(0)).abs()
    sides = float(chg.sum())
    rts = sides / 2
    notional = float((PV * es["es_c1559"]).loc[a:b].median())
    gross = float(x["gross"].sum())
    return {"round_trips": rts, "rt/yr": rts / (len(x) / 252), "gross_$": gross, "gross_$/rt": gross / rts if rts else np.nan,
            "bp_per_rt": 1e4 * gross / rts / notional if rts else np.nan, "median_lot_$": notional}


def alpha_beta(v: pd.DataFrame, es: pd.DataFrame, era: str) -> dict:
    a, b = ERAS[era]
    notional = (PV * es["es_c1559"].ffill().shift(1)).reindex(v.index)
    y = (v["net1"] / notional).loc[a:b].to_numpy()
    x = es["r_es"].loc[a:b].to_numpy()
    bb, t, _ = F7.hac_ols(y, np.column_stack([np.ones(len(x)), x]), 5)
    return {f"alpha_{era}_bp/d": 1e4 * bb[0], f"t_a_{era}": float(t[0]), f"beta_{era}": float(bb[1]), f"t_b_{era}": float(t[1])}


def main() -> None:
    t0 = time.time()
    st = L.store()
    p, _mps, cftc = SP.build(st)
    P(f"# F2-000009 falsification output (Lead, debate 9 R3; run {dt.date.today()}; Store.as_of only; UNVALIDATED stand-ins)\n")
    P(f"KILL rule (copied before the run, Critic R2 commit e7cdd08): {KILL_RULE}\n")
    p["r_es"] = np.log(p["es_c1559"] / p["es_c1559"].ffill().shift(1))
    roll = p["es_roll_in"].fillna(False).astype(bool)
    prev = p["es_c1559"].ffill().shift(1)
    p.loc[roll, "r_es"] = np.log(p.loc[roll, "es_roll_out_px"] / prev[roll]) + np.log(p.loc[roll, "es_c1559"] / p.loc[roll, "es_roll_in_px"])
    p.loc[p["es_c1559"].isna(), "r_es"] = np.nan
    es = p.loc["2010-06-08":"2025-06-30"].copy()
    days = es.index

    # states
    xd = add_z(cftc, "CFTC.ES", "dealer_net_oi", WIN, "z")
    xd = add_z(xd, "CFTC.ES", "dealer_net_oi", 52, "z52")
    xd = add_z(xd, "CFTC.ES", "dealer_net_oi", None, "zexp")
    xd = add_z(xd, "CFTC.ES", "lev_money_net_oi", WIN, "zlev")
    xd = add_z(xd, "CFTC.ES", "asset_mgr_net_oi", WIN, "zam")
    xc = add_z(cftc, "CFTC.ES_CONS", "dealer_net_oi", WIN, "z")
    S = daily_state(xd, "CFTC.ES", ["z", "z_lag4", "z52", "z52_lag4", "zexp", "zexp_lag4", "zlev", "zlev_lag4", "zam", "zam_lag4", "dealer_net_oi"], days)
    S_la = daily_state(xd, "CFTC.ES", ["z", "z_lag4"], days, lookahead=True)
    S_c = daily_state(xc, "CFTC.ES_CONS", ["z", "z_lag4"], days)

    P("## 0. Coverage and availability accounting\n")
    P(f"NYSE days {len(es)}; CFTC.ES rows {int((xd['instrument_id']=='CFTC.ES').sum())}, with a 104-row z {int(xd['z'].notna().sum())} (first {xd.loc[xd['z'].notna(), 'asof_date'].min().date()}); "
      f"daily state defined on {int(S['z'].notna().sum())} of {len(S)} days; staleness of the state at the close (days since the as-of Tuesday): median {S['staleness_d'].median():.0f}, "
      f"p90 {S['staleness_d'].quantile(0.9):.0f}, max {S['staleness_d'].max():.0f} (shutdown backlogs); look-ahead variant median staleness {S_la['staleness_d'].median():.0f}; "
      f"distinct signal days {int((S['asof_date'].ne(S['asof_date'].shift()) & S['asof_date'].notna()).sum())}; assert passed: no row used before its avail_ts")
    P(f"share of days with |z| >= 1 (dealer): {float((S['z'].abs() >= 1).mean()):.3f} (z >= 1: {float((S['z'] >= 1).mean()):.3f}, z <= -1: {float((S['z'] <= -1).mean()):.3f}); "
      f"lev-fund |zlev| >= 1: {float((S['zlev'].abs() >= 1).mean()):.3f}; asset-mgr |zam| >= 1: {float((S['zam'].abs() >= 1).mean()):.3f}; "
      f"z52 |z| >= 1: {float((S['z52'].abs() >= 1).mean()):.3f}; corr(z, z_lag4) {S[['z', 'z_lag4']].corr().iloc[0, 1]:.3f}; corr(z, zexp) {S[['z', 'zexp']].corr().iloc[0, 1]:.3f}")
    yr = S.groupby(S.index.year)["z"].agg(["mean", "min", "max"])
    P("dealer z by year (mean / min / max): " + "; ".join(f"{y} {r['mean']:.2f} [{r['min']:.1f}, {r['max']:.1f}]" for y, r in yr.iterrows()))
    P(f"maxrss after the panel {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6:.2f} GB\n")

    P("## 1. Weekly predictive regressions (R_k = next-week ES log return after the signal close; b in bp per sd of the state; HAC(5))\n")
    W = {"dealer": weekly(es, S, "z"), "dealer_z52": weekly(es, S, "z52"), "dealer_zexp": weekly(es, S, "zexp"), "lev_fund": weekly(es, S, "zlev"),
         "asset_mgr": weekly(es, S, "zam"), "dealer_LOOKAHEAD": weekly(es, S_la, "z"), "dealer_ES_CONS": weekly(es, S_c, "z")}
    rows = {}
    for name, w in W.items():
        for era in ("2010-17", "2018-25", "2014-25", "2010-25"):
            d = reg(w, era)
            dl = reg(w, era, lag=True)
            rows[(name, era)] = {**d, "b_lag4_only_bp/sd": reg(w.assign(z=w["z_lag4"]), era)["b_bp/sd"], "t_lag4_only": reg(w.assign(z=w["z_lag4"]), era)["t_b"],
                                 "b|joint": dl["b_bp/sd"], "b4|joint": dl["b4_bp/sd"], "t(b-b4)": dl["t(b-b4)"],
                                 "mean R|z>=1_bp": 1e4 * w.loc[ERAS[era][0]:ERAS[era][1]].query("z >= 1")["R"].mean(),
                                 "mean R|z<=-1_bp": 1e4 * w.loc[ERAS[era][0]:ERAS[era][1]].query("z <= -1")["R"].mean(),
                                 "mean R_bp": 1e4 * w.loc[ERAS[era][0]:ERAS[era][1]]["R"].mean()}
    t1 = pd.DataFrame(rows).T
    t1.index.names = ["state", "era"]
    P(L.fmt(t1.reset_index().set_index("state"), "{:.2f}"))
    P()
    P("### Conditional signed weekly return of the extremes rule, sign(z) x R on |z| >= 1 weeks (bp per week, HAC t, n), dealer z\n")
    w = W["dealer"]
    for era in ("2010-13", "2014-18", "2019-25", "2010-17", "2018-25", "2014-25", "2010-25"):
        x = w.loc[ERAS[era][0]:ERAS[era][1]]
        act = x[x["z"].abs() >= 1]
        y = np.sign(act["z"]) * act["R"]
        yl = np.sign(x["z"]) * x["R"]
        P(f"- {era}: extremes {1e4*y.mean():.1f} bp (t {L.nw_t(y.to_numpy(), 5):.2f}, n {len(y)}, share {len(y)/len(x):.2f}, mean |z| {act['z'].abs().mean():.2f}); "
          f"always-in sign(z) {1e4*yl.mean():.1f} bp (t {L.nw_t(yl.dropna().to_numpy(), 5):.2f}, n {int(yl.notna().sum())}); unconditional week {1e4*x['R'].mean():.1f} bp")
    P()

    P("## 2. Book stand-ins (1 lot, $14.21 per side + roll legs; pos(d) = rule(state at the previous close); NYSE-day series 2010-06-08..2025-06-30)\n")
    pos = {"G0": rule_ext(S["z"]).shift(1), "G1": np.sign(S["z"]).fillna(0).shift(1), "G2": (-rule_ext(S["zlev"])).shift(1),
           "LAG4": rule_ext(S["z_lag4"]).shift(1), "AM": (-rule_ext(S["zam"])).shift(1), "LA_lookahead": rule_ext(S_la["z"]).shift(1),
           "W52": rule_ext(S["z52"]).shift(1), "EXP": np.sign(S["zexp"]).fillna(0).shift(1), "CONS": rule_ext(S_c["z"]).shift(1)}
    books = {k: F7.stand_in(es, v.fillna(0)) for k, v in pos.items()}
    tp = pd.DataFrame({k: F7.pooled(v) for k, v in books.items()}).T.apply(pd.to_numeric)
    tp.index.name = "book"
    P(L.fmt(tp, "{:.3f}"))
    P()
    P("### Round trips and gross edge per round trip (2014-25 / 2010-25)\n")
    trt = pd.DataFrame({k: {**{f"{a}_{era}": b for era in ("2014-25", "2010-25") for a, b in rt_stats(v, es, era).items()}} for k, v in books.items()}).T
    trt.index.name = "book"
    P(L.fmt(trt, "{:.2f}"))
    P()
    P("### Alpha / beta of the daily net-1x PnL / notional on the ES day return (HAC 5)\n")
    ab = {k: {**alpha_beta(v, es, "2014-25"), **alpha_beta(v, es, "2010-25")} for k, v in books.items()}
    tab = pd.DataFrame(ab).T
    tab.index.name = "book"
    P(L.fmt(tab, "{:.3f}"))
    P()
    P("### D9 (whole-series 10 % rescale on $1 M; ES97.5 on active days = position or fill, ruling 12)\n")
    td9 = pd.DataFrame({k: F7.d9(v) for k, v in books.items()}).T
    for c in td9.columns:
        if c != "worst5_%equity":
            td9[c] = pd.to_numeric(td9[c])
    td9.index.name = "book"
    P(L.fmt(td9, "{:.3f}"))
    P()
    P("### D10 (observed top-5 share of net 1x vs the Gaussian null; 400 draws, seed 0)\n")
    for k, v in books.items():
        act = v.loc[v["active"], "net1"]
        P(f"- {k}: n_active {int(v['active'].sum())}, mean ${act.mean():.0f}, sd ${act.std(ddof=1):.0f}, observed {tp.loc[k, 'top5_share']:.3f}, "
          f"Gaussian null {F7.gaussian_null_top5(int(v['active'].sum()), act.mean(), act.std(ddof=1)):.3f}")
    P()
    P("### DSR (judge formula over the three GRID net-1x series G0/G1/G2)\n")
    grid = {k: books[k]["net1"] for k in ("G0", "G1", "G2")}
    tdsr = pd.DataFrame({k: F7.dsr_judge(grid, k) for k in grid}).T
    tdsr.index.name = "book"
    P(L.fmt(tdsr, "{:.3f}"))
    P()

    P("## 3. Calendar years (net 1x $ per lot) and the G0 position share\n")
    y = pd.DataFrame({k: v.groupby(v.index.year)["net1"].sum() for k, v in books.items()})
    g0 = books["G0"]
    y.insert(0, "G0_long_days", g0.groupby(g0.index.year)["pos"].apply(lambda s: int((s > 0).sum())))
    y.insert(1, "G0_short_days", g0.groupby(g0.index.year)["pos"].apply(lambda s: int((s < 0).sum())))
    y.index.name = "year"
    P(L.fmt(y, "{:.0f}"))
    P()
    P("## 4. Stress windows (net 1x $ per lot; DD inside the window at the 10 % rescale)\n")
    for k in ("G0", "G1", "G2"):
        P(f"### {k}\n")
        P(L.fmt(F7.stress(books[k]), "{:.3f}"))
        P()
    P("### G0 state episodes (runs of a non-zero position): count, mean / max length in NYSE days, and the 2024-01..2025-06 path\n")
    pg = g0["pos"]
    runs = (pg != pg.shift()).cumsum()
    ep = pg[pg != 0].groupby(runs[pg != 0]).agg(["first", "size"])
    ep.index = pg[pg != 0].groupby(runs[pg != 0]).apply(lambda s: s.index[0])
    P(f"episodes {len(ep)} (long {int((ep['first'] > 0).sum())}, short {int((ep['first'] < 0).sum())}); mean length {ep['size'].mean():.1f} days, max {int(ep['size'].max())}; "
      f"episodes >= 60 days: {int((ep['size'] >= 60).sum())}")
    P("- longest episodes: " + "; ".join(f"{d.date()} {'long' if r['first'] > 0 else 'short'} {int(r['size'])} d" for d, r in ep.sort_values('size', ascending=False).head(6).iterrows()))
    late = g0.loc["2024-01-01":"2025-06-30"]
    P(f"- 2024-01..2025-06: long days {int((late['pos'] > 0).sum())}, short days {int((late['pos'] < 0).sum())}, flat {int((late['pos'] == 0).sum())}, net 1x ${late['net1'].sum():.0f}; "
      f"dealer z range in the period [{S.loc['2024-01-01':'2025-06-30', 'z'].min():.2f}, {S.loc['2024-01-01':'2025-06-30', 'z'].max():.2f}]")
    P()

    P("## 5. KILL evaluation (Critic R2 (b), commit e7cdd08)\n")
    results = {}
    for k in ("G0", "G1", "G2"):
        w = W["dealer"] if k != "G2" else W["lev_fund"].assign(z=-W["lev_fund"]["z"], z_lag4=-W["lev_fund"]["z_lag4"])   # G2: reversed sign => b must be > 0 on -z
        r14, r10, r18 = reg(w, "2014-25"), reg(w, "2010-25"), reg(w, "2018-25")
        rl = reg(w, "2010-25", lag=True)
        dd = {"b_2014-25": r14["b_bp/sd"], "t_2014-25": r14["t_b"], "b_2010-25": r10["b_bp/sd"], "t_2010-25": r10["t_b"], "t_vs_lag4": rl["t(b-b4)"],
              "bp_per_rt_2014-25": float(trt.loc[k, "bp_per_rt_2014-25"]), "t_a_2014-25": ab[k]["t_a_2014-25"], "t_a_2010-25": ab[k]["t_a_2010-25"],
              "b_2018-25": r18["b_bp/sd"], "SR_net1": tp.loc[k, "SR_net1"], "SR_net2": tp.loc[k, "SR_net2"], "SR_net3": tp.loc[k, "SR_net3"],
              "DD10": td9.loc[k, "DD10"], "ES975_over_sd": td9.loc[k, "ES975_over_sd"], "top5_share": tp.loc[k, "top5_share"], "pos_years": tp.loc[k, "pos_years"],
              "DSR": tdsr.loc[k, "DSR"]}
        killed, lines = kill(dd)
        results[k] = (killed, lines, dd)
        P(f"### {k}: {'KILL' if killed else 'clears every line'} ({sum(l.endswith('TRUE') for l in lines)} of 11 true)\n")
        P("inputs: " + ", ".join(f"{a} {b:.3f}" if isinstance(b, float) else f"{a} {b}" for a, b in dd.items()))
        for l in lines:
            P(f"- {l}")
        P()
    g0k = results["G0"][0]
    rev = [k for k in ("G1", "G2") if not results[k][0] and results[k][2]["DSR"] >= 0.95]
    verdict = "PASS -> SUBMIT" if not g0k else (f"REVISE -> {rev}" if rev else "KILL")
    P(f"**Verdict by the pre-committed rule: {verdict}.**")
    P(f"\nmaxrss {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6:.2f} GB, wall {time.time()-t0:.0f}s")
    OUT.write_text("\n".join(_lines) + "\n")


if __name__ == "__main__":
    main()
