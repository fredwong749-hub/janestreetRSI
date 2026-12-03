"""VX futures vs SPX-option-implied forward variance (INFRA-A-000020; the T1 signal of
research/2026-11-21-refocus/trials/T1-vx-vs-options-forward-rv.md §Signal steps 1-3, registered under H2's
transitional rule as a point-in-time feature the strategy reads through ctx; the z-score is the strategy's own).

Two registered features, ``vx_fwdvar_dev_front`` and ``vx_fwdvar_dev_second`` (owner f5-relative-value, v1):

    dev_n(T) = settle_n(D) - 100 * sqrt(FwdVar_n(D))        [annualised VIX points]

Pure functions ``f(events, T)``; ``events`` is what ``src/features/runtime.py`` (``fwdvar_events``) fetched through
``Store.as_of(T, ...)``: the Cboe ``futures_daily`` rows of the first monthly ``VX.F.<expiry>`` contracts (``settle``),
the ``options_eod`` SPX / SPXW rows of the contracts that can bracket the two horizons (``bid, ask, strike, cp_flag``)
and the two Treasury bill rates (``rate_pct``). Every row filter restates visibility (event_time <= T and
available_ts <= T) and the registry lookback, so offline == online bit for bit and a frame handed in directly behaves
like a Store read.

Definition (fixed by the coordinator in the INFRA-A-000020 brief; the rulings this module had to add are marked
"ruling" and recorded in docs/infra/features.md):

1. D_opt = the latest ``options_eod`` quote date visible at T within 10 days (a row of quote date D is usable iff
   available_ts = D + 1 day 00:00:01 UTC <= T, ASSUMED, manifest sources.optionsdx.options_eod); D_vx = the latest
   Cboe ``futures_daily`` VX.F row date visible at T within 10 days (usable iff available_ts = next calendar day 08:00
   America/Chicago <= T, ASSUMED, cboe.vx_contracts). The feature is defined only when D_opt == D_vx =: D, else NaN.
   (The spec's "computed at the D 20:00:01 ET availability of the D chain" would need settle(D), which is not visible
   until D+1 08:00 CT: a look-ahead. At T1's Monday 09:31 ET decision both are Friday's rows.)
2. Contract designation on D: front = the monthly VX expiry T_n > D with the smallest T_n having >= 7 NYSE sessions
   in (D, T_n] (T1 spec §Universe / §Rules; sessions from ``src.etl.sessions``, expiries from
   ``sessions.vx_expiry``, no data), else the next monthly; ``_second`` = the monthly after the front.
   settle_n(D) = that contract's Cboe ``settle`` on D; null or 0 (vendor missing) -> NaN, never the close (settle is
   null before 2013-05-20).
3. Chain on D: SPX (AM monthly) and SPXW root rows of quote date D; mid = (bid + ask) / 2 where bid > 0 and ask >= bid;
   a duplicated (contract, D) prefers source optionsdx.options_eod, then the lowest source_seq; the expiry comes from
   the id. Discounting: r = the Treasury bill rate (``rates_daily``, treasury.bill_rates, a row of date d usable iff
   d 18:00 America/New_York <= T, ASSUMED) of the latest date <= D visible at T and within 10 days of D:
   ``RATES.USD.BILL.4W.BDR`` for tau <= 45 days, else ``RATES.USD.BILL.13W.BDR`` (ruling: the brief names the FRED ids
   RATES.USD.TBILL.4W / 3M with the treasury.bill_rates availability sentence; the Treasury ids are the ones that
   sentence describes, and D's own rate is visible (D 18:00 ET) before D's VX row (D+1 08:00 CT), so r is D's rate).
   Bank discount -> continuous: P = 1 - d/100 * n/360, r = -ln(P) * 365/n, n = 28 (4W) or 91 (13W). r enters exactly
   as in the Cboe VIX formula, F = K* + e^{r tau}(C - P) and Q(K) e^{r tau}: the mids are scaled by e^{r tau} and
   ``src.features.implied.model_free_variance`` (the one Cboe implementation: forward from put-call parity at
   min |C - P|, K0 = largest strike <= F, OTM walk stopped after two consecutive zero bids) is reused unchanged.
4. Per expiry E with >= 1 NYSE session in (D, E]: sigma^2(E) = model_free_variance on E's quotes; tau(E) in years of
   365 days from D 16:00 ET (the vendor snapshot) to the settlement instant: SPXW PM 16:00 ET on E, SPX AM 09:30 ET
   on E (ruling: the root decides the clock; the vendor settlement_time column is not read); w(E) = sigma^2 tau.
   An SPX AM and an SPXW PM expiry on the same date are two nodes. A node whose strip is not computable (fewer than
   2 OTM puts or 2 OTM calls after the zero-bid walk, i.e. fewer than 4 OTM quotes; no forward; sigma^2 <= 0; no
   rate) is dropped from the chain (ruling).
5. FwdVar_n = [w(tau_2) - w(tau_1)] / (tau_2 - tau_1), tau_1 = T_n 09:30 ET (the VX final settlement instant),
   tau_2 = (T_n + 30 calendar days) 09:30 ET (the Cboe VX rule: the SPX AM monthly expiration of the following month,
   so the second bracket is normally the exact node); each w(tau_i) is exact when a node sits at tau_i, else linear in
   total variance between the nearest nodes E_a < tau_i < E_b, both within 10 calendar days of tau_i (T1 spec §Signal
   2); NaN when a bracket is missing or FwdVar <= 0.
6. Deterministic, no file, no Store call; the per-(frame, T) parse is cached by the frame's identity (a weak reference
   checks it is the same live object, never a file).

Constants: 7 sessions, 10-day bracket and the 30-day window are the T1 spec's and the Cboe VX rule's (cited inline).
"""

from __future__ import annotations

import datetime as dt
import weakref
from functools import lru_cache

import numpy as np
import pandas as pd

from src.etl import sessions
from src.features.implied import PREFERRED_SOURCE, model_free_variance

NY = "America/New_York"
OPT_PREFIX = "SPXO."
AM_ROOT, PM_ROOT = "SPX", "SPXW"              # root -> settlement clock (store: SPX = the AM monthly, else SPXW)
VX_PREFIX = "VX.F."
CBOE_SOURCE_PREFIX = "cboe"                    # the Cboe per-contract file (cboe.vx_contracts), not the Databento feeds
RATE_SHORT, RATE_LONG = "RATES.USD.BILL.4W.BDR", "RATES.USD.BILL.13W.BDR"
RATE_DAYS = {RATE_SHORT: 28, RATE_LONG: 91}   # bank-discount day count of the 4-week and 13-week bills
SHORT_RATE_MAX_DAYS = 45.0                     # brief: 4W bill for tau <= 45 d, else 3M
MIN_FRONT_SESSIONS = 7                         # T1 spec §Universe: "front two contracts with >= 7 sessions to expiry"
FWD_DAYS = 30                                  # Cboe VX rule: the future settles to the 30-day forward VIX
BRACKET_DAYS = 10                              # T1 spec §Signal 2: "<= 10 calendar days of interpolation each"
SNAP_MIN = 16 * 60                             # the vendor's 16:00 ET snapshot (docs/infra/store.md INFRA-A-000014)
AM_MIN, PM_MIN = 9 * 60 + 30, 16 * 60          # SPX AM settlement 09:30 ET; SPXW PM settlement 16:00 ET
DAY = 86_400
YEAR = 365 * DAY                               # Cboe VIX: minutes / minutes in a 365-day year
LB_CHAIN = pd.Timedelta(days=10)               # D_opt and D_vx within 10 days of T (as mfiv_h)
LB_RATE = pd.Timedelta(days=10)                # rate row dated within 10 days before D
LOOKBACK = pd.Timedelta(days=20)               # = registry lookback_seconds; rows at or before T - LOOKBACK are ignored
N_VX_CONTRACTS = 4                             # the expiring contract, front, second and one spare (metadata)
KEEP_COLUMNS = ("instrument_id", "event_time", "available_ts", "source", "source_seq", "bid", "ask", "strike",
                "cp_flag", "settle", "rate_pct")
NAN = float("nan")


# ------------------------------------------------------------------------------------------------ calendars (no data)
@lru_cache(maxsize=1)
def _nyse_sessions() -> np.ndarray:
    # the rule calendar spans src.etl.sessions._CAL_START.._CAL_END (2005..2026)
    return np.array(sessions.trading_days("SPX", dt.date(2005, 1, 3), dt.date(2026, 12, 31)), dtype="datetime64[D]")


@lru_cache(maxsize=1)
def _vx_expiries() -> np.ndarray:
    out = [sessions.vx_expiry(y, m) for y in range(2005, 2027) for m in range(1, 13) if (y, m) != (2026, 12)]
    return np.array(sorted(out), dtype="datetime64[D]")


def sessions_in(a: np.datetime64, b: np.datetime64) -> int:
    """NYSE sessions in (a, b]."""
    s = _nyse_sessions()
    return int(np.searchsorted(s, b, side="right") - np.searchsorted(s, a, side="right"))


def next_session_after(d: np.datetime64) -> np.datetime64:
    s = _nyse_sessions()
    return s[int(np.searchsorted(s, d, side="right"))]


def designate(D: np.datetime64) -> tuple[np.datetime64, np.datetime64]:
    """(front, second): the first monthly VX expiry > D with >= MIN_FRONT_SESSIONS NYSE sessions in (D, T_n], else
    the next, and the monthly after it (T1 spec: 'the second month if the front has < 7 sessions, else the front')."""
    vx = _vx_expiries()
    i = int(np.searchsorted(vx, D, side="right"))
    while i + 1 < len(vx) and sessions_in(D, vx[i]) < MIN_FRONT_SESSIONS:
        i += 1
    if i + 1 >= len(vx):
        raise ValueError(f"{D} is beyond the VX expiry calendar")
    return vx[i], vx[i + 1]


def vx_contracts_for(T: pd.Timestamp) -> list[str]:
    """``VX.F.<expiry>`` ids any value at T can use (metadata only): the first N_VX_CONTRACTS monthly expiries on or
    after T's UTC date - LB_CHAIN."""
    lo = np.datetime64(T.tz_convert("UTC").date(), "D") - np.timedelta64(LB_CHAIN.days, "D")
    vx = _vx_expiries()
    i = int(np.searchsorted(vx, lo, side="left"))
    return [f"{VX_PREFIX}{x}" for x in vx[i:i + N_VX_CONTRACTS]]


def expiry_windows(D: np.datetime64, which: int) -> list[tuple[dt.date, dt.date]]:
    """The option expiry date windows that can bracket tau_1 = T_n and tau_2 = T_n + FWD_DAYS for contract ``which``
    (0 front, 1 second) designated on D: [T_n - 10, T_n + 10] and [T_n + 20, T_n + 40] (metadata: every node the
    10-day bracket rule can use lies inside; the runtime fetches only these expiry months)."""
    tn = designate(D)[which]
    b = np.timedelta64(BRACKET_DAYS, "D")
    f = np.timedelta64(FWD_DAYS, "D")
    return [((tn - b).astype(dt.date), (tn + b).astype(dt.date)), ((tn + f - b).astype(dt.date), (tn + f + b).astype(dt.date))]


@lru_cache(maxsize=32768)
def wall_sec(day: str, minute: int) -> int:
    """UTC epoch seconds of ``day`` (ISO date) at ``minute`` minutes after midnight, New York wall clock."""
    return int(pd.Timestamp(f"{day} {minute // 60:02d}:{minute % 60:02d}").tz_localize(NY).value // 1_000_000_000)


def bill_cc(rate_pct: float, days: int) -> float:
    """Bank-discount bill rate (percent) -> continuously compounded annual rate (365-day year)."""
    p = 1.0 - rate_pct / 100.0 * days / 360.0
    return float(-np.log(p) * 365.0 / days) if p > 0 else NAN


# ------------------------------------------------------------------------------------------------ parsing
def _us(col: pd.Series) -> np.ndarray:
    return pd.to_datetime(col, utc=True).astype("datetime64[us, UTC]").astype("int64").to_numpy()


def _str_mask(col: pd.Series, prefix: str) -> np.ndarray:
    return col.str.startswith(prefix).to_numpy(dtype=bool, na_value=False)


def latest_date(ev_us: np.ndarray) -> np.datetime64 | None:
    return None if len(ev_us) == 0 else np.datetime64(int(ev_us.max() // (DAY * 1_000_000)), "D")


class Chain:
    """The deduplicated quotes of one chain date D with lazily computed total-variance nodes."""

    def __init__(self, q: pd.DataFrame, D: np.datetime64, rates: dict[str, float]) -> None:
        self.D = D
        self.snap = wall_sec(str(D), SNAP_MIN)
        self.rates = rates
        self._w: dict[int, float] = {}
        if q.empty:
            self.inst = np.empty(0, np.int64)
            self.keys: list[tuple[str, str]] = []
            self.groups: dict[tuple[str, str], pd.DataFrame] = {}
            return
        nxt = next_session_after(D)
        keys, inst, groups = [], [], {}
        for (E, root), g in q.groupby(["E", "root"], sort=True):
            if np.datetime64(E, "D") < nxt:            # no NYSE session in (D, E]
                continue
            keys.append((E, root))
            inst.append(wall_sec(E, AM_MIN if root == AM_ROOT else PM_MIN))
            groups[(E, root)] = g
        order = np.argsort(inst, kind="stable")
        self.keys = [keys[i] for i in order]
        self.inst = np.asarray(inst, dtype=np.int64)[order]
        self.groups = groups

    def rate(self, tau_sec: int) -> float:
        rid = RATE_SHORT if tau_sec / DAY <= SHORT_RATE_MAX_DAYS else RATE_LONG
        r = self.rates.get(rid, NAN)
        return bill_cc(r, RATE_DAYS[rid]) if np.isfinite(r) else NAN

    def node(self, i: int) -> dict[str, float]:
        """tau (years), r, sigma^2 and w = sigma^2 tau of node i (NaN where the strip is not computable)."""
        tau_sec = int(self.inst[i] - self.snap)
        tau = tau_sec / YEAR
        r = self.rate(tau_sec)
        out = {"tau": tau, "r": r, "sigma2": NAN, "w": NAN}
        if tau_sec <= 0 or not np.isfinite(r):
            return out
        g = self.groups[self.keys[i]]
        q = pd.DataFrame({"K": g["K"].to_numpy(), "cp": g["cp"].to_numpy(), "bid": g["bid"].to_numpy(),
                          "mid": g["mid"].to_numpy() * np.exp(r * tau)})
        s2 = model_free_variance(q, tau)
        if np.isfinite(s2) and s2 > 0:
            out["sigma2"], out["w"] = s2, s2 * tau
        return out

    def w(self, i: int) -> float:
        got = self._w.get(i)
        if got is None:
            got = self._w[i] = self.node(i)["w"]
        return got

    def interp(self, target: int) -> dict[str, float]:
        """w at the instant ``target`` (epoch s): the node's own w when a valid node sits there, else linear in total
        variance between the nearest valid nodes below and above, both within BRACKET_DAYS; NaN otherwise."""
        out = {"w": NAN, "lo": NAN, "hi": NAN, "exact": 0.0}
        if target <= self.snap:
            return {**out, "w": 0.0, "exact": 1.0}      # the snapshot itself carries no variance
        if len(self.inst) == 0:
            return out
        lim = BRACKET_DAYS * DAY
        j = int(np.searchsorted(self.inst, target, side="right"))     # nodes [0, j) are <= target
        k = j - 1
        if k >= 0 and self.inst[k] == target:
            w = self.w(k)
            if np.isfinite(w):
                return {**out, "w": w, "lo": float(self.inst[k]), "hi": float(self.inst[k]), "exact": 1.0}
            k -= 1
        a = None
        while k >= 0 and target - self.inst[k] <= lim:
            if np.isfinite(self.w(k)):
                a = k
                break
            k -= 1
        b = None
        while j < len(self.inst) and self.inst[j] - target <= lim:
            if np.isfinite(self.w(j)):
                b = j
                break
            j += 1
        if a is None or b is None:
            return out
        ta, tb = int(self.inst[a]), int(self.inst[b])
        w = self.w(a) + (self.w(b) - self.w(a)) * (target - ta) / (tb - ta)
        return {**out, "w": float(w), "lo": float(ta), "hi": float(tb)}

    def forward_variance(self, t1: int, t2: int) -> dict[str, float]:
        """[w(t2) - w(t1)] / (t2 - t1) annualised; NaN when a bracket is missing or the result is <= 0."""
        w1, w2 = self.interp(t1), self.interp(t2)
        out = {"fwdvar": NAN, "w1": w1["w"], "w2": w2["w"], "lo1": w1["lo"], "hi1": w1["hi"], "lo2": w2["lo"],
               "hi2": w2["hi"], "exact1": w1["exact"], "exact2": w2["exact"]}
        if t2 <= t1 or not (np.isfinite(w1["w"]) and np.isfinite(w2["w"])):
            return out
        fv = (w2["w"] - w1["w"]) / ((t2 - t1) / YEAR)
        if fv > 0:
            out["fwdvar"] = float(fv)
        return out


class State:
    """One pass over ``events`` at T: D_opt, D_vx, the settles on D_vx, the chain of D_opt, the rates up to D."""

    def __init__(self, events: pd.DataFrame, T: pd.Timestamp) -> None:
        self.T = T
        self.D_opt: np.datetime64 | None = None
        self.D_vx: np.datetime64 | None = None
        self.settles: dict[np.datetime64, float] = {}
        self.chain: Chain | None = None
        self.rates: dict[str, float] = {}
        if events.empty:
            return
        ev = _us(events["event_time"])
        t = np.int64(T.value // 1000)
        vis = (ev <= t) & (ev > t - np.int64(LOOKBACK.value // 1000))
        if "available_ts" in events:
            vis &= _us(events["available_ts"]) <= t
        if not vis.any():
            return
        iid = events["instrument_id"]
        chain_lo = t - np.int64(LB_CHAIN.value // 1000)
        # --- Cboe VX rows -> D_vx and the settles on D_vx
        if "settle" in events:
            vm = vis & (ev > chain_lo) & _str_mask(iid, VX_PREFIX) & _str_mask(events["source"], CBOE_SOURCE_PREFIX)
            if vm.any():
                self.D_vx = latest_date(ev[vm])
                on = vm & (ev == ev[vm].max())
                sub = events.loc[on, ["instrument_id", "source_seq", "settle"]].sort_values("source_seq", kind="stable")
                for inst, s in zip(sub["instrument_id"].astype(str), sub["settle"].to_numpy(dtype=float, na_value=np.nan)):
                    key = np.datetime64(inst[len(VX_PREFIX):], "D")
                    if key not in self.settles:
                        self.settles[key] = float(s) if np.isfinite(s) and s > 0 else NAN
        # --- option rows -> D_opt and the deduplicated chain of D_opt
        if "bid" in events:
            om = vis & (ev > chain_lo) & _str_mask(iid, OPT_PREFIX)
            if om.any():
                self.D_opt = latest_date(ev[om])
                on = om & (ev == ev[om].max())
                e = events.loc[on]
                ids = e["instrument_id"].astype(str)
                parts = ids.str.split(".", expand=True)
                q = pd.DataFrame({"iid": ids.to_numpy(), "root": parts[1].to_numpy(), "E": parts[2].to_numpy(),
                                  "rank": (e["source"].astype(str).to_numpy() != PREFERRED_SOURCE).astype(int),
                                  "seq": e["source_seq"].to_numpy(np.int64),
                                  "K": e["strike"].to_numpy(dtype=float, na_value=np.nan),
                                  "cp": e["cp_flag"].astype(str).to_numpy(),
                                  "bid": e["bid"].to_numpy(dtype=float, na_value=np.nan),
                                  "ask": e["ask"].to_numpy(dtype=float, na_value=np.nan)})
                q = q[q["root"].isin((AM_ROOT, PM_ROOT))]
                q = q.sort_values(["iid", "rank", "seq"], kind="stable").drop_duplicates("iid", keep="first")
                q["mid"] = np.where((q["bid"] > 0) & (q["ask"] >= q["bid"]), 0.5 * (q["bid"] + q["ask"]), np.nan)
                D = self.D_opt
                # --- rates: the latest row per bill dated <= D and within LB_RATE of D (visible at T)
                if "rate_pct" in events:
                    d_us = np.int64(D.astype("datetime64[us]").astype("int64")) + np.int64(DAY * 1_000_000) - 1
                    rm = vis & (ev <= d_us) & (ev > d_us - np.int64(LB_RATE.value // 1000))
                    rv = events["rate_pct"].to_numpy(dtype=float, na_value=np.nan)
                    for rid in (RATE_SHORT, RATE_LONG):
                        m = rm & ~np.isnan(rv) & (iid == rid).to_numpy(dtype=bool, na_value=False)
                        if m.any():
                            self.rates[rid] = float(rv[m][np.argmax(ev[m])])
                self.chain = Chain(q[["iid", "root", "E", "K", "cp", "bid", "mid"]].reset_index(drop=True), D, self.rates)


_STATE_CACHE: dict[tuple[int, int], tuple[weakref.ref, State]] = {}
_STATE_CACHE_MAX = 8


def state(events: pd.DataFrame, T: pd.Timestamp) -> State:
    """The parsed state of (events, T), cached while ``events`` is the same live frame (weak reference), never a file."""
    key = (id(events), int(T.value))
    got = _STATE_CACHE.get(key)
    if got is not None and got[0]() is events:
        return got[1]
    st = State(events, T)
    try:
        ref = weakref.ref(events)
    except TypeError:   # pragma: no cover - a frame always supports weak references
        return st
    if len(_STATE_CACHE) >= _STATE_CACHE_MAX:
        _STATE_CACHE.pop(next(iter(_STATE_CACHE)))
    _STATE_CACHE[key] = (ref, st)
    return st


# ------------------------------------------------------------------------------------------------ the features
def details(events: pd.DataFrame, T: pd.Timestamp, which: int) -> dict[str, object]:
    """Every component of dev for contract ``which`` (0 front, 1 second): the same code path as the features."""
    st = state(events, T)
    out: dict[str, object] = {"D_opt": None if st.D_opt is None else str(st.D_opt),
                              "D_vx": None if st.D_vx is None else str(st.D_vx), "T_n": None, "settle": NAN,
                              "fwdvar": NAN, "dev": NAN, "r_short": st.rates.get(RATE_SHORT, NAN),
                              "r_long": st.rates.get(RATE_LONG, NAN)}
    if st.D_opt is None or st.D_vx is None or st.D_opt != st.D_vx or st.chain is None:
        return out
    D = st.D_opt
    tn = designate(D)[which]
    out["T_n"] = str(tn)
    out["settle"] = st.settles.get(tn, NAN)
    t1 = wall_sec(str(tn), AM_MIN)                                         # VX final settlement: SOQ at 09:30 ET
    t2 = wall_sec(str(tn + np.timedelta64(FWD_DAYS, "D")), AM_MIN)         # the following SPX AM monthly expiration
    fv = st.chain.forward_variance(t1, t2)
    out.update(fv)
    if np.isfinite(out["settle"]) and np.isfinite(fv["fwdvar"]):           # type: ignore[arg-type]
        out["dev"] = float(out["settle"] - 100.0 * np.sqrt(fv["fwdvar"]))  # type: ignore[operator]
    return out


def vx_fwdvar_dev_front(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """settle(front, D) - 100 sqrt(FwdVar over [T_front, T_front + 30 d]) (module docstring); NaN if undefined."""
    return float(details(events, T, 0)["dev"])  # type: ignore[arg-type]


def vx_fwdvar_dev_second(events: pd.DataFrame, T: pd.Timestamp) -> float:
    """The same for the monthly contract after the front; NaN if undefined."""
    return float(details(events, T, 1)["dev"])  # type: ignore[arg-type]


def strip_forward_variance(events: pd.DataFrame, T: pd.Timestamp, D: pd.Timestamp, days: int) -> float:
    """Reconciliation helper (steps 3-5 only): the forward variance over [D 16:00 ET, + ``days``] from the chain of
    D when D is the latest visible option date at T; the snapshot carries w = 0. NaN if undefined."""
    st = state(events, T)
    if st.chain is None or st.D_opt != np.datetime64(D.date(), "D"):
        return NAN
    return float(st.chain.forward_variance(st.chain.snap, st.chain.snap + days * DAY)["fwdvar"])
