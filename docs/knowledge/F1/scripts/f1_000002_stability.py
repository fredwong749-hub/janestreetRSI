"""F1-000002 (debate 2, R3): stability of the validated rolling log-HAR4 forecast under the fixed-rule choices that the
registered feature family will hard-code, plus lookback sufficiency and NaN frequency. Store.as_of only; no engine.

Run: uv run python docs/knowledge/F1/scripts/f1_000002_stability.py --store-root /home/fredw/quant/quant-vol-rsi/data/canonical \
         --out docs/knowledge/F1/scripts/f1_000002_stability_out.md
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import f1_000001_falsify as F  # noqa: E402
from src.data.store import Store  # noqa: E402


def chain_variant(bars: pd.DataFrame, bridge_missing_10: bool, rescale_early_close: bool) -> pd.DataFrame:
    """The 10:00 chain with two of the fixed rules switched: bridging a missing 10:00 bar (window spans 2 sessions)
    and rescaling early-close windows to a full-session return count."""
    ch = F.chain_1010(bars)
    out = ch.copy()
    if bridge_missing_10:
        # recompute with no NaN-ing of windows around missing 10:00 bars: the raw window sums are the bridged values
        b = bars.sort_values("event_time").reset_index(drop=True)
        c = np.log(b["close"].astype(float).to_numpy()); r2 = np.r_[np.nan, np.diff(c) ** 2]
        t = b["event_time"].to_numpy(); same_min = np.r_[False, np.diff(t) == np.timedelta64(60, "s")]
        date = b["date"].to_numpy(); new_day = np.r_[True, date[1:] != date[:-1]]
        r2 = np.where((same_min | new_day) & np.isfinite(r2), r2, np.nan)
        mod = b["minute_of_day"].to_numpy(); sess = pd.factorize(b["date"])[0]
        win = sess + (mod > F.DECISION_MIN).astype(int)
        rv = pd.DataFrame({"win": win, "r2": r2}).groupby("win")["r2"].sum(min_count=1)
        out["Y"] = rv.reindex(range(len(out))).to_numpy()
    if rescale_early_close:
        full = out["n_ret"].median()
        short = out["n_ret"] < 0.8 * full
        out.loc[short, "Y"] = out.loc[short, "Y"] * full / out.loc[short, "n_ret"]
    return out


def evaluate(ch: pd.DataFrame, store: Store, s2_correction: bool, window: int = 1000) -> dict[str, float]:
    Y = ch["Y"]; y = Y.shift(-1)
    X = pd.DataFrame({"d": Y, "w": Y.rolling(5).mean(), "m": Y.rolling(22).mean(), "o": ch["O"]})
    df = pd.concat([y.rename("y"), X], axis=1).dropna()
    yy = np.log(df["y"].to_numpy()); A = np.column_stack([np.ones(len(df)), np.log(df[X.columns].to_numpy())])
    fc = np.full(len(df), np.nan)
    for i in range(window, len(df)):
        beta, *_ = np.linalg.lstsq(A[i - window:i], yy[i - window:i], rcond=None)
        f = A[i] @ beta
        if s2_correction:
            f += 0.5 * float(np.mean((yy[i - window:i] - A[i - window:i] @ beta) ** 2))
        fc[i] = np.exp(f)
    fc = pd.Series(fc, index=df.index)
    vix = F.load_vix(store); vix_d = ((vix / 100.0) ** 2 / 252.0).reindex(ch.index).shift(1)
    vix_adj = vix_d * (Y / vix_d).expanding(min_periods=250).mean().shift(1)
    all_ = pd.concat([y.rename("y"), fc.rename("fc"), X["d"].rename("rw"), vix_adj.rename("vix_adj")], axis=1).loc["2010-06-07":"2025-06-30"].dropna()
    yv = all_["y"].to_numpy()
    L = {k: F.qlike_series(yv, all_[k].to_numpy()) for k in ("fc", "rw", "vix_adj")}
    yrs = all_.groupby(all_.index.year).apply(lambda g: F.qlike_series(g["y"].to_numpy(), g["fc"].to_numpy()).mean() < F.qlike_series(g["y"].to_numpy(), g["rw"].to_numpy()).mean())
    m = F.mz(yv, all_["fc"].to_numpy())
    return {"n": len(all_), "first_oos": str(all_.index.min().date()), "QLIKE_fc": L["fc"].mean(), "QLIKE_rw": L["rw"].mean(),
            "QLIKE_vix_adj": L["vix_adj"].mean(), "years_beat_rw": f"{int(yrs.sum())}/{len(yrs)}", "MZ_slope": m["b"],
            "DM_t_vs_vix_adj": F.nw_t(L["fc"] - L["vix_adj"]), "DM_t_vs_rw": F.nw_t(L["fc"] - L["rw"])}


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--store-root", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    store = Store(a.store_root); bars = F.load_spx_rth(store)
    lines = [f"# F1-000002 stability output (as-of {F.CUTOFF}, store {a.store_root})", ""]
    base = F.chain_1010(bars)
    rows = {}
    rows["baseline (NaN on missing 10:00, early close unscaled, s2/2 on)"] = evaluate(base, store, True)
    rows["bridge missing 10:00 bar"] = evaluate(chain_variant(bars, True, False), store, True)
    rows["rescale early-close windows"] = evaluate(chain_variant(bars, False, True), store, True)
    rows["s2/2 correction off"] = evaluate(base, store, False)
    rows["window 750"] = evaluate(base, store, True, window=750)
    rows["window 1250"] = evaluate(base, store, True, window=1250)
    lines += ["## Sensitivity of the rolling log-HAR4 (window 1000 unless stated) to the fixed-rule choices", F.fmt(pd.DataFrame(rows).T, "{:.4f}"), ""]
    # lookback sufficiency: calendar days spanned by 1000 complete pairs + 22-session components, at every session
    idx = base.index
    pairs_ok = base["Y"].notna() & base["Y"].shift(-1).notna() & base["O"].notna()
    pos = np.flatnonzero(pairs_ok.to_numpy())
    spans = []
    for k in range(1000 + 22, len(pos)):
        spans.append((idx[pos[k]] - idx[pos[k - 1000 - 22]]).days)
    spans = pd.Series(spans)
    lines += ["## Lookback sufficiency: calendar days spanned by the last 1000 complete (d, d+1) pairs plus the 22-session components",
              f"min {spans.min()}, median {spans.median():.0f}, max {spans.max()} days over {len(spans)} decision sessions; "
              f"registry lookback 1,500 days covers the maximum: {'yes' if spans.max() <= 1500 else 'NO'}", ""]
    es_win = base.loc["2010-06-07":"2025-06-30"]
    lines += ["## NaN frequency in the ES window (2010-06-07..2025-06-30)",
              f"sessions {len(es_win)}; Y NaN {int(es_win['Y'].isna().sum())}; O NaN {int(es_win['O'].isna().sum())}; "
              f"sessions without a 10:00 bar {int((~es_win['has_10']).sum())}: " + ", ".join(str(d.date()) for d in es_win.index[~es_win['has_10']]), ""]
    Path(a.out).write_text("\n".join(lines), encoding="utf-8"); print("\n".join(lines))


if __name__ == "__main__":
    main()


def time_one_call(store_root: str, T: str = "2024-06-14T14:01:01Z", lookback_days: int = 1600) -> dict[str, float]:
    """S4 (Critic R2): wall time of ONE online-style evaluation of har4_log_fc_1d at T: Store.as_of fetch of the
    lookback window, chain build (incl. the per-session registered rv_rth_30m calls), rolling-1000 log OLS, forecast.
    This is the Lead's reference implementation, an upper bound for the Implementer's."""
    import time
    store = Store(store_root)
    t0 = time.perf_counter()
    Tts = pd.Timestamp(T)
    df = store.as_of(Tts, "SPX", ["close", "session_phase"], table="bars_1m")
    t1 = time.perf_counter()
    df = df[(df["session_phase"] == "rth") & (pd.to_datetime(df["event_time"], utc=True) >= Tts - pd.Timedelta(days=lookback_days))][["event_time", "close"]].reset_index(drop=True)
    df["event_time"] = pd.to_datetime(df["event_time"], utc=True)
    local = df["event_time"].dt.tz_convert(F.NY)
    df["date"] = local.dt.tz_localize(None).dt.normalize(); df["minute_of_day"] = local.dt.hour * 60 + local.dt.minute
    ch = F.chain_1010(df)
    t2 = time.perf_counter()
    Y = ch["Y"]; y = Y.shift(-1)
    X = pd.DataFrame({"d": Y, "w": Y.rolling(5).mean(), "m": Y.rolling(22).mean(), "o": ch["O"]})
    pairs = pd.concat([y.rename("y"), X], axis=1).dropna()
    A = np.column_stack([np.ones(len(pairs)), np.log(pairs[X.columns].to_numpy())]); yy = np.log(pairs["y"].to_numpy())
    beta, *_ = np.linalg.lstsq(A[-1000:], yy[-1000:], rcond=None)
    s2 = float(np.mean((yy[-1000:] - A[-1000:] @ beta) ** 2))
    x = np.r_[1.0, np.log(X.dropna().iloc[-1].to_numpy())]
    fc = float(np.exp(x @ beta + 0.5 * s2))
    t3 = time.perf_counter()
    return {"fetch_s": t1 - t0, "chain_s": t2 - t1, "ols_s": t3 - t2, "total_s": t3 - t0, "n_sessions": len(ch), "n_pairs": len(pairs), "forecast": fc}


if __name__ == "__main__" and "--time-only" in sys.argv:
    pass
