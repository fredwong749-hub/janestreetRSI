"""rsi_monet_v006: monetise champion v006's information over IV2 with a one-day SPX straddle (RSI-MONET-001,
trial RSI-R-000001, family RSI-R, H1.1 rule 8). Rules and every ruling: docs/knowledge/RSI-R/RSI-R-000001.md and
docs/decisions/2026-11-17-rsi-monet-001.md.

Contract (harness-eval docs/rubric_d_player_interface.md §2): ``CANDIDATE``, ``GRID`` (len 3 = ledger n_configs),
``STRATEGY(params=None, *, size_mult=1.0, train=None)``; ``train`` is ignored (CANDIDATE.yaml fits_in_sample: false:
v006 fits its HAR point in time inside the forecast; k is fixed before the run from the explore zone).

Rules (one decision per NYSE session D, on the first strategy event at or after D's trading cutoff = the scheduled
NYSE close, within DECISION_WINDOW; ES.c.0 1-minute bars are the clock):

1. Forecast (``ctx_adapter.Forecaster``): v006 run point in time at the cutoff; ``s`` = ln h_rth(D+1) - ln((1 - phi)
   IV2_cc), IV2 from the D-1 16:00 chain (the D chain is not visible before 20:00:01 ET). ``s`` NaN -> flat.
2. Signal: ``s > k`` -> long straddle, ``s < -k`` -> short straddle, else flat; ``k`` = the explore-zone quantile
   ``k_quantile`` of |s| (``K_BY_QUANTILE``, computed before any PnL by scripts/rsi_monet_v006/explore_s.py).
3. Contract: the SPX (AM) monthly in the run's universe with the nearest expiry whose clock (NYSE sessions strictly
   between D and the expiry date, v006's AM clock) is >= 1; strike = of the STRIKE_TRIES universe strikes nearest the
   SPX price at the cutoff, the first whose call AND put have a causal ADV (mean volume of the last ADV_DAYS
   ``options_daily`` rows visible at the cutoff) >= qty / PARTICIPATION_CAP; none -> flat.
4. Book: target = ``sign * qty`` of that call and put (qty = max(1, round(size * size_mult))); every held option not
   in the target is closed; orders only for the difference to the effective position (position + the option orders
   of the decision on the previous NYSE session, which by the engine's daily-row clock are still pending); every
   older order still open is cancelled. Option orders fill at the engine's next ``options_daily`` row (the first trade of the
   UTC day after the decision), costs-1.4.0 proxy + sqrt impact + fees.
5. Hedge: ES.c.0 target = -round(book delta * 100 / 50) (Black delta at F = the cutoff SPX price, total variance =
   v006's IV2_cc x the contract's clock), tag ``delta_hedge``; flat book -> flat hedge. The ES order fills on the
   next 1-minute bar (16:00 ET onward is ES ``eth``: the run config makes ``eth`` tradable, ``rth`` only drives
   decisions).
"""
from __future__ import annotations

import datetime as dt
import math
from typing import Any

import numpy as np
import pandas as pd

from src.backtest.strategy_api import BUY, SELL, Context, Order
from src.strategies.rsi_monet_v006 import ctx_adapter as ca
from src.strategies.rsi_monet_v006 import v006_pipeline as v

NY = ca.NY
HEDGE = "ES.c.0"
HEDGE_TAG = "delta_hedge"
OPTION_PV = 100.0             # source: configs/costs.yaml SPXO multiplier (Cboe SPX contract specs)
HEDGE_PV = 50.0               # source: configs/costs.yaml ES multiplier (CME E-mini S&P 500 specs)
PARTICIPATION_CAP = 0.10      # source: configs/costs.yaml participation_cap (engine rejects qty > floor(0.10 ADV))
ADV_DAYS = 20                 # source: run config adv.days (the engine's ADV window)
STRIKE_TRIES = 3              # source: v006 MAX_CANDIDATES (three nearest), reused as the strike search depth
DECISION_WINDOW = pd.Timedelta(minutes=30)   # source: ruling R6 (a decision later than cutoff + 30 min is skipped)

# k = quantile of |s| over the h1s1 explore zone at the trading cutoff (scripts/rsi_monet_v006/explore_s.py,
# docs/knowledge/RSI-R/explore_s.json; filled once, committed with PREREG.json before any PnL exists)
K_BY_QUANTILE: dict[float, float] = {
    0.5: 0.2416438474615985,    # source: docs/knowledge/RSI-R/explore_s.json abs_s_quantiles["0.5"] (1,194 finite of 1,202)
    0.75: 0.3328782227033322,   # source: docs/knowledge/RSI-R/explore_s.json abs_s_quantiles["0.75"]
    0.9: 0.4358178586714903,    # source: docs/knowledge/RSI-R/explore_s.json abs_s_quantiles["0.9"]
}

CANDIDATE: dict[str, Any] = {"k_quantile": 0.75, "size": 5}
GRID: list[dict[str, Any]] = [CANDIDATE, {**CANDIDATE, "k_quantile": 0.5}, {**CANDIDATE, "k_quantile": 0.9}]
_KEYS = frozenset(CANDIDATE)


def _resolve(params: dict[str, Any] | None) -> dict[str, Any]:
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise TypeError(f"params must be a dict (one of GRID) or None, got {type(params).__name__}")
    unknown = sorted(set(params) - _KEYS)
    if unknown:
        raise ValueError(f"unknown parameter(s) {unknown}; known: {sorted(_KEYS)}")
    p = {**CANDIDATE, **params}
    if float(p["k_quantile"]) not in K_BY_QUANTILE:
        raise ValueError(f"k_quantile {p['k_quantile']} has no preregistered k (known {sorted(K_BY_QUANTILE)})")
    if int(p["size"]) != p["size"] or p["size"] < 1:
        raise ValueError("size must be a positive integer")
    return p


def scaled_qty(size: int, size_mult: float) -> int:
    """Whole contracts at ``size_mult`` times the configured size, never below 1 (contract §2)."""
    if not size_mult > 0:
        raise ValueError("size_mult must be > 0")
    return max(1, int(round(size * float(size_mult))))


def parse_universe(names: list[str]) -> dict[str, list[float]]:
    """{AM expiry ISO date: sorted strikes with BOTH a call and a put} from the run's SPXO.SPX.* instruments."""
    legs: dict[tuple[str, float], set[str]] = {}
    for n in names:
        parts = n.split(".", 4)
        if len(parts) == 5 and parts[0] == "SPXO" and parts[1] == "SPX":
            legs.setdefault((parts[2], float(parts[4])), set()).add(parts[3])
    out: dict[str, list[float]] = {}
    for (e, k), cps in legs.items():
        if cps == {"C", "P"}:
            out.setdefault(e, []).append(k)
    return {e: sorted(ks) for e, ks in sorted(out.items())}


def option_id(expiry: str, cp: str, strike: float) -> str:
    return f"SPXO.SPX.{expiry}.{cp}.{strike:g}"


def straddle_delta(F: float, K: float, w: float) -> tuple[float, float]:
    """Black (undiscounted) deltas (call, put) at total variance w (Black 1976)."""
    if not (w > 0 and F > 0 and K > 0):
        return (1.0, 0.0) if F > K else (0.0, -1.0)
    d1 = (math.log(F / K) + 0.5 * w) / math.sqrt(w)   # source: Black (1976) d1
    nd1 = v.norm_cdf(d1)
    return nd1, nd1 - 1.0


def signal(s: float, k: float) -> int:
    if not np.isfinite(s):
        return 0
    return 1 if s > k else (-1 if s < -k else 0)


class RsiMonetV006:
    name = "rsi_monet_v006"

    def __init__(self, params: dict[str, Any] | None = None, size_mult: float = 1.0) -> None:
        p = _resolve(params)
        self.params = {k: p[k] for k in CANDIDATE}
        self.k = float(K_BY_QUANTILE[float(p["k_quantile"])])
        self.size_mult = float(size_mult)
        self.qty = scaled_qty(int(p["size"]), size_mult)
        self.fc = ca.Forecaster()
        self.universe: dict[str, list[float]] = {}
        self.last_day: dt.date | None = None
        self.last_oids: list[int] = []           # option orders of the last decision (pending by design)
        self.stale_oids: list[int] = []          # orders of the decision before; cancelled if still open
        self.pending: dict[str, int] = {}        # option orders of the last decision (signed), not yet filled by design
        self.hedge_oids: list[int] = []          # ES orders of the last decision (fill on the next bar)
        self.pending_day: dt.date | None = None  # the decision that placed ``pending``
        self.held: set[str] = set()          # option ids this strategy has ever targeted and may still hold
        self.decisions: list[dict[str, Any]] = []

    def on_start(self, seed: int, config: dict[str, Any]) -> None:
        del seed
        names = [e if isinstance(e, str) else e["name"] for e in config.get("instruments", [])]
        self.universe = parse_universe(names)

    # -- helpers
    def _contract(self, ctx: Context, day: dt.date, spot: float, sessions: pd.DatetimeIndex,
                  data: ca.DataView) -> tuple[str, float, int] | None:
        D = pd.Timestamp(day)
        exp = None
        for e in self.universe:
            clock = v.expiry_clock(D, pd.Timestamp(e), False, sessions)
            if pd.Timestamp(e) > D and clock >= 1:
                exp = (e, clock)
                break
        if exp is None or not np.isfinite(spot):
            return None
        e, clock = exp
        strikes = sorted(self.universe[e], key=lambda k: (abs(k - spot), k))[:STRIKE_TRIES]
        need = self.qty / PARTICIPATION_CAP
        for K in strikes:
            ids = [option_id(e, "C", K), option_id(e, "P", K)]
            rows = data.table("options_daily", ids, fields=["volume"])
            ok = True
            for i in ids:
                vol = rows.loc[rows["instrument_id"] == i, "volume"].astype(float).tail(ADV_DAYS)
                if len(vol) == 0 or not vol.mean() >= need:
                    ok = False
                    break
            if ok:
                return e, K, clock
        return None

    def _order(self, ctx: Context, inst: str, delta: int, tag: str = "") -> int | None:
        if not delta:
            return None
        return ctx.submit(Order(inst, BUY if delta > 0 else SELL, abs(int(delta)), tag=tag))

    # -- engine hook
    def on_bar(self, ctx: Context) -> None:
        now = ctx.now
        day = now.tz_convert(NY).date()
        if day == self.last_day:
            return
        known = self.fc.cal.known_at(day)
        if day not in known:
            return
        cutoff = ca.trading_cutoff(day)
        if now < cutoff:
            return
        self.last_day = day
        if now > cutoff + DECISION_WINDOW:
            self.decisions.append({"date": day.isoformat(), "skipped": "late"})
            return
        out = self.fc.forecast(ctx, day)
        s, spot, iv2 = out["s"], out["spot"], out["iv2_cc"]
        sig = signal(s, self.k)
        sessions = pd.DatetimeIndex([pd.Timestamp(d) for d in known])
        data = ca.DataView(ctx, cutoff)
        target: dict[str, int] = {}
        hedge = 0
        rec: dict[str, Any] = {"date": day.isoformat(), "s": s, "sig": sig, "spot": spot, "iv2_cc": iv2}
        if sig:
            c = self._contract(ctx, day, spot, sessions, data)
            if c is None:
                rec["skipped"] = "no_contract"
            else:
                e, K, clock = c
                call, put = option_id(e, "C", K), option_id(e, "P", K)
                target = {call: sig * self.qty, put: sig * self.qty}
                dc, dp = straddle_delta(spot, K, iv2 * clock)
                hedge = -int(round(sig * self.qty * (dc + dp) * OPTION_PV / HEDGE_PV))
                rec.update(expiry=e, strike=K, clock=clock, hedge=hedge)
        # An option order decided at D fills on the D+1 options_daily row, which the engine processes at D+2 00:00:01
        # UTC, i.e. AFTER the D+1 decision: the last decision's option orders are pending by design and count in the
        # effective position. Orders from earlier decisions that are still open (no trade on their row) are stale and
        # cancelled. ES orders fill on the next 1-minute bar, so the last decision's ES orders are done or stale.
        prev_session = max(d for d in known if d < day)
        if self.pending_day != prev_session:   # the last decision was not on the previous session: its rows are past
            self.stale_oids, self.last_oids, self.pending = self.stale_oids + self.last_oids, [], {}
        for oid in self.stale_oids:
            ctx.cancel(oid)
        last = self.pending
        oids: list[int] = []
        pending: dict[str, int] = {}
        for inst in sorted(self.held | set(target)):
            delta = target.get(inst, 0) - (ctx.position(inst) + last.get(inst, 0))
            oid = self._order(ctx, inst, delta)
            if oid is not None:
                oids.append(oid)
                pending[inst] = delta
        self.held = {i for i in self.held | set(target)
                     if target.get(i, 0) or ctx.position(i) or last.get(i, 0) or pending.get(i, 0)}
        for oid in self.hedge_oids:
            ctx.cancel(oid)
        oid = self._order(ctx, HEDGE, hedge - ctx.position(HEDGE), HEDGE_TAG)
        self.hedge_oids = [] if oid is None else [oid]
        self.stale_oids, self.last_oids, self.pending = self.last_oids, oids, pending
        self.pending_day = day
        self.decisions.append(rec)


def STRATEGY(params: dict[str, Any] | None = None, *, size_mult: float = 1.0,
             train: list[tuple[str, str]] | None = None) -> RsiMonetV006:
    """Fresh engine strategy. ``train`` is ignored: nothing is fitted on in-sample ranges (fits_in_sample: false)."""
    del train
    return RsiMonetV006(params, size_mult=size_mult)
