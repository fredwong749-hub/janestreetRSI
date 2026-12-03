"""Event-driven backtest engine: ``run(strategy, snapshot_id, config, seed) -> Result`` (Rubric B1-B4, B12, B13).

Event ordering (one event = one bar, in order of ``available_ts``; ties by instrument order, then event time):
  1. clock := bar.available_ts
  2. session settlement (variation margin) if the previous bar of the instrument was RTH and this one is not
  3. fills of orders that became eligible, executed against THIS bar (never a bar before it)
  4. mark positions at the bar close, record positions/cash/equity
  5. ``strategy.on_bar(ctx)`` (only for bars whose phase is in ``strategy_phases``); new orders are queued
A dated contract (``VX.F.<expiry>``, ``ES.F.<expiry>``) held into its expiry is cash-settled at the final settlement
price after its last bar on the expiry date (``_expire``; docs/infra/engine.md 'Expiry'): VX at the contract's
expiry-date ``futures_daily`` settle (Cboe SOQ), ES at the SPX SET of that date (``index_daily`` ``SPX.SET``, the
exchange's final settlement price; the contract's own settle is a logged substitute when no SET row is stored);
continuous ``.c.N`` series never expire (they roll, see ``_roll``).
An order submitted at clock ``t`` becomes eligible at the first bar of its instrument with
``event_time >= t + (max(latency_bars, 1) - 1) * bar_seconds`` (latency_bars >= 0; 0 = no extra latency, same
earliest fill as 1): it can never fill on the signal bar,
nor on any bar that opened before the engine could have known the signal. See docs/infra/engine.md.

Data: bars are fetched with ``Store.as_of(T_end, ...)`` and released by ``available_ts``; strategies only see
``Context`` (strategy_api): ``ctx.as_of`` is ``Store.as_of(ctx.now, ...)`` (or the same rows from a
point-in-time window of that same fetch when ``lookback`` is given).

Multi-table books (INFRA-B-000006): every instrument has its own ``table`` / ``bar_seconds`` / ``source`` (config
``instruments`` entries may be dicts; the run-level ``table`` / ``bar_seconds`` are the defaults). All instruments
share ONE merged event clock ordered by ``available_ts``; eligibility, fills, rolls, expiry and settlement are applied
per instrument with that instrument's bar size. A daily-table instrument (``bar_seconds >= 86400``, e.g. ``VX.F.*`` /
``VX.c.0`` from ``futures_daily``) fills at the row's open with ``ts`` = the session open of its trade date and is
settled on the row itself at its ``settle`` (``close`` when null) with ``ts`` = the session settle time of that date
(``docs/infra/engine.md`` 'Multi-table books').

Options (INFRA-B-000007): European cash-settled SPX index options ``SPXO.<SPX|SPXW>.<expiry>.<C|P>.<strike>`` from
``options_daily`` are daily instruments (pv 100): fill at the eligible row's open (cost model half-spread proxy),
settled daily at the row's close (no ``settle`` column), premium booked as cash at the fill (full-notional identity),
cash-settled at expiry at the payoff: SPX (AM) at the ``index_daily`` ``SPX.SET`` close of the expiry date, SPXW (PM)
at the ``index_daily`` ``SPX`` close of the expiry date; a missing value raises ExpiryError (no fallback). An option
whose last row is before its expiry date is settled by a synthetic expiry event at the expiry date's row time
(``docs/infra/engine.md`` 'Options').

Quote fills (INFRA-B-000008): an option declared ``{name, table: options_daily, quotes: options_quotes_marks}`` also
streams its cbbo ``open`` (09:31 ET) / ``close`` (16:15 ET) samples as clock events. Fill opportunities = open samples
+ daily rows of dates without one; an order fills at the first opportunity labelled >= t + (L-1) day: at the quote
(buy ask / sell bid, clip rule, ``quote_source 'cbbo'``) on a quoted date, through the proxy on any other date; a sell
facing bid 0 waits (``no_bid``). A quoted date settles at the close-sample mid (ask/2 with no bid), ``mark_source
'cbbo'``. Without ``quotes`` the run is byte-identical to 1.2.0 (docs/infra/engine.md 'Options: quote fills').
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import functools
import hashlib
import importlib
import io
import json
import logging
import math
import os
import pickle
import re
import time
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq  # judge:allow result output write, not a data read
import yaml

from src.backtest.accounting import Account, point_value, verify_against_fills
from src.backtest.costs import NON_TRADABLE
from src.backtest.fills import Execution, FillModel, OrderState, Reject, instrument_kind
from src.backtest.options import (OPTION_COLUMNS, OPTION_ROOT, SETTLEMENT_SOURCE, OptionIdError, is_option,
                                  parse_option_id, payoff)
from src.backtest.strategy_api import BUY, SELL, Context, Order, strategy_hooks
from src.data.futures_calendar import ES_FUT_PREFIX, SPX_SET_INSTRUMENT, contract_month
from src.data.schema import CONTRACT_COLUMNS
from src.etl.sessions import es_quarterly_expiry

log = logging.getLogger(__name__)

ENGINE_VERSION = "1.3.0"  # 1.3.0: quote fills / marks for SPX options (INFRA-B-000008); 1.2.0: SPX index options (INFRA-B-000007)
REPO = Path(__file__).resolve().parents[2]
BAR_FIELDS = ["open", "high", "low", "close", "volume", "contract_id", "session_phase"]
DAY_NS = 86_400_000_000_000
INSTRUMENT_KEYS = frozenset({"name", "table", "bar_seconds", "source", "session", "quotes"})
QUOTE_SAMPLES = ("open", "close")  # options_quotes_marks.sample: the 09:31 ET and the 16:15 ET cbbo-1m samples
QUOTE_EVENT = 1  # event kind of a quote sample in the clock (0 = a row of the instrument's own table / expiry event)
SESSION_KEYS = frozenset({"tz", "open", "settle"})
# Nominal session times of a DAILY row (fill at the open, settlement at the settle time), by instrument root. They
# place a daily row's fills / settlements inside its trade date; the engine's 1-minute path never uses them.
SESSION_DEFAULTS: dict[str, dict[str, str]] = {
    "VX": {"tz": "America/Chicago", "open": "08:30", "settle": "15:00"},  # CFE VX: RTH open 08:30 CT, daily settlement 15:00 CT
    "ES": {"tz": "America/Chicago", "open": "08:30", "settle": "15:00"},  # CME ES: RTH open 08:30 CT, settlement 15:00 CT (16:00 ET)
    OPTION_ROOT: {"tz": "America/New_York", "open": "09:30", "settle": "16:15"},  # Cboe SPX/SPXW options: 09:30-16:15 ET
    "*": {"tz": "America/New_York", "open": "09:30", "settle": "16:00"},
}

ORDER_FIELDS = frozenset(f.name for f in fields(Order))  # keys accepted by ctx.submit(mapping)

DEFAULTS: dict[str, Any] = {
    "instruments": [],
    "start": None,
    "end": None,
    "table": "bars_1m",
    "costs": {"path": "configs/costs_stub.yaml", "version": None},
    "frictionless": False,
    "fill": {"model": "next_open", "impact": "sqrt_Y1", "on_cap": "reject", "latency_bars": 1, "max_wait_bars": 60},
    "risk": {"max_abs_position": 5, "max_order_qty": 5},
    "initial_cash": 1_000_000.0,
    "strategy_phases": ["rth"],
    "tradable_phases": ["rth"],
    "adv": {"days": 20, "fallback": 1_000_000.0},
    "sigma": {"days": 20, "min_days": 5, "fallback": 0.01},  # daily return vol fed to the cost model (causal)
    "point_value": {},
    "bar_seconds": 60,
    "history_days": 10,
    "allow_unregistered_snapshot": False,
    "check_invariants": True,
}


class ConfigError(ValueError):
    pass


class ExpiryError(RuntimeError):
    """A dated contract expired with a position open and no usable final settlement price (never carried silently)."""


class RollError(RuntimeError):
    """A held roll whose outgoing contract has no tradable print in the run to close against (INFRA-B-000012; never
    carried silently)."""


_DATED = re.compile(r"^(VX|ES)\.F\.(\d{4}-\d{2}-\d{2})$")


def expiry_date(instrument: str) -> dt.date | None:
    """Final settlement date of a dated contract id (``VX.F.<expiry>`` / ``ES.F.<expiry>``), validated against the
    calendar rule (``futures_calendar.vx_expiry`` via ``contract_month``; ``sessions.es_quarterly_expiry``), or of an
    SPX index option ``SPXO.<root>.<expiry>.<C|P>.<strike>`` (parsed; the date is validated against the rows'
    ``expiry_date`` column when the stream is loaded). ``None`` for anything else (continuous series, indices);
    ``ConfigError`` for a dated id whose date is not a settlement date of its root or a malformed option id."""
    if is_option(instrument):
        try:
            return parse_option_id(instrument).expiry
        except OptionIdError as e:
            raise ConfigError(str(e)) from e
    m = _DATED.match(instrument)
    if not m:
        return None
    root, day = m.group(1), dt.date.fromisoformat(m.group(2))
    try:
        ok = contract_month(day) is not None if root == "VX" else es_quarterly_expiry(day.year, day.month) == day
    except ValueError as e:
        raise ConfigError(f"{instrument}: {e}") from e
    if not ok:
        raise ConfigError(f"{instrument}: {day} is not a {root} final settlement date")
    return day


# ----------------------------------------------------------------------------- config
def _merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config(config: dict[str, Any] | str | os.PathLike[str]) -> dict[str, Any]:
    raw = config if isinstance(config, dict) else yaml.safe_load(Path(config).read_text(encoding="utf-8"))
    raw = dict(raw)
    if "latency_bars" in raw:  # top-level alias of fill.latency_bars
        raw["fill"] = {**raw.get("fill", {}), "latency_bars": raw.pop("latency_bars")}
    if "canonical_root" in raw:  # alias of store_root
        raw.setdefault("store_root", raw.pop("canonical_root"))
    unknown = sorted(set(raw) - set(DEFAULTS) - {"store_root"})
    if unknown:
        raise ConfigError(f"unknown config keys {unknown}")
    cfg = _merge(DEFAULTS, raw)
    if not cfg["instruments"] or cfg["start"] is None or cfg["end"] is None:
        raise ConfigError("config needs instruments, start, end")
    if int(cfg["fill"]["latency_bars"]) < 0:
        raise ConfigError("fill.latency_bars must be >= 0")
    if cfg["fill"]["model"] != "next_open":
        raise ConfigError("fill.model must be 'next_open'")
    if int(cfg["bar_seconds"]) <= 0:
        raise ConfigError("bar_seconds must be > 0")
    cfg["instruments"] = [_check_instrument_entry(e) for e in cfg["instruments"]]
    names = instrument_names(cfg)
    if len(set(names)) != len(names):
        raise ConfigError(f"duplicate instruments {sorted({n for n in names if names.count(n) > 1})}")
    for n in names:
        if is_option(n):
            expiry_date(n)  # malformed SPXO id -> ConfigError at load time
    for e in cfg["instruments"]:
        if not isinstance(e, str) and "quotes" in e:
            sp = instrument_spec(cfg, e["name"])
            if not is_option(e["name"]) or not sp["daily"]:
                raise ConfigError(f"{e['name']}: quotes are only supported on a daily SPX index option (SPXO.*, "
                                  "bar_seconds >= 86400)")
    if raw.get("store_root") is not None:
        cfg["store_root"] = raw["store_root"]
    cfg["start"], cfg["end"] = str(pd.Timestamp(cfg["start"]).date()), str(pd.Timestamp(cfg["end"]).date())
    return cfg


def _check_instrument_entry(entry: Any) -> Any:
    """An ``instruments`` entry is a name (``'ES.c.0'``) or a mapping ``{name, table?, bar_seconds?, source?, session?}``
    (``instrument`` is accepted as an alias of ``name``). The entry is kept as written so the config hash of a
    single-table config is unchanged; :func:`instrument_spec` resolves the run-level defaults."""
    if isinstance(entry, str):
        if not entry:
            raise ConfigError("empty instrument name")
        return entry
    if not isinstance(entry, Mapping):
        raise ConfigError(f"instrument entry must be a name or a mapping, got {entry!r}")
    e = dict(entry)
    if "instrument" in e:
        e["name"] = e.pop("instrument")
    unknown = sorted(set(e) - INSTRUMENT_KEYS)
    if unknown or not isinstance(e.get("name"), str) or not e["name"]:
        raise ConfigError(f"instrument entry {entry!r}: needs 'name'; allowed keys {sorted(INSTRUMENT_KEYS)}")
    if "bar_seconds" in e and int(e["bar_seconds"]) <= 0:
        raise ConfigError(f"{e['name']}: bar_seconds must be > 0")
    if "table" in e and not isinstance(e["table"], str):
        raise ConfigError(f"{e['name']}: table must be a string")
    if "quotes" in e and (not isinstance(e["quotes"], str) or not e["quotes"]):
        raise ConfigError(f"{e['name']}: quotes must be a table name (e.g. options_quotes_marks)")
    if "source" in e and not isinstance(e["source"], str):
        raise ConfigError(f"{e['name']}: source must be a string (exact match on the store's source column)")
    if "session" in e:
        s = e["session"]
        if not isinstance(s, Mapping) or set(s) - SESSION_KEYS:
            raise ConfigError(f"{e['name']}: session keys are {sorted(SESSION_KEYS)}")
        for k in ("open", "settle"):
            if k in s:
                _hm(str(s[k]))
    return e["name"] if set(e) == {"name"} else e  # a bare {name: X} is the plain name (same config hash)


def _hm(s: str) -> tuple[int, int]:
    h, m = s.split(":")
    if not (0 <= int(h) < 24 and 0 <= int(m) < 60):
        raise ConfigError(f"bad time {s!r}")
    return int(h), int(m)


def instrument_names(cfg: Mapping[str, Any]) -> list[str]:
    """Instrument names in config order (entries may be names or mappings)."""
    return [e if isinstance(e, str) else str(e["name"]) for e in cfg["instruments"]]


def instrument_spec(cfg: Mapping[str, Any], name: str) -> dict[str, Any]:
    """Resolved per-instrument stream spec: ``table``, ``bar_seconds``, ``bar_ns``, ``source`` (None = every source),
    ``daily`` (``bar_seconds >= 86400``: one row per trade date, settled on the row) and ``session`` (nominal local
    open / settle times of a daily row). Run-level ``table`` / ``bar_seconds`` are the defaults."""
    over: dict[str, Any] = {}
    for e in cfg["instruments"]:
        if not isinstance(e, str) and e["name"] == name:
            over = dict(e)
            break
    else:
        if name not in cfg["instruments"]:
            raise KeyError(f"{name!r} is not an instrument of this run")
    bar_seconds = int(over.get("bar_seconds", cfg["bar_seconds"]))
    root = name.split(".")[0]
    session = {**SESSION_DEFAULTS.get(root, SESSION_DEFAULTS["*"]), **{k: str(v) for k, v in (over.get("session") or {}).items()}}
    out = {"name": name, "table": str(over.get("table", cfg["table"])), "bar_seconds": bar_seconds,
           "bar_ns": bar_seconds * 1_000_000_000, "source": over.get("source"), "daily": bar_seconds >= 86_400,
           "session": session}
    if over.get("quotes"):  # only when declared: the resolved spec of every other instrument is unchanged
        out["quotes"] = str(over["quotes"])
    return out


def _local_ns(day: np.ndarray, hhmm: str, tz: str) -> np.ndarray:
    """UTC ns of local wall-clock ``hhmm`` on each UTC date ``day`` (days since epoch)."""
    if len(day) == 0:
        return np.zeros(0, dtype="int64")
    h, m = _hm(hhmm)
    naive = pd.DatetimeIndex(np.asarray(day, dtype="int64") * DAY_NS) + pd.Timedelta(hours=h, minutes=m)
    return naive.tz_localize(tz, ambiguous="raise", nonexistent="raise").tz_convert("UTC").as_unit("ns").asi8


def _costs_path(cfg: dict[str, Any]) -> Path:
    p = Path(cfg["costs"]["path"])
    return p if p.is_absolute() else REPO / p


def config_hash(cfg: dict[str, Any]) -> str:
    body = {k: v for k, v in cfg.items() if k != "store_root"}
    cp = _costs_path(cfg)
    body["_costs_sha256"] = hashlib.sha256(cp.read_bytes()).hexdigest() if cp.exists() else None
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


def load_cost_model(cfg: dict[str, Any]) -> Any:
    path = _costs_path(cfg)
    if not path.exists():
        raise ConfigError(f"costs file {path} not found")
    kind = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("kind")
    if kind == "stub":
        from src.backtest.costs_stub import CostModel
    else:
        from src.backtest.costs import CostModel  # type: ignore[no-redef]  # INFRA-B-000002
    cm = CostModel.from_yaml(path)
    want = cfg["costs"].get("version")
    have = getattr(cm, "version", None) or (yaml.safe_load(path.read_text()) or {}).get("version")
    if want is not None and str(want) != str(have):
        raise ConfigError(f"costs version {have!r} != config costs.version {want!r}")
    return cm


# ----------------------------------------------------------------------------- result
@dataclass
class Result:
    pnl_daily: pd.Series
    fills: pd.DataFrame
    positions: pd.DataFrame
    cash: pd.Series
    orders: pd.DataFrame
    config_hash: str
    snapshot_id: str
    seed: int
    engine_version: str
    stats: dict[str, Any]
    settlements: pd.DataFrame = field(default_factory=pd.DataFrame)
    timing: dict[str, float] = field(default_factory=dict)
    quote_counts: dict[str, Any] | None = None  # runs with a `quotes` instrument only (= stats['quotes'])

    def digest(self) -> str:
        """sha256 over canonical (uncompressed, metadata-free) parquet bytes of fills then pnl_daily; a run with a
        ``quotes`` instrument also hashes the settlements (ts, instrument, price, kind, mark_source) and the canonical
        JSON of the quote counts (fills by quote_source, settlements by mark_source, spread cost by quote_source).
        A run without quotes hashes exactly what it did before INFRA-B-000008."""
        h = hashlib.sha256()
        frames = [self.fills.reset_index(drop=True), self.pnl_daily.rename("pnl").rename_axis("date").reset_index()]
        if self.quote_counts is not None:
            frames.append(self.settlements[["ts", "instrument", "settle_price", "kind", "mark_source"]].reset_index(drop=True))
        for frame in frames:
            tbl = pa.Table.from_pandas(frame, preserve_index=False).replace_schema_metadata(None)
            buf = io.BytesIO()
            pq.write_table(tbl, buf, compression="NONE", use_dictionary=False, write_statistics=False)  # judge:allow result output write, not a data read
            h.update(hashlib.sha256(buf.getvalue()).digest())
        if self.quote_counts is not None:
            h.update(hashlib.sha256(json.dumps(self.quote_counts, sort_keys=True).encode()).digest())
        return h.hexdigest()

    def write(self, out: str | os.PathLike[str]) -> None:
        d = Path(out)
        d.mkdir(parents=True, exist_ok=True)
        self.fills.to_parquet(d / "fills.parquet", compression="none")  # judge:allow result output write, not a data read
        self.pnl_daily.rename("pnl").to_frame().to_parquet(d / "pnl_daily.parquet", compression="none")  # judge:allow result output write, not a data read
        self.positions.to_parquet(d / "positions.parquet", compression="none")  # judge:allow result output write, not a data read
        self.orders.to_parquet(d / "orders.parquet", compression="none")  # judge:allow result output write, not a data read
        self.settlements.to_parquet(d / "settlements.parquet", compression="none")  # judge:allow result output write, not a data read
        summary = {"digest": self.digest(), "config_hash": self.config_hash, "snapshot_id": self.snapshot_id,
                   "seed": self.seed, "engine_version": self.engine_version, "stats": self.stats, "timing": self.timing}
        (d / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True, default=str) + "\n")


@dataclass
class Checkpoint:
    """Engine state after ``step`` events; resume with ``run(..., resume=ckpt)``."""

    step: int
    config_hash: str
    snapshot_id: str
    seed: int
    state: bytes

    def save(self, path: str | os.PathLike[str]) -> None:
        Path(path).write_bytes(pickle.dumps(self))

    @staticmethod
    def load(path: str | os.PathLike[str]) -> "Checkpoint":
        return pickle.loads(Path(path).read_bytes())  # noqa: S301 - our own checkpoint files


# ----------------------------------------------------------------------------- data
def _ns(col: pd.Series) -> np.ndarray:
    """int64 nanoseconds since epoch of a tz-aware datetime column (the store holds microseconds)."""
    return col.dt.tz_convert("UTC").astype("datetime64[ns, UTC]").astype("int64").to_numpy()


class _Pit:
    """A point-in-time window of one ``Store.as_of(T_end)`` fetch for one (instrument, table)."""

    def __init__(self, frame: pd.DataFrame) -> None:
        self.frame = frame.sort_values(["event_time", "source", "source_seq"], kind="mergesort").reset_index(drop=True)
        self.event_ns = _ns(self.frame["event_time"])
        self.avail_ns = _ns(self.frame["available_ts"])
        # A bitemporal correction of an already-visible row cannot be represented by one end-of-run fetch (as_of(T_end)
        # drops the superseded version). Signature of a correction: knowledge arrives long after its peers, or the
        # source sequence runs backwards in event order. Then every windowed read falls back to the full store path.
        delay = self.avail_ns - self.event_ns
        late = bool(len(delay) and delay.max() > 5 * float(np.median(delay)) + 3_600_000_000_000)
        seq_back = bool(len(self.frame) and not self.frame.groupby("source", sort=False)["source_seq"].apply(
            lambda x: x.is_monotonic_increasing).all())
        self.simple = not (late or seq_back)


class _Run:
    """Mutable run state; everything here is picklable (checkpoint)."""

    def __init__(self, cfg: dict[str, Any], strategy: Any, seed: int, snapshot_id: str) -> None:
        self.cfg = cfg
        self.strategy = strategy
        self.seed = seed
        self.snapshot_id = snapshot_id
        self.step = 0
        self.now = pd.Timestamp(0, tz="UTC")
        names = instrument_names(cfg)
        self.cnt: dict[str, int] = {i: 0 for i in names}
        self.pv = {i: point_value(i, cfg["point_value"]) for i in names}
        self.acct = Account(float(cfg["initial_cash"]), dict(self.pv))
        self.pending: dict[str, list[OrderState]] = {i: [] for i in names}
        self.orders: list[OrderState] = []
        self.next_order_id = 1
        self.fills: list[dict[str, Any]] = []
        self.rec_ts: list[int] = []
        self.rec_inst: list[str] = []
        self.rec_pos: list[int] = []
        self.rec_mark: list[float] = []
        self.rec_cash: list[float] = []
        self.rec_pnl: list[float] = []
        self.last_phase: dict[str, str] = {}
        self.last_rth_close: dict[str, float] = {}
        self.last_rth_ns: dict[str, int] = {}
        self.last_contract: dict[str, int] = {}
        self.last_bar: dict[str, dict[str, Any]] = {}  # last bar seen per instrument (the outgoing print at a roll)
        # last bar per instrument whose phase is tradable (not in costs.NON_TRADABLE), with its contract_id: the close
        # leg of a held roll when the outgoing contract's last print is a settlement print (INFRA-B-000012)
        self.last_tradable: dict[str, tuple[int, dict[str, Any]]] = {}
        self.adv_hist: dict[str, deque[float]] = {i: deque(maxlen=int(cfg["adv"]["days"])) for i in names}
        self.rth_closes: dict[str, deque[float]] = {i: deque(maxlen=int(cfg["sigma"]["days"]) + 1) for i in names}
        self.adv_day: dict[str, int] = {}
        self.adv_vol: dict[str, float] = {}
        self.n_roll_held = 0
        self.n_expiry_settled = 0
        self.expired: set[str] = set()
        self.n_skipped = 0
        self.settle_rows: list[dict[str, Any]] = []
        # (settlement ns, change of the settled pnl = vm_account - fees since the previous settlement of ANY instrument);
        # pnl_daily groups these by the New York date of the settlement ns (several instruments may settle on one date)
        self.settle_eq: list[tuple[int, float]] = []
        self.settled_cum = 0.0  # settled pnl after the last settlement, in processing order
        self.cost_paid = 0.0
        # quote instruments (INFRA-B-000008): fill opportunities processed so far (daily rows of unquoted days + open
        # samples), quote samples seen, no-bid waits
        self.opp_cnt: dict[str, int] = {i: 0 for i in names}
        self.q_seen: dict[str, int] = {i: 0 for i in names}
        self.n_no_bid_waits = 0


def _bars_for(pit: _Pit, start_ns: int) -> pd.DataFrame:
    f = pit.frame
    m = (pit.event_ns >= start_ns) & f["close"].notna().to_numpy() & f["open"].notna().to_numpy()
    return f.loc[m]


# ----------------------------------------------------------------------------- ctx.instruments (INFRA-B-000014)
#: Where the per-snapshot first-visible indexes are cached (``<dir>/<snapshot_id>/<table>.<n_ids>.pkl``); default
#: ``$XDG_CACHE_HOME`` (else ``~/.cache``) ``/quant-vol-rsi/ctx_instruments``. A run on an unregistered snapshot never
#: writes; an unreadable / unwritable cache only costs the rebuild.
CTX_INDEX_DIR_ENV = "HARNESS_CTX_INDEX_DIR"
_CTX_INDEX_FORMAT = 1


class _FirstVisible:
    """Per-(table, id) FIRST VISIBLE instant of one table: ``ids`` sorted, ``first_us[i]`` = the smallest
    ``max(event_time, available_ts, valid_from, knowledge_from)`` over the rows of ``ids[i]`` (the Store's own
    ``visible_from``), in microseconds. ``ctx.instruments`` at ``now`` is ``ids[first_us <= now]`` under a prefix:
    point in time by construction (no row, date or field leaves the engine)."""

    __slots__ = ("ids", "first_us")

    def __init__(self, ids: np.ndarray, first_us: np.ndarray) -> None:
        self.ids = ids  # object ndarray of str, sorted
        self.first_us = first_us  # int64, aligned with ids

    def visible(self, now_us: int, prefix: str | None) -> list[str]:
        lo, hi = 0, len(self.ids)
        if prefix:
            lo = int(np.searchsorted(self.ids, prefix, side="left"))
            hi = int(np.searchsorted(self.ids, prefix + "\U0010ffff", side="right"))
        if lo >= hi:
            return []
        return self.ids[lo:hi][self.first_us[lo:hi] <= now_us].tolist()


def _build_first_visible(store: Any, table: str) -> _FirstVisible:
    """One pass over the table's partitions through the Store's own slice loader (no raw read here): the per-id
    minimum of the Store's ``visible_from`` array. Cost is the table's load (options_eod, 729 k ids / 35 M rows:
    ~25 s, peak RSS ~5.5 GB through the slice cache; bars_1m ~3 s), paid once per table per run and cached per
    registered snapshot (``_ctx_index_path``)."""
    from src.data.schema import SERIES_PARTITIONED

    ids: list[str] = []
    firsts: list[np.ndarray] = []
    if table in SERIES_PARTITIONED:
        for key in store._series_keys(table):
            ss = store._series_slice(table, key)
            if not ss.names:
                continue
            starts = np.fromiter((ss.bounds[n][0] for n in ss.names), dtype=np.int64, count=len(ss.names))
            ids.extend(ss.names)
            firsts.append(np.minimum.reduceat(ss.visible_from_us, starts))
    else:
        for inst in sorted(store._instrument_set(table)):
            sl = store._slice(table, inst)
            if len(sl.visible_from_us):  # a partition with no rows is never listed
                ids.append(inst)
                firsts.append(np.array([sl.visible_from_us.min()], dtype=np.int64))
    arr = np.array(ids, dtype=object)
    first = np.concatenate(firsts).astype(np.int64, copy=False) if firsts else np.empty(0, np.int64)
    order = np.argsort(arr, kind="stable") if len(arr) else np.empty(0, np.int64)
    return _FirstVisible(arr[order], first[order])


def _ctx_index_path(snapshot_id: str | None, table: str, n_ids: int) -> Path | None:
    if snapshot_id is None:
        return None
    base = os.environ.get(CTX_INDEX_DIR_ENV)
    if not base:
        base = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache"),
                            "quant-vol-rsi", "ctx_instruments")
    return Path(base) / snapshot_id / f"{table}.{n_ids}.v{_CTX_INDEX_FORMAT}.pkl"


def _first_visible_index(store: Any, table: str, snapshot_id: str | None) -> _FirstVisible:
    """The table's first-visible index: from the per-snapshot cache when the run's snapshot is registered and the
    table's id count matches the cached one, else built and (for a registered snapshot) written atomically."""
    from src.data.schema import SERIES_PARTITIONED

    n_ids = len(store._instrument_set(table))
    path = _ctx_index_path(snapshot_id, table, n_ids)
    if path is not None:
        try:
            got = pickle.loads(path.read_bytes())  # noqa: S301 - our own cache file
            if isinstance(got, dict) and got.get("format") == _CTX_INDEX_FORMAT and got.get("table") == table:
                return _FirstVisible(np.array(got["ids"], dtype=object), np.asarray(got["first_us"], dtype=np.int64))
        except (OSError, pickle.PickleError, EOFError, KeyError, TypeError, ValueError):
            pass
    t0 = time.perf_counter()
    fv = _build_first_visible(store, table)
    log.info("ctx.instruments index %s: %d ids (%s) in %.1f s", table, len(fv.ids),
             "series" if table in SERIES_PARTITIONED else "instrument", time.perf_counter() - t0)
    if path is not None:
        blob = pickle.dumps({"format": _CTX_INDEX_FORMAT, "table": table, "snapshot_id": snapshot_id,
                             "ids": fv.ids.tolist(), "first_us": fv.first_us.tolist()}, protocol=pickle.HIGHEST_PROTOCOL)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_bytes(blob)
            os.replace(tmp, path)
        except OSError:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
    return fv


def _default_store() -> Any:
    from src.data.store import Store

    root = os.environ.get("EVAL_WS")
    base = Path(root) if root else REPO
    return Store(base / "data" / "canonical")


# ----------------------------------------------------------------------------- the engine
def run(strategy: Any, snapshot_id: str, config: dict[str, Any] | str | os.PathLike[str], seed: int, *,
        store: Any | None = None, stop_after: int | None = None, resume: Checkpoint | None = None) -> Result | Checkpoint:
    """Run ``strategy`` on the snapshot. ``stop_after=k`` stops after k events and returns a :class:`Checkpoint`;
    ``resume=ckpt`` continues from one (the pickled strategy in the checkpoint replaces ``strategy``)."""
    t_wall = time.perf_counter()
    cfg = load_config(config)
    if store is None:
        store = Store_from(cfg.get("store_root"))
    snaps = store.snapshots()
    if snapshot_id not in snaps and not cfg["allow_unregistered_snapshot"]:
        raise ConfigError(f"snapshot {snapshot_id} is not a manifest of this store (known: {snaps[-3:]})")
    chash = config_hash(cfg)
    cost_model = None if cfg["frictionless"] else load_cost_model(cfg)
    fm = FillModel(cost_model, {}, bool(cfg["frictionless"]), cfg["fill"]["impact"], cfg["fill"]["on_cap"])

    insts: list[str] = instrument_names(cfg)
    specs: dict[str, dict[str, Any]] = {i: instrument_spec(cfg, i) for i in insts}
    start = pd.Timestamp(cfg["start"], tz="UTC")
    t_end = pd.Timestamp(cfg["end"], tz="UTC") + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
    hist_start = start - pd.Timedelta(days=int(cfg["history_days"]))
    pits: dict[tuple[str, str], _Pit] = {}

    def pit(inst: str, table: str) -> _Pit:
        key = (inst, table)
        if key not in pits:
            df = store.as_of(t_end, inst, None, table=table)
            df = df[df["event_time"] >= hist_start]
            pits[key] = _Pit(df)
        return pits[key]

    # ---- streams: one per instrument, from its own table / bar size / source (docs/infra/engine.md 'Multi-table books')
    tab = cfg["table"]
    arrays: dict[str, dict[str, Any]] = {}
    for ii, inst in enumerate(insts):
        sp = specs[inst]
        if not pit(inst, sp["table"]).simple:
            raise ConfigError(f"{inst}: late corrections / restated bars in a streamed instrument are not supported")
        b = _bars_for(pit(inst, sp["table"]), start.value)
        b = b[b["event_time"] <= t_end]
        if sp["source"] is not None:
            b = b[b["source"].astype(str) == sp["source"]]
        if b["event_time"].duplicated().any():
            srcs = sorted(b["source"].astype(str).unique().tolist())
            raise ConfigError(f"{inst}: several prints per bar in {sp['table']} (sources {srcs}); pick one with "
                              "instruments[].source")
        ev_ns, av_ns = _ns(b["event_time"]), _ns(b["available_ts"])
        if sp["daily"]:
            day = ev_ns // DAY_NS  # the trade date of a daily row is its UTC date (event_time = date 00:00 UTC)
            open_ns = _local_ns(day, sp["session"]["open"], sp["session"]["tz"])
            end_ns = _local_ns(day, sp["session"]["settle"], sp["session"]["tz"])
        else:
            day = ((_ns(b["event_time"].dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
                        .dt.tz_localize("UTC")) // DAY_NS) if len(b) else np.zeros(0, dtype="int64"))
            open_ns, end_ns = ev_ns, ev_ns + sp["bar_ns"]
        settle = (b["settle"].astype(float) if "settle" in b.columns else pd.Series(np.nan, index=b.index)).tolist()
        if is_option(inst):
            _check_option_rows(inst, b, day)
        # options_daily has no session_phase / contract_id (shared contract): a daily row is one regular session
        # ('rth') and an option is one contract for its whole life (no roll can be detected)
        phase_col = (b["session_phase"].astype(str) if "session_phase" in b.columns
                     else pd.Series("rth" if sp["daily"] else "", index=b.index, dtype=object))
        cid_col = b["contract_id"].fillna(-1).astype("int64") if "contract_id" in b.columns else pd.Series(-1, index=b.index, dtype="int64")
        arrays[inst] = {
            "event_ns": ev_ns, "avail_ns": av_ns, "open_ns": open_ns.tolist(), "end_ns": end_ns.tolist(),
            "open": b["open"].astype(float).tolist(), "high": b["high"].astype(float).tolist(),
            "low": b["low"].astype(float).tolist(), "close": b["close"].astype(float).tolist(), "settle": settle,
            "volume": b["volume"].fillna(0).astype(float).tolist(), "phase": phase_col.tolist(),
            "contract": cid_col.tolist(), "day": day.tolist(),
        }
    # quote samples (INFRA-B-000008, docs/infra/engine.md 'Options: quote fills'): an option declared with
    # `quotes: <table>` also streams its open / close samples; the fill opportunities are merged with its daily rows
    quotes: dict[str, dict[str, Any]] = {}
    for inst in insts:
        if specs[inst].get("quotes"):
            quotes[inst] = _quote_stream(inst, pit(inst, specs[inst]["quotes"]).frame, start.value, t_end.value, arrays[inst])
    # (avail_ns, instrument order in config, event_ns, kind, row): kind 0 = a row of the instrument's own table (or
    # the synthetic expiry event), QUOTE_EVENT = a quote sample (row of quotes[inst]); a run without quotes has kind 0
    # everywhere, so its order is exactly the old (avail_ns, instrument order, event_ns, row) order
    order_rows: list[tuple[int, int, int, int, int]] = []
    for ii, inst in enumerate(insts):
        a = arrays[inst]
        for r in range(len(a["event_ns"])):
            order_rows.append((int(a["avail_ns"][r]), ii, int(a["event_ns"][r]), 0, r))
        q = quotes.get(inst)
        if q is not None:
            for r in range(len(q["event_ns"])):
                order_rows.append((int(q["avail_ns"][r]), ii, int(q["event_ns"][r]), QUOTE_EVENT, r))
    # dated contracts: the row of the last bar on or before the expiry date, when the run covers that date
    expiry_at: dict[str, int] = {}
    end_day = pd.Timestamp(cfg["end"]).value // DAY_NS
    for ii, inst in enumerate(insts):
        exp = expiry_date(inst)
        if exp is not None:
            e_day = pd.Timestamp(exp).value // DAY_NS
            days_i = np.asarray(arrays[inst]["day"], dtype="int64")
            rows_before = np.flatnonzero(days_i <= e_day)
            if e_day <= end_day and len(rows_before):
                last = int(rows_before[-1])
                if is_option(inst) and days_i[last] < e_day:
                    # an option whose last trade is before its expiry date (no row on the expiry date): a synthetic
                    # expiry event (row index -1) at the time the expiry date's row would have been processed, so the
                    # position is carried to the expiry date and settled there, never early (docs 'Options')
                    a = arrays[inst]
                    delay = int(a["avail_ns"][last]) - int(a["event_ns"][last])
                    order_rows.append((e_day * DAY_NS + delay, ii, e_day * DAY_NS, 0, EXPIRY_EVENT))
                    expiry_at[inst] = EXPIRY_EVENT
                else:
                    expiry_at[inst] = last
    order_rows.sort()
    n_steps = len(order_rows)

    final_settle = functools.partial(_final_settle, pit)

    # ---- state
    if resume is not None:
        if (resume.config_hash, resume.snapshot_id, resume.seed) != (chash, snapshot_id, seed):
            raise ConfigError("checkpoint does not match (config_hash, snapshot_id, seed)")
        rs: _Run = pickle.loads(resume.state)  # noqa: S301
    else:
        rs = _Run(cfg, copy.deepcopy(strategy), seed, snapshot_id)
        fm.point_value = rs.pv
        hook = strategy_hooks(rs.strategy)
        if hook:
            hook(seed, {k: v for k, v in cfg.items() if k != "store_root"})
    fm.point_value = rs.pv
    latency = max(int(cfg["fill"]["latency_bars"]), 1)  # 0 = no extra latency: earliest fill is still the first bar opening after the signal is visible
    max_wait = int(cfg["fill"]["max_wait_bars"])
    tradable = frozenset(cfg["tradable_phases"])
    strat_phases = frozenset(cfg["strategy_phases"])
    risk = cfg["risk"]
    acct = rs.acct

    def max_pos(inst: str) -> int:
        m = risk["max_abs_position"]
        return int(m.get(inst, m.get("default", 5))) if isinstance(m, dict) else int(m)

    def pos_pending(inst: str) -> int:
        return sum(s.order.sign * s.remaining for s in rs.pending[inst])

    def adv_sigma(inst: str) -> tuple[float, float]:
        """Causal ADV and daily sigma fed to the cost model for a fill on the current bar. An index option's ADV is its
        own volume history only: no history or ADV 0 gives 0 (the fill model rejects 'no_adv'; no fallback)."""
        hist = rs.adv_hist[inst]
        if is_option(inst):
            adv = float(sum(hist) / len(hist)) if hist else 0.0
        else:
            adv = float(sum(hist) / len(hist)) if hist else float(cfg["adv"]["fallback"])
            adv = adv if adv > 0 else float(cfg["adv"]["fallback"])
        cl = rs.rth_closes[inst]
        if len(cl) > int(cfg["sigma"]["min_days"]):
            sigma = float(np.std(np.diff(np.log(np.asarray(cl))), ddof=1))
        else:
            sigma = float(cfg["sigma"]["fallback"])
        sigma = sigma if sigma > 0 else float(cfg["sigma"]["fallback"])
        return adv, sigma

    adv_sigma_quote = functools.partial(_adv_sigma_quote, rs, cfg)
    q_mult = _quote_mults(quotes, cost_model)

    # ---- context closures
    def c_now() -> pd.Timestamp:
        return rs.now

    def c_position(inst: str) -> int:
        return int(acct.pos.get(inst, 0))

    def c_submit(o: Order | Mapping[str, Any]) -> int:
        if isinstance(o, Mapping):
            extra = set(o) - ORDER_FIELDS
            if extra:
                raise TypeError(f"ctx.submit: unknown order fields {sorted(extra)}")
            o = Order(**dict(o))
        if not isinstance(o, Order):
            raise TypeError("ctx.submit expects an Order or a mapping of Order fields")
        oid = rs.next_order_id
        rs.next_order_id += 1
        st = OrderState(oid, o, rs.now, -1, -1, int(o.qty))
        rs.orders.append(st)
        inst = o.instrument
        reason = ""
        if inst not in rs.cnt:
            reason = "instrument_not_in_run"
        elif instrument_kind(inst) not in ("future", "index_option"):
            reason = f"no_tradable_print:{instrument_kind(inst)}"
        elif inst in rs.expired:
            reason = "contract_expired"
        elif rs.cnt[inst] == 0 and rs.q_seen[inst] == 0:
            reason = "no_bars_yet"
        elif o.qty > int(risk["max_order_qty"]):
            reason = "risk_max_order_qty"
        elif abs(acct.pos.get(inst, 0) + pos_pending(inst) + o.sign * o.qty) > max_pos(inst):
            reason = "risk_max_position"
        if reason:
            st.status, st.reason = "rejected", reason
            return oid
        a = arrays[inst]
        # eligibility is per instrument, in THAT instrument's bars: the first bar of the instrument whose label is at
        # or after now + (L-1) * its bar size (a daily row labelled D 00:00 UTC is eligible for a decision made on D-1)
        thresh = rs.now.value + (latency - 1) * specs[inst]["bar_ns"]
        q = quotes.get(inst)
        if q is None:
            st.submit_idx = rs.cnt[inst] - 1
            st.eligible_idx = int(np.searchsorted(a["event_ns"], thresh, side="left"))
        else:
            # quote instrument: index into its merged fill opportunities (docs 'Options: quote fills'): the first
            # opportunity labelled >= thresh, an open sample strictly after it
            st.submit_idx = rs.opp_cnt[inst] - 1
            k = int(np.searchsorted(q["opp_ns"], thresh, side="left"))
            while k < len(q["opp_ns"]) and q["opp_ns"][k] == thresh and q["opp_kind"][k] == QUOTE_EVENT:
                k += 1
            st.eligible_idx = k
        rs.pending[inst].append(st)
        return oid

    def c_cancel(oid: int) -> bool:
        for lst in rs.pending.values():
            for st in lst:
                if st.order_id == oid and st.status in ("open", "partial"):
                    st.status = "cancelled" if st.filled == 0 else "partial_cancelled"
                    lst.remove(st)
                    return True
        return False

    def c_as_of(instruments: Any, fields: Any, table: str | None, lookback: Any) -> pd.DataFrame:
        now = rs.now
        if lookback is None:
            return store.as_of(now, instruments, fields, table=table)
        lb = pd.Timedelta(lookback)
        if lb > pd.Timedelta(days=int(cfg["history_days"])):
            raise ValueError(f"lookback {lb} exceeds history_days={cfg['history_days']}")
        names = [instruments] if isinstance(instruments, str) else sorted(set(instruments or []))
        flds = [fields] if isinstance(fields, str) else fields
        tb = table or tab
        parts = []
        for inst in names:
            # table=None: the instrument's own streamed table when it is in the run, else the run-level default
            p = pit(inst, table or (specs[inst]["table"] if inst in specs else tab))
            if not p.simple:
                return store.as_of(now, instruments, fields, table=table).pipe(
                    lambda d: d[d["event_time"] >= now - lb].reset_index(drop=True))
            lo = int(np.searchsorted(p.event_ns, (now - lb).value, side="left"))
            hi = int(np.searchsorted(p.event_ns, now.value, side="right"))
            sl = p.frame.iloc[lo:hi]
            sl = sl[p.avail_ns[lo:hi] <= now.value]
            parts.append(sl)
        if not parts:
            return store.as_of(now, [], flds, table=tb)
        cols = list(CONTRACT_COLUMNS) + ([c for c in p.frame.columns if c not in CONTRACT_COLUMNS and c != "supersedes_seq"]
                                         if flds is None else [c for c in flds if c in p.frame.columns])
        return pd.concat(parts, ignore_index=True)[cols]

    # ctx.instruments (INFRA-B-000014): per-table first-visible indexes, built on first use from the Store (never
    # per call), compared with the clock at every call. They live in this closure, not in the checkpointed _Run
    # state: a resumed run rebuilds (or re-reads the per-snapshot cache of) what it needs.
    held_tables: list[str] = []
    indexes: dict[str, _FirstVisible] = {}
    index_snapshot = snapshot_id if snapshot_id in snaps else None

    def c_instruments(table: str, prefix: str | None) -> list[str]:
        if not held_tables:
            held_tables.extend(store.tables())
        if not isinstance(table, str) or table not in held_tables:
            raise ValueError(f"ctx.instruments: the store holds no table {table!r} (held: {held_tables})")
        fv = indexes.get(table)
        if fv is None:
            fv = indexes[table] = _first_visible_index(store, table, index_snapshot)
        return fv.visible(rs.now.value // 1000, prefix)

    ctx = Context(c_now, c_as_of, c_position, c_submit, c_cancel, c_instruments)

    # ---- event loop
    stop = n_steps if stop_after is None else min(int(stop_after), n_steps)
    while rs.step < stop:
        avail_ns, ii, ev_ns, kind, r = order_rows[rs.step]
        inst = insts[ii]
        a = arrays[inst]
        daily = specs[inst]["daily"]
        rs.now = pd.Timestamp(avail_ns, tz="UTC")
        if kind == QUOTE_EVENT:
            _quote_event(rs, fm, inst, quotes[inst], r, ev_ns, avail_ns, adv_sigma_quote, q_mult.get(inst, 1.0), max_wait,
                         ctx, strat_phases)
            rs.step += 1
            continue
        qd = quotes.get(inst)
        if r == EXPIRY_EVENT:  # option with no row on its expiry date: final settlement at the expiry date's row time
            e_day = np.asarray([ev_ns // DAY_NS], dtype="int64")
            end_ns = int(_local_ns(e_day, specs[inst]["session"]["settle"], specs[inst]["session"]["tz"])[0])
            ebar = {"event_time": pd.Timestamp(ev_ns, tz="UTC"), "ts_end_ns": end_ns}
            _expire(rs, inst, ebar, int(rs.last_contract.get(inst, -1)), avail_ns, final_settle)
            rs.step += 1
            continue
        phase = a["phase"][r]
        j = rs.cnt[inst]
        rs.cnt[inst] = j + 1
        # settlement at the end of the RTH session (intraday bars; a daily row is settled on itself, below)
        lp = rs.last_phase.get(inst)
        if lp == "rth" and (phase != "rth" or ev_ns - rs.last_rth_ns[inst] > 12 * 3600 * 1_000_000_000) and inst in rs.last_rth_close:
            _settle(rs, inst)
        # ADV (trailing RTH volume per New York date; causal: a day enters ADV after it is over)
        if phase == "rth":
            d = a["day"][r]
            if rs.adv_day.get(inst) != d:
                if inst in rs.adv_day:
                    rs.adv_hist[inst].append(rs.adv_vol[inst])
                    rs.rth_closes[inst].append(rs.last_rth_close[inst])
                rs.adv_day[inst], rs.adv_vol[inst] = d, 0.0
            rs.adv_vol[inst] += a["volume"][r]
        bar = {"open": a["open"][r], "high": a["high"][r], "low": a["low"][r], "close": a["close"][r],
               "volume": a["volume"][r], "session_phase": phase, "event_time": pd.Timestamp(ev_ns, tz="UTC"),
               "ts_open_ns": a["open_ns"][r], "ts_end_ns": a["end_ns"][r], "daily": daily}
        if daily:  # a daily row is quoted at its session open (fills happen there); intraday bars at their label
            bar["ts"] = pd.Timestamp(a["open_ns"][r], tz="UTC")
        # held roll of a continuous series (contract_id changes with a position open): close the outgoing contract at
        # its last print, reopen the same signed quantity in the incoming one at its first print (see _roll)
        cid = a["contract"][r]
        if inst in rs.last_contract and cid != rs.last_contract[inst] and acct.pos.get(inst, 0) != 0:
            rs.n_roll_held += 1
            _roll(rs, fm, inst, rs.last_bar[inst], rs.last_contract[inst], bar, cid, *adv_sigma(inst))
        rs.last_contract[inst] = cid
        rs.last_bar[inst] = bar
        if phase not in NON_TRADABLE:
            rs.last_tradable[inst] = (cid, bar)
        # fills (a quote instrument: only when this row is a fill opportunity, i.e. its date has no open sample; the
        # order indices are then opportunity indices)
        pend = rs.pending[inst]
        jj = j
        if qd is not None:
            jj = qd["row_opp"][r]
            if jj >= 0:
                rs.opp_cnt[inst] = jj + 1
        if pend and jj >= 0:
            adv, sigma = adv_sigma(inst)
            no_print = is_option(inst) and not a["volume"][r] > 0  # a zero-volume option row carries no trade
            for st in list(pend):
                if jj < st.eligible_idx:
                    continue
                if phase not in tradable or no_print:
                    if jj - st.eligible_idx >= max_wait:
                        st.status, st.reason = "expired", "no_tradable_bar_within_max_wait"
                        pend.remove(st)
                    continue
                res = fm.execute(st, bar, adv, sigma)
                st.n_eligible_seen += 1
                if isinstance(res, Reject):
                    st.status, st.reason = "rejected", res.reason
                    pend.remove(st)
                elif isinstance(res, Execution):
                    _apply(rs, st, res, bar, cid)
                    if st.remaining == 0:
                        st.status = "filled"
                        pend.remove(st)
                    else:
                        st.status = "partial"
                if st in pend and st.order.type == "limit" and st.n_eligible_seen >= st.order.ttl_bars:
                    st.status = "expired" if st.filled == 0 else "partial_expired"
                    pend.remove(st)
        # mark & record
        is_expiry_row = expiry_at.get(inst) == r
        mark = a["close"][r]
        if daily and not is_expiry_row and qd is not None and a["day"][r] in qd["settle_days"]:
            # quote instrument, date settled by its 16:15 ET close sample (already processed): no second settlement;
            # the position stays marked at the close-sample mid; the trade close feeds sigma as on any other row
            mark = float(acct.mark.get(inst, a["close"][r]))
            rs.last_rth_close[inst] = float(a["close"][r])
            rs.last_rth_ns[inst] = int(a["event_ns"][r])
            rs.last_phase[inst] = "settled"
        elif daily and not is_expiry_row:
            # a daily row is one whole session: settle it on its own settlement price (``settle``, else the close) at
            # the session settle time of its trade date, and carry the position at that mark. The expiry row is
            # settled by the final settlement instead (no daily settlement after the final one).
            mark = _settle_daily(rs, inst, a, r)
        else:
            acct.set_mark(inst, mark)
            if phase == "rth":
                rs.last_rth_close[inst] = mark
                rs.last_rth_ns[inst] = ev_ns
            rs.last_phase[inst] = phase
        rs.rec_ts.append(avail_ns)
        rs.rec_inst.append(inst)
        rs.rec_pos.append(acct.pos.get(inst, 0))
        rs.rec_mark.append(mark)
        rs.rec_cash.append(acct.cash)
        rs.rec_pnl.append(acct.pnl_total())
        if phase in strat_phases:
            rs.strategy.on_bar(ctx)
        if is_expiry_row:  # last bar of a dated contract on its expiry date: final cash settlement
            _expire(rs, inst, bar, cid, avail_ns, final_settle)
        rs.step += 1

    if rs.step < n_steps:
        return Checkpoint(rs.step, chash, snapshot_id, seed, pickle.dumps(rs))

    # ---- finish: settle open RTH sessions, build the Result
    for inst in insts:
        if rs.last_phase.get(inst) == "rth" and inst in rs.last_rth_close:
            _settle(rs, inst)
    return _result(rs, cfg, chash, fm, time.perf_counter() - t_wall)


EXPIRY_EVENT = -1  # row index of a synthetic option expiry event in the clock (no row on the expiry date)


def _values_on(frame: pd.DataFrame, column: str, day: dt.date) -> list[float]:
    """Distinct non-null values of ``column`` on the UTC date ``day`` (daily rows: event_time = date 00:00 UTC)."""
    if column not in frame.columns or not len(frame):
        return []
    on_day = frame["event_time"].dt.tz_convert("UTC").dt.normalize() == pd.Timestamp(day, tz="UTC")
    return sorted(set(frame.loc[on_day, column].dropna().astype(float).tolist()))


def _final_settle(pit: Any, inst: str) -> float:
    """Final settlement price of a dated contract on its expiry date (docs/infra/engine.md 'Expiry'). VX: the
    ``futures_daily`` ``settle`` of the contract on that date (Cboe: the VIX SOQ). ES: the SPX special opening
    quotation = the ``index_daily`` ``close`` of ``SPX.SET`` on that date (the exchange's final settlement price);
    when the store has no SET row for that date the contract's own expiry-date ``futures_daily`` ``settle`` is
    the documented substitute and a warning is logged. Raises ExpiryError if the price is missing, null or
    ambiguous (several distinct values on the date). ``pit(inst, table)`` is the run's point-in-time reader."""
    exp = expiry_date(inst)
    if is_option(inst):
        oid = parse_option_id(inst)
        src_inst, src_field = SETTLEMENT_SOURCE[oid.root]
        vals = _values_on(pit(src_inst, "index_daily").frame, src_field, exp)
        if len(vals) != 1 or not vals[0] > 0:
            raise ExpiryError(f"{inst}: no usable final settlement value on {exp} ({oid.root}: index_daily "
                              f"{src_inst} {src_field}, found {vals}); options have no fallback and the position "
                              "cannot be carried past expiry")
        return payoff(oid, vals[0])
    if inst.startswith(ES_FUT_PREFIX):
        soq = _values_on(pit(SPX_SET_INSTRUMENT, "index_daily").frame, "close", exp)
        if len(soq) == 1 and soq[0] > 0:
            return soq[0]
        if len(soq) > 1:
            raise ExpiryError(f"{inst}: ambiguous SPX SET on {exp} in index_daily ({soq}); "
                              "the position cannot be carried past expiry")
        log.warning("%s: no SPX.SET value on %s in index_daily; falling back to the contract's own expiry-date "
                    "futures_daily settle (documented substitute, docs/infra/engine.md 'Expiry')", inst, exp)
    vals = _values_on(pit(inst, "futures_daily").frame, "settle", exp)
    if len(vals) != 1 or not vals[0] > 0:
        raise ExpiryError(f"{inst}: no usable final settlement price on {exp} in futures_daily (found {vals}); "
                          "the position cannot be carried past expiry")
    return vals[0]


def _adv_sigma_quote(rs: _Run, cfg: Mapping[str, Any], inst: str, day: int) -> tuple[float, float]:
    """ADV / sigma for a quote fill on New York date ``day``: the same rule as a daily-row fill (mean volume of the
    last ``adv.days`` daily rows dated before the fill date, sigma from their closes), so the row of the previous
    date, already processed but not yet pushed into the history (that happens when the next row arrives), counts."""
    hist, cl = list(rs.adv_hist[inst]), list(rs.rth_closes[inst])
    if inst in rs.adv_day and rs.adv_day[inst] < day:
        hist = (hist + [rs.adv_vol[inst]])[-int(cfg["adv"]["days"]):]
        cl = (cl + [rs.last_rth_close[inst]])[-(int(cfg["sigma"]["days"]) + 1):]
    adv = float(sum(hist) / len(hist)) if hist else 0.0
    if len(cl) > int(cfg["sigma"]["min_days"]):
        sigma = float(np.std(np.diff(np.log(np.asarray(cl))), ddof=1))
    else:
        sigma = float(cfg["sigma"]["fallback"])
    sigma = sigma if sigma > 0 else float(cfg["sigma"]["fallback"])
    return adv, sigma


def _quote_mults(quotes: Mapping[str, Any], cost_model: Any) -> dict[str, float]:
    """quote_half_spread_mult per quote instrument (costs-1.2.0+; none in a frictionless run)."""
    q_mult: dict[str, float] = {}
    for inst in quotes:
        if cost_model is not None:
            try:
                q_mult[inst] = float(cost_model.quote_half_spread_mult(inst))
            except (KeyError, AttributeError) as e:
                raise ConfigError(f"{inst}: quotes need a cost model with quote_half_spread_mult (costs-1.2.0+): {e}") from e
    return q_mult


def _check_option_rows(inst: str, b: pd.DataFrame, day: np.ndarray) -> None:
    """At first sight of an option stream: every row's option columns must agree with the id (``option_root``,
    ``expiry_date``, ``cp_flag``, ``strike``) and ``days_to_expiry`` with expiry - row date. Mismatch -> ConfigError
    (the id is the contract; a row of another contract under this id is a data error the run must not absorb)."""
    if not len(b):
        return
    oid = parse_option_id(inst)
    missing = [c for c in OPTION_COLUMNS if c not in b.columns]
    if missing:
        raise ConfigError(f"{inst}: option rows lack columns {missing} (options_daily contract)")
    exp = pd.to_datetime(b["expiry_date"].astype(object).map(str), errors="coerce").dt.date
    bad: list[str] = []
    if (exp != oid.expiry).any():
        bad.append(f"expiry_date {sorted({str(x) for x in exp[exp != oid.expiry]})} != {oid.expiry} of the id")
    if (b["option_root"].astype(str) != oid.root).any():
        bad.append(f"option_root != {oid.root}")
    if (b["cp_flag"].astype(str) != oid.cp).any():
        bad.append(f"cp_flag != {oid.cp}")
    if (b["strike"].astype(float) != oid.strike).any():
        bad.append(f"strike != {oid.strike}")
    dte = (pd.Timestamp(oid.expiry).value // DAY_NS) - np.asarray(day, dtype="int64")
    if (b["days_to_expiry"].astype("Int64").to_numpy(dtype="int64", na_value=-10**9) != dte).any():
        bad.append("days_to_expiry != expiry_date - row date")
    if bad:
        raise ConfigError(f"{inst}: options_daily rows disagree with the instrument id: " + "; ".join(bad))


def _ny_day(ev_ns: np.ndarray) -> np.ndarray:
    """New York trade date (days since epoch) of UTC ns instants."""
    if len(ev_ns) == 0:
        return np.zeros(0, dtype="int64")
    loc = pd.DatetimeIndex(pd.to_datetime(np.asarray(ev_ns, dtype="int64"), utc=True)).tz_convert("America/New_York")
    return np.asarray(loc.tz_localize(None).normalize().as_unit("ns").asi8 // DAY_NS, dtype="int64")


def _quote_stream(inst: str, frame: pd.DataFrame, start_ns: int, end_ns: int, a: dict[str, Any]) -> dict[str, Any]:
    """The quote samples of option ``inst`` (``options_quotes_marks`` rows: ``sample`` open / close, ``bid``, ``ask``,
    option columns as ``options_daily``) streamed with its daily rows ``a`` (docs/infra/engine.md 'Options: quote
    fills'), and the merged FILL OPPORTUNITIES of the instrument:

    * an ``open`` sample (09:31 ET) of a date is the fill opportunity of that date; the daily row of such a date is
      not an opportunity (the quote replaces the trade-print proxy);
    * the daily row of a date with no open sample is an opportunity (proxy fill at its open, as before);
    * samples dated on / after an AM-settled (SPX root) option's expiry date (trading ended the business day before;
      the SET settles it) and after a PM-settled option's expiry date are ignored: no fill, no mark;
    * a ``close`` sample (16:15 ET) dated before the expiry date is that date's daily settlement (mid, ask/2 when
      bid = 0); the daily row of that date then does not settle. The expiry date belongs to the final settlement.

    Opportunities are ordered by event time (open sample: its minute; daily row: its 00:00 UTC label) and that order
    must equal the processing (available_ts) order, else ConfigError."""
    oid = parse_option_id(inst)
    f = frame[(_ns(frame["event_time"]) >= start_ns) & (_ns(frame["event_time"]) <= end_ns)] if len(frame) else frame
    if len(f):
        missing = [c for c in ("sample", "bid", "ask") if c not in f.columns]
        if missing:
            raise ConfigError(f"{inst}: quote rows lack columns {missing} (options_quotes_marks contract)")
    ev = _ns(f["event_time"]) if len(f) else np.zeros(0, dtype="int64")
    av = _ns(f["available_ts"]) if len(f) else np.zeros(0, dtype="int64")
    day = _ny_day(ev)
    if len(f):
        _check_option_rows(inst, f, day)
    sample = f["sample"].astype(str).tolist() if len(f) else []
    bid = f["bid"].astype(float).to_numpy() if len(f) else np.zeros(0)
    ask = f["ask"].astype(float).to_numpy() if len(f) else np.zeros(0)
    bad = sorted({x for x in sample if x not in QUOTE_SAMPLES})
    if bad:
        raise ConfigError(f"{inst}: unknown quote sample values {bad} (expected {list(QUOTE_SAMPLES)})")
    ok = np.isfinite(bid) & np.isfinite(ask) & (bid >= 0) & (ask > 0) & (bid <= ask)
    if not ok.all():
        i = int(np.flatnonzero(~ok)[0])
        raise ConfigError(f"{inst}: quote row {sample[i]} {pd.Timestamp(int(ev[i]), tz='UTC')} bid {bid[i]} ask {ask[i]} "
                          "violates the contract (ask > 0, 0 <= bid <= ask; quarantined rows never reach the table)")
    keys = list(zip(day.tolist(), sample))
    if len(set(keys)) != len(keys):
        raise ConfigError(f"{inst}: several quote rows for one (date, sample) (several sources?)")
    e_day = pd.Timestamp(oid.expiry).value // DAY_NS
    ignored = [(d >= e_day) if oid.am_settled else (d > e_day) for d in day.tolist()]
    open_days = {d for d, smp, ig in zip(day.tolist(), sample, ignored) if smp == "open" and not ig}
    settle_days = {d for d, smp, ig in zip(day.tolist(), sample, ignored) if smp == "close" and not ig and d < e_day}
    # merged fill opportunities: (event_ns, kind, row)
    opps: list[tuple[int, int, int, int]] = []  # (event_ns, kind, row, avail_ns)
    row_opp = [-1] * len(a["event_ns"])
    q_opp = [-1] * len(ev)
    for r, d in enumerate(a["day"]):
        if d not in open_days:
            opps.append((int(a["event_ns"][r]), 0, r, int(a["avail_ns"][r])))
    for r in range(len(ev)):
        if sample[r] == "open" and not ignored[r]:
            opps.append((int(ev[r]), QUOTE_EVENT, r, int(av[r])))
    opps.sort()
    for k, (_, kind, r, _) in enumerate(opps):
        if kind == QUOTE_EVENT:
            q_opp[r] = k
        else:
            row_opp[r] = k
    opp_av = [o[3] for o in opps]
    if any(x > y for x, y in zip(opp_av, opp_av[1:])):
        raise ConfigError(f"{inst}: quote samples and daily rows are not processed in event order (available_ts "
                          "delays); the merged fill-opportunity rule needs them to be")
    return {"event_ns": ev, "avail_ns": av, "day": day.tolist(), "sample": sample, "bid": bid.tolist(),
            "ask": ask.tolist(), "ignored": ignored, "open_days": open_days, "settle_days": settle_days,
            "row_opp": row_opp, "q_opp": q_opp, "opp_ns": np.asarray([o[0] for o in opps], dtype="int64"),
            "opp_kind": [o[1] for o in opps], "e_day": int(e_day)}


def Store_from(root: Any) -> Any:
    from src.data.store import Store

    if not root:
        return _default_store()
    # A store_root/canonical_root override moves where DATA is read from. Snapshot ids are resolved against the
    # override's own sibling snapshots/ dir when it has manifests, else against the workspace registry (so a copied
    # canonical dir, e.g. a perturbation test, still runs under the registered snapshot id).
    own = Path(root).expanduser().resolve().parent / "snapshots"
    if own.is_dir() and any(n.endswith(".json") for n in os.listdir(own)):
        return Store(root)
    ws = os.environ.get("EVAL_WS")
    return Store(root, snapshots_dir=(Path(ws) if ws else REPO) / "data" / "snapshots")


def _settled(rs: _Run, ts_ns: int) -> None:
    """Record a settlement instant: the change of the settled pnl (vm_account - fees) since the previous one."""
    cum = rs.acct.vm_account - rs.acct.fees
    rs.settle_eq.append((int(ts_ns), cum - rs.settled_cum))
    rs.settled_cum = cum


def _settle(rs: _Run, inst: str) -> None:
    """Daily settlement of an intraday-bar instrument at its last RTH close (settlement proxy)."""
    px = rs.last_rth_close[inst]
    vm = rs.acct.settle(inst, px)
    rs.settle_rows.append({"ts": pd.Timestamp(rs.last_rth_ns[inst], tz="UTC"), "instrument": inst, "settle_price": px,
                           "variation_margin": vm, "position": rs.acct.pos.get(inst, 0), "kind": "daily",
                           "mark_source": "bar"})
    _settled(rs, rs.last_rth_ns[inst])
    rs.last_phase[inst] = "settled"


def _settle_daily(rs: _Run, inst: str, a: dict[str, Any], r: int) -> float:
    """Daily settlement of a daily-table instrument on row ``r`` itself: price = the row's ``settle`` when present
    (Cboe VX: the exchange settlement value), else its ``close``; ``ts`` = the session settle time of the row's trade
    date. The position is carried (marked) at that price. Returns the settlement price."""
    s = a["settle"][r]
    px = float(s) if s == s and s is not None and s > 0 else float(a["close"][r])
    rs.acct.set_mark(inst, px)
    vm = rs.acct.settle(inst, px)
    ts_ns = int(a["end_ns"][r])
    rs.settle_rows.append({"ts": pd.Timestamp(ts_ns, tz="UTC"), "instrument": inst, "settle_price": px,
                           "variation_margin": vm, "position": rs.acct.pos.get(inst, 0), "kind": "daily",
                           "mark_source": "trade_close" if is_option(inst) else "bar"})
    _settled(rs, ts_ns)
    rs.last_rth_close[inst] = px  # the settlement price is the day's reference close (sigma, next-day ADV bookkeeping)
    rs.last_rth_ns[inst] = int(a["event_ns"][r])
    rs.last_phase[inst] = "settled"
    return px


def _quote_event(rs: _Run, fm: FillModel, inst: str, q: dict[str, Any], r: int, ev_ns: int, avail_ns: int,
                 adv_sigma_quote: Any, mult: float, max_wait: int, ctx: Context, strat_phases: frozenset[str]) -> None:
    """One quote sample of a quote instrument (docs/infra/engine.md 'Options: quote fills'), in this order:
    1. ``open`` sample that is a fill opportunity: eligible pending orders fill at the quote (buy at the ask, sell at
       the bid, ``FillModel.quote_fill``); a sell facing bid 0 is not fillable (``no_bid``) and waits like a
       non-tradable bar (expires ``no_bid_within_max_wait`` after ``max_wait_bars`` opportunities);
    2. ``close`` sample dated before the expiry date: daily settlement at the mid (ask/2 when bid = 0, ASSUMED),
       ``ts`` = the sample time, ``mark_source 'cbbo'``;
    3. a positions row; 4. ``strategy.on_bar`` (phase ``rth``).
    Samples the stream ignores (on / after an AM option's expiry date) and samples of an expired contract do steps 3-4
    only."""
    acct = rs.acct
    rs.q_seen[inst] += 1
    bid, ask, smp, day = float(q["bid"][r]), float(q["ask"][r]), q["sample"][r], int(q["day"][r])
    live = not q["ignored"][r] and inst not in rs.expired
    k = q["q_opp"][r]
    if live and smp == "open" and k >= 0:
        rs.opp_cnt[inst] = k + 1
        pend = rs.pending[inst]
        if pend:
            adv, sigma = adv_sigma_quote(inst, day)
            quote = {"bid": bid, "ask": ask, "ts": pd.Timestamp(ev_ns, tz="UTC"), "ts_open_ns": ev_ns,
                     "event_time": pd.Timestamp(ev_ns, tz="UTC"), "session_phase": "rth"}
            for st in list(pend):
                if k < st.eligible_idx:
                    continue
                if st.order.sign < 0 and not bid > 0:  # no bid: a sell cannot trade at this sample
                    rs.n_no_bid_waits += 1
                    st.reason = "no_bid"
                    if k - st.eligible_idx >= max_wait:
                        st.status, st.reason = "expired", "no_bid_within_max_wait"
                        pend.remove(st)
                    continue
                res = fm.quote_fill(st, quote, adv, sigma, mult)
                st.n_eligible_seen += 1
                if isinstance(res, Reject):
                    st.status, st.reason = "rejected", res.reason
                    pend.remove(st)
                elif isinstance(res, Execution):
                    st.reason = ""
                    _apply(rs, st, res, quote, int(rs.last_contract.get(inst, -1)), "cbbo")
                    if st.remaining == 0:
                        st.status = "filled"
                        pend.remove(st)
                    else:
                        st.status = "partial"
                if st in pend and st.order.type == "limit" and st.n_eligible_seen >= st.order.ttl_bars:
                    st.status = "expired" if st.filled == 0 else "partial_expired"
                    pend.remove(st)
    if live and smp == "close" and day in q["settle_days"]:
        px = (bid + ask) / 2.0 if bid > 0 else ask / 2.0
        acct.set_mark(inst, px)
        vm = acct.settle(inst, px)
        rs.settle_rows.append({"ts": pd.Timestamp(ev_ns, tz="UTC"), "instrument": inst, "settle_price": px,
                               "variation_margin": vm, "position": acct.pos.get(inst, 0), "kind": "daily",
                               "mark_source": "cbbo"})
        _settled(rs, ev_ns)
        rs.last_phase[inst] = "settled"
    rs.rec_ts.append(avail_ns)
    rs.rec_inst.append(inst)
    rs.rec_pos.append(acct.pos.get(inst, 0))
    rs.rec_mark.append(float(acct.mark.get(inst, (bid + ask) / 2.0)))
    rs.rec_cash.append(acct.cash)
    rs.rec_pnl.append(acct.pnl_total())
    if "rth" in strat_phases:
        rs.strategy.on_bar(ctx)


def _apply(rs: _Run, st: OrderState, ex: Execution, bar: dict[str, Any], cid: int, quote_source: str | None = None) -> None:
    o = st.order
    ts = pd.Timestamp(bar["ts_open_ns"], tz="UTC")  # execution time = the bar's open (session open of a daily row) / the quote sample
    qs = quote_source or ("proxy" if is_option(o.instrument) else "bar")
    _book(rs, o.instrument, o.side, ex, ts, st.submit_ts, cid, st.order_id, o.tag, qs)
    st.remaining -= ex.qty
    st.filled += ex.qty
    if st.first_fill_ts is None:
        st.first_fill_ts = ts


def _book(rs: _Run, inst: str, side: str, ex: Execution, ts: Any, signal_ts: Any, cid: int, order_id: int, tag: str,
          quote_source: str = "bar") -> None:
    """Book an execution into the account and the fills log."""
    rs.acct.apply_fill(inst, 1 if side == BUY else -1, ex.qty, ex.price, ex.fees + ex.cash_cost)
    rs.cost_paid += ex.half_spread + ex.impact + ex.fees
    rs.fills.append({
        "order_id": order_id, "ts": ts, "order_ts": signal_ts, "signal_ts": signal_ts, "instrument": inst, "side": side,
        "qty": ex.qty, "price": ex.price, "liquidity": ex.liquidity, "half_spread": ex.half_spread, "impact": ex.impact,
        "impact_sqrt_Y1": ex.impact_sqrt_Y1, "impact_sqrt_Y05": ex.impact_sqrt_Y05, "impact_almgren": ex.impact_almgren,
        "fees": ex.fees, "cost_as_cash": ex.cash_cost, "total_expensive": ex.total_expensive, "contract_id": cid, "tag": tag,
        "quote_source": quote_source,  # 'cbbo' | 'proxy' (option order fills) | 'expiry' | 'bar' (futures, rolls)
    })


def _roll(rs: _Run, fm: FillModel, inst: str, old: dict[str, Any], old_cid: int, new: dict[str, Any], new_cid: int,
          adv: float, sigma: float) -> None:
    """Held roll of a continuous series (docs/infra/engine.md, 'Rolls'): close the outgoing contract at its last print
    (close of its last bar, fill ts = that bar's end) and reopen the same signed quantity in the incoming contract at
    its first print (open of its first bar). Both legs go through the fill model like market fills (costs, fill in
    the bar's range, remainder as cash; zero only when frictionless) and are logged with order_id 0, liquidity 'roll',
    tag 'roll', signal_ts = the outgoing bar's label. The calendar spread between the two prints never enters PnL.
    A leg larger than the participation cap is booked in cap-sized fills at the same print (like ``on_cap: split``).
    Daily rows: the close leg is at the outgoing row's close with ``ts`` = its session settle time (quoted in the
    settle bucket), the open leg at the incoming row's open with ``ts`` = its session open time.

    Non-tradable last print (INFRA-B-000012): when the outgoing contract's last print has a ``session_phase`` in
    ``costs.NON_TRADABLE`` (a settlement print: ES.c.0 holds the expiring contract's 08:30 CT SOQ print on
    2018-06-15 and 2023-06-16, phase 'closed'), the close leg is priced and costed against the outgoing contract's
    last TRADABLE print instead (same contract_id), fill ``ts`` = the last second INSIDE that bar (its end - 1 s, so
    ``ts.floor('min')`` is the bar the leg is priced in and not the settlement print's label), ``signal_ts =
    order_ts`` = that bar's label (so ``ts > order_ts`` still holds); the settlement print stays a mark only. No
    tradable print of the outgoing contract in the run raises ``RollError``."""
    p = int(rs.acct.pos[inst])
    sgn = 1 if p > 0 else -1
    close_ts_ns = int(old["ts_end_ns"])
    if old["session_phase"] in NON_TRADABLE:
        lt = rs.last_tradable.get(inst)
        if lt is None or lt[0] != old_cid:
            raise RollError(f"{inst}: held roll out of contract {old_cid} at {old['event_time']} (session phase "
                            f"{old['session_phase']!r}) with no tradable print of that contract in the run")
        old = lt[1]
        close_ts_ns = int(old["ts_end_ns"]) - 1_000_000_000
    sig_ts = old["event_time"]
    cap = math.floor(fm.cap * adv) if math.isfinite(fm.cap) else abs(p)
    old_q = {**old, "ts": pd.Timestamp(old["ts_end_ns"], tz="UTC")} if old["daily"] else old
    legs = ((-sgn, old["close"], old_q, pd.Timestamp(close_ts_ns, tz="UTC"), old_cid),
            (sgn, new["open"], new, pd.Timestamp(new["ts_open_ns"], tz="UTC"), new_cid))
    for side_sign, ref, bar, ts, cid in legs:
        o = Order(inst, BUY if side_sign > 0 else SELL, abs(p), tag="roll")
        left = abs(p)
        while left > 0:
            q = min(left, cap) if cap >= 1 else left
            _book(rs, inst, o.side, fm.roll(o, q, ref, bar, adv, sigma), ts, sig_ts, cid, 0, "roll")
            left -= q


def _expire(rs: _Run, inst: str, bar: dict[str, Any], cid: int, avail_ns: int, final_settle: Any) -> None:
    """Final settlement of a dated contract (docs/infra/engine.md, 'Expiry'), after its last bar on the expiry date:
    pending orders expire (``contract_expired``), later orders are rejected, and an open position is cash-settled at
    the final settlement price by one settlement fill (order_id 0, liquidity/tag 'expiry', no cost: no expiry fee is
    configured today) with ``ts`` = the end of that bar and ``signal_ts = order_ts`` = its label. The fill realises the
    variation margin into ``vm_account`` (so into that date's ``pnl_daily``), a ``settlements`` row of kind 'expiry' is
    written and the position is 0. No usable settle price with a position open raises ``ExpiryError``."""
    for st in rs.pending[inst]:
        st.status, st.reason = "expired", "contract_expired"
    rs.pending[inst].clear()
    rs.expired.add(inst)
    rs.last_phase[inst] = "expired"  # no daily settlement after the final one
    p = int(rs.acct.pos.get(inst, 0))
    if p == 0:
        return
    px = float(final_settle(inst))
    ts = pd.Timestamp(bar["ts_end_ns"], tz="UTC")  # end of the last bar (session settle time of a daily row)
    vm = p * (px - rs.acct.lot_ref[inst]) * rs.pv[inst]
    ex = Execution(abs(p), px, "expiry", 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    _book(rs, inst, SELL if p > 0 else BUY, ex, ts, bar["event_time"], cid, 0, "expiry", "expiry")
    rs.acct.set_mark(inst, px)
    rs.n_expiry_settled += 1
    rs.settle_rows.append({"ts": ts, "instrument": inst, "settle_price": px, "variation_margin": vm, "position": 0,
                           "kind": "expiry", "mark_source": "payoff" if is_option(inst) else "final_settle"})
    _settled(rs, int(ts.value))
    rs.rec_ts.append(avail_ns)
    rs.rec_inst.append(inst)
    rs.rec_pos.append(0)
    rs.rec_mark.append(px)
    rs.rec_cash.append(rs.acct.cash)
    rs.rec_pnl.append(rs.acct.pnl_total())


_FILL_COLS = {"order_id": "int64", "qty": "int64", "price": "float64", "half_spread": "float64", "impact": "float64",
              "impact_sqrt_Y1": "float64", "impact_sqrt_Y05": "float64", "impact_almgren": "float64",
              "fees": "float64", "cost_as_cash": "float64", "total_expensive": "float64", "contract_id": "int64"}


def _result(rs: _Run, cfg: dict[str, Any], chash: str, fm: FillModel, wall: float) -> Result:
    acct = rs.acct
    # quote_source (fills) / mark_source (settlements) exist only in a run with a `quotes` instrument, so every other
    # run's frames, and so its digest, are byte-identical to ENGINE_VERSION 1.2.0
    has_q = any("quotes" in instrument_spec(cfg, i) for i in instrument_names(cfg))
    fills = pd.DataFrame(rs.fills, columns=["order_id", "ts", "order_ts", "signal_ts", "instrument", "side", "qty", "price", "liquidity",
                                            "half_spread", "impact", "impact_sqrt_Y1", "impact_sqrt_Y05", "impact_almgren",
                                            "fees", "cost_as_cash", "total_expensive", "contract_id", "tag"]
                         + (["quote_source"] if has_q else []))
    fills = fills.astype(_FILL_COLS)
    fills["ts"] = pd.to_datetime(fills["ts"], utc=True).astype("datetime64[ns, UTC]")
    fills["signal_ts"] = pd.to_datetime(fills["signal_ts"], utc=True).astype("datetime64[ns, UTC]")
    fills["order_ts"] = pd.to_datetime(fills["order_ts"], utc=True).astype("datetime64[ns, UTC]")
    for c in ("instrument", "side", "liquidity", "tag") + (("quote_source",) if has_q else ()):
        fills[c] = fills[c].astype(object)
    # execution-time order (stable: equal ts keep booking order). A single-table stream books fills in ts order already;
    # a mixed book books a daily row's fills when the row becomes visible, after intraday fills of later ts.
    fills = fills.sort_values("ts", kind="mergesort").reset_index(drop=True)
    ts = pd.to_datetime(np.asarray(rs.rec_ts, dtype="int64"), utc=True).astype("datetime64[ns, UTC]")
    positions = pd.DataFrame({"ts": ts, "instrument": rs.rec_inst, "position": np.asarray(rs.rec_pos, dtype="int64"),
                              "mark": np.asarray(rs.rec_mark, dtype="float64"), "cash": np.asarray(rs.rec_cash, dtype="float64"),
                              "pnl_total": np.asarray(rs.rec_pnl, dtype="float64")})
    cash = pd.Series(positions["cash"].to_numpy(), index=pd.DatetimeIndex(ts, name="ts"), name="cash")
    # daily pnl: settlement to settlement, per New York trading date (futures variation margin, net of fees and of
    # cost booked as cash): the per-settlement changes of the settled pnl, summed by the New York date of the
    # settlement instant across instruments (a date with one settlement is exactly the old cumulative difference).
    # PnL after the last settlement of the run is reported in stats["pnl_after_last_settlement"].
    if rs.settle_eq:
        s_ns = np.asarray([t for t, _ in rs.settle_eq], dtype="int64")
        s_dp = np.asarray([v for _, v in rs.settle_eq], dtype="float64")
        order = np.argsort(s_ns, kind="mergesort")
        nyd = pd.DatetimeIndex(pd.to_datetime(s_ns[order], utc=True)).tz_convert("America/New_York").normalize().tz_localize(None)
        days = nyd.to_numpy()
        pnl_by_day: dict[Any, float] = {}
        for d, v in zip(days, s_dp[order]):
            pnl_by_day[d] = pnl_by_day.get(d, 0.0) + float(v)
        idx = pd.DatetimeIndex(pd.to_datetime(list(pnl_by_day)).tz_localize("UTC"), name="date").astype("datetime64[ns, UTC]")
        pnl_daily = pd.Series(np.asarray(list(pnl_by_day.values()), dtype="float64"), index=idx, name="pnl")
    else:
        pnl_daily = pd.Series([], dtype="float64", index=pd.DatetimeIndex([], tz="UTC", name="date"), name="pnl")
    orders = pd.DataFrame([{
        "order_id": s.order_id, "submit_ts": s.submit_ts, "instrument": s.order.instrument, "side": s.order.side,
        "qty": int(s.order.qty), "type": s.order.type, "limit_price": s.order.limit_price, "tag": s.order.tag,
        "status": s.status if s.status not in ("open",) else "open_at_end", "reason": s.reason, "filled_qty": s.filled,
        "first_fill_ts": s.first_fill_ts, "eligible_idx": s.eligible_idx,
    } for s in rs.orders], columns=["order_id", "submit_ts", "instrument", "side", "qty", "type", "limit_price", "tag",
                                    "status", "reason", "filled_qty", "first_fill_ts", "eligible_idx"])
    if cfg["check_invariants"]:
        acct.check()
        verify_against_fills(fills, acct.cash0, rs.pv, acct.cash, dict(acct.pos))
    net = acct.pnl_total()
    turnover = float(acct.led_abs_notional)
    by_inst = pnl_by_instrument(fills, rs.pv, dict(acct.pos), dict(acct.mark))
    stats: dict[str, Any] = {
        "net_pnl": net, "gross_pnl": net + rs.cost_paid, "costs_paid": rs.cost_paid, "fees": acct.fees,
        "turnover": turnover, "n_fills": int(len(fills)), "n_orders": len(rs.orders),
        "n_rejected": int(sum(s.status == "rejected" for s in rs.orders)), "n_bars": rs.step,
        "frictionless": bool(cfg["frictionless"]), "final_positions": {k: int(v) for k, v in acct.pos.items() if v},
        "realized_pnl": acct.realized, "variation_margin": acct.vm_account, "n_roll_held": rs.n_roll_held,
        "n_expiry_settled": rs.n_expiry_settled,
        "impact_model_in_price": None if cfg["frictionless"] else cfg["fill"]["impact"],
        "cost_model": None if cfg["frictionless"] else type(fm.cost_model).__module__,
        "latency_bars": int(cfg["fill"]["latency_bars"]),
        "effective_latency_bars": max(int(cfg["fill"]["latency_bars"]), 1),
        "pnl_after_last_settlement": net - rs.settled_cum,
        "pnl_daily_basis": "settlement",
        # per-instrument decomposition (B4 identities of a mixed book): net = sum(pnl_by_instrument), gross likewise,
        # costs_by_instrument = the per-fill half_spread + impact + fees of that instrument
        "pnl_by_instrument": by_inst["net"], "gross_by_instrument": by_inst["gross"],
        "costs_by_instrument": by_inst["costs"],
        "instruments": {i: {k: v for k, v in instrument_spec(cfg, i).items() if k != "bar_ns"} for i in instrument_names(cfg)},
    }
    settlements = pd.DataFrame(rs.settle_rows, columns=["ts", "instrument", "settle_price", "variation_margin", "position", "kind"]
                               + (["mark_source"] if has_q else []))
    if len(settlements):
        settlements = settlements.sort_values("ts", kind="mergesort").reset_index(drop=True)
    qc: dict[str, Any] | None = None
    if has_q:
        # counts of a quote run (docs 'Options: quote fills'): fills / spread cost by quote_source, settlements by
        # mark_source (every fill and settlement row of the run, so the sources always add up to the totals)
        qc = {
            "fills_by_quote_source": {k: int(v) for k, v in sorted(fills["quote_source"].value_counts().items())},
            "spread_cost_by_quote_source": {k: math.fsum(g["half_spread"].tolist())
                                            for k, g in sorted(fills.groupby("quote_source", sort=True), key=lambda x: x[0])},
            "settlements_by_mark_source": {k: int(v) for k, v in sorted(settlements["mark_source"].value_counts().items())},
            "n_no_bid_waits": int(rs.n_no_bid_waits),
        }
        stats["quotes"] = qc
    return Result(pnl_daily, fills, positions, cash, orders, chash, rs.snapshot_id, rs.seed, ENGINE_VERSION, stats,
                  settlements, {"wall_seconds": wall}, qc)


def pnl_by_instrument(fills: pd.DataFrame, pv: Mapping[str, float], pos: Mapping[str, int],
                      mark: Mapping[str, float]) -> dict[str, dict[str, float]]:
    """Net / gross / cost decomposition per instrument from the fills frame and the final marks:
    ``net_i = -sum(side * qty * price * pv_i) - sum(fees + cost_as_cash) + pos_i * mark_i * pv_i`` (the cash identity
    restricted to the instrument plus its mark-to-market), ``costs_i = sum(half_spread + impact + fees)`` and
    ``gross_i = net_i + costs_i``; so ``sum_i net_i == stats['net_pnl']`` up to float summation order."""
    out: dict[str, dict[str, float]] = {"net": {}, "gross": {}, "costs": {}}
    for inst in sorted(set(fills["instrument"].tolist()) | {i for i, q in pos.items() if q}):
        g = fills[fills["instrument"] == inst]
        sign = g["side"].map({BUY: 1, SELL: -1}).to_numpy(dtype=float)
        notional = math.fsum((sign * g["qty"].to_numpy(dtype=float) * g["price"].to_numpy(dtype=float)).tolist()) * float(pv[inst])
        cash_costs = math.fsum(g["fees"].tolist()) + math.fsum(g["cost_as_cash"].tolist())
        mtm = int(pos.get(inst, 0)) * float(mark.get(inst, 0.0)) * float(pv[inst]) if pos.get(inst, 0) else 0.0
        net = -notional - cash_costs + mtm
        costs = math.fsum(g["half_spread"].tolist()) + math.fsum(g["impact"].tolist()) + math.fsum(g["fees"].tolist())
        out["net"][inst], out["costs"][inst], out["gross"][inst] = net, costs, net + costs
    return out


# ----------------------------------------------------------------------------- CLI
def _load_strategy(name: str) -> Any:
    mod = importlib.import_module(f"src.strategies.{name}")
    return mod.STRATEGY()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m src.backtest.event_driven")
    ap.add_argument("--strategy", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--snapshot", default=None, help="snapshot id (default: newest manifest of the store)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--stop-after", type=int, default=None, help="stop after k events and write a checkpoint")
    ap.add_argument("--checkpoint", default=None, help="path to write (with --stop-after) or read (with --resume)")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args(argv)
    store = Store_from(load_config(a.config).get("store_root"))
    snap = a.snapshot or store.snapshots()[-1]
    ck = Checkpoint.load(a.checkpoint) if a.resume else None
    res = run(_load_strategy(a.strategy), snap, a.config, a.seed, store=store, stop_after=a.stop_after, resume=ck)
    if isinstance(res, Checkpoint):
        res.save(a.checkpoint or Path(a.out) / "checkpoint.pkl")
        print(f"checkpoint at step {res.step}")
        return 0
    res.write(a.out)
    print(json.dumps({"digest": res.digest(), "snapshot_id": res.snapshot_id, "stats": res.stats, "timing": res.timing},
                     indent=2, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
