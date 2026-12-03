"""Daily base inputs for the volatility agent, read ONLY through ``Store.as_of`` (CLAUDE.md rule 3).

Each loader makes one (or one-per-series) ``as_of(CUTOFF, ...)`` call and reduces the visible rows to one record per
New-York session date, keeping the latest ``available_ts`` of the rows that fed each record (``avail``). The feature
builder then checks ``avail <= decision_ts(D)`` for every input it uses (``features.check_availability``), so the
vectorised build is point-in-time by construction and by assertion; ``tests/test_volagent_features.py`` adds an
``as_of(T)`` probe on the real store for a few dates.

Availability rules (docs/infra/store.md):

* ``bars_1m`` SPX: bar label + 61 s (REAL/ASSUMED per source) -> the 16:00 bar is visible at 16:01:01 ET.
* ``index_daily`` (VIX family, SKEW): trade date 16:30 ET (ASSUMED); ``SPX.SET``: expiry 10:30 ET.
* ``futures_daily`` Cboe VX: next calendar day 08:00 America/Chicago (ASSUMED); settle null before 2013-05-20.
* ``options_eod``: next UTC day 00:00:01 (86,401 s, ASSUMED); 16:00 ET vendor snapshot (OptionsDX), 2022-H2 rows are
  historicaldata.net (16:15 close record); ``close`` (vendor LAST, stale), ``volume`` (unreliable) and
  ``open_interest`` (absent) are NOT read.
* ``macro_events``: scheduled rows visible 60 days before the release (``event_ts``).

The decision time for session D is the next session's 09:30 ET open (``decision_ts``); every daily input above is
visible before it. Trades are entered at the NEXT session's 16:00 snapshot (payoffs.py).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.data import futures_calendar as fc
from src.data.store import Store
from src.features.realised import session_stats

CUTOFF = pd.Timestamp("2025-06-30T23:59:59Z")       # public cutoff; nothing after it exists for the player
NY = "America/New_York"
START = pd.Timestamp("2009-11-01")                    # 2 months of warm-up before the first 2010 decision
END = pd.Timestamp("2024-01-31")                      # options_eod ends 2023-12-29; one month of settlement tail
INDEX_IDS = ("VIX", "VIX9D", "VIX3M", "VIX6M", "VVIX", "SKEW")
MACRO_IDS = ("MACRO.FOMC", "MACRO.CPI", "MACRO.NFP")
#: chain panel filters (read band only; every rule downstream uses the chain's own underlying_close)
SPX_MAX_DTE, SPX_KS = 75, (0.50, 1.20)               # AM monthlies: P1, P3 and the 30-day surface
SPXW_MAX_DTE, SPXW_KS = 14, (0.88, 1.08)             # PM weeklies: P2 and the 7-day ATM IV
OPT_FIELDS = ["bid", "ask", "strike", "cp_flag", "underlying_close", "delta", "iv"]
SRC_RANK = {"optionsdx.options_eod": 0}               # preferred source on a duplicate (id, date); others rank 1


def store(root: str | None = None) -> Store:
    return Store(root if root is not None else fc._default_root(), cache_mb=1536)


def _ny_date(ev: pd.Series) -> np.ndarray:
    return pd.to_datetime(ev, utc=True).dt.tz_convert(NY).dt.tz_localize(None).dt.normalize().to_numpy()


def _utc_date(ev: pd.Series) -> np.ndarray:
    return pd.to_datetime(ev, utc=True).dt.tz_localize(None).dt.normalize().to_numpy()


def decision_ts(dates: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Decision time of session D = the NEXT session's 09:30 ET open (UTC). The last date gets D + 1 day 09:30."""
    d = pd.DatetimeIndex(dates)
    nxt = np.append(d[1:].to_numpy(), (d[-1] + pd.Timedelta(days=1)).to_datetime64()) if len(d) else d.to_numpy()
    return (pd.DatetimeIndex(nxt) + pd.Timedelta(hours=9, minutes=30)).tz_localize(NY).tz_convert("UTC")


# --------------------------------------------------------------------------------------------- SPX sessions
#: one implementation (src/features/realised.py): RTH open/high/low/close, rv, bv, rs_neg, rs_pos, rq4, n_ret, n_bars,
#: avail per NY session date, from consecutive-minute RTH close log returns (the registry features read the same code)
spx_session_stats = session_stats


def load_spx(st: Store) -> pd.DataFrame:
    """Session stats including half days (n_bars >= 150): the session calendar of the study."""
    b = st.as_of(CUTOFF, "SPX", ["open", "high", "low", "close", "session_phase"], table="bars_1m")
    ev = pd.to_datetime(b["event_time"], utc=True)
    b = b[((ev >= START.tz_localize("UTC")) & (ev < END.tz_localize("UTC"))).to_numpy()]
    out = spx_session_stats(b)
    st._cache.clear()
    return out[out["n_bars"] >= 150]


# --------------------------------------------------------------------------------------------- index closes
def load_index(st: Store) -> pd.DataFrame:
    """Wide daily closes of the VIX family and SKEW by trade date, plus ``avail_<id>`` (latest available_ts)."""
    d = st.as_of(CUTOFF, list(INDEX_IDS), ["close"], table="index_daily")
    d = d.assign(date=_utc_date(d["event_time"]))
    d = d[(d["date"] >= START) & (d["date"] < END)]
    close = d.pivot_table(index="date", columns="instrument_id", values="close", aggfunc="last", observed=True)
    av = d.assign(av=pd.to_datetime(d["available_ts"], utc=True)).groupby(["date", "instrument_id"], observed=True)["av"].max().unstack()
    close.columns = [str(c) for c in close.columns]
    av.columns = [f"avail_{c}" for c in av.columns]
    out = pd.concat([close.astype(float), av], axis=1)
    out.index = pd.DatetimeIndex(out.index, name="date")
    return out


def load_set(st: Store) -> pd.Series:
    """SPX special opening quotation (AM settlement) by expiry date (``index_daily`` SPX.SET close)."""
    d = st.as_of(CUTOFF, "SPX.SET", ["close"], table="index_daily")
    return pd.Series(d["close"].astype(float).to_numpy(), index=pd.DatetimeIndex(_utc_date(d["event_time"])), name="set")


# --------------------------------------------------------------------------------------------- VX term structure
def load_vx(st: Store) -> pd.DataFrame:
    """VX.c.0 / VX.c.1 unadjusted settles by trade date from the Cboe per-contract rows, spliced with the store's
    roll rule (``src.data.futures_calendar.splice`` = the function behind the registered ``vx_term_slope``)."""
    rows = fc.cboe_rows(st, CUTOFF)
    av = rows.assign(date=_utc_date(rows["event_time"]), av=pd.to_datetime(rows["available_ts"], utc=True)).groupby("date")["av"].max()
    c0 = fc.splice(rows, 0, "unadjusted")
    c1 = fc.splice(rows, 1, "unadjusted")
    s0 = pd.Series(c0["settle"].astype(float).to_numpy(), index=pd.DatetimeIndex(_utc_date(c0["event_time"])))
    s1 = pd.Series(c1["settle"].astype(float).to_numpy(), index=pd.DatetimeIndex(_utc_date(c1["event_time"])))
    out = pd.DataFrame({"vx0": s0, "vx1": s1})
    out["avail_vx"] = av.reindex(out.index).to_numpy()
    out.index.name = "date"
    st._cache.clear()
    return out[(out.index >= START) & (out.index < END)]


# --------------------------------------------------------------------------------------------- macro calendar
def load_macro(st: Store) -> pd.DataFrame:
    d = st.as_of(CUTOFF, list(MACRO_IDS), ["event_ts", "scheduled"], table="macro_events")
    return pd.DataFrame({"kind": d["instrument_id"].astype(str).str.replace("MACRO.", "", regex=False).to_numpy(),
                         "event_ts": pd.to_datetime(d["event_ts"], utc=True).to_numpy(),
                         "available_ts": pd.to_datetime(d["available_ts"], utc=True).to_numpy(),
                         "scheduled": d["scheduled"].astype(bool).to_numpy()})


# --------------------------------------------------------------------------------------------- option chains
@dataclass(frozen=True)
class OptId:
    iid: str
    root: str
    exp: pd.Timestamp
    cp: str
    K: float


def parse_option_ids(ids: list[str]) -> list[OptId]:
    """``SPXO.<SPX|SPXW>.<YYYY-MM-DD>.<C|P>.<strike>`` ids (metadata only; ``as_of`` enforces visibility)."""
    out = []
    for i in ids:
        if not i.startswith("SPXO."):
            continue
        p = i.split(".")
        out.append(OptId(i, p[1], pd.Timestamp(p[2]), p[3], float(".".join(p[4:]))))
    return out


def chain_filter(df: pd.DataFrame) -> pd.DataFrame:
    """Pure: keep the read band (root-specific DTE and K / underlying ranges) and dedupe (id, date) preferring
    OptionsDX (16:00 snapshot) over any other source. Input columns: instrument_id, event_time, source + OPT_FIELDS."""
    if df.empty:
        return pd.DataFrame(columns=["date", "root", "exp", "cp", "K", "bid", "ask", "und", "delta", "iv", "src"])
    iid = df["instrument_id"].astype(str)
    parts = iid.str.split(".", n=3, expand=True)
    root = parts[1].to_numpy()
    exp = pd.to_datetime(parts[2]).to_numpy()
    date = _utc_date(df["event_time"])
    K = df["strike"].to_numpy(float)
    und = pd.to_numeric(df["underlying_close"], errors="coerce").to_numpy(float)
    dte = (exp - date).astype("timedelta64[D]").astype(int)
    ks = K / und
    spx = root == "SPX"
    keep = np.where(spx, (dte >= 0) & (dte <= SPX_MAX_DTE) & (ks >= SPX_KS[0]) & (ks <= SPX_KS[1]),
                    (dte >= 0) & (dte <= SPXW_MAX_DTE) & (ks >= SPXW_KS[0]) & (ks <= SPXW_KS[1]))
    src = df["source"].astype(str).map(lambda s: SRC_RANK.get(s, 1)).to_numpy()
    out = pd.DataFrame({"iid": iid.to_numpy(), "date": date, "root": np.where(spx, 0, 1).astype(np.int8), "exp": exp,
                        "cp": (df["cp_flag"].astype(str).to_numpy() == "P").astype(np.int8), "K": K,
                        "bid": pd.to_numeric(df["bid"], errors="coerce").to_numpy(float),
                        "ask": pd.to_numeric(df["ask"], errors="coerce").to_numpy(float), "und": und,
                        "delta": pd.to_numeric(df["delta"], errors="coerce").to_numpy(float),
                        "iv": pd.to_numeric(df["iv"], errors="coerce").to_numpy(float), "src": src.astype(np.int8)})[keep]
    out = out.sort_values(["iid", "date", "src"], kind="stable").drop_duplicates(["iid", "date"], keep="first")
    return out.drop(columns="iid").reset_index(drop=True)


def load_chain(st: Store, progress: bool = False) -> tuple[pd.DataFrame, dict]:
    """The compact chain panel: SPX-root AM monthlies (DTE <= 75, K/S in [0.50, 1.20]) and SPXW PM weeklies
    (DTE <= 14, K/S in [0.88, 1.08]), quote dates in [START, END). One ``as_of`` per (root, expiry month) series."""
    ids = parse_option_ids(st.instruments("options_eod"))
    by_series: dict[str, list[str]] = defaultdict(list)
    lo, hi = START - pd.Timedelta(days=1), END + pd.Timedelta(days=SPX_MAX_DTE + 1)
    for o in ids:
        if lo <= o.exp <= hi:
            by_series[f"{o.root}.{o.exp:%Y-%m}"].append(o.iid)
    frames, stats = [], {"series": 0, "rows_read": 0, "rows_kept": 0, "late_rows": 0, "dup_rows": 0}
    for n, key in enumerate(sorted(by_series)):
        df = st.as_of(CUTOFF, by_series[key], OPT_FIELDS, table="options_eod")
        stats["series"] += 1
        stats["rows_read"] += len(df)
        if df.empty:
            continue
        ev = pd.to_datetime(df["event_time"], utc=True)
        av = pd.to_datetime(df["available_ts"], utc=True)
        # an EOD row of quote date D must not be visible before D + 1 day (UTC) -> it is usable from the next session
        stats["late_rows"] += int(((av - ev.dt.normalize()) < pd.Timedelta(days=1)).sum())
        f = chain_filter(df)
        f = f[(f["date"] >= START) & (f["date"] < END)]
        stats["rows_kept"] += len(f)
        frames.append(f)
        st._cache.clear()
        if progress and n % 50 == 0:
            print(f"  chain {key}: {stats['rows_kept']:,} rows kept", flush=True)
    chain = pd.concat(frames, ignore_index=True).sort_values(["date", "root", "exp", "cp", "K"], kind="stable")
    for c in ("bid", "ask", "delta", "iv"):
        chain[c] = chain[c].astype(np.float32)
    return chain.reset_index(drop=True), stats


def snapshot_id(st: Store) -> str | None:
    snaps = st.snapshots()
    return snaps[-1] if snaps else None
