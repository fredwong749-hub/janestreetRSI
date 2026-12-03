"""D12 decomposition of line L2 (rubric_d_player_interface.md section 4; F3-000015 R9 pattern): a VX futures leg is a
vol leg, so ``delta_one`` is not allowed; the identity ``implied_paid - realized_harvested - hedge_cost - spread_fees =
net`` is provided from the judge-written run files and the VIX closes. Per line, so the book's attribution can sum it.

* ``spread_fees``        = sum over every fill of half_spread + impact + fees (the judge's own cost total).
* ``hedge_cost``         = minus the gross P&L of the hedge sub-book = the ES.c.0 position: the fills tagged ``L2.hedge``
                           plus the engine's own roll legs of that position (``order_id`` 0, tag ``roll``; INFRA-B-000012,
                           no flatten rule), delta-one identity with the final mark (ruling 4).
* ``realized_harvested`` = minus sum over held VX days of position(prev settle) x VX_PV x dVIX: what a short pays when
                           the VIX rises (a long VX leg harvests it).
* ``implied_paid``       = gross VX leg P&L + realized_harvested (the basis convergence plus the fill-day legs).
Signs: VX gross = implied_paid - realized_harvested by construction; VX gross + ES gross - costs = net.
Runs after the engine on a result directory only (never inside a decision).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest.event_driven import _default_store
from src.strategies.l2_vx_second_fwdvar.strategy import ES, ES_PV, HEDGE_TAG, VX_PREFIX, VX_PV

NY = "America/New_York"
VIX = "VIX"
VIX_TABLE = "index_daily"
ROLL_TAG = "roll"


def _pv(inst: str) -> float:
    return VX_PV if inst.startswith(VX_PREFIX) else ES_PV


def _leg_gross(f: pd.DataFrame, last: pd.DataFrame, insts: set[str]) -> float:
    """Delta-one identity of a sub-book: -sum side*qty*price*pv - fees - cost_as_cash + final position x mark x pv of
    ``insts``, plus the fill costs back (gross)."""
    if not len(f) and not insts:
        return 0.0
    sign = np.where(f["side"].astype(str).str.lower().isin(["buy", "b", "1"]), 1.0, -1.0)
    pvs = f["instrument"].astype(str).map(_pv).to_numpy()
    cash = float(-(sign * f["qty"].astype(float) * f["price"].astype(float) * pvs).sum())
    fees = float(f["fees"].astype(float).sum())
    cac = float(f["cost_as_cash"].astype(float).sum()) if "cost_as_cash" in f.columns else 0.0
    l = last[last["instrument"].astype(str).isin(insts)]
    mtm = float((l["position"].astype(float) * l["mark"].astype(float) * l["instrument"].astype(str).map(_pv)).sum())
    costs = float((f["half_spread"].astype(float) + f["impact"].astype(float) + f["fees"].astype(float)).sum())
    return cash - fees - cac + mtm + costs


def attribute(result_dir: str) -> dict[str, float]:
    d = Path(result_dir)
    fills, positions = (pd.read_parquet(d / f"{n}.parquet") for n in ("fills", "positions"))  # judge:allow D12 attribution reads the judge-written run files of a finished run
    if not len(fills):
        return {"implied_paid": 0.0, "realized_harvested": 0.0, "hedge_cost": 0.0, "spread_fees": 0.0}
    tag = fills["tag"].astype(str) if "tag" in fills.columns else pd.Series("", index=fills.index)
    inst = fills["instrument"].astype(str)
    is_h = ((tag == HEDGE_TAG) | ((inst == ES) & (tag == ROLL_TAG))).to_numpy()
    last = positions.sort_values("ts").groupby("instrument").tail(1)
    spread_fees = float((fills["half_spread"].astype(float) + fills["impact"].astype(float) + fills["fees"].astype(float)).sum())
    hedge_gross = _leg_gross(fills[is_h], last, {ES})
    vx_insts = set(inst[~is_h]) - {ES}
    vx_gross = _leg_gross(fills[~is_h], last, vx_insts)
    # realized: position at the previous settlement x dVIX, per VX contract and NY date of the positions rows
    pos = positions.copy()
    pos["date"] = pd.to_datetime(pos["ts"], utc=True).dt.tz_convert(NY).dt.date
    pos = pos[pos["instrument"].astype(str).str.startswith(VX_PREFIX)]
    daily = pos.sort_values("ts").groupby(["instrument", "date"]).tail(1)[["instrument", "date", "position"]]
    t_end = pd.Timestamp(max(pos["ts"].max(), fills["ts"].max())).tz_convert("UTC") + pd.Timedelta(days=2)
    vix = _default_store().as_of(t_end, VIX, ["close"], table=VIX_TABLE)  # judge:allow VIX closes through Store.as_of for the realized leg of a finished run
    vix = vix[vix["close"].notna()]
    vd = pd.to_datetime(vix["event_time"], utc=True).dt.date.to_numpy()
    vc = vix["close"].astype(float).to_numpy()
    dvix = pd.Series(np.diff(vc), index=vd[1:])
    realized = 0.0
    for _, g in daily.groupby("instrument"):
        g = g.sort_values("date")
        prev_pos = g["position"].astype(float).shift(1).fillna(0.0).to_numpy()
        for p, day in zip(prev_pos, g["date"]):
            if p != 0 and day in dvix.index:
                realized += -p * VX_PV * float(dvix.loc[day])
    return {"implied_paid": vx_gross + realized, "realized_harvested": realized,
            "hedge_cost": -hedge_gross, "spread_fees": spread_fees}
