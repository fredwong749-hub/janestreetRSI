"""Shared plumbing of task RSI-PANEL-002 (F3-000010 event straddle; SPXW probe). Lead stand-in, NOT the engine, NOT a
backtest, NOT a strategy, NOT a registered feature. Written AFTER the R1 card (eaeef2c) and the Critic's R2 KILL rules
(a9d8d7a); nothing in those commits is changed here.

Every read goes through ``src.data.store.Store.as_of`` on the main-checkout canonical store rebuilt at master 3354e6d
(snapshot c8932b486a63..., the first with ``options_eod``), every read as-of <= 2025-06-30 23:59:59 UTC. Option pricing,
NW t, SR helpers come from ``rsi_panel1_lib`` (Black-76 on the forward, r = q = 0, calendar time / 365).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rsi_panel1_lib as L  # noqa: E402

Store = L.Store
STORE_ROOT = L.STORE_ROOT
SNAPSHOT = "c8932b486a636bd1521424be89fbd6e57d002f2b1577efcdf4509ce0e50a5955"
CUTOFF = L.CUTOFF
NY = L.NY
OPT_FEE = L.OPT_FEE          # USD per contract per side (costs-1.3.0 SPXO)
ES_SIDE = L.ES_SIDE          # USD per ES contract per side (1 tick half spread + fees)


def open_store() -> Store:
    st = Store(STORE_ROOT)
    assert SNAPSHOT in st.snapshots(), f"snapshot {SNAPSHOT[:12]} not in the store registry"
    return st


def spx_closes(st: Store, start: str) -> pd.Series:
    """last SPX RTH 1-minute bar close per NY session (bars labelled by their start minute)."""
    b = st.as_of(CUTOFF, "SPX", ["close", "session_phase"], table="bars_1m")
    et = pd.to_datetime(b["event_time"], utc=True)
    assert (et <= CUTOFF).all()
    keep = (et >= pd.Timestamp(start, tz="UTC")) & (b["session_phase"].astype(str) == "rth")
    b = b[keep.to_numpy()]
    loc = pd.to_datetime(b["event_time"], utc=True).dt.tz_convert(NY).dt.tz_localize(None)
    s = pd.Series(b["close"].astype(float).to_numpy(), index=loc.to_numpy()).sort_index()
    return s.groupby(s.index.normalize()).last()


def releases(st: Store) -> pd.DataFrame:
    """macro_events: one row per release with NY date D, type, scheduled flag, event_ts and available_ts (UTC)."""
    m = st.as_of(CUTOFF, ["MACRO.FOMC", "MACRO.CPI", "MACRO.NFP"], ["event", "event_ts", "scheduled"], table="macro_events")
    ets = pd.to_datetime(m["event_ts"], utc=True)
    out = pd.DataFrame({"type": m["instrument_id"].str.split(".").str[1].to_numpy(),
                        "scheduled": m["scheduled"].astype(bool).to_numpy(),
                        "event_ts": ets.to_numpy(),
                        "available_ts": pd.to_datetime(m["available_ts"], utc=True).to_numpy(),
                        "D": ets.dt.tz_convert(NY).dt.tz_localize(None).dt.normalize().to_numpy()})
    return out.sort_values("D").reset_index(drop=True)


def tick(p: float) -> float:
    return 0.10 if p >= 3.0 else 0.05


def proxy_half_spread(price: float) -> float:
    """costs-1.3.0 SPXO daily-row proxy half spread in index points per contract (rth_open bucket)."""
    return max(2.0 * tick(price), 0.02 * price)


def sqrt_impact(price: float, sigma: float, adv: float) -> float:
    """costs-1.3.0 sqrt_toth, Y = 1, q = 1 lot: sigma * sqrt(1 / ADV) * price (index points)."""
    return 1.0 * sigma * math.sqrt(1.0 / max(adv, 1.0)) * price


def hist_adv_sigma(closes: np.ndarray, vols: np.ndarray) -> tuple[float, float]:
    """engine ADV (mean volume of the last 20 rows) and sigma (sd of daily log close changes, floor 0.05)."""
    c = closes[-20:]; v = vols[-20:]
    adv = float(np.mean(v)) if len(v) else 0.0
    c = c[c > 0]
    sig = max(float(np.std(np.diff(np.log(c)), ddof=1)), 0.05) if len(c) >= 3 else 0.05
    return adv, sig


def iv(price: float, F: float, K: float, tau: float, call: bool) -> float:
    return float(L.implied_vol(np.array([price]), F, np.array([K]), tau, call)[0])


def straddle_delta(F: float, K: float, tau: float, sc: float, sp: float) -> float:
    return float(L.b76_delta(F, K, tau, sc, True)) + float(L.b76_delta(F, K, tau, sp, False))


def straddle_vega(F: float, K: float, tau: float, sig: float) -> float:
    """d(straddle)/d(sigma) per 1.00 of vol = 2 * F * phi(d1) * sqrt(tau)."""
    v = sig * math.sqrt(tau)
    d1 = (math.log(F / K) + 0.5 * v * v) / v
    return 2.0 * F * math.exp(-0.5 * d1 * d1) / math.sqrt(2 * math.pi) * math.sqrt(tau)


def hac_dummy(y: np.ndarray, dummy: np.ndarray, lags: int = 2) -> tuple[float, float, float]:
    """OLS y = a + b*dummy (rows in date order), Newey-West(lags) se on b. Returns (b, t, a)."""
    y = np.asarray(y, float); d = np.asarray(dummy, float)
    ok = np.isfinite(y)
    y, d = y[ok], d[ok]
    X = np.c_[np.ones_like(d), d]
    XtX_inv = np.linalg.inv(X.T @ X)
    beta = XtX_inv @ X.T @ y
    e = y - X @ beta
    n = len(y)
    S = (X * e[:, None]).T @ (X * e[:, None])
    for l in range(1, lags + 1):
        w = 1.0 - l / (lags + 1.0)
        G = (X[l:] * e[l:, None]).T @ (X[:-l] * e[:-l, None])
        S += w * (G + G.T)
    V = XtX_inv @ S @ XtX_inv
    se = math.sqrt(V[1, 1]) if V[1, 1] > 0 else float("nan")
    return float(beta[1]), float(beta[1] / se) if se == se and se > 0 else float("nan"), float(beta[0])


def fmt(x: float, d: int = 4) -> str:
    return "nan" if x is None or not np.isfinite(x) else f"{x:+.{d}f}"


# ------------------------------------------------------------------------------------------------ options_eod (SPXW)
EOD_FIELDS = ["bid", "ask", "close", "volume", "open_interest", "strike", "cp_flag", "expiry_date", "settlement_time",
              "option_root"]


def load_eod(st: Store, root: str, exp_lo: str, exp_hi: str) -> pd.DataFrame:
    """every `options_eod` row of ``root`` (SPX or SPXW) with expiry in [exp_lo, exp_hi]; date = session (UTC date of
    event_time), visible at date + 1 00:00:01 UTC (asserted)."""
    lo, hi = pd.Timestamp(exp_lo), pd.Timestamp(exp_hi)
    ids = [i for i in st.instruments("options_eod")
           if i.startswith(f"SPXO.{root}.") and lo <= pd.Timestamp(i.split(".")[2]) <= hi]
    df = st.as_of(CUTOFF, ids, EOD_FIELDS, table="options_eod")
    ev = pd.to_datetime(df["event_time"], utc=True)
    av = pd.to_datetime(df["available_ts"], utc=True)
    assert (ev <= CUTOFF).all() and (av <= CUTOFF).all()
    date = ev.dt.tz_localize(None).dt.normalize()
    assert ((av - pd.to_datetime(date).dt.tz_localize("UTC")) >= pd.Timedelta(days=1)).all(), "EOD row visible same day"
    out = pd.DataFrame({
        "id": df["instrument_id"].to_numpy(), "date": date.to_numpy(),
        "exp": pd.to_datetime(df["instrument_id"].str.split(".").str[2]).to_numpy(),
        "cp": df["cp_flag"].astype(str).to_numpy(), "K": df["strike"].astype(float).to_numpy(),
        "bid": pd.to_numeric(df["bid"], errors="coerce").to_numpy(),
        "ask": pd.to_numeric(df["ask"], errors="coerce").to_numpy(),
        "close": pd.to_numeric(df["close"], errors="coerce").to_numpy(),
        "volume": pd.to_numeric(df["volume"], errors="coerce").fillna(0).to_numpy(),
        "oi": pd.to_numeric(df["open_interest"], errors="coerce").to_numpy(),
        "settle": df["settlement_time"].astype(str).to_numpy(),
    })
    out["mid"] = np.where((out["bid"] > 0) & (out["ask"] > 0), 0.5 * (out["bid"] + out["ask"]), np.nan)
    return out


def atm_quad(day_rows: pd.DataFrame, e1, e2, X: float):
    """strike nearest the E2 parity forward with bid > 0 and ask > 0 on C/P x E1/E2 (searched within +-3 % of X).
    Returns (K, {(exp, cp): (mid, bid, ask, id)}, F1, F2) or None."""
    r = day_rows[(day_rows["exp"].isin([e1, e2])) & day_rows["mid"].notna()]
    r = r[(r["K"] / X - 1).abs() <= 0.03]
    piv = r.pivot_table(index="K", columns=["exp", "cp"], values="mid", aggfunc="first")
    need = [(e1, "C"), (e1, "P"), (e2, "C"), (e2, "P")]
    if not all(c in piv.columns for c in need):
        return None
    piv = piv[need].dropna()
    if piv.empty:
        return None
    k0 = piv.index[np.argmin(np.abs(piv.index - X))]
    F2 = k0 + piv.loc[k0, (e2, "C")] - piv.loc[k0, (e2, "P")]
    K = piv.index[np.argmin(np.abs(piv.index - F2))]
    F1 = K + piv.loc[K, (e1, "C")] - piv.loc[K, (e1, "P")]
    F2 = K + piv.loc[K, (e2, "C")] - piv.loc[K, (e2, "P")]
    legs = {}
    for e, cp in need:
        x = r[(r["exp"] == e) & (r["cp"] == cp) & (r["K"] == K)].iloc[0]
        legs[(e, cp)] = (float(x["mid"]), float(x["bid"]), float(x["ask"]), x["id"])
    return float(K), legs, float(F1), float(F2)


def tau_days(t_from: pd.Timestamp, t_to: pd.Timestamp) -> float:
    return (t_to - t_from).total_seconds() / 86400.0 / 365.0
