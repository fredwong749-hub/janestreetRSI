"""F2-000006 falsification (Lead, debate 6 R3). Store.as_of only (through f2_lib.store()); per-contract reads of the
dated ES contracts `ES.F.<expiry>` reduced to the event / control dates immediately after each read (a fresh Store per
contract so nothing stays cached). NOT a backtest, NOT a score: an engine stand-in with the engine's timing (a signal
on bar k fills at the open of bar k+2) and configs/costs.yaml per-side costs (ASSUMED). All numbers UNVALIDATED.
Thresholds: the Critic's R2 (b) of debate 6 (debate_parts/d6_r2_critic.md, commit 693e4db), copied into KILL_RULE /
kill() below BEFORE the first run; the Proposer's R1 lines (commit 2b1f71d) are lines 1-4 of that boolean.

Event F = third Friday of the month (sessions.third_friday) if an NYSE day, else the preceding NYSE day; eve = the
previous NYSE day. Contract C(d) = ES.F.<es_next_expiry(d + 1 day)> = the contract whose front window contains d (the
front on non-quarterly days, the NEXT contract on a quarterly expiry Friday). Prices on C(F):
  o16_eve   open of the first eth bar labelled in [16:00, 16:05] ET on the eve   (leg-1 entry fill; signal 15:58)
  o0930     open of the first rth bar labelled in [09:30, 09:35] ET on F         (reversal fill; signal 09:28 eth)
  o1200     open of the first rth bar labelled in [12:00, 12:05] ET on F         (G0 exit fill; signal 11:58)
  o1559     open of the 15:59 bar on F (the last rth bar on an early close)      (G2 exit fill; signal 15:57)
  r_night = ln(o0930 / o16_eve), r_morn = ln(o1200 / o0930), r_day = ln(o1559 / o0930);  G0 = r_night - r_morn,
  G2 = r_night - r_day.  Controls: the same on every other Thursday->Friday NYSE pair (i) and on the second / fourth
  Fridays (ii). Diagnostic on quarterly events: the EXPIRING contract's night (its eve 16:00 open -> its 09:29 last
  print) and the eve-16:00 volume of both contracts.
Stand-in: 1 lot, PV 50; sides $17.33 (eth / rth_open: 1 tick + 2.33 + 2.50), $11.08 (rth_mid), $14.21 (rth_close);
the entry side is booked on the eve (a fill after the eve settlement), the three other sides on F; daily $ on all NYSE
days 2010-06-07..2025-06-30 (zeros when flat). D9: whole-series rescale to 10 % vol on BASE; ES97.5 on (i) Fridays
(PnL days) and (ii) eve + Friday (ruling 12). Peak RSS is printed (budget 6 GB).
"""
from __future__ import annotations

import datetime as dt
import resource
import sys
import time
from math import erf, sqrt
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import f2_lib as L  # noqa: E402
from src.etl.sessions import es_next_expiry, is_es_expiry, third_friday, trading_days  # noqa: E402

BASE = 1_000_000.0
PV = 50.0
SIDE_TICK = 12.5 + 2.33 + 2.5     # eth / rth_open: half spread 1 tick
SIDE_MID = 6.25 + 2.33 + 2.5      # rth_mid
SIDE_CLOSE = 9.375 + 2.33 + 2.5   # rth_close
START, END = "2010-06-07", "2025-06-30"
ERAS = {"2010-13": ("2010-06-01", "2013-12-31"), "2014-18": ("2014-01-01", "2018-12-31"), "2019-25": ("2019-01-01", "2025-06-30"),
        "2014-25": ("2014-01-01", "2025-06-30"), "2010-25": ("2010-06-01", "2025-06-30"), "2010-18": ("2010-06-01", "2018-12-31")}
OUT = Path(__file__).with_name("f2_000006_falsify_out.md")
_lines: list[str] = []


def P(s: str = "") -> None:
    print(s)
    _lines.append(s)


def Phi(x: float) -> float:
    return 0.5 * (1 + erf(x / sqrt(2)))


def Phi_inv(p: float) -> float:
    return NormalDist().inv_cdf(p)


# ---- KILL rule: copied from the Critic's R2 (b) of debate 6 (commit 693e4db) BEFORE the first run ----
KILL_RULE = (
    "KILL(G0) = ANY of: (1) mean(G0, 2014-25) < 10 bp per event; (2) mean(r_night, 2014-25) <= 0 OR mean(r_morn, 2014-25) >= 0; "
    "(3) t_delta_night(2014-25) < 2.0 OR t_delta_night(2010-25) < 2.0 [event night minus control-(i) night, HAC(5) dummy regression]; "
    "(4) t(G0_event - G0_control(ii), 2010-25) < 2.0; (5) SR_net1 < 0.773; (6) SR_net2 < 0.3 OR SR_net3 <= 0; (7) DD10 > 0.15; "
    "(8) ES97.5(Fridays) > 3.0 * sd(Fridays); (9) top5 > 0.25 OR pos_years < 10 of 16; "
    "(10) mean(G0, 2019-25) < 0.5 * max(mean(G0, 2010-18), 0); (11) DSR_judge(G0) < 0.95 at N = 3. "
    "REVISE = KILL(G0) AND some V in {G1 (quarterly only), G2 (close exit)} clears every clause of KILL(V) on its own series AND "
    "DSR_judge(V) >= 0.95. PASS = KILL(G0) false.")


def kill(d: dict) -> tuple[bool, list[str]]:
    c = [
        ("1 mean(2014-25) < 10 bp", d["mean_2014-25_bp"] < 10.0),
        ("2 wrong-signed leg 2014-25", d["night_2014-25_bp"] <= 0 or d["morn_2014-25_bp"] >= 0),
        ("3 t_delta_night < 2 (2014-25 or 2010-25)", d["t_dnight_2014-25"] < 2.0 or d["t_dnight_2010-25"] < 2.0),
        ("4 t(event - control ii) < 2 (2010-25)", d["t_vs_ctrl2_2010-25"] < 2.0),
        ("5 SR_net1 < 0.773", d["SR_net1"] < 0.773),
        ("6 SR_net2 < 0.3 or SR_net3 <= 0", d["SR_net2"] < 0.3 or d["SR_net3"] <= 0),
        ("7 DD10 > 15%", d["DD10"] > 0.15),
        ("8 ES97.5(Fridays) > 3 sd", d["ES975_over_sd_fri"] > 3.0),
        ("9 top5 > 25% or pos_years < 10", d["top5_share"] > 0.25 or d["pos_years"] < 10),
        ("10 decay 2019-25 < 0.5*max(2010-18, 0)", d["mean_2019-25_bp"] < 0.5 * max(d["mean_2010-18_bp"], 0.0)),
        ("11 DSR < 0.95", d["DSR"] < 0.95),
    ]
    return any(v for _, v in c), [f"{k}: {'TRUE' if v else 'false'}" for k, v in c]


# ---- calendar -------------------------------------------------------------------------------------------------
def calendar() -> tuple[pd.DatetimeIndex, pd.DataFrame]:
    days = pd.DatetimeIndex(pd.to_datetime(trading_days("SPX", START, END)))
    dset = set(days.date)
    events = {}
    for y in range(2010, 2026):
        for m in range(1, 13):
            f = third_friday(y, m)
            if not (dt.date(2010, 6, 7) < f <= dt.date(2025, 6, 30)):
                continue
            moved = False
            while f not in dset:
                f -= dt.timedelta(days=1)
                moved = True
            events[f] = moved
    rows = []
    prev = None
    for d in days.date:
        if prev is not None and (d.weekday() == 4 or d in events):
            is_ev = d in events
            rows.append({"F": pd.Timestamp(d), "eve": pd.Timestamp(prev), "event": is_ev, "moved_to_thu": bool(events.get(d, False)),
                         "quarterly": is_es_expiry(d), "second_fourth": (not is_ev) and d.weekday() == 4 and (8 <= d.day <= 14 or 22 <= d.day <= 28),
                         "contract": f"ES.F.{es_next_expiry(d + dt.timedelta(days=1)).isoformat()}",
                         "expiring": f"ES.F.{d.isoformat()}" if is_es_expiry(d) else ""})
        prev = d
    return days, pd.DataFrame(rows)


# ---- per-contract reads ---------------------------------------------------------------------------------------
def _first_open(x: pd.DataFrame, lo: int, hi: int, phases: tuple[str, ...]) -> tuple[float, float, float]:
    y = x[(x["mod"] >= lo) & (x["mod"] <= hi) & (x["session_phase"].isin(phases))]
    if y.empty:
        return np.nan, np.nan, np.nan
    r = y.iloc[0]
    return float(r["open"]), float(r["mod"]), float(r["volume"]) if pd.notna(r["volume"]) else np.nan


def read_contract(contract: str, dates: set) -> dict:
    """{date: {...}} for the requested NY dates of one dated contract; fresh Store, frame freed on return."""
    st = L.store()
    df = st.as_of(L.CUTOFF, contract, ["open", "close", "volume", "session_phase"], table="bars_1m")
    if df.empty:
        return {}
    df = L._ny_cols(df)
    df = df[df["date"].isin(pd.DatetimeIndex(sorted(dates)))].sort_values("event_time")
    out = {}
    for d, x in df.groupby("date"):
        o16, l16, v16 = _first_open(x, 960, 965, ("eth",))
        o0930, l0930, _ = _first_open(x, 570, 575, ("rth",))
        o1200, l1200, _ = _first_open(x, 720, 725, ("rth",))
        rth = x[x["session_phase"] == "rth"]
        o1559 = float(rth["open"].iloc[-1]) if len(rth) else np.nan
        l1559 = float(rth["mod"].iloc[-1]) if len(rth) else np.nan
        out[d] = {"o16": o16, "l16": l16, "v16": v16, "o0930": o0930, "l0930": l0930, "o1200": o1200, "l1200": l1200,
                  "o1559": o1559, "l1559": l1559, "c_last": float(x["close"].iloc[-1]), "l_last": float(x["mod"].iloc[-1]),
                  "n_rth": int(len(rth)), "n_bars": int(len(x))}
    del df
    return out


def build(ev: pd.DataFrame) -> pd.DataFrame:
    need: dict[str, set] = {}
    for _, r in ev.iterrows():
        need.setdefault(r["contract"], set()).update({r["F"], r["eve"]})
        if r["expiring"]:
            need.setdefault(r["expiring"], set()).update({r["F"], r["eve"]})
    px: dict[tuple[str, pd.Timestamp], dict] = {}
    t0 = time.time()
    for c in sorted(need):
        got = read_contract(c, need[c])
        for d, v in got.items():
            px[(c, d)] = v
    print(f"read {len(need)} contracts, {len(px)} contract-dates, {time.time()-t0:.0f}s, maxrss {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6:.2f} GB")
    cols = {}
    for k in ("o16", "l16", "v16"):
        cols[k + "_eve"] = [px.get((r["contract"], r["eve"]), {}).get(k, np.nan) for _, r in ev.iterrows()]
    for k in ("o0930", "l0930", "o1200", "l1200", "o1559", "l1559", "n_rth"):
        cols[k] = [px.get((r["contract"], r["F"]), {}).get(k, np.nan) for _, r in ev.iterrows()]
    # expiring-contract diagnostic on quarterly events
    cols["x_o16_eve"] = [px.get((r["expiring"], r["eve"]), {}).get("o16", np.nan) if r["expiring"] else np.nan for _, r in ev.iterrows()]
    cols["x_v16_eve"] = [px.get((r["expiring"], r["eve"]), {}).get("v16", np.nan) if r["expiring"] else np.nan for _, r in ev.iterrows()]
    cols["x_c_last"] = [px.get((r["expiring"], r["F"]), {}).get("c_last", np.nan) if r["expiring"] else np.nan for _, r in ev.iterrows()]
    cols["x_l_last"] = [px.get((r["expiring"], r["F"]), {}).get("l_last", np.nan) if r["expiring"] else np.nan for _, r in ev.iterrows()]
    e = pd.concat([ev.reset_index(drop=True), pd.DataFrame(cols)], axis=1)
    e["r_night"] = np.log(e["o0930"] / e["o16_eve"])
    e["r_morn"] = np.log(e["o1200"] / e["o0930"])
    e["r_day"] = np.log(e["o1559"] / e["o0930"])
    e["G0"] = e["r_night"] - e["r_morn"]
    e["G2"] = e["r_night"] - e["r_day"]
    e["x_night"] = np.log(e["x_c_last"] / e["x_o16_eve"])
    e["era"] = np.where(e["F"] < "2014-01-01", "2010-13", np.where(e["F"] < "2019-01-01", "2014-18", "2019-25"))
    e["year"] = e["F"].dt.year
    return e


# ---- statistics -----------------------------------------------------------------------------------------------
def in_era(e: pd.DataFrame, era: str) -> pd.DataFrame:
    a, b = ERAS[era]
    return e[(e["F"] >= a) & (e["F"] <= b)]


def mrow(x: pd.Series) -> dict:
    x = x.dropna()
    return {"n": len(x), "mean_bp": 1e4 * x.mean() if len(x) else np.nan, "t": L.nw_t(x.to_numpy(), 5), "sd_bp": 1e4 * x.std(ddof=1) if len(x) > 2 else np.nan,
            "hit": float((x > 0).mean()) if len(x) else np.nan}


def dummy_reg(e: pd.DataFrame, col: str, era: str, ctrl_mask: pd.Series, ev_mask: pd.Series) -> tuple[float, float, int, int]:
    """y = mu + delta * 1[event] on the union of event and control pairs of the era; HAC(5). Returns (delta bp, t, n_ev, n_ctrl)."""
    x = in_era(e, era)
    x = x[(ctrl_mask | ev_mask).reindex(x.index)]
    x = x.dropna(subset=[col])
    if x.empty:
        return np.nan, np.nan, 0, 0
    X = np.column_stack([np.ones(len(x)), ev_mask.reindex(x.index).astype(float).to_numpy()])
    b, t = L.ols_hac(x[col].to_numpy(), X, 5)
    return 1e4 * b[1], float(t[1]), int(ev_mask.reindex(x.index).sum()), int((~ev_mask.reindex(x.index)).sum())


def stand_in(days: pd.DatetimeIndex, e: pd.DataFrame, kind: str) -> pd.DataFrame:
    v = pd.DataFrame(0.0, index=days, columns=["gross", "cost1", "pos", "pos_fri"])
    v.index.name = "date"
    sel = e[e["event"]]
    if kind == "G1":
        sel = sel[sel["quarterly"]]
    n_missing = 0
    for _, r in sel.iterrows():
        exit_px, exit_side = (r["o1559"], SIDE_CLOSE) if kind == "G2" else (r["o1200"], SIDE_MID)
        if any(pd.isna(z) for z in (r["o16_eve"], r["o0930"], exit_px)):
            n_missing += 1
            continue
        v.loc[r["eve"], "cost1"] += SIDE_TICK
        v.loc[r["eve"], "pos"] = 1.0
        v.loc[r["F"], "gross"] += PV * ((r["o0930"] - r["o16_eve"]) + (r["o0930"] - exit_px))
        v.loc[r["F"], "cost1"] += 2 * SIDE_TICK + exit_side
        v.loc[r["F"], "pos"] = 1.0
        v.loc[r["F"], "pos_fri"] = 1.0
    for k in (1, 2, 3):
        v[f"net{k}"] = v["gross"] - k * v["cost1"]
    v.attrs["n_missing"] = n_missing
    v.attrs["n_events"] = int(len(sel)) - n_missing
    return v


def pooled(v: pd.DataFrame) -> dict:
    yrs = len(v) / 252
    d = {"events": v.attrs.get("n_events"), "active_days/yr": float((v["pos"] != 0).sum() / yrs), "gross_$/yr": float(v["gross"].sum() / yrs),
         "cost1_$/yr": float(v["cost1"].sum() / yrs), "SR_gross": L.sharpe(v["gross"])}
    for k in (1, 2, 3):
        d[f"SR_net{k}"] = L.sharpe(v[f"net{k}"])
    tot = v["net1"].sum()
    d["net1_total_$"] = float(tot)
    d["top5_share"] = float(v["net1"].nlargest(5).sum() / tot) if tot > 0 else np.inf
    y = v.groupby(v.index.year)["net1"].sum()
    d["pos_years"] = int((y > 0).sum())
    d["n_years"] = len(y)
    return d


def d9(v: pd.DataFrame) -> dict:
    s = L.rescale_to_vol(v["net1"], BASE)
    r = s / BASE
    out = {"k_lots": float(s.std(ddof=1) / v["net1"].std(ddof=1)) if v["net1"].std(ddof=1) > 0 else np.nan, "DD10": L.max_dd(s, BASE)}
    for tag, mask in (("fri", v["pos_fri"] != 0), ("eve+fri", v["pos"] != 0)):
        act = r[mask]
        es = float(-act[act <= act.quantile(0.025)].mean()) if len(act) > 40 else np.nan
        sd = float(act.std(ddof=1)) if len(act) > 2 else np.nan
        out[f"n_{tag}"] = int(mask.sum())
        out[f"sd_{tag}"] = sd
        out[f"ES975_{tag}"] = es
        out[f"ES975_over_sd_{tag}"] = es / sd if sd and sd > 0 else np.nan
        out[f"skew_{tag}"] = float(act.skew()) if len(act) > 2 else np.nan
    worst = r[v["pos_fri"] != 0].nsmallest(5)
    out["worst5_%equity"] = ", ".join(f"{d.date()} {100*x:.1f}%" for d, x in worst.items())
    return out


def gaussian_null_top5(n_active: int, mean: float, sd: float, draws: int = 400, seed: int = 0) -> float:
    rng = np.random.default_rng(seed)
    x = rng.standard_normal((draws, n_active)) * sd + mean
    tot = x.sum(1)
    top5 = np.sort(x, axis=1)[:, -5:].sum(1)
    ok = tot > 0
    return float(np.median(top5[ok] / tot[ok])) if ok.sum() > 10 else np.inf


def dsr_judge(series: dict[str, pd.Series], name: str) -> dict:
    M = len(series)
    df = pd.DataFrame(series)
    rho = float(np.nanmean(np.corrcoef(df.fillna(0).to_numpy().T)[np.triu_indices(M, 1)])) if M > 1 else 1.0
    n_eff = rho + (1 - rho) * M
    srs = {k: L.sharpe(s) for k, s in series.items()}
    v_ann = float(np.var(list(srs.values()), ddof=1)) if M > 1 else 0.5
    v_d = v_ann / 252
    g = 0.5772156649
    sr0 = np.sqrt(v_d) * ((1 - g) * Phi_inv(1 - 1 / n_eff) + g * Phi_inv(1 - 1 / (n_eff * np.e))) if n_eff > 1 else 0.0
    s = series[name].dropna()
    T = len(s)
    sr_d = s.mean() / s.std(ddof=1)
    sk, ku = float(s.skew()), float(s.kurt()) + 3
    z = (sr_d - sr0) * np.sqrt(T - 1) / np.sqrt(1 - sk * sr_d + (ku - 1) / 4 * sr_d ** 2)
    v05 = 0.5 / 252
    sr0b = np.sqrt(v05) * ((1 - g) * Phi_inv(1 - 1 / M) + g * Phi_inv(1 - 1 / (M * np.e)))
    zb = (sr_d - sr0b) * np.sqrt(T - 1) / np.sqrt(1 - sk * sr_d + (ku - 1) / 4 * sr_d ** 2)
    return {"rho_bar": rho, "N_eff": n_eff, "V[SR]_ann": v_ann, "SR0_ann": sr0 * np.sqrt(252), "SR_ann": srs[name], "DSR": Phi(z), "DSR_prior0.5": Phi(zb)}


def stress(v: pd.DataFrame, e: pd.DataFrame) -> pd.DataFrame:
    s = L.rescale_to_vol(v["net1"], BASE)
    rows = {}
    wins = {**L.STRESS, "2011-08 downgrade": ("2011-08-01", "2011-08-26")}
    for name, (a, b) in wins.items():
        w = v.loc[a:b]
        rows[name] = {"active_days": int((w["pos"] != 0).sum()), "gross_$": float(w["gross"].sum()), "net1x_$": float(w["net1"].sum()),
                      "worst_day_$": float(w["net1"].min()), "DD_in_window_10%": L.max_dd(s.loc[a:b], BASE)}
    return pd.DataFrame(rows).T


def main() -> None:
    t0 = time.time()
    days, ev = calendar()
    P(f"# F2-000006 falsification output (Lead, debate 6 R3; run {dt.date.today()}; Store.as_of only; UNVALIDATED stand-ins)\n")
    P(f"KILL rule (copied before the run, Critic R2 commit 693e4db): {KILL_RULE}\n")
    e = build(ev)
    evs = e[e["event"]]
    P("## 0. Coverage\n")
    P(f"NYSE days {len(days)} ({days[0].date()}..{days[-1].date()}); Thursday->Friday pairs {len(e)}; events {int(e['event'].sum())} "
      f"(quarterly {int(evs['quarterly'].sum())}, moved to Thursday {int(evs['moved_to_thu'].sum())}: {[d.date().isoformat() for d in evs[evs['moved_to_thu']]['F']]}); "
      f"control (i) pairs {int((~e['event']).sum())}; control (ii) second/fourth Fridays {int(e['second_fourth'].sum())}; contracts used {e['contract'].nunique()}")
    P(f"events with a missing fill price (o16_eve / o0930 / o1200 / o1559): "
      f"{int(evs['o16_eve'].isna().sum())} / {int(evs['o0930'].isna().sum())} / {int(evs['o1200'].isna().sum())} / {int(evs['o1559'].isna().sum())}; "
      f"fill-label slips (16:00 fill not at 16:00: {int((evs['l16_eve'] != 960).sum())}; 09:30 fill not at 09:30: {int((evs['l0930'] != 570).sum())}; "
      f"12:00 fill not at 12:00: {int((evs['l1200'] != 720).sum())}); events on an early close (n_rth < 390): {int((evs['n_rth'] < 388).sum())}")
    P(f"control pairs with a missing price: {int(e[~e['event']][['o16_eve','o0930','o1200']].isna().any(axis=1).sum())}; "
      f"quarterly events whose expiring contract last bar is not 09:29: {int((evs[evs['quarterly']]['x_l_last'] != 569).sum())} of {int(evs['quarterly'].sum())}\n")

    P("## 1. Legs by era: events vs controls (bp per period; HAC(5) t; sd; hit rate)\n")
    rows = {}
    for era in ("2010-13", "2014-18", "2019-25", "2014-25", "2010-25"):
        x = in_era(e, era)
        for grp, mask in (("event", x["event"]), ("event quarterly", x["event"] & x["quarterly"]), ("event off-quarterly", x["event"] & ~x["quarterly"]),
                          ("control (i) all other pairs", ~x["event"]), ("control (ii) 2nd/4th Fri", x["second_fourth"])):
            for col in ("r_night", "r_morn", "r_day", "G0", "G2"):
                m = mrow(x.loc[mask, col])
                rows[(era, grp, col)] = m
    t1 = pd.DataFrame(rows).T
    t1.index.names = ["era", "group", "leg"]
    P(L.fmt(t1.reset_index().set_index("era"), "{:.2f}"))
    P()

    P("## 2. Beta bound and no-mechanism control (HAC(5) dummy regressions on the union of events and controls)\n")
    reg_rows = {}
    for era in ("2010-13", "2014-18", "2019-25", "2014-25", "2010-25"):
        for col in ("r_night", "r_morn", "G0", "G2"):
            d1, t1_, ne, nc = dummy_reg(e, col, era, ~e["event"], e["event"])
            d2, t2_, ne2, nc2 = dummy_reg(e, col, era, e["second_fourth"], e["event"])
            d3, t3_, ne3, nc3 = dummy_reg(e, col, era, ~e["event"], e["event"] & e["quarterly"])
            d4, t4_, ne4, nc4 = dummy_reg(e, col, era, ~e["event"], e["event"] & ~e["quarterly"])
            reg_rows[(era, col)] = {"delta_vs_ctrl_i_bp": d1, "t_i": t1_, "n_ev": ne, "n_ctrl_i": nc, "delta_vs_ctrl_ii_bp": d2, "t_ii": t2_, "n_ctrl_ii": nc2,
                                    "delta_quarterly_bp": d3, "t_q": t3_, "delta_offq_bp": d4, "t_offq": t4_}
    t2 = pd.DataFrame(reg_rows).T
    t2.index.names = ["era", "leg"]
    P(L.fmt(t2.reset_index().set_index("era"), "{:.2f}"))
    P()

    P("## 3. Book stand-ins (1 lot, costs-1.0.0 sides, NYSE-day series 2010-06-07..2025-06-30)\n")
    books = {k: stand_in(days, e, k) for k in ("G0", "G1", "G2")}
    tp = pd.DataFrame({k: pooled(v) for k, v in books.items()}).T.apply(pd.to_numeric)
    tp.index.name = "book"
    P(L.fmt(tp, "{:.3f}"))
    P()
    P("### D9 (whole-series 10 % rescale on $1 M; ES97.5 on Fridays = basis (i) and on eve + Friday = basis (ii), ruling 12)\n")
    td9 = pd.DataFrame({k: d9(v) for k, v in books.items()}).T
    for c in td9.columns:
        if c != "worst5_%equity":
            td9[c] = pd.to_numeric(td9[c])
    td9.index.name = "book"
    P(L.fmt(td9, "{:.3f}"))
    P()
    P("### D10 (top-5 share of net 1x; Gaussian null = median top-5 share of 400 Gaussian draws with the book's active-day count, mean and sd; seed 0)\n")
    for k, v in books.items():
        for tag, mask in (("eve+fri (judge)", v["pos"] != 0), ("fri only", v["pos_fri"] != 0)):
            act = v.loc[mask, "net1"]
            P(f"- {k} {tag}: n_active {int(mask.sum())}, mean ${act.mean():.0f}, sd ${act.std(ddof=1):.0f}, observed top-5 share "
              f"{tp.loc[k, 'top5_share']:.3f}, Gaussian null {gaussian_null_top5(int(mask.sum()), act.mean(), act.std(ddof=1)):.3f}")
    P()
    P("### DSR (judge formula over the three GRID net-1x series; prior-0.5 version at M = 3)\n")
    tdsr = pd.DataFrame({k: dsr_judge({kk: vv["net1"] for kk, vv in books.items()}, k) for k in books}).T
    tdsr.index.name = "book"
    P(L.fmt(tdsr, "{:.3f}"))
    P()

    P("## 4. Calendar years (G0: events, gross $, net 1x $; G2 net 1x $)\n")
    g0 = books["G0"]
    y = pd.DataFrame({"events": evs.groupby("year").size(), "G0_gross_$": g0.groupby(g0.index.year)["gross"].sum(), "G0_net1_$": g0.groupby(g0.index.year)["net1"].sum(),
                      "G2_net1_$": books["G2"].groupby(books["G2"].index.year)["net1"].sum(), "G1_net1_$": books["G1"].groupby(books["G1"].index.year)["net1"].sum()})
    y.index.name = "year"
    P(L.fmt(y, "{:.0f}"))
    P()

    P("## 5. Stress windows (G0 and G2; net 1x $ per lot; DD inside the window at the 10 % rescale)\n")
    for k in ("G0", "G2"):
        P(f"### {k}\n")
        P(L.fmt(stress(books[k], e), "{:.3f}"))
        P()
    P("### Pre-committed dated events (G0 legs in bp; net 1x $)\n")
    dated = ["2011-08-19", "2018-02-16", "2020-03-20", "2022-01-21", "2022-03-18", "2022-06-17", "2022-09-16", "2022-12-16", "2024-08-16", "2025-04-17"]
    dd = evs[evs["F"].isin(pd.to_datetime(dated))][["F", "contract", "quarterly", "r_night", "r_morn", "r_day", "G0"]].copy()
    for c in ("r_night", "r_morn", "r_day", "G0"):
        dd[c] = 1e4 * dd[c]
    dd["net1_$"] = [float(g0.loc[f, "net1"]) for f in dd["F"]]
    dd["F"] = dd["F"].dt.date
    P(L.fmt(dd.set_index("F"), "{:.1f}"))
    P()

    P("## 6. Decay and the quarterly / off-quarterly split (G0 bp per event, HAC t)\n")
    for era in ("2010-18", "2019-25", "2010-13", "2014-18", "2019-25"):
        x = in_era(evs, era)
        P(f"- {era}: all {mrow(x['G0'])['mean_bp']:.2f} (t {mrow(x['G0'])['t']:.2f}, n {len(x)}); quarterly {mrow(x[x['quarterly']]['G0'])['mean_bp']:.2f} "
          f"(t {mrow(x[x['quarterly']]['G0'])['t']:.2f}, n {int(x['quarterly'].sum())}); off-quarterly {mrow(x[~x['quarterly']]['G0'])['mean_bp']:.2f} "
          f"(t {mrow(x[~x['quarterly']]['G0'])['t']:.2f}, n {int((~x['quarterly']).sum())})")
    P()

    P("## 7. Diagnostics: quarterly events, expiring vs next contract\n")
    q = evs[evs["quarterly"]]
    P(f"- expiring-contract night (eve 16:00 -> 09:29 last print): {mrow(q['x_night'])['mean_bp']:.2f} bp (t {mrow(q['x_night'])['t']:.2f}, n {mrow(q['x_night'])['n']}); "
      f"next-contract night (the traded leg): {mrow(q['r_night'])['mean_bp']:.2f} bp (t {mrow(q['r_night'])['t']:.2f}); "
      f"next-contract 09:30 open vs expiring 09:29 close, median spread {1e4*np.nanmedian(np.log(q['o0930']/q['x_c_last'])):.1f} bp")
    P(f"- eve-16:00 bar volume on quarterly eves: next contract median {np.nanmedian(q['v16_eve']):.0f}, expiring contract median {np.nanmedian(q['x_v16_eve']):.0f}; "
      f"off-quarterly eves, front contract median {np.nanmedian(evs[~evs['quarterly']]['v16_eve']):.0f}")
    P(f"- Friday PnL beta on the ES day return (G0 Friday net 1x $ vs ln(o1559/o16_eve) of the same event; OLS): ", )
    xx = evs.dropna(subset=["o1559", "o16_eve", "o1200", "o0930"])
    rd = np.log(xx["o1559"] / xx["o16_eve"]).to_numpy()
    pnl = (PV * ((xx["o0930"] - xx["o16_eve"]) + (xx["o0930"] - xx["o1200"]))).to_numpy()
    notional = (PV * xx["o16_eve"]).to_numpy()
    b, t = L.ols_hac(pnl / notional, np.column_stack([np.ones(len(rd)), rd]), 5)
    P(f"  beta {b[1]:.3f} (t {t[1]:.2f}), alpha {1e4*b[0]:.2f} bp/event (t {t[0]:.2f}), n {len(rd)}")
    P()

    P("## 8. KILL evaluation (Critic R2 (b), commit 693e4db)\n")
    results = {}
    for k in ("G0", "G1", "G2"):
        col = "G2" if k == "G2" else "G0"
        sub = evs if k != "G1" else evs[evs["quarterly"]]
        evmask = e["event"] if k != "G1" else (e["event"] & e["quarterly"])
        d = {"mean_2014-25_bp": mrow(in_era(sub, "2014-25")[col])["mean_bp"], "night_2014-25_bp": mrow(in_era(sub, "2014-25")["r_night"])["mean_bp"],
             "morn_2014-25_bp": mrow(in_era(sub, "2014-25")["r_morn" if k != "G2" else "r_day"])["mean_bp"],
             "t_dnight_2014-25": dummy_reg(e, "r_night", "2014-25", ~e["event"], evmask)[1], "t_dnight_2010-25": dummy_reg(e, "r_night", "2010-25", ~e["event"], evmask)[1],
             "t_vs_ctrl2_2010-25": dummy_reg(e, col, "2010-25", e["second_fourth"], evmask)[1],
             "SR_net1": tp.loc[k, "SR_net1"], "SR_net2": tp.loc[k, "SR_net2"], "SR_net3": tp.loc[k, "SR_net3"], "DD10": td9.loc[k, "DD10"],
             "ES975_over_sd_fri": td9.loc[k, "ES975_over_sd_fri"], "top5_share": tp.loc[k, "top5_share"], "pos_years": tp.loc[k, "pos_years"],
             "mean_2019-25_bp": mrow(in_era(sub, "2019-25")[col])["mean_bp"], "mean_2010-18_bp": mrow(in_era(sub, "2010-18")[col])["mean_bp"], "DSR": tdsr.loc[k, "DSR"]}
        killed, lines = kill(d)
        results[k] = (killed, lines, d)
        P(f"### {k}: {'KILL' if killed else 'clears every line'} ({sum(l.endswith('TRUE') for l in lines)} of 11 true)\n")
        P("inputs: " + ", ".join(f"{a} {b:.3f}" if isinstance(b, float) else f"{a} {b}" for a, b in d.items()))
        for l in lines:
            P(f"- {l}")
        P()
    g0k = results["G0"][0]
    rev = [k for k in ("G1", "G2") if not results[k][0] and results[k][2]["DSR"] >= 0.95]
    verdict = "PASS -> SUBMIT" if not g0k else (f"REVISE -> {rev}" if rev else "KILL")
    P(f"**Verdict by the pre-committed rule: {verdict}.** (G1 and G2 lines evaluated on their own series; REVISE needs a variant with every clause false and DSR >= 0.95.)")
    P(f"\nmaxrss {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6:.2f} GB, wall {time.time()-t0:.0f}s")
    OUT.write_text("\n".join(_lines) + "\n")


if __name__ == "__main__":
    main()
