"""Completeness report: actual bars vs the exchange-calendar expectation (Rubric A5).

For an instrument, a trade-date range, a bar frequency and a session phase, compare the bars
present with ``expected_bar_count`` / the expected bucket grid from ``src/etl/sessions.py``.
The A5 gate is ``phase="rth"`` (SPX 09:30-16:00 ET incl. the closing-print minute; ES/VX
[09:30, 16:00) ET). ``phase="eth"`` reports futures overnight completeness as information
only: Databento OHLCV-1m has no record for a minute without trades, so ETH empty minutes
are mostly legitimate no-trade minutes. List:

* every missing bar (as gap runs: ``gap_start .. gap_end`` UTC, every minute derivable);
* every trade date whose missing fraction exceeds ``max_missing_frac`` (default 0.1%);
* bars found outside any session (should be 0 after ``build_bars``).

Each missing bar is classified:

``explained:<reason>``         its trade date has an entry in ``sessions.explained_gaps``
                               (reason + source);
``explained:degraded_source``  its UTC calendar date is listed as non-available
                               (degraded) in the vendor dataset-condition file;
``unexplained``                anything else.

Exchange holidays, early closes and contract-expiry truncation (``ES_c0``/``VX_c0``) are
explained *by construction*: the session rules remove them from the expectation, and the
report counts them under ``explained_days`` so they stay visible.

The ``load_*`` helpers read raw vendor files directly. This is permitted only because this
module is validation tooling (it never feeds backtests or features, which must go through
``Store.as_of``).

CLI::

    uv run python -m src.validate.completeness --source spx --start 2008-01-02 --end 2025-06-30
    uv run python -m src.validate.completeness --source es  --start 2010-06-08 --end 2025-06-30
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from src.etl.bar_builder import bucket_table
from src.etl.sessions import (
    classify_sessions,
    explained_gaps,
    freq_minutes,
    get_session,
    iter_sessions,
)

RAW = Path.home() / "quant" / "data" / "raw"
SPX_TXT = RAW / "huggingface" / "thillsss_SPX-MES-VIX-data__SPX_full_1min_CT.txt"
ES_PARQUET = RAW / "databento" / "es_c0_ohlcv-1m_2010-2026.parquet"
DATASET_CONDITION = RAW / "databento" / "dataset_condition_2026-11-10.json"

MAX_MISSING_FRAC = 0.001
_NS_PER_MIN = 60_000_000_000


# ---------------------------------------------------------------------------
# Raw loaders (validation only)
# ---------------------------------------------------------------------------

def load_spx_1m(path: Path = SPX_TXT) -> pd.DataFrame:
    """SPX vendor 1-min bars; naive Central-Time bar-start labels -> UTC."""
    df = pd.read_csv(path, dtype={"open": "float64", "high": "float64",
                                  "low": "float64", "close": "float64"})
    ts = pd.DatetimeIndex(pd.to_datetime(df.pop("datetime"), format="%Y-%m-%d %H:%M:%S"))
    # RTH stamps never fall in the 02:00 DST transition hour, so localisation is unambiguous.
    df.insert(0, "ts", ts.tz_localize("America/Chicago", ambiguous="raise",
                                       nonexistent="raise").tz_convert("UTC"))
    return df


def load_es_1m(path: Path = ES_PARQUET, columns: tuple[str, ...] = ("ts_event",)) -> pd.DataFrame:
    """Databento ES.c.0 1-min bars with column projection (default: timestamps only)."""
    import pyarrow.parquet as pq

    cols = ["ts_event", *[c for c in columns if c != "ts_event"]]  # always project timestamps
    df = pq.read_table(path, columns=cols).to_pandas()
    if "ts_event" not in df.columns:  # pandas metadata restored it as the index
        df = df.reset_index()
    df = df.rename(columns={"ts_event": "ts"}).reset_index(drop=True)
    df["ts"] = pd.DatetimeIndex(df["ts"]).tz_convert("UTC")
    return df


def load_degraded_days(dataset: str, path: Path = DATASET_CONDITION) -> set[dt.date]:
    """UTC calendar dates the vendor marks non-available (degraded) for ``dataset``."""
    with open(path) as fh:
        cond = json.load(fh)
    return {dt.date.fromisoformat(d) for d in cond.get(dataset, {}).get("non_available_days", [])}


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

@dataclass
class CompletenessReport:
    instrument: str
    freq: str
    start: dt.date
    end: dt.date
    phase: str
    per_day: pd.DataFrame            # one row per trade date
    gaps: pd.DataFrame               # one row per run of consecutive missing bars
    bars_outside_session: int
    bars_on_non_trading_days: list[dt.date]
    explained_days: dict[str, list[dt.date]] = field(default_factory=dict)
    max_missing_frac: float = MAX_MISSING_FRAC
    bars_by_phase: dict[str, int] = field(default_factory=dict)
    explained_gap_entries: list[dict] = field(default_factory=list)

    # --- derived views -----------------------------------------------------
    @property
    def expected(self) -> int:
        return int(self.per_day["expected"].sum())

    @property
    def missing(self) -> int:
        return int(self.per_day["missing"].sum())

    @property
    def missing_unexplained(self) -> int:
        return int(self.per_day["missing_unexplained"].sum())

    @property
    def missing_frac(self) -> float:
        return self.missing / self.expected if self.expected else 0.0

    @property
    def missing_frac_unexplained(self) -> float:
        return self.missing_unexplained / self.expected if self.expected else 0.0

    def days_over_threshold(self) -> pd.DataFrame:
        d = self.per_day
        return d[d["missing_frac"] > self.max_missing_frac]

    def unexplained_days_over_threshold(self) -> pd.DataFrame:
        d = self.per_day
        return d[(d["missing_unexplained"] / d["expected"].clip(lower=1)) > self.max_missing_frac]

    def missing_minutes(self, explained: bool | None = None) -> pd.DatetimeIndex:
        """Every missing bar start (UTC), optionally filtered by explanation."""
        g = self.gaps
        if explained is not None:
            g = g[(g["reason"] != "unexplained") == explained]
        step = freq_minutes(self.freq) or 1
        parts = [pd.date_range(r.gap_start, r.gap_end, freq=f"{step}min", inclusive="left")
                 for r in g.itertuples()]
        if not parts:
            return pd.DatetimeIndex([], tz="UTC")
        return parts[0].append(parts[1:]) if len(parts) > 1 else parts[0]

    def per_year(self) -> pd.DataFrame:
        d = self.per_day.copy()
        d["year"] = [x.year for x in d.index]
        d["zero_bars"] = (d["actual"] == 0) & (d["expected"] > 0)
        y = d.groupby("year").agg(
            days=("expected", "size"), expected=("expected", "sum"), actual=("actual", "sum"),
            missing=("missing", "sum"), missing_unexplained=("missing_unexplained", "sum"),
            days_over_thr=("missing_frac", lambda s: int((s > self.max_missing_frac).sum())),
            days_zero_bars=("zero_bars", "sum"),
        )
        y["missing_frac"] = y["missing"] / y["expected"]
        y["unexplained_frac"] = y["missing_unexplained"] / y["expected"]
        return y

    def zero_bar_days(self, explained: bool | None = None) -> list[dt.date]:
        """Trade dates with expected > 0 and no bar at all (optionally by explanation)."""
        d = self.per_day
        z = d[(d["actual"] == 0) & (d["expected"] > 0)]
        if explained is not None:
            z = z[(z["missing_unexplained"] == 0) == explained]
        return list(z.index)

    def top_unexplained_gaps(self, n: int = 15) -> pd.DataFrame:
        g = self.gaps[self.gaps["reason"] == "unexplained"]
        return g.sort_values(["n_missing", "gap_start"], ascending=[False, True]).head(n)

    def summary(self) -> dict:
        return {
            "instrument": self.instrument, "freq": self.freq, "phase": self.phase,
            "start": str(self.start), "end": str(self.end),
            "trade_days": int(len(self.per_day)),
            "expected_bars": self.expected, "actual_bars": int(self.per_day["actual"].sum()),
            "missing_bars": self.missing, "missing_frac": round(self.missing_frac, 6),
            "missing_unexplained": self.missing_unexplained,
            "missing_frac_unexplained": round(self.missing_frac_unexplained, 6),
            "days_over_threshold": int(len(self.days_over_threshold())),
            "unexplained_days_over_threshold": int(len(self.unexplained_days_over_threshold())),
            "days_with_zero_bars": int(((self.per_day["actual"] == 0)
                                        & (self.per_day["expected"] > 0)).sum()),
            "zero_bar_days": [str(d) for d in self.zero_bar_days()],
            "zero_bar_days_unexplained": [str(d) for d in self.zero_bar_days(explained=False)],
            "bars_outside_session": self.bars_outside_session,
            "bars_on_non_trading_days": [str(d) for d in self.bars_on_non_trading_days],
            "bars_by_phase": dict(self.bars_by_phase),
            "explained_days": {k: len(v) for k, v in self.explained_days.items()},
            "pass_missing_frac": self.missing_frac <= self.max_missing_frac,
        }


def completeness_report(
    bars: pd.DataFrame,
    instrument: str,
    start: dt.date | str,
    end: dt.date | str,
    freq: str = "1m",
    *,
    phase: str = "rth",
    degraded_utc_dates: set[dt.date] | None = None,
    max_missing_frac: float = MAX_MISSING_FRAC,
    use_explained_gaps: bool = True,
) -> CompletenessReport:
    """Compare ``bars`` (column ``ts`` = UTC bar start, or a DatetimeIndex) with the calendar.

    ``phase``: ``rth`` (default, A5), ``eth`` or ``all``. If ``bars`` carries a
    ``session_phase`` column only rows of that phase count; otherwise the phase of each bar
    start is derived with ``classify_sessions``."""
    if phase not in ("rth", "eth", "all"):
        raise ValueError(f"phase must be rth|eth|all, got {phase!r}")
    start_d = pd.Timestamp(start).date()
    end_d = pd.Timestamp(end).date()
    degraded = degraded_utc_dates or set()
    step_ns = (freq_minutes(freq) or 0) * _NS_PER_MIN

    ts = pd.DatetimeIndex(bars["ts"] if "ts" in bars.columns else bars.index)
    if ts.tz is None:
        raise ValueError("bar timestamps must be tz-aware")
    t_all = ts.tz_convert("UTC").as_unit("ns").asi8
    if "session_phase" in bars.columns:
        ph_all = bars["session_phase"].to_numpy(dtype=object)
    else:
        ph_all = classify_sessions(instrument, ts) if len(ts) else np.array([], dtype=object)
    bars_by_phase = {str(k): int(v) for k, v in pd.Series(ph_all).value_counts().sort_index()
                     .items()}
    want = ("rth", "eth") if phase == "all" else (phase,)
    t = np.unique(t_all[np.isin(ph_all, want)])

    sessions = list(iter_sessions(instrument, start_d, end_d))
    bt = bucket_table(sessions, freq, phase=phase)
    grid = bt["start"].to_numpy()
    td = np.asarray(bt["trade_date"].to_numpy())
    present = np.isin(grid, t, assume_unique=True)

    # Bars inside the covered span that are in a halt / closed phase (never valid).
    if sessions:
        lo, hi = sessions[0].open.value, sessions[-1].close.value
        in_span = (t_all >= lo) & (t_all < hi)
        off_grid = np.unique(t_all[in_span & np.isin(ph_all, ("halt", "closed"))])
        # same-phase bars that are not on the bucket grid (misaligned starts)
        t_span = t[(t >= lo) & (t < hi)]
        off_grid = np.union1d(off_grid, t_span[~np.isin(t_span, grid, assume_unique=True)])
    else:
        off_grid = t[:0]
    # Bars dated (local trade date) on non-trading days: report which calendar days.
    non_trading = sorted({
        d for d in pd.DatetimeIndex(off_grid.astype("datetime64[ns]"), tz="UTC")
        .tz_convert("America/New_York").date
        if start_d <= d <= end_d and get_session(instrument, d) is None
    })

    # Explanations at bar level.
    miss_idx = np.flatnonzero(~present)
    miss_ts = grid[miss_idx]
    utc_dates = pd.DatetimeIndex(miss_ts.astype("datetime64[ns]"), tz="UTC").date
    gaps_entries = explained_gaps(instrument, start_d, end_d) if use_explained_gaps else []
    by_td = {e["booked_to_trade_date"]: e for e in gaps_entries
             if e["kind"] == "vendor_outage"}
    reason = np.array(["unexplained"] * len(miss_ts), dtype=object)
    reason[np.fromiter((d in degraded for d in utc_dates), dtype=bool, count=len(utc_dates))] \
        = "explained:degraded_source"
    for i, d in enumerate(td[miss_idx]):
        if d in by_td:
            reason[i] = "explained:" + by_td[d]["reason"].split(":")[0]
    explained = reason != "unexplained"

    # Per-day table.
    days = [s.trade_date for s in sessions]
    exp_per = pd.Series(td).value_counts().reindex(days, fill_value=0)
    act_per = pd.Series(td[present]).value_counts().reindex(days, fill_value=0)
    mis_un = pd.Series(td[miss_idx][~explained]).value_counts().reindex(days, fill_value=0)
    per_day = pd.DataFrame({"expected": exp_per, "actual": act_per})
    per_day.index.name = "trade_date"
    per_day["missing"] = per_day["expected"] - per_day["actual"]
    per_day["missing_unexplained"] = mis_un
    per_day["missing_frac"] = per_day["missing"] / per_day["expected"].clip(lower=1)
    per_day["early_close"] = [s.early_close for s in sessions]
    per_day["close_reason"] = [s.close_reason for s in sessions]

    # Gap runs: consecutive missing grid positions within the same trade date and class.
    gaps = _runs(miss_idx, grid, bt["end"].to_numpy(), td, reason, step_ns)

    explained_days: dict[str, list[dt.date]] = {
        "exchange_holiday_weekday": [
            d.date() for d in pd.date_range(start_d, end_d, freq="B")
            if get_session(instrument, d.date()) is None
        ],
    }
    for s in sessions:
        if s.close_reason != "regular":
            explained_days.setdefault(s.close_reason, []).append(s.trade_date)
    explained_days["degraded_source_utc_dates"] = sorted(
        d for d in degraded if start_d <= d <= end_d)
    for e in gaps_entries:
        explained_days.setdefault("explained_gaps:" + e["kind"], []).append(e["date"])
    hol = [s.holiday_segment for s in sessions if s.holiday_segment is not None]
    if hol:
        explained_days["us_holiday_booked_to_next_trade_date"] = hol

    return CompletenessReport(instrument, freq, start_d, end_d, phase, per_day, gaps,
                              int(len(off_grid)), non_trading, explained_days, max_missing_frac,
                              bars_by_phase, gaps_entries)


def _runs(miss_idx: np.ndarray, grid: np.ndarray, ends: np.ndarray, td: np.ndarray,
          reason: np.ndarray, step_ns: int) -> pd.DataFrame:
    cols = ["trade_date", "gap_start", "gap_end", "n_missing", "reason"]
    if len(miss_idx) == 0:
        return pd.DataFrame(columns=cols)
    # New run when grid positions are not adjacent, the trade date changes, the bucket is
    # not contiguous in time (break), or the explanation class changes.
    brk = np.ones(len(miss_idx), dtype=bool)
    adj = np.diff(miss_idx) == 1
    same_day = td[miss_idx][1:] == td[miss_idx][:-1]
    contiguous = ends[miss_idx][:-1] == grid[miss_idx][1:]
    same_cls = reason[1:] == reason[:-1]
    brk[1:] = ~(adj & same_day & contiguous & same_cls)
    rid = np.cumsum(brk) - 1
    first = np.flatnonzero(brk)
    last = np.concatenate([first[1:] - 1, [len(miss_idx) - 1]])
    out = pd.DataFrame({
        "trade_date": td[miss_idx][first],
        "gap_start": pd.DatetimeIndex(grid[miss_idx][first].astype("datetime64[ns]"), tz="UTC"),
        "gap_end": pd.DatetimeIndex(ends[miss_idx][last].astype("datetime64[ns]"), tz="UTC"),
        "n_missing": np.bincount(rid),
        "reason": reason[first],
    })
    return out[cols]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _print(rep: CompletenessReport, out_dir: Path | None) -> None:
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)
    print(json.dumps(rep.summary(), indent=1, default=str))
    print("\n== per year ==")
    print(rep.per_year().to_string(float_format=lambda x: f"{x:.5f}"))
    print("\n== top unexplained gaps ==")
    g = rep.top_unexplained_gaps(20).copy()
    g["gap_start_local"] = g["gap_start"].dt.tz_convert("America/Chicago").dt.strftime("%a %H:%M CT")
    print(g.to_string(index=False))
    over = rep.unexplained_days_over_threshold()
    print(f"\n== trade dates with unexplained missing > {rep.max_missing_frac:.1%}: {len(over)} ==")
    print(over.sort_values("missing_unexplained", ascending=False).head(25).to_string())
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = f"completeness_{rep.instrument}_{rep.phase}_{rep.freq}_{rep.start}_{rep.end}"
        rep.per_day.to_csv(out_dir / f"{stem}_per_day.csv")
        rep.gaps.to_csv(out_dir / f"{stem}_gaps.csv", index=False)
        rep.per_year().to_csv(out_dir / f"{stem}_per_year.csv")
        (out_dir / f"{stem}_summary.json").write_text(json.dumps(rep.summary(), indent=1,
                                                                 default=str))
        print(f"\nwrote {out_dir}/{stem}_*.csv/json")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--source", choices=["spx", "es"], required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--freq", default="1m")
    ap.add_argument("--phase", choices=["rth", "eth", "all"], default="rth")
    ap.add_argument("--out", type=Path, default=None, help="directory for CSV/JSON outputs")
    a = ap.parse_args(argv)
    if a.source == "spx":
        bars, inst, degraded = load_spx_1m(), "SPX", set()
    else:
        bars, inst, degraded = load_es_1m(), "ES_c0", load_degraded_days("GLBX.MDP3")
    rep = completeness_report(bars, inst, a.start, a.end, a.freq, phase=a.phase,
                              degraded_utc_dates=degraded)
    _print(rep, a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
