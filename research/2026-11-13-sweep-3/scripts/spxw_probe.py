"""RSI-PANEL-002 Part B: SPXW capability probe on the 2022-H2 `options_eod` sample (historicaldata.net free sample,
INFRA-A-000013). `Store.as_of` only (snapshot c8932b486a63..., as-of 2025-06-30). No network, no purchase. Numbers are
descriptive; the IV gap is the Londono-Samadi (R-Papers-024) treatment-control object, pre-committed in
docs/knowledge/F3/debate_2026-11-13_F3-000010.md R2 (d). UNVALIDATED (CLAUDE.md rule 6).
Run: ``uv run python research/2026-11-13-sweep-3/scripts/spxw_probe.py > research/2026-11-13-sweep-3/scripts/spxw_probe_out.md``.
"""
from __future__ import annotations

import math
import resource
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "docs/knowledge/F3/scripts"))
import rsi_panel1_lib as L  # noqa: E402
import rsi_panel2_lib as M  # noqa: E402
import f3_000010_event as E  # noqa: E402

P = print


def part1(eod: pd.DataFrame, spxroot: pd.DataFrame, spx: pd.Series) -> None:
    sess = pd.DatetimeIndex(sorted(set(eod["date"])))
    w = eod[(eod["exp"] >= sess[0]) & (eod["exp"] <= sess[-1])]
    exps = pd.DatetimeIndex(sorted(set(w["exp"])))
    P("## (1) Coverage of the SPXW chain, 2022-07-01 .. 2022-12-30\n")
    wk = pd.Series(1, index=exps).groupby(exps.to_period("W")).sum()
    P(f"- Sessions {len(sess)}; SPXW expiries inside the window {len(exps)}; per week: "
      + ", ".join(f"{k}×{v}" for k, v in wk.value_counts().sort_index().items()) + " (count × weeks); weekdays of expiry: "
      + ", ".join(f"{d} {n}" for d, n in pd.Series(exps.day_name()).value_counts().items()) + ".")
    sess_set = set(sess)
    nonexp = [d for d in sess if d not in set(exps)]
    P(f"- Sessions without an SPXW expiry: {len(nonexp)} ({', '.join(str(d.date()) for d in nonexp[:10])}{' …' if len(nonexp) > 10 else ''}).")
    allx = eod
    nstr = allx.groupby(["exp", "date"])["K"].nunique()
    pe = nstr.groupby(level=0).max()
    P(f"- Strikes listed per expiry (max over sessions, expiries in window): median {pe.loc[exps].median():.0f}, "
      f"p10 {pe.loc[exps].quantile(0.1):.0f}, p90 {pe.loc[exps].quantile(0.9):.0f}; all expiries in the table: {allx['exp'].nunique()} "
      f"(last {allx['exp'].max().date()}).")
    allx = allx.assign(X=allx["date"].map(spx), dte=(allx["exp"] - allx["date"]).dt.days)
    allx["mny"] = allx["K"] / allx["X"] - 1
    near = allx[allx["mny"].abs() <= 0.05]
    lastday = near[near["dte"] == 1] if (near["dte"] == 1).any() else near.iloc[:0]
    P(f"- Strikes within ±5 % of spot with bid > 0 on BOTH sides on the session before expiry (DTE 1): median "
      f"{lastday[(lastday['bid'] > 0) & (lastday['ask'] > 0)].groupby(['exp', 'date'])['K'].nunique().median():.0f} per expiry.")
    P("\n| DTE bucket | rows | share bid > 0 | share bid > 0, |K/S − 1| ≤ 5 % | median (ask − bid) / mid, ATM ±1 % | share OI > 0 | median OI, ATM ±2 % | median volume, ATM ±2 % |")
    P("|---|---|---|---|---|---|---|---|")
    bins = [(-1, 0, "0 (expiry day)"), (1, 1, "1"), (2, 7, "2–7"), (8, 30, "8–30"), (31, 90, "31–90"), (91, 10_000, "> 90")]
    for lo, hi, lab in bins:
        b = allx[(allx["dte"] >= lo) & (allx["dte"] <= hi)]
        if b.empty:
            P(f"| {lab} | 0 | | | | | | |"); continue
        n5 = b[b["mny"].abs() <= 0.05]
        a1 = b[(b["mny"].abs() <= 0.01) & b["mid"].notna()]
        a2 = b[b["mny"].abs() <= 0.02]
        P(f"| {lab} | {len(b):,} | {(b['bid'] > 0).mean():.3f} | {(n5['bid'] > 0).mean():.3f} | "
          f"{((a1['ask'] - a1['bid']) / a1['mid']).median():.3f} | {(b['oi'] > 0).mean():.3f} | {a2['oi'].median():,.0f} | {a2['volume'].median():,.0f} |")
    P(f"\n- Total SPXW rows read {len(eod):,}; share bid > 0 {(eod['bid'] > 0).mean():.3f}; share with both bid and ask > 0 "
      f"{eod['mid'].notna().mean():.3f}.")
    st_w = eod["settle"].value_counts().to_dict(); st_r = spxroot["settle"].value_counts().to_dict()
    P(f"- `settlement_time` values: SPXW {st_w}; SPX root {st_r}. Expiry-day rows (date = expiry) for SPXW: "
      f"{(eod['date'] == eod['exp']).sum():,} ({(eod['date'] == eod['exp']).mean():.3%} of SPXW rows); "
      f"with bid > 0 {((eod['date'] == eod['exp']) & (eod['bid'] > 0)).mean() / max((eod['date'] == eod['exp']).mean(), 1e-12):.3f}.")
    tf = [d for d in exps if d.weekday() == 4 and 15 <= d.day <= 21]
    root_exps = set(spxroot["exp"])
    P(f"- Third Fridays in the window: {[str(d.date()) for d in tf]}; SPXW PM expiry on each: {all(d in set(exps) for d in tf)}; "
      f"SPX-root AM expiry on each: {all(d in root_exps for d in tf)}.\n")


def part2(st) -> pd.DataFrame:
    spx, rel_w, eod, sess, pairs = E.spxw_pairs(st)
    byday = {d: g for d, g in eod.groupby("date")}
    rows = []
    for Q, Pd, D, typ, adj in pairs:
        gaps, fwds, n = [], [], 0
        for t in sess:
            if not (7 <= (Pd - t).days <= 21):
                continue
            q = M.atm_quad(byday[t], Pd, D, float(spx[t]))
            if q is None:
                continue
            K, legs, F1, F2 = q
            t0 = t + pd.Timedelta(hours=16)
            tau1 = M.tau_days(t0, Pd + pd.Timedelta(hours=16)); tau2 = M.tau_days(t0, D + pd.Timedelta(hours=16))
            s1 = np.mean([M.iv(legs[(Pd, c)][0], F1, K, tau1, c == "C") for c in "CP"])
            s2 = np.mean([M.iv(legs[(D, c)][0], F2, K, tau2, c == "C") for c in "CP"])
            if not (np.isfinite(s1) and np.isfinite(s2)):
                continue
            w1, w2 = s1 * s1 * tau1, s2 * s2 * tau2
            fwd = math.sqrt(max(w2 - w1, 0.0) / (tau2 - tau1))
            gaps.append(s2 - s1); fwds.append(fwd); n += 1
        if n:
            rows.append(dict(P=Pd, D=D, type=typ, event=typ != "", adj=adj, n_t=n, gap=float(np.mean(gaps)),
                             fwd=float(np.mean(fwds)), base=float(np.mean(gaps) * 0 + np.nan)))
    G = pd.DataFrame(rows).sort_values("D").reset_index(drop=True)
    P("## (2) Londono–Samadi treatment − control implied-variance gap (EOD mids, 7–21 days before the control expiry)\n")
    P(f"Pairs (P, D) of consecutive daily SPXW expiries with D = P + 1 day: {len(pairs)}; with ≥ 1 measurement date: "
      f"{len(G)}; releases among them {int(G['event'].sum())}: " + ", ".join(f"{r.D.date()} {r.type}" for r in G[G['event']].itertuples()) + ".\n")
    P("| sample | n ev / placebo | gap σ(E₂) − σ(E₁), event mean (vol pts) | placebo mean | **event − placebo (NW t)** | fwd-day vol event / placebo | fwd-day variance ratio event / placebo |")
    P("|---|---|---|---|---|---|---|")
    for lab, sel in (("all releases", G), ("FOMC", G[(~G["event"]) | G["type"].str.contains("FOMC")]),
                     ("CPI", G[(~G["event"]) | G["type"].str.contains("CPI")]), ("NFP", G[(~G["event"]) | G["type"].str.contains("NFP")]),
                     ("all, adjacent-release pairs dropped", G[~G["adj"]])):
        b, t, a = M.hac_dummy(100 * sel["gap"].to_numpy(), sel["event"].to_numpy())
        e = sel[sel["event"]]; c = sel[~sel["event"]]
        P(f"| {lab} | {len(e)} / {len(c)} | {100 * e['gap'].mean():+.2f} | {a:+.2f} | **{b:+.2f} ({t:.2f})** | "
          f"{100 * e['fwd'].mean():.1f} / {100 * c['fwd'].mean():.1f} | {(e['fwd'] ** 2).mean() / (c['fwd'] ** 2).mean():.2f} |")
    P("\nPer release: " + "; ".join(f"{r.D.date()} {r.type} gap {100 * r.gap:+.2f} vp, fwd {100 * r.fwd:.1f} % (n_t {r.n_t})"
                                   for r in G[G["event"]].itertuples()) + "\n")
    return G


def part3() -> None:
    P("## (3) MinBTL arithmetic (Bailey et al. exact E[max_N], `src.backtest.stats.minbtl`)\n")
    for T in (3.0, 5.45):
        nmax = 0
        for N in range(1, 200):
            if L.MB.min_backtest_length_years(N, 0.5) <= T:
                nmax = N
        P(f"- T = {T} y: N_max at SR 0.5 = {nmax}")
    for N, sr in ((3, 0.5), (3, 0.8), (1, 0.5)):
        P(f"- MinBTL(N = {N}, SR {sr}) = {L.MB.min_backtest_length_years(N, sr):.2f} y")
    P("")


def main() -> None:
    st = M.open_store()
    P(f"# SPXW probe output — `Store.as_of` only, snapshot `{M.SNAPSHOT[:12]}…`, as-of {M.CUTOFF}; UNVALIDATED\n")
    spx = M.spx_closes(st, "2022-06-01")
    eod = M.load_eod(st, "SPXW", "2022-07-01", "2030-12-31")
    root = M.load_eod(st, "SPX", "2022-07-01", "2030-12-31")
    part1(eod, root, spx)
    del eod, root
    part2(st)
    part3()
    P(f"Peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.2f} GB")


if __name__ == "__main__":
    main()
