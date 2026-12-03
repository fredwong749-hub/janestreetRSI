"""Shared plumbing of task RSI-PANEL-001 (F3-000008 weekend, F3-000009 SET-eve). Lead stand-in, NOT the engine, NOT a
backtest, NOT a strategy, NOT a registered feature. Written AFTER the R1 cards (1c1837a) and the Critic's R2 KILL rules
(db37f52); nothing in those commits is changed here.

Every read goes through ``src.data.store.Store.as_of`` on the main-checkout canonical store (snapshot c596a2d136de..., every
read as-of <= 2025-06-30 23:59:59 UTC; the worktree's ``data/canonical`` is empty, so the store root is passed explicitly).
Bars in ``bars_1m`` are labelled by their START minute (the first SPX RTH bar is 09:30), so the bar labelled t closes at
t + 1 min. Option pricing: Black-76 on the forward, r = q = 0, calendar time / 365.
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))
from src.data.store import Store  # noqa: E402
from src.backtest.stats import minbtl as MB  # noqa: E402
from src.backtest.stats import dsr as DS  # noqa: E402

STORE_ROOT = "/home/fredw/quant/quant-vol-rsi/data/canonical"
SNAPSHOT = "c596a2d136de387ab6fea00b6cb9258a267b7b612c90b3a10f5b19e7df81b4d8"
CUTOFF = pd.Timestamp("2025-06-30T23:59:59Z")
NY = "America/New_York"
FIRST_S = pd.Timestamp("2020-01-17")
LAST_S = pd.Timestamp("2025-06-20")
Y2022 = pd.Timestamp("2022-01-03")
EX = pd.Timestamp("2020-03-20")
OPT_FEE = 1.30            # costs-1.3.0 SPXO fees per contract per side (0.60 + 0.05 + 0.65)
ES_SIDE = 1.0 * 0.25 * 50 + (1.38 + 0.10 + 0.85)   # 1 tick half spread (rth_open / eth buckets) + fees = 14.83 USD
SAMPLE_YEARS = 5.45       # 2020-01-17 .. 2025-06-23
N_PANEL = 4               # R2 K4: both cards' budgets on a ledger at N = 0
HELD_FALLBACK: list = []  # inception instants where ES.c.0 had no bar (front tradable ES.F used)


def ny(day: pd.Timestamp, hh: int, mm: int, ss: int = 0) -> pd.Timestamp:
    return pd.Timestamp(day).tz_localize(NY).replace(hour=hh, minute=mm, second=ss).tz_convert("UTC")


def utc_day(day: pd.Timestamp, seconds: int = 1) -> pd.Timestamp:
    """00:00:0s UTC of the calendar day after ``day`` = the A13 availability of the row dated ``day``."""
    return pd.Timestamp(day).tz_localize("UTC") + pd.Timedelta(days=1, seconds=seconds)


# ------------------------------------------------------------------------------------------------ Black-76, r = q = 0
def _ncdf(x):
    x = np.asarray(x, dtype=float)
    return 0.5 * (1.0 + np.vectorize(math.erf)(x / math.sqrt(2.0))) if x.ndim else 0.5 * (1.0 + math.erf(float(x) / math.sqrt(2.0)))


def b76(F, K, tau, sig, call: bool):
    F, K, sig = np.asarray(F, float), np.asarray(K, float), np.asarray(sig, float)
    v = sig * math.sqrt(tau)
    d1 = (np.log(F / K) + 0.5 * v * v) / v
    d2 = d1 - v
    if call:
        return F * _ncdf(d1) - K * _ncdf(d2)
    return K * _ncdf(-d2) - F * _ncdf(-d1)


def b76_delta(F, K, tau, sig, call: bool):
    v = np.asarray(sig, float) * math.sqrt(tau)
    d1 = (np.log(np.asarray(F, float) / np.asarray(K, float)) + 0.5 * v * v) / v
    return _ncdf(d1) - (0.0 if call else 1.0)


def implied_vol(p, F, K, tau, call: bool, lo=0.01, hi=4.0, it=60) -> np.ndarray:
    """vectorised bisection; NaN when the price is outside the (lo, hi) vol range or not finite."""
    p = np.asarray(p, float); K = np.asarray(K, float)
    F = np.broadcast_to(np.asarray(F, float), p.shape)
    a = np.full(p.shape, lo); b = np.full(p.shape, hi)
    pa = b76(F, K, tau, a, call); pb = b76(F, K, tau, b, call)
    ok = np.isfinite(p) & (p > pa) & (p < pb)
    for _ in range(it):
        m = 0.5 * (a + b)
        pm = b76(F, K, tau, m, call)
        up = pm < p
        a = np.where(up, m, a); b = np.where(up, b, m)
    return np.where(ok, 0.5 * (a + b), np.nan)


def tick(p: float) -> float:
    return 0.10 if p >= 3.0 else 0.05


# ------------------------------------------------------------------------------------------------------ statistics
def nw_t(x, lags: int = 2) -> tuple[float, float, int]:
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    n = len(x)
    if n < 4:
        return float("nan"), float("nan"), n
    m = x.mean(); e = x - m
    v = float(e @ e) / n
    for l in range(1, lags + 1):
        v += 2.0 * (1.0 - l / (lags + 1.0)) * float(e[l:] @ e[:-l]) / n
    return float(m), float(m / math.sqrt(v / n)) if v > 0 else float("nan"), n


def cycle_sr(x) -> float:
    x = np.asarray(x, float)
    sd = x.std(ddof=1)
    return float(x.mean() / sd * math.sqrt(12.0)) if sd > 0 else float("nan")


def dd10(x) -> float:
    x = np.asarray(x, float)
    k = 0.10 / (x.std(ddof=1) * math.sqrt(12.0))
    eq = np.r_[0.0, np.cumsum(x * k)]
    return float(np.max(np.maximum.accumulate(eq) - eq))


def tail_lines(x) -> dict:
    x = np.asarray(x, float)
    sr_p, sk, ku, n = DS.sample_moments(x)
    srA = cycle_sr(x)
    minbtl = MB.min_backtest_length_years(N_PANEL, srA) if srA > 0 else math.inf
    mintrl = MB.min_track_record_length(sr_p, 0.0, sk, ku)
    worst = np.sort(x)[: max(1, int(round(0.025 * len(x))))]
    return {"sr_cycle": srA, "sr_per": sr_p, "skew": sk, "kurt": ku, "n": n, "minbtl": minbtl, "mintrl": mintrl,
            "dd10": dd10(x), "es975_sd": float(-worst.mean() / x.std(ddof=1))}


def top5_share(x) -> float:
    x = np.asarray(x, float)
    tot = x.sum()
    return float(np.sort(x)[-5:].sum() / tot) if tot > 0 else float("nan")


# ------------------------------------------------------------------------------------------------------ base data
@dataclass
class Base:
    sets: pd.Series                   # SPX.SET close by date (2020-01-17 .. 2025-06-20)
    sess: pd.DatetimeIndex            # NY sessions with SPX RTH bars
    spx: pd.DataFrame                 # SPX RTH bars: date, mod, close (start-labelled)
    spx_close: pd.Series              # last RTH bar close by session
    ids_by_exp: dict
    es: dict                          # 'ES.F.<exp>' -> DataFrame(ts NY naive, close) indexed by ts
    es_c0: pd.DataFrame               # ES.c.0 bars (ts NY naive -> close)
    notes: list


def load_base(st: Store) -> Base:
    notes: list[str] = []
    s = st.as_of(CUTOFF, "SPX.SET", ["close", "event"], table="index_daily")
    d = pd.to_datetime(s["event_time"], utc=True).dt.tz_localize(None).dt.normalize()
    sets = pd.Series(s["close"].astype(float).to_numpy(), index=d)
    sets = sets[(sets.index >= FIRST_S) & (sets.index <= LAST_S)]
    b = st.as_of(CUTOFF, "SPX", ["close", "session_phase"], table="bars_1m")
    et = pd.to_datetime(b["event_time"], utc=True)
    keep = (et >= pd.Timestamp("2019-11-01", tz="UTC")) & (b["session_phase"].astype(str) == "rth")
    b = b[keep.to_numpy()]
    loc = pd.to_datetime(b["event_time"], utc=True).dt.tz_convert(NY).dt.tz_localize(None)
    spx = pd.DataFrame({"date": loc.dt.normalize().to_numpy(), "mod": (loc.dt.hour * 60 + loc.dt.minute).to_numpy(),
                        "close": b["close"].astype(float).to_numpy()})
    spx_close = spx.groupby("date")["close"].last()
    sess = pd.DatetimeIndex(spx_close.index)
    ids_by_exp: dict[pd.Timestamp, list[str]] = {}
    for i in st.instruments("options_daily"):
        p = i.split(".")
        if p[1] == "SPX":
            ids_by_exp.setdefault(pd.Timestamp(p[2]), []).append(i)
    es = {}
    for i in st.instruments("bars_1m"):
        if i.startswith("ES.F.") and pd.Timestamp("2020-01-01") <= pd.Timestamp(i[5:]) <= pd.Timestamp("2025-12-31"):
            x = st.as_of(CUTOFF, i, ["close"], table="bars_1m")
            t = pd.to_datetime(x["event_time"], utc=True)
            x = x[(t >= pd.Timestamp("2019-12-01", tz="UTC")).to_numpy()]
            ts = pd.to_datetime(x["event_time"], utc=True).dt.tz_convert(NY).dt.tz_localize(None)
            es[i] = pd.Series(x["close"].astype(float).to_numpy(), index=pd.DatetimeIndex(ts)).sort_index()
    c0 = st.as_of(CUTOFF, "ES.c.0", ["close"], table="bars_1m")
    t = pd.to_datetime(c0["event_time"], utc=True)
    c0 = c0[(t >= pd.Timestamp("2019-12-01", tz="UTC")).to_numpy()]
    ts = pd.to_datetime(c0["event_time"], utc=True).dt.tz_convert(NY).dt.tz_localize(None)
    es_c0 = pd.Series(c0["close"].astype(float).to_numpy(), index=pd.DatetimeIndex(ts)).sort_index()
    notes.append(f"SPX.SET dates in [2020-01-17, 2025-06-20]: {len(sets)}; ES.F contracts loaded {len(es)}")
    return Base(sets, sess, spx, spx_close, ids_by_exp, es, es_c0, notes)


def prev_sess(base: Base, day) -> pd.Timestamp:
    i = base.sess.searchsorted(pd.Timestamp(day)) - 1
    return base.sess[i]


def next_sess(base: Base, day) -> pd.Timestamp:
    i = base.sess.searchsorted(pd.Timestamp(day), side="right")
    return base.sess[i]


def spx_bar(base: Base, day, mod: int) -> float:
    """close of the SPX RTH bar labelled ``mod`` (minutes after midnight NY) on ``day``; the last bar at or before it."""
    x = base.spx[(base.spx["date"] == pd.Timestamp(day)) & (base.spx["mod"] <= mod)]
    return float(x["close"].iloc[-1]) if len(x) else float("nan")


def held_contract(base: Base, ts: pd.Timestamp) -> str:
    """the ES.F contract whose bar labelled ``ts`` (NY naive) equals the ES.c.0 bar there (the front by c.0). If ES.c.0
    has no bar at ``ts`` (quarterly SET mornings: c.0 still maps the contract that stopped at 09:30 and settles to the
    SOQ), the nearest-expiry ES.F contract WITH a bar at ``ts`` (= the front tradable contract; identical to c.0 whenever
    c.0 trades) — plumbing fix of R3, recorded in the debate file."""
    if ts not in base.es_c0.index:
        live = sorted(k for k, s in base.es.items() if ts in s.index)
        assert live, f"no ES.F bar at {ts}"
        HELD_FALLBACK.append(ts)
        return live[0]
    px = base.es_c0.loc[ts]
    if isinstance(px, pd.Series):
        px = float(px.iloc[-1])
    best, err = None, math.inf
    for k, s in base.es.items():
        if ts in s.index:
            v = s.loc[ts]
            v = float(v.iloc[-1]) if isinstance(v, pd.Series) else float(v)
            if abs(v - px) < err:
                best, err = k, abs(v - px)
    assert best is not None and err < 1e-9, f"no ES.F matches ES.c.0 at {ts}"
    return best


def es_px(base: Base, cid: str, ts: pd.Timestamp, max_back_min: int = 5) -> tuple[float, bool]:
    """close of the held contract's bar labelled ``ts``; else the last bar within ``max_back_min`` before (flag False)."""
    s = base.es[cid]
    if ts in s.index:
        v = s.loc[ts]
        return (float(v.iloc[-1]) if isinstance(v, pd.Series) else float(v)), True
    j = s.index.searchsorted(ts) - 1
    if j >= 0 and (ts - s.index[j]) <= pd.Timedelta(minutes=max_back_min):
        return float(s.iloc[j]), False
    return float("nan"), False


def daily_rows(st: Store, ids: list[str], t_read: pd.Timestamp) -> pd.DataFrame:
    df = st.as_of(t_read, ids, ["open", "close", "volume", "cp_flag", "strike"], table="options_daily")
    ev = pd.to_datetime(df["event_time"], utc=True)
    av = pd.to_datetime(df["available_ts"], utc=True)
    assert (av <= t_read).all() and (ev <= CUTOFF).all(), "K0-e: daily row visible after its use or after the cutoff"
    df = df.assign(date=ev.dt.tz_localize(None).dt.normalize(), K=df["strike"].astype(float),
                   cp=df["cp_flag"].astype(str), close=df["close"].astype(float), open=df["open"].astype(float),
                   volume=df["volume"].astype(float))
    return df[["instrument_id", "date", "K", "cp", "open", "close", "volume"]]


def adv_sigma(rows: pd.DataFrame, last_date: pd.Timestamp) -> pd.DataFrame:
    """engine ADV (mean volume of the contract's last 20 rows dated <= last_date) and sigma (std of the daily log close
    changes of those rows, floored at 0.05) per instrument."""
    r = rows[rows["date"] <= last_date].sort_values(["instrument_id", "date"])
    g = r.groupby("instrument_id").tail(20)

    def sig(c: pd.Series) -> float:
        c = c[c > 0].to_numpy()
        if len(c) < 3:
            return 0.05
        return max(float(np.std(np.diff(np.log(c)), ddof=1)), 0.05)
    out = g.groupby("instrument_id").agg(adv=("volume", "mean"), K=("K", "first"), cp=("cp", "first"), n=("volume", "size"))
    out["sigma"] = g.groupby("instrument_id")["close"].apply(sig)
    return out
