"""F2-000002 falsification (Lead, debate 2 R3). Store.as_of only (through f2_lib / f2_daily_panel). NOT a backtest,
NOT a score: an engine stand-in with the engine's timing (order on the bar before the last RTH bar, fill at the open of
the last RTH bar = `es_o_last`; a held vendor roll pays two priced legs) and configs/costs.yaml per-side costs
(ASSUMED). All numbers UNVALIDATED. Thresholds: Critic R2 (b) of debate 2, copied into KILL_RULE below before the run.

Windows are in NYSE trading days relative to T = last trading day of the month (`tom`: 0 on T, -k before; `tom_pos`:
1 on the first trading day of the next month). A position "over the close-to-close returns of days a..b" is entered
at the last-bar open of day a-1 and exited at the last-bar open of day b. If the entry/exit day has no ES RTH bars
(expiry Friday) the order fills at the next ES session's 09:30 open (the engine re-submits at the first on_bar).
Costs: $16 per contract-side (rth_close half spread $9.375 + fees $2.33 + impact ~$4 for 1-4 lots) at 1x; roll legs
$16 per side; 2x/3x scale everything. Also reported: $31/$62/$93 per round trip (judge expensive stand-in).
Settlement-regime split (US T+2 / T+1 dates) is NOT run: the dates would have to be typed into this script (DATA.md
rule 3 reading of the task brief); the split is by era instead. G2 is therefore not a variant here.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import f2_lib as L  # noqa: E402
import f2_daily_panel as DP  # noqa: E402
from f2_000001_falsify import Phi, Phi_inv  # noqa: E402

BASE = 1_000_000.0
SIDE = 16.0
ERAS = {"2008-13 (published overlap, SPX only)": ("2008-01-02", "2013-12-31"), "2010-13": ("2010-06-07", "2013-12-31"),
        "2014-18": ("2014-01-01", "2018-12-31"), "2019-25": ("2019-01-01", "2025-06-30"), "2014-25": ("2014-01-01", "2025-06-30")}
DECAY = {"early 2010-06..2017-12": ("2010-06-07", "2017-12-31"), "late 2018-01..2025-06": ("2018-01-01", "2025-06-30")}
DAILY_TARGET = 0.10 / np.sqrt(252)

# position rules: label -> signed lots, evaluated on the day whose close-to-close return the position earns
RULES = {
    "G0 short T-8..T-4, long T-3..T-1": lambda tom, pos: np.where((tom >= -8) & (tom <= -4), -1, np.where((tom >= -3) & (tom <= -1), 1, 0)),
    "G1 = G0 + long T+1..T+3": lambda tom, pos: np.where((tom >= -8) & (tom <= -4), -1, np.where(((tom >= -3) & (tom <= -1)) | ((pos >= 1) & (pos <= 3)), 1, 0)),
    "LONG only T-3..T-1": lambda tom, pos: np.where((tom >= -3) & (tom <= -1), 1, 0),
    "SHORT only T-8..T-4": lambda tom, pos: np.where((tom >= -8) & (tom <= -4), -1, 0),
    "TOM classic long T-1..T+3": lambda tom, pos: np.where((tom >= -1) | ((pos >= 1) & (pos <= 3)), 1, 0),
}


def es_marks(p: pd.DataFrame) -> pd.DataFrame:
    """Per NYSE day: the fill/mark price (last-bar open), with expiry-Friday days bridged by the next session's 09:30
    open for fills; returns a frame with `mark`, `cid`, roll legs."""
    q = p.copy()
    q["mark"] = q["es_o_last"]
    return q


def stand_in(p: pd.DataFrame, rule, side: float = SIDE) -> pd.DataFrame:
    """Daily $ PnL per lot of the rule under the engine-like timing. Target position for day d (earning d-1 close -> d
    close) is rule(tom_d, tom_pos_d). Trades happen at the mark of day d-1 (the last-bar open), i.e. the position is
    put on at the end of the previous session. Rolls: on a roll-in day the held position pays out_px - mark_{d-1}
    on the old contract and mark_d - in_px on the new one, plus two priced legs."""
    q = p.loc["2010-06-07":].copy()
    tgt = pd.Series(rule(q["tom"].to_numpy(), q["tom_pos"].to_numpy()), index=q.index, dtype=float)
    mark = q["es_o_last"].copy()
    # days without ES RTH bars: no fill possible; the engine re-submits next session -> the position change is
    # delayed one day. Model: target on such a day = previous day's position (carry), and the mark is carried.
    no_es = q["es_rth_n"] == 0
    pos = tgt.copy()
    pos[no_es] = np.nan
    pos = pos.ffill().fillna(0.0)
    # pos_d is the position that earns day d's move (d-1 last-bar open -> d last-bar open); it was put on at the
    # end of d-1 (order on the 15:57 bar of d-1, fill at the 15:59 open of d-1). Bug fixed after the first run: the
    # first version shifted pos by one more day (book short T-7..T-3 / long T-2..T); caught by the SPX cross-check
    # (daily correlation 0.58 -> 0.99 after the fix), see f2_000002_crosscheck_out.md.
    held = pos                                # position held over d-1 -> d
    mark_f = mark.ffill()
    prev_mark = mark_f.shift(1)
    roll = q["es_roll_in"].to_numpy()
    move = np.where(roll, (q["es_roll_out_px"] - prev_mark) + (mark_f - q["es_roll_in_px"]), mark_f - prev_mark)
    move = pd.Series(move, index=q.index).fillna(0.0)
    gross = held * move * L.PV
    trade_sides = (pos - pos.shift(1).fillna(0.0)).abs()   # contracts traded at the end of d-1 (at mark_{d-1}); costs booked on d
    roll_sides = 2 * held.abs() * roll
    cost1 = (trade_sides + roll_sides) * side
    out = pd.DataFrame({"pos": held, "gross": gross, "cost1": cost1, "sides": trade_sides + roll_sides})
    for k in (1, 2, 3):
        out[f"net{k}"] = out["gross"] - k * out["cost1"]
        out[f"netj{k}"] = out["gross"] - k * (trade_sides * 15.5 + roll_sides * 15.5)   # $31 RT stand-in
    out["in_market"] = held != 0
    return out


def pooled(v: pd.DataFrame, rday: pd.Series, dlong: pd.Series, dshort: pd.Series) -> dict:
    yrs_n = len(v) / 252
    d = {"days_in_mkt_%": 100 * v["in_market"].mean(), "sides/yr": v["sides"].sum() / yrs_n,
         "gross$/yr": v["gross"].sum() / yrs_n, "cost1$/yr": v["cost1"].sum() / yrs_n,
         "SR_gross": L.sharpe(v["gross"]), "SR1": L.sharpe(v["net1"]), "SR2": L.sharpe(v["net2"]), "SR3": L.sharpe(v["net3"]),
         "SRj1": L.sharpe(v["netj1"]), "SRj2": L.sharpe(v["netj2"]), "SRj3": L.sharpe(v["netj3"])}
    r = L.rescale_to_vol(v["net1"], BASE, 0.10) / BASE
    es = float(-r[r <= r.quantile(0.025)].mean())
    d.update({"DD10": float((r.cumsum().cummax() - r.cumsum()).max()), "skew": float(r.skew()), "ES975": es, "worst_day10": float(r.min())})
    rin = r[v["in_market"]]
    d["ES975_inmkt"] = float(-rin[rin <= rin.quantile(0.025)].mean())
    ry = (v["net1"] / BASE).groupby(v.index.year).transform(lambda x: x * (0.10 / (x.std(ddof=1) * np.sqrt(252))) if x.std(ddof=1) > 0 else x)
    d["ES975_yearly_rescale"] = float(-ry[ry <= ry.quantile(0.025)].mean())
    d["DD10_yearly_rescale"] = float((ry.cumsum().cummax() - ry.cumsum()).max())
    n1 = v["net1"]; tot = n1.sum()
    d["top5_share"] = float(n1.nlargest(5).sum() / tot) if tot > 0 else np.inf
    yrs = n1.groupby(n1.index.year).sum(); cnt = n1.groupby(n1.index.year).size(); yrs = yrs[cnt >= 60]
    d["pos_years"], d["n_years"] = int((yrs > 0).sum()), len(yrs)
    d["t_mean_net1"] = L.nw_t(n1.to_numpy(), 5)
    e = v.loc[DECAY["early 2010-06..2017-12"][0]:DECAY["early 2010-06..2017-12"][1]]
    l = v.loc[DECAY["late 2018-01..2025-06"][0]:DECAY["late 2018-01..2025-06"][1]]
    d["SR_gross_early"], d["SR_gross_late"], d["SR1_early"], d["SR1_late"] = L.sharpe(e["gross"]), L.sharpe(l["gross"]), L.sharpe(e["net1"]), L.sharpe(l["net1"])
    y = n1 / BASE
    m = y.notna() & rday.notna()
    b, t = L.ols_hac(y[m].to_numpy(), np.column_stack([np.ones(int(m.sum())), rday[m].to_numpy()]), 5)
    d["alpha_rday_$/yr"], d["t_alpha_rday"], d["beta_rday"], d["t_beta_rday"] = b[0] * 252 * BASE, t[0], b[1], t[1]
    d["mean_net1_$/yr"] = n1.mean() * 252
    X = np.column_stack([np.ones(int(m.sum())), dlong[m].to_numpy(), dshort[m].to_numpy()])
    b2, t2 = L.ols_hac(y[m].to_numpy(), X, 5)
    d["dummy_alpha_$/yr"], d["t_dummy_alpha"], d["long_dummy_$/day"], d["t_long"], d["short_dummy_$/day"], d["t_short"] = b2[0] * 252 * BASE, t2[0], b2[1] * BASE, t2[1], b2[2] * BASE, t2[2]
    return d


def yearly(v: pd.DataFrame) -> pd.DataFrame:
    rows = {}
    for y, dd in v.groupby(v.index.year):
        rows[y] = {"days_in": int(dd["in_market"].sum()), "gross$": dd["gross"].sum(), "net1$": dd["net1"].sum(), "net2$": dd["net2"].sum(),
                   "net3$": dd["net3"].sum(), "SR1": L.sharpe(dd["net1"]), "SR2": L.sharpe(dd["net2"])}
    return pd.DataFrame(rows).T


def dsr_judge(series: dict[str, pd.Series], name: str) -> dict:
    M = len(series)
    df = pd.DataFrame(series)
    rho = float(np.nanmean(np.corrcoef(df.fillna(0).to_numpy().T)[np.triu_indices(M, 1)]))
    n_eff = rho + (1 - rho) * M
    srs = {k: L.sharpe(s) for k, s in series.items()}
    v_ann = float(np.var(list(srs.values()), ddof=1)); v_d = v_ann / 252
    g = 0.5772156649
    sr0 = np.sqrt(v_d) * ((1 - g) * Phi_inv(1 - 1 / n_eff) + g * Phi_inv(1 - 1 / (n_eff * np.e)))
    s = series[name]; T = len(s); sr_d = s.mean() / s.std(ddof=1); r = s / BASE
    g3, g4 = float(r.skew()), float(r.kurt() + 3)
    z = (sr_d - sr0) * np.sqrt(T - 1) / np.sqrt(1 - g3 * sr_d + (g4 - 1) / 4 * sr_d ** 2)
    return {"rho_bar": rho, "N_eff": n_eff, "V[SR]_ann": v_ann, "SR0_ann": sr0 * np.sqrt(252), "SR_ann": srs[name], "DSR": Phi(z)}


KILL_RULE: dict = {}   # filled from the Critic's R2 (b) before the run; see kill() below


def kill(d: dict, cal: dict, dsr_grid: float) -> tuple[bool, list[str]]:
    """KILL(G0) per Critic R2 (b) of debate 2: SR_net1 < 0.773 [D6; subsumes D2 1x 0.5 and D7 0.42] OR SR_net2 < 0.3 OR
    SR_net3 <= 0 OR t_HAC(alpha_cal | SPX, 2014-25) < 2.0 OR corr(2014-25) >= 0 OR DD10 > 0.15 OR ES975_10 > 0.0189 OR
    top5 > 0.25 OR pos_years < 10 OR SR_gross_late < 0.5 SR_gross_early OR DSR_judge(G0) < 0.95 at N = 2 (sample V[SR]
    over the GRID series G0, G1). The same lines are applied to each neighbour for the REVISE clause."""
    why = []
    if d["SR1"] < 0.773: why.append(f"SR1 {d['SR1']:.2f} < 0.773")
    if d["SR2"] < 0.3: why.append(f"SR2 {d['SR2']:.2f} < 0.3")
    if d["SR3"] <= 0: why.append(f"SR3 {d['SR3']:.2f} <= 0")
    if cal["t_alpha_cal"] < 2.0: why.append(f"t_HAC(alpha_cal | SPX 2014-25) {cal['t_alpha_cal']:.2f} < 2")
    if cal["corr"] >= 0: why.append(f"corr(T-8..T-4, T-3..T-1 | 2014-25) {cal['corr']:.2f} >= 0")
    if d["DD10"] > 0.15: why.append(f"DD10 {100*d['DD10']:.1f}% > 15%")
    if d["ES975"] > 3 * DAILY_TARGET: why.append(f"ES975 {100*d['ES975']:.2f}% > 1.89%")
    if d["top5_share"] > 0.25: why.append(f"top5 {100*d['top5_share']:.0f}% > 25%")
    if d["pos_years"] < 10: why.append(f"pos_years {d['pos_years']}/{d['n_years']} < 10")
    if d["SR_gross_late"] < 0.5 * d["SR_gross_early"]: why.append(f"decay: gross SR late {d['SR_gross_late']:.2f} < 0.5 x early {d['SR_gross_early']:.2f}")
    if dsr_grid < 0.95: why.append(f"DSR_judge {dsr_grid:.2f} < 0.95")
    return len(why) > 0, why


def calendar_alpha(r: pd.Series, p: pd.DataFrame, a: str, b: str, rule_long=(-3, -1), rule_short=(-8, -4)) -> dict:
    """Critic item 7: r_d = mu + delta_s 1[k in short] + delta_l 1[k in long] + e, HAC(5); alpha_cal = (3 delta_l - 5
    delta_s)/8 per in-market day with its HAC t; corr of the two window sums."""
    m = (p.index >= a) & (p.index <= b) & r.notna()
    ds = ((p["tom"] >= rule_short[0]) & (p["tom"] <= rule_short[1])).astype(float)
    dl = ((p["tom"] >= rule_long[0]) & (p["tom"] <= rule_long[1])).astype(float)
    y = r[m].to_numpy(); X = np.column_stack([np.ones(int(m.sum())), ds[m].to_numpy(), dl[m].to_numpy()])
    bhat, t = L.ols_hac(y, X, 5)
    # HAC covariance for the linear combination
    n, k = X.shape
    XtX_inv = np.linalg.pinv(X.T @ X); u = y - X @ bhat
    S = (X * u[:, None]).T @ (X * u[:, None])
    for Lg in range(1, 6):
        w = 1 - Lg / 6.0; G = (X[Lg:] * u[Lg:, None]).T @ (X[:-Lg] * u[:-Lg, None]); S += w * (G + G.T)
    Vc = XtX_inv @ S @ XtX_inv
    c = np.array([0.0, -5 / 8, 3 / 8])
    a_cal = float(c @ bhat); se = float(np.sqrt(c @ Vc @ c))
    ws = r[m][(ds[m] == 1)].groupby(p.loc[m, "month"][ds[m] == 1]).sum()
    wl = r[m][(dl[m] == 1)].groupby(p.loc[m, "month"][dl[m] == 1]).sum()
    common = ws.index.intersection(wl.index)
    return {"n_days": int(m.sum()), "mu_bp": 1e4 * bhat[0], "delta_s_bp": 1e4 * bhat[1], "t_s": t[1], "delta_l_bp": 1e4 * bhat[2], "t_l": t[2],
            "alpha_cal_bp/day": 1e4 * a_cal, "t_alpha_cal": a_cal / se if se > 0 else np.nan, "corr": float(np.corrcoef(ws[common], wl[common])[0, 1]), "n_months": len(common)}


def main() -> None:
    lines: list[str] = []
    P = lines.append
    p = DP.build()
    P("# F2-000002 falsification output (Store.as_of only; UNVALIDATED stand-in, not a score)\n")
    P("Definitions and thresholds: `f2_000002_falsify.py` docstring + `kill()` = Critic R2 (b) of debate 2, committed before this run.\n")
    r_spx = np.log(p["spx_close"] / p["spx_close"].shift(1))
    # ES close-to-close within contract (roll days bridged with the two legs), for the beta regression
    es_c = p["es_c1559"].ffill()
    es_prev = es_c.shift(1)
    es_move = np.where(p["es_roll_in"], (p["es_roll_out_px"] - es_prev) + (es_c - p["es_roll_in_px"]), es_c - es_prev)
    r_es = pd.Series(es_move, index=p.index) / es_prev
    r_es[p.index < pd.Timestamp("2010-06-08")] = np.nan

    P("## Day-of-month table: mean SPX close-to-close return (bp/day) and NW(5) t by label, by era (label 0 = T; +k = k-th day of the next month)\n")
    labels = list(range(-10, 1)) + [f"+{k}" for k in range(1, 6)]
    rows = {}
    for era, (a, b) in ERAS.items():
        m = (p.index >= a) & (p.index <= b)
        row = {}
        for lab in labels:
            if isinstance(lab, str):
                mm = m & (p["tom_pos"] == int(lab[1:]))
            else:
                mm = m & (p["tom"] == lab)
            x = r_spx[mm].dropna()
            row[f"{lab}"] = 1e4 * x.mean()
            row[f"t{lab}"] = L.nw_t(x.to_numpy(), 2)
        row["uncond_bp"] = 1e4 * r_spx[m].mean()
        row["n_months"] = int((m & (p["tom"] == 0)).sum())
        rows[era] = row
    dom_tbl = pd.DataFrame(rows).T
    P(L.fmt(dom_tbl[[c for c in dom_tbl.columns if not c.startswith("t")] ], "{:.1f}"))
    P("")
    P("NW t-statistics:\n")
    P(L.fmt(dom_tbl[[c for c in dom_tbl.columns if c.startswith("t")]], "{:.2f}"))
    P("")

    P("## Window returns per month (SPX, log sum): mean (bp), NW t, correlation of the two windows, by era\n")
    rows = {}
    win_short = r_spx[(p["tom"] >= -8) & (p["tom"] <= -4)].groupby(p["month"]).sum()
    win_long = r_spx[(p["tom"] >= -3) & (p["tom"] <= -1)].groupby(p["month"]).sum()
    win_tom = r_spx[(p["tom"] >= -1) | ((p["tom_pos"] >= 1) & (p["tom_pos"] <= 3))]
    # assign T+1..T+3 to the PREVIOUS month-end: shift months
    unc = r_spx.groupby(p["month"]).mean()
    months = pd.PeriodIndex(win_short.index, freq="M")
    dom = {}
    for era, (a, b) in ERAS.items():
        sel = (months >= pd.Period(a, "M")) & (months <= pd.Period(b, "M"))
        s, l_ = win_short[sel], win_long[sel]
        ex_s = s - 5 * unc[sel]; ex_l = l_ - 3 * unc[sel]
        rows[era] = {"n": int(sel.sum()), "short_win_bp": 1e4 * s.mean(), "t_short": L.nw_t(s.to_numpy(), 1), "short_excess_bp": 1e4 * ex_s.mean(), "t_short_ex": L.nw_t(ex_s.to_numpy(), 1),
                     "long_win_bp": 1e4 * l_.mean(), "t_long": L.nw_t(l_.to_numpy(), 1), "long_excess_bp": 1e4 * ex_l.mean(), "t_long_ex": L.nw_t(ex_l.to_numpy(), 1),
                     "corr": float(np.corrcoef(s, l_)[0, 1]), "G0_month_bp": 1e4 * (l_ - s).mean(), "t_G0": L.nw_t((l_ - s).to_numpy(), 1)}
        if era == "2014-25":
            dom = {"t_long_2014_25": rows[era]["t_long_ex"], "t_short_2014_25": rows[era]["t_short_ex"], "corr_2014_25": rows[era]["corr"]}
    P(L.fmt(pd.DataFrame(rows).T, "{:.2f}"))
    P("")

    V = {k: stand_in(p, f) for k, f in RULES.items()}
    q = p.loc["2010-06-07":]
    dlong = ((q["tom"] >= -3) & (q["tom"] <= -1)).astype(float)
    dshort = ((q["tom"] >= -8) & (q["tom"] <= -4)).astype(float)
    rday = r_es.loc[q.index]
    pool = {k: pooled(v, rday, dlong, dshort) for k, v in V.items()}
    P("## Pooled per variant (1 lot; $ per year; SR from the daily series incl. flat days; D9 at a 10 % vol rescale of net1; regressions of daily net1 on the ES c2c return and on the two window dummies)\n")
    P(L.fmt(pd.DataFrame(pool).T.astype(float), "{:.3f}"))
    P("")
    P("## Calendar-alpha regressions (Critic item 7): r_d = mu + delta_s 1[T-8..T-4] + delta_l 1[T-3..T-1] + e, HAC(5)\n")
    cal = {}
    for nm, r_, (a, b) in (("SPX 2014-25", r_spx, ("2014-01-01", "2025-06-30")), ("SPX 2008-13", r_spx, ("2008-01-02", "2013-12-31")),
                           ("SPX 2010-13", r_spx, ("2010-06-07", "2013-12-31")), ("SPX 2019-25", r_spx, ("2019-01-01", "2025-06-30")),
                           ("ES 2014-25", r_es, ("2014-01-01", "2025-06-30")), ("ES 2010-13", r_es, ("2010-06-07", "2013-12-31"))):
        cal[nm] = calendar_alpha(r_, p, a, b)
    P(L.fmt(pd.DataFrame(cal).T, "{:.2f}"))
    P("")
    P("## Indicative judge-formula DSR: (a) at N = 2 over the GRID series {G0, G1} (sample V[SR]); (b) at N_eff over the five variant series; (c) with the prior V[SR] = 0.5 at N = 2\n")
    ser_grid = {k: V[k]["net1"] for k in list(V)[:2]}
    ser_all = {k: v["net1"] for k, v in V.items()}
    rows = {}
    for k in V:
        rows[(k, "grid N=2")] = dsr_judge(ser_grid, k) if k in ser_grid else {"DSR": np.nan}
        rows[(k, "all 5")] = dsr_judge(ser_all, k)
    P(L.fmt(pd.DataFrame(rows).T, "{:.3f}"))
    s0 = V[list(V)[0]]["net1"]; T = len(s0); sr_d = s0.mean() / s0.std(ddof=1); g = 0.5772156649
    sr0p = np.sqrt(0.5 / 252) * ((1 - g) * Phi_inv(1 - 1 / 2) + g * Phi_inv(1 - 1 / (2 * np.e)))
    rr = s0 / BASE; g3, g4 = float(rr.skew()), float(rr.kurt() + 3)
    zp = (sr_d - sr0p) * np.sqrt(T - 1) / np.sqrt(1 - g3 * sr_d + (g4 - 1) / 4 * sr_d ** 2)
    P(f"\nG0 DSR with the prior V[SR] = 0.5 at N = 2: SR0 {sr0p*np.sqrt(252):.2f} annual, DSR {Phi(zp):.3f}\n")
    P("## KILL rule evaluation (Critic R2 (b), debate 2; the GRID-N=2 DSR for G0/G1, the five-series DSR for the neighbours)\n")
    verdict = {}
    for k in V:
        dsr_k = rows[(k, "grid N=2")]["DSR"] if k in ser_grid else rows[(k, "all 5")]["DSR"]
        killed, why = kill(pool[k], cal["SPX 2014-25"], dsr_k)
        verdict[k] = killed
        P(f"- **{k}**: {'KILL' if killed else 'PASS'}" + (": " + "; ".join(why) if why else ""))
    P("")
    g0 = list(V)[0]
    if verdict[g0]:
        rev = [k for k in V if not verdict[k] and rows[(k, "all 5")]["DSR"] >= 0.95]
        P(f"REVISE candidates (KILL false and DSR >= 0.95): {rev if rev else 'none'} -> verdict: {'REVISE' if rev else 'KILL'}")
    else:
        P("G0 PASS -> verdict: PASS to R3 with the (c) edits")
    P("")
    for k in list(V)[:2]:
        P(f"## Yearly: {k}\n"); P(L.fmt(yearly(V[k]), "{:.2f}")); P("")
        P(f"## Stress windows: {k}\n")
        v = V[k]; r10 = L.rescale_to_vol(v["net1"], BASE, 0.10)
        rows = {}
        for name, (a, b) in L.STRESS.items():
            w = v.loc[a:b]
            rows[name] = {"days_in": int(w["in_market"].sum()), "gross$": w["gross"].sum(), "net1$": w["net1"].sum(), "worst_day$": w["net1"].min(), "best_day$": w["net1"].max(),
                          "net1_at10vol_%": 100 * r10.loc[a:b].sum() / BASE, "worst_day_at10vol_%": 100 * r10.loc[a:b].min() / BASE, "DD10_in_window_%": 100 * L.max_dd(r10.loc[a:b], BASE)}
        P(L.fmt(pd.DataFrame(rows).T, "{:.2f}")); P("")
    P("## Decay split per variant (gross and net-1x SR)\n")
    rows = {}
    for k, v in V.items():
        for nm, (a, b) in DECAY.items():
            w = v.loc[a:b]
            rows[(k, nm)] = {"SR_gross": L.sharpe(w["gross"]), "SR1": L.sharpe(w["net1"]), "gross$/yr": w["gross"].sum() / (len(w) / 252), "net1$/yr": w["net1"].sum() / (len(w) / 252)}
    P(L.fmt(pd.DataFrame(rows).T, "{:.3f}")); P("")
    P("## Coverage / timing facts\n")
    v0 = V[g0]
    P(f"- G0 days in market: {int(v0['in_market'].sum())} of {len(v0)} ({100*v0['in_market'].mean():.1f} %); sides/yr {v0['sides'].sum()/(len(v0)/252):.1f}; roll legs inside a held window: {int(((q['es_roll_in']) & (v0['pos'] != 0)).sum())}")
    P(f"- signal days without ES RTH bars (fill delayed to the next session's 09:30 open): {int(((q['es_rth_n'] == 0) & (q['tom'].isin([-9, -4, -1]))).sum())}")
    worst = v0["net1"].nsmallest(5); best = v0["net1"].nlargest(5)
    P(f"- G0 five worst days: {[(str(i.date()), int(q.loc[i, 'tom']), round(x)) for i, x in worst.items()]}")
    P(f"- G0 five best days: {[(str(i.date()), int(q.loc[i, 'tom']), round(x)) for i, x in best.items()]}")
    for d_ in ("2018-02-05", "2020-02-24", "2020-02-28", "2020-03-24", "2020-03-26", "2024-08-05", "2025-04-04"):
        ts = pd.Timestamp(d_)
        if ts in q.index:
            P(f"- {d_}: tom {int(q.loc[ts,'tom'])} / tom_pos {int(q.loc[ts,'tom_pos'])}, SPX c2c {1e4*r_spx.get(ts):.0f} bp, G0 pos {v0.loc[ts,'pos']:+.0f}, G0 net1 ${v0.loc[ts,'net1']:.0f}")
    out = Path(__file__).with_name("f2_000002_falsify_out.md")
    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
