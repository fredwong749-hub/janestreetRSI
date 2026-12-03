"""vix_term_state: VIX9D close / VIX3M close on the latest common trade date (Cboe index histories)."""

from __future__ import annotations

import pandas as pd


def vix_term_state(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """Pure function of ``events`` (``index_daily`` rows for ``VIX9D`` and ``VIX3M`` visible at ``T``) and ``T``.

    Takes the latest ``event_time`` with a visible VIX9D row and returns ``VIX9D.close / VIX3M.close`` on
    that same date. NaN if either series is empty, if VIX3M has no row on that date (no forward fill),
    or if either close is null. Both rows become visible at trade date 16:30 ET (ASSUMED), so the
    value changes once per trading day after the close.
    """
    if events.empty:
        return float("nan")
    inst = events["instrument_id"].astype(str)
    short = events[inst == "VIX9D"]
    if short.empty:
        return float("nan")
    last = short.iloc[-1]
    long_ = events[(inst == "VIX3M") & (events["event_time"] == last["event_time"])]
    if long_.empty:
        return float("nan")
    num, den = float(last["close"]), float(long_["close"].iloc[0])
    if not (num == num and den == den) or den == 0.0:
        return float("nan")
    return num / den
