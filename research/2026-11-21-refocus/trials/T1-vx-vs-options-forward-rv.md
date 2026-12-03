# T1 — VX futures vs SPX-option-implied forward variance: relative value (pre-registration draft)

hypothesis_id: H2-RV-001 (placeholder; family F3 or a new family "F5_relative_value" — ruling 13 in ../05)
cost_version: costs-1.4.0 (VX fees sourced; ES ASSUMED; no option leg traded)
budget: 3 (CANDIDATE + 2 GRID members), every member counted in N

## Mechanism (who pays, why it persists)
A VX futures price F_n for the contract expiring at T_n is bounded above by the forward variance-swap rate over
[T_n, T_n + 30 d] implied by SPX options (Jensen; Carr-Wu 2006; Van Tassel, FRBNY SR 953, 2020). Deviations
dev_n = F_n − sqrt(FwdVar_n) (annualised vol points) are persistent, positive in calm markets when VIX-ETP and hedging
demand bids VX above the options-implied forward, negative in stress, and predict VX returns in excess of the forward
(2004-03..2020-06, PRIMARY abstract; Sharpe ≈ 0.5 in the 2019 preliminary draft for the forward-hedged trade). The payer
is the long-vol ETP / systematic hedger flow in VX (Asensio 2020 traces the basis to the same channel). We cannot trade
the forward leg; we trade VX against the signal and hedge equity beta with ES, so our edge is the part of the
deviation that reverts through VX, not through options.

## Universe
* VX.F.<expiry> (Cboe per-contract settles, 2013-05-20..2025-06-30), front two contracts with ≥ 7 sessions to expiry.
* ES.c.0 1-minute as the hedge leg (flatten rule around quarterly expiries until the INFRA-B roll fix).
* Signal inputs: `options_eod` SPX + SPXW chains (16:00 ET, bid/ask mids, 2010-01..2023-12), `rates_daily`
  RATES.USD.TBILL.4W/3M, VIX, `SPX` 15:59 1-minute close.

## Signal (registered feature, A12, point in time; computed at the D 20:00:01 ET availability of the D chain)
1. For expiries E_i of the chain with ≥ 1 session to expiry, model-free total variance w(E_i) by the Cboe VIX formula
   (R-Events-002) on OTM mids with bid > 0, strike cut at two consecutive zero bids, forward from put-call parity.
2. For VX contract n with expiry T_n: FwdVar_n = [w(E_b) − w(E_a)] / (τ_b − τ_a) interpolated linearly in total
   variance to τ = T_n and τ = T_n + 30 calendar days (E_a ≤ T_n < E_b and the same for T_n + 30 d); require both
   brackets to exist with ≤ 10 calendar days of interpolation each, else no signal.
3. dev_n = settle_n(D) − 100 · sqrt(FwdVar_n). The D settle (15:15 CT) and the D chain (16:00 ET) are 45 minutes apart;
   the last-45-minute ES move is logged per decision (R-Micro-003 diagnostic) and the share of dev variance it explains
   is a K0 line.
4. State z_n = dev_n standardised by its expanding-window (≥ 250 sessions) mean and sd, computed point in time.

## Rules (CANDIDATE)
* Decision on the first session of each ISO week, on the first ES bar after 09:30 ET (the D−1 chain and settle are
  both visible); one decision per week.
* Contract: the second month if the front has < 7 sessions, else the front.
* Position: SHORT 1 VX if z ≥ +1.0; LONG 1 VX if z ≤ −1.0; otherwise flat. Exit to flat when |z| < 0.25 or at
  5 sessions before the contract's expiry (never held into the VRO).
* Hedge: ES.c.0 contracts = −round(β̂ · position · 1000 · settle / (50 · ES)) with β̂ the expanding-window weekly OLS
  beta of 1-lot VX settle-to-settle P&L on ES P&L (point in time, min 52 weeks; F3-000002 found 0.41 contracts per lot);
  re-hedged at the weekly decision only; flatten rule around ES quarterly expiries.
* Size: fixed 1 VX lot; no vol targeting (F3-000001 (iii)). Equity 250,000 USD for the 10 % vol rescale.
* Fills: VX at the next Cboe row's open after the decision (engine daily-row rule, D+1 open — the rule F3-000001 (iv)
  warned about is the open-to-open execution of a *daily* rule; this is a weekly rule with a persistent state; the
  settle-to-settle diagnostic is reported), ES at the next 1-minute bar, costs-1.4.0.

## GRID (pre-registered, counted in N)
* G1: entry |z| ≥ 1.5, exit |z| < 0.5. G2: short-only version (long leg dropped) — the Critic's test of whether the
  long leg is a crash hedge or a drag.

## Pre-committed screen lines (explore block only, Implementer, `Store.as_of`; see ../05 tier T1)
* K0 data: weeks with a valid dev for the traded contract ≥ 90 % of 2013-05..2017-12; share of dev variance from the
  last-45-minute ES move < 20 %; AR(1) of weekly dev ≥ 0.5 (persistence the mechanism needs).
* K1 mechanism (mark-free): next-week settle-to-settle VX return regressed on z (NW(4)), t ≤ −2 on the explore block;
  the long-leg sign separately (z ≤ −1 weeks: mean return > 0).
* K2 cost: mean gross per trade ≥ 3 × the 1× VX round trip (≈ 100 bp of notional ≈ 0.15-0.25 VIX pts) — else STOP.
* K3 tail: the book's position on 2015-08-24, 2018-02-05, 2020-02-24..03-23 weeks printed (expected flat/long).
* STOP if any of K0-K2 fails; nothing proceeds to a prereg.

## Rubric D checks it will face and expected weak points
* D1 prereg before any PnL (this file + a PREREG.json by the coordinator).
* D2: 1× net ≥ 0.5 plausible on a 2-4 point edge per trade; 2×/3× hinge on the band width.
* D3/D4/D6/D7: 10.6-12.1 years support N_max 11-14 at SR 0.5; with GRID 3 and the screen counted, N ≈ 4-6 after this
  trial; D6 t ≥ 3 needs SR ≈ 0.9 on 11 y — **the binding line**.
* D9: hedged, not short into spikes by construction; DD unknown; skew expected mild (report).
* D10: ≈ 20-30 trades/yr, non-binding; positive years: 2013-16 may be flat (dev small) — risk.
* D12: VX attribution = settle P&L − hedge − costs; no implied/realised split (delta-one futures).
* D13: not triggered unless SR ≥ 3.
* Weak points: (i) the EOD chain's 16:00 asynchrony with the 15:15 CT settle (K0 bound); (ii) the long leg is the one
  F3-000003 found "one event" — G2 tests it; (iii) 2024-01..2025-06 chains missing (149 USD, ../06): the scored
  window ends 2023-12 unless bought, and D8 (lockbox 2025-07..) cannot run without 2025 chains.

## Kill-clause clearance
F3-000001 (i): not a VX curve slope (the signal is VX minus an options-implied forward; the curve enters nowhere);
(ii) no VX calendar hedge; (iii) fixed lots; (iv) weekly rule, settle diagnostics reported; (v) tail addressed by the
sign of the state in stress (K3), not a hedge that consumes the gross. F3-000002: "a sourced VX/ES construction passes
the pre-committed V1-V8 lines" — V1-V8's D2/D9/D10 lines are the D items above. F3-000004: not a daily D+2 mark.
