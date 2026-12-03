"""Option-surface helpers on ONE quote date's chain slice (pure functions; no store access).

Slice columns (``data.chain_filter`` output): ``root`` (0 = SPX AM monthly, 1 = SPXW PM), ``exp`` (datetime64),
``cp`` (0 = call, 1 = put), ``K``, ``bid``, ``ask``, ``und`` (the snapshot's SPX), ``delta`` (vendor; puts negative),
``iv`` (vendor, decimal).

* Parity forward: the F2-000010 method (docs/knowledge/F2/scripts/f2_000010_basis.py ``forwards_for_expiry``):
  C - P = DF (F - K) fitted on two-sided mids within 2 % of a first-pass forward (the strike minimising |C - P|
  within 5 % of spot); needs >= 4 pairs and a negative slope.
* ATM IV of an expiry = mean of the vendor call / put IVs at the listed strike nearest the forward.
* 25-delta IVs: vendor IV of the call (put) whose vendor delta is nearest +0.25 (-0.25).
* Tenor interpolation: linear in total variance sigma^2 tau between the expiries bracketing the target tenor; if
  the target is not bracketed, the nearest expiry within ``max_gap`` days is used flat, else NaN.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

AM_OFFSET_DAYS = 6.5 / 24.0       # an AM-settled expiry settles ~6.5 h before the 16:00 snapshot time of day


def mid(bid: np.ndarray, ask: np.ndarray) -> np.ndarray:
    """Two-sided mid; NaN unless 0 < bid <= ask."""
    bid = np.asarray(bid, float)
    ask = np.asarray(ask, float)
    ok = (bid > 0) & (ask > 0) & (ask >= bid)
    return np.where(ok, 0.5 * (bid + ask), np.nan)


def tau_years(dte_days: float, root: int) -> float:
    return max(dte_days - (AM_OFFSET_DAYS if root == 0 else 0.0), 0.5 / 24.0) / 365.0


def parity_forward(K: np.ndarray, call_mid: np.ndarray, put_mid: np.ndarray, S: float) -> tuple[float, float]:
    """(F, DF) from aligned strike / call mid / put mid arrays (NaN mids allowed). NaN, NaN when not identifiable."""
    K = np.asarray(K, float)
    d = np.asarray(call_mid, float) - np.asarray(put_mid, float)
    ok = np.isfinite(d)
    K, d = K[ok], d[ok]
    if len(K) < 4 or not (np.isfinite(S) and S > 0):
        return float("nan"), float("nan")
    near = np.abs(K / S - 1.0) <= 0.05
    if not near.any():
        return float("nan"), float("nan")
    j = np.flatnonzero(near)[np.argmin(np.abs(d[near]))]
    F0 = K[j] + d[j]
    sel = np.abs(K / F0 - 1.0) <= 0.02
    if sel.sum() < 4:
        return float("nan"), float("nan")
    A = np.column_stack([np.ones(sel.sum()), K[sel]])
    (a, b), *_ = np.linalg.lstsq(A, d[sel], rcond=None)
    if not b < 0:
        return float("nan"), float("nan")
    return float(-a / b), float(-b)


def expiry_table(sl: pd.DataFrame, date: pd.Timestamp) -> pd.DataFrame:
    """Per expiry of the slice: root, dte, tau, F, DF, atm_iv, iv_c25, iv_p25, K_atm."""
    rows = []
    S = float(np.nanmedian(sl["und"].to_numpy(float))) if len(sl) else float("nan")
    for (root, exp), g in sl.groupby(["root", "exp"], sort=True):
        c = g[g["cp"] == 0].drop_duplicates("K").set_index("K")
        p = g[g["cp"] == 1].drop_duplicates("K").set_index("K")
        Ks = np.intersect1d(c.index.to_numpy(float), p.index.to_numpy(float))
        F, DF = parity_forward(Ks, mid(c.loc[Ks, "bid"], c.loc[Ks, "ask"]), mid(p.loc[Ks, "bid"], p.loc[Ks, "ask"]), S)
        dte = int((pd.Timestamp(exp) - date).days)
        ref = F if np.isfinite(F) else S
        atm = float("nan")
        Katm = float("nan")
        if len(Ks) and np.isfinite(ref):
            Katm = float(Ks[np.argmin(np.abs(Ks - ref))])
            ivs = [float(x) for x in (c.at[Katm, "iv"], p.at[Katm, "iv"]) if np.isfinite(x) and x > 0]
            atm = float(np.mean(ivs)) if ivs else float("nan")
        rows.append({"root": int(root), "exp": pd.Timestamp(exp), "dte": dte, "tau": tau_years(dte, int(root)),
                     "F": F, "DF": DF, "S": S, "atm_iv": atm, "K_atm": Katm,
                     "iv_c25": _delta_iv(c, 0.25), "iv_p25": _delta_iv(p, -0.25)})
    return pd.DataFrame(rows)


def _delta_iv(side: pd.DataFrame, target: float) -> float:
    d = side["delta"].to_numpy(float)
    iv = side["iv"].to_numpy(float)
    ok = np.isfinite(d) & np.isfinite(iv) & (iv > 0) & (np.abs(d) < 0.999)
    if not ok.any():
        return float("nan")
    j = np.argmin(np.abs(d[ok] - target))
    if abs(d[ok][j] - target) > 0.10:
        return float("nan")
    return float(iv[ok][j])


def interp_tenor(tab: pd.DataFrame, days: float, col: str = "atm_iv", max_gap: float = 5.0) -> float:
    """Sigma at ``days`` calendar days, linear in total variance between the bracketing expiries."""
    t = tab[np.isfinite(tab[col].to_numpy(float)) & (tab["dte"] > 0)].sort_values("dte")
    if t.empty:
        return float("nan")
    x = t["dte"].to_numpy(float)
    s = t[col].to_numpy(float)
    lo, hi = x <= days, x >= days
    if lo.any() and hi.any():
        i, j = np.flatnonzero(lo)[-1], np.flatnonzero(hi)[0]
        if x[i] == x[j]:
            return float(s[i])
        w_i, w_j = s[i] ** 2 * x[i], s[j] ** 2 * x[j]
        w = w_i + (w_j - w_i) * (days - x[i]) / (x[j] - x[i])
        return float(math.sqrt(w / days)) if w > 0 else float("nan")
    k = int(np.argmin(np.abs(x - days)))
    return float(s[k]) if abs(x[k] - days) <= max_gap else float("nan")


def nearest_tenor_row(tab: pd.DataFrame, days: float, root: int | None = None) -> pd.Series | None:
    t = tab if root is None else tab[tab["root"] == root]
    t = t[t["dte"] > 0]
    if t.empty:
        return None
    return t.iloc[int(np.argmin(np.abs(t["dte"].to_numpy(float) - days)))]


def surface_stats(sl: pd.DataFrame, date: pd.Timestamp) -> dict:
    """The per-date surface features (all NaN-safe)."""
    tab = expiry_table(sl, date)
    out = {"atm30": float("nan"), "atm7": float("nan"), "rr25": float("nan"), "bf25": float("nan"),
           "rq30": float("nan"), "n_exp": int(len(tab))}
    if tab.empty:
        return out
    mon = tab[tab["root"] == 0]
    out["atm30"] = interp_tenor(mon, 30.0)
    out["atm7"] = interp_tenor(tab[tab["dte"] <= 14], 7.0, max_gap=3.0)
    r = nearest_tenor_row(mon, 30.0)
    if r is not None and abs(r["dte"] - 30) <= 15:
        if np.isfinite(r["iv_c25"]) and np.isfinite(r["iv_p25"]):
            out["rr25"] = float(r["iv_c25"] - r["iv_p25"])
            if np.isfinite(r["atm_iv"]):
                out["bf25"] = float(0.5 * (r["iv_c25"] + r["iv_p25"]) - r["atm_iv"])
        if np.isfinite(r["F"]) and r["S"] > 0:
            out["rq30"] = float(math.log(r["F"] / r["S"]) / r["tau"])
    return out


def surface_by_date(chain: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for d, sl in chain.groupby("date", sort=True):
        rows.append({"date": pd.Timestamp(d), **surface_stats(sl, pd.Timestamp(d))})
    return pd.DataFrame(rows).set_index("date") if rows else pd.DataFrame()


# --------------------------------------------------------------------------------------------- Black-Scholes
def bs_delta(S: float, K: float, tau: float, sig: float, call: bool, F: float | None = None) -> float:
    """Forward-measure Black delta (no discounting of the delta; adequate for a daily hedge ratio)."""
    if not (S > 0 and K > 0 and tau > 0 and sig > 0):
        return float("nan")
    Fw = F if F is not None and np.isfinite(F) and F > 0 else S
    d1 = (math.log(Fw / K) + 0.5 * sig * sig * tau) / (sig * math.sqrt(tau))
    n = 0.5 * (1.0 + math.erf(d1 / math.sqrt(2.0)))
    return n if call else n - 1.0


def bs_price(F: float, K: float, tau: float, sig: float, call: bool, DF: float = 1.0) -> float:
    if tau <= 0 or sig <= 0:
        return DF * max((F - K) if call else (K - F), 0.0)
    sd = sig * math.sqrt(tau)
    d1 = (math.log(F / K) + 0.5 * sd * sd) / sd
    d2 = d1 - sd
    N = lambda z: 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))  # noqa: E731
    return DF * (F * N(d1) - K * N(d2)) if call else DF * (K * N(-d2) - F * N(-d1))
