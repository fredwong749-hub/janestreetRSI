"""F3-000012 R3 (task RSI-PANEL-004): HSST Table 6B put line on the owned VIX option chains.

Lead stand-in, NOT the engine, NOT a backtest, NOT a strategy, NOT a registered feature. Written AFTER the R1 card
(eb5d24c) and the Critic's R2 KILL rules (056d576); nothing in those commits is changed here.

Every read goes through ``src.data.store.Store.as_of`` on the main-checkout canonical store (snapshot 20163b17...), as-of
2025-06-30 23:59:59 UTC. Tables: options_eod (VIXO.VIX.* only, read one expiry series at a time), futures_daily
(VX.F.<expiry>), index_daily (VIX). Black-76 / NW helpers from rsi_panel1_lib. Output -> f3_000012_volvol_out.md.
"""
from __future__ import annotations

import math
import resource
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rsi_panel1_lib as L  # noqa: E402

Store = L.Store
STORE_ROOT = L.STORE_ROOT
SNAPSHOT = "20163b17e0035423256c282adf51e7f5882429c817f5760f480e396e0b36285c"
CUTOFF = L.CUTOFF
NY = L.NY
BAND = (0.80, 0.90)
POST = pd.Timestamp("2017-01-01")
FEE_PTS = 1.30 / 100.0                     # costs-1.3.0 SPXO fee stand-in, USD per contract per side / multiplier 100
VX_SIDE_USD = 1.5 * 0.05 * 1000 + (0.75 + 0.10 + 0.85)   # costs-1.3.0 VX rth_close half spread + fees = 76.70 USD
HEDGE_PTS_PER_DELTA = 100.0 / 1000.0 * VX_SIDE_USD / 100.0  # per put, per unit |d delta|, in VIX points
WINDOWS = {"W1 2016-03..2017-12": ("2016-03-01", "2017-12-31"), "W2 2019-01..2019-12": ("2019-01-01", "2019-12-31"),
           "W3 2023-01..2023-12": ("2023-01-01", "2023-12-31"), "W4 2010-07..2011-06": ("2010-07-01", "2011-06-30"),
           "spike 2018-02": ("2018-02-01", "2018-02-28"), "spike 2020-02..04": ("2020-02-01", "2020-04-30"),
           "2022": ("2022-01-01", "2022-12-31")}
OUT: list[str] = []


def p(s: str = "") -> None:
    print(s)
    OUT.append(s)


def chk(df: pd.DataFrame) -> pd.DataFrame:
    assert (pd.to_datetime(df["available_ts"], utc=True) <= CUTOFF).all(), "K0-c: row after the cutoff"
    return df


def main() -> None:
    t_start = time.time()
    st = Store(STORE_ROOT)
    assert SNAPSHOT in st.snapshots(), "snapshot not in registry"
    assert st.snapshots()[-1] == SNAPSHOT, f"newest snapshot is {st.snapshots()[-1][:12]}, expected {SNAPSHOT[:12]}"

    vix = chk(st.as_of(CUTOFF, "VIX", ["open", "close"], table="index_daily"))
    vix.index = pd.to_datetime(vix["event_time"], utc=True).dt.tz_localize(None).dt.normalize()
    sessions = vix.index.sort_values()

    ids = [i for i in st.instruments("options_eod") if i.startswith("VIXO.VIX.")]
    by_exp: dict[pd.Timestamp, list[str]] = {}
    for i in ids:
        by_exp.setdefault(pd.Timestamp(i.split(".")[2]), []).append(i)
    exps = sorted(e for e in by_exp if pd.Timestamp("2010-01-04") <= e <= pd.Timestamp("2023-12-29"))
    vx_ids = set(st.instruments("futures_daily"))

    rows = []
    for k in range(1, len(exps)):
        e_prev, ek = exps[k - 1], exps[k]
        rec = {"E": ek, "E_prev": e_prev, "marked_U": False, "marked_H": False, "t0": pd.NaT, "n_band": 0}
        ch = chk(st.as_of(CUTOFF, by_exp[ek], ["bid", "ask", "underlying_close", "strike", "cp_flag"], table="options_eod"))
        ch["d"] = pd.to_datetime(ch["event_time"], utc=True).dt.tz_localize(None).dt.normalize()
        cand = sessions[(sessions > e_prev)][:3]
        t0 = next((d for d in cand if (ch["d"] == d).any()), None)
        rec["late"] = None if t0 is None else int(np.searchsorted(cand, t0))
        if t0 is None:
            rows.append(rec); continue
        rec["t0"] = t0
        c0 = ch[ch["d"] == t0].copy()
        # K0-c: the entry snapshot is visible at t0 + 1 00:00:01 UTC; nothing later is used for selection / IV
        assert (pd.to_datetime(c0["available_ts"], utc=True) <= L.utc_day(t0)).all()
        q = c0[(c0["bid"] > 0) & (c0["ask"] > 0)].copy()
        q["mid"] = (q["bid"] + q["ask"]) / 2.0
        piv = q.pivot_table(index="strike", columns="cp_flag", values="mid", aggfunc="first")
        vix_t0 = float(c0["underlying_close"].median())
        rec["vix_t0"] = vix_t0
        if not {"C", "P"} <= set(piv.columns) or piv.dropna().empty:
            rows.append(rec); continue
        pc = piv.dropna()
        kp = float((pc["C"] - pc["P"]).abs().idxmin())
        F0 = kp + float(pc.loc[kp, "C"] - pc.loc[kp, "P"])
        rec["F0"] = F0
        puts = q[q["cp_flag"] == "P"].copy()
        puts["m"] = puts["strike"] / F0
        puts["m_spot"] = puts["strike"] / vix_t0
        band = puts[(puts["m"] >= BAND[0]) & (puts["m"] <= BAND[1])]
        bspot = puts[(puts["m_spot"] >= BAND[0]) & (puts["m_spot"] <= BAND[1])]
        rec["n_band"] = len(band); rec["n_band_spot"] = len(bspot)
        # settlement: VX.F.<E_k> final settle (the VRO); stand-in = VIX open on E_k
        vxid = f"VX.F.{ek.date()}"
        fut = None
        if vxid in vx_ids:
            fut = chk(st.as_of(CUTOFF, vxid, ["settle"], table="futures_daily"))
            fut.index = pd.to_datetime(fut["event_time"], utc=True).dt.tz_localize(None).dt.normalize()
            fut = fut[~fut.index.duplicated(keep="last")]["settle"].astype(float)
        vro = float(fut.get(ek, np.nan)) if fut is not None else np.nan
        vopen = float(vix["open"].get(ek, np.nan))
        rec["vro"] = vro; rec["vix_open_E"] = vopen
        rec["S"] = vro if np.isfinite(vro) else vopen
        rec["S_standin"] = not np.isfinite(vro)
        if fut is not None and np.isfinite(fut.get(t0, np.nan)):
            rec["vx_t0"] = float(fut[t0])
        tau0 = (L.ny(ek, 9, 30) - L.ny(t0, 16, 0)).total_seconds() / (365 * 86400)
        rec["dte"] = (ek - t0).days

        def leg(b: pd.DataFrame) -> dict | None:
            if b.empty or not np.isfinite(rec["S"]):
                return None
            K = b["strike"].to_numpy(float); P0 = b["mid"].to_numpy(float); h = ((b["ask"] - b["bid"]) / 2).to_numpy(float)
            pay = np.maximum(K - rec["S"], 0.0)
            gU = P0 - pay
            out = {"gU": gU, "P0": P0, "h": h, "K": K, "costU": h + FEE_PTS}
            sig = L.implied_vol(P0, F0, K, tau0, call=False)
            out["iv"] = sig
            # hedge: VX settles on every session d in [t0, E_k), plus S at E_k
            if fut is not None:
                # rebalance dates = the VX contract's own settle dates in [t0, E_k) (card: "each daily VX settle");
                # the index_daily VIX calendar carries rows on some 2022-23 exchange holidays, so it is not used here
                fs = fut.dropna()
                dd = fs.index[(fs.index >= t0) & (fs.index < ek)]
                Fd = fs.reindex(dd)
                gaps = np.diff(np.r_[dd.to_numpy(), np.datetime64(ek)]).astype("timedelta64[D]").astype(int) if len(dd) else np.array([99])
                if (len(dd) > 0 and dd[0] == t0 and gaps.max() <= 5 and np.isfinite(sig).all() and np.isfinite(vro)):
                    Fp = np.r_[Fd.to_numpy(float), vro]
                    hg = np.zeros(len(K)); hc = np.zeros(len(K)); prev = np.zeros(len(K))
                    for j, d in enumerate(dd):
                        tau = (L.ny(ek, 9, 30) - L.ny(d, 16, 0)).total_seconds() / (365 * 86400)
                        dl = np.asarray(L.b76_delta(Fp[j], K, tau, sig, call=False), float)
                        hg += dl * (Fp[j + 1] - Fp[j])
                        hc += np.abs(dl - prev) * HEDGE_PTS_PER_DELTA
                        prev = dl
                    out["gH"] = gU + hg; out["costH"] = h + FEE_PTS + hc; out["hc"] = hc
            return out

        lb = leg(band)
        if lb is not None:
            rec["marked_U"] = True
            rec["U_idx"] = float(np.mean(lb["gU"] / vix_t0)); rec["U_prem"] = float(np.mean(lb["gU"] / lb["P0"]))
            rec["U_idx_net"] = float(np.mean((lb["gU"] - lb["costU"]) / vix_t0))
            rec["U_prem_net"] = float(np.mean((lb["gU"] - lb["costU"]) / lb["P0"]))
            rec["cost_idx_U"] = float(np.mean(lb["costU"] / vix_t0))
            rec["h_pts"] = float(np.mean(lb["h"])); rec["h_pct"] = float(np.mean(lb["h"] / lb["P0"]))
            rec["P0"] = float(np.mean(lb["P0"])); rec["K_mean"] = float(np.mean(lb["K"])); rec["iv"] = float(np.nanmean(lb["iv"]))
            rec["itm"] = float(np.mean(lb["K"] > rec["S"]))
            if "gH" in lb:
                rec["marked_H"] = True
                rec["H_idx"] = float(np.mean(lb["gH"] / vix_t0)); rec["H_prem"] = float(np.mean(lb["gH"] / lb["P0"]))
                rec["H_idx_net"] = float(np.mean((lb["gH"] - lb["costH"]) / vix_t0))
                rec["H_prem_net"] = float(np.mean((lb["gH"] - lb["costH"]) / lb["P0"]))
                rec["cost_idx_H"] = float(np.mean(lb["costH"] / vix_t0)); rec["hc_pts"] = float(np.mean(lb["hc"]))
        ls = leg(bspot)
        if ls is not None:
            rec["Us_idx"] = float(np.mean(ls["gU"] / vix_t0))
            if "gH" in ls:
                rec["Hs_idx"] = float(np.mean(ls["gH"] / vix_t0))
        rows.append(rec)

    df = pd.DataFrame(rows)
    df.to_csv(HERE / "f3_000012_volvol_cycles.csv", index=False)
    report(df)
    wall = time.time() - t_start
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024
    p(f"\nWall time {wall:.1f} s; peak RSS {rss:.2f} GB (< 8 GB budget).")
    (HERE / "f3_000012_volvol_out.md").write_text("\n".join(OUT) + "\n")


def nwline(x: pd.Series) -> str:
    m, t, n = L.nw_t(x.to_numpy(float))
    pos = float((x > 0).mean()) if n else float("nan")
    return f"{m:+.4f} | {t:+.2f} | {n} | {pos:.2f}"


def report(df: pd.DataFrame) -> None:
    p("# F3-000012 R3 output — HSST Table 6B put line on owned VIX-root chains (Store.as_of, snapshot 20163b17e003)")
    p("")
    p("UNVALIDATED (CLAUDE.md rule 6). Seller sign. r_idx = seller gain / VIX_t0 (HSST % of index); r_prem = / put mid.")
    p("NW 2 lags on the monthly series. Line H = VX-delta-hedged at daily settles (Black-76, entry IV fixed).")
    p("")
    n = len(df)
    df["t0"] = pd.to_datetime(df["t0"])
    whole_U = df
    whole_H = df[df["E_prev"] >= pd.Timestamp("2013-05-20")]
    p("## K0")
    p("")
    p(f"Cycles (monthly expiries 2010-02..2023-12): {n}; entry session found within 3 sessions: {df['t0'].notna().sum()} "
      f"(late by 1/2 sessions: {(df['late'] == 1).sum()}/{(df['late'] == 2).sum()}).")
    for name, sub in [("U whole 2010-23", whole_U), ("U POST", df[df["t0"] >= POST]),
                      ("H whole 2013-05+", whole_H), ("H POST", whole_H[whole_H["t0"] >= POST])]:
        mk = "marked_U" if name.startswith("U") else "marked_H"
        cov_q = float((sub["n_band"] > 0).mean())
        p(f"- K0-a {name}: cycles {len(sub)}, with >= 1 quoted band put {cov_q:.3f}, marked {int(sub[mk].sum())} "
          f"({float(sub[mk].mean()):.3f}) -> {'ok' if cov_q >= 0.8 else 'BLOCKED'}; K0-e {'ok' if sub[mk].sum() >= 36 else 'BLOCKED'}")
    p(f"- band size (puts per marked cycle): mean {df.loc[df['n_band'] > 0, 'n_band'].mean():.2f}, "
      f"median {df.loc[df['n_band'] > 0, 'n_band'].median():.0f}, max {df['n_band'].max()}")
    r = df[np.isfinite(df.get("vro", np.nan)) & np.isfinite(df["vix_open_E"])]
    gap = (r["vix_open_E"] - r["vro"]).abs()
    p(f"- K0-b settlement stand-in: |VIX open on E - VRO| over {len(r)} cycles: median {gap.median():.3f}, mean "
      f"{gap.mean():.3f}, p90 {gap.quantile(0.9):.3f} -> {'U whole sample kept' if gap.median() <= 0.5 else 'U CUT to 2013-05+'}; "
      f"stand-in-settled cycles {int(df['S_standin'].fillna(False).sum())}")
    r2 = df.dropna(subset=["F0", "vx_t0"])
    fg = (r2["F0"] - r2["vx_t0"]).abs()
    p(f"- K0-d forward: |F_parity,t0 - VX settle_t0| over {len(r2)} cycles: median {fg.median():.3f}, p90 {fg.quantile(0.9):.3f}, "
      f"mean signed {float((r2['F0'] - r2['vx_t0']).mean()):+.3f} -> {'ok' if fg.median() <= 0.25 else 'STOP'}")
    p("- K0-c causality: every read asserted available_ts <= 2025-06-30 23:59:59 UTC; entry rows asserted visible at t0+1 00:00:01 UTC")
    p("")
    p("## Descriptives (marked U cycles)")
    p("")
    mU = df[df["marked_U"]]
    p(f"VIX_t0 mean {mU['vix_t0'].mean():.2f}; F_parity mean {mU['F0'].mean():.2f}; band put mid mean {mU['P0'].mean():.3f} pts; "
      f"strike mean {mU['K_mean'].mean():.2f}; put IV mean {mU['iv'].mean():.3f}; DTE median {mU['dte'].median():.0f}; "
      f"share of band puts finishing ITM {mU['itm'].mean():.3f}; quoted half spread {mU['h_pts'].mean():.3f} pts = "
      f"{mU['h_pct'].mean():.3f} of mid; hedge cost (H) {df['hc_pts'].mean():.4f} pts per put per cycle")
    p("")
    p("## K1 (gross) / K2 (net, 1x cost) — mean | NW t | n | share > 0")
    p("")
    p("| line | sample | r_idx gross | r_idx net | r_prem gross | r_prem net |")
    p("|---|---|---|---|---|---|")
    res = {}
    for line, base in [("U", whole_U), ("H", whole_H)]:
        mk = f"marked_{line}"
        for sname, sub in [("whole", base), ("POST 2017-23", base[base["t0"] >= POST]),
                           ("2010-16" if line == "U" else "2013-16", base[base["t0"] < POST])]:
            s = sub[sub[mk]]
            res[(line, sname)] = s
            p(f"| {line} | {sname} | {nwline(s[f'{line}_idx'])} | {nwline(s[f'{line}_idx_net'])} | "
              f"{nwline(s[f'{line}_prem'])} | {nwline(s[f'{line}_prem_net'])} |")
    p("")
    p("HSST reference (buyer, 2006-16): -0.0244 of the index (t -3.24), -0.673 of the price (t -3.07) -> seller +0.0244 / +0.673.")
    p("")
    for line in ["U", "H"]:
        verdicts = []
        for lab, col in [("K1", f"{line}_idx"), ("K2", f"{line}_idx_net")]:
            ok = True
            for sname in ["whole", "POST 2017-23"]:
                m, t, _ = L.nw_t(res[(line, sname)][col].to_numpy(float))
                ok &= (m > 0) and (t >= 2)
            verdicts.append(f"{lab} {'PASS' if ok else 'FAIL'}")
        s = res[(line, "whole")]
        g, c = s[f"{line}_idx"].sum(), s[f"cost_idx_{line}"].sum()
        net2 = s[f"{line}_idx"] - 2 * s[f"cost_idx_{line}"]; net3 = s[f"{line}_idx"] - 3 * s[f"cost_idx_{line}"]
        p(f"- line {line}: {', '.join(verdicts)}; m0 = sum gross / sum cost = {g / c:.2f}; net 2x {nwline(net2)}; net 3x {nwline(net3)}")
    p("")
    p("## Secondary (no verdict): band on m_spot = K / VIX_t0 in [0.80, 0.90], gross r_idx")
    p("")
    for line, base in [("U", whole_U), ("H", whole_H)]:
        col = f"{line}s_idx"
        if col in base:
            for sname, sub in [("whole", base), ("POST", base[base["t0"] >= POST])]:
                p(f"- {line} {sname}: {nwline(sub[col].dropna())}")
    p("")
    p("## K3 D9 (10 % vol, net r_idx, additive equity) / K4 D10 / K5 D6 — computed for both lines, binding only on alive lines")
    p("")
    for line in ["U", "H"]:
        s = res[(line, "whole")].sort_values("t0")
        x = s[f"{line}_idx_net"].to_numpy(float)
        k = 0.10 / (x.std(ddof=1) * math.sqrt(12))
        eq = np.r_[0, np.cumsum(x * k)]
        dd = np.maximum.accumulate(eq) - eq
        i = int(np.argmax(dd)); j = int(np.argmax(eq[: i + 1]))
        ts = s["t0"].tolist()
        p(f"- {line}: DD10 {dd.max() * 100:.1f} % (peak {ts[j - 1].date() if j > 0 else 'start'} -> trough {ts[i - 1].date() if i > 0 else 'start'}); "
          f"top-5 share {L.top5_share(x):.3f}; SR {L.cycle_sr(x):+.2f}; NW t {L.nw_t(x)[1]:+.2f}")
        yrs = s.groupby(s["t0"].dt.year)[f"{line}_idx_net"].sum()
        p(f"  years positive {int((yrs > 0).sum())}/{len(yrs)}: " + ", ".join(f"{y} {v * 100:+.1f}" for y, v in yrs.items()))
        for w, (a, b) in WINDOWS.items():
            ws = s[(s["t0"] >= pd.Timestamp(a)) & (s["t0"] <= pd.Timestamp(b))]
            if len(ws):
                wx = ws[f"{line}_idx_net"].to_numpy(float) * k
                weq = np.r_[0, np.cumsum(wx)]
                p(f"  {w}: n {len(ws)}, scaled sum {wx.sum() * 100:+.1f} %, window DD {np.max(np.maximum.accumulate(weq) - weq) * 100:.1f} %")
        worst = s.nsmallest(5, f"{line}_idx_net")
        p("  worst cycles (net r_idx): " + ", ".join(f"{d.date()} {v:+.3f}" for d, v in zip(worst["E"], worst[f"{line}_idx_net"])))
    p("")
    p("## Mechanism sanity (no verdict): gross r_idx by VX term-structure state at t0 (contango = F_parity > VIX_t0)")
    p("")
    for line, base in [("U", whole_U), ("H", whole_H)]:
        s = base[base[f"marked_{line}"]]
        con = s["F0"] > s["vix_t0"]
        a = s.loc[con, f"{line}_idx"]; b = s.loc[~con, f"{line}_idx"]
        p(f"- {line}: contango {nwline(a)}; backwardation {nwline(b)}; difference of means {a.mean() - b.mean():+.4f}")
    s = whole_H[whole_H["marked_H"]]
    cu = np.corrcoef(s["U_idx"], s["vro"] - s["F0"])[0, 1]; chh = np.corrcoef(s["H_idx"], s["vro"] - s["F0"])[0, 1]
    p(f"- hedge sign check: corr(g_U, S - F0) {cu:+.3f}, corr(g_H, S - F0) {chh:+.3f} -> {'ok' if abs(chh) < abs(cu) else 'FAIL'}")


if __name__ == "__main__":
    main()
