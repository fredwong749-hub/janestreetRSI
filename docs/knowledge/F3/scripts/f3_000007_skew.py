"""F3-000007 Phase 2 (debate 7, R3, Lead): the Critic's pre-committed rules K0-K11 (debate_2026-11-12_F3-000007.md, commit
d9fbb5f) applied verbatim to the R1 card (hypothesis_F3-000007.md, commit 3f0dc30). Store.as_of only (vrp_options_lib +
wing_lib); NOT a backtest, NOT the engine, NOT a strategy, NOT a registered feature. Every number is UNVALIDATED
(CLAUDE.md rule 6). K10 reads debate 6's G0 run (f3_000006_strip.py must have been run first; its pickle in the scratch).

Usage: uv run python docs/knowledge/F3/scripts/f3_000007_skew.py > docs/knowledge/F3/scripts/f3_000007_skew_out.md
"""
from __future__ import annotations

import math
import resource
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vrp_options_lib as V  # noqa: E402
import wing_lib as W  # noqa: E402
import f3_000005_vrp as F5  # noqa: E402

PROXY = "Bi"
L = 4
EX = pd.Timestamp("2020-03-20")
KILL_CAUSE = {"K1": "no-mechanism", "K2": "cost-dominated", "K3": "other: mostly-beta", "K4": "D7-minbtl", "K5": "D9-tail",
              "K6": "D10-concentration", "K7": "no-mechanism", "K8": "D9-tail", "K9": "other: capacity", "K10": "duplicate",
              "K11": "D9-tail"}


# --------------------------------------------------------------------------------------------------- legs
def build_rr(lad: V.Ladder, i: int, sp=0.25, cd=0.25, cap: float | None = 0.05, cap_win=(0.02, 0.08), lots: int = L):
    F, par_ok = W.parity_forward(lad, i)
    tau = lad.tau[i]; K = lad.K
    out = {"F": F, "parity_ok": par_ok}
    q = {}
    dl = {}
    for cp in "PC":
        iv = W.bs_iv_row(lad, i, cp, F)
        d = V.bs_delta(F, K, tau, np.where(np.isfinite(iv), iv, 0.2), cp == "C")
        okq = W.printed(lad, i, cp) & np.isfinite(iv) & (np.nan_to_num(lad.adv_incl[cp][i], nan=0.0) >= 10 * lots)
        q[cp] = okq; dl[cp] = np.where(np.isfinite(iv), np.abs(d), np.nan)
    def pick(cp, target, lo, hi, extra=None):
        m = q[cp] & (dl[cp] >= lo) & (dl[cp] <= hi)
        if cp == "P":
            m &= K < F
        else:
            m &= K >= F
        if extra is not None:
            m &= extra
        ok = np.flatnonzero(m)
        if len(ok) == 0:
            return -1
        return int(ok[np.argmin(np.abs(dl[cp][ok] - target))])
    jsp = pick("P", sp, sp - 0.05, sp + 0.05)
    jc = pick("C", cd, cd - 0.05, cd + 0.05)
    legs = []
    if jsp < 0 or jc < 0:
        return [], {**out, "missing": "short put" if jsp < 0 else "call"}
    legs += [W.Leg2("P", jsp, -1, lots, "short", True), W.Leg2("C", jc, +1, lots, "long", True)]
    out.update({"K_sp": float(K[jsp]), "K_c": float(K[jc]), "d_sp": float(dl["P"][jsp]), "d_c": float(dl["C"][jc])})
    if cap is not None:
        jcap = pick("P", cap, cap_win[0], cap_win[1], K < K[jsp])
        if jcap < 0:
            return [], {**out, "missing": "cap"}
        legs.append(W.Leg2("P", jcap, +1, lots, "tail", False))
        out.update({"K_cap": float(K[jcap]), "d_cap": float(dl["P"][jcap])})
    return legs, out


def run_member(base, lads, ct, extra, cap=0.05, cap_win=(0.02, 0.08), sp=0.25, cd=0.25, offsets=None, records=None):
    acc = W.new_acc(len(base.sess))
    cnt: dict = {"cycles": 0, "flat": 0}
    for T, r in ct.iterrows():
        lad = lads[T]
        u = 0 if offsets is None else int(offsets[T])
        i_dec = int(r["i_dec"]) + u
        legs, info = build_rr(lad, i_dec, sp, cd, cap, cap_win)
        rec = {"T": T, **info}
        if not legs:
            cnt["skipped"] = cnt.get("skipped", 0) + 1
            cnt["skip_" + info["missing"]] = cnt.get("skip_" + info["missing"], 0) + 1
            if records is not None:
                records.append(rec)
            continue
        ok = W.sim_cycle2(base, lad, legs, i_dec + 1, acc, cnt, policy="all", es_inc=(extra["es_am"], extra["es_am_cid"]),
                          rec=rec, sigma0=float(r["sigma_atm"]))
        cnt["cycles"] += int(ok)
        if records is not None:
            rec["simulated"] = ok
            records.append(rec)
    return acc, cnt


# --------------------------------------------------------------------------------------------------- KNS moments
def h(x):
    return 6.0 * (2.0 - 2.0 * np.exp(x) + x + x * np.exp(x))


def kns_cycle(base, lad, i_dec: int, setv: float) -> dict:
    n = len(lad.dates)
    vL = np.full(n, np.nan); vE = np.full(n, np.nan); Fs = np.full(n, np.nan)
    for i in range(i_dec, n):
        F, _ = W.parity_forward(lad, i)
        Kx, Qx, isp = W.otm_set(lad, i, F, W.printed(lad, i, "P"), W.printed(lad, i, "C"))
        Fs[i] = F
        if isp.sum() >= 5 and (~isp).sum() >= 3:
            vL[i], vE[i] = W.vL_vE(Kx, Qx, F, W.delta_I(Kx))
    if not np.isfinite(vL[i_dec]):
        return {"ok": False}
    s0 = 3.0 * (vE[i_dec] - vL[i_dec])
    # floating legs over t = D .. last session, then last -> SET (v^E_T = 0)
    F_path = np.r_[Fs[i_dec:], setv]
    vE_path = np.r_[vE[i_dec:], 0.0]
    vE_c = pd.Series(vE_path).ffill().to_numpy()        # a missing v^E carries; its change enters on the next available day
    r = np.diff(np.log(F_path))
    dvE = np.diff(vE_c)
    rs = float(np.sum(3.0 * dvE * (np.exp(r) - 1.0) + h(r)))
    rv = float(np.sum(2.0 * (np.exp(r) - 1.0 - r)))
    scale = vL[i_dec] ** 1.5
    return {"ok": True, "vL": vL[i_dec], "vE": vE[i_dec], "s": s0, "skew": s0 / scale, "rskew": rs / scale, "xs": rs / s0 - 1.0,
            "xv": rv / vL[i_dec] - 1.0, "xm": float(np.log(setv / lad.S[i_dec])), "vE_missing": int(np.isnan(vE[i_dec:]).sum()),
            "n_sess": n - i_dec}


def nw(x, lags=2):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return V.nw_mean_t(x, lags) if len(x) > 3 else (float("nan"), float("nan"))


def main() -> None:
    base, lads, extra = W.load_all2()
    ct = F5.cycle_table(base, lads)
    idx = F5.sample_index(base, ct)
    P = print
    P("# F3-000007 Phase 2 output — K0..K11 (rules d9fbb5f on card 3f0dc30)\n")
    P(f"Store.as_of stand-in, main-checkout canonical store `{V.STORE_ROOT}` (snapshot `{V.SNAPSHOT[:12]}…`), as-of {V.CUTOFF}. "
      f"UNVALIDATED (CLAUDE.md rule 6). Sample: {len(ct)} cycles, {len(idx)} sessions. Fills at each contract's first row open on/after "
      f"E_k; ES inception at the 09:31 ET bar of E_k; costs-1.1.0 SPXO incl. sqrt impact (key {PROXY}); L = {L}.\n")
    members = {"G0 RR 25/25 + 5d cap": dict(cap=0.05, cap_win=(0.02, 0.08)),
               "G1 RR 25/25 uncapped": dict(cap=None),
               "G2 RR 25/25 + 10d cap": dict(cap=0.10, cap_win=(0.07, 0.13))}
    accs, cnts, recs = {}, {}, {}
    for name, kw in members.items():
        rec: list = []
        accs[name], cnts[name] = run_member(base, lads, ct, extra, records=rec, **kw)
        recs[name] = pd.DataFrame(rec).set_index("T")
    g0, g1, g2 = list(members)
    # ------------------------------------------------------------------ KNS per cycle
    kn = []
    for T, r in ct.iterrows():
        kn.append({"T": T, **kns_cycle(base, lads[T], int(r["i_dec"]), float(r["set"]))})
    kn = pd.DataFrame(kn).set_index("T")
    skew_idx = extra["skew_idx"]
    kn["SKEW_D"] = [skew_idx.get(d, np.nan) for d in ct["D"]]
    okk = kn["ok"].astype(bool)
    # ------------------------------------------------------------------ K0
    P("## K0 data lines (STOP per member)\n")
    P("| line | member | value | STOP if | status |\n|---|---|---|---|---|")
    blocked = {}
    cyc_ns = (100 - kn["SKEW_D"]) / 10.0
    corr_skew = float(np.corrcoef(kn.loc[okk, "skew"], cyc_ns[okk])[0, 1])
    miss_share = float(kn.loc[okk, "vE_missing"].sum() / kn.loc[okk, "n_sess"].sum())
    kd = ((~okk).mean() <= 0.05) and miss_share <= 0.20 and corr_skew >= 0.5
    for name in members:
        c_ = cnts[name]
        ka = c_.get("skipped", 0) / len(ct) <= 0.10
        fs = c_.get("flag_short", 0) / max(1, c_.get("legdays_short", 0)); fl = c_.get("flag_long", 0) / max(1, c_.get("legdays_long", 0))
        ft = c_.get("flag_tail", 0) / max(1, c_.get("legdays_tail", 0))
        kb = fs <= 0.05 and fl <= 0.10 and ft <= 0.20
        blocked[name] = not (ka and kb and kd and int(ct["set"].isna().sum()) <= 2)
        P(f"| K0-a coverage | {name[:2]} | skipped {c_.get('skipped', 0)}/{len(ct)} ({ {k: v for k, v in c_.items() if k.startswith('skip_')} }) | > 10 % | {'ok' if ka else 'STOP'} |")
        P(f"| K0-b marks | {name[:2]} | carried short put {fs:.4f}, call {fl:.4f}, cap {ft:.4f} | > 5 % / 10 % / 20 % | {'ok' if kb else 'STOP'} |")
    P(f"| K0-c SET | all | cycles without SPX.SET {int(ct['set'].isna().sum())} | > 2 | {'ok' if int(ct['set'].isna().sum()) <= 2 else 'STOP'} |")
    P(f"| K0-d KNS ladder | all | implied skew not computable in {int((~okk).sum())}/{len(ct)} cycles; v^E missing on {miss_share:.3f} of cycle sessions; "
      f"corr(skew_KNS, (100 - SKEW)/10) {corr_skew:.3f} | > 5 % / > 20 % / < 0.5 | {'ok' if kd else 'STOP'} |")
    P(f"| K0-e causality | all | strikes from D_k closes and adv_incl at D_k; option fills on rows >= E_k; ES inception from D_k deltas at the E_k 09:31 bar; hedge IVs from rows < t | any | ok (asserted) |\n")
    for name in members:
        R = recs[name]
        for T, r in R.iterrows():
            if isinstance(r.get("fills"), list):
                assert all(f is None or f >= int(ct.loc[T, "i_dec"]) + 1 for f in r["fills"]), "fill before E_k"
    # ------------------------------------------------------------------ K1
    m22 = (ct["D"] >= "2022-01-03") & okk; mex = (ct.index != EX) & okk
    xs = kn["xs"]
    k1 = {"full": nw(xs[okk]), "2022": nw(xs[m22]), "ex": nw(xs[mex])}
    k1_pass = (k1["2022"][0] < 0 and k1["2022"][1] <= -2 and k1["ex"][0] < 0 and k1["ex"][1] <= -2 and k1["full"][0] < 0)
    X = np.column_stack([np.ones(okk.sum()), kn.loc[okk, "xv"], kn.loc[okk, "xm"]])
    b, t = V.nw_ols(kn.loc[okk, "xs"].to_numpy(), X, 2)
    P("## K1 mechanism: KNS skew-swap excess return xs = rskew/skew - 1 on the cycle's own ladder\n")
    P("| sample | mean xs (NW t) | median xs | mean skew | mean rskew | mean xv (NW t) |\n|---|---|---|---|---|---|")
    for lab, m in (("2020-25 (all)", okk), ("2022-25", m22), ("ex-2020-03", mex)):
        P(f"| {lab} | {nw(xs[m])[0]:.3f} ({nw(xs[m])[1]:.2f}) | {xs[m].median():.3f} | {kn.loc[m, 'skew'].mean():.3f} | {kn.loc[m, 'rskew'].mean():.3f} | "
          f"{nw(kn.loc[m, 'xv'])[0]:.3f} ({nw(kn.loc[m, 'xv'])[1]:.2f}) |")
    P(f"\nKNS 1996-2012: xs mean -0.421, median -0.682; skew -1.808; rskew -1.001; xv -0.223. Table-8 analogue (reported, not a line): "
      f"xs = {b[0]:.3f} (t {t[0]:.2f}) + {b[1]:.3f} xv (t {t[1]:.2f}) + {b[2]:.2f} xm (t {t[2]:.2f}). **K1 {'pass' if k1_pass else 'KILL'}** "
      f"(mean < 0 at t <= -2 on 2022-25 and ex-2020-03; mean < 0 on all).\n")
    # ------------------------------------------------------------------ K7
    rng = np.random.default_rng(0)
    k7 = []
    for k in range(200):
        a1 = float(rng.uniform(0.15, 0.35)); a2 = float(rng.uniform(0.15, 0.35)); a3 = float(rng.uniform(0.03, 0.10))
        offs = {T: int(rng.integers(0, 5)) for T in ct.index}
        a, c_ = run_member(base, lads, ct, extra, cap=a3, cap_win=(a3 - 0.03, a3 + 0.03), sp=a1, cd=a2, offsets=offs)
        k7.append({"draw": k, "sp": a1, "cd": a2, "cap": a3, "skipped": c_.get("skipped", 0),
                   "sr_1x": V.sharpe(F5.series(base, a, idx, PROXY).to_numpy())})
    k7 = pd.DataFrame(k7); k7_sr = k7["sr_1x"].to_numpy()
    P("## K7 control: 200 draws (seed 0), entry offset U{0..4}, short-put |d| U[0.15,0.35], call d U[0.15,0.35], cap |d| U[0.03,0.10], L = 4, 1x\n")
    P(f"net SR quantiles 5/25/50/75/95 %: {np.round(np.quantile(k7_sr, [0.05, 0.25, 0.5, 0.75, 0.95]), 3).tolist()}; share > 0 {np.mean(k7_sr > 0):.3f}; "
      f"corr(SR, short-put d) {np.corrcoef(k7['sr_1x'], k7['sp'])[0, 1]:.2f}, corr(SR, call d) {np.corrcoef(k7['sr_1x'], k7['cd'])[0, 1]:.2f}, "
      f"corr(SR, cap d) {np.corrcoef(k7['sr_1x'], k7['cap'])[0, 1]:.2f}; median skipped cycles {k7['skipped'].median():.0f}\n")
    # ------------------------------------------------------------------ cycle P&L, K10, K11
    def cyc(name):
        R = recs[name]
        out = pd.Series(0.0, index=ct.index)
        for T, r in R.iterrows():
            if bool(r.get("simulated", False)) and r.get("simulated") == r.get("simulated"):
                out[T] = r["short"] + r["long"] + r["tail"] + r["es"] - r["cost_opt"] - r["cost_tail"] - r["cost_es"]
        return out
    cyc_net = {n: cyc(n) for n in members}
    r6 = pd.read_pickle(W.SCRATCH / "f3_000006_results.pkl")
    g6 = list(r6["accs"])[0]
    net6 = F5.series(base, r6["accs"][g6], r6["idx"], PROXY)
    c6 = W.cycle_net(net6, ct)
    net7 = F5.series(base, accs[g0], idx, PROXY)
    c7 = W.cycle_net(net7, ct)
    corr67 = float(np.corrcoef(c6, c7)[0, 1])
    sr6 = V.sharpe(net6.to_numpy()); sr7 = V.sharpe(net7.to_numpy())
    dup = corr67 >= 0.90
    k10_pass = not (dup and sr7 <= sr6)
    R0 = recs[g0]
    worst1 = cyc_net[g1].idxmin(); loss1 = -cyc_net[g1].min()
    cap_pnl = (R0.loc[worst1, "tail"] - R0.loc[worst1, "cost_tail"]) if bool(R0.loc[worst1, "simulated"]) else np.nan
    sim0 = R0[R0["simulated"].fillna(False).astype(bool)]
    bound = (sim0["K_sp"] - sim0["K_cap"]) * 100 * L - sim0["credit"]
    worst0 = cyc_net[g0].idxmin(); loss0 = -cyc_net[g0].min()
    b0 = float(bound.get(worst0, np.nan))
    k11_i = np.isfinite(cap_pnl) and cap_pnl > 0 and cap_pnl >= 0.5 * loss1
    k11_ii = loss0 <= 1.25 * b0
    k11_pass = bool(k11_i and k11_ii)
    # ------------------------------------------------------------------ K2..K9 per member
    results, verdicts = {}, {}
    for name in members:
        o = F5.lines(base, accs[name], cnts[name], idx, PROXY, k7_sr, N=3, label=name)
        c_ = cnts[name]; ny = len(idx) / 252.0
        o["opt_sides_yr"] = float(accs[name]["opt_sides"][idx].sum() / ny); o["es_sides_yr"] = float(accs[name]["es_sides"][idx].sum() / ny)
        o["cap_share"] = c_.get("cap_violation", 0) / max(1, c_.get("fills_opt", 0))
        o["K9_flag"] = o["opt_sides_yr"] > 200 or o["es_sides_yr"] > 400
        o["K9"] = o["cap_share"] <= 0.01
        if name == g1:     # no tagged hedge: the K5 hedge-effect test cannot pass when triggered
            trig = (o["skew_main"] < -2) or (o["es975_ratio"] > 3) or (o["es975_ratio_main"] > 3)
            o["K5"] = (o["dd10"] <= 0.15) and not trig
        results[name] = o
        k10 = k10_pass if name == g0 else True
        k11 = k11_pass if name == g0 else True
        order = [("K1", k1_pass)] + [(k, bool(o.get(k))) for k in ("K2", "K3", "K4", "K5", "K6", "K7", "K8", "K9")] + [("K10", k10), ("K11", k11)]
        first = next((k for k, v in order if not v), None)
        verdicts[name] = first
        P(f"## {name} — lines (engine 1x line {PROXY})\n")
        P("| rule | measured | KILL unless | status |\n|---|---|---|---|")
        P(f"| K1 mechanism | see K1 | xs < 0 at t <= -2 on 2022-25 and ex-2020-03 | {'pass' if k1_pass else 'KILL'} |")
        for line in F5.fmt_line(o)[:-1]:
            P(line)
        P(f"| K9 turnover / ADV | option sides/yr {o['opt_sides_yr']:.0f}, ES sides/yr {o['es_sides_yr']:.0f}; fills over floor(0.10 ADV) {c_.get('cap_violation', 0)} of "
          f"{c_.get('fills_opt', 0)}; lot L = {L} | REVISE-flag > 200 / > 400; KILL > 1 % | {'pass' if o['K9'] else 'KILL'}{' (REVISE flag)' if o['K9_flag'] else ''} |")
        if name == g0:
            P(f"| K10 duplicate | corr(cycle net F3-000007 G0, F3-000006 G0) {corr67:.3f}; daily net SR 1x F3-000007 {sr7:.3f} vs F3-000006 {sr6:.3f} | corr < 0.90 or the better book | {'pass' if k10_pass else 'KILL'} |")
            P(f"| K11 cap | (i) G1 worst cycle {worst1.date()} loss {loss1:,.0f}; G0 cap-leg P&L there {cap_pnl:,.0f} ({cap_pnl / loss1 if loss1 > 0 else float('nan'):.2f} of it); "
              f"(ii) G0 worst cycle {worst0.date()} loss {loss0:,.0f} vs construction bound {b0:,.0f} (x{loss0 / b0 if b0 > 0 else float('nan'):.2f}) | (i) > 0 and >= 50 %; (ii) <= 1.25 x bound | {'pass' if k11_pass else 'KILL'} |")
        P(f"\nFirst failing rule: **{first or 'none'}**{(' -> cause ' + KILL_CAUSE[first]) if first else ''}. Counts: { {k: v for k, v in c_.items()} }\n")
        P("Impact-free proxy B (reported): net SR 0x/1x/2x/3x " + " / ".join(f"{V.sharpe(F5.series(base, accs[name], idx, 'B', m).to_numpy()):.3f}" for m in (0, 1, 2, 3)) + "\n")
        cs = {m_: F5.cycle_sr(base, accs[name], idx, PROXY, ct, m_) for m_ in (0.0, 1.0, 2.0, 3.0)}
        P(f"Diagnostic (labelled, mark-free): SR on {cs[1.0][2]} cycle totals at 0x/1x/2x/3x " + " / ".join(f"{v[0]:.3f}" for v in cs.values())
          + f"; NW(2) t of the mean cycle P&L at 1x {cs[1.0][1]:.2f}\n")
        P("Stress windows (K8; tail = cap leg):\n")
        P(V.fmt(pd.DataFrame(o["stress"]).T.rename_axis("window")) + "\n")
    # ------------------------------------------------------------------ attribution, years, era, cycle table
    P("## Attribution, 1x engine line (USD)\n")
    att = {}
    for name in members:
        a = accs[name]
        att[name] = {"short put": a["g_short"][idx].sum(), "long call": a["g_long"][idx].sum(), "cap put": a["g_put"][idx].sum(),
                     "ES hedge": a["g_es"][idx].sum(), "option costs main": -(a["cBi"] - a["cBi_put"])[idx].sum(),
                     "option costs cap": -a["cBi_put"][idx].sum(), "ES costs": -a["ces"][idx].sum(), "net": F5.series(base, a, idx, PROXY).sum()}
    P(V.fmt(pd.DataFrame(att).rename_axis("component"), "{:,.0f}") + "\n")
    yt = pd.DataFrame({n: F5.series(base, accs[n], idx, PROXY).groupby(base.sess[idx].year).sum() for n in members}).rename_axis("year")
    P("## Year table (net USD, 1x)\n")
    P(V.fmt(yt, "{:,.0f}") + "\n")
    era = {}
    for n in members:
        s = F5.series(base, accs[n], idx, PROXY)
        era[n] = {"2020-21 SR": V.sharpe(s.loc[:"2021-12-31"].to_numpy()), "2022-25 SR": V.sharpe(s.loc["2022-01-03":].to_numpy()),
                  "ex 2020-02-19..04-03 SR": V.sharpe(s.drop(s.loc["2020-02-19":"2020-04-03"].index).to_numpy())}
    P(V.fmt(pd.DataFrame(era).T.rename_axis("member")) + "\n")
    tab = ct[["D", "E", "vix"]].join(kn[["skew", "rskew", "xs", "xv", "SKEW_D"]]).join(
        R0[["F", "K_sp", "d_sp", "K_c", "d_c", "K_cap", "d_cap", "credit"]], how="left")
    tab["net_G0"] = cyc_net[g0]; tab["net_G1"] = cyc_net[g1]; tab["net_F3-000006_G0"] = c6
    tab["D"] = tab["D"].dt.date; tab["E"] = tab["E"].dt.date
    tab.index = tab.index.date; tab.index.name = "T"
    P("## Cycle table (KNS moments; G0 strikes at own-IV deltas; cycle net USD at 1x)\n")
    P(V.fmt(tab, "{:.3f}") + "\n")
    if all(blocked.values()):
        verdict = "STOP (K0 data line failed for every member): BLOCKED"
    elif not blocked[g0] and verdicts[g0] is None:
        verdict = "SUBMIT-plan (G0 passes K1-K11)"
    elif (not blocked[g2]) and verdicts[g2] is None:
        verdict = "REVISE to " + g2
    else:
        f0 = verdicts[g0]
        verdict = (f"KILL — first failing rule of G0: {f0} ({KILL_CAUSE.get(f0, '?')}){' [G0 BLOCKED on K0]' if blocked[g0] else ''}; "
                   + "; ".join(f"{n[:2]}: {'BLOCKED (K0) ' if blocked[n] else ''}first fail {verdicts[n]}" for n in (g1, g2)))
    P(f"## Mechanical verdict (rule table of d9fbb5f)\n\n**{verdict}**\n")
    P(f"peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.2f} GB")
    pd.to_pickle({"ct": ct, "kn": kn, "accs": accs, "cnts": cnts, "recs": recs, "k7": k7, "results": results, "verdicts": verdicts,
                  "blocked": blocked, "corr67": corr67}, W.SCRATCH / "f3_000007_results.pkl")


if __name__ == "__main__":
    main()
