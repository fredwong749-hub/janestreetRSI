"""State panel for the F2 debates 8 and 9 (Lead, F2-PANEL-005): the daily ES/SPX panel of `f2_daily_panel` plus the
two INFRA-A-000007 tables, read ONLY through `Store.as_of` (via f2_lib). Never a backtest, never a strategy, never a
registered feature. Coverage check only when run as a script: no return statistic is printed until the Critic's R2
thresholds are committed (docs/07 §3.1, Red Team P3).

build(st) -> (p, mps, cftc)
  p     one row per NYSE day 2008-01-02..2025-06-30 = `f2_daily_panel.build` columns plus
          es_o1501 / es_lbl1501   ES.c.0 OPEN of the first RTH bar labelled 15:01..15:06 ET (the engine fill for an
                                  order placed on the 14:59 bar, whose close is visible 15:00:01 >= the surprise's
                                  available_ts of 15:00:00 ET on 14:00 / 14:15 / 12:30 decision days)
          es_c1500                ES.c.0 close of the 15:00 bar (diagnostic)
          es_o1531 / es_lbl1531   ES.c.0 OPEN of the first RTH bar labelled 15:31..15:36 ET (the engine fill for an
                                  order placed on the 15:29 bar, visible 15:30:01 >= a CFTC release at 15:30:00 ET)
          mps, mps_orth, ff1, sp500_emini, mps_unsch  Bauer-Swanson surprise of a scheduled FOMC decision on day d
                                  (instrument MPS.FOMC, `unscheduled` false), NaN otherwise; mps_avail_ts its
                                  available_ts (15:00 ET on every scheduled row in the ES window)
  mps   the MPS.FOMC rows (all, incl. unscheduled) with NY date, available_ts
  cftc  the positioning_weekly rows for CFTC.ES / CFTC.ES_CONS / CFTC.VX with
          asof_date (the Tuesday, NY date of event_time), avail_ts (the Friday 15:30 ET release or later),
          avail_date (NY date of avail_ts), net positions and net/OI for dealer, asset_mgr, lev_money.
        THE AVAILABILITY RULE IS THE POINT: a signal for NYSE day d may use only rows with avail_ts <= the previous
        session's 15:59 ET close (held settle-to-settle) or <= 15:30 ET of d for the 15:31 fill. `signal_asof` below
        is the only accessor the falsification scripts use; it never looks at asof_date.
Memory: one ES 1-minute load (~5.3 GB peak, as f2_daily_panel); the two new tables are < 1 MB.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import f2_lib as L  # noqa: E402
import f2_daily_panel as DP  # noqa: E402

GROUPS = ("dealer", "asset_mgr", "lev_money")


def load_mps(st) -> pd.DataFrame:
    m = st.as_of(L.CUTOFF, "MPS.FOMC", ["unscheduled", "ff1", "ff2", "ed1", "ed4", "mps", "mps_orth", "sp500", "sp500_emini",
                                       "tnote02", "announcement_time_et", "calendar_scheduled", "vintage"], table="macro_surprises")
    m["event_time"] = pd.to_datetime(m["event_time"], utc=True)
    m["available_ts"] = pd.to_datetime(m["available_ts"], utc=True)
    loc = m["event_time"].dt.tz_convert(L.NY)
    m["date"] = loc.dt.tz_localize(None).dt.normalize()
    m["mod"] = (loc.dt.hour * 60 + loc.dt.minute).astype(int)
    m["avail_mod_et"] = m["available_ts"].dt.tz_convert(L.NY).dt.hour * 60 + m["available_ts"].dt.tz_convert(L.NY).dt.minute
    m["unscheduled"] = m["unscheduled"].astype(bool)
    return m.sort_values("event_time").reset_index(drop=True)


def load_cftc(st) -> pd.DataFrame:
    cols = ["open_interest_all"] + [f"{g}_positions_{s}_all" for g in GROUPS for s in ("long", "short")] + ["report_date", "source_file"]
    c = st.as_of(L.CUTOFF, ["CFTC.ES", "CFTC.ES_CONS", "CFTC.VX"], cols, table="positioning_weekly")
    c["event_time"] = pd.to_datetime(c["event_time"], utc=True)
    c["avail_ts"] = pd.to_datetime(c["available_ts"], utc=True)
    c["asof_date"] = c["event_time"].dt.tz_convert("UTC").dt.tz_localize(None).dt.normalize()     # the as-of date at 00:00 UTC
    c["avail_date"] = c["avail_ts"].dt.tz_convert(L.NY).dt.tz_localize(None).dt.normalize()
    c["avail_mod_et"] = c["avail_ts"].dt.tz_convert(L.NY).dt.hour * 60 + c["avail_ts"].dt.tz_convert(L.NY).dt.minute
    for g in GROUPS:
        c[f"{g}_net"] = c[f"{g}_positions_long_all"] - c[f"{g}_positions_short_all"]
        c[f"{g}_net_oi"] = c[f"{g}_net"] / c["open_interest_all"]
    return c.sort_values(["instrument_id", "avail_ts", "event_time"]).reset_index(drop=True)


def signal_asof(c: pd.DataFrame, inst: str, col: str, ts: pd.DatetimeIndex) -> pd.DataFrame:
    """For each timestamp in ``ts`` (UTC): the LATEST row of instrument ``inst`` with avail_ts <= ts (never asof_date),
    returning columns [col, 'asof_date', 'avail_ts', 'n_hist'] where n_hist = number of rows visible at ts."""
    x = c[c["instrument_id"] == inst].sort_values("avail_ts").reset_index(drop=True)
    a = x["avail_ts"].to_numpy(dtype="datetime64[ns]")
    q = pd.DatetimeIndex(ts).tz_convert("UTC").tz_localize(None).to_numpy(dtype="datetime64[ns]")
    i = np.searchsorted(a, q, side="right") - 1
    ok = i >= 0
    out = pd.DataFrame(index=pd.DatetimeIndex(ts))
    out[col] = np.where(ok, x[col].to_numpy()[np.clip(i, 0, len(x) - 1)], np.nan)
    j = np.clip(i, 0, len(x) - 1)
    out["asof_date"] = pd.to_datetime(x["asof_date"].to_numpy()[j]).where(ok, pd.NaT)
    out["avail_ts"] = pd.DatetimeIndex(pd.to_datetime(a[j]).tz_localize("UTC")).where(ok, pd.NaT)
    out["n_hist"] = np.where(ok, i + 1, 0)
    return out


def visible_history(c: pd.DataFrame, inst: str, col: str, ts: pd.Timestamp) -> pd.Series:
    """All rows of ``inst`` visible at ``ts`` (avail_ts <= ts), indexed by asof_date: the trailing window a live
    system could have used at ts for a mean / z-score."""
    x = c[(c["instrument_id"] == inst) & (c["avail_ts"] <= pd.Timestamp(ts))]
    return x.set_index("asof_date")[col].sort_index()


def build(st=None):
    st = st or L.store()
    spx = L.load_spx(st)
    es = L.load_es(st)
    # one ES load for everything: f2_daily_panel.build re-reads through f2_lib, so hand it the frames already loaded
    _ls, _le = L.load_spx, L.load_es
    L.load_spx, L.load_es = (lambda _st: spx), (lambda _st: es)
    try:
        p = DP.build(st)
    finally:
        L.load_spx, L.load_es = _ls, _le
    days = p.index
    rth = es[es["session_phase"] == "rth"]
    f1 = L.first_open_at_or_after(rth, 901, slack=5, phases=("rth",))
    p["es_o1501"] = f1["px"].reindex(days)
    p["es_lbl1501"] = f1["label"].reindex(days)
    p["es_c1500"] = L.minute_px(rth, 900, "close").reindex(days)
    f2 = L.first_open_at_or_after(rth, 931, slack=5, phases=("rth",))
    p["es_o1531"] = f2["px"].reindex(days)
    p["es_lbl1531"] = f2["label"].reindex(days)
    del es, rth, spx
    mps = load_mps(st)
    sch = mps[~mps["unscheduled"]].drop_duplicates("date").set_index("date")
    for col in ("mps", "mps_orth", "ff1", "sp500_emini"):
        p[col] = sch[col].reindex(days)
    p["mps_avail_ts"] = sch["available_ts"].reindex(days)
    p["mps_unsch"] = days.isin(mps.loc[mps["unscheduled"], "date"])
    cftc = load_cftc(st)
    return p, mps, cftc


if __name__ == "__main__":
    import resource
    import time

    t0 = time.time()
    st = L.store()
    p, mps, cftc = build(st)
    print("days", len(p), p.index.min().date(), p.index.max().date(), f"{time.time()-t0:.0f}s", "maxrss GB",
          round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2))
    q = p.loc["2010-06-07":]
    print("\n== macro_surprises MPS.FOMC coverage")
    w = mps[mps["date"] >= "2010-06-01"]
    print("rows in the ES window", len(w), "scheduled", int((~w["unscheduled"]).sum()), "unscheduled", int(w["unscheduled"].sum()),
          "last scheduled", w.loc[~w["unscheduled"], "date"].max().date(), "vintage", w["vintage"].unique().tolist())
    print("announcement minutes (scheduled):", w.loc[~w["unscheduled"], "mod"].value_counts().sort_index().to_dict(),
          " available_ts ET minute:", w.loc[~w["unscheduled"], "avail_mod_et"].value_counts().sort_index().to_dict())
    print("calendar_scheduled flag on the scheduled rows:", w.loc[~w["unscheduled"], "calendar_scheduled"].value_counts(dropna=False).to_dict())
    e = q[q["mps"].notna()]
    print("decision days with a surprise on the NYSE panel", len(e), "; exact-zero mps", int((e["mps"] == 0).sum()), "; mps_orth null", int(e["mps_orth"].isna().sum()),
          "; ff1 null", int(e["ff1"].isna().sum()), "; sp500_emini null", int(e["sp500_emini"].isna().sum()))
    print("  sign counts: mps > 0 (contractionary)", int((e["mps"] > 0).sum()), " mps < 0 (expansionary)", int((e["mps"] < 0).sum()),
          " by era:", {era: (int((x["mps"] > 0).sum()), int((x["mps"] < 0).sum())) for era, x in ((k, e.loc[a:b]) for k, (a, b) in
                      {"2010-15": ("2010-06-01", "2015-12-31"), "2016-19": ("2016-01-01", "2019-12-31"), "2020-23": ("2020-01-01", "2023-12-31")}.items())})
    print("  |mps| quantiles", e["mps"].abs().quantile([0.25, 0.5, 0.75]).round(4).to_dict(), " pre-2010 scheduled |mps| quantiles",
          mps.loc[(mps["date"] < "2010-01-01") & (~mps["unscheduled"]), "mps"].abs().quantile([0.25, 0.5, 0.75]).round(4).to_dict())
    print("  missing es_o1501 fill on decision days", int(e["es_o1501"].isna().sum()), " labels", e["es_lbl1501"].value_counts().to_dict(),
          " early close", int(e["early_close"].sum()), " es_rth_n == 0", int((e["es_rth_n"] == 0).sum()), " roll-in day", int(e["es_roll_in"].sum()))
    pos = pd.Series(np.arange(len(q)), index=q.index)
    nxt = [q.index[min(pos[d] + 15, len(q) - 1)] for d in e.index]
    gaps = pd.Series([pos[n] - pos[d] for d, n in zip(e.index, nxt)])
    print("  day +15 exists for every decision:", bool((gaps == 15).all()), "; decisions whose +15 window spans a vendor roll-in:",
          int(sum(q["es_roll_in"].iloc[pos[d] + 1: pos[d] + 16].any() for d in e.index)),
          "; windows overlapping the next decision (<= 15 NYSE days apart):", int(sum(1 for i in range(len(e) - 1) if pos[e.index[i + 1]] - pos[e.index[i]] <= 15)))
    print("  missing es_c1559 inside the +1..+15 windows:", int(sum(q["es_c1559"].iloc[pos[d] + 1: pos[d] + 16].isna().sum() for d in e.index)),
          "(expiry Fridays carried, as in debate 7)")
    print("  unscheduled statement days in the window:", [d.date().isoformat() for d in q.index[q["mps_unsch"]]])
    print("  NYSE days after the last surprise (flat by construction):", int((q.index > e.index.max()).sum()))
    print("\n== positioning_weekly coverage")
    for inst in ("CFTC.ES", "CFTC.ES_CONS", "CFTC.VX"):
        x = cftc[cftc["instrument_id"] == inst]
        print(inst, len(x), x["asof_date"].min().date(), "..", x["asof_date"].max().date(), "; avail weekday counts",
              x["avail_date"].dt.day_of_week.value_counts().sort_index().to_dict(), "; avail ET minute", x["avail_mod_et"].value_counts().to_dict(),
              "; delay days p50/max", round(((x["avail_ts"] - x["event_time"]).dt.total_seconds() / 86400).median(), 2),
              round(((x["avail_ts"] - x["event_time"]).dt.total_seconds() / 86400).max(), 2))
    x = cftc[(cftc["instrument_id"] == "CFTC.ES") & (cftc["asof_date"] >= "2010-06-01")]
    print("CFTC.ES rows 2010-06..: ", len(x), "; avail_date on a NYSE day:", int(x["avail_date"].isin(q.index).sum()),
          "; es_o1531 present on those days:", int(q["es_o1531"].reindex(x["avail_date"]).notna().sum()),
          "; early-close release days:", int(q["early_close"].reindex(x["avail_date"]).fillna(False).sum()))
    print("  net/OI describe:", {g: x[f"{g}_net_oi"].describe()[["mean", "std", "min", "max"]].round(3).to_dict() for g in GROUPS})
    # availability self-test: a Tuesday row is NOT visible on its Wednesday, IS visible Friday 15:30 ET
    r = x.iloc[100]
    wed = (r["asof_date"] + pd.Timedelta(days=1)).tz_localize(L.NY).tz_convert("UTC") + pd.Timedelta(hours=16)
    fri = r["avail_ts"]
    s_w = signal_asof(cftc, "CFTC.ES", "dealer_net_oi", pd.DatetimeIndex([wed]))
    s_f = signal_asof(cftc, "CFTC.ES", "dealer_net_oi", pd.DatetimeIndex([fri]))
    print(f"  self-test row asof {r['asof_date'].date()} avail {fri}: visible at Wed 16:00 ET -> asof {pd.Timestamp(s_w['asof_date'].iloc[0]).date()} (must be the PREVIOUS week); "
          f"visible at avail_ts -> asof {pd.Timestamp(s_f['asof_date'].iloc[0]).date()} (must be this row)")
    print("  weeks per year with a release:", x.groupby(x["avail_date"].dt.year).size().to_dict())
    print("maxrss GB", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2), f"{time.time()-t0:.0f}s")
