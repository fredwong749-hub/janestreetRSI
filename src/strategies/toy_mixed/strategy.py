"""toy_mixed: a TEST toy for the multi-table engine (INFRA-B-000006, Rubric B6 mixed twin). Hard-wired rules, NO
parameters; it exists to exercise one book over two tables, not to make money.

Rules:
* ES leg = :class:`~src.strategies.toy_fixed.strategy.ToyFixed`, unchanged, run on the ES RTH events only (events
  whose clock is 09:31:01 .. 16:00:01 New York; a daily VX row is visible at 16:01 CT / 17:01 ET and is not one).
* VX leg = short 1 ``VX.c.0`` (``futures_daily``, one row per UTC date) from the FIRST VX daily event of the run,
  held to the end (rolled by the engine at every contract change, costed). The VX event is recognised through
  ``ctx.as_of`` only: the newest visible VX row became visible now (``available_ts == ctx.now``).
"""
from __future__ import annotations

import pandas as pd

from src.backtest.strategy_api import SELL, Context, Order
from src.strategies.toy_fixed.strategy import ToyFixed

VX = "VX.c.0"
VX_TABLE = "futures_daily"
VX_QTY = 1
LOOKBACK = pd.Timedelta(days=7)
NY = "America/New_York"
ES_FIRST_MIN = 9 * 60 + 31   # the 09:30 ET bar is visible at 09:31:01
ES_LAST_MIN = 16 * 60        # the 15:59 ET bar is visible at 16:00:01


class ToyMixed:
    name = "toy_mixed"

    def __init__(self) -> None:
        self.es = ToyFixed()
        self.vx_entered = False

    def on_bar(self, ctx: Context) -> None:
        local = ctx.now.tz_convert(NY)
        m = local.hour * 60 + local.minute
        if ES_FIRST_MIN <= m <= ES_LAST_MIN:
            self.es.on_bar(ctx)
        if not self.vx_entered:
            rows = ctx.as_of(VX, ["close"], table=VX_TABLE, lookback=LOOKBACK)
            if len(rows) and pd.Timestamp(rows["available_ts"].iloc[-1]) == ctx.now:
                ctx.submit(Order(VX, SELL, VX_QTY))
                self.vx_entered = True


def STRATEGY() -> ToyMixed:
    return ToyMixed()
