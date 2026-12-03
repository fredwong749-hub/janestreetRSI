"""F2-000010 falsification (debate 10 R3, task RSI-PANEL-005). Store.as_of only. NOT a backtest, NOT a score: a stand-in
on weekly states; all numbers UNVALIDATED (rule 6). Written AFTER the R1 card (commit 9a25e99) and the Critic's R2 KILL
rules (commit f4c933d); the rule is copied verbatim into KILL_RULE below before the first run.

Reads (main-checkout canonical store, snapshot 20163b17e003..., every read as-of 2025-06-30 23:59:59 UTC):
  * options_eod, SPX root only (``SPXO.SPX.<T>.<C|P>.<K>``), only the quarterly expiries T that are also ES contract
    expiries, one expiry (= one series partition) per as_of call; fields bid, ask, strike, cp_flag, underlying_close
    (+ source); the vendor ``close`` (last) is never read;
  * bars_1m ``ES.F.<T>`` one contract at a time (open, close, session_phase).
State (R1): on each session t, F_opt(t, T) from put-call parity (pass 1: K* = argmin |m_C - m_P| within +-5 % of S;
F0 = K* + d*; pass 2: OLS of m_C - m_P on K over two-sided pairs within +-2 % of F0; DF = -beta, F = -alpha/beta; valid
iff >= 4 pairs and DF in [0.85, 1.02]); b = ES(15:59 bar close; 16:14 on historicaldata.net 16:15 chains) - F_opt;
b^w = 1e4 * b / S / (days to T / 7). Front = first quarterly with T - t > 14 days. Week state = latest session of the
calendar week with a valid state; R_{w+1} = ln(open of ES.F.<T_w> at the first RTH bar of the session after the state
session -> the same contract's open at the first RTH bar after the next state session).
"""
from __future__ import annotations

import datetime as dt
import math
import os
import resource
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))
from src.data.store import Store  # noqa: E402

STORE_ROOT = "/home/fredw/quant/quant-vol-rsi/data/canonical"
SNAPSHOT = "20163b17e003"
CUTOFF = pd.Timestamp("2025-06-30T23:59:59Z")
NY = "America/New_York"
OUT = Path(__file__).with_name("f2_000010_basis_out.md")
CACHE = os.environ.get("F2_10_CACHE")          # optional parquet cache of the session panel (scratch only)
ERAS = {"2014-2023": ("2014-01-01", "2023-12-31"), "2010-2023": ("2010-01-01", "2023-12-31"),
        "2018-2023": ("2018-01-01", "2023-12-31")}
SEAM = ("2022-07-01", "2022-12-30")
WIN = 52
PV = 50.0
SIDE = 12.50 + 2.33 + 2.50      # costs-1.3.0 ES rth_open half spread 1 tick + fees; + ASSUMED impact allowance
BASE = 1_000_000.0

KILL_RULE = (
    "K0 (gate) = share of 2014-2023 weeks with a valid forward (>= 4 two-sided pairs within +-2 % of F0, DF in [0.85, 1.02]) AND the ES bar at "
    "15:59 (16:14 in 2022-H2) present < 0.80 => NOT TESTABLE. KILL = K1 true, OR (K1 false AND any of K2-K5 true for G0 with no REVISE). "
    "K1 = ANY of: K1-a b(b^w -> R_{w+1}, 2014-2023) >= 0 OR HAC t > -2.0; K1-b in R = a + b x_w + c x_{w-1} on 2014-2023 NEITHER t(b - c) <= -2.0 "
    "NOR t(b | c) <= -2.0; K1-c b(2014-2023) > -1.0 (convergence floor); K1-d b(2018-2023) >= 0; K1-e K1-a..d also ex-2022-H2, K1 true if true "
    "in EITHER version. K2 (G0, costs-1.3.0) = net-1x mean <= 0 on 2011-2023 OR gross per round trip < 10 bp of median lot notional on 2014-2023 "
    "OR SR_net1 < 0.773 OR SR_net2 < 0.3 OR DSR(N = 3) < 0.95. K3 = DD10 > 15 % on 2011-01..2025-06 (bridge from 2024-01 if accepted, else "
    "incomplete and SUBMIT barred) OR ES97.5(active) > 3.0 sd(active). K4 = top-5 days > 25 % of net-1x total OR positive years < 2/3. "
    "K5 = alpha t < 2.0 on 2014-2023. Bridge accepted iff corr(bridge-z52, basis-z52) >= 0.50 AND G0 sign agreement (weeks where either "
    "is non-zero) >= 0.70 AND G1 sign agreement >= 0.70 on 2011-2023. Order: K0 -> K1; books (K2-K5) only if K1 passes.")

_lines: list[str] = []


def P(s: str = "") -> None:
    print(s, flush=True)
    _lines.append(s)


def hac(y: np.ndarray, X: np.ndarray, lags: int = 5):
    ok = ~(np.isnan(y) | np.isnan(X).any(axis=1))
    y, X = y[ok], X[ok]
    XtX = np.linalg.pinv(X.T @ X)
    b = XtX @ X.T @ y
    u = y - X @ b
    S = (X * u[:, None]).T @ (X * u[:, None])
    for L in range(1, lags + 1):
        w = 1.0 - L / (lags + 1.0)
        G = (X[L:] * u[L:, None]).T @ (X[:-L] * u[:-L, None])
        S += w * (G + G.T)
    V = XtX @ S @ XtX
    return b, b / np.sqrt(np.diag(V)), V, int(len(y))


def nw_mean(x) -> tuple[float, float, int]:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 10:
        return float("nan"), float("nan"), len(x)
    b, t, _, n = hac(x, np.ones((len(x), 1)))
    return float(b[0]), float(t[0]), n


# ------------------------------------------------------------------------------------------------ forwards
def forwards_for_expiry(df: pd.DataFrame, T: pd.Timestamp) -> pd.DataFrame:
    df = df[(df["bid"] > 0) & (df["ask"] > 0) & (df["ask"] >= df["bid"])].copy()
    df["mid"] = 0.5 * (df["bid"] + df["ask"])
    rows = []
    for d, g in df.groupby("date", sort=True):
        c = g[g["cp"] == "C"].groupby("K")["mid"].first()
        p = g[g["cp"] == "P"].groupby("K")["mid"].first()
        pr = pd.concat([c.rename("c"), p.rename("p")], axis=1, join="inner")
        S = float(g["und"].median())
        src = str(g["src"].iloc[0])
        rec = {"date": d, "T": T, "S": S, "src": src, "n_pairs_all": len(pr), "F": np.nan, "DF": np.nan, "n": 0, "resid_sd": np.nan}
        if len(pr) and np.isfinite(S) and S > 0:
            dd = (pr["c"] - pr["p"])
            near = pr.index[(np.abs(pr.index / S - 1) <= 0.05)]
            if len(near):
                ks = dd.loc[near].abs().idxmin()
                F0 = ks + dd.loc[ks]
                sel = pr.index[np.abs(pr.index / F0 - 1) <= 0.02]
                rec["n"] = len(sel)
                if len(sel) >= 4:
                    K = np.asarray(sel, float)
                    y = dd.loc[sel].to_numpy()
                    A = np.column_stack([np.ones(len(K)), K])
                    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
                    a, b = coef
                    if b < 0:
                        rec["DF"] = -b
                        rec["F"] = -a / b
                        rec["resid_sd"] = float(np.std(y - A @ coef, ddof=2)) if len(K) > 2 else np.nan
        rows.append(rec)
    return pd.DataFrame(rows)


def load_options(st: Store, exps: list[pd.Timestamp], all_ids: list[str]) -> pd.DataFrame:
    by = {}
    for i in all_ids:
        by.setdefault(i.split(".")[2], []).append(i)
    out = []
    nrows = 0
    for T in exps:
        ids = by.get(str(T.date()), [])
        if not ids:
            continue
        df = st.as_of(CUTOFF, ids, ["bid", "ask", "strike", "cp_flag", "underlying_close"], table="options_eod")
        nrows += len(df)
        ev = pd.to_datetime(df["event_time"], utc=True)
        av = pd.to_datetime(df["available_ts"], utc=True)
        assert (ev <= CUTOFF).all() and (av <= CUTOFF).all()
        date = ev.dt.tz_localize(None).dt.normalize()
        assert ((av - date.dt.tz_localize("UTC")) >= pd.Timedelta(days=1)).all(), "EOD option row visible on its own day"
        d = pd.DataFrame({"date": date.to_numpy(), "cp": df["cp_flag"].astype(str).to_numpy(),
                          "K": df["strike"].astype(float).to_numpy(),
                          "bid": pd.to_numeric(df["bid"], errors="coerce").to_numpy(),
                          "ask": pd.to_numeric(df["ask"], errors="coerce").to_numpy(),
                          "und": pd.to_numeric(df["underlying_close"], errors="coerce").to_numpy(),
                          "src": df["source"].astype(str).to_numpy()})
        del df
        dte = (T - d["date"]).dt.days
        d = d[(dte >= 15) & (dte <= 200)]
        out.append(forwards_for_expiry(d, T))
        st._cache.clear()
    P(f"options_eod rows read (SPX root, {len(exps)} quarterly expiries): {nrows:,}")
    return pd.concat(out, ignore_index=True)


# ------------------------------------------------------------------------------------------------ ES bars
def load_es(st: Store, exps: list[pd.Timestamp]) -> pd.DataFrame:
    rows = []
    for T in exps:
        b = st.as_of(CUTOFF, f"ES.F.{T.date()}", ["open", "close", "session_phase"], table="bars_1m")
        if b.empty:
            continue
        et = pd.to_datetime(b["event_time"], utc=True)
        assert (pd.to_datetime(b["available_ts"], utc=True) <= CUTOFF).all()
        loc = et.dt.tz_convert(NY).dt.tz_localize(None)
        x = pd.DataFrame({"date": loc.dt.normalize().to_numpy(), "mod": (loc.dt.hour * 60 + loc.dt.minute).to_numpy(),
                          "open": b["open"].astype(float).to_numpy(), "close": b["close"].astype(float).to_numpy(),
                          "ph": b["session_phase"].astype(str).to_numpy()})
        del b
        rth = x[x["ph"] == "rth"]
        days = pd.Index(rth["date"].unique())

        def pick(frame, lo, hi, col, last=True):
            w = frame[(frame["mod"] >= lo) & (frame["mod"] <= hi)].sort_values("mod")
            g = w.groupby("date")
            return (g[[col, "mod"]].last() if last else g[[col, "mod"]].first())

        c1559 = pick(x, 15 * 60 + 55, 15 * 60 + 59, "close")
        c1614 = pick(x, 16 * 60 + 10, 16 * 60 + 14, "close")
        c1555 = pick(x, 15 * 60 + 50, 15 * 60 + 55, "close")
        o930 = pick(rth, 9 * 60 + 30, 9 * 60 + 35, "open", last=False)
        r = pd.DataFrame(index=days)
        r["T"] = T
        r["c1559"] = c1559["close"].reindex(days)
        r["c1559_strict"] = (c1559["mod"].reindex(days) == 15 * 60 + 59)
        r["c1614"] = c1614["close"].reindex(days)
        r["c1614_strict"] = (c1614["mod"].reindex(days) == 16 * 60 + 14)
        r["o930"] = o930["open"].reindex(days)
        r["c1555"] = c1555["close"].reindex(days)
        rows.append(r.rename_axis("date").reset_index())
        st._cache.clear()
    return pd.concat(rows, ignore_index=True)


# ------------------------------------------------------------------------------------------------ helpers
def front_next(d: pd.Timestamp, qexp: np.ndarray) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    fut = qexp[(qexp - np.datetime64(d)) > np.timedelta64(14, "D")]
    if len(fut) < 2:
        return (pd.Timestamp(fut[0]) if len(fut) else None), None
    return pd.Timestamp(fut[0]), pd.Timestamp(fut[1])


def zroll(s: pd.Series, win: int = WIN) -> pd.Series:
    m = s.shift(1).rolling(win, min_periods=win).mean()
    sd = s.shift(1).rolling(win, min_periods=win).std(ddof=1)
    return (s - m) / sd


def expdev(s: pd.Series, minp: int = WIN) -> pd.Series:
    return s - s.shift(1).expanding(minp).mean()


def reg(w: pd.DataFrame, x: str, y: str, era: tuple[str, str], lag: bool = False, excl_seam: bool = False) -> dict:
    v = w.loc[era[0]:era[1]].copy()
    if excl_seam:
        v = v[~((v.index >= SEAM[0]) & (v.index <= SEAM[1]))]
    cols = [x] + ([x + "_lag1"] if lag else [])
    v = v.dropna(subset=cols + [y])
    X = np.column_stack([np.ones(len(v))] + [v[c].to_numpy() for c in cols])
    b, t, V, n = hac(1e4 * v[y].to_numpy(), X, 5)
    d = {"n": n, "b": float(b[1]), "t": float(t[1]), "a": float(b[0])}
    if lag:
        d["c"], d["t_c"] = float(b[2]), float(t[2])
        se = math.sqrt(V[1, 1] + V[2, 2] - 2 * V[1, 2])
        d["t(b-c)"] = float((b[1] - b[2]) / se) if se > 0 else float("nan")
    return d


def episodes(pos: pd.Series) -> pd.DataFrame:
    """runs of a constant non-zero weekly position: start, end, sign, weeks."""
    p = pos.fillna(0)
    run = (p != p.shift()).cumsum()
    g = pd.DataFrame({"p": p, "run": run}).groupby("run")
    e = pd.DataFrame({"start": g.apply(lambda x: x.index[0]), "end": g.apply(lambda x: x.index[-1]), "sign": g["p"].first(), "weeks": g.size()})
    return e[e["sign"] != 0].reset_index(drop=True)


def fmt_tab(rows: list[dict], cols: list[str]) -> str:
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        cells = []
        for c in cols:
            v = r.get(c, "")
            cells.append(f"{v:.2f}" if isinstance(v, float) else str(v))
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


# ------------------------------------------------------------------------------------------------ main
def main() -> None:
    t0 = time.time()
    P(f"# F2-000010 falsification output (debate 10 R3; run {dt.date.today()}; Store.as_of only; UNVALIDATED stand-ins)\n")
    P(f"KILL rule (copied before the first run from debate_parts/d10_r2_critic.md, commit f4c933d): {KILL_RULE}\n")
    st = Store(STORE_ROOT)
    snaps = st.snapshots()
    assert any(s.startswith(SNAPSHOT) for s in snaps), "snapshot not in registry"
    P(f"Store {STORE_ROOT}; newest snapshot {snaps[-1][:12]}... (asserted {SNAPSHOT}); as-of {CUTOFF}.\n")

    es_ids = sorted(i for i in st.instruments("bars_1m") if i.startswith("ES.F."))
    es_exp = [pd.Timestamp(i[5:]) for i in es_ids]
    opt_ids = [i for i in st.instruments("options_eod") if i.startswith("SPXO.SPX.")]
    opt_exp = set(i.split(".")[2] for i in opt_ids)
    q_opt = [T for T in es_exp if str(T.date()) in opt_exp and T <= pd.Timestamp("2024-06-30")]
    q_es = [T for T in es_exp if T <= pd.Timestamp("2026-01-01")]
    P(f"ES.F contracts in bars_1m {len(es_ids)}; quarterly expiries with an SPX-root chain and an ES contract used for forwards: {len(q_opt)} "
      f"({q_opt[0].date()} .. {q_opt[-1].date()})\n")

    if CACHE and Path(CACHE + ".fw.parquet").exists():
        FW = pd.read_parquet(CACHE + ".fw.parquet")
        ES = pd.read_parquet(CACHE + ".es.parquet")
        P("(session panel read from the scratch cache written by an earlier run of this same script)")
    else:
        FW = load_options(st, q_opt, opt_ids)
        ES = load_es(st, q_es)
        if CACHE:
            FW.to_parquet(CACHE + ".fw.parquet")
            ES.to_parquet(CACHE + ".es.parquet")
    rss1 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
    P(f"forward cells (expiry x session, 15..200 days) {len(FW):,}; valid {int(FW['F'].notna().sum()):,}; ES contract-days {len(ES):,}; "
      f"elapsed {time.time()-t0:.0f} s, peak RSS {rss1:.2f} GB\n")

    qexp = np.array(sorted(set(es_exp)), dtype="datetime64[ns]")
    cal = pd.DatetimeIndex(sorted(ES.loc[ES["o930"].notna(), "date"].unique()))
    cal = cal[(cal >= "2010-06-07") & (cal <= "2025-06-30")]
    esk = ES.set_index(["T", "date"]).sort_index()
    fwk = FW.set_index(["T", "date"]).sort_index()

    # ---- session panel: front/next state on every calendar session
    recs = []
    for d in cal:
        T1, T2 = front_next(d, qexp)
        r = {"date": d, "T1": T1, "T2": T2}
        for tag, T in (("1", T1), ("2", T2)):
            if T is None:
                continue
            f = fwk.loc[(T, d)] if (T, d) in fwk.index else None
            e = esk.loc[(T, d)] if (T, d) in esk.index else None
            if f is not None:
                r.update({f"F{tag}": f["F"], f"DF{tag}": f["DF"], f"n{tag}": f["n"], f"S{tag}": f["S"], f"src{tag}": f["src"], f"rsd{tag}": f["resid_sd"]})
            if e is not None:
                hdn = (f is not None) and str(f["src"]).startswith("historicaldata")
                r[f"es{tag}"] = e["c1614"] if hdn else e["c1559"]
                r[f"es{tag}_strict"] = bool(e["c1614_strict"] if hdn else e["c1559_strict"])
                r[f"es{tag}_1559"] = e["c1559"]
                r[f"es{tag}_last5"] = e["c1559"] - e["c1555"]
        recs.append(r)
    S = pd.DataFrame(recs).set_index("date")
    S["tau1"] = (S["T1"] - S.index).dt.days
    S["tau2"] = (S["T2"] - S.index).dt.days
    for tag in ("1", "2"):
        S[f"b{tag}_pts"] = S[f"es{tag}"] - S[f"F{tag}"]
        S[f"b{tag}_bp"] = 1e4 * S[f"b{tag}_pts"] / S[f"S{tag}"]
        S[f"b{tag}_w"] = S[f"b{tag}_bp"] / (S[f"tau{tag}"] / 7.0)
    S["valid"] = S["F1"].notna() & S["es1"].notna()
    S["valid_strict"] = S["valid"] & S["es1_strict"].fillna(False).astype(bool)
    # bridge: annualised ES calendar spread at the 15:59 bars (bp/yr)
    S["c_bridge"] = 1e4 * np.log(S["es2_1559"] / S["es1_1559"]) * 365.0 / (S["tau2"] - S["tau1"])
    # option-implied counterpart of the spread: b2 - b1 annualised the same way (bp of spot per year)
    S["c_opt_basis"] = (S["b2_bp"] - S["b1_bp"]) * 365.0 / (S["tau2"] - S["tau1"])
    S["c_opt_fwd"] = 1e4 * np.log(S["F2"] / S["F1"]) * 365.0 / (S["tau2"] - S["tau1"])

    # ---- weekly panel
    S["wk"] = S.index.to_period("W-SUN")
    last_sess = S.groupby("wk").apply(lambda g: g.index.max())
    vs = S[S["valid"]]
    st_sess = vs.groupby("wk").apply(lambda g: g.index.max())
    cvs = S[S["c_bridge"].notna()]
    br_sess = cvs.groupby("wk").apply(lambda g: g.index.max())
    W = pd.DataFrame({"last_sess": last_sess})
    W["state_sess"] = st_sess.reindex(W.index)
    W["bridge_sess"] = br_sess.reindex(W.index)
    W["k0"] = [bool(S.at[ls, "valid_strict"]) if pd.notna(ls) else False for ls in W["last_sess"]]
    W["state_on_last"] = W["state_sess"] == W["last_sess"]
    W = W.reset_index()
    W.index = pd.DatetimeIndex(W["last_sess"])
    W.index.name = "week"
    calpos = pd.Series(np.arange(len(cal)), index=cal)

    def next_sess(d):
        i = calpos.get(d)
        return cal[i + 1] if i is not None and i + 1 < len(cal) else pd.NaT

    for c in ["es1_last5", "T1", "b1_w", "b1_bp", "b1_pts", "tau1", "n1", "DF1", "rsd1", "src1", "S1", "F1", "es1"]:
        W[c] = [S.at[s, c] if pd.notna(s) else np.nan for s in W["state_sess"]]
    for c in ["c_bridge", "c_opt_basis", "c_opt_fwd", "T1"]:
        W["br_" + c] = [S.at[s, c] if pd.notna(s) else np.nan for s in W["bridge_sess"]]
    W["entry"] = [next_sess(s) if pd.notna(s) else pd.NaT for s in W["state_sess"]]
    W["entry_any"] = [next_sess(s) for s in W["last_sess"]]
    # next-week return on the same contract T_w: open at entry_w -> open at the next week's entry
    nxt_entry = W["entry_any"].shift(-1)
    R, Rla, Rcon, Rf = [], [], [], []
    for i, (s, T, e, e2) in enumerate(zip(W["state_sess"], W["T1"], W["entry"], nxt_entry)):
        if pd.isna(s) or pd.isna(e) or pd.isna(e2) or (T, e) not in esk.index or (T, e2) not in esk.index:
            R.append(np.nan)
        else:
            R.append(math.log(esk.at[(T, e2), "o930"] / esk.at[(T, e), "o930"]))
        # look-ahead: Friday 16:00 (state minute) -> next state session 16:00 on the same contract
        s2 = W["state_sess"].iloc[i + 1] if i + 1 < len(W) else pd.NaT
        if pd.notna(s) and pd.notna(s2) and (T, s) in esk.index and (T, s2) in esk.index:
            Rla.append(math.log(esk.at[(T, s2), "c1559"] / esk.at[(T, s), "c1559"]))
        else:
            Rla.append(np.nan)
        # contemporaneous: previous state session 16:00 -> this state session 16:00, same contract
        s0 = W["state_sess"].iloc[i - 1] if i > 0 else pd.NaT
        if pd.notna(s) and pd.notna(s0) and (T, s) in esk.index and (T, s0) in esk.index:
            Rcon.append(math.log(esk.at[(T, s), "c1559"] / esk.at[(T, s0), "c1559"]))
        else:
            Rcon.append(np.nan)
        # option-forward leg: F_opt(T) at the next state session vs now (same expiry)
        if pd.notna(s) and pd.notna(s2) and (T, s2) in fwk.index and np.isfinite(fwk.at[(T, s2), "F"]) and np.isfinite(W["F1"].iloc[i]):
            Rf.append(math.log(fwk.at[(T, s2), "F"] / W["F1"].iloc[i]))
        else:
            Rf.append(np.nan)
    W["R"], W["R_la"], W["R_con"], W["R_fwd"] = R, Rla, Rcon, Rf
    W["x"] = W["b1_w"]
    W["x_lag1"] = W["x"].shift(1)
    W["lvl"] = W["b1_bp"]
    W["lvl_lag1"] = W["lvl"].shift(1)
    W["x4"] = W["x"].rolling(4, min_periods=4).mean()
    W["z"] = zroll(W["x"])
    W["z_lag1"] = W["z"].shift(1)
    W["dev"] = expdev(W["x"])
    W["G0"] = np.where(W["z"] >= 1, -1.0, np.where(W["z"] <= -1, 1.0, 0.0))
    W.loc[W["z"].isna(), "G0"] = np.nan
    W["G1"] = -np.sign(W["dev"])
    W["G2"] = -np.sign(W["x"])
    W["bz"] = zroll(W["br_c_bridge"])
    W["bdev"] = expdev(W["br_c_bridge"])
    W["BG0"] = np.where(W["bz"] >= 1, -1.0, np.where(W["bz"] <= -1, 1.0, 0.0))
    W.loc[W["bz"].isna(), "BG0"] = np.nan
    W["BG1"] = -np.sign(W["bdev"])
    opt_era = W.loc[:"2023-12-31"]

    # ================================================================ 0. K0 and data honesty
    P("## 0. K0 coverage and data-honesty lines\n")
    rows = []
    for name, (a, b) in ERAS.items():
        w = W.loc[a:b]
        rows.append({"era": name, "weeks": len(w), "K0 share (last session strict)": float(w["k0"].mean()),
                     "weeks with a state (fallbacks allowed)": float(w["state_sess"].notna().mean()),
                     "state not on last session": int((w["state_sess"].notna() & ~w["state_on_last"]).sum()),
                     "ES fallback minute on state session": int(sum(1 for s in w["state_sess"].dropna() if not bool(S.at[s, "es1_strict"]))),
                     "median pairs within 2 %": float(w["n1"].median()), "median DF": float(w["DF1"].median()),
                     "median forward resid sd (pts)": float(w["rsd1"].median())})
    P(fmt_tab(rows, list(rows[0].keys())))
    k0 = float(W.loc["2014-01-01":"2023-12-31", "k0"].mean())
    P(f"\n**K0 (2014-2023) = {k0:.3f}** (gate 0.80) -> {'PASS' if k0 >= 0.80 else 'NOT TESTABLE'}")
    fails = S.loc["2010-06-07":"2023-12-29"]
    fails = fails[~fails["valid"]]
    P(f"sessions 2010-06-07..2023-12-29 without a valid front state: {len(fails)} (no forward cell: {int(fails['F1'].isna().sum() if 'F1' in fails else 0)}, "
      f"of which pairs<4: {int((fails['n1'].fillna(0) < 4).sum())}; ES price missing: {int(fails['es1'].isna().sum())})")
    P(f"vendor `close` (last) never read: fields requested = bid, ask, strike, cp_flag, underlying_close.\n")
    P("State distribution by period (b^w in bp/week; level in bp of spot; points):\n")
    rows = []
    for lab, (a, b) in {"2010-13": ("2010", "2013"), "2014-17": ("2014", "2017"), "2018-21": ("2018", "2021"), "2022-H1": ("2022-01-01", "2022-06-30"),
                        "2022-H2 (hdn 16:15 seam)": SEAM, "2023-H1": ("2023-01-01", "2023-06-30"), "2023-H2": ("2023-07-01", "2023-12-31")}.items():
        w = W.loc[a:b].dropna(subset=["x"])
        rows.append({"period": lab, "weeks": len(w), "mean b^w": float(w["x"].mean()), "sd b^w": float(w["x"].std()), "mean level bp": float(w["lvl"].mean()),
                     "sd level bp": float(w["lvl"].std()), "mean pts": float(w["b1_pts"].mean()), "share b>0": float((w["x"] > 0).mean()),
                     "mean tau d": float(w["tau1"].mean())})
    P(fmt_tab(rows, list(rows[0].keys())))
    ac = W["x"].autocorr(1)
    P(f"\npersistence: corr(b^w_w, b^w_w-1) = {ac:.3f}; corr(level_w, level_w-1) = {W['lvl'].autocorr(1):.3f}; corr(z_w, z_w-1) = {W['z'].autocorr(1):.3f}; "
      f"share of weeks |z| >= 1 = {float((W['z'].abs() >= 1).mean()):.3f}\n")

    # ================================================================ 1. K1 regressions
    P("## 1. K1 — next-week ES.F return on the basis (bp of return per unit of regressor; NW(5) t)\n")
    rows = []
    res = {}
    for seam_lab, ex in (("all", False), ("ex-2022-H2", True)):
        for name, era in ERAS.items():
            r1 = reg(W, "x", "R", era, excl_seam=ex)
            r2 = reg(W, "x", "R", era, lag=True, excl_seam=ex)
            res[(seam_lab, name)] = (r1, r2)
            rows.append({"sample": seam_lab, "era": name, "n": r1["n"], "b (bp per bp/wk)": r1["b"], "t": r1["t"], "joint b": r2["b"], "t(b|c)": r2["t"],
                         "joint c (lag1)": r2["c"], "t(c)": r2["t_c"], "t(b-c)": r2["t(b-c)"]})
    P(fmt_tab(rows, list(rows[0].keys())))
    P("\nDiagnostics (not decisive; added after the first run, before the verdict was written; they cannot change the R2 boolean):\n")
    rows = []
    for name, era in ERAS.items():
        for lab, xc, yc in (("level bp -> R", "lvl", "R"), ("4-week mean b^w (slow component) -> R", "x4", "R"), ("z52 -> R", "z", "R"), ("b^w -> F_opt return (spot-leg analogue)", "x", "R_fwd"),
                            ("b^w -> R look-ahead Fri16:00->Fri16:00 (bounce-biased)", "x", "R_la"), ("b^w -> same-week R (contemporaneous)", "x", "R_con")):
            r = reg(W, xc, yc, era)
            rows.append({"era": name, "regression": lab, "n": r["n"], "b": r["b"], "t": r["t"]})
    P(fmt_tab(rows, list(rows[0].keys())))

    def k1_of(lab):
        r14, j14 = res[(lab, "2014-2023")]
        r18, _ = res[(lab, "2018-2023")]
        a = (r14["b"] >= 0) or (r14["t"] > -2.0)
        b = not ((j14["t(b-c)"] <= -2.0) or (j14["t"] <= -2.0))
        c = r14["b"] > -1.0
        d = r18["b"] >= 0
        return {"K1-a": a, "K1-b": b, "K1-c": c, "K1-d": d}
    k1_all, k1_ex = k1_of("all"), k1_of("ex-2022-H2")
    K1 = any(k1_all.values()) or any(k1_ex.values())
    P(f"\nK1 lines (all weeks): {k1_all}; (ex-2022-H2): {k1_ex}  =>  **K1 {'TRUE (KILL)' if K1 else 'FALSE'}**\n")

    a5 = W.loc["2010-06-01":"2023-12-31"].dropna(subset=["b1_pts", "es1_last5"])
    bb, tt, _, nn = hac(a5["b1_pts"].to_numpy(), np.column_stack([np.ones(len(a5)), a5["es1_last5"].to_numpy()]), 5)
    P(f"\nAsynchrony check (2010-2023 state sessions, n {nn}): corr(b points, ES move over the last 5 minutes 15:55->16:00 close) = "
      f"{a5['b1_pts'].corr(a5['es1_last5']):.3f}; b_pts = {bb[0]:.2f} + {bb[1]:.3f} x move (t {tt[1]:.1f}); sd of b {a5['b1_pts'].std():.2f} pts, "
      f"sd of the 5-minute move {a5['es1_last5'].std():.2f} pts. A slope near 1 means the option snapshot is earlier than the 16:00 ES print.\n")

    # signed weekly gross (diagnostic)
    P("Signed next-week ES return of the grid rules (gross, bp per week, NW t; diagnostic, not a book):\n")
    rows = []
    for name, era in ERAS.items():
        w = W.loc[era[0]:era[1]]
        for g in ("G0", "G1", "G2"):
            v = (w[g] * w["R"]).where(w[g] != 0)
            m, t, n = nw_mean(1e4 * v)
            rows.append({"era": name, "rule": g, "active weeks": n, "mean bp": m, "t": t})
        m, t, n = nw_mean(1e4 * w["R"])
        rows.append({"era": name, "rule": "long every week", "active weeks": n, "mean bp": m, "t": t})
    P(fmt_tab(rows, list(rows[0].keys())))

    # ================================================================ 2. bridge agreement
    P("\n## 2. Bridge (ES calendar spread, annualised bp/yr) vs the option-implied basis, 2011-2023\n")
    a = W.loc["2011-01-01":"2023-12-31"]
    m = a.dropna(subset=["z", "bz"])
    corr_z = float(m["z"].corr(m["bz"]))
    e0 = a.dropna(subset=["G0", "BG0"])
    e0 = e0[(e0["G0"] != 0) | (e0["BG0"] != 0)]
    agree0 = float((e0["G0"] == e0["BG0"]).mean())
    e1 = a.dropna(subset=["G1", "BG1"])
    agree1 = float((e1["G1"] == e1["BG1"]).mean())
    mc = a.dropna(subset=["br_c_bridge", "br_c_opt_basis", "br_c_opt_fwd"])
    P(f"corr(bridge-z52, basis-z52) = {corr_z:.3f} (n {len(m)}); G0 sign agreement (weeks where either is non-zero) = {agree0:.3f} (n {len(e0)}); "
      f"G1 sign agreement = {agree1:.3f} (n {len(e1)}); corr(levels c_bridge, b^w) = {float(a['br_c_bridge'].corr(a['x'])):.3f}")
    P(f"decomposition (annualised bp/yr, n {len(mc)}): c_bridge = c_opt_fwd (option-implied r - q between T1 and T2) + c_opt_basis (b_T2 - b_T1 annualised): "
      f"sd c_bridge {mc['br_c_bridge'].std():.1f}, sd c_opt_fwd {mc['br_c_opt_fwd'].std():.1f}, sd c_opt_basis {mc['br_c_opt_basis'].std():.1f}; "
      f"corr(c_bridge, c_opt_fwd) {mc['br_c_bridge'].corr(mc['br_c_opt_fwd']):.3f}, corr(c_bridge, c_opt_basis) {mc['br_c_bridge'].corr(mc['br_c_opt_basis']):.3f}")
    rows = []
    for yr in range(2011, 2024):
        w = a.loc[str(yr)]
        rows.append({"year": yr, "mean c_bridge": float(w["br_c_bridge"].mean()), "mean c_opt_fwd": float(w["br_c_opt_fwd"].mean()),
                     "mean b^w": float(w["x"].mean()), "mean z": float(w["z"].mean()), "mean bridge-z": float(w["bz"].mean()),
                     "corr z,bz": float(w["z"].corr(w["bz"]))})
    P(fmt_tab(rows, list(rows[0].keys())))
    bridge_ok = (corr_z >= 0.50) and (agree0 >= 0.70) and (agree1 >= 0.70)
    P(f"\n**Bridge {'ACCEPTED' if bridge_ok else 'REJECTED'}** (needs corr >= 0.50 and both agreements >= 0.70).\n")

    # ================================================================ 3. episodes and the 2023-2025 path
    P("## 3. Episode lengths and the 2023-2025 position path (state-level; bound (ii) of F2-000009)\n")
    for g in ("G0", "G1", "G2"):
        e = episodes(opt_era[g].dropna())
        if len(e):
            P(f"{g} (option basis, weekly, {opt_era[g].dropna().index[0].date()}..2023-12): {len(e)} episodes ({int((e['sign']>0).sum())} long, {int((e['sign']<0).sum())} short), "
              f"mean {e['weeks'].mean():.1f} weeks, median {e['weeks'].median():.0f}, max {e['weeks'].max()} ({e.loc[e['weeks'].idxmax(), 'start'].date()}..{e.loc[e['weeks'].idxmax(), 'end'].date()}, "
              f"sign {int(e.loc[e['weeks'].idxmax(), 'sign']):+d}); episodes >= 13 weeks: {int((e['weeks']>=13).sum())}; share of weeks in market {float((opt_era[g].dropna()!=0).mean()):.3f}; "
              f"share short {float((opt_era[g].dropna()<0).mean()):.3f}")
    for g in ("BG0", "BG1"):
        e = episodes(W[g].dropna())
        if len(e):
            P(f"{g} (bridge, weekly, all years): {len(e)} episodes, mean {e['weeks'].mean():.1f} weeks, max {e['weeks'].max()}")
    P("\nQuarterly path 2023-01..2025-06 (weeks long / short / flat; 2023 = option basis, 2024+ = bridge "
      f"({'accepted' if bridge_ok else 'REJECTED: shown for information only, not a valid 2024 path'}); G2 has no bridge):\n")
    rows = []
    for q in pd.period_range("2023Q1", "2025Q2", freq="Q"):
        w = W[(W.index.to_period("Q") == q)]
        r = {"quarter": str(q)}
        if q.year <= 2023:
            for g in ("G0", "G1", "G2"):
                v = w[g].dropna()
                r[g] = f"{int((v>0).sum())}/{int((v<0).sum())}/{int((v==0).sum())}"
            r["mean b^w"] = float(w["x"].mean())
        for g in ("BG0", "BG1"):
            v = w[g].dropna()
            r[g] = f"{int((v>0).sum())}/{int((v<0).sum())}/{int((v==0).sum())}"
        r["mean c_bridge"] = float(w["br_c_bridge"].mean())
        r["ES wk ret sum %"] = float(100 * w["R"].sum()) if w["R"].notna().any() else float("nan")
        rows.append(r)
    P(fmt_tab(rows, ["quarter", "G0", "G1", "G2", "mean b^w", "BG0", "BG1", "mean c_bridge", "ES wk ret sum %"]))

    # ================================================================ 4. verdict logic
    P("\n## 4. KILL evaluation\n")
    if k0 < 0.80:
        verdict = "NOT TESTABLE (K0)"
    elif K1:
        verdict = "KILL (K1; books K2-K5 not computed per the R2 order)"
    else:
        verdict = "K1 passed: books K2-K5 required (not implemented in this run; see the debate record)"
    P(f"K0 {k0:.3f}; K1 {K1} (all {k1_all}; ex-seam {k1_ex}); bridge {'accepted' if bridge_ok else 'rejected'}.  **Verdict by rule: {verdict}.**")
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
    P(f"\nWall time {time.time()-t0:.0f} s; peak RSS {rss:.2f} GB.")
    OUT.write_text("\n".join(_lines) + "\n")
    if CACHE:
        W.to_parquet(CACHE + ".weekly.parquet")


if __name__ == "__main__":
    main()
