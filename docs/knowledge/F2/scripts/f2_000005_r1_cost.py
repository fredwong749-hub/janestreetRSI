"""F2-000005 R1 cost-bound arithmetic and record lines (Lead, debate 5, 2026-11-12). Store.as_of ONLY (through
``src.data.store.Store``; same plumbing as f2_lib.py but the ES frame is reduced to 25 per-day fill prices before anything
else is computed, so peak RSS stays under the 6 GB cap). NOT a backtest, NOT a score: an engine stand-in with the engine's
timing (a signal on bar k fills at the open of bar k+2, so a window [H:00, H+1:00) ET is held from the open of the first bar
labelled >= H:01 to the open of the first bar labelled >= (H+1):01) and the round-trip cost of the task card ($31 per 1-lot
round trip at 1x in the eth phase, $62 at 2x, $93 at 3x; the impact-inclusive $34.66 of debate 4 is reported next to it).
All numbers UNVALIDATED.

PRE-COMMITTED before the first return statistic was printed (Lead, R1 of debate 5; task card F2-PANEL-003):
  R1 COST LINE (decides the debate on its own): KILL-in-R1 if the per-window edge of the pre-registered window (the
  overnight-drift hour 02:00-03:00 ET of [S1], 1.48 bp/day documented on ES 1998-2020) measured on ES.c.0 2014-2025 is
  below 10 bp per round trip (the F2 cost bound, killed/F2-000001.md). The documented figure already fails the bound
  (1.48 < 10); the measurement is printed so the record carries the contemporaneous number and the cost in bp.
  RECORD LINES (the Critic's R2 lines of the task card, evaluated for the record on every book below, thresholds fixed
  here): SR_net1x >= 0.773 (D6 => D2 1x), SR_net2x >= 0.3, SR_net3x > 0 (D2); HAC(5) t of the window mean in excess of the
  +3 h shifted control >= 2.0 on 2014-25 AND on the full sample (beta bound / no-mechanism control); every era
  (2010-13, 2014-19, 2020-25) gross mean > 0; DD at the whole-series 10 % vol rescale <= 15 %; ES97.5 of in-market days
  <= 3 x their daily vol; top-5 days <= 25 % of net PnL; >= 60 % of calendar years positive on net; a turnover/cost table.

Windows (NY clock unless stated; the DST shift is in the clock: 02:00 ET = 07:00 UTC under EST, 06:00 UTC under EDT):
  OD      long 02:00-03:00 ET                       ([S1] Table I / Table IX "OD")
  OD+     long 01:30-03:30 ET                       ([S1] Table IX "OD+")
  ON3     long 00:00-03:00 ET                       ([S1] figure 6: the OD is 50 % of the 24:00-03:00 return)
  LSE     long 08:00-09:00 Europe/London            (the European cash open on the European clock; [S1] Table VIII (b):
                                                     the drift follows the London open during the asynchronous-DST weeks)
  OPEN    short 09:00-10:00 ET                      ([S1] "opening hour", -1.2 bp, recession-only)
  TWO     long OD + short OPEN                      (the two-sided book of the task card)
  CTRL_OD long 05:00-06:00 ET                       (OD shifted +3 h: the no-mechanism control)
  CTRL_TWO long 05:00-06:00 + short 12:00-13:00 ET  (TWO shifted +3 h)
Plus the full 24 x era table of hourly fill-to-fill returns (every hour is its own control).
"""
from __future__ import annotations

import gc
import resource
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import f2_lib as L  # noqa: E402

OUT = Path(__file__).with_name("f2_000005_r1_cost_out.md")
BASE = 1_000_000.0
PV = 50.0
RT = {"1x": 31.0, "2x": 62.0, "3x": 93.0}          # task-card convention, USD per 1-lot round trip (eth phase)
RT_IMPACT = 2 * (12.50 + 2.33 + 2.50)                # debate-4 convention incl. sqrt impact: $34.66
SLACK = 5
ERAS = {"2010-13": ("2010-06-07", "2013-12-31"), "2014-19": ("2014-01-01", "2019-12-31"),
        "2020-25": ("2020-01-01", "2025-06-30"), "2014-25": ("2014-01-01", "2025-06-30"),
        "full 2010-25": ("2010-06-07", "2025-06-30")}
RECORD = {"sr_net1": 0.773, "sr_net2": 0.3, "sr_net3": 0.0, "t_vs_ctrl": 2.0, "dd10": 0.15, "es975_mult": 3.0,
          "top5": 0.25, "pos_years": 0.6}

lines: list[str] = []


def say(s: str = "") -> None:
    print(s)
    lines.append(s)


def rss() -> str:
    return f"{resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.2f} GB"


# ----------------------------------------------------------------------------------------------------------- panel
def fill_table(es: pd.DataFrame, bounds: list[int], modcol: str, datecol: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per date: the OPEN (and contract_id) of the first rth/eth bar labelled in [m+1, m+1+SLACK] for each boundary m.
    (A signal on the bar labelled m-1 is visible at m:01; the order fills at the open of the bar labelled m+1.)"""
    px = {}
    cid = {}
    for m in bounds:
        lo, hi = m + 1, m + 1 + SLACK
        x = es[(es[modcol] >= lo) & (es[modcol] <= hi)]
        g = x.sort_values("event_time").groupby(datecol).first()
        px[m] = g["open"]
        cid[m] = g["contract_id"].astype(str)
    return pd.DataFrame(px), pd.DataFrame(cid)


t0 = time.time()
st = L.store()
es = st.as_of(L.CUTOFF, "ES.c.0", ["open", "contract_id", "session_phase"], table="bars_1m")
es = es[es["session_phase"].isin(["rth", "eth"])][["event_time", "open", "contract_id"]].reset_index(drop=True)
es["contract_id"] = es["contract_id"].astype("category")
es["event_time"] = pd.to_datetime(es["event_time"], utc=True)
ny = es["event_time"].dt.tz_convert(L.NY)
es["date"] = ny.dt.tz_localize(None).dt.normalize()
es["mod"] = (ny.dt.hour * 60 + ny.dt.minute).astype("int32")
lon = es["event_time"].dt.tz_convert("Europe/London")
es["ldate"] = lon.dt.tz_localize(None).dt.normalize()
es["lmod"] = (lon.dt.hour * 60 + lon.dt.minute).astype("int32")
del ny, lon
n_rows = len(es)
say(f"ES.c.0 rows (rth+eth) {n_rows:,}; NY dates {es['date'].nunique():,} {es['date'].min().date()}..{es['date'].max().date()}; load {time.time()-t0:.0f}s, maxrss {rss()}")

NY_BOUNDS = sorted({h * 60 for h in range(24)} | {90, 210, 270, 390})     # hourly + 01:30, 03:30, 04:30, 06:30
PX, CID = fill_table(es, NY_BOUNDS, "mod", "date")
LPX, LCID = fill_table(es, [480, 540], "lmod", "ldate")                   # 08:00, 09:00 Europe/London
# daily settlement proxy: close of the last RTH bar (15:59 ET) is not loaded; use the open of the first bar >= 16:01 ET
# (the first eth bar after the settlement) within contract for the ES day return; SPX close-to-close is the roll-free check.
del es
gc.collect()
say(f"fill tables built: {len(PX):,} NY dates x {PX.shape[1]} boundaries; maxrss after freeing the bar frame {rss()}")

spx = st.as_of(L.CUTOFF, "SPX", ["close", "session_phase"], table="bars_1m")
spx = spx[spx["session_phase"] == "rth"][["event_time", "close"]].reset_index(drop=True)
spx["event_time"] = pd.to_datetime(spx["event_time"], utc=True)
sny = spx["event_time"].dt.tz_convert(L.NY)
spx["date"] = sny.dt.tz_localize(None).dt.normalize()
spx["mod"] = (sny.dt.hour * 60 + sny.dt.minute).astype("int32")
spx_close = spx.sort_values("event_time").groupby("date")["close"].last()   # last RTH print (16:00, or 13:00 early close)
del spx, sny
gc.collect()
say(f"SPX daily closes {len(spx_close):,}; maxrss {rss()}")

# next-calendar-day 00:01 fill for the 23:00-24:00 hour
nxt = PX[[0]].copy()
nxt.index = nxt.index - pd.Timedelta(days=1)
PX[1440] = nxt[0].reindex(PX.index)
nc = CID[[0]].copy()
nc.index = nc.index - pd.Timedelta(days=1)
CID[1440] = nc[0].reindex(CID.index)


def win_ret(a: int, b: int, px: pd.DataFrame = PX, cid: pd.DataFrame = CID) -> pd.Series:
    """ln(fill open at boundary b / fill open at boundary a), NaN if either bar is missing or the contract changed."""
    r = np.log(px[b] / px[a])
    same = (cid[a] == cid[b]) & px[a].notna() & px[b].notna()
    return r.where(same)


def stats(r: pd.Series, lags: int = 5) -> dict:
    r = r.dropna()
    if len(r) < 10:
        return {"n": len(r)}
    return {"n": len(r), "mean_bp": 1e4 * r.mean(), "t_hac5": L.nw_t(r.to_numpy(), lags), "sd_bp": 1e4 * r.std(ddof=1),
            "skew": float(r.skew()), "hit": float((r > 0).mean())}


# --------------------------------------------------------------------------------------------- 24 x era hourly table
say("\n# F2-000005 R1 cost-bound arithmetic (Lead, debate 5; UNVALIDATED stand-in, Store.as_of only)\n")
say(f"Panel: ES.c.0 1-minute rth+eth bars {n_rows:,} rows, NY calendar dates with any fill boundary {len(PX):,}, "
    f"2010-06-07..2025-06-30; fills = open of the first bar labelled in [m+1, m+{1+SLACK}] ET for boundary m; returns within "
    f"contract_id only. Costs: task-card round trip ${RT['1x']:.0f} / ${RT['2x']:.0f} / ${RT['3x']:.0f} at 1x/2x/3x (eth half spread 1 tick + "
    f"fees), impact-inclusive ${RT_IMPACT:.2f}. HAC(5) t-statistics.")
say("\n## Table 1. Hourly fill-to-fill ES returns by era (bp per hour per day; HAC t; n). Hour H = [H:00, H+1:00) ET\n")
hour_rets = {h: win_ret(h * 60, (h + 1) * 60) for h in range(24)}
rows = []
for h in range(24):
    row = {"hour ET": f"{h:02d}-{h+1:02d}"}
    for era, (a, b) in ERAS.items():
        s = stats(hour_rets[h].loc[a:b])
        row[era] = f"{s['mean_bp']:+.2f} ({s['t_hac5']:+.1f}, n {s['n']})" if "mean_bp" in s else f"n {s['n']}"
    rows.append(row)
say(L.fmt(pd.DataFrame(rows).set_index("hour ET")))

# ------------------------------------------------------------------------------------- windows: edge vs cost
WINDOWS = {
    "OD long 02:00-03:00 ET": [(120, 180, +1)],
    "OD+ long 01:30-03:30 ET": [(90, 210, +1)],
    "ON3 long 00:00-03:00 ET": [(0, 180, +1)],
    "OPEN short 09:00-10:00 ET": [(540, 600, -1)],
    "CTRL_OD long 05:00-06:00 ET (OD +3 h)": [(300, 360, +1)],
    "CTRL_OPEN short 12:00-13:00 ET (OPEN +3 h)": [(720, 780, -1)],
    "CTRL_OD+ long 04:30-06:30 ET (OD+ +3 h)": [(270, 390, +1)],
    "CTRL_ON3 long 03:00-06:00 ET (ON3 +3 h)": [(180, 360, +1)],
}
leg_ret = {k: sum(sign * win_ret(a, b) for a, b, sign in legs) for k, legs in WINDOWS.items()}
leg_ret["LSE long 08:00-09:00 Europe/London"] = win_ret(480, 540, LPX, LCID)
leg_ret["LSE long 08:00-09:00 Europe/London"].index.name = "date"
# entry price for the notional (bp cost): the first leg's entry fill
entry_px = {k: PX[legs[0][0]] for k, legs in WINDOWS.items()}
entry_px["LSE long 08:00-09:00 Europe/London"] = LPX[480]

say("\n## Table 2. Per-window edge (bp per round trip) against the round-trip cost in bp of the contemporaneous notional\n")
say("edge = mean fill-to-fill return of the window; cost_bp = $31 (1x) / $62 (2x) / $93 (3x) divided by (entry price x $50), "
    "averaged over the window's days; the F2 cost bound asks edge >= 10 bp.\n")
rows = []
for k, r in leg_ret.items():
    for era, (a, b) in ERAS.items():
        rr = r.loc[a:b]
        s = stats(rr)
        if "mean_bp" not in s:
            continue
        notional = (entry_px[k].loc[a:b].reindex(rr.dropna().index) * PV)
        c1 = 1e4 * (RT["1x"] / notional).mean()
        rows.append({"window": k, "era": era, "n": s["n"], "edge_bp": s["mean_bp"], "t": s["t_hac5"], "sd_bp": s["sd_bp"],
                     "cost_bp_1x": c1, "cost_bp_2x": 2 * c1, "cost_bp_3x": 3 * c1, "cost_bp_impact": c1 * RT_IMPACT / RT["1x"],
                     "edge/cost_1x": s["mean_bp"] / c1, "edge>=10bp": "yes" if s["mean_bp"] >= 10 else "NO"})
T2 = pd.DataFrame(rows).set_index("window")
say(L.fmt(T2, "{:.2f}"))

# ----------------------------------------------------------------------------------------------- book stand-ins
BOOKS = {
    "B0 OD long 02-03": [("OD long 02:00-03:00 ET", 1)],
    "B1 TWO: long 02-03 + short 09-10": [("OD long 02:00-03:00 ET", 1), ("OPEN short 09:00-10:00 ET", 1)],
    "B2 OD+ long 01:30-03:30": [("OD+ long 01:30-03:30 ET", 1)],
    "B3 ON3 long 00-03": [("ON3 long 00:00-03:00 ET", 1)],
    "B4 LSE long 08-09 London": [("LSE long 08:00-09:00 Europe/London", 1)],
    "C0 CTRL_OD long 05-06": [("CTRL_OD long 05:00-06:00 ET (OD +3 h)", 1)],
    "C1 CTRL_TWO: long 05-06 + short 12-13": [("CTRL_OD long 05:00-06:00 ET (OD +3 h)", 1), ("CTRL_OPEN short 12:00-13:00 ET (OPEN +3 h)", 1)],
}


def book_pnl(legs: list[tuple[str, int]]) -> pd.DataFrame:
    """Daily $ PnL per lot: gross = sum over legs of PV x entry_px x (exp(r) - 1); one round trip per leg per active day."""
    idx = PX.index
    gross = pd.Series(0.0, index=idx)
    ntrips = pd.Series(0, index=idx)
    for k, _ in legs:
        r = leg_ret[k].reindex(idx)
        px0 = entry_px[k].reindex(idx)
        ok = r.notna()
        gross[ok] += PV * px0[ok] * (np.exp(r[ok]) - 1.0)
        ntrips[ok] += 1
    out = pd.DataFrame({"gross": gross, "trips": ntrips})
    for k, c in RT.items():
        out[f"net_{k}"] = gross - ntrips * c
    out["net_impact"] = gross - ntrips * RT_IMPACT
    return out


def book_eval(v: pd.DataFrame, era: tuple[str, str] = ("2010-06-07", "2025-06-30")) -> dict:
    w = v.loc[era[0]:era[1]]
    act = w["trips"] > 0
    years = (w.index.max() - w.index.min()).days / 365.25
    d = {"active_days/yr": act.sum() / years, "trips/yr": w["trips"].sum() / years,
         "gross_$/yr": w["gross"].sum() / years, "cost_1x_$/yr": (w["trips"] * RT["1x"]).sum() / years}
    # Sharpe on the calendar of active days (the judge's pnl_daily is indexed by NYSE trading date; a 02-03 ET window on a
    # NY calendar date settles on that date's RTH settlement; days without a window are zero-PnL rows): use active rows.
    for col in ["gross", "net_1x", "net_2x", "net_3x", "net_impact"]:
        x = w.loc[act, col]
        d[f"SR_{col}"] = float(x.mean() / x.std(ddof=1) * np.sqrt(252)) if x.std(ddof=1) > 0 else float("nan")
    x = w.loc[act, "net_1x"]
    pnl = w["net_1x"]
    k = (0.10 / np.sqrt(252)) / (x.std(ddof=1) / BASE) if x.std(ddof=1) > 0 else float("nan")  # whole-series rescale on active days
    d["rescale_k"] = k
    eq = (pnl * k).cumsum()
    d["DD10"] = float(((eq.cummax() - eq) / BASE).max())
    xs = x / BASE * k
    d["ES975_sigma_mult"] = float(-xs[xs <= xs.quantile(0.025)].mean() / xs.std(ddof=1))
    d["skew_active"] = float(x.skew())
    tot = x.sum()
    d["top5_share_net"] = float(x.nlargest(5).sum() / tot) if tot > 0 else float("inf")
    g = w.loc[act, "gross"]
    d["top5_share_gross"] = float(g.nlargest(5).sum() / g.sum()) if g.sum() > 0 else float("inf")
    yr = pnl.groupby(pnl.index.year).sum()
    d["pos_years"] = f"{int((yr > 0).sum())}/{len(yr)}"
    d["pos_years_frac"] = float((yr > 0).mean())
    # Gaussian null for the top-5 share with the same n, mean, sd (median of 400 draws, seed 0)
    rng = np.random.default_rng(0)
    n, mu, sd = len(g), g.mean(), g.std(ddof=1)        # the null is only defined for a positive total: use gross
    if n > 20 and sd > 0:
        sims = rng.normal(mu, sd, size=(400, n))
        tops = np.sort(sims, axis=1)[:, -5:].sum(axis=1) / sims.sum(axis=1)
        d["top5_gaussian_null_gross"] = float(np.median(tops))
    return d


say("\n## Table 3. Book stand-ins, 1 lot, full sample 2010-06..2025-06 (UNVALIDATED). Record lines against the pre-committed thresholds\n")
PNL = {b: book_pnl(legs) for b, legs in BOOKS.items()}
rows = []
for b, v in PNL.items():
    d = book_eval(v)
    d14 = book_eval(v, ERAS["2014-25"])
    d["SR_net_1x_2014-25"] = d14["SR_net_1x"]
    d["SR_gross_2014-25"] = d14["SR_gross"]
    rows.append({"book": b, **d})
T3 = pd.DataFrame(rows).set_index("book")
T3f = T3.copy()
for c in T3f.columns:
    if T3f[c].dtype.kind == "f":
        T3f[c] = T3f[c].map(lambda v: "" if pd.isna(v) else ("inf" if np.isinf(v) else f"{v:.3f}"))
say(L.fmt(T3f.T))

say("\n## Table 4. Era split of the books (gross mean bp per active day, HAC t, SR gross, SR net 1x/2x/3x)\n")
rows = []
for b, v in PNL.items():
    for era, (a, b2) in ERAS.items():
        w = v.loc[a:b2]
        act = w["trips"] > 0
        if act.sum() < 10:
            continue
        px0 = entry_px[BOOKS[b][0][0]].reindex(w.index)
        r_bp = 1e4 * w.loc[act, "gross"] / (PV * px0[act])
        d = book_eval(v, (a, b2))
        rows.append({"book": b, "era": era, "n": int(act.sum()), "gross_bp/day": r_bp.mean(), "t": L.nw_t(r_bp.to_numpy(), 5),
                     "SR_gross": d["SR_gross"], "SR_net_1x": d["SR_net_1x"], "SR_net_2x": d["SR_net_2x"], "SR_net_3x": d["SR_net_3x"],
                     "gross_$/yr": d["gross_$/yr"], "cost_1x_$/yr": d["cost_1x_$/yr"]})
say(L.fmt(pd.DataFrame(rows).set_index("book"), "{:.2f}"))

# ------------------------------------------------------------------------------- beta bound and shifted control
say("\n## Table 5. Beta bound and the no-mechanism control (HAC(5))\n")
say("(a) window mean minus the +3 h shifted control: d_t = r_W(t) - r_W+3h(t), HAC t of mean(d). (b) r_W(t) = a + b x r_SPX,cc(t) + e, "
    "where r_SPX,cc is the SPX close-to-close return of the NYSE day whose session contains the window (contemporaneous, "
    "overlapping by construction: mechanical). (c) r_W(t) = a + b x r_SPX,cc(t-1) + e: the inventory-reversal loading of [S1] "
    "(the mechanism test, negative b expected).\n")
spx_cc = np.log(spx_close / spx_close.shift(1))
rows = []
pairs = [("OD long 02:00-03:00 ET", "CTRL_OD long 05:00-06:00 ET (OD +3 h)"), ("OPEN short 09:00-10:00 ET", "CTRL_OPEN short 12:00-13:00 ET (OPEN +3 h)"),
         ("OD+ long 01:30-03:30 ET", "CTRL_OD+ long 04:30-06:30 ET (OD+ +3 h)"), ("ON3 long 00:00-03:00 ET", "CTRL_ON3 long 03:00-06:00 ET (ON3 +3 h)"),
         ("LSE long 08:00-09:00 Europe/London", "CTRL_OD long 05:00-06:00 ET (OD +3 h)")]
for w, c in pairs:
    for era, (a, b) in ERAS.items():
        rw = leg_ret[w].loc[a:b]
        rc = leg_ret[c].reindex(rw.index)
        dd = (rw - rc).dropna()
        # regressions on the NYSE-day SPX return: align the window's NY date to the SPX date (same calendar date; a Sunday-night
        # or holiday-morning window has no SPX day and drops)
        y = rw.dropna()
        x_c = spx_cc.reindex(y.index)
        x_l = spx_cc.shift(1).reindex(y.index)
        ok_c = x_c.notna()
        ok_l = x_l.notna()
        bc, tc = L.ols_hac(y[ok_c].to_numpy(), np.column_stack([np.ones(ok_c.sum()), x_c[ok_c].to_numpy()]))
        bl, tl = L.ols_hac(y[ok_l].to_numpy(), np.column_stack([np.ones(ok_l.sum()), x_l[ok_l].to_numpy()]))
        rows.append({"window": w, "era": era, "n": len(dd), "mean_W_bp": 1e4 * rw.mean(), "mean_ctrl_bp": 1e4 * rc.mean(),
                     "diff_bp": 1e4 * dd.mean(), "t_diff": L.nw_t(dd.to_numpy(), 5),
                     "alpha_cc_bp": 1e4 * bc[0], "t_alpha_cc": float(tc[0]), "beta_cc": float(bc[1]),
                     "alpha_lag_bp": 1e4 * bl[0], "t_alpha_lag": float(tl[0]), "beta_lag": float(bl[1]), "t_beta_lag": float(tl[1])})
T5 = pd.DataFrame(rows).set_index("window")
say(L.fmt(T5, "{:.2f}"))

# ------------------------------------------------------------------------------------------------ stress / years
say("\n## Table 6. Pre-committed stress windows, net 1x $ per lot (B0 OD, B1 TWO, C0 control)\n")
rows = []
for name, (a, b) in L.STRESS.items():
    row = {"window": name}
    for bk in ["B0 OD long 02-03", "B1 TWO: long 02-03 + short 09-10", "C0 CTRL_OD long 05-06"]:
        w = PNL[bk].loc[a:b]
        row[bk] = f"{w['net_1x'].sum():+.0f} (gross {w['gross'].sum():+.0f}, n {int((w['trips'] > 0).sum())})"
    rows.append(row)
say(L.fmt(pd.DataFrame(rows).set_index("window")))

say("\n## Table 7. Calendar years: B0 OD gross and net 1x $ per lot; B1 TWO net 1x; C0 control net 1x\n")
yr = pd.DataFrame({"B0 gross": PNL["B0 OD long 02-03"]["gross"].groupby(PNL["B0 OD long 02-03"].index.year).sum(),
                   "B0 net 1x": PNL["B0 OD long 02-03"]["net_1x"].groupby(PNL["B0 OD long 02-03"].index.year).sum(),
                   "B0 active days": (PNL["B0 OD long 02-03"]["trips"] > 0).groupby(PNL["B0 OD long 02-03"].index.year).sum(),
                   "B1 net 1x": PNL["B1 TWO: long 02-03 + short 09-10"]["net_1x"].groupby(PNL["B0 OD long 02-03"].index.year).sum(),
                   "C0 net 1x": PNL["C0 CTRL_OD long 05-06"]["net_1x"].groupby(PNL["B0 OD long 02-03"].index.year).sum()})
say(L.fmt(yr, "{:.0f}"))

# ------------------------------------------------------------------------------------------------- the lines
say("\n## R1 cost line and record lines\n")
od14 = T2.loc[(T2.index == "OD long 02:00-03:00 ET") & (T2["era"] == "2014-25")].iloc[0]
cost_kill = od14["edge_bp"] < 10.0
say(f"R1 COST LINE: OD window 2014-25 edge {od14['edge_bp']:.2f} bp per round trip (t {od14['t']:.2f}, n {int(od14['n'])}) vs "
    f"cost {od14['cost_bp_1x']:.2f} / {od14['cost_bp_2x']:.2f} / {od14['cost_bp_3x']:.2f} bp at 1x/2x/3x (impact-inclusive "
    f"{od14['cost_bp_impact']:.2f}); documented [S1] 1.48 bp. edge >= 10 bp: {'NO -> KILL-in-R1-on-cost' if cost_kill else 'yes'}")
best = max(((k, r) for k, r in T2[T2['era'] == '2014-25'].iterrows()), key=lambda kr: kr[1]['edge_bp'])
say(f"Best 2014-25 window edge among all windows: {best[0]} {best[1]['edge_bp']:.2f} bp (cost 1x {best[1]['cost_bp_1x']:.2f} bp)")
say("\nRecord lines (every book; thresholds pre-committed in the header):")
rows = []
for b in BOOKS:
    d = T3.loc[b]
    w5 = T5[(T5.index == BOOKS[b][0][0]) & (T5["era"] == "2014-25")]
    wf = T5[(T5.index == BOOKS[b][0][0]) & (T5["era"] == "full 2010-25")]
    t14 = float(w5["t_diff"].iloc[0]) if len(w5) else float("nan")
    tfu = float(wf["t_diff"].iloc[0]) if len(wf) else float("nan")
    eras_pos = all(T3.loc[b, "SR_gross"] is not None for _ in [0])
    fails = {"SR_net1x<0.773": d["SR_net_1x"] < RECORD["sr_net1"], "SR_net2x<0.3": d["SR_net_2x"] < RECORD["sr_net2"],
             "SR_net3x<=0": d["SR_net_3x"] <= RECORD["sr_net3"], "t_vs_ctrl_2014-25<2": not (t14 >= 2.0),
             "t_vs_ctrl_full<2": not (tfu >= 2.0), "DD10>15%": d["DD10"] > RECORD["dd10"],
             "ES975>3sigma": d["ES975_sigma_mult"] > RECORD["es975_mult"], "top5>25%": d["top5_share_net"] > RECORD["top5"],
             "pos_years<60%": d["pos_years_frac"] < RECORD["pos_years"]}
    rows.append({"book": b, "lines_true": sum(fails.values()), "of": len(fails), "failing": ", ".join(k for k, v in fails.items() if v),
                 "t_vs_ctrl_2014-25": t14 if b[0] != "C" else float("nan"), "t_vs_ctrl_full": tfu if b[0] != "C" else float("nan"),
                 "top5_gross": d["top5_share_gross"], "DD10": d["DD10"], "SR_net_1x": d["SR_net_1x"]})
say(L.fmt(pd.DataFrame(rows).set_index("book"), "{:.2f}"))

say(f"\nWall {time.time()-t0:.0f}s, maxrss {rss()}")
OUT.write_text("\n".join(lines) + "\n")
print("wrote", OUT)
