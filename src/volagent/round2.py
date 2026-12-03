"""Round 2 of the volatility agent (VOL-ML-002, EXPLORATION): the P1 object with an exit switch H and a rehedge switch R.

Run::

    uv run python -m src.volagent.cache          # once: base inputs via Store.as_of
    uv run python -m src.volagent.round2 --configs src/volagent/configs_round2.yaml \\
        --out research/2026-11-16-vol-round2/run/

Spec: research/2026-11-16-vol-round2/README.md (Grid A, section 3.1). The model is FIXED (the round-1 always-short
rule, q = +1 on every valid row; no fit). What is sold is FIXED and identical to ``payoffs.p1_straddle``: SPX-root
monthly with the smallest DTE >= 35 calendar days at E, 1 lot of the ATM straddle at the listed strike nearest the
parity forward (both legs two-sided), sold at the E 16:00 bid, vendor delta with the Black fallback. Only two
switches differ (docs/architecture/09: one variable per round):

* H (exit): ``H22`` buys both legs back at the ask at the 22nd session snapshot after E (or the last session before
  expiry), exactly as P1. ``EXP`` holds to ``SPX.SET``: no option exit trade and no exit fee (cash settlement costs
  nothing), and the ES hedge is flattened at the 16:00 snapshot of the last session before the SET date (the SPX-root
  last trading day, R-Costs-010). The night from that close to the SOQ is unhedged by construction.
* R (rehedge): ``D`` rehedges to the straddle delta at every snapshot, exactly as P1. ``W`` rehedges at every 5th
  session snapshot counted from entry (k = 0, 5, 10, ... sessions after E). ``B`` checks at every snapshot and, when
  |h - delta| > 0.10 per straddle, trades h to the band edge delta +/- 0.10. Every rule also unwinds at the exit.

Costs are unchanged from round 1 (configs/costs.yaml costs-1.4.0): option legs fill at the quoted bid / ask (half the
quoted spread x 100 per contract per side) plus the per-side fees; ES trades the rth_close half spread + ES fees,
fractional contracts. No impact term: EOD chains carry no reliable volume (INFRA-A-000014).

Order of operations (each step before the next):

1. read the configs file; refuse > ``max_configs`` (6), an H / R outside the axes, duplicates, and a run that would
   push the distinct configurations in ``<out>/variant_log.jsonl`` above the cap;
2. compute EXP's block length (median hold in sessions) from the session calendar and the listed expiries only;
3. write ``manifest.json`` (status ``pre-run``) and append every configuration to ``variant_log.jsonl``;
4. build the per-entry paths once (strike, quotes, deltas, spot at every snapshot to the SET);
5. evaluate G1 and check it against round-1 P1 to the cent (and row by row against ``payoffs.p1_straddle``); any
   mismatch stops the run (status ``stopped: G1 mismatch``) before any other cell exists;
6. evaluate G2..G6, the statistics, the descriptive tables, and write ``heatmap.json``, ``trades.parquet``,
   ``summary.md`` (all deterministic: no timestamps) and the final ``manifest.json`` (wall, RSS).

Data: only the ``var/volagent/`` artefacts built by ``src/volagent/cache.py`` from ``Store.as_of``; nothing after
2025-06-30 (the chain ends 2023-12-29).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from src.backtest.stats.cpcv import assemble_paths, cpcv_splits, group_bounds
from src.backtest.stats.dsr import dsr, sample_moments
from src.backtest.stats.minbtl import max_trials_for_length, min_backtest_length_years
from src.backtest.stats.pbo import cscv_pbo
from src.volagent import payoffs as PY
from src.volagent import surface
from src.volagent.grid import code_sha, peak_rss_gb, src_tree_sha, write_json
from src.volagent.stats import block_sharpe, blocks, nw_t

REPO = Path(__file__).resolve().parents[2]
ROUND1_HEATMAP = REPO / "research" / "2026-11-15-vol-agent" / "heatmap.json"
LABEL = ("EXPLORATION - VOL-ML-002 round 2 is not a scored trial and holds no ledger slot. Fixed always-short rule (no "
         "fit) on an EOD stand-in (mark-free, no impact term); every PnL is UNVALIDATED (CLAUDE.md rule 6). Sole "
         "legitimate use: choosing ONE spec to pre-register later, with n_configs = all 6 configurations listed here "
         "(cumulative family count 70).")
H_VALUES, R_VALUES = ("H22", "EXP"), ("D", "W", "B")
MAX_CONFIGS = 6
BAND, WEEK = 0.10, 5
SPLIT_TAU = 11                     # EXP gross split: hold to tau = 11 sessions before the last session vs the rest
INT_LOTS = 10                      # integer-ES diagnostic book size (straddles)
ERAS = {"whole": (None, None), "2011-2023": ("2011-01-01", "2023-12-31"), "post-2016": ("2016-01-01", "2023-12-31"),
        "2020-2023": ("2020-01-01", "2023-12-31"), "2022-2023": ("2022-01-01", "2023-12-31")}
PREMIUM_ERAS = {"2020-2023": ("2020-01-01", "2023-12-31"), "2022-2023": ("2022-01-01", "2023-12-31"),
                "whole (info)": (None, None)}
SURFACE_ERAS = {"2010-2015": ("2010-01-01", "2015-12-31"), "2016-2019": ("2016-01-01", "2019-12-31"),
                "2020-2023": ("2020-01-01", "2023-12-31")}
DELTA_BUCKETS = ((0.10, 0.05, 0.175), (0.25, 0.175, 0.325), (0.40, 0.325, 0.45), (0.50, 0.45, 0.55))
DTE_BUCKETS = (("7-20", 7, 20), ("21-34", 21, 34), ("35-63", 35, 63), ("64-120", 64, 120))
COMPONENTS = ("gross", "pnl_option_leg", "pnl_hedge_leg", "cost", "cost_opt_entry", "cost_opt_exit", "cost_fees",
              "cost_es")


class RunRefused(ValueError):
    """The configs file or the study's variant log would break the configuration cap or the axes."""


class G1Mismatch(RuntimeError):
    """G1 does not reproduce round-1 P1: a bug, not a result. The run stops."""


# ------------------------------------------------------------------------------------------- configs / manifest
def config_hash(c: dict) -> str:
    key = {"object": "P1", "H": c["H"], "R": c["R"], "band": BAND, "weekly_period": WEEK}
    return hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16]


def load_configs(path: str | Path) -> dict:
    cfg = yaml.safe_load(Path(path).read_text())
    cap = int(cfg.get("max_configs", MAX_CONFIGS))
    if cap > MAX_CONFIGS:
        raise RunRefused(f"max_configs {cap} > {MAX_CONFIGS}: Grid A is 6 configurations")
    confs = cfg.get("configs") or []
    if len(confs) > cap:
        raise RunRefused(f"{len(confs)} configurations listed > cap {cap}: refusing to run anything")
    ids = [c.get("id") for c in confs]
    if len(set(ids)) != len(ids):
        raise RunRefused("duplicate configuration ids")
    for c in confs:
        if c.get("H") not in H_VALUES or c.get("R") not in R_VALUES:
            raise RunRefused(f"configuration {c.get('id')}: H {c.get('H')} / R {c.get('R')} outside {H_VALUES} x {R_VALUES}")
    if len({(c["H"], c["R"]) for c in confs}) != len(confs):
        raise RunRefused("duplicate (H, R) pairs")
    if float(cfg.get("band_width", BAND)) != BAND or int(cfg.get("weekly_period", WEEK)) != WEEK:
        raise RunRefused("band width / weekly phase differ from the pre-committed 0.10 / 5")
    cfg["max_configs"] = cap
    return cfg


def read_variant_log(out: Path) -> list[dict]:
    p = out / "variant_log.jsonl"
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text().splitlines() if line.strip()]


def check_study_cap(cfg: dict, out: Path) -> list[str]:
    seen = {r["config_hash"] for r in read_variant_log(out)}
    union = sorted(seen | {config_hash(c) for c in cfg["configs"]})
    if len(union) > cfg["max_configs"]:
        raise RunRefused(f"this run would bring round 2 to {len(union)} distinct configurations (> {cfg['max_configs']}; "
                         f"{len(seen)} already in variant_log.jsonl): refusing")
    return union


def versions() -> dict:
    import pyarrow

    return {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
            "pyarrow": pyarrow.__version__, "pyyaml": yaml.__version__}


# ------------------------------------------------------------------------------------------- inputs
@dataclass
class Inputs:
    chain: PY.Chain
    days: np.ndarray                   # all base sessions (datetime64[D])
    close: np.ndarray                  # SPX 16:00 close per session
    settle: dict                       # SET date (datetime64[D]) -> SPX.SET value
    window: np.ndarray                 # bool mask over ``days``: decision rows inside the round's window
    meta: dict = field(default_factory=dict)


def load_inputs(window: tuple[str, str], var_dir: Path | None = None) -> Inputs:
    from src.volagent import cache

    d = var_dir or cache.VAR
    spx = cache.read("spx", d)
    st = cache.read("set", d)["set"]
    days = spx.index.to_numpy().astype("datetime64[D]")
    lo, hi = np.datetime64(window[0], "D"), np.datetime64(window[1], "D")
    meta = cache.base_meta(d) if (d / "base_meta.json").exists() else {}
    return Inputs(PY.Chain(cache.read("chain", d)), days, spx["close"].to_numpy(float),
                  {np.datetime64(k, "D"): float(v) for k, v in st.items()}, (days >= lo) & (days <= hi), meta)


def _pick_expiry(ch: PY.Chain, E: np.datetime64) -> np.datetime64 | None:
    b = ch.rows(E)
    if b is None:
        return None
    a, z = b
    exps = np.unique(ch.exp[a:z][ch.root[a:z] == 0])
    cand = exps[(exps - E).astype(int) >= PY.P1_MIN_DTE]
    return cand[0] if len(cand) else None


def exp_hold_calendar(inp: Inputs) -> dict:
    """EXP block length from the calendar only (listed expiries + sessions; no price is read): per window row, the
    number of sessions after E up to and including the SET date of the expiry P1 would sell."""
    holds = []
    n = len(inp.days)
    for i in np.flatnonzero(inp.window):
        if i + 1 >= n:
            continue
        exp = _pick_expiry(inp.chain, inp.days[i + 1])
        if exp is None:
            continue
        j = int(np.searchsorted(inp.days, exp))
        if j >= n:
            continue
        holds.append(j - (i + 1))
    h = np.array(holds, float)
    med = float(np.median(h))
    return {"median": med, "block": int(math.floor(med + 0.5)), "n_rows": int(len(h)), "min": int(h.min()),
            "max": int(h.max()), "rule": "sessions after E up to and including the SET date; block = median rounded half up"}


# ------------------------------------------------------------------------------------------- per-entry paths
@dataclass
class EntryPath:
    i: int                             # decision row
    exp: np.datetime64
    K: float
    ic: int
    ip: int                            # entry rows (E's chain)
    js: np.ndarray                     # session indices i+1 .. last session < exp (within the data)
    S: np.ndarray                      # spot at each snapshot (chain median underlying, else SPX close)
    dlt: np.ndarray                    # straddle delta (call + put), NaN when not computable (carried by the rule)
    mid_c: np.ndarray
    mid_p: np.ndarray                  # leg mids, NaN unless both legs two-sided that day
    half_c: np.ndarray
    half_p: np.ndarray
    complete: bool                     # js reaches the last session before exp (the data does not end first)
    set_j: int                         # session index of the SET date (first session >= exp), -1 if beyond the data
    set_val: float                     # SPX.SET of exp, NaN if absent
    vega_entry: float                  # USD per vol point per straddle (Black vega from the legs' IVs)
    iv_entry: float                    # mean of the two legs' IVs at E
    mic: float = float("nan")          # entry mids / half spreads of the rows _atm_pair chose at E
    mip: float = float("nan")
    hic: float = float("nan")
    hip: float = float("nan")


def _vega(S: float, K: float, tau: float, sig: float) -> float:
    if not (S > 0 and K > 0 and tau > 0 and sig > 0):
        return float("nan")
    d1 = (math.log(S / K) + 0.5 * sig * sig * tau) / (sig * math.sqrt(tau))
    return S * math.exp(-0.5 * d1 * d1) / math.sqrt(2 * math.pi) * math.sqrt(tau)


def build_paths(inp: Inputs, rows: np.ndarray | None = None) -> dict[int, EntryPath]:
    """One path per decision row with a valid P1 entry: the arithmetic of ``payoffs.p1_straddle`` (same strike, same
    spot fallback, same delta rule), extended past the 22nd session to the last session before expiry."""
    ch, days, close = inp.chain, inp.days, inp.close
    n = len(days)
    out: dict[int, EntryPath] = {}
    for i in (range(n - 1) if rows is None else rows):
        if i + 1 >= n:
            continue
        E = days[i + 1]
        exp = _pick_expiry(ch, E)
        if exp is None:
            continue
        pair = PY._atm_pair(ch, E, 0, exp)
        if pair is None:
            continue
        ic, ip, K = pair
        js = []
        j = i + 1
        while j < n and days[j] < exp:
            js.append(j)
            j += 1
        complete = j < n                               # days[j] >= exp exists: the path is not cut by the data end
        m = len(js)
        S, dlt = np.full(m, np.nan), np.full(m, np.nan)
        mc, mp, hc, hp = (np.full(m, np.nan) for _ in range(4))
        for k, jj in enumerate(js):
            d = days[jj]
            s = ch.spot(d)
            if not np.isfinite(s):
                s = float(close[jj])
            S[k] = s
            kc, kp = ch.find(d, 0, exp, 0, K), ch.find(d, 0, exp, 1, K)
            dc = PY._hedge_delta(ch, kc, d, 0, s) if kc >= 0 else float("nan")
            dp = PY._hedge_delta(ch, kp, d, 0, s) if kp >= 0 else float("nan")
            if np.isfinite(dc) and np.isfinite(dp):
                dlt[k] = dc + dp
            if ch.two_sided(kc) and ch.two_sided(kp):
                mc[k], mp[k], hc[k], hp[k] = ch.mid(kc), ch.mid(kp), ch.half(kc), ch.half(kp)
        set_j = int(np.searchsorted(days, exp))
        S0 = S[0] if m else ch.spot(E)
        tau = surface.tau_years(float((exp - E).astype(int)), 0)
        ivc, ivp = float(ch.iv[ic]), float(ch.iv[ip])
        vg = 100.0 * 0.01 * (_vega(S0, K, tau, ivc) + _vega(S0, K, tau, ivp))
        out[i] = EntryPath(i, exp, K, ic, ip, np.array(js, int), S, dlt, mc, mp, hc, hp, complete,
                           set_j if set_j < n else -1, inp.settle.get(exp, float("nan")), vg,
                           0.5 * (ivc + ivp) if np.isfinite(ivc) and np.isfinite(ivp) else float("nan"),
                           ch.mid(ic), ch.mid(ip), ch.half(ic), ch.half(ip))
    return out


# ------------------------------------------------------------------------------------------- the H / R rule
@dataclass
class Trade:
    gross: float
    cost: float
    pnl_option_leg: float
    pnl_hedge_leg: float
    cost_opt_entry: float
    cost_opt_exit: float
    cost_fees: float
    cost_es: float
    es_contracts_traded: float
    n_rehedges: int
    hold_sessions: int
    exit_j: int                        # session index of the option exit (H22) or the SET date (EXP)
    daily_j: np.ndarray                # session indices of the daily mark-to-market contributions
    daily_gross: np.ndarray            # gross (mid) P&L per session; sums to ``gross``
    daily_cost: np.ndarray             # 1x cost booked per session; sums to ``cost``
    split_a: float = float("nan")      # EXP: gross through the tau = 11 snapshot
    split_b: float = float("nan")      # EXP: gross over the last 11 sessions + the SOQ night
    es_contracts_traded_int: float = float("nan")
    pnl_hedge_leg_int: float = float("nan")
    rv_hold: float = float("nan")      # annualised realised variance over the hold (snapshot to exit / SET)


def _target(R: str, k: int, dl: float, h_prev: float) -> float:
    if R == "D":
        return dl if np.isfinite(dl) else h_prev
    if R == "W":
        return (dl if np.isfinite(dl) else h_prev) if k % WEEK == 0 else h_prev
    if R == "B":
        if np.isfinite(dl) and abs(h_prev - dl) > BAND:
            return dl + BAND * (1.0 if h_prev > dl else -1.0)
        return h_prev
    raise ValueError(R)


def run_rule(ep: EntryPath, H: str, R: str, cp_: PY.CostParams, integer_diag: bool = False) -> Trade | None:
    """One trade of configuration (H, R) on entry path ``ep``; None when the row is not tradable under H.

    H22 / D is ``payoffs.p1_straddle`` operation for operation (same float order), so G1 equals P1 bit for bit."""
    mult = cp_.opt_mult
    if H == "H22":
        m = min(len(ep.js), PY.P1_HOLD + 1)
        if m < 2:
            return None
        if not (np.isfinite(ep.mid_c[m - 1]) and np.isfinite(ep.mid_p[m - 1])):
            return None
    elif H == "EXP":
        m = len(ep.js)
        if m < 2 or not ep.complete or ep.set_j < 0 or not np.isfinite(ep.set_val):
            return None
    else:
        raise ValueError(H)
    S, dlt = ep.S, ep.dlt
    mic, mip, hic, hip = ep.mic, ep.mip, ep.hic, ep.hip
    hedge_pnl, h_prev, traded, S_prev = 0.0, 0.0, 0.0, float("nan")
    hi_prev, traded_i, hedge_i = 0.0, 0.0, 0.0
    n_reh = 0
    k_split = m - 1 - SPLIT_TAU if H == "EXP" else -1
    hedge_at_split = float("nan")
    dj, dg, dc = [], [], []
    mark_prev = mic + mip
    es_unit = mult / cp_.es_mult * cp_.es_side
    for k in range(m):
        s = S[k]
        g_day = 0.0
        if np.isfinite(S_prev):
            step = h_prev * (s - S_prev) * mult
            hedge_pnl += step
            g_day += step
            if integer_diag:
                hedge_i += hi_prev * (s - S_prev) * mult
        if k == k_split:
            hedge_at_split = hedge_pnl
        if k > 0:
            if np.isfinite(ep.mid_c[k]) and np.isfinite(ep.mid_p[k]):
                mark = ep.mid_c[k] + ep.mid_p[k]
            else:
                mark = mark_prev
            if not (H == "H22" and k == m - 1):
                g_day -= mult * (mark - mark_prev)
                mark_prev = mark
        if k == m - 1:
            traded += abs(h_prev)                      # unwind at the exit snapshot (H22) / the last session (EXP)
            if integer_diag:
                traded_i += abs(hi_prev)
            c_day = abs(h_prev) * es_unit
            if H == "H22":
                g_day -= mult * ((ep.mid_c[k] + ep.mid_p[k]) - mark_prev)
                c_day += mult * (ep.half_c[k] + ep.half_p[k]) + 2 * cp_.opt_fee_side
            dj.append(ep.js[k]); dg.append(g_day); dc.append(c_day)
            break
        h = _target(R, k, dlt[k], h_prev)
        c_day = abs(h - h_prev) * es_unit
        if k == 0:
            c_day += mult * (hic + hip) + 2 * cp_.opt_fee_side
        if h != h_prev:
            n_reh += 1
        traded += abs(h - h_prev)
        if integer_diag:
            hi = round(h * INT_LOTS * mult / cp_.es_mult) / (INT_LOTS * mult / cp_.es_mult)
            traded_i += abs(hi - hi_prev)
            hi_prev = hi
        h_prev, S_prev = h, s
        dj.append(ep.js[k]); dg.append(g_day); dc.append(c_day)
    es_contracts = traded * mult / cp_.es_mult
    if H == "H22":
        jl = m - 1
        mjc, mjp, hjc, hjp = ep.mid_c[jl], ep.mid_p[jl], ep.half_c[jl], ep.half_p[jl]
        opt_leg = mult * ((mic + mip) - (mjc + mjp))
        gross = opt_leg + hedge_pnl
        cost = (mult * (hic + hip + hjc + hjp) + 4 * cp_.opt_fee_side + es_contracts * cp_.es_side)
        c_exit, fees, hold, exit_j = mult * (hjc + hjp), 4 * cp_.opt_fee_side, m - 1, int(ep.js[jl])
        path_S = S[:m]
    else:
        intrinsic = abs(ep.set_val - ep.K)
        opt_leg = mult * ((mic + mip) - intrinsic)
        gross = opt_leg + hedge_pnl
        cost = mult * (hic + hip) + 2 * cp_.opt_fee_side + es_contracts * cp_.es_side
        c_exit, fees, hold, exit_j = 0.0, 2 * cp_.opt_fee_side, ep.set_j - int(ep.js[0]), ep.set_j
        dj.append(ep.set_j); dg.append(mult * (mark_prev - intrinsic)); dc.append(0.0)
        path_S = np.r_[S[:m], ep.set_val]
    lr = np.diff(np.log(path_S))
    rv = float((lr ** 2).sum() * 252.0 / len(lr)) if len(lr) and np.all(np.isfinite(lr)) else float("nan")
    t = Trade(gross, cost, opt_leg, hedge_pnl, mult * (hic + hip), c_exit, fees, es_contracts * cp_.es_side,
              es_contracts, n_reh, int(hold), exit_j, np.array(dj, int), np.array(dg), np.array(dc), rv_hold=rv)
    if H == "EXP" and k_split >= 1 and np.isfinite(ep.mid_c[k_split]) and np.isfinite(ep.mid_p[k_split]):
        t.split_a = mult * ((mic + mip) - (ep.mid_c[k_split] + ep.mid_p[k_split])) + hedge_at_split
        t.split_b = gross - t.split_a
    if integer_diag:
        t.es_contracts_traded_int = traded_i * mult / cp_.es_mult
        t.pnl_hedge_leg_int = hedge_i
    return t



TRADE_FIELDS = ("gross", "cost", "pnl_option_leg", "pnl_hedge_leg", "cost_opt_entry", "cost_opt_exit", "cost_fees",
                "cost_es", "es_contracts_traded", "n_rehedges", "hold_sessions", "split_a", "split_b",
                "es_contracts_traded_int", "pnl_hedge_leg_int", "rv_hold")


@dataclass
class ConfigRun:
    cid: str
    H: str
    R: str
    trades: pd.DataFrame               # one row per window decision row (valid flag + every section-1.4 field)
    book_gross: np.ndarray             # daily mark-to-market gross over all sessions (index = session index)
    book_cost: np.ndarray              # daily 1x cost over all sessions
    book_span: tuple[int, int]         # [first, last] session index the book covers


def evaluate_config(cid: str, H: str, R: str, paths: dict[int, EntryPath], inp: Inputs, cp_: PY.CostParams,
                    integer_diag: bool = False) -> ConfigRun:
    rows = np.flatnonzero(inp.window)
    n = len(inp.days)
    recs = {f: np.full(len(rows), np.nan) for f in TRADE_FIELDS}
    extra = {f: np.full(len(rows), np.nan) for f in ("vega_entry", "half_spread_entry_pts", "half_spread_entry_per_vega",
                                                     "iv_entry", "K")}
    valid = np.zeros(len(rows), bool)
    exp = np.full(len(rows), np.datetime64("NaT", "D"), "datetime64[D]")
    exit_d = np.full(len(rows), np.datetime64("NaT", "D"), "datetime64[D]")
    bg, bc = np.zeros(n), np.zeros(n)
    last = int(rows[0])
    for r, i in enumerate(rows):
        ep = paths.get(int(i))
        if ep is None:
            continue
        t = run_rule(ep, H, R, cp_, integer_diag)
        if t is None:
            continue
        valid[r] = True
        for f in TRADE_FIELDS:
            recs[f][r] = getattr(t, f)
        hs = ep.hic + ep.hip
        extra["vega_entry"][r] = ep.vega_entry
        extra["half_spread_entry_pts"][r] = hs
        extra["half_spread_entry_per_vega"][r] = t.cost_opt_entry / ep.vega_entry if ep.vega_entry > 0 else np.nan
        extra["iv_entry"][r], extra["K"][r] = ep.iv_entry, ep.K
        exp[r], exit_d[r] = ep.exp, inp.days[t.exit_j]
        np.add.at(bg, t.daily_j, t.daily_gross)
        np.add.at(bc, t.daily_j, t.daily_cost)
        last = max(last, int(t.daily_j.max()))
    df = pd.DataFrame({"valid": valid, **recs, **extra, "exp": exp, "exit": exit_d},
                      index=pd.DatetimeIndex(inp.days[rows], name="date"))
    return ConfigRun(cid, H, R, df, bg, bc, (int(rows[0]) + 1, last))


# ------------------------------------------------------------------------------------------- statistics
def _r(x, nd: int = 4):
    if x is None:
        return None
    try:
        xf = float(x)
    except (TypeError, ValueError):
        return x
    return round(xf, nd) if np.isfinite(xf) else None


def pnl_series(tr: pd.DataFrame, m: float, gross: str = "gross", costs: tuple[str, ...] = ("cost",)) -> np.ndarray:
    c = sum(tr[k].fillna(0.0) for k in costs)
    return (tr[gross] - m * c).where(tr["valid"], 0.0).fillna(0.0).to_numpy(float)


def dd10(x: np.ndarray, per_year: float = 252.0) -> float:
    """F3 K5 / D9: max drawdown of the P&L scaled to a 10 % annual vol target (fraction of the base)."""
    x = np.asarray(x, float)
    sd = x.std(ddof=1)
    if not sd > 0:
        return float("nan")
    eq = np.r_[0.0, np.cumsum(x * 0.10 / (sd * math.sqrt(per_year)))]
    return float(np.max(np.maximum.accumulate(eq) - eq))


def cpcv_path_srs(pnl: np.ndarray, hold: int, cpcv: dict) -> list[float]:
    """OOS block Sharpe of every CPCV path. The rule has no fit, so each split's OOS position is +1 on its test
    groups and every assembled path is the full-sample series (the degeneracy the README warns about)."""
    n = len(pnl)
    G, k, emb = int(cpcv["n_groups"]), int(cpcv["k"]), int(cpcv["embargo"])
    t1 = np.minimum(np.arange(n) + hold, n - 1)
    splits = cpcv_splits(t1, G, k, emb)
    bounds = group_bounds(n, G)
    oos = {}
    for s in splits:
        p = np.full(n, np.nan)
        p[s.test_idx] = pnl[s.test_idx]                  # q = +1 on every OOS row: no model
        oos[s.split_id] = p
    out = []
    for path in assemble_paths(splits, G, k):
        x = np.full(n, np.nan)
        for sid, g in path:
            lo, hi = bounds[g]
            x[lo:hi] = oos[sid][lo:hi]
        out.append(block_sharpe(x, hold)[0])
    return out


def group_srs(pnl: np.ndarray, hold: int, n_groups: int) -> list[float]:
    return [block_sharpe(pnl[lo:hi], hold)[0] for lo, hi in group_bounds(len(pnl), n_groups)]


def dsr_line(pnl: np.ndarray, hold: int, sr_pool: np.ndarray, N: int) -> dict:
    b = blocks(pnl, hold)
    ppy = 252.0 / hold
    try:
        sr_pp, sk, ku, n_obs = sample_moments(b)
        var = float(np.nanvar(sr_pool, ddof=1))
        d, sr0 = dsr(sr_pp * math.sqrt(ppy), n_obs, N, var, sk, ku, periods_per_year=ppy)
        return {"N": N, "dsr": _r(d), "sr0_ann": _r(sr0 * math.sqrt(ppy)), "var_sr_ann": _r(var, 5),
                "skew": _r(sk), "kurt": _r(ku), "n_blocks": n_obs}
    except ValueError as e:   # pragma: no cover - degenerate moments
        return {"N": N, "dsr": None, "error": str(e)}


def round1_pool(path: Path = ROUND1_HEATMAP) -> dict[float, list[float]]:
    """Round-1 path-averaged block Sharpes of all 64 config x payoff cells per cost multiple (the N = 70 pool)."""
    if not path.exists():
        return {}
    hm = json.loads(path.read_text())
    out: dict[float, list[float]] = {}
    for c in hm["cells"]:
        if c.get("sr_path_avg_series") is not None:
            out.setdefault(float(c["cost_mult"]), []).append(float(c["sr_path_avg_series"]))
    return out


def line_stats(pnl: np.ndarray, tr: pd.DataFrame, hold: int) -> dict:
    sr, b = block_sharpe(pnl, hold)
    v = pnl[tr["valid"].to_numpy()]
    return {"sr": _r(sr), "mean_usd": _r(v.mean() if len(v) else np.nan, 2), "nw_t": _r(nw_t(b))}


def era_mask(idx: pd.DatetimeIndex, a: str | None, b: str | None) -> np.ndarray:
    m = np.ones(len(idx), bool)
    if a:
        m &= idx >= pd.Timestamp(a)
    if b:
        m &= idx <= pd.Timestamp(b)
    return m


def decomposition(tr: pd.DataFrame) -> dict:
    """Section 1.4: per era, the sum and per-trade mean of every component, its share of the gross, and m0."""
    out = {}
    for name, (a, b) in ERAS.items():
        t = tr[era_mask(tr.index, a, b) & tr["valid"].to_numpy()]
        g = float(t["gross"].sum())
        row: dict = {"n_trades": int(len(t))}
        for k in COMPONENTS:
            s = float(t[k].sum())
            row[k] = {"sum": _r(s, 2), "mean": _r(s / len(t) if len(t) else np.nan, 2),
                      "share_of_gross": _r(s / g if g else np.nan)}
        row["m0"] = _r(g / float(t["cost"].sum()) if len(t) and t["cost"].sum() else np.nan)
        for k in ("es_contracts_traded", "n_rehedges", "hold_sessions", "half_spread_entry_pts",
                  "half_spread_entry_per_vega", "vega_entry"):
            row[f"{k}_mean"] = _r(t[k].mean() if len(t) else np.nan)
        out[name] = row
    return out


# ------------------------------------------------------------------------------------------- descriptive tables
def spread_surface(chain: pd.DataFrame) -> dict:
    """Section 2c: quoted half spread (index points), half spread / mid and half spread / vega (vol points) of the
    SPX-root chain by |delta| bucket x DTE bucket x era (medians over two-sided rows). Read band: SPX root DTE <= 75,
    K/S in [0.50, 1.20] (data.py), so the 64-120 bucket only holds 64-75."""
    c = chain[(chain["root"] == 0)]
    bid, ask = c["bid"].to_numpy(float), c["ask"].to_numpy(float)
    ok = (bid > 0) & (ask >= bid)
    c = c[ok]
    bid, ask = bid[ok], ask[ok]
    half = 0.5 * (ask - bid)
    mid = 0.5 * (ask + bid)
    dte = (c["exp"].to_numpy().astype("datetime64[D]") - c["date"].to_numpy().astype("datetime64[D]")).astype(int)
    S, K, iv = c["und"].to_numpy(float), c["K"].to_numpy(float), c["iv"].to_numpy(float)
    tau = np.maximum(dte - surface.AM_OFFSET_DAYS, 0.5 / 24.0) / 365.0
    with np.errstate(all="ignore"):
        d1 = (np.log(S / K) + 0.5 * iv * iv * tau) / (iv * np.sqrt(tau))
        vega = S * np.exp(-0.5 * d1 * d1) / math.sqrt(2 * math.pi) * np.sqrt(tau) * 0.01     # per vol point
    ad = np.abs(c["delta"].to_numpy(float))
    date = pd.DatetimeIndex(c["date"])
    rows = []
    for era, (a, b) in SURFACE_ERAS.items():
        me = era_mask(date, a, b)
        for lab, lo, hi in DTE_BUCKETS:
            md = me & (dte >= lo) & (dte <= hi)
            for ctr, dlo, dhi in DELTA_BUCKETS:
                m = md & (ad >= dlo) & (ad < dhi) & (ad < 0.999)
                if not m.any():
                    rows.append({"era": era, "dte": lab, "abs_delta": ctr, "n": 0})
                    continue
                pv = m & np.isfinite(vega) & (vega > 0)
                rows.append({"era": era, "dte": lab, "abs_delta": ctr, "n": int(m.sum()),
                             "half_pts_median": _r(np.median(half[m])),
                             "half_over_mid_median": _r(np.median(half[m] / mid[m])),
                             "half_over_vega_median": _r(np.median(half[pv] / vega[pv]) if pv.any() else np.nan)})
    return {"rows": rows, "note": "SPX root (AM monthly) only; medians over two-sided 16:00 rows; vega = Black vega "
            "per vol point from the vendor IV; 64-120 holds 64-75 DTE only (chain read band)"}


def integer_es(g1: ConfigRun, hold: int) -> dict:
    """Section 2f on the control: ES rounded to whole contracts on a 10-lot book (per-straddle figures)."""
    t = g1.trades[g1.trades["valid"]]
    es_side = PY.cost_params().es_side
    frac_cost = t["cost_es"]
    int_cost = t["es_contracts_traded_int"] * es_side
    err = t["pnl_hedge_leg_int"] - t["pnl_hedge_leg"]
    gross_int = t["gross"] - t["pnl_hedge_leg"] + t["pnl_hedge_leg_int"]
    out = {"book_lots": INT_LOTS, "n_trades": int(len(t)),
           "es_contracts_per_straddle_frac": _r(t["es_contracts_traded"].mean()),
           "es_contracts_per_straddle_int": _r(t["es_contracts_traded_int"].mean()),
           "cost_es_frac_usd": _r(frac_cost.mean(), 2), "cost_es_int_usd": _r(int_cost.mean(), 2),
           "gross_sd_frac_usd": _r(t["gross"].std(ddof=1), 2), "gross_sd_int_usd": _r(gross_int.std(ddof=1), 2),
           "hedge_error_sd_usd": _r(err.std(ddof=1), 2), "hedge_error_mean_usd": _r(err.mean(), 2)}
    pre = t.index < pd.Timestamp("2019-05-06")
    out["note"] = (f"{int(pre.sum())} of {len(t)} control trades predate MES (2019-05, R-Costs-011): a 1-lot daily "
                   "hedge as modelled (fractional ES) is not implementable there; the 10-lot integer book is")
    return out


def exp_split(run: ConfigRun, hold: int) -> dict:
    t = run.trades[run.trades["valid"]]
    ok = t["split_a"].notna()
    a, b = t.loc[ok, "split_a"], t.loc[ok, "split_b"]
    full = run.trades
    sa = full["split_a"].where(full["valid"] & full["split_a"].notna(), 0.0).fillna(0.0).to_numpy()
    sb = full["split_b"].where(full["valid"] & full["split_b"].notna(), 0.0).fillna(0.0).to_numpy()
    return {"n_trades": int(len(t)), "n_split": int(ok.sum()),
            "hold_to_tau11": {"mean_usd": _r(a.mean(), 2), "share": _r(a.sum() / (a.sum() + b.sum())),
                              "nw_t": _r(nw_t(blocks(sa, hold))), "sr": _r(block_sharpe(sa, hold)[0])},
            "last11_plus_soq_night": {"mean_usd": _r(b.mean(), 2), "share": _r(b.sum() / (a.sum() + b.sum())),
                                      "nw_t": _r(nw_t(blocks(sb, hold))), "sr": _r(block_sharpe(sb, hold)[0])},
            "rule": "split at the snapshot 11 sessions before the last trading session: part A = option mid change "
                    "E -> tau 11 + hedge P&L to it; part B = the rest (last 11 sessions, ES flat at the last session, "
                    "unhedged night to the SOQ, settlement); trades with no two-sided quote at tau 11 are not split"}


def premium_line(run: ConfigRun, hold: int) -> dict:
    """F3-000005's own-strike premium line on the sold strike: pi = sigma_K^2 (mean leg IV at E) - RV over the hold
    (snapshot-to-snapshot log returns, to the SET for EXP), annualised; mean and NW t of non-overlapping block means."""
    t = run.trades
    pi = (t["iv_entry"] ** 2 - t["rv_hold"]).where(t["valid"])
    out = {}
    for name, (a, b) in PREMIUM_ERAS.items():
        x = pi[era_mask(t.index, a, b)].to_numpy(float)
        nb = len(x) // hold
        bm = np.array([np.nanmean(x[k * hold:(k + 1) * hold]) for k in range(nb)
                       if np.isfinite(x[k * hold:(k + 1) * hold]).any()])
        out[name] = {"mean": _r(np.nanmean(x), 5), "nw_t": _r(nw_t(bm)), "n_blocks": int(len(bm)),
                     "frac_positive": _r(float(np.mean(x[np.isfinite(x)] > 0)))}
    out["label"] = ("cannot reopen: 2024-25 missing (F3-000005 needs NW t >= 2 on 2020-25 AND 2022-25; the owned EOD "
                    "chain ends 2023-12-29)")
    return out


# ------------------------------------------------------------------------------------------- G1 reproduction
def check_g1(g1: ConfigRun, cfg: dict, round1: Path = ROUND1_HEATMAP) -> dict:
    """G1 against round-1 P1 to the cent (configs file numbers) and to 4 d.p. (round-1 heatmap.json)."""
    rc = cfg["round1_control"]
    t = g1.trades
    v = t[t["valid"]]
    pnl = {m: pnl_series(t, m) for m in (0.0, 1.0, 2.0)}
    sr = {m: block_sharpe(pnl[m], 22)[0] for m in pnl}
    got = {"n_trades": int(len(v)), "gross_mean_usd": float(v["gross"].mean()), "cost_mean_usd": float(v["cost"].mean()),
           "sr_0x": sr[0.0], "sr_1x": sr[1.0], "sr_2x": sr[2.0]}
    bad = []
    if got["n_trades"] != int(rc["n_trades"]):
        bad.append(f"n_trades {got['n_trades']} != {rc['n_trades']}")
    for k in ("gross_mean_usd", "cost_mean_usd"):
        if round(got[k], 2) != round(float(rc[k]), 2):
            bad.append(f"{k} {got[k]:.4f} != {rc[k]}")
    for k in ("sr_0x", "sr_1x", "sr_2x"):
        if round(got[k], 4) != round(float(rc[k]), 4):
            bad.append(f"{k} {got[k]:.6f} != {rc[k]}")
    r1 = {}
    if round1.exists():
        b = json.loads(round1.read_text())["payoffs"]["P1"]["baselines"]
        r1 = {"short_0x_mean_usd": b["short_0x"]["mean_usd"], "short_1x_mean_usd": b["short_1x"]["mean_usd"],
              "short_2x_mean_usd": b["short_2x"]["mean_usd"], "sr_0x": b["short_0x"]["sr"], "sr_1x": b["short_1x"]["sr"],
              "sr_2x": b["short_2x"]["sr"], "n_trades": b["n_trades"]}
        mine = {"short_0x_mean_usd": got["gross_mean_usd"], "short_1x_mean_usd": float(v["gross"].mean() - v["cost"].mean()),
                "short_2x_mean_usd": float(v["gross"].mean() - 2 * v["cost"].mean())}
        for k, x in mine.items():
            if round(x, 4) != round(float(r1[k]), 4):
                bad.append(f"{k} {x:.6f} != round-1 heatmap {r1[k]}")
        if int(r1["n_trades"]) != got["n_trades"]:
            bad.append("n_trades differs from the round-1 heatmap")
    res = {"reproduced": not bad, "got": {k: _r(x, 6) for k, x in got.items()}, "expected_configs": rc,
           "expected_round1_heatmap": r1, "mismatches": bad}
    if bad:
        raise G1Mismatch("; ".join(bad))
    return res


def check_g1_rowwise(g1: ConfigRun, inp: Inputs, cp_: PY.CostParams) -> dict:
    """Row by row against ``payoffs.p1_straddle`` on the same chain (exact float equality of gross and cost)."""
    p1 = PY.p1_straddle(inp.chain, inp.days.astype("datetime64[ns]"), inp.close, cp_)
    p1 = p1.reindex(g1.trades.index)
    a, b = g1.trades, p1
    same_valid = bool((a["valid"].to_numpy() == b["valid"].to_numpy()).all())
    v = a["valid"].to_numpy() & b["valid"].to_numpy()
    eq_g = bool(np.array_equal(a["gross"].to_numpy()[v], b["gross"].to_numpy()[v]))
    eq_c = bool(np.array_equal(a["cost"].to_numpy()[v], b["cost"].to_numpy()[v]))
    res = {"same_valid_rows": same_valid, "gross_bit_equal": eq_g, "cost_bit_equal": eq_c,
           "max_abs_diff_gross": _r(float(np.max(np.abs(a["gross"].to_numpy()[v] - b["gross"].to_numpy()[v]))), 12),
           "max_abs_diff_cost": _r(float(np.max(np.abs(a["cost"].to_numpy()[v] - b["cost"].to_numpy()[v]))), 12)}
    if not (same_valid and eq_g and eq_c):
        raise G1Mismatch(f"row-wise mismatch against payoffs.p1_straddle: {res}")
    return res


# ------------------------------------------------------------------------------------------- grid evaluation
OPT_COSTS = ("cost_opt_entry", "cost_opt_exit", "cost_fees")


def evaluate_grid(cfg: dict, runs: list[ConfigRun], holds: dict[str, int], pool70: dict[float, list[float]]) -> dict:
    mults = [float(m) for m in cfg["cost_multiples"]]
    cp = cfg["cpcv"]
    G = int(cp["n_groups"])
    pnl = {(r.cid, m): pnl_series(r.trades, m) for r in runs for m in mults}
    hold = {r.cid: holds[r.H] for r in runs}
    full_sr = {(r.cid, m): block_sharpe(pnl[(r.cid, m)], hold[r.cid])[0] for r in runs for m in mults}
    pbo = {}
    for m in mults:
        M = np.column_stack([pnl[(r.cid, m)] for r in runs])
        if M.shape[1] >= 2:
            res = cscv_pbo(M, n_blocks=16)
            pbo[f"{m:g}x"] = {"pbo": _r(res.pbo), "n_configs": res.n_configs, "n_combinations": res.n_combinations,
                              "logit_median": _r(float(np.median(res.logits)))}
        else:
            pbo[f"{m:g}x"] = {"pbo": None, "note": "PBO needs >= 2 configurations"}
    cells = []
    for r in runs:
        tr, h = r.trades, hold[r.cid]
        v = tr[tr["valid"]]
        m0 = float(v["gross"].sum() / v["cost"].sum()) if len(v) and v["cost"].sum() else float("nan")
        lo, hi = r.book_span
        for m in mults:
            x = pnl[(r.cid, m)]
            sr, bl = block_sharpe(x, h)
            paths = cpcv_path_srs(x, h, cp)
            book = (r.book_gross - m * r.book_cost)[lo:hi + 1]
            pool6 = np.array([full_sr[(q.cid, m)] for q in runs])
            pool = np.r_[pool6, np.array(pool70.get(m, []), float)]
            opt = pnl_series(tr, m, "pnl_option_leg", OPT_COSTS)
            hed = pnl_series(tr, m, "pnl_hedge_leg", ("cost_es",))
            xv = x[tr["valid"].to_numpy()]
            cells.append({
                "config": r.cid, "H": r.H, "R": r.R, "cost_mult": m, "block": h, "n_trades": int(len(v)),
                "sr_full": _r(sr), "sr_mean_path": _r(np.nanmean(paths)), "sr_min_path": _r(np.nanmin(paths)),
                "sr_paths": [_r(s) for s in paths], "sr_groups": [_r(s) for s in group_srs(x, h, G)],
                "mean_usd": _r(xv.mean() if len(xv) else np.nan, 2), "nw_t": _r(nw_t(bl)),
                "hit": _r(float((xv > 0).mean()) if len(xv) else np.nan),
                "dd10": _r(dd10(book)), "book_daily_sr": _r(float(book.mean() / book.std(ddof=1) * math.sqrt(252.0))),
                "book_sessions": int(len(book)), "m0": _r(m0),
                "dsr_n6": dsr_line(x, h, pool6, len(runs)),
                "dsr_n70": dsr_line(x, h, pool, int(cfg.get("n_cumulative", 70))) if len(pool) > len(runs) else
                           {"N": int(cfg.get("n_cumulative", 70)), "dsr": None, "note": "round-1 pool not found"},
                "pbo6": pbo[f"{m:g}x"]["pbo"],
                "option_leg": line_stats(opt, tr, h), "hedge_leg": line_stats(hed, tr, h),
                "gross_0x_nw_t": _r(nw_t(blocks(pnl[(r.cid, 0.0)], h))) if (r.cid, 0.0) in pnl else None})
    qualify = apply_qualify(cells, pbo)
    by = {(c["config"], c["cost_mult"]): c for c in cells}
    years = (pd.Timestamp(cfg["window"][1]) - pd.Timestamp(cfg["window"][0])).days / 365.25
    best = max(runs, key=lambda r: (by[(r.cid, 1.0)]["sr_full"] or -9, r.cid))
    sr_b = by[(best.cid, 1.0)]["sr_full"]
    minbtl = {"years_available": _r(years, 2), "max_trials_at_sr_0.5": max_trials_for_length(years, 0.5),
              "best_1x": best.cid, "best_1x_sr": sr_b,
              "minbtl_years_best_n6": _r(min_backtest_length_years(len(runs), sr_b), 2) if sr_b and sr_b > 0 else None,
              "minbtl_years_best_n70": _r(min_backtest_length_years(int(cfg.get("n_cumulative", 70)), sr_b), 2)
              if sr_b and sr_b > 0 else None,
              "max_trials_at_best_sr": max_trials_for_length(years, sr_b) if sr_b and sr_b > 0 else 1}
    return {"cells": cells, "pbo": pbo, "qualify": qualify, "minbtl": minbtl}


def apply_qualify(cells: list[dict], pbo: dict) -> dict:
    """Rules 1-7 + the per-group clause of configs_round2.yaml, as written, per configuration."""
    by = {(c["config"], c["cost_mult"]): c for c in cells}
    out = []
    for cid in sorted({c["config"] for c in cells}):
        one, two = by[(cid, 1.0)], by.get((cid, 2.0))
        chk = {
            "1_sr1x_every_path_ge_0.5": all(s is not None and s >= 0.5 for s in one["sr_paths"]),
            "2_sr2x_ge_0.3": bool(two and two["sr_full"] is not None and two["sr_full"] >= 0.3),
            "3_dd10_1x_le_15pct": one["dd10"] is not None and one["dd10"] <= 0.15,
            "4_dsr_n6_ge_0.95": (one["dsr_n6"].get("dsr") or 0.0) >= 0.95,
            "5_pbo6_le_0.5": (pbo.get("1x", {}).get("pbo") is not None) and pbo["1x"]["pbo"] <= 0.5,
            "6_m0_ge_3_and_dd10_le_15pct": (one["m0"] or 0.0) >= 3.0 and one["dd10"] is not None and one["dd10"] <= 0.15,
            "7_option_leg_1x_gt_0": (one["option_leg"]["mean_usd"] or -1.0) > 0.0,
            "g_every_group_sr1x_gt_0": all(s is not None and s > 0 for s in one["sr_groups"]),
        }
        out.append({"config": cid, "checks": chk, "passes": all(chk.values()),
                    "fails": [k for k, ok in chk.items() if not ok],
                    "dsr_n70": one["dsr_n70"].get("dsr"), "sr2x": two["sr_full"] if two else None})
    passing = [q["config"] for q in out if q["passes"]]
    return {"per_config": out, "passing": passing,
            "verdict": (f"candidate(s): {passing}" if passing else "nothing qualifies under the pre-committed rule; "
                        "nothing is proposed")}


def clauses(cells: list[dict], prem: dict[str, dict], decomp: dict[str, dict]) -> list[dict]:
    """README section 3.5 clauses per variant (printed; the verdict is the qualify rule)."""
    by = {(c["config"], c["cost_mult"]): c for c in cells}
    out = []
    for cid in sorted({c["config"] for c in cells}):
        z, one = by[(cid, 0.0)], by[(cid, 1.0)]
        H = one["H"]
        p = prem[H]
        out.append({
            "config": cid,
            "F1-000003 base edge (gross 0x NW t >= 2)": {"nw_t": z["gross_0x_nw_t"],
                                                        "met": (z["gross_0x_nw_t"] or 0) >= 2.0},
            "F3-000005 own-strike premium (NW t >= 2 on 2020-25 AND 2022-25)": {
                "2020-2023_t": p["2020-2023"]["nw_t"], "2022-2023_t": p["2022-2023"]["nw_t"],
                "met": "cannot be met: 2024-25 missing"},
            "F3-000009 (c) m0 >= 3": {"m0": one["m0"], "met": (one["m0"] or 0) >= 3.0},
            "F3-000009 (d) DD10 <= 15 %": {"dd10_1x": one["dd10"], "met": one["dd10"] is not None and one["dd10"] <= 0.15},
            "F3-000012 hedge-rule lesson (legs split)": {
                "option_leg_1x_mean": one["option_leg"]["mean_usd"], "hedge_leg_1x_mean": one["hedge_leg"]["mean_usd"],
                "option_leg_gross_share": decomp[cid]["whole"]["pnl_option_leg"]["share_of_gross"],
                "edge_in_option_leg": (one["option_leg"]["mean_usd"] or -1) > 0},
            "F3-000005 sizing inside 10 % ADV": "not checkable: options_eod volume is not used (INFRA-A-000014)"})
    return out


# ------------------------------------------------------------------------------------------- outputs
def _f(x, nd: int = 4) -> str:
    if x is None:
        return "n/a"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, (int, np.integer)):
        return str(int(x))
    return f"{float(x):.{nd}f}" if np.isfinite(float(x)) else "n/a"


def summary_md(hm: dict) -> str:
    cells = hm["cells"]
    by = {(c["config"], c["cost_mult"]): c for c in cells}
    cfgs = hm["configs"]
    g1 = hm["g1_reproduction"]
    L = ["# VOL-ML-002 vol agent round 2: exit / rehedge rule (auto-generated by src/volagent/round2.py)", "",
         f"> **{hm['label']}**", "",
         f"Window {hm['window'][0]} .. {hm['window'][1]} ({hm['n_rows']} decision sessions). Object fixed = round-1 P1 "
         f"(SPX-root ATM straddle, smallest DTE >= 35, always short, no fit). CPCV {hm['cpcv']}. Costs {hm['cost_version']} "
         f"({hm['impact_note']}). N = **{hm['n_configs']}** this round, cumulative family N = **{hm['n_cumulative']}**. "
         f"Blocks: H22 = {hm['blocks']['H22']} sessions, EXP = {hm['blocks']['EXP']} sessions (median hold from the "
         f"calendar: {hm['exp_hold_calendar']}).", "",
         "## G1 reproduction of round-1 P1 (checked before any other cell was computed)", "",
         f"* reproduced: **{_f(g1['reproduced'])}**; got {g1['got']}",
         f"* expected (configs_round2.yaml): {g1['expected_configs']}",
         f"* row-wise vs payoffs.p1_straddle: {hm['g1_rowwise']}", "",
         "## Heat map: 6 configurations x cost multiple", "",
         "Every CPCV path is the full-sample series (no fit), so mean path = min path = full sample; the 6 CPCV groups "
         "(about 2.3 years each) carry the stability information.", "",
         "| config | H | R | m | trades | SR mean path | SR min path | per-group SR (6) | mean USD | NW t | DD10 | m0 | DSR N=6 | DSR N=70 | PBO6 | option leg SR / mean | hedge leg SR / mean |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in cfgs:
        for m in hm["cost_multiples"]:
            x = by[(c["id"], float(m))]
            L.append(f"| {c['id']} | {c['H']} | {c['R']} | {m:g}x | {x['n_trades']} | {_f(x['sr_mean_path'])} | "
                     f"{_f(x['sr_min_path'])} | {' / '.join(_f(s, 2) for s in x['sr_groups'])} | {_f(x['mean_usd'], 2)} | "
                     f"{_f(x['nw_t'], 2)} | {_f(x['dd10'], 3)} | {_f(x['m0'], 2)} | {_f(x['dsr_n6'].get('dsr'), 3)} | "
                     f"{_f(x['dsr_n70'].get('dsr'), 3)} | {_f(x['pbo6'], 3)} | {_f(x['option_leg']['sr'], 3)} / "
                     f"{_f(x['option_leg']['mean_usd'], 1)} | {_f(x['hedge_leg']['sr'], 3)} / {_f(x['hedge_leg']['mean_usd'], 1)} |")
    L += ["", f"Gross-at-0x NW t (F1-000003 base edge): " + ", ".join(
        f"{c['id']} {_f(by[(c['id'], 0.0)]['gross_0x_nw_t'], 2)}" for c in cfgs) + ".", "",
        f"PBO (CSCV, 16 blocks, over the 6 per-entry series): {hm['pbo']}", "",
        f"MinBTL: {hm['minbtl']}", "",
        "## Section 1.4 cost decomposition per trade (whole window, USD mean per trade)", "",
        "| config | trades | gross | option leg | hedge leg | cost | opt half spread entry | opt half spread exit | fees | ES cost | ES contracts | rehedges | hold | m0 | half spread entry (pts) | per vega (vol pts) |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in cfgs:
        d = hm["decomposition"][c["id"]]["whole"]
        L.append(f"| {c['id']} | {d['n_trades']} | " + " | ".join(_f(d[k]["mean"], 2) for k in COMPONENTS[:2]) + " | "
                 + " | ".join(_f(d[k]["mean"], 2) for k in COMPONENTS[2:]) + f" | {_f(d['es_contracts_traded_mean'], 2)} | "
                 f"{_f(d['n_rehedges_mean'], 1)} | {_f(d['hold_sessions_mean'], 1)} | {_f(d['m0'], 2)} | "
                 f"{_f(d['half_spread_entry_pts_mean'], 3)} | {_f(d['half_spread_entry_per_vega_mean'], 3)} |")
    L += ["", "### Per era (share of the gross; m0)", "",
          "| config | era | trades | gross sum | option leg | hedge leg | opt entry | opt exit | fees | ES | m0 |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in cfgs:
        for era, d in hm["decomposition"][c["id"]].items():
            L.append(f"| {c['id']} | {era} | {d['n_trades']} | {_f(d['gross']['sum'], 0)} | "
                     + " | ".join(_f(d[k]["share_of_gross"], 3) for k in ("pnl_option_leg", "pnl_hedge_leg", "cost_opt_entry",
                                                                           "cost_opt_exit", "cost_fees", "cost_es"))
                     + f" | {_f(d['m0'], 2)} |")
    L += ["", "## Section 2c quoted-spread surface (SPX root, medians)", "", hm["spread_surface"]["note"], "",
          "| era | DTE | abs delta | n | half spread (pts) | half / mid | half / vega (vol pts) |", "|---|---|---|---|---|---|---|"]
    for r in hm["spread_surface"]["rows"]:
        L.append(f"| {r['era']} | {r['dte']} | {r['abs_delta']:.2f} | {r['n']} | {_f(r.get('half_pts_median'), 3)} | "
                 f"{_f(r.get('half_over_mid_median'), 4)} | {_f(r.get('half_over_vega_median'), 3)} |")
    ie = hm["integer_es"]
    L += ["", f"## Section 2f integer-ES diagnostic (control G1, {ie['book_lots']}-lot book, per straddle)", "",
          f"* ES contracts per straddle: fractional {ie['es_contracts_per_straddle_frac']}, integer {ie['es_contracts_per_straddle_int']}",
          f"* ES cost per straddle (USD): fractional {ie['cost_es_frac_usd']}, integer {ie['cost_es_int_usd']}",
          f"* gross s.d. per straddle (USD): fractional {ie['gross_sd_frac_usd']}, integer {ie['gross_sd_int_usd']}; "
          f"hedge error (integer - fractional hedge P&L) mean {ie['hedge_error_mean_usd']}, s.d. {ie['hedge_error_sd_usd']}",
          f"* {ie['note']}", "", "## EXP gross split: hold to tau = 11 vs last 11 sessions + SOQ night", ""]
    for cid, s in hm["exp_split"].items():
        L.append(f"* {cid}: trades {s['n_trades']} (split {s['n_split']}); to tau 11: {s['hold_to_tau11']}; "
                 f"last 11 + SOQ night: {s['last11_plus_soq_night']}")
    L += ["", f"Rule: {next(iter(hm['exp_split'].values()))['rule']}" if hm["exp_split"] else "", "",
          "## F3-000005 own-strike premium line (sigma_K^2 - RV over the hold, annualised variance)", ""]
    for H, p in hm["premium_line"].items():
        L.append(f"* {H}: " + "; ".join(f"{e} mean {p[e]['mean']} NW t {p[e]['nw_t']} ({p[e]['n_blocks']} blocks, "
                                        f"{p[e]['frac_positive']} > 0)" for e in PREMIUM_ERAS) + f". **{p['label']}**")
    L += ["", "## Clauses per variant (README 3.5)", ""]
    for c in hm["clauses"]:
        L.append(f"* **{c['config']}**: " + "; ".join(f"{k}: {v}" for k, v in c.items() if k != "config"))
    L += ["", "## Pre-committed qualify rule (configs_round2.yaml, applied as written)", ""]
    L += [f"* {r}" for r in hm["qualify_rules"]]
    L += ["", "| config | " + " | ".join(hm["qualify"]["per_config"][0]["checks"]) + " | passes |",
          "|---|" + "---|" * (len(hm["qualify"]["per_config"][0]["checks"]) + 1)]
    for q in hm["qualify"]["per_config"]:
        L.append(f"| {q['config']} | " + " | ".join("PASS" if v else "fail" for v in q["checks"].values())
                 + f" | {'YES' if q['passes'] else 'no'} |")
    L += ["", f"**Verdict: {hm['qualify']['verdict']}**", "",
          "Wall time and RSS are in manifest.json (kept out of this file so two runs are byte-identical).", ""]
    return "\n".join(L)


def _manifest_base(cfg: dict, configs_path: str, union: list[str], holds: dict, exp_hold: dict, inp: Inputs) -> dict:
    return {"study": cfg.get("study"), "label": LABEL, "status": "pre-run",
            "configs_file": configs_path, "n_configs": len(cfg["configs"]), "n_cumulative": cfg.get("n_cumulative"),
            "max_configs": cfg["max_configs"], "distinct_configs_in_variant_log": len(union),
            "configs": [{**c, "config_hash": config_hash(c), "block": holds[c["H"]]} for c in cfg["configs"]],
            "axes": cfg.get("axes"), "band_width": BAND, "weekly_period": WEEK, "es_rule": cfg.get("es_rule"),
            "blocks": holds, "exp_hold_calendar": exp_hold, "model": cfg.get("model"), "fit_log": "none (no fit)",
            "qualify_rules": cfg.get("qualify_rules"), "qualify_verdict_rule": cfg.get("qualify_verdict_rule"),
            "clauses_printed": cfg.get("clauses_printed"), "round1_control": cfg.get("round1_control"),
            "window": cfg["window"], "cpcv": cfg["cpcv"], "cost_version": PY.cost_params().version,
            "cost_multiples": cfg["cost_multiples"], "code": code_sha(), "src_volagent_tree_sha256": src_tree_sha(),
            "versions": versions(), "snapshot_id": inp.meta.get("snapshot_id"), "base_inputs": inp.meta}


def run_study(cfg: dict, configs_path: str, out: Path, inp: Inputs, rowwise: bool = True,
              t_inputs: float = 0.0) -> tuple[dict, dict]:
    t_start = time.time()
    out.mkdir(parents=True, exist_ok=True)
    union = check_study_cap(cfg, out)
    confs = {(c["H"], c["R"]): c for c in cfg["configs"]}
    if ("H22", "D") not in confs:
        raise RunRefused("the control (H22, D) is not in the configs file")
    exp_hold = exp_hold_calendar(inp)                 # calendar only, before any P&L
    holds = {"H22": PY.P1_HOLD, "EXP": exp_hold["block"]}
    man = _manifest_base(cfg, configs_path, union, holds, exp_hold, inp)
    write_json(out / "manifest.json", man)
    run_id = hashlib.sha256(f"{time.time()}-{os.getpid()}".encode()).hexdigest()[:12]
    with (out / "variant_log.jsonl").open("a") as fh:
        for c in cfg["configs"]:
            fh.write(json.dumps({"run_id": run_id, "config_id": c["id"], "H": c["H"], "R": c["R"],
                                 "config_hash": config_hash(c), "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                 "src_volagent_tree_sha256": man["src_volagent_tree_sha256"]}) + "\n")
    cp_ = PY.cost_params()
    t0 = time.time()
    paths = build_paths(inp, np.flatnonzero(inp.window))
    t_paths = time.time() - t0
    # ---- G1 first; nothing else is computed until it reproduces round-1 P1
    c1 = confs[("H22", "D")]
    g1 = evaluate_config(c1["id"], "H22", "D", paths, inp, cp_, integer_diag=True)
    try:
        g1_rep = check_g1(g1, cfg)
        g1_row = check_g1_rowwise(g1, inp, cp_) if rowwise else {"skipped": True}
    except G1Mismatch as e:
        man.update({"status": "stopped: G1 mismatch", "g1_error": str(e), "run_id": run_id})
        write_json(out / "manifest.json", man)
        raise
    runs = [g1] + [evaluate_config(c["id"], c["H"], c["R"], paths, inp, cp_) for c in cfg["configs"] if c is not c1]
    runs.sort(key=lambda r: [c["id"] for c in cfg["configs"]].index(r.cid))
    t_rules = time.time() - t0 - t_paths
    t0 = time.time()
    ev = evaluate_grid(cfg, runs, holds, round1_pool())
    decomp = {r.cid: decomposition(r.trades) for r in runs}
    first_h = {}
    for r in runs:
        first_h.setdefault(r.H, r)
    prem = {H: premium_line(r, holds[H]) for H, r in first_h.items()}
    hm = {"label": LABEL, "study": cfg.get("study"), "n_configs": len(runs), "n_cumulative": cfg.get("n_cumulative"),
          "window": [str(pd.Timestamp(inp.days[inp.window][0]).date()), str(pd.Timestamp(inp.days[inp.window][-1]).date())],
          "n_rows": int(inp.window.sum()), "cpcv": cfg["cpcv"], "cost_version": cp_.version,
          "cost_multiples": [float(m) for m in cfg["cost_multiples"]],
          "impact_note": "no sqrt / Almgren impact term: EOD chains carry no reliable volume (INFRA-A-000014)",
          "model": cfg.get("model"), "blocks": holds, "exp_hold_calendar": exp_hold,
          "configs": [{"id": c["id"], "H": c["H"], "R": c["R"], "config_hash": config_hash(c)} for c in cfg["configs"]],
          "g1_reproduction": g1_rep, "g1_rowwise": g1_row, **ev, "decomposition": decomp,
          "spread_surface": spread_surface(inp.chain.df), "integer_es": integer_es(g1, holds["H22"]),
          "exp_split": {r.cid: exp_split(r, holds["EXP"]) for r in runs if r.H == "EXP"},
          "premium_line": prem, "clauses": clauses(ev["cells"], prem, decomp),
          "qualify_rules": cfg.get("qualify_rules")}
    t_eval = time.time() - t0
    write_json(out / "heatmap.json", hm)
    tr = pd.concat([r.trades.assign(config=r.cid) for r in runs])
    tr.to_parquet(out / "trades.parquet")
    notes = out / "notes.md"                          # hand-written reading of the run, appended verbatim
    (out / "summary.md").write_text(summary_md(hm) + ("\n" + notes.read_text() if notes.exists() else ""))
    man.update({"status": "complete", "run_id": run_id, "g1_reproduction": g1_rep, "g1_rowwise": g1_row,
                "wall_s": {"inputs": round(t_inputs, 1), "paths": round(t_paths, 1), "rules": round(t_rules, 1),
                           "evaluate": round(t_eval, 1), "total": round(time.time() - t_start + t_inputs, 1)},
                "rss": {"peak_gb": round(peak_rss_gb(), 3)},
                "outputs": ["heatmap.json", "trades.parquet", "summary.md", "variant_log.jsonl"],
                "verdict": hm["qualify"]["verdict"]})
    write_json(out / "manifest.json", man)
    return hm, man


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--configs", default="src/volagent/configs_round2.yaml")
    ap.add_argument("--out", default="research/2026-11-16-vol-round2/run")
    ap.add_argument("--no-rowwise", action="store_true", help="skip the row-wise G1 check against payoffs.p1_straddle")
    a = ap.parse_args(argv)
    cfg = load_configs(a.configs)
    out = Path(a.out)
    check_study_cap(cfg, out)                         # refuse before reading anything
    t0 = time.time()
    inp = load_inputs(tuple(cfg["window"]))
    hm, man = run_study(cfg, a.configs, out, inp, rowwise=not a.no_rowwise, t_inputs=time.time() - t0)
    one = {q["config"]: q["fails"] for q in hm["qualify"]["per_config"]}
    print(json.dumps({"g1": hm["g1_reproduction"]["got"], "verdict": hm["qualify"]["verdict"], "fails": one,
                      "wall_s": man["wall_s"], "rss": man["rss"]}, indent=1))
    return 0


if __name__ == "__main__":   # pragma: no cover
    sys.exit(main())
