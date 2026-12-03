"""F2-000008 falsification (Lead, debate 8 R3). Store.as_of only (through f2_lib / f2_daily_panel / f2_state_panel).
NOT a backtest, NOT a score: an engine stand-in (entry at the 15:01 ET ES.c.0 bar open on the decision day, settle-to-
settle marks at the 15:59 close within contract, exit at the 15:59 fill of NYSE day +15, roll legs on the vendor roll,
configs/costs.yaml per-side costs $11.08 rth_mid / $14.21 rth_close, ASSUMED). All numbers UNVALIDATED. Thresholds: the
Critic's R2 (b) of debate 8 (debate_parts/d8_r2_critic.md, commit e7cdd08), copied into KILL_RULE / kill() below BEFORE
the first run; the Proposer's R1 lines (commit 8e70085) are lines 1, 2/3, 4/5, 6, 9.

Events: the 108 scheduled FOMC decisions 2010-06-23..2023-12-13 with a Bauer-Swanson row (MPS.FOMC, unscheduled false;
available 15:00 ET). sign rule: position = -sign(x) (long after an expansionary = negative surprise). Books (1 lot):
G0 x = mps; G1 x = mps if |mps| >= 0.011 else flat; G2 x = ff1 (flat if 0); controls L (+1 every meeting), Sh (-1),
P (+sign(sp500_emini)), O (-sign(mps_orth), flat when null), E4 (-sign(ed4)). Window: day-0 leg 15:01 -> 15:59 close,
then 15 settle-to-settle days; shifted control = days +21..+35 with the same sign; published window = day-0 close -> +15.
"""
from __future__ import annotations

import datetime as dt
import resource
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import f2_lib as L  # noqa: E402
import f2_000007_falsify as F7  # noqa: E402  (statistics / stand-in helpers; its main() is not run)
import f2_state_panel as SP  # noqa: E402

PV = 50.0
SIDE_IN = 6.25 + 2.33 + 2.5      # 15:01 ET fill: rth_mid half spread 0.5 tick + fees + impact
SIDE_OUT = 9.375 + 2.33 + 2.5    # 15:59 ET fill: rth_close
ROLL = 2 * SIDE_OUT
BASE = 1_000_000.0
H = 15
ERAS = {"2010-15": ("2010-06-01", "2015-12-31"), "2016-19": ("2016-01-01", "2019-12-31"), "2020-23": ("2020-01-01", "2023-12-31"),
        "2014-23": ("2014-01-01", "2023-12-31"), "2016-23": ("2016-01-01", "2023-12-31"), "2010-23": ("2010-06-01", "2023-12-31")}
OUT = Path(__file__).with_name("f2_000008_falsify_out.md")
_lines: list[str] = []


def P(s: str = "") -> None:
    print(s)
    _lines.append(s)


# ---- KILL rule: copied from the Critic's R2 (b) of debate 8 (commit e7cdd08) BEFORE the first run ----
KILL_RULE = (
    "KILL(G0) = ANY of: (1) mean S(2014-23) < 10 bp per event; (2) beta1 on D_exp (r_win, robust t): t < 2.0 on 2010-23 OR on 2014-23; "
    "(3) book alpha (daily net-1x PnL / notional on r_es, HAC 5): t < 2.0 on 2014-23 OR on 2010-23; (4) permutation p(2010-23) > 0.05; "
    "(5) paired t(S - S_shift, 2010-23) < 2.0 OR max(SR_net1(L), SR_net1(Sh)) >= SR_net1(G0); (6) mean S(2016-23) < 30 bp OR HAC t(2016-23) < 2.0; "
    "(7) SR_net1 < 0.773; (8) SR_net2 < 0.3 OR SR_net3 <= 0; (9) DD10 > 15 %; (10) ES97.5(active) > 3.0 sd(active); "
    "(11) top-5 > 25 % OR positive years < 10 of 16; (12) DSR_judge < 0.95 at N = 3. REVISE = KILL(G0) AND some V in {G1, G2} has every clause "
    "false on its own event set and series AND DSR(V) >= 0.95. PASS = KILL(G0) false.")


def kill(d: dict) -> tuple[bool, list[str]]:
    c = [
        ("1 mean S(2014-23) < 10 bp", d["S_2014-23"] < 10.0),
        ("2 t_beta1(2010-23) < 2 or t_beta1(2014-23) < 2", d["t_b1_2010-23"] < 2.0 or d["t_b1_2014-23"] < 2.0),
        ("3 alpha t(2014-23) < 2 or alpha t(2010-23) < 2", d["t_a_2014-23"] < 2.0 or d["t_a_2010-23"] < 2.0),
        ("4 permutation p(2010-23) > 0.05", d["p_perm"] > 0.05),
        ("5 t(S - S_shift) < 2 or an unsigned control SR >= G0", d["t_vs_shift"] < 2.0 or d["SR_ctrl_max"] >= d["SR_net1"]),
        ("6 mean S(2016-23) < 30 bp or t < 2", d["S_2016-23"] < 30.0 or d["t_2016-23"] < 2.0),
        ("7 SR_net1 < 0.773", d["SR_net1"] < 0.773),
        ("8 SR_net2 < 0.3 or SR_net3 <= 0", d["SR_net2"] < 0.3 or d["SR_net3"] <= 0),
        ("9 DD10 > 15%", d["DD10"] > 0.15),
        ("10 ES97.5(active) > 3 sd(active)", d["ES975_over_sd"] > 3.0),
        ("11 top5 > 25% or pos_years < 10", d["top5_share"] > 0.25 or d["pos_years"] < 10),
        ("12 DSR < 0.95", d["DSR"] < 0.95),
    ]
    return any(v for _, v in c), [f"{k}: {'TRUE' if v else 'false'}" for k, v in c]


def sgn(x) -> float:
    return 0.0 if (pd.isna(x) or x == 0) else float(np.sign(x))


def event_book(es: pd.DataFrame, signs: pd.Series) -> pd.DataFrame:
    """signs: position (+1/-1/0) per decision day d0. Day-0 leg from o1501 to c1559, then days 1..H settle-to-settle."""
    idx = es.index
    pos = pd.Series(0.0, index=idx)
    gross = pd.Series(0.0, index=idx)
    cost = pd.Series(0.0, index=idx)
    fill = pd.Series(False, index=idx)
    prev = es["es_c1559"].ffill().shift(1)
    dpx = es["es_c1559"] - prev
    roll = es["es_roll_in"].fillna(False).astype(bool)
    dpx = dpx.where(~roll, (es["es_roll_out_px"] - prev) + (es["es_c1559"] - es["es_roll_in_px"]))
    loc = pd.Series(np.arange(len(idx)), index=idx)
    for d0, s in signs.items():
        if s == 0 or pd.isna(s):
            continue
        i0 = loc[d0]
        win = idx[i0 + 1: i0 + 1 + H]
        pos.loc[win] = s
        gross.loc[d0] += s * PV * (es.at[d0, "es_c1559"] - es.at[d0, "es_o1501"])
        cost.loc[d0] += SIDE_IN
        fill.loc[d0] = True
        cost.loc[win[-1]] += SIDE_OUT
        fill.loc[win[-1]] = True
        cost.loc[win[roll.loc[win]]] += ROLL
    v = pd.DataFrame({"pos": pos}, index=idx)
    v["gross"] = gross + (pos * PV * dpx).fillna(0.0)
    v["cost1"] = cost
    v["fill"] = fill
    v["active"] = (v["pos"] != 0) | v["fill"]
    for k in (1, 2, 3):
        v[f"net{k}"] = v["gross"] - k * v["cost1"]
    v["sides"] = fill.astype(int)
    return v


def pooled(v: pd.DataFrame) -> dict:
    yrs = len(v) / 252
    d = {"active_days/yr": float(v["active"].sum() / yrs), "pos_days/yr": float((v["pos"] != 0).sum() / yrs), "sides/yr": float(v["sides"].sum() / yrs),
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


def alpha_beta(v: pd.DataFrame, es: pd.DataFrame, a: str, b: str) -> tuple[float, float, float, float]:
    notional = (PV * es["es_c1559"].ffill().shift(1)).reindex(v.index)
    y = (v["net1"] / notional).loc[a:b].to_numpy()
    x = es["r_es"].loc[a:b].to_numpy()
    bb, t, _ = F7.hac_ols(y, np.column_stack([np.ones(len(x)), x]), 5)
    return 1e4 * bb[0], float(t[0]), float(bb[1]), float(t[1])


def mrow(x: pd.Series, lags: int = 1) -> dict:
    x = x.dropna()
    return {"n": len(x), "mean_bp": 1e4 * x.mean() if len(x) else np.nan, "t": L.nw_t(x.to_numpy(), lags) if len(x) >= 10 else np.nan,
            "sd_bp": 1e4 * x.std(ddof=1) if len(x) > 2 else np.nan}


def main() -> None:
    t0 = time.time()
    st = L.store()
    p, mps_rows, _cftc = SP.build(st)
    P(f"# F2-000008 falsification output (Lead, debate 8 R3; run {dt.date.today()}; Store.as_of only; UNVALIDATED stand-ins)\n")
    P(f"KILL rule (copied before the run, Critic R2 commit e7cdd08): {KILL_RULE}\n")
    # roll-adjusted daily log return (as debate 7)
    p["r_es"] = np.log(p["es_c1559"] / p["es_c1559"].ffill().shift(1))
    roll = p["es_roll_in"].fillna(False).astype(bool)
    prev = p["es_c1559"].ffill().shift(1)
    p.loc[roll, "r_es"] = np.log(p.loc[roll, "es_roll_out_px"] / prev[roll]) + np.log(p.loc[roll, "es_c1559"] / p.loc[roll, "es_roll_in_px"])
    p.loc[p["es_c1559"].isna(), "r_es"] = np.nan
    es = p.loc["2010-06-08":"2025-06-30"].copy()
    r = es["r_es"].fillna(0.0).to_numpy()
    cr = np.concatenate([[0.0], np.cumsum(r)])
    loc = pd.Series(np.arange(len(es)), index=es.index)
    ev = es[es["mps"].notna()].copy()

    def fwd(i0: int, a: int, b: int) -> float:       # sum of r_es over days i0+a .. i0+b inclusive
        return float(cr[min(i0 + b + 1, len(cr) - 1)] - cr[i0 + a])
    ev["i0"] = loc[ev.index].to_numpy()
    ev["r_day0"] = np.log(ev["es_c1559"] / ev["es_o1501"])
    ev["r_cc15"] = [fwd(i, 1, 15) for i in ev["i0"]]
    ev["r_win"] = ev["r_day0"] + ev["r_cc15"]
    ev["r_win5"] = ev["r_day0"] + np.array([fwd(i, 1, 5) for i in ev["i0"]])
    ev["r_win10"] = ev["r_day0"] + np.array([fwd(i, 1, 10) for i in ev["i0"]])
    ev["r_shift"] = [fwd(i, 21, 35) for i in ev["i0"]]
    ev["r_pre15"] = [float(cr[i] - cr[max(i - 15, 0)]) for i in ev["i0"]]      # days -15..-1 (NW pre-drift, diagnostic)
    ev["sg"] = ev["mps"].map(sgn)
    ev["S"] = -ev["sg"] * ev["r_win"]
    ev["S_cc"] = -ev["sg"] * ev["r_cc15"]
    ev["S5"] = -ev["sg"] * ev["r_win5"]
    ev["S10"] = -ev["sg"] * ev["r_win10"]
    ev["S_shift"] = -ev["sg"] * ev["r_shift"]
    ev["S_day0"] = -ev["sg"] * ev["r_day0"]
    ev["S_pre"] = -ev["sg"] * ev["r_pre15"]
    ev["D_exp"] = (ev["mps"] < 0).astype(float)
    ev["sg_ff1"] = ev["ff1"].map(sgn)
    ev["sg_orth"] = ev["mps_orth"].map(sgn)
    ev["sg_spx"] = ev["sp500_emini"].map(sgn)
    mrow_ed4 = mps_rows[~mps_rows["unscheduled"]].drop_duplicates("date").set_index("date")["ed4"]
    ev["ed4"] = mrow_ed4.reindex(ev.index)
    ev["sg_ed4"] = ev["ed4"].map(sgn)
    ev["year"] = ev.index.year

    P("## 0. Coverage\n")
    P(f"NYSE days in the ES window {len(es)}; events with a surprise {len(ev)} ({ev.index[0].date()}..{ev.index[-1].date()}); "
      f"sign(mps) > 0: {int((ev['sg'] > 0).sum())}, < 0: {int((ev['sg'] < 0).sum())}; ff1 = 0 on {int((ev['sg_ff1'] == 0).sum())} events; "
      f"mps_orth null on {int(ev['sg_orth'].eq(0).sum())}; windows spanning a roll {int(sum(es['es_roll_in'].iloc[i+1:i+16].any() for i in ev['i0']))}; "
      f"sign agreement with sign(mps): ed4 {float((ev['sg_ed4'] == ev['sg']).mean()):.3f}, ff1 (non-zero) {float((ev.loc[ev['sg_ff1'] != 0, 'sg_ff1'] == ev.loc[ev['sg_ff1'] != 0, 'sg']).mean()):.3f}, "
      f"mps_orth (non-null) {float((ev.loc[ev['sg_orth'] != 0, 'sg_orth'] == ev.loc[ev['sg_orth'] != 0, 'sg']).mean()):.3f}, sp500_emini {float((ev['sg_spx'] == -ev['sg']).mean()):.3f} (share where the equity move has the sign the rule trades)")
    P(f"maxrss after the panel {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6:.2f} GB\n")

    P("## 1. Event table by era (bp per event; HAC(1) t across events; the rule's signed return S = -sign(mps) x window return)\n")
    rows = {}
    regs = {}
    for era, (a, b) in ERAS.items():
        x = ev.loc[a:b]
        d = {"n": len(x), "n_exp": int((x["sg"] < 0).sum())}
        for col in ("r_win",):
            d["r_win|contr_bp"] = 1e4 * x.loc[x["sg"] > 0, col].mean()
            d["r_win|exp_bp"] = 1e4 * x.loc[x["sg"] < 0, col].mean()
        for col, lab in (("S", "S"), ("S_day0", "S_day0"), ("S_cc", "S_cc(pub)"), ("S5", "S_5d"), ("S10", "S_10d"), ("S_shift", "S_shift"), ("S_pre", "S_pre15")):
            m = mrow(x[col])
            d[f"{lab}_bp"], d[f"t_{lab}"] = m["mean_bp"], m["t"]
        d["sd_S_bp"] = mrow(x["S"])["sd_bp"]
        bb, t, V = F7.hac_ols(x["r_win"].to_numpy(), np.column_stack([np.ones(len(x)), x["D_exp"].to_numpy()]), 1)
        d["beta1_Dexp_bp"], d["t_beta1"], d["beta0_bp"] = 1e4 * bb[1], float(t[1]), 1e4 * bb[0]
        bc, tc, _ = F7.hac_ols(x["r_win"].to_numpy(), np.column_stack([np.ones(len(x)), x["mps"].to_numpy()]), 1)
        d["slope_per_0.01mps_bp"], d["t_slope"] = 1e2 * bc[1], float(tc[1])
        diff = (x["S"] - x["S_shift"]).dropna()
        d["t(S-S_shift)"] = L.nw_t(diff.to_numpy(), 1)
        regs[era] = d
        rows[era] = d
    t1 = pd.DataFrame(rows).T
    t1.index.name = "era"
    P(L.fmt(t1, "{:.2f}"))
    P()
    P("### Decay of the signed 15-day return S (bp per event, HAC 95 % CI)\n")
    for era in ("2010-15", "2016-19", "2020-23", "2016-23", "2014-23", "2010-23"):
        x = ev.loc[ERAS[era][0]:ERAS[era][1]]
        m = x["S"].mean(); t = L.nw_t(x["S"].to_numpy(), 1); se = m / t if t else np.nan
        P(f"- {era}: n {len(x)}, S {1e4*m:.1f} [{1e4*(m-1.96*se):.1f}, {1e4*(m+1.96*se):.1f}]; after contractionary (short) {1e4*x.loc[x['sg']>0,'S'].mean():.1f} (n {int((x['sg']>0).sum())}), "
          f"after expansionary (long) {1e4*x.loc[x['sg']<0,'S'].mean():.1f} (n {int((x['sg']<0).sum())}); unconditional 15-day window mean {1e4*x['r_win'].mean():.1f}")
    P()
    P("### Permutation test (2,000 sign shuffles across events, seed 0): p = share of |mean S*| >= |mean S|\n")
    rng = np.random.default_rng(0)
    perm = {}
    for era in ("2010-23", "2016-23", "2014-23"):
        x = ev.loc[ERAS[era][0]:ERAS[era][1]]
        rw = x["r_win"].to_numpy(); sg = x["sg"].to_numpy()
        obs = float(np.mean(-sg * rw))
        draws = np.array([np.mean(-rng.permutation(sg) * rw) for _ in range(2000)])
        perm[era] = float(np.mean(np.abs(draws) >= abs(obs)))
        P(f"- {era}: observed {1e4*obs:.1f} bp, permutation sd {1e4*draws.std():.1f} bp, two-sided p {perm[era]:.3f}")
    P()
    P("### Alternative sign sources (signed 15-day window mean, bp per event, HAC t; 2010-23 / 2016-23 / 2014-23)\n")
    alt = {}
    for lab, col, flip in (("mps (G0)", "sg", -1), ("|mps|>=0.011 (G1)", "sg", -1), ("ff1 (G2)", "sg_ff1", -1), ("ed4", "sg_ed4", -1), ("mps_orth", "sg_orth", -1),
                           ("sp500_emini (momentum placebo)", "sg_spx", +1), ("all long (L)", None, +1), ("all short (Sh)", None, -1)):
        out = {}
        for era in ("2010-23", "2016-23", "2014-23"):
            x = ev.loc[ERAS[era][0]:ERAS[era][1]]
            s = (x[col] if col else pd.Series(1.0, index=x.index)).copy()
            if lab.startswith("|mps|"):
                s = s.where(x["mps"].abs() >= 0.011, 0.0)
            y = flip * s * x["r_win"]
            y = y[s != 0]
            m = mrow(y)
            out[era] = f"{m['mean_bp']:.1f} (t {m['t']:.2f}, n {m['n']})"
        alt[lab] = out
        P(f"- {lab}: " + "; ".join(f"{k} {v}" for k, v in out.items()))
    P()

    P("## 2. Book stand-ins (1 lot; entry $11.08 at 15:01, exit $14.21 at 15:59, roll legs $28.42; NYSE-day series 2010-06-08..2025-06-30, zeros after 2023-12)\n")
    signs = {"G0": -ev["sg"], "G1": (-ev["sg"]).where(ev["mps"].abs() >= 0.011, 0.0), "G2": -ev["sg_ff1"], "L": pd.Series(1.0, index=ev.index),
             "Sh": pd.Series(-1.0, index=ev.index), "P_spx": ev["sg_spx"], "O_orth": -ev["sg_orth"], "E4": -ev["sg_ed4"]}
    books = {k: event_book(es, v) for k, v in signs.items()}
    tp = pd.DataFrame({k: pooled(v) for k, v in books.items()}).T.apply(pd.to_numeric)
    tp.index.name = "book"
    P(L.fmt(tp, "{:.3f}"))
    P()
    P("### Alpha / beta of the daily net-1x PnL / notional on the ES day return (HAC 5)\n")
    ab = {}
    for k, v in books.items():
        a1, ta1, b1, tb1 = alpha_beta(v, es, "2014-01-01", "2023-12-31")
        a2, ta2, b2, tb2 = alpha_beta(v, es, "2010-06-08", "2023-12-31")
        ab[k] = {"alpha_2014-23_bp/d": a1, "t_a_2014-23": ta1, "beta_2014-23": b1, "t_b_2014-23": tb1, "alpha_2010-23_bp/d": a2, "t_a_2010-23": ta2, "beta_2010-23": b2, "t_b_2010-23": tb2}
    tab = pd.DataFrame(ab).T
    tab.index.name = "book"
    P(L.fmt(tab, "{:.3f}"))
    P()
    P("### D9 (whole-series 10 % rescale on $1 M; ES97.5 on active days = position or fill, ruling 12)\n")
    td9 = pd.DataFrame({k: F7.d9(v) for k, v in books.items()}).T
    for c in td9.columns:
        if c != "worst5_%equity":
            td9[c] = pd.to_numeric(td9[c])
    td9.index.name = "book"
    P(L.fmt(td9, "{:.3f}"))
    P()
    P("### D10 (observed top-5 share of net 1x vs the Gaussian null; 400 draws, seed 0)\n")
    for k, v in books.items():
        act = v.loc[v["active"], "net1"]
        P(f"- {k}: n_active {int(v['active'].sum())}, mean ${act.mean():.0f}, sd ${act.std(ddof=1):.0f}, observed {tp.loc[k, 'top5_share']:.3f}, "
          f"Gaussian null {F7.gaussian_null_top5(int(v['active'].sum()), act.mean(), act.std(ddof=1)):.3f}")
    P()
    P("### DSR (judge formula over the three GRID net-1x series G0/G1/G2)\n")
    grid = {k: books[k]["net1"] for k in ("G0", "G1", "G2")}
    tdsr = pd.DataFrame({k: F7.dsr_judge(grid, k) for k in grid}).T
    tdsr.index.name = "book"
    P(L.fmt(tdsr, "{:.3f}"))
    P()

    P("## 3. Calendar years (net 1x $ per lot; 2024-25 are zero by construction)\n")
    y = pd.DataFrame({k: v.groupby(v.index.year)["net1"].sum() for k, v in books.items()})
    y.insert(0, "events", ev.groupby("year").size().reindex(y.index).fillna(0).astype(int))
    y.insert(1, "n_short", ev[ev["sg"] > 0].groupby("year").size().reindex(y.index).fillna(0).astype(int))
    y.index.name = "year"
    P(L.fmt(y, "{:.0f}"))
    P()
    P("## 4. Stress windows (net 1x $ per lot; DD inside the window at the 10 % rescale)\n")
    for k in ("G0", "G1", "G2"):
        P(f"### {k}\n")
        P(L.fmt(F7.stress(books[k]), "{:.3f}"))
        P()
    P("### Events inside / adjacent to the stress windows (G0 position, mps, S bp)\n")
    for d0, rrow in ev.loc[["2018-01-31", "2020-01-29", "2022-01-26", "2022-03-16", "2022-06-15", "2022-09-21", "2022-11-02", "2022-12-14"]].iterrows() if all(
            d in ev.index for d in ["2018-01-31", "2020-01-29", "2022-01-26", "2022-03-16", "2022-06-15", "2022-09-21", "2022-11-02", "2022-12-14"]) else []:
        P(f"- {d0.date()}: mps {rrow['mps']:+.4f} -> G0 {'short' if rrow['sg'] > 0 else 'long'}, S {1e4*rrow['S']:.0f} bp, window return {1e4*rrow['r_win']:.0f} bp")
    P()
    P("## 5. Largest |S| events (G0, bp per event)\n")
    big = ev.reindex(ev["S"].abs().nlargest(8).index)
    for d0, rrow in big.iterrows():
        P(f"- {d0.date()}: mps {rrow['mps']:+.4f}, {'short' if rrow['sg'] > 0 else 'long'}, S {1e4*rrow['S']:+.0f} bp")
    P()

    P("## 6. KILL evaluation (Critic R2 (b), commit e7cdd08)\n")
    results = {}
    for k in ("G0", "G1", "G2"):
        if k == "G0":
            e = ev.copy(); scol = "S"
        elif k == "G1":
            e = ev[ev["mps"].abs() >= 0.011].copy(); scol = "S"
        else:
            e = ev[ev["sg_ff1"] != 0].copy(); e["S"] = -e["sg_ff1"] * e["r_win"]; e["S_shift"] = -e["sg_ff1"] * e["r_shift"]; e["D_exp"] = (e["ff1"] < 0).astype(float); scol = "S"
        def era_S(era):
            x = e.loc[ERAS[era][0]:ERAS[era][1]]
            return 1e4 * x[scol].mean(), L.nw_t(x[scol].to_numpy(), 1)
        def era_b1(era):
            x = e.loc[ERAS[era][0]:ERAS[era][1]]
            bb, t, _ = F7.hac_ols(x["r_win"].to_numpy(), np.column_stack([np.ones(len(x)), x["D_exp"].to_numpy()]), 1)
            return float(t[1])
        x = e.loc["2010-06-01":"2023-12-31"]
        rw = x["r_win"].to_numpy(); sg = -np.sign(x[scol].to_numpy() / np.where(rw == 0, 1, rw))   # recover the traded sign
        sg = x["D_exp"].map({1.0: -1.0, 0.0: 1.0}).to_numpy()
        obs = float(np.mean(-sg * rw)); rng = np.random.default_rng(0)
        draws = np.array([np.mean(-rng.permutation(sg) * rw) for _ in range(2000)])
        dd = {"S_2014-23": era_S("2014-23")[0], "t_b1_2010-23": era_b1("2010-23"), "t_b1_2014-23": era_b1("2014-23"),
              "t_a_2014-23": ab[k]["t_a_2014-23"], "t_a_2010-23": ab[k]["t_a_2010-23"], "p_perm": float(np.mean(np.abs(draws) >= abs(obs))),
              "t_vs_shift": L.nw_t((x[scol] - x["S_shift"]).dropna().to_numpy(), 1), "SR_ctrl_max": max(tp.loc["L", "SR_net1"], tp.loc["Sh", "SR_net1"]),
              "S_2016-23": era_S("2016-23")[0], "t_2016-23": era_S("2016-23")[1], "SR_net1": tp.loc[k, "SR_net1"], "SR_net2": tp.loc[k, "SR_net2"],
              "SR_net3": tp.loc[k, "SR_net3"], "DD10": td9.loc[k, "DD10"], "ES975_over_sd": td9.loc[k, "ES975_over_sd"], "top5_share": tp.loc[k, "top5_share"],
              "pos_years": tp.loc[k, "pos_years"], "DSR": tdsr.loc[k, "DSR"]}
        killed, lines = kill(dd)
        results[k] = (killed, lines, dd)
        P(f"### {k}: {'KILL' if killed else 'clears every line'} ({sum(l.endswith('TRUE') for l in lines)} of 12 true)\n")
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
