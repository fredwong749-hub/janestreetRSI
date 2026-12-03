"""rv_rth_30m: realized variance of SPX RTH 1-minute log returns over the trailing 30 minutes."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.etl.sessions import classify_sessions

LOOKBACK = pd.Timedelta(minutes=31)
MINUTE = pd.Timedelta(minutes=1)


def rv_rth_30m(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """Pure function of ``events`` (SPX ``bars_1m`` rows visible at ``T``: event_time, close) and ``T``.

    Uses bars labelled in ``[T-31m, T]`` whose ``session_phase`` is ``rth``, and the squared log
    returns between *consecutive-minute* bars (a missing minute drops that return rather than
    bridging it). Rows are only read inside the window, so extra older history changes nothing.
    NaN if there is no valid return.
    """
    ev = pd.to_datetime(events["event_time"], utc=True)
    m = (ev >= T - LOOKBACK) & (ev <= T)
    if not m.any():
        return float("nan")
    t = ev[m].reset_index(drop=True)
    c = events.loc[m.to_numpy(), "close"].astype(float).reset_index(drop=True)
    order = np.argsort(t.to_numpy(), kind="stable")
    t, c = t.iloc[order].reset_index(drop=True), c.iloc[order].reset_index(drop=True)
    rth = classify_sessions("SPX", pd.DatetimeIndex(t)) == "rth"
    t, c = t[rth].reset_index(drop=True), c[rth].reset_index(drop=True)
    if len(t) < 2:
        return float("nan")
    consecutive = (t.diff().iloc[1:] == MINUTE).to_numpy()
    r = np.diff(np.log(c.to_numpy()))
    r = r[consecutive & np.isfinite(r)]
    return float(np.sum(r * r)) if len(r) else float("nan")
