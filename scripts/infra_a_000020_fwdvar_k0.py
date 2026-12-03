"""INFRA-A-000020 K0 facts for the T1 forward-variance features (docs/infra/features.md): weekly coverage of a valid
``vx_fwdvar_dev_front`` / ``_second`` value, AR(1) of the weekly dev, and the first date on which 250 sessions of
valid dev exist (the trial's tradable start). Store.as_of only (through src/features/runtime.py); no strategy, no
payoff, no verdict, no ES-move line (that is the strategy's K0).

    uv run python scripts/infra_a_000020_fwdvar_k0.py [--out docs/infra/features_fwdvar_k0_out.md]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.etl import sessions  # noqa: E402
from src.features import runtime as rt  # noqa: E402

NAMES = ("vx_fwdvar_dev_front", "vx_fwdvar_dev_second")
START, END = dt.date(2013, 5, 20), dt.date(2023, 12, 29)       # Cboe VX settle from 2013-05-20; chains end 2023-12-29
SPEC_K0 = (dt.date(2013, 5, 20), dt.date(2017, 12, 31))        # T1 spec K0 window ("2013-05..2017-12")
EVAL_OFFSET = pd.Timedelta(days=1, hours=15)                    # D + 1 15:00 UTC: both D rows visible (A13)
MIN_HISTORY = 250                                               # T1 spec §Signal 4: expanding z needs >= 250 sessions


def eval_at(D: dt.date) -> dict[str, float]:
    T = pd.Timestamp(D).tz_localize("UTC") + EVAL_OFFSET
    return {n: rt.offline(n, T, "VX") for n in NAMES}


def ar1(x: pd.Series) -> tuple[float, int]:
    """Lag-1 autocorrelation over consecutive weekly pairs where both values are finite."""
    a, b = x.to_numpy(float)[:-1], x.to_numpy(float)[1:]
    m = np.isfinite(a) & np.isfinite(b)
    if m.sum() < 3:
        return float("nan"), int(m.sum())
    return float(np.corrcoef(a[m], b[m])[0, 1]), int(m.sum())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/infra/features_fwdvar_k0_out.md")
    ap.add_argument("--recon", default=None, help="json written by tests/test_features_fwdvar.py (FWDVAR_RECON_OUT)")
    args = ap.parse_args()
    t0 = time.time()
    days = sessions.trading_days("SPX", START, END)
    # weekly D = the last NYSE session of each ISO week
    wk = pd.Series(days, index=pd.DatetimeIndex(days)).groupby(lambda d: d.isocalendar()[:2]).last().sort_values()
    weekly = pd.DataFrame([{"D": pd.Timestamp(D), **eval_at(D)} for D in wk]).set_index("D")
    weekly.to_csv(args.out.replace(".md", "_weekly.csv"))
    print(f"weekly: {len(weekly)} weeks in {time.time() - t0:.0f} s")
    # daily values until 250 valid sessions of each feature exist
    daily = []
    valid = {n: 0 for n in NAMES}
    first250 = {n: None for n in NAMES}
    for D in days:
        v = eval_at(D)
        daily.append({"D": D, **v})
        for n in NAMES:
            if np.isfinite(v[n]):
                valid[n] += 1
                if valid[n] == MIN_HISTORY and first250[n] is None:
                    first250[n] = D
        if all(first250.values()):
            break
    daily = pd.DataFrame(daily).set_index("D")
    daily.to_csv(args.out.replace(".md", "_daily.csv"))
    print(f"daily: {len(daily)} sessions, first {MIN_HISTORY} valid: {first250}, {time.time() - t0:.0f} s")

    lines = ["# INFRA-A-000020 K0 facts: vx_fwdvar_dev_front / vx_fwdvar_dev_second", "",
             f"Store.as_of through src/features/runtime.py; weekly D = last NYSE session of the ISO week, evaluated at "
             f"D + 1 day 15:00 UTC; {len(weekly)} weeks {START}..{END}. No strategy, no payoff, no verdict.", ""]
    lines += ["## Weekly coverage (share of weeks with a finite value)", "", "| window | feature | weeks | valid | share |", "|---|---|---|---|---|"]
    for lo, hi, label in ((SPEC_K0[0], SPEC_K0[1], "2013-05-20..2017-12-31 (spec K0)"), (START, END, f"{START}..{END}"),
                          (dt.date(2018, 1, 1), END, f"2018-01-01..{END}")):
        sub = weekly[(weekly.index >= pd.Timestamp(lo)) & (weekly.index <= pd.Timestamp(hi))]
        for n in NAMES:
            k = int(np.isfinite(sub[n]).sum())
            lines.append(f"| {label} | {n} | {len(sub)} | {k} | {k / len(sub):.3f} |")
    lines += ["", "## Weekly dev: distribution and AR(1)", "", "| window | feature | n | mean | sd | AR(1) | pairs |", "|---|---|---|---|---|---|---|"]
    for lo, hi, label in ((SPEC_K0[0], SPEC_K0[1], "2013-05..2017-12"), (START, END, f"{START}..{END}"), (dt.date(2018, 1, 1), END, f"2018-01..{END}")):
        sub = weekly[(weekly.index >= pd.Timestamp(lo)) & (weekly.index <= pd.Timestamp(hi))]
        for n in NAMES:
            x = sub[n]
            r, pairs = ar1(x)
            lines.append(f"| {label} | {n} | {int(np.isfinite(x).sum())} | {np.nanmean(x):+.3f} | {np.nanstd(x):.3f} | {r:.3f} | {pairs} |")
    yearly = weekly.groupby(weekly.index.year).agg(**{f"{n}_valid": (n, lambda s: int(np.isfinite(s).sum())) for n in NAMES},
                                                   weeks=(NAMES[0], "size"),
                                                   **{f"{n}_mean": (n, lambda s: float(np.nanmean(s)) if np.isfinite(s).any() else float("nan")) for n in NAMES})
    lines += ["", "## Per year (weekly)", "", "| year | weeks | front valid | front mean | second valid | second mean |", "|---|---|---|---|---|---|"]
    for y, row in yearly.iterrows():
        lines.append(f"| {y} | {int(row['weeks'])} | {int(row[NAMES[0] + '_valid'])} | {row[NAMES[0] + '_mean']:+.3f} | {int(row[NAMES[1] + '_valid'])} | {row[NAMES[1] + '_mean']:+.3f} |")
    lines += ["", "## Daily history (tradable start)", ""]
    for n in NAMES:
        k = int(np.isfinite(daily[n]).sum())
        lines.append(f"- {n}: {k} valid of the first {len(daily)} sessions from {START}; the {MIN_HISTORY}th valid "
                     f"session is **{first250[n]}** (first date a {MIN_HISTORY}-session history of valid dev exists).")
    miss = daily[~np.isfinite(daily[NAMES[0]])]
    lines.append(f"- front undefined on {len(miss)} of these sessions" + (f": first ones {[str(d) for d in miss.index[:12]]}" if len(miss) else ""))
    if args.recon:
        rj = json.load(open(args.recon, encoding="utf-8"))
        s = rj["summary"]
        lines += ["", "## Reconciliation of the strip against the VIX close (tests/test_features_fwdvar.py::test_strip_reproduces_vix_close)", "",
                  f"- {s['n_dates']} VX final settlement dates 2014-2023 (seed {s['seed']}), {s['n_defined']} defined: "
                  f"median |100 sqrt(FwdVar) - VIX| / VIX = **{s['median']:.4f}**, p90 = **{s['p90']:.4f}**, max = {s['max']:.4f}."]
    lines += ["", f"Run time {time.time() - t0:.0f} s."]
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
