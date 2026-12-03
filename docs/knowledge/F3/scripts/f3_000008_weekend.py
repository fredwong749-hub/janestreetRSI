"""RSI-PANEL-001 debate 9 (F3-000008, SET-weekend OTM put premium), R3: the Critic's K0-K7 (rules db37f52 on card
1c1837a) from ``Store.as_of`` only. Not the engine, not a backtest: K1 is mark-free (cbbo mids of the purchased cycle days),
K2-K7 price the G0/G1 book at the card's quote fills with the costs-1.3.0 formulas. UNVALIDATED (CLAUDE.md rule 6).
Run: ``uv run python docs/knowledge/F3/scripts/f3_000008_weekend.py > docs/knowledge/F3/scripts/f3_000008_weekend_out.md``.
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


def quotes(st, ids, S, N):
    t_read = L.ny(N, 16, 20)
    assert t_read <= L.CUTOFF
    df = st.as_of(t_read, ids, ["bid", "ask", "cp_flag", "strike", "sample"], table="options_quotes_marks")
    ev = pd.to_datetime(df["event_time"], utc=True)
    av = pd.to_datetime(df["available_ts"], utc=True)
    loc = ev.dt.tz_convert(L.NY).dt.tz_localize(None)
    d = loc.dt.normalize()
    keep = d.isin([S, N]).to_numpy()
    out = {}
    for day, tag in ((S, "S"), (N, "N")):
        for smp in ("open", "close"):
            m = keep & (d == day).to_numpy() & (df["sample"].astype(str) == smp).to_numpy()
            x = df[m]
            if len(x) == 0:
                out[f"{tag}_{smp}"] = None
                continue
            t_use = L.ny(day, 9, 36) if smp == "open" else L.ny(day, 16, 16)
            assert (av[m] <= t_use).all(), "K0-e: quote sample available after its use"
            mins = loc[m]
            minute = mins.dt.floor("min").mode().iloc[0]
            q = pd.DataFrame({"K": x["strike"].astype(float).to_numpy(), "cp": x["cp_flag"].astype(str).to_numpy(),
                              "bid": x["bid"].astype(float).to_numpy(), "ask": x["ask"].astype(float).to_numpy()})
            q = q.groupby(["cp", "K"]).last()
            out[f"{tag}_{smp}"] = (q, pd.Timestamp(minute))
    return out


def mid(q, cp, K):
    try:
        b, a = q.loc[(cp, K), "bid"], q.loc[(cp, K), "ask"]
    except KeyError:
        return float("nan"), float("nan"), float("nan")
    if not (np.isfinite(b) and np.isfinite(a)) or b <= 0 or a <= 0:
        return float("nan"), float(b), float(a)
    return 0.5 * (b + a), float(b), float(a)


def forward(q, spx: float) -> float:
    P = q.xs("P"); C = q.xs("C")
    Ks = P.index.intersection(C.index)
    best = None
    for K in sorted(Ks, key=lambda k: abs(k - spx)):
        if abs(K / spx - 1) > 0.02:
            break
        if P.loc[K, "bid"] > 0 and C.loc[K, "bid"] > 0 and P.loc[K, "ask"] > 0 and C.loc[K, "ask"] > 0:
            best = K
            break
    if best is None:
        return spx
    return float(best + 0.5 * (C.loc[best, "bid"] + C.loc[best, "ask"]) - 0.5 * (P.loc[best, "bid"] + P.loc[best, "ask"]))


def tau(t_ny_naive: pd.Timestamp, T: pd.Timestamp) -> float:
    return ((pd.Timestamp(T) + pd.Timedelta(hours=9, minutes=30)) - t_ny_naive).total_seconds() / 86400.0 / 365.0


def deltas(qs, Ks, cp, F, ta):
    m = np.array([mid(qs, cp, K)[0] for K in Ks])
    iv = L.implied_vol(m, F, np.array(Ks), ta, cp == "C")
    dl = L.b76_delta(F, np.array(Ks), ta, iv, cp == "C") if len(Ks) else np.array([])
    return m, iv, np.asarray(dl, float)


def main() -> None:
    P = print
    st = L.Store(L.STORE_ROOT)
    assert L.SNAPSHOT in st.snapshots(), "snapshot c596a2d136de not in the store registry"
    base = L.load_base(st)
    exps = sorted(base.ids_by_exp)
    rows, k0 = [], {"no_quotes": [], "es_flag": 0, "es_missing": [], "iv_bad": 0, "iv_n": 0, "no_exit_ask": 0,
                    "sold": 0, "cand": 0, "band_all": 0, "band_adv_out": 0}
    for S in base.sets.index:
        Pk = L.prev_sess(base, S); N = L.next_sess(base, S)
        Tp = min(e for e in exps if e > S)
        ids = base.ids_by_exp[Tp]
        dec_t = pd.Timestamp(S).tz_localize("UTC") + pd.Timedelta(seconds=1)
        rows_dec = L.daily_rows(st, ids, dec_t)
        assert (rows_dec["date"] <= Pk).all()
        rows_N = L.daily_rows(st, ids, pd.Timestamp(N).tz_localize("UTC") + pd.Timedelta(seconds=1))
        as_dec = L.adv_sigma(rows_dec, Pk)
        as_N = L.adv_sigma(rows_N, rows_N["date"][rows_N["date"] < N].max())
        X = float(base.spx_close.loc[Pk])
        q = quotes(st, ids, S, N)
        if any(q[k] is None for k in ("S_open", "S_close", "N_open")):
            k0["no_quotes"].append(S.date()); continue
        (qSo, tSo), (qSc, tSc), (qNo, tNo) = q["S_open"], q["S_close"], q["N_open"]
        qNc = q["N_close"]
        puts = as_dec[as_dec["cp"] == "P"]
        band = puts[(puts["K"] >= 0.85 * X) & (puts["K"] <= 0.97 * X)]
        cand = band[band["adv"] >= 10]
        k0["band_all"] += len(band); k0["band_adv_out"] += int((band["adv"] < 10).sum()); k0["cand"] += len(cand)
        sold = [(iid, r.K) for iid, r in cand.iterrows() if np.isfinite(mid(qSo, "P", r.K)[1]) and mid(qSo, "P", r.K)[1] > 0]
        Ks = np.array([k for _, k in sold])
        k0["sold"] += len(Ks)
        # forwards and taus at the samples (contemporaneous SPX bar = the bar labelled one minute before the sample)
        spx_So = L.spx_bar(base, S, tSo.hour * 60 + tSo.minute - 1)
        spx_Sc = float(base.spx_close.loc[S])
        spx_No = L.spx_bar(base, N, tNo.hour * 60 + tNo.minute - 1)
        F_So, F_Sc, F_No = forward(qSo, spx_So), forward(qSc, spx_Sc), forward(qNo, spx_No)
        ta_So, ta_Sc, ta_No = tau(tSo, Tp), tau(tSc, Tp), tau(tNo, Tp)
        m_So, iv_So, d_So = deltas(qSo, Ks, "P", F_So, ta_So)
        m_Sc, iv_Sc, d_Sc = deltas(qSc, Ks, "P", F_Sc, ta_Sc)
        m_No = np.array([mid(qNo, "P", K)[0] for K in Ks])
        m_Nc = np.array([mid(qNc[0], "P", K)[0] for K in Ks]) if qNc is not None else np.full(len(Ks), np.nan)
        k0["iv_n"] += 2 * len(Ks); k0["iv_bad"] += int((~np.isfinite(iv_So)).sum() + (~np.isfinite(iv_Sc)).sum())
        # held ES contract (front by ES.c.0 at the S open sample) and its prices
        cid = L.held_contract(base, tSo)
        E = {}
        flags = []
        for nm, t in (("So", tSo), ("Sc", tSc), ("No", tNo), ("Nc", qNc[1] if qNc is not None else tNo)):
            E[nm], f1 = L.es_px(base, cid, t)                       # K1: bar labelled at the sample minute
            E[nm + "_f"], f2 = L.es_px(base, cid, t + pd.Timedelta(minutes=1))   # K2: the bar after it (fill)
            flags += [f1, f2]
        k0["es_flag"] += int(sum(1 for f in flags if not f))
        if not all(np.isfinite(v) for v in E.values()):
            k0["es_missing"].append(S.date())
        # ---- K1 (mark-free, buyer's returns)
        dSc = np.where(np.isfinite(d_Sc), d_Sc, d_So)
        rW = (m_No - m_Sc - dSc * (E["No"] - E["Sc"])) / m_Sc
        rG = (m_No - m_So - d_So * (E["Sc"] - E["So"]) - dSc * (E["No"] - E["Sc"])) / m_So
        rF = (m_Sc - m_So - d_So * (E["Sc"] - E["So"])) / m_So
        rPub = (m_Nc - m_Sc - dSc * (E["Nc"] - E["Sc"])) / m_Sc
        # ATM control (puts and calls in [0.97, 1.03] X, ADV >= 10), weekend object
        atm = as_dec[(as_dec["K"] >= 0.97 * X) & (as_dec["K"] <= 1.03 * X) & (as_dec["adv"] >= 10)]
        rA = []
        for cp in ("P", "C"):
            Ka = atm[atm["cp"] == cp]["K"].to_numpy()
            ma, iva, da = deltas(qSc, Ka, cp, F_Sc, ta_Sc)
            mn = np.array([mid(qNo, cp, K)[0] for K in Ka])
            rA += list((mn - ma - da * (E["No"] - E["Sc"])) / ma)
        # ---- book at fills (G0)
        bS = np.array([mid(qSo, "P", K)[1] for K in Ks]); aS = np.array([mid(qSo, "P", K)[2] for K in Ks])
        bN = np.array([mid(qNo, "P", K)[1] for K in Ks]); aN = np.array([mid(qNo, "P", K)[2] for K in Ks])
        ok_exit = np.isfinite(aN) & (aN > 0)
        k0["no_exit_ask"] += int((~ok_exit).sum())
        aN = np.where(ok_exit, aN, np.nan)
        midS = np.where(np.isfinite(m_So), m_So, 0.5 * (bS + aS))
        midN = np.where(np.isfinite(m_No), m_No, np.where(np.isfinite(bN) & (bN > 0), 0.5 * (bN + aN), aN / 2))
        sig_S = np.array([as_dec.loc[i, "sigma"] for i, _ in sold]); adv_S = np.array([as_dec.loc[i, "adv"] for i, _ in sold])
        sig_N = np.array([as_N.loc[i, "sigma"] if i in as_N.index else 0.05 for i, _ in sold])
        adv_N = np.array([as_N.loc[i, "adv"] if i in as_N.index else np.nan for i, _ in sold])
        gross_opt = float(np.nansum(100 * (midS - midN)))
        hs = float(np.nansum(100 * (aS - bS) / 2) + np.nansum(100 * (aN - bN) / 2))
        imp = float(np.nansum(sig_S * np.sqrt(1 / adv_S) * midS * 100) + np.nansum(sig_N * np.sqrt(1 / adv_N) * midN * 100))
        fees = 2 * L.OPT_FEE * len(Ks)
        cap_breach = int((adv_S < 10).sum() + (adv_N < 10).sum())
        n0 = int(round(2 * np.nansum(np.abs(d_So)))); n1 = int(round(2 * np.nansum(np.abs(dSc))))
        es_gross = -n0 * 50 * (E["Sc_f"] - E["So_f"]) - n1 * 50 * (E["No_f"] - E["Sc_f"])
        es_cost = (n0 + abs(n1 - n0) + n1) * L.ES_SIDE
        # G1 cap
        qty = int(math.ceil(len(Ks) / 4)) if len(Ks) else 0
        capc = puts[puts["adv"] >= 10 * max(qty, 1)]
        cap = {"gross": 0.0, "cost": 0.0, "K": np.nan}
        if qty and len(capc):
            iid = (capc["K"] - 0.80 * X).abs().idxmin()
            Kc = float(capc.loc[iid, "K"])
            m0, b0, a0 = mid(qSo, "P", Kc); m1, b1, a1 = mid(qNo, "P", Kc)
            if np.isfinite(a0) and a0 > 0:
                m0 = m0 if np.isfinite(m0) else a0 / 2
                m1 = m1 if np.isfinite(m1) else (a1 / 2 if np.isfinite(a1) else 0.0)
                b1 = b1 if np.isfinite(b1) else 0.0
                sN = as_N.loc[iid, "sigma"] if iid in as_N.index else 0.05
                aNv = as_N.loc[iid, "adv"] if iid in as_N.index else capc.loc[iid, "adv"]
                cap = {"K": Kc, "gross": qty * 100 * (m1 - m0),
                       "cost": qty * 100 * ((a0 - (b0 if np.isfinite(b0) else 0)) / 2 + (((a1 if np.isfinite(a1) else 0) - b1) / 2))
                       + qty * 100 * (capc.loc[iid, "sigma"] * math.sqrt(qty / capc.loc[iid, "adv"]) * m0
                                      + sN * math.sqrt(qty / aNv) * m1) + 2 * L.OPT_FEE * qty}
        rows.append({"S": S, "N": N, "T": Tp, "X": X, "n_band": len(band), "n_cand": len(cand), "n_sold": len(Ks),
                     "rW": np.nanmean(rW) if len(Ks) else np.nan, "rG": np.nanmean(rG) if len(Ks) else np.nan,
                     "rF": np.nanmean(rF) if len(Ks) else np.nan, "rPub": np.nanmean(rPub) if len(Ks) else np.nan,
                     "rATM": np.nanmean(rA) if len(rA) else np.nan,
                     "usdW": float(np.nansum(100 * (m_No - m_Sc - dSc * (E["No"] - E["Sc"])))),
                     "prem_So": float(np.nansum(100 * midS)), "gross_opt": gross_opt, "es_gross": es_gross,
                     "hs": hs, "imp": imp, "fees": fees, "es_cost": es_cost, "n_es0": n0, "n_es1": n1,
                     "cap_breach": cap_breach, "cap_K": cap["K"], "cap_gross": cap["gross"], "cap_cost": cap["cost"],
                     "cap_qty": qty, "F_So": F_So, "spx_move_wkd": spx_No / spx_Sc - 1, "cid": cid,
                     "tSo": tSo.strftime("%H:%M"), "tSc": tSc.strftime("%H:%M"), "tNo": tNo.strftime("%H:%M")})
    R = pd.DataFrame(rows).set_index("S")
    R["gross"] = R["gross_opt"] + R["es_gross"]
    R["cost"] = R["hs"] + R["imp"] + R["fees"] + R["es_cost"]
    for m in (0, 1, 2, 3):
        R[f"net{m}"] = R["gross"] - m * R["cost"]
        R[f"g1net{m}"] = R[f"net{m}"] + R["cap_gross"] - m * R["cap_cost"]
    R.to_pickle(Path("/tmp/claude-1000/-home-fredw-orca-workspaces-quant-vol-rsi-rsi-panel-1/"
                     "b659a933-6f84-451e-af05-0b33836f79f7/scratchpad/f3_000008_R.pkl"))
    m22 = R.index >= L.Y2022; mex = R.index != L.EX

    P("# F3-000008 R3 — K0..K7 from `Store.as_of` (rules db37f52 on card 1c1837a)\n")
    P(f"Store `{L.STORE_ROOT}`, snapshot `{L.SNAPSHOT[:12]}…`, every read as-of ≤ 2025-06-30 23:59:59 UTC; quotes from "
      f"`options_quotes_marks` (S_k open/close, N_k open/close samples), decisions from `options_daily` rows dated ≤ P_k, "
      f"SPX/ES 1-minute bars (start-labelled). No engine, no backtest. UNVALIDATED (CLAUDE.md rule 6). "
      + "; ".join(base.notes) + f". Cycles evaluated {len(R)}.\n")
    P("## K0 (data / integrity)\n")
    P("| line | value | STOP if | status |\n|---|---|---|---|")
    P(f"| K0-a quotes | cycles without S open/close or N open samples: {len(k0['no_quotes'])} {k0['no_quotes']} | any | {'ok' if not k0['no_quotes'] else 'STOP'} |")
    lt3 = float((R['n_sold'] < 3).mean())
    P(f"| K0-b set size | sold puts per cycle median {R['n_sold'].median():.0f} (min {R['n_sold'].min()}, max {R['n_sold'].max()}); share < 3: {lt3:.3f} | median < 5 or > 10 % | {'ok' if R['n_sold'].median() >= 5 and lt3 <= 0.10 else 'STOP'} |")
    ex = k0['no_exit_ask'] / max(k0['sold'], 1)
    P(f"| K0-c exit | sold puts without an N_k open ask > 0: {k0['no_exit_ask']} of {k0['sold']} ({ex:.4f}) | > 1 % | {'ok' if ex <= 0.01 else 'STOP'} |")
    P(f"| K0-d hedge bars | cycles with a missing ES price {len(k0['es_missing'])} {k0['es_missing']}; ES prices taken from a bar ≤ 5 min earlier: {k0['es_flag']}; inceptions where ES.c.0 had no bar (front tradable ES.F used): {len(L.HELD_FALLBACK)} | > 2 cycles | {'ok' if len(k0['es_missing']) <= 2 else 'STOP'} |")
    P(f"| K0-e causality | decision rows dated ≤ P_k and available ≤ S_k 00:00:01 UTC; quote samples available ≤ their use; reads ≤ cutoff | any | ok (asserted) |")
    ivb = k0['iv_bad'] / max(k0['iv_n'], 1)
    P(f"| K0-f IV | own IV not finite at S open / close: {k0['iv_bad']} of {k0['iv_n']} ({ivb:.4f}) | > 5 % | {'ok' if ivb <= 0.05 else 'STOP'} |")
    P(f"| info | band puts {k0['band_all']}, excluded by ADV < 10: {k0['band_adv_out']} ({k0['band_adv_out'] / max(k0['band_all'], 1):.3f}); candidates {k0['cand']}, sold (bid > 0 at S open) {k0['sold']}; sample minutes S open {R['tSo'].value_counts().to_dict()}, S close {R['tSc'].value_counts().to_dict()}, N open {R['tNo'].value_counts().to_dict()} | | |\n")

    def l3(x):
        return {"full": L.nw_t(x), "2022": L.nw_t(x[m22]), "ex": L.nw_t(x[mex])}

    def f3(d):
        return " | ".join(f"{d[k][0]:+.4f} ({d[k][1]:.2f}, n {d[k][2]})" for k in ("full", "2022", "ex"))
    P("## K1 — buyer's delta-hedged return of the sold puts, equal weight, in units of the starting mid; NW(2) mean (t)\n")
    P("| object | 2020–25 | 2022–25 | ex-2020-03 |\n|---|---|---|---|")
    res = {}
    for k, lab in (("rW", "(a) closed weekend S close → N open [line]"), ("rG", "(b) G0 hold S open → N open [line]"),
                   ("rF", "(c) Friday session S open → S close [placebo]"),
                   ("rPub", "published window S close → N close (reported)"),
                   ("rATM", "ATM control [0.97, 1.03] X puts+calls, weekend (reported)")):
        res[k] = l3(R[k]); P(f"| {lab} | {f3(res[k])} |")
    dd = R["rW"] - R["rF"]
    dres = l3(dd)
    P(f"| (a) − (c) per cycle [identification] | {f3(dres)} |")

    def neg(d):
        return d["full"][0] < 0 and d["full"][1] <= -2 and d["2022"][0] < 0 and d["2022"][1] <= -2 and d["ex"][0] < 0
    k1 = neg(res["rW"]) and neg(res["rG"]) and dres["full"][0] < 0
    P(f"\nK1: (a) {'pass' if neg(res['rW']) else 'FAIL'}; (b) {'pass' if neg(res['rG']) else 'FAIL'}; identification "
      f"(a) − (c) < 0 {'pass' if dres['full'][0] < 0 else 'FAIL'} → **K1 {'PASS' if k1 else 'KILL (no-mechanism)'}**.\n")
    P(f"Reported: share of cycles with (a) < 0: {(R['rW'] < 0).mean():.2f}; median (a) {R['rW'].median():+.4f}; "
      f"Σ USD weekend hedged buyer P&L (1 lot each, continuous hedge) {R['usdW'].sum():,.0f} (2022–25 {R.loc[m22, 'usdW'].sum():,.0f}); "
      f"2020-03-20 cycle (a) {R.loc[L.EX, 'rW']:+.4f}. Published effect (Terstegge Table I, post-2006): −0.0496 per weekend.\n")

    def book(prefix, tag):
        P(f"### {tag}\n")
        P("| line | value | rule | status |\n|---|---|---|---|")
        srs = {m: L.cycle_sr(R[f"{prefix}{m}"]) for m in (0, 1, 2, 3)}
        g22 = float(R.loc[m22, f"{prefix}0"].sum())
        k2 = srs[1] >= 0.5 and srs[2] >= 0.3 and srs[3] > 0 and g22 > 0
        P(f"| K2 D2 cycle SR 0×/1×/2×/3× | {srs[0]:.3f} / {srs[1]:.3f} / {srs[2]:.3f} / {srs[3]:.3f} | 1× ≥ 0.5, 2× ≥ 0.3, 3× > 0 | {'pass' if srs[1] >= 0.5 and srs[2] >= 0.3 and srs[3] > 0 else 'KILL'} |")
        P(f"| K2 F1-000003r 0× gross 2022–25 | {g22:,.0f} USD | > 0 | {'pass' if g22 > 0 else 'KILL'} |")
        t1 = L.nw_t(R[f"{prefix}1"])
        P(f"| K3 D6 NW t of 1× net cycle mean | {t1[1]:.2f} (mean {t1[0]:,.0f} USD) | ≥ 3.0 | {'pass' if t1[1] >= 3 else 'KILL'} |")
        tl = L.tail_lines(R[f"{prefix}1"].to_numpy())
        k4 = tl["minbtl"] <= L.SAMPLE_YEARS and tl["mintrl"] <= len(R)
        P(f"| K4 D7 MinBTL(N=4) / MinTRL | {tl['minbtl']:.2f} y / {tl['mintrl']:.1f} cycles | ≤ 5.45 y, ≤ {len(R)} | {'pass' if k4 else 'KILL'} |")
        k5dd = tl["dd10"] <= 0.15
        P(f"| K5 D9 DD10 / skew / ES97.5÷sd | {tl['dd10']:.3f} / {tl['skew']:.2f} / {tl['es975_sd']:.2f} | ≤ 0.15; skew ≥ −2 (else tail hedge) | {'pass' if k5dd and tl['skew'] >= -2 else ('KILL (DD)' if not k5dd else 'skew trigger')} |")
        x1 = R[f"{prefix}1"]
        yrs = x1.groupby(x1.index.year).sum()
        t5 = L.top5_share(x1.to_numpy()); s20 = float(x1.loc[L.EX] / x1.sum()) if x1.sum() > 0 else float("nan")
        k6 = (t5 <= 0.25) and int((yrs > 0).sum()) >= 4 and not (s20 > 0.25)
        P(f"| K6 D10 top-5 share / positive years / 2020-03 share | {t5:.3f} / {int((yrs > 0).sum())} of 6 / {s20:.3f} | ≤ 0.25, ≥ 4, ≤ 0.25 | {'pass' if k6 else 'KILL'} |")
        P(f"| K7 capacity | legs above floor(0.10·ADV): {int(R['cap_breach'].sum())}; option sides/yr {2 * R['n_sold'].sum() / L.SAMPLE_YEARS:.0f}; ES sides/yr {((R['n_es0'] + (R['n_es1'] - R['n_es0']).abs() + R['n_es1']).sum() / L.SAMPLE_YEARS):.0f} | 0 | {'pass' if R['cap_breach'].sum() == 0 else 'KILL'} |")
        P(f"\nNet 1× by year: " + ", ".join(f"{y} {v:,.0f}" for y, v in yrs.items()) + "\n")
        return {"k2": k2, "srs": srs, "t1": t1, "tl": tl, "k4": k4, "k6": k6, "t5": t5}
    P("## K2–K7 — the book at the card's fills (cbbo open samples, costs-1.3.0 formulas), per cycle USD\n")
    tot = {c: R[c].sum() for c in ("gross_opt", "es_gross", "gross", "hs", "imp", "fees", "es_cost", "cost", "net1")}
    P(f"Σ over {len(R)} cycles (USD): option gross (mid-to-mid) {tot['gross_opt']:,.0f}; ES hedge gross {tot['es_gross']:,.0f}; "
      f"**gross {tot['gross']:,.0f}**; costs: half spread {tot['hs']:,.0f}, sqrt impact {tot['imp']:,.0f}, fees {tot['fees']:,.0f}, "
      f"ES {tot['es_cost']:,.0f} → **cost {tot['cost']:,.0f}**; m₀ = gross / cost = {tot['gross'] / tot['cost']:.3f}; "
      f"net 1× {tot['net1']:,.0f}. Premium sold Σ {R['prem_So'].sum():,.0f}; half spread / premium {tot['hs'] / R['prem_So'].sum():.4f}; "
      f"option gross / premium {tot['gross_opt'] / R['prem_So'].sum():.4f}.\n")
    g0 = book("net", "G0 (CANDIDATE)")
    P(f"G1 cap: Σ cap gross {R['cap_gross'].sum():,.0f}, cap cost {R['cap_cost'].sum():,.0f}, median strike / X "
      f"{(R['cap_K'] / R['X']).median():.3f}, qty median {R['cap_qty'].median():.0f}.\n")
    worst = R["net1"].nsmallest(2).index
    eff = R.loc[worst, "cap_gross"].sum() - R.loc[worst, "cap_cost"].sum()
    loss = -R.loc[worst, "net1"].sum()
    P(f"G1 effect test (G0's two worst 1× cycles {[d.date() for d in worst]}): cap net {eff:,.0f} vs G0 loss {loss:,.0f} "
      f"({eff / loss if loss > 0 else float('nan'):.3f}) — line: > 0 and ≥ 0.25 → {'pass' if eff > 0 and loss > 0 and eff >= 0.25 * loss else 'FAIL'}.\n")
    g1 = book("g1net", "G1 (G0 + 0.80 X cap) — judged only if G0's sole failure is the K5 skew trigger")
    P("## Labelled diagnostics (not rules; R2 allows labelled extras)\n")
    xc = R.index != pd.Timestamp("2020-02-21")
    for k, lab in (("rW", "(a) closed weekend"), ("rG", "(b) G0 hold"), ("rF", "(c) Friday session")):
        m_, t_, n_ = L.nw_t(R.loc[xc, k])
        P(f"- {lab} on 2020–25 ex the 2020-02-21 → 02-24 crash weekend: {m_:+.4f} (t {t_:.2f}, n {n_}); 2020–21 only: "
          f"{L.nw_t(R.loc[R.index < L.Y2022, k])[0]:+.4f} (t {L.nw_t(R.loc[R.index < L.Y2022, k])[1]:.2f})")
    P(f"- cost per side in units of the premium sold: half spread {R['hs'].sum() / R['prem_So'].sum() / 2:.4f}, sqrt impact "
      f"{R['imp'].sum() / R['prem_So'].sum() / 2:.4f} (round trip incl. fees ≈ {(R['hs'].sum() + R['imp'].sum() + R['fees'].sum()) / R['prem_So'].sum():.4f})")
    P(f"- G0 cycle SR with the sqrt impact removed (half spread + fees + ES only): {L.cycle_sr(R['gross'] - R['hs'] - R['fees'] - R['es_cost']):.3f}\n")
    P("## Per cycle\n")
    cols = ["N", "T", "X", "n_band", "n_cand", "n_sold", "rW", "rG", "rF", "rPub", "rATM", "spx_move_wkd", "gross", "cost", "net1",
            "cap_gross"]
    T_ = R[cols].copy()
    T_["N"] = T_["N"].dt.date; T_["T"] = T_["T"].dt.date
    T_ = T_.reset_index(); T_["S"] = T_["S"].dt.date
    P("| " + " | ".join(T_.columns) + " |\n|" + "---|" * len(T_.columns))
    for _, r in T_.iterrows():
        P("| " + " | ".join(f"{v:.4f}" if isinstance(v, float) and abs(v) < 10 else (f"{v:,.0f}" if isinstance(v, float) else str(v)) for v in r.to_numpy()) + " |")
    P(f"\nPeak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.2f} GB.")


if __name__ == "__main__":
    main()
