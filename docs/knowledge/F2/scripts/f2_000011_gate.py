"""F2-000011 R3 (task RSI-PANEL-008): pre-FOMC drift gated on the SPXW ex-ante event-IV gap. Lead stand-in, NOT the
engine, NOT a backtest, NOT a registered feature. All numbers UNVALIDATED (iron rule 6).

Written AFTER the R1 card (02f3996) and the Critic's R2 KILL rules (192b73c); it implements them verbatim and changes no
constant. Reuse (cited):
  * ES windows, VIX(t-2) gate, the beta-bound frame, the 1-lot stand-in, D9 in-market lines: F2-000003's
    ``scripts/f2_000003_falsify.py`` (event_table, vix_gate, stand_in, control_series, d9_in_market) on the
    ``f2_macro_panel`` panel (commit 7b5220a).
  * Parity forward / strike rule and Black-76 IV: F3-000011's ``quad()`` / ``ivs()``
    (``docs/knowledge/F3/scripts/f3_000011_calendar.py``, commit edef5e2), copied below unchanged except that the
    two expiries are (E2, E3) and the quote cache is per (expiry, session); ``rsi_panel1_lib.implied_vol``.
  * D10 Gaussian null: the judge's ``top5_gaussian_null`` (harness-eval eval/checks/d_strategy.py), copied verbatim.

Every read is ``Store.as_of`` on the main-checkout canonical store (snapshot 20163b17e003...), as-of <= 2025-06-30
23:59:59 UTC. ``options_eod`` is read one SPXW expiry-month series at a time, only ids of the needed expiries within +-3 %
of the SPX close of the snapshot session; fields bid, ask, strike, cp_flag (+ contract columns). Not used: close (stale
vendor LAST), volume (unreliable), open_interest (absent).

Run:  uv run python docs/knowledge/F2/scripts/f2_000011_gate.py  ->  f2_000011_gate_out.md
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

T0 = time.time()
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "F3" / "scripts"))
import f2_lib as L  # noqa: E402
import f2_macro_panel as MP  # noqa: E402
import f2_000003_falsify as F3a  # noqa: E402  (F2-000003 helpers; its main() is not run)
import rsi_panel1_lib as RL  # noqa: E402  (implied_vol)

SNAPSHOT = "20163b17e0035423256c282adf51e7f5882429c817f5760f480e396e0b36285c"
CUTOFF = L.CUTOFF
NY = "America/New_York"
W0, W1 = pd.Timestamp("2010-06-07"), pd.Timestamp("2023-12-29")
L0 = pd.Timestamp("2016-01-01")
SEAM = (pd.Timestamp("2022-07-01"), pd.Timestamp("2022-12-30"))
ERA2 = pd.Timestamp("2016-02-23")
# --- card constants (R1, pre-registered) ---
N_MED = 8          # trailing measured meetings
E2_MAX = 10        # sessions in (s, E2]
E3_MIN, E3_MAX = 3, 10   # sessions in (E2, E3]
S_MAX_LAG = 3      # snapshot session at most 3 sessions before d-1
BAND = 0.03        # strike search +-3 % (F3-000011)
SIDE = 11.08       # costs-1.3.0 ES rth_mid side incl. fees and impact (F2-000003)
SR_D6_PADDED = 0.815
NW = 5
OUT = HERE / "f2_000011_gate_out.md"

KILL_RULE = (
    "K0: gap known on >= 80 % of W meetings and >= 70 % of meetings before 2016-02-23 (else KILL untestable). "
    "K1: KILL if gated mean r_w NW t < 2.0 on W (2010-06..2023-12), on L (2016-01..2023-12), on X (W ex-2020), or "
    "NW t(b) < 2.0 in r_w = a + b G over eligible W meetings. "
    "K2: KILL if t(delta) < 2.0 on W or L in the ES 24 h control frame with delta*1[gated window] + post + Wednesday + "
    "even-week (window days excluded), NW(5); ungated windows keep their return, dummy 0. "
    "K3: KILL if NW t(b_G) < 2.0 in r_w = a + b_G G + b_V V (eligible W); or gated mean(G) <= gated mean(V) on the same "
    "eligible meetings; or OOS R2_gain = 1 - SSE(f_GV)/SSE(f_V) <= 0 (expanding window from the 25th eligible meeting). "
    "K4: KILL if top-5 share > max(25 %, 1.5 x judge Gaussian null) or total <= 0, or positive-year fraction (years with "
    ">= 60 sessions) < 0.60; fixed-25 % verdict reported. "
    "K5: KILL if DD10 > 15 % or ES97.5(active) > 3 sd(active) or SR_net1 < 0.815 or SR_net2 < 0.3 or SR_net3 <= 0. "
    "Verdict: KILL = K0 fails or any K1-K5 clause true; SUBMIT-READY = all false.")

lines: list[str] = []


def out(s: str = "") -> None:
    lines.append(s)
    print(s, flush=True)


def nw_mean(x) -> tuple[float, float, int]:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 4:
        return float("nan"), float("nan"), len(x)
    return float(x.mean()), float(L.nw_t(x, NW)), len(x)


def ols(y, cols) -> tuple[np.ndarray, np.ndarray]:
    X = np.column_stack([np.ones(len(y))] + list(cols))
    return L.ols_hac(np.asarray(y, float), X, lags=NW)


def top5_gaussian_null(s_act: np.ndarray, draws: int = 2000, seed: int = 0) -> float | None:
    """Verbatim copy of harness-eval eval/checks/d_strategy.py::top5_gaussian_null (read-only judge code)."""
    if s_act.size < 40 or s_act.std(ddof=1) <= 0 or s_act.sum() <= 0:
        return None
    rng = np.random.default_rng(seed)
    sims = rng.normal(s_act.mean(), s_act.std(ddof=1), size=(draws, s_act.size))
    tot = sims.sum(axis=1)
    top = np.sort(sims, axis=1)[:, -5:].sum(axis=1)
    ok_ = tot > 0
    return float(np.median(top[ok_] / tot[ok_])) if ok_.any() else None


# ================================================================================================ panel (F2-000003)
st = L.store()
assert SNAPSHOT in st.snapshots(), "snapshot 20163b17 not in the store registry"
p, _m = MP.build(st)
st._cache.clear()
e = F3a.event_table(p)
e["vix_gate"] = F3a.vix_gate(p, e)
days = p.index
pos = pd.Series(np.arange(len(days)), index=days)
fomc_days = days[p["fomc"].to_numpy()]
rel_days = set(days[(p["cpi"] | p["nfp"] | p["fomc"]).to_numpy()])

# ================================================================================================ SPXW expiry grid
ids_all = [i for i in st.instruments("options_eod") if i.startswith("SPXO.SPXW.")]
ids_by_exp: dict[pd.Timestamp, list[str]] = defaultdict(list)
for i in ids_all:
    ids_by_exp[pd.Timestamp(i.split(".")[2])].append(i)
EXPS = np.array(sorted(x for x in ids_by_exp if x in pos.index), dtype="datetime64[ns]")


def nsess(a: pd.Timestamp, b: pd.Timestamp) -> int:
    """NYSE sessions in (a, b]."""
    return int(pos[b] - pos[a])


# meetings with options history (2010-01 .. 2023-12) -> snapshot session s, entry instant, candidate expiries
M = []
for d in fomc_days:
    if d < pd.Timestamp("2010-01-04") or d > W1:
        continue
    i = pos[d]
    dp = days[i - 1]
    mm = int(p.at[d, "fomc_m"])
    entry_ts = (pd.Timestamp(dp) + pd.Timedelta(minutes=mm + 1)).tz_localize(NY).tz_convert("UTC")
    M.append(dict(d=d, dp=dp, m=mm, entry_ts=entry_ts))
M = pd.DataFrame(M).set_index("d")

# candidate expiries: every SPXW expiry in [s .. s + 25 sessions] for s in the 4 sessions before d-1 (the snapshot is
# the latest of them with quotes); read once per expiry-month series
need: dict[pd.Timestamp, set] = defaultdict(set)
for d, r in M.iterrows():
    i = pos[r["dp"]]
    for lag in range(1, S_MAX_LAG + 2):
        s = days[i - lag]
        hi = days[min(len(days) - 1, pos[s] + 25)]
        for x in EXPS[(EXPS >= np.datetime64(s)) & (EXPS <= np.datetime64(hi))]:
            need[pd.Timestamp(x)].add(s)
by_series: dict[str, list[pd.Timestamp]] = defaultdict(list)
for x in need:
    by_series[f"{x.year}-{x.month:02d}"].append(x)

spx_close = p["spx_close"]
QT: dict[tuple, pd.DataFrame] = {}
n_rows = 0
for key in sorted(by_series):
    exps = by_series[key]
    lo_hi = {x: [(spx_close.get(s, np.nan) * (1 - BAND), spx_close.get(s, np.nan) * (1 + BAND)) for s in need[x]] for x in exps}
    ids = []
    for x in exps:
        bands = [b for b in lo_hi[x] if np.isfinite(b[0])]
        if not bands:
            continue
        lo, hi = min(b[0] for b in bands), max(b[1] for b in bands)
        ids += [i for i in ids_by_exp[x] if lo <= float(i.split(".", 4)[4]) <= hi]
    if not ids:
        continue
    df = st.as_of(CUTOFF, ids, ["bid", "ask", "strike", "cp_flag"], table="options_eod")
    n_rows += len(df)
    ev = pd.to_datetime(df["event_time"], utc=True)
    av = pd.to_datetime(df["available_ts"], utc=True)
    assert (ev <= CUTOFF).all() and (av <= CUTOFF).all()
    date = ev.dt.tz_localize(None).dt.normalize()
    assert ((av - date.dt.tz_localize("UTC")) >= pd.Timedelta(days=1)).all(), "EOD row visible on its own day"
    dd = pd.DataFrame({"date": date.to_numpy(), "exp": pd.to_datetime(df["instrument_id"].str.split(".").str[2]).to_numpy(),
                       "cp": df["cp_flag"].astype(str).to_numpy(), "K": df["strike"].astype(float).to_numpy(),
                       "bid": pd.to_numeric(df["bid"], errors="coerce").to_numpy(),
                       "ask": pd.to_numeric(df["ask"], errors="coerce").to_numpy(),
                       "av": av.to_numpy(), "src": df["source"].astype(str).to_numpy()})
    del df
    dd = dd[(dd["bid"] > 0) & (dd["ask"] > 0)]
    for x in exps:
        de = dd[dd["exp"] == x]
        for s in need[x]:
            q = de[de["date"] == s]
            if len(q) and s in spx_close.index and np.isfinite(spx_close[s]):
                q = q[(q["K"] / spx_close[s] - 1).abs() <= BAND]
            QT[(x, s)] = q.reset_index(drop=True)
    st._cache.clear()


def quad(t, e1, e2):
    """F3-000011 quad(), unchanged: strike nearest the e2 parity forward with C/P x e1/e2 two-sided at session t."""
    a, c = QT.get((e1, t)), QT.get((e2, t))
    if a is None or c is None or a.empty or c.empty:
        return None
    r = pd.concat([a, c])
    r["mid"] = 0.5 * (r["bid"] + r["ask"])
    piv = r.pivot_table(index="K", columns=["exp", "cp"], values="mid", aggfunc="first")
    need4 = [(e1, "C"), (e1, "P"), (e2, "C"), (e2, "P")]
    if not all(k in piv.columns for k in need4):
        return None
    piv = piv[need4].dropna()
    if piv.empty:
        return None
    k0 = piv.index[np.argmin(np.abs(piv.index - spx_close[t]))]
    F2 = k0 + piv.loc[k0, (e2, "C")] - piv.loc[k0, (e2, "P")]
    K = float(piv.index[np.argmin(np.abs(piv.index - F2))])
    F2 = K + piv.loc[K, (e2, "C")] - piv.loc[K, (e2, "P")]
    F1 = K + piv.loc[K, (e1, "C")] - piv.loc[K, (e1, "P")]
    legs = {k: float(piv.loc[K, k]) for k in need4}
    av = r[r["K"] == K]["av"].max()
    src = ",".join(sorted(set(r[r["K"] == K]["src"])))
    return K, legs, float(F1), float(F2), av, src


def ivs(price, F, K, ta, call):
    if ta <= 0 or not np.isfinite(F) or F <= 0:
        return float("nan")
    return float(RL.implied_vol(np.array([price]), F, np.array([K]), ta, call)[0])


def quoted(x: pd.Timestamp, s: pd.Timestamp) -> bool:
    q = QT.get((x, s))
    return q is not None and not q.empty and set(q["cp"]) == {"C", "P"}


# ================================================================================================ the state
rows = []
for d, r in M.iterrows():
    rec = dict(d=d, s=pd.NaT, E2=pd.NaT, E3=pd.NaT, why="")
    i = pos[r["dp"]]
    s = None
    for lag in range(1, S_MAX_LAG + 1):
        c = days[i - lag]
        if any(quoted(pd.Timestamp(x), c) for x in EXPS[(EXPS >= np.datetime64(c))][:6]):
            s = c
            break
    if s is None:
        rec["why"] = "no_snapshot"; rows.append(rec); continue
    rec["s"] = s
    listed = [pd.Timestamp(x) for x in EXPS[EXPS >= np.datetime64(d)] if quoted(pd.Timestamp(x), s)]
    E2 = next((x for x in listed if nsess(s, x) <= E2_MAX), None)
    if E2 is None:
        rec["why"] = "no_E2"; rows.append(rec); continue
    E3 = next((x for x in listed if x > E2 and E3_MIN <= nsess(E2, x) <= E3_MAX), None)
    if E3 is None:
        rec["why"] = "no_E3"; rows.append(rec); continue
    rec.update(E2=E2, E3=E3)
    qd = quad(s, E2, E3)
    if qd is None:
        rec["why"] = "no_common_strike"; rows.append(rec); continue
    K, legs, F2, F3, av, src = qd
    avt = pd.Timestamp(av)
    avt = avt.tz_localize("UTC") if avt.tzinfo is None else avt
    assert avt <= r["entry_ts"], f"state not visible before entry for {d.date()}"
    t2, t3 = (E2 - s).days / 365.0, (E3 - s).days / 365.0
    s2 = 0.5 * (ivs(legs[(E2, "C")], F2, K, t2, True) + ivs(legs[(E2, "P")], F2, K, t2, False))
    s3 = 0.5 * (ivs(legs[(E3, "C")], F3, K, t3, True) + ivs(legs[(E3, "P")], F3, K, t3, False))
    n2, n23 = nsess(s, E2), nsess(E2, E3)
    rec.update(K=K, sig2=s2, sig3=s3, n2=n2, n23=n23, src=src, av=av)
    if not (np.isfinite(s2) and np.isfinite(s3)):
        rec["why"] = "iv_nan"; rows.append(rec); continue
    V2, V3 = s2 * s2 * t2, s3 * s3 * t3
    V23 = V3 - V2
    if V23 <= 0:
        rec["why"] = "fwd_var_nonpos"; rows.append(rec); continue
    vo = V23 / n23
    x = V2 - n2 * vo
    rec["gap"] = 100.0 * (math.sqrt(252.0 * max(vo + x, 0.0)) - math.sqrt(252.0 * vo))
    rec["ratio"] = math.sqrt(max(vo + x, 0.0) / vo) - 1.0
    rec["vol_o"] = 100.0 * math.sqrt(252.0 * vo)
    rec["rel_in_E2"] = any(s < z <= E2 and z != d for z in rel_days)
    rec["rel_in_E23"] = any(E2 < z <= E3 for z in rel_days)
    rows.append(rec)
S = pd.DataFrame(rows).set_index("d")
for c in ("gap", "ratio", "vol_o", "sig2", "sig3", "n2", "n23", "K"):
    if c not in S:
        S[c] = np.nan


def trailing_gate(x: pd.Series) -> tuple[pd.Series, pd.Series]:
    g, med = pd.Series(0.0, index=x.index), pd.Series(np.nan, index=x.index)
    hist: list[float] = []
    for d, v in x.items():
        if len(hist) >= N_MED:
            med[d] = float(np.median(hist[-N_MED:]))
            if np.isfinite(v):
                g[d] = float(v > med[d])
        if np.isfinite(v):
            hist.append(float(v))
    return g, med


S["G"], S["med"] = trailing_gate(S["gap"])
S["G_ratio"], _ = trailing_gate(S["ratio"])
S["warm"] = S["med"].isna()

# ================================================================================================ meeting frame (W)
E = e.loc[(e.index >= W0) & (e.index <= W1)].join(S, how="left")
E["elig"] = ~E["warm"].fillna(True).astype(bool)
E["V"] = E["vix_gate"]
E["r"] = E["r_es_window"]
E["seam"] = (E.index >= SEAM[0]) & (E.index <= SEAM[1])
el = E[E["elig"]]

out("# F2-000011 R3 output — pre-FOMC drift gated on the SPXW event-IV gap (task RSI-PANEL-008)")
out()
out(f"Snapshot `{SNAPSHOT[:12]}…`, Store.as_of only, as-of {CUTOFF}. R1 02f3996, R2 192b73c. UNVALIDATED (iron rule 6).")
out()
out("KILL rule (pre-committed, Critic R2, copied verbatim in substance): " + KILL_RULE)
out()

# ---------------------------------------------------------------------------------------------- K0
out("## K0 — coverage and causality")
out()
nW = len(E)
known = E["gap"].notna()
pre = E.index < ERA2
cov_all, cov_pre = known.mean(), known[pre].mean()
out(f"Scheduled FOMC decisions in W (2010-06-07..2023-12-29): **{nW}**; with options history from 2010-01: {len(S)} "
    f"(3 pre-window history meetings). Gap known: {int(known.sum())}/{nW} = {cov_all:.3f}; before 2016-02-23: "
    f"{int(known[pre].sum())}/{int(pre.sum())} = {cov_pre:.3f}. Warm-up (< {N_MED} measured priors): {int(E['warm'].sum())}; "
    f"eligible: {int(E['elig'].sum())}; gated: {int(el['G'].sum())}; VIX-gated (eligible): {int((el['V'] == 1).sum())}.")
out(f"Not measured, by reason (all {len(S)} meetings): {S['why'].replace('', 'ok').value_counts().to_dict()}")
out(f"Snapshot lag: s = d-2 on {int((S['s'] == S.index.map(lambda d: days[pos[d] - 2])).sum())} of {int(S['s'].notna().sum())}; "
    f"every state row asserted available_ts <= entry fill (14:01/14:16/12:31 ET on d-1) and event_time <= cutoff. "
    f"options_eod rows read: {n_rows:,}.")
out(f"n(s,E2] distribution: {S['n2'].value_counts().sort_index().to_dict()}; n(E2,E3]: {S['n23'].value_counts().sort_index().to_dict()}")
out(f"Meetings with another scheduled release inside (s,E2]: {int(S.get('rel_in_E2', pd.Series(dtype=bool)).fillna(False).sum())}; "
    f"inside (E2,E3]: {int(S.get('rel_in_E23', pd.Series(dtype=bool)).fillna(False).sum())}")
clip = (E["gap"].notna()) & np.isclose(E["gap"], -E["vol_o"])
out(f"(post-run diagnostic, NOT in the boolean) meetings whose event-session variance v_o + x <= 0 was clipped to 0 "
    f"(gap = -vol_o): {int(clip.sum())} of {int(known.sum())} ({int(clip[pre].sum())} before 2016-02-23). Cause: tau is "
    f"calendar time, (E2,E3] always spans a weekend and (s,E2] usually does not, so v_o carries weekend variance; the "
    f"bias is common to every meeting of an era and the trailing median absorbs its level, not its clipping.")
K0_OK = cov_all >= 0.80 and cov_pre >= 0.70
out(f"**K0: {'PASS' if K0_OK else 'FAIL'}**")
out()

# per-meeting audit table
out("### Per-meeting state (W)")
out()
out("| d | s | E2 | E3 | n2 | n23 | σ2 % | σ3 % | gap vp | trailing med | G | V | r_w bp | src |")
out("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for d, r in E.iterrows():
    def ds(x):
        return "" if pd.isna(x) else str(pd.Timestamp(x).date())
    out(f"| {d.date()} | {ds(r['s'])} | {ds(r['E2'])} | {ds(r['E3'])} | {'' if pd.isna(r['n2']) else int(r['n2'])} | "
        f"{'' if pd.isna(r['n23']) else int(r['n23'])} | {100 * r['sig2']:.1f} | {100 * r['sig3']:.1f} | {r['gap']:.2f} | "
        f"{r['med']:.2f} | {int(r['G'])} | {'' if pd.isna(r['V']) else int(r['V'])} | {1e4 * r['r']:.1f} | "
        f"{'' if pd.isna(r.get('src')) else ('hdn' if 'historicaldata' in str(r.get('src')) else 'odx')} |")
out()
out(f"Gap by era (mean / median vp): pre-2016-02-23 {E.loc[pre, 'gap'].mean():.2f} / {E.loc[pre, 'gap'].median():.2f}; "
    f"2016-02-23..2022-03 {E.loc[(~pre) & (E.index < '2022-04-18'), 'gap'].mean():.2f} / {E.loc[(~pre) & (E.index < '2022-04-18'), 'gap'].median():.2f}; "
    f"2022-04-18.. {E.loc[E.index >= '2022-04-18', 'gap'].mean():.2f} / {E.loc[E.index >= '2022-04-18', 'gap'].median():.2f}")
vix2 = E["vix_prev2"]
out(f"corr(gap, VIX(t-2)) {E['gap'].corr(vix2):.2f}; corr(gap, σ3) {E['gap'].corr(E['sig3']):.2f}; corr(ratio, VIX(t-2)) "
    f"{E['ratio'].corr(vix2):.2f}; corr(G, V) on eligible {el['G'].corr(el['V']):.2f}; P(V=1 | G=1) "
    f"{el.loc[el['G'] == 1, 'V'].mean():.2f}, P(V=1 | G=0) {el.loc[el['G'] == 0, 'V'].mean():.2f}")
out()

# ---------------------------------------------------------------------------------------------- K1
out("## K1 — gated window return (ES r_w, bp; NW(5))")
out()
SAMP = {"W 2010-06..2023-12": el, "L 2016-01..2023-12": el[el.index >= L0], "X W ex-2020": el[el.index.year != 2020],
        "W ex-2022-H2 seam": el[~el["seam"]], "L ex-2022-H2 seam": el[(el.index >= L0) & ~el["seam"]],
        "W without releases in either interval": el[~(el["rel_in_E2"].fillna(False).astype(bool) | el["rel_in_E23"].fillna(False).astype(bool))]}
out("| sample | book | n | mean bp | NW t | hit |")
out("|---|---|---|---|---|---|")
k1 = {}
for nm, x in SAMP.items():
    for book, msk in (("G=1 (candidate)", x["G"] == 1), ("G=0", x["G"] == 0), ("V=1 (control C1)", x["V"] == 1),
                      ("all eligible (C0)", x["G"].notna()), ("ratio gate =1", x["G_ratio"] == 1)):
        y = x.loc[msk, "r"].to_numpy()
        mu, t, n = nw_mean(y)
        out(f"| {nm} | {book} | {n} | {1e4 * mu:.1f} | {t:.2f} | {np.mean(y > 0) if n else float('nan'):.2f} |")
        if book.startswith("G=1"):
            k1[nm] = t
bG, tG = ols(el["r"].to_numpy(), [el["G"].to_numpy()])
out()
out(f"Gated - ungated (r_w = a + b G, eligible W): b = {1e4 * bG[1]:.1f} bp, NW t {tG[1]:.2f}")
bGL, tGL = ols(el.loc[el.index >= L0, "r"].to_numpy(), [el.loc[el.index >= L0, "G"].to_numpy()])
out(f"(reported) same on L: b = {1e4 * bGL[1]:.1f} bp, NW t {tGL[1]:.2f}")
g1 = el[el["G"] == 1]
for nm, c in (("r_pre (entry -> d-1 settle)", "r_pre"), ("r_dec (d-1 settle -> exit)", "r_dec")):
    mu, t, n = nw_mean(g1[c].to_numpy())
    out(f"(reported) gated {nm}: {1e4 * mu:.1f} bp, t {t:.2f}, n {n}")
zg = (el["gap"] - el["gap"].mean()) / el["gap"].std()
ok = zg.notna()
bz, tz = ols(el.loc[ok, "r"].to_numpy(), [zg[ok].to_numpy()])
out(f"(reported) slope of r_w on z(gap): {1e4 * bz[1]:.1f} bp/sd, t {tz[1]:.2f}")
out()

# ---------------------------------------------------------------------------------------------- K2
out("## K2 — beta bound on gated meetings only (ES 24 h frame, NW(5))")
out()
f = F3a.control_series(p, e, "ES")
f["g"] = 0.0
gd = el.index[el["G"] == 1].intersection(f.index)
f.loc[gd, "g"] = 1.0
out("| sample | n days | mu bp | delta_gated bp | t | post bp (t) | wed bp (t) | even bp (t) |")
out("|---|---|---|---|---|---|---|---|")
k2 = {}
for nm, (a, b) in {"W": (W0, W1), "L": (L0, W1)}.items():
    w = f.loc[a:b].dropna(subset=["y"])
    beta, t = ols(w["y"].to_numpy(), [w[c].to_numpy() for c in ("g", "post", "wed", "even")])
    k2[nm] = float(t[1])
    out(f"| {nm} | {len(w)} | {1e4 * beta[0]:.2f} | {1e4 * beta[1]:.1f} | {t[1]:.2f} | {1e4 * beta[2]:.1f} ({t[2]:.2f}) | "
        f"{1e4 * beta[3]:.1f} ({t[3]:.2f}) | {1e4 * beta[4]:.1f} ({t[4]:.2f}) |")
out()

# ---------------------------------------------------------------------------------------------- K3
out("## K3 — the state against the VIX(t-2) gate")
out()
elv = el[el["V"].notna()]
b3, t3 = ols(elv["r"].to_numpy(), [elv["G"].to_numpy(), elv["V"].to_numpy()])
out(f"(a) encompassing r_w = a + b_G G + b_V V (eligible W, n {len(elv)}): b_G {1e4 * b3[1]:.1f} bp (t {t3[1]:.2f}); "
    f"b_V {1e4 * b3[2]:.1f} bp (t {t3[2]:.2f})")
bL, tL = ols(elv.loc[elv.index >= L0, "r"].to_numpy(), [elv.loc[elv.index >= L0, "G"].to_numpy(), elv.loc[elv.index >= L0, "V"].to_numpy()])
out(f"(reported) same on L: b_G {1e4 * bL[1]:.1f} (t {tL[1]:.2f}); b_V {1e4 * bL[2]:.1f} (t {tL[2]:.2f})")
mG = elv.loc[elv["G"] == 1, "r"].mean()
mV = elv.loc[elv["V"] == 1, "r"].mean()
out(f"(b) horse race: gated mean G {1e4 * mG:.1f} bp (n {int((elv['G'] == 1).sum())}) vs V {1e4 * mV:.1f} bp (n {int((elv['V'] == 1).sum())})")
rr, GG, VV = elv["r"].to_numpy(), elv["G"].to_numpy(), elv["V"].to_numpy()
sse_v = sse_gv = 0.0
n_oos = 0
for j in range(24, len(rr)):
    Xv = np.column_stack([np.ones(j), VV[:j]])
    Xg = np.column_stack([np.ones(j), GG[:j], VV[:j]])
    bv = np.linalg.lstsq(Xv, rr[:j], rcond=None)[0]
    bg = np.linalg.lstsq(Xg, rr[:j], rcond=None)[0]
    sse_v += (rr[j] - bv @ [1, VV[j]]) ** 2
    sse_gv += (rr[j] - bg @ [1, GG[j], VV[j]]) ** 2
    n_oos += 1
r2gain = 1 - sse_gv / sse_v
out(f"(c) OOS R2_gain (expanding, from the 25th eligible meeting; {n_oos} forecasts, first {elv.index[24].date()}): {r2gain:+.4f}")
out()

# ---------------------------------------------------------------------------------------------- stand-in books
gate_G = E["G"].fillna(0.0)
books = {"F2-000011 candidate (gap gate)": gate_G,
         "C1 VIX(t-2) gate, eligible only": (E["V"].fillna(0.0) * E["elig"]),
         "C0 all eligible meetings": E["elig"].astype(float)}
res = {}
for nm, g in books.items():
    v = F3a.stand_in(p, e, gate=g.reindex(e.index).fillna(0.0)).loc[:W1]
    v = F3a.nets(v)
    v["net0"] = v["gross"]
    res[nm] = v
out("## K4 / K5 — stand-in books (1 lot, $11.08/side, 2010-06-07..2023-12-29, every ES session; zeros when flat)")
out()
out("| book | active days | gross $/yr | SR 0x | SR 1x | SR 2x | SR 3x | net1 total $ | top-5 share | Gaussian null | v2.2 line | "
    "v2.2 | fixed 25 % | pos years | DD10 | ES97.5_act/sd_act | skew_act | k |")
out("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
summ = {}
for nm, v in res.items():
    yrs = len(v) / 252
    act = ((v["gross"] != 0) | (v["cost1"] > 0)).to_numpy()
    s_net = v["net1"]
    tot = float(s_net.sum())
    top5 = float(s_net.nlargest(5).sum() / tot) if tot > 0 else float("nan")
    s_act = s_net.to_numpy()[act] if act.sum() >= 40 else s_net.to_numpy()
    nul = top5_gaussian_null(s_act)
    line = max(0.25, 1.5 * nul) if nul is not None else 0.25
    yy = s_net.groupby(s_net.index.year).agg(["sum", "count"])
    full = yy[yy["count"] >= 60]
    pfrac = float((full["sum"] > 0).mean())
    d9 = F3a.d9_in_market(s_net, v["pos"])
    k = float(0.10 * F3a.BASE / (s_net.std(ddof=1) * np.sqrt(252)))
    srs = {kk: L.sharpe(v[f"net{kk}"]) for kk in (0, 1, 2, 3)}
    summ[nm] = dict(act=int(act.sum()), tot=tot, top5=top5, nul=nul, line=line, pfrac=pfrac, npos=int((full["sum"] > 0).sum()),
                    nyrs=len(full), sr=srs, **d9, k=k)
    out(f"| {nm} | {int(act.sum())} | {v['gross'].sum() / yrs:,.0f} | {srs[0]:.2f} | {srs[1]:.2f} | {srs[2]:.2f} | {srs[3]:.2f} | "
        f"{tot:,.0f} | {top5:.1%} | {'n/a' if nul is None else f'{nul:.1%}'} | {line:.1%} | "
        f"{'PASS' if tot > 0 and top5 <= line else 'FAIL'} | {'PASS' if tot > 0 and top5 <= 0.25 else 'FAIL'} | "
        f"{summ[nm]['npos']}/{len(full)} | {d9['DD10']:.1%} | {d9['ES975_act_over_sd']:.2f} | {d9['skew_act']:.2f} | {k:.1f} |")
out()
cand = res["F2-000011 candidate (gap gate)"]
out("### Candidate yearly (net 1x $)")
out()
yt = pd.DataFrame({"gated meetings": cand["pos"].groupby(cand.index.year).apply(lambda s: int((s != 0).sum()) // 2),
                   "gross": cand["gross"].groupby(cand.index.year).sum(), "net1": cand["net1"].groupby(cand.index.year).sum()})
out("| year | gated meetings | gross $ | net1 $ |")
out("|---|---|---|---|")
for y, r in yt.iterrows():
    out(f"| {y} | {int(r['gated meetings'])} | {r['gross']:,.0f} | {r['net1']:,.0f} |")
out()
rs = L.rescale_to_vol(cand["net1"], F3a.BASE) / F3a.BASE
actc = rs[cand["pos"] != 0]
out("Worst 5 candidate active days at the 10 % rescale: " + "; ".join(f"{d.date()} {x:+.2%}" for d, x in actc.nsmallest(5).items()))
eq = rs.cumsum()
dd_s = eq.cummax() - eq
out(f"Max-DD trough {dd_s.idxmax().date()} ({dd_s.max():.1%}); peak before it {eq.loc[:dd_s.idxmax()].idxmax().date()}")
out()

# ---------------------------------------------------------------------------------------------- KILL evaluation
out("## KILL evaluation")
out()
c = summ["F2-000011 candidate (gap gate)"]
clauses = [
    ("K0 coverage", not K0_OK, f"{cov_all:.3f} / pre-2016 {cov_pre:.3f}"),
    ("K1-a gated t W >= 2", k1["W 2010-06..2023-12"] < 2.0, f"{k1['W 2010-06..2023-12']:.2f}"),
    ("K1-b gated t L >= 2", k1["L 2016-01..2023-12"] < 2.0, f"{k1['L 2016-01..2023-12']:.2f}"),
    ("K1-c gated t X >= 2", k1["X W ex-2020"] < 2.0, f"{k1['X W ex-2020']:.2f}"),
    ("K1-d gated - ungated t >= 2", tG[1] < 2.0, f"{tG[1]:.2f}"),
    ("K2 delta t W >= 2", k2["W"] < 2.0, f"{k2['W']:.2f}"),
    ("K2 delta t L >= 2", k2["L"] < 2.0, f"{k2['L']:.2f}"),
    ("K3-a encompassing t(b_G) >= 2", t3[1] < 2.0, f"{t3[1]:.2f}"),
    ("K3-b gated mean G > V", not (mG > mV), f"{1e4 * mG:.1f} vs {1e4 * mV:.1f} bp"),
    ("K3-c OOS R2_gain > 0", not (r2gain > 0), f"{r2gain:+.4f}"),
    ("K4 top-5 <= max(25 %, 1.5 null)", not (c["tot"] > 0 and c["top5"] <= c["line"]), f"{c['top5']:.1%} vs {c['line']:.1%}"),
    ("K4 positive years >= 60 %", c["pfrac"] < 0.60, f"{c['npos']}/{c['nyrs']} = {c['pfrac']:.0%}"),
    ("K5 DD10 <= 15 %", c["DD10"] > 0.15, f"{c['DD10']:.1%}"),
    ("K5 ES97.5_act <= 3 sd_act", c["ES975_act"] > 3 * c["sd_act"], f"{c['ES975_act_over_sd']:.2f} sd"),
    ("K5 SR_net1 >= 0.815", c["sr"][1] < SR_D6_PADDED, f"{c['sr'][1]:.2f} (vs straight 0.773: {'above' if c['sr'][1] >= 0.773 else 'below'})"),
    ("K5 SR_net2 >= 0.3", c["sr"][2] < 0.3, f"{c['sr'][2]:.2f}"),
    ("K5 SR_net3 > 0", c["sr"][3] <= 0, f"{c['sr'][3]:.2f}"),
]
out("| clause | KILL? | value |")
out("|---|---|---|")
for nm, kill, val in clauses:
    out(f"| {nm} | {'**TRUE**' if kill else 'false'} | {val} |")
n_true = sum(k for _, k, _ in clauses)
out()
out(f"D10 fixed (v2.1) verdict, reported: {'PASS' if c['tot'] > 0 and c['top5'] <= 0.25 else 'FAIL'} ({c['top5']:.1%} vs 25 %)")
out(f"**Verdict by the pre-committed rule: {'KILL' if n_true else 'SUBMIT-READY'} ({n_true} of {len(clauses)} clauses true)**")
out()
rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024
out(f"Wall {time.time() - T0:.0f} s; peak RSS {rss:.2f} GB.")
OUT.write_text("\n".join(lines) + "\n")
