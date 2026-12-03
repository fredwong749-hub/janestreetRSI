"""Learning targets of the volatility agent (pure functions of the base frame).

Row i = decision session D. The trade is entered at the NEXT session E = row i + 1 (16:00 snapshot), so every
target is measured from E's close; ``HORIZON[name]`` is the last row whose data the label uses, relative to i (the
CPCV purge uses ``t1[i] = i + HORIZON``). Realised variance is close-to-close (the delta-hedged straddle's P&L is a
function of close-to-close moves at the hedge times), annualised with 252.

* **T1** ``t1_vrp22`` = ln( (252/22) sum_{E+1..E+22} r^2 / atm30(E)^2 ): the 30-day variance-premium sign and size
  (negative = implied above realised). Payoffs it touches: the ATM straddle (P1) and the 25-delta put spread (P3).
  Killed cards on that mechanism: F1-000003 / F1-000003r (delta-hedged ATM SPX straddle sized by a HAR gap:
  cost-dominated, one era), F3-000005 (the premium is NOT at the money: sigma_ATM^2 - RV t -0.39; it sits in the
  wing), F3-000006 / 06r (wing strip, t 1.35 on 2022-25).
* **T2** ``t2_vrp5`` = ln( (252/5) sum_{E+1..E+5} r^2 / atm7(E)^2 ): next-5-session realised vs 7-day implied
  variance. Payoff: the SPXW weekly straddle to the Friday PM settlement (P2). Killed cards: F3-000009 (SET-eve
  premium, cost-dominated m0 1.81), F3-000011 (event-spanning SPXW variance, t 0.56), F3-000013 (last-day SPXW put
  premium, t 0.47).
* **T3** ``t3_absret_bucket`` = bucket of |r_{E+1}| / sigma_22(D) (0: < 0.5, 1: [0.5, 1.5), 2: >= 1.5), sigma_22 the
  trailing 22-session RMS of (RTH RV + overnight r^2). Defined and tested but NOT fitted in the 16-configuration
  grid (it would need a third target column and break the 16 cap); payoff it would touch: one-night straddles (the
  F3-000013 / F3-000009 family above).

The atm30 / atm7 denominators come from the E chain (``surface.py``); a missing denominator gives NaN (no fill).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ANN = 252.0
HORIZON = {"t1_vrp22": 23, "t2_vrp5": 6, "t3_absret_bucket": 2}
FITTED = ("t1_vrp22", "t2_vrp5")


def _fwd_sum(x: pd.Series, start: int, n: int) -> pd.Series:
    """sum_{j=start}^{start+n-1} x[i + j] aligned at i; NaN when any term is missing / beyond the end."""
    return pd.concat([x.shift(-(start + j)) for j in range(n)], axis=1).sum(axis=1, min_count=n)


def compute(base: pd.DataFrame) -> pd.DataFrame:
    close = base["close"].astype(float)
    r = np.log(close / close.shift(1))
    r2 = r * r
    atm30_E = base["atm30"].astype(float).shift(-1)
    atm7_E = base["atm7"].astype(float).shift(-1)
    rv22 = _fwd_sum(r2, 2, 22) * (ANN / 22.0)
    rv5 = _fwd_sum(r2, 2, 5) * (ANN / 5.0)
    t1 = np.log(rv22 / atm30_E.where(atm30_E > 0) ** 2)
    t2 = np.log(rv5 / atm7_E.where(atm7_E > 0) ** 2)
    on2 = np.log(base["open"].astype(float) / close.shift(1)) ** 2
    sig = np.sqrt((base["rv"].astype(float) + on2).rolling(22, min_periods=22).mean())
    z = r.shift(-2).abs() / sig
    t3 = pd.Series(np.where(z.isna(), np.nan, np.where(z < 0.5, 0.0, np.where(z < 1.5, 1.0, 2.0))), index=base.index)
    return pd.DataFrame({"t1_vrp22": t1.replace([np.inf, -np.inf], np.nan),
                         "t2_vrp5": t2.replace([np.inf, -np.inf], np.nan), "t3_absret_bucket": t3}, index=base.index)


def t1_index(n: int, target: str) -> np.ndarray:
    """CPCV label-window ends: ``t1[i] = min(i + HORIZON, n - 1)``."""
    return np.minimum(np.arange(n) + HORIZON[target], n - 1)
