"""Daily panel for month-end / turn-of-month tests (Lead, F2 debate 2). Store.as_of only via f2_lib. Coverage check
only when run as a script (no return statistic is printed until the Critic's R2 thresholds are committed).

One row per NYSE trading day d (sessions.trading_days('SPX')), 2008-01-02..2025-06-30:
  spx_close        SPX last RTH print of d (16:00 closing print, or the 13:00 print on an early close)
  es_o0930         ES.c.0 open of the 09:30 ET bar (first RTH bar) of d; NaN on ES expiry Fridays / holidays
  es_c1559         ES.c.0 close of the last RTH bar of d (the engine's settlement proxy)
  es_o1559         ES.c.0 open of the 15:59 ET bar (the fill stand-in for an order visible after the 15:57 bar)
  es_o_last        ES.c.0 open of the last RTH bar of d (= es_o1559 on full days, the 12:59 bar on early closes)
  es_cid           contract_id of the last RTH bar of d
  es_roll_in       True when the contract of d's last RTH bar differs from the previous ES session's (the vendor roll
                   happened between the two sessions); roll legs: `es_roll_out_px` = last print (close) of the outgoing
                   contract before the roll, `es_roll_in_px` = first print (open) of the incoming contract
  tom              position of d relative to the month end T = last NYSE trading day of the month: 0 on T, -k for the
                   k-th trading day before T, +k for the k-th trading day after T (so +1 is the first day of the next
                   month)
  early_close, es_rth_n
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import f2_lib as L
from src.etl.sessions import trading_days


def build(st=None) -> pd.DataFrame:
    st = st or L.store()
    spx = L.load_spx(st)
    es = L.load_es(st)
    days = pd.DatetimeIndex(pd.to_datetime(trading_days("SPX", "2008-01-02", "2025-06-30")))
    out = pd.DataFrame(index=days)
    out.index.name = "date"
    out["spx_close"] = spx.sort_values("event_time").groupby("date")["close"].last()
    mx = spx.groupby("date")["mod"].max()
    out["early_close"] = (mx <= 781).reindex(days).fillna(False).astype(bool)
    rth = es[es["session_phase"] == "rth"].sort_values("event_time")
    g = rth.groupby("date")
    out["es_rth_n"] = g.size().reindex(days).fillna(0).astype(int)
    out["es_o0930"] = g["open"].first()
    out["es_c1559"] = g["close"].last()
    out["es_o1559"] = L.minute_px(rth, 959, "open")
    out["es_o_last"] = g["open"].last()                                   # open of the last RTH bar (12:59 on early closes)
    out["es_cid"] = g["contract_id"].last().astype(str)
    # roll legs from the full (rth + eth) stream: first bar whose contract differs from the previous bar's
    e = es.sort_values("event_time").reset_index(drop=True)
    cid = e["contract_id"].astype(str)
    chg = (cid != cid.shift()) & cid.shift().notna()
    rolls = pd.DataFrame({
        "roll_ts": e.loc[chg, "event_time"].to_numpy(),
        "out_px": e["close"].shift()[chg].to_numpy(),
        "in_px": e.loc[chg, "open"].to_numpy(),
        "in_cid": cid[chg].to_numpy(),
    })
    # map each roll to the first NYSE trading day whose last RTH bar carries the incoming contract
    first_day = out.reset_index().groupby("es_cid")["date"].min()
    rolls["in_day"] = rolls["in_cid"].map(first_day)
    rolls = rolls.dropna(subset=["in_day"]).set_index("in_day")
    out["es_roll_in"] = out.index.isin(rolls.index)
    out["es_roll_out_px"] = rolls["out_px"].reindex(out.index)
    out["es_roll_in_px"] = rolls["in_px"].reindex(out.index)
    # turn-of-month labels
    ym = out.index.to_period("M")
    pos_in_month = pd.Series(np.arange(len(out)), index=out.index).groupby(ym).cumcount()
    n_in_month = pd.Series(1, index=out.index).groupby(ym).transform("size")
    out["tom"] = (pos_in_month - (n_in_month - 1)).astype(int)          # 0 on T, negative before
    # positive labels: days after the previous month's T
    out["tom_pos"] = (pos_in_month + 1).astype(int)                       # 1 = first trading day of the month
    out["month"] = ym.astype(str)
    return out


if __name__ == "__main__":
    import resource
    import time

    t0 = time.time()
    p = build()
    print("days", len(p), p.index.min().date(), p.index.max().date(), f"{time.time()-t0:.0f}s", "maxrss GB",
          round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2))
    q = p.loc["2010-06-07":]
    print("ES window days", len(q), "es_rth_n==0", int((q["es_rth_n"] == 0).sum()), "early", int(q["early_close"].sum()))
    print("missing es_c1559", int(q["es_c1559"].isna().sum()), "missing es_o1559", int(q[q.es_rth_n > 0]["es_o1559"].isna().sum()),
          "missing spx_close", int(p["spx_close"].isna().sum()))
    print("rolls", int(q["es_roll_in"].sum()), "with both legs", int(q.loc[q["es_roll_in"], ["es_roll_out_px", "es_roll_in_px"]].notna().all(axis=1).sum()))
    r = q[q["es_roll_in"]]
    print("roll-in days by tom label:", r["tom"].value_counts().sort_index().to_dict())
    print("tom range", int(q["tom"].min()), int(q["tom"].max()), " months", q["month"].nunique())
    print("days per tom label (-10..0):", {k: int(v) for k, v in q["tom"].value_counts().sort_index().items() if k >= -10})
