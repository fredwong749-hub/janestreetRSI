"""Positions and cash derived ONLY from fills.

The single mutator is ``apply(delta)``, fed with the ``FillDelta``s that the state machine emits
for trades, busts (H) and corrections (G). There is no setter for a position or for cash; every
read returns a copy. Delta keys are de-duplicated, so a delta delivered twice moves nothing.

Cash convention: ``cash -= signed_qty * px * multiplier`` (buy = cash out). Multipliers default to 1
(cash in price-points x contracts); pass e.g. ``{"ES": Decimal(50)}`` for USD.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from decimal import Decimal

from src.oms.types import FillDelta


class PositionKeeper:
    __slots__ = ("_qty", "_cash", "_keys", "_mult")

    def __init__(self, multipliers: Mapping[str, Decimal] | None = None) -> None:
        self._qty: dict[str, int] = {}
        self._cash: dict[str, Decimal] = {}
        self._keys: set[str] = set()
        self._mult: dict[str, Decimal] = dict(multipliers or {})

    @classmethod
    def from_deltas(cls, deltas: Iterable[FillDelta], multipliers: Mapping[str, Decimal] | None = None) -> PositionKeeper:
        pk = cls(multipliers)
        for d in deltas:
            pk.apply(d)
        return pk

    def apply(self, d: FillDelta) -> bool:
        """Apply one fill delta; False (no-op) if its key was already applied."""
        if not isinstance(d, FillDelta):
            raise TypeError("positions change only through FillDelta")
        if d.key in self._keys:
            return False
        self._keys.add(d.key)
        mult = self._mult.get(d.instrument, Decimal(1))
        self._qty[d.instrument] = self._qty.get(d.instrument, 0) + d.signed_qty
        self._cash[d.instrument] = self._cash.get(d.instrument, Decimal(0)) - Decimal(d.signed_qty) * d.px * mult
        return True

    def position(self, instrument: str) -> int:
        return self._qty.get(instrument, 0)

    def positions(self) -> dict[str, int]:
        return {k: v for k, v in sorted(self._qty.items()) if v != 0}

    def cash(self, instrument: str | None = None) -> Decimal:
        if instrument is not None:
            return self._cash.get(instrument, Decimal(0))
        return sum(self._cash.values(), Decimal(0))

    def cash_by_instrument(self) -> dict[str, Decimal]:
        return {k: v for k, v in sorted(self._cash.items()) if v != 0}

    @property
    def applied_keys(self) -> frozenset[str]:
        return frozenset(self._keys)
