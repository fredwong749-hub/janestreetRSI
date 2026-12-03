"""F3-000006r K7 (rules 59e9b9f): 200 random-band draws on CYCLE TOTALS through a ``Store.as_of`` twin of the engine book
(quote fills at the E_k open-sample bid / ask, the engine's sqrt impact and fees, SET payoff; the same ES hedge rule:
S = SPX 15:57 ET close, IV of each leg's latest options_daily close dated < t, fill at the ES.c.0 15:59 ET bar open,
held-contract rolls at the outgoing last close / incoming first open, ES cost per contract side = the engine G0 run's
average). The twin must reproduce the engine's G0 cycle totals (per-cycle corr >= 0.99 and |sum diff| <= 5 % of
sum |engine cycle net|) before the draws are read (R2 K7). UNVALIDATED (CLAUDE.md rule 6).
Run: ``uv run python f3_000006r_k7.py > f3_000006r_k7_out.md``.
"""
from __future__ import annotations

import math
import pickle
import resource
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quote_lib as Q  # noqa: E402
import vrp_options_lib as V  # noqa: E402
import wing_lib as W  # noqa: E402
import f3_000005_vrp as F5  # noqa: E402
import quote_book as B  # noqa: E402
import book_lines as L  # noqa: E402

FEE = 1.30
SIG_FLOOR = 0.05


def bars(st, sess):
    """SPX 15:57 ET close per session (bar labelled last SPX RTH bar - 3 min) and the ES.c.0 bar labelled last - 1 min:
    open, contract; ES first open / last close per contract (roll prices)."""
    spx = st.as_of(V.CUTOFF, "SPX", ["close"], table="bars_1m")
    et = pd.to_datetime(spx["event_time"], utc=True).dt.tz_convert(V.NY)
    d = pd.DataFrame({"date": et.dt.tz_localize(None).dt.normalize().to_numpy(), "mod": (et.dt.hour * 60 + et.dt.minute).to_numpy(),
                      "close": spx["close"].astype(float).to_numpy()})
    d = d[d["date"] >= pd.Timestamp("2019-12-01")]
    del spx
    es = st.as_of(V.CUTOFF, "ES.c.0", ["open", "close", "contract_id", "session_phase"], table="bars_1m")
    et = pd.to_datetime(es["event_time"], utc=True).dt.tz_convert(V.NY)
    e = pd.DataFrame({"date": et.dt.tz_localize(None).dt.normalize().to_numpy(), "mod": (et.dt.hour * 60 + et.dt.minute).to_numpy(),
                      "open": es["open"].astype(float).to_numpy(), "close": es["close"].astype(float).to_numpy(),
                      "cid": es["contract_id"].astype(str).to_numpy(), "ph": es["session_phase"].astype(str).to_numpy()})
    e = e[e["date"] >= pd.Timestamp("2019-12-01")]
    del es
    return d, e


def main() -> None:
    P = print
    base, lads, _ = W.load_all2()
    dec = pickle.load((W.SCRATCH / "f3_000006r_decisions.pkl").open("rb"))
    R0 = dec["R"]
    eng = pickle.load((W.SCRATCH / "f3_000006r_G0.pkl").open("rb"))
    st = V.Store(V.STORE_ROOT)
    ct = F5.cycle_table(base, lads)
    spx, es = bars(st, base.sess)
    cm = base.last_mod
    spx["cm"] = spx["date"].map(cm)
    S1557 = spx[spx["mod"] == spx["cm"] - 3].set_index("date")["close"]
    es["cm"] = es["date"].map(cm)
    e1559 = es[(es["mod"] == es["cm"] - 1) & (es["ph"] == "rth")].set_index("date")
    es_first_open = es.groupby("cid")["open"].first().to_dict()
    es_last_close = es.groupby("cid")["close"].last().to_dict()
    del spx, es
    # engine ES cost per contract side (G0 run)
    f = eng["fills"]; ef = f[f["instrument"] == B.ES]
    es_side = float((ef["half_spread"] + ef["impact"] + ef["fees"]).sum() / ef["qty"].sum())
    # per-cycle cached inputs
    C = {}
    for T, r in ct.iterrows():
        lad = lads[T]
        i_dec = int(r["i_dec"])
        cq = Q.cycle_quotes(st, base.ids_by_exp[T], r["D"], r["E"], T)
        win = lad.dates[(lad.dates >= r["E"]) & (lad.dates < T)]
        C[T] = {"cq": cq, "lad": lad, "i_dec": i_dec, "E": r["E"], "D": r["D"], "S_D": float(lad.S[i_dec]), "win": win,
                "set": float(base.set_[T]), "sigma0": float(R0.loc[T, "sigma_atm_q"])}

    def sigma_impact(lad, i_dec, cp, j):
        c = lad.close[cp][: i_dec + 1, j]
        c = c[np.isfinite(c)][-21:]
        if len(c) <= 5:
            return SIG_FLOOR
        s = float(np.std(np.diff(np.log(c)), ddof=1))
        return max(s, SIG_FLOOR)

    def cycle_total(T, legs) -> tuple[float, float]:
        """(net at 1x, cost at 1x) of one cycle: option legs at E open bid/ask + SET payoff, ES hedge of the shorts."""
        x = C[T]; cq = x["cq"]; lad = x["lad"]; Kidx = pd.Index(cq.K); Ladk = pd.Index(lad.K)
        net = 0.0; cost = 0.0
        live = []
        for l in legs:
            j = Kidx.get_loc(l.K)
            bid = cq.q[("E_open", l.cp, "bid")][j]; ask = cq.q[("E_open", l.cp, "ask")][j]
            if not (np.isfinite(bid) and np.isfinite(ask)) or (l.sign < 0 and bid <= 0):
                continue
            jl = Ladk.get_loc(l.K)
            adv = Q.adv_at(lad, x["i_dec"], np.array([l.K]), l.cp)[0]
            if not (np.isfinite(adv) and adv > 0) or l.qty > math.floor(0.10 * adv):
                continue
            mid = 0.5 * (bid + ask); px = ask if l.sign > 0 else bid
            imp = sigma_impact(lad, x["i_dec"], l.cp, jl) * math.sqrt(l.qty / adv) * l.qty * mid * 100.0
            fee = FEE * l.qty
            payoff = max(0.0, l.K - x["set"]) if l.cp == "P" else max(0.0, x["set"] - l.K)
            net += l.sign * l.qty * 100.0 * (payoff - px) - imp - fee
            cost += 0.5 * (ask - bid) * 100.0 * l.qty + imp + fee
            if l.kind == "short":
                live.append((l, jl))
        opt_net = net
        # ES hedge
        held = 0; prev_f = np.nan; prev_cid = None
        if live:
            Ks = np.array([l.K for l, _ in live]); calls = np.array([l.cp == "C" for l, _ in live])
            pos = np.array([l.sign * l.qty for l, _ in live], float)
            win = x["win"]
            for n, t in enumerate(win):
                if t not in e1559.index or t not in S1557.index:
                    continue
                fpx = float(e1559.loc[t, "open"]); cid = e1559.loc[t, "cid"]
                if held != 0:
                    if cid != prev_cid:
                        net += held * ((es_last_close[prev_cid] - prev_f) + (fpx - es_first_open[cid])) * 50.0
                        net -= 2 * abs(held) * es_side; cost += 2 * abs(held) * es_side
                    else:
                        net += held * (fpx - prev_f) * 50.0
                last = (n == len(win) - 1)
                if last:
                    target = 0
                else:
                    i_t = lad.dates.get_loc(t)
                    sig = np.empty(len(live))
                    for m, (l, jl) in enumerate(live):
                        iv = lad.iv[l.cp][:i_t, jl]
                        ok = np.flatnonzero(np.isfinite(iv))
                        sig[m] = iv[ok[-1]] if len(ok) else x["sigma0"]
                    now = (pd.Timestamp(t).tz_localize(V.NY) + pd.Timedelta(minutes=int(cm[t]) - 2, seconds=1)).tz_convert("UTC")
                    d = B.bs_delta(float(S1557.loc[t]), Ks, B.tau_years(now, T), sig, calls)
                    target = -int(round(2.0 * float(np.sum(pos * d))))
                if abs(target - held) >= 1:
                    net -= abs(target - held) * es_side; cost += abs(target - held) * es_side
                    held = target
                prev_f, prev_cid = fpx, cid
        return net, cost, opt_net

    # validation against the engine G0
    sess = base.sess[(base.sess >= ct["E"].min()) & (base.sess <= ct.index.max())]
    kinds = {inst: kind for c in eng["cycles"] for inst, q, kind, *_ in c.legs}
    df = L.frame(eng, kinds, sess)
    eng_cyc = L.cycle_totals(df["net"], eng["cycles"])
    twr = {T: cycle_total(T, dec["dec"][T]["legs_h1"]) for T in ct.index}
    tw = pd.Series({T: v[0] for T, v in twr.items()})
    tw_opt = pd.Series({T: v[2] for T, v in twr.items()})
    eng_opt = L.cycle_totals(df["n_short"] + df["n_tail"], eng["cycles"])
    eng_es = L.cycle_totals(df["n_es"], eng["cycles"])
    dopt = (tw_opt - eng_opt); des = ((tw - tw_opt) - eng_es)
    corr = float(np.corrcoef(tw, eng_cyc.reindex(tw.index))[0, 1])
    rel = float(abs(tw.sum() - eng_cyc.sum()) / eng_cyc.abs().sum())
    ok = corr >= 0.99 and rel <= 0.05
    P("# F3-000006r K7 — random-band control on cycle totals (twin), rules 59e9b9f\n")
    P(f"Twin vs engine G0 cycle totals (1x): per-cycle corr {corr:.4f}, |sum twin - sum engine| / sum|engine| {rel:.4f} "
      f"(twin {tw.sum():,.0f}, engine {eng_cyc.sum():,.0f} USD); max |diff| per cycle {float((tw - eng_cyc).abs().max()):,.0f} USD; "
      f"ES cost per contract side from the engine run {es_side:.3f} USD. Line: corr >= 0.99 and <= 5 % -> "
      f"**{'twin accepted' if ok else 'twin REJECTED: K7 NOT COMPUTED'}**.\n")
    P(f"Diagnostic split: option legs twin - engine: sum {dopt.sum():,.0f}, max |.| {dopt.abs().max():,.0f}; ES hedge twin - engine: "
      f"sum {des.sum():,.0f}, max |.| {des.abs().max():,.0f}; corr of the ES parts {np.corrcoef(tw - tw_opt, eng_es)[0, 1]:.4f}; worst ES cycles "
      + ", ".join(f"{T.date()} {v:,.0f}" for T, v in des.abs().sort_values().tail(4).items()) + "\n")
    n_sess = len(sess)
    P(f"Engine G0 cycle SR (1x) {L.cycle_sr(eng_cyc, n_sess):.3f}; twin G0 {L.cycle_sr(tw, n_sess):.3f}.\n")
    if not ok:
        return
    rng = np.random.default_rng(0)
    rows = []
    for k in range(200):
        fl = float(rng.uniform(0.75, 0.88)); ce = float(rng.uniform(1.04, 1.15)); cmul = float(rng.uniform(0.0075, 0.015))
        _ = int(rng.integers(0, 5))   # entry offset drawn for seed compatibility with debate 6, forced to 0 (R2 K7: only E_k is quoted)
        tot = {}
        for T, x in C.items():
            legs, _i = Q.build_strip_q(x["cq"], x["lad"], x["i_dec"], x["S_D"], h=1, floor=fl, ceil=ce, cm=cmul)
            tot[T] = cycle_total(T, legs)[0]
        tot = pd.Series(tot)
        rows.append({"draw": k, "floor": fl, "ceil": ce, "cm": cmul, "csr_1x": L.cycle_sr(tot, n_sess), "net": tot.sum()})
    K7 = pd.DataFrame(rows)
    s = K7["csr_1x"].to_numpy()
    med = float(np.median(s)); pos = float(np.mean(s > 0)); p95 = float(np.quantile(s, 0.95))
    P(f"200 draws (seed 0): floor U[0.75, 0.88] F, ceiling U[1.04, 1.15] F, step U[0.0075, 0.015]/F, h = 1, entry u = 0, 1x.\n")
    P(f"cycle SR quantiles 5/25/50/75/95 %: {np.round(np.quantile(s, [0.05, 0.25, 0.5, 0.75, 0.95]), 3).tolist()}; share > 0 {pos:.3f}; "
      f"median {med:.3f}; corr(SR, floor) {np.corrcoef(K7['csr_1x'], K7['floor'])[0, 1]:.2f}, ceiling {np.corrcoef(K7['csr_1x'], K7['ceil'])[0, 1]:.2f}, "
      f"step {np.corrcoef(K7['csr_1x'], K7['cm'])[0, 1]:.2f}. Engine G0 cycle SR {L.cycle_sr(eng_cyc, n_sess):.3f} vs draws p95 {p95:.3f}.\n")
    P(f"**K7 {'pass' if (med > 0 and pos >= 0.70) else 'KILL (no-mechanism)'}** (median > 0 and >= 70 % positive required).\n")
    pd.to_pickle({"K7": K7, "tw": tw, "eng_cyc": eng_cyc, "corr": corr, "rel": rel}, W.SCRATCH / "f3_000006r_k7.pkl")
    P(f"Peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.2f} GB.")


if __name__ == "__main__":
    main()
