"""F1-000003r R3 (rules 59e9b9f on card d286e63): decisions from ``Store.as_of`` (D_k close-sample mids, HAR4 forecast made
at D_k 10:00, options_daily volume for ADV) and one engine run per book. UNVALIDATED (CLAUDE.md rule 6).
Usage: ``uv run python f1_000003r_run.py decide`` then ``... run U|L|G0|G2`` (one engine book per process: RAM).
Books: U = short S straddles + S 10-delta puts every cycle; L = long S straddles every cycle; G0 / G2 direct runs
(the composition check of R2 §(d)); G1 and the S2-3 permutations are composed from U and L in ``f1_000003r_lines.py``.
"""
from __future__ import annotations

import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

F3S = Path(__file__).resolve().parents[2] / "F3" / "scripts"
sys.path.insert(0, str(F3S))
import quote_lib as Q  # noqa: E402
import vrp_options_lib as V  # noqa: E402
import wing_lib as W  # noqa: E402
import f3_000005_vrp as F5  # noqa: E402
import quote_book as B  # noqa: E402

S = 4
DEC = W.SCRATCH / "f1_000003r_decisions.pkl"


def pick(cq, K, ok: np.ndarray, adv: np.ndarray, target: float, q: int, outward: int) -> tuple[float, int]:
    """nearest quoted strike to target with ok and ADV >= 10 q; if the nearest ok strike fails ADV, step outward
    (outward = -1 lower for puts, +1 higher for calls). Returns (strike, steps taken) or (nan, -1)."""
    cand = np.flatnonzero(ok)
    if len(cand) == 0:
        return float("nan"), -1
    j0 = cand[np.argmin(np.abs(K[cand] - target))]
    order = [j for j in (cand[cand <= j0][::-1] if outward < 0 else cand[cand >= j0])]
    for n, j in enumerate(order):
        if np.nan_to_num(adv[j]) >= 10 * q:
            return float(K[j]), n
    return float("nan"), -1


def decide() -> None:
    base, lads, _ = W.load_all2()
    ct = F5.cycle_table(base, lads)
    st = V.Store(V.STORE_ROOT)
    rows = []
    for T, r in ct.iterrows():
        D, E, lad = r["D"], r["E"], lads[T]
        i_dec = int(r["i_dec"])
        cq = Q.cycle_quotes(st, base.ids_by_exp[T], D, E, T)
        S_D = float(lad.S[i_dec]); tau = V.tau_years(D, T)
        sig, K_A = Q.sigma_atm_q(cq, "D_close", S_D, tau)
        K = cq.K
        advP, advC = Q.adv_at(lad, i_dec, K, "P"), Q.adv_at(lad, i_dec, K, "C")
        bothb = Q.has_bid(cq, "D_close", "P") & Q.has_bid(cq, "D_close", "C")
        out = {"T": T, "D": D, "E": E, "S_D": S_D, "tau": tau, "sigma_atm_q": sig, "K_A": K_A, "sigma_atm_trade": r["sigma_atm"],
               "har_fc": r["har_fc"], "vix": r["vix"]}
        for q in sorted({S, 1, 2, 3, 5, 6, 7, 8}):
            kp, sp = pick(cq, K, bothb, advP, K_A, q, -1)
            kc, sc = pick(cq, K, bothb, advC, K_A, q, +1)
            kt = V.delta_strike(S_D, sig, tau, 0.10, False)
            kpt, st_ = pick(cq, K, Q.has_ask(cq, "D_close", "P"), advP, kt, q, -1)
            out[f"q{q}"] = {"KP": kp, "KC": kc, "Kput": kpt, "steps": (sp, sc, st_)}
        out["g"] = np.log(sig ** 2) - np.log(r["har_fc"])
        out["g_trade"] = np.log(r["sigma_atm"] ** 2) - np.log(r["har_fc"])
        rows.append(out)
    R = pd.DataFrame(rows).set_index("T")
    R["q_G2"] = [int(round(S * min(2.0, max(0.0, g / 0.594)))) for g in R["g"]]
    with DEC.open("wb") as fh:
        pickle.dump(R, fh)
    print(R[["D", "E", "K_A", "sigma_atm_q", "sigma_atm_trade", "g", "g_trade", "q_G2"]].to_string())


def legs(T, row, state: str, q: int):
    d = row[f"q{q}"]
    if state == "short":
        return [(B.opt_id(T, "P", d["KP"]), -q, "short", True, "P", d["KP"]), (B.opt_id(T, "C", d["KC"]), -q, "short", True, "C", d["KC"]),
                (B.opt_id(T, "P", d["Kput"]), +q, "tail", False, "P", d["Kput"])]
    return [(B.opt_id(T, "P", d["KP"]), +q, "long", True, "P", d["KP"]), (B.opt_id(T, "C", d["KC"]), +q, "long", True, "C", d["KC"])]


def merge_legs(L):
    """two legs on the same contract (the 10-delta put on the ATM strike never happens; checked) are refused."""
    ids = [x[0] for x in L]
    assert len(ids) == len(set(ids)), f"duplicate contract in one cycle: {ids}"
    return L


def book(name: str, R: pd.DataFrame) -> list[B.Cycle]:
    out = []
    for T, row in R.iterrows():
        if name == "U":
            st, q = "short", S
        elif name == "L":
            st, q = "long", S
        elif name == "G0":
            st, q = ("short" if row["g"] > 0 else "long"), S
        elif name == "G2":
            st, q = "short", int(row["q_G2"])
            if q == 0:
                continue
        else:
            raise ValueError(name)
        out.append(B.Cycle(T, row["D"], row["E"], merge_legs(legs(T, row, st, q)), float(row["sigma_atm_q"])))
    return out


def run(name: str) -> None:
    with DEC.open("rb") as fh:
        R = pickle.load(fh)
    base, _, _ = W.load_all2()
    cyc = book(name, R)
    start, end = "2020-01-02", "2025-06-20"
    sess = base.sess[(base.sess >= start) & (base.sess <= end)]
    close_mod = {d: int(m) for d, m in base.last_mod.items() if pd.Timestamp(start) <= d <= pd.Timestamp(end)}
    del base
    res, strat, cfg, wall, rss = B.run_book(cyc, list(sess), close_mod, start, end)
    with (W.SCRATCH / f"f1_000003r_{name}.pkl").open("wb") as fh:
        pickle.dump({"pnl_daily": res.pnl_daily, "fills": res.fills, "settlements": res.settlements, "orders": res.orders,
                     "stats": res.stats, "config_hash": res.config_hash, "snapshot_id": res.snapshot_id,
                     "engine_version": res.engine_version, "digest": res.digest(), "cycles": cyc, "wall": wall, "rss_gb": rss,
                     "n_instruments": len(cfg["instruments"])}, fh)
    print(f"{name}: wall {wall:.0f} s, peak RSS {rss:.2f} GB, instruments {len(cfg['instruments'])}, net {res.stats['net_pnl']:.0f}, "
          f"fills {len(res.fills)}, quotes {res.stats.get('quotes')}")


if __name__ == "__main__":
    if sys.argv[1] == "decide":
        decide()
    else:
        run(sys.argv[2] if sys.argv[1] == "run" else sys.argv[1])
