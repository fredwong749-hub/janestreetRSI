"""f4_scaffold: a conforming F4 (ML) candidate package with toy economics (INFRA-D-000002, framework item V8).

Plumbing only (family INFRA-D, scored: false). It exercises every judge probe of the F4 contract
(harness-eval docs/f4_candidate_contract.md: static obligations, determinism, PIT fit folds, re-seed, frozen model) so a
real F4 pre-registration later only has to swap the model, features and rule. Nothing here tries to be profitable.
See docs/infra/f4_scaffold.md.

Exports (contract §1):
* ``MODEL_SPEC``   kind / library / hyperparams / target / seed / default_train (== prereg ``model_spec``)
* ``FEATURES``     registry ids (features/registry.yaml), the model's input columns in order
* ``FIT(train, *, seed) -> F4Model``      xgboost fit on samples from ``train`` only (samples.py, one Store.as_of per input)
* ``MODEL_BYTES(model) -> bytes``         canonical sorted-key JSON of the booster (model.py)
* ``STRATEGY(params=None, *, size_mult=1.0, train=None, seed=None)`` -> engine strategy with ``model_sha256``
* ``CANDIDATE`` / ``GRID``                {"seed": 11} and its re-seed {"seed": 12}: len(GRID) == n_configs_fitted == 2
* ``FROZEN_MODEL`` (frozen_model.py)      == MODEL_BYTES(FIT(MODEL_SPEC["default_train"], seed=11)), trained before 2024

Rule (fixed, no parameters; ES.c.0, RTH bars only):
* at the first bar of a session from 15:30 New York: features from ``ctx.as_of`` (each registered pure function on the
  rows inside its registered lookback), model margin > 0 -> next session long, else next session short;
* next session, at the first bar from 09:35: take that position (1 lot x size_mult, whole contracts, minimum 1); no
  entry on NYSE early-close days (the session ends before 15:45);
* from 15:45 New York: flat (flat at session end).
"""
from __future__ import annotations

import hashlib
from functools import lru_cache
from collections.abc import Sequence
from typing import Any

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from src.backtest.strategy_api import BUY, SELL, Context, Order
from src.strategies.f4_scaffold import samples
from src.strategies.f4_scaffold.frozen_model import FROZEN_MODEL
from src.strategies.f4_scaffold.model import F4Model, canonical_json_bytes

XGBOOST_VERSION = "3.4.1"

MODEL_SPEC: dict[str, Any] = {
    "kind": "gbm",
    "library": f"xgboost=={XGBOOST_VERSION}",
    "hyperparams": {
        "objective": "binary:logistic",
        "num_boost_round": 20,
        "max_depth": 2,
        "eta": 0.1,
        "subsample": 0.8,          # row subsampling: the seed changes the model (re-seed probe)
        "min_child_weight": 1.0,
        "lambda": 1.0,
        "base_score": 0.5,
        "tree_method": "hist",
        "nthread": 1,              # single thread: no thread-order nondeterminism
    },
    "target": "next_day_sign_es",
    "seed": 11,
    "default_train": [["2018-01-02", "2023-12-29"]],   # FROZEN_MODEL's fit range; ends before the scored window (2024)
}

FEATURES: list[str] = ["rv_rth_30m", "vix_term_state"]

SEEDS: list[int] = [11, 12]
CANDIDATE: dict[str, Any] = {"seed": 11}
# Every fitted configuration (1 hyperparameter set x 1 feature set x 2 seeds). len(GRID) == prereg n_configs_fitted.
GRID: list[dict[str, Any]] = [CANDIDATE, {"seed": 12}]

TRADE = samples.TRADE
NY = samples.NY
DECIDE_MIN = 15 * 60 + 30
ENTRY_MIN = 9 * 60 + 35
FLAT_MIN = 15 * 60 + 45
MIN_SAMPLES = 20


def _xgb_params(seed: int) -> tuple[dict[str, Any], int]:
    hp = dict(MODEL_SPEC["hyperparams"])
    rounds = int(hp.pop("num_boost_round"))
    return {**hp, "seed": int(seed), "verbosity": 0}, rounds


def FIT(train: Sequence[Sequence[object]], *, seed: int) -> F4Model:
    """Fit the model on ``train`` = [(start_date, end_date), ...] only. Deterministic: same ranges, seed and store
    contents -> same MODEL_BYTES. Data: samples.build (Store.as_of at last end + 1 day, registered features)."""
    import xgboost as xgb

    if xgb.__version__ != XGBOOST_VERSION:
        raise RuntimeError(f"MODEL_SPEC pins xgboost=={XGBOOST_VERSION}, installed {xgb.__version__}: the model bytes "
                           "would not be reproducible (a library change is a new trial)")
    X, y, dates = samples.build(train, FEATURES)
    if len(y) < MIN_SAMPLES:
        raise ValueError(f"train {list(train)!r} yields {len(y)} samples (< {MIN_SAMPLES})")
    params, rounds = _xgb_params(seed)
    dm = xgb.DMatrix(X, label=y, missing=np.nan, feature_names=list(FEATURES))
    bst = xgb.train(params, dm, num_boost_round=rounds)
    return F4Model.from_bytes(canonical_json_bytes(bst.save_raw("json")))


def MODEL_BYTES(model: F4Model) -> bytes:
    """Deterministic serialization: the canonical JSON the model was built from."""
    return model.raw


def scaled_qty(size_mult: float) -> int:
    if not size_mult > 0:
        raise ValueError("size_mult must be > 0")
    return max(1, int(round(float(size_mult))))


@lru_cache(maxsize=1)
def _early_closes() -> frozenset:
    return frozenset(d.date() for d in xcals.get_calendar("XNYS").early_closes)


class F4Scaffold:
    name = "f4_scaffold"

    def __init__(self, model: F4Model, *, size_mult: float = 1.0, seed: int = 11) -> None:
        self.model = model
        self.model_sha256 = hashlib.sha256(MODEL_BYTES(model)).hexdigest()
        self.seed = int(seed)
        self.qty = scaled_qty(size_mult)
        self.lookbacks = {n: samples.lookback(n) for n in FEATURES}
        self.functions = {n: samples.feature_function(n) for n in FEATURES}
        self.early = _early_closes()
        self.day = None          # New York date of the session being processed
        self.next_dir = 0        # direction decided today for the next session
        self.today_dir = 0       # direction to hold in today's session
        self.entered = False
        self.decided = False
        self.target = 0          # position asked for (orders in flight are invisible through ctx.position)

    def features(self, ctx: Context) -> list[float]:
        T = ctx.now
        out = []
        for n in FEATURES:
            _, insts, table, fields = samples.FEATURE_INPUTS[n]
            ev = ctx.as_of(insts if len(insts) > 1 else insts[0], fields, table=table, lookback=self.lookbacks[n])
            out.append(float(self.functions[n](ev, T)))
        return out

    def _move_to(self, ctx: Context, want: int) -> None:
        delta = want - self.target
        if delta:
            ctx.submit(Order(TRADE, BUY if delta > 0 else SELL, abs(delta)))
            self.target = want

    def on_bar(self, ctx: Context) -> None:
        local = ctx.now.tz_convert(NY)
        m = local.hour * 60 + local.minute
        day = local.date()
        if day != self.day:                       # new session: yesterday's decision becomes today's direction
            self.day, self.today_dir, self.next_dir = day, self.next_dir, 0
            self.entered = self.decided = False
        if m >= FLAT_MIN:
            self._move_to(ctx, 0)
            return
        if not self.entered and m >= ENTRY_MIN:
            self.entered = True
            if self.today_dir and day not in self.early:
                self._move_to(ctx, self.today_dir * self.qty)
        if not self.decided and m >= DECIDE_MIN:
            self.decided = True
            self.next_dir = 1 if self.model.margin(self.features(ctx)) > 0 else -1


def STRATEGY(params: dict[str, Any] | None = None, *, size_mult: float = 1.0,
             train: Sequence[Sequence[object]] | None = None, seed: int | None = None) -> F4Scaffold:
    """Fresh engine strategy.

    params=None -> CANDIDATE; params=g (g in GRID) -> that seed. ``seed`` (keyword) overrides the params' seed.
    train given -> trades FIT(train, seed). train None -> FROZEN_MODEL when the seed is MODEL_SPEC's, else
    FIT(MODEL_SPEC.default_train, seed) (a fit that ends before the scored window).
    """
    p = dict(CANDIDATE) if params is None else dict(params)
    unknown = sorted(set(p) - {"seed"})
    if unknown:
        raise ValueError(f"unknown parameter(s) {unknown}; known: ['seed']")
    s = int(seed if seed is not None else p.get("seed", MODEL_SPEC["seed"]))
    if train is not None:
        model = FIT(train, seed=s)
    elif s == MODEL_SPEC["seed"]:
        model = F4Model.from_bytes(FROZEN_MODEL)
    else:
        model = FIT(MODEL_SPEC["default_train"], seed=s)
    return F4Scaffold(model, size_mult=size_mult, seed=s)


def default_train_end() -> pd.Timestamp:
    return pd.Timestamp(MODEL_SPEC["default_train"][-1][1])
