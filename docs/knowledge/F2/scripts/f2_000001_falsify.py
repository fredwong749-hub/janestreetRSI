"""F2-000001 falsification (Lead, R3; definitions and thresholds pre-committed by the Critic in R2 before any number
was computed). Store.as_of only (through f2_lib / f2_panel_build). NOT a backtest, NOT a score: a stand-in for the
engine with the engine's timing (signal bar k -> fill at the open of bar k+2) and configs/costs.yaml per-side costs
(ASSUMED). All numbers UNVALIDATED.

Candidate G0 (R1 card): on NY session d, gate = rv30_0959(d) > 2/3-quantile of the prior 63 sessions' rv30_0959 (today
excluded); s = sign(ln(spx_c1529 / spx_prev_close)); position s x 1 ES.c.0 from the 15:31 ET bar open to the 15:59 ET
bar open (same contract); flat otherwise. Eligible day: not early_close, es_rth_n > 0, es_lbl0931 <= 936, es_lbl0959
== 959, contract equal, r_ROD != 0, 63 prior rv rows.
Neighbours (R2 (b)): N1 ungated; N2 median gate; N3 entry 15:46 same signal; N4 signal r_ROD to 15:00; N5 exit at the
16:00 eth open; G2 gated + sign(r_FH) == sign(r_ROD). n_configs if adopted = 7.
Fill stand-in: entry es_o + 0.1875 s, exit es_o - 0.1875 s (0.75 tick half spread in rth_close; 1 tick = 0.25 for the
eth exit) -> half spread $9.375 (rth_close) / $12.50 (eth) per side, + fees $2.33 + impact $2.50 per side:
RT $28.41 (G0) at 1x; 2x, 3x scale all of it. Also reported, not gating: RT $31 / $62 / $93 (judge expensive stand-in).
KILL(G0) = SR1 < 0.5 OR SR2 < 0.3 OR SR3 <= 0 OR t_HAC(beta_LH,ROD | G0 days) < 3 OR R2_G0 < 1 % OR DD10 > 15 % OR
ES975_10 > 1.89 % OR top5 > 25 % OR pos_years < 10 (of 16) OR SR_gross_late < 0.5 SR_gross_early OR
alpha_hat(on ES day ret) <= 0.75 mean(net1).
REVISE = KILL(G0) AND some neighbour has KILL(V) false AND its judge-formula DSR >= 0.95 at N_eff from the 7 series.
"""
from __future__ import annotations

import sys
from math import erf, sqrt
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import f2_lib as L  # noqa: E402
import f2_panel_build as PB  # noqa: E402

BASE = 1_000_000.0          # initial_cash denominator (judge contract)
HS_RTHC, HS_ETH = 0.1875, 0.25   # index points, half spread
FEE_IMP = 2.33 + 2.50            # $ per side, fees + impact
ERAS = {"2010-13": ("2010-06-07", "2013-12-31"), "2014-18": ("2014-01-01", "2018-12-31"), "2019-25": ("2019-01-01", "2025-06-30")}
DECAY = {"early 2010-06..2017-12": ("2010-06-07", "2017-12-31"), "late 2018-01..2025-06": ("2018-01-01", "2025-06-30")}
DAILY_TARGET = 0.10 / np.sqrt(252)


def Phi(x: float) -> float:
    return 0.5 * (1 + erf(x / sqrt(2)))


def Phi_inv(p: float) -> float:
    from statistics import NormalDist
    return NormalDist().inv_cdf(p)


def sign(x: pd.Series) -> pd.Series:
    return np.sign(x).where(x.notna())


def gate_rank(rv: pd.Series, window: int, q: float) -> pd.Series:
    thr = rv.shift(1).rolling(window, min_periods=window).quantile(q)
    return (rv > thr).where(thr.notna())


def variant(p: pd.DataFrame, *, gate, sig: pd.Series, entry: str, exit_: str, entry_lbl: str, exit_lbl: str, exit_lbl_ok: int,
            entry_cid: str, exit_cid: str, hs_out: float) -> pd.DataFrame:
    ok = (~p["early_close"]) & (p["es_rth_n"] > 0) & p[entry].notna() & p[exit_].notna() & sig.notna() & (sig != 0)
    ok &= (p[entry_lbl] <= p[entry_lbl].min() + 5) & (p[exit_lbl] == exit_lbl_ok) & (p[entry_cid] == p[exit_cid])
    if gate is not None:
        ok &= gate.notna() & gate.fillna(False).astype(bool)
    pos = sig.where(ok, 0.0).fillna(0.0)
    e_px = p[entry] + HS_RTHC * pos
    x_px = p[exit_] - hs_out * pos
    gross = pos * (p[exit_] - p[entry]) * L.PV
    spread = (pos.abs()) * (HS_RTHC + hs_out) * L.PV
    cost1 = spread + (pos != 0).astype(float) * 2 * FEE_IMP
    out = pd.DataFrame({"pos": pos, "gross": gross.fillna(0.0), "cost1": cost1.fillna(0.0)})
    for k in (1, 2, 3):
        out[f"net{k}"] = out["gross"] - k * out["cost1"]
        out[f"netj{k}"] = out["gross"] - k * 31.0 * (pos != 0)     # judge expensive stand-in, not gating
    out["traded"] = pos != 0
    out["lh_ret"] = (p[exit_] - p[entry]) / p[entry]
    out["eligible"] = ok
    return out


def yearly(v: pd.DataFrame) -> pd.DataFrame:
    rows = {}
    for y, d in v.groupby(v.index.year):
        tr = d[d["traded"]]
        rows[y] = {"n": len(tr), "hit": float((tr["gross"] > 0).mean()) if len(tr) else np.nan,
                   "gross$": d["gross"].sum(), "net1$": d["net1"].sum(), "net2$": d["net2"].sum(), "net3$": d["net3"].sum(),
                   "SR1": L.sharpe(d["net1"]), "SR2": L.sharpe(d["net2"]), "SR3": L.sharpe(d["net3"])}
    return pd.DataFrame(rows).T


def d9(series: pd.Series) -> dict:
    r = L.rescale_to_vol(series, BASE, 0.10) / BASE
    es = float(-r[r <= r.quantile(0.025)].mean())
    return {"DD10": float(((r.cumsum().cummax() - r.cumsum())).max()), "skew": float(r.skew()), "ES975": es, "ES975/1.89%": es / (3 * DAILY_TARGET)}


def pooled(v: pd.DataFrame, p: pd.DataFrame) -> dict:
    yrs_n = len(v) / 252
    d = {"n_trades": int(v["traded"].sum()), "trades/yr": v["traded"].sum() / yrs_n, "BUY_share": float((v.loc[v["traded"], "pos"] > 0).mean()),
         "hit": float((v.loc[v["traded"], "gross"] > 0).mean()),
         "gross$/yr": v["gross"].sum() / yrs_n, "cost1$/yr": v["cost1"].sum() / yrs_n,
         "SR_gross": L.sharpe(v["gross"]), "SR1": L.sharpe(v["net1"]), "SR2": L.sharpe(v["net2"]), "SR3": L.sharpe(v["net3"]),
         "SRj1": L.sharpe(v["netj1"]), "SRj2": L.sharpe(v["netj2"]), "SRj3": L.sharpe(v["netj3"])}
    n = d["n_trades"]
    d["hit_z"] = (d["hit"] - 0.5) * np.sqrt(n) / 0.5 if n else np.nan
    d.update(d9(v["net1"]))
    n1 = v["net1"]
    tot = n1.sum()
    d["top5_share"] = float(n1.nlargest(5).sum() / tot) if tot > 0 else np.inf
    yrs = n1.groupby(n1.index.year).sum()
    cnt = n1.groupby(n1.index.year).size()
    yrs = yrs[cnt >= 60]
    d["pos_years"] = int((yrs > 0).sum())
    d["n_years"] = len(yrs)
    d["t_mean_net1"] = L.nw_t(n1.to_numpy(), 5)
    # decay
    e = v.loc[DECAY["early 2010-06..2017-12"][0]:DECAY["early 2010-06..2017-12"][1]]
    l = v.loc[DECAY["late 2018-01..2025-06"][0]:DECAY["late 2018-01..2025-06"][1]]
    d["SR_gross_early"], d["SR_gross_late"] = L.sharpe(e["gross"]), L.sharpe(l["gross"])
    d["SR1_early"], d["SR1_late"] = L.sharpe(e["net1"]), L.sharpe(l["net1"])
    # alpha on ES day return
    y = n1 / BASE
    x = p["es_day_ret"].reindex(v.index)
    m = y.notna() & x.notna()
    b, t = L.ols_hac(y[m].to_numpy(), np.column_stack([np.ones(int(m.sum())), x[m].to_numpy()]), 5)
    d["alpha_rday_$/yr"], d["t_alpha_rday"], d["beta_rday"], d["t_beta_rday"] = b[0] * 252 * BASE, t[0], b[1], t[1]
    d["mean_net1_$/yr"] = n1.mean() * 252
    d["alpha_ge_075mean"] = bool(b[0] * 252 * BASE > 0.75 * n1.mean() * 252)
    # predictive regression on traded-eligible days
    return d


def reg(y: pd.Series, x: pd.Series, mask: pd.Series) -> dict:
    m = mask & y.notna() & x.notna()
    yy = y[m].to_numpy()
    X = np.column_stack([np.ones(int(m.sum())), x[m].to_numpy()])
    b, t = L.ols_hac(yy, X, 5)
    r2 = 1 - ((yy - X @ b) ** 2).sum() / ((yy - yy.mean()) ** 2).sum()
    return {"n": int(m.sum()), "beta": float(b[1]), "t_HAC": float(t[1]), "R2_%": 100 * float(r2)}


def kill_rule(d: dict, rg: dict) -> tuple[bool, list[str]]:
    reasons = []
    if d["SR1"] < 0.5: reasons.append(f"SR1 {d['SR1']:.2f} < 0.5")
    if d["SR2"] < 0.3: reasons.append(f"SR2 {d['SR2']:.2f} < 0.3")
    if d["SR3"] <= 0: reasons.append(f"SR3 {d['SR3']:.2f} <= 0")
    if rg["t_HAC"] < 3: reasons.append(f"t_HAC(beta|traded days) {rg['t_HAC']:.2f} < 3")
    if rg["R2_%"] < 1: reasons.append(f"R2 {rg['R2_%']:.2f}% < 1%")
    if d["DD10"] > 0.15: reasons.append(f"DD10 {100*d['DD10']:.1f}% > 15%")
    if d["ES975"] > 3 * DAILY_TARGET: reasons.append(f"ES975 {100*d['ES975']:.2f}% > 1.89%")
    if d["top5_share"] > 0.25: reasons.append(f"top5 {100*d['top5_share']:.0f}% > 25%")
    if d["pos_years"] < 10: reasons.append(f"pos_years {d['pos_years']}/{d['n_years']} < 10")
    if d["SR_gross_late"] < 0.5 * d["SR_gross_early"]: reasons.append(f"decay: gross SR late {d['SR_gross_late']:.2f} < 0.5 x early {d['SR_gross_early']:.2f}")
    if not d["alpha_ge_075mean"]: reasons.append(f"alpha on ES day ret {d['alpha_rday_$/yr']:.0f} $/yr <= 0.75 x mean net1 {d['mean_net1_$/yr']:.0f}")
    return (len(reasons) > 0), reasons


def dsr_judge(series: dict[str, pd.Series], name: str) -> dict:
    """Indicative DSR with the judge's formula (contract §3): N_raw = 7 (all archived), N_eff = rho + (1-rho) M,
    V[SR] = sample variance of annualised SR across the series (daily units inside the formula)."""
    M = len(series)
    df = pd.DataFrame(series)
    rho = float(np.nanmean(np.corrcoef(df.fillna(0).to_numpy().T)[np.triu_indices(M, 1)]))
    n_eff = rho + (1 - rho) * M
    srs = {k: L.sharpe(s) for k, s in series.items()}
    v_ann = float(np.var(list(srs.values()), ddof=1))
    v_d = v_ann / 252
    g = 0.5772156649
    sr0 = np.sqrt(v_d) * ((1 - g) * Phi_inv(1 - 1 / n_eff) + g * Phi_inv(1 - 1 / (n_eff * np.e)))
    s = series[name]
    T = len(s)
    sr_d = s.mean() / s.std(ddof=1)
    r = (s / BASE)
    g3, g4 = float(r.skew()), float(r.kurt() + 3)
    z = (sr_d - sr0) * np.sqrt(T - 1) / np.sqrt(1 - g3 * sr_d + (g4 - 1) / 4 * sr_d ** 2)
    return {"rho_bar": rho, "N_eff": n_eff, "V[SR]_ann": v_ann, "SR0_ann": sr0 * np.sqrt(252), "SR_ann": srs[name], "DSR": Phi(z)}


def main() -> None:
    lines: list[str] = []
    P = lines.append
    p = PB.build()
    p = p[p.index >= "2010-06-07"].copy()
    P("# F2-000001 falsification output (Store.as_of only; UNVALIDATED stand-in, not a score)\n")
    P("Definitions and thresholds: `f2_000001_falsify.py` docstring = Critic R2 (b), committed before this run.\n")
    usable = (~p["early_close"]) & (p["es_rth_n"] > 0)
    P(f"Sessions 2010-06-07..2025-06-30: {len(p)}; usable (not early close, ES rth present): {int(usable.sum())}\n")

    r_rod = np.log(p["spx_c1529"] / p["spx_prev_close"])
    r_rod15 = np.log(p["spx_c1500"] / p["spx_prev_close"])
    r_fh = np.log(p["spx_c0959"] / p["spx_prev_close"])
    g_top = gate_rank(p["rv30_0959"], 63, 2 / 3)
    g_med = gate_rank(p["rv30_0959"], 63, 0.5)
    lh = np.log(p["es_o0959"] / p["es_o0931"])
    agree = sign(r_rod).where(sign(r_rod) == sign(r_fh))
    A = dict(entry="es_o0931", exit_="es_o0959", entry_lbl="es_lbl0931", exit_lbl="es_lbl0959", exit_lbl_ok=959, entry_cid="es_cid0931", exit_cid="es_cid0959", hs_out=HS_RTHC)
    V = {
        "G0 gated top-tercile, 15:31->15:59": variant(p, gate=g_top, sig=sign(r_rod), **A),
        "N1 ungated, 15:31->15:59": variant(p, gate=None, sig=sign(r_rod), **A),
        "N2 gated median, 15:31->15:59": variant(p, gate=g_med, sig=sign(r_rod), **A),
        "N3 gated, entry 15:46->15:59": variant(p, gate=g_top, sig=sign(r_rod), **{**A, "entry": "es_o0946", "entry_lbl": "es_lbl0946", "entry_cid": "es_cid0946"}),
        "N4 gated, r_ROD to 15:00, 15:31->15:59": variant(p, gate=g_top, sig=sign(r_rod15), **A),
        "N5 gated, 15:31->16:00 eth open": variant(p, gate=g_top, sig=sign(r_rod), **{**A, "exit_": "es_o1600", "exit_lbl": "es_lbl1600", "exit_lbl_ok": 960, "exit_cid": "es_cid1600", "hs_out": HS_ETH}),
        "G2 gated + first-half-hour sign agreement": variant(p, gate=g_top, sig=agree, **A),
    }
    pool = {k: pooled(v, p) for k, v in V.items()}
    regs = {k: reg(v["lh_ret"], (r_rod15 if k.startswith("N4") else r_rod), v["eligible"]) for k, v in V.items()}

    P("## Pooled per variant (1 lot; $ per year; SR annualised from the daily series incl. zero days; D9 at a 10 % vol rescale of net1)\n")
    cols = ["n_trades", "trades/yr", "BUY_share", "hit", "hit_z", "gross$/yr", "cost1$/yr", "SR_gross", "SR1", "SR2", "SR3", "SRj1", "SRj2", "SRj3",
            "DD10", "skew", "ES975", "top5_share", "pos_years", "n_years", "t_mean_net1", "SR_gross_early", "SR_gross_late", "SR1_early", "SR1_late",
            "alpha_rday_$/yr", "t_alpha_rday", "beta_rday", "t_beta_rday", "mean_net1_$/yr"]
    P(L.fmt(pd.DataFrame(pool).T[cols].astype(float), "{:.3f}"))
    P("")
    P("## Predictive regression on each variant's eligible days: ln(ES exit/entry) on the variant's signal return, HAC(5)\n")
    P(L.fmt(pd.DataFrame(regs).T, "{:.3f}"))
    P("")
    P("## KILL rule evaluation (Critic R2 (b))\n")
    verdicts = {}
    for k in V:
        killed, why = kill_rule(pool[k], regs[k])
        verdicts[k] = killed
        P(f"- **{k}**: {'KILL' if killed else 'PASS'}" + (": " + "; ".join(why) if why else ""))
    P("")
    P("## Indicative judge-formula DSR (7 archived series, N_raw 7; V[SR] = sample variance across the 7)\n")
    ser = {k: v["net1"] for k, v in V.items()}
    rows = {k: dsr_judge(ser, k) for k in V}
    P(L.fmt(pd.DataFrame(rows).T, "{:.3f}"))
    P("")
    passing = [k for k in V if not verdicts[k]]
    if verdicts[list(V)[0]]:
        rev = [k for k in passing if rows[k]["DSR"] >= 0.95]
        P(f"REVISE candidates (KILL false and DSR >= 0.95): {rev if rev else 'none'} -> verdict: {'REVISE' if rev else 'KILL'}")
    else:
        P("G0 PASS -> verdict: PASS to R3 with the (c) edits")
    P("")

    P("## Predictive regression of r_LH (ES 15:31 open -> 15:59 open) on r_ROD, HAC(5), subsamples\n")
    rows = {"all usable": reg(lh, r_rod, usable), "G0 days (top tercile)": reg(lh, r_rod, usable & g_top.fillna(False).astype(bool)),
            "below top tercile": reg(lh, r_rod, usable & g_top.notna() & ~g_top.fillna(True).astype(bool)),
            "x = r_ROD to 15:00": reg(lh, r_rod15, usable), "x = first half hour r_FH": reg(lh, r_fh, usable)}
    for nm, (a, b) in ERAS.items():
        era = usable & (p.index >= a) & (p.index <= b)
        rows[f"era {nm}"] = reg(lh, r_rod, era)
        rows[f"era {nm}, G0 days"] = reg(lh, r_rod, era & g_top.fillna(False).astype(bool))
    for nm, (a, b) in DECAY.items():
        era = usable & (p.index >= a) & (p.index <= b)
        rows[f"{nm}, G0 days"] = reg(lh, r_rod, era & g_top.fillna(False).astype(bool))
    terc = p["rv30_0959"].shift(1).rolling(63, min_periods=63)
    q1, q2 = terc.quantile(1 / 3), terc.quantile(2 / 3)
    rows["rv tercile low"] = reg(lh, r_rod, usable & (p["rv30_0959"] <= q1))
    rows["rv tercile mid"] = reg(lh, r_rod, usable & (p["rv30_0959"] > q1) & (p["rv30_0959"] <= q2))
    rows["rv tercile high"] = reg(lh, r_rod, usable & (p["rv30_0959"] > q2))
    P(L.fmt(pd.DataFrame(rows).T, "{:.3f}"))
    P("")
    P("## Sign-conditional mean of r_LH (bp) by subsample: E[r_LH | r_ROD>0], E[r_LH | r_ROD<0], and the timing mean E[sign(r_ROD) r_LH]\n")
    rows = {}
    for nm, m in (("all usable", usable), ("G0 days", usable & g_top.fillna(False).astype(bool))):
        for era_nm, (a, b) in {"all": ("2010-06-07", "2025-06-30"), **ERAS}.items():
            mm = m & (p.index >= a) & (p.index <= b) & lh.notna() & r_rod.notna()
            up, dn = lh[mm & (r_rod > 0)], lh[mm & (r_rod < 0)]
            tm = (np.sign(r_rod) * lh)[mm & (r_rod != 0)]
            rows[(nm, era_nm)] = {"n_up": len(up), "mean_up_bp": 1e4 * up.mean(), "n_dn": len(dn), "mean_dn_bp": 1e4 * dn.mean(),
                                  "timing_mean_bp": 1e4 * tm.mean(), "t_NW": L.nw_t(tm.to_numpy(), 5), "sd_bp": 1e4 * tm.std()}
    P(L.fmt(pd.DataFrame(rows).T, "{:.2f}"))
    P("")

    for k in ("G0 gated top-tercile, 15:31->15:59", "N1 ungated, 15:31->15:59"):
        P(f"## Yearly: {k}\n")
        P(L.fmt(yearly(V[k]), "{:.2f}"))
        P("")
        P(f"## Stress windows: {k} (net1 at 1x; the 10 %-vol rescale uses the full-sample factor)\n")
        v = V[k]
        r10 = L.rescale_to_vol(v["net1"], BASE, 0.10)
        rows = {}
        for name, (a, b) in L.STRESS.items():
            w = v.loc[a:b]
            rows[name] = {"n": int(w["traded"].sum()), "gross$": w["gross"].sum(), "net1$": w["net1"].sum(), "worst_day$": w["net1"].min(),
                          "net1_at10vol_%": 100 * r10.loc[a:b].sum() / BASE, "worst_day_at10vol_%": 100 * r10.loc[a:b].min() / BASE,
                          "DD10_in_window_%": 100 * L.max_dd(r10.loc[a:b], BASE)}
        P(L.fmt(pd.DataFrame(rows).T, "{:.2f}"))
        P("")

    P("## ES-beta regressions of daily net1 (fraction of initial cash) on the ES day return, |ES day return| and r_LH, HAC(5)\n")
    rows = {}
    for k in list(V)[:3]:
        y = V[k]["net1"] / BASE
        for xn, x in (("ES day ret", p["es_day_ret"]), ("|ES day ret|", p["es_day_ret"].abs()), ("r_LH", lh)):
            m = y.notna() & x.notna()
            b, t = L.ols_hac(y[m].to_numpy(), np.column_stack([np.ones(int(m.sum())), x[m].to_numpy()]), 5)
            yy = y[m].to_numpy(); X = np.column_stack([np.ones(int(m.sum())), x[m].to_numpy()])
            r2 = 1 - ((yy - X @ b) ** 2).sum() / ((yy - yy.mean()) ** 2).sum()
            rows[(k, xn)] = {"alpha_$/yr": b[0] * 252 * BASE, "t_alpha": t[0], "beta": b[1], "t_beta": t[1], "R2_%": 100 * r2}
    P(L.fmt(pd.DataFrame(rows).T, "{:.3f}"))
    P("")
    P("## Coverage / timing facts\n")
    g0 = V["G0 gated top-tercile, 15:31->15:59"]
    P(f"- G0 traded days: {int(g0['traded'].sum())}; first gated session {g_top[g_top.fillna(False).astype(bool)].index.min().date()}; eligible-but-r_ROD==0 days: {int((usable & (r_rod == 0)).sum())}")
    P(f"- 15:31 fill label histogram: {p.loc[usable, 'es_lbl0931'].value_counts().to_dict()}; 15:46: {p.loc[usable, 'es_lbl0946'].value_counts().to_dict()}; 15:59: {p.loc[usable, 'es_lbl0959'].value_counts().to_dict()}; 16:00 eth: {p.loc[usable, 'es_lbl1600'].value_counts().to_dict()}")
    P(f"- early-close sessions excluded: {int(p['early_close'].sum())}; zero-ES-rth sessions excluded: {int((p['es_rth_n'] == 0).sum())}; contract change 15:31->16:00: {int((p['es_cid0931'] != p['es_cid1600']).sum())}")
    for d in ("2020-03-09", "2020-03-12", "2020-03-16", "2020-03-18"):
        ts = pd.Timestamp(d)
        if ts in p.index:
            P(f"- {d}: gate {g_top.get(ts)}, rv30_0959 {p.loc[ts, 'rv30_0959']:.2e}, r_ROD {1e4*r_rod.get(ts):.0f} bp, r_LH {1e4*lh.get(ts):.0f} bp, G0 net1 ${g0.loc[ts, 'net1']:.0f}")
    worst = g0["net1"].nsmallest(5); best = g0["net1"].nlargest(5)
    P(f"- G0 five worst days: {[(str(i.date()), round(x)) for i, x in worst.items()]}")
    P(f"- G0 five best days: {[(str(i.date()), round(x)) for i, x in best.items()]}")
    P(f"- ES notional (1 lot) at 15:31: 2010-06 ${50*p['es_o0931'].loc['2010-06':'2010-07'].mean():,.0f}; 2018 ${50*p['es_o0931'].loc['2018'].mean():,.0f}; 2025 ${50*p['es_o0931'].loc['2025'].mean():,.0f}")
    out = Path(__file__).with_name("f2_000001_falsify_out.md")
    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
