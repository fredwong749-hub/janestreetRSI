"""F2-000007 falsification (Lead, debate 7 R3). Store.as_of only (through f2_lib / f2_daily_panel / f2_macro_panel).
NOT a backtest, NOT a score: an engine stand-in (positions held settle-to-settle at the 15:59 ET ES.c.0 close within
contract, roll legs on the vendor roll, configs/costs.yaml per-side costs $14.21 rth_close, ASSUMED). All numbers
UNVALIDATED. Thresholds: the Critic's R2 (b) of debate 7 (debate_parts/d7_r2_critic.md, commit 77ce66b), copied into
KILL_RULE / kill() below BEFORE the first run; the Proposer's R1 lines (commit eb4513f) are lines 1, 3, 4, 7.

FOMC cycle time (Cieslak, Morse & Vissing-Jorgensen 2014/2019): weekdays Mon-Fri incl. holidays; day 0 = scheduled
decision day (macro_events MACRO.FOMC, scheduled = true, NY date of event_ts); s = weekdays since the last decision,
n = weekdays to the next decision. Numbering (A), candidate: c = -n if 1 <= n <= 6 else s. Numbering (B): c = s except
c = -1 when n = 1. Even = c in {-1, 0..3, 9..13, 19..23, 29..33}; odd weeks -1/1/3/5 = c in {-6..-2, 4..8, 14..18,
24..28}; c >= 34 = "week 7+" (flat in every book). Shifted control = Even(A) of the weekday 5 weekdays earlier.
Books (1 lot, PV 50): G0 long Even(A); G1 long Even(A) / short odd; G2 long weeks 2/4/6 only; C long odd; S long
shifted-even. Daily PnL on NYSE day d = pos(d) * 50 * (close(d) - close(d-1)) within contract; on a vendor roll-in day
(roll_out - close(d-1)) + (close(d) - roll_in); on a quarterly expiry Friday (no ES RTH bar) the mark is carried to
the Monday. Sides $14.21 booked on the fill day (the day before the first day of a position); roll legs 2 x $14.21.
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
import f2_daily_panel as DP  # noqa: E402
from f2_macro_panel import load_macro  # noqa: E402

BASE = 1_000_000.0
PV = 50.0
SIDE = 9.375 + 2.33 + 2.5   # rth_close half spread 0.75 tick + fees + impact
ERAS = {"2010-13": ("2010-06-08", "2013-12-31"), "2014-18": ("2014-01-01", "2018-12-31"), "2019-25": ("2019-01-01", "2025-06-30"),
        "2014-25": ("2014-01-01", "2025-06-30"), "2010-25": ("2010-06-08", "2025-06-30"), "2010-16": ("2010-06-08", "2016-12-31"),
        "2017-25": ("2017-01-01", "2025-06-30"), "2008-25": ("2008-01-03", "2025-06-30")}
OUT = Path(__file__).with_name("f2_000007_falsify_out.md")
_lines: list[str] = []


def P(s: str = "") -> None:
    print(s)
    _lines.append(s)


def Phi(x: float) -> float:
    return 0.5 * (1 + erf(x / sqrt(2)))


def Phi_inv(p: float) -> float:
    return NormalDist().inv_cdf(p)


# ---- KILL rule: copied from the Critic's R2 (b) of debate 7 (commit 77ce66b) BEFORE the first run ----
KILL_RULE = (
    "KILL(G0) = ANY of: (1) t_delta(ES 2014-25) < 2.0 OR t_delta(ES 2010-25) < 2.0 [plain even dummy, HAC(5)]; (2) t_delta(SPX 2008-25) < 2.0; "
    "(3) t(delta - delta_shift, ES 2010-25) < 2.0; (4) delta(ES 2017-25) < 0.5 * max(delta(ES 2010-16), 0); (5) SR_net1 < 0.773; "
    "(6) SR_net2 < 0.3 OR SR_net3 <= 0; (7) DD10 > 0.15; (8) ES97.5(active) > 3.0 * sd(active); (9) top5 > 0.25 OR pos_years < 10 of 16; "
    "(10) DSR_judge(G0) < 0.95 at N = 3. REVISE = KILL(G0) AND some V in {G1 (same delta, |beta| reported), G2 (delta_246)} clears every "
    "clause on its own series AND DSR >= 0.95. PASS = KILL(G0) false.")


def kill(d: dict) -> tuple[bool, list[str]]:
    c = [
        ("1 t_delta(ES 2014-25) < 2 or t_delta(ES 2010-25) < 2", d["t_2014-25"] < 2.0 or d["t_2010-25"] < 2.0),
        ("2 t_delta(SPX 2008-25) < 2", d["t_spx_2008-25"] < 2.0),
        ("3 t(delta - delta_shift, ES 2010-25) < 2", d["t_vs_shift"] < 2.0),
        ("4 decay: delta(2017-25) < 0.5*max(delta(2010-16), 0)", d["delta_2017-25"] < 0.5 * max(d["delta_2010-16"], 0.0)),
        ("5 SR_net1 < 0.773", d["SR_net1"] < 0.773),
        ("6 SR_net2 < 0.3 or SR_net3 <= 0", d["SR_net2"] < 0.3 or d["SR_net3"] <= 0),
        ("7 DD10 > 15%", d["DD10"] > 0.15),
        ("8 ES97.5(active) > 3 sd(active)", d["ES975_over_sd"] > 3.0),
        ("9 top5 > 25% or pos_years < 10", d["top5_share"] > 0.25 or d["pos_years"] < 10),
        ("10 DSR < 0.95", d["DSR"] < 0.95),
    ]
    return any(v for _, v in c), [f"{k}: {'TRUE' if v else 'false'}" for k, v in c]


# ---- cycle time ------------------------------------------------------------------------------------------------
def cycle_table(decisions: pd.DatetimeIndex, start: str, end: str) -> pd.DataFrame:
    wd = pd.bdate_range(start, end)                       # weekdays incl. holidays
    idx = pd.Series(np.arange(len(wd)), index=wd)
    dec = idx.reindex(decisions).dropna().astype(int).to_numpy()
    pos = np.arange(len(wd))
    last = np.searchsorted(dec, pos, side="right") - 1     # index into dec of the last decision <= w
    nxt = np.searchsorted(dec, pos, side="right")          # first decision > w
    s = np.where(last >= 0, pos - dec[np.clip(last, 0, len(dec) - 1)], np.nan)
    n = np.where(nxt < len(dec), dec[np.clip(nxt, 0, len(dec) - 1)] - pos, np.nan)
    cA = np.where((n >= 1) & (n <= 6), -n, s)
    cB = np.where(n == 1, -1, s)
    t = pd.DataFrame({"s": s, "n": n, "cA": cA, "cB": cB}, index=wd)
    even_set = set(range(0, 4)) | set(range(9, 14)) | set(range(19, 24)) | set(range(29, 34)) | {-1}
    odd_set = set(range(-6, -1)) | set(range(4, 9)) | set(range(14, 19)) | set(range(24, 29))
    t["evenA"] = t["cA"].isin(even_set) & t["cA"].notna()
    t["oddA"] = t["cA"].isin(odd_set) & t["cA"].notna()
    t["evenB"] = t["cB"].isin(even_set) & t["cB"].notna()
    t["w0"] = t["cA"].isin({-1, 0, 1, 2, 3})
    t["w246"] = t["cA"].isin(set(range(9, 14)) | set(range(19, 24)) | set(range(29, 34)))
    t["even_shift"] = t["evenA"].shift(5).fillna(False).astype(bool)
    t["w0_shift"] = t["w0"].shift(5).fillna(False).astype(bool)
    t["w246_shift"] = t["w246"].shift(5).fillna(False).astype(bool)

    def wk(c):
        if pd.isna(c):
            return "na"
        c = int(c)
        if -6 <= c <= -2:
            return "-1"
        if c == -1:
            return "0"
        if c >= 34:
            return "7+"
        return str((c + 1) // 5)      # week k = days 5k-1 .. 5k+3 (CMVJ: week 0 = -1..3, week 2 = 9..13, ...)
    t["week"] = t["cA"].map(wk)
    return t


# ---- statistics --------------------------------------------------------------------------------------------------
def hac_ols(y: np.ndarray, X: np.ndarray, lags: int = 5) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    ok = ~(np.isnan(y) | np.isnan(X).any(axis=1))
    y, X = y[ok], X[ok]
    XtX_inv = np.linalg.pinv(X.T @ X)
    b = XtX_inv @ X.T @ y
    u = y - X @ b
    S = (X * u[:, None]).T @ (X * u[:, None])
    for Lg in range(1, lags + 1):
        w = 1.0 - Lg / (lags + 1.0)
        G = (X[Lg:] * u[Lg:, None]).T @ (X[:-Lg] * u[:-Lg, None])
        S += w * (G + G.T)
    V = XtX_inv @ S @ XtX_inv
    return b, b / np.sqrt(np.diag(V)), V


def in_era(p: pd.DataFrame, era: str) -> pd.DataFrame:
    a, b = ERAS[era]
    return p.loc[a:b]


def reg_even(p: pd.DataFrame, col: str, era: str, dummies: list[str], extra_dow: bool = False) -> dict:
    x = in_era(p, era).dropna(subset=[col])
    cols = [np.ones(len(x))] + [x[d].astype(float).to_numpy() for d in dummies]
    if extra_dow:
        for k in range(1, 5):
            cols.append((x.index.day_of_week == k).astype(float))
    X = np.column_stack(cols)
    b, t, V = hac_ols(x[col].to_numpy(), X, 5)
    out = {"n": int(len(x)), "mu_bp": 1e4 * b[0]}
    for i, d in enumerate(dummies, start=1):
        out[f"{d}_bp"] = 1e4 * b[i]
        out[f"t_{d}"] = float(t[i])
    out["_b"], out["_V"] = b, V
    return out


def diff_t(r: dict, i: int, j: int) -> float:
    b, V = r["_b"], r["_V"]
    se = sqrt(V[i, i] + V[j, j] - 2 * V[i, j])
    return float((b[i] - b[j]) / se) if se > 0 else np.nan


def mrow(x: pd.Series) -> dict:
    x = x.dropna()
    return {"n": len(x), "mean_bp": 1e4 * x.mean() if len(x) else np.nan, "t": L.nw_t(x.to_numpy(), 5), "sd_bp": 1e4 * x.std(ddof=1) if len(x) > 2 else np.nan}


def stand_in(p: pd.DataFrame, pos: pd.Series) -> pd.DataFrame:
    """pos(d) in {-1, 0, 1} = the position held from the close of d-1 to the close of d."""
    v = pd.DataFrame(index=p.index)
    v.index.name = "date"
    v["pos"] = pos.reindex(p.index).fillna(0).astype(float)
    v["pos"] = v["pos"].where(p["es_c1559"].notna() | (v["pos"] == 0), np.nan)
    # carry a position over a day without an ES settlement (quarterly expiry Friday): the PnL lands on the next day
    v["pos"] = v["pos"].ffill().fillna(0)
    prev = p["es_c1559"].ffill().shift(1)
    dpx = p["es_c1559"] - prev
    roll = p["es_roll_in"].fillna(False).astype(bool)
    dpx = dpx.where(~roll, (p["es_roll_out_px"] - prev) + (p["es_c1559"] - p["es_roll_in_px"]))
    v["gross"] = (v["pos"] * PV * dpx).fillna(0.0)
    chg = (v["pos"] - v["pos"].shift(1).fillna(0)).abs()
    v["cost1"] = (chg * SIDE).shift(-1).fillna(0.0)          # fills at the 15:59 open of the day before the position day
    v.loc[roll & (v["pos"] != 0), "cost1"] += 2 * SIDE
    v["fill"] = (v["cost1"] > 0)
    v["active"] = (v["pos"] != 0) | v["fill"]
    for k in (1, 2, 3):
        v[f"net{k}"] = v["gross"] - k * v["cost1"]
    return v


def pooled(v: pd.DataFrame) -> dict:
    yrs = len(v) / 252
    d = {"active_days/yr": float(v["active"].sum() / yrs), "pos_days/yr": float((v["pos"] != 0).sum() / yrs), "sides/yr": float(v["cost1"].sum() / SIDE / yrs),
         "gross_$/yr": float(v["gross"].sum() / yrs), "cost1_$/yr": float(v["cost1"].sum() / yrs), "SR_gross": L.sharpe(v["gross"])}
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
    act = r[v["active"]]
    es = float(-act[act <= act.quantile(0.025)].mean())
    sd = float(act.std(ddof=1))
    worst = r[v["pos"] != 0].nsmallest(5)
    return {"k_lots": float(s.std(ddof=1) / v["net1"].std(ddof=1)), "DD10": L.max_dd(s, BASE), "n_active": int(v["active"].sum()), "sd_active": sd,
            "ES975_active": es, "ES975_over_sd": es / sd if sd > 0 else np.nan, "skew_active": float(act.skew()),
            "worst5_%equity": ", ".join(f"{d.date()} {100*x:.1f}%" for d, x in worst.items())}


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
    sr0b = np.sqrt(0.5 / 252) * ((1 - g) * Phi_inv(1 - 1 / M) + g * Phi_inv(1 - 1 / (M * np.e)))
    zb = (sr_d - sr0b) * np.sqrt(T - 1) / np.sqrt(1 - sk * sr_d + (ku - 1) / 4 * sr_d ** 2)
    return {"rho_bar": rho, "N_eff": n_eff, "V[SR]_ann": v_ann, "SR0_ann": sr0 * np.sqrt(252), "SR_ann": srs[name], "DSR": Phi(z), "DSR_prior0.5": Phi(zb)}


def stress(v: pd.DataFrame) -> pd.DataFrame:
    s = L.rescale_to_vol(v["net1"], BASE)
    rows = {}
    for name, (a, b) in {**L.STRESS, "2011-08 downgrade": ("2011-08-01", "2011-08-26")}.items():
        w = v.loc[a:b]
        rows[name] = {"pos_days": int((w["pos"] != 0).sum()), "gross_$": float(w["gross"].sum()), "net1x_$": float(w["net1"].sum()),
                      "worst_day_$": float(w["net1"].min()), "DD_in_window_10%": L.max_dd(s.loc[a:b], BASE)}
    return pd.DataFrame(rows).T


def ci95(x: pd.Series) -> str:
    x = x.dropna()
    m, t = x.mean(), L.nw_t(x.to_numpy(), 5)
    se = m / t if t else np.nan
    return f"{1e4*m:.2f} [{1e4*(m-1.96*se):.2f}, {1e4*(m+1.96*se):.2f}]"


def main() -> None:
    t0 = time.time()
    st = L.store()
    p = DP.build(st)
    m = load_macro(st)
    f = m[(m["instrument_id"] == "MACRO.FOMC") & (m["scheduled"].astype(bool))]
    decisions = pd.DatetimeIndex(sorted(f["date"].unique()))
    unsch = m[(m["instrument_id"] == "MACRO.FOMC") & (~m["scheduled"].astype(bool))]["date"]
    P(f"# F2-000007 falsification output (Lead, debate 7 R3; run {dt.date.today()}; Store.as_of only; UNVALIDATED stand-ins)\n")
    P(f"KILL rule (copied before the run, Critic R2 commit 77ce66b): {KILL_RULE}\n")
    ct = cycle_table(decisions, "2007-12-01", "2025-07-31")
    p = p.join(ct, how="left")
    p["r_es"] = np.log(p["es_c1559"] / p["es_c1559"].ffill().shift(1))
    roll = p["es_roll_in"].fillna(False).astype(bool)
    prev = p["es_c1559"].ffill().shift(1)
    p.loc[roll, "r_es"] = np.log(p.loc[roll, "es_roll_out_px"] / prev[roll]) + np.log(p.loc[roll, "es_c1559"] / p.loc[roll, "es_roll_in_px"])
    p.loc[p["es_c1559"].isna(), "r_es"] = np.nan
    p["r_spx"] = np.log(p["spx_close"] / p["spx_close"].shift(1))
    es = p.loc["2010-06-08":"2025-06-30"]
    P("## 0. Coverage\n")
    P(f"NYSE days {len(p)} ({p.index[0].date()}..{p.index[-1].date()}); ES days with a settlement {int(es['es_c1559'].notna().sum())} of {len(es)}; "
      f"scheduled FOMC decisions in the table {len(decisions)} ({decisions[0].date()}..{decisions[-1].date()}), in the ES window {int(((decisions >= '2010-06-08') & (decisions <= '2025-06-30')).sum())}; "
      f"unscheduled statements (never a reset): {[d.date().isoformat() for d in sorted(unsch.unique())]}")
    cyc_len = pd.Series(np.diff(ct.index.get_indexer(decisions)), index=decisions[1:])
    P(f"cycle lengths in weekdays (decision to decision), ES window: {cyc_len.loc['2010-06-08':].value_counts().sort_index().to_dict()}")
    P(f"NYSE-day shares in the ES window: even(A) {es['evenA'].mean():.3f}, odd(A) {es['oddA'].mean():.3f}, week 7+ {(es['week']=='7+').mean():.3f}; "
      f"even(B) {es['evenB'].mean():.3f}; even(A) and even(B) differ on {int((es['evenA'] != es['evenB']).sum())} days; even(A) vs shifted overlap {float((es['evenA'] & es['even_shift']).sum() / es['evenA'].sum()):.3f}")
    P(f"week 6 (days 29-33) NYSE days in the ES window: {int((es['week'] == '6').sum())}; 2020-03 cycle days: " +
      ", ".join(f"{d.date()}:{int(c)}" for d, c in es.loc['2020-03-09':'2020-03-24', 'cA'].items()))
    P()

    P("## 1. Daily ES and SPX returns by week of the FOMC cycle (numbering A; bp/day, HAC(5) t, n, sd)\n")
    rows = {}
    for era in ("2010-13", "2014-18", "2019-25", "2014-25", "2010-25", "2008-25"):
        x = in_era(p, era)
        for col in (("r_es",) if era != "2008-25" else ("r_spx",)) + (("r_spx",) if era == "2010-25" else ()):
            for wkname in ("-1", "0", "1", "2", "3", "4", "5", "6", "7+"):
                rows[(era, col, f"week {wkname}")] = mrow(x.loc[x["week"] == wkname, col])
            rows[(era, col, "EVEN(A)")] = mrow(x.loc[x["evenA"], col])
            rows[(era, col, "ODD(A)")] = mrow(x.loc[x["oddA"], col])
            rows[(era, col, "ALL")] = mrow(x[col])
            rows[(era, col, "EVEN(B)")] = mrow(x.loc[x["evenB"], col])
            rows[(era, col, "EVEN shifted +1w")] = mrow(x.loc[x["even_shift"], col])
    t1 = pd.DataFrame(rows).T
    t1.index.names = ["era", "series", "group"]
    P(L.fmt(t1.reset_index().set_index("era"), "{:.2f}"))
    P()

    P("## 2. Beta bound: HAC(5) dummy regressions of the daily return on even-week indicators\n")
    regs = {}
    reg_rows = {}
    for era, col in (("2014-25", "r_es"), ("2010-25", "r_es"), ("2010-13", "r_es"), ("2014-18", "r_es"), ("2019-25", "r_es"), ("2010-16", "r_es"), ("2017-25", "r_es"),
                     ("2008-25", "r_spx"), ("2014-25", "r_spx"), ("2010-25", "r_spx")):
        r0 = reg_even(p, col, era, ["evenA"])
        r1 = reg_even(p, col, era, ["evenA"], extra_dow=True)
        r2 = reg_even(p, col, era, ["w0", "w246"])
        r3 = reg_even(p, col, era, ["evenB"])
        r4 = reg_even(p, col, era, ["evenA", "even_shift"])
        r5 = reg_even(p, col, era, ["w0", "w246", "w0_shift", "w246_shift"])
        regs[(era, col)] = {"plain": r0, "dow": r1, "split": r2, "B": r3, "shift": r4, "split_shift": r5}
        x = in_era(p, era).dropna(subset=[col])
        reg_rows[(era, col)] = {"n": r0["n"], "mu_odd_bp": r0["mu_bp"], "delta_even_bp": r0["evenA_bp"], "t_delta": r0["t_evenA"],
                                "delta|dow_bp": r1["evenA_bp"], "t|dow": r1["t_evenA"], "delta_w0_bp": r2["w0_bp"], "t_w0": r2["t_w0"],
                                "delta_w246_bp": r2["w246_bp"], "t_w246": r2["t_w246"], "delta_B_bp": r3["evenB_bp"], "t_B": r3["t_evenB"],
                                "delta_shift_bp": r4["even_shift_bp"], "t_shift": r4["t_even_shift"], "t(delta-delta_shift)": diff_t(r4, 1, 2),
                                "t(w246-w246_shift)": diff_t(r5, 2, 4),
                                "even_excess_over_all_bp": 1e4 * (x.loc[x["evenA"], col].mean() - x[col].mean())}
    t2 = pd.DataFrame(reg_rows).T
    t2.index.names = ["era", "series"]
    P(L.fmt(t2.reset_index().set_index("era"), "{:.2f}"))
    P()
    P("### Decay (even-minus-odd delta on ES with HAC 95 % CI; the published sample ends 2013 (draft) / 2016 (JF))\n")
    for era in ("2010-16", "2017-25", "2010-13", "2014-18", "2019-25"):
        x = in_era(p, era)
        P(f"- {era}: delta {regs[(era, 'r_es')]['plain']['evenA_bp']:.2f} bp/day (t {regs[(era, 'r_es')]['plain']['t_evenA']:.2f}); even-day mean {ci95(x.loc[x['evenA'], 'r_es'])}; "
          f"odd-day mean {ci95(x.loc[x['oddA'], 'r_es'])}; weeks 2/4/6 mean {ci95(x.loc[x['w246'], 'r_es'])}; week 0 mean {ci95(x.loc[x['w0'], 'r_es'])}")
    P()

    P("## 3. Book stand-ins (1 lot, $14.21 per side + roll legs; NYSE-day series 2010-06-08..2025-06-30)\n")
    pos = {"G0": es["evenA"].astype(float), "G1": es["evenA"].astype(float) - es["oddA"].astype(float), "G2": es["w246"].astype(float),
           "C_odd": es["oddA"].astype(float), "S_shift": es["even_shift"].astype(float), "B_evenB": es["evenB"].astype(float)}
    books = {k: stand_in(es, v) for k, v in pos.items()}
    tp = pd.DataFrame({k: pooled(v) for k, v in books.items()}).T.apply(pd.to_numeric)
    tp.index.name = "book"
    P(L.fmt(tp, "{:.3f}"))
    P()
    P("### D9 (whole-series 10 % rescale on $1 M; ES97.5 on active days = position or fill, ruling 12)\n")
    td9 = pd.DataFrame({k: d9(v) for k, v in books.items()}).T
    for c in td9.columns:
        if c != "worst5_%equity":
            td9[c] = pd.to_numeric(td9[c])
    td9.index.name = "book"
    P(L.fmt(td9, "{:.3f}"))
    P()
    P("### D10 (observed top-5 share of net 1x vs the Gaussian null with the book's active-day count, mean and sd; 400 draws, seed 0)\n")
    for k, v in books.items():
        act = v.loc[v["active"], "net1"]
        P(f"- {k}: n_active {int(v['active'].sum())}, mean ${act.mean():.0f}, sd ${act.std(ddof=1):.0f}, observed {tp.loc[k, 'top5_share']:.3f}, "
          f"Gaussian null {gaussian_null_top5(int(v['active'].sum()), act.mean(), act.std(ddof=1)):.3f}")
    P()
    P("### DSR (judge formula over the three GRID net-1x series G0/G1/G2; prior-0.5 version at M = 3)\n")
    grid = {k: books[k]["net1"] for k in ("G0", "G1", "G2")}
    tdsr = pd.DataFrame({k: dsr_judge(grid, k) for k in grid}).T
    tdsr.index.name = "book"
    P(L.fmt(tdsr, "{:.3f}"))
    P()
    P("### G1 (long even / short odd) daily PnL on the ES day return (OLS, HAC 5): beta and alpha\n")
    g1 = books["G1"]
    notional = (PV * es["es_c1559"].ffill().shift(1)).reindex(g1.index)
    yy = (g1["net1"] / notional).to_numpy()
    xx = es["r_es"].to_numpy()
    b, t, _ = hac_ols(yy, np.column_stack([np.ones(len(xx)), xx]), 5)
    P(f"beta {b[1]:.3f} (t {t[1]:.2f}); alpha {1e4*b[0]:.2f} bp/day (t {t[0]:.2f})")
    b0, t0_, _ = hac_ols((books['G0']['net1'] / notional).to_numpy(), np.column_stack([np.ones(len(xx)), xx]), 5)
    P(f"G0 for comparison: beta {b0[1]:.3f} (t {t0_[1]:.2f}); alpha {1e4*b0[0]:.2f} bp/day (t {t0_[0]:.2f})")
    P()

    P("## 4. Calendar years (net 1x $ per lot)\n")
    y = pd.DataFrame({k: v.groupby(v.index.year)["net1"].sum() for k, v in books.items()})
    y.insert(0, "G0_pos_days", books["G0"].groupby(books["G0"].index.year)["pos"].apply(lambda s: int((s != 0).sum())))
    y.index.name = "year"
    P(L.fmt(y, "{:.0f}"))
    P()

    P("## 5. Stress windows (net 1x $ per lot; DD inside the window at the 10 % rescale)\n")
    for k in ("G0", "G1", "G2"):
        P(f"### {k}\n")
        P(L.fmt(stress(books[k]), "{:.3f}"))
        P()
    w = es.loc["2020-02-19":"2020-04-03", ["cA", "week", "evenA", "r_es"]].copy()
    w["r_es_bp"] = 1e4 * w["r_es"]
    w["G0_net1_$"] = books["G0"].loc[w.index, "net1"]
    w.index = w.index.date
    P("### 2020-02-19..04-03 day by day (cycle day, week, even flag, ES bp, G0 net $)\n")
    P(L.fmt(w[["cA", "week", "evenA", "r_es_bp", "G0_net1_$"]], "{:.1f}"))
    P()

    P("## 6. KILL evaluation (Critic R2 (b), commit 77ce66b)\n")
    results = {}
    for k in ("G0", "G1", "G2"):
        if k == "G2":
            dd = {"t_2014-25": regs[("2014-25", "r_es")]["split"]["t_w246"], "t_2010-25": regs[("2010-25", "r_es")]["split"]["t_w246"],
                  "t_spx_2008-25": regs[("2008-25", "r_spx")]["split"]["t_w246"], "t_vs_shift": diff_t(regs[("2010-25", "r_es")]["split_shift"], 2, 4),
                  "delta_2017-25": regs[("2017-25", "r_es")]["split"]["w246_bp"], "delta_2010-16": regs[("2010-16", "r_es")]["split"]["w246_bp"]}
        else:
            dd = {"t_2014-25": regs[("2014-25", "r_es")]["plain"]["t_evenA"], "t_2010-25": regs[("2010-25", "r_es")]["plain"]["t_evenA"],
                  "t_spx_2008-25": regs[("2008-25", "r_spx")]["plain"]["t_evenA"], "t_vs_shift": diff_t(regs[("2010-25", "r_es")]["shift"], 1, 2),
                  "delta_2017-25": regs[("2017-25", "r_es")]["plain"]["evenA_bp"], "delta_2010-16": regs[("2010-16", "r_es")]["plain"]["evenA_bp"]}
        dd.update({"SR_net1": tp.loc[k, "SR_net1"], "SR_net2": tp.loc[k, "SR_net2"], "SR_net3": tp.loc[k, "SR_net3"], "DD10": td9.loc[k, "DD10"],
                   "ES975_over_sd": td9.loc[k, "ES975_over_sd"], "top5_share": tp.loc[k, "top5_share"], "pos_years": tp.loc[k, "pos_years"], "DSR": tdsr.loc[k, "DSR"]})
        killed, lines = kill(dd)
        results[k] = (killed, lines, dd)
        P(f"### {k}: {'KILL' if killed else 'clears every line'} ({sum(l.endswith('TRUE') for l in lines)} of 10 true)\n")
        P("inputs: " + ", ".join(f"{a} {b:.3f}" if isinstance(b, float) else f"{a} {b}" for a, b in dd.items()))
        for l in lines:
            P(f"- {l}")
        P()
    g0k = results["G0"][0]
    rev = [k for k in ("G1", "G2") if not results[k][0] and results[k][2]["DSR"] >= 0.95]
    verdict = "PASS -> SUBMIT" if not g0k else (f"REVISE -> {rev}" if rev else "KILL")
    P(f"**Verdict by the pre-committed rule: {verdict}.**")
    P(f"\nmaxrss {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6:.2f} GB, wall {time.time()-t0:.0f}s")
    OUT.write_text("\n".join(_lines) + "\n")


if __name__ == "__main__":
    main()
