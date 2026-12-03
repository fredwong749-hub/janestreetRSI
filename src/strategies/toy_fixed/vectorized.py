"""Vectorized twin of :class:`~src.strategies.toy_fixed.strategy.ToyFixed` (Rubric B6).

Same rules as the event-driven strategy, computed for every ES bar at once:

* decision rows = ES.c.0 bars whose ``session_phase`` is in ``strategy_phases`` (``rth``), at clock
  ``now = available_ts`` (exactly ``ctx.now`` of the engine);
* ``now`` >= 15:45 New York -> target 0; else when ``now.minute % 5 == 0`` -> target 1 if SPX
  ``rv_rth_30m(T) < rv_rth_30m(T - 30 min)`` with ``T = floor(now, 1 min) - 1 min`` (NaN -> 0); else keep;
* ``rv_rth_30m`` is evaluated with the same arithmetic as :func:`src.features.rv.rv_rth_30m` (squared log
  returns of consecutive-minute SPX RTH bars, ``np.sum`` over the same contiguous values in the same order),
  so the target series is bit-identical (checked against the pure function in the tests).

Data access: two ``Store.as_of(T_end, ...)`` fetches (ES bars, SPX closes). Every SPX bar that enters a
decision is checked to be visible (``available_ts <= now``); violations are counted, never silently used.

Market frame for :func:`src.backtest.vectorized.screen` (CostModel mode): ``price`` = bar close (the price the
engine's cost quote uses), ``adv`` / ``sigma`` = the engine's causal ADV and daily vol, ``session_phase``.
``returns[j] = (open[j+1] - open[j]) / close[j-1]`` so that the screener's ``pos * price.shift(1) * pv * ret``
is exactly ``pos * (open[j+1] - open[j]) * pv``: next-open execution, the engine's fill convention. The lag is
the engine's eligibility in bars (61 s data delay + latency): 2 for 1-minute bars. See docs/infra/scenarios.md.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from src.etl.sessions import classify_sessions

TRADE = "ES.c.0"
SIGNAL = "SPX"
NY = "America/New_York"
_MIN_NS = 60_000_000_000
_WINDOW_NS = 30 * _MIN_NS  # a return ending at u is in the 31-minute window [T-31m, T] iff T-30m <= u <= T


def _ns(col: pd.Series) -> np.ndarray:
    return col.dt.tz_convert("UTC").astype("datetime64[ns, UTC]").astype("int64").to_numpy()


def _run_window(cfg: dict[str, Any]) -> tuple[pd.Timestamp, pd.Timestamp]:
    start = pd.Timestamp(cfg["start"], tz="UTC")
    t_end = pd.Timestamp(cfg["end"], tz="UTC") + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
    return start, t_end


def es_bars(store: Any, cfg: dict[str, Any]) -> pd.DataFrame:
    """The ES bars the engine streams: ``Store.as_of(T_end)``, event_time in [start, end], open/close present."""
    start, t_end = _run_window(cfg)
    b = store.as_of(t_end, TRADE, ["open", "high", "low", "close", "volume", "session_phase"], table=cfg["table"])
    b = b[(b["event_time"] >= start) & (b["event_time"] <= t_end) & b["close"].notna() & b["open"].notna()]
    b = b.sort_values(["available_ts", "event_time"], kind="mergesort").reset_index(drop=True)
    if b["event_time"].duplicated().any():
        raise ValueError(f"{TRADE}: duplicate event_time in the streamed bars")
    return b


class _RV:
    """``rv_rth_30m`` for many T at once, from one point-in-time SPX fetch."""

    def __init__(self, spx: pd.DataFrame) -> None:
        spx = spx.sort_values("event_time", kind="mergesort").reset_index(drop=True)
        if spx["event_time"].duplicated().any():
            raise ValueError("SPX: duplicate event_time (the twin assumes one source per minute)")
        t = pd.DatetimeIndex(spx["event_time"])
        rth = classify_sessions("SPX", t) == "rth"
        ev = _ns(spx["event_time"])[rth]
        av = _ns(spx["available_ts"])[rth]
        c = spx["close"].astype(float).to_numpy()[rth]
        with np.errstate(invalid="ignore", divide="ignore"):
            r = np.diff(np.log(c))
        ok = (np.diff(ev) == _MIN_NS) & np.isfinite(r)
        self.u = ev[1:][ok]                 # label of the bar that ENDS each valid return
        self.r2 = (r * r)[ok]
        self.avail_u = av[1:][ok]           # the return needs both bars; the later one is the binding one
        self.avail_prev = av[:-1][ok]

    def __call__(self, T: int, now: int) -> tuple[float, int]:
        lo = int(np.searchsorted(self.u, T - _WINDOW_NS, side="left"))
        hi = int(np.searchsorted(self.u, T, side="right"))
        late = int(np.sum((self.avail_u[lo:hi] > now) | (self.avail_prev[lo:hi] > now)))
        if hi <= lo:
            return float("nan"), late
        return float(np.sum(self.r2[lo:hi])), late


def toy_frame(store: Any, cfg: dict[str, Any]) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Per ES bar: open, close, next_open, volume, session_phase, available_ts, decision flags and ``target``
    (the position ToyFixed asks for after processing that bar). Returns (frame, diagnostics)."""
    start, t_end = _run_window(cfg)
    b = es_bars(store, cfg)
    spx = store.as_of(t_end, SIGNAL, ["close"], table=cfg["table"])
    spx = spx[(spx["event_time"] >= start - pd.Timedelta(days=2)) & (spx["event_time"] <= t_end)]
    rv = _RV(spx)

    now = pd.DatetimeIndex(b["available_ts"]).tz_convert("UTC")
    local = now.tz_convert(NY)
    decide = b["session_phase"].astype(str).isin(cfg["strategy_phases"]).to_numpy()
    flat = decide & ((local.hour * 60 + local.minute).to_numpy() >= 15 * 60 + 45)
    evaluate = decide & ~flat & (now.minute.to_numpy() % 5 == 0)

    now_ns = now.as_unit("ns").asi8
    T_ns = now.floor("min").as_unit("ns").asi8 - _MIN_NS
    sig = np.full(len(b), np.nan)
    n_late = 0
    for i in np.flatnonzero(evaluate):
        a, la = rv(int(T_ns[i]), int(now_ns[i]))
        bb, lb = rv(int(T_ns[i] - 30 * _MIN_NS), int(now_ns[i]))
        n_late += la + lb
        sig[i] = 1.0 if (a == a and bb == bb and a < bb) else 0.0
    sig[flat] = 0.0
    target = pd.Series(sig).ffill().fillna(0.0).to_numpy()

    out = pd.DataFrame({
        "event_time": b["event_time"].to_numpy(), "available_ts": b["available_ts"].to_numpy(),
        "open": b["open"].astype(float).to_numpy(), "high": b["high"].astype(float).to_numpy(),
        "low": b["low"].astype(float).to_numpy(), "close": b["close"].astype(float).to_numpy(),
        "volume": b["volume"].fillna(0).astype(float).to_numpy(), "session_phase": b["session_phase"].astype(str).to_numpy(),
        "decide": decide, "flat": flat, "evaluate": evaluate, "target": target,
    })
    out["next_open"] = out["open"].shift(-1).fillna(out["close"])  # last bar: marked at its close (engine mark)
    diag = {"n_spx_late_rows": n_late, "n_decisions": int(decide.sum()), "n_evaluations": int(evaluate.sum())}
    return out, diag


def causal_adv_sigma(frame: pd.DataFrame, cfg: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    """The engine's ADV (mean RTH volume of the previous ``adv.days`` New York dates since the run start, else
    ``adv.fallback``) and sigma (std of daily log changes of the last ``sigma.days``+1 RTH closes, if more than
    ``sigma.min_days`` closes exist, else ``sigma.fallback``), per row, from completed days only."""
    adv_days, adv_fb = int(cfg["adv"]["days"]), float(cfg["adv"]["fallback"])
    s_days, s_min, s_fb = int(cfg["sigma"]["days"]), int(cfg["sigma"]["min_days"]), float(cfg["sigma"]["fallback"])
    day = pd.DatetimeIndex(frame["event_time"]).tz_convert(NY).tz_localize(None).normalize()
    rth = (frame["session_phase"] == "rth").to_numpy()
    r = frame.loc[rth].assign(day=day[rth])
    vol = r.groupby("day", sort=True)["volume"].sum()
    last_close = r.groupby("day", sort=True)["close"].last()
    days = list(vol.index)
    adv_by: dict[pd.Timestamp, float] = {}
    sig_by: dict[pd.Timestamp, float] = {}
    for n, d in enumerate(days):
        hist = vol.iloc[max(0, n - adv_days):n].to_numpy()
        adv = float(sum(hist.tolist()) / len(hist)) if len(hist) else adv_fb
        adv_by[d] = adv if adv > 0 else adv_fb
        cl = last_close.iloc[max(0, n - (s_days + 1)):n].to_numpy()
        s = float(np.std(np.diff(np.log(cl)), ddof=1)) if len(cl) > s_min else s_fb
        sig_by[d] = s if s > 0 else s_fb
    adv = np.array([adv_by.get(d, adv_fb) for d in day], dtype=float)
    sigma = np.array([sig_by.get(d, s_fb) for d in day], dtype=float)
    return adv, sigma


def eligibility_lag(frame: pd.DataFrame, cfg: dict[str, Any]) -> tuple[int, int]:
    """(lag in rows the screener must use, number of target changes whose engine fill row differs from it).
    Engine: an order sent at ``now`` is eligible at the first bar with ``event_time >= now + (L-1)*bar``."""
    L = max(int(cfg["fill"]["latency_bars"]), 1)
    ev = _ns(pd.Series(pd.DatetimeIndex(frame["event_time"])))
    av = _ns(pd.Series(pd.DatetimeIndex(frame["available_ts"])))
    fill_row = np.searchsorted(ev, av + (L - 1) * int(cfg["bar_seconds"]) * 1_000_000_000, side="left")
    k = np.arange(len(frame))
    lags = fill_row - k
    lag = int(np.median(lags)) if len(lags) else 1
    chg = np.flatnonzero(np.diff(np.r_[0.0, frame["target"].to_numpy()]) != 0)
    return max(lag, 1), int(np.sum(lags[chg] != lag))


def screen_inputs(frame: pd.DataFrame, adv: np.ndarray, sigma: np.ndarray) -> tuple[pd.Series, pd.Series, pd.DataFrame]:
    """(signals, returns, market) for ``vectorized.screen`` in CostModel (contracts) mode, index = bar event_time."""
    idx = pd.DatetimeIndex(frame["event_time"], name="ts")
    prev_close = frame["close"].shift(1)
    ret = ((frame["next_open"] - frame["open"]) / prev_close).fillna(0.0)
    signals = pd.Series(frame["target"].to_numpy(), index=idx, name="signal")
    returns = pd.Series(ret.to_numpy(), index=idx, name="ret")
    market = pd.DataFrame({"price": frame["close"].to_numpy(), "adv": adv, "sigma": sigma,
                           "session_phase": frame["session_phase"].to_numpy()}, index=idx)
    return signals, returns, market


def daily(pnl: pd.Series) -> pd.Series:
    """Per-bar PnL -> New York trading-date PnL (index tz-aware UTC midnight, like the engine's pnl_daily)."""
    d = pd.DatetimeIndex(pnl.index).tz_convert(NY).tz_localize(None).normalize()
    s = pd.Series(pnl.to_numpy(), index=d).groupby(level=0, sort=True).sum()
    s.index = pd.DatetimeIndex(s.index).tz_localize("UTC").astype("datetime64[ns, UTC]")
    s.index.name = "date"
    return s


def sharpe(daily_pnl: pd.Series, periods_per_year: float = 252.0) -> float:
    x = daily_pnl.to_numpy(dtype=float)
    if x.size < 2:
        return float("nan")
    sd = x.std(ddof=1)
    return float("nan") if sd == 0 else float(x.mean() / sd * math.sqrt(periods_per_year))
