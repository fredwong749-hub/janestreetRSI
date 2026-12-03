"""REDTEAM-002 §3: ``positioning_weekly`` rows (CFTC Traders in Financial Futures, as-of Tuesday) must be invisible
through ``Store.as_of`` until the documented public release instant (DATA.md: Friday 15:30 America/New_York, delayed
past a federal holiday that falls in (as-of, Friday]). Three sampled report weeks: one EST week, one EDT week (the last
public report), and one with the New Year holiday inside the window. Skips when the canonical layer is not built."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

import os

_HERE = Path(__file__).resolve().parents[1] / "data" / "canonical"
_MAIN = Path("/home/fredw/quant/quant-vol-rsi/data/canonical")
CANON = Path(os.environ.get("HARNESS_CANONICAL") or (_HERE if (_HERE / "positioning_weekly").is_dir() else _MAIN))
if not (CANON / "positioning_weekly").is_dir():
    pytest.skip("canonical positioning_weekly not built in this workspace", allow_module_level=True)

from src.data.store import Store  # noqa: E402

CASES = [
    # (as-of Tuesday, release Friday, released at that Friday 15:30 ET?)
    ("2024-03-05", "2024-03-08", True),    # EST: 20:30 UTC
    ("2025-06-24", "2025-06-27", True),    # EDT: 19:30 UTC (last public report before the cutoff)
    ("2019-12-31", "2020-01-03", False),   # New Year's Day inside (as-of, Friday]: delayed past that Friday
]


@pytest.mark.parametrize("asof,friday,on_time", CASES)
def test_cftc_row_invisible_before_release(asof: str, friday: str, on_time: bool) -> None:
    s = Store(CANON)
    rel = pd.Timestamp(f"{friday} 15:30", tz="America/New_York").tz_convert("UTC")
    event = pd.Timestamp(asof, tz="UTC")

    def visible(T: pd.Timestamp) -> bool:
        df = s.as_of(T, "CFTC.ES", [], table="positioning_weekly")
        return bool((pd.to_datetime(df["event_time"], utc=True) == event).any())

    assert not visible(rel - pd.Timedelta(minutes=1)), f"{asof} report visible one minute before its release"
    assert visible(rel) == on_time, f"{asof} report visibility at {rel} should be {on_time}"
    if not on_time:
        # delayed report: still hidden through that Friday, visible by the following Friday
        assert not visible(rel + pd.Timedelta(hours=8))
        assert visible(rel + pd.Timedelta(days=7))
