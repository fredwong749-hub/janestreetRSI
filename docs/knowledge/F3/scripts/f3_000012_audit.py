"""F3-000012 R4 Critic audit diagnostics (no verdict; the R2 rules are applied in f3_000012_volvol_out.md).

Reads ONLY f3_000012_volvol_cycles.csv written by f3_000012_volvol.py (itself Store.as_of only). Lines:
(a) H gross regressed on the cycle's VX move (S - F0)/VIX_t0: intercept = premium ex the residual VX exposure (the
    Black-76 fixed-IV delta over-hedges: corr(g_H, S - F0) < 0), NW-style t via HAC on the intercept (2 lags);
(b) H net of the option leg's quoted half spread + fee only (no VX hedge cost), i.e. how much of the K2 failure is the
    costs-1.3.0 VX hedge charge (ASSUMED numbers in costs.yaml);
(c) U and H by year and by sub-period.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rsi_panel1_lib as L  # noqa: E402

FEE = 0.013
POST = pd.Timestamp("2017-01-01")
OUT = []
def p(s=""):
    print(s); OUT.append(s)

def hac_ols(y, x, lags=2):
    X = np.column_stack([np.ones(len(y)), x]); b = np.linalg.lstsq(X, y, rcond=None)[0]; e = y - X @ b
    n = len(y); XtXi = np.linalg.inv(X.T @ X); S = (X * e[:, None]).T @ (X * e[:, None]) / n
    for l in range(1, lags + 1):
        w = 1 - l / (lags + 1); G = (X[l:] * e[l:, None]).T @ (X[:-l] * e[:-l, None]) / n; S += w * (G + G.T)
    V = n * XtXi @ S @ XtXi; se = np.sqrt(np.diag(V))
    return b, b / se

df = pd.read_csv(HERE / "f3_000012_volvol_cycles.csv", parse_dates=["E", "E_prev", "t0"])
h = df[df["marked_H"] == True].copy()
h["vxmove"] = (h["vro"] - h["F0"]) / h["vix_t0"]
h["opt_cost_idx"] = h["cost_idx_U"]
h["H_net_opt"] = h["H_idx"] - h["opt_cost_idx"]
p("# F3-000012 R4 audit diagnostics (no verdict)")
p("")
for name, s in [("whole 2013-05+", h), ("POST 2017-23", h[h["t0"] >= POST])]:
    b, t = hac_ols(s["H_idx"].to_numpy(float), s["vxmove"].to_numpy(float))
    bu, tu = hac_ols(s["U_idx"].to_numpy(float), s["vxmove"].to_numpy(float))
    m, tn, n = L.nw_t(s["H_net_opt"].to_numpy(float))
    p(f"- {name} (n {len(s)}): H gross on VX move: intercept {b[0]:+.4f} (t {t[0]:+.2f}), slope {b[1]:+.3f} (t {t[1]:+.2f}); "
      f"U gross on VX move: intercept {bu[0]:+.4f} (t {tu[0]:+.2f}), slope {bu[1]:+.3f} (t {tu[1]:+.2f})")
    p(f"  H net of the option leg only (quoted half spread + fee, no VX hedge cost): {m:+.4f} (NW t {tn:+.2f}); "
      f"mean costs in % of VIX: option leg {s['opt_cost_idx'].mean():.4f}, VX hedge {(s['cost_idx_H'] - s['opt_cost_idx']).mean():.4f}")
p("")
p("Mean VX move (S - F0)/VIX_t0 on H cycles: whole {:+.4f}, POST {:+.4f} (negative = futures fell to settlement: roll-down)".format(
    h["vxmove"].mean(), h.loc[h["t0"] >= POST, "vxmove"].mean()))
(HERE / "f3_000012_audit_out.md").write_text("\n".join(OUT) + "\n")
