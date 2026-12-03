"""Strategy-facing API of the event-driven engine (Rubric B3).

A strategy sees the world ONLY through :class:`Context`:

* ``ctx.now``                       UTC time of the event being processed (a bar's ``available_ts``)
* ``ctx.as_of(instruments, fields, table=None, lookback=None)``  point-in-time data (the one data path)
* ``ctx.instruments(table, prefix=None)``  the ids with a row visible at ``ctx.now`` (INFRA-B-000014)
* ``ctx.position(instrument)``      signed position
* ``ctx.submit(order)`` / ``ctx.cancel(order_id)``

The Context carries only closures (``__slots__``, no ``__dict__``): it exposes no Store, no file
path, no frame of bars and no future data. The engine builds one Context per run and moves its
clock forward before each ``on_bar``.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import pandas as pd

BUY = "buy"
SELL = "sell"
MARKET = "market"
LIMIT = "limit"


@dataclass(frozen=True)
class Order:
    """An order request. ``qty`` is a positive integer; direction is ``side``."""

    instrument: str
    side: str  # 'buy' | 'sell'
    qty: int
    type: str = MARKET  # 'market' | 'limit'
    limit_price: float | None = None
    ttl_bars: int = 1  # limit orders: bars (of the instrument) the order stays live after it becomes eligible
    tag: str = ""

    def __post_init__(self) -> None:
        if self.side not in (BUY, SELL):
            raise ValueError(f"side must be 'buy' or 'sell', got {self.side!r}")
        if self.type not in (MARKET, LIMIT):
            raise ValueError(f"type must be 'market' or 'limit', got {self.type!r}")
        if int(self.qty) != self.qty or self.qty <= 0:
            raise ValueError(f"qty must be a positive integer, got {self.qty!r}")
        if self.type == LIMIT and (self.limit_price is None or not self.limit_price > 0):
            raise ValueError("limit order needs limit_price > 0")
        if self.type == MARKET and self.limit_price is not None:
            raise ValueError("market order cannot carry limit_price")
        if self.ttl_bars < 1:
            raise ValueError("ttl_bars must be >= 1")

    @property
    def sign(self) -> int:
        return 1 if self.side == BUY else -1


def _no_listing(table: str, prefix: str | None) -> list[str]:
    """Default of a Context built without the engine's listing closure (hand-built probe contexts)."""
    raise RuntimeError("ctx.instruments is only available inside an engine run")


class Context:
    """The only handle a strategy gets. Built by the engine; see module docstring."""

    __slots__ = ("_now", "_as_of", "_position", "_submit", "_cancel", "_instruments")

    def __init__(self, now: Callable[[], pd.Timestamp], as_of: Callable[..., pd.DataFrame],
                 position: Callable[[str], int], submit: Callable[[Order], int], cancel: Callable[[int], bool],
                 instruments: Callable[[str, str | None], list[str]] | None = None) -> None:
        object.__setattr__(self, "_now", now)
        object.__setattr__(self, "_as_of", as_of)
        object.__setattr__(self, "_position", position)
        object.__setattr__(self, "_submit", submit)
        object.__setattr__(self, "_cancel", cancel)
        object.__setattr__(self, "_instruments", instruments or _no_listing)

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("Context is read-only")

    @property
    def now(self) -> pd.Timestamp:
        return self._now()

    def as_of(self, instruments: str | Iterable[str] | None, fields: str | Sequence[str] | None,
              table: str | None = None, lookback: pd.Timedelta | str | None = None) -> pd.DataFrame:
        """``Store.as_of(ctx.now, instruments, fields, table=table)``. ``lookback`` (optional) keeps only rows
        with ``event_time >= now - lookback`` and lets the engine answer from a point-in-time window instead of
        copying the whole history (same rows, much faster)."""
        return self._as_of(instruments, fields, table, lookback)

    def instruments(self, table: str, prefix: str | None = None) -> list[str]:
        """The sorted ids of ``table`` (any table the Store holds, streamed or not) that start with ``prefix`` AND have
        at least one row visible at ``ctx.now`` (``available_ts <= now``; the Store's visibility rule): exactly the ids
        for which ``ctx.as_of(ids, ..., table=table)`` could return a row now. An id whose rows are all available
        after ``now`` is absent; no dates, rows or fields are returned. ``prefix=None`` (or ``""``) lists every id.
        A table the Store does not hold raises ``ValueError`` (INFRA-B-000014, docs/infra/engine.md)."""
        return self._instruments(table, prefix)

    def position(self, instrument: str) -> int:
        return self._position(instrument)

    def submit(self, order: "Order | Mapping[str, Any]") -> int:
        """Queue an order (an ``Order`` or a mapping of its fields, e.g. ``{"instrument": "ES.c.0", "side": "buy",
        "qty": 1, "type": "market"}``); returns its order id. It fills no earlier than the first bar opening after
        the signal is visible, plus latency."""
        return self._submit(order)

    def cancel(self, order_id: int) -> bool:
        return self._cancel(order_id)


@runtime_checkable
class Strategy(Protocol):
    """Live-identical strategy interface. ``on_bar`` is called for every bar whose session phase is in the
    run config's ``strategy_phases`` (default ``['rth']``). Optional hooks: ``on_start(seed, config)``.
    The object must be picklable (checkpoint/resume) and deterministic given its inputs."""

    def on_bar(self, ctx: Context) -> None: ...


def strategy_hooks(strategy: Any) -> Callable[[int, dict[str, Any]], None] | None:
    return getattr(strategy, "on_start", None)
