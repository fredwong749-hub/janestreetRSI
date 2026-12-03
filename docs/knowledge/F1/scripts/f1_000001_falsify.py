"""F1-000001 falsification (debate R3, Lead). Reads ONLY through src.data.store.Store.as_of.

Not a backtest, not a strategy, not a registered feature. It answers "does a HAR-RV forecast of SPX realized
variance beat the cheap alternatives out of sample, including inside the 2018-02, 2020-03, 2022 and 2024-08
stress windows, and is the time-of-day profile stable?" Numbers feed the debate record; nothing here is PnL.

Usage:
  uv run python docs/knowledge/F1/scripts/f1_000001_falsify.py --store-root /home/fredw/quant/quant-vol-rsi/data/canonical \
      --out docs/knowledge/F1/scripts/f1_000001_falsify_out.md
Everything is as-of 2025-06-30 23:59:59 UTC (public cutoff). Memory: < 2 GB.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))  # repo root, for src.*
from src.data.store import Store  # noqa: E402

CUTOFF = pd.Timestamp("2025-06-30T23:59:59Z")
NY = "America/New_York"
EPISODES = {
    "2018-02 Volmageddon": ("2018-02-01", "2018-03-02"),
    "2020-03 Covid": ("2020-02-24", "2020-04-03"),
    "2022 bear": ("2022-01-03", "2022-12-30"),
    "2024-08 carry unwind": ("2024-08-01", "2024-08-09"),
    "2025-04 tariff": ("2025-04-02", "2025-04-30"),
}


# ----------------------------------------------------------------------------------------------- data (Store only)
def load_spx_rth(store: Store) -> pd.DataFrame:
    df = store.as_of(CUTOFF, "SPX", ["close", "session_phase"], table="bars_1m")
    df = df[df["session_phase"] == "rth"][["event_time", "close"]].reset_index(drop=True)
    df["event_time"] = pd.to_datetime(df["event_time"], utc=True)
    local = df["event_time"].dt.tz_convert(NY)
    df["date"] = local.dt.tz_localize(None).dt.normalize()
    df["minute_of_day"] = local.dt.hour * 60 + local.dt.minute
    return df


def intraday_returns(df: pd.DataFrame) -> pd.DataFrame:
    """Squared log returns between consecutive-minute RTH bars of the same date (same rule as rv_rth_30m)."""
    c = df["close"].astype(float).to_numpy()
    t = df["event_time"].to_numpy()
    same_day = (df["date"].to_numpy()[1:] == df["date"].to_numpy()[:-1])
    consecutive = (np.diff(t) == np.timedelta64(60, "s")) & same_day
    r = np.diff(np.log(c))
    ok = consecutive & np.isfinite(r)
    out = df.iloc[1:][["event_time", "date", "minute_of_day"]].reset_index(drop=True)
    out["r2"] = r * r
    return out[ok].reset_index(drop=True)


def daily_rv(ret: pd.DataFrame, bars: pd.DataFrame) -> pd.DataFrame:
    g = ret.groupby("date", sort=True)
    rv = g["r2"].sum().rename("rv")
    n = g["r2"].size().rename("n_ret")
    closes = bars.groupby("date", sort=True)["close"].agg(["first", "last"])
    d = pd.concat([rv, n, closes], axis=1).dropna(subset=["rv"])
    # overnight (previous close -> today's first print) squared log return, for information only
    d["r2_overnight"] = np.log(d["first"] / d["last"].shift(1)) ** 2
    d = d[d["n_ret"] >= 300]  # drop early-close / badly incomplete sessions from the forecasting sample
    return d


def load_vix(store: Store) -> pd.Series:
    v = store.as_of(CUTOFF, "VIX", ["close"], table="index_daily")
    idx = pd.to_datetime(v["event_time"], utc=True).dt.tz_localize(None).dt.normalize()
    return pd.Series(v["close"].astype(float).to_numpy(), index=idx, name="vix")


# ----------------------------------------------------------------------------------------------- HAR-RV
def har_design(rv: pd.Series) -> pd.DataFrame:
    x = pd.DataFrame({"d": rv, "w": rv.rolling(5).mean(), "m": rv.rolling(22).mean()})
    return np.log(x)


def rolling_har_forecast(logrv: pd.Series, X: pd.DataFrame, h: int, window: int) -> pd.DataFrame:
    """Rolling-window OLS of mean(log rv over next h days) on today's [1, d, w, m]; one-step-ahead OOS forecasts.

    Target y_t = mean_{j=1..h} log rv_{t+j}. The regression at date t uses only rows whose target is fully observed
    by t (i.e. rows up to t-h), so no future bar leaks into the coefficients.
    """
    y = pd.concat([logrv.shift(-j) for j in range(1, h + 1)], axis=1).mean(axis=1)
    df = pd.concat([y.rename("y"), X], axis=1).dropna()
    n = len(df)
    A = np.column_stack([np.ones(n), df[["d", "w", "m"]].to_numpy()])
    yv = df["y"].to_numpy()
    fc = np.full(n, np.nan)
    beta_hist = []
    for i in range(window + h, n):
        lo, hi = i - window - h, i - h  # training rows whose targets are known at row i
        beta, *_ = np.linalg.lstsq(A[lo:hi], yv[lo:hi], rcond=None)
        fc[i] = A[i] @ beta
        if i % 250 == 0:
            beta_hist.append((df.index[i], beta))
    out = pd.DataFrame({"y": yv, "har": fc}, index=df.index)
    out["rw"] = X["d"].reindex(df.index)                       # random walk: today's log rv
    out["m22"] = X["m"].reindex(df.index)                      # 22-day mean
    return out, beta_hist


def qlike(y_var: np.ndarray, f_var: np.ndarray) -> float:
    return float(np.mean(y_var / f_var - np.log(y_var / f_var) - 1.0))


def mse_log(y: np.ndarray, f: np.ndarray) -> float:
    return float(np.mean((y - f) ** 2))


def loss_table(fc: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    rows = []
    for c in cols:
        m = fc[[c, "y"]].dropna()
        rows.append({"model": c, "n": len(m), "MSE_log": mse_log(m["y"].to_numpy(), m[c].to_numpy()),
                     "QLIKE": qlike(np.exp(m["y"].to_numpy()), np.exp(m[c].to_numpy()))})
    return pd.DataFrame(rows).set_index("model")


def mincer_zarnowitz(fc: pd.DataFrame, col: str) -> tuple[float, float, float]:
    m = fc[[col, "y"]].dropna()
    A = np.column_stack([np.ones(len(m)), m[col].to_numpy()])
    beta, *_ = np.linalg.lstsq(A, m["y"].to_numpy(), rcond=None)
    resid = m["y"].to_numpy() - A @ beta
    r2 = 1 - resid.var() / m["y"].to_numpy().var()
    return float(beta[0]), float(beta[1]), float(r2)


# ----------------------------------------------------------------------------------------------- time of day
def tod_table(ret: pd.DataFrame, by_year: bool = True) -> pd.DataFrame:
    bucket = ((ret["minute_of_day"] - (9 * 60 + 30)) // 30).clip(lower=0, upper=12)
    r = ret.assign(bucket=bucket, year=ret["date"].dt.year)
    daily_tot = r.groupby("date")["r2"].transform("sum")
    r["share"] = r["r2"] / daily_tot
    share = r.groupby(["year", "bucket"])["share"].sum() / r.groupby(["year", "bucket"])["date"].nunique()
    return share.unstack("bucket")


# ----------------------------------------------------------------------------------------------- card-specific (Critic R2 spec)
DECISION_MIN = 10 * 60          # bar labelled 10:00 ET
OPEN_MIN = 9 * 60 + 30
T_DECISION = pd.Timedelta(hours=10, minutes=1, seconds=1)   # 10:01:01 ET: the 10:00 bar (label) is visible (+61 s)


def chain_1010(bars: pd.DataFrame) -> pd.DataFrame:
    """Per session d (Critic R2 (b)): Y_d = squared consecutive-minute log returns of RTH bars of d-1 after the 10:00
    bar + [ln C_d(first bar) - ln C_{d-1}(last bar)]^2 + squared consecutive-minute returns of d up to the 10:00 bar.
    O_d = the REGISTERED pure function src.features.rv.rv_rth_30m(events, T = 10:01:01 ET of d) (29 returns).
    Sessions with a missing 10:00 bar: Y of that session and of the next are NaN (no bridging); missing 16:00
    closing print: counted, the overnight return then starts at the last available bar."""
    from src.features.rv import rv_rth_30m
    b = bars.sort_values("event_time").reset_index(drop=True)
    c = np.log(b["close"].astype(float).to_numpy())
    r2 = np.r_[np.nan, np.diff(c) ** 2]
    t = b["event_time"].to_numpy()
    same_min = np.r_[False, np.diff(t) == np.timedelta64(60, "s")]
    date = b["date"].to_numpy()
    new_day = np.r_[True, date[1:] != date[:-1]]
    valid = (same_min | new_day) & np.isfinite(r2)
    r2 = np.where(valid, r2, np.nan)
    mod = b["minute_of_day"].to_numpy()
    sess = pd.factorize(b["date"])[0]
    win = sess + (mod > DECISION_MIN).astype(int)
    df = pd.DataFrame({"win": win, "r2": r2, "mod": mod, "sess": sess, "new_day": new_day})
    rv = df.groupby("win")["r2"].sum(min_count=1)
    nret = df.groupby("win")["r2"].count()
    ov = df[df["new_day"]].groupby("sess")["r2"].first()
    has_10 = pd.Series(mod == DECISION_MIN).groupby(sess).any()
    has_close = pd.Series(mod == 16 * 60).groupby(sess).any()
    last_mod = pd.Series(mod).groupby(sess).max()
    dates = pd.Series(pd.unique(b["date"]))
    idx = range(len(dates))
    out = pd.DataFrame({"date": dates, "Y": rv.reindex(idx).to_numpy(), "n_ret": nret.reindex(idx).fillna(0).to_numpy(),
                        "r2_overnight": ov.reindex(idx).to_numpy(), "has_10": has_10.reindex(idx).to_numpy(),
                        "has_close": has_close.reindex(idx).to_numpy(), "last_mod": last_mod.reindex(idx).to_numpy()}).set_index("date")
    # O_d via the registered function on the session's own bars at T = 10:01:01 ET (the function reads only [T-31m, T])
    O = np.full(len(dates), np.nan)
    for i, (d, g) in enumerate(b.groupby("date", sort=True)):
        T = (pd.Timestamp(d).tz_localize(NY) + T_DECISION).tz_convert("UTC")
        O[i] = rv_rth_30m(g[["event_time", "close"]], T)
    out["O"] = O
    ok = out["has_10"] & out["has_10"].shift(1, fill_value=False)
    out.loc[~ok, "Y"] = np.nan
    return out


def ols_forecast(y: pd.Series, X: pd.DataFrame, mode: str, min_obs: int = 250, window: int = 1000, log: bool = False) -> pd.Series:
    """One-session-ahead OOS forecasts of y_t (= Y_{t+1}) from X_t. Training rows at decision t are rows s <= t-1
    whose target Y_{s+1} is complete at 10:01 of t (s+1 <= t). mode 'expanding' (from min_obs rows) or 'rolling'
    (last `window` rows). log=True fits ln y on ln X and returns exp(yhat + s^2/2) (s^2 = training residual variance)."""
    df = pd.concat([y.rename("y"), X], axis=1).dropna()
    yy = df["y"].to_numpy(); XX = df[X.columns].to_numpy()
    if log:
        yy = np.log(yy); XX = np.log(XX)
    A = np.column_stack([np.ones(len(df)), XX])
    fc = np.full(len(df), np.nan)
    for i in range(len(df)):
        lo = 0 if mode == "expanding" else max(0, i - window)
        n = i - lo
        if n < min_obs or (mode == "rolling" and n < window):
            continue
        beta, *_ = np.linalg.lstsq(A[lo:i], yy[lo:i], rcond=None)
        f = A[i] @ beta
        if log:
            s2 = float(np.mean((yy[lo:i] - A[lo:i] @ beta) ** 2))
            f = np.exp(f + 0.5 * s2)
        fc[i] = f
    return pd.Series(fc, index=df.index)


def qlike_series(y: np.ndarray, f: np.ndarray) -> np.ndarray:
    f = np.maximum(f, 1e-8)
    return y / f - np.log(y / f) - 1.0


def nw_t(x: np.ndarray, lags: int = 5) -> float:
    """t-statistic of mean(x) with a Newey-West (Bartlett, `lags`) long-run variance."""
    x = x - x.mean() + x.mean()  # no-op, keep float
    n = len(x); m = x.mean(); u = x - m
    v = float(u @ u) / n
    for L in range(1, lags + 1):
        v += 2 * (1 - L / (lags + 1)) * float(u[L:] @ u[:-L]) / n
    return float(m / np.sqrt(v / n)) if v > 0 else float("nan")


def hac_cov(A: np.ndarray, u: np.ndarray, lags: int) -> np.ndarray:
    XtX_inv = np.linalg.inv(A.T @ A)
    S = (A * u[:, None]).T @ (A * u[:, None])
    for L in range(1, lags + 1):
        w = 1 - L / (lags + 1)
        G = (A[L:] * u[L:, None]).T @ (A[:-L] * u[:-L, None])
        S += w * (G + G.T)
    return XtX_inv @ S @ XtX_inv


def mz(y: np.ndarray, f: np.ndarray) -> dict[str, float]:
    A = np.column_stack([np.ones(len(y)), f])
    beta, *_ = np.linalg.lstsq(A, y, rcond=None)
    u = y - A @ beta
    V = hac_cov(A, u, 5)
    return {"a": beta[0], "t_a": beta[0] / np.sqrt(V[0, 0]), "b": beta[1], "t_b_eq_1": (beta[1] - 1) / np.sqrt(V[1, 1]),
            "R2": 1 - u.var() / y.var()}


def load_es_decision(store: Store) -> pd.DataFrame:
    """ES.c.0 per NY session: F = close of the 10:00 bar (sizing price), P = open of the first RTH bar labelled
    >= 10:02 (the engine's earliest fill for a 10:01 decision), the session's first/last RTH prints per contract."""
    es = store.as_of(CUTOFF, "ES.c.0", ["open", "close", "session_phase", "contract_id"], table="bars_1m")
    es = es[es["session_phase"] == "rth"][["event_time", "open", "close", "contract_id"]].reset_index(drop=True).copy()
    es["event_time"] = pd.to_datetime(es["event_time"], utc=True)
    local = es["event_time"].dt.tz_convert(NY)
    es["date"] = local.dt.tz_localize(None).dt.normalize()
    es["mod"] = local.dt.hour * 60 + local.dt.minute
    es = es.sort_values("event_time").reset_index(drop=True)
    F = es[es["mod"] == DECISION_MIN].groupby("date")["close"].first().rename("F")
    dec = es[es["mod"] >= DECISION_MIN + 2].groupby("date").first()[["open", "contract_id"]].rename(columns={"open": "P", "contract_id": "cid"})
    first = es.groupby("date").first()[["open", "contract_id"]].rename(columns={"open": "p_first", "contract_id": "cid_first"})
    last = es.groupby("date").last()[["close", "contract_id"]].rename(columns={"close": "p_last", "contract_id": "cid_last"})
    out = pd.concat([F, dec, first, last], axis=1)
    out["F"] = out["F"].fillna(out["P"])
    return out


def mapping_standin(fc: pd.Series, sigma_bar_d: pd.Series, es: pd.DataFrame, vol_target: float = 0.10, base: float = 1e6,
                    lev_cap: float = 2.0, pv: float = 50.0, cost_per_fill: float = 10.8, rv22: pd.Series | None = None) -> pd.DataFrame:
    """Critic R2 (b) mapping stand-in. n_d = clip(round(0.1*base/(pv*F_d*sqrt(252*fc_d))), 0, floor(2*base/(pv*F_d))).
    Return R_{d+1} = ln P_{d+1} - ln P_d (10:02 opens), spliced across a contract change at the outgoing bar close /
    incoming bar open (no spread jump). PnL = n_d*pv*F_d*(e^R - 1) - 10.8*|n_d - n_{d-1}| - 2*10.8*n_d*1[roll].
    Constant benchmark: same formula with the CAUSAL sigma_bar_d = sqrt(252 * expanding mean of Y up to d).
    Variants recorded for the second debate: 1/sigma^2 (Moreira-Muir weight), monthly rebalance, M-M trailing RV."""
    df = pd.DataFrame({"fc": fc, "sb": sigma_bar_d}).join(es, how="inner").dropna(subset=["P", "F", "fc", "sb"])
    if rv22 is not None:
        df = df.join(rv22.rename("rv22"))
    df = df[df["fc"] > 0]
    nxt = df.shift(-1)
    same = (df["cid"].astype(str) == nxt["cid"].astype(str)).fillna(False).astype(bool).to_numpy()
    r_same = np.log(nxt["P"] / df["P"])
    r_roll = np.log(df["p_last"] / df["P"]) + np.log(nxt["P"] / nxt["p_first"])
    df["R"] = np.where(same, r_same.to_numpy(dtype=float), r_roll.to_numpy(dtype=float))
    df["rolled"] = ~same
    df = df.iloc[:-1]
    n_cap = np.floor(lev_cap * base / (df["F"] * pv))
    sig = np.sqrt(252.0 * df["fc"])
    df["w"] = vol_target / sig                                                   # unquantised exposure (fraction of base)
    df["n"] = np.clip(np.round(vol_target * base / (df["F"] * pv * sig)), 0, n_cap)
    df["n_const"] = np.clip(np.round(vol_target * base / (df["F"] * pv * df["sb"])), 0, n_cap)
    df["n_var"] = np.clip(np.round(vol_target * base * df["sb"] / (df["F"] * pv * 252.0 * df["fc"])), 0, n_cap)
    month = pd.Index(df.index).to_period("M")
    first = pd.Series(~month.duplicated(), index=df.index)
    df["n_monthly"] = df["n"].where(first).ffill()
    if "rv22" in df.columns:
        df["n_mm"] = np.clip(np.round(vol_target * base * df["sb"] / (df["F"] * pv * 252.0 * df["rv22"])), 0, n_cap).where(first).ffill()
    for col, tag in (("n", "mgd"), ("n_const", "const"), ("n_var", "var"), ("n_monthly", "monthly"), ("n_mm", "mm")):
        if col not in df.columns or df[col].isna().all():
            continue
        n = df[col]
        gross = n * pv * df["F"] * (np.exp(df["R"]) - 1.0)
        changes = n.diff().abs().fillna(n.abs())
        cost = changes * cost_per_fill + df["rolled"].astype(float) * n.abs() * 2 * cost_per_fill
        df[f"gross_{tag}"] = gross; df[f"cost_{tag}"] = cost; df[f"pnl_{tag}"] = gross - cost
    # unquantised managed (fraction exposure w, no lot grid, no costs): prices the lot grid
    df["pnl_w"] = df["w"] * base * (np.exp(df["R"]) - 1.0)
    return df


def sharpe(x: pd.Series) -> float:
    x = x.to_numpy(dtype=float)
    return float("nan") if len(x) < 2 or x.std(ddof=1) == 0 else float(x.mean() / x.std(ddof=1) * np.sqrt(252))


def max_dd(pnl: pd.Series, base: float = 1e6) -> float:
    cum = pnl.cumsum()
    return float(((cum - cum.cummax()) / base).min())


def max_dd_rescaled(pnl: pd.Series, base: float = 1e6, target: float = 0.10) -> float:
    """Max drawdown after rescaling the series to a 10% full-sample realised vol (the judge's D9 convention as
    the Critic reads it)."""
    vol = pnl.std(ddof=1) * np.sqrt(252) / base
    return max_dd(pnl * (target / vol), base) if vol > 0 else float("nan")


def alpha_hac(y: pd.Series, x: pd.Series) -> tuple[float, float]:
    A = np.column_stack([np.ones(len(y)), x.to_numpy()])
    beta, *_ = np.linalg.lstsq(A, y.to_numpy(), rcond=None)
    u = y.to_numpy() - A @ beta
    V = hac_cov(A, u, 5)
    return float(beta[0] * 252), float(beta[0] / np.sqrt(V[0, 0]))


def card_sections(bars: pd.DataFrame, store: Store, lines: list[str]) -> dict[str, object]:
    verdict: dict[str, object] = {}
    ch = chain_1010(bars)
    Y = ch["Y"]
    X = pd.DataFrame({"d": Y, "w": Y.rolling(5).mean(), "m": Y.rolling(22).mean(), "o": ch["O"]})
    y = Y.shift(-1)                                   # target: Y_{d+1}
    vix = load_vix(store)
    vix_d = ((vix / 100.0) ** 2 / 252.0).reindex(ch.index).shift(1)      # VIX close of d-1, visible at 10:01 of d
    ratio = (Y / vix_d)
    vix_adj = vix_d * ratio.expanding(min_periods=250).mean().shift(1)    # causal bias factor (known at d: uses Y up to d... see note)
    lines += ["## R3 part A: forecast claim (Critic R2 (b) spec). Y_d = 10:00(d-1)->10:00(d) chain variance incl. the overnight "
              "gap as one squared return; O_d = registered rv_rth_30m at 10:01:01 ET; target Y_{d+1}; OOS 2010-06-07..2025-06-30", ""]
    n_missing_10 = int((~ch["has_10"]).sum()); n_missing_close = int((~ch["has_close"]).sum())
    lines += [f"Sessions {len(ch)} ({ch.index.min().date()} .. {ch.index.max().date()}); sessions without a 10:00 bar: {n_missing_10}; "
              f"without the 16:00 closing print: {n_missing_close} (overnight return then starts at the last available bar); "
              f"usable Y: {int(Y.notna().sum())}; mean returns per Y window {ch.loc[Y.notna(), 'n_ret'].mean():.1f}; "
              f"median share of Y from the overnight return: {float(np.nanmedian(ch['r2_overnight'] / Y)):.3f}; "
              f"median O_d / Y_d: {float(np.nanmedian(ch['O'] / Y)):.3f}", ""]
    models = {
        "har4_exp": ols_forecast(y, X[["d", "w", "m", "o"]], "expanding"),
        "har3_exp": ols_forecast(y, X[["d", "w", "m"]], "expanding"),
        "har4_log_exp": ols_forecast(y, X[["d", "w", "m", "o"]], "expanding", log=True),
        "har4_roll1000": ols_forecast(y, X[["d", "w", "m", "o"]], "rolling"),
        "har3_roll1000": ols_forecast(y, X[["d", "w", "m"]], "rolling"),
        "har4_log_roll1000": ols_forecast(y, X[["d", "w", "m", "o"]], "rolling", log=True),
        "rw": X["d"], "m22": X["m"], "vix": vix_d, "vix_adj": vix_adj,
    }
    all_ = pd.concat([y.rename("y")] + [v.rename(k) for k, v in models.items()], axis=1).loc["2010-06-07":"2025-06-30"]
    common = all_.dropna()
    lines += [f"OOS rows with every model defined: {common.index.min().date()} .. {common.index.max().date()}, n={len(common)} "
              f"(rolling-1000 models start {all_['har4_roll1000'].first_valid_index().date()}); forecasts <= 0 clipped to 1e-8: "
              f"{int((common[list(models)] <= 0).sum().sum())}", ""]
    yv = common["y"].to_numpy()
    L = {k: qlike_series(yv, common[k].to_numpy()) for k in models}
    pooled = pd.DataFrame({k: {"QLIKE": L[k].mean(), "MSE_log": np.mean((np.log(yv) - np.log(np.maximum(common[k].to_numpy(), 1e-8))) ** 2),
                               "MSE_x1e8": np.mean((yv - common[k].to_numpy()) ** 2) * 1e8} for k in models}).T
    lines += ["### Pooled OOS loss (common sample)", fmt(pooled), ""]
    dm = {f"har4_exp - {k}": nw_t(L["har4_exp"] - L[k]) for k in ("har3_exp", "rw", "m22", "vix_adj", "har4_log_exp", "har4_roll1000")}
    dm["har4_roll1000 - har3_roll1000"] = nw_t(L["har4_roll1000"] - L["har3_roll1000"])
    dm["har4_roll1000 - rw"] = nw_t(L["har4_roll1000"] - L["rw"])
    dm["har4_roll1000 - vix_adj"] = nw_t(L["har4_roll1000"] - L["vix_adj"])
    dm["har4_log_roll1000 - rw"] = nw_t(L["har4_log_roll1000"] - L["rw"])
    dm["har4_log_roll1000 - vix_adj"] = nw_t(L["har4_log_roll1000"] - L["vix_adj"])
    dm["har4_log_roll1000 - har4_exp"] = nw_t(L["har4_log_roll1000"] - L["har4_exp"])
    lines += ["### Diebold-Mariano t (QLIKE loss differential, Newey-West lag 5; negative = first model better)",
              fmt(pd.DataFrame({"DM_t": dm}).T.T), ""]
    # per-year wins on the per-model-defined sample (har4_exp vs each benchmark)
    yr_rows = []
    for yv_, sub in all_.groupby(all_.index.year):
        row = {"year": yv_, "n": int(sub["y"].notna().sum())}
        for k in ("har4_exp", "har3_exp", "har4_log_exp", "har4_roll1000", "har4_log_roll1000", "rw", "m22", "vix_adj"):
            m = sub[["y", k]].dropna()
            row[f"Q_{k}"] = qlike_series(m["y"].to_numpy(), m[k].to_numpy()).mean() if len(m) else np.nan
        yr_rows.append(row)
    yr = pd.DataFrame(yr_rows).set_index("year")
    yr["har4_beats_rw"] = yr["Q_har4_exp"] < yr["Q_rw"]
    yr["har4_beats_har3"] = yr["Q_har4_exp"] < yr["Q_har3_exp"]
    yr["har4_beats_vixadj"] = yr["Q_har4_exp"] < yr["Q_vix_adj"]
    yr["roll_beats_rw"] = yr["Q_har4_roll1000"] < yr["Q_rw"]
    yr["logroll_beats_rw"] = yr["Q_har4_log_roll1000"] < yr["Q_rw"]
    lines += ["### QLIKE by calendar year (each model on the rows where it is defined)", fmt(yr), ""]
    ny = len(yr)
    verdict["F-a years har4_exp beats rw"] = f"{int(yr['har4_beats_rw'].sum())}/{ny}"
    verdict["years har4_roll1000 beats rw"] = f"{int(yr['roll_beats_rw'].dropna().sum())}/{int(yr['Q_har4_roll1000'].notna().sum())}"
    verdict["years har4_log_roll1000 beats rw"] = f"{int(yr['logroll_beats_rw'].dropna().sum())}/{int(yr['Q_har4_log_roll1000'].notna().sum())}"
    verdict["years har4_exp beats har3_exp"] = f"{int(yr['har4_beats_har3'].sum())}/{ny}"
    verdict["years har4_exp beats vix_adj"] = f"{int(yr['har4_beats_vixadj'].sum())}/{ny}"
    # full-sample coefficient of O with HAC t (level, expanding = full sample at the end)
    df = pd.concat([y.rename("y"), X], axis=1).dropna()
    A = np.column_stack([np.ones(len(df)), df[["d", "w", "m", "o"]].to_numpy()])
    beta, *_ = np.linalg.lstsq(A, df["y"].to_numpy(), rcond=None)
    V = hac_cov(A, df["y"].to_numpy() - A @ beta, 5)
    tt = beta / np.sqrt(np.diag(V))
    coef = pd.DataFrame({"beta": beta, "t_NW5": tt}, index=["const", "d", "w", "m", "o"])
    lines += ["### Full-sample level HAR4 coefficients with Newey-West(5) t-stats", fmt(coef), ""]
    verdict["F-b b4 HAC t"] = f"{tt[4]:.2f}"; verdict["F-b DM t har4-har3 (exp)"] = f"{dm['har4_exp - har3_exp']:.2f}"
    verdict["F-d DM t har4-vix_adj (exp)"] = f"{dm['har4_exp - vix_adj']:.2f}"
    mzt = {k: mz(yv, common[k].to_numpy()) for k in ("har4_exp", "har4_log_exp", "har4_roll1000", "har4_log_roll1000", "har3_exp", "rw", "vix_adj")}
    lines += ["### Mincer-Zarnowitz y = a + b*forecast (HAC t: a vs 0, b vs 1)", fmt(pd.DataFrame(mzt).T), ""]
    verdict["F-c MZ slope har4_exp"] = f"{mzt['har4_exp']['b']:.3f} (t_a={mzt['har4_exp']['t_a']:.2f})"
    # stress windows
    ep_rows = []; worst_lines = []
    for name, (a, b) in EPISODES.items():
        sub = all_.loc[a:b].dropna(subset=["y"])
        row = {"episode": name, "n": len(sub)}
        for k in ("har4_exp", "har3_exp", "har4_roll1000", "har4_log_roll1000", "rw", "m22", "vix", "vix_adj"):
            m = sub[["y", k]].dropna()
            row[f"Q_{k}"] = qlike_series(m["y"].to_numpy(), m[k].to_numpy()).mean() if len(m) else np.nan
        ep_rows.append(row)
        w = sub.assign(ratio=sub["har4_exp"] / sub["y"]).nsmallest(5, "ratio")
        worst_lines.append(f"- {name}: har4_exp/y on the 5 worst days: " + ", ".join(f"{d.date()} {r:.2f}" for d, r in zip(w.index, w["ratio"])))
    ep = pd.DataFrame(ep_rows).set_index("episode")
    lines += ["### Stress windows: mean QLIKE per model", fmt(ep), "", *worst_lines, ""]
    verdict["F-e stress windows har4_exp loses to rw"] = f"{int((ep['Q_har4_exp'] > ep['Q_rw']).sum())}/{len(ep)}"
    # ---- mapping
    es = load_es_decision(store)
    sigma_bar_d = np.sqrt(252.0 * Y.expanding(min_periods=250).mean())      # causal: Y up to d (Y_d complete at 10:01 of d)
    lines += ["## R3 part B: mapping stand-in (no engine), forecast = har4_exp (the card's T1). n_d = clip(round(1e5/(50 F_d sqrt(252 fc_d))), 0, "
              "floor(2e6/(50 F_d))); F_d = ES 10:00 close; hold from the 10:02 open of d to the 10:02 open of the next ES session; "
              "costs $10.8 per lot per fill on lot changes and 2 fills per lot per roll; constant benchmark = same rule with the "
              "causal expanding sigma_bar_d", ""]
    ms = mapping_standin(models["har4_exp"], sigma_bar_d, es, rv22=X["m"])
    variants = [k for k in ("mgd", "const", "var", "monthly", "mm") if f"pnl_{k}" in ms.columns]
    lines += ["Variants: mgd = the card's rule; const = constant-fraction benchmark; var = daily 1/sigma^2 (Moreira-Muir weight, "
              "scaled to the same exposure at sigma_bar); monthly = card's rule set on the first session of each month; "
              "mm = monthly, trailing-22-session realised variance in place of the forecast; w = unquantised exposure, no costs", ""]
    lines += [f"Sessions {ms.index.min().date()} .. {ms.index.max().date()}, n={len(ms)}; rolls {int(ms['rolled'].sum())}; managed lots mean "
              f"{ms['n'].mean():.2f} / median {ms['n'].median():.0f} / min {ms['n'].min():.0f} / max {ms['n'].max():.0f}; constant lots mean "
              f"{ms['n_const'].mean():.2f}; share of sessions with n_d = n_(d-1): {(ms['n'].diff().fillna(1) == 0).mean():.3f}; "
              f"share with n_d = n_const_d: {(ms['n'] == ms['n_const']).mean():.3f}; share of 2019-25 sessions with n_d <= 4: "
              f"{(ms.loc['2019':, 'n'] <= 4).mean():.3f}", ""]
    yrs = ms.groupby(ms.index.year)
    full = {}
    for k in variants + ["w"]:
        s = ms[f"pnl_{k}"]
        full[k] = {"Sharpe_net": sharpe(s), "Sharpe_gross": sharpe(ms[f"gross_{k}"]) if f"gross_{k}" in ms else sharpe(s),
                   "net_pnl": s.sum(), "costs": ms[f"cost_{k}"].sum() if f"cost_{k}" in ms else 0.0,
                   "ann_vol": s.std(ddof=1) * np.sqrt(252) / 1e6, "maxDD_base": max_dd(s), "maxDD_10pct_rescaled": max_dd_rescaled(s),
                   "skew": float(s.skew()), "pos_years": int(sum(g[f"pnl_{k}"].sum() > 0 for _, g in yrs)),
                   "years_beat_const": int(sum(sharpe(g[f"pnl_{k}"]) > sharpe(g["pnl_const"]) for _, g in yrs)),
                   "top5_share": float(s.nlargest(5).sum() / s.sum()) if s.sum() > 0 else np.nan}
    lines += ["### Full sample 2010-06-07..2025-06", fmt(pd.DataFrame(full).T, "{:.3f}"), ""]
    a_ann, a_t = alpha_hac(ms["pnl_mgd"] / 1e6, ms["pnl_const"] / 1e6)
    lines += [f"Alpha of managed on constant (daily, HAC t, lag 5): {a_ann*100:.2f}% per year, t = {a_t:.2f}", ""]
    yrt = yrs.apply(lambda g: pd.Series({"n": len(g), "S_mgd": sharpe(g["pnl_mgd"]), "S_const": sharpe(g["pnl_const"]),
                                         "diff": sharpe(g["pnl_mgd"]) - sharpe(g["pnl_const"]), "S_w": sharpe(g["pnl_w"]),
                                         "pnl_mgd": g["pnl_mgd"].sum(), "pnl_const": g["pnl_const"].sum(),
                                         "n_min": g["n"].min(), "n_med": g["n"].median(), "n_max": g["n"].max()}))
    lines += ["### By year", fmt(yrt, "{:.2f}"), ""]
    fy = yrt.loc[2011:2024]
    verdict["F-m1 pooled Sharpe managed - constant (net)"] = f"{full['mgd']['Sharpe_net'] - full['const']['Sharpe_net']:+.3f}"
    verdict["F-m1 full years 2011-2024 managed beats constant"] = f"{int((fy['diff'] > 0).sum())}/{len(fy)}"
    verdict["F-m2 alpha HAC t"] = f"{a_t:.2f}"
    blk = np.minimum((np.arange(len(ms)) * 6) // len(ms), 5)
    bl = ms.groupby(blk).apply(lambda g: pd.Series({"from": g.index.min().date(), "to": g.index.max().date(),
                                                   **{f"S_{k}": sharpe(g[f"pnl_{k}"]) for k in variants},
                                                   "maxDD_mgd_base": max_dd(g["pnl_mgd"]), "maxDD_const_base": max_dd(g["pnl_const"])}))
    lines += ["### Six contiguous blocks (CPCV N=6 group proxy)", fmt(bl, "{:.3f}"),
              "Blocks where the variant beats const: " + ", ".join(f"{k} {int((bl[f'S_{k}'] > bl['S_const']).sum())}/6" for k in variants if k != "const"), ""]
    ep2 = []
    for name, (a, b) in EPISODES.items():
        g = ms.loc[a:b]
        if len(g) < 3:
            continue
        ep2.append({"episode": name, "n": len(g), "pnl_mgd": g["pnl_mgd"].sum(), "pnl_const": g["pnl_const"].sum(),
                    "DD_mgd_base": max_dd(g["pnl_mgd"]), "DD_const_base": max_dd(g["pnl_const"]),
                    "DD_mgd_10pct": max_dd(g["pnl_mgd"] * (0.10 / full["mgd"]["ann_vol"])),
                    "DD_const_10pct": max_dd(g["pnl_const"] * (0.10 / full["const"]["ann_vol"])),
                    "lots_first": g["n"].iloc[0], "lots_min": g["n"].min(), "lots_mean": g["n"].mean()})
    ep2 = pd.DataFrame(ep2).set_index("episode")
    lines += ["### Stress windows (USD on the $1M base; '10pct' = series rescaled to 10% full-sample realised vol)", fmt(ep2, "{:.3f}"), ""]
    verdict["F-m3 managed maxDD 10%-rescaled full sample"] = f"{full['mgd']['maxDD_10pct_rescaled']:.3f}"
    verdict["F-m3 managed maxDD 10%-rescaled 2020-02-24..04-03"] = f"{ep2.loc['2020-03 Covid', 'DD_mgd_10pct']:.3f}"
    verdict["F-m4 share of 2019-25 sessions with n<=4"] = f"{(ms.loc['2019':, 'n'] <= 4).mean():.3f}"
    verdict["D10 top-5-day share (managed)"] = f"{full['mgd']['top5_share']:.3f}"
    lines += ["### Pre-committed thresholds (Critic R2 (b)) against the numbers", fmt(pd.DataFrame({"value": verdict}).T.T), ""]
    return verdict


# ----------------------------------------------------------------------------------------------- report
def fmt(df: pd.DataFrame, floatfmt: str = "{:.4f}") -> str:
    """Hand-written markdown table (no tabulate dependency)."""
    def cell(v: object) -> str:
        if isinstance(v, (float, np.floating)):
            return "nan" if not np.isfinite(v) else floatfmt.format(float(v))
        if isinstance(v, (bool, np.bool_)):
            return "yes" if v else "no"
        return str(v)
    cols = [str(c) for c in df.columns]
    head = "| " + str(df.index.name or "") + " | " + " | ".join(cols) + " |"
    sep = "|" + "---|" * (len(cols) + 1)
    body = ["| " + cell(i) + " | " + " | ".join(cell(v) for v in row) + " |" for i, row in zip(df.index, df.to_numpy())]
    return "\n".join([head, sep, *body])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--store-root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--window", type=int, default=1000, help="rolling OLS window in trading days")
    args = ap.parse_args()

    store = Store(args.store_root)
    bars = load_spx_rth(store)
    ret = intraday_returns(bars)
    d = daily_rv(ret, bars)
    vix = load_vix(store)
    lines: list[str] = [f"# F1-000001 falsification output (as-of {CUTOFF}, store {args.store_root})", ""]
    lines += [f"SPX RTH 1-minute bars: {len(bars):,} rows; valid 1-minute returns: {len(ret):,}; "
              f"sessions with >=300 returns: {len(d):,} ({d.index.min().date()} .. {d.index.max().date()}).", ""]

    card_sections(bars, store, lines)
    lines += ["", "# Appendix: Lead pre-check on close-to-close RTH RV (before R2; horizons 1/5/22, rolling 1000, not the card's chain)", ""]
    X = har_design(d["rv"])
    logrv = np.log(d["rv"])
    # implied: VIX^2 is an annualised 30-calendar-day variance; per-trading-day variance = VIX^2 / 252 (in %^2)
    implied = np.log((vix.reindex(d.index) / 100.0) ** 2 / 252.0)
    results = {}
    for h in (1, 5, 22):
        fc, betas = rolling_har_forecast(logrv, X, h, args.window)
        fc["vix"] = implied.reindex(fc.index)
        # bias-corrected implied: subtract the rolling mean of (vix - y) known at t (lagged by h)
        bias = (fc["vix"] - fc["y"]).shift(h).rolling(args.window, min_periods=250).mean()
        fc["vix_adj"] = fc["vix"] - bias
        # combination: HAR with log VIX as an extra regressor is a second model family; NOT fitted here (one change)
        results[h] = (fc, betas)
        lines += [f"## Lead pre-check (close-to-close RTH RV, not the card's chain): horizon h={h} session(s): target = mean log RV over the next {h} session(s); "
                  f"rolling OLS window {args.window} days, OOS one-step forecasts", ""]
        oos = fc.dropna(subset=["har"])
        lines += [f"OOS sample: {oos.index.min().date()} .. {oos.index.max().date()}, n={len(oos)}", ""]
        lines += ["### Loss (lower is better), full OOS", fmt(loss_table(oos, ["har", "rw", "m22", "vix", "vix_adj"])), ""]
        rows = []
        for name, (a, b) in EPISODES.items():
            sub = oos.loc[a:b]
            if len(sub) < 3:
                continue
            lt = loss_table(sub, ["har", "rw", "m22", "vix", "vix_adj"])
            rows.append({"episode": name, "n": len(sub), **{f"QLIKE_{k}": v for k, v in lt["QLIKE"].items()},
                         **{f"MSElog_{k}": v for k, v in lt["MSE_log"].items()}})
        lines += ["### Loss inside stress episodes", fmt(pd.DataFrame(rows).set_index("episode")), ""]
        yr = oos.groupby(oos.index.year).apply(lambda s: pd.Series({
            "n": len(s), "QLIKE_har": qlike(np.exp(s["y"].to_numpy()), np.exp(s["har"].to_numpy())),
            "QLIKE_rw": qlike(np.exp(s["y"].to_numpy()), np.exp(s["rw"].to_numpy())),
            "QLIKE_vix_adj": qlike(np.exp(s["y"].to_numpy()), np.exp(s["vix_adj"].dropna().to_numpy())) if s["vix_adj"].notna().all() else np.nan,
            "har_beats_rw": qlike(np.exp(s["y"].to_numpy()), np.exp(s["har"].to_numpy())) < qlike(np.exp(s["y"].to_numpy()), np.exp(s["rw"].to_numpy())),
        }))
        lines += ["### By year (QLIKE)", fmt(yr), ""]
        mz = {c: mincer_zarnowitz(oos, c) for c in ["har", "rw", "vix_adj"]}
        lines += ["### Mincer-Zarnowitz (y on forecast): intercept, slope, R2",
                  fmt(pd.DataFrame(mz, index=["intercept", "slope", "R2"]).T), ""]
        if betas:
            bt = pd.DataFrame([{"date": dt.date(), "const": b[0], "b_d": b[1], "b_w": b[2], "b_m": b[3]} for dt, b in betas]).set_index("date")
            lines += ["### HAR coefficients along the rolling window (every 250th OOS row)", fmt(bt), ""]
    # time of day
    lines += ["## Time-of-day profile: mean share of the session's RV in each 30-minute bucket (0 = 09:30-10:00 ET ... 12 = 15:30-16:00), by year", fmt(tod_table(ret), "{:.3f}"), ""]
    Path(args.out).write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
