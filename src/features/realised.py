"""Daily realised measures of SPX from RTH 1-minute bars (catalogue a2 / a5 / a8 / a9; docs/architecture/09 L1).

ONE implementation serves both the registry (``f(events, T)`` below, A12 offline = online) and the vectorised vol-agent
build (``src.volagent.features`` imports ``session_stats`` and the ``*_series`` reducers from here).

Session statistics (``session_stats``): per New-York session date, from bars with ``session_phase == 'rth'``, the squared
log returns between consecutive-minute closes of the same date (a missing minute drops that return; never bridged):
``rv`` = sum r^2, ``bv`` = pi/2 sum |r_i||r_{i-1}| over consecutive pairs (Barndorff-Nielsen & Shephard 2004),
``rs_neg`` / ``rs_pos`` = sum r^2 over r < 0 / r > 0 (Barndorff-Nielsen, Kinnebrock & Shephard 2010), ``rq4`` = sum r^4,
``n_ret`` returns, ``n_bars`` bars, RTH ``open`` (first bar's open) / ``high`` / ``low`` / ``close`` (last bar's close) and
``avail`` (latest ``available_ts`` used).

Registry functions: a session counts at T iff it is COMPLETE at T (its NY date is before T's NY date, or it is T's date
and T >= 16:01:01 ET, when the 16:00 bar is visible under the 61 s rule) and it has ``n_bars >= MIN_BARS`` (the vol-agent
session calendar, half days included). Rows are first masked to the declared window ``(T - lookback, T]`` and a session
whose date is T - lookback's NY date or earlier is dropped (it may be cut by the window), so extra history changes
nothing. A value needs the last ``k`` (or ``k + 1``) such sessions inside the window, else NaN.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

NY = "America/New_York"
MIN_BARS = 150                                     # session calendar of the vol agent (data.load_spx)
CLOSE_VISIBLE = pd.Timedelta(hours=16, minutes=1, seconds=1)   # the 16:00 bar is usable from 16:01:01 ET

LB_1D = pd.Timedelta(days=10)
LB_5D = pd.Timedelta(days=14)
LB_22D = pd.Timedelta(days=45)


def _ny_date(ev: pd.Series) -> np.ndarray:
    return pd.to_datetime(ev, utc=True).dt.tz_convert(NY).dt.tz_localize(None).dt.normalize().to_numpy()


def session_stats(bars: pd.DataFrame) -> pd.DataFrame:
    """Pure: SPX ``bars_1m`` rows (event_time, session_phase, close; optional open, high, low, available_ts) -> one row
    per NY session date (index ``date``) with the columns listed in the module docstring. Only ``rth`` bars are used."""
    b = bars[bars["session_phase"].astype(str) == "rth"]
    ev = pd.to_datetime(b["event_time"], utc=True)
    order = np.argsort(ev.to_numpy(), kind="stable")
    ev = ev.iloc[order]
    date = _ny_date(ev)
    t = ev.dt.tz_localize(None).to_numpy().astype("datetime64[s]").astype(np.int64)
    c = b["close"].to_numpy(float)[order]

    def col(name: str, fallback: np.ndarray) -> np.ndarray:
        return b[name].to_numpy(float)[order] if name in b else fallback

    o, h, lo = col("open", c), col("high", c), col("low", c)
    av = (pd.to_datetime(b["available_ts"], utc=True).to_numpy()[order] if "available_ts" in b
          else np.full(len(b), np.datetime64("NaT", "ns")))
    lc = np.log(c)
    same = np.r_[False, date[1:] == date[:-1]]
    consec = same & np.r_[False, np.diff(t) == 60]
    r = np.where(consec, np.r_[0.0, np.diff(lc)], np.nan)
    r_prev = np.r_[np.nan, r[:-1]]
    pair = np.isfinite(r) & np.isfinite(r_prev) & consec & np.r_[False, consec[:-1]]
    fin = np.isfinite(r)
    df = pd.DataFrame({"date": date, "r2": np.where(fin, r * r, 0.0),
                       "neg": np.where(fin & (r < 0), r * r, 0.0),
                       "pos": np.where(fin & (r > 0), r * r, 0.0),
                       "r4": np.where(fin, r ** 4, 0.0),
                       "bp": np.where(pair, np.abs(r) * np.abs(r_prev), 0.0),
                       "nr": fin.astype(int), "o": o, "h": h, "l": lo, "c": c, "av": av})
    g = df.groupby("date", sort=True)
    out = pd.DataFrame({"open": g["o"].first(), "high": g["h"].max(), "low": g["l"].min(), "close": g["c"].last(),
                        "rv": g["r2"].sum(), "bv": g["bp"].sum() * (np.pi / 2.0), "rs_neg": g["neg"].sum(),
                        "rs_pos": g["pos"].sum(), "n_ret": g["nr"].sum(), "n_bars": g["c"].size(), "avail": g["av"].max(),
                        "rq4": g["r4"].sum()})
    out.index = pd.DatetimeIndex(out.index, name="date")
    return out


# --------------------------------------------------------------------------------------------- vectorised reducers
# Rows = consecutive sessions of the study calendar; value at row D uses rows <= D only. Strict windows (NaN until full).
def _log(x: pd.Series) -> pd.Series:
    x = x.astype(float)
    return np.log(x.where(x > 0))


def _s(x: pd.Series, k: int) -> pd.Series:
    return x.rolling(k, min_periods=k).sum()


def r_on(s: pd.DataFrame) -> pd.Series:
    """Overnight log return into D: ln(RTH open of D / RTH close of the previous session row)."""
    return _log(s["open"] / s["close"].shift(1))


def rvtot(s: pd.DataFrame) -> pd.Series:
    """RTH RV of D plus the squared overnight return into D."""
    return s["rv"] + r_on(s) ** 2


def jump_share_series(s: pd.DataFrame, k: int = 22) -> pd.Series:
    """1 - sum_k BV / sum_k RV, clipped to [0, 1]."""
    return (1.0 - _s(s["bv"], k) / _s(s["rv"], k)).clip(lower=0.0, upper=1.0)


def neg_share_series(s: pd.DataFrame, k: int = 5) -> pd.Series:
    """sum_k RS- / sum_k RV."""
    return _s(s["rs_neg"], k) / _s(s["rv"], k)


def on_share_series(s: pd.DataFrame, k: int = 22) -> pd.Series:
    """sum_k r_on^2 / sum_k (RV + r_on^2): overnight share of total close-to-close variance."""
    return _s(r_on(s) ** 2, k) / _s(rvtot(s), k)


def rq_ratio_series(s: pd.DataFrame) -> pd.Series:
    """sqrt(RQ) / RV of D with RQ = (n / 3) sum r^4 (Bollerslev, Patton & Quaedvlieg 2016); NaN if RV <= 0."""
    rq = s["n_ret"].astype(float) / 3.0 * s["rq4"].astype(float)
    return np.sqrt(rq) / s["rv"].astype(float).where(s["rv"] > 0)


# --------------------------------------------------------------------------------------------- registry functions
def complete_sessions(events: pd.DataFrame, T: pd.Timestamp, lookback: pd.Timedelta) -> pd.DataFrame:
    """Session stats of the complete sessions at T inside the window (module docstring); sorted by date."""
    ev = pd.to_datetime(events["event_time"], utc=True)
    w = events[((ev > T - lookback) & (ev <= T)).to_numpy()]
    s = session_stats(w)
    t_ny = T.tz_convert(NY)
    today = pd.Timestamp(t_ny.date())
    first_cut = pd.Timestamp((T - lookback).tz_convert(NY).date())
    done = (s.index < today) | ((s.index == today) & (t_ny - t_ny.normalize() >= CLOSE_VISIBLE))
    return s[done & (s.index > first_cut) & (s["n_bars"] >= MIN_BARS)]


def _last(series_fn, events: pd.DataFrame, T: pd.Timestamp, lookback: pd.Timedelta, rows: int) -> float:
    if events.empty:
        return float("nan")
    s = complete_sessions(events, T, lookback)
    if len(s) < rows:
        return float("nan")
    v = float(series_fn(s.iloc[-rows:]).iloc[-1])
    return v if np.isfinite(v) else float("nan")


def rs_neg_share_5d(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """sum RS- / sum RV over the last 5 complete sessions (= vol-agent ``neg_semivar_share_5d``)."""
    return _last(neg_share_series, events, T, LB_5D, 5)


def jump_share_22d(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """clip(1 - sum BV / sum RV, 0, 1) over the last 22 complete sessions (= vol-agent ``jump_share_22d``)."""
    return _last(jump_share_series, events, T, LB_22D, 22)


def overnight_share_22d(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """sum r_on^2 / sum (RV + r_on^2) over the last 22 complete sessions; r_on needs the 23rd session's close
    (= vol-agent ``on_share_22d``)."""
    return _last(on_share_series, events, T, LB_22D, 23)


def rq_ratio(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """sqrt(RQ) / RV of the last complete session."""
    return _last(rq_ratio_series, events, T, LB_1D, 1)
