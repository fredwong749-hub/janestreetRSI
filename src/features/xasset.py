"""Cross-asset implied-vol gap for the F4-G card (research/2026-11-16-sweep-5/README.md, INFRA-A-000019).

``xasset_iv_gap`` = ln VIX - mean(ln OVX, ln GVZ, ln VXTLT, ln VXEEM) on the latest trade date with a visible VIX row
in ``(T - 10 days, T]`` (``index_daily`` Cboe closes, visible at trade date 16:30 ET, ASSUMED, manifest
``sources.cboe.index_history``; INFRA-A-000016). All four receivers must have a row on that same date with a close
> 0 (no forward fill), else NaN. VXFXI is not used (its break after 2022-02-11, DATA.md). VXEEM starts 2011-03-16, so
the feature is NaN before then.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

LEAD = "VIX"
RECEIVERS = ("OVX", "GVZ", "VXTLT", "VXEEM")
LB = pd.Timedelta(days=10)


def xasset_iv_gap(events: pd.DataFrame, T: pd.Timestamp) -> float:
    if events.empty:
        return float("nan")
    ev = pd.to_datetime(events["event_time"], utc=True)
    m = (ev > T - LB).to_numpy() & (ev <= T).to_numpy()
    if "available_ts" in events:   # restates Store.as_of visibility (16:30 ET rule) for frames handed in directly
        m &= (pd.to_datetime(events["available_ts"], utc=True) <= T).to_numpy()
    if not m.any():
        return float("nan")
    sub = events[m]
    ev = ev[m]
    iid = sub["instrument_id"].astype(str).to_numpy()
    lead = iid == LEAD
    if not lead.any():
        return float("nan")
    d = ev[lead].max()
    on_d = (ev == d).to_numpy()
    close = sub["close"].to_numpy(dtype=float, na_value=np.nan)
    vals = {}
    for k in (LEAD, *RECEIVERS):
        x = close[on_d & (iid == k)]
        if len(x) == 0 or not np.isfinite(x[-1]) or x[-1] <= 0:
            return float("nan")
        vals[k] = float(x[-1])
    return float(np.log(vals[LEAD]) - np.mean([np.log(vals[k]) for k in RECEIVERS]))
