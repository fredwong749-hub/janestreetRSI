"""RSI-PANEL-002 debate 11 (F3-000010, scheduled-release variance premium), R3: the Critic's K0-K5 (rules a9d8d7a on card
eaeef2c) from ``Store.as_of`` only, plus the pre-committed SPXW evidence line R2 (d) on `options_eod`. Not the engine,
not a backtest: `options_daily` close prints of the front SPX-root monthly, SPX RTH closes for the hedge, `macro_events`
for the calendar; costs-1.3.0 SPXO daily-row proxy formulas. UNVALIDATED (CLAUDE.md rule 6).
Run: ``uv run python docs/knowledge/F3/scripts/f3_000010_event.py > docs/knowledge/F3/scripts/f3_000010_event_out.md``.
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
import rsi_panel2_lib as M  # noqa: E402

START, END = pd.Timestamp("2020-01-02"), pd.Timestamp("2025-06-30")
Y2022 = pd.Timestamp("2022-01-03")
P = print


def windows(spx: pd.Series, rel: pd.DataFrame, lo, hi):
    sess = spx.index
    allrel = set(rel["D"])
    ev = rel[((rel["type"] == "FOMC") & rel["scheduled"]) | (rel["type"] == "CPI")]
    evd = ev.groupby("D")["type"].apply(lambda s: "+".join(sorted(set(s))))
    out, dropped = [], []
    for D, typ in evd.items():
        if not (lo <= D <= hi):
            continue
        if D not in sess:
            dropped.append((D, typ, "not a session")); continue
        i = sess.get_loc(D); Pd = sess[i - 1]
        if (D - Pd).days != 1:
            dropped.append((D, typ, f"P = {Pd.date()} ({(D - Pd).days} days)")); continue
        avail = ev[ev["D"] == D]["available_ts"].max()
        assert avail <= M.L.ny(Pd, 16, 0), "K0-c: release not visible at P 16:00"
        out.append((Pd, D, typ))
    ctrl = []
    for i in range(1, len(sess)):
        D, Pd = sess[i], sess[i - 1]
        if lo <= D <= hi and (D - Pd).days == 1 and D not in allrel:
            ctrl.append((Pd, D, ""))
    return out, ctrl, dropped


def part_a(st) -> pd.DataFrame:
    spx = M.spx_closes(st, "2019-11-01")
    rel = M.releases(st)
    ev, ctrl, dropped = windows(spx, rel, START, END)
    exps: dict[pd.Timestamp, list[str]] = {}
    for i in st.instruments("options_daily"):
        p = i.split(".")
        if p[1] == "SPX":
            exps.setdefault(pd.Timestamp(p[2]), []).append(i)
    exp_sorted = sorted(exps)
    W = pd.DataFrame(ev + ctrl, columns=["P", "D", "type"])
    W["event"] = W["type"] != ""
    W["T"] = [next(e for e in exp_sorted if (e - D).days >= 7) for D in W["D"]]
    rows = []
    k0 = {"no_strike": 0, "iv_bad": 0, "unmarked": 0}
    for T, grp in W.groupby("T"):
        df = st.as_of(M.CUTOFF, exps[T], ["close", "volume", "cp_flag", "strike"], table="options_daily")
        ev_t = pd.to_datetime(df["event_time"], utc=True)
        assert (ev_t <= M.CUTOFF).all() and (pd.to_datetime(df["available_ts"], utc=True) <= M.CUTOFF).all()
        d = pd.DataFrame({"date": ev_t.dt.tz_localize(None).dt.normalize().to_numpy(), "K": df["strike"].astype(float).to_numpy(),
                          "cp": df["cp_flag"].astype(str).to_numpy(), "close": df["close"].astype(float).to_numpy(),
                          "vol": df["volume"].astype(float).to_numpy()}).sort_values("date")
        for _, w in grp.iterrows():
            Pd, D = w["P"], w["D"]
            XP, XD = float(spx[Pd]), float(spx[D])
            pr = d[(d["date"] == Pd) & (d["close"] > 0)]
            c = pr[pr["cp"] == "C"].groupby("K")["close"].last(); p = pr[pr["cp"] == "P"].groupby("K")["close"].last()
            ks = [k for k in sorted(set(c.index) & set(p.index)) if abs(k / XP - 1) <= 0.02]
            if not ks:
                k0["no_strike"] += 1; rows.append({**w, "marked": False}); continue
            k0_ = min(ks, key=lambda k: abs(k - XP)); F = k0_ + c[k0_] - p[k0_]
            K = min(ks, key=lambda k: abs(k - F)); F = K + c[K] - p[K]
            tauP = M.tau_days(Pd + pd.Timedelta(hours=16), T + pd.Timedelta(hours=9, minutes=30))
            sc, sp = M.iv(c[K], F, K, tauP, True), M.iv(p[K], F, K, tauP, False)
            if not (np.isfinite(sc) and np.isfinite(sp)):
                k0["iv_bad"] += 1; rows.append({**w, "marked": False, "iv_bad": True}); continue
            dr = d[(d["date"] == D) & (d["K"] == K) & (d["close"] > 0)]
            cD = dr[dr["cp"] == "C"]["close"]; pD = dr[dr["cp"] == "P"]["close"]
            if cD.empty or pD.empty:
                k0["unmarked"] += 1; rows.append({**w, "marked": False}); continue
            cD, pD = float(cD.iloc[-1]), float(pD.iloc[-1])
            prem = c[K] + p[K]
            dlt = M.straddle_delta(F, K, tauP, sc, sp)
            g = prem - (cD + pD) + dlt * (XD - XP)
            FD = K + cD - pD
            tauD = M.tau_days(D + pd.Timedelta(hours=16), T + pd.Timedelta(hours=9, minutes=30))
            sD = np.nanmean([M.iv(cD, FD, K, tauD, True), M.iv(pD, FD, K, tauD, False)])
            sP = 0.5 * (sc + sp)
            crush = M.straddle_vega(F, K, tauP, sP) * (sP - sD) if np.isfinite(sD) else np.nan
            hs = imp = 0.0
            for cp, pxP, pxD in (("C", c[K], cD), ("P", p[K], pD)):
                h = d[(d["cp"] == cp) & (d["K"] == K) & (d["date"] <= Pd)]
                adv, sig = M.hist_adv_sigma(h["close"].to_numpy(), h["vol"].to_numpy())
                hs += M.proxy_half_spread(pxP) + M.proxy_half_spread(pxD)
                imp += M.sqrt_impact(pxP, sig, adv) + M.sqrt_impact(pxD, sig, adv)
            fees = 4 * M.OPT_FEE / 100.0
            es = 2 * abs(dlt) * 100 / 50 * M.ES_SIDE / 100.0
            rows.append({**w, "marked": True, "K": K, "F": F, "XP": XP, "XD": XD, "prem": prem, "delta": dlt, "g": g,
                         "r": g / prem, "sP": sP, "sD": sD, "crush": crush, "hs": hs, "imp": imp, "fees": fees, "es": es,
                         "cost": hs + imp + fees + es, "dte": (T - D).days})
    R = pd.DataFrame(rows).sort_values("D").reset_index(drop=True)
    R.attrs.update(k0=k0, dropped=dropped, n_ev_shape=len(ev), n_ctrl_shape=len(ctrl),
                   n_ev_all=int(((((rel["type"] == "FOMC") & rel["scheduled"]) | (rel["type"] == "CPI"))
                                 & (rel["D"] >= START) & (rel["D"] <= END)).sum()))
    return R


def report_a(R: pd.DataFrame) -> dict:
    k0 = R.attrs["k0"]
    m = R[R["marked"]].copy()
    ev, ct = m[m["event"]], m[~m["event"]]
    cov_e = len(ev) / R.attrs["n_ev_shape"]; cov_c = len(ct) / R.attrs["n_ctrl_shape"]
    ivbad = k0["iv_bad"] / max(1, len(m) + k0["iv_bad"])
    P("## Part A — K0 (front SPX-root monthly, `options_daily` close prints)\n")
    P("| line | value | status |\n|---|---|---|")
    P(f"| events in window (FOMC scheduled + CPI, distinct days) | {R.attrs['n_ev_all']} rows; in shape (D = P + 1 day) {R.attrs['n_ev_shape']}; dropped {len(R.attrs['dropped'])} | |")
    P(f"| K0-a event coverage | {len(ev)} / {R.attrs['n_ev_shape']} = {cov_e:.3f} | {'ok' if cov_e >= 0.8 else 'STOP'} |")
    P(f"| K0-b control coverage | {len(ct)} / {R.attrs['n_ctrl_shape']} = {cov_c:.3f} | {'ok' if cov_c >= 0.8 and len(ct) >= 500 else 'STOP'} |")
    P("| K0-c causality | asserted (rows ≤ cutoff; releases visible at P 16:00 ET; P/D rows only) | ok |")
    P(f"| K0-d IV | {k0['iv_bad']} not finite ({ivbad:.3%}) | {'ok' if ivbad <= 0.05 else 'STOP'} |")
    P(f"\nUnmarked: no strike within ±2 % {k0['no_strike']}, no D print on a leg {k0['unmarked']}. Dropped events: "
      + "; ".join(f"{d.date()} {t} ({why})" for d, t, why in R.attrs["dropped"]) + "\n")
    out = {"k0_ok": cov_e >= 0.8 and cov_c >= 0.8 and len(ct) >= 500 and ivbad <= 0.05}
    P("## K1 / K2 — event − control (OLS on a constant and an event dummy, NW 2 lags, windows in date order)\n")
    P("| sample | n ev / ctrl | r: event mean | r: control mean | **r: event − control (t)** | g pts: event − control (t) | c₁ pts (1× round trip, event mean) | 2·c₁ | K2 |")
    P("|---|---|---|---|---|---|---|---|---|")
    for name, s in (("2020–25", m), ("2022–25", m[m["D"] >= Y2022])):
        e = s[s["event"]]
        br, tr, ar = M.hac_dummy(s["r"].to_numpy(), s["event"].to_numpy())
        bg, tg, _ = M.hac_dummy(s["g"].to_numpy(), s["event"].to_numpy())
        c1 = float(e["cost"].mean())
        out[name] = dict(br=br, tr=tr, bg=bg, tg=tg, c1=c1)
        P(f"| {name} | {len(e)} / {len(s) - len(e)} | {e['r'].mean():+.4f} | {ar:+.4f} | **{br:+.4f} ({tr:.2f})** | {bg:+.3f} ({tg:.2f}) | {c1:.3f} | {2 * c1:.3f} | {'pass' if bg >= 2 * c1 else 'KILL'} |")
    P("\nBy release type (2020–25, vs the same controls):\n")
    P("| type | n | r event mean | r: event − control (t) | g pts: event − control (t) | event-only mean r NW t | crush leg pts (mean) | gamma+rest pts (mean) |")
    P("|---|---|---|---|---|---|---|---|")
    for typ in ("FOMC", "CPI", "all"):
        s = m[(~m["event"]) | (m["type"].str.contains(typ) if typ != "all" else m["event"])]
        e = s[s["event"]]
        br, tr, _ = M.hac_dummy(s["r"].to_numpy(), s["event"].to_numpy())
        bg, tg, _ = M.hac_dummy(s["g"].to_numpy(), s["event"].to_numpy())
        _, te, _ = L.nw_t(e["r"].to_numpy())
        P(f"| {typ} | {len(e)} | {e['r'].mean():+.4f} | {br:+.4f} ({tr:.2f}) | {bg:+.3f} ({tg:.2f}) | {te:.2f} | {e['crush'].mean():+.3f} | {(e['g'] - e['crush']).mean():+.3f} |")
    P(f"\nControls: crush leg mean {ct['crush'].mean():+.3f} pts, gamma+rest {(ct['g'] - ct['crush']).mean():+.3f} pts; "
      f"premium (event mean) {ev['prem'].mean():.2f} pts, DTE median {ev['dte'].median():.0f}; "
      f"event c₁ split: half spread {ev['hs'].mean():.3f}, impact {ev['imp'].mean():.3f}, fees {ev['fees'].mean():.3f}, ES {ev['es'].mean():.3f} pts.\n")
    # event-only book
    ev = ev.copy()
    yrs = (END - START).days / 365.25
    epy = len(ev) / yrs
    P("## K3–K5 — event-only book (1 straddle, sell P close print, buy D close print, SPX-close hedge), USD per event\n")
    lines = {}
    for mlt in (0, 1, 2, 3):
        ev[f"net{mlt}"] = 100 * (ev["g"] - mlt * ev["cost"])
        x = ev[f"net{mlt}"].to_numpy()
        lines[mlt] = x.mean() / x.std(ddof=1) * math.sqrt(epy)
    gross, cost = 100 * ev["g"].sum(), 100 * ev["cost"].sum()
    _, t1, _ = L.nw_t(ev["net1"].to_numpy())
    top5 = L.top5_share(ev["net1"].to_numpy())
    byyr = ev.groupby(ev["D"].dt.year)["net1"].sum()
    P(f"Σ gross {gross:,.0f} USD, Σ cost {cost:,.0f} USD, m₀ {gross / cost:.3f}; events/yr {epy:.1f}.\n")
    P("| rule | value | line | status |\n|---|---|---|---|")
    k3 = lines[1] >= 0.5 and lines[2] >= 0.3 and lines[3] > 0
    P(f"| K3 D2 SR 0×/1×/2×/3× | {lines[0]:.3f} / {lines[1]:.3f} / {lines[2]:.3f} / {lines[3]:.3f} | 0.5 / 0.3 / > 0 | {'pass' if k3 else 'KILL'} |")
    P(f"| K4 D6 NW t (net 1×) | {t1:.2f} | ≥ 3.0 | {'pass' if t1 >= 3 else 'KILL'} |")
    npos = int((byyr > 0).sum())
    k5 = (np.isfinite(top5) and top5 <= 0.25) and npos >= 4 and lines[1] >= 0.8
    P(f"| K5 D10 top-5 share / years + / SR 1× | {top5:.2f} / {npos} of {len(byyr)} / {lines[1]:.3f} | ≤ 0.25 / ≥ 4 / ≥ 0.8 | {'pass' if k5 else 'KILL'} |")
    P("\nNet 1× by year (USD): " + ", ".join(f"{y} {v:+,.0f}" for y, v in byyr.items()))
    worst = ev.nsmallest(5, "net1")[["D", "type", "net1", "r"]]
    best = ev.nlargest(5, "net1")[["D", "type", "net1", "r"]]
    P("\nWorst 5: " + "; ".join(f"{r.D.date()} {r.type} {r.net1:+,.0f} (r {r.r:+.3f})" for r in worst.itertuples()))
    P("\nBest 5: " + "; ".join(f"{r.D.date()} {r.type} {r.net1:+,.0f} (r {r.r:+.3f})" for r in best.itertuples()) + "\n")
    out.update(k3=k3, t1=t1, k5=k5, sr=lines, m0=gross / cost)
    return out


# --------------------------------------------------------------------------------------- SPXW evidence line (R2 d)
def spxw_pairs(st):
    spx = M.spx_closes(st, "2022-06-01")
    rel = M.releases(st)
    eod = M.load_eod(st, "SPXW", "2022-07-01", "2022-12-30")
    sess = pd.DatetimeIndex(sorted(set(eod["date"])))
    exps = set(eod["exp"])
    rel_w = rel[(rel["D"] >= sess[0]) & (rel["D"] <= sess[-1])]
    reltypes = rel_w[(rel_w["type"] != "FOMC") | rel_w["scheduled"]].groupby("D")["type"].apply(lambda s: "+".join(sorted(set(s))))
    allrel = set(rel_w["D"])
    pairs = []
    for i in range(2, len(sess)):
        D, Pd, Q = sess[i], sess[i - 1], sess[i - 2]
        if (D - Pd).days != 1 or D not in exps or Pd not in exps:
            continue
        if D in reltypes.index:
            typ = reltypes[D]
        elif D in allrel:
            continue
        else:
            typ = ""
        pairs.append((Q, Pd, D, typ, Pd in allrel))
    return spx, rel_w, eod, sess, pairs


def part_spxw(st) -> None:
    spx, rel_w, eod, sess, pairs = spxw_pairs(st)
    byday = {d: g for d, g in eod.groupby("date")}
    hist = eod.sort_values("date")
    rows, skipped = [], []
    for Q, Pd, D, typ, adj in pairs:
        XQ, XP, XD = float(spx[Q]), float(spx[Pd]), float(spx[D])
        q = M.atm_quad(byday[Q], Pd, D, XQ)
        if q is None:
            skipped.append((D, typ)); continue
        K, legs, F1, F2 = q
        t0 = Q + pd.Timedelta(hours=16)
        tau1 = M.tau_days(t0, Pd + pd.Timedelta(hours=16)); tau2 = M.tau_days(t0, D + pd.Timedelta(hours=16))
        s = {k: M.iv(v[0], F1 if k[0] == Pd else F2, K, tau1 if k[0] == Pd else tau2, k[1] == "C") for k, v in legs.items()}
        if not all(np.isfinite(list(s.values()))):
            skipped.append((D, typ + " iv")); continue
        prem1 = legs[(Pd, "C")][0] + legs[(Pd, "P")][0]; prem2 = legs[(D, "C")][0] + legs[(D, "P")][0]
        d1 = M.straddle_delta(F1, K, tau1, s[(Pd, "C")], s[(Pd, "P")])
        d2 = M.straddle_delta(F2, K, tau2, s[(D, "C")], s[(D, "P")])
        d2b = M.straddle_delta(XP, K, M.tau_days(Pd + pd.Timedelta(hours=16), D + pd.Timedelta(hours=16)),
                               s[(D, "C")], s[(D, "P")])
        pay1, pay2 = abs(XP - K), abs(XD - K)
        h_q = (d2 - d1) * (XP - F2); h_p = d2b * (XD - XP)
        g_cal = (prem2 - pay2) - (prem1 - pay1) + h_q + h_p
        g_unc = (prem2 - pay2) + d2 * (XP - F2) + h_p
        hs = imp = qhs = 0.0
        for k, (mid, bid, ask, iid) in legs.items():
            h = hist[(hist["id"] == iid) & (hist["date"] <= Q)]
            adv, sig = M.hist_adv_sigma(h["close"].fillna(0).to_numpy(), h["volume"].to_numpy())
            hs += M.proxy_half_spread(mid); imp += M.sqrt_impact(mid, sig, adv); qhs += 0.5 * (ask - bid)
        fees = 4 * M.OPT_FEE / 100
        es = (abs(d2 - d1) + abs(d2b - (d2 - d1)) + abs(d2b)) * 2 * M.ES_SIDE / 100
        hs2 = sum(M.proxy_half_spread(legs[(D, c)][0]) for c in "CP")
        qhs2 = sum(0.5 * (legs[(D, c)][2] - legs[(D, c)][1]) for c in "CP")
        rows.append(dict(Q=Q, P=Pd, D=D, type=typ, event=typ != "", adj=adj, K=K, prem1=prem1, prem2=prem2,
                         iv1=0.5 * (s[(Pd, "C")] + s[(Pd, "P")]), iv2=0.5 * (s[(D, "C")] + s[(D, "P")]),
                         g_cal=g_cal, r_cal=g_cal / prem2, g_unc=g_unc, r_unc=g_unc / prem2,
                         cost_cal=hs + imp + fees + es, hs=hs, imp=imp, qhs=qhs, es=es, hs2=hs2, qhs2=qhs2))
    S = pd.DataFrame(rows).sort_values("D").reset_index(drop=True)
    ev = S[S["event"]]
    P("## SPXW evidence line (R2 d) — `options_eod` SPXW 2022-07..12, EOD mids, Q-entry calendar E₂(D) − E₁(P)\n")
    P(f"Pairs with consecutive daily expiries (D = P + 1 day): {len(pairs)}; marked {len(S)} "
      f"(events {len(ev)}: " + ", ".join(f"{r.D.date()} {r.type}" for r in ev.itertuples()) + f"); skipped {skipped}.\n")
    P("| line | sample | n ev / placebo | event mean | placebo mean | event − placebo (NW t) |")
    P("|---|---|---|---|---|---|")
    for lab, sel in (("all releases", S), ("FOMC + CPI only", S[(~S["event"]) | S["type"].str.contains("FOMC|CPI")]),
                     ("all, adjacent-release pairs dropped", S[~S["adj"]])):
        for col in ("r_cal", "g_cal", "r_unc", "g_unc"):
            b, t, a = M.hac_dummy(sel[col].to_numpy(), sel["event"].to_numpy())
            e = sel[sel["event"]]
            P(f"| {col} | {lab} | {len(e)} / {len(sel) - len(e)} | {e[col].mean():+.4f} | {a:+.4f} | {b:+.4f} ({t:.2f}) |")
    P(f"\nCost per calendar (4 legs, one side, held to cash settlement), event mean: costs-1.3.0 proxy {ev['cost_cal'].mean():.3f} pts "
      f"(half spread {ev['hs'].mean():.3f}, impact {ev['imp'].mean():.3f}, fees 0.052, ES {ev['es'].mean():.3f}); "
      f"QUOTED half spread (ask − bid)/2 × 4 legs {ev['qhs'].mean():.3f} pts. Uncut short E₂ straddle: proxy half spread "
      f"{ev['hs2'].mean():.3f}, quoted {ev['qhs2'].mean():.3f} pts; E₂ premium mean {ev['prem2'].mean():.2f} pts, E₁ {ev['prem1'].mean():.2f}.\n")
    b, t, _ = M.hac_dummy(S["g_cal"].to_numpy(), S["event"].to_numpy())
    c1 = ev["cost_cal"].mean()
    P(f"K2-shaped comparison (evidence, no verdict): event − placebo g_cal {b:+.3f} pts (t {t:.2f}) vs 2 × proxy 1× cost "
      f"{2 * c1:.3f} pts, vs 2 × quoted cost {2 * ev['qhs'].mean() + 2 * (ev['es'].mean() + 0.052):.3f} pts.\n")
    P("Per-release rows (pts): " + "; ".join(f"{r.D.date()} {r.type}: g_cal {r.g_cal:+.2f}, g_unc {r.g_unc:+.2f}, "
                                           f"iv2−iv1 {100 * (r.iv2 - r.iv1):+.1f} vp" for r in ev.itertuples()) + "\n")
    P(f"Placebo distribution g_cal: mean {S[~S['event']]['g_cal'].mean():+.3f}, sd {S[~S['event']]['g_cal'].std():.3f}, n {len(S) - len(ev)}.\n")


def main() -> None:
    st = M.open_store()
    P("# F3-000010 R3 output — `Store.as_of` only, snapshot "
      f"`{M.SNAPSHOT[:12]}…`, as-of {M.CUTOFF}; UNVALIDATED\n")
    R = part_a(st)
    report_a(R)
    part_spxw(st)
    P(f"\nPeak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.2f} GB")


if __name__ == "__main__":
    main()
