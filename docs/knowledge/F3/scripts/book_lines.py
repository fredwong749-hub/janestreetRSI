"""Line arithmetic on an engine Result (task F3-PANEL-006; rules 59e9b9f). Conventions of the R2 rules: daily P&L =
engine pnl_daily by New York date on the sessions E_1 .. last T (zeros included), SR = mean/sd * sqrt(252), cost
ladder m x = gross - m * (half spread + impact + fees of every fill), cycle total = sum over E_k .. T_k, cycle SR =
mean/sd * sqrt(cycles per year), DD10 after the whole-series rescale to 10 % vol. Reuses ``vrp_options_lib`` /
``f3_000005_vrp`` helpers unchanged."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

import vrp_options_lib as V
import f3_000005_vrp as F5
import quote_book as B


def frame(r: dict, kinds: dict, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """daily frame on the sample sessions: net, cost, gross and per-component net/cost (short, tail, long, es)."""
    class _R:  # minimal Result view for quote_book.decompose
        pass
    rr = _R(); rr.settlements = r["settlements"]; rr.fills = r["fills"]; rr.pnl_daily = r["pnl_daily"]
    comp, cost = B.decompose(rr, kinds)
    cost = cost.rename(columns={"other": "es"})
    extra = set(comp.index) - set(sessions)
    off = float(comp.loc[sorted(extra)].sum().sum()) if extra else 0.0
    df = pd.DataFrame(index=sessions)
    for c in ("short", "tail", "long", "es"):
        df[f"n_{c}"] = comp[c].reindex(sessions, fill_value=0.0) if c in comp.columns else 0.0
        df[f"c_{c}"] = cost[c].reindex(sessions, fill_value=0.0) if c in cost.columns else 0.0
    df["net"] = df[[f"n_{c}" for c in ("short", "tail", "long", "es")]].sum(axis=1)
    df["cost"] = df[[f"c_{c}" for c in ("short", "tail", "long", "es")]].sum(axis=1)
    df["gross"] = df["net"] + df["cost"]
    f = r["fills"]
    fd = B.ny_date(f["ts"])
    df["n_fills"] = fd[f["liquidity"] != "expiry"].value_counts().reindex(sessions, fill_value=0).to_numpy()
    df.attrs["off_session_pnl"] = off
    return df


def m_series(df: pd.DataFrame, m: float, stress5: bool = False) -> pd.Series:
    c = df["cost"].copy()
    if stress5:
        mult = pd.Series(m, index=df.index)
        for a, b, _ in V.COST_STRESS_WINDOWS:
            mult.loc[a:b] = 5.0
        return df["gross"] - mult * c
    return df["gross"] - m * c


def cycle_totals(x: pd.Series, cycles: list) -> pd.Series:
    return pd.Series({c.T: float(x.loc[c.E:c.T].sum()) for c in cycles})


def cycle_sr(tot: pd.Series, n_sessions: int, n_cycles_sample: int = 65) -> float:
    per_year = n_cycles_sample / (n_sessions / 252.0)
    sd = tot.std(ddof=1)
    return float(tot.mean() / sd * math.sqrt(per_year)) if sd > 0 else float("nan")


def cycle_alpha(tot: pd.Series, ret: pd.Series) -> tuple[float, float, int]:
    m = tot.index.isin(ret.dropna().index)
    y = tot[m].to_numpy(); x = ret.reindex(tot.index[m]).to_numpy()
    X = np.column_stack([np.ones(len(y)), x])
    b, t = V.nw_ols(y, X, 2)
    return float(b[0]), float(t[0]), int(len(y))


def lines(df: pd.DataFrame, cycles: list, S: pd.Series, cyc_ret: pd.Series, N: int, es_cap: int, opt_cap: int,
          main_cols=("n_short", "n_long", "n_es"), tail_col="n_tail") -> dict:
    o: dict = {}
    idx = df.index
    net = df["net"]
    n_years = len(idx) / 252.0
    o["net_usd"] = float(net.sum()); o["gross_usd"] = float(df["gross"].sum()); o["cost_usd"] = float(df["cost"].sum())
    sr = {m: V.sharpe(m_series(df, m).to_numpy()) for m in (0.0, 1.0, 2.0, 3.0)}
    o.update({f"sr_{int(m)}x": v for m, v in sr.items()})
    o["sr_stress5x"] = V.sharpe(m_series(df, 1.0, stress5=True).to_numpy())
    o["m0"] = float(df["gross"].sum() / df["cost"].sum()) if df["cost"].sum() > 0 else float("inf")
    o["m05"] = V.m_at_sr(df["gross"].to_numpy(), df["cost"].to_numpy(), 0.5)
    cyc = {m: cycle_totals(m_series(df, m), cycles) for m in (0.0, 1.0, 2.0, 3.0)}
    o["cyc"] = cyc
    o.update({f"csr_{int(m)}x": cycle_sr(v, len(idx)) for m, v in cyc.items()})
    o["cyc_t_1x"] = V.nw_mean_t(cyc[1.0].to_numpy(), 2)[1]
    # K2 / S2-1
    o["K2_daily"] = (sr[1.0] >= 0.70) and (sr[2.0] >= 0.3) and (sr[3.0] > 0) and (o["m0"] >= 3) and (o["sr_stress5x"] >= 0.5)
    o["K2_cycle"] = (o["csr_1x"] >= 0.70) and (o["csr_3x"] > 0)
    # K3 / S2-4
    a_all = F5.weekly_alpha(net, S); a_22 = F5.weekly_alpha(net, S, "2022-01-03")
    o.update({"alpha_wk_usd": a_all[0], "alpha_t": a_all[1], "beta_usd_per_logret": a_all[2], "n_weeks": a_all[3],
              "alpha_t_2022": a_22[1], "alpha_wk_2022": a_22[0]})
    es_net = df["n_es"]
    es_mean, es_t = V.nw_mean_t(es_net.to_numpy(), 5)
    o["es_mean_t"] = es_t; o["es_net_usd"] = float(es_net.sum())
    o["es_share"] = float(es_net.sum() / net.sum()) if net.sum() != 0 else float("nan")
    es_bad = (es_mean > 0 and es_t >= 2) or (net.sum() > 0 and es_net.sum() > 0.5 * net.sum())
    o["K3_weekly"] = (a_all[1] >= 2) and (a_22[1] >= 2) and not es_bad
    ca = cycle_alpha(cyc[1.0], cyc_ret)
    m22 = cyc[1.0].index >= pd.Timestamp("2022-02-01")
    ca22 = cycle_alpha(cyc[1.0][m22], cyc_ret)
    o.update({"calpha_usd": ca[0], "calpha_t": ca[1], "calpha_t_2022": ca22[1], "calpha_usd_2022": ca22[0], "n_cyc_2022": ca22[2]})
    o["K3_cycle"] = (ca[1] >= 2) and (ca22[1] >= 2)
    # 2022-25 lines (F1 S2-i)
    s22 = m_series(df, 3.0).loc["2022-01-03":]
    o["sr_3x_2022"] = V.sharpe(s22.to_numpy())
    o["sr_1x_2022"] = V.sharpe(m_series(df, 1.0).loc["2022-01-03":].to_numpy())
    o["sr_0x_2022"] = V.sharpe(m_series(df, 0.0).loc["2022-01-03":].to_numpy())
    o["cyc_mean_3x_2022"] = float(cyc[3.0][m22].mean()); o["cyc_mean_0x_2022"] = float(cyc[0.0][m22].mean())
    o["cyc_mean_1x_2022"] = float(cyc[1.0][m22].mean())
    # K4 / S2-5
    mt = V.mintrl(net.to_numpy())
    o.update({"skew": mt["skew"], "kurt": mt["kurt"], "n_obs": mt["n"], "mintrl_adj": mt["mintrl_adj"], "mintrl_gauss": mt["mintrl_gauss"]})
    o["minbtl_N"] = V.MB.min_backtest_length_years(N, sr[1.0]) if sr[1.0] > 0 else float("inf")
    o["K4"] = (mt["mintrl_adj"] <= mt["n"]) and (o["minbtl_N"] <= 5.5)
    # K5 / S2-6
    o["dd10"] = V.dd10(net.to_numpy())
    main = df[list(main_cols)].sum(axis=1); tail = df[tail_col]
    im = (df["n_fills"] > 0) | (df["gross"] != 0)
    o["n_active"] = int(im.sum())
    r = net[im]; rm = main[im]
    es975 = lambda x: float(-x[x <= x.quantile(0.025)].mean())  # noqa: E731
    o["es975_ratio"] = es975(r) / float(r.std(ddof=1)); o["es975_ratio_main"] = es975(rm) / float(rm.std(ddof=1))
    o["skew_main"] = V.moments(main.to_numpy())[1]
    worst = rm[rm <= rm.quantile(0.025)].index
    loss = float(-main.loc[worst].sum()); t_on = float(tail.loc[worst].sum())
    sret = np.log(S.reindex(idx)).diff()
    up = worst[sret.reindex(worst).to_numpy() > 0]; dn = worst[sret.reindex(worst).to_numpy() <= 0]
    o.update({"tail_on_worst": t_on, "main_loss_worst": loss, "tail_share_worst": t_on / loss if loss > 0 else float("nan"),
              "n_worst": len(worst), "n_worst_up": len(up), "tail_on_up": float(tail.loc[up].sum()), "tail_on_dn": float(tail.loc[dn].sum()),
              "main_on_up": float(main.loc[up].sum()), "main_on_dn": float(main.loc[dn].sum()),
              "tail_total": float(tail.sum()), "short_total": float(df["n_short"].sum())})
    trig = (o["skew_main"] < -2) or (o["es975_ratio"] > 3) or (o["es975_ratio_main"] > 3)
    tail_fail = (t_on <= 0) or (t_on < 0.25 * loss)
    o["K5_trigger"] = trig; o["K5_tail_fail"] = tail_fail
    o["K5_verbatim"] = (o["dd10"] <= 0.15) and not (trig and tail_fail)
    # K6 / S2-7
    o["top5_share"] = float(np.sort(net.to_numpy())[-5:].sum() / net.sum()) if net.sum() > 0 else float("inf")
    yr = net.groupby(net.index.year)
    ys = pd.DataFrame({"n": yr.size(), "net": yr.sum()}); ys = ys[ys["n"] >= 60]
    o["years_pos"] = f"{int((ys['net'] > 0).sum())}/{len(ys)}"; o["year_net"] = ys["net"].round(0).to_dict()
    o["K6"] = (o["top5_share"] <= 0.25) and int((ys["net"] > 0).sum()) >= 4
    # K8 / S2-8
    st, ok8 = {}, True
    for name, (a, b, bound) in V.STRESS_K8.items():
        d = V.window_dd10(net, a, b)
        st[name] = {"dd10": d, "bound": bound, "net_usd": float(net.loc[a:b].sum()), "tail_usd": float(tail.loc[a:b].sum()),
                    "es_usd": float(es_net.loc[a:b].sum())}
        ok8 &= d <= bound
    o["stress"] = st; o["K8"] = ok8
    o["K8_first4"] = all(v["dd10"] <= v["bound"] for k, v in list(st.items())[:4])
    # era
    o["sr_2020_21"] = V.sharpe(net.loc[:"2021-12-31"].to_numpy()); o["sr_2022_25"] = V.sharpe(net.loc["2022-01-03":].to_numpy())
    o["cyc_mean_2020_21"] = float(cyc[1.0][~m22].mean()); o["cyc_mean_2022_25"] = float(cyc[1.0][m22].mean())
    # turnover
    o["n_years"] = n_years
    return o


def sides(r: dict) -> tuple[float, float, int, int]:
    f = r["fills"]
    nf = f[f["liquidity"] != "expiry"]
    opt = nf[nf["instrument"] != B.ES]; es = nf[nf["instrument"] == B.ES]
    return float(opt["qty"].abs().sum()), float(es["qty"].abs().sum()), int((opt["quote_source"] == "proxy").sum()), len(opt)
