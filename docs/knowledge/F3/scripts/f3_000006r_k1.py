"""F3-PANEL-006 debate A (F3-000006r), R3 step 1 of the Critic's order (rules 59e9b9f on card d286e63): K0-a/d/e/f/h and
K1 from ``Store.as_of`` only (no engine), plus the order lists the engine strategy submits (written to the scratchpad).

K1 is first computed on the stand-in's prediction of the engine's sales (G0 short legs whose E_k open sample has bid > 0);
``f3_000006r_book.py`` recomputes it on the engine's actual fills (that version decides). UNVALIDATED (CLAUDE.md rule 6).
Run: ``uv run python docs/knowledge/F3/scripts/f3_000006r_k1.py > docs/knowledge/F3/scripts/f3_000006r_k1_out.md``.
"""
from __future__ import annotations

import pickle
import resource
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quote_lib as Q  # noqa: E402  (sets the cache env before the libs below are imported)
import vrp_options_lib as V  # noqa: E402
import wing_lib as W  # noqa: E402
import f3_000005_vrp as F5  # noqa: E402
import f3_000006_strip as S6  # noqa: E402

EX = pd.Timestamp("2020-03-20")
OUT_PKL = W.SCRATCH / "f3_000006r_decisions.pkl"


def nw(x, lags=2):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return V.nw_mean_t(x, lags) if len(x) > 3 else (float("nan"), float("nan"))


def line(x: pd.Series, m22, mex) -> dict:
    return {"full": nw(x), "2022": nw(x[m22]), "ex": nw(x[mex])}


def fmt3(d: dict) -> str:
    return " | ".join(f"{d[k][0]:.4f} ({d[k][1]:.2f})" for k in ("full", "2022", "ex"))


def main() -> None:
    P = print
    base, lads, extra = W.load_all2()
    ct = F5.cycle_table(base, lads)
    st = V.Store(V.STORE_ROOT)
    assert Q.SNAPSHOT in st.snapshots(), "snapshot c596a2d136de not in the store registry"
    m22 = (ct["D"] >= "2022-01-03").to_numpy(); mex = (ct.index != EX)
    rows, dec = [], {}
    for T, r in ct.iterrows():
        D, E, lad = r["D"], r["E"], lads[T]
        i_dec = int(r["i_dec"])
        # K0-e: the debate-6 band object at the D_k TRADE closes (must reproduce debate 6 K1)
        _, info_old = S6.build_strip(lad, i_dec, 1)
        cq = Q.cycle_quotes(st, base.ids_by_exp[T], D, E, T)
        S_D = float(lad.S[i_dec])
        out = {"T": T, "D": D, "E": E, "sig2_band_trade": info_old["sig2_band"], "rv": r["rv_cycle"], "vix": r["vix"],
               "har_fc": r["har_fc"], "set": r["set"],
               "n_q_Dclose": cq.n_rows[("D_close", "P")] + cq.n_rows[("D_close", "C")],
               "n_q_Eopen": cq.n_rows[("E_open", "P")] + cq.n_rows[("E_open", "C")]}
        legs = {}
        for h in (1, 2):
            lg, info = Q.build_strip_q(cq, lad, i_dec, S_D, h=h)
            legs[h] = lg
            if h == 1:
                out.update({k: v for k, v in info.items() if not k.startswith("adv")})
                F = info["F_D"]
                advP = info["advP"]
            else:
                out["n_tail_unassigned_h2"] = info["n_tail_unassigned"]
        # sigma_ATM at the D close mids (ATM control)
        s_atm, K_atm = Q.sigma_atm_q(cq, "D_close", S_D, out["tau_D"])
        out["sigma_atm_q"] = s_atm; out["K_atm_q"] = K_atm
        # predicted sales: G0 short legs with an E_k open bid > 0
        Kidx = pd.Index(cq.K)
        sold = [l for l in legs[1] if l.kind == "short" and Q.has_bid(cq, "E_open", l.cp)[Kidx.get_loc(l.K)]]
        out["n_short_legs"] = sum(1 for l in legs[1] if l.kind == "short")
        out["n_short_lots"] = sum(l.qty for l in legs[1] if l.kind == "short")
        out["n_sold_legs_pred"] = len(sold)
        F_E, par_E = Q.parity_forward_q(cq, "E_open", F)
        tauE = Q.tau_e(E, T)
        Ks = np.array(sorted({l.K for l in sold}))
        out["F_E"] = F_E; out["parity_ok_E"] = par_E; out["tau_E"] = tauE
        out["sig2_sold_pred"] = Q.kns_var(Ks, Q.otm_prices(cq, "E_open", F_E, Ks), F_E, tauE, 0.80 * F_E, 1.10 * F_E)
        # labelled diagnostic: the sub-0.80 F share of the all-strike integral, and the part that is sellable at E_k
        K = cq.K
        allK = np.r_[K[Q.has_bid(cq, "D_close", "P") & (K <= F)], K[Q.has_bid(cq, "D_close", "C") & (K > F)]]
        allK = np.sort(allK)
        Qa = Q.otm_prices(cq, "D_close", F, allK)
        okq = np.isfinite(Qa)
        allK, Qa = allK[okq], Qa[okq]
        contrib = 2.0 * Qa / allK ** 2 * Q.delta_I(allK)
        sub = allK < 0.80 * F
        jj = Kidx.get_indexer(allK)
        sellable = sub & Q.has_bid(cq, "E_open", "P")[jj] & (np.nan_to_num(advP[jj]) >= 10)
        tot = contrib.sum()
        out["share_sub"] = float(contrib[sub].sum() / tot) if tot > 0 else np.nan
        out["share_sub_sellable"] = float(contrib[sellable].sum() / tot) if tot > 0 else np.nan
        out["n_sub_bid"] = int(sub.sum()); out["n_sub_sellable"] = int(sellable.sum())
        rows.append(out)
        dec[T] = {"D": D, "E": E, "F_D": F, "legs_h1": legs[1], "legs_h2": legs[2], "sig2_band_D": out["sig2_band_D"],
                  "har_fc": r["har_fc"], "sigma_atm_q": s_atm}
    R = pd.DataFrame(rows).set_index("T")
    # RV close-to-close (debate 6 verbatim): E close -> ... -> last session close -> SET
    rvcc = []
    for T, r in R.iterrows():
        s = base.S.loc[r["E"]:T].iloc[:-1] if T in base.S.index else base.S.loc[r["E"]:T]
        px = np.r_[s.to_numpy(), r["set"]]
        rvcc.append(252.0 * float(np.mean(np.diff(np.log(px)) ** 2)))
    R["rv_cc"] = rvcc
    OUT_PKL.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PKL.open("wb") as fh:
        pickle.dump({"dec": dec, "R": R}, fh)

    P("# F3-000006r R3 step 1 — K0 (stand-in) and K1 from quotes (rules 59e9b9f on card d286e63)\n")
    P(f"`Store.as_of` only, main-checkout store `{V.STORE_ROOT}`, snapshot `{Q.SNAPSHOT[:12]}…`, every read as-of <= "
      f"2025-06-30 23:59:59 UTC; quotes from `options_quotes_marks` (D_k close sample, E_k open sample). UNVALIDATED "
      f"(CLAUDE.md rule 6). {len(R)} cycles, D_1 {R['D'].min().date()} .. T {R.index.max().date()}. Data notes: "
      + "; ".join(base.notes) + "\n")
    # K0
    vix2 = (R["vix"] / 100.0) ** 2
    rep = line(vix2 - R["rv"], m22, mex)
    old = line(R["sig2_band_trade"] - R["rv"], m22, mex)
    tgt_rep = {"full": 1.03, "2022": 2.13, "ex": 4.00}; tgt_old = {"full": 0.29, "2022": 1.35, "ex": 3.39}
    rep_ok = all(abs(rep[k][1] - tgt_rep[k]) <= 0.05 for k in tgt_rep)
    old_ok = all(abs(old[k][1] - tgt_old[k]) <= 0.05 for k in tgt_old)
    corr_all = float(np.corrcoef(R["sig2_all_D"], vix2)[0, 1])
    cov = R["n_assigned_short"] / R["n_target_short"]
    cap = R["sig2_band_D"] / R["sig2_all_D"]
    qmiss = int(((R["n_q_Dclose"] == 0) | (R["n_q_Eopen"] == 0)).sum())
    P("## K0 (stand-in lines; K0-b/c/p and the b12 check come from the engine runs)\n")
    P("| line | value | STOP if | status |\n|---|---|---|---|")
    P(f"| K0-a coverage (G0) | median {cov.median():.3f}, share of cycles < 0.60 {(cov < 0.60).mean():.3f} | < 0.80 / > 10 % | {'ok' if cov.median() >= 0.8 and (cov < 0.6).mean() <= 0.1 else 'STOP'} |")
    P(f"| K0-d capture | median sig2_band,D / sig2_all,D {cap.median():.3f} (p10 {cap.quantile(0.1):.3f}, min {cap.min():.3f}); sig2_all,D / VIX^2 median {(R['sig2_all_D'] / vix2).median():.3f} | < 0.60 | {'ok' if cap.median() >= 0.6 else 'STOP'} |")
    P(f"| K0-e recon | corr(sig2_all,D, VIX^2) {corr_all:.3f} | < 0.90 | {'ok' if corr_all >= 0.9 else 'STOP'} |")
    P(f"| K0-e reproduction 1 | VIX^2 - RV(E,T] t full / 2022-25 / ex-2020-03 = {rep['full'][1]:.2f} / {rep['2022'][1]:.2f} / {rep['ex'][1]:.2f} (debate 5: 1.03 / 2.13 / 4.00) | abs dt > 0.05 | {'ok' if rep_ok else 'STOP'} |")
    P(f"| K0-e reproduction 2 | debate-6 band at D_k trade closes - RV(E,T] t = {old['full'][1]:.2f} / {old['2022'][1]:.2f} / {old['ex'][1]:.2f} (debate 6: 0.29 / 1.35 / 3.39) | abs dt > 0.05 | {'ok' if old_ok else 'STOP'} |")
    P(f"| K0-f SET | cycles without SPX.SET {int(R['set'].isna().sum())} | > 2 | {'ok' if R['set'].notna().sum() >= len(R) - 2 else 'STOP'} |")
    P(f"| K0-g causality | D close samples asserted available <= D+1 00:00:01 UTC; reads as-of E 16:20 ET <= cutoff; ADV from rows dated <= D_k | any | ok (asserted) |")
    P(f"| K0-h quote coverage | cycles with no D_k close or no E_k open quote row for T_k: {qmiss} | > 0 | {'ok' if qmiss == 0 else 'STOP'} |")
    P(f"| info | parity forward from quote mids found on D_k {int(R['parity_ok_D'].sum())}/{len(R)}, on E_k {int(R['parity_ok_E'].sum())}/{len(R)}; "
      f"short targets {int(R['n_target_short'].sum())}, assigned {int(R['n_assigned_short'].sum())}; short legs {int(R['n_short_legs'].sum())} "
      f"({int(R['n_short_lots'].sum())} lots), predicted sold (E open bid > 0) {int(R['n_sold_legs_pred'].sum())}; tail lots unassigned h=1 "
      f"{int(R['n_tail_unassigned'].sum())} in {int((R['n_tail_unassigned'] > 0).sum())} cycles, h=2 {int(R['n_tail_unassigned_h2'].sum())} in {int((R['n_tail_unassigned_h2'] > 0).sum())} cycles | | |\n")
    # K1
    L = {
        "sig2_sold(E open mids) - RV(E,T]  [K1 (1)]": R["sig2_sold_pred"] - R["rv"],
        "sig2_sold(E open mids) - RV_cc(E,T]  [K1 (2)]": R["sig2_sold_pred"] - R["rv_cc"],
        "sig2_band,D(D close mids) - RV(E,T]  [K1 (3)]": R["sig2_band_D"] - R["rv"],
        "sigma_ATM,D^2(D close mids) - RV(E,T]  [ATM control]": R["sigma_atm_q"] ** 2 - R["rv"],
        "sig2_band,D - RV_cc (reported)": R["sig2_band_D"] - R["rv_cc"],
        "sig2_all,D(all bid>0 OTM) - RV(E,T] (reported)": R["sig2_all_D"] - R["rv"],
        "sig2_all,D - RV_cc (reported)": R["sig2_all_D"] - R["rv_cc"],
        "debate-6 band (trade closes) - RV_cc (reported)": R["sig2_band_trade"] - R["rv_cc"],
        "sig2_band,D(mids) - sig2_band(trade closes) (reported)": R["sig2_band_D"] - R["sig2_band_trade"],
    }
    res = {k: line(v, m22, mex) for k, v in L.items()}
    P("## K1 — premium on the book's own strikes at quote prices (annualised variance per cycle; NW(2) mean (t))\n")
    P("Stand-in prediction of the sales: the G0 short legs whose E_k open sample has bid > 0. The engine-fill version "
      "(`f3_000006r_book_out.md`) decides.\n")
    P("| object | 2020-25 mean (t) | 2022-25 mean (t) | ex-2020-03 mean (t) |\n|---|---|---|---|")
    for k, v in res.items():
        P(f"| {k} | {fmt3(v)} |")

    def passes(d):
        return d["2022"][0] > 0 and d["2022"][1] >= 2 and d["ex"][0] > 0 and d["ex"][1] >= 2 and d["full"][0] > 0
    keys = list(res)
    k1 = passes(res[keys[0]]) and passes(res[keys[1]]) and passes(res[keys[2]])
    atm_void = res[keys[3]]["2022"][1] >= 2 or res[keys[3]]["ex"][1] >= 2
    P(f"\nK1 (stand-in sales): (1) {'pass' if passes(res[keys[0]]) else 'FAIL'}, (2) {'pass' if passes(res[keys[1]]) else 'FAIL'}, "
      f"(3) {'pass' if passes(res[keys[2]]) else 'FAIL'}; ATM control {'VOID (t >= 2)' if atm_void else 'ok (< 2)'} -> "
      f"**K1 {'PASS' if (k1 and not atm_void) else 'KILL'}** (stand-in).\n")
    xv = R["rv"] / R["sig2_band_D"] - 1
    P(f"Reported: share pi_band,D > 0 {(L[keys[2]] > 0).mean():.2f}; median xv = RV/sig2_band,D - 1 {xv.median():.3f}; "
      f"median sig2_sold / sig2_band,D {(R['sig2_sold_pred'] / R['sig2_band_D']).median():.3f}; median (sig2_band,D mids / trade closes) "
      f"{(R['sig2_band_D'] / R['sig2_band_trade']).median():.3f}.\n")
    P("## Labelled diagnostic (pre-declared in R2): is the sub-0.80 F premium sellable?\n")
    P(f"Share of the all-strike (bid > 0) integral sig2_all,D carried by OTM puts below 0.80 F_D: median "
      f"{R['share_sub'].median():.3f} (2022-25 {R.loc[m22, 'share_sub'].median():.3f}); of which sellable at E_k (open bid > 0 and "
      f"ADV >= 10): median {R['share_sub_sellable'].median():.3f} (2022-25 {R.loc[m22, 'share_sub_sellable'].median():.3f}); "
      f"strikes per cycle below 0.80 F with a D_k bid: median {R['n_sub_bid'].median():.0f}, sellable {R['n_sub_sellable'].median():.0f}.\n")
    P("## Per cycle\n")
    cols = ["D", "E", "F_D", "F_E", "n_short_legs", "n_sold_legs_pred", "n_p", "n_tail_unassigned", "sig2_band_trade",
            "sig2_band_D", "sig2_sold_pred", "sig2_all_D", "rv", "rv_cc", "share_sub", "share_sub_sellable"]
    T_ = R[cols].copy()
    T_["D"] = T_["D"].dt.date; T_["E"] = T_["E"].dt.date
    P(V.fmt(T_.reset_index().assign(T=lambda d: d["T"].dt.date), "{:.4f}"))
    P(f"\nPeak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.2f} GB.")


if __name__ == "__main__":
    main()
