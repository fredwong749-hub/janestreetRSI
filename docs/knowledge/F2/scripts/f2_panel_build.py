"""Per-session panel for the F2-000001 falsification (Lead). Store.as_of only via f2_lib. Coverage check only when
run as a script: it prints row counts, never a return statistic (thresholds are committed in R2 before any number).

Columns per New York date d:
  spx_prev_close   SPX close of the previous session's LAST RTH bar (the 16:00 closing print, or the 13:00 print on an early-close day)
  spx_c0959        SPX close of the 09:59 bar (end of the first half-hour), mod 599
  spx_c1500        SPX close of the 15:00 bar (mod 900)
  spx_c1529        SPX close of the 15:29 bar (mod 929)
  spx_c1544        SPX close of the 15:44 bar (mod 944; the published last-half-hour signal end)
  spx_c1600        SPX close of the 16:00 closing-print bar (mod 960)
  rv30_0959        sum of squared 1-minute log returns of SPX RTH closes for bars labelled 09:30..09:59 (= rv_rth_30m at
                   T = 10:00:00 ET + 61 s, consecutive-minute pairs only)
  es_o0931/0946/0959  ES.c.0 OPEN of the first rth bar labelled in [m, m+5] (fill stand-in for an order visible before m)
  es_o1600         ES.c.0 OPEN of the first eth bar labelled in [960, 965] (exit at the first bar after the RTH close)
  es_c1559         ES.c.0 CLOSE of the 15:59 bar
  es_cid_*         contract_id of each of those bars (a trade must stay inside one contract)
  es_rth_n         number of ES rth bars on d (0 on expiry Fridays / holidays)
  early_close      True when SPX has no bar labelled >= 13:01 ET and <= 211 rth bars
  es_day_ret       ES.c.0 within-contract return from the 09:30 bar open to the 15:59 bar close (for the beta regression)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import f2_lib as L


def build(st=None) -> pd.DataFrame:
    st = st or L.store()
    spx = L.load_spx(st)
    es = L.load_es(st)
    out = pd.DataFrame(index=sorted(spx["date"].unique()))
    out.index.name = "date"
    c = {m: L.minute_px(spx, m) for m in (599, 900, 929, 944, 960)}
    out["spx_c0959"], out["spx_c1500"], out["spx_c1529"], out["spx_c1544"], out["spx_c1600"] = c[599], c[900], c[929], c[944], c[960]
    last = spx.sort_values("event_time").groupby("date")["close"].last()   # 16:00 print, or the 13:00 print on early closes
    out["spx_last"] = last
    out["spx_prev_close"] = last.shift(1)
    # early close: fewer than 300 rth bars and no bar labelled >= 13:01
    nb = spx.groupby("date").size()
    mx = spx.groupby("date")["mod"].max()
    out["spx_n"] = nb
    out["early_close"] = (mx <= 781)
    # rv over 09:30..09:59 closes, consecutive-minute pairs only
    w = spx[(spx["mod"] >= 570) & (spx["mod"] <= 599)].copy()
    w["lr"] = np.log(w["close"]).groupby(w["date"]).diff()
    w["gap"] = w["mod"].groupby(w["date"]).diff()
    w.loc[w["gap"] != 1, "lr"] = np.nan
    out["rv30_0959"] = (w["lr"] ** 2).groupby(w["date"]).sum(min_count=1)
    # ES fill stand-ins
    for m, name in ((931, "0931"), (946, "0946"), (959, "0959")):
        f = L.first_open_at_or_after(es, m, slack=5, phases=("rth",))
        out[f"es_o{name}"] = f["px"]
        out[f"es_lbl{name}"] = f["label"]
        out[f"es_cid{name}"] = f["contract_id"].astype(str)
    f = L.first_open_at_or_after(es, 960, slack=5, phases=("eth",))
    out["es_o1600"], out["es_lbl1600"], out["es_cid1600"] = f["px"], f["label"], f["contract_id"].astype(str)
    out["es_c1559"] = L.minute_px(es[es["session_phase"] == "rth"], 959, "close")
    rth = es[es["session_phase"] == "rth"]
    out["es_rth_n"] = rth.groupby("date").size()
    o930 = L.minute_px(rth, 570, "open")
    cid930 = rth[rth["mod"] == 570].groupby("date")["contract_id"].first().astype(str)
    cid1559 = rth[rth["mod"] == 959].groupby("date")["contract_id"].first().astype(str)
    out["es_day_ret"] = np.where(cid930.reindex(out.index) == cid1559.reindex(out.index), out["es_c1559"] / o930.reindex(out.index) - 1.0, np.nan)
    out["es_rth_n"] = out["es_rth_n"].fillna(0).astype(int)
    return out


if __name__ == "__main__":
    import resource
    import time

    t0 = time.time()
    p = build()
    p = p[(p.index >= "2010-06-07")]
    print("sessions", len(p), p.index.min().date(), p.index.max().date(), f"{time.time()-t0:.0f}s",
          "maxrss GB", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2))
    print("early_close", int(p["early_close"].sum()), " es_rth_n==0", int((p["es_rth_n"] == 0).sum()))
    full = p[(~p["early_close"]) & (p["es_rth_n"] > 0)]
    print("full sessions with ES rth", len(full))
    for col in ("spx_prev_close", "spx_c0959", "spx_c1500", "spx_c1529", "spx_c1600", "rv30_0959", "es_o0931", "es_o0946", "es_o0959", "es_o1600", "es_c1559", "es_day_ret"):
        print(f"  {col:15s} missing {int(full[col].isna().sum())}")
    print("fill label distribution 0931:", full["es_lbl0931"].value_counts().to_dict())
    print("fill label distribution 0959:", full["es_lbl0959"].value_counts().to_dict())
    print("fill label distribution 1600:", full["es_lbl1600"].value_counts().to_dict())
    print("contract change 0931->0959:", int((full["es_cid0931"] != full["es_cid0959"]).sum()),
          " 0931->1600:", int((full["es_cid0931"] != full["es_cid1600"]).sum()))
