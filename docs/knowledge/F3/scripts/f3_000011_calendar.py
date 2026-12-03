"""F3-000011 (task RSI-PANEL-003) R3 — event-spanning SPXW calendar, Londono-Samadi treatment - control, 2010-2023.

Lead stand-in, NOT the engine, NOT a backtest, NOT a strategy, NOT a registered feature. Written AFTER the R1 card
(a9485a4) and the Critic's R2 KILL rules (bf09d37); it implements them verbatim and changes no constant.

Every read goes through ``src.data.store.Store.as_of`` on the main-checkout canonical store (snapshot 20163b17e003...,
the INFRA-A-000014 layer), as-of <= 2025-06-30 23:59:59 UTC. ``options_eod`` is read one SPXW series partition
(``series=SPXW.<YYYY-MM of expiry>``, i.e. one expiry month, all its quote years) per ``as_of`` call, only the ids of
the needed expiries, with a small slice cache so a series is evicted before the next is read; never the whole table.
Fields used: bid, ask, strike, cp_flag, underlying_close (+ the contract columns). NOT used (store.md INFRA-A-000014):
close (vendor LAST, stale), volume (unreliable), open_interest (absent on OptionsDX).

Run:  uv run python docs/knowledge/F3/scripts/f3_000011_calendar.py   ->  f3_000011_calendar_out.md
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
import rsi_panel1_lib as L  # noqa: E402  (Store import, Black-76, implied_vol)

T0 = time.time()
STORE_ROOT = L.STORE_ROOT
SNAPSHOT = "20163b17e0035423256c282adf51e7f5882429c817f5760f480e396e0b36285c"
CUTOFF = L.CUTOFF
NY = L.NY
START, END = pd.Timestamp("2010-01-04"), pd.Timestamp("2023-12-29")
ERA2 = pd.Timestamp("2016-02-23")
SEAM = (pd.Timestamp("2022-07-01"), pd.Timestamp("2022-12-30"))
MAX_GAP = 7                 # E2 - E1 calendar days (R1 item 3)
BAND = 0.03                 # strike search +-3 % of X (R1 item 4)
FEE_PTS = 1.30 / 100.0      # costs-1.3.0 SPXO fees per contract per side, in index points
ES_PTS = 14.83 / 100.0      # ES stand-in per ES contract per side (USD / 100 = SPX points per option multiplier)
NW_LAGS = 5                 # R2 conventions
OUT = HERE / "f3_000011_calendar_out.md"
SCRATCH = Path("/tmp/claude-1000/-home-fredw-orca-workspaces-quant-vol-rsi-rsi-panel-3/"
               "97fcfca4-bf41-4d2f-8830-65b4a0fdc136/scratchpad")

lines: list[str] = []


def out(s: str = "") -> None:
    lines.append(s)
    print(s, flush=True)


# ------------------------------------------------------------------------------------------------ statistics
def hac(y: np.ndarray, X: np.ndarray, col: int = 1, lags: int = NW_LAGS) -> tuple[float, float]:
    """OLS y = X b (rows in date order), Newey-West(lags) se of b[col]. Returns (b[col], t)."""
    ok = np.isfinite(y)
    y, X = y[ok], X[ok]
    keep = X.std(axis=0) > 0
    keep[0] = True
    keep[col] = True
    X = X[:, keep]
    col = int(np.sum(keep[:col]))
    XtX_inv = np.linalg.pinv(X.T @ X)
    b = XtX_inv @ X.T @ y
    e = y - X @ b
    Xe = X * e[:, None]
    S = Xe.T @ Xe
    for l in range(1, lags + 1):
        w = 1.0 - l / (lags + 1.0)
        G = Xe[l:].T @ Xe[:-l]
        S += w * (G + G.T)
    V = XtX_inv @ S @ XtX_inv
    se = math.sqrt(V[col, col]) if V[col, col] > 0 else float("nan")
    return float(b[col]), float(b[col] / se) if se == se and se > 0 else float("nan")


def design(df: pd.DataFrame, fe: bool) -> np.ndarray:
    cols = [np.ones(len(df)), df["event"].to_numpy(float)]
    if fe:
        hl = np.minimum(df["hold"].to_numpy(), 5)
        for k in (2, 3, 4, 5):
            cols.append((hl == k).astype(float))
    return np.column_stack(cols)


def nw_mean(x: np.ndarray, lags: int = NW_LAGS) -> tuple[float, float]:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    n = len(x)
    m = x.mean()
    e = x - m
    v = float(e @ e) / n
    for l in range(1, lags + 1):
        v += 2.0 * (1.0 - l / (lags + 1.0)) * float(e[l:] @ e[:-l]) / n
    return float(m), float(m / math.sqrt(v / n)) if v > 0 else float("nan")


def skew(x: np.ndarray) -> float:
    x = np.asarray(x, float)
    e = x - x.mean()
    return float(np.mean(e ** 3) / np.mean(e ** 2) ** 1.5)


def f(x: float, d: int = 2) -> str:
    return "nan" if x is None or not np.isfinite(x) else f"{x:+.{d}f}"


# ------------------------------------------------------------------------------------------------ store
st = L.Store(STORE_ROOT, cache_mb=1024)
assert SNAPSHOT in st.snapshots(), f"snapshot {SNAPSHOT[:12]} not in the store registry"

# SPX close per session: last RTH 1-minute bar (closing-print minute), R1 item 6
b = st.as_of(CUTOFF, "SPX", ["close", "session_phase"], table="bars_1m")
et = pd.to_datetime(b["event_time"], utc=True)
assert (et <= CUTOFF).all()
keep = ((et >= pd.Timestamp("2009-12-01", tz="UTC")) & (et < pd.Timestamp("2024-02-01", tz="UTC"))
        & (b["session_phase"].astype(str) == "rth")).to_numpy()
b = b[keep]
loc = pd.to_datetime(b["event_time"], utc=True).dt.tz_convert(NY).dt.tz_localize(None)
s = pd.Series(b["close"].astype(float).to_numpy(), index=loc.to_numpy()).sort_index()
X = s.groupby(s.index.normalize()).last()
del b, s, et, loc
SESS = pd.DatetimeIndex(X.index)
sess_pos = {d: i for i, d in enumerate(SESS)}

# releases (macro_events)
m = st.as_of(CUTOFF, ["MACRO.FOMC", "MACRO.CPI", "MACRO.NFP"], ["event", "event_ts", "scheduled"], table="macro_events")
ets = pd.to_datetime(m["event_ts"], utc=True)
REL = pd.DataFrame({"type": m["instrument_id"].str.split(".").str[1].to_numpy(),
                    "scheduled": m["scheduled"].astype(bool).to_numpy(),
                    "D": ets.dt.tz_convert(NY).dt.tz_localize(None).dt.normalize().to_numpy()})
any_rel_dates = set(REL["D"])
fomc_s = set(REL.loc[(REL["type"] == "FOMC") & REL["scheduled"], "D"])
cpi = set(REL.loc[REL["type"] == "CPI", "D"])
nfp = set(REL.loc[REL["type"] == "NFP", "D"])
primary = fomc_s | cpi

# SPXW expiry set (instrument names only), R1 item 2
ids_all = [i for i in st.instruments("options_eod") if i.startswith("SPXO.SPXW.")]
exp_all = sorted({pd.Timestamp(i.split(".")[2]) for i in ids_all})
exp_all = [e for e in exp_all if pd.Timestamp("2009-12-01") <= e <= pd.Timestamp("2024-01-31")]
non_session_exp = [e for e in exp_all if e not in sess_pos]
EXP_SET = [e for e in exp_all if e in sess_pos]
ids_by_exp: dict[pd.Timestamp, list[str]] = defaultdict(list)
for i in ids_all:
    e = pd.Timestamp(i.split(".")[2])
    ids_by_exp[e].append(i)
EXP1 = np.array([e for e in EXP_SET if e.weekday() == 4], dtype="datetime64[ns]")   # pre-2016 era: Fridays only
EXP2 = np.array(EXP_SET, dtype="datetime64[ns]")


def legs_for(D: pd.Timestamp):
    arr = EXP1 if D < ERA2 else EXP2
    j = np.searchsorted(arr, np.datetime64(D), side="left")
    if j == 0 or j >= len(arr):
        return None
    return pd.Timestamp(arr[j - 1]), pd.Timestamp(arr[j])


# ------------------------------------------------------------------------------------------------ windows
W = []
struct = defaultdict(lambda: defaultdict(int))
for D in SESS[(SESS >= START) & (SESS <= END)]:
    is_prim = D in primary
    is_nfp = (D in nfp) and not is_prim
    is_rel = D in any_rel_dates
    era = "2016+" if D >= ERA2 else "pre-2016"
    kind = "event" if is_prim else ("nfp" if is_nfp else ("placebo" if not is_rel else "other"))
    if kind == "other":
        continue                      # unscheduled-FOMC-only days: neither event nor placebo
    lg = legs_for(D)
    if lg is None:
        struct[(kind, era)]["no_expiry"] += 1
        continue
    E1, E2 = lg
    if (E2 - E1).days > MAX_GAP:
        struct[(kind, era)]["gap_gt_7"] += 1
        continue
    p1 = sess_pos[E1]
    if p1 == 0:
        continue
    Q = SESS[p1 - 1]
    exitd = D if E2 > D else E2       # E2 == D -> settled on D
    adj = any(E1 < r < D for r in any_rel_dates)
    if kind == "placebo" and any(E1 < r <= D for r in any_rel_dates):
        struct[(kind, era)]["release_in_window"] += 1
        continue
    struct[(kind, era)]["in_structure"] += 1
    # LS sanity snapshot: latest session with E1 - t >= 7 calendar days
    j = SESS.searchsorted(E1 - pd.Timedelta(days=7), side="right") - 1
    t7 = SESS[j] if j >= 0 else None
    hold = int(sess_pos[exitd] - p1)  # sessions from E1 to the exit session
    W.append(dict(D=D, kind=kind, era=era, E1=E1, E2=E2, Q=Q, exitd=exitd, buyback=E2 > D, adj=adj, t7=t7,
                  hold=max(hold, 1), fomc=D in fomc_s, cpi=D in cpi, nfp=D in nfp))
W = pd.DataFrame(W)
out(f"# F3-000011 R3 output — event-spanning SPXW calendar (task RSI-PANEL-003)")
out()
out(f"Snapshot `{SNAPSHOT}`, Store.as_of only, as-of {CUTOFF}. Rules: R1 a9485a4, R2 bf09d37. UNVALIDATED (rule 6).")
out(f"SPX sessions {SESS[0].date()}..{SESS[-1].date()} ({len(SESS)}); SPXW expiries in store "
    f"{len(exp_all)}, dropped as non-session dates {len(non_session_exp)} ({[str(e.date()) for e in non_session_exp]}); "
    f"pre-2016 Friday set {int((EXP1 < np.datetime64(ERA2)).sum())}, 2016+ set {int((EXP2 >= np.datetime64(ERA2)).sum())}.")
out(f"Windows built: {len(W)} ({W['kind'].value_counts().to_dict()})")

# ------------------------------------------------------------------------------------------------ quote loading
need: dict[pd.Timestamp, set] = defaultdict(set)
for w in W.itertuples():
    need[w.E1].add(w.Q); need[w.E2].add(w.Q)
    if w.buyback:
        need[w.E2].add(w.D)
    if w.t7 is not None:
        need[w.E1].add(w.t7); need[w.E2].add(w.t7)
by_series: dict[str, list[pd.Timestamp]] = defaultdict(list)
for e in need:
    by_series[f"{e.year}-{e.month:02d}"].append(e)

QT: dict[tuple, pd.DataFrame] = {}
FIELDS = ["bid", "ask", "strike", "cp_flag", "underlying_close"]
n_rows_read = 0
for key in sorted(by_series):
    exps = by_series[key]
    ids = [i for e in exps for i in ids_by_exp[e]]
    df = st.as_of(CUTOFF, ids, FIELDS, table="options_eod")
    n_rows_read += len(df)
    ev = pd.to_datetime(df["event_time"], utc=True)
    av = pd.to_datetime(df["available_ts"], utc=True)
    assert (ev <= CUTOFF).all() and (av <= CUTOFF).all(), "K0-c: row after cutoff"
    date = ev.dt.tz_localize(None).dt.normalize()
    assert ((av - date.dt.tz_localize("UTC")) >= pd.Timedelta(days=1)).all(), "K0-c: EOD row visible on its own day"
    d = pd.DataFrame({"date": date.to_numpy(),
                      "exp": pd.to_datetime(df["instrument_id"].str.split(".").str[2]).to_numpy(),
                      "cp": df["cp_flag"].astype(str).to_numpy(), "K": df["strike"].astype(float).to_numpy(),
                      "bid": pd.to_numeric(df["bid"], errors="coerce").to_numpy(),
                      "ask": pd.to_numeric(df["ask"], errors="coerce").to_numpy(),
                      "und": pd.to_numeric(df["underlying_close"], errors="coerce").to_numpy(),
                      "src": df["source"].astype(str).to_numpy()})
    del df
    d = d[(d["bid"] > 0) & (d["ask"] > 0)]
    for e in exps:
        de = d[d["exp"] == e]
        for t in need[e]:
            x = de[de["date"] == t]
            if len(x) and t in X.index:
                x = x[(x["K"] / X[t] - 1).abs() <= BAND]
            QT[(e, t)] = x.reset_index(drop=True)
    st._cache.clear()
out(f"options_eod rows read (SPXW, needed expiries only): {n_rows_read:,}; (expiry, session) cells kept {len(QT):,}")


# ------------------------------------------------------------------------------------------------ pricing
def quad(t, e1, e2):
    """strike nearest the E2 parity forward with C/P x E1/E2 two-sided at session t (+-3 % of X_t)."""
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
    k0 = piv.index[np.argmin(np.abs(piv.index - X[t]))]
    F2 = k0 + piv.loc[k0, (e2, "C")] - piv.loc[k0, (e2, "P")]
    K = float(piv.index[np.argmin(np.abs(piv.index - F2))])
    F2 = K + piv.loc[K, (e2, "C")] - piv.loc[K, (e2, "P")]
    F1 = K + piv.loc[K, (e1, "C")] - piv.loc[K, (e1, "P")]
    legs = {}
    for e, cp in need4:
        x = r[(r["exp"] == e) & (r["cp"] == cp) & (r["K"] == K)].iloc[0]
        legs[(e, cp)] = (float(x["mid"]), float(x["bid"]), float(x["ask"]), float(x["und"]), str(x["src"]))
    return K, legs, float(F1), float(F2)


def tau(t0: pd.Timestamp, e: pd.Timestamp) -> float:
    return (e - t0).days / 365.0


def ivs(price, F, K, ta, call):
    if ta <= 0 or not np.isfinite(F) or F <= 0:
        return float("nan")
    return float(L.implied_vol(np.array([price]), F, np.array([K]), ta, call)[0])


def delta(F, K, ta, sig, call):
    if ta <= 0 or not np.isfinite(sig):
        return 0.0
    return float(L.b76_delta(F, K, ta, sig, call))


rows = []
for w in W.itertuples():
    rec = dict(D=w.D, kind=w.kind, era=w.era, hold=w.hold, adj=w.adj, fomc=w.fomc, cpi=w.cpi, nfp=w.nfp,
               E1=w.E1, E2=w.E2, Q=w.Q, buyback=w.buyback, marked=False, why="")
    win = SESS[(SESS >= w.Q) & (SESS <= w.exitd)]
    if w.Q not in X.index or w.exitd not in X.index or w.E1 not in X.index:
        rec["why"] = "no_spx_close"; rows.append(rec); continue
    qd = quad(w.Q, w.E1, w.E2)
    if qd is None:
        rec["why"] = "entry_not_quoted"; rows.append(rec); continue
    K, legs, F1, F2 = qd
    XQ = float(X[w.Q])
    C1, P1 = legs[(w.E1, "C")][0], legs[(w.E1, "P")][0]
    C2, P2 = legs[(w.E2, "C")][0], legs[(w.E2, "P")][0]
    ta1, ta2 = tau(w.Q, w.E1), tau(w.Q, w.E2)
    s1c, s1p = ivs(C1, F1, K, ta1, True), ivs(P1, F1, K, ta1, False)
    s2c, s2p = ivs(C2, F2, K, ta2, True), ivs(P2, F2, K, ta2, False)
    rec.update(K=K, XQ=XQ, prem2=C2 + P2, prem1=C1 + P1, iv2=0.5 * (s2c + s2p), iv1=0.5 * (s1c + s1p),
               und_bp=1e4 * abs(legs[(w.E2, "C")][3] - XQ) / XQ, src=legs[(w.E2, "C")][4],
               seam=(SEAM[0] <= w.Q <= SEAM[1]) or (SEAM[0] <= w.exitd <= SEAM[1]))
    spread = sum(0.5 * (v[2] - v[1]) for v in legs.values())
    spread_unc = 0.5 * (legs[(w.E2, "C")][2] - legs[(w.E2, "C")][1]) + 0.5 * (legs[(w.E2, "P")][2] - legs[(w.E2, "P")][1])
    ncross = 4
    if w.buyback:
        x = QT.get((w.E2, w.D))
        x = x[x["K"] == K] if x is not None and not x.empty else None
        if x is None or set(x["cp"]) != {"C", "P"}:
            rec["why"] = "exit_not_quoted"; rows.append(rec); continue
        xc, xp = x[x["cp"] == "C"].iloc[0], x[x["cp"] == "P"].iloc[0]
        V2 = 0.5 * (xc["bid"] + xc["ask"]) + 0.5 * (xp["bid"] + xp["ask"])
        ex_sp = 0.5 * (xc["ask"] - xc["bid"]) + 0.5 * (xp["ask"] - xp["bid"])
        spread += ex_sp; spread_unc += ex_sp
        ncross += 2
    else:
        V2 = abs(float(X[w.D]) - K)
    pay1 = abs(float(X[w.E1]) - K)
    # daily delta hedge at SPX closes, sticky Q IVs, F_t = X_t * F2/X_Q
    hp = hp_unc = 0.0
    h_prev = hu_prev = 0.0
    es_turn = es_turn_unc = 0.0
    for i in range(len(win) - 1):
        t, t1 = win[i], win[i + 1]
        Ft = float(X[t]) * F2 / XQ
        d2 = delta(Ft, K, tau(t, w.E2), s2c, True) + delta(Ft, K, tau(t, w.E2), s2p, False)
        d1 = (delta(Ft, K, tau(t, w.E1), s1c, True) + delta(Ft, K, tau(t, w.E1), s1p, False)) if t < w.E1 else 0.0
        h = d2 - d1
        dx = float(X[t1]) - float(X[t])
        hp += h * dx; hp_unc += d2 * dx
        es_turn += abs(h - h_prev); es_turn_unc += abs(d2 - hu_prev)
        h_prev, hu_prev = h, d2
    es_turn += abs(h_prev); es_turn_unc += abs(hu_prev)
    g = (C2 + P2) - V2 - (C1 + P1) + pay1 + hp
    g_unc = (C2 + P2) - V2 + hp_unc
    fees = FEE_PTS * ncross
    es_cost = es_turn * 2.0 * ES_PTS
    bp = 1e4 / XQ
    rec.update(marked=True, g=g, r=g * bp, r_unc=g_unc * bp, c_spread=spread * bp, c_other=(fees + es_cost) * bp,
               c_unc=(spread_unc + FEE_PTS * (ncross - 2) + es_turn_unc * 2.0 * ES_PTS) * bp,
               iv_ok=np.isfinite(0.5 * (s2c + s2p)))
    # Londono-Samadi sanity: forward vol of (E1, E2] at t7
    if w.t7 is not None and w.t7 in X.index:
        q7 = quad(w.t7, w.E1, w.E2)
        if q7 is not None:
            K7, l7, F17, F27 = q7
            a1, a2 = tau(w.t7, w.E1), tau(w.t7, w.E2)
            v1 = 0.5 * (ivs(l7[(w.E1, "C")][0], F17, K7, a1, True) + ivs(l7[(w.E1, "P")][0], F17, K7, a1, False))
            v2 = 0.5 * (ivs(l7[(w.E2, "C")][0], F27, K7, a2, True) + ivs(l7[(w.E2, "P")][0], F27, K7, a2, False))
            fv = (v2 * v2 * a2 - v1 * v1 * a1) / (a2 - a1)
            rec["fwd_vol"] = 100.0 * math.sqrt(fv) if fv > 0 else float("nan")
    rows.append(rec)
R = pd.DataFrame(rows).sort_values("D").reset_index(drop=True)
R.to_pickle(SCRATCH / "f3_000011_windows.pkl")

# ------------------------------------------------------------------------------------------------ K0
out()
out("## K0 — coverage, causality, IV, structure")
out()
out("| kind | era | in structure | marked | coverage | not marked: entry not quoted / exit not quoted / no SPX close |")
out("|---|---|---|---|---|---|")
for kind in ("event", "placebo", "nfp"):
    for era in ("pre-2016", "2016+", "all"):
        x = R[(R["kind"] == kind) & ((R["era"] == era) | (era == "all"))]
        if not len(x):
            continue
        mk = int(x["marked"].sum())
        why = x["why"].value_counts()
        out(f"| {kind} | {era} | {len(x)} | {mk} | {mk / len(x):.3f} | {why.get('entry_not_quoted', 0)} / "
            f"{why.get('exit_not_quoted', 0)} / {why.get('no_spx_close', 0)} |")
out()
out("Structure drops (K0-e, before coverage): " + "; ".join(
    f"{k[0]} {k[1]}: " + ", ".join(f"{a} {b_}" for a, b_ in v.items()) for k, v in sorted(struct.items())))
prim_rel = [d for d in primary if START <= d <= END]
out(f"Primary releases in 2010-01-04..2023-12-29: {len(prim_rel)}; not an SPX session: "
    f"{sum(1 for d in prim_rel if d not in sess_pos)}")
M = R[R["marked"]].copy()
cov_ev = M[M.kind == "event"].shape[0] / max(1, R[R.kind == "event"].shape[0])
cov_pl = M[M.kind == "placebo"].shape[0] / max(1, R[R.kind == "placebo"].shape[0])
n_pl = M[M.kind == "placebo"].shape[0]
iv_bad = float((~M["iv_ok"].astype(bool)).mean())
out(f"K0-a event coverage {cov_ev:.3f} ({'ok' if cov_ev >= 0.8 else 'STOP'}); K0-b placebo coverage {cov_pl:.3f}, "
    f"n {n_pl} ({'ok' if cov_pl >= 0.8 and n_pl >= 1000 else 'STOP'}); K0-c causality asserted per read (ok); "
    f"K0-d E2 IV not finite {iv_bad:.3%} ({'ok' if iv_bad <= 0.05 else 'STOP'})")
K0_OK = cov_ev >= 0.8 and cov_pl >= 0.8 and n_pl >= 1000 and iv_bad <= 0.05

# ------------------------------------------------------------------------------------------------ K1 / K2
SUBS = {
    "whole 2010-2023": lambda d: (d >= START) & (d <= END),
    "ex-2022": lambda d: (d >= START) & (d <= END) & (d.dt.year != 2022),
    "2016-2023": lambda d: (d >= ERA2) & (d <= END),
    "2010-2015 (no verdict)": lambda d: (d >= START) & (d < ERA2),
    "2022 alone (no verdict)": lambda d: d.dt.year == 2022,
    "ex-2022-H2 seam (no verdict)": lambda d: (d >= START) & (d <= END) & ~((d >= SEAM[0]) & (d <= SEAM[1])),
}


def ev_vs_pl(df: pd.DataFrame, ycol: str, ev_kind: str = "event", mask=None, fe: bool = True):
    x = df[df["kind"].isin([ev_kind, "placebo"])].copy()
    if mask is not None:
        x = x[mask(x)]
    x = x[np.isfinite(x[ycol])]
    x["event"] = (x["kind"] == ev_kind).astype(float)
    if x["event"].sum() < 3:
        return float("nan"), float("nan"), int(x["event"].sum()), int(len(x) - x["event"].sum()), float("nan"), float("nan")
    bcoef, t = hac(x[ycol].to_numpy(float), design(x, fe))
    return (bcoef, t, int(x["event"].sum()), int(len(x) - x["event"].sum()),
            float(x.loc[x.event == 1, ycol].mean()), float(x.loc[x.event == 0, ycol].mean()))


out()
out("## K1 / K2 — event − placebo, OLS with hold-length FE, NW(5); r and cost in bp of X_Q")
out()
out("| sample | n ev / pl | r event / placebo mean | **r: ev − pl (t), FE** | no-FE (t) | c₁ (1× quoted RT) | 2·c₁ | K1 | K2 |")
out("|---|---|---|---|---|---|---|---|---|")
verdict_lines = {}
for name, msk in SUBS.items():
    bcoef, t, ne, npl, me, mp = ev_vs_pl(M, "r", mask=lambda x, msk=msk: msk(x["D"]))
    b0, t0, *_ = ev_vs_pl(M, "r", mask=lambda x, msk=msk: msk(x["D"]), fe=False)
    ev = M[(M.kind == "event") & msk(M["D"])]
    c1 = float((ev["c_spread"] + ev["c_other"]).mean())
    if name.startswith("2016"):
        k1 = "PASS" if bcoef > 0 else "KILL"
    elif "no verdict" in name:
        k1 = "—"
    else:
        k1 = "PASS" if (bcoef > 0 and t >= 2) else "KILL"
    k2 = ("PASS" if bcoef >= 2 * c1 else "KILL") if name in ("whole 2010-2023", "ex-2022") else "—"
    verdict_lines[name] = (bcoef, t, k1, k2, c1)
    out(f"| {name} | {ne} / {npl} | {f(me)} / {f(mp)} | **{f(bcoef)} ({f(t)})** | {f(b0)} ({f(t0)}) | {c1:.2f} | "
        f"{2 * c1:.2f} | {k1} | {k2} |")

out()
out("Reported lines (no verdict), whole sample unless stated, FE regression:")
out()
out("| line | n ev / pl | ev − pl (t) |")
out("|---|---|---|")
for label, kind_mask in (("FOMC (scheduled) only", lambda x: (x.kind == "placebo") | ((x.kind == "event") & x.fomc)),
                         ("CPI only", lambda x: (x.kind == "placebo") | ((x.kind == "event") & x.cpi)),
                         ("adjacent-release events dropped", lambda x: (x.kind == "placebo") | ((x.kind == "event") & ~x.adj))):
    bcoef, t, ne, npl, *_ = ev_vs_pl(M[kind_mask(M)], "r")
    out(f"| r, {label} | {ne} / {npl} | {f(bcoef)} ({f(t)}) |")
for name in ("whole 2010-2023", "ex-2022"):
    bcoef, t, ne, npl, *_ = ev_vs_pl(M, "r", ev_kind="nfp", mask=lambda x, msk=SUBS[name]: msk(x["D"]))
    out(f"| r, NFP secondary, {name} | {ne} / {npl} | {f(bcoef)} ({f(t)}) |")
for name in ("whole 2010-2023", "ex-2022"):
    bcoef, t, ne, npl, *_ = ev_vs_pl(M, "r_unc", mask=lambda x, msk=SUBS[name]: msk(x["D"]))
    out(f"| r_unc (short E2 only), {name} | {ne} / {npl} | {f(bcoef)} ({f(t)}) |")
for era in ("pre-2016", "2016+"):
    bcoef, t, ne, npl, *_ = ev_vs_pl(M[M.era == era], "r")
    out(f"| r, era {era} | {ne} / {npl} | {f(bcoef)} ({f(t)}) |")

EV = M[M.kind == "event"].copy()
out()
out(f"Event cost split (whole, bp of X_Q, mean): quoted half spreads {EV['c_spread'].mean():.2f}, fees + ES "
    f"{EV['c_other'].mean():.2f}; E2 premium {1e4 * (EV['prem2'] / EV['XQ']).mean():.1f} bp, E1 premium "
    f"{1e4 * (EV['prem1'] / EV['XQ']).mean():.1f} bp; E2 bought back on {int(EV['buyback'].sum())} of {len(EV)} "
    f"events; hold sessions (E1→exit) distribution {EV['hold'].clip(upper=5).value_counts().sort_index().to_dict()}.")

# ------------------------------------------------------------------------------------------------ K3-K6 event-only book
years = (END - START).days / 365.25
EV = EV.sort_values("D")
net = {mm: (EV["r"] - mm * EV["c_spread"] - EV["c_other"]).to_numpy() for mm in (0, 1, 2, 3)}
epy = len(EV) / years


def sr(x):
    return float(x.mean() / x.std(ddof=1) * math.sqrt(epy))


n1 = net[1]
mean1, t1 = nw_mean(n1)
k = 0.10 / (n1.std(ddof=1) * math.sqrt(epy))
eq = np.r_[0.0, np.cumsum(n1 * k)]
mdd = float(np.max(np.maximum.accumulate(eq) - eq))
sk = skew(n1)
by_year = pd.Series(n1, index=EV["D"].dt.year.to_numpy()).groupby(level=0).sum()
pos_years = int((by_year > 0).sum())
tot = n1.sum()
top5 = float(np.sort(n1)[-5:].sum() / tot) if tot > 0 else float("nan")
out()
out("## K3–K6 — event-only book (one calendar per marked FOMC/CPI event, bp of X_Q), whole sample")
out()
out(f"Events {len(EV)} over {years:.2f} yr = {epy:.1f}/yr. Mean net 0×/1×/2×/3×: "
    + " / ".join(f"{net[mm].mean():+.2f}" for mm in (0, 1, 2, 3)) + " bp.")
k3 = "PASS" if (sr(net[1]) >= 0.5 and sr(net[2]) >= 0.3 and sr(net[3]) > 0) else "KILL"
k4 = "PASS" if t1 >= 3.0 else "KILL"
k5 = "PASS" if (mdd <= 0.15 and sk >= -2) else "KILL"
k6 = "PASS" if (np.isfinite(top5) and top5 <= 0.25 and pos_years >= 9 and sr(n1) >= 0.8) else "KILL"
out(f"- K3 (D2): SR 0×/1×/2×/3× " + " / ".join(f"{sr(net[mm]):+.2f}" for mm in (0, 1, 2, 3)) + f" → {k3}")
out(f"- K4 (D6): NW(5) t of net_1 mean {f(t1)} (mean {f(mean1)} bp) → {k4}")
cpi_shocks = {str(d.date()): float(n1[i] * k * 100) for i, d in enumerate(EV["D"])
              if str(d.date()) in ("2022-09-13", "2022-11-10")}
worst = EV.assign(n1=n1).nsmallest(5, "n1")
out(f"- K5 (D9): at 10 % vol target max drawdown {100 * mdd:.1f} %, skew {sk:+.2f} → {k5}. CPI shocks in vol-target %: "
    f"{ {kk: round(v, 2) for kk, v in cpi_shocks.items()} }; worst 5 events (bp): "
    + ", ".join(f"{r_.D.date()} {'FOMC' if r_.fomc else ''}{'CPI' if r_.cpi else ''} {r_.n1:+.1f}" for r_ in worst.itertuples()))
out(f"- K6 (D10): top-5 share {f(top5, 3)}, positive years {pos_years} of {len(by_year)}, SR 1× {sr(n1):+.2f} → {k6}")
out(f"  Year sums net_1 (bp): " + ", ".join(f"{y} {v:+.0f}" for y, v in by_year.items()))

# ------------------------------------------------------------------------------------------------ data honesty
out()
out("## Data-honesty lines (no verdict)")
out()
seam_n = M[M["seam"].astype(bool)]
out(f"1. Seam: marked windows with a snapshot in 2022-07-01..2022-12-30: {len(seam_n)} "
    f"(events {int((seam_n.kind == 'event').sum())}); K1 ex-2022-H2 is in the K1 table. |underlying_close − X_Q| on the "
    f"E2 entry call row, bp: OptionsDX p50 {M.loc[M.src.str.startswith('optionsdx'), 'und_bp'].median():.2f} / p95 "
    f"{M.loc[M.src.str.startswith('optionsdx'), 'und_bp'].quantile(0.95):.2f}; historicaldata.net p50 "
    f"{M.loc[M.src.str.startswith('historicaldata'), 'und_bp'].median():.2f} / p95 "
    f"{M.loc[M.src.str.startswith('historicaldata'), 'und_bp'].quantile(0.95):.2f}.")
fv = M[np.isfinite(M.get("fwd_vol", pd.Series(np.nan, index=M.index)))]
out("2. Londono–Samadi replication (forward vol of (E1, E2] at t₇, E1 7–13 days out; event − placebo, FE, NW 5):")
for name in ("whole 2010-2023", "ex-2022", "2016-2023", "2010-2015 (no verdict)"):
    bcoef, t, ne, npl, me, mp = ev_vs_pl(fv, "fwd_vol", mask=lambda x, msk=SUBS[name]: msk(x["D"]))
    out(f"   - {name}: n {ne} / {npl}, event {f(me)} vs placebo {f(mp)} vol pts, gap {f(bcoef)} (t {f(t)})")
for label, sel in (("FOMC", "fomc"), ("CPI", "cpi")):
    bcoef, t, ne, npl, *_ = ev_vs_pl(fv[(fv.kind == "placebo") | ((fv.kind == "event") & fv[sel])], "fwd_vol")
    out(f"   - {label} only, whole: n {ne} / {npl}, gap {f(bcoef)} (t {f(t)})")
out(f"3. Vendor-missing / unquoted windows are the K0 'not marked' counts; non-session SPXW expiries dropped "
    f"{len(non_session_exp)}.")

# ------------------------------------------------------------------------------------------------ verdict
out()
out("## Verdict lines (R2 (e), applied mechanically)")
k1_fail = any(v[2] == "KILL" for v in verdict_lines.values())
k2_fail = any(v[3] == "KILL" for v in verdict_lines.values())
out(f"K0 {'ok' if K0_OK else 'FAIL'}; K1 {'KILL' if k1_fail else 'PASS'}; K2 {'KILL' if k2_fail else 'PASS'}; "
    f"K3 {k3}; K4 {k4}; K5 {k5}; K6 {k6}")
rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024
out()
out(f"Wall {time.time() - T0:.0f} s; peak RSS {rss:.2f} GB.")
OUT.write_text("\n".join(lines) + "\n")
