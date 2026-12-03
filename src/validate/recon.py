"""Dual-source reconciliation (Rubric A10): every difference above the threshold is listed, none is accepted silently.

Pairs (primary vs secondary), both read through ``Store.as_of``:

* ``ES.c.0 / close``: Databento ES.c.0 1m (``bars_1m``) vs the HuggingFace ES continuous 1m file
  (``secondary_bars``, instrument ``ES.c.0@hf``). The daily close of each source is the close of its
  last ``rth`` bar of the (New York) trade date; compared on the days both sources have a bar,
  inside their overlap window (2020-11-17 .. 2024-07-19).
* ``VX.F.* / settle``: Cboe per-contract daily ``Settle`` (``futures_daily``, source cboe.vx_contracts)
  vs the Databento ``futures_stats`` settlement statistic (stat_type 3; per contract and day the last
  message by (event_time, vendor_sequence)).
* ``ES.c.0 / close`` vs the dated contracts ``ES.F.<expiry>`` (``bars_1m``, source
  databento.glbx.es_fut_ohlcv_1m): the vendor's calendar-rolled series must be reproducible from the
  dated table. On every New-York date the contract ES.c.0 holds must be the calendar-rule contract
  (``futures_calendar.es_vendor_front_contract``: earliest expiry on or after the date), and every
  ES.c.0 bar must equal, to the tick, the dated contract's bar with the same label (close; a bar present
  on one side only is a break too). Roll-day bars are compared like any other (the rule holds all day).
  Compared inside the ES.c.0 file's own window (first .. last ES.c.0 bar); dated bars before it (the
  ES.FUT pull starts one session earlier, 2010-06-06 22:00 UTC) are counted in the pair as
  ``secondary_bars_outside_primary_window``, like ``only_secondary_days`` of the HF pair.

* ``options_daily`` vs ``options_eod`` (INFRA-A-000013, root-SPX close / volume on 2022 H2): informational only,
  under ``informational`` (match rates; not a pair, never a break; ``reconcile_options_eod``).
* INFRA-A-000014: ``options_daily`` vs the OptionsDX rows of ``options_eod`` on a monthly session sample
  (``reconcile_optionsdx``) and the OptionsDX vs historicaldata.net overlap (computed by ingest, copied from the
  manifest): informational only.
* INFRA-A-000015: ``rates_daily`` FRED H.15 vs Treasury par curve / bill rates vs the historicaldata.net curve on the
  same tenor, and EFFR vs DFF (``reconcile_rates``, within 1 bp): informational only.
* INFRA-A-000016: ``macro_events`` MACRO.CPI / MACRO.NFP / MACRO.FOMC (macro.release_calendar) vs the ALFRED CPI /
  Employment Situation / FOMC press release dates (``reconcile_alfred``; the ALFRED lists are not stored, ingest copies
  them to the manifest) and the Cboe index files present in both ``cboe_indices/`` and ``cboe_indices_ext/`` (close on
  common dates, from the manifest): informational only.

Output ``<snapshot_id>.recon.json``: ``{snapshot_id, pairs, threshold, breaks, unexplained,
silently_accepted[, informational]}``. A break is explained only with a reason AND a source; unexplained breaks block
snapshot publication (``ingest``). Usage: ``uv run python -m src.validate.recon [--canonical DIR] [--snapshots DIR]``.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.data.store import Store

AS_OF = pd.Timestamp("2199-01-01", tz="UTC")  # "everything ever known"
ES_PRIMARY, ES_SECONDARY = "databento.glbx.es_c0_ohlcv_1m", "hf.khanhpham.es_1m"
ES_DATED = "databento.glbx.es_fut_ohlcv_1m"
VX_PRIMARY, VX_SECONDARY = "cboe.vx_contracts", "databento.xcbf.vx_statistics"
STAT_SETTLEMENT = 3  # Databento StatType.SETTLEMENT_PRICE (matches Cboe Settle on 14,983/14,983 contract-days)

#: ES tick = 0.25 index points. Same-contract closes of two vendors that both derive from CME MDP 3.0
#: must agree to the tick; 1 tick (0.25 pt, ~0.006% of a 4,000 print) is the smallest real price move, so any larger
#: difference is a different print or a different contract, never rounding.
ES_THRESHOLD = 0.25
#: VX settlement: both vendors publish 4 decimals; the VX tick is 0.05. 1e-4 absorbs float
#: noise and 4-dp rounding only; anything larger is a real discrepancy and must be listed.
VX_THRESHOLD = 1e-4

THRESHOLD = {
    "ES.c.0/close": {"abs": ES_THRESHOLD, "unit": "index points", "rule": "1 tick (0.25 pt)",
                     "justification": "closes of the same contract can only differ by whole ticks; <= 1 tick tolerates a "
                                      "one-print disagreement, > 1 tick is a different print or contract"},
    "VX/settle": {"abs": VX_THRESHOLD, "unit": "index points", "rule": "1e-4 (4-decimal rounding)",
                  "justification": "both vendors publish the same CFE settlement to 4 decimals; the VX tick is 0.05, "
                                   "so 1e-4 only absorbs rounding/float noise"},
    "ES.c.0/dated": {"abs": ES_THRESHOLD, "unit": "index points", "rule": "1 tick (0.25 pt) per 1-minute bar close; "
                     "contract identity exact",
                     "justification": "ES.c.0 and the ES.FUT dated file come from the same GLBX.MDP3 feed, so the bar "
                                      "of the held contract must be identical; the calendar-roll rule must name the "
                                      "held contract on every date"},
}

_ES_ROLL_REASON = ("different front-month contract on this trade date: Databento ES.c.0 rolls on a calendar rule, the "
                   "HuggingFace series rolls on its own schedule, so the last RTH close belongs to different "
                   "expiries (contract_id primary={p}, secondary={s}) and differs by the calendar spread")
_ES_ROLL_SOURCE = ("raw files databento/es_c0_ohlcv-1m_2010-2026.parquet (instrument_id) and "
                   "huggingface/Khanhpham1992_es-futures-1m__es_continuous_1m.parquet (instrument_id), canonical "
                   "contract_id of bars_1m / secondary_bars on that day; Databento continuous-contract symbology "
                   "https://databento.com/docs/standards-and-conventions/symbology (calendar roll '.c.0')")


def _round(x: float | None) -> float | None:
    return None if x is None or pd.isna(x) else round(float(x), 6)


def _es_daily(df: pd.DataFrame) -> pd.DataFrame:
    """Last ``rth`` bar of each New-York trade date: close, contract_id, bar time."""
    r = df[df["session_phase"].astype(str) == "rth"]
    day = r["event_time"].dt.tz_convert("America/New_York").dt.date
    g = r.assign(day=day).sort_values("event_time", kind="mergesort").groupby("day").last()
    return g[["event_time", "close", "contract_id"]]


def reconcile_es(store: Store) -> tuple[dict, list[dict]]:
    cols = ["close", "contract_id", "session_phase"]
    b = store.as_of(AS_OF, ["ES.c.0@hf"], cols, table="secondary_bars")
    lo, hi = b["event_time"].min(), b["event_time"].max()
    a = store.as_of(AS_OF, ["ES.c.0"], cols, table="bars_1m")
    a = a[(a["event_time"] >= lo) & (a["event_time"] <= hi)]
    da, db = _es_daily(a), _es_daily(b)
    both = da.index.intersection(db.index)
    breaks: list[dict] = []
    diff = (db.loc[both, "close"] - da.loc[both, "close"]).to_numpy()
    exceed = np.flatnonzero(np.abs(diff) > ES_THRESHOLD)
    for i in exceed:
        day = both[i]
        pc, sc = int(da.loc[day, "contract_id"]), int(db.loc[day, "contract_id"])
        explained = pc != sc
        breaks.append({
            "instrument": "ES.c.0", "day": str(day), "field": "close",
            "primary": _round(da.loc[day, "close"]), "secondary": _round(db.loc[day, "close"]), "diff": _round(diff[i]),
            "explained": explained,
            "reason": _ES_ROLL_REASON.format(p=pc, s=sc) if explained else "",
            "source": _ES_ROLL_SOURCE if explained else "",
            "primary_contract_id": pc, "secondary_contract_id": sc,
        })
    pair = {"primary": ES_PRIMARY, "secondary": ES_SECONDARY, "instrument": "ES.c.0", "field": "close",
            "n_days": int(len(da.index.union(db.index))), "n_compared": int(len(both)),
            "window": [str(lo.date()), str(hi.date())], "only_primary_days": int(len(da.index.difference(db.index))),
            "only_secondary_days": int(len(db.index.difference(da.index))),
            "n_exceed_threshold": int(len(exceed)), "threshold": ES_THRESHOLD}
    return pair, breaks


def reconcile_vx(store: Store) -> tuple[dict, list[dict]]:
    vxf = [i for i in store.instruments("futures_stats") if i.startswith("VX.F.")]
    cb = store.as_of(AS_OF, vxf, ["settle"], table="futures_daily")
    cb = cb[cb["source"] == VX_PRIMARY]
    st = store.as_of(AS_OF, vxf, ["stat_type", "price", "vendor_sequence"], table="futures_stats")
    st = st[(st["source"] == VX_SECONDARY) & (st["stat_type"] == STAT_SETTLEMENT)]
    st = st.assign(day=st["event_time"].dt.tz_convert("UTC").dt.date)
    st = st.sort_values(["event_time", "vendor_sequence"], kind="mergesort").groupby(["instrument_id", "day"]).last()
    cb = cb.assign(day=cb["event_time"].dt.tz_convert("UTC").dt.date).set_index(["instrument_id", "day"])["settle"]
    cb = cb[~cb.index.duplicated(keep="last")]
    sec = st["price"]
    prim = cb.reindex(sec.index)  # NaN where Cboe has no row/settle for a day Databento settled
    both = prim.notna() & sec.notna()
    breaks: list[dict] = []
    d = (sec - prim)
    mask = (~both) | (d.abs() > VX_THRESHOLD)
    for (inst, day), p, s_, dd in zip(sec.index[mask], prim[mask], sec[mask], d[mask]):
        missing = pd.isna(p)
        breaks.append({"instrument": inst, "day": str(day), "field": "settle", "primary": _round(p), "secondary": _round(s_),
                       "diff": None if missing else _round(dd), "explained": False, "reason": "", "source": ""})
    pair = {"primary": VX_PRIMARY, "secondary": VX_SECONDARY, "instrument": "VX.F.*", "field": "settle",
            "n_days": int(len(sec)), "n_compared": int(both.sum()), "n_contracts": int(sec.index.get_level_values(0).nunique()),
            "n_exceed_threshold": int(mask.sum()), "threshold": VX_THRESHOLD}
    return pair, breaks


def _fresh(store: Store) -> Store:
    """A new Store on the same root (empty slice cache) when ``store`` is a real Store; test doubles are reused."""
    return Store(store.root) if isinstance(store, Store) else store


def reconcile_es_dated(store: Store) -> tuple[dict, list[dict]]:
    """ES.c.0 (calendar-rolled continuous) vs the dated contracts it is spliced from (see module doc)."""
    from src.data.futures_calendar import ES_FUT_PREFIX, es_vendor_front_contract, expiry_of

    cols = ["close", "contract_id"]
    # the shared store already caches ES.c.0 (pair 1); a private Store per dated contract keeps only one
    # contract's slice in memory at a time (the shared store would cache all 65: ~7M rows)
    c0 = store.as_of(AS_OF, ["ES.c.0"], cols, table="bars_1m")[["event_time", *cols]]
    c0 = c0.assign(day=c0["event_time"].dt.tz_convert("America/New_York").dt.date)
    lo, hi = c0["event_time"].min(), c0["event_time"].max()
    dated_ids = [i for i in store.instruments("bars_1m") if i.startswith(ES_FUT_PREFIX)]
    breaks: list[dict] = []
    n_bars = n_days = n_outside = 0
    roll_days: set = set()
    held_by_rule = c0["day"].map(es_vendor_front_contract)
    unmatched_ids: set[int] = set(c0["contract_id"].astype(int))
    for inst in sorted(dated_ids):
        want = c0[held_by_rule == inst]
        if want.empty:
            continue
        d = _fresh(store).as_of(AS_OF, [inst], cols, table="bars_1m")[["event_time", *cols]]
        vendor_id = int(d["contract_id"].iloc[0])
        unmatched_ids.discard(vendor_id)
        days = sorted(set(want["day"]))
        n_days += len(days)
        d = d[d["event_time"].dt.tz_convert("America/New_York").dt.date.isin(set(days))]
        outside = (d["event_time"] < lo) | (d["event_time"] > hi)
        n_outside += int(outside.sum())
        d = d[~outside]
        # (1) roll calendar: every ES.c.0 bar on these days carries this contract
        wrong = want[want["contract_id"].astype(int) != vendor_id]
        for day, g in wrong.groupby("day"):
            breaks.append({"instrument": "ES.c.0", "day": str(day), "field": "contract_id", "primary": int(g["contract_id"].iloc[0]),
                           "secondary": vendor_id, "diff": None, "explained": False, "reason": "", "source": "",
                           "kind": "roll_calendar", "rule_contract": inst, "bars": int(len(g))})
        wrong_days = set(wrong["day"])
        want = want[(want["contract_id"].astype(int) == vendor_id) & ~want["day"].isin(wrong_days)]
        d = d[~d["event_time"].dt.tz_convert("America/New_York").dt.date.isin(wrong_days)]
        # (2) bar level (days without a roll break): same label -> same close (to the tick); one-sided bars are breaks
        m = want[["event_time", "day", "close"]].merge(d[["event_time", "close"]], on="event_time", how="outer",
                                                       suffixes=("_c0", "_dated"), indicator="side")
        both = m["side"] == "both"
        n_bars += int(both.sum())
        diff = (m["close_dated"] - m["close_c0"]).abs()
        bad = m[(~both) | (diff > ES_THRESHOLD)]
        for row in bad.itertuples(index=False):
            side = {"left_only": "missing_in_dated", "right_only": "missing_in_c0", "both": "close"}[str(row.side)]
            ts = pd.Timestamp(row.event_time)
            breaks.append({"instrument": "ES.c.0", "day": str(ts.tz_convert("America/New_York").date()), "field": "close",
                           "bar": ts.isoformat(), "primary": _round(row.close_c0), "secondary": _round(row.close_dated),
                           "diff": None if side != "close" else _round(row.close_dated - row.close_c0),
                           "explained": False, "reason": "", "source": "", "kind": side, "dated_contract": inst})
        roll_days.add(expiry_of(inst))
    if unmatched_ids:
        for cid in sorted(unmatched_ids):
            g = c0[c0["contract_id"].astype(int) == cid]
            breaks.append({"instrument": "ES.c.0", "day": str(g["day"].iloc[0]), "field": "contract_id", "primary": cid,
                           "secondary": None, "diff": None, "explained": False, "reason": "", "source": "",
                           "kind": "contract_not_in_dated_table", "bars": int(len(g))})
    pair = {"primary": ES_PRIMARY, "secondary": ES_DATED, "instrument": "ES.c.0", "field": "close",
            "n_days": n_days, "n_days_note": "New-York calendar dates with an ES.c.0 bar (Sunday evenings included)",
            "n_compared": n_bars, "n_contracts": int(len(dated_ids)),
            "window": [str(lo), str(hi)], "secondary_bars_outside_primary_window": n_outside,
            "rule": "ES.c.0 holds, on New-York date D, the dated contract with the earliest expiry >= D "
                    "(futures_calendar.es_vendor_front_contract); its bars equal that contract's bars to the tick",
            "n_exceed_threshold": int(len(breaks)), "threshold": ES_THRESHOLD}
    return pair, breaks


#: options_eod vs options_daily (INFRA-A-000013): SPX option tick is 0.05 below 3.00 and 0.10 above; 0.05 = one tick
OPTION_TICK = 0.05
OPT_DAILY, OPT_EOD = "databento.opra.spx_ohlcv_1d", "historicaldata.options_eod"
#: INFRA-A-000014: OptionsDX EOD rows in options_eod (vendor last at 16:00 ET, can be stale)
OPT_ODX = "optionsdx.options_eod"
#: sample of sessions for options_daily vs OptionsDX: the 10th calendar day of every month (or the next session in
#: the OptionsDX data), contracts expiring within ODX_SAMPLE_DTE days of the session (the traded front of the chain)
ODX_SAMPLE_DAY = 10
ODX_SAMPLE_DTE = 45


def _qs(x: pd.Series) -> dict:
    if not len(x):
        return {}
    q = np.quantile(x.to_numpy(dtype="float64"), [0.5, 0.9, 0.99, 1.0])
    return {"p50": _round(q[0]), "p90": _round(q[1]), "p99": _round(q[2]), "max": _round(q[3])}


def reconcile_options_eod(store: Store, first_session: str | None = None) -> dict | None:
    """Informational second-source comparison of ``options_daily`` (Databento OPRA ohlcv-1d, primary) against
    ``options_eod`` (historicaldata.net EOD, secondary) on the root-SPX contracts (``SPXO.SPX.*``, ids identical in
    both tables) over the options_eod window: per (contract, date) the daily close and volume. NOT a gate pair:
    the two vendors build different bars (Databento's UTC-day bar includes Global Trading Hours prints and every
    trade; the EOD vendor publishes a close only when its volume gate and a second trade record agree, README 5.6),
    so differences are expected and are reported as match rates, never explained away row by row. Returns None
    when either table is absent. ``first_session`` (the historicaldata.net first quote date, from the manifest) limits
    the read to contracts expiring on or after it; INFRA-A-000014 put 14 years of OptionsDX rows on the same ids."""
    if not {"options_daily", "options_eod"} <= set(store.tables()):
        return None
    # INFRA-A-000014: options_eod also holds the OptionsDX rows (2010-2023); this comparison stays on the
    # historicaldata.net rows (expiries from its first session on, rows of that source only)
    eod_ids = [i for i in store.instruments("options_eod")
               if i.startswith("SPXO.SPX.") and (first_session is None or i.split(".")[2] >= first_session)]
    if not eod_ids:
        return None
    e = store.as_of(AS_OF, eod_ids, ["close", "volume"], table="options_eod")
    e = e[e["source"] == OPT_EOD].reset_index(drop=True)
    if e.empty:
        return None
    lo, hi = e["event_time"].min(), e["event_time"].max()
    daily_ids = [i for i in store.instruments("options_daily")
                 if i.startswith("SPXO.SPX.") and i.split(".")[2] >= str(lo.date())]
    d = store.as_of(AS_OF, daily_ids, ["close", "volume"], table="options_daily")
    d = d[(d["event_time"] >= lo) & (d["event_time"] <= hi)]
    e_tr = e[e["volume"].fillna(0) > 0]
    m = d[["instrument_id", "event_time", "close", "volume"]].merge(
        e_tr[["instrument_id", "event_time", "close", "volume"]], on=["instrument_id", "event_time"], how="outer",
        suffixes=("_p", "_s"), indicator="side")
    both = m[m["side"] == "both"].copy()
    only_p, only_s = m[m["side"] == "left_only"], m[m["side"] == "right_only"]
    in_eod = only_p.merge(e[["instrument_id", "event_time"]], on=["instrument_id", "event_time"], how="inner")
    vdiff = (both["volume_s"].astype("float64") - both["volume_p"].astype("float64"))
    wc = both[both["close_s"].notna()].copy()
    wc["diff"] = wc["close_s"].astype("float64") - wc["close_p"].astype("float64")
    ad = wc["diff"].abs()
    worst = wc.assign(ad=ad).sort_values(["ad", "instrument_id", "event_time"], ascending=[False, True, True]).head(10)
    n_both = int(len(both))
    return {
        "primary": OPT_DAILY, "secondary": OPT_EOD, "instrument": "SPXO.SPX.*", "fields": ["close", "volume"],
        "gate": False,
        "window": [str(lo.date()), str(hi.date())],
        "unit": "contract-days (contract, UTC date for options_daily / quote_date for options_eod)",
        "primary_contract_days": int(len(d)), "secondary_traded_contract_days": int(len(e_tr)),
        "secondary_contract_days_all": int(len(e)),
        "both_traded": n_both,
        "primary_only": int(len(only_p)),
        "primary_only_with_secondary_row_volume_0": int(len(in_eod)),
        "secondary_only": int(len(only_s)),
        "volume_equal": int((vdiff == 0).sum()),
        "volume_match_rate": (int((vdiff == 0).sum()) / n_both) if n_both else None,
        "volume_secondary_minus_primary": {"lt0": int((vdiff < 0).sum()), "gt0": int((vdiff > 0).sum()), "abs": _qs(vdiff.abs())},
        "close_compared": int(len(wc)),
        "close_secondary_null_on_traded_day": int(both["close_s"].isna().sum()),
        "close_exact": int((ad <= 1e-9).sum()),
        "close_exact_rate": (int((ad <= 1e-9).sum()) / len(wc)) if len(wc) else None,
        "close_within_1_tick": int((ad <= OPTION_TICK + 1e-9).sum()),
        "close_within_1_tick_rate": (int((ad <= OPTION_TICK + 1e-9).sum()) / len(wc)) if len(wc) else None,
        "close_abs_diff": _qs(ad),
        "largest_close_differences": [
            {"instrument": r.instrument_id, "day": str(r.event_time.date()), "primary": _round(r.close_p),
             "secondary": _round(r.close_s), "diff": _round(r.diff), "primary_volume": int(r.volume_p),
             "secondary_volume": int(r.volume_s)} for r in worst.itertuples(index=False)],
        "rule": ("join on (instrument_id, date); a contract-day is traded in options_daily when it has a row (OPRA prints "
                 "a bar only on a trade) and in options_eod when volume > 0; close compared where both traded and the EOD "
                 "close is present; quarantined options_eod rows are not in the store and count as primary_only"),
        "why_not_a_gate": ("different bar definitions (UTC-day OPRA bar incl. GTH vs the EOD vendor's regular-session "
                           "record with its own close/volume gates); a per-row 'explanation' would be invented, so "
                           "the comparison is reported as rates (INFRA-A-000013 brief: document, do not force)"),
    }


def reconcile_optionsdx(store: Store) -> dict | None:
    """Informational: ``options_daily`` (Databento OPRA ohlcv-1d, primary) against the OptionsDX rows of
    ``options_eod`` (root SPX, ids identical) on a sample of sessions (``ODX_SAMPLE_DAY`` of each month inside both
    tables, contracts with at most ``ODX_SAMPLE_DTE`` days to expiry). Close = the vendor's 16:00 ET last (it can be days
    old), so it is compared only where the vendor volume that day is > 0; volume where both traded. Not a gate."""
    if not {"options_daily", "options_eod"} <= set(store.tables()):
        return None
    daily_ids = [i for i in store.instruments("options_daily") if i.startswith("SPXO.SPX.")]
    eod_ids = set(i for i in store.instruments("options_eod") if i.startswith("SPXO.SPX."))
    if not daily_ids or not eod_ids:
        return None
    first = min(i.split(".")[2] for i in daily_ids)
    months = pd.period_range(pd.Timestamp(first).to_period("M"), pd.Timestamp("2023-12-31").to_period("M"), freq="M")
    rows_p, rows_s, days = [], [], []
    for mth in months:
        d0 = (mth.to_timestamp() + pd.Timedelta(days=ODX_SAMPLE_DAY - 1)).date()
        exp_hi = (pd.Timestamp(d0) + pd.Timedelta(days=ODX_SAMPLE_DTE + 7)).date().isoformat()
        ids = sorted(i for i in eod_ids if d0.isoformat() <= i.split(".")[2] <= exp_hi)
        if not ids:
            continue
        e = store.as_of(AS_OF, ids, ["close", "volume"], table="options_eod")
        e = e[(e["source"] == OPT_ODX) & (e["event_time"].dt.date >= d0)]
        if e.empty:
            continue
        day = e["event_time"].min()
        e = e[e["event_time"] == day]
        e = e[[(pd.Timestamp(i.split(".")[2]).date() - day.date()).days <= ODX_SAMPLE_DTE for i in e["instrument_id"]]]
        d = store.as_of(AS_OF, sorted(set(e["instrument_id"]) & set(daily_ids)), ["close", "volume"], table="options_daily")
        d = d[d["event_time"] == day]
        rows_s.append(e[["instrument_id", "event_time", "close", "volume"]])
        rows_p.append(d[["instrument_id", "event_time", "close", "volume"]])
        days.append(str(day.date()))
    if not days:
        return None
    e = pd.concat(rows_s, ignore_index=True)
    d = pd.concat(rows_p, ignore_index=True)
    m = d.merge(e, on=["instrument_id", "event_time"], how="outer", suffixes=("_p", "_s"), indicator="side")
    both = m[m["side"] == "both"]
    s_traded = m["volume_s"].fillna(0) > 0
    bt = both[both["volume_s"].fillna(0) > 0]
    vdiff = bt["volume_s"].astype("float64") - bt["volume_p"].astype("float64")
    wc = bt[bt["close_s"].notna()]
    ad = (wc["close_s"].astype("float64") - wc["close_p"].astype("float64")).abs()
    stale = m[(m["side"] == "right_only") & m["close_s"].notna() & ~s_traded]
    n = int(len(bt))
    return {
        "primary": OPT_DAILY, "secondary": OPT_ODX, "instrument": "SPXO.SPX.*", "fields": ["close", "volume"],
        "gate": False, "sessions": days,
        "sample_rule": (f"per month the first OptionsDX session on or after day {ODX_SAMPLE_DAY}, root-SPX contracts "
                        f"with <= {ODX_SAMPLE_DTE} days to expiry"),
        "primary_contract_days": int(len(d)), "secondary_contract_days": int(len(e)),
        "secondary_traded_contract_days": int((e["volume"].fillna(0) > 0).sum()),
        "both_rows_secondary_traded": n,
        "primary_only": int((m["side"] == "left_only").sum()),
        "secondary_traded_without_primary_row": int(((m["side"] == "right_only") & s_traded).sum()),
        "secondary_last_without_volume": int(len(stale)),
        "volume_equal": int((vdiff == 0).sum()), "volume_match_rate": (int((vdiff == 0).sum()) / n) if n else None,
        "volume_secondary_minus_primary": {"lt0": int((vdiff < 0).sum()), "gt0": int((vdiff > 0).sum()), "abs": _qs(vdiff.abs())},
        "close_compared": int(len(wc)),
        "close_exact": int((ad <= 1e-9).sum()), "close_exact_rate": (int((ad <= 1e-9).sum()) / len(wc)) if len(wc) else None,
        "close_within_1_tick_rate": (int((ad <= OPTION_TICK + 1e-9).sum()) / len(wc)) if len(wc) else None,
        "close_abs_diff": _qs(ad),
        "why_not_a_gate": ("the OptionsDX record is a 16:00 ET snapshot whose 'last' is the latest trade the vendor holds "
                           "(16:00-16:15 trades and GTH prints are in the OPRA UTC-day bar, not in it); differences are "
                           "expected and reported as rates (INFRA-A-000014 brief: do not force)"),
    }


RATES_TABLE = "rates_daily"
RATES_HDN = "historicaldata.rates"
#: INFRA-A-000015: 1 bp = 0.01 percentage points (rates_daily.rate_pct is in percent); the sources print 2 decimals
RATES_TOLERANCE_PCT = 0.01
#: (label, instrument A, instrument B); FRED republishes Treasury's par curve as H.15 CMT and Treasury's bill rates as
#: the H.15 secondary-market bill rates; EFFR vs DFF on EFFR business days
RATES_PAIRS: tuple[tuple[str, str, str], ...] = (
    *((f"fred_cmt_vs_treasury_par/{t}", f"RATES.USD.CMT.{t}", f"RATES.USD.PAR.{t}")
      for t in ("1M", "3M", "6M", "1Y", "2Y", "5Y", "10Y", "30Y")),
    *((f"treasury_par_vs_historicaldata/{t}", f"RATES.USD.PAR.{t}", f"RATES.USD.{t}")
      for t in ("1M", "3M", "1Y", "2Y", "5Y", "10Y", "30Y")),
    *((f"fred_tbill_vs_treasury_bill_bdr/{a}", f"RATES.USD.TBILL.{a}", f"RATES.USD.BILL.{b}.BDR")
      for a, b in (("4W", "4W"), ("3M", "13W"), ("6M", "26W"), ("1Y", "52W"))),
    ("fred_effr_vs_dff", "RATES.USD.EFFR", "RATES.USD.DFF"),
)
#: the headline three-way check of the INFRA-A-000015 brief (DGS3MO vs Treasury par 3M vs the vendor curve, 2022 H2)
RATES_HEADLINE = ("RATES.USD.CMT.3M", "RATES.USD.PAR.3M", "RATES.USD.3M")


def compare_rate_series(a: pd.DataFrame, b: pd.DataFrame, tol: float = RATES_TOLERANCE_PCT) -> dict:
    """Two (event_time, rate_pct) frames -> agreement on their common dates: counts, equal within ``tol`` (percent),
    max |diff| in bp and up to 5 of the largest differences. Dates on one side only are counted, not compared."""
    a = a[["event_time", "rate_pct"]].drop_duplicates("event_time", keep="last")
    b = b[["event_time", "rate_pct"]].drop_duplicates("event_time", keep="last")
    m = a.merge(b, on="event_time", how="outer", suffixes=("_a", "_b"), indicator="side")
    both = m[m["side"] == "both"].copy()
    both["d"] = (both["rate_pct_a"] - both["rate_pct_b"]).astype("float64")
    ad = both["d"].abs()
    within = int((ad <= tol + 1e-9).sum())
    worst = both.assign(ad=ad).sort_values(["ad", "event_time"], ascending=[False, True]).head(5)
    return {
        "common_days": int(len(both)), "only_a": int((m["side"] == "left_only").sum()),
        "only_b": int((m["side"] == "right_only").sum()),
        "first": str(both["event_time"].min().date()) if len(both) else None,
        "last": str(both["event_time"].max().date()) if len(both) else None,
        "equal_exact": int((ad <= 1e-9).sum()), "within_1bp": within,
        "within_1bp_rate": (within / len(both)) if len(both) else None,
        "max_abs_diff_bp": _round(float(ad.max()) * 100.0) if len(both) else None,
        "largest_differences": [{"day": str(r.event_time.date()), "a": _round(r.rate_pct_a), "b": _round(r.rate_pct_b),
                                 "diff_bp": _round(r.d * 100.0)} for r in worst.itertuples(index=False) if r.ad > 1e-9],
    }


def reconcile_rates(store: Store) -> dict | None:
    """Informational A10 block for ``rates_daily`` (INFRA-A-000015): FRED vs Treasury vs historicaldata.net on the same
    tenor, compared on common dates (within 1 bp). Not a gate pair: published numbers of the same official series, but
    vintages may differ (FRED shows the current vintage; Treasury occasionally revises a day). None when the table or
    the FRED / Treasury rows are absent."""
    if RATES_TABLE not in store.tables():
        return None
    ids = set(store.instruments(RATES_TABLE))
    want = sorted({i for _, x, y in RATES_PAIRS for i in (x, y)} & ids)
    if not any(i.startswith(("RATES.USD.CMT.", "RATES.USD.PAR.")) for i in want):
        return None
    r = store.as_of(AS_OF, want, ["rate_pct"], table=RATES_TABLE)
    by = {k: g for k, g in r.groupby("instrument_id", sort=True)}
    pairs = {}
    for label, x, y in RATES_PAIRS:
        if x in by and y in by:
            pairs[label] = {"a": x, "b": y, **compare_rate_series(by[x], by[y])}
    out: dict = {"gate": False, "table": RATES_TABLE, "tolerance_pct": RATES_TOLERANCE_PCT, "unit": "percent; diffs in bp",
                 "pairs": pairs}
    if all(i in by for i in RATES_HEADLINE):
        h = by[RATES_HEADLINE[2]]
        h = h[h["source"] == RATES_HDN]
        lo, hi = h["event_time"].min(), h["event_time"].max()
        win = [g[(g["event_time"] >= lo) & (g["event_time"] <= hi)] for g in (by[RATES_HEADLINE[0]], by[RATES_HEADLINE[1]])]
        three = win[0][["event_time", "rate_pct"]].merge(win[1][["event_time", "rate_pct"]], on="event_time",
                                                         suffixes=("_fred", "_par")).merge(
            h[["event_time", "rate_pct"]].rename(columns={"rate_pct": "rate_pct_hdn"}), on="event_time")
        spread = three[["rate_pct_fred", "rate_pct_par", "rate_pct_hdn"]].max(axis=1) - \
            three[["rate_pct_fred", "rate_pct_par", "rate_pct_hdn"]].min(axis=1)
        out["headline_3m_2022h2"] = {
            "instruments": list(RATES_HEADLINE), "window": [str(lo.date()), str(hi.date())],
            "days_all_three": int(len(three)), "days_all_within_1bp": int((spread <= RATES_TOLERANCE_PCT + 1e-9).sum()),
            "days_all_equal": int((spread <= 1e-9).sum()),
            "max_spread_bp": _round(float(spread.max()) * 100.0) if len(three) else None,
            "vendor_days_without_fred_or_par": int(len(h) - len(three)),
        }
    out["why_not_a_gate"] = ("FRED republishes Treasury's numbers and the vendor curve is Treasury's, so agreement is "
                             "expected; a difference is a vintage revision to report, not a break with a per-row reason "
                             "(INGEST-PLAN A10 table)")
    return out


MACRO_TABLE = "macro_events"
ALFRED_SOURCE = "alfred.release_dates"
CBOE_INDEX_SOURCE = "cboe.index_history"


#: ALFRED rid 101 (FOMC press release) lists one date in 2008, none in 2009-2013 and every business day from
#: 2014-04-03: the FOMC comparison is also reported on that dense window (where it is weak evidence: any weekday
#: decision date matches)
ALFRED_FOMC_DENSE_FROM = "2014-04-03"


def compare_release_dates(calendar: list[str], alfred: list[str], start: str | None = None) -> dict:
    """Release dates (ISO strings, New-York dates) of one event type in the calendar vs ALFRED, inside the overlap
    window [max(first, start), min(last)]: counts, the share of calendar dates ALFRED also lists (``equality_rate``)
    and up to 10 dates on either side only."""
    a, b = sorted(set(calendar)), sorted(set(alfred))
    if not a or not b:
        return {"calendar_dates": len(a), "alfred_dates": len(b), "common": 0, "equality_rate": None}
    lo, hi = max(a[0], b[0], start or ""), min(a[-1], b[-1])
    wa = {d for d in a if lo <= d <= hi}
    wb = {d for d in b if lo <= d <= hi}
    common = wa & wb
    return {
        "window": [lo, hi], "calendar_dates": len(wa), "alfred_dates": len(wb), "common": len(common),
        "only_calendar": len(wa - wb), "only_alfred": len(wb - wa),
        "equality_rate": (len(common) / len(wa)) if wa else None,
        "only_calendar_dates": sorted(wa - wb)[:10], "only_alfred_dates": sorted(wb - wa)[:10],
    }


def reconcile_alfred(store: Store, manifest: dict | None) -> dict | None:
    """Informational A10 block (INFRA-A-000016): the macro.release_calendar dates of MACRO.CPI / MACRO.NFP /
    MACRO.FOMC (New-York date of ``event_ts``, read through ``Store.as_of``) vs the ALFRED release dates copied by
    ingest into ``manifest.sources[alfred.release_dates].reader.a10_reference_dates``. For FOMC the ALFRED list (rid
    101) is every FOMC press release, so only ``equality_rate`` (calendar decisions ALFRED also lists) is meaningful;
    ``only_alfred`` counts other press releases. None when the table or the note is absent."""
    ref = ((((manifest or {}).get("sources") or {}).get(ALFRED_SOURCE) or {}).get("reader") or {}).get("a10_reference_dates")
    if not ref or MACRO_TABLE not in store.tables():
        return None
    ids = sorted(set(ref) & set(store.instruments(MACRO_TABLE)))
    if not ids:
        return None
    df = store.as_of(AS_OF, ids, ["event_ts"], table=MACRO_TABLE)
    df = df[df["source"] != ALFRED_SOURCE]
    ny = pd.to_datetime(df["event_ts"], utc=True).dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")
    by = {iid: ny[df["instrument_id"] == iid].tolist() for iid in ids}
    pairs = {iid: compare_release_dates(by[iid], ref[iid]) for iid in ids}
    if "MACRO.FOMC" in by:
        pairs[f"MACRO.FOMC from {ALFRED_FOMC_DENSE_FROM}"] = compare_release_dates(by["MACRO.FOMC"], ref["MACRO.FOMC"],
                                                                                   ALFRED_FOMC_DENSE_FROM)
    return {
        "gate": False, "table": MACRO_TABLE, "key": "release date (America/New_York)",
        "pairs": pairs,
        "why_not_a_gate": ("ALFRED republishes the agencies' release dates (the macro calendar was compiled from the same "
                           "agencies); a difference is a dating question to report, not a break with a per-row reason. "
                           "ALFRED rid 101 lists one date in 2008, none in 2009-2013 and every business day from 2014-04-03, so the "
                           "FOMC pair is weak evidence (INGEST-PLAN A10 table)"),
    }


DIV_FUND_TABLE = "fundamentals_monthly"
DIV_CORP_TABLE = "corporate_actions"
SHILLER_CURRENT = "SHILLER.SP500"
SHILLER_YALE = "SHILLER.SP500@2023-09"
SPY_ID = "ETF.SPY"
#: INFRA-A-000018 A10 window (observation months) and tolerances, fixed before the numbers were looked at
DIV_FIRST_MONTH, DIV_LAST_MONTH = "2010-01", "2025-06"
#: Shiller P = monthly mean of daily S&P closes (INGEST-PLAN: within 0.1 %); the store's SPX daily close is the close of
#: the last RTH 1-minute bar (15:59 ET label), not the official print
TOL_PRICE_REL = 0.001
#: Shiller GS10 = FRED GS10 = monthly mean of DGS10 (INGEST-PLAN: within 1 bp)
TOL_GS10_BP = 1.0
#: SPY trailing-12-month cash dividends x 10 / P vs Shiller D / P: SPY ~ SPX / 10, pays dividends net of its 9.45 bp
#: expense ratio, quarterly in arrears, vs Shiller's monthly interpolation of S&P's index dividends
TOL_SPY_YIELD_BP = 25.0
#: option-implied q = r(3M T-bill, continuous) - (r - q)(parity forward, ~30 d SPX AM monthly): the box / financing rate
#: sits 35-65 bp above T-bills (R-Papers-030), which biases q_implied DOWN, and a monthly snapshot is noisy
TOL_IMPLIED_Q_BP = 50.0
SPY_SPX_SCALE = 10.0
TBILL_3M_ID = "RATES.USD.TBILL.3M"
CMT_10Y_ID = "RATES.USD.CMT.10Y"
#: parity-forward expiry rule: the SPX AM monthly expiry with days-to-expiry nearest 30 inside [15, 60]; the chain date
#: is the last quote date of the month (within its last 7 calendar days) on which that expiry has rows
IMPLIED_DTE_TARGET, IMPLIED_DTE_MIN, IMPLIED_DTE_MAX = 30, 15, 60


def spx_daily_closes(store: Store) -> pd.Series:
    """New-York date -> close of the last RTH 1-minute SPX bar of that session (``bars_1m`` instrument SPX)."""
    b = store.as_of(AS_OF, ["SPX"], ["close", "session_phase"], table="bars_1m")
    b = b[b["session_phase"].astype(str) == "rth"]
    if b.empty:
        return pd.Series(dtype="float64")
    day = pd.to_datetime(b["event_time"], utc=True).dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")
    last = b.assign(day=day.to_numpy()).sort_values("event_time").groupby("day", sort=True)["close"].last()
    return last.astype("float64")


def compare_monthly(a: pd.Series, b: pd.Series, tol: float, kind: str) -> dict:
    """Two month-indexed ('YYYY-MM') series -> agreement on common months. ``kind`` 'rel': |a / b - 1| <= tol;
    'bp': |a - b| * 100 <= tol (inputs in percent, tol in bp); 'bp_decimal': |a - b| * 1e4 <= tol (decimal yields)."""
    m = pd.concat({"a": a, "b": b}, axis=1).dropna()
    if m.empty:
        return {"common_months": 0, "within_tol": 0, "within_tol_rate": None}
    if kind == "rel":
        d = m["a"] / m["b"] - 1.0
        unit = "relative"
    elif kind == "bp":
        d = (m["a"] - m["b"]) * 100.0
        unit = "bp"
    else:
        d = (m["a"] - m["b"]) * 1e4
        unit = "bp"
    ad = d.abs()
    within = int((ad <= tol + 1e-12).sum())
    worst = ad.sort_values(ascending=False).head(5)
    out = {
        "common_months": int(len(m)), "first": str(m.index.min()), "last": str(m.index.max()), "unit": unit,
        "tolerance": tol, "within_tol": within, "within_tol_rate": within / len(m),
        "mean_diff": _round(float(d.mean())), "median_diff": _round(float(d.median())),
        "median_abs_diff": _round(float(ad.median())), "max_abs_diff": _round(float(ad.max())), "sd_diff": _round(float(d.std(ddof=1))) if len(d) > 1 else None,
        "worst_months": {str(k): _round(float(d[k])) for k in worst.index},
    }
    if len(m) > 2:
        out["corr"] = _round(float(np.corrcoef(m["a"].to_numpy(float), m["b"].to_numpy(float))[0, 1]))
    return out


def trailing_sum(ex_dates: pd.Series, amounts: pd.Series, ends: pd.Series, days: int = 365) -> np.ndarray:
    """For each end date: the sum of ``amounts`` whose ex-date lies in (end - days, end]."""
    ex = pd.to_datetime(ex_dates).to_numpy("datetime64[D]")
    am = np.asarray(amounts, float)
    o = np.argsort(ex, kind="mergesort")
    ex, cum = ex[o], np.concatenate([[0.0], np.cumsum(am[o])])
    e = pd.to_datetime(ends).to_numpy("datetime64[D]")
    hi = np.searchsorted(ex, e, side="right")
    lo = np.searchsorted(ex, e - np.timedelta64(days, "D"), side="right")
    return cum[hi] - cum[lo]


def tbill_discount_to_cc(discount_pct: np.ndarray | float, days: int = 91) -> np.ndarray:
    """T-bill bank-discount rate (percent, act/360) -> continuously compounded act/365 rate (decimal)."""
    d = np.asarray(discount_pct, float) / 100.0
    price = 1.0 - d * days / 360.0
    return -np.log(price) / (days / 365.0)


def implied_rq_month_ends(store: Store, months: list[str]) -> pd.DataFrame:
    """Per observation month: the option-implied r - q (continuous, decimal) of the SPX AM monthly expiry nearest 30
    days, from the put-call-parity forward of ``src.volagent.surface.parity_forward`` (the F2-000010 method) on the
    month's last chain date in ``options_eod``. Columns month, chain_date, expiry, dte, S, F, rq, pairs. Months
    without a usable chain are absent."""
    from src.etl.ingest import spx_monthly_expiration  # local imports: recon must not import strategy code at module load
    from src.volagent.surface import AM_OFFSET_DAYS, mid, parity_forward

    if "options_eod" not in store.tables():
        return pd.DataFrame()
    by_exp: dict[str, list[str]] = {}
    for i in store.instruments("options_eod"):
        if i.startswith("SPXO.SPX."):
            by_exp.setdefault(i.split(".")[2], []).append(i)
    rows = []
    for mo in months:
        y, m = int(mo[:4]), int(mo[5:7])
        last_day = pd.Timestamp(year=y, month=m, day=1) + pd.offsets.MonthEnd(0)
        cands = []
        for k in (1, 2, 3):
            yy, mm = y + (m + k - 1) // 12, (m + k - 1) % 12 + 1
            e = spx_monthly_expiration(yy, mm)
            dte = (pd.Timestamp(e) - last_day).days
            if IMPLIED_DTE_MIN <= dte <= IMPLIED_DTE_MAX and str(e) in by_exp:
                cands.append((abs(dte - IMPLIED_DTE_TARGET), str(e)))
        if not cands:
            continue
        exp = min(cands)[1]
        df = store.as_of(last_day.tz_localize("UTC") + pd.Timedelta(days=2), by_exp[exp],
                         ["bid", "ask", "underlying_close", "strike", "cp_flag"], table="options_eod")
        ev = pd.to_datetime(df["event_time"], utc=True)
        df = df[(ev >= (last_day - pd.Timedelta(days=6)).tz_localize("UTC")) & (ev <= last_day.tz_localize("UTC"))]
        if df.empty:
            continue
        day = pd.to_datetime(df["event_time"], utc=True).max()
        g = df[pd.to_datetime(df["event_time"], utc=True) == day]
        c = g[g["cp_flag"] == "C"].drop_duplicates("strike").set_index("strike")
        p = g[g["cp_flag"] == "P"].drop_duplicates("strike").set_index("strike")
        ks = np.intersect1d(c.index.to_numpy(float), p.index.to_numpy(float))
        S = float(np.nanmedian(g["underlying_close"].to_numpy(float)))
        F, _df = parity_forward(ks, mid(c.loc[ks, "bid"], c.loc[ks, "ask"]), mid(p.loc[ks, "bid"], p.loc[ks, "ask"]), S)
        dte = (pd.Timestamp(exp) - day.tz_localize(None)).days
        tau = max(dte - AM_OFFSET_DAYS, 0.5 / 24.0) / 365.0
        if not (np.isfinite(F) and F > 0 and S > 0):
            continue
        rows.append({"month": mo, "chain_date": str(day.date()), "expiry": exp, "dte": int(dte), "S": S, "F": F,
                     "rq": float(np.log(F / S) / tau), "pairs": int(len(ks))})
    return pd.DataFrame(rows)


def reconcile_dividends(store: Store) -> dict | None:
    """Informational A10 block for ``fundamentals_monthly`` / ``corporate_actions`` (INFRA-A-000018), observation
    months DIV_FIRST_MONTH .. DIV_LAST_MONTH, all read through ``Store.as_of`` at the far future (an audit view:
    the 2026-10 vintage is not visible at any T inside the data window). Pairs:

    * shiller_vintage_revision: 2026-10 vs Yale 2023-09 vintage on common months (P, D, E): revision size.
    * shiller_p_vs_spx_closes: 2026-10 P vs the monthly mean of the store's SPX daily closes (TOL_PRICE_REL).
    * shiller_gs10_vs_fred_dgs10: 2026-10 long_rate vs the monthly mean of RATES.USD.CMT.10Y (TOL_GS10_BP).
    * spy_ttm_yield_vs_shiller: SPY_SPX_SCALE x SPY cash dividends with ex-date in (month end - 365 d, month end] / P
      vs D / P (TOL_SPY_YIELD_BP).
    * implied_q_vs_shiller / implied_q_vs_spy_ttm: q = r_3M(T-bill, continuous) - (r - q)_parity on the month's last
      chain date vs D / P and vs the SPY trailing yield (TOL_IMPLIED_Q_BP); options_eod covers 2010-01 .. 2023-12.

    None when the fundamentals table or SHILLER.SP500 is absent."""
    if DIV_FUND_TABLE not in store.tables() or SHILLER_CURRENT not in store.instruments(DIV_FUND_TABLE):
        return None
    f = store.as_of(AS_OF, [SHILLER_CURRENT, SHILLER_YALE], ["observation_month", "price_p", "dividend_d", "earnings_e",
                                                           "long_rate"], table=DIV_FUND_TABLE)
    win = (f["observation_month"] >= DIV_FIRST_MONTH) & (f["observation_month"] <= DIV_LAST_MONTH)
    cur = f[(f["instrument_id"] == SHILLER_CURRENT) & win].set_index("observation_month").sort_index()
    yale = f[(f["instrument_id"] == SHILLER_YALE) & win].set_index("observation_month").sort_index()
    months = list(cur.index)
    pairs: dict[str, dict] = {}
    if len(yale):
        pairs["shiller_vintage_revision"] = {
            "a": f"{SHILLER_CURRENT} (vintage 2026-10)", "b": f"{SHILLER_YALE}", "gate": False,
            **{c: compare_monthly(cur[c].astype(float), yale[c].astype(float), 0.01, "rel")
               for c in ("price_p", "dividend_d", "earnings_e")},
            "note": "tolerance 1 % relative is descriptive only: D / E of the last ~6 months of a vintage are estimates",
        }
    closes = spx_daily_closes(store) if "bars_1m" in store.tables() else pd.Series(dtype="float64")
    if len(closes):
        mmean = closes.groupby(closes.index.str.slice(0, 7)).mean()
        ndays = closes.groupby(closes.index.str.slice(0, 7)).size()
        pairs["shiller_p_vs_spx_closes"] = {
            "a": f"{SHILLER_CURRENT}.price_p", "b": "monthly mean of bars_1m SPX last-RTH-bar closes",
            **compare_monthly(cur["price_p"].astype(float), mmean, TOL_PRICE_REL, "rel"),
            "min_days_per_month": int(ndays.reindex(months).min()) if ndays.reindex(months).notna().any() else None,
        }
    rates = None
    if "rates_daily" in store.tables():
        want = sorted({TBILL_3M_ID, CMT_10Y_ID} & set(store.instruments("rates_daily")))
        if want:
            rates = store.as_of(AS_OF, want, ["rate_pct"], table="rates_daily")
            rates = rates[rates["source"] == "fred.h15_daily"]
    if rates is not None and (rates["instrument_id"] == CMT_10Y_ID).any():
        g = rates[rates["instrument_id"] == CMT_10Y_ID]
        mo = pd.to_datetime(g["event_time"], utc=True).dt.strftime("%Y-%m")
        pairs["shiller_gs10_vs_fred_dgs10"] = {
            "a": f"{SHILLER_CURRENT}.long_rate", "b": f"monthly mean of {CMT_10Y_ID} (FRED DGS10)",
            **compare_monthly(cur["long_rate"].astype(float), g.groupby(mo.to_numpy())["rate_pct"].mean(), TOL_GS10_BP, "bp"),
        }
    y_sh = (cur["dividend_d"] / cur["price_p"]).astype(float)
    spy_y = None
    if DIV_CORP_TABLE in store.tables() and SPY_ID in store.instruments(DIV_CORP_TABLE):
        c = store.as_of(AS_OF, [SPY_ID], ["ex_date", "amount"], table=DIV_CORP_TABLE)
        ends = pd.Series([pd.Timestamp(f"{mo}-01") + pd.offsets.MonthEnd(0) for mo in months])
        ttm = trailing_sum(c["ex_date"], c["amount"], ends)
        spy_y = pd.Series(SPY_SPX_SCALE * ttm / cur["price_p"].to_numpy(float), index=months)
        pairs["spy_ttm_yield_vs_shiller"] = {
            "a": f"{SPY_SPX_SCALE:g} x {SPY_ID} trailing-365-day cash dividends / {SHILLER_CURRENT}.price_p",
            "b": f"{SHILLER_CURRENT}.dividend_d / price_p", **compare_monthly(spy_y, y_sh, TOL_SPY_YIELD_BP, "bp_decimal"),
        }
        ratio = SPY_SPX_SCALE * ttm / cur["dividend_d"].to_numpy(float)
        ratio = ratio[np.isfinite(ratio)]
        if len(ratio):
            pairs["spy_ttm_yield_vs_shiller"]["ratio_spy_x10_over_shiller_d"] = {
                "mean": _round(float(ratio.mean())), "min": _round(float(ratio.min())), "max": _round(float(ratio.max()))}
    if rates is not None and (rates["instrument_id"] == TBILL_3M_ID).any():
        imp = implied_rq_month_ends(store, months)
        if len(imp):
            tb = rates[rates["instrument_id"] == TBILL_3M_ID]
            tb = pd.Series(tb["rate_pct"].to_numpy(float),
                           index=pd.to_datetime(tb["event_time"], utc=True).dt.strftime("%Y-%m-%d")).sort_index()
            tb = tb[~tb.index.duplicated(keep="last")]
            # the T-bill of the chain date, else the latest earlier observation (a bond-market holiday)
            pos = np.searchsorted(tb.index.to_numpy(), imp["chain_date"].to_numpy(), side="right") - 1
            r = np.where(pos >= 0, tbill_discount_to_cc(tb.to_numpy()[np.clip(pos, 0, None)]), np.nan)
            q = pd.Series(r - imp["rq"].to_numpy(float), index=imp["month"].to_numpy())
            pairs["implied_q_vs_shiller"] = {
                "a": "q_implied = r(RATES.USD.TBILL.3M, bank discount -> continuous) - (r - q)(SPX AM monthly parity "
                     "forward, dte nearest 30 in [15, 60], options_eod)",
                "b": f"{SHILLER_CURRENT}.dividend_d / price_p", **compare_monthly(q, y_sh, TOL_IMPLIED_Q_BP, "bp_decimal"),
                "months_with_chain": int(len(imp)), "median_pairs": int(imp["pairs"].median()),
                "chain_dates": [str(imp["chain_date"].min()), str(imp["chain_date"].max())],
            }
            if spy_y is not None:
                pairs["implied_q_vs_spy_ttm"] = {
                    "a": "q_implied (as above)", "b": "SPY trailing yield (as spy_ttm_yield_vs_shiller)",
                    **compare_monthly(q, spy_y, TOL_IMPLIED_Q_BP, "bp_decimal")}
    return {
        "gate": False, "tables": [DIV_FUND_TABLE, DIV_CORP_TABLE], "window_months": [DIV_FIRST_MONTH, DIV_LAST_MONTH],
        "pairs": pairs,
        "why_not_a_gate": ("different definitions of the same economic quantity (monthly-average vs month-end, index vs "
                           "ETF, realised trailing vs option-implied forward-looking); agreement within the stated "
                           "tolerances is evidence the ingest is right, a miss is a definitional gap to report "
                           "(INGEST-PLAN A10 table, INFRA-A-000018 brief item 3)"),
    }


def run_recon(canonical: Path, snapshot_id: str, manifest: dict | None = None) -> dict:
    """Reconcile all pairs on the canonical layer at ``canonical``; returns the report dict."""
    store = Store(canonical)
    pairs: list[dict] = []
    breaks: list[dict] = []
    for fn in (reconcile_es, reconcile_vx, reconcile_es_dated):
        pair, brk = fn(store)
        pairs.append(pair)
        breaks.extend(brk)
    listed = len(breaks)
    exceed = sum(int(p["n_exceed_threshold"]) for p in pairs)
    report = {
        "snapshot_id": snapshot_id,
        "pairs": pairs,
        "threshold": THRESHOLD,
        "breaks": breaks,
        "unexplained": [b for b in breaks if not b["explained"]],
        "silently_accepted": exceed - listed,
    }
    hdn = ((manifest or {}).get("sources", {}).get(OPT_EOD) or {}).get("reader") or {}
    first = min((v["date_range"][0] for v in (hdn.get("roots") or {}).values() if v.get("date_range")), default=None)
    opt = reconcile_options_eod(store, first)
    info: dict = {}
    if opt is not None:  # informational, not a pair: never blocks publication (see reconcile_options_eod)
        info["options_daily_vs_options_eod"] = opt
    odx = reconcile_optionsdx(store)
    if odx is not None:
        info["options_daily_vs_optionsdx"] = odx
    rates = reconcile_rates(store)
    if rates is not None:  # INFRA-A-000015: informational, never blocks publication
        info["rates_fred_treasury_historicaldata"] = rates
    reader = ((manifest or {}).get("sources", {}).get(OPT_ODX) or {}).get("reader") or {}
    if reader.get("overlap_reconciliation"):  # computed by ingest on the withheld overlap rows (not in the store)
        info["optionsdx_vs_historicaldata_overlap"] = reader["overlap_reconciliation"]
    alfred = reconcile_alfred(store, manifest)
    if alfred is not None:  # INFRA-A-000016: informational, never blocks publication
        info["macro_calendar_vs_alfred"] = alfred
    div = reconcile_dividends(store)
    if div is not None:  # INFRA-A-000018: informational, never blocks publication
        info["dividends_shiller_spy_implied"] = div
    cboe = ((manifest or {}).get("sources", {}).get(CBOE_INDEX_SOURCE) or {}).get("reader") or {}
    if "overlap" in cboe:  # INFRA-A-000016: computed by ingest (the ext copy of a primary file is not stored)
        info["cboe_indices_vs_ext_overlap"] = {"gate": False, "rule": cboe.get("overlap_rule"),
                                               "instruments": cboe["overlap"]}
    if info:
        report["informational"] = info
    return report


def write_recon(report: dict, path: Path) -> None:
    path.write_text(json.dumps(report, indent=1, sort_keys=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--canonical", type=Path, default=Path("data/canonical"))
    ap.add_argument("--snapshots", type=Path, default=None, help="manifest dir (default <canonical>/../snapshots)")
    ap.add_argument("--snapshot-id", default=None, help="default: newest manifest in the snapshots dir")
    args = ap.parse_args(argv)
    snaps = (args.snapshots or args.canonical.resolve().parent / "snapshots").resolve()
    sid = args.snapshot_id or max((p for p in snaps.glob("*.json") if not p.name.endswith(".recon.json")),
                                  key=lambda p: p.stat().st_mtime).stem
    mpath = snaps / f"{sid}.json"
    rep = run_recon(args.canonical, sid, json.loads(mpath.read_text()) if mpath.is_file() else None)
    write_recon(rep, snaps / f"{sid}.recon.json")
    print(json.dumps({"snapshot_id": sid, "pairs": rep["pairs"], "breaks": len(rep["breaks"]),
                      "unexplained": len(rep["unexplained"]), "silently_accepted": rep["silently_accepted"]}, indent=1))
    return 1 if rep["unexplained"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
