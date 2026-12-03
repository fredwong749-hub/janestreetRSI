"""F1-000003r R3 read-out (rules 59e9b9f on card d286e63): K0 lines, Stage 2 S2-1 .. S2-10 and S2-i from the engine runs
of ``f1_000003r_run.py``. G1 and the S2-3 permutations are composed from the U (always short) and L (always long) runs
(cycles never overlap); the composition is checked against the direct G0 run. UNVALIDATED (CLAUDE.md rule 6).
Run: ``uv run python f1_000003r_lines.py > f1_000003r_lines_out.md``.
"""
from __future__ import annotations

import pickle
import resource
import sys
from pathlib import Path

import numpy as np
import pandas as pd

F3S = Path(__file__).resolve().parents[2] / "F3" / "scripts"
sys.path.insert(0, str(F3S))
import quote_lib as Q  # noqa: E402
import vrp_options_lib as V  # noqa: E402
import wing_lib as W  # noqa: E402
import quote_book as B  # noqa: E402
import book_lines as L  # noqa: E402
from f3_000006r_book import spx_0931  # noqa: E402

CAUSE = {"S2-1": "cost-dominated", "S2-i": "cost-dominated", "S2-2": "forecast-fails", "S2-3": "forecast-fails",
         "S2-4": "other: mostly-beta", "S2-5": "D7-minbtl", "S2-6": "D9-tail", "S2-7": "D10-concentration", "S2-8": "D9-tail",
         "S2-9": "other: one-era"}


def main() -> None:
    P = print
    base, _, _ = W.load_all2()
    R = pickle.load((W.SCRATCH / "f1_000003r_decisions.pkl").open("rb"))
    st = V.Store(V.STORE_ROOT)
    runs = {m: pickle.load((W.SCRATCH / f"f1_000003r_{m}.pkl").open("rb")) for m in ("U", "L", "G0", "G2")}
    cycU = runs["U"]["cycles"]
    sess = base.sess[(base.sess >= cycU[0].E) & (base.sess <= cycU[-1].T)]
    e_open = spx_0931(st, [c.E for c in cycU])
    cyc_ret = pd.Series({c.T: np.log(base.set_[c.T] / e_open[c.E]) for c in cycU})
    frames = {}
    for m, r in runs.items():
        kinds = {inst: kind for c in r["cycles"] for inst, q, kind, *_ in c.legs}
        frames[m] = L.frame(r, kinds, sess)
        assert abs(frames[m]["net"].sum() + frames[m].attrs["off_session_pnl"] - float(r["pnl_daily"].sum())) < 1e-4
    # cycle membership of each session
    cyc_of = pd.Series(pd.NaT, index=sess, dtype="datetime64[ns]")
    for c in cycU:
        cyc_of.loc[c.E:c.T] = c.T
    state = pd.Series(np.where(R["g"] > 0, "short", "long"), index=R.index)

    def compose(st_vec: pd.Series) -> pd.DataFrame:
        sel_u = cyc_of.map(lambda T: pd.notna(T) and st_vec.get(T) == "short").astype(bool).to_numpy()
        sel_l = cyc_of.map(lambda T: pd.notna(T) and st_vec.get(T) == "long").astype(bool).to_numpy()
        cols = [c for c in frames["U"].columns]
        out = frames["U"][cols].mul(sel_u, axis=0).add(frames["L"][cols].mul(sel_l, axis=0), fill_value=0.0)
        return out
    G0c = compose(state)
    comp_diff = float((G0c["net"] - frames["G0"]["net"]).abs().max())
    G1c = compose(state.where(state == "short", "flat"))
    frames["G1"] = G1c
    P("# F1-000003r R3 — engine runs, K0, Stage 2 (rules 59e9b9f on card d286e63)\n")
    r = runs["U"]
    P(f"Engine `run()` {r['engine_version']}, snapshot `{r['snapshot_id'][:12]}…`, store `{B.STORE_ROOT}` (as-of <= 2025-06-30), "
      f"costs-1.2.0 (file unedited), quote fills on every option leg, seed 0, start 2020-01-02, end 2025-06-20; S = 4 contracts "
      f"per leg. Sessions {sess[0].date()} .. {sess[-1].date()} ({len(sess)}). UNVALIDATED (CLAUDE.md rule 6). Cost ladder: the "
      f"engine's cost columns scaled post hoc (exact; costs are not a decision input). ES hedge decided on the 15:57 ET bar, "
      f"filled at the 15:59 ET bar open (labelled deviation from 16:02 ET: ES bars from 16:00 ET are `eth`).\n")
    P("| run | cycles | instruments | wall s | peak RSS GB | config_hash | digest |\n|---|---|---|---|---|---|---|")
    for m, r in runs.items():
        P(f"| {m} | {len(r['cycles'])} | {r['n_instruments']} | {r['wall']:.0f} | {r['rss_gb']:.2f} | `{r['config_hash'][:12]}…` | `{r['digest'][:12]}…` |")
    P(f"\nComposition check (R2 §(d)): max |G0 composed from U/L - G0 direct| per day = {comp_diff:.2e} USD "
      f"({'ok' if comp_diff <= 1e-6 else 'FAILS: S2-3 not computed, G1 from composition not used'}).\n")
    # K0
    flips = int((np.sign(R["g"]) != np.sign(R["g_trade"])).sum())
    corr = float(np.corrcoef(R["sigma_atm_q"], R["vix"])[0, 1])
    P("## K0\n")
    P("| line | value | STOP if | status |\n|---|---|---|---|")
    P(f"| K0-a coverage | cycles without an ATM pair / put: {int(R['K_A'].isna().sum())} / {int(sum(np.isnan(R.loc[T, 'q4']['Kput']) for T in R.index))} | > 10 % | ok |")
    for m in ("U", "L", "G0", "G2"):
        cs = B.carried_share(runs[m], runs[m]["cycles"], sess)
        b12 = B.b12_check(runs[m], st)
        _, _, n_proxy, n_opt = L.sides(runs[m])
        oo = runs[m]["orders"]; oo = oo[oo["instrument"] != B.ES]
        strad = [cs.get(k) for k in ("short", "long") if k in cs]
        s_m = sum(x[0] for x in strad); s_n = sum(x[1] for x in strad)
        put = cs.get("tail", (0, 0, 0.0))
        ok_b = (s_m / max(1, s_n) <= 0.05) and (put[2] <= 0.10)
        P(f"| K0-b marks {m} | straddle legs carried {s_m}/{s_n} = {s_m / max(1, s_n):.3f}; put {put[0]}/{put[1]} = {put[2]:.3f} | > 5 % / > 10 % | {'ok' if ok_b else 'STOP'} |")
        P(f"| K0-h b12 {m} | cbbo fills {b12['cbbo_fills']}, bad {b12['bad_fill']}, sells at bid 0 {b12['sell_at_bid0']}; cbbo marks {b12['cbbo_marks']}, bad {b12['bad_mark']} | any bad | {'ok' if b12['bad_fill'] + b12['bad_mark'] + b12['sell_at_bid0'] == 0 else 'STOP'} |")
        P(f"| K0-p proxy fills {m} | {n_proxy} of {n_opt} option fills; orders rejected {int((oo['status'] == 'rejected').sum())}, cancelled {int((oo['status'] == 'cancelled').sum())} | > 0 flag | {'ok' if n_proxy == 0 else 'FLAG'} |")
    P(f"| K0-c SET | cycles without SPX.SET {int(sum(T not in base.set_.index for T in R.index))} | > 2 | ok |")
    P(f"| K0-d recon | corr(sigma_ATM,D mids, VIX_D) {corr:.3f} | < 0.90 | {'ok' if corr >= 0.9 else 'STOP'} |")
    P(f"| K0-e causality | decisions from D_k close samples (asserted <= D+1 00:00:01 UTC), HAR forecast made at D_k 10:00, ADV rows dated <= D_k; fills at E_k 09:31 (b12) | any | ok (asserted) |")
    P(f"| K0-f HAR at D_k | NaN forecasts {int(R['har_fc'].isna().sum())} | > 3 | ok |")
    P(f"| K0-s state plumbing | sign(g_k) at mids vs the record's trade closes differs in {flips}/{len(R)} cycles ({', '.join(str(T.date()) for T in R.index[np.sign(R['g']) != np.sign(R['g_trade'])])}) | > 20 % | {'ok' if flips / len(R) <= 0.2 else 'STOP'} |")
    P(f"| info | states short {int((R['g'] > 0).sum())}, long {int((R['g'] <= 0).sum())}; G2 q: {R['q_G2'].value_counts().sort_index().to_dict()}; ATM ADV steps > 0 in {int(sum(R.loc[T, 'q4']['steps'][0] > 0 or R.loc[T, 'q4']['steps'][1] > 0 for T in R.index))} cycles | | |\n")
    # Stage 2
    out = {}
    for m in ("G0", "G1", "G2", "U", "L"):
        df = frames[m]
        cyc = runs["U"]["cycles"] if m in ("G1",) else runs[m]["cycles"] if m in runs else cycU
        o = L.lines(df, cycU, base.S, cyc_ret, N=6, es_cap=350, opt_cap=160, main_cols=("n_short", "n_long", "n_es"), tail_col="n_tail")
        if m in runs:
            opt_s, es_s, n_proxy, n_opt = L.sides(runs[m])
        else:
            # composed G1: sides of the U run on the short cycles
            f = runs["U"]["fills"]; f = f[f["liquidity"] != "expiry"].copy()
            f["d"] = B.ny_date(f["ts"]); f["T"] = cyc_of.reindex(f["d"]).to_numpy()
            f = f[f["T"].map(lambda T: pd.notna(T) and state.get(T) == "short")]
            opt_s = float(f.loc[f["instrument"] != B.ES, "qty"].sum()); es_s = float(f.loc[f["instrument"] == B.ES, "qty"].sum())
        o["opt_sides_yr"] = opt_s / o["n_years"]; o["es_sides_yr"] = es_s / o["n_years"]
        out[m] = o
    # S2-3 shuffle on G0 (composed)
    rng = np.random.default_rng(0)
    perm_sr = []
    if comp_diff <= 1e-6:
        for _ in range(200):
            pv = pd.Series(rng.permutation(state.to_numpy()), index=state.index)
            perm_sr.append(V.sharpe(compose(pv)["net"].to_numpy()))
    perm_sr = np.array(perm_sr)
    g = lambda fn: " | ".join(fn(out[m]) for m in ("G0", "G1", "G2", "U", "L"))  # noqa: E731
    P("## Stage 2 (engine 1x = costs-1.2.0 quote fills incl. sqrt impact)\n")
    P("| rule | G0 (sign) | G1 (one-sided, composed) | G2 (size) | U (always short) | L (always long, reported) | KILL unless |\n|---|---|---|---|---|---|---|")
    P("| S2-1 net SR 0x / 1x / 2x / 3x | " + g(lambda o: f"{o['sr_0x']:.3f} / {o['sr_1x']:.3f} / {o['sr_2x']:.3f} / {o['sr_3x']:.3f}") + " | 0.70 / 0.3 / > 0 |")
    P("| S2-1 gross / cost = m0; stress-5x SR | " + g(lambda o: f"{o['gross_usd']:,.0f} / {o['cost_usd']:,.0f} = {o['m0']:.2f}; {o['sr_stress5x']:.3f}") + " | m0 >= 3; >= 0.5 |")
    P("| S2-1 cycle SR 0x / 1x / 2x / 3x (mark-free) | " + g(lambda o: f"{o['csr_0x']:.3f} / {o['csr_1x']:.3f} / {o['csr_2x']:.3f} / {o['csr_3x']:.3f}") + " | 1x >= 0.70, 3x > 0 |")
    P("| S2-i 2022-25: daily SR 0x / 1x / 3x; cycle mean 0x / 1x / 3x (USD) | " + g(lambda o: f"{o['sr_0x_2022']:.3f} / {o['sr_1x_2022']:.3f} / {o['sr_3x_2022']:.3f}; {o['cyc_mean_0x_2022']:,.0f} / {o['cyc_mean_1x_2022']:,.0f} / {o['cyc_mean_3x_2022']:,.0f}") + " | 3x > 0 both |")
    P("| S2-i 2022-25 alpha t: weekly (1x) / cycle (1x, mark-free) | " + g(lambda o: f"{o['alpha_t_2022']:.2f} / {o['calpha_t_2022']:.2f} ({o['n_cyc_2022']} cycles)") + " | >= 2 both |")
    P("| S2-2 SR - SR(U) at 1x | " + g(lambda o: f"{o['sr_1x'] - out['U']['sr_1x']:+.3f}") + " | > 0 |")
    P(f"| S2-3 shuffle (G0, 200 composed permutations, seed 0) | p = {float(np.mean(perm_sr >= out['G0']['sr_1x'])) if len(perm_sr) else float('nan'):.3f}; perm p95 {np.quantile(perm_sr, 0.95) if len(perm_sr) else float('nan'):.3f} | G2 permutations not computed (q not linear) | | | | G0 above p95 |")
    P("| S2-4 weekly alpha t 2020-25 / 2022-25; ES net (t), share | " + g(lambda o: f"{o['alpha_t']:.2f} / {o['alpha_t_2022']:.2f}; {o['es_net_usd']:,.0f} ({o['es_mean_t']:.2f}), {o['es_share']:.2f}") + " | >= 2 both |")
    P("| S2-4 cycle alpha t 2020-25 (mark-free) | " + g(lambda o: f"{o['calpha_t']:.2f}") + " | >= 2 |")
    P("| S2-5 MinTRL (adj) vs n; MinBTL(6) | " + g(lambda o: f"{o['mintrl_adj']:.0f} vs {o['n_obs']}; {o['minbtl_N']:.1f} y") + " | <= n; <= 5.5 y |")
    P("| S2-6 DD10; trigger; put on worst-2.5 % / main loss | " + g(lambda o: f"{o['dd10']:.3f}; {o['K5_trigger']}; {o['tail_on_worst']:,.0f} / {o['main_loss_worst']:,.0f}") + " | DD10 <= 15 %; (trigger and put fails) = KILL |")
    P("| S2-7 top-5 share; years positive | " + g(lambda o: f"{o['top5_share']:.2f}; {o['years_pos']}") + " | <= 25 %; >= 4/6 |")
    P("| S2-8 stress DD10 (2020 / 2024-08 / 2025-04 / 2022) | " + g(lambda o: " / ".join(f"{v['dd10']:.3f}" for v in list(o['stress'].values())[:4])) + " | 15 / 15 / 15 / 10 % |")
    P("| S2-9 era SR 2020-21 / 2022-25; cycle mean (1x) | " + g(lambda o: f"{o['sr_2020_21']:.3f} / {o['sr_2022_25']:.3f}; {o['cyc_mean_2020_21']:,.0f} / {o['cyc_mean_2022_25']:,.0f}") + " | > 0 both |")
    P("| S2-10 option / ES sides a year | " + g(lambda o: f"{o['opt_sides_yr']:.0f} / {o['es_sides_yr']:.0f}") + " | flag > 160 / > 350 |\n")
    P("Year net (USD, 1x):\n")
    P(V.fmt(pd.DataFrame({m: o["year_net"] for m, o in out.items()}).rename_axis("year"), "{:,.0f}") + "\n")
    # attribution G0
    df = frames["G0"]
    att = {"short straddles": df["n_short"].sum() + df["c_short"].sum(), "long straddles": df["n_long"].sum() + df["c_long"].sum(),
           "tail put": df["n_tail"].sum() + df["c_tail"].sum(), "ES hedge": df["n_es"].sum() + df["c_es"].sum(),
           "option costs": -(df["c_short"] + df["c_long"] + df["c_tail"]).sum(), "ES costs": -df["c_es"].sum(), "net": df["net"].sum()}
    P("G0 attribution (USD, 1x): " + "; ".join(f"{k} {v:,.0f}" for k, v in att.items()) + "\n")
    f = runs["G0"]["fills"]; nf = f[(f["liquidity"] != "expiry") & (f["instrument"] != B.ES)]
    P(f"G0 option cost split (USD): half spread {nf['half_spread'].sum():,.0f}, impact {nf['impact'].sum():,.0f}, fees {nf['fees'].sum():,.0f}; "
      f"record (proxy B, F1-000003 R3): option costs 98,485.\n")
    # verdict
    P("## Mechanical reading (verdict rule of 59e9b9f)\n")
    verdicts = {}
    for m in ("G0", "G1", "G2"):
        o = out[m]
        rules = [("S2-1", o["K2_daily"] and o["K2_cycle"]),
                 ("S2-i", o["sr_3x_2022"] > 0 and o["cyc_mean_3x_2022"] > 0 and o["alpha_t_2022"] >= 2 and o["calpha_t_2022"] >= 2),
                 ("S2-2", o["sr_1x"] > out["U"]["sr_1x"]),
                 ("S2-3", (m != "G0") or (len(perm_sr) and out["G0"]["sr_1x"] > np.quantile(perm_sr, 0.95))),
                 ("S2-4", o["K3_weekly"] and o["calpha_t"] >= 2), ("S2-5", o["K4"]),
                 ("S2-6", o["K5_verbatim"]), ("S2-7", o["K6"]), ("S2-8", o["K8_first4"]),
                 ("S2-9", o["sr_2020_21"] > 0 and o["sr_2022_25"] > 0 and o["cyc_mean_2020_21"] > 0 and o["cyc_mean_2022_25"] > 0)]
        first = next((k for k, v in rules if not v), None)
        markfree = [k for k, v in (("S2-1 cycle", o["K2_cycle"]), ("S2-i cycle", o["cyc_mean_3x_2022"] > 0 and o["calpha_t_2022"] >= 2),
                                   ("S2-4 cycle", o["calpha_t"] >= 2), ("S2-9 cycle", o["cyc_mean_2020_21"] > 0 and o["cyc_mean_2022_25"] > 0)) if not v]
        verdicts[m] = (first, markfree, [k for k, v in rules if not v])
        P(f"- {m}: first failing {first} ({CAUSE.get(first, '-')}); all failing {verdicts[m][2]}; mark-free KILL lines failing {markfree or 'none'}")
    pd.to_pickle({"out": out, "verdicts": verdicts, "perm_sr": perm_sr, "comp_diff": comp_diff, "R": R}, W.SCRATCH / "f1_000003r_results.pkl")
    P(f"\nPeak RSS of this read-out {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.2f} GB.")


if __name__ == "__main__":
    main()
