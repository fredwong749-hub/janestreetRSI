"""Shared fixtures for the engine tests: a synthetic one-instrument store and scripted strategies."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from src.backtest.strategy_api import Context, Order
from src.data.schema import FAR_FUTURE
from src.data.store import Store

BASE = pd.Timestamp("2024-03-04T15:00:00Z")  # 10:00 ET, an RTH minute
FAR = pd.Timestamp(FAR_FUTURE).tz_localize("UTC") if pd.Timestamp(FAR_FUTURE).tzinfo is None else pd.Timestamp(FAR_FUTURE)
SRC = "databento.glbx.es_c0_ohlcv_1m"
OPENS = [4500, 4502, 4501, 4505, 4507, 4506, 4510, 4512, 4511, 4515]
CLOSES = [4501, 4501, 4503, 4506, 4506, 4509, 4511, 4510, 4514, 4516]


def bars(opens: list[float], closes: list[float], start: pd.Timestamp = BASE, phase: str | list[str] = "rth",
         volume: int | None = 1000, contract: int | list[int] = 1, delay_s: int = 61, seq0: int = 0,
         instrument: str = "ES.c.0", source: str = SRC) -> pd.DataFrame:
    n = len(opens)
    ev = pd.date_range(start, periods=n, freq="min", tz="UTC").astype("datetime64[us, UTC]")
    av = ev + pd.Timedelta(seconds=delay_s)
    o, c = pd.Series(opens, dtype=float), pd.Series(closes, dtype=float)
    df = pd.DataFrame({
        "instrument_id": instrument, "event_time": ev, "available_ts": av, "valid_from": ev,
        "valid_to": FAR, "knowledge_from": av, "knowledge_to": FAR,
        "source": source, "source_seq": range(seq0, seq0 + n),
        "open": o, "high": pd.concat([o, c], axis=1).max(axis=1) + 1, "low": pd.concat([o, c], axis=1).min(axis=1) - 1,
        "close": c, "volume": volume, "contract_id": contract, "session_phase": phase,
    })
    return df


def make_store(root: Path, frames: list[pd.DataFrame]) -> Store:
    (root / "canonical").mkdir(parents=True, exist_ok=True)
    s = Store(root / "canonical")
    s.append(pd.concat(frames, ignore_index=True), table="bars_1m")
    return Store(root / "canonical")


def cfg(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "instruments": ["ES.c.0"], "start": "2024-03-04", "end": "2024-03-04", "frictionless": True,
        "risk": {"max_abs_position": 5, "max_order_qty": 5}, "allow_unregistered_snapshot": True,
        "adv": {"days": 20, "fallback": 1_000_000},
    }
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            base[k] = {**base[k], **v}
        else:
            base[k] = v
    return base


def bar_ts(i: int) -> pd.Timestamp:
    """``ctx.now`` while bar i is being processed."""
    return BASE + pd.Timedelta(minutes=i, seconds=61)


@dataclass
class Scripted:
    """Submits the given orders when ctx.now equals the availability time of bar i."""

    script: dict[int, list[Order]] = field(default_factory=dict)
    seen: list[pd.Timestamp] = field(default_factory=list)

    def on_bar(self, ctx: Context) -> None:
        self.seen.append(ctx.now)
        i = int((ctx.now - BASE - pd.Timedelta(seconds=61)) / pd.Timedelta(minutes=1))
        for o in self.script.get(i, []):
            ctx.submit(o)


class Silent:
    def on_bar(self, ctx: Context) -> None:
        return None
