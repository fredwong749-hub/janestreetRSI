"""F3-000014 Stage 1 (debate 15, R3, Lead). VVIX state -> next-week same-contract VX return. Store.as_of only; not a
backtest, not a strategy, no engine. Written AFTER the Proposer's R1 card (commit 79c8fec) and the Critic's R2 rules
(commit 6f6dc2d); nothing in those commits was changed once this script existed.

Reused, cited (not re-implemented): f3_lib.vx_panel / vix (VX per-contract panel, roll rule), f3_000003_premium.vix_forecasts
/ expected_vix / horizon (the B1 projection premium P_D), f3_000003_premium.nw_ols (Newey-West OLS),
f3_000002_counterexample.es_daily / td_between (ES RTH daily, the MIN_TD session count).

Main-checkout canonical store (snapshot 20163b17...), as-of 2025-06-30 23:59:59 UTC.
Usage: uv run python docs/knowledge/F3/scripts/f3_000014_vvix.py   (writes f3_000014_vvix_out.md next to itself)
"""
from __future__ import annotations

import resource
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import f3_lib as L  # noqa: E402
import f3_000002_counterexample as C  # noqa: E402
import f3_000003_premium as P3  # noqa: E402

SNAPSHOT = "20163b17e0035423256c282adf51e7f5882429c817f5760f480e396e0b36285c"
CUTOFF = L.CUTOFF
START = pd.Timestamp("2013-05-20")
NW = 4
MIN_TD = 10
SAMPLES = {"A 2013-05..2023-12": ("2013-05-20", "2023-12-31"), "B 2016..2023": ("2016-01-01", "2023-12-31"),
           "C 2013-05..2025-06": ("2013-05-20", "2025-06-30")}
SPIKES = {"2018-02": ["2018-02-01"], "2020-02": ["2020-02-21", "2020-02-24"], "2024-08": ["2024-08-02"],
          "2025-04": ["2025-04-03"]}
NONSPIKE = ("2021-09-02", "2022-03-07")
EX2020 = ("2020-02-19", "2020-04-03")
OUT: list[str] = []


def p(s: str = "") -> None:
    print(s, flush=True)
    OUT.append(s)


def chk(df: pd.DataFrame) -> pd.DataFrame:
    assert (pd.to_datetime(df["available_ts"], utc=True) <= CUTOFF).all(), "K0-b: row after the cutoff"
    return df


def idx_series(st, name: str) -> pd.Series:
    v = chk(st.as_of(CUTOFF, name, ["close"], table="index_daily"))
    i = pd.to_datetime(v["event_time"], utc=True).dt.tz_localize(None).dt.normalize()
    return pd.Series(v["close"].astype(float).to_numpy(), index=i, name=name).sort_index()


def reg(df: pd.DataFrame, y: str, xs: list[str]):
    d = df[[y] + xs].dropna()
    X = np.column_stack([np.ones(len(d))] + [d[x].to_numpy(float) for x in xs])
    b, t = P3.nw_ols(d[y].to_numpy(float), X, NW)
    return b, t, len(d)


def sub(df: pd.DataFrame, lab: str) -> pd.DataFrame:
    a, b = SAMPLES[lab]
    return df[(df.index >= pd.Timestamp(a)) & (df.index <= pd.Timestamp(b))]


def main() -> None:
    t0 = time.time()
    st = L.store()
    assert SNAPSHOT in st.snapshots(), "snapshot not in registry"
    assert st.snapshots()[-1] == SNAPSHOT, f"newest snapshot is {st.snapshots()[-1][:12]}"

    # ------------------------------------------------------------------ calendar, VX panel
    panel = L.vx_panel(st)
    panel = panel[panel["day"] >= START]
    days = pd.DatetimeIndex(sorted(panel.loc[panel["settle"].notna(), "day"].unique()))
    days = days[days <= pd.Timestamp("2025-06-30")]
    dmap = {d: g[g["settle"].notna()].sort_values("expiry") for d, g in panel.groupby("day")}
    cmap = {c: g.set_index("day")["settle"].sort_index() for c, g in panel.groupby("contract")}
    pos = {d: i for i, d in enumerate(days)}

    vvix = idx_series(st, "VVIX")
    vix_full = L.vix(st)                         # F3-000003's own VIX series (B1 input, unchanged)
    vix_idx = idx_series(st, "VIX")
    vv = vvix.reindex(days); vx = vix_idx.reindex(days)
    miss = int((vv.isna() | vx.isna()).sum())
    vix_extra = vix_idx[(vix_idx.index >= days[0]) & (vix_idx.index <= days[-1]) & ~vix_idx.index.isin(days)]
    vvix_extra = vvix[(vvix.index >= days[0]) & (vvix.index <= days[-1]) & ~vvix.index.isin(days)]

    # ------------------------------------------------------------------ B1 projection (F3-000003, reused)
    fc = P3.vix_forecasts(vix_full)

    # ------------------------------------------------------------------ ES daily (F3-000002, reused)
    es = C.es_daily(st)

    # ------------------------------------------------------------------ weekly rows
    iso = pd.Series(days, index=days).dt.isocalendar()
    wk_last = pd.Series(days, index=days).groupby([iso["year"], iso["week"]]).max().sort_values()
    rows = []
    for D in wk_last:
        i = pos[D]
        rec = {"D": D}
        if i + 6 >= len(days):
            continue
        d1, d2, d6 = days[i + 1], days[i + 2], days[i + 6]
        rows_D = dmap[D]
        elig = rows_D[[C.td_between(days, d1, e) >= MIN_TD for e in rows_D["expiry"]]]
        rec.update(VVIX=vv.loc[D], VIX=vx.loc[D], lnVIX=np.log(vx.loc[D]) if pd.notna(vx.loc[D]) else np.nan)
        if len(elig) == 0:
            rows.append(rec); continue
        c = elig.iloc[0]
        s = cmap[c["contract"]]
        sD, s1, s2, s6 = (s.get(x, np.nan) for x in (D, d1, d2, d6))
        h = P3.horizon(vix_full.index, D, c["expiry"])
        E = P3.expected_vix(fc, vix_full, D, h) if D in vix_full.index else np.nan
        rec.update(contract=c["contract"], T=c["expiry"], h=h, settle_D=sD, P=sD - E, E=E,
                   y=s6 / s1 - 1.0, y_pts=s6 - s1, y1=s2 / s1 - 1.0, d6=d6)
        if len(elig) > 1:
            s_2 = cmap[elig.iloc[1]["contract"]]
            a, b = s_2.get(d1, np.nan), s_2.get(d6, np.nan)
            rec["y_c2"] = b / a - 1.0
        # ES next-week return: close D+1 -> close D+6 via es_daily pnl (roll convention)
        if d1 in es.index:
            seg = es.loc[(es.index > d1) & (es.index <= d6), "pnl_long"]
            rec["r_es"] = float(seg.sum()) / (C.ES_PV * float(es.loc[d1, "close"])) if len(seg) else np.nan
        rows.append(rec)
    W = pd.DataFrame(rows).set_index("D").sort_index()
    W["valid"] = W[["y", "VVIX", "lnVIX", "P"]].notna().all(axis=1)
    assert (W["d6"].dropna() <= pd.Timestamp("2025-06-30")).all()
    sd_vvix = float(W.loc[W["valid"], "VVIX"].std(ddof=1))

    # ------------------------------------------------------------------ gates on the daily VX calendar
    g = pd.DataFrame({"VVIX": vv, "lnVIX": np.log(vx)})
    ok = g.notna().all(axis=1)
    x, yv = g["lnVIX"].where(ok, 0.0), g["VVIX"].where(ok, 0.0)
    n = ok.cumsum().astype(float)
    Sx, Sy, Sxx, Sxy = x.cumsum(), yv.cumsum(), (x * x).cumsum(), (x * yv).cumsum()
    gam = (n * Sxy - Sx * Sy) / (n * Sxx - Sx * Sx)
    alp = (Sy - gam * Sx) / n
    g["e"] = (g["VVIX"] - (alp + gam * g["lnVIX"])).where(n >= 252)
    g["med_raw"] = g["VVIX"].rolling(252, min_periods=126).median()
    g["med_res"] = g["e"].rolling(252, min_periods=126).median()
    g["G_raw"] = np.where(g["med_raw"].notna(), np.where(g["VVIX"] > g["med_raw"], "SHORT", "long"), "n/a")
    g["G_res"] = np.where(g["med_res"].notna() & g["e"].notna(), np.where(g["e"] > g["med_res"], "SHORT", "long"), "n/a")

    # P_D on the daily calendar for the stress table (held contract rule from the session itself)
    def p_on(D):
        i = pos[D]
        if i + 1 >= len(days):
            d1 = D + pd.Timedelta(days=1)
        else:
            d1 = days[i + 1]
        r = dmap[D]
        el = r[[C.td_between(days, d1, e) >= MIN_TD for e in r["expiry"]]]
        if len(el) == 0:
            return np.nan, ""
        c = el.iloc[0]
        h = P3.horizon(vix_full.index, D, c["expiry"])
        return float(c["settle"] - P3.expected_vix(fc, vix_full, D, h)), c["contract"]

    # ------------------------------------------------------------------ output
    p("# F3-000014 R3 output — VVIX state → next-week same-contract VX return (Stage 1; Store.as_of, snapshot 20163b17e003)")
    p()
    p(f"Rules: R1 79c8fec, R2 6f6dc2d (both before this script). Calendar = VX settle dates {days[0].date()}..{days[-1].date()} "
      f"({len(days)} sessions). Weekly D = last VX session of each ISO week; y = settle(D+6)/settle(D+1) − 1 of the nearest "
      f"VX.F with ≥ {MIN_TD} sessions in (D+1, T]. NW lags {NW}. UNVALIDATED (CLAUDE.md rule 6).")
    p()
    # K0
    p("## K0")
    p()
    p("| rule | value | status |")
    p("|---|---|---|")
    k0d = miss / len(days)
    p(f"| K0-d calendar | VX sessions with no VVIX or VIX row: {miss} / {len(days)} = {k0d:.4f}; VIX rows on non-VX dates in range: "
      f"{len(vix_extra)} ({', '.join(str(d.date()) for d in vix_extra.index[:8])}{' …' if len(vix_extra) > 8 else ''}); VVIX rows on non-VX dates: {len(vvix_extra)} "
      f"| {'ok' if k0d <= 0.02 else 'STOP'} |")
    k0a, k0c = {}, None
    for lab in SAMPLES:
        s = sub(W, lab)
        k0a[lab] = float(s["valid"].mean())
        p(f"| K0-a coverage {lab} | valid weeks {int(s['valid'].sum())} / {len(s)} = {k0a[lab]:.3f} | {'ok' if k0a[lab] >= 0.90 else 'BLOCKED'} |")
    k0c = int(sub(W, "B 2016..2023")["valid"].sum())
    p(f"| K0-b causality | all index reads available_ts ≤ cutoff (asserted); regressors dated D; B1 pairs t+h ≤ D (F3-000003 construction); "
      f"S1-b fits on weeks with exit ≤ D (asserted below) | ok |")
    p(f"| K0-c size B | {k0c} valid weeks | {'ok' if k0c >= 300 else 'BLOCKED'} |")
    p()
    Wv = W[W["valid"]].copy()
    p(f"Descriptives (A, valid weeks): y mean {sub(Wv, 'A 2013-05..2023-12')['y'].mean():+.4f}, sd {sub(Wv, 'A 2013-05..2023-12')['y'].std():.4f}; "
      f"VVIX mean {Wv['VVIX'].mean():.1f}, sd {sd_vvix:.2f}; corr(VVIX, lnVIX) {Wv['VVIX'].corr(Wv['lnVIX']):.2f}, "
      f"corr(VVIX, P) {Wv['VVIX'].corr(Wv['P']):.2f}, corr(lnVIX, P) {Wv['lnVIX'].corr(Wv['P']):.2f}; median h {Wv['h'].median():.0f} sessions.")
    p()

    # S1-c
    p("## S1-c — the state on the stress dates (cheapest line)")
    p()
    p("| spike | date (VX session used) | VVIX | VIX | P_D | e (VVIX resid.) | med_raw | med_res | G_raw | G_res |")
    p("|---|---|---|---|---|---|---|---|---|---|")
    short_raw, short_res = {}, {}
    for sp, ds in SPIKES.items():
        sr = srs = False
        for ds_ in ds:
            d = pd.Timestamp(ds_)
            dd = days[days <= d][-1]
            P_, _c = p_on(dd)
            r = g.loc[dd]
            p(f"| {sp} | {ds_} ({dd.date()}) | {r['VVIX']:.2f} | {np.exp(r['lnVIX']):.2f} | {P_:+.2f} | {r['e']:+.2f} | {r['med_raw']:.2f} | "
              f"{r['med_res']:+.2f} | {r['G_raw']} | {r['G_res']} |")
            sr |= r["G_raw"] == "SHORT"; srs |= r["G_res"] == "SHORT"
        short_raw[sp], short_res[sp] = sr, srs
    n_raw, n_res = sum(short_raw.values()), sum(short_res.values())
    s1c = n_raw < 2 and n_res < 2
    p()
    p(f"Spikes on which the gate says SHORT VX: G_raw {n_raw}/4 ({', '.join(k for k, v in short_raw.items() if v) or '—'}); "
      f"G_res {n_res}/4 ({', '.join(k for k, v in short_res.items() if v) or '—'}). **S1-c {'PASS' if s1c else 'FAIL'}** "
      f"(KILL if either gate ≥ 2).")
    p()
    ns = g.loc[NONSPIKE[0]:NONSPIKE[1]]
    p(f"Non-spike window {NONSPIKE[0]}..{NONSPIKE[1]} ({len(ns)} VX sessions): G_raw short {float((ns['G_raw'] == 'SHORT').mean()):.2f} of sessions, "
      f"G_res short {float((ns['G_res'] == 'SHORT').mean()):.2f}; mean VVIX {ns['VVIX'].mean():.1f} (whole-calendar mean {g['VVIX'].mean():.1f}), "
      f"mean e {ns['e'].mean():+.2f}.")
    p()
    # the run-up / peak path, descriptive
    p("Path around the spikes (descriptive): VVIX / G_raw / G_res on the sessions D−5..D+5 of each spike date")
    p()
    for sp, ds in SPIKES.items():
        dd = days[days <= pd.Timestamp(ds[-1])][-1]
        i = pos[dd]
        seg = g.iloc[max(0, i - 5): i + 6]
        p(f"- {sp}: " + "; ".join(f"{d.date()} {r['VVIX']:.0f} {r['G_raw'][0]}{r['G_res'][0]}" for d, r in seg.iterrows()))
    p()

    # S1-a
    p("## S1-a — y on [1, VVIX_D, ln VIX_D, P_D] (NW t, 4 lags)")
    p()
    p("| sample | n | b_VVIX (t) | per-sd b_VVIX | b_lnVIX (t) | b_P (t) | const (t) |")
    p("|---|---|---|---|---|---|---|")
    res_a = {}
    for lab in SAMPLES:
        b, t, n_ = reg(sub(Wv, lab), "y", ["VVIX", "lnVIX", "P"])
        res_a[lab] = (b[1], t[1])
        p(f"| {lab} | {n_} | {b[1]:+.5f} ({t[1]:+.2f}) | {b[1] * sd_vvix:+.4f} | {b[2]:+.4f} ({t[2]:+.2f}) | {b[3]:+.4f} ({t[3]:+.2f}) | {b[0]:+.4f} ({t[0]:+.2f}) |")
    s1a = res_a["A 2013-05..2023-12"][1] <= -2 and res_a["B 2016..2023"][1] <= -2
    p()
    p(f"**S1-a {'PASS' if s1a else 'FAIL'}** (needs t ≤ −2 on A AND B).")
    p()
    p("Variants (reported, no verdict): b_VVIX (t)")
    p()
    p("| sample | VVIX only | VVIX + lnVIX | ex-2020-02-19..04-03 | y winsorised 1/99 % | target in VX points | 1-session y (D+1→D+2) | second contract |")
    p("|---|---|---|---|---|---|---|---|")
    for lab in SAMPLES:
        s = sub(Wv, lab).copy()
        cells = []
        for yy, xs, dfx in [("y", ["VVIX"], s), ("y", ["VVIX", "lnVIX"], s),
                            ("y", ["VVIX", "lnVIX", "P"], s[(s.index < pd.Timestamp(EX2020[0])) | (s.index > pd.Timestamp(EX2020[1]))])]:
            b, t, _ = reg(dfx, yy, xs); cells.append(f"{b[1]:+.5f} ({t[1]:+.2f})")
        lo, hi = s["y"].quantile([0.01, 0.99]); s["y_w"] = s["y"].clip(lo, hi)
        for yy in ["y_w", "y_pts", "y1", "y_c2"]:
            b, t, _ = reg(s, yy, ["VVIX", "lnVIX", "P"]); cells.append(f"{b[1]:+.5f} ({t[1]:+.2f})")
        p(f"| {lab} | " + " | ".join(cells) + " |")
    p()

    # S1-d
    p("## S1-d — beta line")
    p()
    A = sub(Wv, "A 2013-05..2023-12").dropna(subset=["r_es"])
    bb, tb, _ = reg(A, "y", ["r_es"])
    beta = float(bb[1])
    p(f"Contemporaneous hedge ratio on A: y on r_ES slope β = {beta:+.3f} (t {tb[1]:+.2f}), corr {A['y'].corr(A['r_es']):+.2f}, n {len(A)}.")
    Wv["y_h"] = Wv["y"] - beta * Wv["r_es"]
    # causal beta: expanding over weeks with exit <= D, min 52
    yh_c = []
    for D, r in Wv.iterrows():
        past = Wv[(Wv["d6"] <= D)].dropna(subset=["r_es"])
        if len(past) < 52 or pd.isna(r["r_es"]):
            yh_c.append(np.nan); continue
        cv = np.cov(past["y"], past["r_es"])
        yh_c.append(r["y"] - cv[0, 1] / cv[1, 1] * r["r_es"])
    Wv["y_hc"] = yh_c
    p()
    p("| sample | (i) r_ES on regressors: b_VVIX (t), per-sd | (ii) y_h = y − β r_ES: b_VVIX (t) [binding] | y_h causal β: b_VVIX (t) | r_ES: b_lnVIX (t), b_P (t) |")
    p("|---|---|---|---|---|")
    res_d = {}
    for lab in SAMPLES:
        s = sub(Wv, lab)
        b1, t1, n1 = reg(s, "r_es", ["VVIX", "lnVIX", "P"])
        b2, t2, n2 = reg(s, "y_h", ["VVIX", "lnVIX", "P"])
        b3, t3, n3 = reg(s, "y_hc", ["VVIX", "lnVIX", "P"])
        res_d[lab] = (b2[1], t2[1])
        p(f"| {lab} | {b1[1]:+.6f} ({t1[1]:+.2f}), {b1[1] * sd_vvix:+.4f} | {b2[1]:+.5f} ({t2[1]:+.2f}) n {n2} | {b3[1]:+.5f} ({t3[1]:+.2f}) n {n3} | "
          f"{b1[2]:+.4f} ({t1[2]:+.2f}), {b1[3]:+.5f} ({t1[3]:+.2f}) |")
    s1d = res_d["A 2013-05..2023-12"][1] <= -2 and res_d["B 2016..2023"][1] <= -2
    p()
    p(f"**S1-d {'PASS' if s1d else 'FAIL'}** (needs b_VVIX t ≤ −2 on y_h on A AND B).")
    p()

    # S1-b
    p("## S1-b — encompassing vs B1 (expanding OOS forecasts, fits on weeks with exit ≤ D, min 26 weeks)")
    p()
    fB, fB2, fN = [], [], []
    for D in Wv.index:
        past = Wv[Wv["d6"] <= D]
        assert (past["d6"] <= D).all()
        if len(past) < 26:
            fB.append(np.nan); fB2.append(np.nan); fN.append(np.nan); continue
        r = Wv.loc[D]
        out = []
        for xs in (["P"], ["lnVIX", "P"], ["VVIX", "lnVIX", "P"]):
            X = np.column_stack([np.ones(len(past))] + [past[x].to_numpy(float) for x in xs])
            bet = np.linalg.lstsq(X, past["y"].to_numpy(float), rcond=None)[0]
            out.append(float(bet[0] + sum(bet[j + 1] * r[x] for j, x in enumerate(xs))))
        fB.append(out[0]); fB2.append(out[1]); fN.append(out[2])
    Wv["f_B1"], Wv["f_B1v"], Wv["f_new"] = fB, fB2, fN
    first_oos = Wv["f_new"].first_valid_index()
    oos = Wv.dropna(subset=["f_new"])
    enc_samples = {"full (OOS to 2025-06)": oos, "2014-25": oos[oos.index >= pd.Timestamp("2014-01-01")],
                   "A": sub(oos, "A 2013-05..2023-12"), "B": sub(oos, "B 2016..2023")}
    p(f"First OOS week {first_oos.date()}.")
    p()
    p("| sample | n | λ_new (t) | λ_B1 (t) | variant vs [1, lnVIX, P]: λ_new (t) | OOS R² f_new | OOS R² f_B1 | OOS R² f_B1v |")
    p("|---|---|---|---|---|---|---|---|")
    res_b = {}
    for lab, s in enc_samples.items():
        b, t, n_ = reg(s, "y", ["f_new", "f_B1"])
        bv, tv, _ = reg(s, "y", ["f_new", "f_B1v"])
        res_b[lab] = (b[1], t[1])
        ss = ((s["y"] - s["y"].expanding().mean().shift(1)) ** 2).sum()
        r2 = {k: 1 - ((s["y"] - s[k]) ** 2).sum() / ss for k in ("f_new", "f_B1", "f_B1v")}
        p(f"| {lab} | {n_} | {b[1]:+.3f} ({t[1]:+.2f}) | {b[2]:+.3f} ({t[2]:+.2f}) | {bv[1]:+.3f} ({tv[1]:+.2f}) | {r2['f_new']:+.4f} | {r2['f_B1']:+.4f} | {r2['f_B1v']:+.4f} |")
    s1b = res_b["full (OOS to 2025-06)"][1] >= 2 and res_b["2014-25"][1] >= 2
    p()
    p("(OOS R² against the expanding historical mean of y; NaN-first weeks excluded.)")
    p()
    p(f"**S1-b {'PASS' if s1b else 'FAIL'}** (needs λ_new t ≥ 2 on full AND 2014-25).")
    p()

    # IV slope (secondary)
    p("## Secondary — VIX-option IV slope (R-Papers-029; sign NOT read; descriptive, two-sided, no verdict)")
    p()
    t_iv = time.time()
    try:
        ids = [i for i in st.instruments("options_eod") if i.startswith("VIXO.VIX.")]
        by_exp: dict[pd.Timestamp, list[str]] = {}
        for i_ in ids:
            by_exp.setdefault(pd.Timestamp(i_.split(".")[2]), []).append(i_)
        exps = sorted(by_exp)
        Aw = sub(Wv, "A 2013-05..2023-12")
        Aw = Aw[Aw.index <= pd.Timestamp("2023-12-29")]
        need: dict[pd.Timestamp, list[pd.Timestamp]] = {}
        for D in Aw.index:
            e = next((e for e in exps if e > D and C.td_between(days, D, e) >= MIN_TD), None)
            if e is not None:
                need.setdefault(e, []).append(D)
        slope = {}
        for e, Ds in need.items():
            if time.time() - t_iv > 120:
                raise TimeoutError("IV-slope read exceeded 120 s")
            ch = chk(st.as_of(CUTOFF, by_exp[e], ["bid", "ask", "iv", "strike", "cp_flag"], table="options_eod"))
            ch["d"] = pd.to_datetime(ch["event_time"], utc=True).dt.tz_localize(None).dt.normalize()
            ch = ch[ch["d"].isin(Ds) & (ch["bid"] > 0) & (ch["ask"] > 0)]
            for D, q in ch.groupby("d"):
                q = q.assign(mid=(q["bid"] + q["ask"]) / 2)
                piv = q.pivot_table(index="strike", columns="cp_flag", values="mid", aggfunc="first")
                if not {"C", "P"} <= set(piv.columns) or piv.dropna().empty:
                    continue
                pc = piv.dropna()
                k_ = (pc["C"] - pc["P"]).abs().idxmin()
                F = float(k_ + pc.loc[k_, "C"] - pc.loc[k_, "P"])
                q = q.assign(m=q["strike"] / F)
                otm = q[((q["cp_flag"] == "P") & (q["strike"] < F)) | ((q["cp_flag"] == "C") & (q["strike"] >= F))]
                otm = otm[(otm["m"] >= 0.80) & (otm["m"] <= 1.50) & otm["iv"].notna() & (otm["iv"] > 0)]
                if len(otm) >= 4:
                    slope[D] = float(np.polyfit(np.log(otm["m"].astype(float)), otm["iv"].astype(float), 1)[0])
        Wv["slope"] = pd.Series(slope)
        cov = float(Aw.index.isin(list(slope)).mean())
        p(f"Coverage: {len(slope)} / {len(Aw)} A-weeks to 2023-12-29 ({cov:.2f}); read time {time.time() - t_iv:.1f} s; "
          f"slope mean {np.mean(list(slope.values())):+.3f}, corr(slope, VVIX) {Wv['slope'].corr(Wv['VVIX']):+.2f}.")
        p()
        p("| sample (to 2023-12) | b_slope alone (t) | b_slope with VVIX, lnVIX, P (t) | b_VVIX in that regression (t) |")
        p("|---|---|---|---|")
        for lab in ["A 2013-05..2023-12", "B 2016..2023"]:
            s = sub(Wv, lab)
            b1, t1, n1 = reg(s, "y", ["slope"])
            b2, t2, n2 = reg(s, "y", ["slope", "VVIX", "lnVIX", "P"])
            p(f"| {lab} (n {n2}) | {b1[1]:+.4f} ({t1[1]:+.2f}) | {b2[1]:+.4f} ({t2[1]:+.2f}) | {b2[2]:+.5f} ({t2[2]:+.2f}) |")
    except Exception as ex:  # recorded, not a verdict line
        p(f"IV-slope line not run: {type(ex).__name__}: {ex}")
    p()

    # verdict
    p("## Rule table")
    p()
    p("| rule | result | status |")
    p("|---|---|---|")
    p(f"| K0 | K0-d {k0d:.4f}; K0-a A {k0a['A 2013-05..2023-12']:.3f} / B {k0a['B 2016..2023']:.3f}; K0-c B {k0c} | "
      f"{'ok' if (k0d <= 0.02 and min(k0a['A 2013-05..2023-12'], k0a['B 2016..2023']) >= 0.9 and k0c >= 300) else 'see K0'} |")
    p(f"| S1-c | G_raw {n_raw}/4, G_res {n_res}/4 spikes short | {'PASS' if s1c else 'FAIL'} |")
    p(f"| S1-a | A t {res_a['A 2013-05..2023-12'][1]:+.2f}, B t {res_a['B 2016..2023'][1]:+.2f} (C {res_a['C 2013-05..2025-06'][1]:+.2f}) | {'PASS' if s1a else 'FAIL'} |")
    p(f"| S1-d | y_h A t {res_d['A 2013-05..2023-12'][1]:+.2f}, B t {res_d['B 2016..2023'][1]:+.2f} | {'PASS' if s1d else 'FAIL'} |")
    p(f"| S1-b | λ_new full t {res_b['full (OOS to 2025-06)'][1]:+.2f}, 2014-25 t {res_b['2014-25'][1]:+.2f} | {'PASS' if s1b else 'FAIL'} |")
    order = [("S1-c", s1c), ("S1-a", s1a), ("S1-d", s1d), ("S1-b", s1b)]
    fails = [k for k, v in order if not v]
    p()
    p(f"**Verdict by the R2 rule: {'KILL — first failing rule ' + fails[0] + ' (all failing: ' + ', '.join(fails) + ')' if fails else 'PASS of Stage 1'}**")
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024
    p()
    p(f"Wall time {time.time() - t0:.1f} s; peak RSS {rss:.2f} GB.")
    (HERE / "f3_000014_vvix_out.md").write_text("\n".join(OUT) + "\n")
    W.to_csv(HERE / "f3_000014_vvix_weeks.csv")


if __name__ == "__main__":
    main()
