"""PLAYER-RSI-001 / -002 / -003: the rsi/ versions (v001, r-level, r-bar) run through the local harness double
(rsi/_testing/fake_api.py, Store.as_of only), obey the version format of rsi/README.md and reproduce the judge's
benchmarks (eval/rsi/benchmarks.py: HAR-RV, IV2, r-level, r-bar) up to numerical noise.

The judge comparisons import the judge repo (``~/quant/harness-eval-dev``, read only) in a subprocess with the judge's
interpreter (it needs scipy and exchange_calendars); they skip when the judge repo is absent. ``RSI_JUDGE_REPO``
points them at another judge checkout; the calendar checks (PLAYER-RSI-003) also skip when that checkout predates
JUDGE-RSI-003 R15 (no ``problem.sessions_known_at``). ``RSI_REPRO_N=<n>`` turns on the n-session reproduction."""

from __future__ import annotations

import datetime as dt
import inspect
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from rsi._testing.fake_api import VERSIONS_DIR, FakeHarness, PitIndex, cutoff_ts, load_params, load_version
from src.data.store import Store

REPO = Path(__file__).resolve().parents[1]
VERSIONS = ("v001", "r-level", "r-bar")
SHARED = ("is_early_close", "close_minute", "session_labels", "har_design",
          "fit_log_har", "week_start_of", "load_rv", "fit_har", "predict")
JUDGE = Path(os.environ.get("RSI_JUDGE_REPO", Path.home() / "quant" / "harness-eval-dev"))
IV2_TOL = 1e-9
HAR_TOL = 1e-9

# 10 NY sessions across the research period: EST and EDT cutoffs, Mondays and Fridays, a crisis day, FOMC / NFP eves,
# early and late in the options_eod coverage.
SESSIONS = ["2010-06-01", "2011-08-08", "2012-01-10", "2014-10-15", "2016-06-24",
            "2018-02-05", "2019-03-07", "2020-03-16", "2022-06-14", "2023-12-12"]

VERSION_KEYS = {"id", "parent", "title", "hypothesis", "changes", "expected_change", "created", "author",
                "rules_revision", "target", "revision", "constants", "constants_detail", "stochastic"}
#: every shipped version (H1: v001..v009 and the two references); PLAYER-RSI-004 gave each the H1.1 fields
ALL_VERSIONS = ("v001", "r-level", "r-bar", "v002", "v003", "v004", "v005", "v006", "v007", "v008", "v009")
CHANGE_KEYS = {"what", "problem", "expected_effect", "how_to_check"}
#: research-period year literals forbidden in version code and prompts (docs/architecture/11 section 2.3)
YEAR = re.compile(r"(?<![0-9])20(1[0-9]|2[0-5])(?![0-9])")


@pytest.fixture(scope="module")
def runs(store: Store) -> dict[str, list[dict[str, dict]]]:
    out = {}
    for v in VERSIONS:
        h = FakeHarness(store)
        out[v] = [h.run_stages(v, d) for d in SESSIONS]
    return out


def _final(stages: dict[str, dict]) -> dict:
    return stages[list(stages)[-1]]


# ------------------------------------------------------------------------------------------- judge subprocess
_JUDGE_SCRIPT = r'''
import json, sys
import numpy as np, pandas as pd
from eval.rsi import benchmarks as B, labels as L, problem as P
from eval.rsi.store_io import open_store
a = json.load(open(sys.argv[1]))
store = open_store(a["canon"], code_root=a["player"])
out = {"iv": {}, "har": {}, "rv": {}}
sess = P.sessions(P.HISTORY_START, P.TEST_END + pd.Timedelta(days=40))
if a.get("iv"):
    idx = B.OptionIndex(store)
for r in a.get("iv", []):
    D = pd.Timestamp(r["D"])
    q = pd.read_parquet(r["q_path"]) if r["q_path"] else pd.DataFrame(columns=["E", "K", "cp", "mid", "pm"])
    cs = B.clock_sessions(D) if hasattr(B, "clock_sessions") else sess
    same = B.iv2_from_chain(q, D, cs)
    e2e = B.iv2_from_chain(B.chain_on(store, D, idx.select(D, r["spot"])), D, cs)
    out["iv"][r["D"]] = {"same_chain": same["iv2_cc"], "end_to_end": e2e["iv2_cc"], "method": e2e["iv_method"],
                         "tau": e2e["iv_tau"]}
if a.get("cal"):
    from eval.rsi import api as A
    out["cal"] = {}
    real = P.sessions(P.HISTORY_START, P.TEST_END + P.CALENDAR_HORIZON)
    cal = A.Calendar.from_payload(P.calendar_payload())
for d in a.get("cal", []):
    D = pd.Timestamp(d)
    known = P.sessions_known_at(D, P.HISTORY_START, P.TEST_END + P.CALENDAR_HORIZON)
    after = known[known > D]
    cs = B.clock_sessions(D)
    grid = {}
    for k in range(1, 36):
        E = D + pd.Timedelta(days=k)
        grid[E.date().isoformat()] = [B.expiry_clock(D, E, True, cs), B.expiry_clock(D, E, False, cs)]
    out["cal"][d] = {"known": [x.date().isoformat() for x in known],
                     "api_known": [x.isoformat() for x in cal.known_at(D.date())],
                     "next_known": after[0].date().isoformat(),
                     "target_realised": real[real > D][0].date().isoformat(), "clock": grid}
if a.get("har"):
    days = pd.DatetimeIndex(a["har"])
    sf = P.sample_frame(P.HISTORY_START, P.TEST_END)
    lab = sf[sf["target"] <= days.max()]
    fr = store.as_of(P.cutoff_ts(days.max()), [P.SPX], L.BAR_FIELDS, table="bars_1m")
    rows = [L.label_from_frame(fr, s.date, s.target, P.cutoff_ts(s.target)) for s in lab.itertuples()]
    rv = pd.Series([x["rv_rth"] for x in rows], index=pd.DatetimeIndex(lab["target"])).sort_index()
    origins = pd.DatetimeIndex(sf.loc[(sf["period"] != "history") & (sf["date"] <= days.max()), "date"])
    hf = B.har_forecasts(rv, origins)
    for D in days:
        out["har"][D.date().isoformat()] = float(hf.loc[D, "har_log"])
        r = rv[rv.index <= D]
        out["rv"][D.date().isoformat()] = {"dates": [d.date().isoformat() for d in r.index],
                                          "rv": [None if not np.isfinite(v) else float(v) for v in r]}
print(json.dumps(out))
'''


def _judge_python() -> str | None:
    if not (JUDGE / "eval" / "rsi" / "benchmarks.py").is_file():
        return None
    for py in (JUDGE / ".venv" / "bin" / "python", Path(sys.executable)):
        if py.exists() and subprocess.run([str(py), "-c", "import scipy, exchange_calendars"],
                                          capture_output=True).returncode == 0:
            return str(py)
    return None


def _run_judge(payload: dict, tmp: Path) -> dict:
    py = _judge_python()
    if py is None:
        pytest.skip(f"judge repo or its interpreter (scipy, exchange_calendars) not available at {JUDGE}")
    (tmp / "judge_in.json").write_text(json.dumps(payload))
    (tmp / "judge.py").write_text(_JUDGE_SCRIPT)
    env = {**os.environ, "PYTHONPATH": str(JUDGE)}
    r = subprocess.run([py, str(tmp / "judge.py"), str(tmp / "judge_in.json")], capture_output=True, text=True,
                       env=env, cwd=str(JUDGE), timeout=1800)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


# ------------------------------------------------------------------------------------------- smoke
@pytest.mark.parametrize("version", VERSIONS)
def test_smoke_outputs_positive_finite(runs: dict, version: str) -> None:
    for d, st in zip(SESSIONS, runs[version]):
        out = _final(st)
        assert set(out) == {"h_rth", "h_gap"}, (version, d, out)
        for k, v in out.items():
            assert isinstance(v, float) and math.isfinite(v) and v > 0, (version, d, k, v)
        assert st["load_rv"]["dates"][-1] == d, (version, d)        # session D itself is complete at the cutoff
        for name, o in st.items():                                     # stage outputs are JSON-serialisable
            json.dumps(o)


def test_v001_plausible_level(runs: dict) -> None:
    """Annualised forecast vol between 3 % and 150 %; fit uses the expanding history (not the fallback)."""
    for d, st in zip(SESSIONS, runs["v001"]):
        vol = math.sqrt(st["predict"]["h_rth"] * 252)
        assert 0.03 < vol < 1.5, (d, vol)
        assert not st["fit_har"]["fallback"] and st["fit_har"]["n_train"] > 250
        assert 0 < sum(st["fit_har"]["beta"][1:]) < 1.05                         # persistent, not explosive


def test_v001_bias_from_params_else_duan(store: Store, runs: dict) -> None:
    """v001 ships no params.json (R8) -> Duan smearing; an injected bias replaces it exactly."""
    for st in runs["v001"][:3]:
        f = st["fit_har"]
        assert st["predict"]["h_rth"] == pytest.approx(math.exp(f["har_log"] + f["duan_bias"]), rel=1e-14)
    b = 0.0731
    h = FakeHarness(store, params={"v001": {"bias": b}})
    for d, base in zip(SESSIONS[:3], runs["v001"][:3]):
        st = h.run_stages("v001", d)
        assert st["predict"]["h_rth"] == math.exp(base["fit_har"]["har_log"] + b)
        assert st["predict"]["h_gap"] == base["predict"]["h_gap"]


def test_r_level_is_v001_times_c(store: Store, runs: dict) -> None:
    # the shipped c (placeholder 1.0, or the value the harness wrote for the split) scales v001's h_rth exactly
    c_shipped = float(json.loads((VERSIONS_DIR / "r-level" / "params.json").read_text(encoding="utf-8")).get("c", 1.0))
    for a, b in zip(runs["v001"], runs["r-level"]):
        assert _final(b)["h_rth"] == pytest.approx(_final(a)["h_rth"] * c_shipped, rel=1e-12)
        assert _final(b)["h_gap"] == _final(a)["h_gap"]
    # a harness-written c scales h_rth by exactly c and leaves h_gap alone
    c = 1.37
    h = FakeHarness(store, params={"r-level": {"c": c}})
    for d, base in zip(SESSIONS[:3], runs["v001"][:3]):
        out = _final(h.run_stages("r-level", d))
        assert out["h_rth"] == _final(base)["h_rth"] * c
        assert out["h_gap"] == _final(base)["h_gap"]


def test_r_bar_formula(store: Store, runs: dict) -> None:
    """benchmarks r_bar: (w har + (1 - w) (1 - phi) iv2_cc) * k^event, har alone without IV2."""
    w, k, phi = 0.3, 2.0, 0.19
    h = FakeHarness(store, params={"r-bar": {"w": w, "k": k, "phi": phi}})
    seen_iv = seen_event = False
    for d, base in zip(SESSIONS, runs["v001"]):
        st = h.run_stages("r-bar", d)
        har, iv, ev = _final(base), st["implied_var"], st["event_day"]
        ok = math.isfinite(iv["iv2_cc"]) and iv["iv2_cc"] > 0
        exp = (w * har["h_rth"] + (1 - w) * (1 - phi) * iv["iv2_cc"]) if ok else har["h_rth"]
        exp *= k if ev["event"] else 1.0
        assert st["blend"]["h_rth"] == pytest.approx(exp, rel=1e-12)
        assert st["blend"]["h_gap"] == har["h_gap"]
        seen_iv |= ok
        seen_event |= ev["event"]
        if ok:
            vol = math.sqrt(iv["iv2_cc"] * 252)
            assert 0.03 < vol < 2.0, (d, vol)
    assert seen_iv and seen_event


def test_r_bar_iv_known_answer(runs: dict) -> None:
    """2019-03-07 (Thursday): the D chain is visible at 20:00:01 ET; the SPXW Friday 03-08 PM expiry has clock 1
    (an exact hit); the NFP release 03-08 08:30 ET is inside (cutoff, 03-08 16:00]."""
    st = runs["r-bar"][SESSIONS.index("2019-03-07")]
    iv, ev = st["implied_var"], st["event_day"]
    assert iv["iv_method"] == "exact" and iv["iv_tau"] == 1.0 and iv["iv_expiry"] == "2019-03-08"
    assert 0 < iv["iv2_cc"] < 1e-3 and abs(iv["iv_fwd"] / st["load_rv"]["close_px"] - 1) < 0.01
    assert ev["event"] and ev["events"] == ["MACRO.NFP"] and ev["next_session"] == "2019-03-08"


def test_r_bar_iv2_reproduces_judge(store: Store, canonical_root: Path, runs: dict, tmp_path: Path) -> None:
    """Known answer: r-bar's IV2 equals benchmarks.iv2_from_chain (a) on r-bar's own chain and (b) end to end
    (benchmarks.chain_on + OptionIndex.select) on the same snapshot, within 1e-9 (NaN == NaN)."""
    mod = load_version("r-bar")
    ids_all = store.instruments("options_eod")
    items = []
    for d in SESSIONS:
        D = pd.Timestamp(d)
        spot = runs["r-bar"][SESSIONS.index(d)]["load_rv"]["close_px"]
        ids = mod.select_ids(mod.spx_option_ids(ids_all, D.replace(day=1)), D, spot)
        q = mod.chain_quotes(store.as_of(cutoff_ts(d), ids, None, table="options_eod"), D) if ids else None
        qp = ""
        if q is not None and len(q):
            qp = str(tmp_path / f"q_{d}.parquet")
            q.to_parquet(qp)
        items.append({"D": d, "q_path": qp, "spot": spot})
    j = _run_judge({"canon": str(canonical_root), "player": str(REPO), "iv": items}, tmp_path)
    n_ok = 0
    for d, st in zip(SESSIONS, runs["r-bar"]):
        mine = st["implied_var"]["iv2_cc"]
        for key in ("same_chain", "end_to_end"):
            theirs = j["iv"][d][key]
            theirs = math.nan if theirs is None else theirs
            if math.isnan(mine) or math.isnan(theirs):
                assert math.isnan(mine) and math.isnan(theirs), (d, key, mine, theirs)
            else:
                assert abs(mine - theirs) <= IV2_TOL, (d, key, mine, theirs)
        assert st["implied_var"]["iv_method"] == j["iv"][d]["method"], d
        n_ok += math.isfinite(mine)
    assert n_ok >= 8


def test_v001_reproduces_judge_har(canonical_root: Path, runs: dict, tmp_path: Path) -> None:
    """v001's RV series equals the harness labels (rv_rth) and its har_log equals benchmarks.har_forecasts within
    1e-9 (the bias is a harness constant written to params.json, checked separately)."""
    days = SESSIONS[-3:]
    j = _run_judge({"canon": str(canonical_root), "player": str(REPO), "har": days}, tmp_path)
    for d in days:
        st = runs["v001"][SESSIONS.index(d)]
        assert st["load_rv"]["dates"] == j["rv"][d]["dates"]
        mine = np.asarray(st["load_rv"]["rv"], float)
        theirs = np.asarray([math.nan if v is None else v for v in j["rv"][d]["rv"]], float)
        assert (np.isnan(mine) == np.isnan(theirs)).all()
        ok = np.isfinite(mine)
        assert np.max(np.abs(mine[ok] / theirs[ok] - 1)) < 1e-12
        assert abs(st["fit_har"]["har_log"] - j["har"][d]) <= HAR_TOL, (d, st["fit_har"]["har_log"], j["har"][d])


def test_shared_stages_are_verbatim_copies() -> None:
    base = load_version("v001")
    src = (VERSIONS_DIR / "v001" / "pipeline.py").read_text(encoding="utf-8")
    block = src[src.index("\nimport "):src.index("\n\nSTAGES = [")]
    for v in ("r-level", "r-bar"):
        mod = load_version(v)
        for name in SHARED:
            assert inspect.getsource(getattr(mod, name)) == inspect.getsource(getattr(base, name)), (v, name)
        assert block in (VERSIONS_DIR / v / "pipeline.py").read_text(encoding="utf-8"), v   # constants too


def _synthetic_session(day: str, open_0930: float, close_0930: float, prev_close: float) -> pd.DataFrame:
    """Two full RTH sessions of 1-minute SPX bars: the previous day flat at ``prev_close``; ``day`` with a 09:30 bar
    whose open and close differ and a flat close afterwards."""
    rows = []
    for d, o0, c0, px in ((pd.Timestamp(day) - pd.Timedelta(days=1), prev_close, prev_close, prev_close),
                          (pd.Timestamp(day), open_0930, close_0930, close_0930 * 1.01)):
        for m in range(570, 961):
            ts = (d + pd.Timedelta(minutes=m)).tz_localize("America/New_York").tz_convert("UTC")
            first = m == 570
            rows.append({"event_time": ts, "open": o0 if first else px, "close": c0 if first else px,
                         "session_phase": "rth"})
    return pd.DataFrame(rows)


@pytest.mark.parametrize("version", ("v001", "r-level", "r-bar", "v006"))
def test_label_p0_is_0930_close(version: str) -> None:
    """H1.1 rule 7 (eval/rsi/labels.py RV_P0_RULE = GAP_OPEN_RULE = close_0930): P_0 is the 09:30 bar's CLOSE for
    rv_rth and gap2, so a stale 09:30 open (here 100 vs a close of 101) changes neither label."""
    bars = _synthetic_session("2019-03-13", 100.0, 101.0, 99.0)
    T = cutoff_ts("2019-03-13")
    s = load_version(version).session_labels(bars, T, ["2019-03-12", "2019-03-13"]).loc["2019-03-13"]
    assert s["open_px"] == 101.0
    assert s["gap2"] == pytest.approx(math.log(101.0 / 99.0) ** 2, rel=1e-15)
    assert s["rv"] == pytest.approx(math.log(1.01) ** 2, rel=1e-12)       # one move, 09:31 -> 09:35; 09:30 open unused


def test_add_late_ids_restores_the_full_listing() -> None:
    """PLAYER-RSI-004 (H1.1 rule 11): the monthly index of the anchor listing + add_late_ids(listing at D) == the
    index of the listing at D (the H1 chain), for r-bar and v006 (identical helpers)."""
    first = pd.Timestamp("2019-03-01")
    ids = sorted(f"SPXO.{r}.{e}.{cp}.{k}" for r in ("SPX", "SPXW")
                 for e in ("2019-03-01", "2019-03-08", "2019-03-15", "2019-04-05", "2019-05-03", "2019-05-10")
                 for cp in "CP" for k in ("2750", "2800.5"))
    ids += ["SPXO.SPXW.2019-03-08.C.2750x", "VIXO.VIX.2019-03-20.C.15"]
    ids = sorted(ids)
    anchor = [i for i in ids if "2019-03-08" not in i and "2019-04-05.P" not in i]      # listed after the 1st
    src = inspect.getsource(load_version("r-bar").add_late_ids)
    for v in ("r-bar", "v006"):
        m = load_version(v)
        assert inspect.getsource(m.add_late_ids) == src
        got = m.add_late_ids(m.spx_option_ids(anchor, first), ids, first)
        want = m.spx_option_ids(ids, first)
        assert sorted(zip(got["ids"], got["expiry"], got["strike"])) == sorted(zip(want["ids"], want["expiry"],
                                                                                   want["strike"]))
        assert len(want["ids"]) > len(m.spx_option_ids(anchor, first)["ids"])

def test_v006_label_helper_matches_v001() -> None:
    """v006's session_labels is v001's plus the rsn column (PLAYER-RSI-004 changed only this helper in v006)."""
    bars = _synthetic_session("2019-03-13", 100.0, 101.0, 99.0)
    T = cutoff_ts("2019-03-13")
    a = load_version("v001").session_labels(bars, T, ["2019-03-12", "2019-03-13"])
    b = load_version("v006").session_labels(bars, T, ["2019-03-12", "2019-03-13"])
    pd.testing.assert_frame_equal(a, b[a.columns])


def test_weekly_fit_is_order_independent(store: Store) -> None:
    """The weekly refit uses only pairs whose target is at or before the week's first session: computing it from
    Wednesday's sample or Monday's gives the same coefficients; on a Monday holiday the week starts on Tuesday."""
    a, b = FakeHarness(store), FakeHarness(store)
    wed = a.run_stages("v001", "2019-03-13")["fit_har"]
    mon = b.run_stages("v001", "2019-03-11")["fit_har"]
    keys = ("beta", "duan_bias", "n_train", "week_start")
    assert json.dumps([wed[k] for k in keys]) == json.dumps([mon[k] for k in keys]) and wed["week_start"] == "2019-03-11"
    a, b = FakeHarness(store), FakeHarness(store)
    thu = a.run_stages("v001", "2019-02-21")["fit_har"]                  # 2019-02-18: Presidents' Day
    tue = b.run_stages("v001", "2019-02-19")["fit_har"]
    assert json.dumps([thu[k] for k in keys]) == json.dumps([tue[k] for k in keys]) and tue["week_start"] == "2019-02-19"
    assert tue["n_train"] == mon["n_train"] - 14                          # 14 targets in (02-19, 03-11] between the two week starts


# ------------------------------------------------------------------------------------------- calendar (R14 / R15)
#: origins around every unscheduled closure (2012-10-29/30 announced 10-28/29, 2018-12-05 announced 12-01, 2025-01-09
#: announced 2024-12-30): the PLAYER-RSI-002 residual and the test-tail closure (the calendar only, no forecast checked)
CLOSURE_ORIGINS = ["2012-10-26", "2018-12-03", "2018-12-04", "2024-12-30", "2024-12-31", "2025-01-02", "2025-01-03",
                   "2025-01-06", "2025-01-07", "2025-01-08"]


def _judge_has_r15() -> bool:
    p = JUDGE / "eval" / "rsi" / "problem.py"
    return p.is_file() and "def sessions_known_at" in p.read_text(encoding="utf-8")


def test_versions_keep_no_calendar_rules() -> None:
    """No holiday rules in any version: no pandas holiday import, no rule calendar, no weekday stepping."""
    for v in VERSIONS:
        src = (VERSIONS_DIR / v / "pipeline.py").read_text(encoding="utf-8")
        for bad in ("tseries.holiday", "nyse_holidays", "nyse_sessions", "bdate_range", "BDay", "JUNETEENTH",
                    "judge:allow-year"):
            assert bad not in src, (v, bad)
        assert "ctx.sessions(" in src
    assert "ctx.next_session()" in (VERSIONS_DIR / "r-bar" / "pipeline.py").read_text(encoding="utf-8")


def test_fake_calendar_known_at() -> None:
    """fake_api's calendar: closures count from their announcement; next_session is the next KNOWN session (R15)."""
    from rsi._testing.fake_api import Calendar, calendar_payload

    cal = Calendar.from_payload(calendar_payload())
    d = dt.date.fromisoformat
    k = cal.known_at(d("2012-10-26"))
    assert d("2012-10-29") in k and d("2012-10-30") in k
    k = cal.known_at(d("2012-10-28"))
    assert d("2012-10-29") not in k and d("2012-10-30") in k
    assert d("2012-10-30") not in cal.known_at(d("2012-10-29"))
    for o in ("2018-11-30", "2018-12-03", "2018-12-04"):
        assert (d("2018-12-05") in cal.known_at(d(o))) == (o == "2018-11-30"), o
    assert d("2025-01-09") in cal.known_at(d("2024-12-27")) and d("2025-01-09") not in cal.known_at(d("2024-12-30"))
    assert cal.last == d("2025-08-29")


def test_calendar_matches_judge_at_closures(store: Store, canonical_root: Path, tmp_path: Path) -> None:
    """At every closure origin: the fake ctx.sessions() == judge problem.sessions_known_at == judge api.Calendar;
    ctx.next_session() == the judge's next known session; r-bar's expiry clock == benchmarks.expiry_clock on
    benchmarks.clock_sessions for every (E, PM/AM) in (D, D + 35 days]; r-bar's IV2 tau / method == the judge's end to
    end where the chain exists; the versions' past sessions == the judge's known sessions up to D; r-bar's event
    window ends on the next known session."""
    if not _judge_has_r15():
        pytest.skip(f"judge checkout at {JUDGE} predates JUDGE-RSI-003 R15 (set RSI_JUDGE_REPO)")
    h = FakeHarness(store)
    mod = load_version("r-bar")
    mine, items = {}, []
    for o in CLOSURE_ORIGINS:
        st = h.run_stages("r-bar", o)
        ctx = h.ctx(o, "r-bar")
        mine[o] = (st, ctx)
        if o < "2024":
            D = pd.Timestamp(o)
            ids = mod.select_ids(mod.spx_option_ids(store.instruments("options_eod"), D.replace(day=1)), D,
                                 st["load_rv"]["close_px"])
            items.append({"D": o, "q_path": "", "spot": st["load_rv"]["close_px"], "n": len(ids)})
    j = _run_judge({"canon": str(canonical_root), "player": str(REPO), "cal": CLOSURE_ORIGINS,
                    "iv": [{k: v for k, v in i.items() if k != "n"} for i in items]}, tmp_path)
    n_diff_target = 0
    for o in CLOSURE_ORIGINS:
        st, ctx = mine[o]
        jc = j["cal"][o]
        known = [x.isoformat() for x in ctx.sessions()]
        assert known == jc["known"] == jc["api_known"], o
        assert ctx.next_session().isoformat() == jc["next_known"] == st["event_day"]["next_session"], o
        n_diff_target += jc["next_known"] != jc["target_realised"]
        D = pd.Timestamp(o)
        sess = pd.DatetimeIndex([pd.Timestamp(x) for x in ctx.sessions(D.date())])
        for E, (pm, am) in jc["clock"].items():
            assert [mod.expiry_clock(D, pd.Timestamp(E), True, sess),
                    mod.expiry_clock(D, pd.Timestamp(E), False, sess)] == [pm, am], (o, E)
        assert st["load_rv"]["dates"] == [x for x in jc["known"] if x <= o], o
        if o in j["iv"]:
            iv = st["implied_var"]
            assert iv["iv_method"] == j["iv"][o]["method"] and iv["iv_tau"] == j["iv"][o]["tau"], (o, iv, j["iv"][o])
            assert abs(iv["iv2_cc"] - j["iv"][o]["end_to_end"]) <= IV2_TOL, o
    assert n_diff_target == 1                       # only 2012-10-26: 10-29 known at the cutoff, 10-31 traded (R15)
    assert mine["2012-10-26"][0]["implied_var"]["iv_tau"] == 5.0          # R14: tau 3 -> 5
    assert mine["2018-12-03"][1].next_session() == dt.date(2018, 12, 4)
    assert mine["2018-12-04"][1].next_session() == dt.date(2018, 12, 6)
    assert mine["2025-01-08"][1].next_session() == dt.date(2025, 1, 10)


@pytest.mark.skipif(not os.environ.get("RSI_REPRO_N"), reason="set RSI_REPRO_N=<n> to run the n-session reproduction")
def test_reproduction_random_sessions(store: Store, canonical_root: Path, tmp_path: Path) -> None:
    """RSI_REPRO_N random research origins (seeded) plus the three closure origins: v001 har_log == benchmarks
    har_forecasts and r-bar IV2 == benchmarks.iv2_from_chain end to end (clock_sessions); prints the max diffs."""
    from rsi._testing.fake_api import Calendar, calendar_payload

    real = [x.isoformat() for x in Calendar.from_payload(calendar_payload()).known_at(dt.date(2099, 1, 1))]
    research = [x for x in real if "2010-06-01" <= x < "2023-12-29"]
    rng = np.random.default_rng(20261116)
    n = int(os.environ["RSI_REPRO_N"])
    days = sorted(set(rng.choice(research, size=n, replace=False).tolist()) | set(CLOSURE_ORIGINS[:3]))
    h = FakeHarness(store)
    mod = load_version("r-bar")
    ids_all = store.instruments("options_eod")
    runs = {d: h.run_stages("r-bar", d) for d in days}
    items = []
    for d in days:
        D = pd.Timestamp(d)
        spot = runs[d]["load_rv"]["close_px"]
        ids = mod.select_ids(mod.spx_option_ids(ids_all, D.replace(day=1)), D, spot)
        q = mod.chain_quotes(store.as_of(cutoff_ts(d), ids, None, table="options_eod"), D) if ids else None
        qp = ""
        if q is not None and len(q):
            qp = str(tmp_path / f"q_{d}.parquet")
            q.to_parquet(qp)
        items.append({"D": d, "q_path": qp, "spot": spot})
    j = _run_judge({"canon": str(canonical_root), "player": str(REPO), "iv": items, "har": days}, tmp_path)
    d_har, d_iv, bad_iv, bad_har, n_iv = 0.0, 0.0, [], [], 0
    for d in days:
        st = runs[d]
        x = abs(st["fit_har"]["har_log"] - j["har"][d])
        d_har = max(d_har, x)
        if x > HAR_TOL or st["load_rv"]["dates"] != j["rv"][d]["dates"]:
            bad_har.append(d)
        mine = st["implied_var"]["iv2_cc"]
        for key in ("same_chain", "end_to_end"):
            theirs = math.nan if j["iv"][d][key] is None else j["iv"][d][key]
            if math.isnan(mine) or math.isnan(theirs):
                if not (math.isnan(mine) and math.isnan(theirs)):
                    bad_iv.append((d, key))
            else:
                d_iv = max(d_iv, abs(mine - theirs))
                n_iv += key == "end_to_end"
                if abs(mine - theirs) > IV2_TOL:
                    bad_iv.append((d, key))
        t_mine, t_j = st["implied_var"]["iv_tau"], j["iv"][d]["tau"]
        same_tau = t_mine == t_j or (t_j is None or math.isnan(t_j)) and math.isnan(t_mine)        # NaN == NaN
        if st["implied_var"]["iv_method"] != j["iv"][d]["method"] or not same_tau:
            bad_iv.append((d, "method/tau"))
    print(f"REPRO n={len(days)} har max|d|={d_har:.3g} mismatches={len(bad_har)}; "
          f"iv2 n_finite={n_iv} max|d|={d_iv:.3g} mismatches={len(bad_iv)} {bad_iv[:5]}")
    assert not bad_har and not bad_iv


def test_fake_api_matches_judge_contract(store: Store) -> None:
    """cutoff = D 20:00:01 America/New_York (problem.cutoff_ts), list-valued instrument, instruments(table),
    params, fit_cache(key, fn(data), refit) on anchor views, upstream = {stage: output}."""
    assert cutoff_ts("2019-07-10") == pd.Timestamp("2019-07-11 00:00:01", tz="UTC")       # EDT
    assert cutoff_ts("2019-01-10") == pd.Timestamp("2019-01-11 01:00:01", tz="UTC")       # EST
    h = FakeHarness(store, params={"x": {"a": 1}})
    ctx = h.ctx("2019-03-13", "x", {"a": 1})
    assert ctx.params == {"a": 1}
    ids = [i for i in ctx.data.instruments("macro_events") if i.startswith("MACRO.")][:2]
    assert set(ctx.data.table("macro_events", ids)["instrument_id"].astype(str)) <= set(ids)
    seen = []
    for refit, anchor in (("D", dt.date(2019, 3, 13)), ("W", dt.date(2019, 3, 11)), ("M", dt.date(2019, 3, 1))):
        ctx.fit_cache("k", lambda data: seen.append(data.table("bars_1m", "SPX")["event_time"].max()), refit=refit)
        assert seen[-1] < cutoff_ts(anchor) and seen[-1] > cutoff_ts(anchor) - pd.Timedelta(days=4), refit
    calls = []
    ctx.fit_cache("k", lambda data: calls.append(1), refit="W")
    assert calls == []                                                    # memoised per (version, key, refit, anchor)
    st = h.run_stages("v001", "2019-03-13")
    assert list(st) == ["load_rv", "fit_har", "predict"]
    assert ctx.next_session() == dt.date(2019, 3, 14) and ctx.sessions("2019-03-13")[:2] == [dt.date(2019, 3, 13),
                                                                                          dt.date(2019, 3, 14)]
    assert ctx.sessions()[0] == dt.date(2008, 1, 2) and ctx.sessions() is not ctx.sessions()
    assert h.ctx("2019-07-03").next_session() == dt.date(2019, 7, 5)                      # Independence Day



def test_fake_api_h11_surface(store: Store) -> None:
    """H1.1 ctx surface (docs/rsi/API.md, DECISIONS-006 R16): instruments(table) is point in time, params read-only,
    Data.cutoff_ts, instrument type check, unknown table -> []."""
    early, late = FakeHarness(store).ctx("2019-03-13"), FakeHarness(store).ctx("2023-03-13")
    ids_early, ids_late = early.data.instruments("index_daily"), late.data.instruments("index_daily")
    assert ids_early == sorted(ids_early) and set(ids_early) < set(ids_late)
    assert "VIX" in ids_early and "VIX1D" not in ids_early and "VIX1D" in ids_late     # VIX1D's first row is later
    assert set(ids_late) <= set(store.instruments("index_daily"))
    assert early.data.instruments("no_such_table") == []
    assert early.data.cutoff_ts == early.sample.cutoff_ts
    with pytest.raises(TypeError):
        early.data.table("index_daily", 5)                                                # type: ignore[arg-type]
    with pytest.raises(TypeError):
        early.data.instruments("")
    ctx = FakeHarness(store).ctx("2019-03-13", "x", {"a": 1, "b": {"c": [1, 2]}})
    assert ctx.params["b"]["c"] == (1, 2) and ctx.params.get("z", 3) == 3
    with pytest.raises(TypeError):
        ctx.params["a"] = 2                                                               # type: ignore[index]


_PIT_SCRIPT = r'''
import json, sys
from eval.rsi.api import PitIndex
idx = PitIndex(sys.argv[1])
print(json.dumps({t: idx.first_visible(t) for t in sys.argv[2:]}))
'''


def test_fake_pit_index_matches_judge(store: Store) -> None:
    """The double's first-visible index equals the judge's eval/rsi/api.PitIndex on two small tables."""
    py = _judge_python()
    if py is None or "PitIndex" not in (JUDGE / "eval" / "rsi" / "api.py").read_text(encoding="utf-8"):
        pytest.skip(f"judge checkout at {JUDGE} has no PitIndex (JUDGE-RSI-006)")
    tables = ["index_daily", "macro_events"]
    r = subprocess.run([py, "-c", _PIT_SCRIPT, str(store.root), *tables], capture_output=True, text=True,
                       cwd=str(JUDGE), env={**os.environ, "PYTHONPATH": str(JUDGE)}, timeout=600)
    assert r.returncode == 0, r.stderr[-2000:]
    theirs = json.loads(r.stdout.strip().splitlines()[-1])
    mine = PitIndex(store.root)
    for tb in tables:
        assert mine.first_visible(tb) == theirs[tb], tb

# ------------------------------------------------------------------------------------------- perturbation (cutoff)
PERTURB_DAY = "2019-03-07"
PERTURB_PARTS = ["bars_1m/instrument=SPX", "macro_events",
                 "options_eod/series=SPX.2019-02", "options_eod/series=SPX.2019-03", "options_eod/series=SPX.2019-04",
                 "options_eod/series=SPXW.2019-02", "options_eod/series=SPXW.2019-03", "options_eod/series=SPXW.2019-04"]


def _copy_store(root: Path, dst: Path) -> Store:
    for rel in PERTURB_PARTS:
        shutil.copytree(root / rel, dst / rel)
    for p in [dst, *dst.rglob("*")]:
        if p.is_dir():
            p.chmod(0o755)
    return Store(dst)


def _garbage(s: Store, table: str, instruments: list[str] | None, T: pd.Timestamp) -> list[pd.DataFrame]:
    """The A4 tampering patterns, restricted to one table: future rows scrambled, +100 y copies, rows at T + 1 us,
    and corrections of known rows that become known only after T."""
    full = s.as_of("2199-01-01T00:00:00Z", instruments, table=table)
    known = s.as_of(T, instruments, table=table)
    rng = np.random.default_rng(11)
    num = [c for c in ("open", "high", "low", "close", "iv", "underlying_close", "bid", "ask") if c in full]
    out = []
    fut = full[full["event_time"] > T].groupby("instrument_id").head(400).copy()
    fut["source_seq"] = fut["source_seq"] + 9_000_000_000_000_000
    for c in num:
        fut[c] = fut[c] * 7 + np.abs(rng.normal(size=len(fut)))
    out.append(fut)
    for shift, seq, n in ((pd.DateOffset(years=100), 9_100_000_000_000_000, 50), (None, 9_200_000_000_000_000, 1)):
        x = known.groupby("instrument_id").tail(n).copy()
        for c in ("event_time", "available_ts", "valid_from", "knowledge_from"):
            x[c] = x[c] + shift if shift is not None else T + pd.Timedelta(microseconds=1)
        x["source_seq"] = x["source_seq"] + seq
        for c in num:
            x[c] = x[c] * 3
        out.append(x)
    corr = known.groupby("instrument_id").tail(2).copy()
    corr["supersedes_seq"] = corr["source_seq"].astype("Int64")
    corr["source_seq"] = corr["source_seq"] + 9_300_000_000_000_000
    corr["knowledge_from"] = T + pd.Timedelta(seconds=1)
    for c in num:
        corr[c] = corr[c] * 5
    out.append(corr)
    if table == "macro_events":   # an announcement for the next day that is only known after the cutoff
        x = known.tail(1).copy()
        x["instrument_id"] = "MACRO.FOMC"
        x["event_ts"] = pd.Timestamp("2019-03-08 19:00", tz="UTC")
        for c in ("event_time", "available_ts", "valid_from", "knowledge_from"):
            x[c] = T + pd.Timedelta(hours=1)
        x["source_seq"] = x["source_seq"] + 9_400_000_000_000_000
        out.append(x)
    return [f.dropna(axis=1, how="all").reset_index(drop=True) for f in out if len(f)]


def test_perturbation_after_cutoff_changes_nothing(canonical_root: Path, tmp_path: Path) -> None:
    s = _copy_store(canonical_root, tmp_path / "canonical")
    T = cutoff_ts(PERTURB_DAY)
    before = {v: FakeHarness(s).run_stages(v, PERTURB_DAY) for v in VERSIONS}
    assert before["r-bar"]["implied_var"]["iv_method"] == "exact" and before["r-bar"]["event_day"]["event"]
    eod_ids = sorted({i for i in s.instruments("options_eod") if i.split(".")[2] >= "2019-02-25"})
    for table, inst in (("bars_1m", ["SPX"]), ("macro_events", None), ("options_eod", eod_ids)):
        for f in _garbage(s, table, inst, T):
            s.append(f, table=table)
    s2 = Store(tmp_path / "canonical")                 # a fresh reader as well as the appended-to one
    for st in (s, s2):
        after = {v: FakeHarness(st).run_stages(v, PERTURB_DAY) for v in VERSIONS}
        for v in VERSIONS:                             # json: NaN-aware, exact float repr
            assert json.dumps(after[v], sort_keys=True) == json.dumps(before[v], sort_keys=True), v
    # the tampering is real: it is visible after the cutoff
    later = s2.as_of(T + pd.Timedelta(days=1), "SPX", ["close"], table="bars_1m")
    assert (later["source_seq"] >= 9_000_000_000_000_000).any()


# ------------------------------------------------------------------------------------------- format and lint-like checks
@pytest.mark.parametrize("version", VERSIONS)
def test_version_json_format(version: str) -> None:
    meta = json.loads((VERSIONS_DIR / version / "version.json").read_text(encoding="utf-8"))
    assert set(meta) - {"harness_alignment"} == VERSION_KEYS
    assert meta["id"] == version and meta["rules_revision"] == "H1"
    assert meta["changes"] and all(set(c) == CHANGE_KEYS for c in meta["changes"])
    assert set(meta["expected_change"]) == {"strata", "share", "direction"}
    assert meta["expected_change"]["share"] >= 0.05
    mod = load_version(version)
    assert [n for n, _ in mod.STAGES] and all(callable(f) for _, f in mod.STAGES)


#: version.json H1.1 fields (docs/rsi/API.md, DECISIONS-006 R3/R7/R13): constants {inherited, new, pit} as counted by
#: PLAYER-RSI-004 from each version's params.json and code (the reasoning is in each file's constants_detail)
CONSTANTS = {"v001": (0, 0, 5), "r-level": (0, 1, 5), "r-bar": (0, 3, 5), "v002": (0, 4, 5), "v003": (0, 7, 5),
             "v004": (4, 1, 5), "v005": (4, 3, 5), "v006": (4, 0, 6), "v007": (4, 0, 6), "v008": (4, 0, 8),
             "v009": (4, 0, 6)}


@pytest.mark.parametrize("version", ALL_VERSIONS)
def test_version_json_h11_fields(version: str) -> None:
    meta = json.loads((VERSIONS_DIR / version / "version.json").read_text(encoding="utf-8"))
    assert meta["target"] == ("h_gap" if version == "v009" else "h_rth")
    assert meta["revision"] == "H1" and meta["rules_revision"] == "H1"
    assert meta["stochastic"] is False
    c = meta["constants"]
    assert set(c) == {"inherited", "new", "pit"} and all(type(x) is int and x >= 0 for x in c.values())
    assert (c["inherited"], c["new"], c["pit"]) == CONSTANTS[version]
    params = VERSIONS_DIR / version / "params.json"
    n_params = (len([k for k in json.loads(params.read_text(encoding="utf-8")) if not k.startswith("_")])
                if params.exists() else 0)
    assert c["inherited"] + c["new"] == n_params, (version, n_params)    # every fixed number lives in params.json
    assert meta.get("harness_alignment") == ("H1.1 labels + PIT listing (PLAYER-RSI-004)"
                                             if version in ("v006", "r-bar") else None)

#: the ctx.params payload keys the harness writer fills (eval/rsi/params_writer.py TARGETS); v001 gets none (R8)
PARAM_KEYS = {"v001": set(), "r-level": {"c"}, "r-bar": {"w", "k", "phi"}}
PLACEHOLDERS = {"r-level": {"c": 1.0}, "r-bar": {"w": 0.5, "k": 1.0, "phi": 0.0}}


def _check_params_file(vid: str, obj: dict | None) -> None:
    """A params.json as shipped (placeholders) or as written by the harness: payload keys exactly the writer's keys,
    finite numbers; v001 has no params.json at all (DECISIONS-003 R8: Duan smearing stays)."""
    if vid == "v001":
        assert obj is None, "v001 must ship no params.json (R8)"
        return
    assert obj is not None
    payload = {k: v for k, v in obj.items() if not k.startswith("_")}
    assert set(payload) == PARAM_KEYS[vid], (vid, sorted(payload))
    assert all(isinstance(v, float) and math.isfinite(v) for v in payload.values()), (vid, payload)


def test_reference_params_shipped() -> None:
    """Shipped files: placeholders (c = 1; w = 0.5, k = 1, phi = 0) or a harness-written set; no v001 params.json."""
    for v in VERSIONS:
        f = VERSIONS_DIR / v / "params.json"
        obj = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
        _check_params_file(v, obj)
        if obj is not None and "_source" not in obj:                    # not yet written by the harness
            assert {k: x for k, x in obj.items() if not k.startswith("_")} == PLACEHOLDERS[v]


_WRITER_SCRIPT = r'''
import json, sys
from eval.rsi.params_writer import reference_params
consts = {"r_level_c": 1.21, "r_bar_w": 0.65, "r_bar_k": 1.0, "overnight_share_phi": 0.1909, "har_log_bias_B": 1.174}
print(json.dumps(reference_params(consts, "h1s1", "benchmarks_h1s1.json", "0" * 64)))
'''


def test_reference_params_accept_harness_written(store: Store, tmp_path: Path) -> None:
    """The judge's params writer output (eval/rsi/params_writer.reference_params, the h1s1 values w 0.65, k 1, phi
    0.1909) passes the same check, ctx.params sees only c / w, k, phi, and r-level / r-bar run on it with a finite
    forecast; the writer emits nothing for v001."""
    if not (JUDGE / "eval" / "rsi" / "params_writer.py").is_file():
        pytest.skip(f"judge checkout at {JUDGE} has no params writer (JUDGE-RSI-003)")
    env = {**os.environ, "PYTHONPATH": str(JUDGE)}
    r = subprocess.run([sys.executable, "-c", _WRITER_SCRIPT], capture_output=True, text=True, env=env, cwd=JUDGE)
    assert r.returncode == 0, r.stderr
    written = json.loads(r.stdout)
    assert set(written) == {"r-level", "r-bar"}
    for vid, obj in written.items():
        _check_params_file(vid, obj)
        d = tmp_path / vid
        shutil.copytree(VERSIONS_DIR / vid, d, ignore=shutil.ignore_patterns("__pycache__"))
        (d / "params.json").write_text(json.dumps(obj), encoding="utf-8")
        assert load_params(d) == {k: obj[k] for k in PARAM_KEYS[vid]}
        out = _final(FakeHarness(store, params={vid: load_params(d)}).run_stages(vid, SESSIONS[3]))
        assert math.isfinite(out["h_rth"]) and out["h_rth"] > 0 and math.isfinite(out["h_gap"])


ALLOW_YEAR = "# judge:allow-year"
ALLOW_YEAR_LINE = re.compile(r"^[A-Z][A-Z0-9_]* = [^#]+#\s*source:\s*\S")


def _allow_year_lines(lines: list[str]) -> set[int]:
    """eval/rsi/lint.py: a ``# judge:allow-year`` marker on its own line exempts the next one or two module-level
    ``UPPER = constant  # source: ...`` lines; at most two such lines per version file."""
    out: set[int] = set()
    for i, line in enumerate(lines):
        if line.strip() == ALLOW_YEAR:
            for k in range(i + 1, min(i + 3, len(lines))):
                if not ALLOW_YEAR_LINE.match(lines[k]):
                    break
                out.add(k + 1)
    return out


def test_no_research_period_year_literals() -> None:
    """No 2010..2025 literal anywhere in a version. The judge lint's ``# judge:allow-year`` block is no longer used
    (PLAYER-RSI-003: the Juneteenth year constant went with the versions' own holiday rules)."""
    hits, allowed = [], {}
    for p in sorted(VERSIONS_DIR.rglob("*")):
        if p.is_file() and p.suffix in {".py", ".json", ".md", ".txt"}:
            text = p.read_text(encoding="utf-8")
            if p.name == "version.json":
                # smoke_dates / created are documented version.json fields (judge skill 40-harness) and carry dates
                meta = json.loads(text)
                meta.pop("smoke_dates", None)
                meta.pop("created", None)
                text = json.dumps(meta, indent=1)
            lines = text.splitlines()
            ok = _allow_year_lines(lines) if p.suffix == ".py" else set()
            assert len(ok) <= 2, p
            for n, line in enumerate(lines, 1):
                if YEAR.search(line):
                    if n in ok:
                        allowed[str(p.relative_to(VERSIONS_DIR))] = line.split("=")[0].strip()
                    else:
                        hits.append(f"{p.relative_to(VERSIONS_DIR)}:{n}: {line.strip()}")
    assert not hits, hits
    assert not allowed, allowed


ALLOWED_IMPORTS = {"bisect", "typing", "numpy", "pandas", "scipy", "statsmodels", "sklearn", "xgboost", "harness",
                   "math", "statistics", "datetime", "collections", "itertools", "functools", "dataclasses"}
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "__import__", "input", "breakpoint", "globals", "vars"}
FORBIDDEN_ATTRS = {"read_csv", "read_parquet", "read_json", "read_pickle", "to_csv", "to_parquet", "to_pickle", "to_json",
                   "getenv", "environ", "system", "popen", "_store", "now", "today", "utcnow"}


@pytest.mark.parametrize("version", VERSIONS)
def test_version_code_stays_inside_the_sandbox_rules(version: str) -> None:
    """A cheap local stand-in for eval/rsi/lint.py: imports limited to stdlib maths + the numeric stack + harness.api;
    no file / process / network / environment access."""
    import ast

    src = (VERSIONS_DIR / version / "pipeline.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            mods = [node.module or ""]
        else:
            continue
        for m in mods:
            assert m.split(".")[0] in ALLOWED_IMPORTS, (version, m)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            assert node.id not in FORBIDDEN_NAMES, (version, node.id, node.lineno)
        if isinstance(node, ast.Attribute):
            assert node.attr not in FORBIDDEN_ATTRS, (version, node.attr, node.lineno)


@pytest.mark.parametrize("version", VERSIONS)
def test_judge_lint_passes(version: str) -> None:
    """The judge's own lint (eval/rsi/lint.py: imports, sandbox, cross-sample state, rule (i) sources, year
    literals) accepts the version."""
    py = _judge_python()
    if py is None:
        pytest.skip(f"judge repo not available at {JUDGE}")
    r = subprocess.run([py, "-m", "eval.rsi", "lint", "--player", str(REPO), "--version", version], capture_output=True,
                       text=True, cwd=str(JUDGE), env={**os.environ, "PYTHONPATH": str(JUDGE)}, timeout=300)
    first = r.stdout.strip().splitlines()[0] if r.stdout.strip() else r.stderr[-2000:]
    # H1.1 (JUDGE-RSI-006 R19): the line names the lint role, "lint v001 (candidate): OK"; H1 judges print "lint v001: OK"
    assert re.match(rf"lint {re.escape(version)}( \((candidate|opponent)\))?: OK", first), r.stdout + r.stderr
