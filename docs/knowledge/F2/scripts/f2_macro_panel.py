"""Macro-event panel for the F2 debates 3 and 4 (Lead, F2-PANEL-002). Store.as_of only (through f2_lib /
f2_daily_panel). Coverage check only when run as a script: no return statistic is printed until the Critic's R2
thresholds are committed (docs/07 §3.1).

Output of ``build``: one row per NYSE trading day d (2008-01-02..2025-06-30) = the `f2_daily_panel` daily row plus

  event flags (from the canonical `macro_events` table, read as-of the public cutoff; the table's own as-of
  semantics are a 60-day schedule lead for scheduled rows, no lead for the 7 unscheduled FOMC statements):
    fomc        True on a scheduled FOMC decision day (release instant `fomc_ts`, minute-of-day `fomc_m`:
                14:00 ET = 840, 14:15 = 855, 12:30 = 750)
    fomc_unsch  True on the day of an unscheduled FOMC statement (never a signal: not knowable in advance)
    fomc_pre    True on the NYSE trading day before a scheduled FOMC decision day (`fomc_m` copied as `fomc_pre_m`)
    cpi, nfp    True on a CPI / NFP release day (08:30 ET = minute 510 on every row of the table)
    ref_cpi / ref_nfp  reference month of the release
  minute prices (ES.c.0 = `es_`, SPX cash = `spx_`; `o` = bar open, `c` = bar close; the label is the ET
  minute-of-day of the bar's open; NaN when that bar is missing):
    es_c0829, es_o0830, es_c0830, es_c0831, es_o0833, es_c0834, es_c0859, es_c0929   (eth, around 08:30 ET)
    es_c0825, es_o0826, es_o0829                                                      (eth, before the 08:30 print)
    es_c1800_eve, es_o1802_eve, es_cid_eve: the 18:00 ET bar close, the 18:02 ET bar open and its contract_id on
      the CALENDAR day before d (the Globex open of d's session; Sunday evening for a Monday d); es_cid_0826: the
      contract_id of d's 08:26 bar (a night spanning the vendor roll has es_cid_eve != es_cid_0826)
    es_o0930, es_o0932, es_c0934, es_c0959, es_o1000                                  (rth open)
    for each FOMC release minute m in {750, 840, 855}: es_o{m+1}, es_o{m-1}, es_o{m-3}, es_c{m-1}, es_c{m+29}, spx_c{m-1}
      (entry fill for an order visible after the bar m-1 = open of bar m+1; exit fill for an order visible after
      bar m-3 = open of bar m-1; cash return measured on the SPX close of bar m-1 ~ instant m)
    spx_o0930, spx_c1600 (= spx_close), es_c1559 / es_o1559 / es_o_last from the daily panel
    vix_close (Cboe VIX close of d; available 16:30 ET), vx0_close / vx1_close (Databento VX.c.0 / VX.c.1 daily
      close, 2018-11 on, two publisher rows per day, last taken; the `settle` column is null in that source)
Engine fill convention (docs/infra/engine.md): a signal on bar k (visible k + 61 s) fills at the open of bar k+2.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import f2_lib as L  # noqa: E402
import f2_daily_panel as DP  # noqa: E402

FOMC_MINUTES = (750, 840, 855)


def load_macro(st) -> pd.DataFrame:
    m = st.as_of(L.CUTOFF, ["MACRO.FOMC", "MACRO.CPI", "MACRO.NFP"],
                 ["event", "event_ts", "time_known", "scheduled", "reference_period", "time_et"], table="macro_events")
    m["event_ts"] = pd.to_datetime(m["event_ts"], utc=True)
    loc = m["event_ts"].dt.tz_convert(L.NY)
    m["date"] = loc.dt.tz_localize(None).dt.normalize()
    m["mod"] = (loc.dt.hour * 60 + loc.dt.minute).astype(int)
    return m


def build(st=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    st = st or L.store()
    p = DP.build(st)
    days = p.index
    spx = L.load_spx(st)
    es = L.load_es(st)
    rth = es[es["session_phase"] == "rth"]
    eth = es[es["session_phase"] == "eth"]
    # minute columns
    for lab, m, fld, src in (("es_c0829", 509, "close", eth), ("es_o0830", 510, "open", eth), ("es_c0830", 510, "close", eth),
                             ("es_c0831", 511, "close", eth), ("es_o0833", 513, "open", eth), ("es_c0834", 514, "close", eth),
                             ("es_c0859", 539, "close", eth), ("es_c0929", 569, "close", eth),
                             ("es_o0930", 570, "open", rth), ("es_o0932", 572, "open", rth), ("es_c0934", 574, "close", rth),
                             ("es_c0959", 599, "close", rth), ("es_o1000", 600, "open", rth), ("spx_o0930", 570, "open", spx)):
        p[lab] = L.minute_px(src, m, fld).reindex(days)
    for lab, m, fld in (("es_c0825", 505, "close"), ("es_o0826", 506, "open"), ("es_o0829", 509, "open")):
        p[lab] = L.minute_px(eth, m, fld).reindex(days)
    # overnight entry of the debate-4 rule: the 18:00 ET bar close (signal) and the 18:02 ET bar open (fill) of the
    # CALENDAR day before d (Thursday for a Friday release, Sunday for a Monday one); eth bars keep the NY calendar date
    ev_c1800 = L.minute_px(eth, 1080, "close")
    ev_o1802 = L.minute_px(eth, 1082, "open")
    ev_cid = L.minute_px(eth, 1082, "contract_id")
    prev_cal = days - pd.Timedelta(days=1)
    p["es_c1800_eve"] = ev_c1800.reindex(prev_cal).to_numpy()
    p["es_o1802_eve"] = ev_o1802.reindex(prev_cal).to_numpy()
    p["es_cid_eve"] = ev_cid.reindex(prev_cal).astype(object).to_numpy()
    p["es_cid_0826"] = L.minute_px(eth, 506, "contract_id").reindex(days).astype(object).to_numpy()
    # engine-like fills with slack (Critic debate 4): entry = open of the first eth bar in [18:02, 18:07] of the eve;
    # exit = open of the first eth bar in [08:26, 08:29] of d, else the 08:30 open (late exit: the position saw the print)
    fe = L.first_open_at_or_after(eth, 1082, slack=5, phases=("eth",))
    p["es_entry_fill_eve"] = fe["px"].reindex(prev_cal).to_numpy()
    p["es_entry_lbl_eve"] = fe["label"].reindex(prev_cal).to_numpy()
    fx = L.first_open_at_or_after(eth, 506, slack=3, phases=("eth",))
    p["es_exit_fill"] = fx["px"].reindex(days)
    p["es_exit_lbl"] = fx["label"].reindex(days)
    p["es_c0824"] = L.minute_px(eth, 504, "close").reindex(days)
    for m in FOMC_MINUTES:
        p[f"es_o{m+1}"] = L.minute_px(rth, m + 1, "open").reindex(days)
        p[f"es_o{m-1}"] = L.minute_px(rth, m - 1, "open").reindex(days)
        p[f"es_o{m-3}"] = L.minute_px(rth, m - 3, "open").reindex(days)      # the exit SIGNAL bar (n_late when missing)
        p[f"es_c{m-1}"] = L.minute_px(rth, m - 1, "close").reindex(days)
        p[f"es_c{m+29}"] = L.minute_px(rth, m + 29, "close").reindex(days)
        p[f"spx_c{m-1}"] = L.minute_px(spx, m - 1, "close").reindex(days)
    # VIX / VX daily
    vix = st.as_of(L.CUTOFF, "VIX", ["close"], table="index_daily")
    vix["date"] = pd.to_datetime(vix["event_time"], utc=True).dt.tz_localize(None).dt.normalize()
    p["vix_close"] = vix.set_index("date")["close"].reindex(days)
    for k in (0, 1):
        vx = st.as_of(L.CUTOFF, f"VX.c.{k}", ["close"], table="futures_daily")   # Databento daily `settle` is null in this source; `close` is populated
        vx["date"] = pd.to_datetime(vx["event_time"], utc=True).dt.tz_localize(None).dt.normalize()
        p[f"vx{k}_close"] = vx.groupby("date")["close"].last().reindex(days)
    # macro flags
    m = load_macro(st)
    f = m[(m["instrument_id"] == "MACRO.FOMC") & m["scheduled"]].set_index("date")
    p["fomc"] = days.isin(f.index)
    p["fomc_ts"] = f["event_ts"].reindex(days)
    p["fomc_m"] = f["mod"].reindex(days)
    u = m[(m["instrument_id"] == "MACRO.FOMC") & ~m["scheduled"]]
    p["fomc_unsch"] = days.isin(u["date"])
    pos = pd.Series(np.arange(len(days)), index=days)
    pre = pd.Series(False, index=days)
    pre_m = pd.Series(np.nan, index=days)
    for d, row in f.iterrows():
        if d in pos.index and pos[d] > 0:
            dp = days[pos[d] - 1]
            pre[dp] = True
            pre_m[dp] = row["mod"]
    p["fomc_pre"] = pre
    p["fomc_pre_m"] = pre_m
    for ev, col in (("MACRO.CPI", "cpi"), ("MACRO.NFP", "nfp")):
        x = m[m["instrument_id"] == ev].set_index("date")
        p[col] = days.isin(x.index)
        p[f"ref_{col}"] = x["reference_period"].reindex(days)
    return p, m


if __name__ == "__main__":
    import resource
    import time

    t0 = time.time()
    p, m = build()
    print("days", len(p), p.index.min().date(), p.index.max().date(), f"{time.time()-t0:.0f}s", "maxrss GB",
          round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2))
    print("macro rows", len(m), m.groupby(["instrument_id", "scheduled"]).size().to_dict())
    # events whose date is not a NYSE trading day
    days = set(p.index)
    off = m[~m["date"].isin(days)]
    print("event rows on non-NYSE days:", len(off), off[["instrument_id", "date", "time_et", "scheduled"]].to_string(index=False) if len(off) else "")
    print("FOMC release minutes (scheduled):", m[(m.instrument_id == "MACRO.FOMC") & m.scheduled]["mod"].value_counts().sort_index().to_dict())
    print("CPI/NFP release minutes:", m[m.instrument_id != "MACRO.FOMC"]["mod"].value_counts().to_dict())
    q = p.loc["2010-06-07":]
    print("\n== FOMC coverage in the ES window 2010-06-07..2025-06-30")
    f = q[q["fomc"]]
    print("scheduled FOMC days", len(f), "by year", f.groupby(f.index.year).size().to_dict())
    print("  early close", int(f["early_close"].sum()), " no ES RTH bars", int((f["es_rth_n"] == 0).sum()), " roll-in day", int(f["es_roll_in"].sum()))
    need = []
    for d, r in f.iterrows():
        mm = int(r["fomc_m"])
        need.append({"d": d, "exit_fill": r[f"es_o{mm-1}"], "spx_rel": r[f"spx_c{mm-1}"], "post30": r[f"es_c{mm+29}"]})
    need = pd.DataFrame(need).set_index("d")
    print("  missing exit fill (ES open of bar m-1)", int(need["exit_fill"].isna().sum()), " missing SPX close m-1", int(need["spx_rel"].isna().sum()),
          " missing ES close m+29", int(need["post30"].isna().sum()))
    pre = q[q["fomc_pre"]]
    print("pre-FOMC days", len(pre), " early close", int(pre["early_close"].sum()), " no ES RTH bars", int((pre["es_rth_n"] == 0).sum()),
          " roll-in day", int(pre["es_roll_in"].sum()))
    miss = sum(int(pd.isna(r[f"es_o{int(r['fomc_pre_m'])+1}"])) for _, r in pre.iterrows())
    print("  missing entry fill (ES open of bar m+1 on the pre day)", miss)
    gap = [(d.date(), nd.date()) for d, nd in zip(pre.index, f.index) if (nd - d).days > 1]
    print("  pre-day to decision-day gaps > 1 calendar day:", len(gap), gap[:12])
    print("  decision-day weekday counts:", f.index.day_of_week.value_counts().sort_index().to_dict())
    print("  FOMC days that are also CPI days", int((f["cpi"]).sum()), " NFP days", int(f["nfp"].sum()))
    print("unscheduled FOMC statement days in window:", [d.date() for d in q.index[q["fomc_unsch"]]])
    for col in ("cpi", "nfp"):
        e = q[q[col]]
        print(f"\n== {col.upper()} coverage: days", len(e), "by year", e.groupby(e.index.year).size().to_dict())
        print("  weekday counts", e.index.day_of_week.value_counts().sort_index().to_dict(), " early close", int(e["early_close"].sum()),
              " no ES RTH bars (expiry Friday)", int((e["es_rth_n"] == 0).sum()), " roll-in day", int(e["es_roll_in"].sum()))
        for c in ("es_c0829", "es_o0830", "es_c0831", "es_o0833", "es_c0859", "es_c0929", "es_o0930", "es_o0932", "es_c1559", "spx_close", "vix_close"):
            print(f"  missing {c}: {int(e[c].isna().sum())}", end=";")
        print()
        print("  prev-day es_c1559 missing", int(q["es_c1559"].shift(1)[q[col]].isna().sum()))
    n = q[q["nfp"]]
    print("\n== NFP overnight rule coverage: es_c1800_eve missing", int(n["es_c1800_eve"].isna().sum()), " es_o1802_eve missing",
          int(n["es_o1802_eve"].isna().sum()), " es_o0826 missing", int(n["es_o0826"].isna().sum()), " es_c0825 missing", int(n["es_c0825"].isna().sum()),
          " nights spanning a contract change", int((n["es_cid_eve"].astype(str) != n["es_cid_0826"].astype(str)).sum()))
    print("  all-session overnight coverage: es_o1802_eve", int(q["es_o1802_eve"].notna().sum()), " es_o0826", int(q["es_o0826"].notna().sum()),
          " both", int((q["es_o1802_eve"].notna() & q["es_o0826"].notna()).sum()), " of", len(q),
          "; nights spanning a contract change (all sessions)", int(((q["es_cid_eve"].astype(str) != q["es_cid_0826"].astype(str)) & q["es_o1802_eve"].notna() & q["es_o0826"].notna()).sum()))
    c = q[q["cpi"]]
    print("  CPI nights: es_o1802_eve missing", int(c["es_o1802_eve"].isna().sum()), " es_o0826 missing", int(c["es_o0826"].isna().sum()))
    print("\n== all-day coverage of the 08:30 eth bars (for the no-mechanism control):",
          "es_c0829 present", int(q["es_c0829"].notna().sum()), "of", len(q), "; es_o0833", int(q["es_o0833"].notna().sum()),
          "; es_o0932", int(q["es_o0932"].notna().sum()))
    print("vx0_close first", q["vx0_close"].first_valid_index(), " vix_close missing", int(q["vix_close"].isna().sum()))
    print("maxrss GB", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2), f"{time.time()-t0:.0f}s")
