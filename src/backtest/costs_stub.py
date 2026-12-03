"""Test double for ``src.backtest.costs`` (the real model, INFRA-B-000002), same interface; selected by ``kind: stub`` in the costs yaml.

``CostModel.from_yaml(path).quote(order, bar, session_phase, adv) -> CostBreakdown`` and
``.participation_cap`` (fraction of ADV). Units used by the engine (see docs/infra/engine.md):
every CostBreakdown money field is **USD for the whole order**. The engine turns half spread +
selected impact into a per-unit price offset, and books ``fees`` as cash. The real model is configs/costs.yaml.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

POINT_VALUE = {"ES": 50.0, "VX": 1000.0}


@dataclass(frozen=True)
class CostBreakdown:
    half_spread: float
    impact_sqrt_Y1: float
    impact_sqrt_Y05: float
    impact_almgren: float
    fees: float
    total_expensive: float


class CostModel:
    def __init__(self, cfg: Mapping[str, Any]) -> None:
        self.cfg = dict(cfg)
        self.participation_cap = float(cfg["participation_cap"])
        self._spread_ticks = {str(k): float(v) for k, v in cfg["half_spread_ticks"].items()}
        self._tick = float(cfg["tick"])
        self._pv = float(cfg["point_value"])
        self._sigma = float(cfg["sigma_daily"])
        self._fee = float(cfg["fee_per_contract"])

    @classmethod
    def from_yaml(cls, path: str | Path) -> "CostModel":
        return cls(yaml.safe_load(Path(path).read_text(encoding="utf-8")))

    def quote(self, order: Any, bar: Mapping[str, float], session_phase: str, adv: float, sigma: float | None = None) -> CostBreakdown:
        q = float(order.qty)
        px = float(bar["open"])
        ticks = self._spread_ticks.get(session_phase, self._spread_ticks["default"])
        half = ticks * self._tick * self._pv * q
        part = q / adv
        sig = (self._sigma if sigma is None else sigma) * px * self._pv * q  # USD/unit-of-sigma for the whole order
        y1 = 1.0 * sig * math.sqrt(part)
        y05 = 0.5 * sig * math.sqrt(part)
        alm = 0.142 * sig * part ** 0.6  # Almgren et al. 2005 temporary-impact shape, beta=3/5 (stub scale)
        fees = self._fee * q
        return CostBreakdown(half, y1, y05, alm, fees, half + max(y1, alm) + fees)
