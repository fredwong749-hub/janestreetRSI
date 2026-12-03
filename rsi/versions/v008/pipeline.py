"""v008 (parent v006): v006 with ONE change: a regime-conditional weight of the implied side. A new last stage
``regime_iv_weight`` reads the VIX closes (``index_daily``) and, on days where the harness's own high-vol rule holds at
D (VIX_D above the 80th percentile of its trailing 252 closes), moves weight between the implied and the realised side
of v006's combine by g, the coefficient of high_s * (2 ln VIX_s - HAR-RS_s, centred on its high-regime mean) in an
expanding-window regression of the residual of v006's pooled combine (its weights lc_har, lc_iv, with the VIX close
as the implied side) on [1, high_s, that interaction], refit weekly on data before each week (point in time; g is not
fitted on explore). The variance risk premium grows with the variance level (Bollerslev, Tauchen & Zhou 2009 working paper), so
the option-implied side of a blend fitted over all regimes over-states the next session when vol is elevated and the
market prices more than HAR does. Stages up to ``combine`` and params.json are v006's verbatim.

v006 docstring:

v006 (parent v002): v002 with ONE change in the realised-variance model: the HAR's daily term is split into the
signed realised semivariances of D's session (HAR-RS; realised semivariance: Barndorff-Nielsen, Kinnebrock & Shephard
2008 working paper; leverage effect: Black 1976, Glosten-Jagannathan-Runkle 1993). ``load_rv`` also returns ``rsn``
(the sum of squared NEGATIVE 5-minute returns of each session, same grid as rv); ``fit_har`` regresses ln rv(s+1) on
[1, ln 2 RS-_s, ln 2 RS+_s, weekly mean ln RV, monthly mean ln RV] with the same expanding window and weekly refit as
v001's HAR, so every new coefficient is fitted point in time on data before the cutoff (nothing fitted on explore).
``predict``, ``implied_var`` and ``combine`` (with v002's params.json) are verbatim: combine reads the new har_log with
v002's weight. fit_har also reports ``har_log_sym`` (v002's symmetric HAR) so the change is visible.

v002 docstring:

v002 (parent v001): log HAR-RV combined with the option market's next-session implied variance in LOGS
(log-linear encompassing regression, Christensen & Prabhala 1998; Fleming 1998).

v001's stages ``load_rv``, ``fit_har``, ``predict`` and their helpers are verbatim copies (docstring below). New:

4. ``implied_var``  r-bar's IV2 read (helpers verbatim; the stage also reports ``store_rows``, the options_eod rows read) (harness ruling R7, restated in r-bar/pipeline.py): ATM-forward
   Black total variance of the D 16:00 SPX/SPXW chain over the NYSE session clock to the nearest expiry with clock
   >= 1, ``iv2_cc`` in daily close-to-close units.
5. ``combine``  ln h_rth = lc_a + lc_har * har_log + lc_iv * ln iv2_cc + lc_smear, the constants an OLS of ln rv_rth
   on [1, har_log, ln iv2_cc] over the explore zone of the parent's explore run and Duan's smearing of its residuals
   (params.json, fitted once on explore). No IV2 -> v001's h_rth. h_gap = v001's.

v001 docstring:

Stages (``fn(ctx, sample, upstream) -> dict``; ``upstream`` = {earlier stage name: its output}):

1. ``load_rv``  ``ctx.data.table("bars_1m", "SPX")`` at the sample cutoff -> one row per NYSE session up to D with
   the harness label convention (``eval/rsi/labels.py``): ``rv`` = rv_rth (NaN when the label is NaN) and ``gap2``.
2. ``fit_har``  expanding-window OLS of ln rv(s+1) on [1, ln RV_s, mean ln RV_{s-4..s}, mean ln RV_{s-21..s}]
   (MEAN OF LOGS; NaN labels carried forward for regressor use only), refit once per ISO week on every pair whose
   target is at or before the week's first session (the harness refits at the first origin of each ISO week),
   through ``ctx.fit_cache(..., refit="W")``; returns the log forecast ``har_log`` = x_D'b.
3. ``predict``  h_rth = exp(har_log + bias). ``bias`` = ``ctx.params["bias"]`` when the harness wrote it into
   params.json (ln of the explore-fitted lognormal log-bias B of benchmarks.py, ``har_log_bias_B``), else Duan's
   smearing ln mean exp(training residuals) (point in time). h_gap = mean gap2 of the last 22 sessions (at least 15
   finite, as the harness ``gap_mean22``; fewer -> the mean of those available).

Label convention (restated from eval/rsi/labels.py; a version may not import it): RTH bars of a session, one per
minute (the first in store order), minutes 09:30 .. scheduled close (16:00, 13:00 on NYSE early closes). P_0 = open of
the 09:30 bar (none -> NaN), P_k = close of the last bar labelled at or before 09:30 + 5k - 1 minutes (k < n),
P_n = close of the last bar at or before the scheduled close; n = 78 (42 on an early close). rv = sum of squared log
differences. NaN when fewer than 90 % of the scheduled 1-minute bars, a hole longer than 15 minutes, or a bad price.
gap2(S) = ln(P_0(S) / last RTH close of the previous session)^2.

Session calendar: ``ctx.sessions()`` / ``ctx.next_session()``, the harness's NYSE calendar as known at the cutoff
(DECISIONS-003 R14/R15: realised sessions up to D, scheduled sessions after D minus the unscheduled closures announced
by D). The past sessions (labels, HAR, the weekly refit origin) are its sessions up to D; the version keeps no holiday
rules of its own. Early closes (not marked in ctx.sessions) are the NYSE rule days (July 3, the Friday after
Thanksgiving, December 24, when they are sessions).

Deterministic: no randomness, no wall clock, no file or environment access.
"""

import bisect
import math
from typing import Any

import numpy as np
import pandas as pd

NY = "America/New_York"
WINDOWS = {"ret": 5, "har_w": 5, "har_m": 22, "gap": 22}
OPEN_MIN = 570                      # source: NYSE regular session opens 09:30 ET (exchange rule)
CLOSE_MIN = 960                     # source: NYSE regular session closes 16:00 ET (exchange rule)
EARLY_CLOSE_MIN = 780               # source: NYSE early close 13:00 ET (exchange rule)
MIN_BAR_SHARE = 0.9                 # source: harness label rule eval/rsi/labels.py MIN_BAR_SHARE
MAX_HOLE_MIN = 15                   # source: harness label rule eval/rsi/labels.py MAX_HOLE_MIN
MIN_HAR_PAIRS = 250                 # source: harness benchmark rule eval/rsi/benchmarks.py MIN_HAR_PAIRS
FRIDAY = 4                          # source: Python weekday numbering (Monday = 0)
JULY, JULY_3 = 7, 3                 # source: NYSE early-close rule (the day before Independence Day)
NOVEMBER, THANKS_FRI = 11, (23, 29)  # source: NYSE early close on the Friday after the fourth Thursday of November
DECEMBER, DEC_24 = 12, 24           # source: NYSE early-close rule (Christmas Eve)


# ----------------------------------------------------------------------------------------------------- calendar
def is_early_close(day: object) -> bool:
    """NYSE 13:00 close by rule (for a day that is a session): July 3, the Friday after Thanksgiving, December 24.
    ``ctx.sessions`` has dates only (no close times), so the early-close rule stays here."""
    d = pd.Timestamp(str(day))
    return bool((d.month == JULY and d.day == JULY_3)
                or (d.month == NOVEMBER and d.weekday() == FRIDAY and THANKS_FRI[0] <= d.day <= THANKS_FRI[1])
                or (d.month == DECEMBER and d.day == DEC_24))


def close_minute(day: object) -> int:
    return EARLY_CLOSE_MIN if is_early_close(day) else CLOSE_MIN


# ----------------------------------------------------------------------------------------------------- labels
def session_labels(bars: pd.DataFrame, cutoff: pd.Timestamp, sessions: list) -> pd.DataFrame:
    """Pure: SPX ``bars_1m`` rows (event_time, open, close, session_phase) -> per NYSE session in ``sessions`` up to
    the cutoff's NY date (sorted) the harness labels ``rv``, ``gap2``, ``open_px``, ``close_px`` (module docstring).
    A session without RTH bars gets NaN labels; bars on a day that is not a session are ignored."""
    cols = ["rv", "rsn", "gap2", "open_px", "close_px"]
    today = pd.Timestamp(pd.Timestamp(cutoff).tz_convert(NY).date())
    days = pd.DatetimeIndex(sorted(pd.Timestamp(str(d)) for d in sessions), name="date")
    days = days[days <= today]
    b = bars[bars["session_phase"].astype(str) == "rth"]
    if b.empty:
        return pd.DataFrame({c: pd.Series(np.nan, index=days, dtype=float) for c in cols})
    ev = pd.to_datetime(b["event_time"], utc=True)
    order = np.argsort(ev.to_numpy(), kind="stable")
    loc = ev.iloc[order].dt.tz_convert(NY)
    df = pd.DataFrame({"date": loc.dt.tz_localize(None).dt.normalize().to_numpy(),
                       "m": (loc.dt.hour * 60 + loc.dt.minute).to_numpy(np.int64),   # source: minutes per hour
                       "o": b["open"].to_numpy(float)[order], "c": b["close"].to_numpy(float)[order]})
    df = df[df["date"].isin(days)]
    cm_day = pd.Series([close_minute(d) for d in days], index=days)
    df["cm"] = cm_day.reindex(df["date"]).to_numpy()
    df = df[(df["m"] >= OPEN_MIN) & (df["m"] <= df["cm"])].drop_duplicates(["date", "m"], keep="first")
    g = df.groupby("date", sort=True)
    s = pd.DataFrame({"n_bars": g["m"].size(), "m0": g["m"].first(), "o0": g["o"].first(),
                      "close_px": g["c"].last()}).reindex(days)
    s["cm"] = cm_day
    s["n_bars"] = s["n_bars"].fillna(0)
    s["open_px"] = np.where((s["m0"] == OPEN_MIN) & np.isfinite(s["o0"]) & (s["o0"] > 0), s["o0"], np.nan)
    nxt = df.groupby("date")["m"].shift(-1).fillna(df["cm"] + 1)
    s["hole"] = (nxt - df["m"] - 1).groupby(df["date"]).max().reindex(days)
    ok = (np.isfinite(s["open_px"]) & (s["n_bars"] >= MIN_BAR_SHARE * (s["cm"] - OPEN_MIN + 1))
          & (s["hole"] <= MAX_HOLE_MIN))
    rv = pd.Series(np.nan, index=days)
    rsn = pd.Series(np.nan, index=days)
    ret = WINDOWS["ret"]
    for cm in sorted(set(s.loc[ok, "cm"].astype(int))):
        dd = s.index[ok & (s["cm"] == cm)]
        n = (cm - OPEN_MIN) // ret
        sub = df[df["date"].isin(dd)]
        k = np.clip(np.ceil((sub["m"].to_numpy() - OPEN_MIN + 1) / ret), 1, n).astype(np.int64)
        last = pd.Series(sub["c"].to_numpy(), index=pd.MultiIndex.from_arrays([sub["date"].to_numpy(), k]))
        last = last.groupby(level=[0, 1]).last().unstack().reindex(index=dd, columns=range(1, n + 1)).ffill(axis=1)
        px = np.column_stack([s.loc[dd, "open_px"].to_numpy(float), last.to_numpy(float)])
        with np.errstate(divide="ignore", invalid="ignore"):
            r = np.diff(np.log(px), axis=1)
            v = np.sum(r * r, axis=1)
            vn = np.sum(np.where(r < 0, r * r, 0), axis=1)
        good = np.isfinite(px).all(axis=1) & (px > 0).all(axis=1)
        rv.loc[dd] = np.where(good, v, np.nan)
        rsn.loc[dd] = np.where(good, vn, np.nan)
    s["rv"] = rv
    s["rsn"] = rsn
    with np.errstate(divide="ignore", invalid="ignore"):
        s["gap2"] = np.log(s["open_px"] / s["close_px"].shift(1)) ** 2
    return s[cols]


# ----------------------------------------------------------------------------------------------------- HAR
def har_design(rv: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """benchmarks.har_design: x_s = [ln RV_s, mean ln RV_{s-4..s}, mean ln RV_{s-21..s}] with ln RV carried forward
    over NaN labels (strict windows), and y_s = ln rv(s+1) (NaN if that label is NaN)."""
    s = pd.Series(np.asarray(rv, float))
    raw = np.log(s.where(s > 0))
    lr = raw.ffill()
    w, m = WINDOWS["har_w"], WINDOWS["har_m"]
    X = np.column_stack([lr.to_numpy(), lr.rolling(w, min_periods=w).mean().to_numpy(),
                         lr.rolling(m, min_periods=m).mean().to_numpy()])
    return X, raw.shift(-1).to_numpy()


def har_design_rs(rv: np.ndarray, rsn: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """v006 HAR-RS: x_s = [ln 2 RS-_s, ln 2 RS+_s, mean ln RV_{s-4..s}, mean ln RV_{s-21..s}], RS+ = RV - RS-; each
    log carried forward over NaN labels or a zero semivariance (as ln RV in har_design); the weekly and monthly terms
    and y_s are har_design's. The factor 2 puts each semivariance on the RV scale (RS- = RS+ = RV / 2 for symmetric
    returns; Barndorff-Nielsen, Kinnebrock & Shephard 2008)."""
    X0, y = har_design(rv)
    v = pd.Series(np.asarray(rv, float))
    n = pd.Series(np.asarray(rsn, float))
    p = v - n
    ln_n = np.log((2 * n).where(n > 0)).ffill()
    ln_p = np.log((2 * p).where(p > 0)).ffill()
    return np.column_stack([ln_n.to_numpy(), ln_p.to_numpy(), X0[:, 1], X0[:, 2]]), y


def fit_log_har(dates: list[str], rv: list[float], week_start: str, rsn: list[float] | None = None) -> dict[str, Any]:
    """OLS with intercept of y_s on x_s over every pair (s, s+1) with s+1 <= ``week_start`` (expanding window from
    the first session). Returns beta, Duan's smearing log-bias, the pair count. ``rsn`` given -> the HAR-RS design
    (v006), else v001's symmetric design."""
    if rsn is None:
        X, y = har_design(np.asarray(rv, float))
    else:
        X, y = har_design_rs(np.asarray(rv, float), np.asarray(rsn, float))
    A = np.column_stack([np.ones(len(X)), X])
    ok = np.isfinite(A).all(axis=1) & np.isfinite(y)
    ok[bisect.bisect_left(dates, week_start):] = False
    n = int(ok.sum())
    if n < MIN_HAR_PAIRS:
        return {"beta": None, "duan_bias": None, "n_train": n, "fallback": True}
    beta, *_ = np.linalg.lstsq(A[ok], y[ok], rcond=None)
    resid = y[ok] - A[ok] @ beta
    return {"beta": [float(v) for v in beta], "duan_bias": float(np.log(np.mean(np.exp(resid)))), "n_train": n,
            "fallback": False}


def week_start_of(dates: list[str], day: object) -> str:
    """The first session (in ``dates``) of ``day``'s ISO week: the harness's weekly refit origin."""
    d = pd.Timestamp(str(day)).normalize()
    monday = (d - pd.Timedelta(days=int(d.weekday()))).date().isoformat()
    return dates[bisect.bisect_left(dates, monday)]


# ----------------------------------------------------------------------------------------------------- stages
def load_rv(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    bars = ctx.data.table("bars_1m", "SPX")
    s = session_labels(bars, pd.Timestamp(sample.cutoff_ts), ctx.sessions())
    return {"dates": [d.date().isoformat() for d in s.index], "rv": [float(v) for v in s["rv"]],
            "rsn": [float(v) for v in s["rsn"]],
            "gap2": [float(v) for v in s["gap2"]], "close_px": float(s["close_px"].iloc[-1]) if len(s) else math.nan}


def har_point(fit: dict, x: np.ndarray) -> float:
    if fit["fallback"] or not np.isfinite(x).all():
        return float(x[-1])              # never reached in the research period (the harness gives no forecast)
    return float(np.r_[1, x] @ np.asarray(fit["beta"], float))


def fit_har(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    """v006: the HAR-RS forecast (signed semivariances of D replace ln RV_D), fitted point in time like v001's HAR.
    ``har_log`` (read by predict and combine) is the HAR-RS forecast; ``har_log_sym`` is v002's symmetric HAR,
    reported only so that ``har_log - har_log_sym`` shows the change."""
    hist = upstream["load_rv"]
    ws = week_start_of(hist["dates"], sample.date)
    rv = np.asarray(hist["rv"], float)
    fit = ctx.fit_cache(f"har_rs:{ws}", lambda data: fit_log_har(hist["dates"], hist["rv"], ws, hist["rsn"]),
                        refit="W")
    sym = ctx.fit_cache(f"har:{ws}", lambda data: fit_log_har(hist["dates"], hist["rv"], ws), refit="W")
    X, _ = har_design_rs(rv, np.asarray(hist["rsn"], float))
    X0, _ = har_design(rv)
    x, x0 = X[-1], X0[-1]
    har_log = har_point(fit, x)
    har_log_sym = har_point(sym, x0)
    rv_d, rsn_d = float(rv[-1]), float(hist["rsn"][-1])
    return {**fit, "week_start": ws, "x": [float(v) for v in x], "har_log": har_log, "har_log_sym": har_log_sym,
            "beta_sym": sym["beta"], "neg_share_d": rsn_d / rv_d if rv_d > 0 else math.nan,
            "har_log_minus_sym": har_log - har_log_sym}


def predict(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    hist, fit = upstream["load_rv"], upstream["fit_har"]
    bias = ctx.params.get("bias")
    if bias is None:
        bias = fit["duan_bias"] if fit["duan_bias"] is not None else 0
    g = np.asarray(hist["gap2"], float)[-WINDOWS["gap"]:]
    g = g[np.isfinite(g)]
    return {"h_rth": float(np.exp(fit["har_log"] + float(bias))), "h_gap": float(g.mean()) if len(g) else math.nan}


# ----------------------------------------------------------------------------------------------------- v002: IV2 (r-bar's read; implied_var also reports store_rows)
OPTION_ID = r"^SPXO\.(SPX|SPXW)\.(\d{4}-\d{2}-\d{2})\.([CP])\.(\d+(?:\.\d+)?)$"
ATM_BAND = 0.05                     # source: harness IV2 rule eval/rsi/benchmarks.py ATM_BAND (ruling R7)
MAX_EXPIRY_DAYS = 35                # source: harness IV2 rule eval/rsi/benchmarks.py MAX_EXPIRY_DAYS (ruling R7)
MAX_CANDIDATES = 3                  # source: harness IV2 rule eval/rsi/benchmarks.py iv2_from_chain (three nearest)
PREFERRED_SOURCE = "optionsdx.options_eod"
MISSING_SETTLE = ("<NA>", "None", "nan", "")
W_LO, W_HI = 1e-10, 4.0             # source: harness Black inversion bracket eval/rsi/benchmarks.py (total variance)
ROOT_TOL = 1e-15                    # source: bisection stop on sqrt total variance (below brentq xtol 1e-12)
HALF = 0.5                          # source: Black (1976) formula constants


def norm_cdf(x: float) -> float:
    return HALF * math.erfc(-x / math.sqrt(2))


def black_straddle(F: float, K: float, w: float) -> float:
    """benchmarks.black_straddle: undiscounted Black call + put at total variance w."""
    if w <= 0:
        return abs(F - K)
    s = math.sqrt(w)
    d1 = (math.log(F / K) + HALF * w) / s
    d2 = d1 - s
    call = F * norm_cdf(d1) - K * norm_cdf(d2)
    put = K * norm_cdf(-d2) - F * norm_cdf(-d1)
    return call + put


def implied_total_variance(F: float, K: float, straddle: float) -> float:
    """benchmarks.implied_total_variance by bisection on sqrt(w) in the same bracket (NaN if not bracketed)."""
    lo, hi = math.sqrt(W_LO), math.sqrt(W_HI)
    try:
        if black_straddle(F, K, lo * lo) - straddle > 0 or black_straddle(F, K, hi * hi) - straddle < 0:
            return math.nan
        while hi - lo > ROOT_TOL:
            mid = HALF * (lo + hi)
            if mid in (lo, hi):
                break
            if black_straddle(F, K, mid * mid) - straddle < 0:
                lo = mid
            else:
                hi = mid
    except (ValueError, ZeroDivisionError):
        return math.nan
    v = HALF * (lo + hi)
    return v * v


def atm_total_variance(q: pd.DataFrame) -> tuple[float, float]:
    """benchmarks.atm_total_variance: (F, w_atm) of one expiry from quotes with columns K, cp, mid."""
    c = q[q["cp"] == "C"].groupby("K")["mid"].first()
    p = q[q["cp"] == "P"].groupby("K")["mid"].first()
    both = pd.concat({"c": c, "p": p}, axis=1).dropna().sort_index()
    if len(both) < 2:
        return math.nan, math.nan
    diff = (both["c"] - both["p"]).to_numpy()
    j = int(np.argmin(np.abs(diff)))
    K = both.index.to_numpy(float)
    F = float(K[j] + diff[j])
    lo = np.flatnonzero(K <= F)
    hi = np.flatnonzero(K >= F)
    if not len(lo) or not len(hi):
        return F, math.nan
    a, b = lo[-1], hi[0]
    st = (both["c"] + both["p"]).to_numpy()
    wa = implied_total_variance(F, K[a], st[a])
    if a == b:
        return F, wa
    wb = implied_total_variance(F, K[b], st[b])
    if not (np.isfinite(wa) and np.isfinite(wb)):
        return F, math.nan
    t = (F - K[a]) / (K[b] - K[a])
    return F, float(wa + t * (wb - wa))


def expiry_clock(D: pd.Timestamp, E: pd.Timestamp, pm: bool, sessions: pd.DatetimeIndex) -> int:
    """benchmarks.expiry_clock (R7): NYSE sessions in (D, E] for a PM expiry, in (D, E) for an AM expiry."""
    return int(((sessions > D) & ((sessions <= E) if pm else (sessions < E))).sum())


def iv2_from_chain(q: pd.DataFrame, D: pd.Timestamp, sessions: pd.DatetimeIndex) -> dict:
    """benchmarks.iv2_from_chain (R7): every expiry with clock >= 1, nearest first, PM before AM at equal clock, the
    first (of the three nearest) with a valid ATM variance; iv2_cc = w / clock (close-to-close, daily units)."""
    res = {"iv2_cc": math.nan, "iv_method": "no_chain", "iv_tau": math.nan, "iv_expiry": None, "iv_fwd": math.nan}
    if q.empty:
        return res
    res["iv_method"] = "no_valid_expiry"
    cands = []
    for (E, pm), _ in q.groupby(["E", "pm"]):
        tau = expiry_clock(D, pd.Timestamp(E), bool(pm), sessions)
        if tau >= 1:
            cands.append((tau, not bool(pm), pd.Timestamp(E)))
    for tau, am, E in sorted(cands)[:MAX_CANDIDATES]:
        F, w = atm_total_variance(q[(q["E"] == E) & (q["pm"] == (not am))])
        if np.isfinite(w) and w > 0:
            meth = ("exact" if tau == 1 else "flat") + ("_am" if am else "")
            res.update(iv2_cc=w / tau, iv_method=meth, iv_tau=float(tau), iv_expiry=E.date().isoformat(), iv_fwd=F)
            return res
    return res


def spx_option_ids(ids: list[str], first_day: pd.Timestamp) -> dict[str, list]:
    """SPX / SPXW ``options_eod`` ids (metadata) expiring after ``first_day`` and within MAX_EXPIRY_DAYS of its month's
    last day, parsed: (id, root, expiry ISO, strike); sorted by id."""
    last = first_day + pd.offsets.MonthEnd(0) + pd.Timedelta(days=MAX_EXPIRY_DAYS)
    lo, hi = first_day.date().isoformat(), last.date().isoformat()
    s = pd.Series(sorted(i for i in ids if i.startswith("SPXO.SPX")), dtype=object)
    m = s.str.extract(OPTION_ID)
    keep = m[0].notna() & (m[1] > lo) & (m[1] <= hi)
    s, m = s[keep], m[keep]
    return {"ids": s.tolist(), "expiry": m[1].tolist(), "strike": m[3].astype(float).tolist()}


def select_ids(index: dict[str, list], D: pd.Timestamp, spot: float) -> list[str]:
    """benchmarks.OptionIndex.select: expiry in (D, D + MAX_EXPIRY_DAYS], strike within ATM_BAND of the D close."""
    e = np.asarray(index["expiry"], dtype=object)
    k = np.asarray(index["strike"], float)
    m = (e > D.date().isoformat()) & (e <= (D + pd.Timedelta(days=MAX_EXPIRY_DAYS)).date().isoformat())
    if np.isfinite(spot) and spot > 0:
        m &= np.abs(k / spot - 1) <= ATM_BAND
    return sorted(np.asarray(index["ids"], dtype=object)[m].tolist())


def chain_quotes(fr: pd.DataFrame, D: pd.Timestamp) -> pd.DataFrame:
    """benchmarks.chain_on after the store read: the D-snapshot rows (event_time = D), one per contract preferring
    the optionsdx source, mid = (bid + ask) / 2 when bid > 0 and ask >= bid; PM = settlement PM, or SPXW when the
    settlement field is missing. Columns E, K, cp, mid, pm."""
    cols = ["E", "K", "cp", "mid", "pm"]
    if fr.empty:
        return pd.DataFrame(columns=cols)
    fr = fr[(pd.to_datetime(fr["event_time"], utc=True) == D.tz_localize("UTC")).to_numpy()]
    q = pd.DataFrame({"iid": fr["instrument_id"].astype(str).to_numpy(),
                      "rank": (fr["source"].astype(str) != PREFERRED_SOURCE).astype(int).to_numpy(),
                      "seq": fr["source_seq"].to_numpy(np.int64),
                      "K": fr["strike"].to_numpy(float), "cp": fr["cp_flag"].astype(str).to_numpy(),
                      "bid": pd.to_numeric(fr["bid"], errors="coerce").to_numpy(float),
                      "ask": pd.to_numeric(fr["ask"], errors="coerce").to_numpy(float),
                      "settle": fr["settlement_time"].astype(str).to_numpy()})
    q = q.sort_values(["iid", "rank", "seq"], kind="stable").drop_duplicates("iid", keep="first")
    q["E"] = pd.to_datetime(q["iid"].str.split(".").str[2])
    q["mid"] = np.where((q["bid"] > 0) & (q["ask"] >= q["bid"]), HALF * (q["bid"] + q["ask"]), np.nan)
    root = q["iid"].str.split(".").str[1]
    q["pm"] = (q["settle"] == "PM") | (q["settle"].isin(list(MISSING_SETTLE)) & (root == "SPXW"))
    return q[cols].reset_index(drop=True)


def implied_var(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    D = pd.Timestamp(str(sample.date)).normalize()
    first = D.replace(day=1)
    index = ctx.fit_cache(f"spx_option_ids:{first.date().isoformat()}",
                          lambda data: spx_option_ids(data.instruments("options_eod"), first), refit="M")
    ids = select_ids(index, D, upstream["load_rv"]["close_px"])
    fr = ctx.data.table("options_eod", ids) if ids else pd.DataFrame()
    q = chain_quotes(fr, D) if len(fr) else pd.DataFrame(columns=["E", "K", "cp", "mid", "pm"])
    sessions = pd.DatetimeIndex([pd.Timestamp(d) for d in ctx.sessions(D.date())])
    return {**iv2_from_chain(q, D, sessions), "n_ids": len(ids), "store_rows": int(len(fr)), "n_quotes": int(len(q))}




# ----------------------------------------------------------------------------------------------------- v002: combine
def combine(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    """Log-linear encompassing forecast (Christensen & Prabhala 1998; Fleming 1998): ln h = a + b_har * har_log +
    b_iv * ln iv2_cc + smear, the weights an OLS of ln rv_rth on [1, har_log, ln iv2_cc] over the explore zone and smear
    Duan's ln mean exp(residual) of that fit (params.json). The option market's forward-looking variance enters
    multiplicatively, so the forecast follows IV2 by a factor when HAR and IV2 disagree by a factor. No IV2 -> v001."""
    p = ctx.params
    har, iv = upstream["predict"], upstream["implied_var"]
    iv2 = float(iv["iv2_cc"])
    out = {"h_v001": har["h_rth"], "ln_iv_over_har": math.nan, "used_iv": False}
    if not (np.isfinite(iv2) and iv2 > 0) or "lc_a" not in p:
        return {**out, "h_rth": float(har["h_rth"]), "h_gap": har["h_gap"]}
    ln_h = (float(p["lc_a"]) + float(p["lc_har"]) * float(upstream["fit_har"]["har_log"])
            + float(p["lc_iv"]) * math.log(iv2) + float(p["lc_smear"]))
    h = math.exp(ln_h)
    return {**out, "ln_iv_over_har": float(math.log(iv2 / har["h_rth"])), "used_iv": True,
            "ln_h_over_v001": float(math.log(h / har["h_rth"])), "h_rth": float(h), "h_gap": har["h_gap"]}


# ----------------------------------------------------------------------------------------------------- v008: regime IV weight
VIX_ID = "VIX"
VIX_WINDOW = 252                    # source: harness stratum rule eval/rsi/problem.py HIGHVOL_WINDOW (trailing 252 sessions)
HIGH_QUANTILE = 0.8                 # source: harness stratum rule eval/rsi/problem.py HIGHVOL_QUANTILE (80th pct)


def vix_closes(vx: pd.DataFrame) -> pd.Series:
    """index_daily VIX rows -> close by trade date (ISO string; the UTC date of event_time, as the harness's
    sample_strata keys it), last row per date, finite positive closes only, sorted."""
    if vx.empty:
        return pd.Series(dtype=float)
    et = pd.DatetimeIndex(pd.to_datetime(vx["event_time"], utc=True)).tz_convert("UTC").tz_localize(None).normalize()
    c = pd.Series(pd.to_numeric(vx["close"], errors="coerce").to_numpy(float), index=[d.date().isoformat() for d in et])
    c = c[np.isfinite(c.to_numpy()) & (c.to_numpy() > 0)]
    return c.groupby(level=0, sort=True).last()


def high_flags(c: pd.Series) -> pd.Series:
    """The harness's high-vol rule per VIX date: close above the HIGH_QUANTILE quantile of the trailing
    VIX_WINDOW closes ending at that date (inclusive); NaN until the window is full."""
    n = VIX_WINDOW
    p = c.rolling(n, min_periods=n).quantile(HIGH_QUANTILE, interpolation="linear")
    return (c > p).astype(float).where(p.notna())


def fit_regime(dates: list[str], rv: list[float], rsn: list[float], beta: list[float] | None, week_start: str,
               vix: pd.Series, lc_har: float, lc_iv: float) -> dict[str, Any]:
    """Point-in-time regime regression (expanding window, pairs whose target is at or before ``week_start``) of the
    residual of v006's pooled log combine, with the implied side read from the VIX close:
    u_s = ln rv(s+1) - lc_har * hh_s - lc_iv * 2 ln VIX_s  on  [1, high_s, high_s * (z_s - zbar_high)],
    hh_s = the week's HAR-RS fitted log forecast (fit_har's beta on x_s), z_s = 2 ln VIX_s - hh_s, zbar_high the
    mean z over the training pairs flagged high, lc_har / lc_iv v006's pooled weights (params.json). g (the last
    coefficient) is how much v006's implied-vs-realised weight is off on high-vol days; the constant and the high
    level shift absorb the VIX-vs-IV2 scale and are not used."""
    out = {"g": None, "g_se": None, "zbar_high": None, "n_pairs": 0, "n_high": 0}
    if beta is None:
        return out
    X, y = har_design_rs(np.asarray(rv, float), np.asarray(rsn, float))
    hh = np.column_stack([np.ones(len(X)), X]) @ np.asarray(beta, float)
    lv = 2 * np.log(vix.reindex(dates).to_numpy(float))
    hi = high_flags(vix).reindex(dates).to_numpy(float)
    z = lv - hh
    u = y - lc_har * hh - lc_iv * lv
    ok = np.isfinite(hh) & np.isfinite(lv) & np.isfinite(hi) & np.isfinite(u)
    ok[bisect.bisect_left(dates, week_start):] = False
    nh = int((ok & (hi > 0)).sum())
    out.update(n_pairs=int(ok.sum()), n_high=nh)
    if nh < VIX_WINDOW:
        return out
    zbar = float(z[ok & (hi > 0)].mean())
    A = np.column_stack([np.ones(len(X)), hi, hi * (z - zbar)])[ok]
    b, *_ = np.linalg.lstsq(A, u[ok], rcond=None)
    r = u[ok] - A @ b
    cov = (r @ r / (len(r) - A.shape[1])) * np.linalg.pinv(A.T @ A)
    out.update(g=float(b[-1]), g_se=float(math.sqrt(max(cov[-1, -1], 0))), zbar_high=zbar, c_high=float(b[1]))
    return out


def regime_iv_weight(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    """v008: on days the harness's high-vol rule holds at D (VIX_D above its trailing-252 80th percentile), move
    weight between the implied and the realised side of v006's combine by g, fitted point in time:
    ln h = ln h_v006 + g * (z_D - zbar_high), z_D = 2 ln VIX_D - har_log_D. Centred on the high-regime mean of z, so
    it re-weights without moving the high-regime level. Other days, no IV2, or no fit: v006 verbatim."""
    hist, fh, cb = upstream["load_rv"], upstream["fit_har"], upstream["combine"]
    ws = fh["week_start"]
    vix = vix_closes(ctx.data.table("index_daily", VIX_ID))
    D = str(sample.date)
    lc_har, lc_iv = float(ctx.params["lc_har"]), float(ctx.params["lc_iv"])
    fit = ctx.fit_cache(f"regime:{ws}", lambda data: fit_regime(hist["dates"], hist["rv"], hist["rsn"], fh["beta"],
                                                                ws, vix, lc_har, lc_iv), refit="W")
    hi = high_flags(vix)
    vix_d = float(vix[D]) if D in vix.index else math.nan
    high_d = bool(D in hi.index and hi[D] > 0)
    z_d = 2 * math.log(vix_d) - float(fh["har_log"]) if np.isfinite(vix_d) else math.nan
    out = {"vix_d": vix_d, "high_d": high_d, "z_d": z_d, **{f"fit_{k}": v for k, v in fit.items()},
           "h_v006": cb["h_rth"], "ln_adj": 0, "applied": False}
    if high_d and cb["used_iv"] and fit["g"] is not None and np.isfinite(z_d):
        adj = float(fit["g"]) * (z_d - float(fit["zbar_high"]))
        return {**out, "ln_adj": adj, "applied": True, "h_rth": float(cb["h_rth"] * math.exp(adj)),
                "h_gap": cb["h_gap"]}
    return {**out, "h_rth": float(cb["h_rth"]), "h_gap": cb["h_gap"]}


STAGES = [("load_rv", load_rv), ("fit_har", fit_har), ("predict", predict), ("implied_var", implied_var),
          ("combine", combine), ("regime_iv_weight", regime_iv_weight)]
