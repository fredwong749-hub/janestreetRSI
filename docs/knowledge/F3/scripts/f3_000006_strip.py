"""F3-000006 Phase 2 (debate 6, R3, Lead): the Critic's pre-committed rules K0-K9 (debate_2026-11-12_F3-000006.md, commit
d9fbb5f) applied verbatim to the R1 card (hypothesis_F3-000006.md, commit 3f0dc30). Store.as_of only (vrp_options_lib +
wing_lib); NOT a backtest, NOT the engine, NOT a strategy, NOT a registered feature. Every number is UNVALIDATED
(CLAUDE.md rule 6) and a stand-in of the main-checkout canonical store as-of 2025-06-30 23:59:59 UTC.

Usage: uv run python docs/knowledge/F3/scripts/f3_000006_strip.py > docs/knowledge/F3/scripts/f3_000006_strip_out.md
Peak RSS ~4 GB in the first (uncached) load: SPX + ES 1-minute bars, released before the ladders are read one at a time.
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

PROXY = "Bi"          # the engine's 1x line: costs-1.1.0 SPXO incl. sqrt impact (R2 (c))
KILL_CAUSE = {"K1": "no-mechanism", "K2": "cost-dominated", "K3": "other: mostly-beta", "K4": "D7-minbtl", "K5": "D9-tail",
              "K6": "D10-concentration", "K7": "no-mechanism", "K8": "D9-tail", "K9": "other: capacity"}
EX = pd.Timestamp("2020-03-20")


# --------------------------------------------------------------------------------------------------- the strip
def build_strip(lad: V.Ladder, i: int, h: int = 1, floor: float = 0.80, ceil: float = 1.10, cm: float = 0.01,
                tail_lo: float = 0.60) -> tuple[list, dict]:
    S = lad.S[i]; tau = lad.tau[i]
    F, par_ok = W.parity_forward(lad, i)
    c = cm / F
    K = lad.K
    cap = {cp: np.where(W.printed(lad, i, cp), np.floor(np.nan_to_num(lad.adv_incl[cp][i], nan=0.0) / 10.0), 0.0) for cp in "PC"}
    used = {cp: np.zeros(len(K)) for cp in "PC"}
    invK = 1.0 / K
    put_band = (K < F) & (K >= floor * F); call_band = (K >= F) & (K <= ceil * F)
    tail_band = (K < floor * F) & (K >= tail_lo * F)

    def assign(u: float, cp: str, mask: np.ndarray) -> int:
        ok = np.flatnonzero(mask & (used[cp] < cap[cp]) & (np.abs(invK - u) <= 1.5 * c))
        if len(ok) == 0:
            return -1
        j = ok[np.argmin(np.abs(invK[ok] - u))]
        used[cp][j] += 1
        return int(j)

    tp = []; u = 1.0 / F
    while u <= 1.0 / (floor * F) + 1e-15:
        tp.append(u); u += c
    tc = []; u = 1.0 / F - c
    while u >= 1.0 / (ceil * F) - 1e-15:
        tc.append(u); u -= c
    sp = [assign(x, "P", put_band) for x in tp]
    sc = [assign(x, "C", call_band) for x in tc]
    n_p = sum(1 for j in sp if j >= 0)
    tt = [1.0 / (floor * F) + k * c for k in range(1, h * n_p + 1)]
    tl = [assign(x, "P", tail_band) for x in tt]
    unassigned = 0
    for k, j in enumerate(tl):        # fallback: nearest qualifying tail strike with spare ADV capacity, any distance
        if j >= 0:
            continue
        ok = np.flatnonzero(tail_band & (used["P"] < cap["P"]))
        if len(ok) == 0:
            unassigned += 1
            continue
        jj = ok[np.argmin(np.abs(invK[ok] - tt[k]))]
        used["P"][jj] += 1; tl[k] = int(jj)
    legs = []
    for cp, kind, sign, hedged in (("P", "short", -1, True), ("C", "short", -1, True)):
        for j in np.flatnonzero(used[cp] > 0) if kind == "short" else []:
            if cp == "P" and not put_band[j]:
                continue
            if cp == "C" and not call_band[j]:
                continue
            legs.append(W.Leg2(cp, int(j), sign, int(used[cp][j]), kind, hedged))
    for j in np.flatnonzero((used["P"] > 0) & tail_band):
        legs.append(W.Leg2("P", int(j), +1, int(used["P"][j]), "tail", False))
    # sigma^2 of the band (the qualifying strikes at one lot) and of all printed OTM strikes
    q1 = {cp: cap[cp] >= 1 for cp in "PC"}
    Kb, Qb, _ = W.otm_set(lad, i, F, q1["P"] & (K >= floor * F), q1["C"] & (K <= ceil * F))
    Ka, Qa, _ = W.otm_set(lad, i, F, W.printed(lad, i, "P"), W.printed(lad, i, "C"))
    vb = W.vL_vE(Kb, Qb, F, W.delta_I(Kb, floor * F, ceil * F))[0] - W.k0_correction(Kb, F) if len(Kb) >= 2 else np.nan
    va = W.vL_vE(Ka, Qa, F, W.delta_I(Ka))[0] - W.k0_correction(Ka, F) if len(Ka) >= 2 else np.nan
    info = {"F": F, "parity_ok": par_ok, "S": S, "tau": tau, "n_target_short": len(tp) + len(tc),
            "n_assigned_short": sum(1 for j in sp + sc if j >= 0), "n_p": n_p, "n_tail_target": len(tt),
            "n_tail_unassigned": unassigned, "sig2_band": vb / tau, "sig2_all": va / tau, "n_band_strikes": len(Kb),
            "n_all_strikes": len(Ka), "K_short_min": float(K[[l.j for l in legs if l.kind == "short"]].min()) if legs else np.nan,
            "K_tail_min": float(K[[l.j for l in legs if l.kind == "tail"]].min()) if any(l.kind == "tail" for l in legs) else np.nan}
    return legs, info


def run_member(base, lads, ct, h: int = 1, gate=None, floor=0.80, ceil=1.10, cm=0.01, offsets=None, records=None):
    acc = W.new_acc(len(base.sess))
    cnt: dict = {"cycles": 0, "flat": 0}
    for T, r in ct.iterrows():
        lad = lads[T]
        u = 0 if offsets is None else int(offsets[T])
        i_dec = int(r["i_dec"]) + u
        legs, info = build_strip(lad, i_dec, h, floor, ceil, cm)
        if gate is not None and not gate(T, info):
            cnt["flat"] += 1
            continue
        rec = {"T": T, **info}
        ok = W.sim_cycle2(base, lad, legs, i_dec + 1, acc, cnt, policy="drop", rec=rec, sigma0=float(r["sigma_atm"]))
        cnt["cycles"] += int(ok)
        cnt["tail_incomplete"] = cnt.get("tail_incomplete", 0) + int(info["n_tail_unassigned"] > 0 or
                                                                       any(f is None for l, f in zip(legs, rec["fills"]) if l.kind == "tail"))
        if records is not None:
            rec["n_legs"] = len(legs)
            rec["tail_lots_filled"] = sum(l.qty for l, f in zip(legs, rec["fills"]) if l.kind == "tail" and f is not None)
            rec["short_put_lots"] = sum(l.qty for l in legs if l.kind == "short" and l.cp == "P")
            records.append(rec)
    return acc, cnt


def nw(x, lags=2):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return V.nw_mean_t(x, lags) if len(x) > 3 else (float("nan"), float("nan"))


def main() -> None:
    base, lads, extra = W.load_all2()
    ct = F5.cycle_table(base, lads)
    idx = F5.sample_index(base, ct)
    P = print
    P("# F3-000006 Phase 2 output — K0..K9 (rules d9fbb5f on card 3f0dc30)\n")
    P(f"Store.as_of stand-in, main-checkout canonical store `{V.STORE_ROOT}` (snapshot `{V.SNAPSHOT[:12]}…`), as-of "
      f"{V.CUTOFF}. UNVALIDATED (CLAUDE.md rule 6): not the engine, not a trial, no ledger slot. Sample: {len(ct)} cycles, "
      f"E_1 {ct['E'].min().date()} .. last SET {ct['T'].max().date()}, {len(idx)} sessions. Fills at each contract's "
      f"first row open on/after E_k (engine daily-row rule); costs = costs-1.1.0 SPXO incl. sqrt impact (key {PROXY}).\n")
    P("Data notes: " + "; ".join(base.notes) + "\n")
    members = {
        "G0 strip h=1": dict(h=1),
        "G1 strip h=2": dict(h=2),
        "G2 G0 gated sig2_band-HAR4>0": dict(h=1, gate=lambda T, info: info["sig2_band"] - ct.loc[T, "har_fc"] > 0),
    }
    accs, cnts, recs = {}, {}, {}
    for name, kw in members.items():
        rec: list = []
        accs[name], cnts[name] = run_member(base, lads, ct, records=rec, **kw)
        recs[name] = pd.DataFrame(rec).set_index("T")
    g0 = list(members)[0]
    R0 = recs[g0]
    ct = ct.join(R0[["F", "parity_ok", "sig2_band", "sig2_all", "n_target_short", "n_assigned_short", "n_p",
                     "n_tail_unassigned", "n_band_strikes", "n_all_strikes"]])
    # ------------------------------------------------------------------ K0
    P("## K0 data lines (STOP per member if any fails)\n")
    cov = ct["n_assigned_short"] / ct["n_target_short"]
    cap_ratio = ct["sig2_band"] / ct["sig2_all"]
    vix2 = (ct["vix"] / 100.0) ** 2
    rep = {"full": nw(vix2 - ct["rv_cycle"]), "ex2020-03": nw((vix2 - ct["rv_cycle"])[ct.index != EX]),
           "2022-25": nw((vix2 - ct["rv_cycle"])[ct["D"] >= "2022-01-03"])}
    targets = {"full": 1.03, "ex2020-03": 4.00, "2022-25": 2.13}
    rep_ok = all(abs(rep[k][1] - targets[k]) <= 0.05 for k in targets)
    corr_all = float(np.corrcoef(ct["sig2_all"], vix2)[0, 1])
    blocked = {}
    P("| line | member | value | STOP if | status |\n|---|---|---|---|---|")
    for name in members:
        c_ = cnts[name]
        canc = c_.get("cancel_short", 0) / max(1, c_.get("orders_short", 0))
        n_cyc = max(1, c_["cycles"])
        tail_inc = c_.get("tail_incomplete", 0) / n_cyc
        fs = c_.get("flag_short", 0) / max(1, c_.get("legdays_short", 0)); ft = c_.get("flag_tail", 0) / max(1, c_.get("legdays_tail", 0))
        ka = (cov.median() >= 0.80) and ((cov < 0.60).mean() <= 0.10)
        kb = canc <= 0.05 and tail_inc <= 0.10
        kc = fs <= 0.10 and ft <= 0.30
        kd = cap_ratio.median() >= 0.60
        ke = corr_all >= 0.90 and rep_ok
        kf = int(ct["set"].isna().sum()) <= 2
        blocked[name] = not (ka and kb and kc and kd and ke and kf)
        P(f"| K0-a coverage | {name[:2]} | median {cov.median():.3f}, share < 0.60 {(cov < 0.60).mean():.3f} | < 0.80 / > 10 % | {'ok' if ka else 'STOP'} |")
        P(f"| K0-b fills | {name[:2]} | short orders cancelled {canc:.4f} ({c_.get('cancel_short', 0)}/{c_.get('orders_short', 0)}); tail incomplete in {tail_inc:.3f} of cycles; fills that waited past E {c_.get('fill_wait', 0)} of {c_.get('fills_opt', 0)} | > 5 % / > 10 % | {'ok' if kb else 'STOP'} |")
        P(f"| K0-c marks | {name[:2]} | carried short {fs:.4f}, tail {ft:.4f} | > 10 % / > 30 % | {'ok' if kc else 'STOP'} |")
    P(f"| K0-d capture | all | median sig2_band/sig2_all {cap_ratio.median():.3f} (p10 {cap_ratio.quantile(0.1):.3f}, min {cap_ratio.min():.3f}); "
      f"median sig2_band/VIX^2 {(ct['sig2_band'] / vix2).median():.3f}, sig2_all/VIX^2 {(ct['sig2_all'] / vix2).median():.3f} | < 0.60 | {'ok' if kd else 'STOP'} |")
    P(f"| K0-e recon / reproduction | all | corr(sig2_all, VIX^2) {corr_all:.3f}; VIX^2 - RV(E,T] t: full {rep['full'][1]:.2f}, ex-2020-03 "
      f"{rep['ex2020-03'][1]:.2f}, 2022-25 {rep['2022-25'][1]:.2f} (debate 5 R4: 1.03 / 4.00 / 2.13) | corr < 0.90 or |dt| > 0.05 | {'ok' if (corr_all >= 0.9 and rep_ok) else 'STOP'} |")
    P(f"| K0-f SET | all | cycles without SPX.SET {int(ct['set'].isna().sum())} | > 2 | {'ok' if kf else 'STOP'} |")
    P(f"| K0-g causality | all | strikes/F/sigma/ADV from rows dated <= D_k (adv_incl at D_k); fills on rows >= E_k (asserted below); hedge IVs from rows < t; "
      f"rows dated >= T dropped {sum(l.stats['rows_on_or_after_T'] for l in lads.values())}; rows on non-sessions {sum(l.stats['rows_not_session'] for l in lads.values())}; "
      f"zero-volume rows {sum(l.stats['rows_zero_vol'] for l in lads.values())}; parity forward found on {int(ct['parity_ok'].sum())}/{len(ct)} decision days | any | ok (asserted) |\n")
    for name in members:
        R = recs[name]
        assert all(f is None or f >= int(ct.loc[T, 'i_dec']) + 1 for T, r in R.iterrows() for f in r["fills"]), "fill before E_k"
    # ------------------------------------------------------------------ K1
    pb = ct["sig2_band"] - ct["rv_cycle"]
    pa = ct["sigma_atm"] ** 2 - ct["rv_cycle"]
    m22 = ct["D"] >= "2022-01-03"; mex = ct.index != EX
    k1 = {"band": {"full": nw(pb), "2022": nw(pb[m22]), "ex": nw(pb[mex])},
          "atm": {"full": nw(pa), "2022": nw(pa[m22]), "ex": nw(pa[mex])},
          "all": {"full": nw(ct["sig2_all"] - ct["rv_cycle"]), "2022": nw((ct["sig2_all"] - ct["rv_cycle"])[m22]),
                  "ex": nw((ct["sig2_all"] - ct["rv_cycle"])[mex])}}
    # close-to-close RV over (E, T] (the hedge's frequency): E close -> ... -> last session close -> SET
    rvcc = []
    for T, r in ct.iterrows():
        s = base.S.loc[r["E"]:T].iloc[:-1] if T in base.S.index else base.S.loc[r["E"]:T]
        px = np.r_[s.to_numpy(), r["set"]]
        lr = np.diff(np.log(px))
        rvcc.append(252.0 * float(np.mean(lr ** 2)))
    ct["rv_cc"] = rvcc
    pcc = ct["sig2_band"] - ct["rv_cc"]
    k1_pass = (k1["band"]["2022"][0] > 0 and k1["band"]["2022"][1] >= 2 and k1["band"]["ex"][0] > 0 and k1["band"]["ex"][1] >= 2
               and k1["band"]["full"][0] > 0)
    atm_void = (k1["atm"]["2022"][1] >= 2) or (k1["atm"]["ex"][1] >= 2)
    k1_pass = k1_pass and not atm_void
    diff = pb - pa
    xv = ct["rv_cycle"] / ct["sig2_band"] - 1
    P("## K1 mechanism: band strip premium on the book's own strikes (annualised variance per cycle)\n")
    P("| object | 2020-25 mean (t) | 2022-25 mean (t) | ex-2020-03 mean (t) |\n|---|---|---|---|")
    for lab, key in (("sig2_band - RV(E,T]  (K1 line)", "band"), ("sig2_all - RV(E,T]  (all printed strikes)", "all"),
                     ("sigma_ATM^2 - RV(E,T]  (ATM control)", "atm")):
        o = k1[key]
        P(f"| {lab} | {o['full'][0]:.4f} ({o['full'][1]:.2f}) | {o['2022'][0]:.4f} ({o['2022'][1]:.2f}) | {o['ex'][0]:.4f} ({o['ex'][1]:.2f}) |")
    P(f"| VIX^2 - RV(E,T]  (debate-5 diagnostic, reproduced) | {rep['full'][0]:.4f} ({rep['full'][1]:.2f}) | {rep['2022-25'][0]:.4f} ({rep['2022-25'][1]:.2f}) | {rep['ex2020-03'][0]:.4f} ({rep['ex2020-03'][1]:.2f}) |")
    P(f"| sig2_band - RV_close-to-close (reported) | {nw(pcc)[0]:.4f} ({nw(pcc)[1]:.2f}) | {nw(pcc[m22])[0]:.4f} ({nw(pcc[m22])[1]:.2f}) | {nw(pcc[mex])[0]:.4f} ({nw(pcc[mex])[1]:.2f}) |")
    P(f"| pi_band - pi_ATM (wing minus ATM, reported) | {nw(diff)[0]:.4f} ({nw(diff)[1]:.2f}) | {nw(diff[m22])[0]:.4f} ({nw(diff[m22])[1]:.2f}) | {nw(diff[mex])[0]:.4f} ({nw(diff[mex])[1]:.2f}) |\n")
    P(f"Share pi_band > 0: {(pb > 0).mean():.2f}; median xv = RV/sig2_band - 1: {xv.median():.3f} (KNS median -0.368); mean ln(RV/sig2_band) "
      f"{np.log(ct['rv_cycle'] / ct['sig2_band']).mean():.3f} (Carr-Wu -0.594). ATM control reaches t >= 2: {atm_void}. "
      f"**K1 {'pass' if k1_pass else 'KILL'}** (band t >= 2 on 2022-25 and ex-2020-03, full mean > 0, ATM control < 2).\n")
    # ------------------------------------------------------------------ K7
    rng = np.random.default_rng(0)
    k7 = []
    for k in range(200):
        fl = float(rng.uniform(0.75, 0.88)); ce = float(rng.uniform(1.04, 1.15)); cm = float(rng.uniform(0.0075, 0.015))
        offs = {T: int(rng.integers(0, 5)) for T in ct.index}
        a, c_ = run_member(base, lads, ct, h=1, floor=fl, ceil=ce, cm=cm, offsets=offs)
        k7.append({"draw": k, "floor": fl, "ceil": ce, "cm": cm, "sr_1x": V.sharpe(F5.series(base, a, idx, PROXY).to_numpy())})
    k7 = pd.DataFrame(k7)
    k7_sr = k7["sr_1x"].to_numpy()
    P("## K7 control: 200 draws (seed 0): entry offset U{0..4} per cycle, floor U[0.75,0.88], ceiling U[1.04,1.15], step U[0.75,1.5] %/F, h = 1, 1x\n")
    P(f"net SR quantiles 5/25/50/75/95 %: {np.round(np.quantile(k7_sr, [0.05, 0.25, 0.5, 0.75, 0.95]), 3).tolist()}; share > 0 {np.mean(k7_sr > 0):.3f}; "
      f"corr(SR, floor) {np.corrcoef(k7['sr_1x'], k7['floor'])[0, 1]:.2f}, corr(SR, ceiling) {np.corrcoef(k7['sr_1x'], k7['ceil'])[0, 1]:.2f}, "
      f"corr(SR, step) {np.corrcoef(k7['sr_1x'], k7['cm'])[0, 1]:.2f}\n")
    # ------------------------------------------------------------------ K2..K9 per member
    results = {}
    verdicts = {}
    for name in members:
        o = F5.lines(base, accs[name], cnts[name], idx, PROXY, k7_sr, N=3, label=name)
        c_ = cnts[name]
        ny = len(idx) / 252.0
        o["opt_sides_yr"] = float(accs[name]["opt_sides"][idx].sum() / ny); o["es_sides_yr"] = float(accs[name]["es_sides"][idx].sum() / ny)
        o["cap_share"] = c_.get("cap_violation", 0) / max(1, c_.get("fills_opt", 0))
        o["K9_flag"] = o["opt_sides_yr"] > 900 or o["es_sides_yr"] > 700
        o["K9"] = o["cap_share"] <= 0.01
        results[name] = o
        order = [("K1", k1_pass)] + [(k, bool(o.get(k))) for k in ("K2", "K3", "K4", "K5", "K6", "K7", "K8", "K9")]
        first = next((k for k, v in order if not v), None)
        verdicts[name] = first
        P(f"## {name} — lines (engine 1x line {PROXY} unless stated)\n")
        P("| rule | measured | KILL unless | status |\n|---|---|---|---|")
        P(f"| K1 premium | see K1 | band t>=2 on 2022-25 and ex-2020-03; ATM control < 2 | {'pass' if k1_pass else 'KILL'} |")
        for line in F5.fmt_line(o)[:-1]:
            P(line)
        P(f"| K9 turnover / ADV | option sides/yr {o['opt_sides_yr']:.0f}, ES sides/yr {o['es_sides_yr']:.0f}; fills over floor(0.10 ADV) "
          f"{c_.get('cap_violation', 0)} of {c_.get('fills_opt', 0)} ({o['cap_share']:.4f}); lot 1 per target | REVISE-flag > 900 / > 700; KILL > 1 % | "
          f"{'pass' if o['K9'] else 'KILL'}{' (REVISE flag)' if o['K9_flag'] else ''} |")
        P(f"\nFirst failing rule: **{first or 'none'}**{(' -> cause ' + KILL_CAUSE[first]) if first else ''}. Counts: "
          f"{ {k: v for k, v in c_.items()} }\n")
        for alt in ("B",):
            P(f"Impact-free proxy B (reported): net SR 0x/1x/2x/3x "
              + " / ".join(f"{V.sharpe(F5.series(base, accs[name], idx, alt, m).to_numpy()):.3f}" for m in (0, 1, 2, 3))
              + f"; option+ES cost 1x {(accs[name]['c' + alt] + accs[name]['ces'])[idx].sum():,.0f} USD (engine line {(accs[name]['cBi'] + accs[name]['ces'])[idx].sum():,.0f})\n")
        cs = {m_: F5.cycle_sr(base, accs[name], idx, PROXY, ct, m_) for m_ in (0.0, 1.0, 2.0, 3.0)}
        P(f"Diagnostic (labelled, mark-free): SR on {cs[1.0][2]} cycle totals at 0x/1x/2x/3x " + " / ".join(f"{v[0]:.3f}" for v in cs.values())
          + f"; NW(2) t of the mean cycle P&L at 1x {cs[1.0][1]:.2f}\n")
        P("Stress windows (K8; P&L at 10 % vol scaling, tail and ES legs in USD):\n")
        P(V.fmt(pd.DataFrame(o["stress"]).T.rename_axis("window")) + "\n")
    # ------------------------------------------------------------------ attribution, years, era, cycle table
    P("## Attribution, 1x engine line (USD over the sample)\n")
    att = {}
    for name in members:
        a = accs[name]
        att[name] = {"short strip": a["g_short"][idx].sum(), "tail strip": a["g_put"][idx].sum(), "ES hedge": a["g_es"][idx].sum(),
                     "option costs main": -(a["cBi"] - a["cBi_put"])[idx].sum(), "option costs tail": -a["cBi_put"][idx].sum(),
                     "ES costs": -a["ces"][idx].sum(), "net": F5.series(base, a, idx, PROXY).sum()}
    P(V.fmt(pd.DataFrame(att).rename_axis("component"), "{:,.0f}") + "\n")
    P("## Year table (net USD, 1x engine line) and era SR\n")
    yt = pd.DataFrame({n: F5.series(base, accs[n], idx, PROXY).groupby(base.sess[idx].year).sum() for n in members}).rename_axis("year")
    P(V.fmt(yt, "{:,.0f}") + "\n")
    era = {}
    for n in members:
        s = F5.series(base, accs[n], idx, PROXY)
        era[n] = {"2020-21 SR": V.sharpe(s.loc[:"2021-12-31"].to_numpy()), "2022-25 SR": V.sharpe(s.loc["2022-01-03":].to_numpy()),
                  "ex 2020-02-19..04-03 SR": V.sharpe(s.drop(s.loc["2020-02-19":"2020-04-03"].index).to_numpy())}
    P(V.fmt(pd.DataFrame(era).T.rename_axis("member")) + "\n")
    tab = ct[["D", "E", "F", "vix", "sigma_atm", "sig2_band", "sig2_all", "rv_cycle", "n_assigned_short", "n_target_short", "n_p", "n_tail_unassigned"]].copy()
    tab["credit"] = R0["credit"]; tab["short"] = R0["short"]; tab["tail"] = R0["tail"]; tab["es"] = R0["es"]
    tab["cost"] = R0["cost_opt"] + R0["cost_tail"] + R0["cost_es"]
    tab["net"] = tab["short"] + tab["tail"] + tab["es"] - tab["cost"]
    tab["D"] = tab["D"].dt.date; tab["E"] = tab["E"].dt.date
    tab.index = tab.index.date; tab.index.name = "T"
    P("## G0 cycle table (USD; variances annualised; credit = option premium received at the fill opens, net of the tail strip)\n")
    P(V.fmt(tab, "{:.4f}") + "\n")
    # verdict
    if all(blocked.values()):
        verdict = "STOP (K0 data line failed for every member): BLOCKED"
    elif not blocked[g0] and verdicts[g0] is None:
        verdict = "SUBMIT-plan (G0 passes K1-K9)"
    elif any((not blocked[n]) and verdicts[n] is None for n in list(members)[1:]):
        verdict = "REVISE to " + ", ".join(n for n in list(members)[1:] if (not blocked[n]) and verdicts[n] is None)
    else:
        first = verdicts[g0]
        verdict = (f"KILL — first failing rule of G0: {first} ({KILL_CAUSE.get(first, '?')}); "
                   + "; ".join(f"{n[:2]}: {'BLOCKED (K0) ' if blocked[n] else ''}first fail {verdicts[n]}" for n in list(members)[1:]))
    P(f"## Mechanical verdict (rule table of d9fbb5f)\n\n**{verdict}**\n")
    P(f"peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.2f} GB")
    pd.to_pickle({"ct": ct, "accs": accs, "cnts": cnts, "recs": recs, "k7": k7, "results": results, "idx": idx, "blocked": blocked,
                  "verdicts": verdicts, "k1_pass": k1_pass}, W.SCRATCH / "f3_000006_results.pkl")


if __name__ == "__main__":
    main()
