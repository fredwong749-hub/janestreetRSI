"""INFRA-A-000017 reproduction check (F1-000002 implementation plan step 4): evaluate the REGISTERED pure function
``src.features.har.har4_log_fc_1d`` at 10:01:01 ET of every session and compare with the baseline row of
``f1_000002_stability_out.md`` (pooled OOS QLIKE 0.2557 +- 0.002 on 2012-05-04..2025-06-27, n 3,306; beats the random
walk 14/14 years; MZ slope in [0.7, 1.3]; DM t vs bias-adjusted VIX <= -3). Store.as_of only.

Run: uv run python docs/knowledge/F1/scripts/f1_000002_registered_repro.py --store-root data/canonical \
         --out docs/knowledge/F1/scripts/f1_000002_registered_repro_out.md
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import f1_000001_falsify as F  # noqa: E402
from src.data.store import Store  # noqa: E402
from src.features import har  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--store-root", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    store = Store(a.store_root)
    t0 = time.time()
    ev = store.as_of(F.CUTOFF, "SPX", ["close", "session_phase"], table="bars_1m")
    # the chain of every session (the function's own table at the cutoff), then the registered function at each d
    ch = har.chain_table(ev, F.CUTOFF, pd.Timedelta(days=7000))
    dec = (ch.index.tz_localize(F.NY) + har.T_DECISION).tz_convert("UTC")
    fc = np.array([har.har4_log_fc_1d(ev, T) for T in dec])
    wall = time.time() - t0
    Y = ch["Y"]; y = Y.shift(-1)
    fc = pd.Series(fc, index=ch.index)
    vix = F.load_vix(store); vix_d = ((vix / 100.0) ** 2 / 252.0).reindex(ch.index).shift(1)
    vix_adj = vix_d * (Y / vix_d).expanding(min_periods=250).mean().shift(1)
    all_ = pd.concat([y.rename("y"), fc.rename("fc"), Y.rename("rw"), vix_adj.rename("vix_adj")], axis=1).loc["2010-06-07":"2025-06-30"].dropna()
    yv = all_["y"].to_numpy()
    L = {k: F.qlike_series(yv, all_[k].to_numpy()) for k in ("fc", "rw", "vix_adj")}
    yrs = all_.groupby(all_.index.year).apply(lambda g: F.qlike_series(g["y"].to_numpy(), g["fc"].to_numpy()).mean()
                                               < F.qlike_series(g["y"].to_numpy(), g["rw"].to_numpy()).mean())
    m = F.mz(yv, all_["fc"].to_numpy())
    row = {"n": len(all_), "first_oos": str(all_.index.min().date()), "last": str(all_.index.max().date()),
           "QLIKE_fc": L["fc"].mean(), "QLIKE_rw": L["rw"].mean(), "QLIKE_vix_adj": L["vix_adj"].mean(),
           "years_beat_rw": f"{int(yrs.sum())}/{len(yrs)}", "MZ_slope": m["b"],
           "DM_t_vs_vix_adj": F.nw_t(L["fc"] - L["vix_adj"]), "DM_t_vs_rw": F.nw_t(L["fc"] - L["rw"])}
    checks = {"QLIKE within 0.2557 +- 0.002": abs(row["QLIKE_fc"] - 0.2557) <= 0.002,
              "beats rw every year": int(yrs.sum()) == len(yrs),
              "MZ slope in [0.7, 1.3]": 0.7 <= row["MZ_slope"] <= 1.3,
              "DM t vs vix_adj <= -3": row["DM_t_vs_vix_adj"] <= -3.0}
    lines = [f"# F1-000002 reproduction with the registered har4_log_fc_1d (as-of {F.CUTOFF}, store {a.store_root})", "",
             "Registered function evaluated at 10:01:01 ET of every session (O_d point-in-time: 29 returns, labels 09:31-10:00;",
             "the F1 script's O_d also counted the 10:00->10:01 return). Thresholds from f1_000002_stability_out.md (baseline row).", "",
             "| " + " | ".join(row) + " |", "|" + "---|" * len(row),
             "| " + " | ".join(f"{v:.4f}" if isinstance(v, float) else str(v) for v in row.values()) + " |", "",
             *[f"- {k}: {'PASS' if v else 'FAIL'}" for k, v in checks.items()], "",
             f"{len(dec)} evaluations in {wall:.0f} s ({wall / max(1, len(dec)) * 1000:.0f} ms per call incl. the shared fetch)."]
    Path(a.out).write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
