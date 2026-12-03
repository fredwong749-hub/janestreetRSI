"""Cost model (Rubric B5): half-spread + impact (two formulas, side by side) + fees.

Frozen formula (HARNESS v2 section 4)::

    total = half_spread + impact + fees          latency = timing risk, NOT a bp constant

Two impact formulas are different objects. Both are always computed, never mixed or averaged:

1. ``impact_sqrt_Y1`` / ``impact_sqrt_Y05``: metaorder peak impact ``Y * sigma * sqrt(Q/ADV)``
   (Toth et al. 2011), Y=1.0 is the scoring gate, Y=0.5 the sensitivity.
2. ``impact_almgren``: Almgren, Thum, Hauptmann, Li (2005): permanent + temporary,
   beta=0.6, gamma=0.314, eta=0.142, constant-rate schedule over ``T`` trading days::

       frac = 0.5*gamma*sigma*(X/V)*(Theta/V)^delta + eta*sigma*(X/(V*T))^beta

``total_expensive`` uses the MORE expensive of the two (Y=1 sqrt vs Almgren). Strategies must pass
under it. All money amounts are USD for the whole order (one side). Impact is one-way.

Units: ``sigma`` is the DAILY return volatility as a fraction; ``adv`` is ADV in contracts.
Orders above ``participation_cap * adv`` raise :class:`ParticipationCapExceeded`
(use :meth:`CostModel.split_order` to get compliant child orders).
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field
from datetime import time
from pathlib import Path
from typing import Any, Mapping

import pandas as pd
import yaml

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "configs" / "costs.yaml"
BUCKETS = ("rth_open", "rth_mid", "rth_close", "eth")
RTH_BUCKETS = ("rth_open", "rth_mid", "rth_close")
NON_TRADABLE = {"post_close", "pre_open", "halt", "closed"}
_ALIASES = {
    "open": "rth_open", "rth_open": "rth_open",
    "mid": "rth_mid", "rth_mid": "rth_mid",
    "close": "rth_close", "rth_close": "rth_close",
    "eth": "eth",
}


class ParticipationCapExceeded(ValueError):
    """Order size exceeds ``participation_cap`` x ADV: the order is rejected (or must be split)."""


class NonTradablePhase(ValueError):
    """The session phase is not tradable (post_close, pre_open, halt, closed)."""


@dataclass(frozen=True)
class CostBreakdown:
    """Cost of one order, USD (whole order, one side). ``total_expensive`` is the gate number."""

    half_spread: float
    impact_sqrt_Y1: float
    impact_sqrt_Y05: float
    impact_almgren: float
    fees: float
    total_expensive: float
    notional: float = 0.0
    participation: float = 0.0
    session_bucket: str = ""
    frictionless: bool = False
    notes: tuple[str, ...] = field(default=())

    @property
    def impact_expensive(self) -> float:
        return max(self.impact_sqrt_Y1, self.impact_almgren)

    @property
    def total_sqrt_Y1(self) -> float:
        return self.half_spread + self.impact_sqrt_Y1 + self.fees

    @property
    def total_sqrt_Y05(self) -> float:
        return self.half_spread + self.impact_sqrt_Y05 + self.fees

    @property
    def total_almgren(self) -> float:
        return self.half_spread + self.impact_almgren + self.fees

    def bp(self, name: str) -> float:
        """Any USD field expressed in basis points of the order notional."""
        if self.notional <= 0:
            return 0.0
        return float(getattr(self, name)) / self.notional * 1e4


def _get(obj: Any, names: tuple[str, ...], default: Any = None) -> Any:
    for n in names:
        if isinstance(obj, Mapping):
            if n in obj and obj[n] is not None:
                return obj[n]
        elif hasattr(obj, n) and getattr(obj, n) is not None:
            return getattr(obj, n)
    return default


def _bar_get(bar: Any, names: tuple[str, ...], default: Any = None) -> Any:
    if isinstance(bar, pd.Series):
        for n in names:
            if n in bar.index and pd.notna(bar[n]):
                return bar[n]
        return default
    return _get(bar, names, default)


def _hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CostModel:
    """Session-conditioned cost model loaded from ``configs/costs.yaml``."""

    def __init__(self, cfg: Mapping[str, Any], *, config_hash: str = "", frictionless: bool = False):
        self._cfg = cfg
        self.config_hash = config_hash
        self.is_frictionless = frictionless
        self.version: str = ("FRICTIONLESS:" if frictionless else "") + str(cfg["version"])
        self.participation_cap: float = float(cfg["participation_cap"])
        self.latency_bars: int = int(cfg["latency"]["bars_of_delay"])
        imp = cfg["impact"]
        self.Y_gate = float(imp["sqrt_toth"]["Y_gate"])
        self.Y_sens = float(imp["sqrt_toth"]["Y_sensitivity"])
        a = imp["almgren2005"]
        self.beta, self.gamma, self.eta = float(a["beta"]), float(a["gamma"]), float(a["eta"])
        self.delta = float(a["delta"])
        self.theta_over_adv = float(a["theta_over_adv"])
        self.execution_days = float(a["execution_days"])
        s = cfg["sessions"]
        self._open_end = _hm(s["rth_open"]["end"])
        self._close_start = _hm(s["rth_close"]["start"])
        self._rth_start = _hm(s["rth_open"]["start"])
        self._rth_end = _hm(s["rth_close"]["end"])

    @classmethod
    def from_yaml(cls, path: str | Path = DEFAULT_PATH) -> "CostModel":
        p = Path(path)
        with p.open() as f:  # judge:allow reads the cost config yaml, not market data
            cfg = yaml.safe_load(f)
        return cls(cfg, config_hash=_hash_file(p))

    def frictionless(self) -> "CostModel":
        """A zero-cost model, explicitly flagged FRICTIONLESS (``version`` starts with it).

        Only for known-answer tests. The participation cap still applies."""
        return CostModel(self._cfg, config_hash=self.config_hash, frictionless=True)

    # ---- instrument / session resolution ---------------------------------------------------
    def instrument_cfg(self, instrument: str) -> Mapping[str, Any]:
        for name, c in self._cfg["instruments"].items():
            for m in c["match"]:
                if instrument == m or (m.endswith(".") and instrument.startswith(m)):
                    return c
        raise KeyError(f"no cost table for instrument {instrument!r}")

    def session_bucket(self, session_phase: str, ts: Any = None) -> tuple[str, str]:
        """Map a session phase (+ bar timestamp for plain ``rth``) to a spread bucket.

        Returns ``(bucket, note)``. Plain ``rth`` with no timestamp returns the MOST expensive rth
        bucket (conservative) and says so in the note."""
        ph = str(session_phase).lower()
        if ph in NON_TRADABLE:
            raise NonTradablePhase(f"session phase {session_phase!r} is not tradable")
        if ph in _ALIASES:
            return _ALIASES[ph], ""
        if ph != "rth":
            raise ValueError(f"unknown session phase {session_phase!r}")
        if ts is None:
            return "", "rth without a timestamp: most expensive rth bucket used"
        t = pd.Timestamp(ts)
        t = t.tz_localize("UTC") if t.tz is None else t
        tt = t.tz_convert("America/New_York").time()
        if tt < self._open_end:
            return "rth_open", ""
        if tt >= self._close_start:
            return "rth_close", ""
        return "rth_mid", ""

    def half_spread_ticks(self, instrument: str, bucket: str) -> float:
        return float(self.instrument_cfg(instrument)["half_spread_ticks"][bucket]["value"])

    def tick_size(self, instrument: str, price: float) -> float:
        """Minimum price increment at ``price`` (``tick_size``, or ``tick_size_at_or_above.tick`` from its threshold)."""
        c = self.instrument_cfg(instrument)
        hi = c.get("tick_size_at_or_above")
        if hi is not None and price >= float(hi["price"]):
            return float(hi["tick"])
        return float(c["tick_size"])

    def option_half_spread(self, instrument: str, bucket: str, price: float) -> float:
        """Half spread per unit (index points) of a premium-proportional block:
        ``max(half_spread_ticks[bucket] * tick(price), half_spread_premium_frac[bucket] * price)``."""
        c = self.instrument_cfg(instrument)
        floor = float(c["half_spread_ticks"][bucket]["value"]) * self.tick_size(instrument, price)
        return max(floor, float(c["half_spread_premium_frac"][bucket]["value"]) * float(price))

    def quote_half_spread_mult(self, instrument: str) -> float:
        """Multiplier on the observed NBBO half spread of a quote fill (``quote_half_spread_mult``, costs-1.2.0; 1.0 = the
        real spread, the D2 2x/3x legs scale it). KeyError when the instrument's block has none (no quote fills)."""
        return float(self.instrument_cfg(instrument)["quote_half_spread_mult"]["value"])

    def fee_per_contract(self, instrument: str) -> float:
        f = self.instrument_cfg(instrument)["fees_per_contract_per_side"]
        return float(sum(v["value"] for v in f.values()))

    # ---- impact formulas ---------------------------------------------------------------------
    def sqrt_impact_frac(self, qty: float, adv: float, sigma: float, Y: float) -> float:
        return Y * sigma * math.sqrt(qty / adv)

    def almgren_impact_frac(self, qty: float, adv: float, sigma: float, days: float | None = None) -> float:
        T = self.execution_days if days is None else days
        perm = 0.5 * self.gamma * sigma * (qty / adv) * self.theta_over_adv**self.delta
        temp = self.eta * sigma * (qty / (adv * T)) ** self.beta
        return perm + temp

    # ---- main API ----------------------------------------------------------------------------
    def check_participation(self, qty: float, adv: float) -> None:
        if not (adv > 0):
            raise ValueError("adv must be > 0")
        if abs(qty) > self.participation_cap * adv * (1 + 1e-12):
            raise ParticipationCapExceeded(
                f"order {abs(qty):g} is {abs(qty) / adv:.1%} of ADV, cap is {self.participation_cap:.0%}"
            )

    def split_order(self, qty: float, adv: float) -> list[float]:
        """Child quantities (signed like ``qty``), each within the cap. Whole contracts."""
        cap = int(math.floor(self.participation_cap * adv))
        if cap < 1:
            raise ParticipationCapExceeded("ADV too small for a single contract under the cap")
        n = int(abs(qty))
        sgn = 1 if qty >= 0 else -1
        out = [cap] * (n // cap) + ([n % cap] if n % cap else [])
        return [sgn * q for q in out]

    def quote(self, order: Any, bar: Any, session_phase: str, adv: float, sigma: float | None = None) -> CostBreakdown:
        """Cost of ``order`` filled at ``bar`` in ``session_phase``.

        ``order``: object or mapping with ``instrument`` and ``qty`` (or ``quantity``/``size``);
        optional ``price``, ``sigma``, ``execution_days``. ``bar``: mapping/Series with ``close``
        (price) and optionally ``sigma``, and a timestamp (``ts``/``timestamp``/``event_time``/index
        name) used to bucket plain ``rth``. ``sigma`` precedence: argument, order, bar; there is no
        default. ``session_phase`` may be ``rth_open|rth_mid|rth_close|eth`` or plain ``rth``.
        """
        instrument = str(_get(order, ("instrument", "instrument_id", "symbol")))
        qty = abs(float(_get(order, ("qty", "quantity", "size"))))
        icfg = self.instrument_cfg(instrument)
        if sigma is None:
            sigma = _get(order, ("sigma",))
        if sigma is None:
            sigma = _bar_get(bar, ("sigma", "sigma_daily"))
        if sigma is None:
            raise ValueError("sigma (daily return vol) is required: pass sigma= or put it on the order/bar")
        price = _get(order, ("price",)) or _bar_get(bar, ("close", "price"))
        if price is None:
            raise ValueError("no price on order or bar")
        ts = _bar_get(bar, ("ts", "timestamp", "event_time"))
        if ts is None and isinstance(bar, pd.Series) and isinstance(bar.name, (pd.Timestamp, str)):
            ts = bar.name
        self.check_participation(qty, adv)
        bucket, note = self.session_bucket(session_phase, ts)
        notes = (note,) if note else ()
        notional = qty * float(price) * float(icfg["multiplier"])
        part = qty / adv
        if self.is_frictionless:
            return CostBreakdown(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, notional, part, bucket or "rth", True, notes)
        buckets = RTH_BUCKETS if bucket == "" else (bucket,)
        if "half_spread_premium_frac" in icfg:  # premium-proportional proxy (SPX options: no bid/ask in ohlcv-1d)
            per_unit = max(self.option_half_spread(instrument, b, float(price)) for b in buckets)
            bucket = bucket or max(buckets, key=lambda b: self.option_half_spread(instrument, b, float(price)))
            half = qty * per_unit * float(icfg["multiplier"])
        else:
            ticks = max(self.half_spread_ticks(instrument, b) for b in buckets)
            bucket = bucket or max(buckets, key=lambda b: self.half_spread_ticks(instrument, b))
            half = qty * ticks * float(icfg["tick_size"]) * float(icfg["multiplier"])
        fees = qty * self.fee_per_contract(instrument)
        s = float(sigma)
        if "impact_sigma_floor" in icfg:  # the price's own daily vol, floored (an option's premium vol is >> index vol)
            s = max(s, float(icfg["impact_sigma_floor"]["value"]))
        days = _get(order, ("execution_days",))
        y1 = self.sqrt_impact_frac(qty, adv, s, self.Y_gate) * notional
        y05 = self.sqrt_impact_frac(qty, adv, s, self.Y_sens) * notional
        alm = self.almgren_impact_frac(qty, adv, s, None if days is None else float(days)) * notional
        total = half + max(y1, alm) + fees
        return CostBreakdown(half, y1, y05, alm, fees, total, notional, part, bucket, False, notes)


def _hm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))
