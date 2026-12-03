"""The F1 opening-window chain and log-HAR4 forecast (F1-000001 validated forecast; spec docs/knowledge/F1/hypothesis_F1-000002.md).

Pure functions ``f(events, T)`` of SPX ``bars_1m`` rows (event_time, close, session_phase) visible at T.

Chain (fixed rules, as ``docs/knowledge/F1/scripts/f1_000001_falsify.py::chain_1010``): the window of session d, Y_d,
is the sum of squared log returns from the previous session's 10:00 ET bar to d's 10:00 ET bar: consecutive-minute RTH
returns of d-1 after its 10:00 bar, the overnight gap (d's first RTH close vs d-1's last RTH close) as ONE return, and
d's consecutive-minute returns up to its 10:00 bar. A session without a 10:00 bar makes its window and the next NaN
(never a 2-session window); a missing 16:00 print starts the overnight return at the last available bar; early closes
give the shorter chain, not rescaled.

O_d = the registered ``rv_rth_30m`` evaluated through ``Store.as_of`` at 10:01:01 ET of d: squared consecutive-minute
returns of RTH bars labelled 09:31-10:00 (the 10:01 bar is not visible at 10:01:01 under the 61 s rule), i.e. 29
returns. (The F1 script passed the whole session to ``rv_rth_30m`` and so also counted the 10:00->10:01 return, a
one-bar look-ahead; the registered definition is the point-in-time one. ``tests/test_features_volreg.py`` pins O_d to
``rv_rth_30m`` on as_of-visible bars.)

The current session d* at T is the latest session whose 10:01:01 ET is <= T (its 10:00 bar is visible). Rows are first
masked to ``(T - lookback, T]`` with ``event_time + 61 s <= T`` and sessions dated on or before T - lookback's NY date
are dropped (they may be cut by the window), so extra history changes nothing.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

NY = "America/New_York"
BAR_DELAY = pd.Timedelta(seconds=61)
DECISION_MIN = 10 * 60
O_FIRST_MIN = 9 * 60 + 32                     # first return inside rv_rth_30m's window at 10:01:01 (09:31 -> 09:32)
T_DECISION = pd.Timedelta(hours=10, minutes=1, seconds=1)
WINDOW = 1000                                 # HAR4 training pairs (load-bearing, F1-000002 S1)

LB_1D = pd.Timedelta(days=10)
LB_5D = pd.Timedelta(days=14)
LB_22D = pd.Timedelta(days=45)
LB_HAR = pd.Timedelta(days=1600)              # max span of 1,022 complete sessions 2008-2025 is 1,496 days (F1-000002 S2)


def _us(x) -> np.ndarray:
    """int64 microseconds since the epoch of naive / UTC datetime values (no object arrays)."""
    return np.asarray(x, dtype="datetime64[us]").astype(np.int64)


US_MIN, US_DAY = 60_000_000, 86_400_000_000


def chain_table(events: pd.DataFrame, T: pd.Timestamp, lookback: pd.Timedelta) -> pd.DataFrame:
    """One row per session (index = NY date) up to and including d*: ``Y`` (chain window, NaN per the rules) and ``O``.
    Empty frame if nothing is visible."""
    empty = pd.DataFrame({"Y": pd.Series(dtype=float), "O": pd.Series(dtype=float)})
    if events.empty:
        return empty
    ev = pd.DatetimeIndex(pd.to_datetime(events["event_time"], utc=True))
    t = _us(ev.tz_localize(None))
    t_hi = int(_us((T - BAR_DELAY).tz_convert("UTC").tz_localize(None)))
    t_lo = int(_us((T - lookback).tz_convert("UTC").tz_localize(None)))
    keep = (t > t_lo) & (t <= t_hi) & (events["session_phase"].astype(str).to_numpy() == "rth")
    if not keep.any():
        return empty
    t = t[keep]
    c = events["close"].to_numpy(float)[keep]
    loc = _us(ev[keep].tz_convert(NY).tz_localize(None))
    o = np.argsort(t, kind="stable")
    t, c, loc = t[o], c[o], loc[o]
    d = loc // US_DAY                                # NY calendar day number
    first_cut = int(_us(pd.Timestamp((T - lookback).tz_convert(NY).date()))) // US_DAY
    m = d > first_cut
    if not m.any():
        return empty
    t, c, loc, d = t[m], c[m], loc[m], d[m]
    mod = (loc % US_DAY) // US_MIN
    lc = np.log(c)
    r2 = np.r_[np.nan, np.diff(lc) ** 2]
    new_day = np.r_[True, d[1:] != d[:-1]]
    same_min = np.r_[False, np.diff(t) == US_MIN] & ~new_day
    r2 = np.where((same_min | new_day) & np.isfinite(r2), r2, np.nan)
    sess = np.cumsum(new_day) - 1
    n = int(sess[-1]) + 1
    win = sess + (mod > DECISION_MIN)
    fin = np.isfinite(r2)
    Y = np.bincount(win[fin], weights=r2[fin], minlength=n + 1)[:n]
    Y = np.where(np.bincount(win[fin], minlength=n + 1)[:n] > 0, Y, np.nan)
    in_o = same_min & fin & (mod >= O_FIRST_MIN) & (mod <= DECISION_MIN)
    O = np.bincount(sess[in_o], weights=r2[in_o], minlength=n)
    O = np.where(np.bincount(sess[in_o], minlength=n) > 0, O, np.nan)
    has_10 = np.bincount(sess[mod == DECISION_MIN], minlength=n) > 0
    ok = has_10 & np.r_[False, has_10[:-1]]
    Y = np.where(ok, Y, np.nan)
    days = d[new_day]
    dates = pd.DatetimeIndex((days * US_DAY).astype("datetime64[us]"))
    out = pd.DataFrame({"Y": Y, "O": O}, index=dates)
    # d*: the latest session whose 10:00 bar is visible at T (10:01:01 ET <= T)
    dec = (dates.tz_localize(NY) + T_DECISION).tz_convert("UTC")
    return out[np.asarray(dec <= T)]


def _strict_mean(y: np.ndarray, k: int) -> float:
    if len(y) < k:
        return float("nan")
    tail = y[-k:]
    return float(tail.mean()) if np.all(np.isfinite(tail)) else float("nan")


def rv_1010_1d(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """Y_{d*}: chain variance from the previous session's 10:00 bar to d*'s 10:00 bar (daily variance units)."""
    ch = chain_table(events, T, LB_1D)
    return float(ch["Y"].iloc[-1]) if len(ch) else float("nan")


def rv_1010_5d(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """Strict mean of the last 5 chain windows ending at d* (NaN if any is NaN)."""
    return _strict_mean(chain_table(events, T, LB_5D)["Y"].to_numpy(), 5)


def rv_1010_22d(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """Strict mean of the last 22 chain windows ending at d* (NaN if any is NaN)."""
    return _strict_mean(chain_table(events, T, LB_22D)["Y"].to_numpy(), 22)


def rv_ratio_d_m(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """ln Y_{d*} - ln rv_1010_22d (spike / decay position in the Corsi cascade); NaN if either is NaN or <= 0."""
    y = chain_table(events, T, LB_22D)["Y"].to_numpy()
    d, m = (float(y[-1]) if len(y) else float("nan")), _strict_mean(y, 22)
    return float(np.log(d) - np.log(m)) if d > 0 and m > 0 else float("nan")


def har_design(ch: pd.DataFrame) -> pd.DataFrame:
    """[Y_d, strict 5-mean, strict 22-mean, O_d] per session row (the F1 column order d, w, m, o)."""
    Y = ch["Y"]
    return pd.DataFrame({"d": Y, "w": Y.rolling(5, min_periods=5).mean(), "m": Y.rolling(22, min_periods=22).mean(),
                         "o": ch["O"]}, index=ch.index)


def har4_log_forecast(ch: pd.DataFrame, window: int = WINDOW) -> float:
    """exp(x'b + s^2/2): OLS with intercept of ln Y_{s+1} on ln [Y_s, w_s, m_s, O_s] over the last ``window`` complete
    pairs with s + 1 <= d* (numpy lstsq, fixed column order); x = the row of d*; s^2 = training residual variance.
    NaN below ``window`` pairs or if x has a NaN / non-positive entry."""
    X = har_design(ch).to_numpy(float)
    if len(X) < 2:
        return float("nan")
    with np.errstate(divide="ignore", invalid="ignore"):
        lX = np.where(X > 0, np.log(np.where(X > 0, X, 1.0)), np.nan)
    y = np.r_[lX[1:, 0], np.nan]                   # ln Y_{s+1}
    ok = np.isfinite(lX).all(axis=1) & np.isfinite(y)
    idx = np.flatnonzero(ok)
    if len(idx) < window or not np.isfinite(lX[-1]).all():
        return float("nan")
    idx = idx[-window:]
    A = np.column_stack([np.ones(window), lX[idx]])
    beta, *_ = np.linalg.lstsq(A, y[idx], rcond=None)
    s2 = float(np.mean((y[idx] - A @ beta) ** 2))
    return float(np.exp(np.r_[1.0, lX[-1]] @ beta + 0.5 * s2))


def har4_log_fc_1d(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """One-session-ahead forecast of Y_{d*+1} (daily variance, 10:00 -> 10:00 ET) from the rolling-1000 log-HAR4."""
    return har4_log_forecast(chain_table(events, T, LB_HAR))
