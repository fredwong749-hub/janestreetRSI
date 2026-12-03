"""F3-000003 falsification (debate 3, R3, Lead). Store.as_of only (via f3_lib); not a backtest, not a strategy.
Written AFTER the Proposer's R1 card (commit e35bca8) and the Critic's R2 KILL rules K1-K10 (commit 3331305); nothing
in those commits was changed once this script existed.

State (R1, exact_change 1-2): P_D = settle_D(C) - E_D[VIX_T(C)], E_D[VIX_T] = exp(a_h + b_h ln VIX_D + s_h^2 / 2) from an
expanding-window OLS of ln VIX_{t+h} on ln VIX_t over pairs with t+h <= D (VIX closes from 1990-01-02, >= 1000 pairs,
refit daily, one regression per horizon h = trade dates in (D, T]).
Book (R1, exact_change 3): S = 2 lots, nearest VX.F with >= 10 trade dates to expiry (held until the rule forces a
switch, the V1 convention), decision at settle D acts at the OPEN of D+2, settle-to-settle marks, hysteresis
b_on = +1.0 pt / b_off = 0, two-sided. Grid: G0 unhedged two-sided (CANDIDATE), G1 + ES at the trailing causal 120-day
beta signed with the VX position, G2 one-sided short/flat. Diagnostics: b_on 0.5 / 2.0 (never implemented).
Conventions, costs ($80 per VX side, $10.8 per ES side, 1x/2x/3x) and statistics are those of
f3_000002_counterexample.py (imported), and V1/V4/V7 are re-simulated through the NEW loop as a regression check (T4).
Lines T0-T5 and the KILL rules are the Critic's R2 (d), applied verbatim.
Usage: uv run python docs/knowledge/F3/scripts/f3_000003_premium.py > docs/knowledge/F3/scripts/f3_000003_premium_out.md
Memory < 3 GB (ES 1-minute bars, then SPX bars for the F1 z), wall ~2-3 min.
"""
from __future__ import annotations

import os
import sys
from math import exp, sqrt
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import f3_lib as L  # noqa: E402
import f3_000002_counterexample as C  # noqa: E402  (conventions, es_daily, build, eligible, td_between, stats, simulate)

S = C.S
MIN_TD = C.MIN_TD
START = C.START
END = C.END
COST_VX, COST_ES, ES_PV, BASE = C.COST_VX, C.COST_ES, C.ES_PV, C.BASE
B_ON, B_OFF = 1.0, 0.0
H_MAX = 60
MIN_PAIRS = 1000
T0_DATES = ["2018-01-26", "2018-01-29", "2018-02-01", "2018-02-02", "2018-02-05", "2020-02-14", "2020-02-19", "2020-02-21",
            "2020-02-24", "2020-02-25", "2020-02-27", "2020-02-28", "2020-03-06", "2022-01-03", "2022-01-21", "2024-07-26",
            "2024-08-02", "2024-08-05", "2025-03-28", "2025-04-03", "2025-04-04", "2025-04-08"]


# ----------------------------------------------------------------------------------------------------------- forecast
def vix_forecasts(vix: pd.Series, h_max: int = H_MAX) -> dict[int, pd.DataFrame]:
    """Per horizon h: expanding OLS of ln VIX_{t+h} on ln VIX_t, pairs known at t+h; returns per-date (a, b, s2, n)."""
    lv = np.log(vix.dropna().astype(float))
    out = {}
    for h in range(1, h_max + 1):
        x = lv.shift(h)                      # ln VIX_t, aligned to the pair's known date t+h
        y = lv                               # ln VIX_{t+h}
        ok = x.notna() & y.notna()
        xx, yy = x.where(ok, 0.0), y.where(ok, 0.0)
        n = ok.cumsum().astype(float)
        Sx, Sy = xx.cumsum(), yy.cumsum()
        Sxx, Sxy, Syy = (xx * xx).cumsum(), (xx * yy).cumsum(), (yy * yy).cumsum()
        den = n * Sxx - Sx * Sx
        b = (n * Sxy - Sx * Sy) / den
        a = (Sy - b * Sx) / n
        s2 = (Syy - a * Sy - b * Sxy) / (n - 2)
        f = pd.DataFrame({"a": a, "b": b, "s2": s2, "n": n})
        f[n < MIN_PAIRS] = np.nan
        out[h] = f
    return out


def expected_vix(fc: dict[int, pd.DataFrame], vix: pd.Series, d: pd.Timestamp, h: int) -> float:
    h = int(min(max(h, 1), H_MAX))
    f = fc[h]
    if d not in f.index or pd.isna(f.loc[d, "a"]):
        return np.nan
    return float(np.exp(f.loc[d, "a"] + f.loc[d, "b"] * np.log(vix.loc[d]) + 0.5 * f.loc[d, "s2"]))


def horizon(vix_dates: pd.DatetimeIndex, d: pd.Timestamp, T: pd.Timestamp) -> int:
    """Trade dates in (d, T] on the VIX calendar; beyond the last VIX date, weekdays."""
    last = vix_dates[-1]
    if T <= last:
        return int(((vix_dates > d) & (vix_dates <= T)).sum())
    return int((vix_dates > d).sum()) + int(np.busday_count((last + pd.Timedelta(days=1)).date(), (T + pd.Timedelta(days=1)).date()))


def premium_panel(panel: pd.DataFrame, vix: pd.Series, fc) -> pd.DataFrame:
    """P for every (day, contract) with a settle from START on: settle - E_D[VIX_T], plus h and E."""
    p = panel[(panel["day"] >= START) & panel["settle"].notna()].copy()
    vd = vix.index
    hs, es = [], []
    cache: dict[tuple, float] = {}
    for d, T, s in zip(p["day"], p["expiry"], p["settle"]):
        h = horizon(vd, d, T)
        key = (d, h)
        if key not in cache:
            cache[key] = expected_vix(fc, vix, d, h) if d in vix.index else np.nan
        hs.append(h); es.append(cache[key])
    p["h"] = hs; p["E"] = es; p["P"] = p["settle"] - p["E"]
    return p


# --------------------------------------------------------------------------------------------------------- simulator
def simulate2(days, vix, dmap, cmap, es, k: int, decide, hedge_ratio: float = 0.0) -> dict:
    """The debate-2 loop (f3_000002_counterexample.simulate) with the decision block replaced by ``decide``:
    decide(i, d, tgt_c, row, h) -> sign in {-1, 0, +1} (VX lots = sign * S). ES = sign * S * beta_hat * hedge_ratio,
    re-set only when the VX book changes. Records the held/target contract, the sign and the per-day P."""
    n = len(days)
    pos: dict[str, float] = {}; es_q = 0.0
    pnl_vx = np.zeros(n); pnl_es = np.zeros(n); fills_vx = np.zeros(n); fills_es = np.zeros(n); exposure = np.zeros(n)
    pending: dict[int, dict] = {}
    base_contract = None
    vx_lot_pnl_hist: list[float] = []; es_pnl_hist: list[float] = []
    signs = pd.Series(0.0, index=days); targets = pd.Series("", index=days, dtype=object)
    transitions = pd.Series(0, index=days); roll_switches = pd.Series(0, index=days)
    last_sign = 0.0; last_target = None
    for i, d in enumerate(days):
        if i in pending:
            new = pending.pop(i); tgt = new["vx"]
            for c in set(pos) | set(tgt):
                q_old, q_new = pos.get(c, 0.0), tgt.get(c, 0.0)
                if q_new != q_old:
                    fills_vx[i] += abs(q_new - q_old)
                    row = cmap[c].loc[d] if d in cmap[c].index else None
                    if row is None or pd.isna(row["open"]) or pd.isna(row["settle"]):
                        continue
                    pnl_vx[i] += (q_new - q_old) * (row["settle"] - row["open"]) * L.PV
                    prev_s = cmap[c]["settle"].shift(1).get(d, np.nan)
                    if q_old != 0 and pd.notna(prev_s):
                        pnl_vx[i] += q_old * (row["settle"] - prev_s) * L.PV
                    pos[c] = q_new
                else:
                    if q_old != 0:
                        row = cmap[c].loc[d] if d in cmap[c].index else None
                        prev_s = cmap[c]["settle"].shift(1).get(d, np.nan)
                        if row is not None and pd.notna(row["settle"]) and pd.notna(prev_s):
                            pnl_vx[i] += q_old * (row["settle"] - prev_s) * L.PV
            pos = {c: q for c, q in pos.items() if q != 0}
            es_new = new["es"]
            if es_new != es_q:
                fills_es[i] += abs(es_new - es_q)
                if d in es.index:
                    pnl_es[i] += (es_new - es_q) * (es.loc[d, "close"] - es.loc[d, "open"]) * ES_PV
                    if es_q != 0:
                        pnl_es[i] += es_q * es.loc[d, "pnl_long"]
                es_q = es_new
            else:
                if es_q != 0 and d in es.index:
                    pnl_es[i] += es_q * es.loc[d, "pnl_long"]
        else:
            for c, q in pos.items():
                prev_s = cmap[c]["settle"].shift(1).get(d, np.nan)
                s = cmap[c]["settle"].get(d, np.nan)
                if pd.notna(s) and pd.notna(prev_s):
                    pnl_vx[i] += q * (s - prev_s) * L.PV
            if es_q != 0 and d in es.index:
                pnl_es[i] += es_q * es.loc[d, "pnl_long"]
        exposure[i] = -sum(pos.values())
        if i + 2 >= n:
            continue
        act = days[i + 2]
        t = C.eligible(dmap, days, d, k)
        if t is None:
            continue
        if base_contract is not None and d in cmap[base_contract].index and pd.notna(cmap[base_contract].loc[d, "settle"]) \
                and C.td_between(days, act, pd.Timestamp(base_contract[len("VX.F."):])) >= MIN_TD:
            tgt_c = base_contract
        else:
            tgt_c = t["contract"]
        base_contract = tgt_c
        row = cmap[tgt_c].loc[d]
        h = C.td_between(days, d, row["expiry"])
        sign = float(decide(i, d, tgt_c, row, h))
        signs.iloc[i] = sign; targets.iloc[i] = tgt_c
        if sign != last_sign:
            transitions.iloc[i] = 1
        if last_target is not None and tgt_c != last_target and sign != 0 and last_sign != 0:
            roll_switches.iloc[i] = 1
        last_sign, last_target = sign, tgt_c
        vx_t = {tgt_c: sign * S} if sign != 0 else {}
        es_t = 0.0
        if sign != 0 and hedge_ratio != 0 and d in es.index and len(vx_lot_pnl_hist) >= 120:
            y = np.array(vx_lot_pnl_hist[-120:]); x = np.array(es_pnl_hist[-120:])
            b = np.cov(y, x, ddof=1)[0, 1] / np.var(x, ddof=1) if np.var(x, ddof=1) > 0 else 0.0
            es_t = sign * S * b * hedge_ratio          # short VX (sign -1): short b ES per lot; long VX: long b ES
        last_vx = pending[i + 1]["vx"] if (i + 1) in pending else pos
        last_es = pending[i + 1]["es"] if (i + 1) in pending else es_q
        if last_vx == vx_t and (last_es != 0) == (es_t != 0):
            es_t = last_es
        pending[i + 2] = {"vx": vx_t, "es": es_t}
        prev_s = cmap[tgt_c]["settle"].shift(1).get(d, np.nan)
        if pd.notna(prev_s) and d in es.index and pd.notna(es.loc[d, "pnl_long"]):
            vx_lot_pnl_hist.append(-(row["settle"] - prev_s) * L.PV); es_pnl_hist.append(es.loc[d, "pnl_long"])
    gross = pd.Series(pnl_vx + pnl_es, index=days)
    cost = pd.Series(fills_vx * COST_VX + fills_es * COST_ES, index=days)
    return {"gross": gross, "cost": cost, "gross_vx": pd.Series(pnl_vx, index=days), "gross_es": pd.Series(pnl_es, index=days),
            "fills_vx": fills_vx.sum(), "fills_es": fills_es.sum(), "fills_vx_s": pd.Series(fills_vx, index=days),
            "fills_es_s": pd.Series(fills_es, index=days), "exposure": pd.Series(exposure, index=days), "signs": signs,
            "targets": targets, "transitions": transitions, "roll_switches": roll_switches}


class Hysteresis:
    def __init__(self, P: dict, b_on: float, b_off: float, two_sided: bool):
        self.P, self.b_on, self.b_off, self.two = P, b_on, b_off, two_sided
        self.state = 0.0

    def __call__(self, i, d, tgt_c, row, h):
        p = self.P.get((d, tgt_c), np.nan)
        if pd.isna(p):
            return self.state
        s = self.state
        if s < 0:                                   # short
            if p <= -self.b_on and self.two: s = 1.0
            elif p <= self.b_off: s = 0.0
        elif s > 0:                                 # long
            if p >= self.b_on: s = -1.0
            elif p >= -self.b_off: s = 0.0
        else:
            if p >= self.b_on: s = -1.0
            elif p <= -self.b_on and self.two: s = 1.0
        self.state = s
        return s


# -------------------------------------------------------------------------------------------------------- statistics
def nw_ols(y: np.ndarray, X: np.ndarray, lags: int):
    """OLS with Newey-West (Bartlett) standard errors; X includes the constant column. Returns (beta, t)."""
    XtX_inv = np.linalg.inv(X.T @ X)
    b = XtX_inv @ X.T @ y
    e = y - X @ b
    Xe = X * e[:, None]
    Sm = Xe.T @ Xe
    for l in range(1, lags + 1):
        w = 1.0 - l / (lags + 1.0)
        G = Xe[l:].T @ Xe[:-l]
        Sm += w * (G + G.T)
    V = XtX_inv @ Sm @ XtX_inv
    return b, b / np.sqrt(np.diag(V))


def reg_line(y: pd.Series, x: pd.Series, lags: int, label: str) -> tuple[str, float, float]:
    m = pd.DataFrame({"y": y, "x": x}).dropna()
    X = np.column_stack([np.ones(len(m)), m["x"].to_numpy()])
    b, t = nw_ols(m["y"].to_numpy(), X, lags)
    return (f"| {label} | {len(m)} | {b[0]:.3f} ({t[0]:.2f}) | {b[1]:.3f} ({t[1]:.2f}) |", float(b[1]), float(t[1]))


def in_market_es(net: pd.Series, gross: pd.Series, fills: pd.Series) -> dict:
    """D9 in-market basis (judge ruling 9.10/9.12): days with a fill or nonzero gross PnL; ES97.5 vs 3x their daily vol."""
    im = (fills > 0) | (gross != 0)
    r = (net[im] / BASE)
    if len(r) < 40:
        return {"in_market_frac": float(im.mean()), "es975_ratio": np.nan, "n_active": int(im.sum())}
    es975 = -r[r <= r.quantile(0.025)].mean()
    return {"in_market_frac": float(im.mean()), "es975_ratio": float(es975 / r.std(ddof=1)), "n_active": int(im.sum())}


def top5_gaussian_null(net: pd.Series, n_active: int, seed: int = 0, draws: int = 400) -> float:
    r = net[net != 0]
    if len(r) < 10:
        return np.nan
    mu, sd = r.mean(), r.std(ddof=1)
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(draws):
        x = rng.normal(mu, sd, n_active)
        tot = x.sum()
        vals.append(np.sort(x)[-5:].sum() / tot if tot > 0 else np.nan)
    return float(np.nanmedian(vals))


def year_table(res, P_held: pd.Series) -> pd.DataFrame:
    net = res["gross"] - res["cost"]
    yr = net.index.year
    g = pd.DataFrame({"net_usd": net.groupby(yr).sum(), "gross_usd": res["gross"].groupby(yr).sum(),
                      "cost_usd": res["cost"].groupby(yr).sum(),
                      "short_share": (res["signs"] < 0).groupby(yr).mean(), "long_share": (res["signs"] > 0).groupby(yr).mean(),
                      "transitions": res["transitions"].groupby(yr).sum(), "roll_switches": res["roll_switches"].groupby(yr).sum(),
                      "vx_sides": res["fills_vx_s"].groupby(yr).sum(), "P_mean": P_held.groupby(P_held.index.year).mean(),
                      "P_q10": P_held.groupby(P_held.index.year).quantile(0.1), "P_q90": P_held.groupby(P_held.index.year).quantile(0.9)})
    g.index.name = "year"
    return g


def dsr_mintrl(nets: pd.DataFrame, best: str) -> str:
    srs = nets.apply(L.sharpe); corr = nets.corr().to_numpy(); M = len(srs)
    rho_bar = (corr.sum() - M) / (M * (M - 1)) if M > 1 else 0.0
    n_eff = rho_bar + (1 - rho_bar) * M
    x = nets[best]; T = len(x)
    sr_d = x.mean() / x.std(ddof=1); sk = float(x.skew()); ku = float(x.kurt() + 3)
    nd = NormalDist(); gamma = 0.5772156649
    var_sr = float(srs.var(ddof=1)) if M > 1 else 0.5
    sr0 = sqrt(var_sr) * ((1 - gamma) * nd.inv_cdf(1 - 1 / n_eff) + gamma * nd.inv_cdf(1 - 1 / (n_eff * exp(1)))) if n_eff > 1 else 0.0
    sr0_d = sr0 / sqrt(252)
    psr = nd.cdf((sr_d - sr0_d) * sqrt(T - 1) / sqrt(1 - sk * sr_d + (ku - 1) / 4 * sr_d ** 2))
    def mintrl(sr_star_ann):
        if sr_d <= sr_star_ann / sqrt(252):
            return float("inf")
        return 1 + (1 - sk * sr_d + (ku - 1) / 4 * sr_d ** 2) * (nd.inv_cdf(0.95) / (sr_d - sr_star_ann / sqrt(252))) ** 2
    return (f"{best}: net SR {srs[best]:.3f}, T {T} days, skew {sk:.2f}, kurt {ku:.1f}; M {M}, rho-bar {rho_bar:.3f}, N_eff {n_eff:.2f}, "
            f"SR dispersion sd {sqrt(var_sr):.3f}, SR0 {sr0:.3f} ann., DSR {psr:.3f} (>= 0.95); MinTRL days at SR* = 0: {mintrl(0.0):,.0f}, "
            f"at SR* = 0.5: {mintrl(0.5):,.0f} (T = {T})")


# -------------------------------------------------------------------------------------------------------------- main
def main():
    st = L.store()
    p, days, vix_d, dmap, cmap = C.build(st)
    vix_full = L.vix(st)                                   # 1990-01-02 .. 2025-06-30
    es = C.es_daily(st)
    fc = vix_forecasts(vix_full)
    pp = premium_panel(p, vix_full, fc)
    P = {(d, c): v for d, c, v in zip(pp["day"], pp["contract"], pp["P"])}
    soq = L.settle_at_expiry(st)
    yrs = (days[-1] - days[0]).days / 365.25
    print(f"# F3-000003 falsification (Store.as_of only; sample {days[0].date()}..{days[-1].date()} = {yrs:.2f} y; decisions at settle D act at the "
          f"open of D+2; S = {S} lots; $80/VX side, $10.8/ES side; forecast = expanding direct projection of ln VIX per horizon from 1990, "
          f"lognormal correction; bands b_on {B_ON} / b_off {B_OFF})\n\nAll numbers UNVALIDATED stand-ins. R1 card commit e35bca8; "
          f"R2 rules commit 3331305. ES daily from ES.c.0 RTH bars ({es.index.min().date()}..{es.index.max().date()}, {int(es['roll'].sum())} rolls).\n")

    # ---- forecast / premium descriptives
    front = pp[pp["rank"] == 0].set_index("day")
    print("## Forecast and premium descriptives (front contract, rank 0, daily)\n")
    h20 = fc[20].loc[days[0]:]
    print(f"Horizon-20 regression at the last date: a {fc[20].iloc[-1]['a']:.3f}, b {fc[20].iloc[-1]['b']:.3f}, s {sqrt(fc[20].iloc[-1]['s2']):.3f}, "
          f"n {int(fc[20].iloc[-1]['n'])}; implied long-run VIX exp(a/(1-b)) {exp(fc[20].iloc[-1]['a'] / (1 - fc[20].iloc[-1]['b'])):.1f}; "
          f"b over the sample: min {h20['b'].min():.3f}, max {h20['b'].max():.3f}.")
    sl = front["settle"] - vix_full.reindex(front.index)
    desc = pd.DataFrame({"P (premium)": front["P"].describe(), "slope settle-VIX": sl.describe(), "VIX-E (expected reversion)": (vix_full.reindex(front.index) - front["E"]).describe()})
    print(L.fmt(desc.T, "{:.2f}"))
    print(f"\nShare of front days with P >= +1: {(front['P'] >= 1).mean():.3f}; P <= 0: {(front['P'] <= 0).mean():.3f}; P <= -1: {(front['P'] <= -1).mean():.3f}; "
          f"corr(P, slope) {front['P'].corr(sl):.3f}; corr(P, VIX) {front['P'].corr(vix_full.reindex(front.index)):.3f}.\n")

    # ---- books: grid, diagnostics, regression checks
    runs = {}
    runs["G0 two-sided"] = simulate2(days, vix_d, dmap, cmap, es, 0, Hysteresis(P, B_ON, B_OFF, True), 0.0)
    runs["G1 two-sided + ES beta"] = simulate2(days, vix_d, dmap, cmap, es, 0, Hysteresis(P, B_ON, B_OFF, True), 1.0)
    runs["G2 one-sided"] = simulate2(days, vix_d, dmap, cmap, es, 0, Hysteresis(P, B_ON, B_OFF, False), 0.0)
    runs["x G0 b_on 0.5"] = simulate2(days, vix_d, dmap, cmap, es, 0, Hysteresis(P, 0.5, B_OFF, True), 0.0)
    runs["x G0 b_on 2.0"] = simulate2(days, vix_d, dmap, cmap, es, 0, Hysteresis(P, 2.0, B_OFF, True), 0.0)
    runs["x G2 b_on 0.5"] = simulate2(days, vix_d, dmap, cmap, es, 0, Hysteresis(P, 0.5, B_OFF, False), 0.0)
    runs["x G1 half beta"] = simulate2(days, vix_d, dmap, cmap, es, 0, Hysteresis(P, B_ON, B_OFF, True), 0.5)
    runs["chk V1 (new loop)"] = simulate2(days, vix_d, dmap, cmap, es, 0, lambda *a: -1.0, 0.0)
    runs["chk V4 (new loop)"] = simulate2(days, vix_d, dmap, cmap, es, 0, lambda *a: -1.0, 1.0)
    runs["chk V7 (new loop)"] = simulate2(days, vix_d, dmap, cmap, es, 0, lambda i, d, c, r, h: -1.0 if (pd.notna(vix_d.loc[d]) and vix_d.loc[d] > 20) else 0.0, 0.0)
    g0 = runs["G0 two-sided"]
    P_held = pd.Series([P.get((d, c), np.nan) for d, c in zip(days, g0["targets"])], index=days)

    # T0
    print("## T0 — premium and position at the stress dates (position = the G0 state decided at settle D, filled at the open of D+2)\n")
    print("| D | VIX_D | contract | settle | h | E[VIX_T] | P_D | G0 sign decided at D (acts D+2) | G0 position on D (from earlier decisions) |\n|---|---|---|---|---|---|---|---|---|")
    for ds in T0_DATES:
        d = pd.Timestamp(ds)
        if d not in days:
            print(f"| {ds} | (not a trade date) | | | | | | | |"); continue
        c = g0["targets"].loc[d]
        row = pp[(pp["day"] == d) & (pp["contract"] == c)]
        if len(row) == 0:
            print(f"| {ds} | {vix_d.loc[d]:.2f} | {c} | | | | | {g0['signs'].loc[d]:+.0f} | {-g0['exposure'].loc[d] / S:+.0f} |"); continue
        r = row.iloc[0]
        print(f"| {ds} | {vix_d.loc[d]:.2f} | {c} | {r['settle']:.2f} | {r['h']} | {r['E']:.2f} | {r['P']:+.2f} | {g0['signs'].loc[d]:+.0f} | {-g0['exposure'].loc[d] / S:+.0f} |")
    pos_0206 = -g0["exposure"].loc[pd.Timestamp("2018-02-06")] / S if pd.Timestamp("2018-02-06") in days else np.nan
    pos_0303 = -g0["exposure"].loc[pd.Timestamp("2020-03-03")] / S if pd.Timestamp("2020-03-03") in days else np.nan
    print(f"\nG0 position at the open of 2018-02-06: {pos_0206:+.0f} (sign: -1 short, +1 long); at the open of 2020-03-03: {pos_0303:+.0f}. "
          f"K8 = KILL if both are -1.\n")

    # T1 regressions (held contract of the V1 convention, i.e. G0's target)
    held = pd.DataFrame({"c": g0["targets"]}, index=days)
    held["P"] = P_held
    held["settle"] = [cmap[c]["settle"].get(d, np.nan) if c else np.nan for d, c in zip(days, held["c"])]
    held["h"] = [C.td_between(days, d, pd.Timestamp(c[len("VX.F."):])) if c else np.nan for d, c in zip(days, held["c"])]
    held["soq"] = [soq.get(c, np.nan) if c else np.nan for c in held["c"]]
    held["y_exp"] = held["settle"] - held["soq"]                                   # realised short-lot points to expiry
    s5 = []
    for i, (d, c) in enumerate(zip(days, held["c"])):
        s5.append(cmap[c]["settle"].get(days[i + 5], np.nan) - held["settle"].iloc[i] if (c and i + 5 < len(days)) else np.nan)
    held["y5"] = s5                                                               # same-contract 5-trade-date settle change (NaN across expiry)
    held["y1"] = [cmap[c]["settle"].get(days[i + 1], np.nan) - held["settle"].iloc[i] if (c and i + 1 < len(days)) else np.nan for i, (d, c) in enumerate(zip(days, held["c"]))]
    med_h = int(held["h"].median())
    print("## T1 — Cheng's coefficient (held contract; HAC = Newey-West, lag = median h for (a), 5 for (b))\n")
    print("| regression | n | intercept (t) | slope (t) |\n|---|---|---|---|")
    k1 = {}
    for lab, a in (("full", days[0]), ("2014-", pd.Timestamp("2014-01-02"))):
        hh = held.loc[a:]
        line, b, t = reg_line(hh["y_exp"], hh["P"], med_h, f"(a) settle_D - SOQ_T on P_D, {lab}"); print(line); k1[f"a_{lab}"] = (b, t)
        line, b, t = reg_line(hh["y5"], hh["P"], 5, f"(b) settle_{{D+5}} - settle_D on P_D, {lab}"); print(line); k1[f"b_{lab}"] = (b, t)
        line, b, t = reg_line(hh["y5"], hh["P"] * 5.0 / hh["h"].clip(lower=1), 5, f"(b') same on P_D * 5/h (unit-slope form), {lab}"); print(line)
        line, b, t = reg_line(hh["y1"], hh["P"], 1, f"(c) next-day settle change on P_D (diagnostic), {lab}"); print(line)
    ic5 = held[["P", "y5"]].dropna(); ic1 = held[["P", "y1"]].dropna()
    print(f"\nRank IC of P_D: vs next-day same-contract change {ic1['P'].rank().corr(ic1['y1'].rank()):+.3f} (n {len(ic1)}); vs 5-day change "
          f"{ic5['P'].rank().corr(ic5['y5'].rank()):+.3f} (n {len(ic5)}). Expected sign negative (high premium -> futures fall).")
    k1_pass = all(0.5 <= k1[f"a_{s}"][0] <= 1.5 and k1[f"a_{s}"][1] >= 2 for s in ("full", "2014-")) and \
        all(k1[f"b_{s}"][0] < 0 and k1[f"b_{s}"][1] <= -2 for s in ("full", "2014-"))
    print(f"\n**K1 {'PASS' if k1_pass else 'FAIL'}** (a: b in [0.5, 1.5] and t >= 2 on both samples; b: slope < 0 and t <= -2 on both).\n")

    # T2 deciles
    print("## T2 — weekly short-lot PnL by decile of P_D (USD per lot, 5-trade-date same-contract horizon; t from the non-overlapping weekly subsample)\n")
    m = held[["P", "y5"]].dropna().copy(); m["pnl"] = -m["y5"] * L.PV
    m["dec"] = pd.qcut(m["P"], 10, labels=False, duplicates="drop")
    tbl = m.groupby("dec").agg(P_lo=("P", "min"), P_hi=("P", "max"), n=("pnl", "size"), mean_usd=("pnl", "mean"))
    tbl["t_all_days"] = m.groupby("dec")["pnl"].apply(lambda s: s.mean() / s.std(ddof=1) * sqrt(len(s)))
    tbl.index.name = "decile"
    print(L.fmt(tbl, "{:.2f}"))
    sub = m.iloc[::5]
    top = sub[sub["dec"] >= 8]["pnl"]; bot = sub[sub["dec"] <= 1]["pnl"]
    diff = top.mean() - bot.mean(); t_diff = diff / sqrt(top.var(ddof=1) / len(top) + bot.var(ddof=1) / len(bot))
    print(f"\nTop-two deciles mean {top.mean():,.0f} (n {len(top)}) vs bottom-two {bot.mean():,.0f} (n {len(bot)}): difference {diff:,.0f}, t {t_diff:.2f} (weekly subsample).")
    k2_pass = diff > 0 and t_diff >= 2
    print(f"\n**K2 {'PASS' if k2_pass else 'FAIL'}** (top-two deciles out-earn bottom-two with t >= 2).\n")

    # T4 book table
    print("## T4 — grid members, diagnostics and regression checks against the pre-committed lines (D2 net 1x/2x/3x; D9 DD10 pooled and in the two spike windows, skew, in-market ES97.5 ratio; D10 top-5, positive years)\n")
    rows = {}; nets = {}; extra = {}
    for name, res in runs.items():
        rows[name] = C.stats(res); nets[name] = res["gross"] - res["cost"]
        im = in_market_es(nets[name], res["gross"], res["fills_vx_s"] + res["fills_es_s"])
        rows[name].update({"im_frac": im["in_market_frac"], "es975_ratio": im["es975_ratio"], "n_active": im["n_active"],
                           "top5_null": top5_gaussian_null(nets[name], im["n_active"]),
                           "trans_yr": res["transitions"].sum() / yrs, "roll_sw_yr": res["roll_switches"].sum() / yrs})
    t = pd.DataFrame(rows).T
    print(L.fmt(t[["gross_SR", "net1x", "net2x", "net3x", "SR_se", "dd10", "dd10_2018-02", "dd10_2020-03", "skew", "es975_ratio", "top5", "top5_null", "pos_yrs13"]], "{:.3f}"))
    print("\nRegression check (T4): recorded V1 0.465 / V4 -0.039 / V7 0.555 net 1x; new loop: "
          f"V1 {t.loc['chk V1 (new loop)', 'net1x']:.3f}, V4 {t.loc['chk V4 (new loop)', 'net1x']:.3f}, V7 {t.loc['chk V7 (new loop)', 'net1x']:.3f}.")
    chk_ok = abs(t.loc["chk V1 (new loop)", "net1x"] - 0.465) <= 0.01 and abs(t.loc["chk V4 (new loop)", "net1x"] + 0.039) <= 0.01 and abs(t.loc["chk V7 (new loop)", "net1x"] - 0.555) <= 0.01
    print(f"Regression check {'OK' if chk_ok else 'MISMATCH - STOP'}.\n")
    print("### Pass table (K4 D2; K5 D9: dd10 pooled and both windows <= 0.15, es975_ratio <= 3, skew >= -2 unless hedged; K6 D10: top5 <= 0.25 and >= 8/13 years; K7 turnover)\n")
    hedged = {"G1 two-sided + ES beta", "x G1 half beta", "chk V4 (new loop)"}
    pt = pd.DataFrame({"K4_D2": (t["net1x"] >= 0.5) & (t["net2x"] >= 0.3) & (t["net3x"] > 0),
                       "K5_D9": (t["dd10"] <= 0.15) & (t["dd10_2018-02"] <= 0.15) & (t["dd10_2020-03"] <= 0.15) & (t["es975_ratio"] <= 3)
                                & ((t["skew"] >= -2) | pd.Series([n in hedged for n in t.index], index=t.index)),
                       "K6_D10": (t["top5"] <= 0.25) & (t["pos_yrs13"] >= 8),
                       "K7_turnover": pd.Series([(rows[n]["vx_sides_yr"] + (rows[n]["es_sides_yr"] if n in hedged else 0)) <= (100 if n in hedged else 80) for n in t.index], index=t.index)})
    pt["ALL"] = pt.all(axis=1)
    print(L.fmt(pt.astype(str)))
    print("\n### Activity, turnover and money (USD per year)\n")
    print(L.fmt(t[["vol_ann_usd", "gross_usd_yr", "cost_usd_yr", "vx_sides_yr", "es_sides_yr", "trans_yr", "roll_sw_yr", "on_share", "im_frac", "n_active"]], "{:.2f}"))
    print("\n### Stress windows at a 10 % vol target (window PnL, fraction of base)\n")
    print(L.fmt(t[[c for c in t.columns if c.startswith("w10_")]], "{:.3f}"))

    # per-year table for G0 and G2
    for name in ("G0 two-sided", "G2 one-sided", "G1 two-sided + ES beta"):
        print(f"\n### Year table — {name} (net USD, shares of days short/long, state transitions, roll switches while in position, VX sides, held-contract premium)\n")
        print(L.fmt(year_table(runs[name], P_held), "{:.2f}"))

    # T3 alpha over V1
    print("\n## T3 — alpha over the unconditional short (weekly USD; Newey-West 4 lags; ES = 1-contract weekly USD PnL)\n")
    e = es.loc[days[0]:days[-1]]
    wk_es = e["pnl_long"].groupby(e.index.to_period("W")).sum()
    v1 = runs["chk V1 (new loop)"]
    print("| book | sample | n weeks | alpha USD/yr per lot (t) | beta ES contracts per lot (t) |\n|---|---|---|---|---|")
    k3 = {}
    for name in ("G0 two-sided", "G2 one-sided", "G1 two-sided + ES beta", "chk V1 (new loop)", "x G0 b_on 0.5", "x G0 b_on 2.0"):
        wk = (runs[name]["gross"] - runs[name]["cost"]).groupby(days.to_period("W")).sum() / S
        for lab, a in (("full", None), ("2014-", pd.Period("2014-01-02", "W"))):
            mm = pd.DataFrame({"y": wk, "x": wk_es.reindex(wk.index).fillna(0.0)}).dropna()
            if a is not None:
                mm = mm[mm.index >= a]
            X = np.column_stack([np.ones(len(mm)), mm["x"].to_numpy()]); b, tt = nw_ols(mm["y"].to_numpy(), X, 4)
            print(f"| {name} | {lab} | {len(mm)} | {b[0] * 52:,.0f} ({tt[0]:.2f}) | {b[1]:.3f} ({tt[1]:.2f}) |")
    for name in ("G0 two-sided", "G2 one-sided", "G1 two-sided + ES beta", "x G0 b_on 0.5", "x G0 b_on 2.0"):
        wk = ((runs[name]["gross"] - runs[name]["cost"]) - (v1["gross"] - v1["cost"])).groupby(days.to_period("W")).sum() / S
        for lab, a in (("full", None), ("2014-", pd.Period("2014-01-02", "W"))):
            mm = pd.DataFrame({"y": wk, "x": wk_es.reindex(wk.index).fillna(0.0)}).dropna()
            if a is not None:
                mm = mm[mm.index >= a]
            X = np.column_stack([np.ones(len(mm)), mm["x"].to_numpy()]); b, tt = nw_ols(mm["y"].to_numpy(), X, 4)
            print(f"| {name} MINUS V1 (difference book) | {lab} | {len(mm)} | {b[0] * 52:,.0f} ({tt[0]:.2f}) | {b[1]:.3f} ({tt[1]:.2f}) |")
            k3[(name, lab)] = float(tt[0])
    k3_pass = k3[("G0 two-sided", "full")] >= 2 and k3[("G0 two-sided", "2014-")] >= 2
    print(f"\n**K3 (G0 − V1 intercept t >= 2 on both samples) {'PASS' if k3_pass else 'FAIL'}**: t full {k3[('G0 two-sided', 'full')]:.2f}, 2014- {k3[('G0 two-sided', '2014-')]:.2f}. "
          f"G2 − V1: {k3[('G2 one-sided', 'full')]:.2f} / {k3[('G2 one-sided', '2014-')]:.2f}; G1 − V1: {k3[('G1 two-sided + ES beta', 'full')]:.2f} / {k3[('G1 two-sided + ES beta', '2014-')]:.2f}.\n")

    # K10 indicative
    print("## K10 — indicative D3/D7 (contract formulas on stand-in series; the judge's N decides)\n")
    grid = pd.DataFrame({k: nets[k] for k in ("G0 two-sided", "G1 two-sided + ES beta", "G2 one-sided")})
    best = grid.apply(L.sharpe).idxmax()
    print("Grid only (M = 3): " + dsr_mintrl(grid, best))
    print("Grid + G0 for the record at M = 3 on G0: " + dsr_mintrl(grid, "G0 two-sided"))
    allv = pd.DataFrame({k: nets[k] for k in nets if not k.startswith("chk")})
    print(f"All {allv.shape[1]} series the panel looked at (grid + diagnostics): " + dsr_mintrl(allv, best))

    # T5 F1 distinction
    print("\n## T5 — distinction from the F1 pilot's z (log HAR forecast of next-session SPX RV minus log bias-adjusted VIX^2)\n")
    try:
        sys.path.insert(0, str(L.REPO / "docs/knowledge/F1/scripts"))
        import f1_000001_falsify as F  # noqa: E402
        bars = F.load_spx_rth(st); ret = F.intraday_returns(bars); dd = F.daily_rv(ret, bars); rv = dd["rv"]
        del bars, ret
        Xf = pd.DataFrame({"d": rv, "w": rv.rolling(5).mean(), "m": rv.rolling(22).mean()})
        fcf = F.ols_forecast(rv.shift(-1), Xf, "rolling", log=True)
        vixf = F.load_vix(st); vix_dd = ((vixf / 100.0) ** 2 / 252.0).reindex(rv.index)
        vix_adj = vix_dd * (rv / vix_dd).expanding(min_periods=250).mean()
        z = (np.log(fcf) - np.log(vix_adj)).rename("z")
        z.index = pd.to_datetime(z.index).tz_localize(None).normalize() if getattr(z.index, "tz", None) is not None else pd.to_datetime(z.index).normalize()
        j = pd.DataFrame({"P": P_held, "z": z.reindex(days)}).dropna()
        f1_flips = 49.0
        print(f"n {len(j)}; Pearson corr(P_D, z_D) {j['P'].corr(j['z']):+.3f}; rank corr {j['P'].rank().corr(j['z'].rank()):+.3f}; "
              f"G0 state transitions/yr {rows['G0 two-sided']['trans_yr']:.1f} vs the F1 pilot's {f1_flips:.0f} flips/yr.")
        k9_kill = abs(j["P"].corr(j["z"])) >= 0.5 and rows["G0 two-sided"]["trans_yr"] >= 25
        print(f"\n**K9 {'KILL' if k9_kill else 'PASS'}** (|rho| >= 0.5 AND >= 25 transitions/yr = duplicate).")
    except Exception as ex:  # noqa: BLE001
        print(f"F1 z could not be rebuilt: {type(ex).__name__}: {ex}. K9 falls back to the transition count alone: G0 {rows['G0 two-sided']['trans_yr']:.1f}/yr vs 49.")

    # descriptive addendum (added after the first full run, no rule or threshold touched): where the DD10 sits, the 2020 share
    print("\n## Descriptive addendum (added after the first run; no rule changed): DD10 episodes and the 2020 share of net PnL\n")
    print("| book | total net USD | 2020 net USD | 2020 share | net ex-2020 USD | negative years | DD10 peak -> trough (depth) |\n|---|---|---|---|---|---|---|")
    for name in ("G0 two-sided", "G1 two-sided + ES beta", "G2 one-sided", "x G2 b_on 0.5", "chk V1 (new loop)"):
        net = nets[name]; by = net.groupby(net.index.year).sum()
        sc = L.rescale_to_vol(net, BASE, 0.10); eq = sc.fillna(0).cumsum(); dd = (eq.cummax() - eq) / BASE
        trough = dd.idxmax(); peak = eq.loc[:trough].idxmax()
        print(f"| {name} | {net.sum():,.0f} | {by.get(2020, 0):,.0f} | {by.get(2020, 0) / net.sum():.2f} | {net.sum() - by.get(2020, 0):,.0f} | "
              f"{int((by < 0).sum())}/13 | {peak.date()} -> {trough.date()} ({dd.max():.3f}) |")
    g0n = nets["G0 two-sided"]; top = g0n.nlargest(5)
    print("\nG0 top-5 net days: " + ", ".join(f"{d.date()} {v:,.0f}" for d, v in top.items()) + f" (sum {top.sum():,.0f} of total {g0n.sum():,.0f}).")
    g2n = nets["G2 one-sided"]; top2 = g2n.nlargest(5)
    print("G2 top-5 net days: " + ", ".join(f"{d.date()} {v:,.0f}" for d, v in top2.items()) + f" (sum {top2.sum():,.0f} of total {g2n.sum():,.0f}).")
    sg = runs["G0 two-sided"]["signs"]
    def spans(s, val):
        on = (s == val).astype(int); starts = s.index[(on.diff() == 1) | ((on == 1) & (on.shift(1).isna()))]; ends = s.index[(on.diff() == -1)]
        out = []
        for a in starts:
            b = next((e for e in ends if e > a), s.index[-1]); out.append(f"{a.date()}..{b.date()}")
        return out
    print("G0 LONG spells (decision dates; fills D+2): " + "; ".join(spans(sg, 1.0)))

    # summary
    print("\n## Summary against the KILL rules (Critic R2 (d))\n")
    print(f"K1 {'PASS' if k1_pass else 'FAIL'}; K2 {'PASS' if k2_pass else 'FAIL'}; K3 {'PASS' if k3_pass else 'FAIL'}; "
          f"K8 {'KILL (short at both opens)' if (pos_0206 == -1 and pos_0303 == -1) else 'PASS'}; grid pass table above (K4-K7).")
    for name in ("G0 two-sided", "G1 two-sided + ES beta", "G2 one-sided"):
        print(f"- {name}: D2 {pt.loc[name, 'K4_D2']}, D9 {pt.loc[name, 'K5_D9']}, D10 {pt.loc[name, 'K6_D10']}, turnover {pt.loc[name, 'K7_turnover']} -> ALL {pt.loc[name, 'ALL']}")


if __name__ == "__main__":
    main()
