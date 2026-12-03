"""Lead pilot after the F3-000001 vote (for debate 2). Store.as_of only, no engine. Questions: (1) D12 sums in USD for the
unconditional and theta=0 front shorts (the share table in f3_000001_falsify_out.md is degenerate because gross ~ 0);
(2) what is the GROSS Sharpe ceiling of the plainest VX carry books on 2013-05-20..2025-06-27 at weekly settle-to-settle
marks with the fewest possible fills: front (>=10 td) and second-nearest contract, fixed 1 contract (no resizing), with
only the 12 switches/yr costed; (3) the same for a monthly hold (switch only when the >=10 td rule forces it).
Usage: uv run python docs/knowledge/F3/scripts/f3_pilot_carry_ceiling.py > docs/knowledge/F3/scripts/f3_pilot_carry_ceiling_out.md
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import f3_lib as L  # noqa: E402
import f3_000001_falsify as F  # noqa: E402

st = L.store(); p, days, vix = F.build(st); sched = F.weekly_schedule(days)
runs = {"A_uncond": F.simulate(p, days, vix, sched, None, "A", "uncond"), "A_th0": F.simulate(p, days, vix, sched, 0.0, "A", "carry"),
        "B_uncond": F.simulate(p, days, vix, sched, None, "B", "uncond")}
print("## D12 sums in USD over the sample (short leg; carry = static-curve roll-down accrued, spot = -N*dVIX, curve = remainder)\n")
rows = {}
for k, r in runs.items():
    on = r["rec"][r["rec"]["on"] == 1]
    rows[k] = {"short_gross": on["short_g"].sum(), "carry_accrued": on["carry"].sum(), "spot": on["spot"].sum(), "curve": on["curve"].sum(),
               "hedge_leg": on["hedge_g"].sum(), "costs_c80": -(r["cost_fills"] * 80).sum(), "net_c80": r["pnl"]["c80"].sum()}
print(L.fmt(pd.DataFrame(rows).T, "{:,.0f}"))

# (2)/(3): 1 contract, settle-to-settle, rank-k target by the >=10 td rule applied to the k-th eligible, costs only on switches
cmap = {c: g.set_index("day").sort_index() for c, g in p.groupby("contract")}
dmap = {d: g for d, g in p.groupby("day")}

def run_fixed(k: int, cadence: str):
    """cadence 'weekly': re-pick the target each Friday; 'hold': keep the contract until the >=10 td rule forces a switch."""
    pnl = pd.Series(0.0, index=days); fills = 0; cur = None; sw = 0
    for d, fill, exit_, d_next in sched:
        rows = dmap[d]; rows = rows[rows["settle"].notna()]
        ok = rows[[F.td_between(days, fill, e) >= F.MIN_TD for e in rows["expiry"]]]
        if len(ok) <= k:
            continue
        pick = ok.iloc[k]["contract"]
        if cadence == "hold" and cur is not None and cur in ok["contract"].values:
            pick = cur
        if pick != cur:
            fills += 2 if cur is not None else 1; sw += 1; cur = pick
        c = cmap[cur]; seg = c.loc[d:d_next]["settle"]
        if seg.isna().any() or len(seg) < 2:
            continue
        pnl.loc[seg.index[1:]] += -(seg.diff().dropna().to_numpy()) * L.PV   # SHORT 1 contract, settle-to-settle
    yrs = (days[-1] - days[0]).days / 365.25
    net80 = pnl.copy(); net80.iloc[-1] -= fills * 80
    out = {"gross_sharpe": L.sharpe(pnl), "gross_usd_per_yr": pnl.sum() / yrs, "vol_usd_ann": pnl.std(ddof=1) * np.sqrt(252),
           "switches_per_yr": sw / yrs, "cost80_usd_per_yr": fills * 80 / yrs, "net80_sharpe": L.sharpe(pnl) - (fills * 80 / yrs) / (pnl.std(ddof=1) * np.sqrt(252)),
           "skew": float(pnl[pnl != 0].skew()), "dd10_full": L.max_dd(L.rescale_to_vol(pnl, 1e6), 1e6), "pos_years": int((pnl.groupby(pnl.index.year).sum() > 0).sum())}
    for w, (a, b) in F.STRESS.items():
        out[f"pnl10_{w[:7]}"] = float(L.rescale_to_vol(pnl, 1e6).loc[a:b].sum() / 1e6)
    return out

print("\n## Gross ceiling: SHORT 1 contract, settle-to-settle marks, 2013-05-20..2025-06-27; net80 charges $80/side on switches only (10% vol rescale for dd/stress)\n")
res = {f"rank{k}_{c}": run_fixed(k, c) for k in (0, 1, 2) for c in ("weekly", "hold")}
print(L.fmt(pd.DataFrame(res).T, "{:.3f}"))
