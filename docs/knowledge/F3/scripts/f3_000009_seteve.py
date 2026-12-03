"""RSI-PANEL-001 debate 10 (F3-000009, SET-eve premium held to the SOQ), R3: the Critic's K0-K7 (rules db37f52 on card
1c1837a) from ``Store.as_of`` only. Not the engine, not a backtest: trade prints of `options_daily` (W_k decision row,
H_k fill row), `SPX.SET` payoff, SPX / ES 1-minute bars for the hedge; costs-1.3.0 SPXO daily-row proxy formulas.
UNVALIDATED (CLAUDE.md rule 6).
Run: ``uv run python docs/knowledge/F3/scripts/f3_000009_seteve.py > docs/knowledge/F3/scripts/f3_000009_seteve_out.md``.
"""
from __future__ import annotations

import math
import resource
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rsi_panel1_lib as L  # noqa: E402


def main() -> None:
    P = print
    st = L.Store(L.STORE_ROOT)
    assert L.SNAPSHOT in st.snapshots(), "snapshot c596a2d136de not in the store registry"
    base = L.load_base(st)
    rows = []
    k0 = {"cov_bad": 0, "small": 0, "no_set": 0, "es_missing": [], "es_flag": 0, "iv_bad": 0, "iv_n": 0,
          "excl_adv": 0, "band": 0, "es_set_settle": 0, "no_par": 0}
    for S, SET in base.sets.items():
        T = S
        assert T in base.ids_by_exp, f"no root expiry on {S.date()}"
        H = L.prev_sess(base, S); W = L.prev_sess(base, H)
        ids = base.ids_by_exp[T]
        t_dec = pd.Timestamp(H).tz_localize("UTC") + pd.Timedelta(seconds=1)   # W row visible at H 00:00:01 UTC
        rows_all = L.daily_rows(st, ids, pd.Timestamp(S).tz_localize("UTC") + pd.Timedelta(seconds=1))  # rows <= H
        dec = rows_all[rows_all["date"] <= W]
        assert (rows_all["date"] <= H).all()
        # causality of the decision rows: visible at t_dec (re-read as-of t_dec must give the same W rows)
        chk = L.daily_rows(st, ids, t_dec)
        assert len(chk[chk["date"] == W]) == len(dec[dec["date"] == W]), "K0-e: W row not visible at H 00:00:01 UTC"
        asW = L.adv_sigma(dec, W)
        Wrow = dec[dec["date"] == W].set_index("instrument_id")
        Hrow = rows_all[rows_all["date"] == H].set_index("instrument_id")
        X_W = float(base.spx_close.loc[W])
        # parity forward from W closes at the strike nearest X_W with both a put and a call row, within +-2 %
        pw = Wrow[Wrow["cp"] == "P"].set_index("K")["close"]; cw = Wrow[Wrow["cp"] == "C"].set_index("K")["close"]
        both = sorted(set(pw.index) & set(cw.index), key=lambda k: abs(k - X_W))
        both = [k for k in both if abs(k / X_W - 1) <= 0.02 and pw[k] > 0 and cw[k] > 0]
        if both:
            Kp = both[0]; F_W = float(Kp + cw[Kp] - pw[Kp])
        else:
            F_W = X_W; k0["no_par"] += 1
        tauW = ((S + pd.Timedelta(hours=9, minutes=30)) - (W + pd.Timedelta(hours=16))).total_seconds() / 86400 / 365
        s0931 = L.spx_bar(base, H, 9 * 60 + 31)
        s1600 = float(base.spx_close.loc[H])
        tau0 = ((S + pd.Timedelta(hours=9, minutes=30)) - (H + pd.Timedelta(hours=9, minutes=31))).total_seconds() / 86400 / 365
        tau1 = ((S + pd.Timedelta(hours=9, minutes=30)) - (H + pd.Timedelta(hours=16))).total_seconds() / 86400 / 365
        F0 = F_W * s0931 / X_W; F1 = F_W * s1600 / X_W
        # held ES contract (front by ES.c.0 at the bar after H 09:31) and the three hedge prices
        t1 = H + pd.Timedelta(hours=9, minutes=32); t2 = H + pd.Timedelta(hours=16, minutes=2)
        t3 = S + pd.Timedelta(hours=9, minutes=32)
        cid = L.held_contract(base, t1)
        E1, f1 = L.es_px(base, cid, t1); E2, f2 = L.es_px(base, cid, t2); E3, f3 = L.es_px(base, cid, t3)
        es_settle = False
        if not np.isfinite(E3) and pd.Timestamp(cid[5:]) == S:
            E3, es_settle = float(SET), True; k0["es_set_settle"] += 1
        k0["es_flag"] += int((not f1) + (not f2) + (not f3 and not es_settle))
        if not all(np.isfinite([E1, E2, E3])):
            k0["es_missing"].append(S.date())
        out = {"S": S, "H": H, "W": W, "SET": float(SET), "F_W": F_W, "spx_H_ret": s1600 / s0931 - 1,
               "night_ret": float(SET) / s1600 - 1, "cid": cid}
        for member, legs in (("G0", (("P", 0.97, 1.00),)), ("G1", (("P", 0.97, 1.00), ("C", 1.00, 1.03)))):
            pis, pis_n, pis_s, O_l, C_l, cost_l, d0s, d1s, pays = [], [], [], [], [], [], [], [], []
            n_cand = n_cov = 0
            for cp, lo, hi in legs:
                band = asW[(asW["cp"] == cp) & (asW["K"] >= lo * F_W) & (asW["K"] <= hi * F_W)]
                band = band[band.index.isin(Wrow.index)]
                band = band[Wrow.loc[band.index, "close"].to_numpy() > 0]
                if member == "G0":
                    k0["band"] += len(band); k0["excl_adv"] += int((band["adv"] < 10).sum())
                cand = band[band["adv"] >= 10]
                Ks = cand["K"].to_numpy()
                ivW = L.implied_vol(Wrow.loc[cand.index, "close"].to_numpy(), F_W, Ks, tauW, cp == "C")
                if member == "G0":
                    k0["iv_n"] += len(Ks); k0["iv_bad"] += int((~np.isfinite(ivW)).sum())
                n_cand += len(Ks)
                for j, iid in enumerate(cand.index):
                    if iid not in Hrow.index or not (Hrow.loc[iid, "open"] > 0):
                        continue
                    n_cov += 1
                    K = Ks[j]; sg = ivW[j]
                    if not np.isfinite(sg):
                        continue
                    O = float(Hrow.loc[iid, "open"]); C = float(Hrow.loc[iid, "close"])
                    pay = max(K - SET, 0.0) if cp == "P" else max(SET - K, 0.0)
                    d0 = float(L.b76_delta(F0, K, tau0, sg, cp == "C")); d1 = float(L.b76_delta(F1, K, tau1, sg, cp == "C"))
                    pi = (O - pay) + d0 * (E2 - E1) + d1 * (E3 - E2)
                    pi_n = (C - pay) + d1 * (E3 - E2)
                    pi_s = (O - C) + d0 * (E2 - E1)
                    pis.append(pi / O); pis_n.append(pi_n / C if C > 0 else np.nan); pis_s.append(pi_s / O)
                    O_l.append(O); C_l.append(C); pays.append(pay); d0s.append(d0); d1s.append(d1)
                    # costs-1.3.0 SPXO daily-row proxy (rth_open), premium = the H row close; impact on rows before H
                    prem = C if C > 0 else O
                    hs = max(2 * L.tick(prem), 0.02 * prem) * 100
                    sig = asW.loc[iid, "sigma"]; adv = asW.loc[iid, "adv"]   # rows dated <= W = before H
                    imp = 1.0 * sig * math.sqrt(1.0 / adv) * prem * 100
                    cost_l.append((hs, imp, L.OPT_FEE))
            n = len(O_l)
            if member == "G0":
                k0["small"] += int(n_cand < 3)
                k0["cov_bad"] += int(n_cand > 0 and n_cov / n_cand < 0.90)
                out["n_cand"] = n_cand; out["n_cov"] = n_cov; out["n_sold"] = n
            d0a, d1a = np.array(d0s), np.array(d1s)
            n0 = int(round(2 * np.sum(-d0a))) if n else 0      # short puts / calls: hedge = Σ Δ ES-equivalents
            n1 = int(round(2 * np.sum(-d1a))) if n else 0      # n > 0 means short ES
            opt_gross = float(100 * (np.sum(O_l) - np.sum(pays))) if n else 0.0   # premium received − payoff
            es_gross = float(-n0 * 50 * (E2 - E1) - n1 * 50 * (E3 - E2)) if n else 0.0
            # sign check: with n = round(2 Σ(-Δ)), -n*50*dE = 100 Σ Δ dE (the hedge term of π)
            es_cost = (abs(n0) + abs(n1 - n0) + (0 if es_settle else abs(n1))) * L.ES_SIDE
            c = np.array(cost_l) if cost_l else np.zeros((0, 3))
            out.update({f"{member}_r": np.mean(pis) if n else np.nan, f"{member}_rn": np.nanmean(pis_n) if n else np.nan,
                        f"{member}_rs": np.mean(pis_s) if n else np.nan, f"{member}_prem": 100 * float(np.sum(O_l)),
                        f"{member}_opt_gross": opt_gross, f"{member}_es_gross": es_gross,
                        f"{member}_hs": float(c[:, 0].sum()), f"{member}_imp": float(c[:, 1].sum()),
                        f"{member}_fees": float(c[:, 2].sum()), f"{member}_es_cost": es_cost,
                        f"{member}_n0": n0, f"{member}_n1": n1, f"{member}_n": n})
        rows.append(out)
    R = pd.DataFrame(rows).set_index("S")
    for g in ("G0", "G1"):
        R[f"{g}_gross"] = R[f"{g}_opt_gross"] + R[f"{g}_es_gross"]
        R[f"{g}_cost"] = R[f"{g}_hs"] + R[f"{g}_imp"] + R[f"{g}_fees"] + R[f"{g}_es_cost"]
        for m in (0, 1, 2, 3):
            R[f"{g}_net{m}"] = R[f"{g}_gross"] - m * R[f"{g}_cost"]
    R.to_pickle(Path("/tmp/claude-1000/-home-fredw-orca-workspaces-quant-vol-rsi-rsi-panel-1/"
                     "b659a933-6f84-451e-af05-0b33836f79f7/scratchpad/f3_000009_R.pkl"))
    m22 = R.index >= L.Y2022; mex = R.index != L.EX

    P("# F3-000009 R3 — K0..K7 from `Store.as_of` (rules db37f52 on card 1c1837a)\n")
    P(f"Store `{L.STORE_ROOT}`, snapshot `{L.SNAPSHOT[:12]}…`, every read as-of ≤ 2025-06-30 23:59:59 UTC; `options_daily` "
      f"trade prints (decision on the W_k row, fill at the H_k row open), `SPX.SET` payoff, SPX / ES 1-minute bars "
      f"(start-labelled). No engine, no backtest. UNVALIDATED (CLAUDE.md rule 6). " + "; ".join(base.notes) + "\n")
    P("## K0 (data / integrity)\n")
    P("| line | value | STOP if | status |\n|---|---|---|---|")
    P(f"| K0-a H_k coverage | expiries where < 90 % of the candidates have an H_k row with open > 0: {k0['cov_bad']} of {len(R)} ({k0['cov_bad'] / len(R):.3f}); pooled coverage {R['n_cov'].sum()} / {R['n_cand'].sum()} | > 10 % of expiries | {'ok' if k0['cov_bad'] / len(R) <= 0.10 else 'STOP'} |")
    P(f"| K0-b set size | candidates per expiry median {R['n_cand'].median():.0f} (min {R['n_cand'].min()}); expiries with < 3: {k0['small']} | > 10 % | {'ok' if k0['small'] / len(R) <= 0.10 else 'STOP'} |")
    P(f"| K0-c settlement | expiries without SPX.SET: 0 (the calendar is the SET rows) | > 2 | ok |")
    P(f"| K0-d hedge bars | expiries with a missing hedge price {len(k0['es_missing'])} {k0['es_missing']}; prices from a bar ≤ 5 min earlier {k0['es_flag']}; expiring held ES settled at SPX.SET {k0['es_set_settle']}; inceptions where ES.c.0 had no bar {len(L.HELD_FALLBACK)} | > 2 | {'ok' if len(k0['es_missing']) <= 2 else 'STOP'} |")
    P(f"| K0-e causality | W rows re-read as-of H 00:00:01 UTC (identical); H rows used only as the fill price / for after-H lines; ADV / σ from rows ≤ W; reads ≤ cutoff | any | ok (asserted) |")
    ivb = k0['iv_bad'] / max(k0['iv_n'], 1)
    P(f"| K0-f IV | W-close IV not finite: {k0['iv_bad']} of {k0['iv_n']} ({ivb:.3f}) | > 5 % | {'ok' if ivb <= 0.05 else 'STOP'} |")
    P(f"| info | band puts with a W row {k0['band']}, excluded by ADV < 10: {k0['excl_adv']}; parity forward not found on W: {k0['no_par']} expiries; sold puts {int(R['n_sold'].sum())} | | |\n")

    def l3(x):
        return {"full": L.nw_t(x), "2022": L.nw_t(x[m22]), "ex": L.nw_t(x[mex])}

    def f3(d):
        return " | ".join(f"{d[k][0]:+.4f} ({d[k][1]:.2f}, n {d[k][2]})" for k in ("full", "2022", "ex"))
    for g in ("G0", "G1"):
        P(f"## K1 — {g}: seller's hedged P&L in units of premium, equal weight; NW(2) mean (t)\n")
        P("| object | 2020–25 | 2022–25 | ex-2020-03 |\n|---|---|---|---|")
        a = l3(R[f"{g}_r"]); b = l3(R[f"{g}_rn"]); c = l3(R[f"{g}_rs"])
        P(f"| π / O, H open → SET [line] | {f3(a)} |")
        P(f"| π′ / C, night only H close → SET [K1′ sign line on 2020–25] | {f3(b)} |")
        P(f"| H session leg (O − C) hedged, / O (reported) | {f3(c)} |")
        k1 = (a["full"][0] > 0 and a["full"][1] >= 2 and a["2022"][0] > 0 and a["2022"][1] >= 2 and a["ex"][0] > 0)
        k1n = b["full"][0] > 0
        P(f"\nK1 {g}: open-print line {'pass' if k1 else 'FAIL'}; K1′ night sign {'pass' if k1n else 'FAIL'} → "
          f"**K1 {'PASS' if (k1 and k1n) else 'KILL (no-mechanism)'}**. Share of expiries with π/O > 0: {(R[f'{g}_r'] > 0).mean():.2f}; "
          f"median {R[f'{g}_r'].median():+.4f}; 2020-03-20 {R.loc[L.EX, f'{g}_r']:+.4f}.\n")

    def book(g):
        P(f"### {g}\n")
        tot = {c: R[f"{g}_{c}"].sum() for c in ("opt_gross", "es_gross", "gross", "hs", "imp", "fees", "es_cost", "cost", "net1", "prem")}
        P(f"Σ (USD): option gross (premium − payoff) {tot['opt_gross']:,.0f}; ES hedge {tot['es_gross']:,.0f}; **gross {tot['gross']:,.0f}**; "
          f"costs: proxy half spread {tot['hs']:,.0f}, sqrt impact {tot['imp']:,.0f}, fees {tot['fees']:,.0f}, ES {tot['es_cost']:,.0f} → "
          f"**cost {tot['cost']:,.0f}**; m₀ {tot['gross'] / tot['cost']:.3f}; premium sold {tot['prem']:,.0f}; net 1× {tot['net1']:,.0f}.\n")
        P("| line | value | rule | status |\n|---|---|---|---|")
        srs = {m: L.cycle_sr(R[f"{g}_net{m}"]) for m in (0, 1, 2, 3)}
        g22 = float(R.loc[m22, f"{g}_net0"].sum())
        P(f"| K2 D2 cycle SR 0×/1×/2×/3× | {srs[0]:.3f} / {srs[1]:.3f} / {srs[2]:.3f} / {srs[3]:.3f} | 1× ≥ 0.5, 2× ≥ 0.3, 3× > 0 | {'pass' if srs[1] >= 0.5 and srs[2] >= 0.3 and srs[3] > 0 else 'KILL'} |")
        P(f"| K2 0× gross 2022–25 (prints) | {g22:,.0f} USD | > 0 | {'pass' if g22 > 0 else 'KILL'} |")
        t1 = L.nw_t(R[f"{g}_net1"])
        P(f"| K3 D6 NW t of 1× net cycle mean | {t1[1]:.2f} (mean {t1[0]:,.0f}) | ≥ 3.0 | {'pass' if t1[1] >= 3 else 'KILL'} |")
        tl = L.tail_lines(R[f"{g}_net1"].to_numpy())
        P(f"| K4 D7 MinBTL(N=4) / MinTRL | {tl['minbtl']:.2f} y / {tl['mintrl']:.1f} | ≤ 5.45, ≤ {len(R)} | {'pass' if tl['minbtl'] <= 5.45 and tl['mintrl'] <= len(R) else 'KILL'} |")
        P(f"| K5 D9 DD10 / skew / ES97.5÷sd | {tl['dd10']:.3f} / {tl['skew']:.2f} / {tl['es975_sd']:.2f} | ≤ 0.15, skew ≥ −2 | {'pass' if tl['dd10'] <= 0.15 and tl['skew'] >= -2 else 'KILL'} |")
        x1 = R[f"{g}_net1"]; yrs = x1.groupby(x1.index.year).sum()
        t5 = L.top5_share(x1.to_numpy()); s20 = float(x1.loc[L.EX] / x1.sum()) if x1.sum() > 0 else float("nan")
        P(f"| K6 D10 top-5 / positive years / 2020-03 share | {t5:.3f} / {int((yrs > 0).sum())} of 6 / {s20:.3f} | ≤ 0.25, ≥ 4, ≤ 0.25 | {'pass' if t5 <= 0.25 and (yrs > 0).sum() >= 4 and not s20 > 0.25 else 'KILL'} |")
        P(f"| K7 capacity | legs above floor(0.10·ADV): 0 (ADV ≥ 10 by construction, 1 lot); option sides/yr {R[f'{g}_n'].sum() / L.SAMPLE_YEARS:.0f}; ES sides/yr {(R[f'{g}_n0'].abs() + (R[f'{g}_n1'] - R[f'{g}_n0']).abs() + R[f'{g}_n1'].abs()).sum() / L.SAMPLE_YEARS:.0f} | 0 | pass |")
        P("\nNet 1× by year: " + ", ".join(f"{y} {v:,.0f}" for y, v in yrs.items()) + "\n")
    P("## K2–K7 — the book at the card's fills (H_k open prints, costs-1.3.0 proxy), per expiry USD\n")
    book("G0"); book("G1")
    P("## Labelled diagnostics (not rules; R2 allows labelled extras)\n")
    for g in ("G0", "G1"):
        r = R[f"{g}_gross"] / R[f"{g}_prem"]
        a_, b_ = L.nw_t(r), L.nw_t(r[m22])
        P(f"- {g} dollar-weighted gross (integer ES hedge) / premium sold per expiry: {a_[0]:+.4f} (t {a_[1]:.2f}) on 2020–25, "
          f"{b_[0]:+.4f} (t {b_[1]:.2f}) on 2022–25 — the K1 line is equal-weight in premium units (cheap OTM puts weigh as much as "
          f"near-ATM ones); cost / premium {R[f'{g}_cost'].sum() / R[f'{g}_prem'].sum():.4f}")
        P(f"- {g} cycle SR 1× with the sqrt impact removed: {L.cycle_sr(R[f'{g}_gross'] - R[f'{g}_hs'] - R[f'{g}_fees'] - R[f'{g}_es_cost']):.3f}")
    w = R["G0_net1"].nsmallest(3)
    P("- G0 worst three expiries (1× net USD): " + ", ".join(f"{d.date()} {v:,.0f}" for d, v in w.items()) + "\n")
    P("## Per expiry (G0)\n")
    cols = ["H", "SET", "F_W", "n_cand", "n_cov", "n_sold", "G0_r", "G0_rn", "G0_rs", "spx_H_ret", "night_ret", "G0_gross", "G0_cost", "G0_net1", "G1_r"]
    T_ = R[cols].copy(); T_["H"] = T_["H"].dt.date
    T_ = T_.reset_index(); T_["S"] = T_["S"].dt.date
    P("| " + " | ".join(T_.columns) + " |\n|" + "---|" * len(T_.columns))
    for _, r in T_.iterrows():
        P("| " + " | ".join(f"{v:.4f}" if isinstance(v, float) and abs(v) < 10 else (f"{v:,.0f}" if isinstance(v, float) else str(v)) for v in r.to_numpy()) + " |")
    P(f"\nPeak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.2f} GB.")


if __name__ == "__main__":
    main()
