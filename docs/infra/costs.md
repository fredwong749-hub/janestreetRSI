# Cost model and vectorized screener (INFRA-B-000002, Rubric B5 / B6 interface)

Files: `configs/costs.yaml` (versioned, `version: costs-1.4.0` since INFRA-B-000010, see "costs-1.4.0" below; costs-1.3.0 since INFRA-B-000009: the `SPXO` proxy tick floor `half_spread_ticks` rth_open / rth_mid / rth_close 1.0 → 2.0, calibrated on the judge-side cbbo memo (132 purchased SPX cycle days of Databento OPRA cbbo-1m, 2026-11-13): the 1-tick floor + 2 % of premium proxy understated the observed NBBO half spread on 35 % of OTM ≤ 70 DTE contract-samples (47 % on VIX-gated stress days) while over-charging 2.1x in aggregate; a 2-tick floor with the 2 % fraction understates 11 % (stress 28 %) at aggregate 2.16x; the floor is what fixes the cheap wings (premium < ~5.00, where 2 % × premium < 0.10); the judge keeps D2's 3x leg for > 70 DTE wings and stress days; 2 % premium fraction, `quote_half_spread_mult` and ES/VX unchanged; costs-1.2.0 since INFRA-B-000008: `SPXO` gains `quote_half_spread_mult` (1.0 = the observed NBBO half spread, `CostModel.quote_half_spread_mult`) and a `quote_fill` block documenting cbbo quote fills, see engine.md "Options: quote fills"; costs-1.1.0 since INFRA-B-000007: + `SPXO` block for SPX index options; ES/VX unchanged throughout; sha256 exposed as `CostModel.config_hash`), `src/backtest/costs.py`, `src/backtest/vectorized.py`.

## API
```python
from src.backtest.costs import CostModel, ParticipationCapExceeded
m = CostModel.from_yaml("configs/costs.yaml")      # m.version, m.participation_cap (0.10), m.latency_bars (1)
b = m.quote(order, bar, session_phase, adv, sigma=None)   # -> CostBreakdown
m.frictionless()                                   # zero model, version "FRICTIONLESS:..." , is_frictionless=True
m.split_order(qty, adv)                            # child orders within the cap
```
- `order`: mapping/object with `instrument` (`ES`, `ES.c.0`, `VX`, `VX.F.<expiry>`...), `qty` (abs used); optional `price`, `sigma`, `execution_days`.
- `bar`: mapping/Series with `close`; optional `sigma`, timestamp (`ts`/`timestamp`/`event_time`/Series name).
- `sigma` is the DAILY return vol (fraction), required (argument > order > bar). `adv` in contracts.
- `session_phase`: `rth_open|rth_mid|rth_close|eth`, or plain `rth` (bucketed by the bar timestamp in ET; no timestamp = most expensive rth bucket, noted in `notes`). `halt/closed/post_close/pre_open` raise `NonTradablePhase`.
- Money fields are USD for the whole order, one side. `CostBreakdown.bp(name)` gives basis points of notional.
- `total_expensive = half_spread + max(impact_sqrt_Y1, impact_almgren) + fees`.
- Orders above `participation_cap * adv` raise `ParticipationCapExceeded` (also under FRICTIONLESS).

## Impact: two formulas, never mixed
1. Square root (Toth et al. 2011): `Y*sigma*sqrt(Q/ADV)`, Y=1 gate, Y=0.5 sensitivity.
2. Almgren et al. 2005: `0.5*gamma*sigma*(X/V)*(Theta/V)^delta + eta*sigma*(X/(V*T))^beta`, beta=0.6, gamma=0.314, eta=0.142, delta=1/4, T=1 day default.

Calibration at 2% participation, sigma=1.5%: sqrt Y=1 = 21.21 bp, Y=0.5 = 10.61 bp, Almgren one-day = 3.69 bp (ratio 5.8x).

**Assumption to know:** `Theta/V` (shares outstanding / ADV) has no futures analogue. It is set to 150 (ASSUMED, typical S&P 500 stock), which puts the Almgren number inside the 3.5-3.9 bp design anchor. The permanent term scales with it ^0.25.

## Spreads and fees
Tick sizes come from the exchange specs (ES 0.25 / $50 per point, VX 0.05 / $1000). Every half-spread and fee is marked ASSUMED in the yaml: no bid/ask data is in the dataset, and OHLC bars cannot measure a spread. Recalibrate against broker fills before trusting absolute PnL. Latency is `bars_of_delay` (timing risk), not a cost.

### costs-1.4.0 (INFRA-B-000010): sourced exchange fees and a VIXO cost class
The sweep-4 research notes R-Costs-007 (CFE rule certifications to the CFTC) and R-Costs-008 (Cboe filing SR-CBOE-2020-011), together with sweep-3's R-Costs-003, replace two ASSUMED exchange fees with primary-source numbers and add a cost block for VIX options. (1) `VX` exchange fee per side 0.75 ASSUMED → **1.51**, the CFE customer rate effective 2024-10-14. The gate applies the latest schedule to every date; earlier eras are listed in the yaml comment (1.40 from 2018-01-01, 1.47 from 2022-01-01; pre-2018 not sourced; member TPH rates are lower and not used). VX fees go from 1.70 to 2.46 per side; half spreads, clearing and broker are unchanged. (2) `SPXO` exchange fee 0.60 ASSUMED → **0.83** = customer 0.45 (premium ≥ 1.00) + SPX index licence surcharge 0.17 + SPX execution surcharge 0.21, the most expensive SPX/SPXW customer combination (SPXW: 0.45 + 0.17 + 0.13 = 0.75). SPXO fees go from 1.30 to 1.53 per contract. (3) New `VIXO` block (VIX options, `match: VIXO.`, multiplier 100). It uses the same mechanics as SPXO: half spread = max(tick floor, fraction × premium), the same impact formulas, sigma floor 0.05, ASSUMED ADV handling and participation cap. The rth_mid fraction 0.11 is a store measurement: the mean OptionsDX 16:00 ET quoted half spread over mid for 0.80–0.90 F VIX puts in F3-000012 (`docs/knowledge/F3/scripts/f3_000012_volvol_out.md`; 0.033 pts on a 0.600 mid). The other buckets are ASSUMED: open/close 0.13, eth 0.22, floors 1 / 0.5 / 1 / 2 ticks. The exchange fee is **0.45**, the top Cboe VIX-option customer tier. The tiers are 0.10 / 0.25 / 0.40 / 0.45 by premium; the VIX licence surcharge applies to non-customers only. The VIXO and SPXO fees are flat rather than tiered because the judge's D2 cost legs scale every `fees_per_contract_per_side.*.value` linearly. No engine, OMS, strategy or `costs.py` logic changed: the engine does not trade VIXO yet. INFRA-A still owes the tradable VIXO instrument: VIXO ids in the engine parser, VRO settlement = the `futures_daily` VX.F.<expiry> final settle, and quote fills from `options_eod` bid/ask. The run configs `configs/backtest_toy*.yaml` / `backtest_infra_d_toy.yaml` now pin `costs-1.4.0` (the engine rejects a version mismatch). The SPXO hand-number fixtures (`tests/fixtures/options_scenarios.py`, `quote_scenarios.py`) and the `spx_call_am_expiry` golden digest were updated only for the 1.30 → 1.53 fee.

## Screener (`vectorized.screen`)
Screening only: output has `screening_only=True`, `status="UNVALIDATED"`. `signals[t]` uses data as of t; the position earning `returns[t]` is `signals[t-lag]`, `lag = max(1, latency_bars)`, `lag<1` is refused. Float `costs` = exposure mode; `CostModel` = contracts mode with a `market` frame (price, adv, sigma, session_phase). Reports Sharpe at 1x/2x/3x costs. `signals_from_store` builds signals only from `Store.as_of`. No file reads.

Expected evaluator movement: B5 NOT_IMPLEMENTED -> PASS once the judge's check is written; B6 still needs the event-driven engine (INFRA-B-000001).
