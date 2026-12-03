"""INFRA-B-000006: one strategy over instruments in DIFFERENT tables and bar sizes (ES.c.0 1-minute bars + VX daily
rows) in one merged event clock. Rules under test (docs/infra/engine.md 'Multi-table books'):

* config: ``instruments`` entries are names or ``{name, table, bar_seconds, source, session}`` mappings; run-level
  ``table`` / ``bar_seconds`` are the defaults; a bare name keeps the single-table config hash;
* a streamed instrument needs ONE print per bar (``source`` picks a feed when a table carries several);
* eligibility per instrument in its own bars: an order on a daily instrument decided on a 1-minute event at clock t
  is eligible from the first daily row labelled >= t (+ (L-1) days), fills at that row's open with ts = the session
  open of its trade date, and is booked when the row becomes visible (next day for Cboe rows);
* a daily row settles on itself at ``settle`` (else ``close``), ts = the session settle time of its trade date;
  ``pnl_daily`` is the sum of the settlement deltas of every instrument by New York date;
* rolls / expiry per instrument unchanged (VX.c.0 daily rolls at the contract change; VX.F settles at the SOQ);
* B4 identities for the mixed book: net = sum of per-instrument net, gross / costs likewise, fills recompute cash;
* determinism / checkpoint-resume on a mixed stream; conservation on random mixed order streams (hypothesis).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from hypothesis import HealthCheck, given, settings, strategies as hst

from src.backtest.accounting import verify_against_fills
from src.backtest.event_driven import (Checkpoint, ConfigError, config_hash, instrument_names, instrument_spec,
                                       load_config, run)
from src.backtest.scenarios import _bars, _daily_rows
from src.backtest.strategy_api import BUY, SELL, Context, Order
from src.data.store import Store

ES = "ES.c.0"
VXF = "VX.F.2024-11-20"
VXC = "VX.c.0"
STUB = {"path": "configs/costs_stub.yaml"}
ES_ROWS = [("2024-11-18T14:30", 5900, 5901, 1), ("2024-11-18T14:31", 5901, 5902, 1),
           ("2024-11-20T14:30", 5950, 5952, 1), ("2024-11-20T14:31", 5952, 5955, 1),
           ("2024-11-21T14:30", 5960, 5962, 1),
           ("2024-11-29T17:58", 5970, 5972, 1), ("2024-11-29T17:59", 5972, 5975, 1), ("2024-11-29T18:00", 5980, 5981, 1),
           ("2024-12-02T14:30", 5990, 5995, 1)]
VXF_ROWS = [("2024-11-15", 15.90, 16.00, 16.05, 20241120), ("2024-11-18", 16.00, 16.20, 16.25, 20241120),
            ("2024-11-19", 16.50, 16.60, 16.70, 20241120), ("2024-11-20", 16.80, 16.90, 17.00, 20241120)]
# VX.c.0 daily (Databento-like: no settle -> settled at the close), contract change 11-20 -> 11-21 while short
VXC_ROWS = [("2024-11-15", 15.90, 16.00, float("nan"), 1), ("2024-11-18", 16.00, 16.20, float("nan"), 1),
            ("2024-11-19", 16.50, 16.60, float("nan"), 1), ("2024-11-20", 16.80, 16.90, float("nan"), 1),
            ("2024-11-21", 17.90, 18.00, float("nan"), 2), ("2024-11-22", 18.10, 18.30, float("nan"), 2)]
MIXED = [ES, {"name": VXF, "table": "futures_daily", "bar_seconds": 86400}]


def make_store(root: Path, es=ES_ROWS, dailies: list[pd.DataFrame] | None = None) -> Store:
    (root / "canonical").mkdir(parents=True, exist_ok=True)
    s = Store(root / "canonical")
    s.append(_bars(ES, ES, es, tick=1.0), table="bars_1m")
    if dailies:
        s.append(pd.concat(dailies, ignore_index=True), table="futures_daily")
    return Store(root / "canonical")


def cfg(instruments=None, start="2024-11-15", end="2024-12-02", **over):
    c = {"instruments": list(instruments or MIXED), "start": start, "end": end, "frictionless": True,
         "allow_unregistered_snapshot": True, "risk": {"max_abs_position": 5, "max_order_qty": 5},
         "adv": {"days": 20, "fallback": 1_000_000}}
    for k, v in over.items():
        c[k] = {**c[k], **v} if isinstance(v, dict) and isinstance(c.get(k), dict) else v
    return c


@dataclass
class ScriptAt:
    script: dict[str, list[Order]] = field(default_factory=dict)
    submitted: list[int] = field(default_factory=list)
    seen: list[pd.Timestamp] = field(default_factory=list)

    def on_bar(self, ctx: Context) -> None:
        self.seen.append(ctx.now)
        for o in self.script.get(ctx.now.strftime("%Y-%m-%dT%H:%M:%S"), []):
            self.submitted.append(ctx.submit(o))


T_ES_1118 = "2024-11-18T14:31:01"     # clock of the ES bar 11-18 14:30
T_VX_1119 = "2024-11-20T14:00:00"     # clock of the VX 11-19 row (Cboe: next day 08:00 CST)
BUY_VX_FROM_ES = {T_ES_1118: [Order(VXF, BUY, 1)]}


@pytest.fixture()
def st(tmp_path):
    return make_store(tmp_path, dailies=[_daily_rows(VXF, VXF_ROWS)])


@pytest.fixture()
def stc(tmp_path):
    return make_store(tmp_path / "c", dailies=[_daily_rows(VXC, VXC_ROWS)])


# ----------------------------------------------------------------------------- config schema
def test_instrument_entries_names_or_mappings_with_run_defaults() -> None:
    c = load_config(cfg(instruments=[ES, {"name": VXF, "table": "futures_daily", "bar_seconds": 86400},
                                     {"instrument": "VX.c.0", "table": "futures_daily", "bar_seconds": 86400,
                                      "source": "x", "session": {"settle": "15:15"}}]))
    assert instrument_names(c) == [ES, VXF, "VX.c.0"]
    es = instrument_spec(c, ES)
    assert (es["table"], es["bar_seconds"], es["bar_ns"], es["source"], es["daily"]) == ("bars_1m", 60, 60_000_000_000, None, False)
    assert es["session"] == {"tz": "America/Chicago", "open": "08:30", "settle": "15:00"}
    vx = instrument_spec(c, VXF)
    assert (vx["table"], vx["bar_seconds"], vx["daily"], vx["source"]) == ("futures_daily", 86400, True, None)
    vc = instrument_spec(c, "VX.c.0")
    assert vc["source"] == "x" and vc["session"] == {"tz": "America/Chicago", "open": "08:30", "settle": "15:15"}
    assert instrument_spec(load_config(cfg(instruments=["SPX"])), "SPX")["session"]["tz"] == "America/New_York"
    with pytest.raises(KeyError):
        instrument_spec(c, "VIX")
    # run-level overrides are the defaults of every plain entry
    c2 = load_config(cfg(instruments=[VXF], table="futures_daily", bar_seconds=86400))
    assert instrument_spec(c2, VXF)["daily"] and instrument_spec(c2, VXF)["table"] == "futures_daily"


def test_bare_name_mapping_keeps_the_single_table_config_hash() -> None:
    a = load_config(cfg(instruments=[ES]))
    b = load_config(cfg(instruments=[{"name": ES}]))
    assert a["instruments"] == [ES] and config_hash(a) == config_hash(b)
    assert config_hash(load_config(cfg(instruments=[{"name": ES, "bar_seconds": 60}]))) != config_hash(a)


@pytest.mark.parametrize("bad", [
    [{"table": "futures_daily"}], [{"name": VXF, "freq": "1d"}], [{"name": ""}], [""], [42],
    [{"name": VXF, "bar_seconds": 0}], [{"name": VXF, "table": 3}], [{"name": VXF, "source": 1}],
    [{"name": VXF, "session": {"close": "15:00"}}], [{"name": VXF, "session": {"settle": "25:00"}}],
    [{"name": VXF, "session": "x"}], [ES, ES], [ES, {"name": ES, "table": "futures_daily"}],
])
def test_bad_instrument_entries_are_config_errors(bad) -> None:
    with pytest.raises(ConfigError):
        load_config(cfg(instruments=bad))
    with pytest.raises(ConfigError):
        load_config(cfg(bar_seconds=0))


def test_several_prints_per_bar_need_a_source(tmp_path) -> None:
    a = _daily_rows(VXC, VXC_ROWS)
    b = _daily_rows(VXC, VXC_ROWS, seq0=100).assign(source="scenario.other")
    s = make_store(tmp_path, dailies=[a, b])
    two = [ES, {"name": VXC, "table": "futures_daily", "bar_seconds": 86400}]
    with pytest.raises(ConfigError, match="instruments\\[\\].source"):
        run(ScriptAt(), "x", cfg(instruments=two), 1, store=s)
    one = [ES, {"name": VXC, "table": "futures_daily", "bar_seconds": 86400, "source": "scenario.other"}]
    r = run(ScriptAt(), "x", cfg(instruments=one), 1, store=s)
    assert r.stats["n_bars"] == len(ES_ROWS) + len(VXC_ROWS)
    assert r.stats["instruments"][VXC]["source"] == "scenario.other"


# ----------------------------------------------------------------------------- merged clock and fill timing
SEEN: list[pd.Timestamp] = []


class Clock:
    def on_bar(self, ctx: Context) -> None:
        SEEN.append(ctx.now)


def test_one_merged_clock_ordered_by_available_ts(st) -> None:
    SEEN.clear()
    r = run(Clock(), "x", cfg(), 1, store=st)  # the engine runs its own copy of the strategy: record module-level
    assert SEEN == sorted(SEEN) and len(SEEN) == len(ES_ROWS) - 1 + len(VXF_ROWS)  # the ETH bar is silent
    # the VX 11-19 row (label 11-19 00:00) is processed at 11-20 14:00 UTC, i.e. after the 11-18 ES bars and before
    # the 11-20 ES RTH bars (visible 14:31:01)
    i = SEEN.index(pd.Timestamp(T_VX_1119, tz="UTC"))
    assert SEEN[i - 1] == pd.Timestamp("2024-11-19T14:00:00Z") and SEEN[i + 1] == pd.Timestamp("2024-11-20T14:31:01Z")
    pos = r.positions
    assert pos["ts"].is_monotonic_increasing
    assert list(pos[pos["instrument"] == VXF]["ts"].dt.strftime("%m-%dT%H:%M")) == ["11-16T14:00", "11-19T14:00", "11-20T14:00", "11-21T14:00"]


def test_daily_order_from_a_minute_event_fills_at_the_next_rows_open(st) -> None:
    """Order at the ES clock 11-18 14:31:01 -> eligible from the first VX row labelled >= that = 11-19 00:00 UTC ->
    fills at the row's open 16.50 with ts = 11-19 08:30 CST (14:30 UTC); booked when the row is visible (11-20 14:00).
    A run that ends on 11-19 never streams that row (visible 11-20): the order stays open_at_end."""
    r0 = run(ScriptAt(BUY_VX_FROM_ES), "x", cfg(end="2024-11-19"), 1, store=st)
    assert len(r0.fills) == 0 and list(r0.orders["status"]) == ["open_at_end"]
    r = run(ScriptAt(BUY_VX_FROM_ES), "x", cfg(), 1, store=st)
    f = r.fills[r.fills["tag"] != "expiry"]
    assert len(f) == 1 and f["instrument"].iloc[0] == VXF and f["price"].iloc[0] == 16.50
    assert f["ts"].iloc[0] == pd.Timestamp("2024-11-19T14:30:00Z") and f["order_ts"].iloc[0] == pd.Timestamp(T_ES_1118, tz="UTC")
    assert f["ts"].iloc[0] > f["order_ts"].iloc[0]
    o = r.orders.iloc[0]
    assert o["status"] == "filled" and o["eligible_idx"] == 2 and o["first_fill_ts"] == pd.Timestamp("2024-11-19T14:30:00Z")
    pos = r.positions[r.positions["instrument"] == VXF].set_index("ts")["position"]
    assert pos[pd.Timestamp("2024-11-19T14:00:00Z")] == 0      # the 11-18 row event: not eligible yet
    assert pos[pd.Timestamp("2024-11-20T14:00:00Z")] == 1      # the 11-19 row event: filled at its open
    # the row the order fills on settles on itself at its settle 16.70: VM (16.70 - 16.50) * 1000 lands on 11-19
    got = {d.strftime("%m-%d"): v for d, v in r.pnl_daily.items()}
    assert {k: got[k] for k in ("11-15", "11-18", "11-19")} == pytest.approx({"11-15": 0.0, "11-18": 0.0, "11-19": 200.0})
    assert r.stats["pnl_after_last_settlement"] == pytest.approx(0.0, abs=1e-9)


def test_latency_bars_count_in_the_instruments_own_bars(st) -> None:
    # latency 2 on the daily instrument = one extra DAY: eligible from the row labelled >= 11-18 14:31:01 + 1 day
    r = run(ScriptAt(BUY_VX_FROM_ES), "x", cfg(fill={"latency_bars": 2}), 1, store=st)
    f = r.fills[r.fills["tag"] != "expiry"]
    assert len(f) == 1 and f["price"].iloc[0] == 16.80 and f["ts"].iloc[0] == pd.Timestamp("2024-11-20T14:30:00Z")
    assert r.orders["eligible_idx"].iloc[0] == 3


def test_daily_event_decision_fills_on_the_next_es_minute_bar(st) -> None:
    """Decided on the VX 11-19 row event (clock 11-20 14:00 UTC): the first ES bar labelled >= 14:00 is 11-20 14:30."""
    r = run(ScriptAt({T_VX_1119: [Order(ES, BUY, 1)]}), "x", cfg(), 1, store=st)
    f = r.fills
    assert len(f) == 1 and f["instrument"].iloc[0] == ES and f["price"].iloc[0] == 5950.0
    assert f["ts"].iloc[0] == pd.Timestamp("2024-11-20T14:30:00Z") and f["order_ts"].iloc[0] == pd.Timestamp(T_VX_1119, tz="UTC")


def test_order_before_the_first_visible_row_is_rejected(tmp_path) -> None:
    s = make_store(tmp_path, dailies=[_daily_rows(VXF, VXF_ROWS[1:])])  # first VX row visible 11-19 14:00
    r = run(ScriptAt(BUY_VX_FROM_ES), "x", cfg(), 1, store=s)
    assert list(r.orders["status"]) == ["rejected"] and r.orders["reason"].iloc[0] == "no_bars_yet"


# ----------------------------------------------------------------------------- settlement and pnl_daily
def test_daily_rows_settle_on_themselves_at_settle_else_close(st, stc) -> None:
    r = run(ScriptAt(BUY_VX_FROM_ES), "x", cfg(), 1, store=st)
    s = r.settlements[(r.settlements["instrument"] == VXF) & (r.settlements["kind"] == "daily")]
    assert list(s["ts"].dt.strftime("%m-%dT%H:%M")) == ["11-15T21:00", "11-18T21:00", "11-19T21:00"]  # 15:00 CST
    assert list(s["settle_price"]) == [16.05, 16.25, 16.70]
    assert list(s["variation_margin"]) == pytest.approx([0.0, 0.0, 200.0]) and list(s["position"]) == [0, 0, 1]
    pos = r.positions[r.positions["instrument"] == VXF]
    assert list(pos["mark"]) == [16.05, 16.25, 16.70, 16.90, 17.00]  # settlement prices; expiry row: close, then the SOQ
    # no settle column value (Databento-like rows): the close is the settlement price
    sc = ScriptAt({T_ES_1118: [Order(VXC, SELL, 1)]})
    r2 = run(sc, "x", cfg(instruments=[ES, {"name": VXC, "table": "futures_daily", "bar_seconds": 86400}], end="2024-11-20"), 1, store=stc)
    s2 = r2.settlements[r2.settlements["instrument"] == VXC]
    assert list(s2["settle_price"]) == [16.00, 16.20, 16.60]
    assert r2.stats["net_pnl"] == pytest.approx(-(16.60 - 16.50) * 1000, abs=1e-8)


def test_session_times_are_configurable_and_dst_aware(tmp_path) -> None:
    rows = [("2024-07-12", 11.90, 12.00, 12.05, 20240717), ("2024-07-15", 12.00, 12.10, 12.20, 20240717),
            ("2024-07-16", 12.30, 12.40, 12.50, 20240717)]
    s = make_store(tmp_path, es=[("2024-07-15T13:30", 5600, 5601, 1), ("2024-07-15T13:31", 5601, 5602, 1)],
                   dailies=[_daily_rows("VX.F.2024-07-17", rows, avail_utc="13:00")])
    spec = {"name": "VX.F.2024-07-17", "table": "futures_daily", "bar_seconds": 86400,
            "session": {"tz": "America/Chicago", "open": "08:30", "settle": "15:15"}}
    r = run(ScriptAt({"2024-07-15T13:31:01": [Order("VX.F.2024-07-17", BUY, 1)]}), "x",
            cfg(instruments=[ES, spec], start="2024-07-12", end="2024-07-16"), 1, store=s)
    assert len(r.fills) == 0  # the 07-16 row is visible 07-17 13:00: a run ending 07-16 never streams it
    rows2 = rows + [("2024-07-17", 12.60, 12.70, 12.80, 20240717)]
    s = make_store(tmp_path / "b", es=[("2024-07-15T13:30", 5600, 5601, 1), ("2024-07-15T13:31", 5601, 5602, 1)],
                   dailies=[_daily_rows("VX.F.2024-07-17", rows2, avail_utc="13:00")])
    r = run(ScriptAt({"2024-07-15T13:31:01": [Order("VX.F.2024-07-17", BUY, 1)]}), "x",
            cfg(instruments=[ES, spec], start="2024-07-12", end="2024-07-18"), 1, store=s)
    f = r.fills
    assert f["ts"].iloc[0] == pd.Timestamp("2024-07-16T13:30:00Z")  # 08:30 CDT
    assert list(r.settlements[r.settlements["instrument"] != ES]["ts"].dt.strftime("%m-%dT%H:%M")) == ["07-12T20:15", "07-15T20:15", "07-16T20:15", "07-17T20:15"]
    assert list(r.settlements[r.settlements["instrument"] != ES]["kind"]) == ["daily", "daily", "daily", "expiry"]
    assert r.stats["net_pnl"] == pytest.approx((12.80 - 12.30) * 1000, abs=1e-8)


def test_pnl_daily_sums_every_instruments_settlement_by_new_york_date(st) -> None:
    sc = {**BUY_VX_FROM_ES, T_VX_1119: [Order(ES, BUY, 1)]}
    r = run(ScriptAt(sc), "x", cfg(), 1, store=st)
    s = r.settlements.assign(day=r.settlements["ts"].dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d"))
    by_day = s.groupby("day")["variation_margin"].sum()
    got = {d.strftime("%Y-%m-%d"): v for d, v in r.pnl_daily.items()}
    assert got == pytest.approx(by_day.to_dict())  # frictionless: settled pnl = variation margin
    assert got["2024-11-20"] == pytest.approx(300.0 + 250.0)  # VX expiry + ES daily settlement on one date
    assert sum(got.values()) + r.stats["pnl_after_last_settlement"] == pytest.approx(r.stats["net_pnl"])
    assert list(r.pnl_daily.index) == sorted(r.pnl_daily.index) and not r.pnl_daily.index.duplicated().any()
    assert r.settlements["ts"].is_monotonic_increasing and r.fills["ts"].is_monotonic_increasing


# ----------------------------------------------------------------------------- accounting identities (B4 mixed)
@pytest.mark.parametrize("frictionless", [True, False])
def test_mixed_book_identities_net_is_the_sum_over_instruments(st, frictionless) -> None:
    sc = {**BUY_VX_FROM_ES, T_VX_1119: [Order(ES, BUY, 2)], "2024-11-21T14:31:01": [Order(ES, SELL, 1)]}
    r = run(ScriptAt(sc), "x", cfg(frictionless=frictionless, costs=STUB), 1, store=st)
    st_ = r.stats
    assert set(st_["pnl_by_instrument"]) == {ES, VXF}
    assert sum(st_["pnl_by_instrument"].values()) == pytest.approx(st_["net_pnl"], abs=1e-6)
    assert sum(st_["gross_by_instrument"].values()) == pytest.approx(st_["gross_pnl"], abs=1e-6)
    assert sum(st_["costs_by_instrument"].values()) == pytest.approx(st_["costs_paid"], abs=1e-6)
    f = r.fills
    for inst in (ES, VXF):
        g = f[f["instrument"] == inst]
        assert st_["costs_by_instrument"][inst] == pytest.approx(float((g["half_spread"] + g["impact"] + g["fees"]).sum()), abs=1e-9)
    assert (st_["costs_paid"] == 0.0) == frictionless
    verify_against_fills(f, 1_000_000.0, {ES: 50.0, VXF: 1000.0}, float(r.cash.iloc[-1]), st_["final_positions"])
    assert st_["final_positions"] == {ES: 1}  # VX cash-settled at expiry


# ----------------------------------------------------------------------------- rolls and expiry per instrument
def test_daily_continuous_series_rolls_at_the_contract_change(stc) -> None:
    """Short 1 VX.c.0 from the 11-18 row's open 16.00 (decided on the ES 11-18 bar... the row is eligible: label
    11-18 00:00 < clock? no: eligible from the 11-19 row, open 16.50). Contract 1 -> 2 on 11-21 while short:
    close leg at the outgoing close 16.90 (ts = 11-20 settle time), open leg at the incoming open 17.90 (ts = 11-21
    session open); the 1.00 jump is not PnL:  pnl = -(16.90 - 16.50) * 1000 - (18.30 - 17.90) * 1000 = -800."""
    r = run(ScriptAt({T_ES_1118: [Order(VXC, SELL, 1)]}), "x",
            cfg(instruments=[ES, {"name": VXC, "table": "futures_daily", "bar_seconds": 86400}], end="2024-11-25"), 1, store=stc)
    assert r.stats["n_roll_held"] == 1 and r.stats["final_positions"] == {VXC: -1}
    assert r.stats["net_pnl"] == pytest.approx(-800.0, abs=1e-8)
    legs = r.fills[r.fills["tag"] == "roll"]
    assert [(t.strftime("%m-%dT%H:%M"), s, p) for t, s, p in zip(legs["ts"], legs["side"], legs["price"])] == \
        [("11-20T21:00", "buy", 16.90), ("11-21T14:30", "sell", 17.90)]
    assert list(legs["contract_id"]) == [1, 2] and (legs["signal_ts"] == pd.Timestamp("2024-11-20T00:00:00Z")).all()


def test_dated_daily_contract_expires_at_the_soq_while_es_stays_open(st) -> None:
    sc = {**BUY_VX_FROM_ES, T_VX_1119: [Order(ES, BUY, 1)], "2024-11-21T14:00:00": [Order(VXF, SELL, 1)]}
    r = run(ScriptAt(sc), "x", cfg(), 1, store=st)
    assert r.stats["n_expiry_settled"] == 1 and r.stats["final_positions"] == {ES: 1}
    ef = r.fills[r.fills["tag"] == "expiry"]
    assert len(ef) == 1 and ef["price"].iloc[0] == 17.00 and ef["ts"].iloc[0] == pd.Timestamp("2024-11-20T21:00:00Z")
    s = r.settlements
    assert list(s[s["kind"] == "expiry"]["variation_margin"]) == pytest.approx([300.0])
    assert "daily" not in list(s[(s["instrument"] == VXF) & (s["ts"] >= "2024-11-20")]["kind"])  # no daily row after the final one
    assert list(r.orders["status"]) == ["filled", "filled", "expired"] and r.orders["reason"].iloc[-1] == "contract_expired"
    assert r.stats["pnl_by_instrument"] == pytest.approx({ES: (5995 - 5950) * 50.0, VXF: (17.00 - 16.50) * 1000})


def test_run_ending_before_the_expiry_carries_the_daily_position(tmp_path, st) -> None:
    dec = "VX.F.2024-12-18"
    s = make_store(tmp_path / "dec", dailies=[_daily_rows(dec, [(d, o, c, se, 20241218) for d, o, c, se, _ in VXF_ROWS])])
    r = run(ScriptAt({T_ES_1118: [Order(dec, BUY, 1)]}), "x",
            cfg(instruments=[ES, {"name": dec, "table": "futures_daily", "bar_seconds": 86400}]), 1, store=s)
    assert r.stats["n_expiry_settled"] == 0 and r.stats["final_positions"] == {dec: 1, }
    assert r.stats["net_pnl"] == pytest.approx((17.00 - 16.50) * 1000, abs=1e-8)  # marked at the last settle
    # a run that ends ON the expiry date of a Cboe-style contract cannot see the SOQ row (visible the next day):
    # the position is never carried silently past expiry, so this is an ExpiryError (end the run a day later)
    from src.backtest.event_driven import ExpiryError
    with pytest.raises(ExpiryError):
        run(ScriptAt(BUY_VX_FROM_ES), "x", cfg(end="2024-11-20"), 1, store=st)


# ----------------------------------------------------------------------------- B2 on a mixed stream
def test_mixed_stream_is_deterministic_and_resumable(st, tmp_path) -> None:
    sc = {**BUY_VX_FROM_ES, T_VX_1119: [Order(ES, BUY, 1)], "2024-11-29T17:59:01": [Order(ES, SELL, 1)]}
    c = cfg(frictionless=False, costs=STUB)
    full = run(ScriptAt(sc), "x", c, 5, store=st)
    assert full.digest() == run(ScriptAt(sc), "x", c, 5, store=st).digest()
    for k in (1, 4, 6, 9, 12):
        ck = run(ScriptAt(sc), "x", c, 5, store=st, stop_after=k)
        assert isinstance(ck, Checkpoint) and ck.step == k
        p = tmp_path / f"ck{k}.pkl"
        ck.save(p)
        res = run(None, "x", c, 5, store=st, resume=Checkpoint.load(p))
        assert res.digest() == full.digest()
        pd.testing.assert_frame_equal(res.positions, full.positions)
        pd.testing.assert_frame_equal(res.settlements, full.settlements)
        pd.testing.assert_frame_equal(res.orders, full.orders)
        assert res.stats == full.stats


# ----------------------------------------------------------------------------- ctx.as_of on a mixed book
def test_ctx_as_of_default_table_is_the_instruments_streamed_table(st) -> None:
    rec: list[tuple[pd.Timestamp, pd.DataFrame, pd.DataFrame]] = []

    class Reader:
        def on_bar(self, ctx: Context) -> None:
            rec.append((ctx.now, ctx.as_of(VXF, ["settle"], lookback="6D"), ctx.as_of(VXF, ["settle"], table="futures_daily")))

    run(Reader(), "x", cfg(), 1, store=st)
    assert len(rec) > 0
    for now, win, full in rec:
        assert (win["available_ts"] <= now).all()
        want = full[full["event_time"] >= now - pd.Timedelta(days=6)].reset_index(drop=True)
        pd.testing.assert_frame_equal(win, want)
    # at the VX 11-19 row event exactly the rows up to 11-19 are visible (the 11-20 row arrives a day later)
    at = [w for now, w, _ in rec if now == pd.Timestamp(T_VX_1119, tz="UTC")][0]
    assert list(at["settle"]) == [16.05, 16.25, 16.70]


# ----------------------------------------------------------------------------- B13 across a mixed book
class Stream:
    """Random orders on both instruments: orders[i] applies to the i-th strategy event."""

    def __init__(self, orders: list[list[tuple]]) -> None:
        self.orders = orders
        self.i = 0

    def on_bar(self, ctx: Context) -> None:
        for inst, side, qty in self.orders[self.i] if self.i < len(self.orders) else []:
            ctx.submit(Order(ES if inst == 0 else VXF, side, qty))
        self.i += 1


order_s = hst.tuples(hst.integers(0, 1), hst.sampled_from([BUY, SELL]), hst.integers(1, 3))
stream_s = hst.lists(hst.lists(order_s, max_size=2), min_size=0, max_size=12)
_STORE: dict[str, Store] = {}


@settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(stream=stream_s, frictionless=hst.booleans(), latency=hst.integers(1, 2))
def test_conservation_holds_on_random_mixed_streams(tmp_path_factory, stream, frictionless, latency) -> None:
    """Σ fills.qty == position per instrument (VX: 0 after its expiry), cash == cash_0 - notional - fees - cost_as_cash,
    net == cash delta + mark-to-market == Σ per-instrument net, Σ pnl_daily + after == net (Account.check() runs after
    every fill and settlement inside the engine)."""
    if "s" not in _STORE:
        _STORE["s"] = make_store(tmp_path_factory.mktemp("mixed"), dailies=[_daily_rows(VXF, VXF_ROWS)])
    c = cfg(frictionless=frictionless, costs=STUB, fill={"latency_bars": latency}, risk={"max_abs_position": 6, "max_order_qty": 3})
    r = run(Stream(stream), "x", c, 1, store=_STORE["s"])
    f = r.fills
    sign = f["side"].map({"buy": 1, "sell": -1})
    pv = f["instrument"].map({ES: 50.0, VXF: 1000.0})
    for inst in (ES, VXF):
        assert int((sign * f["qty"])[f["instrument"] == inst].sum()) == r.stats["final_positions"].get(inst, 0)
    assert r.stats["final_positions"].get(VXF, 0) == 0
    cash = 1_000_000 - float((sign * f["qty"] * f["price"] * pv).sum()) - float(f["fees"].sum()) - float(f["cost_as_cash"].sum())
    assert abs(r.cash.iloc[-1] - cash) < 1e-6
    mtm = sum(q * r.positions[r.positions["instrument"] == i]["mark"].iloc[-1] * {ES: 50.0, VXF: 1000.0}[i]
              for i, q in r.stats["final_positions"].items())
    assert abs(r.stats["net_pnl"] - (cash - 1_000_000 + mtm)) < 1e-6
    assert abs(sum(r.stats["pnl_by_instrument"].values()) - r.stats["net_pnl"]) < 1e-6
    assert abs(float(r.pnl_daily.sum()) + r.stats["pnl_after_last_settlement"] - r.stats["net_pnl"]) < 1e-6
    verify_against_fills(f, 1_000_000.0, {ES: 50.0, VXF: 1000.0}, float(r.cash.iloc[-1]), r.stats["final_positions"])
    assert (f["ts"] > f["order_ts"]).all()
