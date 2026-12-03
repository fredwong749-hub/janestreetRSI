"""Shared Phase-2 machinery of task F3-PANEL-005 (debate 6 F3-000006, debate 7 F3-000007). Lead stand-in, NOT a backtest,
NOT the engine, NOT a strategy, NOT a registered feature. Written AFTER the R1 cards (3f0dc30) and the R2 KILL rules
(d9fbb5f); nothing in those commits is changed here. Every read goes through ``Store.as_of`` (via ``vrp_options_lib``) on
the main-checkout canonical store (snapshot 07f15f015d78…, as-of 2025-06-30 23:59:59 UTC).

What is new against ``vrp_options_lib`` (debate 5), all from the R1 cards / R2 rules:
* ladders carry ``open`` and ``volume`` and two causal ADVs per contract row: ``adv_incl`` = mean volume of the contract's
  last 20 rows up to and including that row (the ADV a decision on that row's date sees, card item 3) and ``adv_prev`` =
  the same over the 20 rows BEFORE the row (the engine's ADV for a fill on that row, ``event_driven.adv_sigma``);
* fills at the ``open`` of the contract's first row on/after E_k (= the first session after the decision row), window
  E_k … E_k + 4 sessions (engine daily-row rule: a decision on row D at D+1 00:00:01 UTC is eligible from the next row);
* costs = costs-1.1.0 SPXO as the engine charges a daily-row fill (rth_open: half spread qty*max(1 tick, 2 % premium)*100,
  fees 1.30/contract-side, sqrt_toth impact Y=1 * max(own 20-row log-close vol, 0.05) * sqrt(qty/ADV) * qty * premium * 100,
  premium = the row's close); key ``cBi`` (the engine line, every rule) and ``cB`` (impact-free, reported);
  participation cap qty <= floor(0.10 * ADV) checked per fill;
* the ES hedge can exclude legs (tail strips / caps are unhedged) and can open at the 09:31 ET ES bar of E_k (F3-000007);
* model-free moments (KNS eqs. (23)-(24)) on a set of strikes, a parity forward, own-IV deltas.
"""
from __future__ import annotations

import math
import os
import pickle
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

import vrp_options_lib as V

SCRATCH = Path(os.environ.get("WING_CACHE_DIR", "/tmp/claude-1000/-home-fredw-orca-workspaces-quant-vol-rsi-f3-panel-5/"
                              "0799c6f2-942c-41f2-adea-dd190e8aa921/scratchpad"))
CACHE = SCRATCH / "wing_cache.pkl"
FEE = 1.30
SPREAD_FRAC = 0.02
SIG_FLOOR = 0.05
CAP = 0.10


# ------------------------------------------------------------------------------------------------------------ loading
def load_es_am(st, sess: pd.DatetimeIndex) -> tuple[pd.Series, pd.Series]:
    """Close of the ES.c.0 1-minute bar labelled 09:31 ET (first tradable bar at/after it) per session, and its contract."""
    es = st.as_of(V.CUTOFF, "ES.c.0", ["close", "session_phase", "contract_id"], table="bars_1m")
    et = pd.to_datetime(es["event_time"], utc=True)
    keep = et >= pd.Timestamp("2019-11-01", tz="UTC")
    es = es[keep.to_numpy()]
    et = et[keep].dt.tz_convert(V.NY)
    d = pd.DataFrame({"date": et.dt.tz_localize(None).dt.normalize().to_numpy(), "mod": (et.dt.hour * 60 + et.dt.minute).to_numpy(),
                      "close": es["close"].astype(float).to_numpy(), "phase": es["session_phase"].astype(str).to_numpy(),
                      "cid": es["contract_id"].astype(str).to_numpy()})
    del es
    c = d[(d["mod"] >= 9 * 60 + 31) & ~d["phase"].isin(["closed", "halt"])]
    pick = c.groupby("date").first()
    return pick["close"].reindex(sess), pick["cid"].reindex(sess)


def load_ladder2(st, base: V.Base, T: pd.Timestamp, days_before: int = 75) -> V.Ladder:
    ids = base.ids_by_exp[T]
    df = st.as_of(V.CUTOFF, ids, ["open", "close", "volume", "cp_flag", "strike"], table="options_daily")
    ev = pd.to_datetime(df["event_time"], utc=True)
    av = pd.to_datetime(df["available_ts"], utc=True)
    assert (ev <= V.CUTOFF).all(), "K0-g: option row after the cutoff"
    df = pd.DataFrame({"inst": df["instrument_id"].astype(str), "date": ev.dt.tz_localize(None).dt.normalize(),
                       "avail": av, "open": df["open"].astype(float), "close": df["close"].astype(float),
                       "vol": df["volume"].astype(float), "cp": df["cp_flag"].astype(str), "K": df["strike"].astype(float)})
    assert ((df["avail"] - pd.to_datetime(df["date"]).dt.tz_localize("UTC")) == pd.Timedelta(days=1, seconds=1)).all()
    stats = {"rows": len(df), "rows_not_session": int((~df["date"].isin(base.sess)).sum()),
             "rows_on_or_after_T": int((df["date"] >= T).sum()), "rows_zero_vol": int((df["vol"] <= 0).sum())}
    df = df[df["date"].isin(base.sess) & (df["date"] < T)].sort_values(["inst", "date"])
    g = df.groupby("inst", sort=False)
    df["adv_prev"] = g["vol"].transform(lambda v: v.shift(1).rolling(20, min_periods=1).mean())
    df["adv_incl"] = g["vol"].transform(lambda v: v.rolling(20, min_periods=1).mean())
    lc = np.log(df["close"].where(df["close"] > 0))
    df["lr"] = lc - lc.groupby(df["inst"]).shift(1)
    # sigma fed to the impact of a fill on this row: std of the contract's previous log-close returns (20 rows)
    df["sig"] = df.groupby("inst", sort=False)["lr"].transform(lambda v: v.shift(1).rolling(20, min_periods=2).std())
    lo = T - pd.Timedelta(days=days_before)
    w = base.sess[(base.sess >= lo) & (base.sess < T)]
    Sw = base.S.reindex(w).to_numpy()
    df = df[(df["date"] >= lo) & (df["K"] >= 0.4 * np.nanmin(Sw)) & (df["K"] <= 1.6 * np.nanmax(Sw))]
    K = np.sort(df["K"].unique())
    pos_d = pd.Index(w); pos_k = pd.Index(K)
    tau = np.array([V.tau_years(d, T) for d in w])
    out: dict[str, dict] = {k: {} for k in ("open", "close", "vol", "adv_prev", "adv_incl", "sig", "iv")}
    for cp in ("P", "C"):
        x = df[df["cp"] == cp]
        i = pos_d.get_indexer(x["date"]); j = pos_k.get_indexer(x["K"])
        for name in ("open", "close", "vol", "adv_prev", "adv_incl", "sig"):
            a = np.full((len(w), len(K)), np.nan)
            a[i, j] = x[name].to_numpy()
            out[name][cp] = a
        out["iv"][cp] = V.implied_vol(out["close"][cp], Sw[:, None], K[None, :], tau[:, None], cp == "C")
    stats["contracts"] = int(df["inst"].nunique())
    lad = V.Ladder(T, pd.DatetimeIndex(w), base.sess.get_indexer(w), K, out["close"], out["adv_prev"], out["sig"], out["iv"],
                   Sw, tau, stats)
    lad.open = out["open"]; lad.vol = out["vol"]; lad.adv_incl = out["adv_incl"]
    return lad


def load_all2(use_cache: bool = True):
    if use_cache and CACHE.exists():
        with CACHE.open("rb") as fh:
            return pickle.load(fh)
    st = V.Store(V.STORE_ROOT)
    base = V.load_base(st)
    es_am, es_am_cid = load_es_am(st, base.sess)
    skew = st.as_of(V.CUTOFF, "SKEW", ["close"], table="index_daily")
    skew = pd.Series(skew["close"].astype(float).to_numpy(),
                     index=pd.to_datetime(skew["event_time"], utc=True).dt.tz_localize(None).dt.normalize())
    lads = {}
    for T in base.expiries:
        if T > V.LAST_T:
            break
        lads[T] = load_ladder2(st, base, T)
    extra = {"es_am": es_am, "es_am_cid": es_am_cid, "skew_idx": skew}
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with CACHE.open("wb") as fh:
        pickle.dump((base, lads, extra), fh)
    return base, lads, extra


# ------------------------------------------------------------------------------------------------------------ moments
def parity_forward(lad: V.Ladder, i: int) -> tuple[float, bool]:
    """F = K + C - P at the listed strike nearest S with both rows on date i, within +-2 % of S; else (S, False)."""
    S = lad.S[i]
    both = np.isfinite(lad.close["P"][i]) & np.isfinite(lad.close["C"][i])
    ok = np.flatnonzero(both & (np.abs(lad.K / S - 1) <= 0.02))
    if len(ok) == 0:
        return float(S), False
    j = ok[np.argmin(np.abs(lad.K[ok] - S))]
    return float(lad.K[j] + lad.close["C"][i, j] - lad.close["P"][i, j]), True


def printed(lad: V.Ladder, i: int, cp: str) -> np.ndarray:
    return np.isfinite(lad.close[cp][i]) & (np.nan_to_num(lad.vol[cp][i], nan=0.0) > 0) & (lad.close[cp][i] > 0)


def otm_set(lad: V.Ladder, i: int, F: float, put_mask: np.ndarray, call_mask: np.ndarray):
    """(strikes, prices, is_put) of OTM puts K <= F and calls K > F under the masks, sorted by strike."""
    jp = np.flatnonzero(put_mask & (lad.K <= F)); jc = np.flatnonzero(call_mask & (lad.K > F))
    K = np.r_[lad.K[jp], lad.K[jc]]
    Q = np.r_[lad.close["P"][i, jp], lad.close["C"][i, jc]]
    isp = np.r_[np.ones(len(jp), bool), np.zeros(len(jc), bool)]
    o = np.argsort(K)
    return K[o], Q[o], isp[o]


def delta_I(K: np.ndarray, lo: float | None = None, hi: float | None = None) -> np.ndarray:
    """Half-distance to the neighbours; ends: the distance to the single neighbour (VIX convention), or, when band
    edges lo/hi are given, half the inner distance plus the distance to the edge (debate 6 R2 K1: 'band edges as ends')."""
    n = len(K)
    if n == 0:
        return np.array([])
    if n == 1:
        return np.array([(hi - lo) if lo is not None else 0.0])
    d = np.empty(n)
    d[1:-1] = 0.5 * (K[2:] - K[:-2])
    if lo is None:
        d[0] = K[1] - K[0]; d[-1] = K[-1] - K[-2]
    else:
        d[0] = 0.5 * (K[1] - K[0]) + (K[0] - lo); d[-1] = 0.5 * (K[-1] - K[-2]) + (hi - K[-1])
    return d


def vL_vE(K, Q, F, dI) -> tuple[float, float]:
    """KNS eqs. (23)-(24) with B = 1: total (not annualised) implied variance of the log and entropy contracts."""
    vL = float(2.0 * np.sum(Q / K ** 2 * dI))
    vE = float(2.0 * np.sum(Q / (K * F) * dI))
    return vL, vE


def k0_correction(K: np.ndarray, F: float) -> float:
    below = K[K <= F]
    return 0.0 if len(below) == 0 else (F / below.max() - 1.0) ** 2


# ------------------------------------------------------------------------------------------------------------ the book
@dataclass
class Leg2:
    cp: str
    j: int
    sign: int        # -1 short, +1 long
    qty: int
    kind: str        # 'short' | 'tail' | 'long'
    hedged: bool


COMPONENTS = ("g_short", "g_put", "g_long", "g_es", "cA", "cB", "cBi", "cA_put", "cB_put", "cBi_put", "ces", "opt_sides",
              "es_sides", "fills")


def new_acc(n: int) -> dict:
    return {c: np.zeros(n) for c in COMPONENTS}


def fill_cost(lad: V.Ladder, cp: str, j: int, f: int, q: int) -> tuple[float, float, bool, float]:
    p = float(lad.close[cp][f, j])           # quote premium = the row's close (engine convention)
    half = q * max(V.tick(p), SPREAD_FRAC * p) * V.OPT_PV
    cB = half + q * FEE
    adv = lad.adv[cp][f, j]                  # adv_prev: the engine's ADV for a fill on row f
    sg = lad.sig[cp][f, j]
    sg = SIG_FLOOR if not np.isfinite(sg) else max(sg, SIG_FLOOR)
    no_adv = not (np.isfinite(adv) and adv > 0)
    imp = 0.0 if no_adv else sg * math.sqrt(q / adv) * q * p * V.OPT_PV
    capv = no_adv or q > math.floor(CAP * adv)
    return cB, cB + imp, capv, (adv if not no_adv else 0.0)


def sim_cycle2(base: V.Base, lad: V.Ladder, legs: list[Leg2], i_fill0: int, acc: dict, cnt: dict, policy: str = "drop",
               es_inc: tuple[pd.Series, pd.Series] | None = None, sigma0: float = 0.2, rec: dict | None = None,
               es_on: bool = True) -> bool:
    """One cycle. Fills at the open of each leg's first row in i_fill0 .. i_fill0+4 (policy 'drop': an unfilled leg is
    cancelled and counted; 'all': the cycle is skipped if any leg is unfilled). Marks at closes (carried and flagged),
    payoff at SPX.SET. ES hedge of the legs with hedged=True: optional inception at the 09:31 ET bar of i_fill0 (es_inc =
    (price, contract) series), then 16:02 ET each session with target -round(2*Delta), threshold 1, flat at the last
    session before T. Writes into acc by Base.sess position."""
    T = lad.T
    n = len(lad.dates)
    last = n - 1
    if lad.dates[last] != base.sess[base.sess.get_loc(T) - 1]:
        raise RuntimeError(f"window of {T.date()} does not end at the session before T")
    fills: list[int | None] = []
    for leg in legs:
        f = None
        if leg.j >= 0:
            for ii in range(i_fill0, min(i_fill0 + 5, n)):
                if np.isfinite(lad.close[leg.cp][ii, leg.j]) and np.nan_to_num(lad.vol[leg.cp][ii, leg.j]) > 0:
                    f = ii
                    break
        fills.append(f)
    if policy == "all" and any(f is None for f in fills):
        cnt["skipped"] = cnt.get("skipped", 0) + 1
        return False
    for leg, f in zip(legs, fills):
        if f is None:
            cnt["cancel_" + leg.kind] = cnt.get("cancel_" + leg.kind, 0) + leg.qty
        cnt["orders_" + leg.kind] = cnt.get("orders_" + leg.kind, 0) + leg.qty
    live = [(leg, f) for leg, f in zip(legs, fills) if f is not None]
    gT = base.sess.get_loc(T)
    setv = base.set_.get(T, np.nan)
    if not np.isfinite(setv):
        raise RuntimeError(f"no SPX.SET on {T.date()}")
    comp = {"short": 0.0, "tail": 0.0, "long": 0.0, "es": 0.0, "cost_opt": 0.0, "cost_tail": 0.0, "cost_es": 0.0, "credit": 0.0}
    for leg, f in live:
        c = lad.close[leg.cp][:, leg.j]
        p_open = lad.open[leg.cp][f, leg.j]
        p_open = c[f] if not np.isfinite(p_open) else float(p_open)
        cB, cBi, capv, adv = fill_cost(lad, leg.cp, leg.j, f, leg.qty)
        g = lad.gidx[f]
        acc["cA"][g] += cBi; acc["cB"][g] += cB; acc["cBi"][g] += cBi
        acc["opt_sides"][g] += leg.qty; acc["fills"][g] += 1
        if leg.kind == "tail":
            acc["cA_put"][g] += cBi; acc["cB_put"][g] += cB; acc["cBi_put"][g] += cBi
            comp["cost_tail"] += cBi
        else:
            comp["cost_opt"] += cBi
        cnt["fills_opt"] = cnt.get("fills_opt", 0) + 1
        cnt["cap_violation"] = cnt.get("cap_violation", 0) + int(capv)
        cnt["fill_wait"] = cnt.get("fill_wait", 0) + int(f > i_fill0)
        comp["credit"] += -leg.sign * leg.qty * V.OPT_PV * p_open
        key = {"short": "g_short", "tail": "g_put", "long": "g_long"}[leg.kind]
        kk = "flag_" + leg.kind; kd = "legdays_" + leg.kind
        mark = p_open
        for ii in range(f, n):
            cnt[kd] = cnt.get(kd, 0) + 1
            if np.isfinite(c[ii]):
                v = leg.sign * leg.qty * V.OPT_PV * (c[ii] - mark)
                acc[key][lad.gidx[ii]] += v; comp[leg.kind] += v
                mark = c[ii]
            else:
                cnt[kk] = cnt.get(kk, 0) + 1
        payoff = max(0.0, lad.K[leg.j] - setv) if leg.cp == "P" else max(0.0, setv - lad.K[leg.j])
        v = leg.sign * leg.qty * V.OPT_PV * (payoff - mark)
        acc[key][gT] += v; comp[leg.kind] += v
    # ES hedge
    hl = [(leg, f) for leg, f in live if leg.hedged]
    if es_on and hl:
        Ks = np.array([lad.K[l.j] for l, _ in hl]); isc = np.array([l.cp == "C" for l, _ in hl])
        sq = np.array([l.sign * l.qty for l, _ in hl], float); fi = np.array([f for _, f in hl])
        held = 0; prev_f = np.nan; prev_cid = None
        start = i_fill0

        def target_at(ii: int) -> int:
            sig = np.empty(len(hl))
            for m, (l, _) in enumerate(hl):
                ivs = l_iv = lad.iv[l.cp][:ii, l.j]
                ok = np.flatnonzero(np.isfinite(l_iv))
                sig[m] = ivs[ok[-1]] if len(ok) else sigma0
            act = fi <= ii
            if es_inc is not None and ii == start:
                act = np.ones(len(hl), bool)       # inception: the whole book is being entered today
            d = V.bs_delta(lad.S[ii] if ii >= 0 else lad.S[0], Ks, lad.tau[ii], sig, isc)
            return -int(round(2.0 * float(np.sum(sq * d * act))))

        if es_inc is not None:
            g = lad.gidx[start]
            px = es_inc[0].iloc[g]; cid = es_inc[1].iloc[g]
            # inception delta from the decision row (IVs of rows < E, S of D): the strategy knows only D's information at 09:30
            sig = np.empty(len(hl))
            for m, (l, _) in enumerate(hl):
                ivs = lad.iv[l.cp][:start, l.j]
                ok = np.flatnonzero(np.isfinite(ivs))
                sig[m] = ivs[ok[-1]] if len(ok) else sigma0
            d0 = V.bs_delta(lad.S[start - 1], Ks, lad.tau[start - 1], sig, isc)
            tgt = -int(round(2.0 * float(np.sum(sq * d0))))
            if tgt != 0 and np.isfinite(px):
                acc["ces"][g] += abs(tgt) * V.ES_SIDE; acc["es_sides"][g] += abs(tgt); acc["fills"][g] += 1
                comp["cost_es"] += abs(tgt) * V.ES_SIDE
                held = tgt; prev_f = px; prev_cid = cid
        for ii in range(start, n):
            g = lad.gidx[ii]
            fpx = base.es_f.iloc[g]; cid = base.es_cid.iloc[g]
            if held != 0:
                if cid != prev_cid:
                    pnl = held * ((base.es_last_close[prev_cid] - prev_f) + (fpx - base.es_first_open[cid])) * V.ES_PV
                    acc["ces"][g] += 2 * abs(held) * V.ES_SIDE; acc["es_sides"][g] += 2 * abs(held)
                    comp["cost_es"] += 2 * abs(held) * V.ES_SIDE
                    cnt["es_rolls"] = cnt.get("es_rolls", 0) + 1
                else:
                    pnl = held * (fpx - prev_f) * V.ES_PV
                acc["g_es"][g] += pnl; comp["es"] += pnl
            target = 0 if ii == last else target_at(ii)
            if target != held:
                acc["ces"][g] += abs(target - held) * V.ES_SIDE; acc["es_sides"][g] += abs(target - held); acc["fills"][g] += 1
                comp["cost_es"] += abs(target - held) * V.ES_SIDE
                held = target
            prev_f, prev_cid = fpx, cid
    if rec is not None:
        rec.update({"fills": fills, "set": setv, **comp})
    return True


# ------------------------------------------------------------------------------------------------------------ helpers
def bs_iv_row(lad: V.Ladder, i: int, cp: str, F: float) -> np.ndarray:
    """Own IV of every listed strike's close on date i, with the parity forward F (card F3-000007 item 2)."""
    return V.implied_vol(lad.close[cp][i], F, lad.K, lad.tau[i], cp == "C")


def cycle_net(net: pd.Series, ct: pd.DataFrame) -> pd.Series:
    tot = pd.Series(0.0, index=ct.index)
    for T, r in ct.iterrows():
        tot[T] = float(net.loc[r["E"]:T].sum())
    return tot
