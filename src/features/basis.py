"""Full ES futures-spot basis features for the F2-BASIS-FULL card (INFRA-A-000019).

Source card: ``research/2026-11-16-sweep-5/README.md`` §b rank 1 (HMV 2023 Eq. 20) and "Ordered INFRA-A ingests" item 2.
Roll and expiry plumbing follow ``docs/knowledge/F2/scripts/f2_000010_basis.py`` (``front_next``: front = the first
ES quarterly with more than 14 calendar days to expiry; the 15:59 ET bar close), but both legs here come from
``bars_1m`` at the SAME minute (the F2-000010 asynchrony finding: its EOD option forward lagged the ES print).

Pure functions ``f(events, T)``; ``events`` is what ``src/features/runtime.py`` fetched through ``Store.as_of(T, ...)``:

* ``bars_1m`` SPX ``close`` and ``ES.F.<expiry>`` ``close`` (a bar labelled t is visible at t + 61 s, ASSUMED);
* ``rates_daily`` ``RATES.USD.TBILL.3M`` ``rate_pct`` (H.15 secondary-market 3-month bill, bank-discount basis; a row of
  date D is visible the next federal business day 16:15 ET, INFRA-A-000015);
* ``corporate_actions`` ``ETF.SPY`` cash distributions (``event_time`` = ex-date, visible from the ex-date).

Definitions for a session d (NY date) with a 15:59 ET bar of both SPX and the ES front (strict: the bar labelled exactly
15:59 ET; half days have none and are skipped):

* tau = calendar days from d to the front's expiry E1 (> 14), years = days / 365, weeks = days / 7;
* r = continuously compounded 3-month bill rate from the LAST ``rates_daily`` row visible at the 15:59 bar's
  visibility time (bar + 61 s), i.e. normally the rate of the previous federal business day; NaN if that row is dated
  more than 10 days before d. Conversion: P = 1 - d_pct / 100 * 91 / 360, r = -ln(P) * 365 / 91;
* q-hat (coordinator ruling: SPY only, no Shiller): the dividends expected in (d, E1] in SPX points are 10 x the SPY
  distributions of the SAME window one year earlier, (d - 365, E1 - 365]. Each SPY distribution (ex-date e_i) is
  ACCRUED uniformly over its own quarter (e_{i-1}, e_i] (the period over which the constituents went ex; e_{i-1} the
  previous SPY ex-date if within 120 days, else e_i - 91) and the window takes the accrued share. NaN unless the
  window is fully covered by accrual periods. q-hat * tau = -ln(1 - Div / S). (The literal reading, "distributions
  with ex-dates in the window", counts 0 or 1 whole quarterly distribution depending on where last year's third
  Friday falls; ``div_points(..., mode="exdate")`` keeps it for the K0 comparison in docs/infra/features.md.)

Outputs (bp of spot per week):

* ``es_basis_full_bpw`` b^w = 1e4 * [ln(F1 / S) - r * tau + q-hat * tau] / tau_weeks;
* ``es_calspread_minus_r_bpw`` c^w = 1e4 * 7 / 365 * [(ln F2 - ln F1) / ((E2 - E1) / 365) - r] (reduced form: no
  q-hat differential; F2 = the next quarterly at the same 15:59 bar);
* ``es_basis_full_bpw_chg4`` = b^w(d) - b^w(d4), d4 = the latest session with an SPX 15:59 bar on or before d - 28
  days (NaN if d - d4 > 38 days or either value is NaN; the two may use different front contracts across a roll).

The value at T uses d = the latest session whose SPX 15:59 bar is visible at T (NaN if d is more than 10 days before
T's NY date, or the ES bar of that minute is missing: no fallback to an earlier day). Every function first drops rows
with ``event_time < T - LOOKBACK`` (= the registry ``lookback_seconds``), so offline == online by construction.
"""

from __future__ import annotations

import datetime as dt
from functools import lru_cache

import numpy as np
import pandas as pd

from src.data import futures_calendar as fc

NY = "America/New_York"
SPX_ID = "SPX"
ES_PREFIX = "ES.F."
RATE_ID = "RATES.USD.TBILL.3M"
SPY_ID = "ETF.SPY"
BAR_MOD = 15 * 60 + 59             # 15:59 ET bar (open label)
BAR_DELAY = pd.Timedelta(seconds=61)
ROLL_DAYS = 14                     # front = first quarterly with > 14 days to expiry (F2-000010)
STALE_DAYS = 10                    # session d within 10 days of T's NY date; rate row within 10 days of d
RATE_DAYS = 91                     # 3-month bill: 91-day bank-discount price
SPY_TO_SPX = 10.0                  # SPX points per SPY dollar (coordinator ruling)
YEAR_SHIFT = 365                   # last year's same window
ACCRUAL_DEFAULT, ACCRUAL_MAX = 91, 120
CHG_DAYS, CHG_SLACK = 28, 10
BPW = 1e4 * 7.0 / 365.0            # annual rate -> bp per week

LB_BASIS = pd.Timedelta(days=540)  # bars (~11 d) + dividend window (d - 365 - 120 accrual) + slack
LB_CAL = pd.Timedelta(days=25)     # bars (~11 d) + rate (d - 10 d)
LB_CHG = pd.Timedelta(days=580)    # LB_BASIS + 28 + 10
#: bar rows older than this before T cannot be d or d4
BAR_WINDOW = {"basis": pd.Timedelta(days=STALE_DAYS + 2), "chg": pd.Timedelta(days=STALE_DAYS + 2 + CHG_DAYS + CHG_SLACK)}

NAN = float("nan")


# ------------------------------------------------------------------------------------------------ calendar / rates
@lru_cache(maxsize=1)
def _es_expiries() -> np.ndarray:
    # the rule calendar spans src.etl.sessions._CAL_START.._CAL_END (2005..2026)
    return np.array(fc.es_expiry_calendar(dt.date(2005, 3, 1), dt.date(2026, 12, 31)), dtype="datetime64[D]")


def front_next(d: np.datetime64) -> tuple[np.datetime64, np.datetime64]:
    """(E1, E2): the first ES quarterly expiry with more than ROLL_DAYS calendar days after d, and the next one."""
    q = _es_expiries()
    i = int(np.searchsorted(q, d + np.timedelta64(ROLL_DAYS, "D"), side="right"))
    if i + 1 >= len(q):
        raise ValueError(f"session {d} is beyond the ES expiry calendar")
    return q[i], q[i + 1]


def es_contracts_for(T: pd.Timestamp) -> list[str]:
    """``ES.F.<expiry>`` ids any feature value at T can use (metadata only): fronts of sessions on or after T's date
    minus the chg4 bar window, and their next contracts."""
    day = np.datetime64(T.tz_convert(NY).date(), "D")
    lo = day - np.timedelta64(BAR_WINDOW["chg"].days + 1, "D")
    q = _es_expiries()
    i = int(np.searchsorted(q, lo + np.timedelta64(ROLL_DAYS, "D"), side="right"))
    return [f"{ES_PREFIX}{x}" for x in q[i:i + 4]]


def bill_cc(rate_pct: float | np.ndarray) -> float | np.ndarray:
    """3-month bill bank-discount rate (percent) -> continuously compounded annual rate."""
    p = 1.0 - np.asarray(rate_pct, float) / 100.0 * RATE_DAYS / 360.0
    with np.errstate(invalid="ignore", divide="ignore"):
        out = -np.log(p) * 365.0 / RATE_DAYS
    return float(out) if np.ndim(out) == 0 else out


# ------------------------------------------------------------------------------------------------ event parsing
def _us(col: pd.Series) -> np.ndarray:
    return pd.to_datetime(col, utc=True).astype("datetime64[us, UTC]").astype("int64").to_numpy()


def _t_us(T: pd.Timestamp) -> np.int64:
    return np.int64(T.value // 1000)          # Timestamp.value is always ns


def closes_1559(times_us: np.ndarray, close: np.ndarray) -> pd.Series:
    """Closes of the bars labelled exactly 15:59 ET, indexed by NY date (datetime64[D]); vectorised.

    15:59 ET is 19:59 UTC (EDT) or 20:59 UTC (EST): filter on the UTC minute first, convert only the candidates."""
    mod_utc = (times_us // 60_000_000) % 1440
    m = (mod_utc == 19 * 60 + 59) | (mod_utc == 20 * 60 + 59)
    if not m.any():
        return pd.Series(dtype=float, index=pd.DatetimeIndex([], name="d"))
    loc = pd.to_datetime(times_us[m], unit="us", utc=True).tz_convert(NY)
    keep = ((loc.hour * 60 + loc.minute) == BAR_MOD)
    dates = loc[keep].tz_localize(None).normalize()
    s = pd.Series(np.asarray(close, float)[m][keep], index=pd.DatetimeIndex(dates, name="d"))
    return s[~s.index.duplicated(keep="last")].sort_index()


class Inputs:
    """The parsed inputs of one ``events`` frame restricted to ``event_time >= lo`` (one pass over the frame)."""

    def __init__(self, events: pd.DataFrame, T: pd.Timestamp, lb: pd.Timedelta, bar_window: pd.Timedelta,
                 need_divs: bool) -> None:
        self.spx = pd.Series(dtype=float)
        self.es: dict[np.datetime64, pd.Series] = {}
        self.rates = pd.DataFrame(columns=["ev", "av", "rate"])
        self.divs = pd.DataFrame(columns=["ex", "amount"])
        if events.empty:
            return
        ev = _us(events["event_time"])
        t = _t_us(T)
        # visible rows only (Store.as_of already guarantees this; restated so f is invariant to rows handed past T)
        vis = ev <= t
        if "available_ts" in events:
            vis = vis & (_us(events["available_ts"]) <= t)
        lo_all = t - np.int64(lb.value // 1000)
        lo_bar = t - np.int64(bar_window.value // 1000)
        iid = events["instrument_id"]
        # bars: rows inside the bar window only (instrument tests on that subset: arrow-backed string compute)
        bsel = np.flatnonzero((ev >= lo_bar) & vis & (ev + np.int64(BAR_DELAY.value // 1000) <= t))
        if len(bsel) and "close" in events:
            b_iid = iid.iloc[bsel]
            b_ev = ev[bsel]
            b_close = events["close"].to_numpy(dtype=float, na_value=np.nan)[bsel]
            sm = (b_iid == SPX_ID).to_numpy(dtype=bool, na_value=False)
            self.spx = closes_1559(b_ev[sm], b_close[sm])
            em = b_iid.str.startswith(ES_PREFIX).to_numpy(dtype=bool, na_value=False)
            if em.any():
                e_iid = b_iid[em]
                for k in pd.unique(e_iid):
                    km = (e_iid == k).to_numpy(dtype=bool)
                    self.es[np.datetime64(str(k)[len(ES_PREFIX):], "D")] = closes_1559(b_ev[em][km], b_close[em][km])
        # daily rows: identified by their value column first (cheap float test), then by instrument
        if "rate_pct" in events:
            rv = events["rate_pct"].to_numpy(dtype=float, na_value=np.nan)
            rm = np.flatnonzero(~np.isnan(rv) & (ev >= lo_all) & vis)
            if len(rm):
                rm = rm[(iid.iloc[rm] == RATE_ID).to_numpy(dtype=bool, na_value=False)]
            if len(rm):
                self.rates = pd.DataFrame({"ev": ev[rm], "av": _us(events["available_ts"].iloc[rm]), "rate": rv[rm]})
                self.rates = self.rates.sort_values(["av", "ev"], kind="mergesort").reset_index(drop=True)
        if need_divs and "amount" in events:
            av = events["amount"].to_numpy(dtype=float, na_value=np.nan)
            dm = np.flatnonzero(~np.isnan(av) & (ev >= lo_all) & vis)
            if len(dm):
                ok = (iid.iloc[dm] == SPY_ID).to_numpy(dtype=bool, na_value=False)
                if "action_type" in events:
                    ok = ok & (events["action_type"].iloc[dm] == "cash_dividend").to_numpy(dtype=bool, na_value=False)
                dm = dm[ok]
            if len(dm):
                ex = ev[dm] // 86_400_000_000                      # ex-date as days since epoch (UTC-midnight rows)
                self.divs = (pd.DataFrame({"ex": ex.astype("int64"), "amount": av[dm]}).groupby("ex", as_index=False)
                             ["amount"].sum().sort_values("ex").reset_index(drop=True))


# ------------------------------------------------------------------------------------------------ building blocks
def rate_at(rates: pd.DataFrame, d: np.datetime64, bar_vis_us: np.int64) -> float:
    """Continuously compounded r from the last row with available_ts <= bar_vis_us, dated within STALE_DAYS of d."""
    if rates.empty:
        return NAN
    i = int(np.searchsorted(rates["av"].to_numpy(), bar_vis_us, side="right")) - 1
    if i < 0:
        return NAN
    row_day = np.datetime64(int(rates["ev"].iat[i] // 86_400_000_000), "D")
    if (d - row_day) > np.timedelta64(STALE_DAYS, "D"):
        return NAN
    return bill_cc(float(rates["rate"].iat[i]))


def div_points(divs: pd.DataFrame, lo: int, hi: int, mode: str = "accrual") -> float:
    """10 x SPY distributions in the day window (lo, hi] (days since epoch), in SPX points.

    ``accrual`` (registered): each distribution spread uniformly over (prev ex-date, ex-date] (prev within 120 days,
    else ex - 91); NaN unless the window is fully covered. ``exdate`` (diagnostic): whole distributions whose ex-date is
    in (lo, hi]."""
    if divs.empty:
        return NAN
    ex = divs["ex"].to_numpy(np.int64)
    amt = divs["amount"].to_numpy(float)
    if mode == "exdate":
        if ex[0] > lo:            # history does not reach the window start
            return NAN
        return float(SPY_TO_SPX * amt[(ex > lo) & (ex <= hi)].sum())
    gap = np.diff(ex, prepend=ex[0] - ACCRUAL_DEFAULT)
    gap = np.where((gap <= 0) | (gap > ACCRUAL_MAX), ACCRUAL_DEFAULT, gap)
    start = ex - gap
    ov = np.clip(np.minimum(ex, hi) - np.maximum(start, lo), 0, None)
    if int(ov.sum()) != hi - lo:  # window not fully covered by accrual periods
        return NAN
    return float(SPY_TO_SPX * (amt / gap * ov).sum())


def bar_ts_us(d: np.datetime64) -> np.int64:
    """UTC time (us) of the 15:59 ET bar label on NY date d."""
    ts = pd.Timestamp(str(d) + " 15:59").tz_localize(NY).tz_convert("UTC")
    return np.int64(ts.value // 1000)


def state_at(inp: Inputs, d: np.datetime64, div_mode: str = "accrual") -> dict[str, float]:
    """All state components of session d (NaN where undefined)."""
    out = {"S": NAN, "F1": NAN, "F2": NAN, "tau_days": NAN, "r": NAN, "div_pts": NAN, "qtau": NAN,
           "b_bpw": NAN, "c_bpw": NAN}
    key = pd.Timestamp(d)
    if key not in inp.spx.index:
        return out
    S = float(inp.spx.loc[key])
    e1, e2 = front_next(d)
    s1, s2 = inp.es.get(e1), inp.es.get(e2)
    F1 = float(s1.loc[key]) if s1 is not None and key in s1.index else NAN
    F2 = float(s2.loc[key]) if s2 is not None and key in s2.index else NAN
    tau_days = float((e1 - d).astype(int))
    r = rate_at(inp.rates, d, bar_ts_us(d) + np.int64(BAR_DELAY.value // 1000))
    out.update(S=S, F1=F1, F2=F2, tau_days=tau_days, r=r)
    if np.isfinite(F2) and np.isfinite(F1) and np.isfinite(r) and F1 > 0 and F2 > 0:
        dtau = float((e2 - e1).astype(int)) / 365.0
        out["c_bpw"] = BPW * ((np.log(F2) - np.log(F1)) / dtau - r)
    if inp.divs is not None and len(inp.divs):
        dd = int(d.astype(int))
        div = div_points(inp.divs, dd - YEAR_SHIFT, int(e1.astype(int)) - YEAR_SHIFT, div_mode)
        out["div_pts"] = div
        if np.isfinite(div) and S > 0 and div < S:
            out["qtau"] = float(-np.log(1.0 - div / S))
    if all(np.isfinite(out[k]) for k in ("F1", "r", "qtau")) and S > 0 and F1 > 0:
        tau = tau_days / 365.0
        out["b_bpw"] = 1e4 * (np.log(F1 / S) - out["r"] * tau + out["qtau"]) / (tau_days / 7.0)
    return out


def _latest_session(inp: Inputs, T: pd.Timestamp) -> np.datetime64 | None:
    if inp.spx.empty:
        return None
    d = np.datetime64(inp.spx.index[-1].date(), "D")
    if (np.datetime64(T.tz_convert(NY).date(), "D") - d) > np.timedelta64(STALE_DAYS, "D"):
        return None
    return d


# ------------------------------------------------------------------------------------------------ registered features
def es_basis_full_bpw(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """b^w of the latest session with a visible SPX 15:59 bar (module docstring); NaN if undefined."""
    inp = Inputs(events, T, LB_BASIS, BAR_WINDOW["basis"], need_divs=True)
    d = _latest_session(inp, T)
    return NAN if d is None else float(state_at(inp, d)["b_bpw"])


def es_calspread_minus_r_bpw(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """c^w of the latest session with a visible SPX 15:59 bar (module docstring); NaN if undefined."""
    inp = Inputs(events, T, LB_CAL, BAR_WINDOW["basis"], need_divs=False)
    d = _latest_session(inp, T)
    return NAN if d is None else float(state_at(inp, d)["c_bpw"])


def es_basis_full_bpw_chg4(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """b^w(d) - b^w(d4), d4 = latest SPX 15:59 session on or before d - 28 days (within 38 days of d)."""
    inp = Inputs(events, T, LB_CHG, BAR_WINDOW["chg"], need_divs=True)
    d = _latest_session(inp, T)
    if d is None:
        return NAN
    idx = inp.spx.index.to_numpy().astype("datetime64[D]")
    cut = d - np.timedelta64(CHG_DAYS, "D")
    j = int(np.searchsorted(idx, cut, side="right")) - 1
    if j < 0 or (d - idx[j]) > np.timedelta64(CHG_DAYS + CHG_SLACK, "D"):
        return NAN
    b0 = state_at(inp, d)["b_bpw"]
    b4 = state_at(inp, idx[j])["b_bpw"]
    return float(b0 - b4)


def panel(inp: Inputs, div_mode: str = "accrual") -> pd.DataFrame:
    """State components on every session with an SPX 15:59 bar in ``inp`` (research / K0 helper; same code path)."""
    rows = []
    for k in inp.spx.index:
        d = np.datetime64(k.date(), "D")
        rows.append({"d": k, **state_at(inp, d, div_mode)})
    return pd.DataFrame(rows).set_index("d") if rows else pd.DataFrame()
