"""vx_term_slope: VX.c.1 settle minus VX.c.0 settle (unadjusted continuous series)."""

from __future__ import annotations

import pandas as pd

from src.data.futures_calendar import splice


def vx_term_slope(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """Pure function of ``events`` (Cboe ``futures_daily`` rows visible at ``T``) and ``T``.

    Splices c0/c1 with the continuous-series roll rule and returns ``c1.settle - c0.settle`` on
    the latest trade date present in c0, requiring that same date in c1. NaN if either settle is
    missing (no forward fill) or the series is empty.
    """
    c0 = splice(events, 0, "unadjusted")
    c1 = splice(events, 1, "unadjusted")
    if c0.empty or c1.empty:
        return float("nan")
    last = c0.iloc[-1]
    match = c1[c1["event_time"] == last["event_time"]]
    if match.empty:
        return float("nan")
    d = float(match["settle"].iloc[0]) - float(last["settle"])
    return d if d == d else float("nan")
