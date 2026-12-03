"""v003 (parent v001): the bar's HAR/IV2 blend, updated by the S&P futures activity between the 16:00 cash close and
the 20:00 cutoff: information that neither the realised-variance history (HAR) nor the 16:00 option snapshot (IV2)
contains.

Stages ``load_rv``, ``fit_har``, ``predict`` are verbatim copies of v001's; ``implied_var``, ``event_day``, ``blend``
are verbatim copies of r-bar's (r-bar's harness-fitted w, k, phi copied into this version's params.json), so v003
differs from the bar by exactly the evening read. New:

7. ``evening_es``  reads ``bars_1m`` ``ES.c.0`` (front E-mini future) for D and the sessions before it. Per session:
   the 1-minute log returns of the front contract from its 16:00 price (close of the 15:59 bar) through the last bar
   labelled before 20:00 ET, same contract only. ``ev_full`` = their sum of squares when the futures reopened by 18:00
   (a normal weekday evening), ``ev_hour`` = the sum over 16:00-17:00 only (the part every evening has: Fridays and
   holiday eves have no reopen before the cutoff). The surprise compares like with like:
   s = ln(ev_full(D) / median ev_full of the previous WINDOWS["ev_ref"] sessions) on a full evening, else
   s = ln(ev_hour(D) / median ev_hour of the previous WINDOWS["ev_ref"] sessions). NaN without a 16:00 futures price.
8. ``evening_update``  h_rth = blend.h_rth * exp(ev_a + ev_b * clip(s, ev_lo, ev_hi)) (s missing -> 0); the constants
   are fitted once on explore by QLIKE (params.json). h_gap = v001's (unchanged).

Why (Andersen & Bollerslev 1998 and French & Roll 1986: variance follows the arrival of information, including while
the exchange is closed): what arrives after 16:00 (after-hours company news, foreign sessions opening, remarks) is
invisible to a forecast built from the 16:00 snapshot. The futures trade through it, and their realised activity
relative to their own normal evening is a point-in-time reading of it.

r-bar docstring (stages 1-6):

r-bar: the mechanical bar (docs/architecture/11 section 3), reproducing the harness benchmark
``eval/rsi/benchmarks.py`` ``r_bar``. A candidate must beat it; it is NEVER a champion.

h_rth = (w * HAR + (1 - w) * iv2_rth) * (k if the forecast window holds a scheduled FOMC / CPI / NFP release else 1),
iv2_rth = (1 - phi) * iv2_cc; HAR alone when there is no IV2. h_gap = v001's h_gap. w, k, phi (and v001's ``bias``)
are fitted by the HARNESS on the explore zone and written to ``rsi/versions/r-bar/params.json``; the version reads
them from ``ctx.params`` (it may not open files).

Stages: load_rv, fit_har, predict and their helpers are verbatim copies of v001's (asserted by
tests/test_rsi_versions.py), then ``implied_var``, ``event_day`` and ``blend``.

IV2 (``implied_var``, ruling R7 of docs/rsi/DECISIONS-001, restated from benchmarks.py; a version may not import it):
* chain: the D 16:00 ``options_eod`` snapshot (event_time = D; visible at the 20:00:01 ET cutoff, ruling R1), SPX and
  SPXW contracts expiring in (D, D + 35 days] with strikes within 5 % of the D SPX close; one row per contract,
  preferring the optionsdx source; mid = (bid + ask) / 2 when bid > 0 and ask >= bid;
* per expiry E: forward F = K* + C(K*) - P(K*) at the strike minimising |C - P|; ATM-forward total variance w(E) =
  Black (undiscounted, r = 0) total variance implied by the straddle C + P at the two strikes bracketing F, linear in
  strike to F;
* clock = NYSE sessions in (D, E] for a PM expiry, in (D, E) for an AM expiry (weekends and holidays carry no time);
  candidates = every expiry with clock >= 1, nearest first, PM before AM at equal clock; the first of the three
  nearest with a valid w gives iv2_cc = w / clock (exact when clock = 1, flat otherwise);
* the session clock is ``ctx.sessions(D)``: the harness calendar as known at the cutoff (R14/R15), the same one the
  judge's ``benchmarks.clock_sessions`` uses, so an unscheduled closure counts only from its announcement.

Event (``event_day``, splits.sample_strata): a ``MACRO.FOMC`` / ``MACRO.CPI`` / ``MACRO.NFP`` row visible at the
cutoff whose ``event_ts`` is in (cutoff, RTH close of the next session], the next session being
``ctx.next_session()`` (the first known at the cutoff, R15).
"""

import bisect
import math
from typing import Any

import numpy as np
import pandas as pd

NY = "America/New_York"
WINDOWS = {"ret": 5, "har_w": 5, "har_m": 22, "gap": 22, "ev_ref": 22, "ev_min_bars": 10, "ev_min_ref": 10}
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


# ----------------------------------------------------------------------------------------------------- r-bar: IV2
# placeholders used only when params.json lacks the key (the harness writes w, k, phi after its explore fit)
W_DEFAULT = 0.5                     # source: fitted-on-explore:params.json
K_DEFAULT = 1                       # source: fitted-on-explore:params.json
PHI_DEFAULT = 0                     # source: fitted-on-explore:params.json
OPTION_ID = r"^SPXO\.(SPX|SPXW)\.(\d{4}-\d{2}-\d{2})\.([CP])\.(\d+(?:\.\d+)?)$"
ATM_BAND = 0.05                     # source: harness IV2 rule eval/rsi/benchmarks.py ATM_BAND (ruling R7)
MAX_EXPIRY_DAYS = 35                # source: harness IV2 rule eval/rsi/benchmarks.py MAX_EXPIRY_DAYS (ruling R7)
MAX_CANDIDATES = 3                  # source: harness IV2 rule eval/rsi/benchmarks.py iv2_from_chain (three nearest)
PREFERRED_SOURCE = "optionsdx.options_eod"
MISSING_SETTLE = ("<NA>", "None", "nan", "")
EVENT_IDS = ("MACRO.FOMC", "MACRO.CPI", "MACRO.NFP")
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
    q = chain_quotes(ctx.data.table("options_eod", ids), D) if ids else pd.DataFrame(columns=["E", "K", "cp", "mid", "pm"])
    sessions = pd.DatetimeIndex([pd.Timestamp(d) for d in ctx.sessions(D.date())])
    return {**iv2_from_chain(q, D, sessions), "n_ids": len(ids), "n_quotes": int(len(q))}


def event_day(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    """splits.sample_strata ``event``: a FOMC / CPI / NFP ``event_ts`` in (cutoff, next session's RTH close]."""
    nxt = pd.Timestamp(ctx.next_session())
    cm = close_minute(nxt)
    close = (nxt + pd.Timedelta(minutes=cm)).tz_localize(NY).tz_convert("UTC")
    T = pd.Timestamp(sample.cutoff_ts)
    ev = ctx.data.table("macro_events", list(EVENT_IDS))
    out = {"next_session": nxt.date().isoformat(), "window_end": close.isoformat()}
    if ev.empty:
        return {**out, "event": False, "events": []}
    ts = pd.to_datetime(ev["event_ts"], utc=True)
    hit = ((ts > T) & (ts <= close)).to_numpy()
    names = sorted(set(ev.loc[hit, "instrument_id"].astype(str)))
    return {**out, "event": bool(names), "events": names}


def blend(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    """benchmarks r_bar: (w HAR + (1 - w) iv2_rth) * (k if event), iv2_rth = (1 - phi) iv2_cc; HAR alone when there is
    no IV2. h_gap = v001's."""
    p = ctx.params
    w, k, phi = float(p.get("w", W_DEFAULT)), float(p.get("k", K_DEFAULT)), float(p.get("phi", PHI_DEFAULT))
    har = upstream["predict"]
    ivr = (1 - phi) * upstream["implied_var"]["iv2_cc"]
    has_iv = bool(np.isfinite(ivr) and ivr > 0)
    h = (w * har["h_rth"] + (1 - w) * ivr) if has_iv else har["h_rth"]
    if upstream["event_day"]["event"]:
        h = h * k
    return {"h_rth": float(h), "h_gap": har["h_gap"]}


# ----------------------------------------------------------------------------------------------------- v003: evening
ES_FRONT = "ES.c.0"
REF_BAR_MIN = 959                   # source: the 15:59 1-minute bar closes at the 16:00 NYSE close (exchange rule)
HALT_MIN = 1020                     # source: CME equity-index futures daily halt starts 17:00 ET (exchange rule)
REOPEN_MIN = 1080                   # source: CME Globex equity-index futures reopen 18:00 ET (exchange rule)
CUTOFF_MIN = 1200                   # source: harness cutoff 20:00:01 ET (eval/rsi/problem.cutoff_ts, 00-task)


def evening_table(bars: pd.DataFrame, days: list) -> pd.DataFrame:
    """Pure: ES front 1-minute bars (event_time, close, contract_id) -> per NY date in ``days`` the evening realised
    variances ``ev_hour`` (16:00 -> 17:00) and ``ev_full`` (16:00 -> 20:00, only when the evening has at least
    WINDOWS["ev_min_bars"] bars from the 18:00 reopen on), both from the close of the 15:59 bar and only over bars of
    that bar's contract; NaN when the 15:59 bar is missing or fewer than WINDOWS["ev_min_bars"] evening bars."""
    idx = pd.DatetimeIndex([pd.Timestamp(str(d)) for d in days], name="date")
    out = pd.DataFrame({"ev_hour": np.nan, "ev_full": np.nan}, index=idx)
    if bars.empty:
        return out
    loc = pd.to_datetime(bars["event_time"], utc=True).dt.tz_convert(NY)
    df = pd.DataFrame({"date": loc.dt.tz_localize(None).dt.normalize().to_numpy(),
                       "m": (loc.dt.hour * 60 + loc.dt.minute).to_numpy(np.int64),   # source: minutes per hour
                       "c": pd.to_numeric(bars["close"], errors="coerce").to_numpy(float),
                       "cid": bars["contract_id"].astype(str).to_numpy()})
    df = df[(df["m"] >= REF_BAR_MIN) & (df["m"] < CUTOFF_MIN) & df["date"].isin(idx)]
    nb = WINDOWS["ev_min_bars"]
    for day, g in df.groupby("date", sort=True):
        ref = g[g["m"] == REF_BAR_MIN]
        if ref.empty or not (np.isfinite(ref["c"].iloc[-1]) and ref["c"].iloc[-1] > 0):
            continue
        ev = g[(g["m"] > REF_BAR_MIN) & (g["cid"] == ref["cid"].iloc[-1])].drop_duplicates("m", keep="first")
        ev = ev[np.isfinite(ev["c"]) & (ev["c"] > 0)]
        if len(ev) < nb:
            continue
        r = np.diff(np.log(np.r_[ref["c"].iloc[-1], ev["c"].to_numpy(float)]))
        hour = (ev["m"] < HALT_MIN).to_numpy()
        if hour.sum() >= nb:
            out.loc[day, "ev_hour"] = float(np.sum(r[hour] ** 2))
        if (ev["m"] >= REOPEN_MIN).sum() >= nb:
            out.loc[day, "ev_full"] = float(np.sum(r ** 2))
    return out


def evening_surprise(tab: pd.DataFrame) -> dict:
    """s for the last row of ``tab`` (= D): like-for-like log ratio of D's evening variance to the median of the same
    measure over the previous WINDOWS["ev_ref"] sessions (at least WINDOWS["ev_min_ref"] finite)."""
    if tab.empty:
        return {"s": math.nan, "kind": "none", "ev_D": math.nan, "ev_ref_median": math.nan}
    prev, today = tab.iloc[:-1].iloc[-WINDOWS["ev_ref"]:], tab.iloc[-1]
    kind = "full" if np.isfinite(today["ev_full"]) else ("hour" if np.isfinite(today["ev_hour"]) else "none")
    if kind == "none":
        return {"s": math.nan, "kind": kind, "ev_D": math.nan, "ev_ref_median": math.nan}
    col = "ev_" + kind
    ref = prev[col].to_numpy(float)
    ref = ref[np.isfinite(ref) & (ref > 0)]
    med = float(np.median(ref)) if len(ref) >= WINDOWS["ev_min_ref"] else math.nan
    ok = np.isfinite(med) and med > 0 and today[col] > 0
    return {"s": float(np.log(today[col] / med)) if ok else math.nan, "kind": kind, "ev_D": float(today[col]),
            "ev_ref_median": med, "n_ref": int(len(ref))}


def evening_es(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    """Reads the front E-mini future after the cash close: D's evening activity relative to its own normal level."""
    days = [d for d in ctx.sessions() if d <= sample.date][-(WINDOWS["ev_ref"] + 1):]
    start = pd.Timestamp(str(days[0])).tz_localize(NY).tz_convert("UTC")
    bars = ctx.data.table("bars_1m", ES_FRONT, start=start)
    tab = evening_table(bars, days)
    return {**evening_surprise(tab), "date": tab.index[-1].date().isoformat()}


def evening_update(ctx: Any, sample: Any, upstream: dict[str, dict]) -> dict:
    """h_rth = the bar's blend x exp(ev_a + ev_b * clip(s, ev_lo, ev_hi)); s missing -> 0 (a typical evening).
    Constants fitted once on explore by QLIKE (params.json). h_gap = v001's."""
    p = ctx.params
    base = upstream["blend"]
    s = float(upstream["evening_es"]["s"])
    s_used = min(max(s, float(p["ev_lo"])), float(p["ev_hi"])) if np.isfinite(s) else 0
    factor = math.exp(float(p["ev_a"]) + float(p["ev_b"]) * s_used)
    return {"h_bar": float(base["h_rth"]), "s_used": float(s_used), "factor": float(factor),
            "h_rth": float(base["h_rth"] * factor), "h_gap": base["h_gap"]}


STAGES = [("load_rv", load_rv), ("fit_har", fit_har), ("predict", predict), ("implied_var", implied_var),
          ("event_day", event_day), ("blend", blend), ("evening_es", evening_es), ("evening_update", evening_update)]
