"""Cash / position / PnL accounting with conservation invariants (Rubric B13).

Conventions (futures, USD, ``pv`` = point value per instrument: ES $50, VX $1000):

* ``cash`` follows the full-notional identity ``cash_t = cash_0 - sum(side*qty*price*pv) - sum(fees)``.
  Slippage (half spread + impact) is inside the fill price as far as the bar's [low, high] (and the limit) allow; any
  remainder (``cost_as_cash`` on the fill) is booked as cash together with ``fees``, so ``fees`` here = fees + cost_as_cash.
* ``pnl_total = (cash - cash_0) + sum(pos * mark * pv)``   (cash delta + mark-to-market).
* Two independent decompositions must equal ``pnl_total`` after EVERY event:
    - average-cost: ``realized + sum(pos*(mark-avg)*pv) - fees``
    - variation margin: ``vm_account + sum(pos*(mark-lot_ref)*pv) - fees``, where ``lot_ref`` is the price at which
      the open position is carried in the margin account (fill price, reset to the settlement price by
      :meth:`settle`) and ``vm_account`` is the cumulative cash-settled variation margin (explicit daily
      settlement plus intraday realisation on closing fills).
* ``sum(fill qty by instrument) == position`` is checked against a separate fill ledger.

Premium-paid instruments (SPX index options, ``SPXO.*``, INFRA-B-000007) use the SAME identities: the full-notional
cash rule books the premium as a cash outflow ``price*pv`` at a buy (inflow at a sell), the position is marked at the
daily close, and ``vm_account`` is the settled mark-to-market (a bookkeeping ledger for ``pnl_daily``; an exchange does
not variation-margin a long option). The final settlement is a closing fill at the payoff, which may be 0 (an option
expiring worthless): a fill price of exactly 0 is accepted, a negative or NaN price is not. Held to expiry,
``net = (payoff - premium) * qty * pv - costs``.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

POINT_VALUE = {"ES": 50.0, "MES": 5.0, "VX": 1000.0, "SPX": 1.0, "VIX": 1.0, "SPXO": 100.0}  # SPXO: SPX index options, $100/pt


def point_value(instrument: str, override: dict[str, float] | None = None) -> float:
    if override and instrument in override:
        return float(override[instrument])
    root = instrument.split(".")[0]
    if root in POINT_VALUE:
        return POINT_VALUE[root]
    raise KeyError(f"no point value for {instrument!r}; set config['point_value'][{instrument!r}]")


class InvariantError(AssertionError):
    pass


@dataclass
class Account:
    cash0: float
    pv: dict[str, float]
    cash: float = 0.0
    fees: float = 0.0
    pos: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    avg: dict[str, float] = field(default_factory=dict)
    lot_ref: dict[str, float] = field(default_factory=dict)
    mark: dict[str, float] = field(default_factory=dict)
    realized: float = 0.0
    vm_account: float = 0.0
    settlements: list[tuple[str, float, float]] = field(default_factory=list)  # (instrument, settle price, vm booked)
    # independent fill ledger
    led_qty: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    led_notional: float = 0.0
    led_abs_notional: float = 0.0
    led_fees: float = 0.0
    n_events: int = 0

    def __post_init__(self) -> None:
        self.cash = float(self.cash0)

    # ---------------------------------------------------------------- events
    def apply_fill(self, instrument: str, sign: int, qty: int, price: float, fee: float) -> None:
        if qty <= 0 or sign not in (1, -1) or not price >= 0 or fee < 0:  # price 0: an option expiring worthless
            raise ValueError(f"bad fill sign={sign} qty={qty} price={price} fee={fee}")
        pv = self.pv[instrument]
        p0 = self.pos[instrument]
        self.mark.setdefault(instrument, float(price))  # an unmarked instrument is carried at its first fill price
        self.cash -= sign * qty * price * pv + fee
        self.fees += fee
        if p0 == 0 or (p0 > 0) == (sign > 0):  # opening / adding
            n0 = abs(p0)
            self.avg[instrument] = (self.avg.get(instrument, 0.0) * n0 + price * qty) / (n0 + qty)
            self.lot_ref[instrument] = (self.lot_ref.get(instrument, 0.0) * n0 + price * qty) / (n0 + qty)
        else:  # reducing / closing / flipping
            closing = min(qty, abs(p0))
            direction = 1 if p0 > 0 else -1
            self.realized += closing * (price - self.avg[instrument]) * pv * direction
            self.vm_account += closing * (price - self.lot_ref[instrument]) * pv * direction
            if qty > abs(p0):  # flip: the remainder opens a new position at the fill price
                self.avg[instrument] = price
                self.lot_ref[instrument] = price
            elif qty == abs(p0):
                self.avg.pop(instrument, None)
                self.lot_ref.pop(instrument, None)
        self.pos[instrument] = p0 + sign * qty
        self.led_qty[instrument] += sign * qty
        self.led_notional += sign * qty * price * pv
        self.led_abs_notional += qty * price * pv
        self.led_fees += fee
        self.n_events += 1
        self.check()

    def set_mark(self, instrument: str, price: float) -> None:
        if price > 0:
            self.mark[instrument] = float(price)

    def settle(self, instrument: str, price: float) -> float:
        """Daily settlement: book variation margin on the open position and re-base it to ``price``."""
        vm = 0.0
        if self.pos[instrument] != 0:
            vm = self.pos[instrument] * (price - self.lot_ref[instrument]) * self.pv[instrument]
            self.vm_account += vm
            self.lot_ref[instrument] = float(price)
        self.settlements.append((instrument, float(price), vm))
        self.n_events += 1
        self.check()
        return vm

    # ---------------------------------------------------------------- derived
    def mtm(self) -> float:
        return sum(q * self.mark[i] * self.pv[i] for i, q in self.pos.items() if q != 0)

    def pnl_total(self) -> float:
        return (self.cash - self.cash0) + self.mtm()

    def unrealized(self) -> float:
        return sum(q * (self.mark[i] - self.avg[i]) * self.pv[i] for i, q in self.pos.items() if q != 0)

    def unsettled(self) -> float:
        return sum(q * (self.mark[i] - self.lot_ref[i]) * self.pv[i] for i, q in self.pos.items() if q != 0)

    # ---------------------------------------------------------------- invariants
    def check(self) -> None:
        tol = 1e-9 * max(1.0, self.led_abs_notional, abs(self.cash0)) + 1e-7
        for i, q in self.pos.items():
            if q != self.led_qty[i]:
                raise InvariantError(f"position {i}: {q} != sum(fill qty) {self.led_qty[i]}")
        exp_cash = self.cash0 - self.led_notional - self.led_fees
        if abs(self.cash - exp_cash) > tol:
            raise InvariantError(f"cash {self.cash} != cash0 - notional - fees = {exp_cash}")
        pnl = self.pnl_total()
        a = self.realized + self.unrealized() - self.fees
        b = self.vm_account + self.unsettled() - self.fees
        if abs(pnl - a) > tol or abs(pnl - b) > tol:
            raise InvariantError(f"pnl_total {pnl} != avg-cost decomposition {a} / variation-margin decomposition {b}")

    def snapshot(self) -> dict[str, object]:
        return {"cash": self.cash, "pos": dict(self.pos), "pnl_total": self.pnl_total()}


def verify_against_fills(fills: "object", cash0: float, pv: dict[str, float], final_cash: float,
                         final_pos: dict[str, int], tol: float = 1e-6) -> None:
    """Independent recomputation from a fills frame (columns instrument, side, qty, price, fees)."""
    import pandas as pd

    df: pd.DataFrame = fills  # type: ignore[assignment]
    sign = df["side"].map({"buy": 1, "sell": -1}).to_numpy()
    for inst, g in df.groupby("instrument"):
        q = int((g["qty"].to_numpy() * sign[g.index.to_numpy()]).sum())
        if q != final_pos.get(inst, 0):
            raise InvariantError(f"{inst}: sum(fills.qty)={q} != position {final_pos.get(inst, 0)}")
    notional = math.fsum(s * q * p * pv[i] for s, q, p, i in zip(sign, df["qty"], df["price"], df["instrument"]))
    extra = math.fsum(df["cost_as_cash"]) if "cost_as_cash" in df.columns else 0.0
    cash = cash0 - notional - math.fsum(df["fees"]) - extra
    if abs(cash - final_cash) > tol * max(1.0, abs(notional)) * 1e-3 + 1e-6:
        raise InvariantError(f"cash {final_cash} != recomputed {cash}")
