"""F3 panel data plumbing (Lead). Reads ONLY through ``src.data.store.Store.as_of``; never a backtest, never a
strategy, never a registered feature. Everything is as-of the public cutoff 2025-06-30 23:59:59 UTC.

Provides, from the Cboe per-contract VX daily rows (instruments ``VX.F.<expiry>``):
* ``vx_panel``: long frame (day, contract, expiry, open, high, low, close, settle, volume, open_interest, dte)
* ``front_months``: per trade date D the eligible contracts (expiry > D) ranked 0..k, i.e. the store's
  continuous-series roll rule (``src.data.futures_calendar.splice``: a contract leaves the series ON its expiry date)
* ``held_returns``: settle-to-settle (and open-to-settle) changes of the SAME contract, so a position held across a
  roll pays the two-leg roll cost explicitly instead of booking the calendar spread (engine 'Rolls' convention)
* ``vix``: VIX close by date; ``spx_rv``: SPX RTH realized variance by session (via the F1 helpers)
Memory: < 1 GB. Wall: a few seconds (VX) + ~15 s if SPX bars are loaded.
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
PV = 1000.0            # VX point value, USD
FEES_SIDE = 1.70       # configs/costs.yaml VX fees per contract per side (0.75 + 0.10 + 0.85), ASSUMED
HALF_SPREAD_MID = 0.05 * 1.0   # 1 tick half spread rth_mid, index points (ASSUMED)
STRESS = {
    "2018-02 Volmageddon": ("2018-01-29", "2018-03-02"),
    "2020-03 Covid": ("2020-02-19", "2020-04-03"),
    "2022 bear": ("2022-01-03", "2022-12-30"),
    "2024-08 carry unwind": ("2024-07-31", "2024-08-09"),
    "2025-04 tariff": ("2025-04-01", "2025-04-30"),
}


def store() -> Store:
    return Store(STORE_ROOT)


def vx_panel(st: Store) -> pd.DataFrame:
    """Cboe per-contract rows as a long frame, one row per (day, contract); days-to-expiry in calendar days."""
    df = st.as_of(CUTOFF, None, ["open", "high", "low", "close", "settle", "volume", "open_interest"], table="futures_daily")
    df = df[df["source"].astype(str).str.startswith("cboe")].copy()
    df["day"] = pd.to_datetime(df["event_time"], utc=True).dt.tz_localize(None).dt.normalize()
    df["contract"] = df["instrument_id"].astype(str)
    df["expiry"] = pd.to_datetime(df["contract"].str[len("VX.F."):])
    df = df[df["expiry"] > df["day"]]                       # the store's roll rule: gone on the expiry date
    df["dte"] = (df["expiry"] - df["day"]).dt.days
    cols = ["day", "contract", "expiry", "dte", "open", "high", "low", "close", "settle", "volume", "open_interest"]
    out = df[cols].sort_values(["day", "expiry"], kind="stable").reset_index(drop=True)
    out["rank"] = out.groupby("day").cumcount()             # 0 = front (VX.c.0), 1 = second, ...
    return out


def settle_at_expiry(st: Store) -> pd.Series:
    """Final settlement (SOQ) per contract = the Cboe row ON the expiry date (the engine's 'Expiry' rule)."""
    df = st.as_of(CUTOFF, None, ["settle"], table="futures_daily")
    df = df[df["source"].astype(str).str.startswith("cboe")].copy()
    df["day"] = pd.to_datetime(df["event_time"], utc=True).dt.tz_localize(None).dt.normalize()
    df["contract"] = df["instrument_id"].astype(str)
    df["expiry"] = pd.to_datetime(df["contract"].str[len("VX.F."):])
    on = df[df["day"] == df["expiry"]]
    return on.set_index("contract")["settle"].astype(float)


def wide(panel: pd.DataFrame, field: str, rank: int) -> pd.Series:
    """Series by day of ``field`` for the contract of the given rank (0 = front)."""
    p = panel[panel["rank"] == rank]
    return p.set_index("day")[field].astype(float)


def contract_of(panel: pd.DataFrame, rank: int) -> pd.Series:
    return panel[panel["rank"] == rank].set_index("day")["contract"]


def held_returns(panel: pd.DataFrame) -> pd.DataFrame:
    """Per (day, contract): the change of the same contract's settle from the previous trade date, in index points, and
    the open->settle change of the day. NaN when either settle is null (no forward fill) or the previous date is missing."""
    p = panel.sort_values(["contract", "day"]).copy()
    p["settle_prev"] = p.groupby("contract")["settle"].shift(1)
    p["day_prev"] = p.groupby("contract")["day"].shift(1)
    p["d_ss"] = p["settle"] - p["settle_prev"]              # settle(prev) -> settle(day), same contract
    p["d_os"] = p["settle"] - p["open"]                     # open(day) -> settle(day), same contract
    return p


def vix(st: Store) -> pd.Series:
    v = st.as_of(CUTOFF, "VIX", ["close"], table="index_daily")
    idx = pd.to_datetime(v["event_time"], utc=True).dt.tz_localize(None).dt.normalize()
    return pd.Series(v["close"].astype(float).to_numpy(), index=idx, name="vix")


def spx_rv(st: Store) -> pd.Series:
    """RTH realized variance of SPX per NYSE session (sum of squared 1-minute log returns), via the F1 helpers."""
    sys.path.insert(0, str(REPO / "docs/knowledge/F1/scripts"))
    import f1_000001_falsify as F  # noqa: E402
    bars = F.load_spx_rth(st)
    ret = F.intraday_returns(bars)
    d = F.daily_rv(ret, bars)
    return d["rv"].rename("rv")


def sharpe(x: pd.Series) -> float:
    x = x.dropna()
    return float(x.mean() / x.std(ddof=1) * np.sqrt(252)) if len(x) > 2 and x.std(ddof=1) > 0 else float("nan")


def max_dd(pnl: pd.Series, base: float) -> float:
    eq = pnl.fillna(0).cumsum()
    return float(((eq.cummax() - eq) / base).max())


def rescale_to_vol(pnl: pd.Series, base: float, target: float = 0.10) -> pd.Series:
    """Scale daily PnL so that full-sample realised vol of pnl/base is ``target`` (the D9 convention used in F1)."""
    r = pnl / base
    s = r.std(ddof=1) * np.sqrt(252)
    return pnl * (target / s) if s > 0 else pnl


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
    st = store()
    p = vx_panel(st)
    print("rows", len(p), "days", p["day"].nunique(), p["day"].min().date(), p["day"].max().date())
    f = p[p["rank"] == 0]
    print("front: null settle", int(f["settle"].isna().sum()), "null open", int(f["open"].isna().sum()),
          "contract changes (rolls)", int((f["contract"] != f["contract"].shift()).sum() - 1))
    s = p[p["rank"] == 1]
    print("second: null settle", int(s["settle"].isna().sum()), "null open", int(s["open"].isna().sum()))
    print("ranks per day:", p.groupby("day")["rank"].max().describe()[["min", "50%", "max"]].to_dict())
    print("front dte:", f["dte"].describe()[["min", "50%", "max"]].to_dict())
    soq = settle_at_expiry(st)
    print("contracts with a settle on the expiry date", int(soq.notna().sum()), "of", p["contract"].nunique())
    by = f.assign(y=f["day"].dt.year).groupby("y").agg(n=("day", "size"), null_settle=("settle", lambda x: int(x.isna().sum())),
                                                        vol_med=("volume", "median"), oi_med=("open_interest", "median"))
    print(by.to_string())
