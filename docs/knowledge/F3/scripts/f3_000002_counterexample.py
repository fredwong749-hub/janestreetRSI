"""F3-000002 counterexample test (debate 2, R3, Lead). Store.as_of only (via f3_lib); not a backtest, not a strategy.
Question: does ANY fixed-size short-VX book with a VX/ES-only hedge or sizing overlay clear D2 (net SR >= 0.5/0.3/>0 at
1x/2x/3x) AND D9 (DD <= 15 % at a 10 % vol target pooled and inside 2018-02 and 2020-03, skew >= -2) on 2013-05-20..
2025-06-27? Convention (engine-faithful): a state seen at settle D acts at the OPEN of D+2 (Cboe rows become available
D+1 08:00 CT, the engine fills at the next daily open); marks settle-to-settle after entry; a contract switch = two
legs at the D+2 open. Costs: $80 per VX contract-side (rth_open bucket), $10.8 per ES contract-side; 1x/2x/3x.
Base book: S = 2 short lots of the k-th eligible contract (rank by expiry among contracts with >= 10 trade dates from
the acting day to expiry), held until the rule forces a switch. ES: ES.c.0 RTH daily open/close from bars_1m (roll =
contract_id change; on a roll day the ES leg earns close - open only, the overnight gap is dropped; documented).
Gating variants V1-V8 (Critic R2 d2 (b), pre-committed; a resulting card would carry n_configs = 8):
  V1 = base_k0, V2 = base_k2, V3 = H1_bw_k1, V4 = H2b_es_beta (trailing causal beta), V5 = H2c_es_halfbeta,
  V6 = H3_vix_le20, V7 = H3_vix_gt20, V8 = H4_k2_es_beta. The remaining rows are declared diagnostics (Proposer H1-H4
  as first written, the Critic's (iii)-(v)), reported but not gating.
Diagnostics added per the Critic: sample ES excess return (close-to-close, from the same daily series), the full-sample
regression of weekly short-VX USD PnL (1 lot, book 1) on weekly ES USD return (1 contract): beta-hat = the data-determined
hedge ratio in contracts, alpha-hat = the post-beta premium; 1-day ES97.5 vs the judge's 1.9 % line; indicative D3/D7
feasibility (DSR with N_eff from the 8 gating series; MinTRL at SR* = 0.5) for the best gating variant.
All variants:
  base_k0 / base_k2 / base_k4           fixed short, nearest / third / fifth eligible contract
  H1_bw_k{0.5,1}                        + long {1,2} lots of the SAME contract while r_D < 0 (state D -> D+2)
  H2_es_fixed                           + short ES at a fixed $80k notional per VX lot, ES qty re-set at VX switches
  H2b_es_beta                           + short ES sized by the trailing 120-day OLS beta of the VX-lot daily PnL on ES
                                        daily PnL (causal, re-set at VX switches)
  H3_vix_le20 / H3_vix_gt20             on only while VIX_D <= 20 / > 20
  H3b_vix_pct                           on only while VIX_D is below its trailing 252-day median
  H4_k2_es_fixed                        third-nearest with the fixed-notional ES hedge
  IV_es_long                            + LONG ES $80k per VX lot (overlay, not a hedge)
  V_rebuild                             size halves (S -> 1) for 20 trade dates after any day with VIX_D - VIX_{D-5} > 5
Usage: uv run python docs/knowledge/F3/scripts/f3_000002_counterexample.py > docs/knowledge/F3/scripts/f3_000002_counterexample_out.md
Memory ~1.5 GB (ES 1-minute bars), wall ~1-2 min.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import f3_lib as L  # noqa: E402

BASE = 1e6
S = 2                      # short lots in the base book
MIN_TD = 10
START = pd.Timestamp("2013-05-20")
END = pd.Timestamp(__import__("os").environ.get("F3_SMOKE_END", "2030-01-01"))   # smoke tests only
COST_VX = 80.0
COST_ES = 10.8
ES_PV = 50.0
ES_NOTIONAL_PER_LOT = 80_000.0
STRESS = dict(L.STRESS); STRESS["2015-08 China deval"] = ("2015-08-17", "2015-09-04"); STRESS = dict(sorted(STRESS.items()))
SPIKES = {"2018-02": ("2018-01-29", "2018-03-02"), "2020-03": ("2020-02-19", "2020-04-03")}


def es_daily(st) -> pd.DataFrame:
    df = st.as_of(L.CUTOFF, "ES.c.0", ["open", "close", "session_phase", "contract_id"], table="bars_1m")
    df = df[df["session_phase"] == "rth"]
    ny = pd.to_datetime(df["event_time"], utc=True).dt.tz_convert("America/New_York")
    df = df.assign(day=ny.dt.tz_localize(None).dt.normalize()).sort_values("event_time")
    g = df.groupby("day")
    out = pd.DataFrame({"open": g["open"].first(), "close": g["close"].last(), "contract": g["contract_id"].first()})
    out["roll"] = out["contract"] != out["contract"].shift()
    out.loc[out.index[0], "roll"] = False
    # daily USD per long contract: close->close within a contract; close - open on a roll day
    out["pnl_long"] = np.where(out["roll"], out["close"] - out["open"], out["close"] - out["close"].shift()) * ES_PV
    return out


def build(st):
    p = L.vx_panel(st); p = p[(p["day"] >= START) & (p["day"] <= END)]
    days = pd.DatetimeIndex(sorted(p["day"].unique()))
    vix = L.vix(st).reindex(days)
    dmap = {d: g[g["settle"].notna()].sort_values("expiry") for d, g in p.groupby("day")}
    cmap = {c: g.set_index("day").sort_index() for c, g in p.groupby("contract")}
    return p, days, vix, dmap, cmap


def td_between(days, a, b) -> int:
    return int(((days > a) & (days <= b)).sum())


def eligible(dmap, days, act_day, k):
    """k-th contract with >= MIN_TD trade dates from act_day to expiry, as seen on the last trade date before act_day."""
    rows = dmap[act_day]
    ok = rows[[td_between(days, act_day, e) >= MIN_TD for e in rows["expiry"]]]
    return ok.iloc[k] if len(ok) > k else None


def simulate(days, vix, dmap, cmap, es, k: int, variant: str) -> dict:
    """Daily loop. Decisions use state at settle D (index i); they act at the open of day i+2."""
    n = len(days)
    pos: dict[str, float] = {}          # VX contract -> lots (negative = short), effective from today's open
    es_q = 0.0                          # ES contracts (negative = short)
    pnl_vx = np.zeros(n); pnl_es = np.zeros(n); fills_vx = np.zeros(n); fills_es = np.zeros(n)
    exposure = np.zeros(n)
    pending: dict[int, dict] = {}       # act index -> {"vx": {contract: lots}, "es": qty}
    base_contract = None
    vx_lot_pnl_hist: list[float] = []; es_pnl_hist: list[float] = []
    rebuild_until = -1
    r_hist = {}
    for i, d in enumerate(days):
        # ---- act on pending decisions (made two trade dates ago)
        if i in pending:
            new = pending.pop(i)
            tgt = new["vx"]
            for c in set(pos) | set(tgt):
                q_old, q_new = pos.get(c, 0.0), tgt.get(c, 0.0)
                if q_new != q_old:
                    fills_vx[i] += abs(q_new - q_old)
                    row = cmap[c].loc[d] if d in cmap[c].index else None
                    if row is None or pd.isna(row["open"]) or pd.isna(row["settle"]):
                        continue
                    # the changed quantity earns open->settle today; the unchanged part settle->settle
                    pnl_vx[i] += (q_new - q_old) * (row["settle"] - row["open"]) * L.PV
                    prev_s = cmap[c]["settle"].shift(1).get(d, np.nan)
                    if q_old != 0 and pd.notna(prev_s):
                        pnl_vx[i] += q_old * (row["settle"] - prev_s) * L.PV
                    pos[c] = q_new
                else:
                    if q_old != 0:
                        row = cmap[c].loc[d] if d in cmap[c].index else None
                        prev_s = cmap[c]["settle"].shift(1).get(d, np.nan)
                        if row is not None and pd.notna(row["settle"]) and pd.notna(prev_s):
                            pnl_vx[i] += q_old * (row["settle"] - prev_s) * L.PV
            pos = {c: q for c, q in pos.items() if q != 0}
            es_new = new["es"]
            if es_new != es_q:
                fills_es[i] += abs(es_new - es_q)
                if d in es.index:
                    pnl_es[i] += (es_new - es_q) * (es.loc[d, "close"] - es.loc[d, "open"]) * ES_PV
                    if es_q != 0:
                        pnl_es[i] += es_q * es.loc[d, "pnl_long"]
                es_q = es_new
            else:
                if es_q != 0 and d in es.index:
                    pnl_es[i] += es_q * es.loc[d, "pnl_long"]
        else:
            for c, q in pos.items():
                prev_s = cmap[c]["settle"].shift(1).get(d, np.nan)
                s = cmap[c]["settle"].get(d, np.nan)
                if pd.notna(s) and pd.notna(prev_s):
                    pnl_vx[i] += q * (s - prev_s) * L.PV
            if es_q != 0 and d in es.index:
                pnl_es[i] += es_q * es.loc[d, "pnl_long"]
        exposure[i] = -sum(pos.values())
        # ---- decide at settle D for the open of D+2
        if i + 2 >= n:
            continue
        act = days[i + 2]
        t = eligible(dmap, days, d, k)
        if t is None:
            continue
        # base contract: keep while still eligible on the acting day, else switch
        if base_contract is not None and d in cmap[base_contract].index and pd.notna(cmap[base_contract].loc[d, "settle"]) \
                and td_between(days, act, pd.Timestamp(base_contract[len("VX.F."):])) >= MIN_TD:
            tgt_c = base_contract          # keep the held contract while it still qualifies on the acting day
        else:
            tgt_c = t["contract"]
        base_contract = tgt_c
        row = cmap[tgt_c].loc[d]
        td_exp = td_between(days, d, row["expiry"])
        r = (row["settle"] - vix.loc[d]) / td_exp if td_exp > 0 and pd.notna(vix.loc[d]) else np.nan
        r_hist[d] = r
        size = S
        if variant == "V_rebuild":
            if i >= 5 and pd.notna(vix.iloc[i]) and pd.notna(vix.iloc[i - 5]) and vix.iloc[i] - vix.iloc[i - 5] > 5:
                rebuild_until = i + 20
            if i <= rebuild_until:
                size = 1
        on = True
        if variant == "H3_vix_le20":
            on = pd.notna(vix.loc[d]) and vix.loc[d] <= 20
        elif variant == "H3_vix_gt20":
            on = pd.notna(vix.loc[d]) and vix.loc[d] > 20
        elif variant == "H3b_vix_pct":
            win = vix.iloc[max(0, i - 252):i + 1].dropna()
            on = len(win) >= 120 and vix.loc[d] < win.median()
        vx_t = {tgt_c: -float(size)} if on else {}
        if variant.startswith("H1_bw") and on and pd.notna(r) and r < 0:
            kh = float(variant.split("k")[-1])
            vx_t[tgt_c] = vx_t[tgt_c] + kh * size   # long overlay on the same contract
            if vx_t[tgt_c] == 0:
                vx_t = {}
        es_t = 0.0
        if on and d in es.index:
            lots = size
            if variant in ("H2_es_fixed", "H4_k2_es_fixed"):
                es_t = -lots * ES_NOTIONAL_PER_LOT / (es.loc[d, "close"] * ES_PV)
            elif variant == "IV_es_long":
                es_t = +lots * ES_NOTIONAL_PER_LOT / (es.loc[d, "close"] * ES_PV)
            elif variant in ("H2b_es_beta", "H2c_es_halfbeta", "H4_k2_es_beta"):
                # trailing 120-day beta of a 1-lot SHORT VX daily PnL on a 1-contract long ES daily PnL (causal)
                if len(vx_lot_pnl_hist) >= 120:
                    y = np.array(vx_lot_pnl_hist[-120:]); x = np.array(es_pnl_hist[-120:])
                    b = np.cov(y, x, ddof=1)[0, 1] / np.var(x, ddof=1) if np.var(x, ddof=1) > 0 else 0.0
                    es_t = -lots * b * (0.5 if variant == "H2c_es_halfbeta" else 1.0)   # short-VX PnL ~ b * ES PnL -> hedge with -b ES per lot
                else:
                    es_t = 0.0
        # ES qty is only re-set when the VX book changes (switch / on-off / size change); otherwise it is carried
        last_vx = pending[i + 1]["vx"] if (i + 1) in pending else pos
        last_es = pending[i + 1]["es"] if (i + 1) in pending else es_q
        if last_vx == vx_t and (last_es != 0) == (es_t != 0):
            es_t = last_es
        pending[i + 2] = {"vx": vx_t, "es": es_t}
        # history for the beta: 1-lot short VX settle-to-settle on the base contract, ES long 1 contract
        prev_s = cmap[tgt_c]["settle"].shift(1).get(d, np.nan)
        if pd.notna(prev_s) and d in es.index and pd.notna(es.loc[d, "pnl_long"]):
            vx_lot_pnl_hist.append(-(row["settle"] - prev_s) * L.PV); es_pnl_hist.append(es.loc[d, "pnl_long"])
    gross = pd.Series(pnl_vx + pnl_es, index=days)
    cost = pd.Series(fills_vx * COST_VX + fills_es * COST_ES, index=days)
    return {"gross": gross, "cost": cost, "fills_vx": fills_vx.sum(), "fills_es": fills_es.sum(), "exposure": pd.Series(exposure, index=days)}


def stats(res) -> dict:
    g, c = res["gross"], res["cost"]
    yrs = (g.index[-1] - g.index[0]).days / 365.25
    o = {"gross_SR": L.sharpe(g)}
    for m in (1, 2, 3):
        o[f"net{m}x"] = L.sharpe(g - m * c)
    net = g - c
    o["SR_se"] = float(np.sqrt((1 + 0.5 * o["net1x"] ** 2) / yrs))
    sc = L.rescale_to_vol(net, BASE, 0.10)
    o["dd10"] = L.max_dd(sc, BASE)
    for w, (a, b) in SPIKES.items():
        o[f"dd10_{w}"] = L.max_dd(sc.loc[a:b], BASE)
        o[f"pnl10_{w}"] = float(sc.loc[a:b].sum() / BASE)
    nz = net[net != 0]
    o["skew"] = float(nz.skew()) if len(nz) > 10 else np.nan
    q = nz / BASE; o["es975"] = float(-q[q <= q.quantile(0.025)].mean()) if len(q) > 40 else np.nan
    tot = net.sum(); o["top5"] = float(net.nlargest(5).sum() / tot) if tot > 0 else np.nan
    o["pos_yrs13"] = int((net.groupby(net.index.year).sum() > 0).sum())
    o["vol_ann_usd"] = float(net.std(ddof=1) * np.sqrt(252))
    o["gross_usd_yr"] = float(g.sum() / yrs); o["cost_usd_yr"] = float(c.sum() / yrs)
    o["vx_sides_yr"] = res["fills_vx"] / yrs; o["es_sides_yr"] = res["fills_es"] / yrs
    o["on_share"] = float((res["exposure"] != 0).mean())
    for w, (a, b) in STRESS.items():
        o[f"w10_{w[:7]}"] = float(sc.loc[a:b].sum() / BASE)
    return o


def main():
    st = L.store()
    p, days, vix, dmap, cmap = build(st)
    es = es_daily(st)
    print(f"# F3-000002 counterexample test (Store.as_of only; sample {days[0].date()}..{days[-1].date()}; decisions at settle D act at the open of D+2; "
          f"S = {S} short lots; $80/VX side, $10.8/ES side)\n\nAll numbers UNVALIDATED stand-ins. ES daily from ES.c.0 RTH bars ({es.index.min().date()}..{es.index.max().date()}, {int(es['roll'].sum())} rolls).\n")
    variants = [(0, "V1 base_k0"), (2, "V2 base_k2"), (0, "V3 H1_bw_k1"), (0, "V4 H2b_es_beta"), (0, "V5 H2c_es_halfbeta"),
                (0, "V6 H3_vix_le20"), (0, "V7 H3_vix_gt20"), (2, "V8 H4_k2_es_beta"),
                (4, "x base_k4"), (0, "x H1_bw_k0.5"), (0, "x H2_es_fixed"), (0, "x H3b_vix_pct"), (2, "x H4_k2_es_fixed"), (0, "x IV_es_long"), (0, "x V_rebuild")]
    rows = {}; nets = {}
    for k, v in variants:
        res = simulate(days, vix, dmap, cmap, es, k, v.split()[-1])
        rows[v] = stats(res); nets[v] = res["gross"] - res["cost"]
    t = pd.DataFrame(rows).T
    print("## D2 / D9 / D10 per variant (net at 1x; dd10 = max drawdown at a 10 % vol target; spike windows 2018-01-29..03-02 and 2020-02-19..04-03)\n")
    print(L.fmt(t[["gross_SR", "net1x", "net2x", "net3x", "SR_se", "dd10", "dd10_2018-02", "dd10_2020-03", "skew", "es975", "top5", "pos_yrs13"]], "{:.3f}"))
    print("\n## Pass table against the pre-committed thresholds (D2: net >= 0.5 / 0.3 / > 0; D9: dd10 <= 0.15 pooled AND in both spike windows, skew >= -2; D10: top5 <= 0.25, pos years >= 8)\n")
    pt = pd.DataFrame({"D2": (t["net1x"] >= 0.5) & (t["net2x"] >= 0.3) & (t["net3x"] > 0),
                       "D9_dd": (t["dd10"] <= 0.15) & (t["dd10_2018-02"] <= 0.15) & (t["dd10_2020-03"] <= 0.15),
                       "D9_skew": t["skew"] >= -2, "D10": (t["top5"] <= 0.25) & (t["pos_yrs13"] >= 8)})
    pt["ALL"] = pt.all(axis=1)
    print(L.fmt(pt.astype(str)))
    print("\n## Activity and money (USD per year; vol = annualised USD vol of net)\n")
    print(L.fmt(t[["vol_ann_usd", "gross_usd_yr", "cost_usd_yr", "vx_sides_yr", "es_sides_yr", "on_share"]], "{:.2f}"))
    print("\n## Stress windows at a 10 % vol target (window PnL, fraction of base)\n")
    print(L.fmt(t[[c for c in t.columns if c.startswith("w10_")]], "{:.3f}"))
    # ---- diagnostics requested by the Critic
    e = es.loc[days[0]:days[-1]]
    yrs = (days[-1] - days[0]).days / 365.25
    es_ret = np.log(e["close"]).diff().where(~e["roll"], np.log(e["close"] / e["open"]))   # drop the roll-day gap
    print(f"\n## ES diagnostics ({e.index.min().date()}..{e.index.max().date()}): close-to-close log return (roll gaps dropped) "
          f"annualised {es_ret.mean() * 252:.4f}, vol {es_ret.std(ddof=1) * np.sqrt(252):.4f}; USD per contract per year {e['pnl_long'].sum() / yrs:,.0f}\n")
    base = simulate(days, vix, dmap, cmap, es, 0, "base_k0")
    wk_vx = base["gross"].groupby(days.to_period("W")).sum() / S          # 1-lot short VX weekly USD
    wk_es = e["pnl_long"].groupby(e.index.to_period("W")).sum().reindex(wk_vx.index).fillna(0.0)
    m = pd.DataFrame({"vx": wk_vx, "es": wk_es}).dropna()
    b = np.cov(m["vx"], m["es"], ddof=1)[0, 1] / np.var(m["es"], ddof=1); a = m["vx"].mean() - b * m["es"].mean()
    rho = m["vx"].corr(m["es"])
    resid = m["vx"] - b * m["es"]
    print(f"Weekly regression of 1-lot short-VX USD PnL on 1-contract ES USD PnL (full sample, {len(m)} weeks): beta-hat {b:.3f} ES contracts per VX lot "
          f"(= {b * e['close'].iloc[-1] * ES_PV:,.0f} USD notional at the last ES price), rho {rho:.3f}, alpha-hat {a * 52:,.0f} USD/yr per lot, "
          f"residual SR {resid.mean() / resid.std(ddof=1) * np.sqrt(52):.3f} (gross, before the hedge's own equity drag and fills)")
    # correlations among the 8 gating nets, SR dispersion, indicative DSR / MinTRL for the best gating variant
    g8 = pd.DataFrame({k: v for k, v in nets.items() if k.startswith("V")})
    srs = g8.apply(L.sharpe); corr = g8.corr().to_numpy(); M = len(srs)
    rho_bar = (corr.sum() - M) / (M * (M - 1))
    n_eff = (M - M) + rho_bar + (1 - rho_bar) * M   # N_raw = M here (no other archived series), per the judge contract formula
    best = srs.idxmax(); x = g8[best]; T = len(x[x != 0]) if (x != 0).sum() > 100 else len(x)
    sr_d = x.mean() / x.std(ddof=1); sk = float(x.skew()); ku = float(x.kurt() + 3)
    from math import sqrt, log, exp
    from statistics import NormalDist
    nd = NormalDist(); gamma = 0.5772156649
    var_sr = float(srs.var(ddof=1)) if M > 1 else 0.5
    sr0 = sqrt(var_sr) * ((1 - gamma) * nd.inv_cdf(1 - 1 / n_eff) + gamma * nd.inv_cdf(1 - 1 / (n_eff * exp(1)))) if n_eff > 1 else 0.0
    sr0_d = sr0 / sqrt(252)
    psr = nd.cdf((sr_d - sr0_d) * sqrt(T - 1) / sqrt(1 - sk * sr_d + (ku - 1) / 4 * sr_d ** 2))
    mintrl = lambda sr_star_ann: (1 + (1 - sk * sr_d + (ku - 1) / 4 * sr_d ** 2) * (nd.inv_cdf(0.95) / (sr_d - sr_star_ann / sqrt(252))) ** 2) if sr_d > sr_star_ann / sqrt(252) else float("inf")
    print(f"\nIndicative D3/D7 for the best gating variant ({best}, net SR {srs[best]:.3f}, T {T} days, skew {sk:.2f}, kurt {ku:.1f}): "
          f"rho-bar of the 8 nets {rho_bar:.3f}, N_eff {n_eff:.2f}, SR dispersion sd {sqrt(var_sr):.3f}, SR0 {sr0:.3f} ann., "
          f"DSR {psr:.3f} (>= 0.95 needed); MinTRL days at SR* = 0: {mintrl(0.0):,.0f}, at SR* = 0.5 ann.: {mintrl(0.5):,.0f} (T = {T}). "
          f"The judge's own computation decides; this is the contract's formula applied to stand-in series.")
    print("Gating-variant net SRs:", srs.round(3).to_dict())


if __name__ == "__main__":
    main()
