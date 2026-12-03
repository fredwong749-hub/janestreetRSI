"""Vectorized twin of the VX leg of :class:`~src.strategies.toy_mixed.strategy.ToyMixed` (Rubric B6, mixed book).

The ES leg is the ToyFixed twin (``src/strategies/toy_fixed/vectorized.py``), unchanged. This module reproduces the
engine's conventions for a DAILY-table instrument explicitly (docs/infra/engine.md 'Multi-table books'):

* stream = the ``futures_daily`` rows of ``VX.c.0`` from one ``Store.as_of(T_end)`` fetch, ``event_time`` in
  [start, end], open/close present, one ``source`` (the config's ``instruments[].source``);
* entry: the strategy sells 1 on the first VX event (clock = ``available_ts`` of the first streamed row); the order
  is eligible from the first row labelled >= clock + (L-1) * 86400 s (row ``k``) and fills at that row's open,
  quoted in the ``rth_open`` bucket (fill ts = the session open of the trade date);
* every row is settled on itself at ``ref`` = ``settle`` (else ``close``): daily PnL of row ``k`` is
  ``p * pv * (ref_k - open_k)``, of a later row ``j`` ``p * pv * (ref_j - ref_{j-1})``;
* a contract change at row ``j`` is a held roll: close leg at ``close_{j-1}`` (realises ``p * pv *
  (close_{j-1} - ref_{j-1})``, quoted in the ``rth_close`` bucket at the outgoing row's settle time), open leg at
  ``open_j`` (``rth_open``), then the row settles: ``p * pv * (ref_j - open_j)``;
* costs: ``half_spread + <fill.impact> + fees`` of every fill / leg from the same ``CostModel.quote`` as the engine,
  with the engine's causal ADV (mean volume of the previous ``adv.days`` rows, else ``adv.fallback``) and sigma (std
  of the daily log changes of the previous ``sigma.days`` + 1 refs when more than ``sigma.min_days`` exist, else
  ``sigma.fallback``); costs land on the row they are paid on (the engine's settled pnl is ``vm_account - fees``);
* daily index = the row's UTC date (the engine's settlement ts is that date at the session settle time).
"""
from __future__ import annotations

from collections import deque
from typing import Any

import numpy as np
import pandas as pd

from src.backtest.accounting import point_value
from src.backtest.event_driven import instrument_spec
from src.backtest.fills import IMPACT_FIELDS
from src.strategies.toy_mixed.strategy import VX, VX_QTY

DAY_NS = 86_400_000_000_000


def _ns(col: pd.Series) -> np.ndarray:
    return pd.DatetimeIndex(col).tz_convert("UTC").as_unit("ns").asi8


def vx_leg_frame(store: Any, cfg: dict[str, Any]) -> pd.DataFrame:
    """The VX.c.0 daily rows the engine streams (one source), with ``ref`` (settle else close), ``day`` (UTC date),
    ``fill_ts`` (session open) and ``settle_ts`` (session settle time) in UTC."""
    sp = instrument_spec(cfg, VX)
    start = pd.Timestamp(cfg["start"], tz="UTC")
    t_end = pd.Timestamp(cfg["end"], tz="UTC") + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
    b = store.as_of(t_end, VX, ["open", "high", "low", "close", "settle", "volume", "contract_id", "session_phase"],
                    table=sp["table"])
    b = b[(b["event_time"] >= start) & (b["event_time"] <= t_end) & b["close"].notna() & b["open"].notna()]
    if sp["source"] is not None:
        b = b[b["source"].astype(str) == sp["source"]]
    b = b.sort_values(["event_time", "source", "source_seq"], kind="mergesort").reset_index(drop=True)
    if b["event_time"].duplicated().any():
        raise ValueError(f"{VX}: several prints per date; set instruments[].source")
    ev = _ns(b["event_time"])
    day = ev // DAY_NS
    tz, s_open, s_settle = sp["session"]["tz"], sp["session"]["open"], sp["session"]["settle"]
    naive = pd.DatetimeIndex(day * DAY_NS)
    fill_ts = (naive + pd.Timedelta(s_open + ":00")).tz_localize(tz).tz_convert("UTC")
    settle_ts = (naive + pd.Timedelta(s_settle + ":00")).tz_localize(tz).tz_convert("UTC")
    settle = b["settle"].astype(float).to_numpy()
    close = b["close"].astype(float).to_numpy()
    ref = np.where(np.isfinite(settle) & (settle > 0), settle, close)
    return pd.DataFrame({
        "event_time": b["event_time"].to_numpy(), "available_ts": b["available_ts"].to_numpy(),
        "open": b["open"].astype(float).to_numpy(), "high": b["high"].astype(float).to_numpy(),
        "low": b["low"].astype(float).to_numpy(), "close": close, "ref": ref,
        "volume": b["volume"].fillna(0).astype(float).to_numpy(),
        "contract": b["contract_id"].fillna(-1).astype("int64").to_numpy(),
        "session_phase": b["session_phase"].astype(str).to_numpy(), "day": day,
        "fill_ts": fill_ts.to_numpy(), "settle_ts": settle_ts.to_numpy(),
    })


def vx_leg_pnl(frame: pd.DataFrame, cfg: dict[str, Any], cost_model: Any, qty: int = VX_QTY) -> tuple[pd.Series, dict[str, Any]]:
    """Net daily PnL of the short-``qty`` VX leg (index: UTC dates, tz UTC, like the engine's settlement dates) and
    diagnostics (fills with their cost, entry row, number of rolls). ``cost_model`` is the engine's (frictionless
    when the config says so)."""
    pv = point_value(VX, cfg["point_value"])
    n = len(frame)
    daily = np.zeros(n, dtype=float)
    diag: dict[str, Any] = {"vx_fills": [], "vx_entry_row": None, "vx_n_rolls": 0, "vx_costs": 0.0, "vx_gross": 0.0}
    if n == 0:
        return pd.Series([], dtype=float, index=pd.DatetimeIndex([], tz="UTC", name="date")), diag
    L = max(int(cfg["fill"]["latency_bars"]), 1)
    ev = _ns(pd.Series(frame["event_time"]))
    av = _ns(pd.Series(frame["available_ts"]))
    k = int(np.searchsorted(ev, av[0] + (L - 1) * DAY_NS, side="left"))
    if k >= n:
        return pd.Series(daily, index=_index(frame), name="pnl"), diag
    diag["vx_entry_row"] = k
    p = -qty
    adv_days, adv_fb = int(cfg["adv"]["days"]), float(cfg["adv"]["fallback"])
    s_days, s_min, s_fb = int(cfg["sigma"]["days"]), int(cfg["sigma"]["min_days"]), float(cfg["sigma"]["fallback"])
    hist: deque[float] = deque(maxlen=adv_days)
    refs: deque[float] = deque(maxlen=s_days + 1)
    impact_field = IMPACT_FIELDS[cfg["fill"]["impact"]]
    frictionless = bool(cfg["frictionless"])

    def adv_sigma() -> tuple[float, float]:
        adv = float(sum(hist) / len(hist)) if hist else adv_fb
        adv = adv if adv > 0 else adv_fb
        if len(refs) > s_min:
            sigma = float(np.std(np.diff(np.log(np.asarray(refs))), ddof=1))
        else:
            sigma = s_fb
        return adv, sigma if sigma > 0 else s_fb

    def cost(j: int, side: str, ts: Any, q: int) -> float:
        if frictionless:
            return 0.0
        adv, sigma = adv_sigma()
        bar = {"open": frame["open"].iat[j], "high": frame["high"].iat[j], "low": frame["low"].iat[j],
               "close": frame["close"].iat[j], "volume": frame["volume"].iat[j],
               "session_phase": frame["session_phase"].iat[j], "ts": pd.Timestamp(ts)}
        bd = cost_model.quote({"instrument": VX, "side": side, "qty": q}, bar, str(bar["session_phase"]), adv, sigma=sigma)
        c = float(bd.half_spread) + float(getattr(bd, impact_field)) + float(bd.fees)
        diag["vx_fills"].append((pd.Timestamp(ts), side, q, c))
        return c

    o = frame["open"].to_numpy(dtype=float)
    c = frame["close"].to_numpy(dtype=float)
    ref = frame["ref"].to_numpy(dtype=float)
    con = frame["contract"].to_numpy()
    vol = frame["volume"].to_numpy(dtype=float)
    gross = 0.0
    costs = 0.0
    for j in range(n):
        if j > 0:  # the previous row is a completed day: it enters ADV / sigma before anything on row j
            hist.append(float(vol[j - 1]))
            refs.append(float(ref[j - 1]))
        if j < k:
            continue
        g = 0.0
        cj = 0.0
        if j == k:
            cj += cost(j, "sell", frame["fill_ts"].iat[j], qty)
            g += p * (ref[j] - o[j]) * pv
        elif con[j] != con[j - 1]:
            diag["vx_n_rolls"] += 1
            cj += cost(j - 1, "buy", frame["settle_ts"].iat[j - 1], qty)   # close leg at the outgoing close
            cj += cost(j, "sell", frame["fill_ts"].iat[j], qty)             # open leg at the incoming open
            g += p * (c[j - 1] - ref[j - 1]) * pv + p * (ref[j] - o[j]) * pv
        else:
            g += p * (ref[j] - ref[j - 1]) * pv
        daily[j] = g - cj
        gross += g
        costs += cj
    diag["vx_gross"], diag["vx_costs"] = gross, costs
    return pd.Series(daily, index=_index(frame), name="pnl"), diag


def _index(frame: pd.DataFrame) -> pd.DatetimeIndex:
    idx = pd.DatetimeIndex(frame["day"].to_numpy(dtype="int64") * DAY_NS).tz_localize("UTC").astype("datetime64[ns, UTC]")
    idx.name = "date"
    return idx
