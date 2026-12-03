"""v010 (parent v006; H1.1 rule 2): v006 with ONE change, in ``combine``: the four weights of v002's log combine
(lc_a, lc_har, lc_iv, lc_smear), which v006 inherited from v002's explore fit (params.json), are fitted point in
time. ``fit_combine`` (ctx.fit_cache key ``combine:<week start>``, refit "W") rebuilds from data before the week's
anchor v006's har_log at every past origin (``har_rs_history``: the HAR-RS fit as of that origin's own week) and
v006's iv2_cc at every past session (``iv2_history``: implied_var's id window, chain de-duplication, candidate order
and Black inversion, vectorised, one read per expiry month; equal to implied_var's value on every checked day), then
runs the OLS of ln rv(s+1) on [1, har_log_s, ln iv2_cc_s] over every origin whose target is at or before the week's
first session (v001's pair rule), expanding window, lc_smear = Duan's ln mean exp(residual). Fewer than MIN_HAR_PAIRS
pairs -> no weights and v006's no-IV2 branch. Every other stage and helper is v006's, verbatim; params.json holds no
number.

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
minute (the first in store order), minutes 09:30 .. scheduled close (16:00, 13:00 on NYSE early closes). P_0 = CLOSE of
the 09:30 bar (H1.1 rule 7, labels.py RV_P0_RULE = GAP_OPEN_RULE = close_0930; none -> NaN; the first return runs
09:31 -> 09:35, n unchanged), P_k = close of the last bar labelled at or before 09:30 + 5k - 1 minutes (k < n),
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
    ``open_px`` is P_0, the 09:30 bar's close (H1.1), not that bar's open.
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
                       "c": b["close"].to_numpy(float)[order]})
    df = df[df["date"].isin(days)]
    cm_day = pd.Series([close_minute(d) for d in days], index=days)
    df["cm"] = cm_day.reindex(df["date"]).to_numpy()
    df = df[(df["m"] >= OPEN_MIN) & (df["m"] <= df["cm"])].drop_duplicates(["date", "m"], keep="first")
    g = df.groupby("date", sort=True)
    s = pd.DataFrame({"n_bars": g["m"].size(), "m0": g["m"].first(), "p0": g["c"].first(),
                      "close_px": g["c"].last()}).reindex(days)
    s["cm"] = cm_day
    s["n_bars"] = s["n_bars"].fillna(0)
    s["open_px"] = np.where((s["m0"] == OPEN_MIN) & np.isfinite(s["p0"]) & (s["p0"] > 0), s["p0"], np.nan)   # P_0 = 09:30 close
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


def add_late_ids(index: dict[str, list], listed: list[str], first_day: pd.Timestamp) -> dict[str, list]:
    """PLAYER-RSI-004 (H1.1 rule 11): ``index`` = spx_option_ids of the listing at the 1st-of-month cutoff; ``listed``
    = the sorted listing at the sample's cutoff. Adds the ids of ``listed`` in the month's expiry window that the
    anchor listing lacked, so the result equals spx_option_ids(listed, first_day) up to order (the H1 chain). Only
    the window is scanned: ids sort as SPXO.<root>.<expiry>..., so each root's window is one contiguous slice."""
    last = first_day + pd.offsets.MonthEnd(0) + pd.Timedelta(days=MAX_EXPIRY_DAYS)
    lo, hi = first_day.date().isoformat(), last.date().isoformat()
    known = frozenset(index["ids"])
    cand = []
    for root in ("SPX", "SPXW"):
        a = bisect.bisect_right(listed, f"SPXO.{root}.{lo}.\uffff")
        b = bisect.bisect_right(listed, f"SPXO.{root}.{hi}.\uffff")
        cand.extend(i for i in listed[a:b] if i not in known)
    late = spx_option_ids(cand, first_day)
    return {k: list(index[k]) + late[k] for k in index}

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
    # H1.1 rule 11 (PLAYER-RSI-004): instruments() is point in time, so the monthly view lists at the 1st's cutoff;
    # add the ids first listed between that cutoff and D's (both listings <= D's cutoff), parsed per sample
    index = add_late_ids(index, ctx.data.instruments("options_eod"), first)
    ids = select_ids(index, D, upstream["load_rv"]["close_px"])
    fr = ctx.data.table("options_eod", ids) if ids else pd.DataFrame()
    q = chain_quotes(fr, D) if len(fr) else pd.DataFrame(columns=["E", "K", "cp", "mid", "pm"])
    sessions = pd.DatetimeIndex([pd.Timestamp(d) for d in ctx.sessions(D.date())])
    return {**iv2_from_chain(q, D, sessions), "n_ids": len(ids), "store_rows": int(len(fr)), "n_quotes": int(len(q))}




# ----------------------------------------------------------------------------------------------------- v010: PIT history
def har_rs_history(dates: list[str], rv: list[float], rsn: list[float], end: int) -> np.ndarray:
    """v006's ``har_log`` of every origin s < ``end`` as v006 computed it at s: x_s'b with b the HAR-RS fit at s's
    week start (fit_log_har's pair rule: target at or before that first session). NaN where that fit falls back
    (fewer than MIN_HAR_PAIRS pairs) or x_s is not finite. Rows < ``end`` depend only on labels up to ``end``."""
    X, y = har_design_rs(np.asarray(rv, float), np.asarray(rsn, float))
    A = np.column_stack([np.ones(len(X)), X])
    ok = np.isfinite(A).all(axis=1) & np.isfinite(y)
    out = np.full(len(dates), np.nan)
    by_ws: dict[str, list[int]] = {}
    for i in range(end):
        by_ws.setdefault(week_start_of(dates, dates[i]), []).append(i)
    for ws, rows in by_ws.items():
        m = ok.copy()
        m[bisect.bisect_left(dates, ws):] = False
        if int(m.sum()) < MIN_HAR_PAIRS:
            continue
        beta, *_ = np.linalg.lstsq(A[m], y[m], rcond=None)
        for i in rows:
            if np.isfinite(A[i]).all():
                out[i] = float(A[i] @ beta)
    return out


def option_span(ids: list[str], first_day: pd.Timestamp, last_day: pd.Timestamp) -> dict[str, Any]:
    """spx_option_ids over a span of days: SPX / SPXW ids (sorted) expiring in (first_day, last_day +
    MAX_EXPIRY_DAYS], parsed once: root, expiry (datetime64), cp, strike."""
    lo, hi = first_day.date().isoformat(), (last_day + pd.Timedelta(days=MAX_EXPIRY_DAYS)).date().isoformat()
    s = pd.Series(sorted(i for i in ids if i.startswith("SPXO.SPX")), dtype=object)
    m = s.str.extract(OPTION_ID)
    keep = (m[0].notna() & (m[1] > lo) & (m[1] <= hi)).to_numpy()
    s, m = s[keep], m[keep]
    return {"ids": s.to_numpy(dtype=object), "root": m[0].to_numpy(dtype=object),
            "expiry": pd.to_datetime(m[1]).to_numpy("datetime64[ns]"), "month": m[1].str[:7].to_numpy(dtype=object),
            "cp": m[2].to_numpy(dtype=object), "strike": m[3].astype(float).to_numpy()}


def chain_rows(fr: pd.DataFrame, span: dict[str, Any], pos: pd.Index, days: np.ndarray,
               closes: np.ndarray) -> pd.DataFrame:
    """The rows of ``fr`` that implied_var would use on their own snapshot day s (event_time = s, s one of ``days``):
    select_ids' window (expiry in (s, s + MAX_EXPIRY_DAYS], id strike within ATM_BAND of s's close) with
    chain_quotes' columns; ``p`` = the id's position in the sorted span (chain_quotes' id order)."""
    cols = ["j", "p", "rank", "seq", "K", "bid", "ask", "settle"]
    if fr.empty:
        return pd.DataFrame(columns=cols)
    ev = pd.to_datetime(fr["event_time"], utc=True).dt.tz_localize(None).to_numpy("datetime64[ns]")
    j = np.minimum(np.searchsorted(days, ev, side="left"), len(days) - 1)
    p = pos.get_indexer(fr["instrument_id"].astype(str))
    hit = (days[j] == ev) & (p >= 0)
    j, p, fr = j[hit], p[hit], fr[hit]
    E, kid = span["expiry"][p], span["strike"][p]
    keep = (E > days[j]) & (E <= days[j] + np.timedelta64(MAX_EXPIRY_DAYS, "D")) & (
        np.abs(kid / closes[j] - 1) <= ATM_BAND)
    out = pd.DataFrame({"j": j, "p": p, "rank": (fr["source"].astype(str) != PREFERRED_SOURCE).astype(int).to_numpy(),
                        "seq": fr["source_seq"].to_numpy(np.int64), "K": fr["strike"].to_numpy(float),
                        "bid": pd.to_numeric(fr["bid"], errors="coerce").to_numpy(float),
                        "ask": pd.to_numeric(fr["ask"], errors="coerce").to_numpy(float),
                        "settle": fr["settlement_time"].astype(str).to_numpy()})
    return out[keep].reset_index(drop=True)


def iv2_history(data: Any, days: np.ndarray, closes: np.ndarray, sessions: pd.DatetimeIndex) -> np.ndarray:
    """implied_var's ``iv2_cc`` of every session in ``days`` (NY dates, ascending, datetime64[ns]; ``closes`` their
    close_px), from the rows visible at ``data``'s cutoff: the same id window, chain_quotes de-duplication (per id:
    preferred source, lowest source_seq) and mid / PM rules, and iv2_from_chain's candidate order (clock >= 1, PM
    before AM, three nearest) and atm_total_variance (first valid mid per strike in id order, forward at min |C - P|,
    Black inversion at the bracketing strikes) for all days at once, reading one expiry month at a time."""
    out = np.full(len(days), np.nan)
    if not len(days):
        return out
    span = option_span(data.instruments("options_eod"), pd.Timestamp(days[0]), pd.Timestamp(days[-1]))
    e, k = span["expiry"], span["strike"]
    lo = np.searchsorted(days, e - np.timedelta64(MAX_EXPIRY_DAYS, "D"), side="left")
    hi = np.searchsorted(days, e, side="left")
    fc = np.where(np.isfinite(closes), closes, np.nan)
    cmin = np.array([np.nanmin(fc[a:b]) if b > a and np.isfinite(fc[a:b]).any() else np.nan for a, b in zip(lo, hi)])
    cmax = np.array([np.nanmax(fc[a:b]) if b > a and np.isfinite(fc[a:b]).any() else np.nan for a, b in zip(lo, hi)])
    sel = (k >= (1 - ATM_BAND) * cmin) & (k <= (1 + ATM_BAND) * cmax)
    pos = pd.Index(span["ids"])
    parts = [chain_rows(data.table("options_eod", span["ids"][sel & (span["month"] == m)].tolist()), span, pos, days,
                        closes) for m in sorted(set(span["month"][sel]))]
    parts = [r for r in parts if len(r)]
    if not parts:
        return out
    q = pd.concat(parts, ignore_index=True).sort_values(["j", "p", "rank", "seq"], kind="stable")
    q = q.drop_duplicates(["j", "p"], keep="first").reset_index(drop=True)
    root = span["root"][q["p"].to_numpy()]
    q["E"] = e[q["p"].to_numpy()]
    q["cp"] = span["cp"][q["p"].to_numpy()]
    q["mid"] = np.where((q["bid"] > 0) & (q["ask"] >= q["bid"]), HALF * (q["bid"] + q["ask"]), np.nan)
    q["pm"] = (q["settle"] == "PM") | (q["settle"].isin(list(MISSING_SETTLE)) & (root == "SPXW"))
    gb = q.groupby(["j", "E", "pm"], sort=True)
    q["g"] = gb.ngroup()
    G = gb.size().reset_index()[["j", "E", "pm"]]
    ses = sessions.to_numpy("datetime64[ns]")
    n_d = np.searchsorted(ses, days[G["j"].to_numpy()], side="right")
    n_e = np.where(G["pm"].to_numpy(), np.searchsorted(ses, G["E"].to_numpy("datetime64[ns]"), side="right"),
                   np.searchsorted(ses, G["E"].to_numpy("datetime64[ns]"), side="left"))
    G["tau"], G["am"], G["g"] = n_e - n_d, ~G["pm"].to_numpy(bool), np.arange(len(G))
    C = G[G["tau"] >= 1].sort_values(["j", "tau", "am", "E"], kind="stable")
    C = C[C.groupby("j").cumcount().to_numpy() < MAX_CANDIDATES]
    v = q[np.isfinite(q["mid"].to_numpy())].drop_duplicates(["g", "K", "cp"], keep="first")
    cm = v[v["cp"] == "C"].set_index(["g", "K"])["mid"]
    pm_ = v[v["cp"] == "P"].set_index(["g", "K"])["mid"]
    both = pd.concat({"c": cm, "p": pm_}, axis=1).dropna().sort_index()
    bg = both.index.get_level_values(0).to_numpy()
    bK = both.index.get_level_values(1).to_numpy(float)
    bc, bp = both["c"].to_numpy(float), both["p"].to_numpy(float)
    for j, g, tau in zip(C["j"].to_numpy(), C["g"].to_numpy(), C["tau"].to_numpy()):
        if np.isfinite(out[j]):
            continue
        a, b = np.searchsorted(bg, g, side="left"), np.searchsorted(bg, g, side="right")
        w = atm_w(bK[a:b], bc[a:b], bp[a:b])
        if np.isfinite(w) and w > 0:
            out[j] = w / tau
    return out


def atm_w(K: np.ndarray, c: np.ndarray, p: np.ndarray) -> float:
    """atm_total_variance on one expiry's strikes (ascending) with both a call and a put mid: the w it returns."""
    if len(K) < 2:
        return math.nan
    diff = c - p
    j = int(np.argmin(np.abs(diff)))
    F = float(K[j] + diff[j])
    lo = np.flatnonzero(K <= F)
    hi = np.flatnonzero(K >= F)
    if not len(lo) or not len(hi):
        return math.nan
    a, b = lo[-1], hi[0]
    st = c + p
    wa = implied_total_variance(F, K[a], st[a])
    if a == b:
        return wa
    wb = implied_total_variance(F, K[b], st[b])
    if not (np.isfinite(wa) and np.isfinite(wb)):
        return math.nan
    t = (F - K[a]) / (K[b] - K[a])
    return float(wa + t * (wb - wa))


def fit_combine(data: Any, hist: dict, ws: str, sessions: list) -> dict[str, Any]:
    """Point-in-time weights of v002's log combine, refit weekly (H1.1 rule 2; v010): OLS of ln rv(s+1) on
    [1, har_log_s, ln iv2_cc_s] over every origin s whose target is at or before the week's first session ``ws``
    (v001's pair rule) with a finite har_log (v006's HAR-RS as of s's own week) and a valid IV2 (implied_var's,
    from the chain rows visible at the week's anchor), expanding window from the first such origin; lc_smear =
    Duan's ln mean exp(residual). Fewer than MIN_HAR_PAIRS pairs -> no weights (combine then uses v006's no-IV2
    branch). Labels, regressors and closes all come from data dated before the anchor's cutoff."""
    dates = hist["dates"]
    end = bisect.bisect_left(dates, ws)
    har_hist = har_rs_history(dates, hist["rv"], hist["rsn"], end)
    lab = session_labels(data.table("bars_1m", "SPX"), data.cutoff_ts, [d for d in sessions
                                                                         if d.isoformat() < ws])
    closes = lab["close_px"].reindex(pd.DatetimeIndex(pd.to_datetime(dates[:end]))).to_numpy(float)
    days = pd.to_datetime(pd.Series(dates[:end], dtype=object)).to_numpy()
    iv = np.full(end, np.nan)
    has = np.isfinite(har_hist[:end])
    if has.any():
        iv_from = int(np.flatnonzero(has)[0])
        iv[iv_from:] = iv2_history(data, days[iv_from:], closes[iv_from:],
                                   pd.DatetimeIndex([pd.Timestamp(d) for d in sessions]))
    with np.errstate(divide="ignore", invalid="ignore"):
        y = np.log(np.asarray(hist["rv"], float))[1:end + 1]
        liv = np.log(np.where(iv > 0, iv, np.nan))
    A = np.column_stack([np.ones(end), har_hist[:end], liv])
    ok = np.isfinite(A).all(axis=1) & np.isfinite(y)
    n = int(ok.sum())
    res = {"n_combine": n, "week_start": ws, "fallback": True, "lc_a": None, "lc_har": None, "lc_iv": None,
           "lc_smear": None, "first_pair": dates[int(np.flatnonzero(ok)[0])] if n else None,
           "n_iv_days": int(np.isfinite(iv).sum())}
    if n < MIN_HAR_PAIRS:
        return res
    beta, *_ = np.linalg.lstsq(A[ok], y[ok], rcond=None)
    resid = y[ok] - A[ok] @ beta
    return {**res, "fallback": False, "lc_a": float(beta[0]), "lc_har": float(beta[1]), "lc_iv": float(beta[2]),
            "lc_smear": float(np.log(np.mean(np.exp(resid))))}


# ----------------------------------------------------------------------------------------------------- v002: combine
def combine(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    """Log-linear encompassing forecast (Christensen & Prabhala 1998; Fleming 1998): ln h = a + b_har * har_log +
    b_iv * ln iv2_cc + smear. v010: the weights are no longer v002's explore fit (params.json) but ``fit_combine``,
    an expanding-window OLS of ln rv_rth on [1, har_log, ln iv2_cc] over the origins before the week's first
    session, refit weekly through ctx.fit_cache, with Duan's smearing of its residuals. The option market's
    forward-looking variance enters multiplicatively. No IV2 or no weights yet -> v006's no-IV2 branch (v001's
    rule on the HAR-RS forecast)."""
    hist, har, iv = upstream["load_rv"], upstream["predict"], upstream["implied_var"]
    ws = upstream["fit_har"]["week_start"]
    p = ctx.fit_cache(f"combine:{ws}", lambda data: fit_combine(data, hist, ws, ctx.sessions()), refit="W")
    iv2 = float(iv["iv2_cc"])
    out = {"h_v001": har["h_rth"], "ln_iv_over_har": math.nan, "used_iv": False, **p}
    if not (np.isfinite(iv2) and iv2 > 0) or p["fallback"]:
        return {**out, "h_rth": float(har["h_rth"]), "h_gap": har["h_gap"]}
    ln_h = (float(p["lc_a"]) + float(p["lc_har"]) * float(upstream["fit_har"]["har_log"])
            + float(p["lc_iv"]) * math.log(iv2) + float(p["lc_smear"]))
    h = math.exp(ln_h)
    return {**out, "ln_iv_over_har": float(math.log(iv2 / har["h_rth"])), "used_iv": True,
            "ln_h_over_v001": float(math.log(h / har["h_rth"])), "h_rth": float(h), "h_gap": har["h_gap"]}


STAGES = [("load_rv", load_rv), ("fit_har", fit_har), ("predict", predict), ("implied_var", implied_var),
          ("combine", combine)]
