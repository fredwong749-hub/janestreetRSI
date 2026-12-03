"""RESEARCH-SWEEP-002 arithmetic. Store.as_of ONLY (index_daily VIX + bars_1m SPX); no engine, no evaluator, no
strategy, no feature. As-of the public cutoff 2025-06-30 23:59:59 UTC. Purpose: size the sample question for an
options purchase with the free proxy of the direct VRP instrument: short 30-day variance struck at VIX^2 (the
model-free implied variance Cboe publishes from SPX/SPXW mid quotes) against the SPX realised variance of the following
calendar month (5-minute RTH returns + overnight gap, annualised). Monthly non-overlapping, like Carr-Wu 2009 Table 5 /
BTZ 2009 Table 1 units (percent^2). Also the D7 MinBTL / MinTRL table with the project's exact formulas.
Output: vrp_proxy_arith_out.md (printed to stdout; redirect). Memory: SPX bars ~2 GB RSS.
"""
from __future__ import annotations
import sys, resource
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from src.data.store import Store
from src.backtest.stats.minbtl import (min_backtest_length_years, max_trials_for_length,
                                       min_track_record_length, expected_max_zero_skill)
CUTOFF = pd.Timestamp("2025-06-30T23:59:59Z")
st = Store("/home/fredw/quant/quant-vol-rsi/data/canonical")   # main checkout; the worktree's canonical dir is empty

print("# vrp_proxy_arith.py output (Store.as_of only; run 2026-11-12; as-of 2025-06-30 23:59:59 UTC)\n")

# ---------- D7 arithmetic (pure) ----------
print("## D7: MinBTL(N, SR) years (Bailey et al. 2014 exact form, src/backtest/stats/minbtl.py) and max N per sample length\n")
print("| N | E[max_N] | MinBTL yrs @SR 0.5 | @SR 0.8 | @SR 1.0 |")
print("|---|---|---|---|---|")
for n in [2, 3, 4, 5, 6, 8, 10, 14, 20, 33]:
    print(f"| {n} | {expected_max_zero_skill(n):.3f} | {min_backtest_length_years(n,0.5):.2f} | {min_backtest_length_years(n,0.8):.2f} | {min_backtest_length_years(n,1.0):.2f} |")
print()
print("| sample (years) | max N @SR 0.5 | @SR 0.8 | @SR 1.0 | @SR 1.4 |")
print("|---|---|---|---|---|")
for yrs, lab in [(2.5, "2023-01..2025-06 OPRA (2.5 y)"), (5.5, "2020-01..2025-06 OPRA (5.5 y)"), (12.1, "VX settles 2013-05..2025-06 (12.1 y)"), (15.1, "ES 2010-06..2025-06 (15.1 y)"), (17.5, "SPX/VIX 2008-01..2025-06 (17.5 y)")]:
    print(f"| {lab} | {max_trials_for_length(yrs,0.5)} | {max_trials_for_length(yrs,0.8)} | {max_trials_for_length(yrs,1.0)} | {max_trials_for_length(yrs,1.4)} |")
print()
print("MinTRL (Bailey-LdP 2012; SR* = 0 per the judge's D7 reading; alpha 0.05; Gaussian) in years for a claimed annual SR:")
for sr in [0.5, 0.8, 1.0, 1.4]:
    d = min_track_record_length(sr/np.sqrt(252), 0.0)/252
    m = min_track_record_length(sr/np.sqrt(12), 0.0)/12
    print(f"- SR {sr}: daily periods {d:.2f} y; monthly periods {m:.2f} y")
print()

# ---------- VIX ----------
vix = st.as_of(CUTOFF, "VIX", ["close"], table="index_daily")
vix["day"] = pd.to_datetime(vix["event_time"], utc=True).dt.tz_localize(None).dt.normalize()   # daily rows: event_time = trade date 00:00 UTC
vix = vix.set_index("day")["close"].astype(float).sort_index()
vix = vix[~vix.index.duplicated(keep="last")]

# ---------- SPX realised variance (RTH 5-minute + overnight gap) ----------
spx = st.as_of(CUTOFF, "SPX", ["close", "session_phase"], table="bars_1m")
spx = spx[spx["session_phase"] == "rth"]
ts = pd.to_datetime(spx["event_time"], utc=True).dt.tz_convert("America/New_York")
spx = pd.DataFrame({"ts": ts.values, "close": spx["close"].astype(float).values})
spx["day"] = spx["ts"].dt.normalize().dt.tz_localize(None)
spx["minute"] = spx["ts"].dt.hour * 60 + spx["ts"].dt.minute
spx = spx.sort_values("ts")
five = spx[(spx["minute"] % 5 == 0) | (spx["minute"] == 16*60)]     # 09:30, 09:35, ..., 16:00 closing print
five = five.drop_duplicates(["day", "minute"], keep="last")
five["lr"] = np.log(five["close"]).groupby(five["day"]).diff()
intra = five.groupby("day")["lr"].apply(lambda s: float(np.nansum(s.values**2)))
closes = spx.groupby("day")["close"].last()
opens = spx.groupby("day")["close"].first()
gap = np.log(opens / closes.shift(1)).fillna(0.0)
nbars = spx.groupby("day").size()
ok = nbars >= 200                      # early closes (211 bars) stay; partial vendor days drop
rv_d = (intra + gap**2)[ok] * 252 * 1e4        # annualised, percent^2 (VIX^2 units)
rv_d = rv_d[rv_d.index >= "2008-01-02"]
print(f"SPX sessions used {len(rv_d)} ({rv_d.index.min().date()}..{rv_d.index.max().date()}); median daily RV {rv_d.median():.1f} %^2 (vol {np.sqrt(rv_d.median()):.1f})")
peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6
print(f"peak RSS after SPX load {peak:.2f} GB\n")

# ---------- monthly non-overlapping: VIX^2 at the last close of month m-1 vs mean daily RV over month m ----------
days = rv_d.index
mon = pd.Series(days.to_period("M"), index=days)
rv_m = rv_d.groupby(mon).mean()
ndays = rv_d.groupby(mon).size()
first_day = pd.Series(days, index=days).groupby(mon).first()
first_day = first_day[first_day.index >= pd.Period("2008-02","M")]
vix_prev = pd.Series({m: vix[vix.index < d].iloc[-1] for m, d in first_day.items()})
spx_ret = pd.Series({m: float(np.log(closes[closes.index.to_period("M") == m].iloc[-1] / closes[closes.index < d].iloc[-1])) for m, d in first_day.items()})
df = pd.DataFrame({"vix_prev": vix_prev, "iv2": vix_prev**2, "rv": rv_m, "ndays": ndays, "spx_ret": spx_ret})
df = df[(df.index >= pd.Period("2008-02", "M")) & (df.index <= pd.Period("2025-06", "M"))]
df["vrp"] = df["iv2"] - df["rv"]                 # monthly PnL of a short 30-day variance swap per $1 per percent^2 (ASSUMED struck at VIX^2)
df["log_vrp"] = np.log(df["rv"] / df["iv2"])     # Carr-Wu's ln(RV/SW)

def stats(x: pd.DataFrame, label: str) -> dict:
    p = x["vrp"]
    n = len(p)
    sr = p.mean()/p.std(ddof=1)*np.sqrt(12)
    # HAC t (Newey-West 3 lags) of the mean
    e = p - p.mean(); L = 3
    s2 = (e**2).sum()/n
    for l in range(1, L+1):
        w = 1 - l/(L+1); s2 += 2*w*(e.iloc[l:].values*e.iloc[:-l].values).sum()/n
    t = p.mean()/np.sqrt(s2/n)
    # 10 % vol target: scale so annual vol of monthly PnL = 10 % of base 1.0
    k = 0.10/(p.std(ddof=1)*np.sqrt(12))
    eq = (p*k).cumsum(); dd = (eq - eq.cummax()).min()
    gains = p[p > 0].sort_values(ascending=False)
    top5 = gains.iloc[:5].sum()/p.sum() if p.sum() > 0 else np.nan
    yrs = p.groupby(p.index.year).sum(); ypos = (yrs > 0).mean()
    worst = p.min(); worst_m = p.idxmin()
    # beta on SPX monthly log return (percent^2 per 1.0 return): report rho and alpha t (HAC) instead of raw beta
    X = np.column_stack([np.ones(n), x["spx_ret"].values]); b = np.linalg.lstsq(X, p.values, rcond=None)[0]
    resid = p.values - X@b; rho = np.corrcoef(x["spx_ret"].values, p.values)[0,1]
    a_t = b[0]/(resid.std(ddof=2)/np.sqrt(n)) if n > 3 else np.nan
    return dict(label=label, n=n, mean=p.mean(), std=p.std(ddof=1), sr=sr, t=t, skew=p.skew(), dd10=dd, top5=top5, ypos=ypos,
                worst=worst, worst_m=str(worst_m), rho_spx=rho, alpha=b[0], alpha_t=a_t, log_vrp=x["log_vrp"].mean(),
                share_2020_03=(p.get(pd.Period("2020-03","M"), 0.0)/p.sum() if p.sum() != 0 else np.nan))

rows = []
for lo, hi, lab in [("2008-02","2025-06","full 2008-02..2025-06"), ("2014-01","2025-06","2014-01..2025-06"),
                    ("2020-01","2025-06","OPRA 2020-01..2025-06 (5.5 y)"), ("2023-01","2025-06","OPRA 2023-01..2025-06 (2.5 y)"),
                    ("2020-01","2025-06","ex 2020-03 (5.5 y)")]:
    x = df[(df.index >= pd.Period(lo,"M")) & (df.index <= pd.Period(hi,"M"))]
    if lab.startswith("ex"): x = x[x.index != pd.Period("2020-03","M")]
    rows.append(stats(x, lab))
out = pd.DataFrame(rows).set_index("label")
print("## Free proxy of the direct VRP instrument: short 30-day variance struck at VIX^2 vs next-month SPX RV (monthly, percent^2)\n")
print("Mean/std/worst in percent^2 per month (BTZ 2009 Table 1 reports 18.30 mean on 1990-2007); SR annualised from monthly; t = Newey-West(3) t of the mean; dd10 = max drawdown at a 10 % annual-vol scaling (fraction of base); top5 = share of total PnL from the 5 best months; ypos = share of calendar years positive; rho_spx = correlation with the SPX monthly log return; alpha_t = t of the intercept on SPX; log_vrp = mean ln(RV/IV^2) (Carr-Wu SPX 1996-2003: -0.594).\n")
print(out.round(3).to_string())
print()
print("## By year (percent^2): mean VRP, SR of the year, worst month, VIX^2 mean, RV mean\n")
yr = df.groupby(df.index.year).agg(vrp_mean=("vrp","mean"), vrp_std=("vrp","std"), worst=("vrp","min"), iv2=("iv2","mean"), rv=("rv","mean"), n=("vrp","size"))
yr["sr"] = yr["vrp_mean"]/yr["vrp_std"]*np.sqrt(12)
print(yr.round(1).to_string())
print()
print("## Stress months (percent^2): the months a short-variance book must survive\n")
for m in ["2008-10", "2011-08", "2015-08", "2018-02", "2020-03", "2020-04", "2022-01", "2022-06", "2024-08", "2025-04"]:
    r = df.loc[pd.Period(m,"M")]
    print(f"- {m}: VIX_prev {r.vix_prev:.1f}, IV^2 {r.iv2:.0f}, RV {r.rv:.0f}, VRP {r.vrp:+.0f}")
print()
print("## Cost line (ASSUMED, for the notes): one VIX^2 point of monthly variance notional = 1/12 of an annual point; a $1 per %^2 short at VIX 18 carries 324 %^2 of annual implied = 27 %^2 monthly strike; the proxy's mean here is the gross before any option bid/ask.")
print(f"\npeak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6:.2f} GB")
