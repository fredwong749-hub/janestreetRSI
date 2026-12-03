"""spx_option_volume_total: total traded volume of all SPX index option contracts on the latest visible day."""

from __future__ import annotations

import pandas as pd


def spx_option_volume_total(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """Pure function of ``events`` (``options_daily`` rows visible at ``T``, any roots) and ``T``.

    Takes the latest ``event_time`` (UTC date) among the visible rows and returns the sum of ``volume`` over
    every contract with a row on that date (SPX and SPXW alike). NaN if nothing is visible. A daily option
    bar of UTC date D is visible from D + 1 day 00:00:01 UTC (ASSUMED), so the value at T is the volume of
    the last complete UTC day before T on which any contract traded.
    """
    if events.empty:
        return float("nan")
    ev = events["event_time"]
    last = ev.max()
    return float(events.loc[ev == last, "volume"].sum())
