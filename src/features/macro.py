"""days_to_next_fomc: calendar days from T to the next scheduled FOMC decision visible at T."""

from __future__ import annotations

import pandas as pd


def days_to_next_fomc(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """Pure function of ``events`` (``macro_events`` rows for ``MACRO.FOMC`` visible at ``T``) and ``T``.

    Returns ``(event_ts - T)`` in fractional calendar days for the earliest *scheduled* decision
    with ``event_ts > T``. NaN if none is visible (the schedule is known 60 days ahead, so a gap
    longer than that, or an empty frame, gives NaN). Unscheduled statements are ignored: they are
    never knowable in advance.
    """
    if events.empty:
        return float("nan")
    ts = pd.to_datetime(events["event_ts"], utc=True)
    ahead = ts[(events["scheduled"].astype(bool)) & (ts > T)]
    if ahead.empty:
        return float("nan")
    return float((ahead.min() - T).total_seconds() / 86400.0)
