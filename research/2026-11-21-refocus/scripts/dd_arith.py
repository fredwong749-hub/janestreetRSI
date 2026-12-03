"""Pure arithmetic (no data): Gaussian and crash-mixture max-drawdown by Sharpe and vol target, 15 years.
Run: uv run python research/2026-11-21-refocus/scripts/dd_arith.py > research/2026-11-21-refocus/scripts/dd_arith_out.txt
"""
import numpy as np
rng = np.random.default_rng(20261121)
T_days = 15 * 252
n_paths = 4000
def mdd(paths):
    cum = np.cumsum(paths, axis=1)
    peak = np.maximum.accumulate(cum, axis=1)
    return (peak - cum).max(axis=1)
print("Gaussian daily returns, 15 y, 4000 paths; max drawdown in % of (arithmetic) NAV at the vol target")
print("SR   vol   median_MDD  p95_MDD  P(MDD>15%)  P(MDD>30%)  ann_ret")
for sr in (0.5, 0.8, 1.0, 1.5, 2.0, 4.0):
    for vol in (0.10, 0.20, 0.40):
        mu = sr * vol / 252
        sd = vol / np.sqrt(252)
        r = rng.normal(mu, sd, size=(n_paths, T_days))
        d = mdd(r)
        print(f"{sr:4.1f} {vol:5.2f} {np.median(d)*100:9.1f} {np.percentile(d,95)*100:8.1f} {np.mean(d>0.15):10.2f} {np.mean(d>0.30):10.2f} {sr*vol*100:8.1f}")
print()
print("Short-vol mixture: 2 crash days/yr drawing -2.5 sigma_daily*k, k so that skew ~ -2; same SR, same total vol")
print("SR   vol   median_MDD  p95_MDD  P(MDD>15%)  skew")
for sr in (0.5, 1.0, 2.0):
    for vol in (0.10, 0.20, 0.40):
        sd = vol / np.sqrt(252)
        p_crash = 2 / 252
        crash = -8.0 * sd                      # 8 daily sigmas, ~ the 2018-02 / 2020-03 scale for a short-vol book
        var_crash = p_crash * crash**2 - (p_crash*crash)**2
        sd_norm = np.sqrt(max(sd**2 - var_crash, 1e-12))
        mu = sr * vol / 252 - p_crash * crash
        r = rng.normal(mu, sd_norm, size=(n_paths, T_days))
        hit = rng.random(size=(n_paths, T_days)) < p_crash
        r = r + hit * crash
        d = mdd(r)
        sk = np.mean(((r - r.mean())/r.std())**3)
        print(f"{sr:4.1f} {vol:5.2f} {np.median(d)*100:9.1f} {np.percentile(d,95)*100:8.1f} {np.mean(d>0.15):10.2f} {sk:6.2f}")
print()
print("Required net Sharpe for 40%/yr at vol v: 0.40/v -> 10% 4.0 | 15% 2.67 | 20% 2.0 | 30% 1.33 | 40% 1.0")
print("Sharpe standard error over T years (iid): 1/sqrt(T) -> 5 y 0.45 | 10 y 0.32 | 15 y 0.26")
