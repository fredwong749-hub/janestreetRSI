"""Engine book of task F3-PANEL-006 (F3-000006r strip, F1-000003r straddle): one strategy class run through
``src.backtest.event_driven.run`` with quote fills (``quotes: options_quotes_marks`` on every option leg), plus the
line arithmetic read from the engine Result. Written AFTER the R1 cards (d286e63) and the R2 KILL rules (59e9b9f).

Strategy (both cards, card items "decision / fills / hedge"):
* the per-cycle order lists are the cards' decisions, computed by the cards' R3 step-1 scripts from ``Store.as_of``
  information dated <= the decision clock (D_k + 1 00:00:01 UTC; asserted there). The strategy submits them as market
  orders at its first event at/after that clock (an option daily row of D_k, processed at D_k + 1 00:00:01 UTC);
* at its first event strictly after E_k 09:31:01 ET it cancels every order of the cycle whose instrument position is not
  the target (a sell that met bid 0, or an engine reject): the leg is not traded, never re-sent, so no proxy fill;
* ES delta hedge of the hedged legs (`hedge` tag): once a session, decided on the ES.c.0 bar labelled (last ES RTH bar
  - 2 min), visible 61 s later, filled by the engine at the open of the last RTH bar (15:59 ET on a full day). LABELLED
  DEVIATION from the cards' 16:02 ET: ES bars from 16:00 ET are phase `eth` in the store (not tradable under the
  engine's default `tradable_phases`), so the hedge trades at the last RTH bar instead. Delta = 2 * sum(position *
  delta_BS(S, K, tau, sigma)), S = the SPX bar close visible at the decision, sigma = the leg's BS IV of its latest
  `options_daily` close dated before the session (S of that row's date = that date's last SPX RTH close; tau from that
  date's 16:00 ET), else the cycle's sigma0 (sigma_ATM from the D_k close-sample mids); target -round(delta), trade when
  off by >= 1, target 0 on the session before T_k.
The strategy reads data only through ``ctx`` (``ctx.as_of`` windows, ``ctx.position``); the session calendar and early
closes (SPX last-RTH-bar minute per date) are schedule information passed in, not prices.
"""
from __future__ import annotations

import math
import resource
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO))
from src.backtest.event_driven import run  # noqa: E402
from src.backtest.strategy_api import BUY, SELL, Order  # noqa: E402

NY = "America/New_York"
STORE_ROOT = "/home/fredw/quant/quant-vol-rsi/data/canonical"
SNAPSHOT = "c596a2d136de387ab6fea00b6cb9258a267b7b612c90b3a10f5b19e7df81b4d8"
ES = "ES.c.0"
LOOKBACK = "35D"


def strike_text(k: float) -> str:
    m = int(round(k * 1000))
    whole, frac = divmod(m, 1000)
    return str(whole) if frac == 0 else f"{whole}.{frac:03d}".rstrip("0")


def opt_id(T: pd.Timestamp, cp: str, K: float) -> str:
    return f"SPXO.SPX.{pd.Timestamp(T).date()}.{cp}.{strike_text(K)}"


def _ncdf(x):
    return 0.5 * (1.0 + np.vectorize(math.erf)(np.asarray(x, float) / math.sqrt(2.0)))


def bs_price(S, K, tau, sig, call):
    S, K, tau, sig = (np.asarray(a, float) for a in (S, K, tau, sig))
    sq = sig * np.sqrt(tau)
    d1 = (np.log(S / K) + 0.5 * sq ** 2) / sq
    d2 = d1 - sq
    c = S * _ncdf(d1) - K * _ncdf(d2)
    return np.where(call, c, c - S + K)


def bs_delta(S, K, tau, sig, call):
    S, K, tau, sig = (np.asarray(a, float) for a in (S, K, tau, sig))
    sq = sig * np.sqrt(np.maximum(tau, 1e-9))
    d1 = (np.log(S / K) + 0.5 * sq ** 2) / sq
    n = _ncdf(d1)
    return np.where(call, n, n - 1.0)


def implied_vol(p, S, K, tau, call, lo=0.005, hi=5.0, it=60):
    p, S, K, tau = (np.asarray(a, float) for a in (p, S, K, tau))
    call = np.asarray(call, bool)
    a = np.full(p.shape, lo); b = np.full(p.shape, hi)
    intrinsic = np.where(call, np.maximum(S - K, 0), np.maximum(K - S, 0))
    ok = np.isfinite(p) & (p > intrinsic) & (tau > 0)
    for _ in range(it):
        m = 0.5 * (a + b)
        f = bs_price(S, K, tau, m, call) - p
        a = np.where(f < 0, m, a); b = np.where(f >= 0, m, b)
    return np.where(ok, 0.5 * (a + b), np.nan)


def tau_years(t_utc: pd.Timestamp, T: pd.Timestamp) -> float:
    b = pd.Timestamp(T).tz_localize(NY) + pd.Timedelta(hours=9, minutes=30)
    return (b - t_utc.tz_convert(NY)).total_seconds() / 86400.0 / 365.0


@dataclass
class Cycle:
    T: pd.Timestamp
    D: pd.Timestamp
    E: pd.Timestamp
    legs: list            # (instrument, signed qty, kind, hedged, cp, K)
    sigma0: float
    dec_ns: int = 0
    e_open_ns: int = 0
    last_hedge_day: pd.Timestamp | None = None


class QuoteBook:
    """Picklable, deterministic, ctx-only strategy (engine Strategy API)."""

    def __init__(self, cycles: list[Cycle], sessions: list[pd.Timestamp], close_mod: dict, hedge: bool = True):
        self.cycles = sorted(cycles, key=lambda c: c.T)
        for c in self.cycles:
            c.dec_ns = (pd.Timestamp(c.D).tz_localize("UTC") + pd.Timedelta(days=1, seconds=1)).value
            c.e_open_ns = (pd.Timestamp(c.E).tz_localize(NY) + pd.Timedelta(hours=9, minutes=31, seconds=1)).tz_convert("UTC").value
        self.sessions = [pd.Timestamp(s) for s in sessions]
        self.next_session = {s: n for s, n in zip(self.sessions[:-1], self.sessions[1:])}
        self.close_mod = {pd.Timestamp(k): int(v) for k, v in close_mod.items()}
        self.hedge = hedge
        self.k_submit = 0          # next cycle to submit
        self.k_cancel = 0          # next cycle to run the post-open cancel
        self.order_ids: dict = {}  # (cycle T, instrument) -> (order id, target qty)
        self.log: dict = {"late_decisions": [], "cancelled": [], "hedge_skipped_days": 0, "hedge_days": 0,
                          "hedge_sigma0": 0, "es_orders": 0}
        self.held_es = 0

    def on_bar(self, ctx) -> None:
        now = ctx.now
        now_ns = now.value
        # 1. submit the cycle's orders at the first event at/after the decision clock
        while self.k_submit < len(self.cycles) and now_ns >= self.cycles[self.k_submit].dec_ns:
            c = self.cycles[self.k_submit]
            if now_ns >= c.e_open_ns - 1_000_000_000:
                self.log["late_decisions"].append(str(c.T.date()))
            for inst, q, kind, hedged, cp, K in c.legs:
                oid = ctx.submit(Order(inst, BUY if q > 0 else SELL, abs(int(q)), tag="tail_hedge" if kind == "tail" else kind))
                self.order_ids[(c.T, inst)] = (oid, int(q))
            self.k_submit += 1
        # 2. after the E_k open samples: cancel what did not fill (bid 0 or rejected) - never re-sent
        while self.k_cancel < self.k_submit and now_ns > self.cycles[self.k_cancel].e_open_ns:
            c = self.cycles[self.k_cancel]
            for inst, q, kind, hedged, cp, K in c.legs:
                oid, tgt = self.order_ids[(c.T, inst)]
                if ctx.position(inst) != tgt:
                    ctx.cancel(oid)
                    self.log["cancelled"].append((str(c.T.date()), inst, kind, tgt, ctx.position(inst)))
            self.k_cancel += 1
        if not self.hedge:
            return
        # 3. ES hedge once per session at the bar labelled (last SPX RTH bar - 2 min), visible +61 s
        et = now.tz_convert(NY)
        day = pd.Timestamp(et.date())
        cm = self.close_mod.get(day)
        if cm is None:
            return
        mod = et.hour * 60 + et.minute
        sec = et.second
        # cm = label of the last SPX RTH bar (960 = 16:00 ET on a full day; the store's SPX 16:00 bar is 'rth'); the last ES
        # RTH bar is labelled cm-1 (15:59). Decide on the ES bar labelled cm-3 (visible at (cm-2):01) -> fill at cm-1.
        if not (mod == cm - 2 and sec >= 1):
            return
        c = self._active(day)
        if c is None or c.last_hedge_day == day:
            return
        c.last_hedge_day = day
        if day < c.E:
            return
        self.log["hedge_days"] += 1
        hl = [(inst, cp, K) for inst, q, kind, hedged, cp, K in c.legs if hedged and ctx.position(inst) != 0]
        if self.next_session.get(day) == c.T or day >= c.T:
            target = 0
        elif not hl:
            target = 0
        else:
            spx = ctx.as_of("SPX", ["close"], table="bars_1m", lookback=LOOKBACK)
            spx_et = pd.to_datetime(spx["event_time"], utc=True).dt.tz_convert(NY)
            S = float(spx["close"].iloc[-1])
            spx_day = pd.Series(spx["close"].astype(float).to_numpy(), index=spx_et.dt.tz_localize(None).dt.normalize()).groupby(level=0).last()
            insts = [h[0] for h in hl]
            rows = ctx.as_of(insts, ["close"], table="options_daily", lookback=LOOKBACK)
            rows = rows[pd.to_datetime(rows["event_time"], utc=True).dt.tz_localize(None).dt.normalize() < day]
            last = rows.groupby("instrument_id").tail(1).set_index("instrument_id")
            sig = []
            for inst, cp, K in hl:
                s = float("nan")
                if inst in last.index:
                    d = pd.Timestamp(pd.Timestamp(last.loc[inst, "event_time"]).tz_convert("UTC").date())
                    Sd = spx_day.get(d, float("nan"))
                    tau_d = tau_years(pd.Timestamp(d).tz_localize(NY).replace(hour=16).tz_convert("UTC"), c.T)
                    s = float(implied_vol(np.array([float(last.loc[inst, "close"])]), Sd, np.array([K]), tau_d, cp == "C")[0])
                if not np.isfinite(s):
                    s = c.sigma0
                    self.log["hedge_sigma0"] += 1
                sig.append(s)
            pos = np.array([ctx.position(h[0]) for h in hl], float)
            Ks = np.array([h[2] for h in hl]); calls = np.array([h[1] == "C" for h in hl])
            d = bs_delta(S, Ks, tau_years(now, c.T), np.array(sig), calls)
            target = -int(round(2.0 * float(np.sum(pos * d))))
        held = ctx.position(ES)
        if abs(target - held) >= 1:
            ctx.submit(Order(ES, BUY if target > held else SELL, abs(target - held), tag="hedge"))
            self.log["es_orders"] += 1

    def _active(self, day: pd.Timestamp):
        for c in self.cycles:
            if c.E <= day < c.T:
                return c
        return None


def make_config(cycles: list[Cycle], start: str, end: str) -> dict:
    insts = [ES]
    seen = set()
    for c in cycles:
        for inst, *_ in c.legs:
            if inst not in seen:
                seen.add(inst)
                insts.append({"name": inst, "table": "options_daily", "bar_seconds": 86400, "quotes": "options_quotes_marks"})
    return {
        "instruments": insts, "start": start, "end": end, "table": "bars_1m", "bar_seconds": 60,
        "costs": {"path": "configs/costs.yaml", "version": "costs-1.2.0"}, "frictionless": False,
        "fill": {"model": "next_open", "impact": "sqrt_Y1", "on_cap": "reject", "latency_bars": 1, "max_wait_bars": 60},
        "risk": {"max_abs_position": {"default": 1000}, "max_order_qty": 1000}, "initial_cash": 1.0e8,
        "strategy_phases": ["rth"], "tradable_phases": ["rth"], "history_days": 40,
        "store_root": STORE_ROOT,
    }


def run_book(cycles, sessions, close_mod, start, end, hedge=True, seed=0):
    strat = QuoteBook(cycles, sessions, close_mod, hedge)
    cfg = make_config(cycles, start, end)
    t0 = time.time()
    res = run(strat, SNAPSHOT, cfg, seed)
    wall = time.time() - t0
    return res, strat, cfg, wall, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6


# ------------------------------------------------------------------------------------------------------------ lines
def ny_date(ts) -> pd.Series:
    return pd.to_datetime(ts, utc=True).dt.tz_convert(NY).dt.tz_localize(None).dt.normalize()


def decompose(res, kinds: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Daily P&L by component and daily costs by component. Option components = their settlement VM (daily cbbo /
    trade-close marks and the expiry payoff) minus their cash costs, by New York date; the ES component = pnl_daily minus
    the option components (an ES closing fill or roll leg realises VM without a settlement row, so ES is the residual).
    kinds: option instrument -> component name."""
    s = res.settlements.copy()
    s["date"] = ny_date(s["ts"]); s["comp"] = s["instrument"].map(kinds).fillna("other")
    f = res.fills.copy()
    f["date"] = ny_date(f["ts"]); f["comp"] = f["instrument"].map(kinds).fillna("other")
    vm = s.groupby(["date", "comp"])["variation_margin"].sum().unstack(fill_value=0.0)
    cash = (f["fees"] + f["cost_as_cash"]).groupby([f["date"], f["comp"]]).sum().unstack(fill_value=0.0)
    cost = (f["half_spread"] + f["impact"] + f["fees"]).groupby([f["date"], f["comp"]]).sum().unstack(fill_value=0.0)
    pnl = res.pnl_daily.copy()
    pi = pd.to_datetime(pnl.index)
    pnl.index = (pi.tz_localize(None) if pi.tz is not None else pi).normalize()   # labels are New York dates stamped 00:00 UTC
    idx = vm.index.union(cash.index).union(pnl.index)
    net = vm.reindex(idx, fill_value=0.0).sub(cash.reindex(idx, fill_value=0.0), fill_value=0.0).fillna(0.0)
    net = net.drop(columns=[c for c in ("other", "es") if c in net.columns])
    net["es"] = pnl.reindex(idx, fill_value=0.0) - net.sum(axis=1)
    return net, cost.reindex(idx, fill_value=0.0).fillna(0.0)


def _g(res, k):
    return res[k] if isinstance(res, dict) else getattr(res, k)


def b12_check(res, st) -> dict:
    """The judge's b12 rule re-checked against the store: every cbbo fill = the open-sample bid (sell) / ask (buy) of its
    date; every cbbo settlement = the close-sample mid (ask/2 if bid 0); no cbbo sell at bid 0."""
    F, S = _g(res, "fills"), _g(res, "settlements")
    f = F[F["quote_source"] == "cbbo"].copy()
    s = S[S["mark_source"] == "cbbo"].copy()
    insts = sorted(set(f["instrument"]) | set(s["instrument"]))
    q = st.as_of(pd.Timestamp("2025-06-30T23:59:59Z"), insts, ["bid", "ask", "sample"], table="options_quotes_marks")
    q["date"] = ny_date(q["event_time"])
    qo = q[q["sample"] == "open"].set_index(["instrument_id", "date"])
    qc = q[q["sample"] == "close"].set_index(["instrument_id", "date"])
    f["date"] = ny_date(f["ts"])
    side = f["side"].map({"buy": 1, "sell": -1})
    key = list(zip(f["instrument"], f["date"]))
    bid = qo["bid"].reindex(key).to_numpy(); ask = qo["ask"].reindex(key).to_numpy()
    ref = np.where(side.to_numpy() > 0, ask, bid)
    bad_fill = int(np.sum(~np.isclose(f["price"].to_numpy(), ref, atol=1e-9, rtol=0)))
    sell_bid0 = int(np.sum((side.to_numpy() < 0) & (bid <= 0)))
    s["date"] = ny_date(s["ts"])
    k2 = list(zip(s["instrument"], s["date"]))
    cb = qc["bid"].reindex(k2).to_numpy(); ca = qc["ask"].reindex(k2).to_numpy()
    mid = np.where(cb > 0, 0.5 * (cb + ca), 0.5 * ca)
    bad_mark = int(np.sum(~np.isclose(s["settle_price"].to_numpy(), mid, atol=1e-9, rtol=0)))
    return {"cbbo_fills": len(f), "bad_fill": bad_fill, "sell_at_bid0": sell_bid0, "cbbo_marks": len(s), "bad_mark": bad_mark}


def carried_share(res, cycles: list[Cycle], sessions: pd.DatetimeIndex) -> dict:
    """carried leg-days: sessions in [E_k, T_k) on which a held leg got no settlement row (no cbbo mid, no trade close)."""
    s = _g(res, "settlements"); F = _g(res, "fills")
    sd = set(zip(s["instrument"], ny_date(s["ts"])))
    held = F[F["liquidity"] != "expiry"].groupby("instrument")["qty"].count()
    out: dict = {}
    for c in cycles:
        days = sessions[(sessions >= c.E) & (sessions < c.T)]
        for inst, q, kind, hedged, cp, K in c.legs:
            if inst not in held.index:
                continue
            n = len(days); m = sum((inst, d) not in sd for d in days)
            a = out.setdefault(kind, [0, 0]); a[0] += m; a[1] += n
    return {k: (v[0], v[1], v[0] / max(1, v[1])) for k, v in out.items()}
