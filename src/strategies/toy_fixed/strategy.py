"""toy_fixed: hard-wired rules, NO parameters. It exists to exercise the engine (B1/B6/B12), not to make money.

Rules (ES.c.0, RTH bars only; the engine calls ``on_bar`` only on RTH bars):
* signal = SPX ``rv_rth_30m`` now < ``rv_rth_30m`` 30 minutes earlier (both from the registered pure function in
  ``src.features.rv`` applied to ``ctx.as_of`` data; NaN -> no signal)
* every 5 minutes: signal -> target long 1 ES, otherwise target flat (orders only on a change of target)
* from 15:45 New York time: flat only (close at session end)
"""
from __future__ import annotations

import pandas as pd

from src.backtest.strategy_api import BUY, SELL, Context, Order
from src.features.rv import rv_rth_30m

TRADE = "ES.c.0"
SIGNAL = "SPX"
THIRTY = pd.Timedelta(minutes=30)
LOOKBACK = pd.Timedelta(minutes=70)  # 30 min window + 31 min feature horizon + margin


class ToyFixed:
    name = "toy_fixed"

    def __init__(self) -> None:
        self.target = 0  # position this strategy has asked for (orders in flight are not visible via ctx.position)

    def _move_to(self, ctx: Context, want: int) -> None:
        delta = want - self.target
        if delta:
            ctx.submit(Order(TRADE, BUY if delta > 0 else SELL, abs(delta)))
            self.target = want

    def on_bar(self, ctx: Context) -> None:
        now = ctx.now
        local = now.tz_convert("America/New_York")
        if local.hour * 60 + local.minute >= 15 * 60 + 45:
            self._move_to(ctx, 0)
            return
        if now.minute % 5:  # the signal is re-evaluated every 5 minutes
            return
        ev = ctx.as_of(SIGNAL, ["close"], table="bars_1m", lookback=LOOKBACK)
        t = now.floor("min") - pd.Timedelta(minutes=1)  # label of the newest bar visible now
        a, b = rv_rth_30m(ev, t), rv_rth_30m(ev, t - THIRTY)
        self._move_to(ctx, 1 if (a == a and b == b and a < b) else 0)


def STRATEGY() -> ToyFixed:
    return ToyFixed()
