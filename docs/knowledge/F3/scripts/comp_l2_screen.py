"""COMP-L2: the pre-committed component screen of BOOK-000001 line L2 (unscored; no trial id; ledger note seq 250 opened).
Brief: docs/decisions/2026-11-23-comp-l2-brief.md (ruling (a) granted 2026-11-22). Card: research/2026-11-22-book/cards/
hypothesis_L2-vx-second-fwdvar.md section K, reproduced VERBATIM below (R2: committed before the first store read; no
constant edited after commit 1). Computes exactly the five K lines (K0-c, K1, K1-b, K2, K3) and the "reported, no
verdict" lines; nothing else (R3). Every Store.as_of of this script goes through CappedStore, which refuses any
T >= 2018-01-01 00:00:00 UTC (R1); the script's own reads are at T = D + 1 day 15:00 UTC (the K0 script's instant,
D <= 2017-12-29) or at T = 2017-12-31 23:59:59 UTC; the order-only engine run reads at the config's own end instant.
Never read: pnl_daily, positions, summary / stats values other than the order and fill counts (R5).

Usage (after the idle gate): uv run python docs/knowledge/F3/scripts/comp_l2_screen.py --run-dir <scratch dir>

=== The card's section K, verbatim (research/2026-11-22-book/cards/hypothesis_L2-vx-second-fwdvar.md on master) ===

## §K Pre-committed component lines (Implementer, explore block 2013-05-20..2017-12-31 for VX objects, `Store.as_of` with T ≤ 2017-12-31 23:59:59 UTC in every call, committed in this card before the script; unscored; STOP binding; runs only on the owner's ruling (a) — PENDING; A1–A4 applied)

Weekly sample: ISO weeks; D = the last NYSE session of the week (as the K0 script); `_second` valid rows only.

| line | definition | threshold | seen before? |
|---|---|---|---|
| K0-c asynchrony | share of the variance of weekly Δdev_second explained (OLS R²) by the ES move 15:15–16:00 ET of D (the settle-to-chain gap, R-Micro-003) | < 20 % | **no** (the one K0 line INFRA-A could not compute) |
| K1 mechanism (mark-free, settle to settle — the mechanism line, not the rule's P&L) | regress the 4-week-ahead settle-to-settle change of the contract designated *second* on D (ΔF = F(D+4w) − F(D), VIX points, same contract) on dev_second(D), NW(4), 2013-05-20..2017-12-31 (≈ 200 valid weeks, overlapping 4-week horizons) | t ≤ −2 (richer VX → lower VX) | **no** |
| K1-b long leg | weeks with dev_second ≤ expanding mean − 1 sd (≥ 250 valid sessions, i.e. 2015-03-30..2017-12-31: ≈ 140 weeks, ≈ 20 such weeks, overlapping 4-week holds; A4): NW(4) mean ΔF over 4 weeks | > 0 (sign) | **no** |
| K2 cost (the rule's own fills; A2) | over the weeks the rule enters (|z| ≥ 1 when flat, 2015-03-30..2017-12-31: ≈ 140 weeks, ≈ 45 entries, overlapping holds; A4): NW(4) mean of −sign(z)·[open(first Cboe row after the roll-week decision) − open(first Cboe row after the entry decision)]·1000·4 lots, in USD — Tuesday open to Tuesday open, the rule's P&L, not settle to settle | ≥ 3 × the 4-lot round trip ≈ $1,920 (costs-1.4.0: 8 sides × ≈ $80; i.e. a captured move ≥ 0.48 VIX points) | **no** |
| K3 tail signs (A1: explore-block dates only) | the position the rule holds at the open of **2015-08-24 and 2016-06-27** (the Brexit Monday), i.e. decided at the preceding Monday's decision | STOP if SHORT on both | **no** |
| reported, no verdict | second-contract β̂ at 2017-12-31 with 4 lots; share of weeks with a valid z; in-market share of weeks; count of roll-week exits; the per-week table (CSV) | — | no |
| reported from the **scored run** (book card), never read in the screen | the rule's positions at the open of 2018-02-05, 2020-02-24 and 2024-08-05 (the last is NaN → the position is whatever was held, without the 149 USD chains) | — | no |

STOP if K0-c, K1 or K2 fails, or K3 trips. A failed screen is a failure-library entry with its own
`do_not_retry_unless`. Coverage and persistence of the second contract are **not** lines: they are known. No read of
any date after 2017-12-31 in the screen (H2 rule 5 as a rule on the Implementer; the rule-5(b) transcript scan runs on
the session).

=== end of the verbatim block ===
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))
from src.backtest.event_driven import run  # noqa: E402
from src.data.store import Store  # noqa: E402
from src.etl import sessions as ses  # noqa: E402
from src.features import fwdvar  # noqa: E402
from src.features import runtime as rt  # noqa: E402
from src.strategies.l2_vx_second_fwdvar import strategy as mod  # noqa: E402

# ---------------------------------------------------------------------------- constants (all from the card / brief)
CAP = pd.Timestamp("2017-12-31T23:59:59Z")              # R1 / R5: the T of every direct read of this script
LIMIT = pd.Timestamp("2018-01-01T00:00:00Z")            # R1 guard: no Store.as_of at or after this instant
START, END = dt.date(2013, 5, 20), dt.date(2017, 12, 31)   # explore block (K0-c, K1)
K1B_START = dt.date(2015, 3, 30)                        # K1-b / K2 window start (the 250th valid session)
EVAL_OFFSET = pd.Timedelta(days=1, hours=15)            # the K0 script's instant: D + 1 day 15:00 UTC
MIN_HISTORY = 250                                       # expanding moments defined from the 250th valid value
NW_LAGS = 4                                             # Newey-West lags
HORIZON_WEEKS = 4                                       # dF = F(D+4w) - F(D)
K0C_MAX_R2 = 0.20                                       # K0-c PASS iff R^2 < 0.20
K1_MAX_T = -2.0                                         # K1 PASS iff t <= -2
K2_MIN_USD = 1920.0                                     # K2 PASS iff NW(4) mean >= 1,920 USD (3 x the 4-lot round trip)
K3_DATES = (dt.date(2015, 8, 24), dt.date(2016, 6, 27))  # K3: STOP iff SHORT on both
LOTS = 4                                                # the card's lots (K2: x 4 lots)
VX_PV = 1000.0                                          # VX multiplier (configs/costs.yaml)
ES = "ES.c.0"
ES_T0, ES_T1 = dt.time(15, 15), dt.time(15, 59)          # ES move: open of the 15:15 ET bar -> close of the bar ending 16:00 ET
NY = "America/New_York"
CONFIG = REPO / "configs" / "backtest_l2_screen_2013_2017.yaml"
COSTS = REPO / "configs" / "costs.yaml"
OUT_DIR = REPO / "docs" / "knowledge" / "F3" / "scripts"
OUT_MD = OUT_DIR / "comp_l2_out.md"
OUT_CSV = OUT_DIR / "comp_l2_weekly.csv"
NAN = float("nan")


class CappedStore(Store):
    """R1: every as_of of this session must be before 2018-01-01 00:00:00 UTC (the screen config's end instant
    2017-12-31 23:59:59.999999 UTC included); anything else raises before touching the store."""

    def as_of(self, T: object, instruments: Any = None, fields: Any = None, *, table: str | None = None) -> pd.DataFrame:
        t = pd.Timestamp(T)  # type: ignore[arg-type]
        t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
        if t >= LIMIT:
            raise RuntimeError(f"R1 breach refused: Store.as_of at {t} (limit {LIMIT})")
        return super().as_of(T, instruments, fields, table=table)


# ---------------------------------------------------------------------------- statistics (one definition each)
def nw_ols(y: np.ndarray, X: np.ndarray, lags: int) -> tuple[np.ndarray, np.ndarray, float]:
    """OLS of y on X (X includes the constant column); Newey-West (Bartlett, ``lags``) standard errors, no
    small-sample correction. Returns (beta, t, R^2)."""
    y = np.asarray(y, float)
    X = np.asarray(X, float)
    n, k = X.shape
    xtx_inv = np.linalg.inv(X.T @ X)
    beta = xtx_inv @ X.T @ y
    e = y - X @ beta
    xe = X * e[:, None]
    S = xe.T @ xe
    for l in range(1, lags + 1):
        w = 1.0 - l / (lags + 1.0)
        G = xe[l:].T @ xe[:-l]
        S += w * (G + G.T)
    V = xtx_inv @ S @ xtx_inv
    se = np.sqrt(np.diag(V))
    sst = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - float((e ** 2).sum()) / sst if sst > 0 else NAN
    return beta, beta / se, r2


# ---------------------------------------------------------------------------- the weekly sample (as the K0 script)
def iso_key(d: dt.date) -> tuple[int, int]:
    return d.isocalendar()[:2]


def weekly_sample(days: list[dt.date]) -> list[dt.date]:
    """D = the last NYSE session of each ISO week (scripts/infra_a_000020_fwdvar_k0.py)."""
    wk = pd.Series(days, index=pd.DatetimeIndex(days)).groupby(lambda d: d.isocalendar()[:2]).last().sort_values()
    return [pd.Timestamp(x).date() for x in wk]


def eval_T(D: dt.date) -> pd.Timestamp:
    return pd.Timestamp(D).tz_localize("UTC") + EVAL_OFFSET


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True, help="scratch directory for the order-only run (orders / fills parquet)")
    a = ap.parse_args(argv)
    t_wall = time.perf_counter()
    store = CappedStore(REPO / "data" / "canonical")
    rt.configure(store)
    snap = store.snapshots()[-1]
    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    assert pd.Timestamp(str(cfg["end"]), tz="UTC") + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1) < LIMIT
    contracts = sorted(e["name"] for e in cfg["instruments"] if isinstance(e, dict))
    log: list[str] = []

    def P(s: str = "") -> None:
        print(s, flush=True)
        log.append(s)

    # ------------------------------------------------------------------ 1. the feature on every session (runtime)
    days = ses.trading_days("SPX", START, END)
    t0 = time.perf_counter()
    dev_daily: dict[dt.date, float] = {}
    for D in days:
        dev_daily[D] = rt.offline(mod.FEATURE, eval_T(D), "VX")
    P(f"feature {mod.FEATURE} through src/features/runtime.offline at T = D + 1 day 15:00 UTC on {len(days)} sessions "
      f"{days[0]}..{days[-1]} (last T {eval_T(days[-1])}): {sum(np.isfinite(v) for v in dev_daily.values())} valid; "
      f"{time.perf_counter() - t0:.0f} s")
    # expanding moments over the valid values up to and including D (sample sd), defined from the 250th valid value
    mom: dict[dt.date, tuple[int, float, float]] = {}
    vals: list[float] = []
    for D in days:
        v = dev_daily[D]
        if np.isfinite(v):
            vals.append(v)
        n = len(vals)
        if n >= MIN_HISTORY:
            arr = np.asarray(vals)
            mom[D] = (n, float(arr.mean()), float(arr.std(ddof=1)))
    first_def = next((D for D in days if D in mom), None)
    P(f"expanding moments defined from the {MIN_HISTORY}th valid value: first session {first_def}")

    weeks = weekly_sample(days)
    by_key = {iso_key(D): D for D in weeks}

    def d_plus(D: dt.date, w: int) -> dt.date | None:
        monday = D - dt.timedelta(days=D.weekday()) + dt.timedelta(weeks=w)
        return by_key.get(iso_key(monday))

    # ------------------------------------------------------------------ 2. VX Cboe rows (settle null -> close; opens)
    vx = store.as_of(CAP, contracts, ["open", "close", "settle"], table="futures_daily")
    vx = vx[vx["source"].astype(str).str.startswith(fwdvar.CBOE_SOURCE_PREFIX)].copy()
    vx["date"] = pd.to_datetime(vx["event_time"], utc=True).dt.date
    vx = vx.sort_values(["instrument_id", "event_time"], kind="mergesort")
    vx["F"] = np.where(vx["settle"].notna(), vx["settle"].astype(float), vx["close"].astype(float))
    F = {(i, d): float(f) for i, d, f in zip(vx["instrument_id"].astype(str), vx["date"], vx["F"]) if np.isfinite(f)}
    opens = {i: g[["date", "open"]].reset_index(drop=True) for i, g in vx.groupby(vx["instrument_id"].astype(str))}
    P(f"futures_daily Cboe rows read at T = {CAP} for {len(contracts)} VX.F contracts: {len(vx)} rows "
      f"{vx['date'].min()}..{vx['date'].max()}")

    def open_after(inst: str, d: dt.date) -> tuple[dt.date, float] | None:
        g = opens.get(inst)
        if g is None:
            return None
        g = g[g["date"] > d]
        g = g[g["open"].notna()]
        if not len(g):
            return None
        return g["date"].iloc[0], float(g["open"].iloc[0])

    # ------------------------------------------------------------------ 3. ES move 15:15 -> 16:00 ET of D (bars_1m)
    bars = store.as_of(CAP, ES, ["open", "close", "contract_id"], table="bars_1m")
    loc = pd.to_datetime(bars["event_time"], utc=True).dt.tz_convert(NY)
    bars = bars.assign(date=loc.dt.date, tod=loc.dt.time)
    b0 = bars[bars["tod"] == ES_T0].set_index("date")
    b1 = bars[bars["tod"] == ES_T1].set_index("date")
    P(f"bars_1m {ES} read at T = {CAP}: {len(bars)} bars; bars labelled {ES_T0} ET: {len(b0)}, {ES_T1} ET: {len(b1)}")

    def es_move(D: dt.date) -> float:
        if D not in b0.index or D not in b1.index:
            return NAN
        r0, r1 = b0.loc[D], b1.loc[D]
        if isinstance(r0, pd.DataFrame) or isinstance(r1, pd.DataFrame):
            return NAN
        c0, c1 = r0["contract_id"], r1["contract_id"]
        if pd.notna(c0) and pd.notna(c1) and int(c0) != int(c1):
            return NAN
        return float(r1["close"]) - float(r0["open"])

    # ------------------------------------------------------------------ 4. the weekly table
    rows: list[dict[str, Any]] = []
    for D in weeks:
        dev = dev_daily[D]
        sec = mod.contract_name(fwdvar.designate(np.datetime64(D))[1])
        D4 = d_plus(D, HORIZON_WEEKS)
        f0 = F.get((sec, D), NAN)
        f4 = F.get((sec, D4), NAN) if D4 is not None else NAN
        m = mom.get(D)
        rows.append({"D": D, "dev_second": dev, "contract": sec, "F_D": f0, "D_4w": D4, "F_D4w": f4,
                     "dF_4w": f4 - f0 if np.isfinite(f0) and np.isfinite(f4) else NAN,
                     "es_move_1515_1600": es_move(D),
                     "n_valid": m[0] if m else NAN, "exp_mean": m[1] if m else NAN, "exp_sd": m[2] if m else NAN})
    wk = pd.DataFrame(rows)
    valid = np.isfinite(wk["dev_second"].to_numpy())
    P(f"weekly sample: {len(wk)} ISO weeks {wk['D'].iloc[0]}..{wk['D'].iloc[-1]}, valid dev_second {int(valid.sum())}")

    # ------------------------------------------------------------------ K0-c
    ddev = wk["dev_second"].to_numpy() - np.r_[NAN, wk["dev_second"].to_numpy()[:-1]]   # adjacent weeks
    esm = wk["es_move_1515_1600"].to_numpy()
    n_es_missing = int(np.isnan(esm).sum())
    m0 = np.isfinite(ddev) & np.isfinite(esm)
    _, _, k0c_r2 = nw_ols(ddev[m0], np.c_[np.ones(m0.sum()), esm[m0]], 0)
    k0c = "PASS" if k0c_r2 < K0C_MAX_R2 else "FAIL"
    P(f"K0-c: n {int(m0.sum())} (adjacent valid weeks with an ES bar pair; weeks without the 15:15/15:59 ET bars: "
      f"{n_es_missing}); R^2 {k0c_r2:.4f}; threshold < {K0C_MAX_R2}; {k0c}")

    # ------------------------------------------------------------------ K1
    m1 = valid & np.isfinite(wk["dF_4w"].to_numpy())
    n_no_f4 = int((valid & ~np.isfinite(wk["dF_4w"].to_numpy())).sum())
    b1v, t1v, r2_1 = nw_ols(wk["dF_4w"].to_numpy()[m1], np.c_[np.ones(m1.sum()), wk["dev_second"].to_numpy()[m1]], NW_LAGS)
    k1 = "PASS" if t1v[1] <= K1_MAX_T else "FAIL"
    P(f"K1: n {int(m1.sum())} (valid weeks with a settle at D+4w; valid weeks dropped for no settle at D+4w: {n_no_f4}); "
      f"slope {b1v[1]:+.4f} VIX pt per pt of dev, NW({NW_LAGS}) t {t1v[1]:+.3f}; threshold t <= {K1_MAX_T}; {k1}")

    # ------------------------------------------------------------------ K1-b
    inwin = (wk["D"] >= K1B_START) & (wk["D"] <= END)
    thr = wk["exp_mean"].to_numpy() - wk["exp_sd"].to_numpy()
    low = inwin.to_numpy() & valid & np.isfinite(thr) & (wk["dev_second"].to_numpy() <= thr)
    m1b = low & np.isfinite(wk["dF_4w"].to_numpy())
    if m1b.sum() >= 2:
        b1b, t1b, _ = nw_ols(wk["dF_4w"].to_numpy()[m1b], np.ones((int(m1b.sum()), 1)), NW_LAGS)
        k1b_mean, k1b_t = float(b1b[0]), float(t1b[0])
    else:
        k1b_mean, k1b_t = NAN, NAN
    k1b = "PASS" if k1b_mean > 0 else "FAIL"
    P(f"K1-b: low weeks {int(low.sum())} of {int((inwin.to_numpy() & valid).sum())} valid weeks {K1B_START}..{END}, with dF "
      f"{int(m1b.sum())}; NW({NW_LAGS}) mean dF {k1b_mean:+.4f} VIX pt (t {k1b_t:+.3f}); threshold > 0; {k1b} (reported, not a STOP line)")

    # ------------------------------------------------------------------ 5. the order-only engine run
    run_dir = Path(a.run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    s = mod.STRATEGY(size_mult=1.0)
    t0 = time.perf_counter()
    res = run(s, snap, str(CONFIG), 1, store=store)
    eng_wall = time.perf_counter() - t0
    res.orders.to_parquet(run_dir / "orders.parquet")
    res.fills.to_parquet(run_dir / "fills.parquet")
    n_orders, n_fills, n_rej = len(res.orders), len(res.fills), int(res.stats["n_rejected"])
    del res
    orders = pd.read_parquet(run_dir / "orders.parquet")
    fills = pd.read_parquet(run_dir / "fills.parquet")
    P(f"order-only run: config {CONFIG.name} ({cfg['start']}..{cfg['end']}), seed 1, size_mult 1.0, snapshot {snap}; "
      f"engine wall {eng_wall / 60:.1f} min; n_orders {n_orders}, n_fills {n_fills}, n_rejected {n_rej}; "
      f"run dir files: {sorted(p.name for p in run_dir.iterdir())}")
    orders["submit_ts"] = pd.to_datetime(orders["submit_ts"], utc=True)
    orders["date"] = orders["submit_ts"].dt.tz_convert(NY).dt.date
    l2 = orders[(orders["tag"].astype(str) == mod.VX_TAG) & orders["instrument"].astype(str).str.startswith(mod.VX_PREFIX)]
    status = l2["status"].astype(str).value_counts().to_dict()
    l2f = l2[l2["status"].astype(str) == "filled"].sort_values(["submit_ts", "instrument"], kind="mergesort")
    sgn = np.where(l2f["side"].astype(str).str.lower().isin(["buy", "b", "1"]), 1, -1)
    l2f = l2f.assign(signed=sgn * l2f["qty"].astype(int))
    P(f"VX orders tagged {mod.VX_TAG}: {len(l2)} (status {status}); fills tagged {mod.VX_TAG}: "
      f"{int((fills['tag'].astype(str) == mod.VX_TAG).sum())}, hedge fills tagged {mod.HEDGE_TAG}: "
      f"{int((fills['tag'].astype(str) == mod.HEDGE_TAG).sum())}")
    bad_qty = sorted(set(l2f["qty"].astype(int)) - {LOTS})
    if bad_qty:
        raise SystemExit(f"cannot compute K2 as written: an L2 VX order has qty {bad_qty}, not {LOTS} lots")

    # ------------------------------------------------------------------ K2
    trips: list[dict[str, Any]] = []
    n_open_no_close = 0
    for inst, g in l2f.groupby("instrument", sort=False):
        g = g.sort_values("submit_ts", kind="mergesort")
        recs = list(g.itertuples(index=False))
        i = 0
        while i < len(recs):
            o = recs[i]
            sign_z = +1 if o.signed < 0 else -1          # sell = short (z >= +1), buy = long (z <= -1)
            c = next((r for r in recs[i + 1:] if np.sign(r.signed) == -np.sign(o.signed)), None)
            if not (K1B_START <= o.date <= END):
                i = i + 2 if c is not None else i + 1
                continue
            if c is None:
                n_open_no_close += 1
                i += 1
                continue
            oe, oc = open_after(str(inst), o.date), open_after(str(inst), c.date)
            trips.append({"contract": str(inst), "entry_decision": o.date, "side": "short" if sign_z > 0 else "long",
                          "entry_open_date": oe[0] if oe else None, "entry_open": oe[1] if oe else NAN,
                          "close_decision": c.date, "close_open_date": oc[0] if oc else None, "close_open": oc[1] if oc else NAN,
                          "captured_usd": (-sign_z * (oc[1] - oe[1]) * VX_PV * LOTS) if (oe and oc) else NAN})
            i += 2
    tr = pd.DataFrame(trips).sort_values("entry_decision", kind="mergesort") if trips else pd.DataFrame()
    n_no_open = int(tr["captured_usd"].isna().sum()) if len(tr) else 0
    cap_ok = tr[tr["captured_usd"].notna()] if len(tr) else tr
    if len(cap_ok) >= 2:
        bk, tk, _ = nw_ols(cap_ok["captured_usd"].to_numpy(float), np.ones((len(cap_ok), 1)), NW_LAGS)
        k2_mean, k2_t = float(bk[0]), float(tk[0])
    else:
        k2_mean, k2_t = NAN, NAN
    k2 = "PASS" if k2_mean >= K2_MIN_USD else "FAIL"
    costs = yaml.safe_load(COSTS.read_text(encoding="utf-8"))
    vxc = costs["instruments"]["VX"]
    hs = float(vxc["half_spread_ticks"]["rth_open"]["value"]) * float(vxc["tick_size"]) * float(vxc["multiplier"])
    fees = sum(float(v["value"]) for v in vxc["fees_per_contract_per_side"].values())
    per_side = hs + fees
    rt_4lot = 2 * LOTS * per_side
    P(f"K2: entries {len(cap_ok)} (entry decisions {K1B_START}..{END} with a closing decision inside the window; "
      f"entries without a closing decision inside the window: {n_open_no_close}; without a readable open: {n_no_open}); "
      f"NW({NW_LAGS}) mean captured {k2_mean:+,.2f} USD per 4-lot trip (t {k2_t:+.3f}); threshold >= {K2_MIN_USD:,.0f} USD; {k2}")
    P(f"K2 round trip read from configs/costs.yaml ({costs['version']}): per side per contract at rth_open = half spread "
      f"{vxc['half_spread_ticks']['rth_open']['value']} ticks x {vxc['tick_size']} x {vxc['multiplier']} = {hs:.2f} USD + fees "
      f"{' + '.join(str(v['value']) for v in vxc['fees_per_contract_per_side'].values())} = {fees:.2f} USD -> {per_side:.2f} USD "
      f"(impact excluded: sqrt_Y1 is order/ADV dependent, not a constant); 4-lot round trip = 8 sides x {per_side:.2f} = "
      f"{rt_4lot:,.2f} USD; 3 x = {3 * rt_4lot:,.2f} USD; the card's pre-committed threshold is {K2_MIN_USD:,.0f} USD "
      f"(8 sides x about 80 USD x 3)")

    # ------------------------------------------------------------------ K3
    k3: dict[dt.date, tuple[int, dict[str, int]]] = {}
    for d in K3_DATES:
        cut = pd.Timestamp(dt.datetime.combine(d, dt.time(9, 30))).tz_localize(NY).tz_convert("UTC")
        before = l2f[l2f["submit_ts"] < cut]
        per = before.groupby("instrument")["signed"].sum()
        per = {str(k): int(v) for k, v in per.items() if int(v) != 0}
        k3[d] = (int(before["signed"].sum()), per)
    both_short = all(v[0] < 0 for v in k3.values())
    k3v = "STOP" if both_short else "PASS"
    P("K3: " + "; ".join(f"VX position at the open of {d}: net {v[0]:+d} lots {v[1] or '(flat)'}" for d, v in k3.items())
      + f"; STOP iff SHORT on both; {k3v}")

    # ------------------------------------------------------------------ reported, no verdict (DIAG of the run)
    w = mod.DIAG[s.diag_id]["weekly"]
    rec_dates = [dt.date.fromisoformat(r["date"]) for r in w]
    last17 = max((r for r, d in zip(w, rec_dates) if d <= END), key=lambda r: r["date"])
    beta_last = last17["beta"]
    inw = [r for r, d in zip(w, rec_dates) if K1B_START <= d <= END]
    n_validz = sum(1 for r in inw if r["z"] == r["z"])
    n_inmkt = sum(1 for r in inw if r["vx_target"])
    n_roll_exit = 0
    prev: dict[str, int] = {}
    for r in w:
        if r["roll_week"] and prev:
            n_roll_exit += 1
        prev = r["vx_target"]
    P(f"reported: beta_hat at the last weekly decision of 2017 ({last17['date']}): "
      f"{'undefined' if beta_last is None else f'{beta_last:+.4f}'} per lot (n_pairs {last17['n_pairs']}); weekly decisions "
      f"{K1B_START}..{END}: {len(inw)}, with a valid z {n_validz} ({n_validz / len(inw):.3f}), in market {n_inmkt} "
      f"({n_inmkt / len(inw):.3f}); roll-week exits (whole run) {n_roll_exit}")

    # per-week CSV: the decision of the ISO week after D carries D's chain (Monday 09:31 ET sees Friday's chain / VX row)
    wk_sorted = sorted(weeks)
    dec_by_D: dict[dt.date, dict[str, Any]] = {}
    for r, d in zip(w, rec_dates):
        j = np.searchsorted(np.array(wk_sorted), d, side="left") - 1   # the latest D strictly before the decision date
        if j >= 0:
            dec_by_D[wk_sorted[j]] = r
    csv = pd.DataFrame({
        "D": wk["D"], "dev_second": wk["dev_second"],
        "z": [dec_by_D[D]["z"] if D in dec_by_D else NAN for D in wk["D"]],
        "contract": wk["contract"], "F_D": wk["F_D"], "dF_4w": wk["dF_4w"],
        "in_market": [int(bool(dec_by_D[D]["vx_target"])) if D in dec_by_D else -1 for D in wk["D"]],
        "action": [dec_by_D[D]["action"] if D in dec_by_D else "" for D in wk["D"]],
    })
    csv.to_csv(OUT_CSV, index=False, float_format="%.6f")

    # ------------------------------------------------------------------ verdict and output
    screen = "PASS" if all(v == "PASS" for v in (k0c, k1, k2, k3v)) else "STOP"
    wall = time.perf_counter() - t_wall
    L = ["# COMP-L2 component screen of BOOK-000001 line L2: output", "",
         f"Script `docs/knowledge/F3/scripts/comp_l2_screen.py` (header = the card's section K verbatim, committed before the first "
         f"store read); brief `docs/decisions/2026-11-23-comp-l2-brief.md`; opening ledger note seq 250. Snapshot {snap}. "
         f"Every Store.as_of of this script at T = D + 1 day 15:00 UTC (feature, D <= {days[-1]}) or T = {CAP} (futures_daily, "
         f"bars_1m), guarded by CappedStore (refuses T >= {LIMIT}); the order-only engine run of `{CONFIG.name}` "
         f"({cfg['start']}..{cfg['end']}, seed 1, size_mult 1.0) reads at its own end instant 2017-12-31 23:59:59.999999 UTC. "
         f"Wall time {wall / 60:.1f} min (engine {eng_wall / 60:.1f} min).", "",
         "| line | definition as read | sample size | measured value | threshold | verdict |", "|---|---|---|---|---|---|",
         f"| K0-c asynchrony | OLS R^2 of weekly d(dev_second) (adjacent ISO weeks, both valid) on the ES.c.0 move of D = close of the "
         f"bars_1m bar labelled 15:59 ET (the 16:00 ET print; bars are labelled by their open minute) minus open of the bar labelled "
         f"15:15 ET, 2013-05-20..2017-12-31 | {int(m0.sum())} weeks (ES bar pair missing on {n_es_missing} weeks) | R^2 = {k0c_r2:.4f} | < {K0C_MAX_R2} | {k0c} |",
         f"| K1 mechanism | OLS of dF = F(D+4w) - F(D) (the contract designated second on D; F = Cboe settle, null -> close; D+4w = the D of "
         f"the ISO week four weeks later; no settle at D+4w -> dropped) on dev_second(D), NW({NW_LAGS}) t of the slope, 2013-05-20..2017-12-31 "
         f"| {int(m1.sum())} weeks ({n_no_f4} valid weeks dropped) | slope {b1v[1]:+.4f}, t = {t1v[1]:+.3f} | t <= {K1_MAX_T:.0f} | {k1} |",
         f"| K1-b long leg | weeks {K1B_START}..{END} with dev_second(D) <= expanding mean - 1 expanding sd (valid daily values up to and "
         f"including D, sample sd, defined from the {MIN_HISTORY}th valid value = {first_def}): NW({NW_LAGS}) mean of dF (same dF as K1) "
         f"| {int(m1b.sum())} low weeks of {int((inwin.to_numpy() & valid).sum())} valid | mean dF = {k1b_mean:+.4f} VIX pt (t {k1b_t:+.3f}) | > 0 | {k1b} (reported; not a STOP line) |",
         f"| K2 cost | per L2 VX entry decision {K1B_START}..{END} with its closing decision inside the window: -sign(z) x [open of the first "
         f"Cboe row dated after the closing decision date - open of the first Cboe row dated after the entry decision date] x {VX_PV:.0f} x "
         f"{LOTS} lots, USD; NW({NW_LAGS}) mean | {len(cap_ok)} entries ({n_open_no_close} without a closing decision in the window dropped) "
         f"| mean = {k2_mean:+,.2f} USD (t {k2_t:+.3f}) | >= {K2_MIN_USD:,.0f} USD | {k2} |",
         f"| K3 tail signs | cumulative signed VX quantity of the L2 orders with submit_ts < 09:30 ET of the date | 2 dates | "
         + "; ".join(f"{d}: {v[0]:+d}" for d, v in k3.items()) + f" | STOP iff SHORT on both | {k3v} |", "",
         f"**Screen verdict: {screen}** (PASS iff K0-c PASS and K1 PASS and K2 PASS and K3 PASS; K1-b does not bind).", "",
         "## Reported, no verdict", "",
         f"- beta_hat at the last weekly decision of 2017 ({last17['date']}): {'undefined' if beta_last is None else f'{beta_last:+.4f}'} "
         f"per lot (1-lot slope; n_pairs {last17['n_pairs']}).",
         f"- weekly decisions {K1B_START}..{END}: {len(inw)}; with a valid z: {n_validz} ({n_validz / len(inw):.3f}); in market: "
         f"{n_inmkt} ({n_inmkt / len(inw):.3f}).",
         f"- roll-week exits (a contract held at the roll-week decision, whole run): {n_roll_exit}.",
         f"- per-week table: `docs/knowledge/F3/scripts/comp_l2_weekly.csv` ({len(csv)} rows: D, dev_second, z, contract, F_D, dF_4w, in_market (1/0; -1 = no weekly decision record), action).", "",
         "## K3 detail", ""]
    L += [f"- {d}: net {v[0]:+d} lots; by contract {v[1] or '(flat)'}" for d, v in k3.items()]
    L += ["", "## K2 detail: the opens read (Store.as_of T = 2017-12-31 23:59:59 UTC, futures_daily, Cboe rows, field open)", "",
          "| contract | side | entry decision | entry open date | entry open | close decision | close open date | close open | captured USD |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in (tr.itertuples(index=False) if len(tr) else []):
        L.append(f"| {r.contract} | {r.side} | {r.entry_decision} | {r.entry_open_date} | {r.entry_open:.4f} | {r.close_decision} | "
                 f"{r.close_open_date} | {r.close_open:.4f} | {r.captured_usd:+,.2f} |")
    L += ["", "## Run and log", "", f"- order-only run dir files: {sorted(p.name for p in run_dir.iterdir())}; n_orders {n_orders}, "
          f"n_fills {n_fills}, n_rejected {n_rej}; L2 VX orders {len(l2)} (status {status}).", "", "```"] + log + ["```", ""]
    OUT_MD.write_text("\n".join(L), encoding="utf-8")
    P(f"\nSCREEN VERDICT: {screen}  (K0-c {k0c}, K1 {k1}, K1-b {k1b} [reported], K2 {k2}, K3 {k3v}); wall {wall / 60:.1f} min; "
      f"wrote {OUT_MD.relative_to(REPO)} and {OUT_CSV.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
