"""Shared quote plumbing of task F3-PANEL-006 (F3-000006r, F1-000003r). Lead stand-in, NOT the engine, NOT a strategy.
Written AFTER the R1 cards (d286e63) and the R2 KILL rules (59e9b9f); nothing in those commits is changed here.

Every read goes through ``Store.as_of`` on the main-checkout canonical store (snapshot c596a2d136de..., as-of <=
2025-06-30 23:59:59 UTC; the worktree's ``data/canonical`` holds a tracked .gitkeep, so the store root is passed
explicitly instead of symlinking it). Quotes come from ``options_quotes_marks`` only (open = first sample in [09:31,
09:35] ET, close = last in [16:00, 16:15] ET); bid 0 = no bid. Nothing here reads a trade close as a quote.

Per cycle k (D_k = SET date, E_k = next session, T_k = expiry):
* ``cycle_quotes``: the T_k contracts' close samples of D_k (decision information, visible from D_k 16:15:01 ET) and open /
  close samples of E_k, as strike-aligned arrays (union of quoted strikes); available_ts asserted against the use time.
* ``build_strip_q``: the F3-000006r strip (card items 3-5) on quote qualification.
* ``kns_var``: KNS eq. (23) model-free variance of a strike set at given OTM prices, with the VIX K0 correction.
"""
from __future__ import annotations

import math
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("VRP_CACHE", "/tmp/claude-1000/-home-fredw-orca-workspaces-quant-vol-rsi-f3-panel-6/"
                      "1780edcc-5867-4d68-975c-30ed78877f0b/scratchpad/vrp_cache.pkl")
os.environ.setdefault("WING_CACHE_DIR", "/tmp/claude-1000/-home-fredw-orca-workspaces-quant-vol-rsi-f3-panel-6/"
                      "1780edcc-5867-4d68-975c-30ed78877f0b/scratchpad")
import vrp_options_lib as V  # noqa: E402

SNAPSHOT = "c596a2d136de387ab6fea00b6cb9258a267b7b612c90b3a10f5b19e7df81b4d8"
V.SNAPSHOT = SNAPSHOT
NY = V.NY


def ny_ts(day: pd.Timestamp, hh: int, mm: int) -> pd.Timestamp:
    return pd.Timestamp(day).tz_localize(NY).replace(hour=hh, minute=mm).tz_convert("UTC")


def tau_e(E: pd.Timestamp, T: pd.Timestamp) -> float:
    """calendar years from E_k 09:31 ET (the sale) to T_k 09:30 ET."""
    return (ny_ts(T, 9, 30) - ny_ts(E, 9, 31)).total_seconds() / 86400.0 / 365.0


@dataclass
class CycleQuotes:
    T: pd.Timestamp
    D: pd.Timestamp
    E: pd.Timestamp
    K: np.ndarray                        # union of quoted strikes of T_k on D_k / E_k
    q: dict                              # (sample_key, cp, 'bid'|'ask') -> array over K (NaN = no row)
    n_rows: dict


def cycle_quotes(st, ids: list[str], D: pd.Timestamp, E: pd.Timestamp, T: pd.Timestamp) -> CycleQuotes:
    t_read = ny_ts(E, 16, 20)
    assert t_read <= V.CUTOFF
    df = st.as_of(t_read, ids, ["bid", "ask", "cp_flag", "strike", "sample"], table="options_quotes_marks")
    ev = pd.to_datetime(df["event_time"], utc=True)
    av = pd.to_datetime(df["available_ts"], utc=True)
    assert (av <= t_read).all() and (ev <= V.CUTOFF).all()
    d = ev.dt.tz_convert(NY).dt.tz_localize(None).dt.normalize()
    keep = d.isin([D, E]).to_numpy()
    df = df[keep].reset_index(drop=True)
    d = d[keep].reset_index(drop=True)
    av = av[keep].reset_index(drop=True)
    key = np.where(d == D, "D_", "E_") + df["sample"].astype(str).to_numpy()
    # causality per use: the D close sample is decision information (visible <= D+1 00:00:01 UTC)
    dec = pd.Timestamp(D).tz_localize("UTC") + pd.Timedelta(days=1, seconds=1)
    assert (av[key == "D_close"] <= dec).all()
    K = np.sort(df["strike"].astype(float).unique())
    pos = pd.Index(K)
    q: dict = {}
    n_rows = {}
    for sk in ("D_open", "D_close", "E_open", "E_close"):
        for cp in ("P", "C"):
            m = (key == sk) & (df["cp_flag"].astype(str).to_numpy() == cp)
            x = df[m]
            j = pos.get_indexer(x["strike"].astype(float))
            for f in ("bid", "ask"):
                a = np.full(len(K), np.nan)
                a[j] = x[f].astype(float).to_numpy()
                q[(sk, cp, f)] = a
            n_rows[(sk, cp)] = int(m.sum())
    return CycleQuotes(T, D, E, K, q, n_rows)


def mids(cq: CycleQuotes, sk: str, cp: str) -> np.ndarray:
    b, a = cq.q[(sk, cp, "bid")], cq.q[(sk, cp, "ask")]
    return np.where(np.isfinite(b) & np.isfinite(a), 0.5 * (b + a), np.nan)


def has_bid(cq: CycleQuotes, sk: str, cp: str) -> np.ndarray:
    b = cq.q[(sk, cp, "bid")]
    return np.isfinite(b) & (np.nan_to_num(b) > 0)


def has_ask(cq: CycleQuotes, sk: str, cp: str) -> np.ndarray:
    a = cq.q[(sk, cp, "ask")]
    return np.isfinite(a) & (np.nan_to_num(a) > 0)


def parity_forward_q(cq: CycleQuotes, sk: str, S: float) -> tuple[float, bool]:
    """F = K + m_C - m_P at the quoted strike nearest S with both bids > 0, within +-2 % of S; else (S, False)."""
    both = has_bid(cq, sk, "P") & has_bid(cq, sk, "C")
    ok = np.flatnonzero(both & (np.abs(cq.K / S - 1) <= 0.02))
    if len(ok) == 0:
        return float(S), False
    j = ok[np.argmin(np.abs(cq.K[ok] - S))]
    return float(cq.K[j] + mids(cq, sk, "C")[j] - mids(cq, sk, "P")[j]), True


def delta_I(K: np.ndarray, lo: float | None = None, hi: float | None = None) -> np.ndarray:
    n = len(K)
    if n == 0:
        return np.array([])
    if n == 1:
        return np.array([(hi - lo) if lo is not None else 0.0])
    d = np.empty(n)
    d[1:-1] = 0.5 * (K[2:] - K[:-2])
    if lo is None:
        d[0] = K[1] - K[0]; d[-1] = K[-1] - K[-2]
    else:   # band edges as ends (debate 6 K1), clamped at 0 when a strike lies outside the edge
        d[0] = 0.5 * (K[1] - K[0]) + max(0.0, K[0] - lo); d[-1] = 0.5 * (K[-1] - K[-2]) + max(0.0, hi - K[-1])
    return d


def kns_var(K: np.ndarray, Q: np.ndarray, F: float, tau: float, lo=None, hi=None) -> float:
    """annualised KNS eq. (23) v^L with B = 1: (2 sum Q/K^2 dI - (F/K0 - 1)^2) / tau; NaN with < 2 strikes."""
    o = np.argsort(K); K = K[o]; Q = Q[o]
    ok = np.isfinite(Q)
    K, Q = K[ok], Q[ok]
    if len(K) < 2:
        return float("nan")
    v = 2.0 * float(np.sum(Q / K ** 2 * delta_I(K, lo, hi)))
    below = K[K <= F]
    k0 = 0.0 if len(below) == 0 else (F / below.max() - 1.0) ** 2
    return (v - k0) / tau


def otm_prices(cq: CycleQuotes, sk: str, F: float, Kset: np.ndarray) -> np.ndarray:
    """OTM mid for each strike of Kset (put if K <= F else call) on sample sk; NaN if not quoted."""
    j = pd.Index(cq.K).get_indexer(Kset)
    mp, mc = mids(cq, sk, "P"), mids(cq, sk, "C")
    out = np.full(len(Kset), np.nan)
    for n, (jj, k) in enumerate(zip(j, Kset)):
        if jj >= 0:
            out[n] = mp[jj] if k <= F else mc[jj]
    return out


def adv_at(lad: V.Ladder, i_dec: int, K: np.ndarray, cp: str) -> np.ndarray:
    """engine ADV for a fill after D_k: mean volume of the contract's last 20 options_daily rows dated <= D_k (= the
    last ``adv_incl`` at or before the decision row), mapped onto the quote strike grid; NaN = no row in the window."""
    a = lad.adv_incl[cp][: i_dec + 1]
    last = np.full(a.shape[1], np.nan)
    for i in range(a.shape[0]):
        f = np.isfinite(a[i])
        last[f] = a[i][f]
    j = pd.Index(lad.K).get_indexer(K)
    out = np.full(len(K), np.nan)
    out[j >= 0] = last[j[j >= 0]]
    return out


@dataclass
class QLeg:
    cp: str
    K: float
    sign: int
    qty: int
    kind: str      # 'short' | 'tail'


def build_strip_q(cq: CycleQuotes, lad: V.Ladder, i_dec: int, S: float, h: int = 1, floor: float = 0.80,
                  ceil: float = 1.10, cm: float = 0.01, tail_lo: float = 0.60):
    """F3-000006r card items 2-5 on the D_k close samples (decision information only)."""
    F, par_ok = parity_forward_q(cq, "D_close", S)
    c = cm / F
    K = cq.K
    invK = 1.0 / K
    advP, advC = adv_at(lad, i_dec, K, "P"), adv_at(lad, i_dec, K, "C")
    capS = {"P": np.where(has_bid(cq, "D_close", "P"), np.floor(np.nan_to_num(advP) / 10.0), 0.0),
            "C": np.where(has_bid(cq, "D_close", "C"), np.floor(np.nan_to_num(advC) / 10.0), 0.0)}
    capT = np.where(has_ask(cq, "D_close", "P"), np.floor(np.nan_to_num(advP) / 10.0), 0.0)
    used = {"P": np.zeros(len(K)), "C": np.zeros(len(K))}
    put_band = (K < F) & (K >= floor * F); call_band = (K >= F) & (K <= ceil * F)
    tail_band = (K < floor * F) & (K >= tail_lo * F)

    def assign(u: float, cp: str, mask: np.ndarray, cap: np.ndarray) -> int:
        ok = np.flatnonzero(mask & (used[cp] < cap) & (np.abs(invK - u) <= 1.5 * c))
        if len(ok) == 0:
            return -1
        j = ok[np.argmin(np.abs(invK[ok] - u))]
        used[cp][j] += 1
        return int(j)

    tp = []; u = 1.0 / F
    while u <= 1.0 / (floor * F) + 1e-15:
        tp.append(u); u += c
    tc = []; u = 1.0 / F - c
    while u >= 1.0 / (ceil * F) - 1e-15:
        tc.append(u); u -= c
    sp = [assign(x, "P", put_band, capS["P"]) for x in tp]
    sc = [assign(x, "C", call_band, capS["C"]) for x in tc]
    n_p = sum(1 for j in sp if j >= 0)
    tt = [1.0 / (floor * F) + k * c for k in range(1, h * n_p + 1)]
    tl = [assign(x, "P", tail_band, capT) for x in tt]
    unassigned = 0
    for k, j in enumerate(tl):
        if j >= 0:
            continue
        ok = np.flatnonzero(tail_band & (used["P"] < capT))
        if len(ok) == 0:
            unassigned += 1
            continue
        jj = ok[np.argmin(np.abs(invK[ok] - tt[k]))]
        used["P"][jj] += 1; tl[k] = int(jj)
    legs = [QLeg("P", float(K[j]), -1, int(used["P"][j]), "short") for j in np.flatnonzero((used["P"] > 0) & put_band)]
    legs += [QLeg("C", float(K[j]), -1, int(used["C"][j]), "short") for j in np.flatnonzero((used["C"] > 0) & call_band)]
    legs += [QLeg("P", float(K[j]), +1, int(used["P"][j]), "tail") for j in np.flatnonzero((used["P"] > 0) & tail_band)]
    tau = V.tau_years(cq.D, cq.T)
    # decision objects at the D close-sample mids
    qb = {cp: capS[cp] >= 1 for cp in "PC"}
    band_K = np.r_[K[qb["P"] & put_band & (K <= F)], K[qb["C"] & (K > F) & (K <= ceil * F)]]
    allK = np.r_[K[has_bid(cq, "D_close", "P") & (K <= F)], K[has_bid(cq, "D_close", "C") & (K > F)]]
    subK = K[has_bid(cq, "D_close", "P") & (K < floor * F)]
    info = {"F_D": F, "parity_ok_D": par_ok, "tau_D": tau, "n_target_short": len(tp) + len(tc),
            "n_assigned_short": sum(1 for j in sp + sc if j >= 0), "n_p": n_p, "n_tail_target": len(tt),
            "n_tail_unassigned": unassigned,
            "sig2_band_D": kns_var(band_K, otm_prices(cq, "D_close", F, band_K), F, tau, floor * F, ceil * F),
            "sig2_all_D": kns_var(allK, otm_prices(cq, "D_close", F, allK), F, tau),
            "n_band": len(band_K), "n_all": len(allK), "n_sub": len(subK),
            "advP": advP, "advC": advC}
    return legs, info


def sigma_atm_q(cq: CycleQuotes, sk: str, S: float, tau: float) -> tuple[float, float]:
    """mean BS IV of the put and call mids at the quoted strike nearest S with both bids > 0 (r = q = 0)."""
    both = np.flatnonzero(has_bid(cq, sk, "P") & has_bid(cq, sk, "C"))
    if len(both) == 0:
        return float("nan"), float("nan")
    j = both[np.argmin(np.abs(cq.K[both] - S))]
    K = cq.K[j]
    ivp = float(V.implied_vol(np.array([mids(cq, sk, "P")[j]]), S, np.array([K]), tau, False)[0])
    ivc = float(V.implied_vol(np.array([mids(cq, sk, "C")[j]]), S, np.array([K]), tau, True)[0])
    return 0.5 * (ivp + ivc), float(K)
