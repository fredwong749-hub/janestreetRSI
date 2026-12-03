"""RSI-PANEL-006 Part B — weekend close-to-close probe (EVIDENCE ONLY: no hypothesis id, no debate, no verdict;
coordinator ruling (i)). Lead stand-in, NOT the engine, NOT a backtest, NOT a strategy.

Object: F3-000008's band [0.85, 0.97] x the chain's underlying_close, the nearest SPX / SPXW expiry with >= 5 sessions
after the week's first session M, puts with bid > 0 at the last session of the week D. Measured on EOD quotes
(16:00 OptionsDX snapshot; 2022-07-01..12-30 historicaldata.net 16:15), so the window is D 16:00 -> M 16:00
(close-to-close), NOT F3-000008 (a)'s closed weekend (Fri close -> Mon open), which EOD quotes cannot see.

(1) buyer's delta-hedged return over the weekend, mids at both ends, chain delta at D and the chain's own
    underlying_close at both ends: (mid_M - mid_D - delta_D (S_M - S_D)) / mid_D; equal-weight (per weekend mean, then
    NW over weekends) and dollar-weighted (sum / sum of mid_D; t = NW t of the per-weekend dollar sum).
(2) DiD vs the same puts' Thursday -> Friday return (T = the session one calendar day before D, delta_T, S_T).
(3) quoted half spreads at both ends (+ sourced fees, R-Costs-003 / -008) vs the measured decay on the same strikes.

Store.as_of only (main-checkout canonical store, snapshot 20163b17e003..., as-of <= 2025-06-30 23:59:59 UTC).
options_eod read one series partition per call (needed expiries, put ids with strikes in [0.83, 0.99] x X_D only).
Fields: bid, ask, strike, cp_flag, underlying_close, delta. Never: close (vendor LAST), volume, open_interest.

Run:  uv run python docs/knowledge/F3/scripts/f3_weekend_probe.py  ->  f3_weekend_probe_out.md
"""
from __future__ import annotations

import math
import resource
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rsi_panel1_lib as L  # noqa: E402

T0 = time.time()
SNAPSHOT = "20163b17e0035423256c282adf51e7f5882429c817f5760f480e396e0b36285c"
CUTOFF = L.CUTOFF
NY = L.NY
START, END = pd.Timestamp("2010-01-04"), pd.Timestamp("2023-12-29")
MON_ERA = pd.Timestamp("2016-08-12")      # first D whose M can carry a Monday SPXW expiry (2016-08-15)
BAND = (0.85, 0.97)
READ = (0.83, 0.99)
MIN_SESS = 5
NW_LAGS = 5
OUT = HERE / "f3_weekend_probe_out.md"
lines: list[str] = []


def out(s: str = "") -> None:
    lines.append(s)
    print(s, flush=True)


def nw_t(x, lags: int = NW_LAGS):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    n = len(x)
    m = x.mean()
    e = x - m
    v = float(e @ e) / n
    for l in range(1, lags + 1):
        v += 2.0 * (1.0 - l / (lags + 1.0)) * float(e[l:] @ e[:-l]) / n
    return float(m), (float(m / math.sqrt(v / n)) if v > 0 else float("nan")), n


def fee_pts(prem):
    return (np.where(np.asarray(prem) < 1.0, 0.36, 0.45) + 0.17 + 0.13 + 0.05 + 0.65) / 100.0


st = L.Store(L.STORE_ROOT, cache_mb=1536)
assert SNAPSHOT in st.snapshots()

b = st.as_of(CUTOFF, "SPX", ["close", "session_phase"], table="bars_1m")
et = pd.to_datetime(b["event_time"], utc=True)
keep = ((et >= pd.Timestamp("2009-12-01", tz="UTC")) & (et < pd.Timestamp("2024-03-01", tz="UTC"))
        & (b["session_phase"].astype(str) == "rth")).to_numpy()
b = b[keep]
loc = pd.to_datetime(b["event_time"], utc=True).dt.tz_convert(NY).dt.tz_localize(None)
X = pd.Series(b["close"].astype(float).to_numpy(), index=loc.to_numpy()).sort_index()
X = X.groupby(X.index.normalize()).last()
del b, et, loc
SESS = pd.DatetimeIndex(X.index)
pos = {d: i for i, d in enumerate(SESS)}

ids_by_exp: dict[pd.Timestamp, list[tuple[str, float, str]]] = defaultdict(list)
for i in st.instruments("options_eod"):
    if not i.startswith("SPXO.") or ".P." not in i:
        continue
    p = i.split(".")
    e = pd.Timestamp(p[2])
    if pd.Timestamp("2010-01-01") <= e <= pd.Timestamp("2024-03-31"):
        ids_by_exp[e].append((i, float(".".join(p[4:])), p[1]))
AMD = {pd.Timestamp(i.split(".")[2]) for i in st.instruments("options_eod") if i.startswith("SPXO.SPX.")}
EXPS = np.array(sorted(e for e in ids_by_exp if e in pos), dtype="datetime64[ns]")

# weekends: consecutive sessions D, M with a Saturday between them
WK = []
for j in range(len(SESS) - 1):
    D, M = SESS[j], SESS[j + 1]
    if not (START <= D <= END):
        continue
    if not any((D + pd.Timedelta(days=k)).weekday() == 5 for k in range(1, (M - D).days)):
        continue
    # nearest expiry with >= 5 sessions after M
    # candidates: the first 4 expiries with >= 5 sessions after M; the nearest one quoted on D and M is used
    k = np.searchsorted(EXPS, np.datetime64(M), side="right")
    cands = []
    while k < len(EXPS) and len(cands) < 4:
        e = pd.Timestamp(EXPS[k])
        if pos[e] - pos[M] >= MIN_SESS:
            cands.append(e)
        k += 1
    T = D - pd.Timedelta(days=1)
    WK.append(dict(D=D, M=M, E=cands[0] if cands else None, cands=cands, T=T if T in pos else None))
W = pd.DataFrame(WK)
out("# RSI-PANEL-006 Part B — weekend close-to-close probe output (evidence only)")
out()
out(f"Snapshot `{SNAPSHOT}`, Store.as_of only, as-of {CUTOFF}. UNVALIDATED (rule 6). Weekends (consecutive sessions "
    f"with a Saturday between) with D in 2010-01-04..2023-12-29: {len(W)}; with an expiry >= 5 sessions after M: "
    f"{W['E'].notna().sum()}; with a Thursday->Friday pair (T = D - 1 day a session): {W['T'].notna().sum()}.")

# quotes per expiry (series partition)
need: dict[pd.Timestamp, list] = defaultdict(list)
for w in W.itertuples():
    for e in w.cands:
        need[e].append(w)
by_series: dict[str, list] = defaultdict(list)
for e in need:
    by_series[f"{e.year}-{e.month:02d}"].append(e)
QT: dict[tuple, pd.DataFrame] = {}
nrows = 0
for key in sorted(by_series):
    ids = []
    for e in by_series[key]:
        lo = min(X[w.D] for w in need[e]) * READ[0]
        hi = max(X[w.D] for w in need[e]) * READ[1]
        ids += [i for i, k, _ in ids_by_exp[e] if lo <= k <= hi]
    if not ids:
        continue
    df = st.as_of(CUTOFF, ids, ["bid", "ask", "strike", "underlying_close", "delta"], table="options_eod")
    nrows += len(df)
    ev = pd.to_datetime(df["event_time"], utc=True)
    av = pd.to_datetime(df["available_ts"], utc=True)
    assert (ev <= CUTOFF).all() and (av <= CUTOFF).all()
    date = ev.dt.tz_localize(None).dt.normalize()
    assert ((av - date.dt.tz_localize("UTC")) >= pd.Timedelta(days=1)).all()
    d = pd.DataFrame({"id": df["instrument_id"].astype(str).to_numpy(), "date": date.to_numpy(),
                      "exp": pd.to_datetime(df["instrument_id"].str.split(".").str[2]).to_numpy(),
                      "root": df["instrument_id"].str.split(".").str[1].to_numpy(),
                      "K": df["strike"].astype(float).to_numpy(),
                      "bid": pd.to_numeric(df["bid"], errors="coerce").fillna(0).to_numpy(),
                      "ask": pd.to_numeric(df["ask"], errors="coerce").to_numpy(),
                      "und": pd.to_numeric(df["underlying_close"], errors="coerce").to_numpy(),
                      "delta": pd.to_numeric(df["delta"], errors="coerce").to_numpy(),
                      "src": df["source"].astype(str).to_numpy()})
    del df
    for e in by_series[key]:
        de = d[d["exp"] == e]
        roots = set(de["root"])
        if len(roots) > 1:
            de = de[de["root"] == "SPX"]   # an AM date carried by both sources: keep the root-SPX chain
        for w in need[e]:
            for t in (w.T, w.D, w.M):
                if t is not None:
                    QT[(e, t)] = de[de["date"] == t].set_index("id")
    st._cache.clear()
out(f"options_eod rows read (puts, needed expiries, strikes in [0.83, 0.99] x X_D): {nrows:,}")


def mid_of(r):
    return np.where(r["bid"] > 0, 0.5 * (r["bid"] + r["ask"]), 0.5 * r["ask"])


rows = []
for w0 in W.itertuples():
    ch = [e for e in w0.cands if QT.get((e, w0.D)) is not None and not QT[(e, w0.D)].empty
          and QT.get((e, w0.M)) is not None and not QT[(e, w0.M)].empty]
    w = w0._replace(E=ch[0] if ch else None)
    rec = dict(D=w.D, M=w.M, E=w.E, ok=False, rank=(w0.cands.index(w.E) if ch else -1))
    if w.E is None:
        rec["why"] = "no_chain"; rows.append(rec); continue
    qd, qm = QT.get((w.E, w.D)), QT.get((w.E, w.M))
    SD, SM = float(qd["und"].median()), float(qm["und"].median())
    sel = qd[(qd["bid"] > 0) & (qd["ask"] > qd["bid"]) & (qd["K"] / SD >= BAND[0]) & (qd["K"] / SD <= BAND[1])
             & qd["delta"].between(-1, 0, inclusive="neither")]
    sel = sel[sel.index.isin(qm.index)]
    m_ = qm.loc[sel.index]
    sel = sel[(m_["ask"] > 0).to_numpy()]
    if sel.empty:
        rec["why"] = "no_put"; rows.append(rec); continue
    m_ = qm.loc[sel.index]
    midD, midM = mid_of(sel), mid_of(m_)
    num = midM - midD - sel["delta"].to_numpy() * (SM - SD)
    hsD = 0.5 * (sel["ask"] - sel["bid"]).to_numpy()
    hsM = np.where(m_["bid"] > 0, 0.5 * (m_["ask"] - m_["bid"]), 0.5 * m_["ask"])
    rec.update(ok=True, SD=SD, SM=SM, k=len(sel), mid=float(midD.sum()), num=float(num.sum()),
               eq=float(np.mean(num / midD)), hs=float(hsD.sum() + hsM.sum()), hsD=float(hsD.sum()),
               fees=float(fee_pts(midD).sum() + fee_pts(midM).sum()), askhalf=int((m_["bid"] <= 0).sum()),
               src=str(sel["src"].iloc[0]), mny=float((sel["K"] / SD).mean()), dte=(w.E - w.D).days)
    # weekday leg: same puts, T -> D
    qt = QT.get((w.E, w.T)) if w.T is not None else None
    if qt is not None and not qt.empty:
        ST = float(qt["und"].median())
        tt = qt[qt.index.isin(sel.index) & (qt["bid"] > 0) & (qt["ask"] > qt["bid"])
                & qt["delta"].between(-1, 0, inclusive="neither")]
        if len(tt):
            s3 = sel.loc[tt.index]
            m3 = qm.loc[tt.index]
            midT, midD3, midM3 = mid_of(tt), mid_of(s3), mid_of(m3)
            numT = midD3 - midT - tt["delta"].to_numpy() * (SD - ST)
            numW3 = midM3 - midD3 - s3["delta"].to_numpy() * (SM - SD)
            rec.update(k3=len(tt), eqT=float(np.mean(numT / midT)), eqW3=float(np.mean(numW3 / midD3)),
                       numT=float(numT.sum()), midT=float(midT.sum()), numW3=float(numW3.sum()),
                       midD3=float(midD3.sum()))
    rows.append(rec)
R = pd.DataFrame(rows)
C = R[R["ok"]].copy()
out(f"Weekends measured: {len(C)} of {len(R)} (reasons {R.loc[~R['ok'], 'why'].value_counts().to_dict()}); puts per "
    f"weekend median {C['k'].median():.0f}; mean moneyness {C['mny'].mean():.3f}; DTE at D median {C['dte'].median():.0f} "
    f"days; M marks at ask/2 (bid 0 at M): {int(C['askhalf'].sum())} of {int(C['k'].sum())}; hdn seam weekends "
    f"{int((C['src'] != 'optionsdx.options_eod').sum())}; expiry used = nearest candidate on "
    f"{(C['rank'] == 0).mean():.3f} of weekends (else the next one quoted on D and M); root SPX (AM monthly) on "
    f"{C['E'].isin(AMD).mean():.3f}.")
out()
SAMPLES = {"2010-2023": C["D"] >= "2010-01-01", "2016-08..2023": C["D"] >= MON_ERA,
           "2010-2016-07 (reported)": C["D"] < MON_ERA, "2022-2023 (F3-000008's era, reported)": C["D"] >= "2022-01-01",
           "ex-2020 (reported)": C["D"].dt.year != 2020}
out("## (1) buyer's delta-hedged weekend return (close-to-close, mids, chain delta, chain underlying)")
out()
out("| sample | weekends | equal-weight (NW t) | dollar-weighted Σ/Σmid (NW t of Σ$) |")
out("|---|---|---|---|")
for name, msk in SAMPLES.items():
    s = C[msk]
    eqm, eqt, n = nw_t(s["eq"])
    _, dt_, _ = nw_t(s["num"])
    out(f"| {name} | {n} | {eqm:+.4f} ({eqt:+.2f}) | {s['num'].sum() / s['mid'].sum():+.4f} ({dt_:+.2f}) |")
out()
out("## (2) DiD: weekend (D -> M) minus the same puts' Thursday -> Friday (T -> D)")
out()
out("| sample | weekends | weekday eq (t) | weekend eq, same puts (t) | **DiD eq (t)** | weekday $ | weekend $ | **DiD $ (t)** |")
out("|---|---|---|---|---|---|---|---|")
C3 = C[C["eqT"].notna()].copy()
C3["did_eq"] = C3["eqW3"] - C3["eqT"]
C3["did_d"] = C3["numW3"] - C3["numT"] * C3["midD3"] / C3["midT"]
for name in ("2010-2023", "2016-08..2023", "2022-2023 (F3-000008's era, reported)"):
    s = C3[SAMPLES[name].reindex(C3.index)]
    a = nw_t(s["eqT"]); bq = nw_t(s["eqW3"]); dd = nw_t(s["did_eq"]); d2 = nw_t(s["did_d"])
    out(f"| {name} | {dd[2]} | {a[0]:+.4f} ({a[1]:+.2f}) | {bq[0]:+.4f} ({bq[1]:+.2f}) | **{dd[0]:+.4f} ({dd[1]:+.2f})** | "
        f"{s['numT'].sum() / s['midT'].sum():+.4f} | {s['numW3'].sum() / s['midD3'].sum():+.4f} | "
        f"**{s['did_d'].sum() / s['midD3'].sum():+.4f} ({d2[1]:+.2f})** |")
out()
out("## (3) quoted half spreads at both ends (+ sourced fees) vs the measured decay, book's own strikes")
out()
out("| sample | decay = −Σnum/Σmid | half spreads D+M / Σmid | + fees / Σmid | entry half spread only | spread / decay | one-third line |")
out("|---|---|---|---|---|---|---|")
for name in ("2010-2023", "2016-08..2023"):
    s = C[SAMPLES[name]]
    dec = -s["num"].sum() / s["mid"].sum()
    hs = s["hs"].sum() / s["mid"].sum()
    hf = (s["hs"].sum() + s["fees"].sum()) / s["mid"].sum()
    out(f"| {name} | {dec:+.4f} | {hs:.4f} | {hf:.4f} | {s['hsD'].sum() / s['mid'].sum():.4f} | "
        f"{hs / dec if dec > 0 else float('nan'):.2f} | {'spread+fees < decay/3' if 0 < hf < dec / 3 else 'FAILS (spread+fees >= decay/3, or no decay)'} |")
out()
yr = C.groupby(C["D"].dt.year).apply(lambda s: pd.Series({"n": len(s), "eq": s["eq"].mean(),
                                                          "dollar": s["num"].sum() / s["mid"].sum(),
                                                          "spread": s["hs"].sum() / s["mid"].sum()}))
out("| year | weekends | eq mean | dollar | half spreads D+M / mid |")
out("|---|---|---|---|---|")
for y_, r_ in yr.iterrows():
    out(f"| {y_} | {int(r_['n'])} | {r_['eq']:+.4f} | {r_['dollar']:+.4f} | {r_['spread']:.4f} |")
ru = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024
out()
out(f"Wall {time.time() - T0:.0f} s, peak RSS {ru:.2f} GB.")
OUT.write_text("\n".join(lines) + "\n")
