"""Pure arithmetic (no data): the smallest annual Sharpe at which a backtest of L years meets D7's MinTRL line at
SR* = 0 (judge reading, alpha 0.05, Gaussian), and the MinBTL-implied trial cap, using src/backtest/stats/minbtl.py."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from src.backtest.stats.minbtl import min_track_record_length, max_trials_for_length, min_backtest_length_years

def min_sr_for_years(years: float, periods_per_year: int = 252) -> float:
    lo, hi = 0.01, 5.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if min_track_record_length(mid / np.sqrt(periods_per_year), 0.0) / periods_per_year <= years:
            hi = mid
        else:
            lo = mid
    return hi

print("# d7_arith.py output (pure arithmetic; run 2026-11-12)\n")
print("| sample | years | min annual SR for MinTRL <= L (daily) | (monthly) | max independent trials N at SR 0.5 (MinBTL) | at SR 0.8 | at SR 1.0 |")
print("|---|---|---|---|---|---|---|")
for lab, yrs in [("OPRA 2023-01..2025-06", 2.5), ("OPRA 2020-01..2025-06", 5.5), ("OPRA 2013-04..2025-06 (catalog start)", 12.25),
                 ("VX settles 2013-05..2025-06", 12.1), ("ES 2010-06..2025-06", 15.1), ("SPX/VIX 2008-01..2025-06", 17.5)]:
    print(f"| {lab} | {yrs} | {min_sr_for_years(yrs):.2f} | {min_sr_for_years(yrs, 12):.2f} | {max_trials_for_length(yrs, 0.5)} | {max_trials_for_length(yrs, 0.8)} | {max_trials_for_length(yrs, 1.0)} |")
print()
print("MinBTL(N=3, SR) years (one hypothesis, default budget 3 trials): " + ", ".join(f"SR {s}: {min_backtest_length_years(3, s):.2f}" for s in [0.5, 0.7, 0.8, 1.0, 1.4]))
print("MinBTL(N=1, SR) = 0 by construction (E[max_1] = 0): a single pre-registered trial is bound by MinTRL only.")
