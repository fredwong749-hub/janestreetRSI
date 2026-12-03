"""cftc_dealer_net_es: dealer net futures position in E-mini S&P 500 from the latest visible TFF report."""

from __future__ import annotations

import pandas as pd


def cftc_dealer_net_es(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """Pure function of ``events`` (``positioning_weekly`` rows for ``CFTC.ES`` visible at ``T``) and ``T``.

    Returns ``dealer_positions_long_all - dealer_positions_short_all`` (contracts) of the row with the
    latest ``event_time`` (report as-of Tuesday). NaN if no report is visible or either count is null.
    A report is visible only from its ASSUMED release (Friday 15:30 ET or later, see
    ``ingest.cftc_release_ts``), so on a Wednesday the value is still the previous week's.
    """
    if events.empty:
        return float("nan")
    last = events.iloc[-1]
    lo, sh = last["dealer_positions_long_all"], last["dealer_positions_short_all"]
    if pd.isna(lo) or pd.isna(sh):
        return float("nan")
    return float(int(lo) - int(sh))
