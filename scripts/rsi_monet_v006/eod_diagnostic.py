"""RSI-MONET-001 UNSCORED diagnostic: the brief's EOD-mid design, off-engine (ruling R2).

Per session D with a valid signal row (signals.py CSV): the nearest SPX/SPXW expiry with v006's clock >= 1 from D
(PM before AM at equal clock), ATM strike = the listed strike nearest the parity forward of D's 16:00 options_eod chain
with both legs two-sided (0 < bid <= ask, preferring source optionsdx.options_eod as v006). 1 straddle:

* entry at D's mid, exit at D+1's mid of the same contracts, or the PM settlement |S - K| (SPX close of D+1 from
  bars_1m) when the straddle expires at D+1's close; a missing / one-sided exit quote -> invalid day (counted);
* delta hedge at D's close: Black straddle delta from the straddle's own implied variance at F, fractional ES
  (1 SPX delta unit x 100 = 2 ES), P&L -delta (S_{D+1} - S_D) x 100 (ES-SPX basis ignored, as volagent P1);
* costs at 1x (costs-1.4.0 as volagent payoffs.py): half the QUOTED spread per leg per side x 100, SPXO fees 1.53 per
  contract side (no exit fee at settlement), ES rth_close half spread 0.75 tick x 12.5 + ES fees 2.33 per contract
  side on |2 delta| contracts at entry and exit. Impact is NOT computable on EOD chains (no reliable volume): absent.

Positions: candidate rule q = sign(s) when |s| > k (long / short), and the unconditional short baseline q = -1 on every
valid day. Daily net = q gross - |q| m cost, m in {0, 1, 2}; annualised Sharpe over all sessions of the window.

    PYTHONPATH=. .venv/bin/python scripts/rsi_monet_v006/eod_diagnostic.py --signals <csv> --out <json>
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from src.data.store import Store
from src.strategies.rsi_monet_v006 import ctx_adapter as ca
from src.strategies.rsi_monet_v006 import strategy as stg
from src.strategies.rsi_monet_v006 import v006_pipeline as v

ROOT = Path(__file__).resolve().parents[2]
MAX_DAYS = 10            # expiries considered: (D, D + 10 calendar days] (the nearest with clock >= 1 is inside)
FIELDS = ["bid", "ask", "strike", "cp_flag", "settlement_time"]
WINDOWS = {"2020-2023": ("2020-01-02", "2023-12-29"), "2010-2023": ("2010-01-04", "2023-12-29")}
BUCKETS = [(0.0, 0.2416438474615985), (0.2416438474615985, 0.3328782227033322),
           (0.3328782227033322, 0.4358178586714903), (0.4358178586714903, math.inf)]


def costs() -> dict[str, float]:
    c = yaml.safe_load((ROOT / "configs/costs.yaml").read_text())
    o, e = c["instruments"]["SPXO"], c["instruments"]["ES"]
    return {"version": c["version"], "opt_fee": sum(float(x["value"]) for x in o["fees_per_contract_per_side"].values()),
            "es_side": float(e["half_spread_ticks"]["rth_close"]["value"]) * float(e["tick_size"]) * float(e["multiplier"])
            + sum(float(x["value"]) for x in e["fees_per_contract_per_side"].values())}


def quotes(fr: pd.DataFrame, day: pd.Timestamp) -> pd.DataFrame:
    fr = fr[(pd.to_datetime(fr["event_time"], utc=True) == day.tz_localize("UTC")).to_numpy()]
    if fr.empty:
        return pd.DataFrame(columns=["iid", "E", "K", "cp", "bid", "ask", "pm"])
    q = pd.DataFrame({"iid": fr["instrument_id"].astype(str).to_numpy(),
                      "rank": (fr["source"].astype(str) != v.PREFERRED_SOURCE).astype(int).to_numpy(),
                      "seq": fr["source_seq"].to_numpy(np.int64), "K": fr["strike"].to_numpy(float),
                      "cp": fr["cp_flag"].astype(str).to_numpy(),
                      "bid": pd.to_numeric(fr["bid"], errors="coerce").to_numpy(float),
                      "ask": pd.to_numeric(fr["ask"], errors="coerce").to_numpy(float),
                      "settle": fr["settlement_time"].astype(str).to_numpy()})
    q = q.sort_values(["iid", "rank", "seq"], kind="stable").drop_duplicates("iid", keep="first")
    q["E"] = pd.to_datetime(q["iid"].str.split(".").str[2])
    root = q["iid"].str.split(".").str[1]
    q["pm"] = (q["settle"] == "PM") | (q["settle"].isin(list(v.MISSING_SETTLE)) & (root == "SPXW"))
    q = q[(q["bid"] > 0) & (q["ask"] >= q["bid"])]
    return q[["iid", "E", "K", "cp", "bid", "ask", "pm"]].reset_index(drop=True)


def pick(q: pd.DataFrame, D: pd.Timestamp, sessions: pd.DatetimeIndex) -> tuple | None:
    cands = []
    for (E, pm), g in q.groupby(["E", "pm"]):
        tau = v.expiry_clock(D, pd.Timestamp(E), bool(pm), sessions)
        if tau >= 1:
            cands.append((tau, not bool(pm), pd.Timestamp(E), bool(pm)))
    for tau, _, E, pm in sorted(cands)[:v.MAX_CANDIDATES]:
        g = q[(q["E"] == E) & (q["pm"] == pm)]
        c = g[g["cp"] == "C"].set_index("K")
        p = g[g["cp"] == "P"].set_index("K")
        ks = sorted(set(c.index) & set(p.index))
        if len(ks) < 2:
            continue
        mc = (c.loc[ks, "bid"] + c.loc[ks, "ask"]) / 2
        mp = (p.loc[ks, "bid"] + p.loc[ks, "ask"]) / 2
        diff = (mc - mp).to_numpy()
        j = int(np.argmin(np.abs(diff)))
        F = float(ks[j] + diff[j])
        K = min(ks, key=lambda k: (abs(k - F), k))
        return E, pm, tau, F, K, c.loc[K], p.loc[K]
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--signals", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--store", default=str(ROOT / "data/canonical"))
    a = ap.parse_args()
    sig = pd.read_csv(a.signals)
    st = Store(a.store)
    cal = ca.Calendar.from_payload(ca.calendar_payload())
    cst = costs()
    days = [pd.Timestamp(d) for d in sig["date"]]
    T_last = ca.trading_cutoff(days[-1]) + pd.Timedelta(days=5)
    bars = st.as_of(T_last, "SPX", ["open", "close", "session_phase"], table="bars_1m")
    closes = v.session_labels(bars, T_last, list(cal.known_at(days[-1].date())))["close_px"]
    del bars
    rows = []
    for i, D in enumerate(days):
        known = cal.known_at(D.date())
        nxt = pd.Timestamp(min(d for d in known if d > D.date()))
        sessions = pd.DatetimeIndex([pd.Timestamp(d) for d in known])
        S0, S1 = float(closes.get(D, np.nan)), float(closes.get(nxt, np.nan))
        rec = {"date": D.date().isoformat(), "valid": False}
        if np.isfinite(S0) and np.isfinite(S1):
            ids = [x for x in ca.option_ids(D, S0) if x.split(".")[2] <= (D + pd.Timedelta(days=MAX_DAYS)).date().isoformat()]
            fr = st.as_of(ca.trading_cutoff(nxt) + pd.Timedelta(hours=5), ids, FIELDS, table="options_eod")
            got = pick(quotes(fr, D), D, sessions)
            if got is not None:
                E, pm, tau, F, K, c0, p0 = got
                M0 = (c0["bid"] + c0["ask"] + p0["bid"] + p0["ask"]) / 2
                h0 = (c0["ask"] - c0["bid"] + p0["ask"] - p0["bid"]) / 2
                w = v.implied_total_variance(F, K, M0)
                dc = v.norm_cdf((math.log(F / K) + 0.5 * w) / math.sqrt(w)) if np.isfinite(w) and w > 0 else (1.0 if F > K else 0.0)
                delta = 2 * dc - 1
                settle = pm and E == nxt
                if settle:
                    M1, h1, fee_sides = abs(S1 - K), 0.0, 2
                    ok = True
                else:
                    q1 = quotes(fr, nxt).set_index("iid")
                    ok = c0["iid"] in q1.index and p0["iid"] in q1.index
                    if ok:
                        c1, p1 = q1.loc[c0["iid"]], q1.loc[p0["iid"]]
                        M1 = (c1["bid"] + c1["ask"] + p1["bid"] + p1["ask"]) / 2
                        h1 = (c1["ask"] - c1["bid"] + p1["ask"] - p1["bid"]) / 2
                        fee_sides = 4
                if ok:
                    gross = (M1 - M0) * 100 - delta * (S1 - S0) * 100
                    cost = (h0 + h1) * 100 + fee_sides * cst["opt_fee"] + 2 * abs(2 * delta) * cst["es_side"]
                    rec.update(valid=True, expiry=E.date().isoformat(), pm=bool(pm), tau=int(tau), K=K, M0=M0, M1=M1,
                               delta=delta, settle=bool(settle), gross_long=gross, cost=cost,
                               spread_cost=(h0 + h1) * 100, fee_cost=fee_sides * cst["opt_fee"],
                               hedge_cost=2 * abs(2 * delta) * cst["es_side"])
                else:
                    rec["invalid"] = "exit_quote"
            else:
                rec["invalid"] = "no_straddle"
        else:
            rec["invalid"] = "no_close"
        rows.append(rec)
        if i % 250 == 0:
            print(i, len(days), D.date(), flush=True)
    df = pd.DataFrame(rows).merge(sig[["date", "s", "explore"]], on="date")
    df.to_csv(Path(a.out).with_suffix(".csv"), index=False)
    out = {"cost_version": cst["version"], "impact": "absent (not computable on EOD chains)", "windows": {}}
    for wn, (lo, hi) in WINDOWS.items():
        w = df[(df["date"] >= lo) & (df["date"] <= hi)].copy()
        w["gross_long"] = w["gross_long"].fillna(0.0)
        w["cost"] = w["cost"].fillna(0.0)
        valid = w["valid"].astype(bool)
        res = {"n_sessions": int(len(w)), "n_valid": int(valid.sum()),
               "invalid": w.loc[~valid, "invalid"].value_counts().to_dict()}
        books = {"short_always": np.where(valid, -1, 0)}
        for qk, k in stg.K_BY_QUANTILE.items():
            s = w["s"].to_numpy(float)
            books[f"k{qk}"] = np.where(valid & np.isfinite(s), np.where(s > k, 1, np.where(s < -k, -1, 0)), 0)
        for name, qv in books.items():
            r = {"days_in": int((qv != 0).sum()), "long_days": int((qv > 0).sum()), "short_days": int((qv < 0).sum())}
            for m in (0, 1, 2):
                pnl = qv * w["gross_long"].to_numpy() - np.abs(qv) * m * w["cost"].to_numpy()
                sd = pnl.std(ddof=1)
                r[f"sr_{m}x"] = float(pnl.mean() / sd * math.sqrt(252)) if sd > 0 else None
                r[f"total_{m}x"] = float(pnl.sum())
            act = qv != 0
            g = (qv * w["gross_long"].to_numpy())[act]
            r["hit_gross"] = float((g > 0).mean()) if act.any() else None
            r["mean_gross"] = float(g.mean()) if act.any() else None
            r["mean_cost"] = float(w["cost"].to_numpy()[act].mean()) if act.any() else None
            r["cost_anatomy_mean"] = {c: float(w[c].to_numpy()[act].mean()) for c in ("spread_cost", "fee_cost", "hedge_cost")} if act.any() else None
            res[name] = r
        # short-straddle gross P&L by |s| bucket (all valid days): the conditioning effect net of the premium
        sb = []
        for lo_b, hi_b in BUCKETS:
            m_ = valid & (w["s"].abs() >= lo_b) & (w["s"].abs() < hi_b)
            g = -w.loc[m_, "gross_long"]
            sb.append({"abs_s": [lo_b, hi_b], "n": int(m_.sum()), "short_hit": float((g > 0).mean()) if m_.any() else None,
                       "short_mean_gross": float(g.mean()) if m_.any() else None,
                       "mean_cost": float(w.loc[m_, "cost"].mean()) if m_.any() else None})
        res["short_by_abs_s"] = sb
        res["explore_split_k0.75"] = {}
        for lab, mm in (("explore", w["explore"].astype(bool)), ("not_explore", ~w["explore"].astype(bool))):
            qv = books["k0.75"][mm.to_numpy()]
            pnl1 = qv * w.loc[mm, "gross_long"].to_numpy() - np.abs(qv) * w.loc[mm, "cost"].to_numpy()
            sd = pnl1.std(ddof=1)
            res["explore_split_k0.75"][lab] = {"n": int(mm.sum()), "days_in": int((qv != 0).sum()),
                                               "sr_1x": float(pnl1.mean() / sd * math.sqrt(252)) if sd > 0 else None}
        out["windows"][wn] = res
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
