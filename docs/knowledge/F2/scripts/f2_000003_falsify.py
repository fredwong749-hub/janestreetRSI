"""F2-000003 falsification (Lead, debate 3 R3). Store.as_of only (through f2_lib / f2_daily_panel / f2_macro_panel).
NOT a backtest, NOT a score: an engine stand-in with the engine's timing (a signal on bar k fills at the open of bar
k+2) and configs/costs.yaml per-side costs (ASSUMED). All numbers UNVALIDATED. Thresholds: the Critic's R2 (b) of
debate 3, copied into KILL_RULE / kill() below BEFORE the first return statistic was printed.

Windows (release minute m from `macro_events`: 840 = 14:00 ET, 855 = 14:15, 750 = 12:30; d = scheduled decision day,
d-1 = the previous NYSE trading day):
  cash  "L&M 24h"     SPX close of bar m-1 on d-1  ->  SPX close of bar m-1 on d        (the published window)
  cash  "close->rel"  SPX 16:00 close of d-1      ->  SPX close of bar m-1 on d
  cash  "open->rel"   SPX 09:30 open of d         ->  SPX close of bar m-1 on d
  cash  "post 30m"    SPX close of bar m-1 on d   ->  ES close of bar m+29 on d (announcement move, information only)
  ES stand-in G0      long 1 ES.c.0 from the open of bar m+1 on d-1 (entry signal on bar m-1, visible m+0:01)
                      to the open of bar m-1 on d (exit signal on bar m-3, visible m-2+0:01); daily PnL split at the
                      d-1 settlement (last RTH close) so the book has two in-market days per meeting.
Unconditional drift at the same horizon: the SPX bar-(m-1)-to-bar-(m-1) 24-hour return over ALL consecutive NYSE
day pairs that are not FOMC windows (m = 840 throughout for the control, the released-minute convention of the era is
immaterial for a control), same era.
"""
from __future__ import annotations

import sys
from math import erf, sqrt
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import f2_lib as L  # noqa: E402
import f2_macro_panel as MP  # noqa: E402

BASE = 1_000_000.0
PV = 50.0
# per contract-side at 1x: rth_mid half spread $6.25 (14:01 and 13:59 fills are rth_mid) + fees $2.33 + impact ~$2.5
SIDE = 6.25 + 2.33 + 2.5
DAILY_TARGET = 0.10 / np.sqrt(252)
ERAS = {"2008-11 (L&M overlap, SPX)": ("2008-01-02", "2011-12-31"), "2010-13": ("2010-06-07", "2013-12-31"),
        "2012-15": ("2012-01-01", "2015-12-31"), "2016-19": ("2016-01-01", "2019-12-31"),
        "2020-25": ("2020-01-01", "2025-06-30"), "2014-25": ("2014-01-01", "2025-06-30"),
        "full 2008-25 (SPX)": ("2008-01-02", "2025-06-30"), "full 2010-25 (ES window)": ("2010-06-07", "2025-06-30")}


def Phi(x: float) -> float:
    return 0.5 * (1 + erf(x / sqrt(2)))


def Phi_inv(p: float) -> float:
    return NormalDist().inv_cdf(p)


def event_table(p: pd.DataFrame) -> pd.DataFrame:
    """One row per scheduled FOMC decision day d with the window prices."""
    days = p.index
    pos = pd.Series(np.arange(len(days)), index=days)
    rows = []
    for d in days[p["fomc"].to_numpy()]:
        i = pos[d]
        if i == 0:
            continue
        dp = days[i - 1]
        m = int(p.at[d, "fomc_m"])
        r = {"d": d, "d_prev": dp, "m": m,
             "spx_rel_prev": p.at[dp, f"spx_c{m-1}"], "spx_rel": p.at[d, f"spx_c{m-1}"],
             "spx_close_prev": p.at[dp, "spx_close"], "spx_open": p.at[d, "spx_o0930"], "spx_close": p.at[d, "spx_close"],
             "es_entry": p.at[dp, f"es_o{m+1}"], "es_settle_prev": p.at[dp, "es_c1559"], "es_exit": p.at[d, f"es_o{m-1}"],
             "es_post30": p.at[d, f"es_c{m+29}"], "es_rel_close": p.at[d, f"es_c{m-1}"], "es_sig_exit": p.at[d, f"es_o{m-3}"],
             "es_close_prev_open": p.at[dp, "es_o1559"], "es_open": p.at[d, "es_o0930"],
             "roll_prev": bool(p.at[dp, "es_roll_in"]), "roll_d": bool(p.at[d, "es_roll_in"]),
             "cpi_same_day": bool(p.at[d, "cpi"]), "vix_prev": p.at[dp, "vix_close"],
             "vix_prev2": p.at[days[i - 2], "vix_close"] if i >= 2 else np.nan}
        rows.append(r)
    e = pd.DataFrame(rows).set_index("d")
    e["r_lm24"] = np.log(e["spx_rel"] / e["spx_rel_prev"])
    e["r_close_rel"] = np.log(e["spx_rel"] / e["spx_close_prev"])
    e["r_open_rel"] = np.log(e["spx_rel"] / e["spx_open"])
    e["r_prev_pm"] = np.log(e["spx_close_prev"] / e["spx_rel_prev"])            # d-1 14:00 -> 16:00
    e["r_overnight"] = np.log(e["spx_open"] / e["spx_close_prev"])
    e["r_post30_es"] = np.log(e["es_post30"] / e["es_rel_close"])
    e["r_rel_close"] = np.log(e["spx_close"] / e["spx_rel"])                   # release -> 16:00
    # ES stand-in: gross $ per lot, split by settlement day
    e["pnl_prev_gross"] = PV * (e["es_settle_prev"] - e["es_entry"])
    e["pnl_d_gross"] = PV * (e["es_exit"] - e["es_settle_prev"])
    # n_late: the exit signal bar (m-3) is missing -> the SELL fires on the next bar and fills at the release bar's
    # open, priced here at the close of bar m-1 (the Critic's convention)
    e["late"] = e["es_sig_exit"].isna()
    e.loc[e["late"], "es_exit"] = e.loc[e["late"], "es_rel_close"]
    e["r_es_window"] = np.log(e["es_exit"] / e["es_entry"])
    e["r_g1"] = np.log(e["es_exit"] / e["es_close_prev_open"])
    e["r_pre"] = np.log(e["es_settle_prev"] / e["es_entry"])
    e["r_dec"] = np.log(e["es_exit"] / e["es_settle_prev"])
    return e


def control_24h(p: pd.DataFrame, m: int = 840) -> pd.Series:
    """SPX bar-(m-1) close to next NYSE day's bar-(m-1) close, over all consecutive day pairs; indexed by the END day."""
    c = p[f"spx_c{m-1}"]
    r = np.log(c / c.shift(1))
    return r


def hac_mean(x: pd.Series, lags: int = 5) -> tuple[float, float, int]:
    x = x.dropna()
    return float(x.mean()), L.nw_t(x.to_numpy(), lags), len(x)


def excess_reg(p: pd.DataFrame, e: pd.DataFrame, col: str, era: tuple[str, str], m_ctrl: int = 840) -> dict:
    """r_t = mu + delta * 1[FOMC window] + eps on the 24 h bar-(m-1) returns of ALL days in the era; delta = the
    window return in excess of the unconditional drift at the same horizon; HAC(5) t. Also the plain event mean."""
    a, b = era
    ctrl = control_24h(p, m_ctrl).loc[a:b]
    ev = e.loc[a:b, col]
    # the series of 24h returns: on FOMC days use the event's own window (era-correct minute), else the control
    y = ctrl.copy()
    y.loc[ev.index.intersection(y.index)] = ev.reindex(ev.index.intersection(y.index))
    dum = pd.Series(0.0, index=y.index)
    dum.loc[ev.index.intersection(y.index)] = 1.0
    ok = y.notna()
    X = np.column_stack([np.ones(ok.sum()), dum[ok].to_numpy()])
    beta, t = L.ols_hac(y[ok].to_numpy(), X, lags=5)
    mean_ev, t_ev, n_ev = hac_mean(ev)
    return {"n_ev": n_ev, "mean_ev_bp": 1e4 * mean_ev, "t_ev": t_ev, "mu_bp": 1e4 * beta[0], "delta_bp": 1e4 * beta[1],
            "t_delta": float(t[1]), "n_days": int(ok.sum())}


def vix_gate(p: pd.DataFrame, e: pd.DataFrame) -> pd.Series:
    """G2 gate: VIX close two sessions before the decision day >= its trailing-252-session median (visible 16:30 ET
    on t-2, i.e. before the pre-day's entry). Rank gate, no free threshold."""
    med = p["vix_close"].rolling(252, min_periods=252).median()
    pos = pd.Series(np.arange(len(p)), index=p.index)
    out = {}
    for d in e.index:
        i = pos[d]
        if i < 2:
            out[d] = np.nan
            continue
        t2 = p.index[i - 2]
        out[d] = float(p.at[t2, "vix_close"] >= med[t2]) if pd.notna(med[t2]) else np.nan
    return pd.Series(out)


def stand_in(p: pd.DataFrame, e: pd.DataFrame, *, entry: str = "es_entry", side: float = SIDE, side_entry: float | None = None,
             gate: pd.Series | None = None, lots: int = 1) -> pd.DataFrame:
    """Daily $ PnL series (every ES session, zeros when flat) of a long-1-lot book entered at `entry` on the pre-day
    (es_entry = open of bar m+1, rth_mid; es_close_prev_open = open of the 15:59 bar, rth_close) and exited at the
    open of bar m-1 on the decision day; costs per side at 1x; daily split at the pre-day settlement."""
    q = p.loc["2010-06-07":]
    pnl = pd.Series(0.0, index=q.index)
    cost = pd.Series(0.0, index=q.index)
    pos = pd.Series(0, index=q.index)
    ee = e[e.index >= "2010-06-07"]
    se = side if side_entry is None else side_entry
    for d, r in ee.iterrows():
        dp = r["d_prev"]
        if dp not in pnl.index or pd.isna(r[entry]) or pd.isna(r["es_exit"]):
            continue
        if gate is not None and not (gate.get(d, np.nan) == 1.0):
            continue
        pnl[dp] += lots * PV * (r["es_settle_prev"] - r[entry])
        pnl[d] += lots * PV * (r["es_exit"] - r["es_settle_prev"])
        cost[dp] += lots * se
        cost[d] += lots * side
        pos[dp] = lots
        pos[d] = lots
        if r["roll_d"]:   # a held vendor roll between d-1 and d would be two priced legs; the coverage check found
            cost[d] += 2 * lots * side   # no decision day that is a roll-in day, so this never fires on the panel
    return pd.DataFrame({"gross": pnl, "cost1": cost, "pos": pos})


def placebo_windows(p: pd.DataFrame, m: int = 840) -> pd.DataFrame:
    """Same-horizon SPX 24 h returns (bar m-1 close to next day's bar m-1 close) on non-FOMC days, by class:
    all non-FOMC day pairs; non-FOMC Wednesdays (end day); pre-CPI (end day is a CPI day, not FOMC); pre-NFP."""
    r = control_24h(p, m)
    end_is_fomc = p["fomc"]
    out = {
        "non-FOMC, all end days": r[~end_is_fomc],
        "non-FOMC Wednesdays (end day)": r[(~end_is_fomc) & (p.index.day_of_week == 2)],
        "end day = CPI (non-FOMC)": r[(~end_is_fomc) & p["cpi"]],
        "end day = NFP (non-FOMC)": r[(~end_is_fomc) & p["nfp"]],
    }
    return out


def stress_table(v: pd.DataFrame, net_col: str, base: float = BASE) -> pd.DataFrame:
    s = L.rescale_to_vol(v[net_col], base)
    rows = {}
    for name, (a, b) in {**L.STRESS, "2011-08 downgrade (08-01..08-12)": ("2011-08-01", "2011-08-12")}.items():
        w = v.loc[a:b]
        sw = s.loc[a:b]
        rows[name] = {"active_days": int((w["pos"] != 0).sum()), "net1x_$": float(w[net_col].sum()),
                      "worst_day_$": float(w[net_col].min()), "DD_in_window_10%": L.max_dd(sw, base)}
    return pd.DataFrame(rows).T


def d9_in_market(net: pd.Series, pos: pd.Series, base: float = BASE) -> dict:
    """D9 stand-in: whole-series rescale to 10 % vol, DD on the full series; ES97.5 on IN-MARKET days vs 3x the
    in-market daily vol (ruling 2026-11-12); the old all-days line reported for reference."""
    s = L.rescale_to_vol(net, base)
    r = s / base
    act = r[pos != 0]
    es_all = float(-r[r <= r.quantile(0.025)].mean())
    es_act = float(-act[act <= act.quantile(0.025)].mean())
    sd_act = float(act.std(ddof=1))
    return {"DD10": L.max_dd(s, base), "skew_act": float(act.skew()), "ES975_act": es_act, "sd_act": sd_act,
            "ES975_act_over_sd": es_act / sd_act if sd_act > 0 else np.nan, "ES975_all": es_all, "line_all": 3 * DAILY_TARGET,
            "f_in_market": float((pos != 0).mean())}


def yearly(v: pd.DataFrame, net_col: str) -> pd.DataFrame:
    g = v.groupby(v.index.year)
    out = pd.DataFrame({"n_days": g["pos"].apply(lambda s: int((s != 0).sum())), "gross": g["gross"].sum(), "net1x": g[net_col].sum()})
    return out


def dsr_judge(series: dict[str, pd.Series], name: str) -> dict:
    M = len(series)
    df = pd.DataFrame(series)
    rho = float(np.nanmean(np.corrcoef(df.fillna(0).to_numpy().T)[np.triu_indices(M, 1)])) if M > 1 else 1.0
    n_eff = rho + (1 - rho) * M
    srs = {k: L.sharpe(s) for k, s in series.items()}
    v_ann = float(np.var(list(srs.values()), ddof=1)) if M > 1 else 0.5
    v_d = v_ann / 252
    g = 0.5772156649
    sr0 = np.sqrt(v_d) * ((1 - g) * Phi_inv(1 - 1 / n_eff) + g * Phi_inv(1 - 1 / (n_eff * np.e))) if n_eff > 1 else 0.0
    s = series[name].dropna()
    T = len(s)
    sr_d = s.mean() / s.std(ddof=1)
    sk, ku = float(s.skew()), float(s.kurt()) + 3
    z = (sr_d - sr0) * np.sqrt(T - 1) / np.sqrt(1 - sk * sr_d + (ku - 1) / 4 * sr_d ** 2)
    return {"rho_bar": rho, "N_eff": n_eff, "V[SR]_ann": v_ann, "SR0_ann": sr0 * np.sqrt(252), "SR_ann": srs[name], "DSR": Phi(z)}


SIDE = 11.08           # Critic R2 (b): $11.08 per side (rth_mid half spread 6.25 + fees 2.33 + impact 2.50)
SIDE_G1_ENTRY = 14.21  # G1 entry at the 15:59 open: rth_close half spread 9.375 + 2.33 + 2.50


def control_series(p: pd.DataFrame, e: pd.DataFrame, kind: str, g1: bool = False) -> pd.DataFrame:
    """The Critic's (ii) regression frame: y_t = same-horizon 24 h return indexed by the END day t over all consecutive
    NYSE-day pairs (SPX: spx_c839; ES: es_c839 within contract_id, roll pairs dropped); on FOMC end days the event's
    own era-minute window return replaces the control. g1: control = ln(x_c839(t) / x_close(t-1)), event = r_g1."""
    if kind == "SPX":
        c = p["spx_c839"]
        prev = p["spx_close"].shift(1) if g1 else c.shift(1)
        y = np.log(c / prev)
        ev = e["r_g1"] if g1 else e["r_lm24"]
    else:
        c = p["es_c839"]
        prev = p["es_c1559"].shift(1) if g1 else c.shift(1)
        y = np.log(c / prev)
        y[p["es_roll_in"]] = np.nan
        ev = e["r_g1"] if g1 else e["r_es_window"]
    y = y.copy()
    idx = ev.dropna().index.intersection(y.index)
    y.loc[idx] = ev.loc[idx]
    f = pd.DataFrame({"y": y})
    f["fomc"] = 0.0
    f.loc[idx, "fomc"] = 1.0
    pos = pd.Series(np.arange(len(p)), index=p.index)
    post = pd.Series(0.0, index=p.index)
    for d in idx:
        i = pos[d]
        if i + 1 < len(p):
            post.iloc[i + 1] = 1.0
    f["post"] = post
    f["wed"] = (p.index.day_of_week == 2).astype(float)
    # Cieslak even-week diagnostic: NYSE days since the last decision day (cycle day 0 = decision day); week = day // 5;
    # even weeks 0, 2, 4, 6; window days (fomc or the pre-day) excluded from the indicator
    last = pd.Series(np.nan, index=p.index)
    last[p["fomc"]] = pos[p["fomc"]]
    last = last.ffill()
    cyc = pos - last
    even = ((cyc // 5) % 2 == 0) & cyc.notna()
    f["even"] = even.astype(float)
    f.loc[(f["fomc"] == 1.0) | p["fomc_pre"], "even"] = 0.0
    return f


def reg(f: pd.DataFrame, era: tuple[str, str], cols: list[str]) -> dict:
    a, b = era
    w = f.loc[a:b].dropna(subset=["y"])
    X = np.column_stack([np.ones(len(w))] + [w[c].to_numpy() for c in cols])
    beta, t = L.ols_hac(w["y"].to_numpy(), X, lags=5)
    out = {"n": len(w), "mu_bp": 1e4 * beta[0]}
    for i, c in enumerate(cols):
        out[f"{c}_bp"] = 1e4 * beta[i + 1]
        out[f"t_{c}"] = float(t[i + 1])
    return out


def era_row(x: pd.Series) -> dict:
    x = x.dropna()
    if len(x) < 3:
        return {"n": len(x)}
    return {"n": len(x), "mean_bp": 1e4 * x.mean(), "sd_bp": 1e4 * x.std(ddof=1), "t_hac5": L.nw_t(x.to_numpy(), 5), "hit": float((x > 0).mean())}


def nets(v: pd.DataFrame) -> pd.DataFrame:
    v = v.copy()
    for k in (1, 2, 3):
        v[f"net{k}"] = v["gross"] - k * v["cost1"]
    return v


def pooled(v: pd.DataFrame) -> dict:
    yrs = len(v) / 252
    d = {"active_days": int((v["pos"] != 0).sum()), "gross_$/yr": float(v["gross"].sum() / yrs), "cost1_$/yr": float(v["cost1"].sum() / yrs),
         "SR_gross": L.sharpe(v["gross"])}
    for k in (1, 2, 3):
        d[f"SR_net{k}"] = L.sharpe(v[f"net{k}"])
    tot = v["net1"].sum()
    d["net1_total_$"] = float(tot)
    d["top5_share"] = float(v["net1"].nlargest(5).sum() / tot) if tot > 0 else np.inf
    y = v.groupby(v.index.year)["net1"].sum()
    d["pos_years"] = int((y > 0).sum())
    d["n_years"] = len(y)
    return d


def ci95(x: pd.Series) -> tuple[float, float, float]:
    x = x.dropna()
    m = x.mean()
    t = L.nw_t(x.to_numpy(), 5)
    se = m / t if t != 0 else np.nan
    return 1e4 * m, 1e4 * (m - 1.96 * se), 1e4 * (m + 1.96 * se)


# ---- KILL rule: copied verbatim from the Critic's R2 (b) of debate 3 BEFORE the first run ----
KILL_RULE = ("KILL(G0) = t_d(ES 2014-25) < 2.0 OR t_d(ES 2010-25) < 2.0 OR t_d(SPX 2008-25) < 2.0 [plain regression with the "
             "post-FOMC dummy, HAC(5)] OR SR_net1 < 0.773 OR SR_net2 < 0.3 OR SR_net3 <= 0 OR DD10 > 0.15 OR ES975_act > 3.0*sigma_act "
             "OR top5 > 0.25 OR pos_years < 10 OR mean_ES(2016-01..2025-06) < 0.5*max(mean_ES(2010-06..2015-12), 0) OR "
             "DSR_judge(G0) < 0.95 at N = 3 (sample V[SR] over the three GRID series). "
             "REVISE = KILL(G0) AND some V in {G1, G2} has every clause of KILL(V) false on its own series AND DSR(V) >= 0.95. "
             "PASS = KILL(G0) false AND t_d(ES 2010-25 | + Wednesday dummy) >= 2.0 AND n_late <= 6.")


def kill(d: dict) -> tuple[bool, list[str]]:
    c = []
    if d["t_es_1425"] < 2.0: c.append(f"t_d(ES 2014-25) {d['t_es_1425']:.2f} < 2.0")
    if d["t_es_1025"] < 2.0: c.append(f"t_d(ES 2010-25) {d['t_es_1025']:.2f} < 2.0")
    if d["t_spx_0825"] < 2.0: c.append(f"t_d(SPX 2008-25) {d['t_spx_0825']:.2f} < 2.0")
    if d["SR_net1"] < 0.773: c.append(f"SR_net1 {d['SR_net1']:.2f} < 0.773")
    if d["SR_net2"] < 0.3: c.append(f"SR_net2 {d['SR_net2']:.2f} < 0.3")
    if d["SR_net3"] <= 0: c.append(f"SR_net3 {d['SR_net3']:.2f} <= 0")
    if d["DD10"] > 0.15: c.append(f"DD10 {d['DD10']:.1%} > 15%")
    if d["ES975_act"] > 3.0 * d["sd_act"]: c.append(f"ES975_act {d['ES975_act']:.2%} > 3 sigma_act {3*d['sd_act']:.2%}")
    if d["top5_share"] > 0.25: c.append(f"top5 {d['top5_share']:.0%} > 25%")
    if d["pos_years"] < 10: c.append(f"pos_years {d['pos_years']} < 10")
    if d["mean_late"] < 0.5 * max(d["mean_early"], 0): c.append(f"mean_ES 2016-25 {d['mean_late']:.1f} bp < 0.5 x max(early {d['mean_early']:.1f}, 0)")
    if d["DSR"] < 0.95: c.append(f"DSR_judge {d['DSR']:.2f} < 0.95")
    return bool(c), c


def main() -> None:
    import resource
    import time

    t0 = time.time()
    out = []
    P = out.append
    p, m = MP.build()
    e = event_table(p)
    e_es = e[e.index >= "2010-06-07"].copy()
    g2 = vix_gate(p, e)
    P("# F2-000003 falsification output (Lead, debate 3 R3; UNVALIDATED stand-in, Store.as_of only)\n")
    P(f"Panel: {len(p)} NYSE days {p.index.min().date()}..{p.index.max().date()}; {len(e)} SPX meetings, {len(e_es)} ES meetings; "
      f"n_late (exit signal bar m-3 missing) = {int(e_es['late'].sum())}; windows spanning a roll = {int(e_es['roll_d'].sum())}; "
      f"CPI-coincident decisions = {int(e_es['cpi_same_day'].sum())}; G2-gated meetings = {int((g2.reindex(e_es.index) == 1.0).sum())} of {len(e_es)}.\n")
    P("KILL rule (pre-committed, Critic R2 (b)): " + KILL_RULE + "\n")

    # (i) era table
    P("## (i) Era table: window returns (bp), SD, HAC(5) t, hit rate\n")
    eras = {"2008-01..2010-05 (SPX only)": ("2008-01-02", "2010-05-31"), "2010-06..2013-01 (14:15 era)": ("2010-06-07", "2013-01-31"),
            "2013-02..2015-12": ("2013-02-01", "2015-12-31"), "2016-01..2019-12": ("2016-01-01", "2019-12-31"),
            "2020-01..2025-06": ("2020-01-01", "2025-06-30"), "pooled 2014-01..2025-06": ("2014-01-01", "2025-06-30"),
            "pooled 2010-06..2025-06": ("2010-06-07", "2025-06-30"), "SPX 2008-01..2025-06": ("2008-01-02", "2025-06-30")}
    series = {"r_w^SPX (L&M 24h)": "r_lm24", "r_w^ES (G0 fills)": "r_es_window", "r_G1 (15:59 open -> exit)": "r_g1",
              "r_pre (entry -> d-1 settle)": "r_pre", "r_dec (d-1 settle -> exit)": "r_dec", "r_post (rel -> +30m, ES)": "r_post30_es"}
    rows = []
    for en, (a, b) in eras.items():
        w = e.loc[a:b]
        for sn, col in series.items():
            r = era_row(w[col])
            rows.append({"era": en, "series": sn, **r})
        wg = w[g2.reindex(w.index) == 1.0]
        rows.append({"era": en, "series": "r_w^ES | G2 gate (VIX t-2 >= 252d median)", **era_row(wg["r_es_window"])})
    P(L.fmt(pd.DataFrame(rows).set_index("era"), "{:.2f}"))
    P("")

    # (ii) beta bound
    P("## (ii) Beta bound: y = mu + delta*1[FOMC window] + delta_post*1[end day = d+1] + eps, HAC(5)\n")
    fS = control_series(p, e, "SPX")
    fE = control_series(p, e, "ES")
    fSg = control_series(p, e, "SPX", g1=True)
    fEg = control_series(p, e, "ES", g1=True)
    regs = {}
    rows = []
    for name, f, era in (("ES 2014-25", fE, ("2014-01-01", "2025-06-30")), ("ES 2010-25", fE, ("2010-06-07", "2025-06-30")),
                         ("SPX 2008-25", fS, ("2008-01-02", "2025-06-30")), ("SPX 2014-25 (ref)", fS, ("2014-01-01", "2025-06-30")),
                         ("G1 ES 2014-25", fEg, ("2014-01-01", "2025-06-30")), ("G1 ES 2010-25", fEg, ("2010-06-07", "2025-06-30")),
                         ("G1 SPX 2008-25", fSg, ("2008-01-02", "2025-06-30"))):
        r0 = reg(f, era, ["fomc", "post"])
        r1 = reg(f, era, ["fomc", "post", "wed"])
        r2 = reg(f, era, ["fomc", "post", "even"])
        regs[name] = {"plain": r0, "wed": r1, "even": r2}
        rows.append({"sample": name, "n": r0["n"], "mu_bp": r0["mu_bp"], "delta_bp": r0["fomc_bp"], "t_delta": r0["t_fomc"],
                     "delta_post_bp": r0["post_bp"], "t_post": r0["t_post"], "delta|wed_bp": r1["fomc_bp"], "t_delta|wed": r1["t_fomc"],
                     "wed_bp": r1["wed_bp"], "t_wed": r1["t_wed"], "delta|even_bp": r2["fomc_bp"], "t_delta|even": r2["t_fomc"],
                     "even_bp": r2["even_bp"], "t_even": r2["t_even"]})
    P(L.fmt(pd.DataFrame(rows).set_index("sample"), "{:.2f}"))
    P("")
    # G2: dummies on the gated meetings only
    fE2 = fE.copy()
    gated = set(g2[g2 == 1.0].index)
    fE2.loc[[d for d in fE2.index[fE2["fomc"] == 1.0] if d not in gated], "fomc"] = 0.0
    rows = []
    for name, era in (("G2 ES 2014-25", ("2014-01-01", "2025-06-30")), ("G2 ES 2010-25", ("2010-06-07", "2025-06-30"))):
        r0 = reg(fE2, era, ["fomc", "post"])
        regs[name] = {"plain": r0, "wed": reg(fE2, era, ["fomc", "post", "wed"])}
        rows.append({"sample": name, "n": r0["n"], "delta_bp": r0["fomc_bp"], "t_delta": r0["t_fomc"], "t_delta|wed": regs[name]["wed"]["t_fomc"]})
    P("G2 (gated meetings only as the event dummy; ungated FOMC end days keep their window return but are not dummied):\n")
    P(L.fmt(pd.DataFrame(rows).set_index("sample"), "{:.2f}"))
    P("")

    # (iii) stand-ins
    P("## (iii) Stand-in PnL per lot (1 lot; $11.08 per side, G1 entry $14.21; x1/x2/x3)\n")
    V = {"G0 24h window": nets(stand_in(p, e, entry="es_entry", side=SIDE)),
         "G1 close->release": nets(stand_in(p, e, entry="es_close_prev_open", side=SIDE, side_entry=SIDE_G1_ENTRY)),
         "G2 G0 | VIX gate": nets(stand_in(p, e, entry="es_entry", side=SIDE, gate=g2))}
    pooled_rows = {k: pooled(v) for k, v in V.items()}
    P(L.fmt(pd.DataFrame(pooled_rows).T, "{:.2f}"))
    P("")
    for k, v in V.items():
        P(f"### yearly, {k}\n")
        y = v.groupby(v.index.year)
        yt = pd.DataFrame({"active_days": y["pos"].apply(lambda s: int((s != 0).sum())), "gross_$": y["gross"].sum(), "net1_$": y["net1"].sum(),
                           "net2_$": y["net2"].sum(), "net3_$": y["net3"].sum(), "SR_net1": y["net1"].apply(L.sharpe)})
        P(L.fmt(yt, "{:.0f}") if False else L.fmt(yt, "{:.2f}"))
        P("")
    # mechanical regression
    P("Mechanical regression of G0 net-1x daily $ on the ES settlement log return (lesson (a), expected beta ~ 2/21 of a lot):\n")
    es_ret = np.log(p["es_c1559"] / p["es_c1559"].shift(1))
    es_ret[p["es_roll_in"]] = np.nan
    v0 = V["G0 24h window"]
    xr = es_ret.reindex(v0.index)
    ok = xr.notna()
    beta, t = L.ols_hac(v0.loc[ok, "net1"].to_numpy(), np.column_stack([np.ones(ok.sum()), xr[ok].to_numpy()]), lags=5)
    P(f"- alpha = ${beta[0]*252:,.0f}/yr (t {t[0]:.2f}); beta = ${beta[1]:,.0f} per unit log return = {beta[1]/(PV*p['es_c1559'].mean()):.3f} lots (t {t[1]:.2f})\n")

    # (iv) D9 in-market
    P("## (iv) D9 in-market basis (whole-series rescale to 10 % vol; ES97.5 of ACTIVE days vs 3 x their sd)\n")
    rows = {}
    for k, v in V.items():
        d9 = d9_in_market(v["net1"], v["pos"])
        s = L.rescale_to_vol(v["net1"], BASE) / BASE
        d9["k_rescale"] = float((L.rescale_to_vol(v["net1"], BASE) / v["net1"].replace(0, np.nan)).dropna().iloc[0]) if (v["net1"] != 0).any() else np.nan
        worst = s[v["pos"] != 0].nsmallest(5)
        d9["worst5_active"] = "; ".join(f"{d.date()} {x:+.2%}" for d, x in worst.items())
        rows[k] = d9
    P(L.fmt(pd.DataFrame(rows).T, "{:.4f}"))
    P("")

    # (vi) stress
    P("## (vi) Stress windows (net 1x, 1 lot; DD inside the window at the 10 % rescale)\n")
    for k in ("G0 24h window", "G1 close->release"):
        P(f"### {k}\n")
        P(L.fmt(stress_table(V[k], "net1"), "{:.3f}"))
        P("")
    cpi_sub = e_es[e_es["cpi_same_day"]]
    P(f"CPI-coincident decisions (n {len(cpi_sub)}): mean r_w^ES {1e4*cpi_sub['r_es_window'].mean():.1f} bp, t {L.nw_t(cpi_sub['r_es_window'].to_numpy(), 5):.2f}; "
      f"non-coincident: mean {1e4*e_es[~e_es['cpi_same_day']]['r_es_window'].mean():.1f} bp.\n")
    P("Dated windows: " + "; ".join(f"{d.date()} {1e4*e_es.at[d,'r_es_window']:+.0f} bp" for d in e_es.index if str(d.date()) in
      ("2018-01-31", "2024-07-31", "2011-08-09", "2020-01-29", "2022-06-15", "2022-11-02", "2025-05-07", "2025-03-19")) + "\n")

    # (vii) decay
    P("## (vii) Decay\n")
    early = e_es.loc["2010-06-07":"2015-12-31", "r_es_window"]
    late = e_es.loc["2016-01-01":"2025-06-30", "r_es_window"]
    rec = e_es.loc["2020-01-01":"2025-06-30", "r_es_window"]
    for nm, x in (("ES 2010-06..2015-12", early), ("ES 2016-01..2025-06", late), ("ES 2020-01..2025-06", rec)):
        mu, lo, hi = ci95(x)
        P(f"- {nm}: n {len(x.dropna())}, mean {mu:.1f} bp, HAC 95 % CI [{lo:.1f}, {hi:.1f}], t {L.nw_t(x.to_numpy(),5):.2f}, hit {(x>0).mean():.2f}")
    v0 = V["G0 24h window"]
    P(f"- G0 gross SR early 2010-06..2015-12 = {L.sharpe(v0.loc[:'2015-12-31','gross']):.2f}; late 2016-01..2025-06 = {L.sharpe(v0.loc['2016-01-01':,'gross']):.2f}")
    # PC diagnostics
    pc1 = e_es.loc["2011-01-01":"2012-12-31"]
    P(f"- PC diagnostic 2011-12 (table-derived: 12:30 rows = press-conference meetings): 12:30 n {int((pc1['m']==750).sum())} mean "
      f"{1e4*pc1[pc1['m']==750]['r_es_window'].mean():.1f} bp; 14:15 n {int((pc1['m']==855).sum())} mean {1e4*pc1[pc1['m']==855]['r_es_window'].mean():.1f} bp")
    q = e_es.loc["2013-02-01":"2018-12-31"]
    qm = q.index.month.isin([3, 6, 9, 12])
    P(f"- PC diagnostic 2013-18 (UNVERIFIED quarterly-month proxy, diagnostic only): quarterly-month n {int(qm.sum())} mean {1e4*q[qm]['r_es_window'].mean():.1f} bp "
      f"(t {L.nw_t(q[qm]['r_es_window'].to_numpy(),5):.2f}); other n {int((~qm).sum())} mean {1e4*q[~qm]['r_es_window'].mean():.1f} bp (t {L.nw_t(q[~qm]['r_es_window'].to_numpy(),5):.2f})")
    P(f"- 2019-01..2025-06 (every meeting has a press conference): n {len(e_es.loc['2019-01-01':])}, mean {1e4*e_es.loc['2019-01-01':,'r_es_window'].mean():.1f} bp, t {L.nw_t(e_es.loc['2019-01-01':,'r_es_window'].to_numpy(),5):.2f}\n")

    # (viii) conditioning
    P("## (viii) Conditioning on VIX\n")
    gg = g2.reindex(e_es.index)
    for lab, mask in (("VIX(t-2) >= trailing-252 median (G2)", gg == 1.0), ("VIX(t-2) < median", gg == 0.0)):
        x = e_es.loc[mask, "r_es_window"]
        P(f"- {lab}: n {len(x)}, mean {1e4*x.mean():.1f} bp, t {L.nw_t(x.to_numpy(),5):.2f}")
    dv = e_es["vix_prev"] - e_es["vix_prev2"]   # VIX(t-1) - VIX(t-2) is not visible at entry; use VIX(t-2) - VIX(t-3)
    pos = pd.Series(np.arange(len(p)), index=p.index)
    v3 = pd.Series({d: p["vix_close"].iloc[pos[d] - 3] for d in e_es.index})
    dv = e_es["vix_prev2"] - v3
    for lab, mask in (("VIX(t-2) - VIX(t-3) > 0", dv > 0), ("VIX(t-2) - VIX(t-3) <= 0", dv <= 0)):
        x = e_es.loc[mask, "r_es_window"]
        P(f"- {lab}: n {len(x)}, mean {1e4*x.mean():.1f} bp, t {L.nw_t(x.to_numpy(),5):.2f}")
    z = (e_es["vix_prev2"] - e_es["vix_prev2"].mean()) / e_es["vix_prev2"].std(ddof=1)
    b, t = L.ols_hac(e_es["r_es_window"].to_numpy(), np.column_stack([np.ones(len(z)), z.to_numpy()]), lags=5)
    P(f"- slope of r_w^ES on VIX(t-2) in sd units: {1e4*b[1]:.1f} bp/sd (t {t[1]:.2f}); [S1] Table 9 reports +31 bp/sd 1994-2011\n")

    # (ix) placebo
    P("## (ix) Placebo: same-horizon SPX 24 h return (bar 13:59 close to next day's), non-FOMC end days, 2010-06..2025-06\n")
    pl = placebo_windows(p.loc["2010-06-07":], 840)
    rows = []
    for k, x in pl.items():
        rows.append({"class": k, **era_row(x)})
    rows.append({"class": "FOMC windows (SPX, same era)", **era_row(e_es["r_lm24"])})
    P(L.fmt(pd.DataFrame(rows).set_index("class"), "{:.2f}"))
    a, b_ = e_es["r_lm24"].dropna(), pl["non-FOMC Wednesdays (end day)"].dropna()
    t2 = (a.mean() - b_.mean()) / np.sqrt(a.var(ddof=1) / len(a) + b_.var(ddof=1) / len(b_))
    P(f"\nFOMC minus non-FOMC-Wednesday difference: {1e4*(a.mean()-b_.mean()):.1f} bp, two-sample t {t2:.2f}\n")

    # (x) DSR
    P("## (x) Indicative judge-formula DSR over the three net-1x GRID series\n")
    ser = {k: v["net1"] for k, v in V.items()}
    rows = {k: dsr_judge(ser, k) for k in ser}
    P(L.fmt(pd.DataFrame(rows).T, "{:.3f}"))
    # prior-0.5 version at N = 3
    s0 = ser["G0 24h window"].dropna()
    T = len(s0)
    sr_d = s0.mean() / s0.std(ddof=1)
    g = 0.5772156649
    sr0 = np.sqrt(0.5 / 252) * ((1 - g) * Phi_inv(1 - 1 / 3) + g * Phi_inv(1 - 1 / (3 * np.e)))
    sk, ku = float(s0.skew()), float(s0.kurt()) + 3
    zz = (sr_d - sr0) * np.sqrt(T - 1) / np.sqrt(1 - sk * sr_d + (ku - 1) / 4 * sr_d ** 2)
    P(f"\nPrior-V[SR]=0.5 version at N = 3: SR0 {sr0*np.sqrt(252):.2f} ann., DSR(G0) {Phi(zz):.3f}\n")

    # KILL evaluation
    P("## KILL evaluation\n")
    results = {}
    for k, v in V.items():
        pr = pooled_rows[k]
        d9 = d9_in_market(v["net1"], v["pos"])
        if k.startswith("G0"):
            te, tf, ts = regs["ES 2014-25"]["plain"]["t_fomc"], regs["ES 2010-25"]["plain"]["t_fomc"], regs["SPX 2008-25"]["plain"]["t_fomc"]
            col = "r_es_window"
            tw = regs["ES 2010-25"]["wed"]["t_fomc"]
        elif k.startswith("G1"):
            te, tf, ts = regs["G1 ES 2014-25"]["plain"]["t_fomc"], regs["G1 ES 2010-25"]["plain"]["t_fomc"], regs["G1 SPX 2008-25"]["plain"]["t_fomc"]
            col = "r_g1"
            tw = regs["G1 ES 2010-25"]["wed"]["t_fomc"]
        else:
            te, tf = regs["G2 ES 2014-25"]["plain"]["t_fomc"], regs["G2 ES 2010-25"]["plain"]["t_fomc"]
            ts = regs["SPX 2008-25"]["plain"]["t_fomc"]   # no SPX gate series: G0's SPX line applies
            col = "r_es_window"
            tw = regs["G2 ES 2010-25"]["wed"]["t_fomc"]
        sub = e_es if not k.startswith("G2") else e_es[gg == 1.0]
        d = {"t_es_1425": te, "t_es_1025": tf, "t_spx_0825": ts, "SR_net1": pr["SR_net1"], "SR_net2": pr["SR_net2"], "SR_net3": pr["SR_net3"],
             "DD10": d9["DD10"], "ES975_act": d9["ES975_act"], "sd_act": d9["sd_act"], "top5_share": pr["top5_share"], "pos_years": pr["pos_years"],
             "mean_early": 1e4 * sub.loc["2010-06-07":"2015-12-31", col].mean(), "mean_late": 1e4 * sub.loc["2016-01-01":"2025-06-30", col].mean(),
             "DSR": rows[k]["DSR"], "t_wed_1025": tw}
        killed, clauses = kill(d)
        results[k] = (killed, clauses, d)
        P(f"### {k}: {'KILL' if killed else 'KILL false'} ({len(clauses)} of 12 clauses true)\n")
        for c in clauses:
            P(f"- {c}")
        P(f"- (PASS extras) t_d(ES 2010-25 | + Wednesday) = {tw:.2f}; n_late = {int(e_es['late'].sum())}\n")
    k0, c0, d0 = results["G0 24h window"]
    if not k0:
        verdict = "PASS" if (d0["t_wed_1025"] >= 2.0 and int(e_es["late"].sum()) <= 6) else "REVISE (Wednesday-controlled t < 2 or n_late > 6)"
    else:
        rev = [k for k, (kk, _, dd) in results.items() if not k.startswith("G0") and not kk and dd["DSR"] >= 0.95]
        verdict = f"REVISE to {rev}" if rev else "KILL"
    P(f"**Verdict by the pre-committed rule: {verdict}**\n")
    P(f"maxrss GB {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6:.2f}, {time.time()-t0:.0f}s")
    Path(__file__).with_name("f2_000003_falsify_out.md").write_text("\n".join(out))
    print("\n".join(out))


if __name__ == "__main__":
    main()
