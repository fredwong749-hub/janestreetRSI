"""v004 (parent v002): v002's log-linear HAR x IV2 forecast, with the option market's implied variance read on a
calendar clock instead of a pure session clock.

v002's stages ``load_rv``, ``fit_har``, ``predict``, ``implied_var`` and their helpers are verbatim copies (v002 and
v001 docstrings below). Changed / new:

6. ``iv_clock``  (new read stage) the nearest-expiry ATM total variance w = iv2_cc * clock (implied_var) is spread
   over the expiry window (D, E] on a calendar clock: every NYSE session in the clock counts 1, every calendar day in
   (D, E] that is not a session (weekend, holiday) counts ``cal_theta``. iv2_sess = w / (clock + cal_theta * n_off),
   n_off = the non-session calendar days in (D, E] under ``ctx.sessions(D)``. With no weekend or holiday in the
   window (n_off = 0) iv2_sess = iv2_cc exactly.
7. ``combine``  v002's log-linear encompassing forecast with ln iv2_sess in place of ln iv2_cc (same lc_* constants
   as v002). No IV2 -> v001's h_rth. h_gap = v001's.

Why (Black 1976 / standard option practice: total variance accrues in calendar time, and the overnight gap after a
non-trading stretch absorbs the news that arrived while the cash market was closed, French & Roll 1986): the D 16:00
straddle to an expiry beyond a weekend or holiday prices the variance of the whole calendar window, including the
weekend gap. v002 divides it by sessions only, so when the window holds non-session days the per-session implied
variance is too high for the next RTH session (the target excludes the gap). The forecast over-states the session
after a weekend (Friday origins) and every window that straddles one.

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




# ----------------------------------------------------------------------------------------------------- v004: calendar clock
CAL_THETA_DEFAULT = 0               # source: fitted-on-explore:params.json (placeholder when cal_theta is absent)


def off_days(D: pd.Timestamp, E: pd.Timestamp, sessions: set) -> int:
    """Calendar days in (D, E] that are not NYSE sessions (weekends, holidays, announced closures)."""
    days = pd.date_range(D + pd.Timedelta(days=1), E, freq="D")
    return int(sum(1 for d in days if d.date() not in sessions))


def iv_clock(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    """Spread the nearest-expiry ATM total variance over its window on a calendar clock: sessions count 1, the
    non-session calendar days count cal_theta (params.json, fitted on explore). iv2_sess is the per-session implied
    variance that belongs to the next RTH session; equal to iv2_cc when the window holds no weekend or holiday."""
    iv = upstream["implied_var"]
    theta = float(ctx.params.get("cal_theta", CAL_THETA_DEFAULT))
    iv2, tau, E = float(iv["iv2_cc"]), float(iv["iv_tau"]), iv["iv_expiry"]
    out = {"cal_theta": theta, "n_off": 0, "clock": tau, "iv2_cc": iv2, "iv2_sess": iv2, "ln_sess_over_cc": float(0)}
    if E is None or not (np.isfinite(iv2) and iv2 > 0 and np.isfinite(tau) and tau >= 1):
        return {**out, "iv2_sess": math.nan, "ln_sess_over_cc": math.nan}
    D = pd.Timestamp(str(sample.date)).normalize()
    n_off = off_days(D, pd.Timestamp(E), set(ctx.sessions(D.date())))
    sess = iv2 * tau / (tau + theta * n_off)
    return {**out, "n_off": n_off, "iv2_sess": float(sess), "ln_sess_over_cc": float(math.log(sess / iv2))}


# ----------------------------------------------------------------------------------------------------- v004: combine
def combine(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    """v002's log-linear encompassing forecast (Christensen & Prabhala 1998; Fleming 1998) with the calendar-clock
    implied variance: ln h = a + b_har * har_log + b_iv * ln iv_clock.iv2_sess + smear (v002's constants, params.json).
    No IV2 -> v001."""
    p = ctx.params
    har = upstream["predict"]
    iv2 = float(upstream["iv_clock"]["iv2_sess"])
    out = {"h_v001": har["h_rth"], "ln_iv_over_har": math.nan, "used_iv": False}
    if not (np.isfinite(iv2) and iv2 > 0) or "lc_a" not in p:
        return {**out, "h_rth": float(har["h_rth"]), "h_gap": har["h_gap"]}
    ln_h = (float(p["lc_a"]) + float(p["lc_har"]) * float(upstream["fit_har"]["har_log"])
            + float(p["lc_iv"]) * math.log(iv2) + float(p["lc_smear"]))
    h = math.exp(ln_h)
    return {**out, "ln_iv_over_har": float(math.log(iv2 / har["h_rth"])), "used_iv": True,
            "ln_h_over_v001": float(math.log(h / har["h_rth"])), "h_rth": float(h), "h_gap": har["h_gap"]}


STAGES = [("load_rv", load_rv), ("fit_har", fit_har), ("predict", predict), ("implied_var", implied_var),
          ("iv_clock", iv_clock), ("combine", combine)]
