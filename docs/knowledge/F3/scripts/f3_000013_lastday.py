"""F3-000013 (task RSI-PANEL-006 Part A) R3 — last-day SPXW put premium, every eligible weekday night 2010-2023.

Lead stand-in, NOT the engine, NOT a backtest, NOT a strategy, NOT a registered feature. Written AFTER the R1 card
(451243e) and the Critic's R2 KILL rules (7027838); it implements them verbatim and changes no constant.

Every read goes through ``src.data.store.Store.as_of`` on the main-checkout canonical store (snapshot 20163b17e003...,
the INFRA-A-000014 layer), as-of <= 2025-06-30 23:59:59 UTC. ``options_eod`` is read one SPXW series partition (one
expiry month) per call, only the ids of the needed expiries and of strikes within [0.93, 1.04] x the D SPX close (a
read filter only; the band itself uses the chain's own underlying_close), the slice cache cleared after every series.
Fields used: bid, ask, strike, cp_flag, underlying_close, delta, iv. NOT used (store.md INFRA-A-000014): close (vendor
LAST, stale), volume (unreliable), open_interest (absent on OptionsDX).

Run:  uv run python docs/knowledge/F3/scripts/f3_000013_lastday.py   ->  f3_000013_lastday_out.md (+ _nights.csv)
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
START, END = pd.Timestamp("2010-01-04"), pd.Timestamp("2023-12-28")
ERA2, ERA3 = pd.Timestamp("2016-02-23"), pd.Timestamp("2022-05-11")
SEAM = (pd.Timestamp("2022-07-01"), pd.Timestamp("2022-12-30"))
BAND = (0.98, 1.00)          # R1 item 2 (G0)
BAND_DEEP = (0.95, 0.98)     # R2 reported line (F3-OPT-K wing region), K/S in [0.95, 0.98)
CALL_BAND = (1.00, 1.02)     # G1
WING = 0.97                  # G2
READ_BAND = (0.93, 1.04)     # read filter only (x SPX close on D)
ES_SIDE_USD = 14.83          # costs-1.3.0 ES stand-in per ES contract per side
NW_LAGS = 5
STRESS = [pd.Timestamp("2018-02-05"), pd.Timestamp("2022-09-13"), pd.Timestamp("2022-11-10")]
STRESS_WIN = (pd.Timestamp("2020-02-24"), pd.Timestamp("2020-03-31"))
OUT = HERE / "f3_000013_lastday_out.md"
CSV = HERE / "f3_000013_nights.csv"

lines: list[str] = []


def out(s: str = "") -> None:
    lines.append(s)
    print(s, flush=True)


def fee_usd(prem: np.ndarray) -> np.ndarray:
    """sourced per-contract fee (R1 item 7): customer 0.36 / 0.45 + licence 0.17 + SPXW surcharge 0.13 + 0.05 + 0.65."""
    return np.where(np.asarray(prem) < 1.0, 0.36, 0.45) + 0.17 + 0.13 + 0.05 + 0.65


# ------------------------------------------------------------------------------------------------ statistics
def nw_mean(x, lags: int = NW_LAGS) -> tuple[float, float, int]:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 5:
        return float("nan"), float("nan"), n
    m = x.mean()
    e = x - m
    v = float(e @ e) / n
    for l in range(1, lags + 1):
        v += 2.0 * (1.0 - l / (lags + 1.0)) * float(e[l:] @ e[:-l]) / n
    return float(m), (float(m / math.sqrt(v / n)) if v > 0 else float("nan")), n


def ols_nw(y, x, lags: int = NW_LAGS):
    ok = np.isfinite(y) & np.isfinite(x)
    y, x = np.asarray(y, float)[ok], np.asarray(x, float)[ok]
    X = np.column_stack([np.ones(len(x)), x])
    XtXi = np.linalg.inv(X.T @ X)
    b = XtXi @ X.T @ y
    e = y - X @ b
    Xe = X * e[:, None]
    S = Xe.T @ Xe
    for l in range(1, lags + 1):
        G = Xe[l:].T @ Xe[:-l]
        S += (1.0 - l / (lags + 1.0)) * (G + G.T)
    V = XtXi @ S @ XtXi
    r2 = 1.0 - float(e @ e) / float(((y - y.mean()) ** 2).sum())
    return float(b[0]), float(b[1]), float(b[1] / math.sqrt(V[1, 1])), r2, len(y)


def skew(x) -> float:
    x = np.asarray(x, float)
    e = x - x.mean()
    return float(np.mean(e ** 3) / np.mean(e ** 2) ** 1.5)


def dd10(r, per_year: float) -> float:
    r = np.asarray(r, float)
    k = 0.10 / (r.std(ddof=1) * math.sqrt(per_year))
    eq = np.r_[0.0, np.cumsum(r * k)]
    return float(np.max(np.maximum.accumulate(eq) - eq))


def ann_sr(x, per_year: float) -> float:
    x = np.asarray(x, float)
    return float(x.mean() / x.std(ddof=1) * math.sqrt(per_year))


def f(x, d: int = 2) -> str:
    return "nan" if x is None or not np.isfinite(x) else f"{x:+.{d}f}"


# ------------------------------------------------------------------------------------------------ store
st = L.Store(STORE_ROOT, cache_mb=1536)
assert SNAPSHOT in st.snapshots(), f"snapshot {SNAPSHOT[:12]} not in the store registry"

# SPX RTH 1-minute bars: last bar close (X), its label, close of the 15:54 bar
b = st.as_of(CUTOFF, "SPX", ["close", "session_phase"], table="bars_1m")
et = pd.to_datetime(b["event_time"], utc=True)
assert (et <= CUTOFF).all()
keep = ((et >= pd.Timestamp("2009-12-01", tz="UTC")) & (et < pd.Timestamp("2024-02-01", tz="UTC"))
        & (b["session_phase"].astype(str) == "rth")).to_numpy()
b = b[keep]
loc = pd.to_datetime(b["event_time"], utc=True).dt.tz_convert(NY).dt.tz_localize(None)
spx = pd.DataFrame({"date": loc.dt.normalize().to_numpy(), "mod": (loc.dt.hour * 60 + loc.dt.minute).to_numpy(),
                    "close": b["close"].astype(float).to_numpy()}).sort_values(["date", "mod"])
del b, et, loc
g = spx.groupby("date")
X = g["close"].last()
XMOD = g["mod"].last()
X1554 = spx[spx["mod"] == 15 * 60 + 54].groupby("date")["close"].last()
del spx, g
SESS = pd.DatetimeIndex(X.index)
sess_set = set(SESS)

# ES.c.0 (from 2010-06-07) bars 15:54, 15:59, 16:00 NY + contract ids; ES.F for roll nights
c0 = st.as_of(CUTOFF, "ES.c.0", ["close", "contract_id"], table="bars_1m")
t = pd.to_datetime(c0["event_time"], utc=True).dt.tz_convert(NY).dt.tz_localize(None)
mod = (t.dt.hour * 60 + t.dt.minute).to_numpy()
sel = np.isin(mod, [954, 959, 960]) & (t < pd.Timestamp("2024-02-01")).to_numpy()
ES = pd.DataFrame({"date": t[sel].dt.normalize().to_numpy(), "mod": mod[sel],
                   "close": c0["close"].to_numpy(float)[sel], "cid": c0["contract_id"].to_numpy()[sel]})
del c0, t, mod, sel
ESP = {(r.date, r.mod): (r.close, r.cid) for r in ES.itertuples()}
del ES
st._cache.clear()
ESF: dict[str, dict] = {}
for i in st.instruments("bars_1m"):
    if not i.startswith("ES.F.") or pd.Timestamp(i[5:]) > pd.Timestamp("2024-06-30"):
        continue
    y = st.as_of(CUTOFF, i, ["close"], table="bars_1m")
    ty = pd.to_datetime(y["event_time"], utc=True).dt.tz_convert(NY).dt.tz_localize(None)
    my = (ty.dt.hour * 60 + ty.dt.minute).to_numpy()
    s2 = np.isin(my, [959, 960])
    ESF[i] = {(d, m_): c for d, m_, c in zip(ty[s2].dt.normalize(), my[s2], y["close"].to_numpy(float)[s2])}
    st._cache.clear()

# releases
m = st.as_of(CUTOFF, ["MACRO.FOMC", "MACRO.CPI", "MACRO.NFP"], ["event_ts", "scheduled"], table="macro_events")
REL_D = set(pd.to_datetime(m["event_ts"], utc=True).dt.tz_convert(NY).dt.tz_localize(None).dt.normalize())

# expiry sets from instrument NAMES
ids_w = [i for i in st.instruments("options_eod") if i.startswith("SPXO.SPXW.")]
ids_am = [i for i in st.instruments("options_eod") if i.startswith("SPXO.SPX.")]
AM = {pd.Timestamp(i.split(".")[2]) for i in ids_am}
ids_by_exp: dict[pd.Timestamp, list[tuple[str, str, float]]] = defaultdict(list)
for i in ids_w:
    p = i.split(".")
    e = pd.Timestamp(p[2])
    if pd.Timestamp("2010-01-01") <= e <= pd.Timestamp("2024-01-31"):
        ids_by_exp[e].append((i, p[3], float(".".join(p[4:]))))
EXPW = set(ids_by_exp)

# eligible nights (R1 item 1)
NIGHTS = []
for D in SESS[(SESS >= START) & (SESS <= END)]:
    E = D + pd.Timedelta(days=1)
    if E in sess_set and E in EXPW and E not in AM:
        NIGHTS.append((D, E))
excl_am = sum(1 for D in SESS[(SESS >= START) & (SESS <= END)]
              if (D + pd.Timedelta(days=1)) in sess_set and (D + pd.Timedelta(days=1)) in AM)
out("# F3-000013 R3 output — last-day SPXW put premium (task RSI-PANEL-006 Part A)")
out()
out(f"Snapshot `{SNAPSHOT}` (asserted in Store.snapshots()), Store.as_of only, as-of {CUTOFF}. Rules: R1 451243e, "
    f"R2 7027838. UNVALIDATED (rule 6).")
out(f"SPX sessions {SESS[0].date()}..{SESS[-1].date()} ({len(SESS)}); SPXW expiries {len(EXPW)}; AM-monthly dates "
    f"{len(AM)}; eligible nights {len(NIGHTS)} (D+1 = AM-monthly date, excluded: {excl_am}).")

# ------------------------------------------------------------------------------------------------ quotes
by_series: dict[str, list] = defaultdict(list)
for D, E in NIGHTS:
    by_series[f"{E.year}-{E.month:02d}"].append((D, E))
FIELDS = ["bid", "ask", "strike", "cp_flag", "underlying_close", "delta", "iv"]
Q: dict[pd.Timestamp, pd.DataFrame] = {}      # E -> rows dated D (that night's chain)
UND_E: dict[pd.Timestamp, float] = {}         # E -> median underlying_close of the E-expiry rows dated E
SRC: dict[pd.Timestamp, str] = {}
n_rows = 0
for key in sorted(by_series):
    nights = by_series[key]
    ids = []
    for D, E in nights:
        xd = X.get(D, np.nan)
        ids += [i for i, cp, k in ids_by_exp[E] if READ_BAND[0] * xd <= k <= READ_BAND[1] * xd]
    if not ids:
        continue
    df = st.as_of(CUTOFF, ids, FIELDS, table="options_eod")
    n_rows += len(df)
    ev = pd.to_datetime(df["event_time"], utc=True)
    av = pd.to_datetime(df["available_ts"], utc=True)
    assert (ev <= CUTOFF).all() and (av <= CUTOFF).all(), "K0-b: row after cutoff"
    date = ev.dt.tz_localize(None).dt.normalize()
    assert ((av - date.dt.tz_localize("UTC")) >= pd.Timedelta(days=1)).all(), "K0-b: EOD row visible on its own day"
    d = pd.DataFrame({"date": date.to_numpy(),
                      "exp": pd.to_datetime(df["instrument_id"].str.split(".").str[2]).to_numpy(),
                      "cp": df["cp_flag"].astype(str).to_numpy(), "K": df["strike"].astype(float).to_numpy(),
                      "bid": pd.to_numeric(df["bid"], errors="coerce").to_numpy(),
                      "ask": pd.to_numeric(df["ask"], errors="coerce").to_numpy(),
                      "und": pd.to_numeric(df["underlying_close"], errors="coerce").to_numpy(),
                      "delta": pd.to_numeric(df["delta"], errors="coerce").to_numpy(),
                      "iv": pd.to_numeric(df["iv"], errors="coerce").to_numpy(),
                      "src": df["source"].astype(str).to_numpy()})
    del df
    for D, E in nights:
        de = d[d["exp"] == E]
        Q[E] = de[de["date"] == D].reset_index(drop=True)
        xe = de[de["date"] == E]
        if len(xe):
            UND_E[E] = float(xe["und"].median())
    st._cache.clear()
out(f"options_eod rows read (needed SPXW expiries, strikes in [0.93, 1.04] x X_D): {n_rows:,}")


# ------------------------------------------------------------------------------------------------ per night
def b76_delta_fallback(mid, S, K, call):
    ta = 1.0 / 365.0
    iv = L.implied_vol(np.asarray(mid, float), S, np.asarray(K, float), ta, call)
    dl = np.array([L.b76_delta(S, k, ta, s, call) if np.isfinite(s) else (-1.0 if (not call and k > S) else 0.0)
                   for k, s in zip(np.atleast_1d(K), np.atleast_1d(iv))]) if np.size(K) else np.array([])
    if call:
        dl = np.where(np.isfinite(iv), dl, np.where(np.atleast_1d(K) < S, 1.0, 0.0))
    return dl


def leg_set(x: pd.DataFrame, lo: float, hi: float, S: float, cp: str, hi_closed: bool = True):
    r = x[(x["cp"] == cp) & (x["bid"] > 0)]
    mny = r["K"] / S
    r = r[(mny >= lo) & ((mny <= hi) if hi_closed else (mny < hi))].copy()
    if r.empty:
        return r, 0
    ok = r["delta"].between(-1, 0, inclusive="neither") if cp == "P" else r["delta"].between(0, 1, inclusive="neither")
    ok = ok & r["delta"].notna()
    nfb = int((~ok).sum())
    if nfb:
        mid = np.where(r["ask"] > 0, 0.5 * (r["bid"] + r["ask"]), r["bid"])
        fb = b76_delta_fallback(mid[~ok.to_numpy()], S, r["K"].to_numpy()[~ok.to_numpy()], cp == "C")
        r.loc[~ok, "delta"] = fb
    r["hs"] = np.where(r["ask"] > r["bid"], 0.5 * (r["ask"] - r["bid"]), np.where(r["bid"] >= 3.0, 0.10, 0.05))
    r["ask_missing"] = ~(r["ask"] > 0)
    return r, nfb


def book(r: pd.DataFrame, XE: float, ref: float, call: bool):
    pay = np.maximum(XE - r["K"], 0.0) if call else np.maximum(r["K"] - XE, 0.0)
    return pay.to_numpy()


rows = []
for D, E in NIGHTS:
    rec = dict(D=D, E=E, wd=E.day_name()[:3], era=("1:2010-16" if D < ERA2 else ("2:2016-22" if D < ERA3 else "3:2022-23")),
               seam=SEAM[0] <= D <= SEAM[1], rel=E in REL_D, covered=False, why="")
    x = Q.get(E)
    if x is None or x.empty:
        rec["why"] = "no_chain_on_D"; rows.append(rec); continue
    if D not in X.index or E not in X.index:
        rec["why"] = "no_spx_close"; rows.append(rec); continue
    S = float(x["und"].median())
    XE, XD = float(X[E]), float(X[D])
    p, nfb = leg_set(x, BAND[0], BAND[1], S, "P")
    if p.empty:
        rec["why"] = "no_put_bid_in_band"; rows.append(rec); continue
    rec.update(covered=True, S=S, XD=XD, XE=XE, xmod=int(XMOD[E]), und_E=UND_E.get(E, np.nan), src=str(p["src"].iloc[0]),
               k=len(p), nfb=nfb, npair=len(p))
    pay = book(p, XE, S, False)
    dl = p["delta"].to_numpy()
    bid = p["bid"].to_numpy()
    h = float(dl.sum())                                  # hedge units: P&L = h (X_E - ref)
    rec["bid"] = float(bid.sum())
    rec["unh"] = float((bid - pay).sum())
    rec["n"] = rec["unh"] + h * (XE - S)                 # H-chain, at the bid
    rec["eq"] = float(np.mean((bid - pay + dl * (XE - S)) / bid))
    rec["stale"] = -h * (XD - S)
    rec["hs"] = float(p["hs"].sum())
    rec["ask_missing"] = int(p["ask_missing"].sum())
    rec["fees"] = float(fee_usd(bid).sum()) / 100.0
    rec["fees130"] = 1.30 * len(p) / 100.0
    rec["es"] = abs(h) * 100.0 / 50.0 * 2.0 * ES_SIDE_USD / 100.0
    rec["h"] = h
    # H-ES
    ent, ex_ = ESP.get((D, 960)), ESP.get((E, 959))
    if ent is not None and ex_ is not None:
        if ent[1] == ex_[1]:
            rec["n_es"] = rec["unh"] + h * (ex_[0] - ent[0])
        else:
            cand = [c for c, mp in ESF.items() if mp.get((D, 960)) == ent[0] and (E, 959) in mp]
            rec["n_es"] = rec["unh"] + h * (ESF[cand[0]][(E, 959)] - ent[0]) if cand else np.nan
            rec["roll"] = True
    else:
        rec["n_es"] = np.nan
    e5 = ESP.get((D, 959)), ESP.get((D, 954))
    rec["es5"] = e5[0][0] - e5[1][0] if (e5[0] and e5[1] and e5[0][1] == e5[1][1]) else np.nan
    rec["spx5"] = XD - float(X1554.get(D, np.nan))
    # deeper band [0.95, 0.98)
    pdp, _ = leg_set(x, BAND_DEEP[0], BAND_DEEP[1], S, "P", hi_closed=False)
    if not pdp.empty:
        pay2 = book(pdp, XE, S, False)
        rec["deep_bid"] = float(pdp["bid"].sum())
        rec["deep_n"] = float((pdp["bid"] - pay2 + pdp["delta"] * (XE - S)).sum())
        rec["deep_hs"] = float(pdp["hs"].sum())
        rec["deep_fees"] = float(fee_usd(pdp["bid"]).sum()) / 100.0
        rec["deep_es"] = abs(float(pdp["delta"].sum())) * 100.0 / 50.0 * 2.0 * ES_SIDE_USD / 100.0
        rec["deep_k"] = len(pdp)
        rec["deep_unh"] = float((pdp["bid"] - pay2).sum())
        hq = float(pdp["delta"].sum())
        if rec.get("n_es") is not None and np.isfinite(rec.get("n_es", np.nan)):
            rec["deep_n_es"] = rec["deep_unh"] + hq * ((rec["n_es"] - rec["unh"]) / h if h != 0 else np.nan)
    # F2-000010 parity-basis lag: F_par = K + C_mid - P_mid at the two-sided strike nearest S (1-day, r - q ~ 0)
    tw = x[(x["bid"] > 0) & (x["ask"] > 0)]
    pv = tw.assign(mid=0.5 * (tw["bid"] + tw["ask"])).pivot_table(index="K", columns="cp", values="mid", aggfunc="first")
    if {"C", "P"} <= set(pv.columns):
        pv = pv[["C", "P"]].dropna()
        if len(pv):
            k0 = float(pv.index[np.argmin(np.abs(pv.index - S))])
            rec["fpar_basis"] = k0 + float(pv.loc[k0, "C"] - pv.loc[k0, "P"]) - S
    # G1: + calls [1.00, 1.02]
    c, _ = leg_set(x, CALL_BAND[0], CALL_BAND[1], S, "C")
    payc = book(c, XE, S, True) if not c.empty else np.array([])
    hc = float(c["delta"].sum()) if not c.empty else 0.0
    rec["g1_bid"] = rec["bid"] + (float(c["bid"].sum()) if not c.empty else 0.0)
    rec["g1_n"] = rec["n"] + (float((c["bid"] - payc).sum()) + hc * (XE - S) if not c.empty else 0.0)
    rec["g1_hs"] = rec["hs"] + (float(c["hs"].sum()) if not c.empty else 0.0)
    rec["g1_fees"] = rec["fees"] + (float(fee_usd(c["bid"]).sum()) / 100.0 if not c.empty else 0.0)
    rec["g1_es"] = abs(h + hc) * 100.0 / 50.0 * 2.0 * ES_SIDE_USD / 100.0
    rec["g1_k"] = len(p) + len(c)
    # G2: + one long put per short put at the strike nearest 0.97 S, at the ask
    w = x[(x["cp"] == "P") & (x["ask"] > 0)]
    if not w.empty:
        wr = w.iloc[int(np.argmin(np.abs(w["K"].to_numpy() / S - WING)))]
        if abs(wr["K"] / S - WING) <= 0.005:
            wd_ = wr["delta"] if (pd.notna(wr["delta"]) and -1 < wr["delta"] < 0) else float(
                b76_delta_fallback(np.array([0.5 * (wr["ask"] + max(wr["bid"], 0) if pd.notna(wr["bid"]) else wr["ask"])]),
                                   S, np.array([wr["K"]]), False)[0])
            kq = len(p)
            payw = max(wr["K"] - XE, 0.0)
            hw = h - kq * wd_
            rec["g2_n"] = rec["unh"] + kq * (payw - wr["ask"]) + hw * (XE - S)
            wbid = wr["bid"] if pd.notna(wr["bid"]) and wr["bid"] > 0 else 0.0
            rec["g2_hs"] = rec["hs"] + kq * 0.5 * (wr["ask"] - wbid)
            rec["g2_fees"] = rec["fees"] + kq * float(fee_usd(np.array([wr["ask"]]))[0]) / 100.0
            rec["g2_es"] = abs(hw) * 100.0 / 50.0 * 2.0 * ES_SIDE_USD / 100.0
            rec["g2_k"] = 2 * kq
            rec["g2_bid"] = rec["bid"]
    rows.append(rec)

N = pd.DataFrame(rows)
N.to_csv(CSV, index=False)
C = N[N["covered"]].copy()
C["g"] = C["n"] + C["hs"]
C["net1"] = C["n"] - C["fees"] - C["es"]
C["r"] = 1e4 * C["net1"] / (C["k"] * C["S"])
for mlt in (2, 3):
    C[f"net{mlt}"] = C["g"] - mlt * C["hs"] - C["fees"] - C["es"]

# ------------------------------------------------------------------------------------------------ K0
out()
out("## K0")
out()
yrs = N.groupby(N["D"].dt.year).agg(eligible=("covered", "size"), covered=("covered", "sum"))
yrs["coverage"] = yrs["covered"] / yrs["eligible"]
kpy = C.groupby(C["D"].dt.year)["k"].median()
out("| year | eligible nights | covered | coverage | median puts / night |")
out("|---|---|---|---|---|")
for y_, r_ in yrs.iterrows():
    out(f"| {y_} | {int(r_['eligible'])} | {int(r_['covered'])} | {r_['coverage']:.3f} | {kpy.get(y_, float('nan')):.0f} |")
tot_cov = len(C) / len(N)
out(f"| **all** | {len(N)} | {len(C)} | **{tot_cov:.3f}** | {C['k'].median():.0f} |")
out()
out("Eligible nights by era × weekday of E: " + str(N.groupby(["era", "wd"]).size().to_dict()))
out(f"Uncovered reasons: {N.loc[~N['covered'], 'why'].value_counts().to_dict()}")
out(f"K0-a coverage 2010-2023 = {tot_cov:.3f} -> {'ok' if tot_cov >= 0.8 else 'FAIL'}; 2017-2023 = "
    f"{(C['D'] >= '2017-01-01').sum() / (N['D'] >= '2017-01-01').sum():.3f}")
out("K0-b causality: asserted on every read (no row after cutoff; every EOD row visible >= 1 day after its session) -> ok")
bad_mod = (~C["xmod"].isin([960, 780])).mean()
out(f"K0-c settlement rule: X_E = close of the last rth SPX bar on E; label 16:00 on {(C['xmod'] == 960).mean():.4f}, "
    f"13:00 on {(C['xmod'] == 780).mean():.4f}, other {bad_mod:.4f} of covered nights -> {'ok' if bad_mod <= 0.02 else 'STOP'}")
de = 1e4 * (C["XE"] - C["und_E"]) / C["XE"]
for s_, grp in C.assign(de=de).groupby(C["src"]):
    v = grp["de"].dropna()
    out(f"  X_E − und_E (bp), source {s_}: n {len(v)}, p50 {v.median():+.2f}, p50|.| {v.abs().median():.2f}, "
        f"p95|.| {v.abs().quantile(0.95):.2f}, max|.| {v.abs().max():.1f}")
out(f"  E-expiry rows dated E missing (und_E nan) on {C['und_E'].isna().sum()} nights")
C["e"] = C["S"] - C["XD"]
out("K0-d lag diagnostic e_D = S_D − X_D (chain underlying_close minus the last rth SPX bar on D), index points:")
for s_, grp in [("all", C)] + list(C.groupby("src")):
    a, b1, tb, r2, n_ = ols_nw(grp["e"].to_numpy(), grp["es5"].to_numpy())
    a2, b2, tb2, r22, n2 = ols_nw(grp["e"].to_numpy(), grp["spx5"].to_numpy())
    eb = (1e4 * grp["e"] / grp["XD"]).abs()
    out(f"  {s_}: on ES 15:54->15:59 move slope {b1:+.3f} (NW t {tb:+.1f}, R² {r2:.3f}, n {n_}); on SPX 15:54->close "
        f"move slope {b2:+.3f} (t {tb2:+.1f}, R² {r22:.3f}); |e_D| p50 {eb.median():.2f} bp, p95 {eb.quantile(0.95):.2f} bp")
out("K0-d (F2-000010 object) parity basis F_par − S_D at the ATM strike of the expiring chain, index points:")
for s_, grp in [("all", C)] + list(C.groupby("src")):
    a, b1, tb, r2, n_ = ols_nw(grp["fpar_basis"].to_numpy(), grp["es5"].to_numpy())
    a3, b3, tb3, r23, n3 = ols_nw((grp["fpar_basis"] + grp["e"]).to_numpy(), grp["es5"].to_numpy())
    out(f"  {s_}: F_par − S_D on ES 15:54->15:59 move slope {b1:+.3f} (NW t {tb:+.1f}, R² {r2:.3f}, n {n_}); "
        f"F_par − X_D slope {b3:+.3f} (t {tb3:+.1f}, R² {r23:.3f})")
out(f"K0-e delta fallback: {int(C['nfb'].sum())} of {int(C['k'].sum())} sold puts ({C['nfb'].sum() / C['k'].sum():.4f}) -> "
    f"{'ok' if C['nfb'].sum() / C['k'].sum() <= 0.2 else 'STOP'}; ask missing on {int(C['ask_missing'].sum())} puts "
    f"(1-tick half spread)")
out(f"H-ES available on {C['n_es'].notna().sum()} of {len(C)} covered nights (ES.c.0 starts 2010-06-07; roll nights "
    f"{int(C.get('roll', pd.Series(dtype=bool)).fillna(False).sum())})")

# ------------------------------------------------------------------------------------------------ K1-K5
SAMPLES = {
    "2010-2023": (C["D"] >= "2010-01-01"),
    "2017-2023": (C["D"] >= "2017-01-01"),
    "2020-2023 (clause reading)": (C["D"] >= "2020-01-01"),
    "2022-2023 (clause reading)": (C["D"] >= "2022-01-01"),
    "ex-2020": (C["D"].dt.year != 2020),
    "ex-2022": (C["D"].dt.year != 2022),
    "ex-seam": ~C["seam"],
    "era 2010-01..2016-02": (C["era"] == "1:2010-16"),
    "era 2016-02..2022-05": (C["era"] == "2:2016-22"),
    "era 2022-05..2023": (C["era"] == "3:2022-23"),
    "release nights (E = FOMC/CPI/NFP)": C["rel"],
    "non-release nights": ~C["rel"],
}
YEARS = {"2010-2023": 14.0, "2017-2023": 7.0}


def ratio_line(s: pd.DataFrame, num: str, den: str = "bid"):
    v = s[[num, den]].dropna()
    R = v[num].sum() / v[den].sum()
    _, t_, n_ = nw_mean(v[num].to_numpy())
    return R, t_, n_


out()
out("## K1 / K2 (G0, one lot per strike; ratios over Σ bid; t = NW(5) t of the per-night dollar mean)")
out()
out("| sample | nights | Σ bid (pts) | **R H-chain (t)** | R H-ES (t) | R unhedged (t) | stale term / Σbid | equal-wt (t) | "
    "m0 = Σg/Σc | net_1 / Σbid (t) |")
out("|---|---|---|---|---|---|---|---|---|---|")
RES = {}
for name, msk in SAMPLES.items():
    s = C[msk]
    if len(s) < 10:
        continue
    R, t_, n_ = ratio_line(s, "n")
    Re, te, ne = ratio_line(s, "n_es")
    Ru, tu, _ = ratio_line(s, "unh")
    eqm, eqt, _ = nw_mean(s["eq"].to_numpy())
    m0 = s["g"].sum() / (s["hs"] + s["fees"] + s["es"]).sum()
    Rn, tn, _ = ratio_line(s, "net1")
    RES[name] = dict(R=R, t=t_, Re=Re, te=te, m0=m0, Rn=Rn, tn=tn, n=n_)
    out(f"| {name} | {n_} | {s['bid'].sum():,.0f} | **{f(R, 4)} ({f(t_)})** | {f(Re, 4)} ({f(te)}, n {ne}) | "
        f"{f(Ru, 4)} ({f(tu)}) | {f(s['stale'].sum() / s['bid'].sum(), 4)} | {f(eqm, 4)} ({f(eqt)}) | {m0:.2f} | "
        f"{f(Rn, 4)} ({f(tn)}) |")
out()
w = C[C["D"] >= "2010-01-01"]
tot = (w["hs"].sum(), w["fees"].sum(), w["es"].sum(), w["fees130"].sum())
out(f"Cost split 2010-2023 (pts, one lot per strike, all nights): gross at mid Σg {w['g'].sum():,.1f}; half spread "
    f"{tot[0]:,.1f}, sourced fees {tot[1]:,.1f} (costs-1.3.0 1.30 USD: {tot[3]:,.1f}), ES round trip {tot[2]:,.1f}; "
    f"Σ bid {w['bid'].sum():,.1f}; mean bid per put {w['bid'].sum() / w['k'].sum():.3f}, mean half spread per put "
    f"{w['hs'].sum() / w['k'].sum():.3f}")
for name in ("2010-2023", "2017-2023"):
    s = C[SAMPLES[name]]
    out(f"m0 with costs-1.3.0 fee 1.30 instead of sourced, {name}: {s['g'].sum() / (s['hs'] + s['fees130'] + s['es']).sum():.2f}; "
        f"m0 without the ES leg: {s['g'].sum() / (s['hs'] + s['fees']).sum():.2f}")
# deeper band
s = C[C["deep_bid"].notna()]
for name, msk in (("2010-2023", s["D"] >= "2010-01-01"), ("2017-2023", s["D"] >= "2017-01-01")):
    v = s[msk]
    R_, t_, n_ = ratio_line(v, "deep_n", "deep_bid")
    gq = v["deep_n"] + v["deep_hs"]
    cq = v["deep_hs"] + v["deep_fees"] + v["deep_es"]
    nq = v["deep_n"] - v["deep_fees"] - v["deep_es"]
    rq = (1e4 * nq / (v["deep_k"] * v["S"])).to_numpy()
    pyq = len(v) / YEARS[name]
    out(f"Deeper 1-day band [0.95, 0.98) H-chain (R2 reported line, no verdict; cost / tail sub-lines added by the Lead after R3), {name}: R {f(R_, 4)} (t {f(t_)}, "
        f"nights {n_}, Σ bid {v['deep_bid'].sum():,.1f}, mean bid/put {v['deep_bid'].sum() / v['deep_k'].sum():.3f}, mean "
        f"half spread/put {v['deep_hs'].sum() / v['deep_k'].sum():.3f}); m0 {gq.sum() / cq.sum():.2f}; net_1 Σ {nq.sum():+.1f} "
        f"pts (t {f(nw_mean(nq.to_numpy())[1])}); net_1 / Σbid {nq.sum() / v['deep_bid'].sum():+.4f}; skew {skew(rq):+.2f}; "
        f"DD10 {100 * dd10(rq, pyq):.1f} %")

sq = C[C["deep_bid"].notna()].copy()
sq["nq"] = sq["deep_n"] - sq["deep_fees"] - sq["deep_es"]
out("Deeper band robustness (H-chain R at the bid (t) | net_1 / Σbid (t)):")
for name, msk in (("ex-2020", sq["D"].dt.year != 2020), ("ex-2022", sq["D"].dt.year != 2022),
                  ("ex-2020-02..04", ~((sq["D"] >= "2020-02-01") & (sq["D"] < "2020-05-01"))),
                  ("era 2010-01..2016-02", sq["era"] == "1:2010-16"), ("era 2016-02..2022-05", sq["era"] == "2:2016-22"),
                  ("era 2022-05..2023", sq["era"] == "3:2022-23"), ("2020-2023", sq["D"] >= "2020-01-01"),
                  ("2022-2023", sq["D"] >= "2022-01-01"), ("non-release nights", ~sq["rel"])):
    v = sq[msk]
    R_, t_, n_ = ratio_line(v, "deep_n", "deep_bid")
    Rn_, tn_, _ = ratio_line(v, "nq", "deep_bid")
    out(f"  {name}: R {f(R_, 4)} ({f(t_)}) | net_1 {f(Rn_, 4)} ({f(tn_)}), nights {n_}")
for name, msk in (("2010-2023", sq["D"] >= "2010-01-01"), ("2017-2023", sq["D"] >= "2017-01-01")):
    v = sq[msk].sort_values("D")
    Ru_, tu_, _ = ratio_line(v, "deep_unh", "deep_bid")
    Re_, te_, ne_ = ratio_line(v, "deep_n_es", "deep_bid")
    pyq = len(v) / YEARS[name]
    nq2 = v["deep_n"] + v["deep_hs"] - 2 * v["deep_hs"] - v["deep_fees"] - v["deep_es"]
    nq3 = v["deep_n"] + v["deep_hs"] - 3 * v["deep_hs"] - v["deep_fees"] - v["deep_es"]
    out(f"  {name}: unhedged R {f(Ru_, 4)} ({f(tu_)}); H-ES R {f(Re_, 4)} ({f(te_)}, n {ne_}); SR net_1/2/3 "
        f"{ann_sr(v['nq'] / (v['deep_k'] * v['S']), pyq):+.2f} / {ann_sr(nq2 / (v['deep_k'] * v['S']), pyq):+.2f} / "
        f"{ann_sr(nq3 / (v['deep_k'] * v['S']), pyq):+.2f}; median puts/night {v['deep_k'].median():.0f}")
tot_q = sq["nq"].sum()
out(f"  top-5 nights' share of Σ net_1 (2010-2023): {sq['nq'].nlargest(5).sum() / tot_q:.2f}; years positive at net_1 "
    f"{int((sq.groupby(sq['D'].dt.year)['nq'].sum() > 0).sum())} of {sq['D'].dt.year.nunique()}; by year: "
    + ", ".join(f"{y_} {v_:+.0f}" for y_, v_ in sq.groupby(sq["D"].dt.year)["nq"].sum().items()))
out()
out("## K3–K5 (G0 per-night r_D = net_1 per put in bp of S_D)")
out()
for name in ("2010-2023", "2017-2023"):
    s = C[SAMPLES[name]].sort_values("D")
    py = len(s) / YEARS[name]
    r_ = s["r"].to_numpy()
    sr = {mm: ann_sr(s[f"net{mm}"] / (s["k"] * s["S"]), py) for mm in (1, 2, 3)}
    sr0 = ann_sr(s["g"] / (s["k"] * s["S"]), py)
    mt = nw_mean(s["net1"].to_numpy())
    out(f"**{name}** ({len(s)} nights, {py:.1f}/yr): skew {skew(r_):+.2f}, DD10 {100 * dd10(r_, py):.1f} %, "
        f"SR 0x/1x/2x/3x {sr0:+.2f} / {sr[1]:+.2f} / {sr[2]:+.2f} / {sr[3]:+.2f}; net_3 mean "
        f"{s['net3'].mean():+.3f} pts/night; D6 NW t of net_1 {mt[1]:+.2f}; years positive at net_1 "
        f"{int((s.groupby(s['D'].dt.year)['net1'].sum() > 0).sum())} of {s['D'].dt.year.nunique()}")
s = C.sort_values("D")
py = len(s) / 14.0
k10 = 0.10 / (s["r"].std(ddof=1) * math.sqrt(py))
st_rows = s[s["D"].isin(STRESS) | s["E"].isin(STRESS) | ((s["D"] >= STRESS_WIN[0]) & (s["D"] <= STRESS_WIN[1]))]
out()
out("Stress nights (2010-2023 vol-target scale; r in bp of S per put, % = share of vol-target capital):")
out()
out("| D → E | X_E/S−1 | puts | n (pts) | r (bp) | % capital |")
out("|---|---|---|---|---|---|")
for r_ in st_rows.itertuples():
    out(f"| {r_.D.date()} → {r_.E.date()} | {100 * (r_.XE / r_.S - 1):+.2f} % | {int(r_.k)} | {r_.n:+.2f} | {r_.r:+.1f} | "
        f"{100 * k10 * r_.r:+.2f} % |")
for sd in STRESS:
    if not ((s["D"] == sd) | (s["E"] == sd)).any():
        out(f"| {sd.date()} | not an eligible night as D or E (weekday / expiry grid) | | | | |")
out()
out("Worst 5 nights (2010-2023): " + "; ".join(
    f"{r_.D.date()}→{r_.E.date()} r {r_.r:+.1f} bp ({100 * k10 * r_.r:+.1f} %), move {100 * (r_.XE / r_.S - 1):+.2f} %"
    for r_ in s.nsmallest(5, "r").itertuples()))
ys = s.groupby(s["D"].dt.year).agg(nights=("n", "size"), n=("n", "sum"), net1=("net1", "sum"), bid=("bid", "sum"))
out()
out("| year | nights | Σ n H-chain (pts) | Σ net_1 (pts) | Σ bid | R |")
out("|---|---|---|---|---|---|")
for y_, r_ in ys.iterrows():
    out(f"| {y_} | {int(r_['nights'])} | {r_['n']:+.1f} | {r_['net1']:+.1f} | {r_['bid']:.1f} | {r_['n'] / r_['bid']:+.4f} |")

# G1 / G2
out()
out("## G1 (straddle) / G2 (0.97 same-expiry wing), reported (R2: cannot rescue a G0 K1 failure)")
for gname in ("g1", "g2"):
    v = C[C[f"{gname}_n"].notna()].sort_values("D")
    for name, msk in (("2010-2023", v["D"] >= "2010-01-01"), ("2017-2023", v["D"] >= "2017-01-01")):
        s = v[msk]
        R_, t_, n_ = ratio_line(s, f"{gname}_n", f"{gname}_bid")
        gg = s[f"{gname}_n"] + s[f"{gname}_hs"]
        cc = s[f"{gname}_hs"] + s[f"{gname}_fees"] + s[f"{gname}_es"]
        net = s[f"{gname}_n"] - s[f"{gname}_fees"] - s[f"{gname}_es"]
        rr = (1e4 * net / (s[f"{gname}_k"] * s["S"])).to_numpy()
        py = len(s) / YEARS[name]
        out(f"- {gname.upper()} {name}: nights {n_}, R (n / Σ short bid) {f(R_, 4)} (t {f(t_)}), m0 {gg.sum() / cc.sum():.2f}, "
            f"net_1 Σ {net.sum():+.1f} pts (t {f(nw_mean(net.to_numpy())[1])}), skew {skew(rr):+.2f}, DD10 {100 * dd10(rr, py):.1f} %")

ru = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024
out()
out(f"Wall {time.time() - T0:.0f} s, peak RSS {ru:.2f} GB. Per-night table: `{CSV.name}`.")
OUT.write_text("\n".join(lines) + "\n")
