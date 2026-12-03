"""F3-000005 Phase 2 (debate 5, R3, Lead): the Critic's pre-committed rules K0-K9 (debate_2026-11-12_F3-000005.md, commit
7e57a02) applied verbatim to the R1 card (hypothesis_F3-000005.md, commit ebac473). Store.as_of only (vrp_options_lib);
NOT a backtest, NOT the engine, NOT a strategy, NOT a registered feature. Every number is UNVALIDATED (CLAUDE.md rule 6)
and a stand-in of the main-checkout canonical store as-of 2025-06-30 23:59:59 UTC.

Usage: uv run python docs/knowledge/F3/scripts/f3_000005_vrp.py > docs/knowledge/F3/scripts/f3_000005_vrp_out.md
Wall ~3-6 min (200 K7 draws); peak RSS ~4 GB (SPX + ES 1-minute bars, released before the simulations).
"""
from __future__ import annotations

import math
import resource
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vrp_options_lib as V  # noqa: E402

KILL_CAUSE = {"K1": "no-mechanism", "K2": "cost-dominated", "K3": "other: mostly-beta", "K4": "D7-minbtl",
              "K5": "D9-tail", "K6": "D10-concentration", "K7": "no-mechanism", "K8": "D9-tail"}


# --------------------------------------------------------------------------------------------------- cycle table
def cycle_table(base: V.Base, lads: dict) -> pd.DataFrame:
    rows = []
    Y, pre10 = base.Y, base.pre10
    for D, T in V.cycles(base):
        lad = lads[T]
        i_dec = lad.dates.get_loc(D)
        E = lad.dates[i_dec + 1]
        s_atm, j_atm = V.atm(lad, i_dec)
        # RV(E, T]: chain windows d = E+1 .. T, the T window truncated at the 09:31 bar (minus the 09:31..10:00 returns)
        w = base.sess[(base.sess > E) & (base.sess <= T)]
        y = Y.reindex(w).copy()
        y.loc[T] = y.loc[T] - pre10.get(T, 0.0)
        rv = 252.0 * float(y.mean())
        y22 = Y.loc[:D].dropna().iloc[-22:]
        rv22 = 252.0 * float(y22.mean())
        vix = base.vix.get(D, np.nan)
        rows.append({"D": D, "E": E, "T": T, "i_dec": i_dec, "S_D": lad.S[i_dec], "tau": lad.tau[i_dec],
                     "sigma_atm": s_atm, "K_atm": lad.K[j_atm], "vix": vix, "rv_cycle": rv, "n_rv": int(y.notna().sum()),
                     "rv22": rv22, "har_fc": 252.0 * float(base.fc.get(D, np.nan)),
                     "set": base.set_.get(T, np.nan), "set_avail": base.set_avail.get(T, pd.NaT)})
    ct = pd.DataFrame(rows).set_index("T", drop=False)
    ct["pi"] = ct["sigma_atm"] ** 2 - ct["rv_cycle"]
    ct["pi_hat"] = ct["sigma_atm"] ** 2 - ct["rv22"]
    return ct


# --------------------------------------------------------------------------------------------------- one member
def run_member(base: V.Base, lads: dict, ct: pd.DataFrame, design: str, q_of=None, gate=None,
               short_delta: float = 0.25, put_delta: float = 0.10, entry_offsets=None, records: list | None = None):
    """design 'strangle' | 'straddle' | 'long_straddle'; q_of(T) -> contracts (default 4); gate(T) -> False = flat cycle;
    entry_offsets: dict T -> u (decision = D + u sessions, fill = decision + 1)."""
    acc = V.new_acc(len(base.sess))
    cnt: dict = {"cycles": 0, "flat": 0}
    for T, r in ct.iterrows():
        lad = lads[T]
        if gate is not None and not gate(T):
            cnt["flat"] += 1
            continue
        q = V.SIZE if q_of is None else int(q_of(T))
        if q == 0:
            cnt["flat"] += 1
            continue
        u = 0 if entry_offsets is None else int(entry_offsets[T])
        i_dec = int(r["i_dec"]) + u
        legs, sig, info = V.legs_for(lad, i_dec, design, q, short_delta, put_delta)
        if not legs:
            cnt["no_sigma"] = cnt.get("no_sigma", 0) + 1
            continue
        rec = {"T": T, "q": q, **info}
        ok = V.sim_cycle(base, lad, legs, i_dec + 1, sig, acc, cnt, rec)
        cnt["cycles"] += int(ok)
        if records is not None and ok:
            records.append(rec)
    return acc, cnt


# --------------------------------------------------------------------------------------------------- the lines
def sample_index(base: V.Base, ct: pd.DataFrame) -> np.ndarray:
    a = ct["E"].min(); b = ct["T"].max()
    return np.flatnonzero((base.sess >= a) & (base.sess <= b))


def series(base, acc, idx, proxy: str, m: float = 1.0, stress_mult: float | None = None, part: str = "all") -> pd.Series:
    gross = {"all": acc["g_short"] + acc["g_put"] + acc["g_long"] + acc["g_es"],
             "main": acc["g_short"] + acc["g_long"] + acc["g_es"], "put": acc["g_put"], "es": acc["g_es"]}[part]
    copt = {"all": acc["c" + proxy], "main": acc["c" + proxy] - acc["c" + proxy + "_put"], "put": acc["c" + proxy + "_put"],
            "es": 0.0 * acc["ces"]}[part]
    ces = 0.0 * acc["ces"] if part == "put" else acc["ces"]
    mult = np.full(len(base.sess), m)
    if stress_mult is not None:
        for a, b, _ in V.COST_STRESS_WINDOWS:
            mult[(base.sess >= a) & (base.sess <= b)] = stress_mult
    net = gross - mult * (copt + ces)
    return pd.Series(net[idx], index=base.sess[idx])


def cycle_sr(base, acc, idx, proxy, ct, m: float = 1.0) -> tuple[float, float, int]:
    """LABELLED DIAGNOSTIC (not a rule): net P&L summed per cycle (E_k..T_k), annualised SR on cycle totals. Fills are
    real rows and the end value is the SET, so a carried (flagged) daily mark cannot move a cycle total."""
    net = series(base, acc, idx, proxy, m)
    tot = pd.Series(0.0, index=ct.index)
    for T, r in ct.iterrows():
        tot[T] = float(net.loc[r["E"]:T].sum())
    per_year = len(ct) / (len(idx) / 252.0)
    return float(tot.mean() / tot.std(ddof=1) * math.sqrt(per_year)), float(V.nw_mean_t(tot.to_numpy(), 2)[1]), len(tot)


def gross_cost(acc, idx, proxy):
    g = (acc["g_short"] + acc["g_put"] + acc["g_long"] + acc["g_es"])[idx]
    c = (acc["c" + proxy] + acc["ces"])[idx]
    return g, c


def weekly_alpha(net: pd.Series, S: pd.Series, start: str | None = None) -> tuple[float, float, float, int]:
    x = net if start is None else net.loc[start:]
    wk = x.index.to_period("W-FRI")
    pnl = x.groupby(wk).sum()
    last = x.index.to_series().groupby(wk).max()
    s = S.reindex(last.to_numpy()).to_numpy()
    r = np.r_[np.nan, np.diff(np.log(s))]
    m = np.isfinite(r)
    X = np.column_stack([np.ones(m.sum()), r[m]])
    b, t = V.nw_ols(pnl.to_numpy()[m], X, 4)
    return float(b[0]), float(t[0]), float(b[1]), int(m.sum())


def lines(base, acc, cnt, idx, proxy, k7_sr: np.ndarray | None, N: int = 3, label: str = "", stress: dict | None = None,
          var_sr: float | None = None, es_cap: int = 300) -> dict:
    """Every K line for one member; returns values and pass flags (True = passes the KILL rule)."""
    out: dict = {"label": label, "proxy": proxy}
    net = series(base, acc, idx, proxy)
    g, c = gross_cost(acc, idx, proxy)
    n_years = len(idx) / 252.0
    out["net_usd"] = float(net.sum()); out["gross_usd"] = float(g.sum()); out["cost_usd"] = float(c.sum())
    sr = {m: V.sharpe(series(base, acc, idx, proxy, m).to_numpy()) for m in (0.0, 1.0, 2.0, 3.0)}
    out.update({f"sr_{int(m)}x": v for m, v in sr.items()})
    out["sr_stress5x"] = V.sharpe(series(base, acc, idx, proxy, 1.0, stress_mult=5.0).to_numpy())
    out["m0"] = float(g.sum() / c.sum()) if c.sum() > 0 else float("inf")
    out["m05"] = V.m_at_sr(g, c, 0.5)
    out["K2"] = (sr[1.0] >= 0.70) and (sr[2.0] >= 0.3) and (sr[3.0] > 0) and (out["m0"] >= 3) and (out["sr_stress5x"] >= 0.5)
    # K3
    a_all = weekly_alpha(net, base.S); a_22 = weekly_alpha(net, base.S, "2022-01-03")
    out.update({"alpha_wk_usd": a_all[0], "alpha_t": a_all[1], "beta_usd_per_logret": a_all[2], "n_weeks": a_all[3],
                "alpha_t_2022": a_22[1], "alpha_wk_2022": a_22[0]})
    es_net = series(base, acc, idx, proxy, part="es")
    es_mean, es_t = V.nw_mean_t(es_net.to_numpy(), 5)
    out["es_mean_t"] = es_t; out["es_share"] = float(es_net.sum() / net.sum()) if net.sum() != 0 else float("nan")
    out["es_net_usd"] = float(es_net.sum())
    es_bad = (es_mean > 0 and es_t >= 2) or (net.sum() > 0 and es_net.sum() > 0.5 * net.sum())
    out["K3"] = (a_all[1] >= 2) and (a_22[1] >= 2) and not es_bad
    # K4
    mt = V.mintrl(net.to_numpy())
    out.update({"skew": mt["skew"], "kurt": mt["kurt"], "n_obs": mt["n"], "mintrl_adj": mt["mintrl_adj"],
                "mintrl_gauss": mt["mintrl_gauss"]})
    out["minbtl_N"] = V.MB.min_backtest_length_years(N, sr[1.0]) if sr[1.0] > 0 else float("inf")
    out["minbtl_6"] = V.MB.min_backtest_length_years(6, sr[1.0]) if sr[1.0] > 0 else float("inf")
    out["years"] = n_years
    out["K4"] = (mt["mintrl_adj"] <= mt["n"]) and (out["minbtl_N"] <= 5.5)
    if var_sr is None and k7_sr is not None and len(k7_sr) > 2:
        var_sr = float(np.var(k7_sr, ddof=1))
    if var_sr is not None and sr[1.0] > 0:
        for n_ in (3, 6):
            try:
                out[f"dsr_{n_}"] = V.DS.dsr(sr[1.0], mt["n"], n_, var_sr, mt["skew"], mt["kurt"], periods_per_year=252)[0]
            except ValueError:
                out[f"dsr_{n_}"] = float("nan")
    # K5
    out["dd10"] = V.dd10(net.to_numpy())
    main = series(base, acc, idx, proxy, part="main"); put = series(base, acc, idx, proxy, part="put")
    fills = pd.Series(acc["fills"][idx], index=net.index)
    gross_all = pd.Series(g, index=net.index)
    im = (fills > 0) | (gross_all != 0)
    out["n_active"] = int(im.sum())
    r = net[im]; rm = main[im]
    es975 = lambda x: float(-x[x <= x.quantile(0.025)].mean())  # noqa: E731
    out["es975_ratio"] = es975(r) / float(r.std(ddof=1))
    out["es975_ratio_main"] = es975(rm) / float(rm.std(ddof=1))
    out["skew_main"] = V.moments(main.to_numpy())[1]
    worst = rm[rm <= rm.quantile(0.025)].index
    loss = float(-main.loc[worst].sum()); put_on = float(put.loc[worst].sum())
    out["put_on_worst"] = put_on; out["main_loss_worst"] = loss; out["put_share_worst"] = put_on / loss if loss > 0 else float("nan")
    trig = (out["skew_main"] < -2) or (out["es975_ratio"] > 3) or (out["es975_ratio_main"] > 3)
    put_fail = (put_on <= 0) or (put_on < 0.25 * loss)
    out["K5_trigger"] = trig; out["K5_put_fail"] = put_fail
    out["K5"] = (out["dd10"] <= 0.15) and not (trig and put_fail)
    # K6
    top5 = float(np.sort(net.to_numpy())[-5:].sum() / net.sum()) if net.sum() > 0 else float("inf")
    out["top5_share"] = top5
    out["top5_gauss_null"] = V.top5_gaussian_null(net.to_numpy(), out["n_active"])
    yr = net.groupby(net.index.year)
    ys = pd.DataFrame({"n": yr.size(), "net": yr.sum()})
    ys = ys[ys["n"] >= 60]
    out["years_pos"] = f"{int((ys['net'] > 0).sum())}/{len(ys)}"
    out["year_net"] = ys["net"].round(0).to_dict()
    out["K6"] = (top5 <= 0.25) and int((ys["net"] > 0).sum()) >= 4
    # K8
    full = net
    st = {}
    ok8 = True
    for name, (a, b, bound) in (stress or V.STRESS_K8).items():
        d = V.window_dd10(full, a, b)
        st[name] = {"dd10": d, "bound": bound, "pnl_10vol": float(full.loc[a:b].sum() * 0.10 / (full.std(ddof=1) * math.sqrt(252))),
                    "put_usd": float(put.loc[a:b].sum()), "es_usd": float(es_net.loc[a:b].sum()), "net_usd": float(full.loc[a:b].sum())}
        ok8 &= d <= bound
    out["stress"] = st
    out["K8"] = ok8
    # K9
    out["opt_sides_yr"] = float(acc["opt_sides"][idx].sum() / n_years)
    out["es_sides_yr"] = float(acc["es_sides"][idx].sum() / n_years)
    out["K9"] = out["opt_sides_yr"] <= 160 and out["es_sides_yr"] <= es_cap
    # K7 against the draws
    if k7_sr is not None:
        out["k7_median"] = float(np.median(k7_sr)); out["k7_pos"] = float(np.mean(k7_sr > 0))
        out["k7_p95"] = float(np.quantile(k7_sr, 0.95))
        out["K7_base"] = out["k7_median"] > 0 and out["k7_pos"] >= 0.70
        out["design_luck"] = sr[1.0] > out["k7_p95"]
        if out["design_luck"]:
            med = out["k7_median"] / math.sqrt(252)
            out["k4_at_median_mintrl"] = V.MB.min_track_record_length(med, 0.0, mt["skew"], mt["kurt"]) if med > 0 else float("inf")
            out["k4_at_median_minbtl"] = V.MB.min_backtest_length_years(N, out["k7_median"]) if out["k7_median"] > 0 else float("inf")
            out["K7"] = out["K7_base"] and out["k4_at_median_mintrl"] <= mt["n"] and out["k4_at_median_minbtl"] <= 5.5
        else:
            out["K7"] = out["K7_base"]
    out["counts"] = dict(cnt)
    return out


def k7_draws(base, lads, ct, idx, proxy: str, n: int = 200, seed: int = 0, design: str = "strangle") -> tuple[np.ndarray, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    srs, rows = [], []
    for k in range(n):
        sd = float(rng.uniform(0.15, 0.35)); pdl = float(rng.uniform(0.05, 0.15))
        offs = {T: int(rng.integers(0, 5)) for T in ct.index}
        acc, cnt = run_member(base, lads, ct, design, short_delta=sd, put_delta=pdl, entry_offsets=offs)
        s = V.sharpe(series(base, acc, idx, proxy).to_numpy())
        srs.append(s); rows.append({"draw": k, "short_delta": sd, "put_delta": pdl, "sr_1x": s, "skipped": cnt.get("skipped", 0)})
    return np.array(srs), pd.DataFrame(rows)


def k0_lines(base, lads, ct, cnts: dict) -> dict:
    out = {}
    out["K0-a"] = {m: c.get("skipped", 0) / max(1, len(ct)) for m, c in cnts.items()}
    out["K0-b"] = {m: (c.get("flag_short", 0) / max(1, c.get("legdays_short", 0)), c.get("flag_put", 0) / max(1, c.get("legdays_put", 0)))
                   for m, c in cnts.items()}
    out["K0-c"] = int(ct["set"].isna().sum())
    v2 = (ct["vix"] / 100.0) ** 2
    out["K0-d_corr"] = float(np.corrcoef(ct["sigma_atm"] ** 2, v2)[0, 1])
    out["K0-d_median_gap"] = float((ct["vix"] - 100 * ct["sigma_atm"]).median())
    rows_not_sess = sum(l.stats["rows_not_session"] for l in lads.values())
    rows_after_T = sum(l.stats["rows_on_or_after_T"] for l in lads.values())
    out["K0-e"] = {"rows_not_session": rows_not_sess, "rows_on_or_after_T": rows_after_T,
                   "availability": "asserted per row: available_ts = event date + 1 day + 1 s; decisions on D close are taken at "
                                   "D+1 00:00:01 UTC and fill at the E = D+1 session close; hedge IVs use rows dated < t only"}
    # K0-a is "any member" (explicit in the rule); K0-b is read PER MEMBER (the rule names no member; Lead's reading,
    # put to the Critic in R4): a member failing K0-b is BLOCKED (its book cannot be marked), the others are judged.
    ok = (max(out["K0-a"].values()) <= 0.10 and out["K0-c"] <= 2 and out["K0-d_corr"] >= 0.90 and -1 <= out["K0-d_median_gap"] <= 5)
    out["pass"] = ok
    out["blocked"] = {m: not (a <= 0.05 and b <= 0.15) for m, (a, b) in out["K0-b"].items()}
    return out


def k1_lines(ct: pd.DataFrame) -> dict:
    out = {}
    pi = ct["pi"]
    out["mean_all"], out["t_all"] = V.nw_mean_t(pi.to_numpy(), 2)
    out["mean_2022"], out["t_2022"] = V.nw_mean_t(pi[ct["D"] >= "2022-01-01"].to_numpy(), 2)
    ex = ct[ct["T"] != pd.Timestamp("2020-03-20")]
    out["mean_ex2003"], out["t_ex2003"] = V.nw_mean_t(ex["pi"].to_numpy(), 2)
    out["mean_lnratio"] = float(np.log(ct["rv_cycle"] / ct["sigma_atm"] ** 2).mean())
    X = np.column_stack([np.ones(len(ct)), ct["pi_hat"].to_numpy()])
    b, t = V.nw_ols(pi.to_numpy(), X, 2)
    out["reg_a"], out["reg_b"], out["reg_ta"], out["reg_tb"] = float(b[0]), float(b[1]), float(t[0]), float(t[1])
    out["n_pi_hat_le0"] = int((ct["pi_hat"] <= 0).sum())
    out["share_pi_pos"] = float((pi > 0).mean())
    out["pass"] = out["mean_all"] > 0 and out["t_all"] >= 2
    return out


def fmt_line(o: dict) -> list[str]:
    f = lambda v: "inf" if v == float("inf") else (f"{v:.3f}" if isinstance(v, float) else str(v))  # noqa: E731
    return [
        f"| K2 cost | SR 0x/1x/2x/3x = {f(o['sr_0x'])} / {f(o['sr_1x'])} / {f(o['sr_2x'])} / {f(o['sr_3x'])}; stress-5x {f(o['sr_stress5x'])}; "
        f"m0 {f(o['m0'])}, m0.5 {f(o['m05'])}; gross {o['gross_usd']:,.0f}, cost {o['cost_usd']:,.0f}, net {o['net_usd']:,.0f} USD | "
        f"1x>=0.70, 2x>=0.3, 3x>0, m0>=3, stress>=0.5 | {'pass' if o['K2'] else 'KILL'} |",
        f"| K3 beta | weekly alpha {o['alpha_wk_usd']:,.0f} USD/wk t {f(o['alpha_t'])} (2020-25, {o['n_weeks']} wks); 2022-25 t {f(o['alpha_t_2022'])}; "
        f"slope {o['beta_usd_per_logret']:,.0f} USD per unit log ret; ES leg net {o['es_net_usd']:,.0f} USD, NW t {f(o['es_mean_t'])}, share {f(o['es_share'])} | "
        f"t>=2 both; ES not >0 at t>=2, share<=0.5 | {'pass' if o['K3'] else 'KILL'} |",
        f"| K4 D7 | daily SR {f(o['sr_1x'])}, skew {f(o['skew'])}, kurt {f(o['kurt'])}; MinTRL adj {f(o['mintrl_adj'])} vs n {o['n_obs']} "
        f"(Gaussian {f(o['mintrl_gauss'])}); MinBTL N=3 {f(o['minbtl_N'])} y, N=6 {f(o['minbtl_6'])} y; DSR N=3 {f(o.get('dsr_3', float('nan')))}, "
        f"N=6 {f(o.get('dsr_6', float('nan')))} | MinTRL<=n, MinBTL(3)<=5.5 | {'pass' if o['K4'] else 'KILL'} |",
        f"| K5 D9 | DD10 {f(o['dd10'])}; skew ex-put {f(o['skew_main'])}; ES97.5/sigma in-market {f(o['es975_ratio'])} (main {f(o['es975_ratio_main'])}); "
        f"put on main's worst-2.5% days {o['put_on_worst']:,.0f} vs main loss {o['main_loss_worst']:,.0f} (share {f(o['put_share_worst'])}) | "
        f"DD10<=15%; not(trigger and put fails) | {'pass' if o['K5'] else 'KILL'} |",
        f"| K6 D10 | top-5 share {f(o['top5_share']) if o['top5_share'] != float('inf') else 'n/a (net <= 0)'} (Gaussian null {f(o['top5_gauss_null'])}, reported only); years positive {o['years_pos']} "
        f"{o['year_net']}; n_active {o['n_active']} | top5<=25%, >=4/6 | {'pass' if o['K6'] else 'KILL'} |",
        f"| K7 control | draws median SR {f(o.get('k7_median', float('nan')))}, share>0 {f(o.get('k7_pos', float('nan')))}, p95 {f(o.get('k7_p95', float('nan')))}; "
        f"design luck {o.get('design_luck')} {('(K4 at median: MinTRL ' + f(o['k4_at_median_mintrl']) + ', MinBTL ' + f(o['k4_at_median_minbtl']) + ')') if o.get('design_luck') else ''} | "
        f"median>0, >=70% >0 | {'pass' if o.get('K7') else 'KILL'} |",
        f"| K8 stress | " + "; ".join(f"{k}: DD10 {f(v['dd10'])} (<= {v['bound']})" for k, v in o["stress"].items()) +
        f" | all within | {'pass' if o['K8'] else 'KILL'} |",
        f"| K9 turnover | option sides/yr {f(o['opt_sides_yr'])}, ES sides/yr {f(o['es_sides_yr'])} | <=160, <=300 | {'pass' if o['K9'] else 'REVISE-flag'} |",
    ]


def verdict_member(o: dict, k1_pass: bool) -> tuple[bool, str | None]:
    order = [("K1", k1_pass)] + [(k, bool(o.get(k))) for k in ("K2", "K3", "K4", "K5", "K6", "K7", "K8")]
    first = next((k for k, v in order if not v), None)
    return first is None, first


def main() -> None:
    base, lads = V.load_all()
    ct = cycle_table(base, lads)
    idx = sample_index(base, ct)
    P = print
    P(f"# F3-000005 Phase 2 output — K0..K9 (rules 7e57a02 on card ebac473)\n")
    P(f"Store.as_of stand-in, main-checkout canonical store `{V.STORE_ROOT}` (snapshot `{V.SNAPSHOT[:12]}…`), as-of {V.CUTOFF}. "
      f"UNVALIDATED (CLAUDE.md rule 6): not the engine, not a trial, no ledger slot. Sample: {len(ct)} cycles, E_1 "
      f"{ct['E'].min().date()} .. last SET {ct['T'].max().date()}, {len(idx)} sessions.\n")
    P("Data notes: " + "; ".join(base.notes) + "\n")
    members = {
        "G0 strangle 25d + put 10d": dict(design="strangle"),
        "G1 straddle + put 10d": dict(design="straddle"),
        "G2 G0 gated pi_hat>0": dict(design="strangle", gate=lambda T: ct.loc[T, "pi_hat"] > 0),
    }
    accs, cnts, recs = {}, {}, {}
    for name, kw in members.items():
        rec: list = []
        accs[name], cnts[name] = run_member(base, lads, ct, records=rec, **kw)
        recs[name] = rec
    # proxy choice: the more expensive on G0
    g0 = list(members)[0]
    cA = (accs[g0]["cA"] + accs[g0]["ces"])[idx].sum(); cB = (accs[g0]["cB"] + accs[g0]["ces"])[idx].sum()
    proxy = "A" if cA > cB else "B"
    P(f"Cost proxies on G0 (option + ES, 1x): A (card item 8) {cA:,.0f} USD, B (costs-1.1.0 SPXO + sqrt_Y1 impact) {cB:,.0f} USD -> "
      f"every line read on **{proxy}** (the more expensive, card item 8 rule; B = the coordinator's costs-1.1.0 1x line, "
      f"half spread max(1 tick, 2 %) + 1.30 fees; the engine's sqrt_Y1 impact on top of B is reported as diagnostic Bi, "
      f"{(accs[g0]['cBi'] + accs[g0]['ces'])[idx].sum():,.0f} USD on G0). Option fills breaching the engine's 10% ADV "
      f"cap or with no ADV (G0): {cnts[g0].get('cap_violation', 0)} (the engine would reject those orders; reported, not applied).\n")
    k0 = k0_lines(base, lads, ct, cnts)
    P("## K0 data lines (STOP if any fails)\n")
    P("| line | value | STOP if | status |\n|---|---|---|---|")
    P(f"| K0-a coverage | skipped share by member {{{', '.join(f'{k[:2]}: {v:.3f}' for k, v in k0['K0-a'].items())}}} | > 10 % | {'ok' if max(k0['K0-a'].values()) <= 0.10 else 'STOP'} |")
    P(f"| K0-b flagged marks | (short, put) carried share {{{', '.join(f'{k[:2]}: ({a:.3f}, {b:.3f})' for k, (a, b) in k0['K0-b'].items())}}} | > 5 % / > 15 % | "
      f"{'ok' if all(a <= 0.05 and b <= 0.15 for a, b in k0['K0-b'].values()) else 'STOP'} |")
    P(f"| K0-c settlement | cycles without SPX.SET: {k0['K0-c']} of {len(ct)} | > 2 | {'ok' if k0['K0-c'] <= 2 else 'STOP'} |")
    P(f"| K0-d recon | corr(sigma_ATM^2, VIX^2) {k0['K0-d_corr']:.3f}; median VIX - sigma_ATM {k0['K0-d_median_gap']:.2f} vol pts | < 0.90; outside [-1, 5] | "
      f"{'ok' if k0['K0-d_corr'] >= 0.9 and -1 <= k0['K0-d_median_gap'] <= 5 else 'STOP'} |")
    P(f"| K0-e causality | {k0['K0-e']} | any violation | ok (asserted) |\n")
    k1 = k1_lines(ct)
    P("## K1 store premium (per cycle, annualised variance)\n")
    P(f"pi_k = sigma_ATM,D^2 - RV(E,T]: mean {k1['mean_all']:.4f} (NW(2) t {k1['t_all']:.2f}) on 2020-25 ({len(ct)} cycles); "
      f"2022-25 {k1['mean_2022']:.4f} (t {k1['t_2022']:.2f}); ex-2020-03 {k1['mean_ex2003']:.4f} (t {k1['t_ex2003']:.2f}); share pi>0 "
      f"{k1['share_pi_pos']:.2f}; mean ln(RV/sigma^2) {k1['mean_lnratio']:.3f} (Carr-Wu -0.594, free proxy -0.53); pi_k = a + b pi_hat_k: "
      f"a {k1['reg_a']:.4f} (t {k1['reg_ta']:.2f}), b {k1['reg_b']:.3f} (t {k1['reg_tb']:.2f}); cycles with pi_hat <= 0 (G2 flat): "
      f"{k1['n_pi_hat_le0']}. **K1 {'pass' if k1['pass'] else 'KILL'}** (mean > 0 and t >= 2).\n")
    # K7 draws (strangle family, 1x, chosen proxy)
    k7_sr, k7_tab = k7_draws(base, lads, ct, idx, proxy)
    P(f"## K7 control: 200 draws (seed 0), entry offset per cycle U{{0..4}}, short delta per draw U[0.15, 0.35], put delta per draw "
      f"U[0.05, 0.15], costs 1x proxy {proxy}\n")
    P(f"net SR quantiles 5/25/50/75/95 %: {np.round(np.quantile(k7_sr, [0.05, 0.25, 0.5, 0.75, 0.95]), 3).tolist()}; share > 0 "
      f"{np.mean(k7_sr > 0):.3f}; corr(SR, short delta) {np.corrcoef(k7_tab['sr_1x'], k7_tab['short_delta'])[0, 1]:.2f}, corr(SR, put delta) "
      f"{np.corrcoef(k7_tab['sr_1x'], k7_tab['put_delta'])[0, 1]:.2f}\n")
    results = {}
    for name in members:
        o = lines(base, accs[name], cnts[name], idx, proxy, k7_sr, N=3, label=name)
        results[name] = o
        ok, first = verdict_member(o, k1["pass"])
        P(f"## {name} — lines (proxy {proxy}, 1x unless stated)\n")
        P("| rule | measured | KILL unless | status |\n|---|---|---|---|")
        P(f"| K1 premium | see K1 above | mean>0, t>=2 | {'pass' if k1['pass'] else 'KILL'} |")
        for line in fmt_line(o):
            P(line)
        P(f"\nFirst failing rule: **{first or 'none'}**{(' -> cause ' + KILL_CAUSE[first]) if first else ''}. Counts: {o['counts']}\n")
        # the other proxies for the record (Bi = B + the engine's sqrt_Y1 impact: DIAGNOSTIC, not a line)
        for alt in [x for x in ("A", "B", "Bi") if x != proxy]:
            P(f"Proxy {alt}{' (diagnostic)' if alt == 'Bi' else ''}: net SR 0x/1x/2x/3x "
              + " / ".join(f"{V.sharpe(series(base, accs[name], idx, alt, m).to_numpy()):.3f}" for m in (0, 1, 2, 3))
              + f"; option+ES cost 1x {(accs[name]['c' + alt] + accs[name]['ces'])[idx].sum():,.0f} USD\n")
        cs = {m_: cycle_sr(base, accs[name], idx, proxy, ct, m_) for m_ in (1.0, 2.0, 3.0)}
        P(f"Diagnostic (labelled, mark-free): SR on {cs[1.0][2]} cycle totals, proxy {proxy} 1x/2x/3x "
          + " / ".join(f"{v[0]:.3f}" for v in cs.values()) + f"; NW(2) t of the mean cycle P&L at 1x {cs[1.0][1]:.2f}\n")
        P("Stress windows (K8; P&L at 10 % vol scaling, put and ES legs in USD):\n")
        P(V.fmt(pd.DataFrame(o["stress"]).T.rename_axis("window")) + "\n")
    # attribution table + cycle table (G0)
    P("## Attribution, 1x proxy " + proxy + " (USD over the sample)\n")
    att = {}
    for name in members:
        a = accs[name]
        att[name] = {"short legs": a["g_short"][idx].sum(), "tail put": a["g_put"][idx].sum(), "ES hedge": a["g_es"][idx].sum(),
                     "option costs": -a["c" + proxy][idx].sum(), "ES costs": -a["ces"][idx].sum()}
    P(V.fmt(pd.DataFrame(att).rename_axis("component"), "{:,.0f}") + "\n")
    P("## Year table (net USD, proxy " + proxy + ", 1x)\n")
    yt = pd.DataFrame({n: series(base, accs[n], idx, proxy).groupby(base.sess[idx].year).sum() for n in members}).rename_axis("year")
    P(V.fmt(yt, "{:,.0f}") + "\n")
    rec = pd.DataFrame(recs[g0]).set_index("T")
    tab = ct[["D", "E", "S_D", "sigma_atm", "vix", "rv_cycle", "rv22", "pi", "pi_hat"]].join(
        rec[["K_short_P", "K_short_C", "K_put_P", "opt_pnl", "es_pnl", "set"]], how="left")
    tab["D"] = tab["D"].dt.date; tab["E"] = tab["E"].dt.date
    tab.index = tab.index.date; tab.index.name = "T"
    P("## G0 cycle table (gross option P&L and ES P&L in USD; variances annualised)\n")
    P(V.fmt(tab, "{:.4f}") + "\n")
    # verdict
    v = {n: verdict_member(results[n], k1["pass"]) for n in members}
    bl = k0["blocked"]
    if not k0["pass"] or bl[g0]:
        verdict = "STOP (K0 data line failed): BLOCKED"
    elif v[g0][0]:
        verdict = "SUBMIT-plan (G0 passes K1-K8)"
    elif any(v[n][0] and not bl[n] for n in list(members)[1:]):
        verdict = "REVISE to " + ", ".join(n for n in list(members)[1:] if v[n][0] and not bl[n])
    else:
        verdict = (f"KILL — first failing rule of G0: {v[g0][1]} ({KILL_CAUSE[v[g0][1]]}); " + "; ".join(
            f"{n[:2]}: {'BLOCKED (K0-b)' if bl[n] else ''}{' first fail ' + str(v[n][1]) if v[n][1] else ' passes'}" for n in list(members)[1:]))
    P(f"## Mechanical verdict (rule table of 7e57a02)\n\n**{verdict}**\n")
    P(f"peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.2f} GB")
    pd.to_pickle({"ct": ct, "accs": accs, "cnts": cnts, "proxy": proxy, "k7": k7_tab, "results": results, "idx": idx},
                 V.CACHE.with_name("f3_000005_results.pkl"))


if __name__ == "__main__":
    main()
