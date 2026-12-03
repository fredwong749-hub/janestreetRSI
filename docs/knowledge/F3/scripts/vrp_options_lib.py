"""Shared Phase-2 machinery of task F3-PANEL-004 (debate A F3-000005, debate B F1-000003). Lead stand-in, NOT a backtest,
NOT the engine, NOT a strategy, NOT a registered feature. Every read goes through ``src.data.store.Store.as_of`` on the
main-checkout canonical store (snapshot 07f15f015d78…, as-of 2025-06-30 23:59:59 UTC). Written AFTER the R1 cards
(ebac473, 3823015) and the R2 KILL rules (7e57a02, d6c21aa); nothing in those commits is changed here.

The instrument contract of both cards (F3-000005 exact_change 1-9; F1-000003 item 1):
* SPX-root monthly expiries read from the option ids (never computed); cycle k: decision D_k = SET date of T_{k-1},
  fill at the leg's ``close`` on E_k = D_k + 1 session (or the next 2 sessions), held to ``SPX.SET`` of T_k.
* strikes from D_k information: sigma_ATM = mean BS IV (r = q = 0, calendar days / 365 to T_k 09:30 ET) of the put and
  call closes at the listed strike nearest the SPX 16:00 close with both rows on D_k; delta strikes at sigma_ATM, nearest
  listed strike with a row on D_k or D_k - 1 (same cp flag).
* daily marks at each leg's close; a leg-day without a row carries the last close (flagged).
* ES hedge: each session t from E_k to the session before T_k, Delta_ES = 2 * sum(sign * qty * delta_BS), delta at the SPX
  16:00 close of t with the leg's IV from its PREVIOUS row (first session: sigma_ATM), target -round(Delta), flat at the
  last session before T_k; fill at the close of the ES.c.0 bar labelled (last SPX RTH bar + 2 min); ES P&L marked at the
  fill prices; a held contract roll pays two legs (engine 'Rolls' convention: last print of the old contract, first print
  of the new one).
* costs, two option proxies (the card's rule: both computed, every line read on the more expensive one):
    A = card item 8: qty * (max(tick, s * premium) * 100 + 1.10), s = 0.5 / 1.5 / 4 % for |ln K/S| <= 2 / 6 / > 6 %;
    B = costs-1.1.0 SPXO (engine, 'rth_open' bucket of a daily-row fill), the coordinator's 1x line: qty * max(1 tick,
        2 % premium) * 100 + qty * 1.30 fees;
    Bi = B + the engine's sqrt_Y1 impact sigma_eff * sqrt(qty / ADV) * qty * premium * 100 (sigma_eff = max(own 20-row
        log-close vol, 0.05), ADV = mean volume of the contract's previous 20 rows): a labelled DIAGNOSTIC, not a line.
  ES: 10.8 USD per contract side (costs-1.0.0 stand-in, unchanged in 1.1.0). Held-to-expiry legs pay one side only.
Causality: every option row used for a decision is asserted ``available_ts <= decision time`` (K0-e); no row has
``event_time`` after 2025-06-30. Memory: one expiry ladder is read at a time and reduced to a window of <= 75 calendar
days x the strikes in [0.4 S, 1.6 S]; peak < 3 GB (SPX + ES 1-minute bars dominate).
"""
from __future__ import annotations

import math
import os
import pickle
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "docs/knowledge/F1/scripts"))
from src.data.store import Store  # noqa: E402
from src.backtest.stats import minbtl as MB  # noqa: E402
from src.backtest.stats import dsr as DS  # noqa: E402
from src.backtest.stats._normal import ppf  # noqa: E402
import f1_000001_falsify as F  # noqa: E402

CUTOFF = pd.Timestamp("2025-06-30T23:59:59Z")
STORE_ROOT = "/home/fredw/quant/quant-vol-rsi/data/canonical"   # main checkout (this worktree's data/canonical is empty)
NY = "America/New_York"
SNAPSHOT = "07f15f015d78fe395794cad5b9007af88d42b956b33c7ea0141a6ac801e881f5"
FIRST_D = pd.Timestamp("2020-01-17")
LAST_T = pd.Timestamp("2025-06-30")
ES_SIDE = 10.8
ES_PV = 50.0
OPT_PV = 100.0
SIZE = 4
STRESS_K8 = {  # (start, end, DD10 bound)
    "2020-02-19..2020-04-03": ("2020-02-19", "2020-04-03", 0.15),
    "2024-07-31..2024-08-09": ("2024-07-31", "2024-08-09", 0.15),
    "2025-04-01..2025-04-30": ("2025-04-01", "2025-04-30", 0.15),
    "2022-01-03..2022-10-31": ("2022-01-03", "2022-10-31", 0.10),
    "2021-09-02..2022-03-07 (non-spike)": ("2021-09-02", "2022-03-07", 0.10),
}
COST_STRESS_WINDOWS = list(STRESS_K8.values())[:4]   # K2 / S2-1: "the four stress windows" = the first four rows
# pickle of (Base, ladders) to skip the 30 s load on re-runs; delete it when the store changes. VRP_CACHE overrides.
CACHE = Path(os.environ.get("VRP_CACHE", "/tmp/claude-1000/-home-fredw-orca-workspaces-quant-vol-rsi-f3-panel-4/b822b1bb-faf7-4afe-8009-894009f9485f/scratchpad/vrp_cache.pkl"))


# ------------------------------------------------------------------------------------------------ normal / Black-Scholes
def ncdf(x: np.ndarray) -> np.ndarray:
    """Standard normal CDF via erfc (Numerical Recipes erfcc, |rel err| < 1.2e-7)."""
    x = np.asarray(x, dtype=float)
    z = np.abs(x) / math.sqrt(2.0)
    t = 1.0 / (1.0 + 0.5 * z)
    r = t * np.exp(-z * z - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 + t * (-0.18628806 + t * (
        0.27886807 + t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277)))))))))
    return np.where(x >= 0, 1.0 - 0.5 * r, 0.5 * r)


def bs_price(S, K, tau, sig, is_call):
    S, K, tau, sig = (np.asarray(a, dtype=float) for a in (S, K, tau, sig))
    sq = sig * np.sqrt(tau)
    d1 = (np.log(S / K) + 0.5 * sq * sq) / sq
    c = S * ncdf(d1) - K * ncdf(d1 - sq)
    return np.where(is_call, c, c - S + K)


def bs_delta(S, K, tau, sig, is_call):
    sq = np.asarray(sig, dtype=float) * np.sqrt(tau)
    d1 = (np.log(np.asarray(S, dtype=float) / K) + 0.5 * sq * sq) / sq
    n = ncdf(d1)
    return np.where(is_call, n, n - 1.0)


def implied_vol(p, S, K, tau, is_call, lo=0.005, hi=5.0, it=70):
    """Vectorised bisection; NaN where the price is outside (intrinsic, upper bound) or inputs are missing."""
    p, S, K, tau = np.broadcast_arrays(*(np.asarray(a, dtype=float) for a in (p, S, K, tau)))
    is_call = np.broadcast_to(is_call, p.shape)
    intr = np.where(is_call, np.maximum(S - K, 0.0), np.maximum(K - S, 0.0))
    upper = np.where(is_call, S, K)
    ok = np.isfinite(p) & np.isfinite(S) & (tau > 0) & (p > intr + 1e-9) & (p < upper)
    a = np.full(p.shape, lo); b = np.full(p.shape, hi)
    Sx, Kx, tx, px = (np.where(ok, v, 1.0) for v in (S, K, tau, p))
    for _ in range(it):
        m = 0.5 * (a + b)
        hiside = bs_price(Sx, Kx, tx, m, is_call) > px
        b = np.where(hiside, m, b); a = np.where(hiside, a, m)
    out = 0.5 * (a + b)
    out[~ok] = np.nan
    out[ok & (out > hi * 0.999)] = np.nan
    return out


def delta_strike(S: float, sig: float, tau: float, delta: float, is_call: bool) -> float:
    """Strike whose BS delta at sig is +delta (call) / -delta (put)."""
    d1 = ppf(delta) if is_call else ppf(1.0 - delta)
    sq = sig * math.sqrt(tau)
    return S * math.exp(-d1 * sq + 0.5 * sq * sq)


def tau_years(day: pd.Timestamp, T: pd.Timestamp) -> float:
    a = pd.Timestamp(day).tz_localize(NY) + pd.Timedelta(hours=16)
    b = pd.Timestamp(T).tz_localize(NY) + pd.Timedelta(hours=9, minutes=30)
    return (b - a).total_seconds() / 86400.0 / 365.0


# ------------------------------------------------------------------------------------------------------- base data
@dataclass
class Base:
    sess: pd.DatetimeIndex            # NY sessions (SPX RTH bars), 2010-..2025-06-30
    S: pd.Series                      # SPX last RTH bar close by session
    last_mod: pd.Series               # minute-of-day of the last SPX RTH bar
    Y: pd.Series                      # F1 10:00 -> 10:00 chain variance (per session, not annualised)
    pre10: pd.Series                  # within-session squared returns 09:31..10:00 (to truncate the SET-day window)
    fc: pd.Series                     # rolling 1,000 log-HAR4 forecast of Y_{t+1}, made at 10:00 of t
    vix: pd.Series
    es_f: pd.Series                   # ES fill/mark price per session (bar labelled last SPX bar + 2 min)
    es_cid: pd.Series
    es_first_open: dict
    es_last_close: dict
    set_: pd.Series                   # SPX.SET by date
    set_avail: pd.Series
    expiries: list
    ids_by_exp: dict
    notes: list = field(default_factory=list)


def har_forecast(Y: pd.Series, O: pd.Series, window: int = 1000) -> pd.Series:
    """F1-000002 specification: ln Y_{t+1} on [1, ln Y_t, ln mean5, ln mean22, ln O_t], rolling last `window` complete
    training rows s <= t-1 (target Y_{s+1} known at 10:01 of t), exp(xb + s2/2). Unlike ``ols_forecast`` a forecast is
    also made at t when Y_{t+1} is unknown (the decision only needs X_t)."""
    X = pd.DataFrame({"d": Y, "w": Y.rolling(5).mean(), "m": Y.rolling(22).mean(), "o": O})
    y = Y.shift(-1)
    lx = np.log(X.to_numpy()); ly = np.log(y.to_numpy())
    xok = np.isfinite(lx).all(axis=1)
    train = xok & np.isfinite(ly)
    A = np.column_stack([np.ones(len(X)), lx])
    tr_idx = np.flatnonzero(train)
    out = np.full(len(X), np.nan)
    for t in range(len(X)):
        if not xok[t]:
            continue
        k = np.searchsorted(tr_idx, t)          # training rows strictly before t
        if k < window:
            continue
        rows = tr_idx[k - window:k]
        b, *_ = np.linalg.lstsq(A[rows], ly[rows], rcond=None)
        s2 = float(np.mean((ly[rows] - A[rows] @ b) ** 2))
        out[t] = math.exp(float(A[t] @ b) + 0.5 * s2)
    return pd.Series(out, index=X.index, name="fc")


def load_base(st: Store) -> Base:
    notes: list[str] = []
    bars = F.load_spx_rth(st)
    ch = F.chain_1010(bars)
    S = bars.groupby("date")["close"].last().astype(float)
    last_mod = bars.groupby("date")["minute_of_day"].max()
    # pre10: consecutive-minute squared returns inside a session with the later bar labelled <= 10:00
    b = bars.sort_values("event_time").reset_index(drop=True)
    c = np.log(b["close"].astype(float).to_numpy())
    r2 = np.r_[np.nan, np.diff(c) ** 2]
    t = b["event_time"].to_numpy()
    same = np.r_[False, (np.diff(t) == np.timedelta64(60, "s")) & (b["date"].to_numpy()[1:] == b["date"].to_numpy()[:-1])]
    m = same & (b["minute_of_day"].to_numpy() <= F.DECISION_MIN) & np.isfinite(r2)
    pre10 = pd.Series(np.where(m, r2, 0.0)).groupby(b["date"]).sum()
    del bars, b
    fc = har_forecast(ch["Y"], ch["O"])
    sess = pd.DatetimeIndex(S.index)
    vix = F.load_vix(st)
    # ES.c.0 fills
    es = st.as_of(CUTOFF, "ES.c.0", ["open", "close", "session_phase", "contract_id"], table="bars_1m")
    es = es[pd.to_datetime(es["event_time"], utc=True) >= pd.Timestamp("2019-11-01", tz="UTC")].reset_index(drop=True)
    et = pd.to_datetime(es["event_time"], utc=True).dt.tz_convert(NY)
    es = pd.DataFrame({"date": et.dt.tz_localize(None).dt.normalize(), "mod": et.dt.hour * 60 + et.dt.minute,
                       "open": es["open"].astype(float), "close": es["close"].astype(float),
                       "phase": es["session_phase"].astype(str), "cid": es["contract_id"].astype(str)})
    first_open = es.groupby("cid")["open"].first().to_dict()
    last_close = es.groupby("cid")["close"].last().to_dict()
    tgt = es["date"].map(last_mod) + 2
    cand = es[(es["mod"] >= tgt) & ~es["phase"].isin(["closed", "halt"])]
    pick = cand.groupby("date").first()
    es_f = pick["close"].reindex(sess); es_cid = pick["cid"].reindex(sess)
    exact = (cand.groupby("date")["mod"].first() == (last_mod + 2).reindex(cand.groupby("date")["mod"].first().index))
    notes.append(f"ES fill bar = label (last SPX RTH bar + 2 min) on {int(exact.sum())} sessions, first later bar on "
                 f"{int((~exact).sum())} (2019-11..2025-06)")
    del es, cand
    s = st.as_of(CUTOFF, "SPX.SET", ["close"], table="index_daily")
    sd = pd.to_datetime(s["event_time"], utc=True).dt.tz_localize(None).dt.normalize()
    set_ = pd.Series(s["close"].astype(float).to_numpy(), index=sd)
    set_avail = pd.Series(pd.to_datetime(s["available_ts"], utc=True).to_numpy(), index=sd)
    ids = st.instruments("options_daily")
    ids_by_exp: dict[pd.Timestamp, list[str]] = {}
    roots = set()
    for i in ids:
        p = i.split(".")
        roots.add(p[1])
        if p[1] != "SPX":
            continue
        ids_by_exp.setdefault(pd.Timestamp(p[2]), []).append(i)
    notes.append(f"options_daily: {len(ids)} ids, roots {sorted(roots)}, SPX-root expiries {len(ids_by_exp)}")
    return Base(sess, S, last_mod, ch["Y"], pre10.reindex(sess), fc.reindex(sess), vix, es_f, es_cid, first_open,
                last_close, set_, set_avail, sorted(ids_by_exp), ids_by_exp, notes)


# ------------------------------------------------------------------------------------------------- expiry ladders
@dataclass
class Ladder:
    T: pd.Timestamp
    dates: pd.DatetimeIndex           # sessions in the window, < T
    gidx: np.ndarray                  # positions of dates in Base.sess
    K: np.ndarray                     # strikes (sorted)
    close: dict                       # 'P'/'C' -> (nd, nk) close, NaN = no row
    adv: dict                         # causal mean volume of the previous 20 rows of the contract
    sig: dict                         # causal 20-row log-close vol of the contract
    iv: dict                          # BS IV of the close (S of that session, tau to T 09:30)
    S: np.ndarray                     # SPX close per date
    tau: np.ndarray                   # years from date 16:00 ET to T 09:30 ET
    stats: dict


def load_ladder(st: Store, base: Base, T: pd.Timestamp, days_before: int = 75) -> Ladder:
    ids = base.ids_by_exp[T]
    df = st.as_of(CUTOFF, ids, ["close", "volume", "cp_flag", "strike"], table="options_daily")
    ev = pd.to_datetime(df["event_time"], utc=True)
    av = pd.to_datetime(df["available_ts"], utc=True)
    assert (ev <= CUTOFF).all(), "K0-e: option row after the cutoff"
    df = pd.DataFrame({"inst": df["instrument_id"].astype(str), "date": ev.dt.tz_localize(None).dt.normalize(),
                       "avail": av, "close": df["close"].astype(float), "vol": df["volume"].astype(float),
                       "cp": df["cp_flag"].astype(str), "K": df["strike"].astype(float)})
    # availability contract: next UTC day 00:00:01 (asserted, it is what makes the D-close decision causal at E's close)
    assert ((df["avail"] - pd.to_datetime(df["date"]).dt.tz_localize("UTC")) == pd.Timedelta(days=1, seconds=1)).all()
    st_ = {"rows": len(df), "rows_not_session": int((~df["date"].isin(base.sess)).sum()),
           "rows_on_or_after_T": int((df["date"] >= T).sum())}
    df = df[df["date"].isin(base.sess) & (df["date"] < T)].sort_values(["inst", "date"])
    g = df.groupby("inst", sort=False)
    df["adv"] = g["vol"].transform(lambda v: v.shift(1).rolling(20, min_periods=1).mean())
    lr = np.log(df["close"].where(df["close"] > 0))
    df["lr"] = lr - g["close"].transform(lambda v: np.log(v.where(v > 0)).shift(1))
    df["sig"] = df.groupby("inst", sort=False)["lr"].transform(lambda v: v.shift(1).rolling(20, min_periods=2).std())
    lo = T - pd.Timedelta(days=days_before)
    w = base.sess[(base.sess >= lo) & (base.sess < T)]
    Sw = base.S.reindex(w).to_numpy()
    df = df[(df["date"] >= lo) & (df["K"] >= 0.4 * np.nanmin(Sw)) & (df["K"] <= 1.6 * np.nanmax(Sw))]
    K = np.sort(df["K"].unique())
    pos_d = pd.Index(w); pos_k = pd.Index(K)
    tau = np.array([tau_years(d, T) for d in w])
    out: dict[str, dict] = {"close": {}, "adv": {}, "sig": {}, "iv": {}}
    for cp in ("P", "C"):
        x = df[df["cp"] == cp]
        i = pos_d.get_indexer(x["date"]); j = pos_k.get_indexer(x["K"])
        for name, col in (("close", "close"), ("adv", "adv"), ("sig", "sig")):
            a = np.full((len(w), len(K)), np.nan)
            a[i, j] = x[col].to_numpy()
            out[name][cp] = a
        out["iv"][cp] = implied_vol(out["close"][cp], Sw[:, None], K[None, :], tau[:, None], cp == "C")
    st_["contracts"] = int(df["inst"].nunique())
    return Ladder(T, pd.DatetimeIndex(w), base.sess.get_indexer(w), K, out["close"], out["adv"], out["sig"], out["iv"],
                  Sw, tau, st_)


def atm(lad: Ladder, i: int) -> tuple[float, int]:
    """sigma_ATM on date index i: mean of put and call IV at the listed strike nearest S with both rows on that date."""
    both = np.isfinite(lad.close["P"][i]) & np.isfinite(lad.close["C"][i])
    ivs = np.isfinite(lad.iv["P"][i]) & np.isfinite(lad.iv["C"][i])
    ok = np.flatnonzero(both & ivs)
    if len(ok) == 0:
        return float("nan"), -1
    j = ok[np.argmin(np.abs(lad.K[ok] - lad.S[i]))]
    return float(0.5 * (lad.iv["P"][i, j] + lad.iv["C"][i, j])), int(j)


def nearest_listed(lad: Ladder, i: int, cp: str, Ktarget: float) -> int:
    has = np.isfinite(lad.close[cp][i]) | (np.isfinite(lad.close[cp][i - 1]) if i > 0 else False)
    ok = np.flatnonzero(has)
    if len(ok) == 0:
        return -1
    return int(ok[np.argmin(np.abs(lad.K[ok] - Ktarget))])


# ------------------------------------------------------------------------------------------------------- the book
@dataclass
class Leg:
    cp: str
    j: int        # strike index in the ladder
    sign: int     # -1 short, +1 long
    qty: int
    kind: str     # 'short' | 'put' (tail_hedge) | 'long'


def legs_for(lad: Ladder, i_dec: int, design: str, q: int, short_delta: float = 0.25, put_delta: float = 0.10,
             sigma: float | None = None) -> tuple[list[Leg], float, dict]:
    """Strikes from the decision date i_dec. design: 'strangle' (G0), 'straddle' (short ATM + put), 'long_straddle'."""
    s_atm, j_atm = atm(lad, i_dec)
    if sigma is None:
        sigma = s_atm
    info = {"sigma_atm": s_atm, "K_atm": lad.K[j_atm] if j_atm >= 0 else np.nan}
    if not np.isfinite(sigma) or q == 0:
        return [], sigma, info
    S, tau = lad.S[i_dec], lad.tau[i_dec]
    kp = nearest_listed(lad, i_dec, "P", delta_strike(S, sigma, tau, put_delta, False))
    legs: list[Leg] = []
    if design == "strangle":
        legs += [Leg("P", nearest_listed(lad, i_dec, "P", delta_strike(S, sigma, tau, short_delta, False)), -1, q, "short"),
                 Leg("C", nearest_listed(lad, i_dec, "C", delta_strike(S, sigma, tau, short_delta, True)), -1, q, "short"),
                 Leg("P", kp, +1, q, "put")]
    elif design == "straddle":
        legs += [Leg("P", j_atm, -1, q, "short"), Leg("C", j_atm, -1, q, "short"), Leg("P", kp, +1, q, "put")]
    elif design == "long_straddle":
        legs += [Leg("P", j_atm, +1, q, "long"), Leg("C", j_atm, +1, q, "long")]
    else:
        raise ValueError(design)
    info.update({f"K_{l.kind}_{l.cp}": float(lad.K[l.j]) for l in legs})
    return legs, sigma, info


COMPONENTS = ("g_short", "g_put", "g_long", "g_es", "cA", "cB", "cBi", "cA_put", "cB_put", "cBi_put", "ces", "opt_sides", "es_sides", "fills")


def new_acc(n: int) -> dict:
    return {c: np.zeros(n) for c in COMPONENTS}


def tick(p: float) -> float:
    return 0.05 if p < 3.0 else 0.10


def opt_costs(lad: Ladder, leg: Leg, i: int) -> tuple[float, float, bool]:
    p = float(lad.close[leg.cp][i, leg.j]); S = lad.S[i]; K = lad.K[leg.j]; q = leg.qty
    mny = abs(math.log(K / S))
    s = 0.005 if mny <= 0.02 else (0.015 if mny <= 0.06 else 0.04)
    cA = q * (max(tick(p), s * p) * OPT_PV + 1.10)
    adv = lad.adv[leg.cp][i, leg.j]
    sg = lad.sig[leg.cp][i, leg.j]
    sg = 0.05 if not np.isfinite(sg) else max(sg, 0.05)
    no_adv = not (np.isfinite(adv) and adv > 0)
    imp = 0.0 if no_adv else sg * math.sqrt(q / adv) * q * p * OPT_PV
    cB = q * max(tick(p), 0.02 * p) * OPT_PV + q * 1.30
    cap_violation = no_adv or q > 0.10 * adv
    return cA, cB, cB + imp, cap_violation


def sim_cycle(base: Base, lad: Ladder, legs: list[Leg], i_fill: int, sigma0: float, acc: dict, cnt: dict,
              rec: dict | None = None) -> bool:
    """Simulate one cycle: fills at i_fill (or the next 2 sessions), marks, SET payoff, ES hedge. Writes into acc (by
    Base.sess position). Returns False if the cycle is skipped (a leg without a row in its fill window)."""
    T = lad.T
    n = len(lad.dates)
    last = n - 1                                   # last session before T (the window ends at T - 1 session)
    if lad.dates[last] != base.sess[base.sess.get_loc(T) - 1]:
        raise RuntimeError(f"window of {T.date()} does not end at the session before T")
    fills = []
    for leg in legs:
        f = next((ii for ii in range(i_fill, min(i_fill + 3, n)) if np.isfinite(lad.close[leg.cp][ii, leg.j])), None)
        if f is None or leg.j < 0:
            cnt["skipped"] = cnt.get("skipped", 0) + 1
            return False
        fills.append(f)
    gT = base.sess.get_loc(T)
    setv = base.set_.get(T, np.nan)
    if not np.isfinite(setv):
        raise RuntimeError(f"K0-c: no SPX.SET on {T.date()}")
    # option legs
    cyc_opt = 0.0
    for leg, f in zip(legs, fills):
        c = lad.close[leg.cp][:, leg.j]
        cA, cB, cBi, capv = opt_costs(lad, leg, f)
        g = lad.gidx[f]
        acc["cA"][g] += cA; acc["cB"][g] += cB; acc["cBi"][g] += cBi; acc["opt_sides"][g] += leg.qty; acc["fills"][g] += 1
        if leg.kind == "put":
            acc["cA_put"][g] += cA; acc["cB_put"][g] += cB; acc["cBi_put"][g] += cBi
        cnt["cap_violation"] = cnt.get("cap_violation", 0) + int(capv)
        mark = c[f]
        key = "g_" + leg.kind
        for ii in range(f + 1, n):
            if np.isfinite(c[ii]):
                acc[key][lad.gidx[ii]] += leg.sign * leg.qty * OPT_PV * (c[ii] - mark)
                cyc_opt += leg.sign * leg.qty * OPT_PV * (c[ii] - mark)
                mark = c[ii]
            else:
                cnt["flag_" + ("put" if leg.kind == "put" else "short")] = cnt.get("flag_" + ("put" if leg.kind == "put" else "short"), 0) + 1
            cnt["legdays_" + ("put" if leg.kind == "put" else "short")] = cnt.get("legdays_" + ("put" if leg.kind == "put" else "short"), 0) + 1
        payoff = max(0.0, lad.K[leg.j] - setv) if leg.cp == "P" else max(0.0, setv - lad.K[leg.j])
        acc[key][gT] += leg.sign * leg.qty * OPT_PV * (payoff - mark)
        cyc_opt += leg.sign * leg.qty * OPT_PV * (payoff - mark)
    # ES hedge
    held = 0
    prev_f = np.nan; prev_cid = None
    es_pnl = 0.0
    for ii in range(i_fill, n):
        g = lad.gidx[ii]
        d = lad.dates[ii]
        fpx = base.es_f.iloc[g]; cid = base.es_cid.iloc[g]
        if held != 0:
            if cid != prev_cid:
                pnl = held * ((base.es_last_close[prev_cid] - prev_f) + (fpx - base.es_first_open[cid])) * ES_PV
                acc["ces"][g] += 2 * abs(held) * ES_SIDE; acc["es_sides"][g] += 2 * abs(held)
                cnt["es_rolls"] = cnt.get("es_rolls", 0) + 1
            else:
                pnl = held * (fpx - prev_f) * ES_PV
            acc["g_es"][g] += pnl; es_pnl += pnl
        if ii == last:
            target = 0
        else:
            dl = 0.0
            for leg, f in zip(legs, fills):
                if f > ii:
                    continue
                if ii == i_fill:
                    s = sigma0
                else:
                    ivs = lad.iv[leg.cp][:ii, leg.j]          # rows strictly before session ii (available at ii 00:00:01 UTC)
                    ok = np.flatnonzero(np.isfinite(ivs))
                    s = ivs[ok[-1]] if len(ok) else sigma0
                dl += leg.sign * leg.qty * float(bs_delta(lad.S[ii], lad.K[leg.j], lad.tau[ii], s, leg.cp == "C"))
            target = -int(round(2.0 * dl))
        if target != held:
            acc["ces"][g] += abs(target - held) * ES_SIDE; acc["es_sides"][g] += abs(target - held); acc["fills"][g] += 1
            held = target
        prev_f, prev_cid = fpx, cid
        _ = d
    if rec is not None:
        rec.update({"fill_idx": fills, "opt_pnl": cyc_opt, "es_pnl": es_pnl, "set": setv})
    return True


# ------------------------------------------------------------------------------------------------------- statistics
def nw_ols(y: np.ndarray, X: np.ndarray, lags: int):
    XtX_inv = np.linalg.inv(X.T @ X)
    b = XtX_inv @ X.T @ y
    e = y - X @ b
    Xe = X * e[:, None]
    Sm = Xe.T @ Xe
    for l in range(1, lags + 1):
        w = 1.0 - l / (lags + 1.0)
        G = Xe[l:].T @ Xe[:-l]
        Sm += w * (G + G.T)
    V = XtX_inv @ Sm @ XtX_inv
    return b, b / np.sqrt(np.diag(V))


def nw_mean_t(x: np.ndarray, lags: int) -> tuple[float, float]:
    x = np.asarray(x, dtype=float); x = x[np.isfinite(x)]
    b, t = nw_ols(x, np.ones((len(x), 1)), lags)
    return float(b[0]), float(t[0])


def sharpe(x) -> float:
    x = np.asarray(x, dtype=float)
    sd = x.std(ddof=1)
    return float(x.mean() / sd * math.sqrt(252)) if sd > 0 else float("nan")


def dd10(x: np.ndarray) -> float:
    x = np.asarray(x, dtype=float)
    k = 0.10 / (x.std(ddof=1) * math.sqrt(252))
    eq = np.cumsum(x * k)
    return float(np.max(np.maximum.accumulate(np.r_[0.0, eq])[1:] - eq)) if len(eq) else float("nan")


def window_dd10(x: pd.Series, a: str, b: str) -> float:
    k = 0.10 / (x.std(ddof=1) * math.sqrt(252))
    w = x.loc[a:b].to_numpy() * k
    eq = np.r_[0.0, np.cumsum(w)]
    return float(np.max(np.maximum.accumulate(eq) - eq))


def moments(x) -> tuple[float, float, float, int]:
    return DS.sample_moments(np.asarray(x, dtype=float))


def mintrl(x) -> dict:
    sr, sk, ku, n = moments(x)
    return {"sr_d": sr, "skew": sk, "kurt": ku, "n": n, "mintrl_adj": MB.min_track_record_length(sr, 0.0, sk, ku),
            "mintrl_gauss": MB.min_track_record_length(sr, 0.0, 0.0, 3.0)}


def m_at_sr(gross: np.ndarray, cost: np.ndarray, target: float) -> float:
    """Cost multiple m at which SR(gross - m * cost) == target (bisection on [0, 100]); NaN if not bracketed."""
    f = lambda m: sharpe(gross - m * cost) - target  # noqa: E731
    lo, hi = 0.0, 100.0
    if f(lo) < 0:
        return 0.0
    if f(hi) > 0:
        return float("inf")
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
    return 0.5 * (lo + hi)


def top5_gaussian_null(net: np.ndarray, n_active: int, seed: int = 0, draws: int = 400) -> float:
    r = net[net != 0]
    mu, sd = r.mean(), r.std(ddof=1)
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(draws):
        x = rng.normal(mu, sd, n_active)
        tot = x.sum()
        vals.append(np.sort(x)[-5:].sum() / tot if tot > 0 else np.nan)
    return float(np.nanmedian(vals))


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


# ------------------------------------------------------------------------------------------------------- loading
def cycles(base: Base) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """(D_k, T_k): D_1 = SET of 2020-01-17, T_k = next SPX-root expiry after D_k; T_k <= 2025-06-30."""
    out = []
    D = FIRST_D
    exps = [e for e in base.expiries if e > D]
    for T in exps:
        if T > LAST_T:
            break
        out.append((D, T))
        D = T
    return out


def load_all(st: Store | None = None, use_cache: bool = True) -> tuple[Base, dict]:
    if use_cache and CACHE.exists():
        with CACHE.open("rb") as fh:
            return pickle.load(fh)
    st = st or Store(STORE_ROOT)
    base = load_base(st)
    lads = {}
    for T in base.expiries:
        if T > LAST_T:
            break
        lads[T] = load_ladder(st, base, T)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    with CACHE.open("wb") as fh:
        pickle.dump((base, lads), fh)
    return base, lads
