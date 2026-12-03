"""F3-000004 falsification (debate 4, R3, Lead). Store.as_of only (via f3_lib / the F1 helpers); not a backtest, not a
strategy, not a registered feature. Written AFTER the Proposer's R1 card (commit 0b6041d) and the Critic's R2 KILL rules
S1-1..S1-6 / S2-1..S2-8 (commit d05b8b5); nothing in those commits was changed once this script existed.

Stage 1 (no book): per horizon h in 1..60, a rolling-window (last 1,500 known pairs, min 750) direct OLS of ln VIX_{t+h} on
[1, ln VIX, ln(VIX3M/VIX), ln sigma_m - ln VIX, ln sigma_w - ln sigma_m] (sigma from SPX RTH 1-minute realised variance,
22- and 5-session means), lognormal correction. Benchmarks: B1 = the F3-000003 expanding univariate projection (imported),
B2 = the same rolling machinery on [1, ln VIX, ln HARfc] with the F1 rolling log-HAR next-session RV forecast. Tests T1-T7
of the Critic's R2 (b); rules S1-1..S1-6. Stage 2 (book) runs ONLY if every Stage-1 rule passes: the debate-3 simulator
(simulate2) with the z-band state machine of the R1 card, grid G0/G1/G2, rules S2-1..S2-8.
Usage: uv run python docs/knowledge/F3/scripts/f3_000004_forecast.py > docs/knowledge/F3/scripts/f3_000004_forecast_out.md
Memory: SPX bars are loaded first (RV, HAR, F1 z) and released before the ES bars; peak < 4 GB. Wall ~3-5 min.
"""
from __future__ import annotations

import resource
import sys
from math import sqrt
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import f3_lib as L  # noqa: E402
import f3_000002_counterexample as C  # noqa: E402
import f3_000003_premium as P3  # noqa: E402  (vix_forecasts = B1, horizon, simulate2, nw_ols, in_market_es, top5 null, dsr)

sys.path.insert(0, str(L.REPO / "docs/knowledge/F1/scripts"))
import f1_000001_falsify as F  # noqa: E402

S, MIN_TD, START = C.S, C.MIN_TD, C.START
BASE = C.BASE
H_MAX = 60
WINDOW, MIN_PAIRS = 1500, 750
Z_ON_SHORT, Z_OFF_SHORT, Z_ON_LONG, Z_OFF_LONG = 0.33, 0.0, -0.67, -0.33
NONSPIKE = ("2021-09-02", "2022-03-07")
T0_DATES = P3.T0_DATES


def rss_gb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6


# ------------------------------------------------------------------------------------------------- rolling projections
def rolling_direct(lv: pd.Series, X: pd.DataFrame, h_max: int, window: int, min_pairs: int):
    """Per horizon h: rolling OLS of lv_{t+h} on X_t over the last `window` pairs with t+h <= D (min `min_pairs`).
    Returns fhat (n_dates x h_max) = X_D . b_h(D) (log forecast, median), s2 (residual variance), n (pairs used), and the
    coefficient table at h = 20. X must include the constant column. Index = the common calendar."""
    idx = lv.index
    n, k = len(idx), X.shape[1]
    Xv = X.to_numpy(dtype=float); yv = lv.to_numpy(dtype=float)
    fhat = np.full((n, h_max), np.nan); s2 = np.full((n, h_max), np.nan); npairs = np.zeros((n, h_max))
    coef20 = None
    for h in range(1, h_max + 1):
        Xp = Xv[:-h]; yp = yv[h:]                        # pair i: regressors at t = i, target at known date j = i + h
        ok = np.isfinite(Xp).all(axis=1) & np.isfinite(yp)
        known = np.arange(h, n)                          # known-date position of pair i
        Xo, yo, ko = Xp[ok], yp[ok], known[ok]
        m = len(yo)
        if m < min_pairs:
            continue
        XX = np.einsum("ij,ik->ijk", Xo, Xo); XY = Xo * yo[:, None]; YY = yo * yo
        cXX = np.concatenate([np.zeros((1, k, k)), np.cumsum(XX, axis=0)]); cXY = np.concatenate([np.zeros((1, k)), np.cumsum(XY, axis=0)])
        cYY = np.concatenate([[0.0], np.cumsum(YY)])
        cnt = np.searchsorted(ko, np.arange(n), side="right")   # pairs with known date <= D
        use = cnt >= min_pairs
        lo = np.maximum(0, cnt - window)
        SXX = cXX[cnt] - cXX[lo]; SXY = cXY[cnt] - cXY[lo]; SYY = cYY[cnt] - cYY[lo]; nn = (cnt - lo).astype(float)
        b = np.full((n, k), np.nan)
        try:
            b[use] = np.linalg.solve(SXX[use], SXY[use][..., None])[..., 0]
        except np.linalg.LinAlgError:
            for i in np.where(use)[0]:
                b[i] = np.linalg.lstsq(SXX[i], SXY[i], rcond=None)[0]
        resid = SYY - np.einsum("ij,ij->i", b, SXY)
        s2h = np.where(use, resid / np.maximum(nn - k, 1), np.nan)
        f = np.einsum("ij,ij->i", Xv, b)
        f[~use | ~np.isfinite(Xv).all(axis=1)] = np.nan
        fhat[:, h - 1] = f; s2[:, h - 1] = s2h; npairs[:, h - 1] = np.where(use, nn, 0)
        if h == 20:
            coef20 = pd.DataFrame(b, index=idx, columns=X.columns)
    return fhat, s2, npairs, coef20


def b1_tables(fc: dict, lv: pd.Series, h_max: int):
    """The F3-000003 expanding univariate forecast on the same calendar: fhat = a + b ln VIX (median), s2."""
    idx = lv.index
    fhat = np.full((len(idx), h_max), np.nan); s2 = np.full((len(idx), h_max), np.nan)
    for h in range(1, h_max + 1):
        f = fc[h].reindex(idx)
        fhat[:, h - 1] = (f["a"] + f["b"] * lv).to_numpy(); s2[:, h - 1] = f["s2"].to_numpy()
    return fhat, s2


def held_contract(days, dmap, cmap):
    """The V1 convention's held/target contract per decision date D (base contract kept while >= MIN_TD trade dates from the
    D+2 acting day; else the nearest eligible), exactly as simulate2's target logic."""
    out = pd.Series("", index=days, dtype=object); base = None; n = len(days)
    for i, d in enumerate(days):
        if i + 2 >= n:
            continue
        act = days[i + 2]; t = C.eligible(dmap, days, act, 0)
        if t is None:
            continue
        if base is not None and d in cmap[base].index and pd.notna(cmap[base].loc[d, "settle"]) \
                and C.td_between(days, act, pd.Timestamp(base[len("VX.F."):])) >= MIN_TD:
            tgt = base
        else:
            tgt = t["contract"]
        base = tgt; out.iloc[i] = tgt
    return out


class ZBands:
    def __init__(self, Z: dict, two_sided: bool):
        self.Z, self.two, self.state = Z, two_sided, 0.0

    def __call__(self, i, d, tgt_c, row, h):
        z = self.Z.get((d, tgt_c), np.nan)
        if pd.isna(z):
            return self.state
        s = self.state
        if s < 0:
            if z <= Z_ON_LONG and self.two: s = 1.0
            elif z <= Z_OFF_SHORT: s = 0.0
        elif s > 0:
            if z >= Z_ON_SHORT: s = -1.0
            elif z >= Z_OFF_LONG: s = 0.0
        else:
            if z >= Z_ON_SHORT: s = -1.0
            elif z <= Z_ON_LONG and self.two: s = 1.0
        self.state = s
        return s


def reg(y, X, lags):
    if isinstance(X, pd.Series):
        X = X.to_frame()
    m = pd.concat([y.rename("y"), X], axis=1).dropna()
    A = np.column_stack([np.ones(len(m)), m[X.columns].to_numpy(dtype=float)])
    b, t = P3.nw_ols(m["y"].to_numpy(dtype=float), A, lags)
    return b, t, len(m)


def nw_mean(x: pd.Series, lags: int):
    x = x.dropna().to_numpy(); n = len(x)
    b, t = P3.nw_ols(x, np.ones((n, 1)), lags)
    return float(b[0]), float(t[0]), n


# ---------------------------------------------------------------------------------------------------------------- main
def main():
    st = L.store()
    print("# F3-000004 falsification (Store.as_of only; R1 card 0b6041d; R2 rules d05b8b5). All numbers UNVALIDATED stand-ins.\n")
    # ---- SPX realised variance, HAR forecast, F1 z (SPX bars released afterwards)
    bars = F.load_spx_rth(st); ret = F.intraday_returns(bars); dd = F.daily_rv(ret, bars); rv = dd["rv"].astype(float)
    rv.index = pd.to_datetime(rv.index).normalize()
    Xh = pd.DataFrame({"d": rv, "w": rv.rolling(5).mean(), "m": rv.rolling(22).mean()})
    harfc = F.ols_forecast(rv.shift(-1), Xh, "rolling", log=True)
    harfc.index = pd.to_datetime(harfc.index).normalize()
    vix_full = L.vix(st)
    vix_dd = ((vix_full / 100.0) ** 2 / 252.0).reindex(rv.index)
    vix_adj = vix_dd * (rv / vix_dd).expanding(min_periods=250).mean()
    f1z = (np.log(harfc) - np.log(vix_adj.reindex(harfc.index))).rename("z")
    del bars, ret, dd
    print(f"SPX RTH sessions with RV: {len(rv)} ({rv.index.min().date()}..{rv.index.max().date()}); HAR forecasts from {harfc.dropna().index.min().date()}; RSS {rss_gb():.2f} GB.")

    # ---- calendar and regressors (VIX calendar from the VIX3M start)
    v3m = st.as_of(L.CUTOFF, "VIX3M", ["close"], table="index_daily")
    v3m = pd.Series(v3m["close"].astype(float).to_numpy(), index=pd.to_datetime(v3m["event_time"], utc=True).dt.tz_localize(None).dt.normalize())
    cal = vix_full.index[vix_full.index >= v3m.index.min()]
    lv = np.log(vix_full.reindex(cal))
    sig_m = (100 * np.sqrt(252 * Xh["m"])).reindex(cal).ffill(limit=3)
    sig_w = (100 * np.sqrt(252 * Xh["w"])).reindex(cal).ffill(limit=3)
    X_new = pd.DataFrame({"const": 1.0, "lnVIX": lv, "ln3M/VIX": np.log(v3m.reindex(cal)) - lv,
                          "lnSigM-lnVIX": np.log(sig_m) - lv, "lnSigW-lnSigM": np.log(sig_w) - np.log(sig_m)}, index=cal)
    X_b2 = pd.DataFrame({"const": 1.0, "lnVIX": lv, "lnHAR": np.log(harfc.reindex(cal).ffill(limit=3))}, index=cal)
    print(f"Calendar {cal[0].date()}..{cal[-1].date()} ({len(cal)} dates); regressor rows complete: new {int(X_new.notna().all(axis=1).sum())}, B2 {int(X_b2.notna().all(axis=1).sum())}.")
    f_new, s2_new, n_new, coef20 = rolling_direct(lv, X_new, H_MAX, WINDOW, MIN_PAIRS)
    f_b2, s2_b2, n_b2, _ = rolling_direct(lv, X_b2, H_MAX, WINDOW, MIN_PAIRS)
    fc1 = P3.vix_forecasts(vix_full)
    f_b1, s2_b1 = b1_tables(fc1, lv, H_MAX)
    first_new = cal[np.where(np.isfinite(f_new[:, 19]))[0][0]]; first_b2 = cal[np.where(np.isfinite(f_b2[:, 19]))[0][0]]
    print(f"First forecast date (h = 20): new {first_new.date()}, B2 {first_b2.date()}; pairs in the window at the last date: new {int(n_new[-1, 19])}, B2 {int(n_b2[-1, 19])}.\n")
    pos = {d: i for i, d in enumerate(cal)}

    # ---- VX panel, held contract, ES
    p, days, vix_d, dmap, cmap = C.build(st)
    soq = L.settle_at_expiry(st)
    held_c = held_contract(days, dmap, cmap)
    es = C.es_daily(st)
    print(f"VX sample {days[0].date()}..{days[-1].date()}; ES daily {es.index.min().date()}..{es.index.max().date()}; RSS {rss_gb():.2f} GB.\n")

    rows = []
    for d, c in zip(days, held_c):
        if not c or d not in pos:
            continue
        i = pos[d]; T = pd.Timestamp(c[len("VX.F."):]); h = P3.horizon(vix_full.index, d, T); hh = int(min(max(h, 1), H_MAX)) - 1
        settle = cmap[c]["settle"].get(d, np.nan)
        r = {"d": d, "c": c, "h": h, "settle": settle, "lnVIX": lv.iloc[i], "soq": soq.get(c, np.nan)}
        for nm, fh, s2 in (("new", f_new, s2_new), ("b1", f_b1, s2_b1), ("b2", f_b2, s2_b2)):
            r[f"f_{nm}"] = fh[i, hh]; r[f"s_{nm}"] = sqrt(s2[i, hh]) if np.isfinite(s2[i, hh]) else np.nan
            r[f"E_{nm}"] = np.exp(fh[i, hh] + 0.5 * s2[i, hh]) if np.isfinite(fh[i, hh]) else np.nan
            r[f"P_{nm}"] = settle - r[f"E_{nm}"]
        rows.append(r)
    H = pd.DataFrame(rows).set_index("d")
    H["z_new"] = H["P_new"] / (H["E_new"] * H["s_new"])
    H["y_exp"] = H["settle"] - H["soq"]; H["y_log"] = np.log(H["soq"]) - H["lnVIX"]
    for nm in ("new", "b1", "b2"):
        H[f"fc_{nm}"] = H[f"f_{nm}"] - H["lnVIX"]                      # forecast log change (median)
    di = {d: i for i, d in enumerate(days)}
    H["y5"] = [cmap[c]["settle"].get(days[di[d] + 5], np.nan) - s if di[d] + 5 < len(days) else np.nan for d, c, s in zip(H.index, H["c"], H["settle"])]
    H["y1"] = [cmap[c]["settle"].get(days[di[d] + 1], np.nan) - s if di[d] + 1 < len(days) else np.nan for d, c, s in zip(H.index, H["c"], H["settle"])]
    H["slope"] = H["settle"] - np.exp(H["lnVIX"])
    full_start = H.dropna(subset=["f_new", "f_b1", "soq"]).index.min()
    b2_start = H.dropna(subset=["f_b2", "soq"]).index.min()
    samples = {"full": full_start, "2014-": pd.Timestamp("2014-01-02")}
    one_sample = full_start >= samples["2014-"]
    b2_one = b2_start >= samples["2014-"]
    med_h = int(H["h"].median())
    print(f"## Held-contract rows (V1 convention): {len(H)} dates; the new forecast, B1 and the SOQ available from **{full_start.date()}** "
          f"({'later than 2014-01-02: ONE sample' if one_sample else 'full and 2014- are different samples'}); B2 (the F1 HAR forecast needs its own 1,000-session rolling window after the HAR start) "
          f"available from **{b2_start.date()}**{' — later than 2014-01-02, so every B2 line is read on that ONE sample' if b2_one else ''}; median h {med_h}.\n")
    print("### Forecast descriptives (held contract)\n")
    desc = H[["P_new", "P_b1", "P_b2", "z_new", "s_new", "s_b1", "s_b2", "slope"]].describe().T
    print(L.fmt(desc[["count", "mean", "std", "min", "25%", "50%", "75%", "max"]], "{:.3f}"))
    print(f"\nShare of days z_new >= +0.33: {(H['z_new'] >= Z_ON_SHORT).mean():.3f}; z_new <= 0: {(H['z_new'] <= 0).mean():.3f}; z_new <= -0.67: {(H['z_new'] <= Z_ON_LONG).mean():.3f}.")
    print(f"Coefficient paths at h = 20 (median [IQR] over {coef20.dropna().index.min().date()}..): " + "; ".join(
        f"{c} {coef20[c].median():+.3f} [{coef20[c].quantile(0.25):+.3f}, {coef20[c].quantile(0.75):+.3f}]" for c in coef20.columns) + ".\n")

    # ---- T1 encompassing, T2 DM, T3/T4/T5
    res = {}
    print("## T1 — forecast encompassing (y = ln SOQ_T − ln VIX_D on [1, f_new − ln VIX_D, f_B − ln VIX_D]; HAC lag = median h)\n")
    print("| sample | benchmark | n | const (t) | λ_new (t) | λ_B (t) |\n|---|---|---|---|---|---|")
    for lab, a in samples.items():
        hh = H.loc[a:]
        for B in ("b1", "b2"):
            b, t, n = reg(hh["y_log"], hh[["fc_new", f"fc_{B}"]], med_h)
            print(f"| {lab} | {B.upper()} | {n} | {b[0]:.3f} ({t[0]:.2f}) | {b[1]:.3f} ({t[1]:.2f}) | {b[2]:.3f} ({t[2]:.2f}) |")
            res[(f"enc_{B}", lab)] = (float(b[1]), float(t[1]))
        b, t, n = reg(hh["y_log"], hh[["fc_new", "fc_b1", "fc_b2"]], med_h)
        print(f"| {lab} | B1 + B2 | {n} | {b[0]:.3f} ({t[0]:.2f}) | {b[1]:.3f} ({t[1]:.2f}) | B1 {b[2]:.3f} ({t[2]:.2f}), B2 {b[3]:.3f} ({t[3]:.2f}) |")
    print("\n## T2 — Diebold–Mariano on squared OOS log errors (d = loss_B − loss_new; positive = new better; HAC lag = median h) and OOS log-RMSE\n")
    print("| sample | forecast | n | log-RMSE | DM vs new (mean d, t) |\n|---|---|---|---|---|")
    for lab, a in samples.items():
        hh = H.loc[a:]
        e = {nm: (hh["y_log"] - hh[f"fc_{nm}"]) for nm in ("new", "b1", "b2")}
        e_rw = hh["y_log"]                                              # random walk (no change) for the record
        for nm in ("new", "b1", "b2"):
            ok = e["new"].notna() & e[nm].notna()
            rmse = sqrt(float((e[nm][ok] ** 2).mean()))
            if nm == "new":
                print(f"| {lab} | new | {int(ok.sum())} | {rmse:.4f} | — |")
            else:
                dm, tdm, n = nw_mean((e[nm] ** 2 - e["new"] ** 2)[ok], med_h)
                print(f"| {lab} | {nm.upper()} | {n} | {rmse:.4f} | {dm:+.5f} ({tdm:+.2f}) |")
                res[(f"dm_{nm}", lab)] = (dm, tdm)
        ok = e["new"].notna()
        print(f"| {lab} | random walk (ln VIX_D) | {int(ok.sum())} | {sqrt(float((e_rw[ok] ** 2).mean())):.4f} | {nw_mean((e_rw ** 2 - e['new'] ** 2)[ok], med_h)[0]:+.5f} ({nw_mean((e_rw ** 2 - e['new'] ** 2)[ok], med_h)[1]:+.2f}) |")
    print("\n## T3 — the to-expiry line: settle_D − SOQ_T = a + b·P (HAC lag = median h); T4 — 5-day line (HAC 5); T5 — Mincer–Zarnowitz of the log forecasts\n")
    print("| sample | line | n | intercept (t) | slope (t) |\n|---|---|---|---|---|")
    for lab, a in samples.items():
        hh = H.loc[a:]
        for nm in ("new", "b1", "b2"):
            b, t, n = reg(hh["y_exp"], hh[[f"P_{nm}"]], med_h)
            print(f"| {lab} | T3 to-expiry on P_{nm} | {n} | {b[0]:.3f} ({t[0]:.2f}) | {b[1]:.3f} ({t[1]:.2f}) |")
            if nm == "new": res[("t3", lab)] = (float(b[1]), float(t[1]))
        for nm in ("new", "b1"):
            b, t, n = reg(hh["y5"], hh[[f"P_{nm}"]], 5)
            print(f"| {lab} | T4 5-day change on P_{nm} | {n} | {b[0]:.3f} ({t[0]:.2f}) | {b[1]:.3f} ({t[1]:.2f}) |")
            if nm == "new": res[("t4", lab)] = (float(b[1]), float(t[1]))
        b, t, n = reg(hh["y5"], (hh["P_new"] * 5.0 / hh["h"].clip(lower=1)).rename("Pu"), 5)
        print(f"| {lab} | T4' unit-slope form on P_new·5/h | {n} | {b[0]:.3f} ({t[0]:.2f}) | {b[1]:.3f} ({t[1]:.2f}) |")
        b, t, n = reg(hh["y1"], hh[["P_new"]], 1)
        print(f"| {lab} | next-day change on P_new (diagnostic) | {n} | {b[0]:.3f} ({t[0]:.2f}) | {b[1]:.3f} ({t[1]:.2f}) |")
        for nm in ("new", "b1", "b2"):
            b, t, n = reg(hh["y_log"], hh[[f"fc_{nm}"]], med_h)
            print(f"| {lab} | T5 MZ: y_log on fc_{nm} (ideal 0, 1) | {n} | {b[0]:.3f} ({t[0]:.2f}) | {b[1]:.3f} ({t[1]:.2f}) |")
    print("\n### Lead diagnostic (added after the first run; not a rule): the to-expiry and 5-day lines without the 2020-02-19..2020-04-03 window, and with P winsorised at the 1st/99th percentiles\n")
    print("| sample | line | n | intercept (t) | slope (t) |\n|---|---|---|---|---|")
    for lab, a in samples.items():
        hh = H.loc[a:]; ex = hh[(hh.index < "2020-02-19") | (hh.index > "2020-04-03")]
        for nm in ("new", "b1"):
            b, t, n = reg(ex["y_exp"], ex[[f"P_{nm}"]], med_h); print(f"| {lab} | T3 ex-2020-03 on P_{nm} | {n} | {b[0]:.3f} ({t[0]:.2f}) | {b[1]:.3f} ({t[1]:.2f}) |")
            lo, hi = hh[f"P_{nm}"].quantile([0.01, 0.99]); pw = hh[f"P_{nm}"].clip(lo, hi).rename("Pw")
            b, t, n = reg(hh["y_exp"], pw, med_h); print(f"| {lab} | T3 winsorised P_{nm} | {n} | {b[0]:.3f} ({t[0]:.2f}) | {b[1]:.3f} ({t[1]:.2f}) |")
            b, t, n = reg(ex["y5"], ex[[f"P_{nm}"]], 5); print(f"| {lab} | T4 ex-2020-03 on P_{nm} | {n} | {b[0]:.3f} ({t[0]:.2f}) | {b[1]:.3f} ({t[1]:.2f}) |")
        for B in ("b1",):
            b, t, n = reg(ex["y_log"], ex[["fc_new", f"fc_{B}"]], med_h); print(f"| {lab} | T1 encompassing vs {B.upper()} ex-2020-03: λ_new | {n} | {b[0]:.3f} ({t[0]:.2f}) | λ_new {b[1]:.3f} ({t[1]:.2f}), λ_B {b[2]:.3f} ({t[2]:.2f}) |")
    ic = H[["P_new", "y1", "y5"]].dropna()
    print(f"\nRank IC of P_new: 1-day {ic['P_new'].rank().corr(ic['y1'].rank()):+.3f}, 5-day {ic['P_new'].rank().corr(ic['y5'].rank()):+.3f} (n {len(ic)}); "
          f"P_b1: 1-day {H[['P_b1', 'y1']].dropna().corr(method='spearman').iloc[0, 1]:+.3f}, 5-day {H[['P_b1', 'y5']].dropna().corr(method='spearman').iloc[0, 1]:+.3f}.")

    # ---- T6 prior art
    j = H.join(f1z.reindex(H.index))
    print("\n## T6 — prior art\n")
    print(f"corr(P_new, P_b1) {H['P_new'].corr(H['P_b1']):+.3f} (rank {H['P_new'].rank().corr(H['P_b1'].rank()):+.3f}); corr(P_new, slope) {H['P_new'].corr(H['slope']):+.3f}; "
          f"corr(P_new, P_b2) {H['P_new'].corr(H['P_b2']):+.3f}; corr(P_new, F1 z) {j['P_new'].corr(j['z']):+.3f} (n {int(j[['P_new', 'z']].dropna().shape[0])}); "
          f"corr(E_new − E_b1, VIX − E_b1) {(H['E_new'] - H['E_b1']).corr(np.exp(H['lnVIX']) - H['E_b1']):+.3f}.")
    res["corr_b1"] = float(H["P_new"].corr(H["P_b1"]))

    # ---- T7 CFTC diagnostic
    print("\n## T7 — declared diagnostics: CFTC.VX dealer net / open interest (latest report with available_ts <= D+1 08:00 America/Chicago)\n")
    cf = st.as_of(L.CUTOFF, "CFTC.VX", ["open_interest_all", "dealer_positions_long_all", "dealer_positions_short_all",
                                        "lev_money_positions_long_all", "lev_money_positions_short_all"], table="positioning_weekly")
    cf = cf.sort_values("available_ts")
    for c_ in ("open_interest_all", "dealer_positions_long_all", "dealer_positions_short_all", "lev_money_positions_long_all", "lev_money_positions_short_all"):
        cf[c_] = cf[c_].astype(float)
    cf["dealer_net_oi"] = (cf["dealer_positions_long_all"] - cf["dealer_positions_short_all"]) / cf["open_interest_all"]
    cf["lev_net_oi"] = (cf["lev_money_positions_long_all"] - cf["lev_money_positions_short_all"]) / cf["open_interest_all"]
    tdec = pd.DataFrame({"d": H.index, "T": (H.index + pd.Timedelta(days=1)).tz_localize("America/Chicago", nonexistent="shift_forward", ambiguous=False) + pd.Timedelta(hours=8)})
    tdec["T"] = tdec["T"].dt.tz_convert("UTC")
    m = pd.merge_asof(tdec.sort_values("T"), cf[["available_ts", "dealer_net_oi", "lev_net_oi", "event_time"]].rename(columns={"available_ts": "T"}).sort_values("T"), on="T", direction="backward")
    m = m.set_index("d").sort_index()
    H["dealer_net_oi"] = m["dealer_net_oi"]; H["lev_net_oi"] = m["lev_net_oi"]
    lagd = (m["T"] - m["event_time"]).dt.days
    print(f"Reports matched: {int(H['dealer_net_oi'].notna().sum())} of {len(H)} dates; staleness (decision − report as-of) median {lagd.median():.0f} days, max {lagd.max():.0f}. "
          f"Dealer net/OI mean {H['dealer_net_oi'].mean():+.3f} sd {H['dealer_net_oi'].std():.3f}; leveraged-funds net/OI mean {H['lev_net_oi'].mean():+.3f}.")
    print("\n| sample | regression | n | intercept (t) | slope (t) |\n|---|---|---|---|---|")
    for lab, a in samples.items():
        hh = H.loc[a:]
        for xcol in ("dealer_net_oi", "lev_net_oi"):
            b, t, n = reg(hh["P_new"], hh[[xcol]], 5); print(f"| {lab} | P_new on {xcol} | {n} | {b[0]:.3f} ({t[0]:.2f}) | {b[1]:.3f} ({t[1]:.2f}) |")
            b, t, n = reg(hh["y_exp"], hh[[xcol]], med_h); print(f"| {lab} | settle_D − SOQ_T on {xcol} | {n} | {b[0]:.3f} ({t[0]:.2f}) | {b[1]:.3f} ({t[1]:.2f}) |")
            b, t, n = reg(hh["y_exp"], hh[["P_new", xcol]], med_h); print(f"| {lab} | settle_D − SOQ_T on P_new + {xcol} | {n} | {b[0]:.3f} ({t[0]:.2f}) | P {b[1]:.3f} ({t[1]:.2f}), x {b[2]:.3f} ({t[2]:.2f}) |")

    # ---- stress dates and the non-spike window (forecast only)
    print("\n### Stress dates (debate-3 T0 list) and the non-spike window: the premium under each forecast\n")
    print("| D | VIX | contract | h | settle | E_b1 | P_b1 | E_new | P_new | z_new | s_new |\n|---|---|---|---|---|---|---|---|---|---|---|")
    for ds in T0_DATES:
        d = pd.Timestamp(ds)
        if d not in H.index:
            print(f"| {ds} | (no row) | | | | | | | | | |"); continue
        r = H.loc[d]
        print(f"| {ds} | {np.exp(r['lnVIX']):.2f} | {r['c']} | {r['h']} | {r['settle']:.2f} | {r['E_b1']:.2f} | {r['P_b1']:+.2f} | {r['E_new']:.2f} | {r['P_new']:+.2f} | {r['z_new']:+.2f} | {r['s_new']:.3f} |")
    ns = H.loc[NONSPIKE[0]:NONSPIKE[1]]
    print(f"\nNon-spike window {NONSPIKE[0]}..{NONSPIKE[1]} ({len(ns)} dates): P_b1 mean {ns['P_b1'].mean():+.2f} (share > 0: {(ns['P_b1'] > 0).mean():.2f}, share >= 1: {(ns['P_b1'] >= 1).mean():.2f}); "
          f"P_new mean {ns['P_new'].mean():+.2f} (share > 0: {(ns['P_new'] > 0).mean():.2f}); z_new mean {ns['z_new'].mean():+.2f} (share >= 0.33: {(ns['z_new'] >= Z_ON_SHORT).mean():.2f}, share <= 0: {(ns['z_new'] <= 0).mean():.2f}); "
          f"realised settle_D − SOQ_T mean {ns['y_exp'].mean():+.2f}.")
    mon = ns.groupby(ns.index.to_period("M")).agg(VIX=("lnVIX", lambda s: float(np.exp(s).mean())), P_b1=("P_b1", "mean"), P_new=("P_new", "mean"), z_new=("z_new", "mean"), y_exp=("y_exp", "mean"))
    mon.index = mon.index.astype(str); mon.index.name = "month"
    print(L.fmt(mon, "{:+.2f}"))

    # ---- Stage-1 verdict
    print("\n## Stage-1 rules (Critic R2 (d), applied verbatim)\n")
    labs = ["full"] if one_sample else ["full", "2014-"]
    labs2 = ["2014-"] if b2_one else labs
    s11 = all(res[("enc_b1", l)][1] >= 2 for l in labs); s12 = all(res[("enc_b2", l)][1] >= 2 for l in labs2)
    s13 = all(res[("dm_b1", l)][0] >= 0 for l in labs) and all(res[("dm_b2", l)][0] >= 0 for l in labs2)
    s14 = all(0.5 <= res[("t3", l)][0] <= 1.5 and res[("t3", l)][1] >= 2 for l in labs)
    s15 = all(res[("t4", l)][0] < 0 and res[("t4", l)][1] <= -2 for l in labs)
    s16 = res["corr_b1"] < 0.95
    print("| rule | line | values | result |\n|---|---|---|---|")
    print(f"| S1-1 | λ_new vs B1, t >= 2 | " + ", ".join(f"{l}: λ {res[('enc_b1', l)][0]:.3f} t {res[('enc_b1', l)][1]:.2f}" for l in labs) + f" | {'PASS' if s11 else 'FAIL'} |")
    print(f"| S1-2 | λ_new vs B2, t >= 2 | " + ", ".join(f"{l}{' (B2 sample ' + str(b2_start.date()) + '-)' if b2_one else ''}: λ {res[('enc_b2', l)][0]:.3f} t {res[('enc_b2', l)][1]:.2f}" for l in labs2) + f" | {'PASS' if s12 else 'FAIL'} |")
    print(f"| S1-3 | DM >= 0 vs B1 and B2 | " + ", ".join(f"{l}: B1 {res[('dm_b1', l)][0]:+.5f} (t {res[('dm_b1', l)][1]:+.2f})" for l in labs) + "; " + ", ".join(f"{l}: B2 {res[('dm_b2', l)][0]:+.5f} (t {res[('dm_b2', l)][1]:+.2f})" for l in labs2) + f" | {'PASS' if s13 else 'FAIL'} |")
    print(f"| S1-4 | to-expiry b in [0.5, 1.5], t >= 2 | " + ", ".join(f"{l}: b {res[('t3', l)][0]:.3f} t {res[('t3', l)][1]:.2f}" for l in labs) + f" | {'PASS' if s14 else 'FAIL'} |")
    print(f"| S1-5 | 5-day slope < 0, t <= -2 | " + ", ".join(f"{l}: b {res[('t4', l)][0]:.3f} t {res[('t4', l)][1]:.2f}" for l in labs) + f" | {'PASS' if s15 else 'FAIL'} |")
    print(f"| S1-6 | corr(P_new, P_b1) < 0.95 | {res['corr_b1']:.3f} | {'PASS' if s16 else 'FAIL'} |")
    stage1 = s11 and s12 and s13 and s14 and s15 and s16
    print(f"\n**Stage 1 {'PASS — Stage 2 runs' if stage1 else 'FAIL — the debate ends here (KILL, forecast-fails); Stage 2 is not run'}.** RSS {rss_gb():.2f} GB.\n")
    if not stage1:
        return

    # =============================================================================================== Stage 2 (book)
    Z = {(d, c): z for d, c, z in zip(H.index, H["c"], H["z_new"])}
    # simulate2 asks the decide function for the target contract it computes itself (same logic as held_contract)
    runs = {}
    runs["G0 two-sided z"] = P3.simulate2(days, vix_d, dmap, cmap, es, 0, ZBands(Z, True), 0.0)
    runs["G1 two-sided z + ES beta"] = P3.simulate2(days, vix_d, dmap, cmap, es, 0, ZBands(Z, True), 1.0)
    runs["G2 one-sided z"] = P3.simulate2(days, vix_d, dmap, cmap, es, 0, ZBands(Z, False), 0.0)
    runs["chk V1 (new loop)"] = P3.simulate2(days, vix_d, dmap, cmap, es, 0, lambda *a: -1.0, 0.0)
    runs["chk V4 (new loop)"] = P3.simulate2(days, vix_d, dmap, cmap, es, 0, lambda *a: -1.0, 1.0)
    runs["chk V7 (new loop)"] = P3.simulate2(days, vix_d, dmap, cmap, es, 0, lambda i, d, c, r, h: -1.0 if (pd.notna(vix_d.loc[d]) and vix_d.loc[d] > 20) else 0.0, 0.0)
    yrs = (days[-1] - days[0]).days / 365.25
    print("## Stage 2 — the books (simulate2 conventions: D+2 open, settle marks, S = 2, $80 / $10.8 per side)\n")
    g0 = runs["G0 two-sided z"]
    print("### T0 — z and the G0 state at the stress dates\n")
    print("| D | z_new | G0 sign decided at D (acts D+2) | G0 position on D | G2 position on D |\n|---|---|---|---|---|")
    for ds in T0_DATES:
        d = pd.Timestamp(ds)
        if d not in days: continue
        print(f"| {ds} | {Z.get((d, g0['targets'].loc[d]), np.nan):+.2f} | {g0['signs'].loc[d]:+.0f} | {-g0['exposure'].loc[d] / S:+.0f} | {-runs['G2 one-sided z']['exposure'].loc[d] / S:+.0f} |")
    rows2 = {}; nets = {}
    for name, r in runs.items():
        rows2[name] = C.stats(r); nets[name] = r["gross"] - r["cost"]
        im = P3.in_market_es(nets[name], r["gross"], r["fills_vx_s"] + r["fills_es_s"])
        net = nets[name]; sc = L.rescale_to_vol(net, BASE, 0.10)
        w = sc.loc[NONSPIKE[0]:NONSPIKE[1]]
        by = net.groupby(net.index.year).sum()
        rows2[name].update({"im_frac": im["in_market_frac"], "es975_ratio": im["es975_ratio"], "n_active": im["n_active"],
                            "top5_null": P3.top5_gaussian_null(net, im["n_active"]), "trans_yr": r["transitions"].sum() / yrs,
                            "roll_sw_yr": r["roll_switches"].sum() / yrs, "dd10_nonspike": L.max_dd(w, BASE), "pnl10_nonspike": float(w.sum() / BASE),
                            "short_share_nonspike": float((r["signs"].loc[NONSPIKE[0]:NONSPIKE[1]] < 0).mean()),
                            "share_2020": float(by.get(2020, 0) / net.sum()) if net.sum() != 0 else np.nan, "net_usd": float(net.sum())})
        # hedge-effect (ruling 18) for ES members
        if r["fills_es"] > 0:
            es_fill_days = r["fills_es_s"][r["fills_es_s"] > 0].index
            q = net / BASE; worst = q[q <= q.quantile(0.025)].index
            cov = np.mean([((es_fill_days <= dday) & (es_fill_days >= days[max(0, di[dday] - 20)])).any() for dday in worst]) if len(worst) else np.nan
            es_notional = float((r["fills_es_s"] * es["close"].reindex(days).ffill() * C.ES_PV).sum())
            vx_settle = pd.Series([cmap[c]["settle"].get(d, np.nan) if c else np.nan for d, c in zip(days, r["targets"])], index=days).ffill()
            vx_notional = float((r["fills_vx_s"] * vx_settle * L.PV).sum())
            rows2[name].update({"hedge_cov": float(cov), "hedge_notional_frac": es_notional / vx_notional if vx_notional else np.nan})
    t = pd.DataFrame(rows2).T
    print("\n### Grid members and regression checks against the lines\n")
    print(L.fmt(t[["gross_SR", "net1x", "net2x", "net3x", "SR_se", "dd10", "dd10_2018-02", "dd10_2020-03", "dd10_nonspike", "skew", "es975_ratio", "top5", "top5_null", "pos_yrs13", "share_2020"]], "{:.3f}"))
    print("\nRegression check: recorded V1 0.465 / V4 -0.039 / V7 0.555 net 1x; new loop: "
          f"V1 {t.loc['chk V1 (new loop)', 'net1x']:.3f}, V4 {t.loc['chk V4 (new loop)', 'net1x']:.3f}, V7 {t.loc['chk V7 (new loop)', 'net1x']:.3f}.")
    chk = abs(t.loc["chk V1 (new loop)", "net1x"] - 0.465) <= 0.01 and abs(t.loc["chk V4 (new loop)", "net1x"] + 0.039) <= 0.01 and abs(t.loc["chk V7 (new loop)", "net1x"] - 0.555) <= 0.01
    print(f"Regression check {'OK' if chk else 'MISMATCH - STOP'}.\n")
    print("### Activity, turnover, money (USD per year), hedge effect\n")
    cols = ["vol_ann_usd", "gross_usd_yr", "cost_usd_yr", "vx_sides_yr", "es_sides_yr", "trans_yr", "roll_sw_yr", "on_share", "im_frac", "n_active", "pnl10_nonspike", "short_share_nonspike", "net_usd"]
    cols += [c for c in ("hedge_cov", "hedge_notional_frac") if c in t.columns]
    print(L.fmt(t[cols], "{:.2f}"))
    print("\n### Stress windows at a 10 % vol target (window PnL, fraction of base)\n")
    print(L.fmt(t[[c for c in t.columns if c.startswith("w10_")]], "{:.3f}"))
    for name in ("G0 two-sided z", "G2 one-sided z", "G1 two-sided z + ES beta"):
        zh = pd.Series([Z.get((d, c), np.nan) for d, c in zip(days, runs[name]["targets"])], index=days)
        print(f"\n### Year table — {name}\n")
        yt = P3.year_table(runs[name], zh).rename(columns={"P_mean": "z_mean", "P_q10": "z_q10", "P_q90": "z_q90"})
        print(L.fmt(yt, "{:.2f}"))
    # T3 alpha over V1
    print("\n### S2-7 — alpha over the unconditional short (weekly USD per lot; NW 4 lags; ES = 1-contract weekly USD PnL)\n")
    e = es.loc[days[0]:days[-1]]; wk_es = e["pnl_long"].groupby(e.index.to_period("W")).sum()
    v1 = runs["chk V1 (new loop)"]; k3 = {}
    print("| book | sample | n weeks | alpha USD/yr per lot (t) | beta ES contracts per lot (t) |\n|---|---|---|---|---|")
    for name in ("G0 two-sided z", "G2 one-sided z", "G1 two-sided z + ES beta", "chk V1 (new loop)"):
        for diff in (False, True):
            if diff and name.startswith("chk"): continue
            ser = (nets[name] - (v1["gross"] - v1["cost"])) if diff else nets[name]
            wk = ser.groupby(days.to_period("W")).sum() / S
            for lab, a in (("full", None), ("2014-", pd.Period("2014-01-02", "W"))):
                mm = pd.DataFrame({"y": wk, "x": wk_es.reindex(wk.index).fillna(0.0)}).dropna()
                if a is not None: mm = mm[mm.index >= a]
                A = np.column_stack([np.ones(len(mm)), mm["x"].to_numpy()]); b, tt = P3.nw_ols(mm["y"].to_numpy(), A, 4)
                print(f"| {name}{' MINUS V1' if diff else ''} | {lab} | {len(mm)} | {b[0] * 52:,.0f} ({tt[0]:.2f}) | {b[1]:.3f} ({tt[1]:.2f}) |")
                if diff: k3[(name, lab)] = float(tt[0])
    print("\n### S2-8 — indicative D3/D7\n")
    grid = pd.DataFrame({k: nets[k] for k in ("G0 two-sided z", "G1 two-sided z + ES beta", "G2 one-sided z")})
    for k in grid.columns:
        print(f"- {P3.dsr_mintrl(grid, k)}")
    # pass table
    print("\n### Pass table (S2-1 … S2-8)\n")
    hedged_ok = {n: (n in t.index and "hedge_cov" in t.columns and pd.notna(t.loc[n, "hedge_cov"]) and t.loc[n, "hedge_cov"] >= 0.8 and t.loc[n, "hedge_notional_frac"] >= 0.05) for n in t.index}
    pt = pd.DataFrame({
        "S2-1_D2": (t["net1x"] >= 0.5) & (t["net2x"] >= 0.3) & (t["net3x"] > 0),
        "S2-2_D9": (t["dd10"] <= 0.15) & (t["dd10_2018-02"] <= 0.15) & (t["dd10_2020-03"] <= 0.15) & (t["es975_ratio"] <= 3) & ((t["skew"] >= -2) | pd.Series(hedged_ok)),
        "S2-3_D10": (t["top5"] <= 0.25) & (t["pos_yrs13"] >= 8),
        "S2-4_nonspike": t["dd10_nonspike"] <= 0.10,
        "S2-5_2020share": t["share_2020"] <= 0.5,
        "S2-6_turnover": pd.Series({n: (rows2[n]["vx_sides_yr"] + (rows2[n]["es_sides_yr"] if rows2[n]["es_sides_yr"] > 0 else 0)) <= (110 if rows2[n]["es_sides_yr"] > 0 else 80) for n in t.index}),
        "S2-7_alpha": pd.Series({n: (k3.get((n, "full"), -9) >= 2 and k3.get((n, "2014-"), -9) >= 2) for n in t.index}),
    })
    pt["ALL"] = pt.all(axis=1)
    print(L.fmt(pt.astype(str)))
    g0n = nets["G0 two-sided z"]; top = g0n.nlargest(5)
    print("\nG0 top-5 net days: " + ", ".join(f"{d.date()} {v:,.0f}" for d, v in top.items()) + f" (sum {top.sum():,.0f} of {g0n.sum():,.0f}).")
    g2n = nets["G2 one-sided z"]; top2 = g2n.nlargest(5)
    print("G2 top-5 net days: " + ", ".join(f"{d.date()} {v:,.0f}" for d, v in top2.items()) + f" (sum {top2.sum():,.0f} of {g2n.sum():,.0f}).")
    for name in ("G0 two-sided z", "G2 one-sided z"):
        net = nets[name]; sc = L.rescale_to_vol(net, BASE, 0.10); eq = sc.fillna(0).cumsum(); ddv = (eq.cummax() - eq) / BASE
        trough = ddv.idxmax(); peak = eq.loc[:trough].idxmax()
        print(f"{name}: DD10 peak {peak.date()} -> trough {trough.date()} ({ddv.max():.3f}); negative years {int((net.groupby(net.index.year).sum() < 0).sum())}/13.")
    print(f"\nRSS {rss_gb():.2f} GB.")


if __name__ == "__main__":
    main()
