"""Implied-side L1 features of the vol agent (catalogue e3 / e7 / e4): SKEW, model-free implied variance, VRP gap.

Pure functions ``f(events, T)``; ``src.volagent.features`` imports ``skew_scale`` from here (one implementation).

``mfiv_h`` is the Cboe VIX-methodology variance (R-Events-002; Britten-Jones & Neuberger 2000) of ONE SPXW expiry, the
target horizon h of MODEL-MAP §2.1 T1 ("E_k next SPXW PM expiry"), on the latest visible ``options_eod`` chain:

* chain date D = the latest ``event_time`` among SPXW rows in ``(T - 10 days, T]`` (an EOD row of quote date D is
  visible from D + 1 day 00:00:01 UTC, ASSUMED: at a 16:00 ET decision the chain is one session old);
* expiry E = the earliest SPXW expiry strictly after D with a row on D; tau = (E 16:00 ET - D 16:00 ET) / 365 days
  (PM settlement; 16:00 vendor snapshot);
* quotes: mid = (bid + ask) / 2 of rows with bid > 0 and ask >= bid; a duplicate (contract, D) prefers
  ``optionsdx.options_eod`` (the 16:00 snapshot), then the lowest ``source_seq``;
* forward F = K* + C(K*) - P(K*) at the strike with both mids minimising |C - P| (r = 0: no rate series before
  2022-H2); K0 = the largest strike <= F;
* strikes: puts below K0 walking down and calls above K0 walking up, zero-bid strikes skipped and the walk stopped
  after two consecutive zero bids (Cboe truncation); K0 itself contributes the mean of its put and call mids;
* sigma^2 = (2 / tau) sum dK_i / K_i^2 Q(K_i) - (1 / tau) (F / K0 - 1)^2, dK_i half the distance between neighbours
  (the single-neighbour distance at the ends). Output ln sigma^2 (annualised); NaN with fewer than 2 OTM puts or 2 OTM
  calls, no forward, or sigma^2 <= 0.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.features import har

NY = "America/New_York"
ROOT = "SPXO.SPXW."
PREFERRED_SOURCE = "optionsdx.options_eod"
LB_CHAIN = pd.Timedelta(days=10)
LB_INDEX = pd.Timedelta(days=10)
ANN = 252.0


def skew_scale(x):
    """(SKEW - 100) / 10 (the vol-agent ``skew_idx`` scale; works on floats and Series)."""
    return (x - 100.0) / 10.0


def skew_index(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """(SKEW close - 100) / 10 of the latest ``index_daily`` SKEW row in ``(T - 10 days, T]``; NaN if none or null."""
    if events.empty:
        return float("nan")
    ev = pd.to_datetime(events["event_time"], utc=True)
    m = ((ev > T - LB_INDEX) & (ev <= T) & (events["instrument_id"].astype(str) == "SKEW")).to_numpy()
    if not m.any():
        return float("nan")
    sub = events[m]
    v = float(sub["close"].to_numpy(float)[np.argmax(ev[m].to_numpy())])
    return float(skew_scale(v)) if np.isfinite(v) else float("nan")


def _chain(events: pd.DataFrame, T: pd.Timestamp) -> tuple[pd.DataFrame, pd.Timestamp, pd.Timestamp] | None:
    """The deduplicated quotes of (D, E) as columns K, cp, bid, mid; None if nothing usable."""
    if events.empty:
        return None
    iid = events["instrument_id"].astype(str)
    ev = pd.to_datetime(events["event_time"], utc=True)
    m = (iid.str.startswith(ROOT) & (ev > T - LB_CHAIN) & (ev <= T)).to_numpy()
    if not m.any():
        return None
    e = events[m]
    ev, iid = ev[m], iid[m]
    D = ev.max()
    on_d = (ev == D).to_numpy()
    e, iid = e[on_d], iid[on_d]
    exp = pd.to_datetime(iid.str.slice(len(ROOT), len(ROOT) + 10))
    d_date = pd.Timestamp(D.tz_convert("UTC").date())
    later = (exp > d_date).to_numpy()
    if not later.any():
        return None
    E = exp[later].min()
    sel = (exp == E).to_numpy()
    q = pd.DataFrame({"iid": iid[sel].to_numpy(), "K": e.loc[sel, "strike"].to_numpy(float),
                      "cp": e.loc[sel, "cp_flag"].astype(str).to_numpy(),
                      "bid": pd.to_numeric(e.loc[sel, "bid"], errors="coerce").to_numpy(float),
                      "ask": pd.to_numeric(e.loc[sel, "ask"], errors="coerce").to_numpy(float),
                      "rank": (e.loc[sel, "source"].astype(str).to_numpy() != PREFERRED_SOURCE).astype(int),
                      "seq": e.loc[sel, "source_seq"].to_numpy(np.int64)})
    q = q.sort_values(["iid", "rank", "seq"], kind="stable").drop_duplicates("iid", keep="first")
    q["mid"] = np.where((q["bid"] > 0) & (q["ask"] >= q["bid"]), 0.5 * (q["bid"] + q["ask"]), np.nan)
    return q[["K", "cp", "bid", "mid"]].reset_index(drop=True), D, E


def _delta_k(K: np.ndarray) -> np.ndarray:
    d = np.empty(len(K))
    d[1:-1] = 0.5 * (K[2:] - K[:-2])
    d[0], d[-1] = K[1] - K[0], K[-1] - K[-2]
    return d


def _walk(K: np.ndarray, bid: np.ndarray, mid: np.ndarray) -> list[int]:
    """Indices taken walking away from the money (input already ordered outward): skip zero bids, stop after two
    consecutive zero bids."""
    out, zeros = [], 0
    for i in range(len(K)):
        if not (bid[i] > 0) or not np.isfinite(mid[i]):
            zeros += 1
            if zeros >= 2:
                break
            continue
        zeros = 0
        out.append(i)
    return out


def model_free_variance(q: pd.DataFrame, tau: float) -> float:
    """Annualised Cboe variance from one expiry's quotes (columns K, cp in {C, P}, bid, mid); NaN if not computable."""
    if tau <= 0 or q.empty:
        return float("nan")
    c = q[q["cp"] == "C"].groupby("K")[["bid", "mid"]].first()
    p = q[q["cp"] == "P"].groupby("K")[["bid", "mid"]].first()
    both = c.add_suffix("_c").join(p.add_suffix("_p"), how="inner").dropna(subset=["mid_c", "mid_p"])
    if both.empty:
        return float("nan")
    diff = (both["mid_c"] - both["mid_p"]).to_numpy()
    j = int(np.argmin(np.abs(diff)))
    F = float(both.index[j] + diff[j])
    strikes = np.array(sorted(set(c.index) | set(p.index)), dtype=float)
    below = strikes[strikes <= F]
    if len(below) == 0:
        return float("nan")
    K0 = float(below.max())
    pk = p[p.index < K0].sort_index(ascending=False)
    ck = c[c.index > K0].sort_index()
    ip = _walk(pk.index.to_numpy(float), pk["bid"].to_numpy(float), pk["mid"].to_numpy(float))
    ic = _walk(ck.index.to_numpy(float), ck["bid"].to_numpy(float), ck["mid"].to_numpy(float))
    if len(ip) < 2 or len(ic) < 2:
        return float("nan")
    k0_mids = [float(x.loc[K0, "mid"]) for x in (c, p) if K0 in x.index and np.isfinite(x.loc[K0, "mid"])]
    Ks = [pk.index[i] for i in ip] + [ck.index[i] for i in ic]
    Qs = [pk["mid"].iloc[i] for i in ip] + [ck["mid"].iloc[i] for i in ic]
    if k0_mids:
        Ks.append(K0)
        Qs.append(float(np.mean(k0_mids)))
    o = np.argsort(Ks)
    K = np.asarray(Ks, dtype=float)[o]
    Q = np.asarray(Qs, dtype=float)[o]
    var = (2.0 / tau) * float(np.sum(_delta_k(K) / K ** 2 * Q)) - (F / K0 - 1.0) ** 2 / tau
    return var if var > 0 else float("nan")


def tau_years(D: pd.Timestamp, E: pd.Timestamp) -> float:
    """(E 16:00 ET - D 16:00 ET) in years of 365 days."""
    d16 = (pd.Timestamp(D.tz_convert("UTC").date()) + pd.Timedelta(hours=16)).tz_localize(NY)
    e16 = (pd.Timestamp(E.date()) + pd.Timedelta(hours=16)).tz_localize(NY)
    return (e16 - d16).total_seconds() / (365.0 * 86400.0)


def mfiv_h(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """ln of the annualised model-free variance of the next SPXW expiry after the latest visible chain date."""
    got = _chain(events, T)
    if got is None:
        return float("nan")
    q, D, E = got
    v = model_free_variance(q, tau_years(D, E))
    return float(np.log(v)) if v > 0 else float("nan")


def vrp_gap_h(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """mfiv_h - ln(252 * har4_log_fc_1d): ln IV^2_MF(h) - ln(h * daily HAR4 forecast) with both annualised on 252
    sessions (IV^2 tau = sigma^2 h / 252). ``events`` holds the SPXW ``options_eod`` rows and the SPX ``bars_1m`` rows."""
    if events.empty:
        return float("nan")
    is_bar = (events["instrument_id"].astype(str) == "SPX").to_numpy()
    iv = mfiv_h(events[~is_bar], T)
    if not np.isfinite(iv):
        return float("nan")
    fc = har.har4_log_fc_1d(events[is_bar], T)
    return float(iv - np.log(ANN * fc)) if fc > 0 else float("nan")
