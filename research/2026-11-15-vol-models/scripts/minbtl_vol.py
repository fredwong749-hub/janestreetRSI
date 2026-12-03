# VOL-RESEARCH-001: MinBTL arithmetic for a <=16-configuration XGBoost study. No data access.
# Method identical to research/2026-11-15-sweep-4/scripts/minbtl.py (exact Bailey et al. 2014 E[max_N], R-Papers-014):
#   E[max_N] = (1-g) Z^-1(1-1/N) + g Z^-1(1-1/(N e));  MinBTL(N, SR) = (E[max_N]/SR)^2 years;
#   N_max(T, SR) = largest N with E[max_N] <= SR sqrt(T);  SR_min(N, T) = E[max_N]/sqrt(T).
from statistics import NormalDist
import math
Z = NormalDist().inv_cdf; g = 0.5772156649
def emax(N): return (1-g)*Z(1-1/N) + g*Z(1-1/(N*math.e))
def nmax(T, SR):
    tgt = SR*math.sqrt(T); N = 2
    while emax(N+1) <= tgt: N += 1
    return N
for N in (4, 8, 12, 16):
    print(f"N={N:2d} E[max_N]={emax(N):.4f} MinBTL years at SR 0.5/0.8/1.0: "
          + " / ".join(f"{(emax(N)/s)**2:.2f}" for s in (0.5, 0.8, 1.0))
          + f" | SR_min T=14.0: {emax(N)/math.sqrt(14.0):.3f}  T=5.5: {emax(N)/math.sqrt(5.5):.3f}")
for T in (14.0, 5.5):
    print(T, {SR: nmax(T, SR) for SR in (0.5, 0.6, 0.8, 1.0)})
