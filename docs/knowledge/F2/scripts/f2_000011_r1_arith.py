"""F2-000011 R1 arithmetic (Proposer, before any store number): Gaussian D9 drawdown and D10 top-5 null for a gated
pre-FOMC book with ~52 windows (2 active days each) over 13.56 years (2010-06..2023-12). NO store data: the only inputs
are the per-window Sharpe values in the loop. Whole-series rescale to 10 % annual vol, as the judge's D9.

Run: uv run python docs/knowledge/F2/scripts/f2_000011_r1_arith.py > docs/knowledge/F2/scripts/f2_000011_r1_arith_out.md
"""
import numpy as np

rng = np.random.default_rng(0)
T = 13.56
ndays = int(round(T * 252))
nw = 52
print("| per-window SR | ann. SR (median) | median DD10 | P(DD10 > 15 %) | null top-5 median | v2.2 line |")
print("|---|---|---|---|---|---|")
for sw in (0.2, 0.3, 0.4, 0.5, 0.6):
    dd, top, sr = [], [], []
    for _ in range(4000):
        d1 = rng.normal(sw / 2, np.sqrt(0.5), size=nw)   # pre-day leg
        d2 = rng.normal(sw / 2, np.sqrt(0.5), size=nw)   # decision-day leg; window ~ N(sw, 1)
        act = np.r_[d1, d2]
        s = np.zeros(ndays)
        s[np.sort(rng.choice(ndays, 2 * nw, replace=False))] = act
        k = 0.10 / (s.std(ddof=1) * np.sqrt(252))
        eq = np.cumsum(s * k)
        dd.append(np.max(np.maximum.accumulate(np.r_[0, eq])[1:] - eq))
        if act.sum() > 0:
            top.append(np.sort(act)[-5:].sum() / act.sum())
        sr.append(s.mean() / s.std(ddof=1) * np.sqrt(252))
    dd = np.array(dd)
    print(f"| {sw} | {np.median(sr):.2f} | {np.median(dd):.1%} | {np.mean(dd > 0.15):.2f} | {np.median(top):.1%} | "
          f"{max(0.25, 1.5 * np.median(top)):.1%} |")
