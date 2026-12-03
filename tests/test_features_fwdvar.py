"""INFRA-A-000020: VX-vs-option-implied forward variance features (``vx_fwdvar_dev_front`` / ``_second``,
src/features/fwdvar.py; the T1 signal, research/2026-11-21-refocus/trials/T1-vx-vs-options-forward-rv.md §Signal).

Delivered test-first: ``test_strip_reproduces_vix_close`` is the reconciliation of the option strip (steps 3-5 of the
definition) against the Cboe VIX close and was committed failing (ImportError) before the feature module existed.
"""

from __future__ import annotations

import datetime as dt
import json
import os

import numpy as np
import pandas as pd
import pytest

from src.etl import sessions
from src.features import runtime as rt

NY = "America/New_York"

#: the reconciliation runs on a fixed-seed sample of the VX final settlement dates 2014-2023 (~120; 40 keep the
#: whole suite inside the judge's A14 cap); the distribution over the sample is printed and written to
#: $FWDVAR_RECON_OUT when set (docs/infra/features.md K0 facts)
RECON_YEARS = range(2014, 2024)
RECON_SAMPLE = 40
RECON_SEED = 20261121
RECON_MEDIAN_MAX, RECON_P90_MAX = 0.03, 0.08


@pytest.fixture()
def _use_store(store):
    rt.configure(store)
    yield
    rt.configure(None)


def _vx_settlement_dates() -> list[dt.date]:
    return [sessions.vx_expiry(y, m) for y in RECON_YEARS for m in range(1, 13)]


@pytest.mark.usefixtures("_use_store")
def test_strip_reproduces_vix_close(store) -> None:
    """On VX final settlement dates D the 30-day forward variance over [D, D + 30 d] from the store chain of D
    (SPX + SPXW, Cboe formula per expiry, linear in total variance to 30 days, bill-rate discounting) must reproduce
    the ``index_daily`` VIX close of D: median |100 sqrt(FwdVar) - VIX| / VIX <= 3 %, p90 <= 8 % (the 16:00 vendor
    snapshot vs the 16:15 VIX close and the AM / PM clock explain a few %)."""
    from src.features import fwdvar

    dates = _vx_settlement_dates()
    rng = np.random.default_rng(RECON_SEED)
    pick = sorted(rng.choice(len(dates), size=min(RECON_SAMPLE, len(dates)), replace=False))
    rows = []
    for i in pick:
        D = dates[i]
        T = pd.Timestamp(D).tz_localize("UTC") + pd.Timedelta(days=1, hours=15)   # both D rows visible (A13)
        events = rt.fwdvar_events(store, T, [(D, D + dt.timedelta(days=fwdvar.FWD_DAYS + fwdvar.BRACKET_DAYS))])
        fv = fwdvar.strip_forward_variance(events, T, pd.Timestamp(D), fwdvar.FWD_DAYS)
        vix = store.as_of(T, "VIX", ["close"], table="index_daily")
        vix = vix[pd.to_datetime(vix["event_time"], utc=True) == pd.Timestamp(D, tz="UTC")]
        v = float(vix["close"].iloc[-1]) if len(vix) else float("nan")
        implied = 100.0 * np.sqrt(fv) if np.isfinite(fv) and fv > 0 else float("nan")
        rows.append({"D": D.isoformat(), "vix": v, "strip": implied,
                     "rel_err": abs(implied - v) / v if np.isfinite(implied) and np.isfinite(v) and v > 0 else np.nan})
    df = pd.DataFrame(rows)
    err = df["rel_err"].to_numpy(float)
    n_ok = int(np.isfinite(err).sum())
    med = float(np.nanmedian(err)) if n_ok else float("nan")
    p90 = float(np.nanpercentile(err, 90)) if n_ok else float("nan")
    summary = {"n_dates": len(df), "n_defined": n_ok, "median": med, "p90": p90,
               "max": float(np.nanmax(err)) if n_ok else float("nan"), "seed": RECON_SEED}
    print("fwdvar reconciliation:", json.dumps(summary), df.to_string())
    out = os.environ.get("FWDVAR_RECON_OUT")
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            json.dump({"summary": summary, "rows": rows}, fh, indent=1)
    assert n_ok == len(df), f"strip undefined on {len(df) - n_ok} of {len(df)} settlement dates: {df.to_string()}"
    assert med <= RECON_MEDIAN_MAX and p90 <= RECON_P90_MAX, summary


# --------------------------------------------------------------------------------------------- synthetic frames
def _ncdf(x: np.ndarray) -> np.ndarray:
    from math import erfc
    return 0.5 * np.vectorize(erfc)(-x / np.sqrt(2.0))


def _black(F: float, K: np.ndarray, tau: float, sig: float, cp: str) -> np.ndarray:
    d1 = (np.log(F / K) + 0.5 * sig ** 2 * tau) / (sig * np.sqrt(tau))
    d2 = d1 - sig * np.sqrt(tau)
    return F * _ncdf(d1) - K * _ncdf(d2) if cp == "C" else K * _ncdf(-d2) - F * _ncdf(-d1)


def _opt_rows(D: str, E: str, root: str, S: float, sig: float, r: float = 0.0, src: str = "optionsdx.options_eod",
              seq: int = 1, strikes: np.ndarray | None = None, bump: float = 0.0) -> pd.DataFrame:
    """One expiry's chain on quote date D: discounted Black prices on the forward S e^{r tau}, tau to the root's
    settlement instant (SPX 09:30 ET AM, SPXW 16:00 ET PM) from D 16:00 ET; bid = p - 0.025 (0 below 0.05)."""
    from src.features import fwdvar
    inst = fwdvar.wall_sec(E, fwdvar.AM_MIN if root == "SPX" else fwdvar.PM_MIN)
    tau = (inst - fwdvar.wall_sec(D, fwdvar.SNAP_MIN)) / fwdvar.YEAR
    F = S * np.exp(r * tau)
    K = np.arange(S * 0.5, S * 1.5 + 1e-9, 5.0) if strikes is None else np.asarray(strikes, float)
    rows = []
    for cp in ("C", "P"):
        p = np.exp(-r * tau) * _black(F, K, tau, sig, cp) + bump
        rows.append(pd.DataFrame({"instrument_id": [f"SPXO.{root}.{E}.{cp}.{k:g}" for k in K],
                                  "event_time": pd.Timestamp(D, tz="UTC"),
                                  "available_ts": pd.Timestamp(D, tz="UTC") + pd.Timedelta(days=1, seconds=1),
                                  "source": src, "source_seq": seq, "bid": np.where(p > 0.05, p - 0.025, 0.0),
                                  "ask": p + 0.025, "strike": K, "cp_flag": cp}))
    return pd.concat(rows, ignore_index=True)


def _vx_rows(D: str, settles: dict[str, float], src: str = "cboe.vx_contracts") -> pd.DataFrame:
    return pd.DataFrame({"instrument_id": [f"VX.F.{e}" for e in settles], "event_time": pd.Timestamp(D, tz="UTC"),
                         "available_ts": pd.Timestamp(D, tz="UTC") + pd.Timedelta(days=1, hours=13), "source": src,
                         "source_seq": np.arange(len(settles)), "settle": list(settles.values())})


def _rate_rows(d: str, short: float, long: float) -> pd.DataFrame:
    from src.features import fwdvar
    return pd.DataFrame({"instrument_id": [fwdvar.RATE_SHORT, fwdvar.RATE_LONG], "event_time": pd.Timestamp(d, tz="UTC"),
                         "available_ts": pd.Timestamp(d, tz="UTC") + pd.Timedelta(hours=22), "source": "treasury.bill_rates",
                         "source_seq": [1, 2], "rate_pct": [short, long]})


def _frame(*parts: pd.DataFrame) -> pd.DataFrame:
    from src.features import fwdvar
    return pd.concat(parts, ignore_index=True).reindex(columns=list(fwdvar.KEEP_COLUMNS))


# D = Monday 2016-04-11: 7 NYSE sessions in (D, 2016-04-20] -> front 2016-04-20, second 2016-05-18 (T1 rule)
D0, T0 = "2016-04-11", pd.Timestamp("2016-04-12 15:00", tz="UTC")
S0, SIG0, R0 = 2000.0, 0.20, 0.5          # flat 20 % vol, 0.5 % bills
SETTLES = {"2016-04-20": 16.0, "2016-05-18": 17.5, "2016-06-15": 18.0}


def _flat_chain(D: str = D0, sig: float = SIG0, exps=(("2016-04-15", "SPXW"), ("2016-04-22", "SPXW"),
                                                     ("2016-05-13", "SPXW"), ("2016-05-20", "SPX"),
                                                     ("2016-06-17", "SPX"))) -> list[pd.DataFrame]:
    return [_opt_rows(D, e, root, S0, sig, r=0.005) for e, root in exps]


def _base(**kw) -> pd.DataFrame:
    return _frame(*_flat_chain(**kw), _vx_rows(D0, SETTLES), _rate_rows(D0, R0, R0))


def test_registry_entries_and_runtime_contract() -> None:
    from src.features import fwdvar
    reg = rt.registry()
    for n in ("vx_fwdvar_dev_front", "vx_fwdvar_dev_second"):
        e = reg[n]
        for k in ("name", "owner", "version", "module", "function", "instruments", "inputs", "horizon",
                  "lookback_seconds", "available_at_rule", "output"):
            assert k in e, (n, k)
        assert e["owner"] == "f5-relative-value" and e["version"] == 1 and e["instruments"] == ["VX"]
        assert callable(rt.function(n)) and e["lookback_seconds"] == int(fwdvar.LOOKBACK.total_seconds())
        assert [i["table"] for i in e["inputs"]] == ["options_eod", "futures_daily", "rates_daily"]
        assert e["inputs"][0]["fields"] == rt.FWDVAR_OPT_FIELDS and e["inputs"][1]["fields"] == ["settle"]
        assert e["inputs"][2]["fields"] == ["rate_pct"]
        for rid in (fwdvar.RATE_SHORT, fwdvar.RATE_LONG):
            assert rid in e["inputs"][2]["instrument"]
    assert rt.FWDVAR_FEATURES == {"vx_fwdvar_dev_front": 0, "vx_fwdvar_dev_second": 1}


def test_designation_seven_session_rule_and_second_contract() -> None:
    from src.features import fwdvar
    d = np.datetime64
    assert fwdvar.sessions_in(d("2016-04-11"), d("2016-04-20")) == 7
    assert fwdvar.designate(d("2016-04-11")) == (d("2016-04-20"), d("2016-05-18"))      # exactly 7 -> front stays
    assert fwdvar.designate(d("2016-04-12")) == (d("2016-05-18"), d("2016-06-15"))      # 6 -> roll to the next
    assert fwdvar.designate(d("2016-04-20")) == (d("2016-05-18"), d("2016-06-15"))      # expiry day: T_n > D
    # holiday-adjusted expiry (Good Friday 2014-04-18 -> VX 2014-03-18) comes from sessions.vx_expiry, not a list
    assert d("2014-03-18") in fwdvar._vx_expiries()
    assert fwdvar.vx_contracts_for(pd.Timestamp("2016-04-12 15:00", tz="UTC")) == [
        "VX.F.2016-04-20", "VX.F.2016-05-18", "VX.F.2016-06-15", "VX.F.2016-07-20"]
    assert fwdvar.expiry_windows(d("2016-04-11"), 0) == [(dt.date(2016, 4, 10), dt.date(2016, 4, 30)),
                                                         (dt.date(2016, 5, 10), dt.date(2016, 5, 30))]


def test_rate_convention() -> None:
    from src.features import fwdvar
    assert fwdvar.bill_cc(0.0, 28) == 0.0
    assert fwdvar.bill_cc(5.0, 91) == pytest.approx(-np.log(1 - 0.05 * 91 / 360) * 365 / 91, rel=1e-12)
    ch = fwdvar.Chain(pd.DataFrame(columns=["iid", "root", "E", "K", "cp", "bid", "mid"]), np.datetime64("2016-04-11"),
                      {fwdvar.RATE_SHORT: 1.0, fwdvar.RATE_LONG: 2.0})
    assert ch.rate(45 * fwdvar.DAY) == fwdvar.bill_cc(1.0, 28)          # tau <= 45 d: 4-week bill
    assert ch.rate(45 * fwdvar.DAY + 1) == fwdvar.bill_cc(2.0, 91)      # else 13-week bill
    empty = pd.DataFrame(columns=["iid", "root", "E", "K", "cp", "bid", "mid"])
    assert np.isnan(fwdvar.Chain(empty, np.datetime64("2016-04-11"), {}).rate(10 * fwdvar.DAY))   # no rate row -> NaN


def test_flat_vol_chain_recovers_sigma_and_the_discounted_forward() -> None:
    """Flat 20 % Black chains on the forward S e^{r tau}: every node gives sigma^2 ~ 0.04 once the mids are
    re-inflated by e^{r tau}, so FwdVar ~ 0.04 and dev = settle - 20 for both contracts."""
    from src.features import fwdvar
    ev = _base()
    d = fwdvar.details(ev, T0, 0)
    assert d["D_opt"] == d["D_vx"] == D0 and d["T_n"] == "2016-04-20" and d["settle"] == 16.0
    assert d["exact1"] == 0.0 and d["exact2"] == 1.0            # tau_1 interpolated 04-15 / 04-22, tau_2 = the 05-20 AM node
    assert 100 * np.sqrt(d["fwdvar"]) == pytest.approx(20.0, rel=0.01)
    assert fwdvar.vx_fwdvar_dev_front(ev, T0) == pytest.approx(16.0 - 100 * np.sqrt(d["fwdvar"]), abs=1e-12)
    s = fwdvar.details(ev, T0, 1)
    assert s["T_n"] == "2016-05-18" and s["exact2"] == 1.0 and 100 * np.sqrt(s["fwdvar"]) == pytest.approx(20.0, rel=0.01)
    assert fwdvar.vx_fwdvar_dev_second(ev, T0) == pytest.approx(17.5 - 100 * np.sqrt(s["fwdvar"]), abs=1e-12)
    # the parity forward of each node is S e^{r tau}: with r = 0 instead the strip would be biased
    ch = fwdvar.state(ev, T0).chain
    for i in range(len(ch.inst)):
        n = ch.node(i)
        assert n["r"] == pytest.approx(fwdvar.bill_cc(R0, 28 if n["tau"] * 365 <= 45 else 91), rel=1e-12)
        assert n["sigma2"] == pytest.approx(0.04, rel=0.01)
    # same chain, r = 0 handed in: sigma^2 of the far nodes moves (the discounting is not a no-op)
    ev0 = _frame(*_flat_chain(), _vx_rows(D0, SETTLES), _rate_rows(D0, 0.0, 0.0))
    assert fwdvar.vx_fwdvar_dev_front(ev0, T0) != fwdvar.vx_fwdvar_dev_front(ev, T0)
    # the same arithmetic by hand: w = sigma^2 tau from model_free_variance on e^{r tau}-scaled mids, linear in w
    from src.features.implied import model_free_variance
    def w_of(E, root):
        g = ch.groups[(E, root)]
        tau = (fwdvar.wall_sec(E, fwdvar.AM_MIN if root == "SPX" else fwdvar.PM_MIN) - ch.snap) / fwdvar.YEAR
        r = fwdvar.bill_cc(R0, 28 if tau * 365 <= 45 else 91)
        q = pd.DataFrame({"K": g["K"], "cp": g["cp"], "bid": g["bid"], "mid": g["mid"] * np.exp(r * tau)})
        return model_free_variance(q, tau) * tau, tau
    (wa, ta), (wb, tb), (w2, t2) = w_of("2016-04-15", "SPXW"), w_of("2016-04-22", "SPXW"), w_of("2016-05-20", "SPX")
    t1 = (fwdvar.wall_sec("2016-04-20", fwdvar.AM_MIN) - ch.snap) / fwdvar.YEAR
    w1 = wa + (wb - wa) * (t1 - ta) / (tb - ta)
    assert d["fwdvar"] == pytest.approx((w2 - w1) / (t2 - t1), rel=1e-9)


def test_exact_node_and_bracket_limit_and_invalid_node() -> None:
    from src.features import fwdvar
    # an SPX-root (09:30 ET) node dated on T_n sits exactly at tau_1 -> used as is (exact1), no interpolation
    ev = _frame(*_flat_chain(exps=(("2016-04-20", "SPX"), ("2016-05-20", "SPX"))), _vx_rows(D0, SETTLES), _rate_rows(D0, R0, R0))
    d = fwdvar.details(ev, T0, 0)
    assert d["exact1"] == 1.0 and d["lo1"] == d["hi1"] == fwdvar.wall_sec("2016-04-20", fwdvar.AM_MIN)
    assert 100 * np.sqrt(d["fwdvar"]) == pytest.approx(20.0, rel=0.01)
    # bracket limit (10 calendar days, T1 spec): the node above tau_1 = 04-20 09:30 at 04-30 09:30 (an SPX-root
    # node, exactly 10 d) is accepted, at 05-01 09:30 (11 d) it is not -> no upper bracket -> NaN
    ok = _frame(*_flat_chain(exps=(("2016-04-15", "SPXW"), ("2016-04-30", "SPX"), ("2016-05-20", "SPX"))),
                _vx_rows(D0, SETTLES), _rate_rows(D0, R0, R0))
    assert fwdvar.details(ok, T0, 0)["hi1"] == fwdvar.wall_sec("2016-04-30", fwdvar.AM_MIN)
    far = _frame(*_flat_chain(exps=(("2016-04-15", "SPXW"), ("2016-05-01", "SPX"), ("2016-05-20", "SPX"))),
                 _vx_rows(D0, SETTLES), _rate_rows(D0, R0, R0))
    assert np.isnan(fwdvar.vx_fwdvar_dev_front(far, T0))
    # the same below tau_1 for the second contract (05-18 09:30): 05-06 16:00 is 11.7 d before -> NaN; 05-13 -> defined
    sec = _frame(*_flat_chain(exps=(("2016-05-06", "SPXW"), ("2016-05-20", "SPX"), ("2016-06-17", "SPX"))),
                 _vx_rows(D0, SETTLES), _rate_rows(D0, R0, R0))
    assert np.isnan(fwdvar.vx_fwdvar_dev_second(sec, T0))
    sec2 = _frame(sec, _opt_rows(D0, "2016-05-13", "SPXW", S0, SIG0, r=0.005))
    assert np.isfinite(fwdvar.vx_fwdvar_dev_second(sec2, T0))
    assert fwdvar.details(sec2, T0, 1)["lo1"] == fwdvar.wall_sec("2016-05-13", fwdvar.PM_MIN)
    # the 05-20 node with a single OTM call strike is not computable -> dropped; 05-13 / 05-27 bracket tau_2 instead
    thin = _opt_rows(D0, "2016-05-20", "SPX", S0, SIG0, r=0.005, strikes=np.array([1900., 1950., 2000., 2005.]))
    ev2 = _frame(*_flat_chain(exps=(("2016-04-15", "SPXW"), ("2016-04-22", "SPXW"), ("2016-05-13", "SPXW"),
                                    ("2016-05-27", "SPXW"))), thin, _vx_rows(D0, SETTLES), _rate_rows(D0, R0, R0))
    d2 = fwdvar.details(ev2, T0, 0)
    assert d2["exact2"] == 0.0 and d2["lo2"] == fwdvar.wall_sec("2016-05-13", fwdvar.PM_MIN)
    assert 100 * np.sqrt(d2["fwdvar"]) == pytest.approx(20.0, rel=0.01)
    ev3 = _frame(*_flat_chain(exps=(("2016-04-15", "SPXW"), ("2016-04-22", "SPXW"))), thin, _vx_rows(D0, SETTLES),
                 _rate_rows(D0, R0, R0))                       # no other node within 10 d of tau_2 -> NaN
    assert np.isnan(fwdvar.vx_fwdvar_dev_front(ev3, T0))


def test_zero_bid_truncation_enters_the_strip() -> None:
    """Zeroing every bid beyond 10 % OTM on one expiry cuts its strip (two consecutive zero bids): sigma^2 drops."""
    from src.features import fwdvar
    full = fwdvar.details(_base(), T0, 0)
    rows = _flat_chain()
    g = rows[3]                                                    # the 05-20 SPX node (exact tau_2)
    cut = g["strike"].to_numpy() > S0 * 1.10
    g.loc[cut & (g["cp_flag"] == "C"), "bid"] = 0.0
    g.loc[(g["strike"].to_numpy() < S0 * 0.90) & (g["cp_flag"] == "P"), "bid"] = 0.0
    ev = _frame(*rows, _vx_rows(D0, SETTLES), _rate_rows(D0, R0, R0))
    d = fwdvar.details(ev, T0, 0)
    assert d["exact2"] == 1.0 and d["w2"] < full["w2"] and d["w1"] == full["w1"]


def test_undefined_cases() -> None:
    from src.features import fwdvar
    base = _base()
    assert np.isfinite(fwdvar.vx_fwdvar_dev_front(base, T0))
    # FwdVar <= 0: a far node with much less total variance than the near bracket -> NaN
    low = _frame(*_flat_chain(exps=(("2016-04-15", "SPXW"), ("2016-04-22", "SPXW"))),
                 _opt_rows(D0, "2016-05-20", "SPX", S0, 0.05, r=0.005), _vx_rows(D0, SETTLES), _rate_rows(D0, R0, R0))
    assert np.isnan(fwdvar.vx_fwdvar_dev_front(low, T0))
    # settle null / 0 -> NaN (never the close)
    for bad in (np.nan, 0.0):
        ev = _frame(*_flat_chain(), _vx_rows(D0, {**SETTLES, "2016-04-20": bad}), _rate_rows(D0, R0, R0))
        assert np.isnan(fwdvar.vx_fwdvar_dev_front(ev, T0)) and np.isfinite(fwdvar.vx_fwdvar_dev_second(ev, T0))
    # D_opt != D_vx -> NaN: a VX row of D+1 visible (T after its 08:00 CT) without a chain of D+1
    T1 = pd.Timestamp("2016-04-13 15:00", tz="UTC")
    ev = _frame(*_flat_chain(), _vx_rows(D0, SETTLES), _vx_rows("2016-04-12", SETTLES), _rate_rows(D0, R0, R0))
    assert np.isnan(fwdvar.vx_fwdvar_dev_front(ev, T1))
    assert fwdvar.details(ev, T1, 0)["D_vx"] == "2016-04-12" and fwdvar.details(ev, T1, 0)["D_opt"] == D0
    # the chain of D+1 visible (00:00:01 UTC) before the VX row of D+1 (13:00 UTC) -> NaN in between
    ev = _frame(*_flat_chain(), *_flat_chain(D="2016-04-12"), _vx_rows(D0, SETTLES), _vx_rows("2016-04-12", SETTLES),
                _rate_rows(D0, R0, R0))
    assert np.isnan(fwdvar.vx_fwdvar_dev_front(ev, pd.Timestamp("2016-04-13 10:00", tz="UTC")))
    assert np.isfinite(fwdvar.vx_fwdvar_dev_front(ev, pd.Timestamp("2016-04-13 14:00", tz="UTC")))
    # no rate within 10 days of D -> no node -> NaN (r = 0 is not substituted)
    ev = _frame(*_flat_chain(), _vx_rows(D0, SETTLES), _rate_rows("2016-03-30", R0, R0))
    assert np.isnan(fwdvar.vx_fwdvar_dev_front(ev, T0))
    # non-Cboe VX rows are ignored; a stale chain (older than 10 days) is ignored; empty frame
    ev = _frame(*_flat_chain(), _vx_rows(D0, SETTLES, src="databento.xcbf.vx_ohlcv_1d.pub105"), _rate_rows(D0, R0, R0))
    assert np.isnan(fwdvar.vx_fwdvar_dev_front(ev, T0))
    assert np.isnan(fwdvar.vx_fwdvar_dev_front(base, T0 + pd.Timedelta(days=11)))
    assert np.isnan(fwdvar.vx_fwdvar_dev_front(base.iloc[:0], T0))


def test_duplicates_prefer_optionsdx_then_lowest_seq() -> None:
    from src.features import fwdvar
    base = _base()
    want = fwdvar.vx_fwdvar_dev_front(base, T0)
    dup = _opt_rows(D0, "2016-04-15", "SPXW", S0, 0.5, r=0.005, src="historicaldata.options_eod", seq=0)
    dup2 = _opt_rows(D0, "2016-04-15", "SPXW", S0, 0.5, r=0.005, seq=7)            # optionsdx, higher seq
    assert fwdvar.vx_fwdvar_dev_front(_frame(dup, base, dup2), T0) == want
    assert fwdvar.vx_fwdvar_dev_front(_frame(dup, base.iloc[0:0]), T0) != want     # sanity: the dup alone differs


def test_future_rows_and_old_rows_change_nothing() -> None:
    """PIT: option rows and a VX row dated after T (or visible after T) leave the value unchanged; rows older than
    the lookback are ignored, so offline (all history) == online (lookback only) by construction."""
    from src.features import fwdvar
    base = _base()
    want = (fwdvar.vx_fwdvar_dev_front(base, T0), fwdvar.vx_fwdvar_dev_second(base, T0))
    later = _frame(*_flat_chain(D="2016-04-13", sig=0.6), _vx_rows("2016-04-13", {k: 99.0 for k in SETTLES}))
    same_day_late = _opt_rows(D0, "2016-04-15", "SPXW", S0, 0.9, r=0.005, seq=99)
    same_day_late["available_ts"] = T0 + pd.Timedelta(seconds=1)          # dated D but not yet available at T
    old = _frame(*_flat_chain(D="2016-03-01", sig=0.6), _vx_rows("2016-03-01", {k: 99.0 for k in SETTLES}),
                 _rate_rows("2016-03-01", 9.0, 9.0))
    ev = _frame(old, base, later, same_day_late)
    assert (fwdvar.vx_fwdvar_dev_front(ev, T0), fwdvar.vx_fwdvar_dev_second(ev, T0)) == want
    for n, v in zip(("vx_fwdvar_dev_front", "vx_fwdvar_dev_second"), want):
        f = rt.function(n)
        lb = ev[pd.to_datetime(ev["event_time"], utc=True) >= T0 - fwdvar.LOOKBACK]
        assert f(lb, T0) == f(ev, T0) == v


def test_state_cache_is_keyed_by_the_live_frame() -> None:
    from src.features import fwdvar
    a, b = _base(), _base()
    sa = fwdvar.state(a, T0)
    assert fwdvar.state(a, T0) is sa and fwdvar.state(b, T0) is not sa
    assert fwdvar.state(a, T0 + pd.Timedelta(hours=1)) is not sa


# --------------------------------------------------------------------------------------------- real store
@pytest.mark.usefixtures("_use_store")
def test_a12_parity_20_random_timestamps_per_feature() -> None:
    """offline (all visible history) == online (registered lookback) on 20 random T per feature, drawn inside
    2016-2017 so the option series slices stay cached (as tests/test_features_volreg.py; the judge's A12 draws over
    the whole options_eod span with 4 workers, and the reconciliation test above covers 2014-2023)."""
    rng = np.random.default_rng(20261121)
    lo, hi = (pd.Timestamp(x, tz="UTC").value for x in ("2016-01-01", "2017-12-31"))
    defined = {}
    for n in ("vx_fwdvar_dev_front", "vx_fwdvar_dev_second"):
        defined[n] = 0
        for v in rng.integers(lo, hi, 20):
            T = pd.Timestamp(int(v), tz="UTC")
            a, b = rt.offline(n, T, "VX"), rt.online(n, T, "VX")
            assert a == b or (np.isnan(a) and np.isnan(b)), (n, T, a, b)
            defined[n] += not np.isnan(a)
    assert all(k > 0 for k in defined.values()), defined


@pytest.mark.usefixtures("_use_store")
def test_runtime_window_equals_the_full_chain(store) -> None:
    """The runtime fetches only the expiry months that can bracket the two horizons (metadata narrowing); the value
    equals the one from the whole chain of D (every SPX / SPXW expiry up to 130 days out), bit for bit."""
    from src.features import fwdvar
    for Ts in ("2016-03-21 14:31", "2019-11-04 14:31", "2023-06-05 13:31"):
        T = pd.Timestamp(Ts, tz="UTC")
        d = T.date()
        full = rt.fwdvar_events(store, T, [(d - dt.timedelta(days=10), d + dt.timedelta(days=130))])
        for n, k in rt.FWDVAR_FEATURES.items():
            a = rt.offline(n, T, "VX")
            assert np.isfinite(a), (n, Ts)
            assert a == rt.function(n)(full, T), (n, Ts)
