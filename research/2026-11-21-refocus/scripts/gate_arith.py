"""Gate arithmetic for research/2026-11-21-refocus/07-GATE-ARITHMETIC.md, computed with the frozen judge's own
statistics code (eval.stats.dsr / hlz / minbtl / pbo of rsi-v4-h1.2 = 88815d2; dev repo is at the same commit)."""
import math, json, sys
import numpy as np
from scipy.stats import norm
from eval.stats.dsr import dsr, expected_max_sr, psr
from eval.stats.hlz import haircut_sharpe
from eval.stats.minbtl import min_backtest_length_years, min_track_record_length
from eval.stats.pbo import cscv_pbo
P = 252.0
def emax(n):  # E[max of n standard normals], the judge's expected_max_sr with var 1
    return expected_max_sr(n, 1.0)
def hurdle_sr(T, n_eff, var_sr, skew=0.0, kurt=3.0, target=0.95):
    """Smallest annualised SR with DSR >= target, by bisection on the judge's dsr()."""
    lo, hi = 0.0, 20.0
    for _ in range(80):
        mid = (lo + hi) / 2
        try:
            v, _ = dsr(mid, T, max(1, int(math.ceil(n_eff))), var_sr, skew, kurt, P)
        except ValueError:
            v = 0.0
        if v >= target: hi = mid
        else: lo = mid
    return hi
def d6_sr(years, t=3.0):
    return t / math.sqrt(years)
out = {}
# ---- (a) ledger state now: N_raw 5 (RSI-R-000001 3 + F2-000012 2); judge archive on the frozen judge: RSI-R -3.065, INFRA-D-000003 -0.511
arch_now = {"RSI-R-000001": -3.0652, "INFRA-D-000003 (F4_ml toy)": -0.5108}
F2 = {"cand": 0.7622, "G1": 0.572}
# the F2-000012 frozen-gate sample (same as the dev run): series = cand, G1, RSI-R, toy  -> M 4
srs = [F2["cand"], F2["G1"]] + list(arch_now.values())
var_now = float(np.var(srs, ddof=1))
print("V[SR] sample at the F2-000012 gate:", round(var_now, 4), "(dev run reported 3.1026 with INFRA-D-000002-DRY, same toy series)")
T15, T96 = 3723, int(round(9.6 * P))
rows = []
for label, T in (("15 y (T 3723)", T15), ("T1 9.6 y (T %d)" % T96, T96)):
    yrs = T / P
    for n_raw, note in ((5, "now: N_raw 5"), (6, "+1 trial of 1 config"), (8, "+1 trial with GRID 3"), (11, "+2 trials GRID 3"), (20, "N_raw 20"), (33, "N_raw 33")):
        # N_eff: judge uses (N_raw - M) + rho + (1-rho) M with M the series it holds; for a NEW standalone trial the judge
        # holds cand + grid + archive; rho_bar small (0.16 observed). Use n_eff = n_raw - 0.5 as the observed pattern (4.53 of 5).
        n_eff = n_raw - 0.5
        for vlab, v in (("sample V 3.10 (RSI-R in)", var_now), ("within-family V 0.018 (F2: 0.762 vs 0.572)", float(np.var([0.762, 0.572], ddof=1))), ("code-default prior 0.5", 0.5), ("null-implied V = 1/years", 1.0 / yrs), ("RSI-R winsorised to -1 (V of [0.76,0.57,-1,-0.51])", float(np.var([0.762, 0.572, -1.0, -0.5108], ddof=1)))):
            sr0 = expected_max_sr(max(1, int(math.ceil(n_eff))), v)
            h_g = hurdle_sr(T, n_eff, v)                      # Gaussian daily returns
            h_f2 = hurdle_sr(T, n_eff, v, 12.108, 247.083)    # F2-000012's moments (sparse event book)
            rows.append((label, n_raw, note, vlab, round(v, 3), round(sr0, 3), round(h_g, 3), round(h_f2, 3), round(d6_sr(yrs), 3)))
print("\n(a) D3 hurdle: smallest annualised net SR with DSR >= 0.95; D6: SR with t >= 3 = 3/sqrt(years)")
print("sample | N_raw | note | V[SR] variant | V | SR0 | SR hurdle Gaussian | SR hurdle F2 moments | D6 SR")
for r in rows: print(" | ".join(str(x) for x in r))
# MinBTL at N and SR 0.5 / 0.7
print("\n(a) D7 MinBTL(N, SR) years:", {n: {s: round(min_backtest_length_years(n, s), 2) for s in (0.5, 0.7, 1.0)} for n in (5, 8, 11, 20, 33, 50)})
print("MinTRL days at SR* 0 for SR 0.5/0.7/1.0 Gaussian:", {s: round(min_track_record_length(s / math.sqrt(P), 0.0), 0) for s in (0.5, 0.7, 1.0)})
# ---- (c) PBO on small grids: Monte Carlo with Gaussian daily returns, 14.77 y, candidate SR s1, alternatives s2, pairwise corr rho
rng = np.random.default_rng(7)
def sim_pbo(n_members, s_cand, s_alt, rho, years=14.77, nsim=120):
    T = int(years * P); vals = []
    for _ in range(nsim):
        z = rng.standard_normal((T, n_members))
        common = rng.standard_normal((T, 1))
        x = math.sqrt(rho) * common + math.sqrt(1 - rho) * z
        mus = np.array([s_cand] + [s_alt] * (n_members - 1)) / math.sqrt(P)
        M = (x + mus) * 0.01
        vals.append(cscv_pbo(M, 16).pbo)
    v = np.array(vals); return float(np.median(v)), float(np.mean(v <= 0.05)), float(np.mean(v <= 0.10))
print("\n(c) PBO Monte Carlo (Gaussian, 14.77 y, S=16): members | SR cand | SR alt | rho | median PBO | P(PBO<=0.05) | P(PBO<=0.10)")
for nm, s1, s2, rho in ((2, 0.76, 0.57, 0.8), (2, 0.76, 0.57, 0.0), (2, 0.76, 0.40, 0.8), (2, 0.76, 0.20, 0.8), (2, 0.76, 0.0, 0.8), (3, 0.76, 0.57, 0.8), (3, 0.76, 0.40, 0.8), (3, 0.76, 0.20, 0.8), (3, 0.76, 0.0, 0.0), (4, 0.76, 0.40, 0.8), (2, 1.2, 0.76, 0.8), (3, 1.2, 0.76, 0.8)):
    med, p05, p10 = sim_pbo(nm, s1, s2, rho, nsim=60)
    print(f"{nm} | {s1} | {s2} | {rho} | {med:.3f} | {p05:.2f} | {p10:.2f}")
# ---- (d) book Sharpe: k lines at SR s, pairwise rho, equal risk weights
print("\n(d) book SR = s*sqrt(k/(1+(k-1)rho)) :")
for s in (0.6, 0.7, 0.8):
    print(s, {k: {rho: round(s * math.sqrt(k / (1 + (k - 1) * rho)), 2) for rho in (0.0, 0.2, 0.3, 0.5)} for k in (2, 3, 4, 5)})
# ---- (e) F2 as a component: optimal combination of uncorrelated lines: SR = sqrt(sum SR_i^2)
print("\n(e) sqrt(sum SR^2) with F2 0.76 added to a line at 0.5/0.6/0.8 (rho 0):", {s: round(math.sqrt(s*s + 0.762**2), 2) for s in (0.5, 0.6, 0.8)})
print("    and at rho 0.2 (two lines, equal risk):", {s: round((s + 0.762) / math.sqrt(2 * (1 + 0.2)), 2) for s in (0.5, 0.6, 0.8)})
# ---- F2-000012 itself: what SR would pass D3 under each V variant at its moments
print("\nF2-000012 DSR under each V variant (SR 0.762, T 3723, N_eff 4.53 -> ceil 5, skew 12.1, kurt 247):")
for vlab, v in (("sample 3.10", 3.1026), ("within-family 0.018", 0.018), ("prior 0.5", 0.5), ("1/years 0.068", 1/14.77), ("winsorised -1: V", float(np.var([0.762, 0.572, -1.0, -0.5108], ddof=1)))):
    val, sr0 = dsr(0.7622, 3723, 5, v, 12.108, 247.083, P)
    print(f"  {vlab}: DSR {val:.4f}, SR0 {sr0*math.sqrt(P):.3f}")
val, sr0 = dsr(0.7622, 3723, 5, 3.1026, 0.0, 3.0, P); print("  sample V with Gaussian moments: DSR", round(val, 4))
