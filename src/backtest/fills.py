"""Fill model (Rubric B4/B5 groundwork). Pure functions of (order state, bar, costs): no clock, no data access.

Rules (also in docs/infra/engine.md):

* An order is *eligible* from the open of bar ``submit_idx + latency_bars`` of its instrument (latency_bars >= 1),
  so it can never fill on the signal bar, and latency is a timing parameter, not a bp constant.
* MARKET: fills at that bar's open, moved against the trader by (half spread + selected impact) / (qty * point value)
  per unit (``CostModel.quote``; all CostBreakdown money fields are USD for the order). Fees go to cash.
* LIMIT (conservative): buy limit L is *marketable* if open <= L: fills at min(open + costs, L). Otherwise it fills
  passively at exactly L only if the bar trades STRICTLY through it (low < L); touching L is not a fill (queue
  priority unknown). Passive fills pay fees but no spread/impact. Sell mirrored. A limit order lives ``ttl_bars``
  eligible bars, then expires.
* Participation cap: ``qty > cap * ADV`` -> ``on_cap='reject'`` (default) rejects the order, ``'split'`` fills at most
  ``floor(cap*ADV)`` per bar and carries the rest. Never filled in full silently.
* Instruments without a tradable print are rejected: indices (SPX/VIX) and generic options (``OPT.*``, ``SPX.C.*``):
  such an option can only trade when the bar carries bid/ask, and then at the bid (sell) / ask (buy); a mid price is
  never a fill price.
* SPX index options from ``options_daily`` (``SPXO.*``, kind ``index_option``, INFRA-B-000007): the daily row carries
  TRADE prints (OHLC of the UTC day), so they fill like a future at the eligible row's open, moved against the trader
  by the cost model's half-spread PROXY (ohlcv-1d has no bid/ask) + impact. Liquidity rule with a cost model: ADV is
  the contract's own causal volume; ADV 0 / no volume history -> rejected ``no_adv``; ``qty > floor(cap*ADV)`` ->
  ``participation_cap`` as usual. (A zero-volume row is never fillable; the engine treats it like a non-tradable bar.)
* Quoted SPX options (INFRA-B-000008, ``quote_fill``): on a date with a cbbo open sample the order fills at the quote:
  mid + side * (quote_half_spread_mult * real half spread + impact) / (qty * pv) clipped to [bid, ask] (buy = ask, sell
  = bid), the rest as cost_as_cash; a sell with bid 0 is not fillable (the engine waits).
* Cost = 0 is only allowed with the explicit FRICTIONLESS flag (Result.stats['frictionless']=True).
"""
from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from src.backtest.options import is_option as _is_index_option
from src.backtest.strategy_api import LIMIT, MARKET, Order

IMPACT_FIELDS = {"sqrt_Y1": "impact_sqrt_Y1", "sqrt_Y05": "impact_sqrt_Y05", "almgren": "impact_almgren"}
_OPTION = re.compile(r"^OPT[.:]|^(SPXW?|VIXW?)\.(C|P)\.\d|\.OPT\.")


class CostError(RuntimeError):
    pass


def instrument_kind(instrument: str) -> str:
    root = instrument.split(".")[0]
    if _is_index_option(instrument):
        return "index_option"  # SPXO.* daily trade prints (options_daily): tradable with the spread proxy
    if _OPTION.match(instrument):
        return "option"
    if root in ("SPX", "VIX"):
        return "index"
    return "future"


@dataclass
class OrderState:
    order_id: int
    order: Order
    submit_ts: Any
    submit_idx: int
    eligible_idx: int
    remaining: int
    status: str = "open"  # open | partial | filled | rejected | cancelled | expired
    reason: str = ""
    n_eligible_seen: int = 0
    filled: int = 0
    first_fill_ts: Any = None


@dataclass(frozen=True)
class Execution:
    qty: int
    price: float
    liquidity: str  # 'market' | 'marketable_limit' | 'passive_limit' | 'quote'
    half_spread: float
    impact: float  # the impact model used in the price
    impact_sqrt_Y1: float
    impact_sqrt_Y05: float
    impact_almgren: float
    fees: float
    total_expensive: float
    cash_cost: float = 0.0  # USD of half_spread+impact that did not fit inside the bar range / limit: booked as cash like fees


@dataclass(frozen=True)
class Reject:
    reason: str


@dataclass
class FillModel:
    cost_model: Any
    point_value: Mapping[str, float]
    frictionless: bool = False
    impact_for_fill: str = "sqrt_Y1"
    on_cap: str = "reject"
    _checked: bool = field(default=False, repr=False)

    def __post_init__(self) -> None:
        if self.impact_for_fill not in IMPACT_FIELDS:
            raise ValueError(f"impact_for_fill must be one of {sorted(IMPACT_FIELDS)}")
        if self.on_cap not in ("reject", "split"):
            raise ValueError("on_cap must be 'reject' or 'split'")

    @property
    def cap(self) -> float:
        return float(self.cost_model.participation_cap) if self.cost_model is not None else math.inf

    def execute(self, st: OrderState, bar: Mapping[str, Any], adv: float, sigma: float | None = None) -> Execution | Reject | None:
        """Try to execute ``st`` on ``bar`` (the bar at its eligible index). None = no fill on this bar."""
        o = st.order
        kind = instrument_kind(o.instrument)
        if kind == "index":
            return Reject("no_tradable_print:index")
        if kind == "option":
            return self._option(st, bar)
        qty = st.remaining
        if kind == "index_option" and math.isfinite(self.cap) and not adv > 0:
            return Reject("no_adv")  # no causal volume history for this contract: liquidity unknown, never assumed
        cap_qty = math.floor(self.cap * adv) if math.isfinite(self.cap) else qty
        if qty > cap_qty:
            if self.on_cap == "reject" or cap_qty < 1:
                return Reject("participation_cap")
            qty = cap_qty
        op, hi, lo = float(bar["open"]), float(bar["high"]), float(bar["low"])
        if o.type == MARKET:
            return self._priced(o, qty, op, bar, adv, "market", limit=None, sigma=sigma)
        L = float(o.limit_price)  # type: ignore[arg-type]
        if o.type != LIMIT:
            return Reject(f"unknown_type:{o.type}")
        if (o.sign > 0 and op <= L) or (o.sign < 0 and op >= L):
            return self._priced(o, qty, op, bar, adv, "marketable_limit", limit=L, sigma=sigma)
        crossed = lo < L if o.sign > 0 else hi > L
        if not crossed:
            return None
        return self._passive(o, qty, L, bar, adv, sigma)

    def roll(self, o: Order, qty: int, ref: float, bar: Mapping[str, Any], adv: float, sigma: float | None) -> Execution:
        """One leg of a held contract roll: ``qty`` at the print ``ref`` of ``bar`` (last close of the outgoing contract /
        first open of the incoming one), costed exactly like a market fill (liquidity ``'roll'``)."""
        return self._priced(o, qty, ref, bar, adv, "roll", limit=None, sigma=sigma)

    def quote_fill(self, st: OrderState, q: Mapping[str, Any], adv: float, sigma: float | None,
                   mult: float = 1.0) -> Execution | Reject | None:
        """Fill ``st`` against a cbbo quote sample ``q`` (``bid``, ``ask``, ``ts``) of an SPX index option
        (INFRA-B-000008; docs/infra/engine.md 'Options: quote fills'; coordinator ruling on the arithmetic):
        ``ref = mid = (bid+ask)/2``, ``half_spread = mult * (ask-bid)/2 * pv * qty``, impact from the cost model on the
        mid premium (ADV / sigma as for a daily-row fill), fees per contract; ``price = ref + side * (half_spread +
        impact) / (qty * pv)`` clipped to ``[bid, ask]`` (with mult >= 1 a buy fills at exactly the ask, a sell at
        exactly the bid); whatever does not fit inside the clip is ``cost_as_cash``. Frictionless: at the ask / bid,
        every cost field 0. Liquidity rule as the proxy path (``no_adv``, participation cap). Limit orders: a buy
        limit L fills only if ask <= L, a sell only if bid >= L (no passive fill against a quote snapshot), else None.
        The caller handles bid = 0 for a sell (not fillable, ``no_bid``)."""
        o = st.order
        bid, ask = float(q["bid"]), float(q["ask"])
        if not (ask > 0 and 0 <= bid <= ask) or (o.sign < 0 and not bid > 0):
            return None
        if o.type == LIMIT:
            L = float(o.limit_price)  # type: ignore[arg-type]
            if (o.sign > 0 and not ask <= L) or (o.sign < 0 and not bid >= L):
                return None
            liq = "marketable_limit"
        elif o.type == MARKET:
            liq = "quote"
        else:
            return Reject(f"unknown_type:{o.type}")
        qty = st.remaining
        touch = ask if o.sign > 0 else bid
        if self.frictionless:
            return Execution(qty, touch, liq, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        if math.isfinite(self.cap) and not adv > 0:
            return Reject("no_adv")
        cap_qty = math.floor(self.cap * adv) if math.isfinite(self.cap) else qty
        if qty > cap_qty:
            if self.on_cap == "reject" or cap_qty < 1:
                return Reject("participation_cap")
            qty = cap_qty
        pv = float(self.point_value[o.instrument])
        mid = (bid + ask) / 2.0
        bd = self.cost_model.quote(_Q(o.instrument, o.side, qty), {"close": mid, "ts": q["ts"]}, "rth", adv, sigma=sigma)
        impact = float(getattr(bd, IMPACT_FIELDS[self.impact_for_fill]))
        half = float(mult) * (ask - bid) / 2.0 * pv * qty
        want = mid + o.sign * (half + impact) / (qty * pv)
        px = min(max(want, bid), ask)
        cash = max(o.sign * (want - px) * qty * pv, 0.0)
        fees = float(bd.fees)
        total = half + max(float(bd.impact_sqrt_Y1), float(bd.impact_almgren)) + fees
        if not (half + abs(float(bd.impact_sqrt_Y1)) + abs(float(bd.impact_almgren)) + fees) > 0:
            raise CostError("cost model returned zero cost without the explicit FRICTIONLESS flag")
        return Execution(qty, px, liq, half, impact, float(bd.impact_sqrt_Y1), float(bd.impact_sqrt_Y05),
                         float(bd.impact_almgren), fees, total, cash)

    # ------------------------------------------------------------------
    def _quote(self, o: Order, qty: int, bar: Mapping[str, Any], adv: float, sigma: float | None) -> Any:
        q = _Q(o.instrument, o.side, qty)
        return self.cost_model.quote(q, dict(bar), str(bar.get("session_phase", "rth")), adv, sigma=sigma)

    def _priced(self, o: Order, qty: int, ref: float, bar: Mapping[str, Any], adv: float, liq: str,
                limit: float | None, sigma: float | None = None) -> Execution:
        pv = float(self.point_value[o.instrument])
        if self.frictionless:
            return Execution(qty, ref if limit is None else min(ref, limit) if o.sign > 0 else max(ref, limit),
                             liq, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        bd = self._quote(o, qty, bar, adv, sigma)
        impact = float(getattr(bd, IMPACT_FIELDS[self.impact_for_fill]))
        self._nonzero(bd)
        want = ref + o.sign * (float(bd.half_spread) + impact) / (qty * pv)
        # a fill price must be a price the bar traded at (and respect the limit); cost that does not fit is cash
        px = min(max(want, float(bar["low"])), float(bar["high"]))
        if limit is not None:
            px = min(px, limit) if o.sign > 0 else max(px, limit)
        cash = o.sign * (want - px) * qty * pv
        return Execution(qty, px, liq, float(bd.half_spread), impact, float(bd.impact_sqrt_Y1),
                         float(bd.impact_sqrt_Y05), float(bd.impact_almgren), float(bd.fees), float(bd.total_expensive),
                         max(cash, 0.0))

    def _passive(self, o: Order, qty: int, L: float, bar: Mapping[str, Any], adv: float, sigma: float | None = None) -> Execution:
        if self.frictionless:
            return Execution(qty, L, "passive_limit", 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        bd = self._quote(o, qty, bar, adv, sigma)
        self._nonzero(bd)
        return Execution(qty, L, "passive_limit", 0.0, 0.0, float(bd.impact_sqrt_Y1), float(bd.impact_sqrt_Y05),
                         float(bd.impact_almgren), float(bd.fees), float(bd.fees))

    def _option(self, st: Order | OrderState, bar: Mapping[str, Any]) -> Execution | Reject:
        o = st.order  # type: ignore[union-attr]
        bid, ask = bar.get("bid"), bar.get("ask")
        if bid is None or ask is None or not (bid > 0 and ask >= bid):
            return Reject("option_requires_bid_ask")  # never a mid price
        px = float(ask if o.sign > 0 else bid)
        return Execution(st.remaining, px, "quote", 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)  # type: ignore[union-attr]

    def _nonzero(self, bd: Any) -> None:
        tot = abs(bd.half_spread) + abs(bd.impact_sqrt_Y1) + abs(bd.impact_almgren) + abs(bd.fees)
        if not tot > 0:
            raise CostError("cost model returned zero cost without the explicit FRICTIONLESS flag")


@dataclass(frozen=True)
class _Q:
    instrument: str
    side: str
    qty: int
