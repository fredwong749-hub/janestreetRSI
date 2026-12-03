"""v011 (parent v001, declared target h_gap): the overnight gap split into the part the S&P futures have already
moved by the 20:00 cutoff and the part still to come.

gap2(D+1) = (g_known + g_rest)^2 with g_known = ln(ES at the cutoff / ES at D's cash close), visible at the cutoff,
and g_rest the move from the cutoff to D+1's 09:30 bar close (plus the small change in the cash-futures basis).
With E[g_rest | cutoff] ~ 0, E[gap2 | cutoff] = g_known^2 + E[g_rest^2]: the known part enters as its square, the rest
as a variance. v001 forecasts the whole gap by the trailing mean of gap2, so it ignores a move that has already
happened (Andersen & Bollerslev 1998 / French & Roll 1986: variance follows information, which keeps arriving after
the cash close; the E-mini future trades through it). v011 keeps v001's rule for the part that is still unknown:
h_gap = g_known(D)^2 + mean over the last WINDOWS["gap"] sessions s of (g(s) - g_known(s-1))^2.

Stages 1-3 (``load_rv``, ``fit_har``, ``predict``) and their helpers are verbatim copies of v001's (h_rth unchanged).
New:

4. ``evening_es``  reads ``bars_1m`` ``ES.c.0`` (front E-mini) and ``SPX`` from the session WINDOWS["gap"] + 1 back
   to D. Per session S: g_known(S) = ln(close of the last ES bar labelled before 20:00 ET / close of the ES bar of the
   minute before S's scheduled cash close), same contract only (no roll inside an evening); NaN when that reference bar
   or every later bar is missing (quarterly expiry Fridays, where the front series ends at 09:29; data holes). The
   signed gap g(S) = ln(P_0(S) / previous session's cash close) from v001's ``session_labels`` (its gap2 = g^2).
5. ``gap_split``  h_gap = g_known(D)^2 + mean of (g(s) - g_known(s-1))^2 over the last WINDOWS["gap"] sessions
   (the finite ones, as v001's predict); a missing g_known counts as 0 (nothing known: v001's term).
   h_rth = predict.h_rth (v001's, unchanged).

No fitted constant and no new number: the window is v001's, the minutes are exchange rules / the harness cutoff.

v001 docstring:
v001 baseline: log HAR-RV on the 5-minute RTH realised variance of SPX, built to reproduce the harness benchmark
``eval/rsi/benchmarks.py`` HAR-RV (ruling R6, docs/rsi/DECISIONS-001) up to numerical noise.

Stages (``fn(ctx, sample, upstream) -> dict``; ``upstream`` = {earlier stage name: its output}):

1. ``load_rv``  ``ctx.data.table("bars_1m", "SPX")`` at the sample cutoff -> one row per NYSE session up to D with
   the harness label convention (``eval/rsi/labels.py``): ``rv`` = rv_rth (NaN when the label is NaN) and ``gap2``.
2. ``fit_har``  expanding-window OLS of ln rv(s+1) on [1, ln RV_s, mean ln RV_{s-4..s}, mean ln RV_{s-21..s}]
   (MEAN OF LOGS; NaN labels carried forward for regressor use only), refit once per ISO week on every pair whose
   target is at or before the week's first session (the harness refits at the first origin of each ISO week),
   through ``ctx.fit_cache(..., refit="W")``; returns the log forecast ``har_log`` = x_D'b.
3. ``predict``  h_rth = exp(har_log + bias). ``bias`` = Duan's smearing ln mean exp(training residuals) (point in
   time); v001 has no params.json (DECISIONS-003 R8), and a ``ctx.params["bias"]`` would replace the smearing only if
   one were ever written. h_gap = mean gap2 of the last 22 sessions (at least 15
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
    cols = ["rv", "gap2", "open_px", "close_px"]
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
        good = np.isfinite(px).all(axis=1) & (px > 0).all(axis=1)
        rv.loc[dd] = np.where(good, v, np.nan)
    s["rv"] = rv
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


def fit_log_har(dates: list[str], rv: list[float], week_start: str) -> dict[str, Any]:
    """OLS with intercept of y_s on x_s over every pair (s, s+1) with s+1 <= ``week_start`` (expanding window from
    the first session). Returns beta (4), Duan's smearing log-bias, the pair count."""
    X, y = har_design(np.asarray(rv, float))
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
            "gap2": [float(v) for v in s["gap2"]], "close_px": float(s["close_px"].iloc[-1]) if len(s) else math.nan}


def fit_har(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    hist = upstream["load_rv"]
    ws = week_start_of(hist["dates"], sample.date)
    fit = ctx.fit_cache(f"har:{ws}", lambda data: fit_log_har(hist["dates"], hist["rv"], ws), refit="W")
    X, _ = har_design(np.asarray(hist["rv"], float))
    x = X[-1]
    if fit["fallback"] or not np.isfinite(x).all():
        har_log = float(x[-1])           # never reached in the research period (the harness gives no forecast)
    else:
        har_log = float(np.r_[1, x] @ np.asarray(fit["beta"], float))
    return {**fit, "week_start": ws, "x": [float(v) for v in x], "har_log": har_log}


def predict(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    hist, fit = upstream["load_rv"], upstream["fit_har"]
    bias = ctx.params.get("bias")
    if bias is None:
        bias = fit["duan_bias"] if fit["duan_bias"] is not None else 0
    g = np.asarray(hist["gap2"], float)[-WINDOWS["gap"]:]
    g = g[np.isfinite(g)]
    return {"h_rth": float(np.exp(fit["har_log"] + float(bias))), "h_gap": float(g.mean()) if len(g) else math.nan}




# ----------------------------------------------------------------------------------------------------- v011: evening
ES_FRONT = "ES.c.0"
CUTOFF_MIN = 1200                   # source: harness cutoff 20:00:01 ET (eval/rsi/problem.cutoff_ts, 00-task)


def evening_moves(bars: pd.DataFrame, days: list) -> pd.Series:
    """Pure: ES front 1-minute bars (event_time, close, contract_id) -> per NY session in ``days`` the log move
    g_known from the close of the bar one minute before the scheduled cash close (15:59, 12:59 on early closes) to the
    close of the last bar labelled before 20:00 ET, both of the reference bar's contract; NaN when missing."""
    idx = pd.DatetimeIndex([pd.Timestamp(str(d)) for d in days], name="date")
    out = pd.Series(np.nan, index=idx)
    if bars.empty:
        return out
    loc = pd.to_datetime(bars["event_time"], utc=True).dt.tz_convert(NY)
    df = pd.DataFrame({"date": loc.dt.tz_localize(None).dt.normalize().to_numpy(),
                       "m": (loc.dt.hour * 60 + loc.dt.minute).to_numpy(np.int64),   # source: minutes per hour
                       "c": pd.to_numeric(bars["close"], errors="coerce").to_numpy(float),
                       "cid": bars["contract_id"].astype(str).to_numpy()})
    df = df[df["date"].isin(idx) & (df["m"] < CUTOFF_MIN)]
    for day, g in df.groupby("date", sort=True):
        ref_m = close_minute(day) - 1
        ref = g[g["m"] == ref_m]
        if ref.empty or not (np.isfinite(ref["c"].iloc[-1]) and ref["c"].iloc[-1] > 0):
            continue
        ev = g[(g["m"] > ref_m) & (g["cid"] == ref["cid"].iloc[-1])]
        ev = ev[np.isfinite(ev["c"]) & (ev["c"] > 0)]
        if ev.empty:
            continue
        out.loc[day] = float(np.log(ev["c"].iloc[-1] / ref["c"].iloc[-1]))
    return out


def evening_es(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    """Reads the front E-mini after the cash close (the part of tomorrow's gap already moved at the cutoff) and the
    signed SPX gaps of the last WINDOWS["gap"] sessions."""
    days = [d for d in ctx.sessions() if d <= sample.date][-(WINDOWS["gap"] + 1):]
    start = pd.Timestamp(str(days[0])).tz_localize(NY).tz_convert("UTC")
    known = evening_moves(ctx.data.table("bars_1m", ES_FRONT, start=start), days)
    lab = session_labels(ctx.data.table("bars_1m", "SPX", start=start), pd.Timestamp(sample.cutoff_ts), days)
    with np.errstate(divide="ignore", invalid="ignore"):
        g = np.log(lab["open_px"] / lab["close_px"].shift(1))
    return {"dates": [d.date().isoformat() for d in known.index], "g_known": [float(v) for v in known],
            "g": [float(v) for v in g.reindex(known.index)], "g_known_D": float(known.iloc[-1])}


def gap_split(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    """h_gap = g_known(D)^2 + trailing mean of the unknown part (g(s) - g_known(s-1))^2; h_rth = v001's."""
    ev, pred = upstream["evening_es"], upstream["predict"]
    gk = np.nan_to_num(np.asarray(ev["g_known"], float), nan=0)
    g = np.asarray(ev["g"], float)
    rest = (g[1:] - gk[:-1])[-WINDOWS["gap"]:]
    rest = rest[np.isfinite(rest)]
    known_d = float(gk[-1])
    rest_mean = float(np.mean(rest * rest)) if len(rest) else math.nan
    h_gap = known_d * known_d + rest_mean if np.isfinite(rest_mean) else pred["h_gap"]
    return {"gap_v001": pred["h_gap"], "known2": known_d * known_d, "rest_mean": rest_mean,
            "n_rest": int(len(rest)),
            "h_rth": pred["h_rth"], "h_gap": float(h_gap)}


STAGES = [("load_rv", load_rv), ("fit_har", fit_har), ("predict", predict), ("evening_es", evening_es),
          ("gap_split", gap_split)]
