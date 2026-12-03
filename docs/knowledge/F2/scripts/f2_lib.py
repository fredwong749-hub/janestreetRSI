"""F2 panel data plumbing (Lead). Reads ONLY through ``src.data.store.Store.as_of``; never a backtest, never a
strategy, never a registered feature. Everything is as-of the public cutoff 2025-06-30 23:59:59 UTC.

Provides:
* ``load_spx``: SPX 1-minute RTH closes with New York date and minute-of-day (09:30 = 570 ... 16:00 = 960).
* ``load_es``: ES.c.0 1-minute bars (rth + eth), New York date, minute-of-day, contract_id.
* ``minute_px``: per NY date, the close of the bar labelled exactly ``m`` minutes (NaN if missing).
* ``first_open_at_or_after``: per NY date, the OPEN of the first bar labelled >= ``m`` within [m, m + slack] (the
  engine's fill price for a market order visible just before bar m) and its label.
Memory: peak ~4 GB RSS (the Store's in-memory index of the 5.2 M-row ES table dominates). Wall: ~5 s.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))
from src.data.store import Store  # noqa: E402

CUTOFF = pd.Timestamp("2025-06-30T23:59:59Z")
STORE_ROOT = "/home/fredw/quant/quant-vol-rsi/data/canonical"   # main checkout; this worktree's data/canonical is empty
NY = "America/New_York"
PV = 50.0              # ES point value, USD
FEES_SIDE = 2.33       # configs/costs.yaml ES fees per contract per side (1.38 + 0.10 + 0.85), ASSUMED
HALF_SPREAD = {"rth_open": 1.0 * 0.25, "rth_mid": 0.5 * 0.25, "rth_close": 0.75 * 0.25, "eth": 1.0 * 0.25}  # index pts
STRESS = {
    "2018-02 Volmageddon": ("2018-01-29", "2018-03-02"),
    "2020-03 Covid": ("2020-02-19", "2020-04-03"),
    "2022 bear": ("2022-01-03", "2022-12-30"),
    "2024-08 carry unwind": ("2024-07-31", "2024-08-09"),
    "2025-04 tariff": ("2025-04-01", "2025-04-30"),
}


def store() -> Store:
    return Store(STORE_ROOT)


def _ny_cols(df: pd.DataFrame) -> pd.DataFrame:
    df["event_time"] = pd.to_datetime(df["event_time"], utc=True)
    local = df["event_time"].dt.tz_convert(NY)
    df["date"] = local.dt.tz_localize(None).dt.normalize()
    df["mod"] = (local.dt.hour * 60 + local.dt.minute).astype("int32")
    return df


def load_spx(st: Store) -> pd.DataFrame:
    df = st.as_of(CUTOFF, "SPX", ["open", "close", "session_phase"], table="bars_1m")
    df = df[df["session_phase"] == "rth"][["event_time", "open", "close"]].reset_index(drop=True).copy()
    return _ny_cols(df).sort_values("event_time").reset_index(drop=True)


def load_es(st: Store) -> pd.DataFrame:
    df = st.as_of(CUTOFF, "ES.c.0", ["open", "close", "volume", "contract_id", "session_phase"], table="bars_1m")
    df = df[df["session_phase"].isin(["rth", "eth"])].reset_index(drop=True)
    df = df[["event_time", "open", "close", "volume", "contract_id", "session_phase"]].copy()
    df = _ny_cols(df).sort_values("event_time").reset_index(drop=True)
    df["session_phase"] = df["session_phase"].astype("category")
    df["contract_id"] = df["contract_id"].astype("category")
    # ES bars after 16:00 ET belong to the NEXT trade date's venue session, but the panel keeps the NY calendar date
    # and the minute-of-day; callers choose windows explicitly.
    return df


def minute_px(df: pd.DataFrame, m: int, field: str = "close") -> pd.Series:
    """Per NY date: ``field`` of the bar labelled exactly minute-of-day ``m``; NaN when that bar is missing."""
    x = df[df["mod"] == m]
    return x.groupby("date")[field].first()


def first_open_at_or_after(df: pd.DataFrame, m: int, slack: int = 5, phases: tuple[str, ...] = ("rth", "eth")) -> pd.DataFrame:
    """Per NY date: the OPEN and label of the first bar with minute-of-day in [m, m + slack] in the given phases."""
    x = df[(df["mod"] >= m) & (df["mod"] <= m + slack) & (df["session_phase"].isin(phases))]
    g = x.sort_values("event_time").groupby("date").first()
    return g[["open", "mod", "contract_id", "session_phase"]].rename(columns={"open": "px", "mod": "label"})


def sharpe(x: pd.Series) -> float:
    x = x.dropna()
    return float(x.mean() / x.std(ddof=1) * np.sqrt(252)) if len(x) > 2 and x.std(ddof=1) > 0 else float("nan")


def max_dd(pnl: pd.Series, base: float) -> float:
    eq = pnl.fillna(0).cumsum()
    return float(((eq.cummax() - eq) / base).max())


def rescale_to_vol(pnl: pd.Series, base: float, target: float = 0.10) -> pd.Series:
    """Scale daily PnL so the full-sample realised vol of pnl/base is ``target`` (the D9 convention used in F1/F3)."""
    r = pnl / base
    s = r.std(ddof=1) * np.sqrt(252)
    return pnl * (target / s) if s > 0 else pnl


def nw_t(x: np.ndarray, lags: int = 5) -> float:
    """Newey-West t-statistic of the mean of ``x``."""
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 10:
        return float("nan")
    u = x - x.mean()
    s = float(np.dot(u, u))
    for k in range(1, lags + 1):
        w = 1.0 - k / (lags + 1.0)
        s += 2.0 * w * float(np.dot(u[k:], u[:-k]))
    se = np.sqrt(s) / n
    return float(x.mean() / se) if se > 0 else float("nan")


def ols_hac(y: np.ndarray, X: np.ndarray, lags: int = 5) -> tuple[np.ndarray, np.ndarray]:
    """OLS with Newey-West (Bartlett) standard errors. Returns (beta, t)."""
    y = np.asarray(y, float)
    X = np.asarray(X, float)
    ok = ~(np.isnan(y) | np.isnan(X).any(axis=1))
    y, X = y[ok], X[ok]
    n, k = X.shape
    XtX_inv = np.linalg.pinv(X.T @ X)
    b = XtX_inv @ X.T @ y
    u = y - X @ b
    S = (X * u[:, None]).T @ (X * u[:, None])
    for L in range(1, lags + 1):
        w = 1.0 - L / (lags + 1.0)
        G = (X[L:] * u[L:, None]).T @ (X[:-L] * u[:-L, None])
        S += w * (G + G.T)
    V = XtX_inv @ S @ XtX_inv
    se = np.sqrt(np.diag(V))
    return b, b / se


def fmt(df: pd.DataFrame, floatfmt: str = "{:.3f}") -> str:
    d = df.copy()
    for c in d.columns:
        if d[c].dtype.kind == "f":
            d[c] = d[c].map(lambda v: "" if pd.isna(v) else floatfmt.format(v))
    cols = [str(d.index.name or "")] + [str(c) for c in d.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for i, row in d.iterrows():
        lines.append("| " + " | ".join([str(i)] + [str(v) for v in row.tolist()]) + " |")
    return "\n".join(lines)


if __name__ == "__main__":   # coverage check only (no strategy statistics)
    import resource
    import time

    t0 = time.time()
    st = store()
    spx = load_spx(st)
    print("SPX rows", len(spx), "days", spx["date"].nunique(), spx["date"].min().date(), spx["date"].max().date(), f"{time.time()-t0:.0f}s")
    es = load_es(st)
    print("ES rows", len(es), "days", es["date"].nunique(), es["date"].min().date(), es["date"].max().date(), f"{time.time()-t0:.0f}s")
    print("ES phases", es["session_phase"].value_counts().to_dict())
    print("maxrss GB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6)
    for m in (570, 599, 600, 929, 930, 959, 960):
        print("SPX bars at minute", m, int((spx["mod"] == m).sum()), " ES", int((es["mod"] == m).sum()))
