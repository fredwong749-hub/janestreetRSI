"""Pure, registry-style daily feature library of the volatility agent.

Row = New-York session date D. A feature value at D uses only base rows dated <= D (rolling windows over past
sessions), and every base input is visible before the decision time ``data.decision_ts(D)`` = the next session's
09:30 ET open (``check_availability`` asserts it on the real build). Trades are entered at the next session's 16:00
option snapshot, so a value at D is never used on D itself.

The base frame (``base_frame``) has one row per session with columns from ``data.py`` loaders:
``open high low close rv bv rs_neg rs_pos`` (SPX RTH, bars_1m), ``VIX VIX9D VIX3M VIX6M VVIX SKEW`` (index_daily),
``vx0 vx1`` (VX.c.0 / VX.c.1 settles), ``atm30 atm7 rr25 bf25 rq30`` (options_eod surface, ``surface.py``),
``dte_spx`` (calendar days to the next SPX-root expiry listed in the chain), ``fomc cpi nfp`` (days to the next
scheduled release visible at the decision time) and ``dow_next`` (weekday of the entry session).

Realised-measure references: HAR components as in docs/knowledge/F1/scripts/f1_000001_falsify.py ``har_design``
(log RV d / w / m; Corsi 2009); bipower variation (Barndorff-Nielsen & Shephard 2004); realised semivariance
(Barndorff-Nielsen, Kinnebrock & Shephard 2010); Parkinson (1980), Garman-Klass (1980), Rogers-Satchell (1991),
Yang-Zhang (2000) range estimators; ``vx_term_slope`` = the registered feature (src/features/term_structure.py,
features/registry.yaml) computed from the same ``futures_calendar.splice`` rows.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from src.features.implied import skew_scale
from src.features.realised import jump_share_series, neg_share_series, on_share_series, r_on, rvtot

ANN = 252.0
LN2 = float(np.log(2.0))

R_SPX = "D 16:01:01 ET (bars_1m SPX, label + 61 s)"
R_IDX = "D 16:30 ET (index_daily, ASSUMED)"
R_VX = "D+1 08:00 CT (Cboe VX futures_daily, ASSUMED)"
R_OPT = "D+1 00:00:01 UTC (options_eod 16:00 ET snapshot, ASSUMED 86,401 s)"
R_CAL = "schedule visible 60 days ahead (macro_events); expiry list = option ids (metadata)"


@dataclass(frozen=True)
class Feature:
    name: str
    family: str
    inputs: tuple[str, ...]
    lookback: int                       # sessions of history used (1 = D only)
    available_at_rule: str
    fn: Callable[[pd.DataFrame], pd.Series] = field(repr=False, compare=False)
    doc: str = ""


def _log(x: pd.Series) -> pd.Series:
    x = x.astype(float)
    return np.log(x.where(x > 0))


def _m(x: pd.Series, k: int) -> pd.Series:
    return x.rolling(k, min_periods=k).mean()


def _s(x: pd.Series, k: int) -> pd.Series:
    return x.rolling(k, min_periods=k).sum()


def r_cc(b: pd.DataFrame) -> pd.Series:
    return _log(b["close"] / b["close"].shift(1))


def _parkinson(b):
    return _log(b["high"] / b["low"]) ** 2 / (4 * LN2)


def _gk(b):
    return 0.5 * _log(b["high"] / b["low"]) ** 2 - (2 * LN2 - 1) * _log(b["close"] / b["open"]) ** 2


def _rs(b):
    return (_log(b["high"] / b["close"]) * _log(b["high"] / b["open"])
            + _log(b["low"] / b["close"]) * _log(b["low"] / b["open"]))


def _yz(b, n: int = 22):
    on = r_on(b)
    oc = _log(b["close"] / b["open"])
    k = 0.34 / (1.34 + (n + 1) / (n - 1))
    v = on.rolling(n, min_periods=n).var() + k * oc.rolling(n, min_periods=n).var() + (1 - k) * _m(_rs(b), n)
    return v


_rvtot = rvtot   # src.features.realised.rvtot


def _ln_ratio(a: str, c: str) -> Callable[[pd.DataFrame], pd.Series]:
    return lambda b: _log(b[a] / b[c])


def _days_to(col: str) -> Callable[[pd.DataFrame], pd.Series]:
    return lambda b: b[col].astype(float)


F: list[Feature] = [
    # ---- realised (SPX bars_1m RTH) + HAR components
    Feature("rv_d_log", "realised", ("rv",), 1, R_SPX, lambda b: _log(b["rv"] * ANN), "HAR d: ln annualised RTH RV of D"),
    Feature("rv_5d_log", "realised", ("rv",), 5, R_SPX, lambda b: _log(_m(b["rv"], 5) * ANN), "HAR w"),
    Feature("rv_22d_log", "realised", ("rv",), 22, R_SPX, lambda b: _log(_m(b["rv"], 22) * ANN), "HAR m"),
    Feature("rvtot_22d_log", "realised", ("rv", "open", "close"), 23, R_SPX,
            lambda b: _log(_m(_rvtot(b), 22) * ANN), "RTH RV + overnight r^2, 22d"),
    Feature("bv_22d_log", "realised", ("bv",), 22, R_SPX, lambda b: _log(_m(b["bv"], 22) * ANN), "bipower 22d"),
    Feature("jump_share_22d", "realised", ("rv", "bv"), 22, R_SPX,
            jump_share_series, "1 - BV/RV, 22d (= registry jump_share_22d)"),
    Feature("neg_semivar_share_5d", "realised", ("rs_neg", "rv"), 5, R_SPX,
            neg_share_series, "RS-/RV, 5d (= registry rs_neg_share_5d)"),
    Feature("signed_jump_d", "realised", ("rs_pos", "rs_neg", "rv"), 1, R_SPX,
            lambda b: (b["rs_pos"] - b["rs_neg"]) / b["rv"].where(b["rv"] > 0), "(RS+ - RS-)/RV of D"),
    Feature("parkinson_22d_log", "realised", ("high", "low"), 22, R_SPX, lambda b: _log(_m(_parkinson(b), 22) * ANN), ""),
    Feature("gk_22d_log", "realised", ("open", "high", "low", "close"), 22, R_SPX, lambda b: _log(_m(_gk(b), 22) * ANN), ""),
    Feature("rs_22d_log", "realised", ("open", "high", "low", "close"), 22, R_SPX, lambda b: _log(_m(_rs(b), 22) * ANN), ""),
    Feature("yz_22d_log", "realised", ("open", "high", "low", "close"), 23, R_SPX, lambda b: _log(_yz(b) * ANN), ""),
    Feature("on_share_22d", "realised", ("rv", "open", "close"), 23, R_SPX,
            on_share_series, "overnight share of total variance (= registry overnight_share_22d)"),
    Feature("r_on_d", "realised", ("open", "close"), 2, R_SPX, r_on, "overnight log return into D"),
    Feature("ret_1d", "realised", ("close",), 2, R_SPX, r_cc, ""),
    Feature("ret_5d", "realised", ("close",), 6, R_SPX, lambda b: _log(b["close"] / b["close"].shift(5)), ""),
    Feature("ret_22d", "realised", ("close",), 23, R_SPX, lambda b: _log(b["close"] / b["close"].shift(22)), ""),
    Feature("dd_63d", "realised", ("close",), 63, R_SPX,
            lambda b: _log(b["close"] / b["close"].rolling(63, min_periods=63).max()), "drawdown from the 63d high"),
    # ---- implied (index_daily)
    Feature("vix_log_var", "implied", ("VIX",), 1, R_IDX, lambda b: _log((b["VIX"] / 100.0) ** 2), ""),
    Feature("vix9d_vix", "implied", ("VIX9D", "VIX"), 1, R_IDX, _ln_ratio("VIX9D", "VIX"), "short-end slope"),
    Feature("vix_vix3m", "implied", ("VIX", "VIX3M"), 1, R_IDX, _ln_ratio("VIX", "VIX3M"), ""),
    Feature("vix3m_vix6m", "implied", ("VIX3M", "VIX6M"), 1, R_IDX, _ln_ratio("VIX3M", "VIX6M"), ""),
    Feature("vvix_log", "implied", ("VVIX",), 1, R_IDX, lambda b: _log(b["VVIX"] / 100.0), ""),
    Feature("vvix_vix", "implied", ("VVIX", "VIX"), 1, R_IDX, _ln_ratio("VVIX", "VIX"), ""),
    Feature("skew_idx", "implied", ("SKEW",), 1, R_IDX, lambda b: skew_scale(b["SKEW"].astype(float)), "(= registry skew_index scale)"),
    Feature("vrp_vix_rv22", "implied", ("VIX", "rv"), 22, R_IDX,
            lambda b: _log((b["VIX"] / 100.0) ** 2) - _log(_m(b["rv"], 22) * ANN), "ln VIX^2 - ln RV22"),
    Feature("vrp_vix_rvtot22", "implied", ("VIX", "rv", "open", "close"), 23, R_IDX,
            lambda b: _log((b["VIX"] / 100.0) ** 2) - _log(_m(_rvtot(b), 22) * ANN), ""),
    Feature("vix_chg_1d", "implied", ("VIX",), 2, R_IDX, lambda b: _log(b["VIX"] / b["VIX"].shift(1)), ""),
    Feature("vix_chg_5d", "implied", ("VIX",), 6, R_IDX, lambda b: _log(b["VIX"] / b["VIX"].shift(5)), ""),
    # ---- VX term structure (futures_daily; settle null before 2013-05-20 -> NaN)
    Feature("vx_term_slope", "vx", ("vx0", "vx1"), 1, R_VX, lambda b: b["vx1"] - b["vx0"],
            "= registered vx_term_slope (c1 - c0 settle)"),
    Feature("vx_slope_rel", "vx", ("vx0", "vx1"), 1, R_VX, lambda b: _log(b["vx1"] / b["vx0"]), ""),
    Feature("vx_basis", "vx", ("vx0", "VIX"), 1, R_VX, _ln_ratio("vx0", "VIX"), "ln VX.c.0 / VIX"),
    # ---- option surface (options_eod SPX / SPXW chains)
    Feature("atm30_log_var", "surface", ("atm30",), 1, R_OPT, lambda b: _log(b["atm30"] ** 2), "30d ATM IV^2 (monthlies)"),
    Feature("atm7_log_var", "surface", ("atm7",), 1, R_OPT, lambda b: _log(b["atm7"] ** 2), "7d ATM IV^2"),
    Feature("atm_term", "surface", ("atm7", "atm30"), 1, R_OPT, _ln_ratio("atm7", "atm30"), ""),
    Feature("rr25", "surface", ("rr25",), 1, R_OPT, lambda b: b["rr25"].astype(float), "IV(25d call) - IV(25d put)"),
    Feature("bf25", "surface", ("bf25",), 1, R_OPT, lambda b: b["bf25"].astype(float), "25d butterfly"),
    Feature("rq30", "surface", ("rq30",), 1, R_OPT, lambda b: b["rq30"].astype(float), "parity r - q (F2-000010 method)"),
    Feature("vrp_atm_rv22", "surface", ("atm30", "rv"), 22, R_OPT,
            lambda b: _log(b["atm30"] ** 2) - _log(_m(b["rv"], 22) * ANN), ""),
    Feature("atm30_vix", "surface", ("atm30", "VIX"), 1, R_OPT, lambda b: _log(b["atm30"] * 100.0 / b["VIX"]), "ATM vs wing-loaded VIX"),
    # ---- calendar
    Feature("days_to_fomc", "calendar", ("fomc",), 1, R_CAL, _days_to("fomc"), ""),
    Feature("days_to_cpi", "calendar", ("cpi",), 1, R_CAL, _days_to("cpi"), ""),
    Feature("days_to_nfp", "calendar", ("nfp",), 1, R_CAL, _days_to("nfp"), ""),
    Feature("days_to_spx_expiry", "calendar", ("dte_spx",), 1, R_CAL, _days_to("dte_spx"), ""),
    Feature("dow_next", "calendar", ("dow_next",), 1, R_CAL, _days_to("dow_next"), "weekday of the entry session"),
]
REGISTRY: dict[str, Feature] = {f.name: f for f in F}
assert len(REGISTRY) == len(F), "duplicate feature names"

FEATURE_SETS: dict[str, list[str]] = {
    # realised + HAR + index-implied + calendar: no VX (2013-05+) and no chain-derived inputs
    "core": [f.name for f in F if f.family in ("realised", "implied", "calendar")],
    # everything, including the VX term structure and the option surface
    "full": [f.name for f in F],
}

#: base column -> availability column (checked by check_availability)
AVAIL_COL = {"open": "avail_spx", "high": "avail_spx", "low": "avail_spx", "close": "avail_spx", "rv": "avail_spx",
             "bv": "avail_spx", "rs_neg": "avail_spx", "rs_pos": "avail_spx",
             **{k: f"avail_{k}" for k in ("VIX", "VIX9D", "VIX3M", "VIX6M", "VVIX", "SKEW")},
             "vx0": "avail_vx", "vx1": "avail_vx", **{k: "avail_opt" for k in ("atm30", "atm7", "rr25", "bf25", "rq30", "dte_spx")}}


def compute(base: pd.DataFrame, names: list[str] | None = None) -> pd.DataFrame:
    """The feature matrix (rows = base index, columns = feature names) - a pure function of ``base``."""
    names = list(REGISTRY) if names is None else names
    return pd.DataFrame({n: REGISTRY[n].fn(base).astype(float) for n in names}, index=base.index)


# --------------------------------------------------------------------------------------------- base frame
def next_event_days(dec: pd.DatetimeIndex, macro: pd.DataFrame, kind: str) -> np.ndarray:
    """Calendar days from each decision time to the next scheduled ``kind`` release whose schedule row is visible
    at that time (available_ts <= decision); NaN if none visible."""
    m = macro[(macro["kind"] == kind) & macro["scheduled"]].sort_values("event_ts")
    ev = pd.DatetimeIndex(m["event_ts"]).tz_convert("UTC")
    av = pd.DatetimeIndex(m["available_ts"]).tz_convert("UTC")
    out = np.full(len(dec), np.nan)
    for i, t in enumerate(dec):
        j = int(ev.searchsorted(t, side="right"))     # (asi8 units differ between us / ns indexes under pandas 3)
        if j < len(ev) and av[j] <= t:
            out[i] = (ev[j] - t).total_seconds() / 86400.0
    return out


def base_frame(spx: pd.DataFrame, index: pd.DataFrame, vx: pd.DataFrame, macro: pd.DataFrame,
               surf: pd.DataFrame, chain_dates: pd.DatetimeIndex, spx_expiries: pd.DatetimeIndex) -> pd.DataFrame:
    """Join the daily inputs on the SPX session calendar (no forward fill: a missing input is NaN)."""
    from src.volagent.data import decision_ts

    b = spx.rename(columns={"avail": "avail_spx"}).copy()
    idx = b.index
    b = b.join(index.reindex(idx)).join(vx.reindex(idx)).join(surf.reindex(idx))
    has_chain = idx.isin(chain_dates)
    # options_eod availability rule: quote date D -> D + 1 day 00:00:01 UTC (verified row-wise in data.load_chain)
    b["avail_opt"] = pd.DatetimeIndex(idx).tz_localize("UTC") + pd.Timedelta(days=1, seconds=1)
    b.loc[~has_chain, ["atm30", "atm7", "rr25", "bf25", "rq30"]] = np.nan
    exps = np.sort(pd.DatetimeIndex(spx_expiries).to_numpy())
    j = np.searchsorted(exps, idx.to_numpy(), side="right")
    nxt = np.where(j < len(exps), exps[np.minimum(j, len(exps) - 1)], np.datetime64("NaT"))
    b["dte_spx"] = (pd.DatetimeIndex(nxt) - idx).days.astype(float)
    b["decision_ts"] = decision_ts(idx)
    for k, col in (("FOMC", "fomc"), ("CPI", "cpi"), ("NFP", "nfp")):
        b[col] = next_event_days(pd.DatetimeIndex(b["decision_ts"]), macro, k)
    b["dow_next"] = np.append(idx[1:].day_of_week.to_numpy(), np.nan).astype(float)
    return b


def check_availability(base: pd.DataFrame, names: list[str] | None = None) -> dict[str, int]:
    """Count, per input column used by the features, rows whose value is non-null but whose availability is after
    the decision time. Must be all zeros (raises otherwise)."""
    names = list(REGISTRY) if names is None else names
    dec = pd.DatetimeIndex(base["decision_ts"])
    bad: dict[str, int] = {}
    for col in sorted({c for n in names for c in REGISTRY[n].inputs}):
        ac = AVAIL_COL.get(col)
        if ac is None or ac not in base:
            continue
        av = pd.to_datetime(base[ac], utc=True)
        late = base[col].notna().to_numpy() & (av.to_numpy() > dec.to_numpy())
        bad[col] = int(late.sum())
    if any(bad.values()):
        raise AssertionError(f"inputs visible after the decision time: { {k: v for k, v in bad.items() if v} }")
    return bad


def build(store_dir=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Base frame + full feature matrix from the cached base inputs (``python -m src.volagent.cache`` first)."""
    from src.volagent import cache, surface

    d = cache.VAR if store_dir is None else store_dir
    spx = cache.read("spx", d)
    chain = cache.read("chain", d)
    sp = cache.path("surface", d)
    if sp.exists():
        surf = cache.read("surface", d)
    else:
        surf = surface.surface_by_date(chain)
        cache.write("surface", surf, d)
    spx_exps = pd.DatetimeIndex(chain.loc[chain["root"] == 0, "exp"].unique())
    base = base_frame(spx, cache.read("index", d), cache.read("vx", d), cache.read("macro", d), surf,
                      pd.DatetimeIndex(chain["date"].unique()), spx_exps)
    check_availability(base)
    X = compute(base)
    return base, X
