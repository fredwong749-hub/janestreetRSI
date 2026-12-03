"""F2-000004 falsification (Lead, debate 4 R3). Store.as_of only (through f2_lib / f2_daily_panel / f2_macro_panel).
NOT a backtest, NOT a score: an engine stand-in with the engine's timing (a signal on bar k fills at the open of bar
k+2) and configs/costs.yaml per-side costs (ASSUMED, eth bucket). All numbers UNVALIDATED. Thresholds: the Critic's
R2 (b) of debate 4, copied into KILL_RULE / kill() below BEFORE the first return statistic was printed.

Night return of NYSE session d:  r_night(d) = ln(ES open of the 08:26 ET bar of d / ES open of the 18:02 ET bar of
the calendar day before d)  (the Proposer's G0 window: signal on the 18:00 bar of the eve, fill 18:02; signal on the
08:24 bar, fill 08:26; both eth, half spread 1 tick). Groups: NFP nights, CPI nights, pre-FOMC nights (eve of a
scheduled decision), all other nights = the no-mechanism control; the day-of-month control = non-event nights whose
release day is NYSE day 2..7 of its month (NFP is always in the first week). Stand-in $ PnL per lot: PV * (exit -
entry) on the release day (the whole night's PnL lands in d's settlement), costs per side at 1x: $12.50 + $2.33 +
$2.50 impact = $17.33 (eth), x2 per night; the eve carries the entry fill (a cost day with zero PnL): D9 in-market is
reported with active = release days only and with active = eve + release day.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import f2_lib as L  # noqa: E402
import f2_macro_panel as MP  # noqa: E402
from f2_000003_falsify import Phi, Phi_inv, dsr_judge  # noqa: E402

BASE = 1_000_000.0
PV = 50.0
SIDE = 12.50 + 2.33 + 2.50
DAILY_TARGET = 0.10 / np.sqrt(252)
ERAS = {"2010-13": ("2010-06-07", "2013-12-31"), "2014-18": ("2014-01-01", "2018-12-31"), "2019-25": ("2019-01-01", "2025-06-30"),
        "2014-25": ("2014-01-01", "2025-06-30"), "full 2010-25": ("2010-06-07", "2025-06-30")}
DECAY = {"early 2010-06..2017-12": ("2010-06-07", "2017-12-31"), "late 2018-01..2025-06": ("2018-01-01", "2025-06-30")}


def nights(p: pd.DataFrame) -> pd.DataFrame:
    q = p.loc["2010-06-07":].copy()
    q["entry"] = q["es_entry_fill_eve"]
    q["late_entry"] = q["es_entry_lbl_eve"].notna() & (q["es_entry_lbl_eve"] > 1082)
    q["exit"] = q["es_exit_fill"].where(q["es_exit_fill"].notna(), q["es_o0830"])
    q["late_exit"] = q["es_exit_fill"].isna() & q["es_o0830"].notna()
    q["r_night"] = np.log(q["exit"] / q["entry"])
    q["cross_roll"] = (q["es_cid_eve"].astype(str) != q["es_cid_0826"].astype(str)) & q["r_night"].notna()
    q.loc[q["cross_roll"], "r_night"] = np.nan
    q["settle_prev"] = q["es_c1559"].shift(1)
    q["r_pub"] = np.log(q["exit"] / q["settle_prev"])                 # [S1]'s 16:00 close -> pre-release window
    q["r_gap"] = np.log(q["entry"] / q["settle_prev"])
    q["r_rth_eve"] = np.log(q["es_c1559"] / q["es_o0930"]).shift(1)    # the eve's RTH return (regression D)
    q["r_6d"] = np.log(q["es_c1559"].shift(1) / q["es_c1559"].shift(7))
    q["dom"] = q.groupby(q.index.to_period("M")).cumcount() + 1          # NYSE day of month, 1 = first
    q["grp"] = "control"
    q.loc[q["fomc_pre"], "grp"] = "pre-FOMC"
    q.loc[q["cpi"], "grp"] = "CPI"
    q.loc[q["nfp"], "grp"] = "NFP"
    q["ctrl_d2_7"] = (q["grp"] == "control") & (q["dom"] >= 2) & (q["dom"] <= 7)
    # G1 gate: VIX close(T-1) - VIX close(T-7 NYSE days) > 0, both visible before the 18:00 signal of the eve
    v = q["vix_close"]
    q["dvix6"] = v.shift(1) - v.shift(7)
    q["dvix6_q80"] = q["dvix6"].shift(1).rolling(252, min_periods=252).quantile(0.8)   # causal top-quintile gate
    q["tomk"] = q["tom"].where(q["tom"] == -1, q["tom_pos"].where(q["tom_pos"] <= 5, 0)).where(q["tom"] != 0, 0)
    q["ctrl_k"] = (q["grp"] == "control") & (q["tom_pos"] >= 1) & (q["tom_pos"] <= 5)
    return q


def grp_stats(r: pd.Series) -> dict:
    r = r.dropna()
    if len(r) < 10:
        return {"n": len(r)}
    return {"n": len(r), "mean_bp": 1e4 * r.mean(), "t_hac5": L.nw_t(r.to_numpy(), 5), "sd_bp": 1e4 * r.std(ddof=1),
            "skew": float(r.skew()), "kurt": float(r.kurt()) + 3, "min_bp": 1e4 * r.min(), "max_bp": 1e4 * r.max(),
            "hit": float((r > 0).mean()), "ES975_bp": -1e4 * r[r <= r.quantile(0.025)].mean()}


def beta_reg(q: pd.DataFrame, era: tuple[str, str], spec: str = "A", ycol: str = "r_night") -> dict:
    """Critic R2 (b) (ii): A: r = a + d_NFP 1[NFP] + d_CPI 1[CPI] + d_FOMC 1[pre-FOMC] + e; B: A + tom in {-1, +1..+5}
    dummies; C: B + day-of-week dummies; D: B + r_RTH(eve) + r_6d. HAC(5)."""
    a, b = era
    w = q.loc[a:b]
    w = w[w[ycol].notna()]
    cols = [(w["grp"] == "NFP").astype(float), (w["grp"] == "CPI").astype(float), (w["grp"] == "pre-FOMC").astype(float)]
    names = ["d_NFP", "d_CPI", "d_preFOMC"]
    if spec in ("B", "C", "D"):
        for k in (-1, 1, 2, 3, 4, 5):
            cols.append(((w["tom"] == k) if k < 0 else (w["tom_pos"] == k)).astype(float))
            names.append(f"tom{k:+d}")
    if spec == "C":
        for dw in (1, 2, 3, 4):
            cols.append((w.index.day_of_week == dw).astype(float))
            names.append(f"dow{dw}")
    if spec == "D":
        w = w[w["r_rth_eve"].notna() & w["r_6d"].notna()]
        cols = [c.reindex(w.index) for c in cols] + [w["r_rth_eve"], w["r_6d"]]
        names += ["r_rth_eve", "r_6d"]
    X = np.column_stack([np.ones(len(w))] + [np.asarray(c, float) for c in cols])
    beta, t = L.ols_hac(w[ycol].to_numpy(), X, lags=5)
    out = {"n": len(w), "alpha_bp": 1e4 * beta[0]}
    for i, nm in enumerate(names[:3]):
        out[f"{nm}_bp"] = 1e4 * beta[i + 1]
        out[f"t_{nm}"] = float(t[i + 1])
    return out


def stand_in(q: pd.DataFrame, mask: pd.Series, side: float = SIDE, lots: int = 1, entry_col: str = "entry",
             side_entry: float | None = None) -> pd.DataFrame:
    sel = mask & q["r_night"].notna() & q[entry_col].notna()
    gross = pd.Series(0.0, index=q.index)
    gross[sel] = lots * PV * (q.loc[sel, "exit"] - q.loc[sel, entry_col])
    cost = pd.Series(0.0, index=q.index)
    cost[sel] = lots * (side + (side if side_entry is None else side_entry))
    pos = pd.Series(0, index=q.index)
    pos[sel] = lots
    # the eve (previous NYSE session) carries the entry fill: a cost day with zero settled PnL
    idx = np.where(sel.to_numpy())[0]
    eve = pd.Series(0, index=q.index)
    eve.iloc[idx[idx > 0] - 1] = 1
    return pd.DataFrame({"gross": gross, "cost1": cost, "pos": pos, "eve": eve})


def nets(v: pd.DataFrame) -> pd.DataFrame:
    v = v.copy()
    for k in (1, 2, 3):
        v[f"net{k}"] = v["gross"] - k * v["cost1"]
    return v


def d9_in_market(net: pd.Series, active: pd.Series, base: float = BASE) -> dict:
    s = L.rescale_to_vol(net, base)
    r = s / base
    act = r[active.astype(bool)]
    es_act = float(-act[act <= act.quantile(0.025)].mean())
    sd_act = float(act.std(ddof=1))
    es_all = float(-r[r <= r.quantile(0.025)].mean())
    return {"k_rescale": float(s.abs().sum() / net.abs().sum()) if net.abs().sum() > 0 else np.nan, "DD10": L.max_dd(s, base),
            "skew_act": float(act.skew()), "ES975_act": es_act, "sd_act": sd_act, "ratio": es_act / sd_act if sd_act > 0 else np.nan,
            "ES975_all": es_all, "line_all_1.89%": 3 * DAILY_TARGET, "n_active": int(active.sum())}


def yearly(v: pd.DataFrame) -> pd.DataFrame:
    g = v.groupby(v.index.year)
    out = pd.DataFrame({"n": g["pos"].apply(lambda s: int((s != 0).sum())), "gross": g["gross"].sum(), "net1": g["net1"].sum(),
                        "net2": g["net2"].sum(), "net3": g["net3"].sum()})
    out["SR_net1"] = g["net1"].apply(L.sharpe)
    return out


def pooled(v: pd.DataFrame) -> dict:
    d = {"n_nights": int((v["pos"] != 0).sum()), "gross_$/yr": float(v["gross"].sum() / (len(v) / 252)),
         "cost1_$/yr": float(v["cost1"].sum() / (len(v) / 252)), "SR_gross": L.sharpe(v["gross"])}
    for k in (1, 2, 3):
        d[f"SR_net{k}"] = L.sharpe(v[f"net{k}"])
    tot = v["net1"].sum()
    d["top5_share"] = float(v["net1"].nlargest(5).sum() / tot) if tot > 0 else np.inf
    y = v.groupby(v.index.year)["net1"].sum()
    d["pos_years"] = int((y > 0).sum())
    d["n_years"] = len(y)
    return d


def stress(v: pd.DataFrame, base: float = BASE) -> pd.DataFrame:
    s = L.rescale_to_vol(v["net1"], base)
    rows = {}
    for name, (a, b) in L.STRESS.items():
        w = v.loc[a:b]
        rows[name] = {"active": int((w["pos"] != 0).sum()), "net1_$": float(w["net1"].sum()), "worst_$": float(w["net1"].min()),
                      "DD_in_window_10%": L.max_dd(s.loc[a:b], base)}
    return pd.DataFrame(rows).T


# ---- KILL rule: copied verbatim from the Critic's R2 (b) of debate 4 BEFORE the first run ----
KILL_RULE = ("KILL(G0) = SR_net1 < 0.773 OR SR_net2 < 0.3 OR SR_net3 <= 0 OR t_HAC(d_NFP | B, 2014-25) < 2.0 OR t_HAC(d_NFP | B, full) < 2.0 "
             "OR t_HAC(d_NFP | A, 2014-25) < 2.0 OR mean(C_k, 2014-25) >= 0.5 x mean(NFP, 2014-25) OR DD10 > 0.15 OR ES975_act/sigma_act > 3.0 "
             "on the eve-inclusive set OR top5_net > 0.25 OR pos_years < 10 OR SR_gross_OOS(2018-06..2025-06) < 0.5 x SR_gross_IS(2010-06..2018-05) "
             "OR DSR_judge(G0) < 0.95 at N = 2 (sample V[SR] over {G0, G0'}). REVISE = KILL true only on {DD10, top5_net, ES975 eve-inclusive} "
             "with every SR/delta/decay line passing (bank the finding), OR G0' clears the boolean with DSR >= 0.95. PASS = KILL(G0) false.")


def kill(d: dict) -> tuple[bool, list[str]]:
    c = []
    if d["SR_net1"] < 0.773: c.append(f"SR_net1 {d['SR_net1']:.2f} < 0.773")
    if d["SR_net2"] < 0.3: c.append(f"SR_net2 {d['SR_net2']:.2f} < 0.3")
    if d["SR_net3"] <= 0: c.append(f"SR_net3 {d['SR_net3']:.2f} <= 0")
    if d["tB_1425"] < 2.0: c.append(f"t(d_NFP | B, 2014-25) {d['tB_1425']:.2f} < 2.0")
    if d["tB_full"] < 2.0: c.append(f"t(d_NFP | B, full) {d['tB_full']:.2f} < 2.0")
    if d["tA_1425"] < 2.0: c.append(f"t(d_NFP | A, 2014-25) {d['tA_1425']:.2f} < 2.0")
    if d["mean_Ck"] >= 0.5 * d["mean_NFP"]: c.append(f"mean(C_k 2014-25) {d['mean_Ck']:.1f} bp >= 0.5 x mean(NFP) {d['mean_NFP']:.1f} bp")
    if d["DD10"] > 0.15: c.append(f"DD10 {d['DD10']:.1%} > 15%")
    if d["ratio_eve"] > 3.0: c.append(f"ES975/sigma (eve-inclusive) {d['ratio_eve']:.2f} > 3.0")
    if d["top5_share"] > 0.25: c.append(f"top5_net {d['top5_share']:.0%} > 25%")
    if d["pos_years"] < 10: c.append(f"pos_years {d['pos_years']} < 10")
    if d["SR_oos"] < 0.5 * d["SR_is"]: c.append(f"SR_gross OOS {d['SR_oos']:.2f} < 0.5 x IS {d['SR_is']:.2f}")
    if d["DSR"] < 0.95: c.append(f"DSR_judge {d['DSR']:.2f} < 0.95")
    return bool(c), c


SPARSE = {"DD10", "top5", "ES975"}


def main() -> None:
    import resource
    import time

    t0 = time.time()
    out = []
    P = out.append
    p, m = MP.build()
    q = nights(p)
    P("# F2-000004 falsification output (Lead, debate 4 R3; UNVALIDATED stand-in, Store.as_of only)\n")
    nf = q[q["grp"] == "NFP"]
    P(f"Panel: {len(q)} ES sessions {q.index.min().date()}..{q.index.max().date()}; NFP nights {len(nf)} (r_night present {int(nf['r_night'].notna().sum())}), "
      f"CPI nights {int((q['grp']=='CPI').sum())}, pre-FOMC nights {int((q['grp']=='pre-FOMC').sum())}, control nights {int((q['grp']=='control').sum())} "
      f"(with both bars {int(q.loc[q['grp']=='control','r_night'].notna().sum())}); NFP n_late_entry {int(nf['late_entry'].sum())}, n_late_exit {int(nf['late_exit'].sum())}, "
      f"n_cross_roll {int(nf['cross_roll'].sum())}; all-session late_entry {int(q['late_entry'].sum())}, late_exit {int(q['late_exit'].sum())}, cross_roll {int(q['cross_roll'].sum())}.\n")
    P("KILL rule (pre-committed, Critic R2 (b)): " + KILL_RULE + "\n")
    # (i)
    P("## (i) Group x era: r_night (18:02 eve -> 08:26) and r_pub (16:00 settle -> 08:26), bp\n")
    rows = []
    for en, (a, b) in {**ERAS, "IS 2010-06..2018-05": ("2010-06-07", "2018-05-31"), "OOS 2018-06..2025-06": ("2018-06-01", "2025-06-30")}.items():
        w = q.loc[a:b]
        for g in ("NFP", "CPI", "pre-FOMC", "control"):
            for col in ("r_night", "r_pub"):
                rows.append({"era": en, "group": g, "series": col, **grp_stats(w.loc[w["grp"] == g, col])})
        rows.append({"era": en, "group": "C_k (control, tom_pos 1..5)", "series": "r_night", **grp_stats(w.loc[w["ctrl_k"], "r_night"])})
        rows.append({"era": en, "group": "C_27 (control, NYSE day 2..7)", "series": "r_night", **grp_stats(w.loc[w["ctrl_d2_7"], "r_night"])})
    P(L.fmt(pd.DataFrame(rows).set_index("era"), "{:.2f}"))
    P("")
    # (ii)
    P("## (ii) Beta bound on r_night, all nights: A plain dummies; B + tom {-1,+1..+5}; C = B + day-of-week; D = B + r_RTH(eve) + r_6d; HAC(5)\n")
    rows = []
    regs = {}
    for en, era in (("2014-25", ("2014-01-01", "2025-06-30")), ("full 2010-25", ("2010-06-07", "2025-06-30"))):
        for spec in "ABCD":
            r = beta_reg(q, era, spec)
            regs[(en, spec)] = r
            rows.append({"sample": f"{en} / {spec}", **r})
    for en, era in (("2014-25", ("2014-01-01", "2025-06-30")), ("full 2010-25", ("2010-06-07", "2025-06-30"))):
        for spec in "AB":
            r = beta_reg(q, era, spec, ycol="r_pub")
            regs[(en, spec, "pub")] = r
            rows.append({"sample": f"{en} / {spec} on r_pub (G0')", **r})
    P(L.fmt(pd.DataFrame(rows).set_index("sample"), "{:.2f}"))
    P("")
    rows = []
    for en, (a, b) in (("2014-25", ("2014-01-01", "2025-06-30")), ("full 2010-25", ("2010-06-07", "2025-06-30"))):
        w = q.loc[a:b]
        x = w.loc[w["grp"] == "NFP", "r_night"].dropna()
        for cn, mask in (("C_all", w["grp"] == "control"), ("C_k", w["ctrl_k"]), ("C_27", w["ctrl_d2_7"])):
            y = w.loc[mask, "r_night"].dropna()
            t2 = (x.mean() - y.mean()) / np.sqrt(x.var(ddof=1) / len(x) + y.var(ddof=1) / len(y))
            rows.append({"sample": f"{en}: NFP - {cn}", "n_NFP": len(x), "n_ctrl": len(y), "NFP_bp": 1e4 * x.mean(), "ctrl_bp": 1e4 * y.mean(),
                         "diff_bp": 1e4 * (x.mean() - y.mean()), "t_2sample": t2})
    P("Raw contrasts:\n")
    P(L.fmt(pd.DataFrame(rows).set_index("sample"), "{:.2f}"))
    P("")
    # (iii)
    P("## (iii) Stand-in PnL per lot (1 lot; $17.33 per eth side; G0' entry side $19.04 rth_close; x1/x2/x3)\n")
    g1mask = (q["grp"] == "NFP") & (q["dvix6"] > 0)
    V = {"G0 NFP 18:02->08:26": nets(stand_in(q, q["grp"] == "NFP")),
         "G0' NFP 16:00 settle->08:26": nets(stand_in(q, q["grp"] == "NFP", entry_col="settle_prev", side_entry=19.04)),
         "G1 G0 | dVIX6 > 0": nets(stand_in(q, g1mask)),
         "G0 + CPI nights": nets(stand_in(q, q["grp"].isin(["NFP", "CPI"]))),
         "CPI only": nets(stand_in(q, q["grp"] == "CPI"))}
    pooled_rows = {k: pooled(v) for k, v in V.items()}
    P(L.fmt(pd.DataFrame(pooled_rows).T, "{:.2f}"))
    P("")
    for k in ("G0 NFP 18:02->08:26", "G0' NFP 16:00 settle->08:26"):
        P(f"### yearly, {k}\n")
        P(L.fmt(yearly(V[k]), "{:.2f}"))
        P("")
    es_ret = np.log(q["es_c1559"] / q["es_c1559"].shift(1))
    es_ret[q["es_roll_in"]] = np.nan
    v0 = V["G0 NFP 18:02->08:26"]
    ok = es_ret.notna()
    beta, t = L.ols_hac(v0.loc[ok, "net1"].to_numpy(), np.column_stack([np.ones(ok.sum()), es_ret[ok].to_numpy()]), lags=5)
    P(f"Mechanical regression of G0 net-1x daily $ on the ES settlement log return: alpha ${beta[0]*252:,.0f}/yr (t {t[0]:.2f}); "
      f"beta ${beta[1]:,.0f} per unit log return = {beta[1]/(PV*q['es_c1559'].mean()):.3f} lots (t {t[1]:.2f})\n")
    # (iv)
    P("## (iv) D9 (whole-series rescale to 10 % vol): release-day active set and eve-inclusive active set\n")
    rows = {}
    for k, v in V.items():
        a1 = (v["pos"] != 0)
        a2 = a1 | (v["eve"] != 0)
        d1 = d9_in_market(v["net1"], a1)
        d2 = d9_in_market(v["net1"], a2)
        s = L.rescale_to_vol(v["net1"], BASE) / BASE
        worst = s[a1].nsmallest(5)
        rows[k] = {"k_rescale": d1["k_rescale"], "DD10": d1["DD10"], "skew_act": d1["skew_act"], "ES975/sd (release days)": d1["ratio"],
                   "sd_act_release": d1["sd_act"], "ES975/sd (eve+release)": d2["ratio"], "sd_act_eve_incl": d2["sd_act"],
                   "ES975_all": d1["ES975_all"], "worst5": "; ".join(f"{d.date()} {x:+.2%}" for d, x in worst.items())}
    P(L.fmt(pd.DataFrame(rows).T, "{:.4f}"))
    P("")
    # (vi)
    P("## (vi) Stress windows and pre-committed nights (G0, net 1x)\n")
    P(L.fmt(stress(v0), "{:.3f}"))
    s0 = L.rescale_to_vol(v0["net1"], BASE) / BASE
    P("")
    P("Pre-committed nights: " + "; ".join(f"{d} {1e4*q.at[pd.Timestamp(d),'r_night']:+.0f} bp ({s0.get(pd.Timestamp(d), np.nan):+.2%} rescaled)"
                                          for d in ("2018-02-02", "2020-03-06", "2020-04-03", "2020-05-08", "2024-08-02", "2025-04-04") if pd.Timestamp(d) in q.index) + "\n")
    # (vii)
    P("## (vii) Decay: IS 2010-06..2018-05 vs OOS 2018-06..2025-06 (G0)\n")
    is_, oos = v0.loc[:"2018-05-31"], v0.loc["2018-06-01":]
    for nm, w in (("IS", is_), ("OOS", oos)):
        x = q.loc[w.index]
        x = x.loc[x["grp"] == "NFP", "r_night"].dropna()
        mu = x.mean(); tt = L.nw_t(x.to_numpy(), 5); se = mu / tt if tt else np.nan
        P(f"- {nm}: n {len(x)}, mean {1e4*mu:.1f} bp, HAC 95 % CI [{1e4*(mu-1.96*se):.1f}, {1e4*(mu+1.96*se):.1f}], t {tt:.2f}, gross SR {L.sharpe(w['gross']):.2f}, net1 SR {L.sharpe(w['net1']):.2f}")
    P("")
    # (viii)
    P("## (viii) G1 conditioning on NFP nights\n")
    for lab, mask in (("dVIX6 > 0", nf["dvix6"] > 0), ("dVIX6 <= 0", nf["dvix6"] <= 0),
                      ("dVIX6 >= trailing-252 80th pct (causal top quintile)", nf["dvix6"] >= nf["dvix6_q80"]), ("below the 80th pct", nf["dvix6"] < nf["dvix6_q80"])):
        x = nf.loc[mask, "r_night"].dropna()
        P(f"- {lab}: n {len(x)}, mean {1e4*x.mean():.1f} bp, t {L.nw_t(x.to_numpy(),5):.2f}")
    P("")
    # (ix)
    P("## (ix) NFP-day decomposition (bp, HAC t)\n")
    dec = {"r_RTH(eve)": nf["r_rth_eve"], "r_gap (settle -> 18:02 entry)": nf["r_gap"], "r_night (18:02 -> 08:26)": nf["r_night"],
           "08:26 exit -> 08:33 (the print)": np.log(nf["es_o0833"] / nf["exit"]), "08:33 -> 15:59 close": np.log(nf["es_c1559"] / nf["es_o0833"])}
    P(L.fmt(pd.DataFrame({k: grp_stats(v) for k, v in dec.items()}).T, "{:.2f}"))
    P("")
    # (x)
    P("## (x) Indicative judge-formula DSR over {G0, G0'} (N = 2) and over {G0, G0', G1}\n")
    ser2 = {k: V[k]["net1"] for k in ("G0 NFP 18:02->08:26", "G0' NFP 16:00 settle->08:26")}
    ser3 = {**ser2, "G1 G0 | dVIX6 > 0": V["G1 G0 | dVIX6 > 0"]["net1"]}
    rows = {k: dsr_judge(ser2, k) for k in ser2}
    rows.update({k + " (N=3 set)": dsr_judge(ser3, k) for k in ser3})
    P(L.fmt(pd.DataFrame(rows).T, "{:.3f}"))
    s0_ = ser2["G0 NFP 18:02->08:26"].dropna()
    T = len(s0_); sr_d = s0_.mean() / s0_.std(ddof=1); g = 0.5772156649
    sr0 = np.sqrt(0.5 / 252) * ((1 - g) * Phi_inv(1 - 1 / 2) + g * Phi_inv(1 - 1 / (2 * np.e)))
    sk, ku = float(s0_.skew()), float(s0_.kurt()) + 3
    zz = (sr_d - sr0) * np.sqrt(T - 1) / np.sqrt(1 - sk * sr_d + (ku - 1) / 4 * sr_d ** 2)
    P(f"\nPrior-V[SR]=0.5 version at N = 2: SR0 {sr0*np.sqrt(252):.2f} ann., DSR(G0) {Phi(zz):.3f}\n")
    # KILL
    P("## KILL evaluation\n")
    w1425 = q.loc["2014-01-01":"2025-06-30"]
    res = {}
    for k in ("G0 NFP 18:02->08:26", "G0' NFP 16:00 settle->08:26"):
        v = V[k]
        pr = pooled_rows[k]
        pub = k.startswith("G0'")
        ycol = "r_pub" if pub else "r_night"
        a1 = (v["pos"] != 0); a2 = a1 | (v["eve"] != 0)
        d = {"SR_net1": pr["SR_net1"], "SR_net2": pr["SR_net2"], "SR_net3": pr["SR_net3"],
             "tB_1425": regs[("2014-25", "B", "pub")]["t_d_NFP"] if pub else regs[("2014-25", "B")]["t_d_NFP"],
             "tB_full": regs[("full 2010-25", "B", "pub")]["t_d_NFP"] if pub else regs[("full 2010-25", "B")]["t_d_NFP"],
             "tA_1425": regs[("2014-25", "A", "pub")]["t_d_NFP"] if pub else regs[("2014-25", "A")]["t_d_NFP"],
             "mean_Ck": 1e4 * w1425.loc[w1425["ctrl_k"], ycol].mean(), "mean_NFP": 1e4 * w1425.loc[w1425["grp"] == "NFP", ycol].mean(),
             "DD10": d9_in_market(v["net1"], a1)["DD10"], "ratio_eve": d9_in_market(v["net1"], a2)["ratio"] if not pub else d9_in_market(v["net1"], a1)["ratio"],
             "top5_share": pr["top5_share"], "pos_years": pr["pos_years"],
             "SR_is": L.sharpe(v.loc[:"2018-05-31", "gross"]), "SR_oos": L.sharpe(v.loc["2018-06-01":, "gross"]), "DSR": dsr_judge(ser2, k)["DSR"]}
        killed, clauses = kill(d)
        res[k] = (killed, clauses, d)
        P(f"### {k}: {'KILL' if killed else 'KILL false'} ({len(clauses)} of 13 clauses true)\n")
        for c in clauses:
            P(f"- {c}")
        P("")
    k0, c0, d0 = res["G0 NFP 18:02->08:26"]
    only_sparse = k0 and all(any(c.startswith(x) for x in ("DD10", "top5_net", "ES975/sigma")) for c in c0)
    k1, c1, d1 = res["G0' NFP 16:00 settle->08:26"]
    if not k0:
        verdict = "PASS"
    elif only_sparse:
        verdict = "REVISE (sparse-book lines only: bank the finding; tradable form needs more scheduled events)"
    elif not k1 and d1["DSR"] >= 0.95:
        verdict = "REVISE to G0'"
    else:
        verdict = "KILL"
    P(f"**Verdict by the pre-committed rule: {verdict}**\n")
    P(f"maxrss GB {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6:.2f}, {time.time()-t0:.0f}s")
    Path(__file__).with_name("f2_000004_falsify_out.md").write_text("\n".join(out))
    print("\n".join(out))


if __name__ == "__main__":
    main()
