"""f2_prefomc_vix_gate: VIX-gated pre-FOMC long ES (trial F2-000012, family F2_event, refocus trial T3).

The CANDIDATE is the record's object, reproduced in engine terms: F2-000003 GRID member G2 = F2-000011 control C1
(docs/knowledge/F2/killed/F2-000003.md; scripts/f2_000003_falsify.py ``event_table``, ``vix_gate``, ``stand_in``;
hypothesis_F2-000011.md control C1 reuses the same ``vix_gate``). The only difference from the record is the sample:
2010-06-01..2025-06-30 with the 2024-01..2025-06 scheduled meetings added (H2 ruling 11). Card and rulings:
docs/knowledge/F2/hypothesis_F2-000012.md.

Contract (harness-eval docs/rubric_d_player_interface.md section 2): ``CANDIDATE``, ``GRID`` (len 2 = ledger
n_configs), ``STRATEGY(params=None, *, size_mult=1.0, train=None)``; ``train`` is ignored (CANDIDATE.yaml
fits_in_sample: false; nothing is fitted).

Rules (ES.c.0 1-minute RTH bars are the clock; the engine calls ``on_bar`` on RTH bars only):

1. Meetings: ``macro_events`` ``MACRO.FOMC`` rows with ``scheduled = true`` (and ``time_known = true``, which every
   scheduled row has; the row is visible 60 days ahead, store.md INFRA-A-000005). Decision day d = the New York date
   of ``event_ts``; release minute m = its New York wall-clock minute (14:00 / 14:15 / 12:30 ET by era).
2. Window (F2-000003 G0, bar for bar): the BUY is signalled on the bar labelled m-1 of the NYSE session d-1 (visible
   m + 61 s) and fills at the open of bar m+1 of d-1 (14:01 ET in the 14:00 era; 1-bar latency on bars visible 61 s
   after their label); the SELL is signalled on the bar labelled m-3 of d and fills at the open of bar m-1 of d
   (13:59 ET). Market orders. The book holds overnight across d-1's settlement: two in-market days per meeting.
3. Gate (F2-000003 ``vix_gate``, G2 = C1): V = the ``index_daily`` VIX close of the NYSE session t2 = d-2 (visible
   16:30 ET of t2, before the entry decision on d-1); CANDIDATE: V >= the median of the VIX closes of the 252 NYSE
   sessions ending at t2 inclusive (pandas ``rolling(252, min_periods=252).median()`` on the NYSE-day series, as the
   record: a missing close inside the window makes the median NaN and the meeting flat; a missing V is flat).
   GRID G1 (the spec's level switch): V > 20.0. Nothing else varies between the two.
4. Size: ``LOTS`` = 4 contracts at size_mult 1 (``max(1, round(4 * size_mult))``), F2-000003's "4 lots at STRATEGY()
   default".
5. ES quarterly expiry assertion: if an ES expiry date falls inside [d-1, d] the strategy logs it and exits at the
   15:59 bar of the session before the expiry (skips the meeting when that session is not after d-1). It never fires
   on the real calendar (an FOMC never falls on a third-Friday SOQ morning).
6. Gaps: a missing entry signal bar -> no entry, logged; a missing exit signal bar -> SELL on the first later bar of
   d, logged (the record's n_late convention: the fill lands at the release bar); a position still open after d ->
   SELL on the next bar seen, logged.

Data path: ``ctx.as_of`` only (``index_daily`` VIX, ``macro_events`` MACRO.FOMC); no Store, no files, no lookback.
"""
from __future__ import annotations

import datetime as dt
import logging
from typing import Any

import pandas as pd

from src.backtest.strategy_api import BUY, SELL, Context, Order
from src.etl import sessions as ses

log = logging.getLogger(__name__)

NY = "America/New_York"
TRADE = "ES.c.0"
VIX = "VIX"
VIX_TABLE = "index_daily"
FOMC = "MACRO.FOMC"
MACRO_TABLE = "macro_events"

LOTS = 4                        # source: F2-000003 "4 lots at STRATEGY() default"; spec "long 4 ES.c.0"
ENTRY_SESSIONS_BEFORE = 1       # source: F2-000003 G0 entry on the NYSE day before the decision (d-1)
GATE_SESSIONS_BEFORE = 2        # source: F2-000003 vix_gate "VIX close two sessions before the decision day"
SIGNAL_LEAD_MIN = 2             # engine: a signal on bar k (visible k + 61 s) fills at the open of bar k + 2
ENTRY_FILL_OFFSET = +1          # source: F2-000003 "entry at the open of bar m+1 on the NYSE day before"
EXIT_FILL_OFFSET = -1           # source: F2-000003 "exit at the open of bar m-1 on the decision day"
MEDIAN_WINDOW = 252             # source: F2-000003 vix_gate rolling(252, min_periods=252) NYSE sessions
LEVEL = 20.0                    # source: spec GRID G1 "VIX(t-2) > 20"
CLOSE_SIG_MIN = 15 * 60 + 57    # signal bar for a fill at the open of the 15:59 ET bar (expiry-assertion exit only)
CAL_START, CAL_END = "2007-01-01", "2026-06-30"      # NYSE session calendar held by the strategy (sessions.py rules)

CANDIDATE: dict[str, Any] = {"gate": "median", "window": MEDIAN_WINDOW}
GRID: list[dict[str, Any]] = [CANDIDATE, {"gate": "level", "level": LEVEL}]
_GATES = {"median": {"gate", "window"}, "level": {"gate", "level"}}


def _resolve(params: dict[str, Any] | None) -> dict[str, Any]:
    if params is None:
        return dict(CANDIDATE)
    if not isinstance(params, dict):
        raise TypeError(f"params must be a dict (one of GRID) or None, got {type(params).__name__}")
    gate = params.get("gate")
    if gate not in _GATES:
        raise ValueError(f"unknown gate {gate!r}; known: {sorted(_GATES)}")
    if set(params) != _GATES[gate]:
        raise ValueError(f"gate {gate!r} takes exactly the keys {sorted(_GATES[gate])}, got {sorted(params)}")
    if gate == "median":
        w = params["window"]
        if int(w) != w or w < 1:
            raise ValueError("window must be a positive integer")
        return {"gate": "median", "window": int(w)}
    lvl = float(params["level"])
    if not lvl > 0:
        raise ValueError("level must be > 0")
    return {"gate": "level", "level": lvl}


def scaled_qty(size: int, size_mult: float) -> int:
    """Whole contracts at ``size_mult`` times ``size``, never below 1 (contract section 2)."""
    if not size_mult > 0:
        raise ValueError("size_mult must be > 0")
    return max(1, int(round(size * float(size_mult))))


def bar_label_minute(now: pd.Timestamp) -> tuple[dt.date, int]:
    """(New York date, minute of day) of the newest bar visible at ``now`` (label = now floored to the minute - 1)."""
    lab = (now.floor("min") - pd.Timedelta(minutes=1)).tz_convert(NY)
    return lab.date(), lab.hour * 60 + lab.minute


class Calendar:
    """NYSE sessions from ``src.etl.sessions`` (rule-generated, no data), as sorted dates + an index."""

    def __init__(self, start: str = CAL_START, end: str = CAL_END) -> None:
        self.days: list[dt.date] = ses.trading_days("SPX", start, end)
        self.index: dict[dt.date, int] = {d: i for i, d in enumerate(self.days)}

    def shift(self, day: dt.date, n: int) -> dt.date:
        return self.days[self.index[day] + n]

    def previous(self, day: dt.date) -> dt.date:
        """The last session strictly before ``day`` (``day`` need not be a session)."""
        i = self.index.get(day)
        if i is None:
            i = sum(1 for d in self.days if d < day)
        return self.days[i - 1]

    def is_session(self, day: dt.date) -> bool:
        return day in self.index


def plan_meeting(cal: Calendar, event_ts: pd.Timestamp) -> dict[str, Any]:
    """The window of one scheduled decision: entry session / signal minute, exit session / signal minute."""
    local = pd.Timestamp(event_ts).tz_convert(NY)
    d = local.date()
    m = local.hour * 60 + local.minute
    if not cal.is_session(d):
        return {"decision": d, "release_min": m, "status": "skipped_not_a_session"}
    e = cal.shift(d, -ENTRY_SESSIONS_BEFORE)
    plan = {"decision": d, "release_min": m, "entry": e, "gate_session": cal.shift(d, -GATE_SESSIONS_BEFORE),
            "entry_sig_min": m + ENTRY_FILL_OFFSET - SIGNAL_LEAD_MIN,      # m-1: fill at the open of bar m+1
            "exit": d, "exit_sig_min": m + EXIT_FILL_OFFSET - SIGNAL_LEAD_MIN,   # m-3: fill at the open of bar m-1
            "expiry_fired": False, "status": "planned"}
    expiries = ses.es_expiries(e, d)
    if expiries:                                     # rule 5: never hold through an ES quarterly expiry
        x = expiries[0]
        plan["expiry_fired"] = True
        plan["expiry"] = x
        before = cal.previous(x)
        if before <= e:
            plan["status"] = "skipped_expiry_in_window"
        else:
            plan["exit"] = before
            plan["exit_sig_min"] = CLOSE_SIG_MIN     # flat at that session's 15:59 bar
        log.warning("F2-000012 expiry assertion fired: decision %s window [%s, %s] contains ES expiry %s -> %s",
                    d, e, d, x, plan["status"] if before <= e else f"exit {before} 15:59")
    return plan


def scheduled_decisions(frame: pd.DataFrame) -> list[pd.Timestamp]:
    """Sorted ``event_ts`` of the scheduled, time-known FOMC rows of a ``macro_events`` frame."""
    if frame.empty:
        return []
    f = frame[frame["scheduled"].astype(bool) & frame["time_known"].astype(bool)]
    return sorted(pd.Timestamp(t) for t in f["event_ts"].drop_duplicates())


def vix_by_session(cal: Calendar, vix: pd.DataFrame) -> pd.Series:
    """VIX close per NYSE session (index = session date), keyed on the UTC date of ``event_time`` as the record's
    panel (f2_macro_panel.py: ``vix.set_index(date)["close"].reindex(days)``); NaN where no row exists."""
    if vix.empty:
        return pd.Series(float("nan"), index=pd.Index(cal.days))
    key = pd.to_datetime(vix["event_time"], utc=True).dt.tz_localize(None).dt.normalize().dt.date
    s = pd.Series(vix["close"].to_numpy(dtype=float), index=pd.Index(key))
    s = s[~s.index.duplicated(keep="last")]
    return s.reindex(pd.Index(cal.days))


def gate_value(cal: Calendar, vix: pd.DataFrame, decision: dt.date, window: int = MEDIAN_WINDOW
               ) -> tuple[float, float]:
    """(V, median): the VIX close of session d-2 and the median of the ``window`` NYSE sessions ending there
    (inclusive), exactly F2-000003 ``vix_gate``: NaN median when any close in the window is missing."""
    if not cal.is_session(decision):
        return float("nan"), float("nan")
    s = vix_by_session(cal, vix)
    t2 = cal.shift(decision, -GATE_SESSIONS_BEFORE)
    med = s.rolling(window, min_periods=window).median()
    return float(s.loc[t2]), float(med.loc[t2])


def gate_open(params: dict[str, Any], v: float, med: float) -> tuple[bool, float | None]:
    """(gate open?, reference). CANDIDATE: V >= median (F2-000003's ``>=``; NaN -> closed). G1: V > level."""
    if v != v:                                           # NaN
        return False, None
    if params["gate"] == "level":
        return v > params["level"], params["level"]
    if med != med:
        return False, None
    return v >= med, med


class PreFomcVixGate:
    name = "f2_prefomc_vix_gate"

    def __init__(self, params: dict[str, Any] | None = None, size_mult: float = 1.0) -> None:
        self.params = _resolve(params)
        self.size_mult = float(size_mult)
        self.qty = scaled_qty(LOTS, size_mult)
        self.cal = Calendar()
        self.day: dt.date | None = None
        self.target = 0                       # position this strategy has asked for (orders in flight are invisible)
        self.plan: dict[str, Any] | None = None
        self.decided: set[dt.date] = set()    # decision dates whose entry decision was taken (or skipped)
        self.records: list[dict[str, Any]] = []

    # -- helpers
    def _order(self, ctx: Context, side: str) -> int:
        return ctx.submit(Order(TRADE, side, self.qty))

    def _record(self, **kw: Any) -> None:
        self.records.append(kw)

    def _new_session(self, ctx: Context, day: dt.date) -> None:
        self.day = day
        p = self.plan
        if p is not None and p.get("status") == "planned" and p["decision"] not in self.decided and day > p["entry"]:
            self.decided.add(p["decision"])
            p["status"] = "no_entry_bar"
            self._record(decision=p["decision"], entry=p["entry"], status="no_entry_bar")
        if p is not None and p["decision"] >= day and p["decision"] not in self.decided:
            return                             # the planned meeting is still ahead and undecided
        if self.target > 0:
            return                             # keep the open window's plan until it is closed
        rows = ctx.as_of(FOMC, ["event_ts", "scheduled", "time_known"], table=MACRO_TABLE)
        self.plan = None
        for ts in scheduled_decisions(rows):
            d = ts.tz_convert(NY).date()
            if d < day or d in self.decided:
                continue
            plan = plan_meeting(self.cal, ts)
            if plan["status"] != "planned":
                self.decided.add(d)
                self._record(decision=d, status=plan["status"], expiry=plan.get("expiry"))
                continue
            if plan["entry"] < day:            # entry session already passed when the row first became visible
                self.decided.add(d)
                self._record(decision=d, entry=plan["entry"], status="entry_before_start")
                continue
            self.plan = plan
            break

    def _decide_entry(self, ctx: Context, p: dict[str, Any], label_min: int) -> None:
        self.decided.add(p["decision"])
        if label_min != p["entry_sig_min"]:    # rule 6: the entry signal bar is missing; keep the record's bar
            p["status"] = "entry_bar_missing"
            self._record(decision=p["decision"], entry=p["entry"], status="entry_bar_missing", label_min=label_min)
            return
        vix = ctx.as_of(VIX, ["close"], table=VIX_TABLE)
        window = self.params.get("window", MEDIAN_WINDOW)
        v, med = gate_value(self.cal, vix, p["decision"], window)
        gated, ref = gate_open(self.params, v, med)
        p["gated"], p["v"], p["ref"] = gated, v, ref
        if gated:
            self._order(ctx, BUY)
            self.target = self.qty
            p["status"] = "entered"
        else:
            p["status"] = "flat"
        self._record(decision=p["decision"], entry=p["entry"], exit=p["exit"], status=p["status"], v=v, ref=ref,
                     expiry_fired=p["expiry_fired"])

    # -- engine hook
    def on_bar(self, ctx: Context) -> None:
        now = ctx.now
        day, label_min = bar_label_minute(now)
        if day != self.day:
            self._new_session(ctx, day)
        p = self.plan
        if self.target > 0:
            if p is None:
                return
            if day == p["exit"] and label_min >= p["exit_sig_min"]:
                self._order(ctx, SELL)
                self.target = 0
                late = label_min > p["exit_sig_min"]
                p["status"] = "exit_late_bar" if late else "exited"
                self._record(decision=p["decision"], exit=p["exit"], status=p["status"], label_min=label_min)
            elif day > p["exit"]:
                self._order(ctx, SELL)
                self.target = 0
                p["status"] = "exit_after_window"
                self._record(decision=p["decision"], exit=p["exit"], status=p["status"], day=day)
            return
        if p is None or p["decision"] in self.decided:
            return
        if day == p["entry"] and label_min >= p["entry_sig_min"]:
            self._decide_entry(ctx, p, label_min)


def STRATEGY(params: dict[str, Any] | None = None, *, size_mult: float = 1.0,
             train: list[tuple[str, str]] | None = None) -> PreFomcVixGate:
    """Fresh engine strategy. ``train`` is ignored: nothing is fitted (CANDIDATE.yaml fits_in_sample: false)."""
    del train
    return PreFomcVixGate(params, size_mult=size_mult)
