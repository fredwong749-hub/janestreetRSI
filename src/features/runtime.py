"""Feature runtime (Rubric A12): ``offline`` and ``online`` share ONE pure function.

Both paths fetch events exclusively through ``Store.as_of(T, ...)`` and then call the same
``f(events, T)`` registered in ``features/registry.yaml``. They differ only in how much history
they hand to ``f``:

* ``offline``: everything the store shows at T for the feature's instruments (research replay).
* ``online``: only the registered ``lookback_seconds`` before T (what a live process keeps).

Equality of the two therefore proves that ``f`` has no hidden dependence on history outside its
declared horizon, and (through ``Store.as_of``) none on the future. Features never read raw files.
"""

from __future__ import annotations

import datetime as dt
import importlib
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from src.data import futures_calendar as fc
from src.data.store import Store

REGISTRY_PATH = Path(__file__).resolve().parents[2] / "features" / "registry.yaml"
REQUIRED_KEYS = ("name", "owner", "inputs", "horizon", "available_at_rule", "version")

_store: Store | None = None


def configure(store: Store | None) -> None:
    """Use ``store`` for all reads (tests / alternative snapshots); ``None`` resets to the default."""
    global _store
    _store = store


def _get_store() -> Store:
    global _store
    if _store is None:
        _store = Store(fc._default_root())
    return _store


@lru_cache(maxsize=1)
def registry() -> dict[str, dict[str, Any]]:
    entries = yaml.safe_load(REGISTRY_PATH.read_text(encoding="utf-8"))
    out: dict[str, dict[str, Any]] = {}
    for e in entries:
        missing = [k for k in REQUIRED_KEYS if k not in e]
        if missing:
            raise ValueError(f"registry entry {e.get('name')!r} lacks {missing}")
        if e["name"] in out:
            raise ValueError(f"duplicate feature {e['name']!r}")
        out[e["name"]] = e
    return out


def function(name: str) -> Callable[[pd.DataFrame, pd.Timestamp], float]:
    e = registry()[name]
    return getattr(importlib.import_module(e["module"]), e["function"])


def _T(T: object) -> pd.Timestamp:
    ts = pd.Timestamp(T)  # type: ignore[arg-type]
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")


def _fetch(name: str, T: pd.Timestamp, instrument: str, since: pd.Timestamp | None) -> pd.DataFrame:
    """The events visible at T (Store.as_of), optionally dropping rows older than ``since``."""
    st = _get_store()
    e = registry()[name]
    if instrument not in e["instruments"]:
        raise KeyError(f"feature {name!r} is not defined for instrument {instrument!r}")
    if name == "rv_rth_30m":
        df = st.as_of(T, instrument, ["close"], table="bars_1m")
    elif name == "vx_term_slope":
        # metadata-only instrument listing; as_of enforces point-in-time visibility of the rows
        day = T.tz_localize(None).normalize().date()
        exps = sorted(x for x in (fc.expiry_of(i) for i in st.instruments("futures_daily")
                                  if i.startswith(fc.FUT_PREFIX)) if x >= day - dt.timedelta(days=7))
        df = fc.cboe_rows(st, T, [f"{fc.FUT_PREFIX}{x}" for x in exps[:4]])
    elif name == "days_to_next_fomc":
        df = st.as_of(T, instrument, ["event_ts", "scheduled"], table="macro_events")
    elif name == "vix_term_state":
        df = st.as_of(T, ["VIX9D", "VIX3M"], ["close"], table="index_daily")
    elif name == "spx_option_volume_total":
        df = st.as_of(T, _live_option_contracts(st, T), ["volume"], table="options_daily")
    elif name in SPX_BAR_FIELDS:
        df = st.as_of(T, "SPX", SPX_BAR_FIELDS[name], table="bars_1m")
    elif name == "skew_index":
        df = st.as_of(T, "SKEW", ["close"], table="index_daily")
    elif name == "mfiv_h":
        df = st.as_of(T, _spxw_contracts(st, T), SPXW_FIELDS, table="options_eod")
    elif name == "vrp_gap_h":
        df = pd.concat([st.as_of(T, _spxw_contracts(st, T), SPXW_FIELDS, table="options_eod"),
                        st.as_of(T, "SPX", ["close", "session_phase"], table="bars_1m")], ignore_index=True)
    elif name in BASIS_FEATURES:
        df = _basis_events(st, T, name)
    elif name == "xasset_iv_gap":
        df = st.as_of(T, ["VIX", "OVX", "GVZ", "VXTLT", "VXEEM"], ["close"], table="index_daily")
    elif name in FWDVAR_FEATURES:
        df = fwdvar_events(st, T, None, FWDVAR_FEATURES[name])
    elif name == "cftc_dealer_net_es":
        df = st.as_of(T, instrument, ["dealer_positions_long_all", "dealer_positions_short_all"], table="positioning_weekly")
    else:
        raise KeyError(name)
    if since is not None:
        df = df[pd.to_datetime(df["event_time"], utc=True) >= since]
    return df


#: F2-BASIS-FULL features (src/features/basis.py, INFRA-A-000019) and whether they read the SPY dividend rows
BASIS_FEATURES: dict[str, bool] = {"es_basis_full_bpw": True, "es_calspread_minus_r_bpw": False,
                                   "es_basis_full_bpw_chg4": True}


def _basis_events(st: Store, T: pd.Timestamp, name: str) -> pd.DataFrame:
    """SPX + the ES contracts any session the feature can use at T (metadata: the ES expiry calendar), the 3-month
    bill rate and (if needed) the SPY distributions, all through ``Store.as_of``."""
    from src.features import basis
    have = st._instrument_set("bars_1m")
    es = [i for i in basis.es_contracts_for(T) if i in have]
    parts = [st.as_of(T, "SPX", ["close"], table="bars_1m"), st.as_of(T, es, ["close"], table="bars_1m"),
             st.as_of(T, basis.RATE_ID, ["rate_pct"], table="rates_daily")]
    if BASIS_FEATURES[name]:
        parts.append(st.as_of(T, basis.SPY_ID, ["amount", "action_type"], table="corporate_actions"))
    # keep only the columns basis.Inputs reads (the bitemporal bookkeeping columns make one concat ~4x dearer)
    keep = ("instrument_id", "event_time", "available_ts", "close", "rate_pct", "amount", "action_type")
    parts = [p[[c for c in keep if c in p.columns]] for p in parts if len(p)]
    return pd.concat(parts, ignore_index=True) if parts else st.as_of(T, "SPX", ["close"], table="bars_1m")


#: SPX bars_1m fields read by each bar-based vol-agent feature (src/features/realised.py, src/features/har.py)
SPX_BAR_FIELDS: dict[str, list[str]] = {
    **{n: ["close", "session_phase"] for n in ("rs_neg_share_5d", "jump_share_22d", "rq_ratio", "rv_1010_1d",
                                                 "rv_1010_5d", "rv_1010_22d", "rv_ratio_d_m", "har4_log_fc_1d")},
    "overnight_share_22d": ["open", "close", "session_phase"],
}
SPXW_FIELDS = ["bid", "ask", "strike", "cp_flag"]
#: SPXW expiries fetched for mfiv_h: [T's UTC date - SPXW_BEFORE_DAYS, + SPXW_AFTER_DAYS]. The chain date D is within
#: 10 days before T and the next SPXW expiry after D is at most 14 days after D (Friday-only listings skipping the
#: monthly week), so the expiry the feature uses is always inside the range (metadata only; as_of enforces visibility).
SPXW_BEFORE_DAYS, SPXW_AFTER_DAYS = 10, 16
_spxw_expiries: dict[int, tuple[int, list[str], list[str]]] = {}


def _spxw_contracts(st: Store, T: pd.Timestamp) -> list[str]:
    """``options_eod`` SPXW ids ``SPXO.SPXW.<YYYY-MM-DD>.<C|P>.<strike>`` expiring in the window above."""
    n = len(st._instrument_set("options_eod"))   # cached frozenset (cheap); the sorted listing costs ~0.5 s
    got = _spxw_expiries.get(id(st))
    if got is None or got[0] != n:
        names = st.instruments("options_eod")
        pairs = sorted((i.split(".")[2], i) for i in names if i.startswith("SPXO.SPXW."))
        got = (n, [e for e, _ in pairs], [i for _, i in pairs])
        _spxw_expiries[id(st)] = got
    _, exps, ids = got
    day = T.tz_convert("UTC").tz_localize(None).normalize()
    lo = (day - pd.Timedelta(days=SPXW_BEFORE_DAYS)).date().isoformat()
    hi = (day + pd.Timedelta(days=SPXW_AFTER_DAYS)).date().isoformat()
    import bisect
    return ids[bisect.bisect_left(exps, lo):bisect.bisect_right(exps, hi)]


#: contracts whose expiry is before T's date minus this many days cannot have a row on the latest visible day
#: (that day is at most ~6 calendar days before T: next-day visibility + the longest market closure)
OPTION_LIVE_DAYS = 10
_option_expiries: dict[int, tuple[int, list[str], list[str]]] = {}


def _live_option_contracts(st: Store, T: pd.Timestamp) -> list[str]:
    """``options_daily`` instruments expiring on or after T's UTC date - OPTION_LIVE_DAYS (metadata only: the
    expiry is part of the id ``SPXO.<root>.<YYYY-MM-DD>.<C|P>.<strike>``; ``as_of`` enforces visibility)."""
    names = st.instruments("options_daily")
    got = _option_expiries.get(id(st))
    if got is None or got[0] != len(names):
        pairs = sorted((i.split(".")[2], i) for i in names)
        got = (len(names), [e for e, _ in pairs], [i for _, i in pairs])
        _option_expiries[id(st)] = got
    _, exps, ids = got
    lo = (T.tz_convert("UTC").tz_localize(None).normalize() - pd.Timedelta(days=OPTION_LIVE_DAYS)).date().isoformat()
    import bisect
    return ids[bisect.bisect_left(exps, lo):]


#: INFRA-A-000020 forward-variance features (src/features/fwdvar.py) -> designated contract (0 front, 1 second)
FWDVAR_FEATURES: dict[str, int] = {"vx_fwdvar_dev_front": 0, "vx_fwdvar_dev_second": 1}
FWDVAR_OPT_FIELDS = ["bid", "ask", "strike", "cp_flag"]
_spx_listing: dict[int, tuple[int, dict[str, tuple[list[str], list[str]]]]] = {}


def _spx_option_ids(st: Store, windows: list[tuple[dt.date, dt.date]]) -> list[str]:
    """``options_eod`` SPX and SPXW ids ``SPXO.<root>.<YYYY-MM-DD>.<C|P>.<strike>`` expiring inside any of the
    inclusive date ``windows`` (metadata only; the sorted listing is kept per Store as ``_spxw_contracts`` does)."""
    import bisect
    n = len(st._instrument_set("options_eod"))
    got = _spx_listing.get(id(st))
    if got is None or got[0] != n:
        by_root: dict[str, tuple[list[str], list[str]]] = {}
        for root in ("SPX", "SPXW"):
            pre = f"SPXO.{root}."
            pairs = sorted((i.split(".")[2], i) for i in st.instruments("options_eod") if i.startswith(pre))
            by_root[root] = ([e for e, _ in pairs], [i for _, i in pairs])
        got = (n, by_root)
        _spx_listing[id(st)] = got
    out: list[str] = []
    for lo, hi in windows:
        for exps, ids in got[1].values():
            out.extend(ids[bisect.bisect_left(exps, lo.isoformat()):bisect.bisect_right(exps, hi.isoformat())])
    return sorted(set(out))


def fwdvar_events(st: Store, T: pd.Timestamp, windows: list[tuple[dt.date, dt.date]] | None,
                  which: int = 0) -> pd.DataFrame:
    """The INFRA-A-000020 inputs visible at T, all through ``Store.as_of``: the Cboe rows of the first monthly
    ``VX.F.<expiry>`` contracts (``settle``), the SPX / SPXW ``options_eod`` rows of the contracts expiring in
    ``windows`` (default: the two 20-day expiry windows that can bracket T_n and T_n + 30 d for the contract
    ``which`` designated on the latest visible Cboe VX date, ``fwdvar.expiry_windows``; nothing when no VX row is
    visible within 10 days) and the two Treasury bill rates. Only the columns the functions read are kept."""
    from src.features import fwdvar
    T = _T(T)
    have = st._instrument_set("futures_daily")
    vx = st.as_of(T, [i for i in fwdvar.vx_contracts_for(T) if i in have], ["settle"], table="futures_daily")
    parts = [vx]
    if windows is None:
        d_vx = fwdvar.State(vx, T).D_vx
        windows = [] if d_vx is None else fwdvar.expiry_windows(d_vx, which)
    ids = _spx_option_ids(st, windows) if windows else []
    if ids:
        parts.append(st.as_of(T, ids, FWDVAR_OPT_FIELDS, table="options_eod"))
    parts.append(st.as_of(T, [fwdvar.RATE_SHORT, fwdvar.RATE_LONG], ["rate_pct"], table="rates_daily"))
    parts = [p[[c for c in fwdvar.KEEP_COLUMNS if c in p.columns]] for p in parts if len(p)]
    return pd.concat(parts, ignore_index=True) if parts else vx[[c for c in fwdvar.KEEP_COLUMNS if c in vx.columns]]


def offline(name: str, T: object, instrument: str) -> float:
    t = _T(T)
    return float(function(name)(_fetch(name, t, instrument, None), t))


def online(name: str, T: object, instrument: str) -> float:
    t = _T(T)
    lb = pd.Timedelta(seconds=int(registry()[name]["lookback_seconds"]))
    return float(function(name)(_fetch(name, t, instrument, t - lb), t))
