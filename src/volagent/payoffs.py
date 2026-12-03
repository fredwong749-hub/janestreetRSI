"""Mark-free option payoffs from the 16:00 EOD quotes (``options_eod``), computed for the SHORT side of 1 lot.

For decision row i (session D) the trade is entered at the NEXT session E's snapshot (D's features are visible only
after D's snapshot, data.py). Each payoff returns, per decision row: ``gross`` = USD P&L of the SHORT position at
mids (0x costs, no fees), ``cost`` = USD cost at 1x costs-1.4.0, ``valid``. A position q in {-1, 0, +1} (+1 = short)
earns ``q * gross - |q| * m * cost`` at cost multiple m: buying at the ask and selling at the bid are symmetric
around the mid, and a long trade's mid P&L is exactly -gross.

Cost model (configs/costs.yaml ``costs-1.4.0``, SPXO ``quote_fill`` rule with quote_half_spread_mult 1): every
option leg fills at the quoted bid (sell) / ask (buy), i.e. half the quoted spread x 100 per contract per side, plus
``fees_per_contract_per_side`` (exchange + clearing + broker); cash settlement costs nothing. The sqrt / Almgren
impact terms are NOT computable on EOD chains (no reliable volume / ADV: store.md INFRA-A-000014), so they are absent
- say so in every table. The P1 delta hedge trades ES at the rth_close half spread + ES fees per contract side,
fractional contracts (1 SPX delta-unit x 100 = 2 ES contracts); ES-SPX basis ignored.

Quotes: both sides must be quoted (0 < bid <= ask) on every leg at entry (and at exit for P1), else the row is
``valid = False`` (no trade, counted). ``close`` (vendor LAST), ``volume`` and ``open_interest`` are never used.

* **P1** SPX-root (AM monthly) ATM straddle, the expiry with the smallest DTE >= 35 calendar days at E, strike =
  listed strike nearest the parity forward with both legs two-sided; held ``P1_HOLD`` = 22 sessions (exit at the
  22nd session's snapshot, or the last session before expiry), delta-hedged at every snapshot with the vendor delta
  (Black delta from the leg's IV when the vendor delta is a placeholder; carried when neither exists).
  Helpers adapted from docs/knowledge/F3/scripts/f3_000011_calendar.py (straddle legs at the forward strike, close
  hedge) and f3_000005_vrp.py (cycle accounting).
* **P2** SPXW weekly ATM straddle to the Friday PM settlement: the first SPXW expiry in (E, E + 7 days] that is a
  Friday (or a Thursday before a Friday closure), strike nearest the forward; unhedged; settles at the SPX close of
  the expiry session (bars_1m last RTH close). Pre-2016 monthly weeks have no Friday SPXW -> no trade.
  Helper adapted from f3_000013_lastday.py (SPXW expiry sets, settlement at the SPX close).
* **P4** (added on the coordinator's instruction from research/2026-11-15-vol-models/MODEL-MAP.md section 2.0):
  short a model-free variance strip on the P2 expiry: every OTM strike quoted two-sided at E (puts K < F, calls
  K >= F, inside the chain read band K/S in [0.88, 1.08] - a TRUNCATED strip, the far wing beyond 0.88 S is not in
  the panel), weights proportional to dK / K^2 (Cboe VIX weights), scaled to ``P4_LOTS`` = 2 contracts in total
  (fractional per strike); held to the PM settlement (SPX close), delta-hedged at every snapshot like P1 (vendor
  delta, carried when missing). MODEL-MAP's K0 gate (gross at bids, NW t >= 2 on 2011-23 AND post-2016) is
  reported as the 1x short line with the era rows of ``baseline_lines``.
* **P3** 25-delta put spread on the SPX-root monthly with the smallest DTE >= 21: short the put whose vendor delta is
  nearest -0.25, long the put nearest -0.10 (strike below), both within 0.05 delta of target; held to the AM
  settlement (``SPX.SET``). Killed relatives: F3-000005 (25-delta strangle), F3-000006 (wing strip).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from src.volagent import surface

P1_HOLD, P1_MIN_DTE = 22, 35
P2_MAX_DTE = 7
P3_MIN_DTE, P3_SHORT_D, P3_LONG_D, P3_TOL = 21, -0.25, -0.10, 0.05
HOLD = {"P1": P1_HOLD, "P2": 5, "P3": 22, "P4": 5}   # sessions per block for the Sharpe of overlapping daily entries
PAYOFFS = ("P1", "P2", "P3", "P4")
P4_LOTS = 2.0                                        # total contracts across the strip (fractional per strike)
DESCR = {"P1": "SPX-root ATM straddle, 22-session hold, daily delta hedge",
         "P2": "SPXW weekly ATM straddle to the Friday PM settlement, unhedged",
         "P3": "SPX-root 25d/10d put spread to the AM settlement, unhedged",
         "P4": "SPXW weekly model-free variance strip (OTM, 1/K^2 weights) to the PM settlement, daily delta hedge"}
COSTS_PATH = Path(__file__).resolve().parents[2] / "configs" / "costs.yaml"


@dataclass(frozen=True)
class CostParams:
    version: str
    opt_fee_side: float          # USD per option contract per side
    opt_mult: float
    es_side: float               # USD per ES contract per side (half spread rth_close + fees)
    es_mult: float


def cost_params(path: Path = COSTS_PATH) -> CostParams:
    c = yaml.safe_load(path.read_text())
    o = c["instruments"]["SPXO"]
    e = c["instruments"]["ES"]
    fee = sum(float(v["value"]) for v in o["fees_per_contract_per_side"].values())
    es_fee = sum(float(v["value"]) for v in e["fees_per_contract_per_side"].values())
    es_half = float(e["half_spread_ticks"]["rth_close"]["value"]) * float(e["tick_size"]) * float(e["multiplier"])
    return CostParams(str(c["version"]), fee, float(o["multiplier"]), es_half + es_fee, float(e["multiplier"]))


class Chain:
    """Per-date access to the chain panel (sorted by date, root, exp, cp, K)."""

    def __init__(self, chain: pd.DataFrame) -> None:
        c = chain.sort_values(["date", "root", "exp", "cp", "K"], kind="stable").reset_index(drop=True)
        self.df = c
        self.day = c["date"].to_numpy().astype("datetime64[D]")
        self.root = c["root"].to_numpy()
        self.exp = c["exp"].to_numpy().astype("datetime64[D]")
        self.cp = c["cp"].to_numpy()
        self.K = c["K"].to_numpy(float)
        self.bid = c["bid"].to_numpy(float)
        self.ask = c["ask"].to_numpy(float)
        self.und = c["und"].to_numpy(float)
        self.delta = c["delta"].to_numpy(float)
        self.iv = c["iv"].to_numpy(float)
        u, first = np.unique(self.day, return_index=True)
        self.bounds = {d: (int(a), int(b)) for d, a, b in zip(u, first, np.r_[first[1:], len(c)])}

    def rows(self, d: np.datetime64) -> tuple[int, int] | None:
        return self.bounds.get(np.datetime64(d, "D"))

    def slice_df(self, d: np.datetime64) -> pd.DataFrame:
        b = self.rows(d)
        return self.df.iloc[0:0] if b is None else self.df.iloc[b[0]:b[1]]

    def find(self, d: np.datetime64, root: int, exp: np.datetime64, cp: int, K: float) -> int:
        b = self.rows(d)
        if b is None:
            return -1
        a, z = b
        m = np.flatnonzero((self.root[a:z] == root) & (self.exp[a:z] == exp) & (self.cp[a:z] == cp) & (self.K[a:z] == K))
        return int(a + m[0]) if len(m) else -1

    def spot(self, d: np.datetime64) -> float:
        b = self.rows(d)
        return float(np.nanmedian(self.und[b[0]:b[1]])) if b else float("nan")

    def two_sided(self, i: int) -> bool:
        return i >= 0 and self.bid[i] > 0 and self.ask[i] >= self.bid[i]

    def mid(self, i: int) -> float:
        return 0.5 * (self.bid[i] + self.ask[i])

    def half(self, i: int) -> float:
        return 0.5 * (self.ask[i] - self.bid[i])


def _atm_pair(ch: Chain, d: np.datetime64, root: int, exp: np.datetime64) -> tuple[int, int, float] | None:
    """(call row, put row, K) of the listed strike nearest the parity forward with both legs two-sided."""
    b = ch.rows(d)
    if b is None:
        return None
    a, z = b
    m = (ch.root[a:z] == root) & (ch.exp[a:z] == exp)
    idx = a + np.flatnonzero(m)
    if len(idx) == 0:
        return None
    calls = {ch.K[i]: i for i in idx if ch.cp[i] == 0}
    puts = {ch.K[i]: i for i in idx if ch.cp[i] == 1}
    Ks = np.array(sorted(set(calls) & set(puts)))
    if len(Ks) == 0:
        return None
    cm = np.array([ch.mid(calls[k]) if ch.two_sided(calls[k]) else np.nan for k in Ks])
    pm = np.array([ch.mid(puts[k]) if ch.two_sided(puts[k]) else np.nan for k in Ks])
    S = ch.spot(d)
    F, _ = surface.parity_forward(Ks, cm, pm, S)
    ref = F if np.isfinite(F) else S
    ok = np.isfinite(cm) & np.isfinite(pm)
    if not ok.any() or not np.isfinite(ref):
        return None
    k = Ks[ok][np.argmin(np.abs(Ks[ok] - ref))]
    return calls[k], puts[k], float(k)


def _hedge_delta(ch: Chain, i: int, d: np.datetime64, root: int, S: float) -> float:
    dv = ch.delta[i]
    if np.isfinite(dv) and abs(dv) < 0.999:
        return float(dv)
    iv = ch.iv[i]
    if np.isfinite(iv) and iv > 0:
        dte = float((ch.exp[i] - np.datetime64(d, "D")).astype(int))
        return surface.bs_delta(S, ch.K[i], surface.tau_years(dte, root), float(iv), ch.cp[i] == 0)
    return float("nan")


def _empty(n: int) -> dict[str, np.ndarray]:
    return {"gross": np.full(n, np.nan), "cost": np.full(n, np.nan), "valid": np.zeros(n, bool),
            "exp": np.full(n, np.datetime64("NaT", "D"), "datetime64[D]"), "K": np.full(n, np.nan)}


def p1_straddle(ch: Chain, dates: np.ndarray, close: np.ndarray, cp_: CostParams) -> pd.DataFrame:
    n = len(dates)
    out = _empty(n)
    out["exit"] = np.full(n, np.datetime64("NaT", "D"), "datetime64[D]")
    days = dates.astype("datetime64[D]")
    for i in range(n - 1):
        E = days[i + 1]
        b = ch.rows(E)
        if b is None:
            continue
        a, z = b
        exps = np.unique(ch.exp[a:z][ch.root[a:z] == 0])
        cand = exps[(exps - E).astype(int) >= P1_MIN_DTE]
        if len(cand) == 0:
            continue
        exp = cand[0]
        pair = _atm_pair(ch, E, 0, exp)
        if pair is None:
            continue
        ic, ip, K = pair
        last = min(i + 1 + P1_HOLD, n - 1)
        path = [j for j in range(i + 1, last + 1) if days[j] < exp]
        if len(path) < 2:
            continue
        X = days[path[-1]]
        jc, jp = ch.find(X, 0, exp, 0, K), ch.find(X, 0, exp, 1, K)
        if not (ch.two_sided(jc) and ch.two_sided(jp)):
            continue
        hedge_pnl, h_prev, traded, S_prev = 0.0, 0.0, 0.0, float("nan")
        for j in path:
            d = days[j]
            S = ch.spot(d)
            if not np.isfinite(S):
                S = float(close[j])
            if np.isfinite(S_prev):
                hedge_pnl += h_prev * (S - S_prev) * cp_.opt_mult
            if j == path[-1]:
                traded += abs(h_prev)                      # unwind at the exit snapshot
                break
            kc, kp = ch.find(d, 0, exp, 0, K), ch.find(d, 0, exp, 1, K)
            dc = _hedge_delta(ch, kc, d, 0, S) if kc >= 0 else float("nan")
            dp = _hedge_delta(ch, kp, d, 0, S) if kp >= 0 else float("nan")
            h = dc + dp if np.isfinite(dc) and np.isfinite(dp) else h_prev
            traded += abs(h - h_prev)
            h_prev, S_prev = h, S
        # short straddle: receive the entry mid, pay the exit mid; hedge holds +delta_straddle x 100 SPX units
        gross = cp_.opt_mult * ((ch.mid(ic) + ch.mid(ip)) - (ch.mid(jc) + ch.mid(jp))) + hedge_pnl
        es_contracts = traded * cp_.opt_mult / cp_.es_mult
        cost = (cp_.opt_mult * (ch.half(ic) + ch.half(ip) + ch.half(jc) + ch.half(jp)) + 4 * cp_.opt_fee_side
                + es_contracts * cp_.es_side)
        out["gross"][i], out["cost"][i], out["valid"][i] = gross, cost, True
        out["exp"][i], out["K"][i], out["exit"][i] = exp, K, X
    return pd.DataFrame(out, index=pd.DatetimeIndex(dates))


def _is_friday_expiry(e: np.datetime64, sessions: set) -> bool:
    wd = pd.Timestamp(e).day_of_week
    if wd == 4:
        return True
    return wd == 3 and (e + np.timedelta64(1, "D")) not in sessions


def p2_weekly(ch: Chain, dates: np.ndarray, close: np.ndarray, cp_: CostParams) -> pd.DataFrame:
    n = len(dates)
    out = _empty(n)
    days = dates.astype("datetime64[D]")
    sess = set(days.tolist())
    sess_np = set(days)
    close_by = dict(zip(days, close))
    for i in range(n - 1):
        E = days[i + 1]
        b = ch.rows(E)
        if b is None:
            continue
        a, z = b
        exps = np.unique(ch.exp[a:z][ch.root[a:z] == 1])
        dte = (exps - E).astype(int)
        cand = [e for e, k in zip(exps, dte) if 1 <= k <= P2_MAX_DTE and _is_friday_expiry(e, sess_np)]
        if not cand:
            continue
        exp = cand[0]
        if exp not in sess_np and pd.Timestamp(exp).date() not in sess:
            continue
        pair = _atm_pair(ch, E, 1, exp)
        ST = close_by.get(exp, np.nan)
        if pair is None or not np.isfinite(ST):
            continue
        ic, ip, K = pair
        gross = cp_.opt_mult * ((ch.mid(ic) + ch.mid(ip)) - abs(ST - K))
        cost = cp_.opt_mult * (ch.half(ic) + ch.half(ip)) + 2 * cp_.opt_fee_side
        out["gross"][i], out["cost"][i], out["valid"][i], out["exp"][i], out["K"][i] = gross, cost, True, exp, K
    return pd.DataFrame(out, index=pd.DatetimeIndex(dates))


def p3_putspread(ch: Chain, dates: np.ndarray, settle: pd.Series, cp_: CostParams) -> pd.DataFrame:
    n = len(dates)
    out = _empty(n)
    out["K2"] = np.full(n, np.nan)
    days = dates.astype("datetime64[D]")
    set_by = {np.datetime64(k, "D"): float(v) for k, v in settle.items()}
    for i in range(n - 1):
        E = days[i + 1]
        b = ch.rows(E)
        if b is None:
            continue
        a, z = b
        r = np.arange(a, z)
        m0 = ch.root[r] == 0
        exps = np.unique(ch.exp[r][m0])
        cand = exps[(exps - E).astype(int) >= P3_MIN_DTE]
        if len(cand) == 0:
            continue
        exp = cand[0]
        ST = set_by.get(exp, np.nan)
        if not np.isfinite(ST):
            continue
        sel = r[m0 & (ch.exp[r] == exp) & (ch.cp[r] == 1)]
        sel = np.array([j for j in sel if ch.two_sided(j) and np.isfinite(ch.delta[j]) and abs(ch.delta[j]) < 0.999])
        if len(sel) < 2:
            continue
        dl = ch.delta[sel]
        j1 = sel[np.argmin(np.abs(dl - P3_SHORT_D))]
        lower = sel[ch.K[sel] < ch.K[j1]]
        if len(lower) == 0 or abs(ch.delta[j1] - P3_SHORT_D) > P3_TOL:
            continue
        j2 = lower[np.argmin(np.abs(ch.delta[lower] - P3_LONG_D))]
        if abs(ch.delta[j2] - P3_LONG_D) > P3_TOL:
            continue
        K1, K2 = ch.K[j1], ch.K[j2]
        pay = max(K1 - ST, 0.0) - max(K2 - ST, 0.0)
        gross = cp_.opt_mult * ((ch.mid(j1) - ch.mid(j2)) - pay)
        cost = cp_.opt_mult * (ch.half(j1) + ch.half(j2)) + 2 * cp_.opt_fee_side
        out["gross"][i], out["cost"][i], out["valid"][i], out["exp"][i], out["K"][i], out["K2"][i] = gross, cost, True, exp, K1, K2
    return pd.DataFrame(out, index=pd.DatetimeIndex(dates))


def p4_strip(ch: Chain, dates: np.ndarray, close: np.ndarray, cp_: CostParams) -> pd.DataFrame:
    n = len(dates)
    out = _empty(n)
    out["n_strikes"] = np.zeros(n)
    days = dates.astype("datetime64[D]")
    sess_np = set(days)
    close_by = dict(zip(days, close))
    row_of = {d: j for j, d in enumerate(days)}
    for i in range(n - 1):
        E = days[i + 1]
        b = ch.rows(E)
        if b is None:
            continue
        a, z = b
        exps = np.unique(ch.exp[a:z][ch.root[a:z] == 1])
        dte = (exps - E).astype(int)
        cand = [e for e, k in zip(exps, dte) if 1 <= k <= P2_MAX_DTE and _is_friday_expiry(e, sess_np)]
        if not cand or cand[0] not in row_of:
            continue
        exp = cand[0]
        ST = close_by.get(exp, np.nan)
        pair = _atm_pair(ch, E, 1, exp)
        if pair is None or not np.isfinite(ST):
            continue
        r = np.arange(a, z)
        m = (ch.root[r] == 1) & (ch.exp[r] == exp)
        rr = r[m]
        # forward from the ATM pair's parity fit (K of the pair is the strike nearest F)
        F = pair[2]
        legs = [j for j in rr if ch.two_sided(j) and ((ch.cp[j] == 1 and ch.K[j] < F) or (ch.cp[j] == 0 and ch.K[j] >= F))]
        if len(legs) < 4:
            continue
        legs = sorted(legs, key=lambda j: ch.K[j])
        K = np.array([ch.K[j] for j in legs])
        dK = np.gradient(K) if len(K) > 1 else np.ones(1)
        w = dK / K**2
        lots = P4_LOTS * w / w.sum()
        prem = sum(l * ch.mid(j) for l, j in zip(lots, legs))
        pay = sum(l * (max(ST - ch.K[j], 0.0) if ch.cp[j] == 0 else max(ch.K[j] - ST, 0.0)) for l, j in zip(lots, legs))
        half = sum(l * ch.half(j) for l, j in zip(lots, legs))
        path = [jj for jj in range(i + 1, row_of[exp] + 1)]
        hedge_pnl, h_prev, traded, S_prev = 0.0, 0.0, 0.0, float("nan")
        for jj in path:
            d = days[jj]
            S = float(close[jj]) if jj == path[-1] else ch.spot(d)
            if not np.isfinite(S):
                S = float(close[jj])
            if np.isfinite(S_prev):
                hedge_pnl += h_prev * (S - S_prev) * cp_.opt_mult
            if jj == path[-1]:
                traded += abs(h_prev)
                break
            h = 0.0
            ok = True
            for l, j in zip(lots, legs):
                k = ch.find(d, 1, exp, int(ch.cp[j]), float(ch.K[j])) if d != E else j
                dv = _hedge_delta(ch, k, d, 1, S) if k >= 0 else float("nan")
                if not np.isfinite(dv):
                    ok = False
                    break
                h += l * dv
            h = h if ok else h_prev
            traded += abs(h - h_prev)
            h_prev, S_prev = h, S
        gross = cp_.opt_mult * (prem - pay) + hedge_pnl
        cost = cp_.opt_mult * half + float(lots.sum()) * cp_.opt_fee_side + traded * cp_.opt_mult / cp_.es_mult * cp_.es_side
        out["gross"][i], out["cost"][i], out["valid"][i], out["exp"][i], out["K"][i] = gross, cost, True, exp, F
        out["n_strikes"][i] = len(legs)
    return pd.DataFrame(out, index=pd.DatetimeIndex(dates))


def compute_all(chain: pd.DataFrame, base: pd.DataFrame, settle: pd.Series, cp_: CostParams | None = None) -> dict[str, pd.DataFrame]:
    cp_ = cp_ or cost_params()
    ch = Chain(chain)
    dates = base.index.to_numpy()
    close = base["close"].to_numpy(float)
    return {"P1": p1_straddle(ch, dates, close, cp_), "P2": p2_weekly(ch, dates, close, cp_),
            "P3": p3_putspread(ch, dates, settle, cp_), "P4": p4_strip(ch, dates, close, cp_)}


def baseline_lines(pay: pd.DataFrame, hold: int, mults=(0.0, 1.0, 2.0)) -> dict:
    """Unconditional always-short / always-long lines: per side and cost multiple, annualised block Sharpe, mean
    USD per trade, NW t of the per-block sums, hit rate, n_trades."""
    from src.volagent.stats import block_sharpe, nw_t

    v = pay[pay["valid"]]
    out: dict = {"n_trades": int(len(v))}
    for side, q in (("short", 1.0), ("long", -1.0)):
        for m in mults:
            pnl = (q * pay["gross"] - m * pay["cost"]).where(pay["valid"], 0.0).fillna(0.0)
            tr = q * v["gross"] - m * v["cost"]
            sr, blocks = block_sharpe(pnl.to_numpy(), hold)
            out[f"{side}_{m:g}x"] = {"sr": sr, "mean_usd": float(tr.mean()) if len(tr) else float("nan"),
                                     "nw_t": nw_t(blocks), "hit": float((tr > 0).mean()) if len(tr) else float("nan")}
    out["eras"] = era_lines(pay, hold)
    return out


ERAS = {"2011-2023": ("2011-01-01", "2023-12-31"), "post-2016": ("2016-01-01", "2023-12-31"),
        "2020": ("2020-01-01", "2020-12-31"), "2022": ("2022-01-01", "2022-12-31")}


def era_lines(pay: pd.DataFrame, hold: int) -> dict:
    """Always-short gross at 0x (mids) and net at 1x (sold at bids / bought at asks + fees) per era: SR, NW t."""
    from src.volagent.stats import block_sharpe, nw_t

    out = {}
    for name, (a, b) in ERAS.items():
        p = pay[(pay.index >= a) & (pay.index <= b)]
        row = {"n_trades": int(p["valid"].sum())}
        for m in (0.0, 1.0):
            pnl = (p["gross"] - m * p["cost"]).where(p["valid"], 0.0).fillna(0.0).to_numpy()
            sr, bl = block_sharpe(pnl, hold)
            row[f"short_{m:g}x_sr"], row[f"short_{m:g}x_nw_t"] = sr, nw_t(bl)
        out[name] = row
    return out
