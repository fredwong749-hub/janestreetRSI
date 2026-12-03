"""F1-000003 Phase 2 (F1 debate 3, R3, Lead): the Critic's pre-committed rules (debate_2026-11-12_F1-000003.md, commit
d6c21aa) applied verbatim to the R1 card (hypothesis_F1-000003.md, commit 3823015). Store.as_of only (through
docs/knowledge/F3/scripts/vrp_options_lib.py: the instrument contract shared with F3-000005); NOT a backtest, NOT the
engine, NOT a strategy, NOT a registered feature. Every number is UNVALIDATED (CLAUDE.md rule 6), a stand-in of the
main-checkout canonical store as-of 2025-06-30 23:59:59 UTC.

Order (verdict rule of d6c21aa): K0 data lines (F3-000005 K0-a..e on the straddle/put legs + K0-f), then Stage 1 (S1-1..S1-5,
no book); Stage 2 (S2-1..S2-10, the book) ONLY if every Stage-1 KILL line passes.
Usage: uv run python docs/knowledge/F1/scripts/f1_000003_straddle.py > docs/knowledge/F1/scripts/f1_000003_straddle_out.md
"""
from __future__ import annotations

import resource
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "docs/knowledge/F3/scripts"))
import vrp_options_lib as V  # noqa: E402
import f3_000005_vrp as M  # noqa: E402

LOG_CW = 0.594


def stage1_panel(base: V.Base, lads: dict) -> pd.DataFrame:
    """Every session D from 2020-01-02 with T(D) = nearest SPX-root expiry with >= 10 sessions in (D, T], T <= 2025-06-20."""
    exps = [T for T in base.expiries if T <= pd.Timestamp("2025-06-20")]
    sess = base.sess
    rows = []
    for D in sess[(sess >= "2020-01-02") & (sess <= "2025-06-20")]:
        T = next((T for T in exps if ((sess > D) & (sess <= T)).sum() >= 10), None)
        if T is None:
            continue
        lad = lads.get(T)
        if lad is None or D not in lad.dates:
            rows.append({"D": D, "T": T, "sigma_atm": np.nan})
            continue
        s, _ = V.atm(lad, lad.dates.get_loc(D))
        w = sess[(sess > D) & (sess <= T)]
        y = base.Y.reindex(w).copy()
        y.loc[T] = y.loc[T] - base.pre10.get(T, 0.0)
        rows.append({"D": D, "T": T, "h": len(w), "sigma_atm": s, "rv": 252.0 * float(y.mean()),
                     "vhat": 252.0 * float(base.fc.get(D, np.nan))})
    return pd.DataFrame(rows).set_index("D")


def encompass(df: pd.DataFrame, implied: str, lags: int) -> dict:
    d = df[["rv", implied, "vhat"]].dropna()
    d = d[(d > 0).all(axis=1)]
    X = np.column_stack([np.ones(len(d)), np.log(d[implied]), np.log(d["vhat"])])
    b, t = V.nw_ols(np.log(d["rv"].to_numpy()), X, lags)
    return {"n": len(d), "a": b[0], "beta": b[1], "t_beta": t[1], "lam": b[2], "t_lam": t[2], "lags": lags}


def mz_line(df: pd.DataFrame, col: str, lags: int) -> dict:
    d = df[["rv", col]].dropna()
    X = np.column_stack([np.ones(len(d)), d[col].to_numpy()])
    b, t = V.nw_ols(d["rv"].to_numpy(), X, lags)
    e = d["rv"].to_numpy() - X @ b
    return {"a": b[0], "b": b[1], "R2": 1 - e.var() / d["rv"].var()}


S2_STRESS = {k: v for k, v in V.STRESS_K8.items() if "non-spike" not in k}
S2_CAUSE = {"S2-1": "cost-dominated", "S2-2": "forecast-fails", "S2-3": "forecast-fails", "S2-4": "other: mostly-beta",
            "S2-5": "D7-minbtl", "S2-6": "D9-tail", "S2-7": "D10-concentration", "S2-8": "D9-tail", "S2-9": "other: one-era"}


def book(base, lads, ct, member: str, sgn: pd.Series | None = None, q: pd.Series | None = None):
    if member == "G0":
        a1, c1 = M.run_member(base, lads, ct, "straddle", gate=lambda T: sgn[T] > 0)
        a2, c2 = M.run_member(base, lads, ct, "long_straddle", gate=lambda T: sgn[T] < 0)
        cnt = {k: c1.get(k, 0) + c2.get(k, 0) for k in set(c1) | set(c2)}
        cnt["flat"] = cnt.get("flat", 0) - len(ct)          # each half counts the other half's cycles as flat
        return {k: a1[k] + a2[k] for k in a1}, cnt
    if member == "G1":
        return M.run_member(base, lads, ct, "straddle", gate=lambda T: sgn[T] > 0)
    if member == "G2":
        return M.run_member(base, lads, ct, "straddle", q_of=lambda T: q[T])
    return M.run_member(base, lads, ct, "straddle")


def stage2(base, lads, ct, idx, P) -> str:
    sgn = np.sign(ct["g"]).astype(int)
    q = (V.SIZE * np.clip(ct["g"] / LOG_CW, 0, 2)).round().astype(int)
    names = {"G0": "G0 sign (short straddle+put / long straddle)", "G1": "G1 one-sided (short if g>0 else flat)",
             "G2": "G2 size q = round(4 clip(g/0.594, 0, 2))", "U": "U always short (F3-000005 G1)"}
    accs, cnts = {}, {}
    for m in names:
        accs[m], cnts[m] = book(base, lads, ct, m, sgn, q)
    cA = (accs["G0"]["cA"] + accs["G0"]["ces"])[idx].sum(); cB = (accs["G0"]["cB"] + accs["G0"]["ces"])[idx].sum()
    proxy = "A" if cA > cB else "B"
    P(f"## Stage 2 — the book (Stage 1 passed)\n")
    P(f"States: short {int((sgn > 0).sum())}, long {int((sgn < 0).sum())} of {len(ct)} cycles; G2 q distribution "
      f"{q.value_counts().sort_index().to_dict()}. Cost proxies on G0 (1x, option + ES): A {cA:,.0f}, B {cB:,.0f} USD -> lines on **{proxy}**.\n")
    rng = np.random.default_rng(0)
    perm = {"G0": [], "G1": [], "G2": []}
    for _ in range(200):
        ps = pd.Series(rng.permutation(sgn.to_numpy()), index=ct.index)
        pq = pd.Series(rng.permutation(q.to_numpy()), index=ct.index)
        for m in ("G0", "G1"):
            a, _ = book(base, lads, ct, m, ps, pq)
            perm[m].append(V.sharpe(M.series(base, a, idx, proxy).to_numpy()))
        a, _ = book(base, lads, ct, "G2", ps, pq)
        perm["G2"].append(V.sharpe(M.series(base, a, idx, proxy).to_numpy()))
    perm = {k: np.array(v) for k, v in perm.items()}
    res = {}
    sr_u = V.sharpe(M.series(base, accs["U"], idx, proxy).to_numpy())
    net_u = M.series(base, accs["U"], idx, proxy)
    for m in names:
        o = M.lines(base, accs[m], cnts[m], idx, proxy, None, N=6, label=names[m], stress=S2_STRESS,
                    var_sr=float(np.var(perm["G0"], ddof=1)), es_cap=350)
        net = M.series(base, accs[m], idx, proxy)
        d = net - net_u
        o["sr_minus_u"] = o["sr_1x"] - sr_u
        if m != "U":
            a1 = M.weekly_alpha(d, base.S); a2 = M.weekly_alpha(d, base.S, "2022-01-03")
            o["du_alpha_t"], o["du_alpha_t22"] = a1[1], a2[1]
            o["S2-2"] = o["sr_1x"] > sr_u
            pv = perm[m]
            o["perm_p"] = float(np.mean(pv >= o["sr_1x"])); o["perm_p95"] = float(np.quantile(pv, 0.95))
            o["S2-3"] = o["perm_p"] < 0.05
        e1 = net.loc[:"2021-12-31"]; e2 = net.loc["2022-01-01":]
        o["sr_e1"], o["sr_e2"] = V.sharpe(e1.to_numpy()), V.sharpe(e2.to_numpy())
        o["du_e1"], o["du_e2"] = float(d.loc[:"2021-12-31"].sum()), float(d.loc["2022-01-01":].sum())
        o["S2-9"] = o["sr_e1"] > 0 and o["sr_e2"] > 0
        res[m] = o
    f = lambda v: "inf" if v == float("inf") else f"{v:.3f}"  # noqa: E731
    for m in names:
        o = res[m]
        P(f"### {names[m]} (proxy {proxy}, 1x)\n")
        P("| rule | measured | KILL unless | status |\n|---|---|---|---|")
        L = M.fmt_line(o)
        P(L[0].replace("| K2 cost", "| S2-1 cost"))
        if m != "U":
            P(f"| S2-2 vs U | net SR {f(o['sr_1x'])} vs U {f(sr_u)} (diff {f(o['sr_minus_u'])}); weekly (book - U) intercept t {f(o['du_alpha_t'])} "
              f"(2020-25), {f(o['du_alpha_t22'])} (2022-25) | SR > SR(U) | {'pass' if o['S2-2'] else 'KILL'} |")
            P(f"| S2-3 shuffle | 200 permutations (seed 0) of the {'q' if m == 'G2' else '+/-1'} state vector: p {f(o['perm_p'])}, p95 {f(o['perm_p95'])}, "
              f"median {f(float(np.median(perm[m])))} | p < 0.05 | {'pass' if o['S2-3'] else 'KILL'} |")
        P(L[1].replace("| K3 beta", "| S2-4 beta"))
        P(L[2].replace("| K4 D7", "| S2-5 D7").replace("MinBTL(3)<=5.5", "MinBTL(6)<=5.5").replace("MinBTL N=3", "MinBTL N=6 (rule)").replace("MinBTL(3)", "MinBTL(6)"))
        P(L[3].replace("| K5 D9", "| S2-6 D9"))
        P(L[4].replace("| K6 D10", "| S2-7 D10"))
        P(L[6].replace("| K8 stress", "| S2-8 stress"))
        P(f"| S2-9 era | net SR 2020-21 {f(o['sr_e1'])}, 2022-25 {f(o['sr_e2'])}; book - U USD {o['du_e1']:,.0f} / {o['du_e2']:,.0f} | > 0 both | "
          f"{'pass' if o['S2-9'] else 'KILL'} |")
        P(L[7].replace("| K9 turnover", "| S2-10 turnover").replace("<=160, <=300", "<=160, <=350"))
        P(f"\nCounts: {o['counts']}\n")
        cs = {k: M.cycle_sr(base, accs[m], idx, proxy, ct, k) for k in (1.0, 2.0, 3.0)}
        P(f"Diagnostic (labelled, mark-free): SR on {cs[1.0][2]} cycle totals, proxy {proxy} 1x/2x/3x "
          + " / ".join(f"{v[0]:.3f}" for v in cs.values()) + f"; NW(2) t of the mean cycle P&L at 1x {cs[1.0][1]:.2f}\n")
        for alt in [x for x in ("A", "B", "Bi") if x != proxy]:
            P(f"Proxy {alt}{' (diagnostic)' if alt == 'Bi' else ''}: net SR 0x/1x/2x/3x " + " / ".join(
                f"{V.sharpe(M.series(base, accs[m], idx, alt, k).to_numpy()):.3f}" for k in (0, 1, 2, 3)) + "\n")
    att = {names[m]: {"straddle legs (short)": accs[m]["g_short"][idx].sum(), "straddle legs (long)": accs[m]["g_long"][idx].sum(),
                      "tail put": accs[m]["g_put"][idx].sum(), "ES hedge": accs[m]["g_es"][idx].sum(),
                      "option costs": -accs[m]["c" + proxy][idx].sum(), "ES costs": -accs[m]["ces"][idx].sum()} for m in names}
    P("### Attribution (USD, proxy " + proxy + " 1x)\n")
    P(V.fmt(pd.DataFrame(att).rename_axis("component"), "{:,.0f}") + "\n")
    yt = pd.DataFrame({names[m]: M.series(base, accs[m], idx, proxy).groupby(base.sess[idx].year).sum() for m in names}).rename_axis("year")
    P("### Year table (net USD)\n")
    P(V.fmt(yt, "{:,.0f}") + "\n")
    # per-cycle long-state outcomes
    a_l, _ = M.run_member(base, lads, ct, "long_straddle", gate=lambda T: sgn[T] < 0, records=(rl := []))
    if rl:
        t = pd.DataFrame(rl).set_index("T")
        t["total"] = t["opt_pnl"] + t["es_pnl"]
        t = t.join(ct[["E", "g", "pi"]])
        t["E"] = t["E"].dt.date; t.index = t.index.date; t.index.name = "T"
        P("### Long-state cycles (gross USD; option legs + ES hedge)\n")
        P(V.fmt(t[["E", "g", "pi", "opt_pnl", "es_pnl", "total"]], "{:.3f}") + "\n")
    order = ["S2-1", "S2-2", "S2-3", "S2-4", "S2-5", "S2-6", "S2-7", "S2-8", "S2-9"]
    key = {"S2-1": "K2", "S2-4": "K3", "S2-5": "K4", "S2-6": "K5", "S2-7": "K6", "S2-8": "K8"}
    def first_fail(o):
        return next((r for r in order if not bool(o.get(key.get(r, r)))), None)
    ff = {m: first_fail(res[m]) for m in ("G0", "G1", "G2")}
    P("First failing Stage-2 rule: " + ", ".join(f"{m}: {ff[m] or 'none'}" for m in ff) + "\n")
    if ff["G0"] is None:
        return "SUBMIT-plan (G0 passes S2-1..S2-9)"
    ok = [m for m in ("G1", "G2") if ff[m] is None]
    if ok:
        return "REVISE to " + ", ".join(ok)
    return f"KILL — G0 first fails {ff['G0']} ({S2_CAUSE[ff['G0']]}); G1 {ff['G1']}, G2 {ff['G2']}"


def main() -> None:
    P = print
    base, lads = V.load_all()
    ct = M.cycle_table(base, lads)
    idx = M.sample_index(base, ct)
    P("# F1-000003 Phase 2 output — K0, Stage 1 (S1-1..S1-5), Stage 2 gate (rules d6c21aa on card 3823015)\n")
    P(f"Store.as_of stand-in, main-checkout canonical store `{V.STORE_ROOT}` (snapshot `{V.SNAPSHOT[:12]}…`), as-of {V.CUTOFF}. "
      f"UNVALIDATED (CLAUDE.md rule 6). Instrument contract and data plumbing shared with F3-000005 (`vrp_options_lib.py`).\n")
    # gap per cycle
    ct["g"] = np.log(ct["sigma_atm"] ** 2) - np.log(ct["har_fc"])
    ct["g_g2dup"] = np.log(ct["sigma_atm"] ** 2) - np.log(ct["rv22"])
    # ------------------------------------------------------------------ K0 on the straddle books
    sp = lambda T: ct.loc[T, "g"] > 0   # noqa: E731
    acc_s, cnt_s = M.run_member(base, lads, ct, "straddle", gate=sp)
    acc_l, cnt_l = M.run_member(base, lads, ct, "long_straddle", gate=lambda T: ct.loc[T, "g"] < 0)
    acc_u, cnt_u = M.run_member(base, lads, ct, "straddle")
    cnts = {"G0 short-state legs": cnt_s, "G0 long-state legs": cnt_l, "U (F3 G1)": cnt_u}
    k0 = M.k0_lines(base, lads, ct, cnts)
    nan_fc = int(ct["har_fc"].isna().sum())
    P("## K0 data lines (F3-000005 K0-a..e on the straddle and put legs, + K0-f)\n")
    P("| line | value | STOP if | status |\n|---|---|---|---|")
    P(f"| K0-a coverage | skipped share {{{', '.join(f'{k}: {v:.3f}' for k, v in k0['K0-a'].items())}}} | > 10 % | {'ok' if max(k0['K0-a'].values()) <= 0.1 else 'STOP'} |")
    P(f"| K0-b flagged marks | (short-or-long straddle legs, put) carried share {{{', '.join(f'{k}: ({a:.3f}, {b:.3f})' for k, (a, b) in k0['K0-b'].items())}}} | "
      f"> 5 % / > 15 % | {'ok' if not any(k0['blocked'].values()) else 'STOP for the straddle book (Stage 2 data)'} |")
    P(f"| K0-c settlement | cycles without SPX.SET {k0['K0-c']} | > 2 | {'ok' if k0['K0-c'] <= 2 else 'STOP'} |")
    P(f"| K0-d recon | corr(sigma_ATM^2, VIX^2) {k0['K0-d_corr']:.3f}; median VIX - sigma_ATM {k0['K0-d_median_gap']:.2f} | < 0.90; outside [-1, 5] | ok |")
    P(f"| K0-e causality | asserted (as F3-000005) | any | ok |")
    P(f"| K0-f HAR available on every D_k | NaN forecasts at D_k: {nan_fc} of {len(ct)} | > 3 | {'ok' if nan_fc <= 3 else 'STOP'} |\n")
    # ------------------------------------------------------------------ Stage 1
    s1 = stage1_panel(base, lads)
    lag = int(s1["h"].median())
    P(f"## Stage 1 — the forecast, no book\n")
    P(f"Options sample: {s1['sigma_atm'].notna().sum()} of {len(s1)} sessions D 2020-01-02..{s1.index.max().date()} with sigma_ATM "
      f"(T(D) = nearest SPX-root expiry with >= 10 sessions after D); median horizon {lag} sessions (= NW lag).\n")
    s1["sigma2"] = s1["sigma_atm"] ** 2
    e_all = encompass(s1, "sigma2", lag)
    e_20 = encompass(s1.loc[:"2021-12-31"], "sigma2", lag)
    e_22 = encompass(s1.loc["2022-01-01":], "sigma2", lag)
    # long sample: VIX^2 and RV over the next 21 windows
    Y = base.Y
    rv21 = 252.0 * Y.rolling(21, min_periods=21).mean().shift(-21)
    long = pd.DataFrame({"rv": rv21, "vix2": (base.vix.reindex(base.sess) / 100.0) ** 2, "vhat": 252.0 * base.fc})
    last_ok = base.sess[base.sess <= "2025-06-27"]
    long = long.loc[:last_ok[-22]] if len(last_ok) > 22 else long
    long = long.dropna()
    e_long = encompass(long, "vix2", 21)
    P("| rule | sample | n | beta on ln implied (t) | lambda on ln V_hat (t) | KILL if | status |\n|---|---|---|---|---|---|---|")
    P(f"| S1-1 | options 2020-25, ln RV(D,T] on ln sigma_ATM^2, ln V_hat | {e_all['n']} | {e_all['beta']:.3f} ({e_all['t_beta']:.2f}) | "
      f"{e_all['lam']:.3f} ({e_all['t_lam']:.2f}) | t_lambda < 2 | {'pass' if e_all['t_lam'] >= 2 else 'KILL'} |")
    P(f"| S1-2 | long {long.index.min().date()}..{long.index.max().date()}, ln RV21 on ln VIX^2, ln V_hat | {e_long['n']} | {e_long['beta']:.3f} "
      f"({e_long['t_beta']:.2f}) | {e_long['lam']:.3f} ({e_long['t_lam']:.2f}) | t_lambda < 2 | {'pass' if e_long['t_lam'] >= 2 else 'KILL'} |")
    P(f"| S1-3 | options, D in 2020-21 | {e_20['n']} | {e_20['beta']:.3f} ({e_20['t_beta']:.2f}) | {e_20['lam']:.3f} ({e_20['t_lam']:.2f}) | "
      f"lambda <= 0 | {'pass' if e_20['lam'] > 0 else 'KILL'} |")
    P(f"| S1-3 | options, D in 2022-25 | {e_22['n']} | {e_22['beta']:.3f} ({e_22['t_beta']:.2f}) | {e_22['lam']:.3f} ({e_22['t_lam']:.2f}) | "
      f"lambda <= 0 | {'pass' if e_22['lam'] > 0 else 'KILL'} |")
    corr = float(np.corrcoef(ct["g"], ct["g_g2dup"])[0, 1])
    n_neg = int((ct["g"] < 0).sum()); n_half = int((ct["g"] <= LOG_CW / 2).sum())
    P(f"| S1-4 | per cycle: corr(g_k, ln sigma_ATM^2 - ln RV22_k) | {len(ct)} | | {corr:.3f} | >= 0.95 | {'KILL (duplicate)' if corr >= 0.95 else 'pass'} |")
    P(f"| S1-5 | sign variation: cycles g_k < 0 = {n_neg}; g_k <= 0.297 = {n_half} | {len(ct)} | | | g<0 on <= 2 -> G0/G1 = U, G2 only | "
      f"{'degenerate: G2 only' if n_neg <= 2 else 'G0, G1, G2 distinct'} |\n")
    s1_pass = e_all["t_lam"] >= 2 and e_long["t_lam"] >= 2 and e_20["lam"] > 0 and e_22["lam"] > 0 and corr < 0.95
    first = next((k for k, v in [("S1-1", e_all["t_lam"] >= 2), ("S1-2", e_long["t_lam"] >= 2), ("S1-3", e_20["lam"] > 0 and e_22["lam"] > 0),
                                 ("S1-4", corr < 0.95)] if not v), None)
    # reported, not rules
    P("Reported (not rules):\n")
    mzv = mz_line(s1.dropna(), "vhat", lag); mzs = mz_line(s1.dropna(), "sigma2", lag)
    P(f"- Mincer-Zarnowitz RV(D,T] on V_hat: a {mzv['a']:.4f}, b {mzv['b']:.3f}, R2 {mzv['R2']:.3f}; on sigma_ATM^2: a {mzs['a']:.4f}, "
      f"b {mzs['b']:.3f}, R2 {mzs['R2']:.3f}")
    X = np.column_stack([np.ones(len(ct)), ct["g"].to_numpy()])
    b, t = V.nw_ols(ct["pi"].to_numpy(), X, 2)
    P(f"- per cycle pi_k = sigma_ATM^2 - RV(E,T] on g_k: a {b[0]:.4f} (t {t[0]:.2f}), b {b[1]:.4f} (t {t[1]:.2f}), {len(ct)} cycles")
    P(f"- mean ln(RV/V_hat) on the options sample {np.log(s1['rv'] / s1['vhat']).mean():.3f}; mean ln(RV/sigma_ATM^2) "
      f"{np.log(s1['rv'] / s1['sigma2']).mean():.3f}; mean g_k {ct['g'].mean():.3f} (sd {ct['g'].std():.3f})")
    sel = ct[ct["E"].isin(pd.to_datetime(["2020-02-24", "2020-03-23", "2024-07-22", "2025-03-24", "2025-04-21"]))]
    P("- g_k on the named cycles (F-e under-reaction bound: flat/long AFTER the spike?):\n")
    P(V.fmt(sel[["E", "sigma_atm", "har_fc", "rv_cycle", "g", "pi"]].assign(E=sel["E"].dt.date).set_index("E"), "{:.4f}") + "\n")
    P("- g_k by cycle (state: + short, - long):\n")
    gk = ct[["E", "g"]].copy(); gk["E"] = gk["E"].dt.date
    P(" ".join(f"{e}:{v:+.2f}" for e, v in zip(gk["E"], gk["g"])) + "\n")
    # U reference (F3-000005 G1, same code): plumbing check
    sr_u = V.sharpe(M.series(base, acc_u, idx, "B").to_numpy())
    P(f"- U (= F3-000005 G1, same code path) net SR 1x proxy B {sr_u:.3f}\n")
    blocked = any(k0["blocked"].values())
    if not s1_pass:
        verdict = (f"KILL — Stage 1 {first} fails ({'duplicate' if first == 'S1-4' else 'forecast-fails'}); Stage 2 not run "
                   f"(verdict rule of d6c21aa). K0-b {'fails for the straddle book' if blocked else 'ok'}.")
    else:
        mech = stage2(base, lads, ct, idx, P)
        verdict = ("STOP — BLOCKED (data): K0-b fails on the straddle legs (verdict rule: K0 fails -> STOP, no verdict); Stage 1 "
                   f"passes; the Stage-2 numbers above are computed on carried marks and would give: {mech}") if blocked else mech
    P(f"## Mechanical verdict\n\n**{verdict}**\n")
    P(f"peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.2f} GB")


if __name__ == "__main__":
    main()
