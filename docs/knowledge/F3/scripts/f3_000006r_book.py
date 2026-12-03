"""F3-000006r R3 step 2 read-out: K0-b/c/h/p, K1 on the engine's actual sales, K2-K6, K8, K9 per member from the saved
engine Results (``f3_000006r_run.py``), rules 59e9b9f on card d286e63. UNVALIDATED (CLAUDE.md rule 6).
Run: ``uv run python f3_000006r_book.py > f3_000006r_book_out.md``.
"""
from __future__ import annotations

import pickle
import resource
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quote_lib as Q  # noqa: E402
import vrp_options_lib as V  # noqa: E402
import wing_lib as W  # noqa: E402
import quote_book as B  # noqa: E402
import book_lines as L  # noqa: E402

EX = pd.Timestamp("2020-03-20")
CAUSE = {"K1": "no-mechanism", "K2": "cost-dominated", "K3": "other: mostly-beta", "K4": "D7-minbtl", "K5": "D9-tail",
         "K6": "D10-concentration", "K7": "no-mechanism", "K8": "D9-tail", "K9": "other: capacity"}


def nw(x, lags=2):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return V.nw_mean_t(x, lags) if len(x) > 3 else (float("nan"), float("nan"))


def spx_0931(st, days) -> pd.Series:
    b = st.as_of(V.CUTOFF, "SPX", ["close"], table="bars_1m")
    et = pd.to_datetime(b["event_time"], utc=True).dt.tz_convert(V.NY)
    d = et.dt.tz_localize(None).dt.normalize()
    m = (et.dt.hour * 60 + et.dt.minute == 9 * 60 + 31) & d.isin(days)
    return pd.Series(b.loc[m.to_numpy(), "close"].astype(float).to_numpy(), index=d[m].to_numpy())


def main() -> None:
    P = print
    base, lads, _ = W.load_all2()
    with (W.SCRATCH / "f3_000006r_decisions.pkl").open("rb") as fh:
        D = pickle.load(fh)
    R0 = D["R"]
    st = V.Store(V.STORE_ROOT)
    runs = {m: pickle.load((W.SCRATCH / f"f3_000006r_{m}.pkl").open("rb")) for m in ("G0", "G1", "G2")}
    cyc_all = runs["G0"]["cycles"]
    sess = base.sess[(base.sess >= cyc_all[0].E) & (base.sess <= cyc_all[-1].T)]
    e_open = spx_0931(st, [c.E for c in cyc_all])
    cyc_ret = pd.Series({c.T: np.log(base.set_[c.T] / e_open[c.E]) for c in cyc_all})
    P("# F3-000006r R3 step 2 — engine runs, K0-b/c/h/p, K1 on the engine's sales, K2-K9 (rules 59e9b9f, card d286e63)\n")
    r = runs["G0"]
    P(f"Engine `run()` {r['engine_version']}, snapshot `{r['snapshot_id'][:12]}…`, store `{B.STORE_ROOT}` (as-of <= 2025-06-30), "
      f"costs-1.2.0 (`configs/costs.yaml` unedited; config_hash per run below), quote fills on every option leg "
      f"(`quotes: options_quotes_marks`), seed 0, start 2020-01-02, end 2025-06-20. Sample sessions {sess[0].date()} .. "
      f"{sess[-1].date()} ({len(sess)}). UNVALIDATED (CLAUDE.md rule 6). Cost ladder = the engine's cost columns "
      f"(half spread + impact + fees, option and ES) scaled post hoc (the engine reads `quote_half_spread_mult` from the "
      f"costs file only; costs are not a decision input, so the scaling is exact). ES hedge decided on the 15:57 ET bar and "
      f"filled at the 15:59 ET bar open (labelled deviation from the card's 16:02 ET: ES bars from 16:00 ET are `eth`).\n")
    P("| member | cycles traded | instruments | wall s | peak RSS GB | config_hash | Result digest |\n|---|---|---|---|---|---|---|")
    for m, r in runs.items():
        P(f"| {m} | {len(r['cycles'])} | {r['n_instruments']} | {r['wall']:.0f} | {r['rss_gb']:.2f} | `{r['config_hash'][:12]}…` | `{r['digest'][:12]}…` |")
    P("")
    out = {}
    for m, r in runs.items():
        cyc = r["cycles"]
        kinds = {inst: kind for c in cyc for inst, q, kind, h, cp, K in c.legs}
        df = L.frame(r, kinds, sess)
        assert abs(df["net"].sum() + df.attrs["off_session_pnl"] - float(r["pnl_daily"].sum())) < 1e-4
        o = L.lines(df, cyc, base.S, cyc_ret, N=3, es_cap=700, opt_cap=900, main_cols=("n_short", "n_es"), tail_col="n_tail")
        o["df"] = df
        # K0-b fills
        f = r["fills"]; nf = f[(f["liquidity"] != "expiry") & (f["instrument"] != B.ES)]
        filled = nf.groupby("instrument")["qty"].sum()
        sh_orders = sum(abs(q) for c in cyc for inst, q, kind, *_ in c.legs if kind == "short")
        sh_filled = sum(min(abs(q), abs(filled.get(inst, 0))) for c in cyc for inst, q, kind, *_ in c.legs if kind == "short")
        tail_inc = 0
        for c, dd in zip(cyc, [D["dec"][c.T] for c in cyc]):
            n_p = sum(l.qty for l in (dd["legs_h2"] if m == "G1" else dd["legs_h1"]) if l.kind == "short" and l.cp == "P") * (2 if m == "G1" else 1)
            got = sum(abs(filled.get(inst, 0)) for inst, q, kind, *_ in c.legs if kind == "tail")
            tail_inc += int(got < n_p)
        o["short_unfilled"] = 1 - sh_filled / max(1, sh_orders); o["tail_incomplete"] = tail_inc / len(cyc)
        o["short_orders"] = sh_orders; o["short_filled"] = sh_filled
        # K0-c carried, K0-h b12, K0-p proxy, K9
        o["carried"] = B.carried_share(r, cyc, sess)
        o["b12"] = B.b12_check(r, st)
        opt_sides, es_sides, n_proxy, n_opt_fills = L.sides(r)
        o["opt_sides_yr"] = opt_sides / o["n_years"]; o["es_sides_yr"] = es_sides / o["n_years"]
        o["n_proxy"] = n_proxy; o["n_opt_fills"] = n_opt_fills
        orders = r["orders"]; oo = orders[orders["instrument"] != B.ES]
        o["rejects"] = oo[oo["status"] == "rejected"]["reason"].value_counts().to_dict()
        o["reject_share"] = float((oo["status"] == "rejected").mean())
        o["cancelled"] = int((oo["status"] == "cancelled").sum())
        o["quotes"] = r["stats"].get("quotes")
        # cost split (option fills)
        o["half_spread"] = float(nf["half_spread"].sum()); o["impact"] = float(nf["impact"].sum()); o["fees"] = float(nf["fees"].sum())
        ef = f[f["instrument"] == B.ES]
        o["es_cost"] = float((ef["half_spread"] + ef["impact"] + ef["fees"]).sum())
        out[m] = o
    # ---------------------------------------------------------------- K1 on the engine's actual sales (G0)
    r = runs["G0"]
    f = r["fills"]; nf = f[(f["liquidity"] != "expiry") & (f["instrument"] != B.ES)]
    sold = set(nf.loc[nf["side"] == "sell", "instrument"])
    k1 = []
    for c in r["cycles"]:
        cq = Q.cycle_quotes(st, base.ids_by_exp[c.T], c.D, c.E, c.T)
        Ks = np.array(sorted({K for inst, q, kind, h, cp, K in c.legs if kind == "short" and inst in sold}))
        F_E, _ = Q.parity_forward_q(cq, "E_open", R0.loc[c.T, "F_D"])
        tauE = Q.tau_e(c.E, c.T)
        k1.append({"T": c.T, "sig2_sold": Q.kns_var(Ks, Q.otm_prices(cq, "E_open", F_E, Ks), F_E, tauE, 0.80 * F_E, 1.10 * F_E),
                   "n_sold": len(Ks)})
    K1 = pd.DataFrame(k1).set_index("T").join(R0[["D", "rv", "rv_cc", "sig2_band_D", "sigma_atm_q", "sig2_sold_pred"]])
    m22 = (K1["D"] >= "2022-01-03").to_numpy(); mex = K1.index != EX
    lines1 = {"(1) sig2_sold(engine sales, E open mids) - RV(E,T]": K1["sig2_sold"] - K1["rv"],
              "(2) sig2_sold(engine sales) - RV_cc(E,T]": K1["sig2_sold"] - K1["rv_cc"],
              "(3) sig2_band,D(D close mids) - RV(E,T]": K1["sig2_band_D"] - K1["rv"],
              "ATM control sigma_ATM,D^2 - RV(E,T]": K1["sigma_atm_q"] ** 2 - K1["rv"]}
    res1 = {k: {"full": nw(v), "2022": nw(v[m22]), "ex": nw(v[mex])} for k, v in lines1.items()}

    def passes(d):
        return d["2022"][0] > 0 and d["2022"][1] >= 2 and d["ex"][0] > 0 and d["ex"][1] >= 2 and d["full"][0] > 0
    ks = list(res1)
    k1_pass = all(passes(res1[k]) for k in ks[:3]) and not (res1[ks[3]]["2022"][1] >= 2 or res1[ks[3]]["ex"][1] >= 2)
    P("## K1 — premium on the strikes G0 actually sold in the engine (decides; stand-in prediction in `f3_000006r_k1_out.md`)\n")
    P(f"Sold legs (engine): {int(K1['n_sold'].sum())} strikes over {len(K1)} cycles; median sig2_sold(engine) / sig2_sold(predicted) "
      f"{(K1['sig2_sold'] / K1['sig2_sold_pred']).median():.4f}.\n")
    P("| object | 2020-25 mean (t) | 2022-25 mean (t) | ex-2020-03 mean (t) | rule |\n|---|---|---|---|---|")
    for k, v in res1.items():
        rule = "t < 2 required" if k.startswith("ATM") else ("pass" if passes(v) else "FAIL")
        P(f"| {k} | " + " | ".join(f"{v[s][0]:.4f} ({v[s][1]:.2f})" for s in ("full", "2022", "ex")) + f" | {rule} |")
    P(f"\n**K1 {'PASS' if k1_pass else 'KILL (no-mechanism)'}** (inputs: E_k open / D_k close quote mids, SPX bars, SET; no intermediate-day mark).\n")
    # ---------------------------------------------------------------- K0 per member
    P("## K0 lines from the engine runs (per member)\n")
    P("| line | G0 | G1 | G2 | STOP if |\n|---|---|---|---|---|")
    g = lambda fn: " | ".join(fn(out[m]) for m in ("G0", "G1", "G2"))  # noqa: E731
    P("| K0-b short orders not filled | " + g(lambda o: f"{o['short_unfilled']:.4f} ({o['short_orders'] - o['short_filled']}/{o['short_orders']})") + " | > 5 % |")
    P("| K0-b tail incomplete (cycles) | " + g(lambda o: f"{o['tail_incomplete']:.3f}") + " | > 10 % |")
    P("| K0-c carried leg-days short | " + g(lambda o: f"{o['carried'].get('short', (0, 0, float('nan')))[2]:.3f} ({o['carried'].get('short', (0, 0))[0]}/{o['carried'].get('short', (0, 0))[1]})") + " | > 10 % |")
    P("| K0-c carried leg-days tail | " + g(lambda o: f"{o['carried'].get('tail', (0, 0, float('nan')))[2]:.3f} ({o['carried'].get('tail', (0, 0))[0]}/{o['carried'].get('tail', (0, 0))[1]})") + " | > 30 % |")
    P("| K0-h b12 (cbbo fills / bad fill / cbbo sell at bid 0 / cbbo marks / bad mark) | " + g(lambda o: "{cbbo_fills} / {bad_fill} / {sell_at_bid0} / {cbbo_marks} / {bad_mark}".format(**o['b12'])) + " | any bad |")
    P("| K0-p proxy option fills | " + g(lambda o: f"{o['n_proxy']} of {o['n_opt_fills']}") + " | > 0 flag |")
    P("| engine: option orders rejected (reason) / cancelled after E_k open | " + g(lambda o: f"{o['rejects']} / {o['cancelled']}") + " | |")
    P("| engine quote counts | " + g(lambda o: str(o['quotes']).replace('|', '/')) + " | |\n")
    # ---------------------------------------------------------------- K2..K9
    P("## K2-K9 (engine 1x = costs-1.2.0 quote fills incl. sqrt impact; m x scales every cost term)\n")
    P("| rule | G0 | G1 | G2 | KILL unless |\n|---|---|---|---|---|")
    P("| K2 net SR 0x / 1x / 2x / 3x (daily) | " + g(lambda o: f"{o['sr_0x']:.3f} / {o['sr_1x']:.3f} / {o['sr_2x']:.3f} / {o['sr_3x']:.3f}") + " | 1x >= 0.70, 2x >= 0.3, 3x > 0 |")
    P("| K2 m0 = gross / cost; stress-5x SR | " + g(lambda o: f"gross {o['gross_usd']:,.0f} / cost {o['cost_usd']:,.0f} = {o['m0']:.2f}; {o['sr_stress5x']:.3f}") + " | m0 >= 3; >= 0.5 |")
    P("| K2 cycle SR 0x / 1x / 2x / 3x (mark-free) | " + g(lambda o: f"{o['csr_0x']:.3f} / {o['csr_1x']:.3f} / {o['csr_2x']:.3f} / {o['csr_3x']:.3f}") + " | 1x >= 0.70, 3x > 0 |")
    P("| K2 cost split: option half spread / impact / fees; ES | " + g(lambda o: f"{o['half_spread']:,.0f} / {o['impact']:,.0f} / {o['fees']:,.0f}; {o['es_cost']:,.0f} (impact/spread {o['impact'] / max(1, o['half_spread']):.2f})") + " | reported |")
    P("| K3 weekly alpha t 2020-25 / 2022-25; ES leg net (t), share | " + g(lambda o: f"{o['alpha_t']:.2f} / {o['alpha_t_2022']:.2f}; {o['es_net_usd']:,.0f} ({o['es_mean_t']:.2f}), {o['es_share']:.2f}") + " | >= 2 both; ES not > 0 at t >= 2 |")
    P("| K3 cycle alpha t 2020-25 / 2022-25 (mark-free) | " + g(lambda o: f"{o['calpha_t']:.2f} / {o['calpha_t_2022']:.2f}") + " | >= 2 both |")
    P("| K4 MinTRL (adj) vs n; skew, kurt; MinBTL(3) | " + g(lambda o: f"{o['mintrl_adj']:.0f} vs {o['n_obs']}; {o['skew']:.2f}, {o['kurt']:.0f}; {o['minbtl_N']:.1f} y") + " | <= n; <= 5.5 y |")
    P("| K5 DD10; trigger (skew main, ES97.5/sigma) | " + g(lambda o: f"{o['dd10']:.3f}; {o['K5_trigger']} ({o['skew_main']:.2f}, {o['es975_ratio']:.2f}/{o['es975_ratio_main']:.2f})") + " | <= 15 % |")
    P("| K5 tail effect test: tail on main's worst-2.5 % days / main loss (share) | " + g(lambda o: f"{o['tail_on_worst']:,.0f} / {o['main_loss_worst']:,.0f} ({o['tail_share_worst']:.3f})") + " | > 0 and >= 25 % |")
    P("| K5 worst days SPX-up: n; tail on up / down days | " + g(lambda o: f"{o['n_worst_up']} of {o['n_worst']}; {o['tail_on_up']:,.0f} / {o['tail_on_dn']:,.0f}") + " | reported |")
    P("| K6 top-5 share; years positive | " + g(lambda o: f"{o['top5_share']:.2f}; {o['years_pos']}") + " | <= 25 %; >= 4/6 |")
    P("| K8 stress DD10 (2020 / 2024-08 / 2025-04 / 2022 / non-spike) | " + g(lambda o: " / ".join(f"{v['dd10']:.3f}" for v in o['stress'].values())) + " | 15/15/15/10/10 % |")
    P("| K9 option / ES sides a year; option rejects share | " + g(lambda o: f"{o['opt_sides_yr']:.0f} / {o['es_sides_yr']:.0f}; {o['reject_share']:.4f}") + " | flag > 900 / > 700; KILL > 1 % |")
    P("| era SR 2020-21 / 2022-25 (daily, 1x); cycle mean 2022-25 0x / 1x / 3x | " + g(lambda o: f"{o['sr_2020_21']:.3f} / {o['sr_2022_25']:.3f}; {o['cyc_mean_0x_2022']:,.0f} / {o['cyc_mean_1x_2022']:,.0f} / {o['cyc_mean_3x_2022']:,.0f}") + " | reported |")
    P("")
    # attribution and years
    P("## Attribution (USD over the sample, 1x) and year net\n")
    att = {m: {"short strip": o["df"]["n_short"].sum() + o["df"]["c_short"].sum(), "tail strip": o["df"]["n_tail"].sum() + o["df"]["c_tail"].sum(),
               "ES hedge": o["df"]["n_es"].sum() + o["df"]["c_es"].sum(), "option costs short": -o["df"]["c_short"].sum(),
               "option costs tail": -o["df"]["c_tail"].sum(), "ES costs": -o["df"]["c_es"].sum(), "net": o["net_usd"]} for m, o in out.items()}
    P(V.fmt(pd.DataFrame(att).rename_axis("component"), "{:,.0f}") + "\n")
    P(V.fmt(pd.DataFrame({m: o["year_net"] for m, o in out.items()}).rename_axis("year"), "{:,.0f}") + "\n")
    P("Stress windows (G0, USD):\n")
    P(V.fmt(pd.DataFrame(out["G0"]["stress"]).T.rename_axis("window"), "{:,.3f}") + "\n")
    # verdict per member
    P("## Mechanical reading per member (verdict rule of 59e9b9f)\n")
    verdict = {}
    for m, o in out.items():
        k0b = o["short_unfilled"] <= 0.05 and o["tail_incomplete"] <= 0.10
        k0c = o["carried"].get("short", (0, 0, 0))[2] <= 0.10 and o["carried"].get("tail", (0, 0, 0))[2] <= 0.30
        k0h = o["b12"]["bad_fill"] == 0 and o["b12"]["bad_mark"] == 0 and o["b12"]["sell_at_bid0"] == 0
        rules = [("K1", k1_pass if m == "G0" else k1_pass), ("K2", o["K2_daily"] and o["K2_cycle"]), ("K3", o["K3_weekly"] and o["K3_cycle"]),
                 ("K4", o["K4"]), ("K5", o["K5_verbatim"] and not o["K5_tail_fail"]), ("K6", o["K6"]), ("K8", o["K8"]),
                 ("K9", o["reject_share"] <= 0.01)]
        first = next((k for k, v in rules if not v), None)
        markfree = [k for k, v in (("K1", k1_pass), ("K2-cycle", o["K2_cycle"]), ("K3-cycle", o["K3_cycle"])) if not v]
        verdict[m] = (first, markfree, k0b, k0c, k0h)
        P(f"- {m}: K0-b {'ok' if k0b else 'STOP'}, K0-c {'ok' if k0c else 'STOP'}, K0-h {'ok' if k0h else 'STOP'}; first failing "
          f"rule {first} ({CAUSE.get(first, '-')}); mark-free KILL lines failing: {markfree or 'none'}; failing: "
          + ", ".join(k for k, v in rules if not v))
    P(f"\nK7 (random bands, mark-free twin): see `f3_000006r_k7_out.md`.\n")
    pd.to_pickle({"out": {m: {k: v for k, v in o.items() if k != "df"} for m, o in out.items()}, "K1": K1, "res1": res1,
                  "k1_pass": k1_pass, "verdict": verdict}, W.SCRATCH / "f3_000006r_results.pkl")
    P(f"Peak RSS of this read-out {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.2f} GB.")


if __name__ == "__main__":
    main()
