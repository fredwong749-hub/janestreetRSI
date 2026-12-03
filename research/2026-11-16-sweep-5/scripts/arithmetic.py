# RESEARCH-SWEEP-005 arithmetic. Pure math: no data read, no store access.
# (1) D10 v2.2 top-5 line under a Gaussian null: judge rule copied from
#     docs/knowledge/F2/scripts/f2_000011_gate.py::top5_gaussian_null (verbatim copy of the judge's d_strategy.py):
#     null = median over 2000 Gaussian books (mean, sd of the active-day series) of top5/total; line = max(0.25, 1.5 * null).
#     Here the active series is n = years * events_per_year iid N(mu, sd) event P&Ls with per-event Sharpe s = SR_ann / sqrt(e).
# (2) MinBTL / SR floor (Bailey et al. 2014 E[max_N], sweep-3/4 minbtl.py method).
import math
from statistics import NormalDist
import numpy as np

def null_share(n, s, draws=2000, seed=0):
    rng = np.random.default_rng(seed)
    sims = rng.normal(s, 1.0, size=(draws, n))
    tot = sims.sum(axis=1); top = np.sort(sims, axis=1)[:, -5:].sum(axis=1)
    ok = tot > 0
    return float(np.median(top[ok] / tot[ok])), float(ok.mean())

def sr_for_fixed25(e, years):
    # smallest annual SR at which the Gaussian MEDIAN top-5 share is <= 25 % (the pre-v2.2 fixed line)
    for sr in np.arange(0.05, 3.0, 0.01):
        if null_share(int(years * e), sr / math.sqrt(e), draws=600)[0] <= 0.25:
            return round(float(sr), 2)
    return None

print("== D10 v2.2: Gaussian-null median top-5 share (line = max(25 %, 1.5 x null)); window years Y")
for Y in (14.0, 8.0):
    print(f"-- Y = {Y}")
    print("events/yr | null @SR0.5 | null @SR0.8 | line @SR0.8 | SR needed for the fixed 25 % line")
    for e in (8, 16, 30, 60, 100, 150, 250):
        n = int(Y * e)
        a, _ = null_share(n, 0.5 / math.sqrt(e)); b, _ = null_share(n, 0.8 / math.sqrt(e))
        print(f"{e:9d} | {a:11.3f} | {b:11.3f} | {max(0.25, 1.5*b):11.3f} | {sr_for_fixed25(e, Y)}")

Z = NormalDist().inv_cdf; g = 0.5772156649
def emax(N): return (1 - g) * Z(1 - 1 / N) + g * Z(1 - 1 / (N * math.e))
print("\n== MinBTL: SR floor = E[max_N] / sqrt(T) (annual SR a selection of N configs reaches by luck)")
for T in (14.0, 8.0, 7.5):
    print(T, {N: round(emax(N) / math.sqrt(T), 3) for N in (6, 16, 22, 23, 24, 70, 76)})
print("MinBTL years at SR 0.5 / 0.8:", {N: (round((emax(N) / 0.5) ** 2, 1), round((emax(N) / 0.8) ** 2, 1)) for N in (22, 23, 24)})

print("\n== This sweep's N variants: 22 fitted (16 round-1 + 6 round-2) + basis card GRID 2 + F4 cards")
for N in (24, 25, 26):
    print(N, {T: round(emax(N) / math.sqrt(T), 3) for T in (15.0, 14.0, 11.5, 9.5, 8.0)})
