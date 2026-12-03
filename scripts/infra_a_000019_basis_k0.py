"""INFRA-A-000019 K0 facts for the registered basis features (Store.as_of only; no strategy, no payoff, no verdict).

Builds the session panel with the SAME code path as the registered features (``src.features.basis.Inputs`` /
``state_at``) from one ``Store.as_of`` read at 2025-06-30 23:59:59 UTC (every state component is point-in-time inside
``state_at``: the rate is the last row visible at the 15:59 bar + 61 s, the dividend window ends > 250 days before d),
then reports, on weekly D = the last NYSE session of each calendar week (last NY date with an SPX RTH bar):

* coverage of the strict 15:59 ET SPX and ES-front bars (and of the next contract, for the calendar spread);
* AR(1) of weekly b^w (``es_basis_full_bpw``), and of the literal ex-date q-hat variant (diagnostic);
* corr(b^w, c^w) with c^w = ``es_calspread_minus_r_bpw``; corr(b^w, its 4-week change).

Also checks that the registry value at T = D 16:00:01 ET equals the panel value on 40 random weeks (runtime.offline).
Output: docs/infra/features_basis_k0_out.md.  Run: ``.venv/bin/python scripts/infra_a_000019_basis_k0.py``.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from src.data.store import Store  # noqa: E402
from src.features import basis as B  # noqa: E402
from src.features import runtime as fr  # noqa: E402

CUT = pd.Timestamp("2025-06-30 23:59:59", tz="UTC")
OUT = REPO / "docs" / "infra" / "features_basis_k0_out.md"
ROOT = Path("/home/fredw/quant/quant-vol-rsi/data/canonical")
_lines: list[str] = []


def P(s: str = "") -> None:
    print(s, flush=True)
    _lines.append(s)


def ar1(x: pd.Series) -> tuple[float, int]:
    x = x.dropna()
    a, b = x.iloc[1:].to_numpy(), x.shift(1).iloc[1:].to_numpy()
    ok = np.isfinite(a) & np.isfinite(b)
    return float(np.corrcoef(a[ok], b[ok])[0, 1]), int(ok.sum())


def main() -> None:
    t0 = time.time()
    root = ROOT if (ROOT / "bars_1m").exists() else REPO / "data" / "canonical"
    st = Store(root)
    es = sorted(i for i in st.instruments("bars_1m") if i.startswith(B.ES_PREFIX))
    bars = st.as_of(CUT, ["SPX", *es], ["close", "session_phase"], table="bars_1m")
    spx = bars[bars["instrument_id"] == "SPX"]
    loc = spx["event_time"].dt.tz_convert(B.NY)
    sessions = pd.DatetimeIndex(loc[spx["session_phase"] == "rth"].dt.tz_localize(None).dt.normalize().unique()).sort_values()
    ev = pd.concat([bars.drop(columns=["session_phase"]),
                    st.as_of(CUT, B.RATE_ID, ["rate_pct"], table="rates_daily"),
                    st.as_of(CUT, B.SPY_ID, ["amount", "action_type"], table="corporate_actions")], ignore_index=True)
    del bars, spx, loc
    inp = B.Inputs(ev, CUT, pd.Timedelta(days=10_000), pd.Timedelta(days=10_000), need_divs=True)
    del ev
    # panel on every NYSE session (a session without an SPX 15:59 bar is a row of NaN)
    rows = []
    for k in sessions[sessions >= "2010-06-07"]:
        d = np.datetime64(k.date(), "D")
        s = B.state_at(inp, d)
        s["b_exdate"] = B.state_at(inp, d, "exdate")["b_bpw"]
        rows.append({"d": k, **s})
    p = pd.DataFrame(rows).set_index("d")
    wk = p.groupby(p.index.to_period("W-FRI")).tail(1)   # weekly D = last NYSE session of the week
    wk.index = wk.index.normalize()
    P("# INFRA-A-000019 K0 facts: es_basis_full_bpw / es_calspread_minus_r_bpw / es_basis_full_bpw_chg4")
    P()
    P(f"Store {root} as of {CUT}; Store.as_of only; same code path as the registered features (src/features/basis.py). "
      "Weekly D = last NYSE session (SPX RTH bar) of each calendar week. NOT a backtest; no payoff, no verdict.")
    P()
    P("## Coverage of the strict 15:59 ET bars on weekly D")
    P()
    P("| window | weeks | SPX 15:59 | ES front 15:59 | both (b^w defined) | ES next 15:59 (c^w defined) |")
    P("|---|---|---|---|---|---|")
    for lab, lo, hi in [("2010-06..2023-12", "2010-06-07", "2023-12-31"), ("2010-06..2025-06", "2010-06-07", "2025-06-30"),
                        ("2014-01..2025-06", "2014-01-01", "2025-06-30")]:
        w = wk[(wk.index >= lo) & (wk.index <= hi)]
        P(f"| {lab} | {len(w)} | {w['S'].notna().mean():.3f} | {w['F1'].notna().mean():.3f} | "
          f"{w['b_bpw'].notna().mean():.3f} | {w['c_bpw'].notna().mean():.3f} |")
    w = wk[(wk.index >= "2010-06-07") & (wk.index <= "2023-12-31")]
    miss = w[w["b_bpw"].isna()]
    P()
    P(f"2010-06..2023-12 weeks without b^w: {len(miss)} ({', '.join(str(x.date()) for x in miss.index[:12])}"
      f"{' ...' if len(miss) > 12 else ''}); reason: no SPX 15:59 bar {int(miss['S'].isna().sum())} (half days), "
      f"no ES front 15:59 bar {int((miss['S'].notna() & miss['F1'].isna()).sum())}.")
    yr = wk[wk.index <= "2025-06-30"].groupby(wk.index.year[wk.index <= "2025-06-30"])
    P()
    P("Next-contract (c^w) weekly coverage by year: " + ", ".join(f"{y} {g['c_bpw'].notna().mean():.2f}" for y, g in yr))
    tb = pd.cut(w["tau_days"], [14, 35, 63, 91, 120])
    P("Next-contract weekly coverage by front tau (days, 2010-06..2023-12): "
      + ", ".join(f"{iv} {g['c_bpw'].notna().mean():.2f} (n {len(g)})" for iv, g in w.groupby(tb, observed=True)))
    P()
    P("## Distribution and persistence of weekly b^w (bp of spot per week)")
    P()
    P("| window | n | mean | sd | AR(1) b^w | AR(1) c^w | corr(b^w, c^w) | AR(1) b^w ex-date q-hat (diagnostic) | sd ex-date variant |")
    P("|---|---|---|---|---|---|---|---|---|")
    for lab, lo, hi in [("2010-06..2023-12", "2010-06-07", "2023-12-31"), ("2014-01..2023-12", "2014-01-01", "2023-12-31"),
                        ("2014-01..2025-06", "2014-01-01", "2025-06-30"), ("2010-06..2025-06", "2010-06-07", "2025-06-30"),
                        ("2024-01..2025-06", "2024-01-01", "2025-06-30")]:
        x = wk[(wk.index >= lo) & (wk.index <= hi)]
        a, n = ar1(x["b_bpw"])
        ac, _ = ar1(x["c_bpw"])
        both = x[["b_bpw", "c_bpw"]].dropna()
        ae, _ = ar1(x["b_exdate"])
        P(f"| {lab} | {n} | {x['b_bpw'].mean():.3f} | {x['b_bpw'].std():.3f} | {a:.3f} | {ac:.3f} | "
          f"{both.corr().iloc[0, 1]:.3f} (n {len(both)}) | {ae:.3f} | {x['b_exdate'].std():.3f} |")
    x = wk[(wk.index >= "2014-01-01") & (wk.index <= "2025-06-30")]
    lvl = (x["b_bpw"] * x["tau_days"] / 7.0)   # bp of spot (level, not per week)
    a_lvl, _ = ar1(lvl)
    P()
    P(f"Level form (bp of spot, b^w x tau weeks) 2014-01..2025-06: mean {lvl.mean():.2f}, sd {lvl.std():.2f}, AR(1) {a_lvl:.3f}.")
    chg = wk["b_bpw"] - wk["b_bpw"].shift(4)
    P(f"Weekly 4-week change (panel analogue of es_basis_full_bpw_chg4) 2014-01..2025-06: sd {chg[x.index].std():.3f}, "
      f"AR(1) {ar1(chg[x.index])[0]:.3f}.")
    P()
    P("Ex-date variant = q-hat from whole SPY distributions with ex-dates in (d-365, E1-365] (the literal reading of the "
      "brief). It counts 0 or 1 quarterly distribution depending on where last year's third Friday falls, so b^w jumps by "
      "up to ~20 bp/week when tau is short; the registered feature accrues each distribution over its quarter instead.")
    P()
    P("By year (weekly b^w): " + ", ".join(f"{y} mean {g['b_bpw'].mean():+.2f} sd {g['b_bpw'].std():.2f}"
                                         for y, g in wk[wk.index <= "2025-06-30"].groupby(wk.index.year[wk.index <= "2025-06-30"])))
    # ---- registry parity: runtime.offline at D 16:00:01 ET equals the panel row
    fr.configure(st)
    rng = np.random.default_rng(19)
    pick = rng.choice(len(wk[wk["b_bpw"].notna()]), 40, replace=False)
    sub = wk[wk["b_bpw"].notna()].iloc[np.sort(pick)]
    bad = 0
    for k, row in sub.iterrows():
        T = pd.Timestamp(f"{k.date()} 16:00:01").tz_localize(B.NY)
        v = fr.offline("es_basis_full_bpw", T, "ES")
        c = fr.offline("es_calspread_minus_r_bpw", T, "ES")
        okc = (np.isnan(c) and np.isnan(row["c_bpw"])) or abs(c - row["c_bpw"]) < 1e-9
        if not (abs(v - row["b_bpw"]) < 1e-9 and okc):
            bad += 1
    P()
    P(f"Registry check: runtime.offline at D 16:00:01 ET == panel value on {len(sub) - bad}/{len(sub)} random weeks "
      "(b^w and c^w).")
    P()
    P(f"wall {time.time() - t0:.0f} s")
    OUT.write_text("\n".join(_lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
