"""Vectorised twin of the engine's DAILY OPTION path (Rubric B6, INFRA-B-000007). SCREENING / CHECK ONLY.

Given scripted market decisions ``(clock, side, qty)`` for one SPX index option ``SPXO.*`` it recomputes, from one
``Store.as_of(T_end)`` fetch and with arithmetic written independently of the engine's account, the option leg's daily
PnL under the engine's documented conventions (docs/infra/engine.md 'Multi-table books' and 'Options'):

* stream: the ``options_daily`` rows of the contract with ``event_time`` in [start, end] and open/close present;
* a decision at clock ``t`` is eligible from the first row labelled ``>= t + (L-1) * 86400 s``; a zero-volume row is
  not fillable (the order waits for the next row with volume);
* fill at the row's open moved against the trader by ``(half_spread + impact) / (qty * pv)`` from the same
  ``CostModel.quote`` (bucket of the session open, causal ADV = mean volume of the contract's previous rows, sigma =
  std of the daily log changes of the previous closes when more than ``sigma.min_days`` exist, else the fallback),
  clipped to [low, high] with the remainder as cash, plus fees; with a cost model a contract with no volume history
  (ADV 0) rejects the order ``no_adv`` and ``qty > floor(cap * ADV)`` rejects it ``participation_cap``;
* mark-to-market: every non-expiry row is valued at its close, the expiry row (last row on or before the expiry date
  when the run covers it) at the payoff (SPX: ``index_daily`` ``SPX.SET`` close of the expiry date; SPXW:
  ``index_daily`` ``SPX`` close); if the last row is before the expiry date the payoff lands on the expiry date;
* daily PnL = the change of (cash + position * value * pv) per row date (UTC date = the New York date of the 16:15 ET
  settlement); dates on which the engine writes no settlement (an expiry with no position) are omitted.

Quote instruments (INFRA-B-000008, ``quotes: options_quotes_marks``): ``option_leg_pnl`` dispatches to
``option_leg_pnl_quotes``, written from the rules in docs/infra/engine.md 'Options: quote fills' (not from the
engine's loop): fill opportunities = open samples of dates the stream does not ignore + daily rows of dates without
one, in event order; eligibility = first opportunity labelled >= t + (L-1) day (an open sample strictly after);
quote fill = mid + side * (mult * half spread + impact) / (qty * pv) clipped to [bid, ask], remainder as cash; a sell
facing bid 0 waits (max_wait_bars opportunities); ADV / sigma from the daily rows dated before the fill date; value
per date = close-sample mid (ask/2 with no bid) on quoted dates before expiry, else the row close; payoff at expiry.

Everything it reports is UNVALIDATED (the engine is the reference; this module exists to cross-check it).
"""
from __future__ import annotations

import math
from collections import deque
from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd

from src.backtest.accounting import point_value
from src.backtest.event_driven import instrument_spec
from src.backtest.fills import IMPACT_FIELDS
from src.backtest.options import SETTLEMENT_SOURCE, parse_option_id, payoff

DAY_NS = 86_400_000_000_000


def _ns(col: Any) -> np.ndarray:
    return pd.DatetimeIndex(col).tz_convert("UTC").as_unit("ns").asi8


def option_leg_frame(store: Any, cfg: dict[str, Any], inst: str) -> pd.DataFrame:
    sp = instrument_spec(cfg, inst)
    start = pd.Timestamp(cfg["start"], tz="UTC")
    t_end = pd.Timestamp(cfg["end"], tz="UTC") + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
    b = store.as_of(t_end, inst, ["open", "high", "low", "close", "volume"], table=sp["table"])
    b = b[(b["event_time"] >= start) & (b["event_time"] <= t_end) & b["close"].notna() & b["open"].notna()]
    b = b.sort_values(["event_time", "source", "source_seq"], kind="mergesort").reset_index(drop=True)
    day = _ns(b["event_time"]) // DAY_NS
    naive = pd.DatetimeIndex(day * DAY_NS)
    tz = sp["session"]["tz"]
    fill_ts = (naive + pd.Timedelta(sp["session"]["open"] + ":00")).tz_localize(tz).tz_convert("UTC")
    return pd.DataFrame({
        "event_ns": _ns(b["event_time"]), "open": b["open"].astype(float).to_numpy(),
        "high": b["high"].astype(float).to_numpy(), "low": b["low"].astype(float).to_numpy(),
        "close": b["close"].astype(float).to_numpy(), "volume": b["volume"].fillna(0).astype(float).to_numpy(),
        "day": day, "fill_ts": fill_ts,
    })


def settlement_value(store: Any, cfg: dict[str, Any], inst: str) -> float:
    """Index value the option settles on (SET for SPX, SPX close for SPXW) on its expiry date; KeyError if absent."""
    oid = parse_option_id(inst)
    src, fld = SETTLEMENT_SOURCE[oid.root]
    t_end = pd.Timestamp(cfg["end"], tz="UTC") + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
    f = store.as_of(t_end, src, [fld], table="index_daily")
    on = f[f["event_time"].dt.tz_convert("UTC").dt.normalize() == pd.Timestamp(oid.expiry, tz="UTC")]
    vals = sorted(set(on[fld].dropna().astype(float).tolist()))
    if len(vals) != 1:
        raise KeyError(f"{inst}: {src} {fld} on {oid.expiry}: {vals}")
    return vals[0]


def option_leg_pnl(store: Any, cfg: dict[str, Any], inst: str, decisions: Sequence[tuple[Any, str, int]],
                   cost_model: Any | None) -> tuple[pd.Series, dict[str, Any]]:
    """Daily PnL of the option leg (index: UTC dates at 00:00, tz UTC) and diagnostics (fills, rejects, total, costs).
    ``decisions`` = market orders ``(clock, 'buy'|'sell', qty)``; ``cost_model`` None = frictionless."""
    if instrument_spec(cfg, inst).get("quotes"):
        return option_leg_pnl_quotes(store, cfg, inst, decisions, cost_model)
    fr = option_leg_frame(store, cfg, inst)
    oid = parse_option_id(inst)
    pv = point_value(inst, cfg["point_value"])
    n = len(fr)
    L = max(int(cfg["fill"]["latency_bars"]), 1)
    e_day = pd.Timestamp(oid.expiry).value // DAY_NS
    end_day = pd.Timestamp(cfg["end"]).value // DAY_NS
    days = fr["day"].to_numpy(dtype="int64")
    before = np.flatnonzero(days <= e_day)
    expires = e_day <= end_day and len(before) > 0
    last = int(before[-1]) if len(before) else -1
    gap = expires and days[last] < e_day
    pay = payoff(oid, settlement_value(store, cfg, inst)) if expires else math.nan

    o, hi, lo, c, vol = (fr[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close", "volume"))
    ev = fr["event_ns"].to_numpy(dtype="int64")
    pending = []
    for clock, side, q in decisions:
        t = pd.Timestamp(clock)
        t = t.tz_localize("UTC") if t.tz is None else t
        pending.append({"elig": int(np.searchsorted(ev, t.value + (L - 1) * DAY_NS, side="left")),
                        "sign": 1 if side == "buy" else -1, "qty": int(q), "side": side})
    impact_field = IMPACT_FIELDS[cfg["fill"]["impact"]]
    hist: deque[float] = deque(maxlen=int(cfg["adv"]["days"]))
    closes: deque[float] = deque(maxlen=int(cfg["sigma"]["days"]) + 1)
    s_min, s_fb = int(cfg["sigma"]["min_days"]), float(cfg["sigma"]["fallback"])
    cash, pos, value_prev = 0.0, 0, 0.0
    out_days: list[int] = []
    out_pnl: list[float] = []
    diag: dict[str, Any] = {"fills": [], "rejects": [], "costs": 0.0}
    for j in range(n):
        if j > 0:
            hist.append(float(vol[j - 1]))
            closes.append(float(c[j - 1]))
        for d in list(pending):
            if j < d["elig"] or not vol[j] > 0:
                continue
            pending.remove(d)
            q, sgn = d["qty"], d["sign"]
            if cost_model is None:
                px, cost_cash, cost = o[j], 0.0, 0.0
            else:
                adv = float(sum(hist) / len(hist)) if hist else 0.0
                if not adv > 0:
                    diag["rejects"].append((j, "no_adv"))
                    continue
                if q > math.floor(float(cost_model.participation_cap) * adv):
                    diag["rejects"].append((j, "participation_cap"))
                    continue
                if len(closes) > s_min:
                    sigma = float(np.std(np.diff(np.log(np.asarray(closes))), ddof=1))
                else:
                    sigma = s_fb
                sigma = sigma if sigma > 0 else s_fb
                bd = cost_model.quote({"instrument": inst, "side": d["side"], "qty": q},
                                      {"close": c[j], "ts": fr["fill_ts"].iat[j]}, "rth", adv, sigma=sigma)
                imp = float(getattr(bd, impact_field))
                want = o[j] + sgn * (float(bd.half_spread) + imp) / (q * pv)
                px = min(max(want, lo[j]), hi[j])
                cost_cash = max(sgn * (want - px) * q * pv, 0.0) + float(bd.fees)
                cost = float(bd.half_spread) + imp + float(bd.fees)
            cash -= sgn * q * px * pv + cost_cash
            pos += sgn * q
            diag["costs"] += cost
            diag["fills"].append((j, d["side"], q, px))
        is_exp_row = expires and j == last and not gap
        if is_exp_row:
            if pos == 0:
                continue  # the engine writes no settlement for an expiry with no position
            cash += pos * pay * pv
            pos = 0
            value = cash
        else:
            value = cash + pos * c[j] * pv
        out_days.append(int(days[j]))
        out_pnl.append(value - value_prev)
        value_prev = value
    if gap and pos != 0:
        cash += pos * pay * pv
        out_days.append(int(e_day))
        out_pnl.append(cash - value_prev)
        value_prev, pos = cash, 0
    diag["total"] = value_prev
    diag["final_position"] = pos
    diag["payoff"] = pay
    idx = pd.DatetimeIndex(np.asarray(out_days, dtype="int64") * DAY_NS).tz_localize("UTC").astype("datetime64[ns, UTC]")
    s = pd.Series(np.asarray(out_pnl, dtype=float), index=idx, name="pnl").groupby(level=0).sum()
    s.index.name = "date"
    return s, diag


def option_leg_pnl_quotes(store: Any, cfg: dict[str, Any], inst: str, decisions: Sequence[tuple[Any, str, int]],
                          cost_model: Any | None) -> tuple[pd.Series, dict[str, Any]]:
    """Twin of the quote-fill path (module docstring). Same outputs as :func:`option_leg_pnl`; ``diag['fills']``
    entries are ``(kind, side, qty, price, quote_source)``."""
    sp = instrument_spec(cfg, inst)
    fr = option_leg_frame(store, cfg, inst)
    oid = parse_option_id(inst)
    pv = point_value(inst, cfg["point_value"])
    L = max(int(cfg["fill"]["latency_bars"]), 1)
    max_wait = int(cfg["fill"]["max_wait_bars"])
    start = pd.Timestamp(cfg["start"], tz="UTC")
    t_end = pd.Timestamp(cfg["end"], tz="UTC") + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
    qf = store.as_of(t_end, inst, ["sample", "bid", "ask"], table=sp["quotes"])
    qf = qf[(qf["event_time"] >= start) & (qf["event_time"] <= t_end)].sort_values("event_time", kind="mergesort")
    q_ns = _ns(qf["event_time"])
    q_day = (pd.DatetimeIndex(qf["event_time"]).tz_convert("America/New_York").tz_localize(None).normalize()
             .as_unit("ns").asi8 // DAY_NS) if len(qf) else np.zeros(0, dtype="int64")
    e_day = pd.Timestamp(oid.expiry).value // DAY_NS
    end_day = pd.Timestamp(cfg["end"]).value // DAY_NS
    keep = q_day < e_day if oid.am_settled else q_day <= e_day
    samples = [(int(t), int(d), str(smp), float(b), float(a)) for t, d, smp, b, a, k
               in zip(q_ns, q_day, qf["sample"], qf["bid"], qf["ask"], keep) if k]
    opens = {d: (t, b, a) for t, d, smp, b, a in samples if smp == "open"}
    closes = {d: ((b + a) / 2 if b > 0 else a / 2) for t, d, smp, b, a in samples if smp == "close" and d < e_day}
    days = fr["day"].to_numpy(dtype="int64")
    ev = fr["event_ns"].to_numpy(dtype="int64")
    o, hi, lo, c, vol = (fr[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close", "volume"))
    before = np.flatnonzero(days <= e_day)
    expires = e_day <= end_day and len(before) > 0
    last = int(before[-1]) if len(before) else -1
    gap = expires and days[last] < e_day
    pay = payoff(oid, settlement_value(store, cfg, inst)) if expires else math.nan
    mult = 1.0 if cost_model is None else float(cost_model.quote_half_spread_mult(inst))
    impact_field = IMPACT_FIELDS[cfg["fill"]["impact"]]
    n_adv, n_sig = int(cfg["adv"]["days"]), int(cfg["sigma"]["days"]) + 1
    s_min, s_fb = int(cfg["sigma"]["min_days"]), float(cfg["sigma"]["fallback"])

    def adv_sigma(day: int) -> tuple[float, float]:
        prior = np.flatnonzero(days < day)
        v = vol[prior][-n_adv:]
        cl = c[prior][-n_sig:]
        adv = float(sum(v.tolist()) / len(v)) if len(v) else 0.0
        sg = float(np.std(np.diff(np.log(cl)), ddof=1)) if len(cl) > s_min else s_fb
        return adv, (sg if sg > 0 else s_fb)

    # timeline: (processing ns, order, what, payload); opportunities carry their label for eligibility
    events: list[tuple[int, int, str, Any]] = []
    av_rows = ev + (86_400 + 1) * 1_000_000_000  # options_daily availability (next UTC day 00:00:01, contract)
    for j in range(len(fr)):
        events.append((int(av_rows[j]), 0, "row", j))
    for t, d, smp, b, a in samples:
        events.append((t + 1_000_000_000, 1, smp, (t, d, b, a)))
    events.sort(key=lambda x: (x[0], x[1]))
    opp_labels = sorted([(int(ev[j]), 0) for j in range(len(fr)) if int(days[j]) not in opens]
                        + [(t, 1) for (t, b, a) in opens.values()])
    pending = []
    for clock, side, q in decisions:
        tc = pd.Timestamp(clock)
        tc = tc.tz_localize("UTC") if tc.tz is None else tc
        th = tc.value + (L - 1) * DAY_NS
        k = next((i for i, (lab, kind) in enumerate(opp_labels) if lab > th or (lab == th and kind == 0)), len(opp_labels))
        pending.append({"elig": k, "sign": 1 if side == "buy" else -1, "qty": int(q), "side": side})
    cash, pos, value_prev = 0.0, 0, 0.0
    out_days: list[int] = []
    out_pnl: list[float] = []
    diag: dict[str, Any] = {"fills": [], "rejects": [], "costs": 0.0, "no_bid_waits": 0}
    opp_k = -1

    def settle(day: int, px: float) -> None:
        nonlocal value_prev
        value = cash + pos * px * pv
        out_days.append(day)
        out_pnl.append(value - value_prev)
        value_prev = value

    for _, _, what, payload in events:
        if what == "close":
            t, d, b, a = payload
            if d in closes:
                settle(d, closes[d])
            continue
        if what == "open":
            t, d, b, a = payload
            opp_k += 1
            for p in list(pending):
                if opp_k < p["elig"]:
                    continue
                if p["sign"] < 0 and not b > 0:
                    diag["no_bid_waits"] += 1
                    if opp_k - p["elig"] >= max_wait:
                        pending.remove(p)
                        diag["rejects"].append((opp_k, "no_bid_within_max_wait"))
                    continue
                pending.remove(p)
                qn, sgn = p["qty"], p["sign"]
                if cost_model is None:
                    px, cost_cash, cost = (a if sgn > 0 else b), 0.0, 0.0
                else:
                    adv, sigma = adv_sigma(d)
                    if not adv > 0:
                        diag["rejects"].append((opp_k, "no_adv"))
                        continue
                    if qn > math.floor(float(cost_model.participation_cap) * adv):
                        diag["rejects"].append((opp_k, "participation_cap"))
                        continue
                    mid = (a + b) / 2
                    bd = cost_model.quote({"instrument": inst, "side": p["side"], "qty": qn},
                                          {"close": mid, "ts": pd.Timestamp(t, tz="UTC")}, "rth", adv, sigma=sigma)
                    imp = float(getattr(bd, impact_field))
                    half = mult * (a - b) / 2 * pv * qn
                    want = mid + sgn * (half + imp) / (qn * pv)
                    px = min(max(want, b), a)
                    cost_cash = max(sgn * (want - px) * qn * pv, 0.0) + float(bd.fees)
                    cost = half + imp + float(bd.fees)
                cash -= sgn * qn * px * pv + cost_cash
                pos += sgn * qn
                diag["costs"] += cost
                diag["fills"].append(("open", p["side"], qn, px, "cbbo"))
            continue
        j = payload
        d = int(days[j])
        if d not in opens:
            opp_k += 1
            for p in list(pending):
                if opp_k < p["elig"]:
                    continue
                if not vol[j] > 0:
                    if opp_k - p["elig"] >= max_wait:
                        pending.remove(p)
                    continue
                pending.remove(p)
                qn, sgn = p["qty"], p["sign"]
                if cost_model is None:
                    px, cost_cash, cost = o[j], 0.0, 0.0
                else:
                    adv, sigma = adv_sigma(d)
                    if not adv > 0:
                        diag["rejects"].append((opp_k, "no_adv"))
                        continue
                    if qn > math.floor(float(cost_model.participation_cap) * adv):
                        diag["rejects"].append((opp_k, "participation_cap"))
                        continue
                    bd = cost_model.quote({"instrument": inst, "side": p["side"], "qty": qn},
                                          {"close": c[j], "ts": fr["fill_ts"].iat[j]}, "rth", adv, sigma=sigma)
                    imp = float(getattr(bd, impact_field))
                    want = o[j] + sgn * (float(bd.half_spread) + imp) / (qn * pv)
                    px = min(max(want, lo[j]), hi[j])
                    cost_cash = max(sgn * (want - px) * qn * pv, 0.0) + float(bd.fees)
                    cost = float(bd.half_spread) + imp + float(bd.fees)
                cash -= sgn * qn * px * pv + cost_cash
                pos += sgn * qn
                diag["costs"] += cost
                diag["fills"].append(("row", p["side"], qn, px, "proxy"))
        if expires and j == last and not gap:
            if pos != 0:
                cash += pos * pay * pv
                pos = 0
                settle(d, 0.0)
            continue
        if d not in closes:
            settle(d, c[j])
    if gap and pos != 0:
        cash += pos * pay * pv
        pos = 0
        settle(int(e_day), 0.0)
    diag["total"] = value_prev
    diag["final_position"] = pos
    diag["payoff"] = pay
    idx = pd.DatetimeIndex(np.asarray(out_days, dtype="int64") * DAY_NS).tz_localize("UTC").astype("datetime64[ns, UTC]")
    s = pd.Series(np.asarray(out_pnl, dtype=float), index=idx, name="pnl").groupby(level=0).sum()
    s.index.name = "date"
    return s, diag
