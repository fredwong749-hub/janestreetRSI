# Hypothesis card F3-000003 — VIX premium state (Cheng 2019) on a two-sided, hysteresis-gated daily VX book

**Status: KILLED in debate 3 (R3, 2026-11-11, 0 trials spent; unanimous by pre-commitment).** Debate record:
`debate_2026-11-11_F3-000003.md`. Failure entry: `killed/F3-000003.md`. Falsification: `scripts/f3_000003_premium.py`
→ `scripts/f3_000003_premium_out.md` (commit 5ae6014). Rule commits: R1 card e35bca8, R2 KILL rules 3331305 — the
text below from "The 8 fields" on is the R1 card exactly as committed before any number existed; nothing in it was
edited afterwards. Cause: forecast-fails (to-expiry coefficient 0.55, t 1.7; 5-day t −1.8; alpha over V1 t 0.9–1.0) +
D10-concentration (G0: 2020 = 76 % of net, top-5 51 %, 7/13 years) + D9-tail for G2 (DD10 15.4 %, in-market ES97.5
3.35×). The Implementer plan at the end was NOT executed. Phase 1 debate, not a trial: no ledger slot, no score. All
PnL anywhere in this card is UNVALIDATED (CLAUDE.md rule 6) and every stand-in comes from `Store.as_of` only.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F3-000003

**mechanism (PRIMARY only; wording as verified in debates 1–2, not re-fetched):** Index-variance buyers pay a
premium — mean ln(RV/SW) = −0.594 (t −9.48) on SPX 1996–2003, "to hedge away upward movements in the index return
variance" (Carr & Wu 2009, RFS 22(3), full text verified debate 1 [S1]); constant-maturity one-month VIX futures lose
about 30 %/yr over 2006–2013 (Eraker & Wu 2017, JFE 125(1), abstract [S2]). The part of that premium this card trades
is the *ex ante VIX premium* of Cheng (2019, RFS 32(1) 180–227, abstract [S3]): the VX futures price minus a
real-time statistical forecast of the VIX at the contract's expiry. Cheng's three abstract-level findings are the
card's whole content: (i) "ex ante premiums fall or stay flat when ex ante measures of risk rise" — the buyers'
premium is withdrawn, not raised, as risk rises; (ii) "premiums reliably predict ex post VIX futures returns with a
coefficient near one" — the measured premium IS the expected return of the short, so position sign should follow the
premium's sign; (iii) "falling ex ante premiums predict increasing ex post market and investment risk" — a negative
premium precedes the spikes (the author's own Tuck note, 2018-05-21 [S4, SECONDARY], documents the negative estimate
at end-January 2018 and defines the object as "today's VIX futures price minus a statistical forecast of the future VIX
constructed in real time"). Who pays: long-vol hedgers and the ETN long-vol channel that Cheng ties to the premium via
CFTC trader exposures [S4]; the premium is theirs to pay only while they are present, which is why the state (not the
curve slope, not the VIX level) sizes the book. Cheng's exact forecast specification, Sharpe numbers and costs are
paywalled: **unverified** and not used; the forecast below is the Proposer's declared stand-in for "a statistical
forecast constructed in real time".

**exact_change (single logical change; the state + the book, declared in full before any number):**

1. *Forecast of the VIX at expiry* `E_D[VIX_T]`: for horizon h = number of trade dates in (D, T], an expanding-window
   OLS of ln VIX_{t+h} on ln VIX_t over all pairs (t, t+h) with t+h ≤ D, VIX closes from 1990-01-02 (`index_daily`,
   VIX), minimum 1,000 pairs, refit every trade date (direct projection per horizon h ∈ {1,…,60}, no iteration), with
   the lognormal correction `E = exp(â_h + b̂_h · ln VIX_D + ½ ŝ_h²)` where ŝ_h² is the expanding residual variance.
   One specification, no alternatives.
2. *Premium* `P_D = settle_D(C) − E_D[VIX_T(C)]` in VIX points, C = the contract the book holds (or, when the ≥ 10-
   trade-date rule forces a switch, the contract it will hold), T(C) its expiry date, settle = the Cboe settlement of
   trade date D. Not the slope: the slope is `settle − VIX_D`; this card's state subtracts the *expected* VIX at expiry,
   so after a spike (E < VIX_D) the premium can be positive in backwardation — the panel's recorded decile pattern
   (debate 1 K3) — and in a very low VIX (E > VIX_D) it can be negative in contango. This is the sourced mechanism
   `killed/F3-000001.md` clause (i) asks for.
3. *Book* (daily state, D+2 open fill per the Cboe availability rule, settle-to-settle marks, S = 2 lots as in debate 2
   so every number is comparable with V1–V8): the hysteresis state machine on `P_D`, bands fixed now at
   **b_on = +1.0 VIX point, b_off = 0** (one VX round trip at $80/side is 0.16 points, so the entry band is six round
   trips of edge; the exit at 0 is Cheng's published "cut when the premium turns negative"):
   - FLAT → SHORT S lots when P_D ≥ +1.0; SHORT → FLAT when P_D ≤ 0 (→ LONG directly if P_D ≤ −1.0);
   - FLAT → LONG S lots when P_D ≤ −1.0; LONG → FLAT when P_D ≥ 0 (→ SHORT directly if P_D ≥ +1.0);
   - contract: nearest `VX.F.<expiry>` with ≥ 10 trade dates from the acting day to expiry, held until the rule forces
     a switch (the V1 convention; the switch happens only while in position).
4. *Grid (n_configs = 3; every alternative the Implementer would consider; each counts into the project-wide N):*
   - **G0 = CANDIDATE**: the two-sided book above, unhedged;
   - **G1**: G0 plus an ES leg at the trailing causal 120-day OLS beta of a 1-lot short-VX daily PnL on a 1-contract
     ES daily PnL (the V4 construction of debate 2), signed with the VX position (short VX → short ES, long VX → long
     ES), re-set only when the VX position changes, ES fills tagged `hedge`;
   - **G2**: the one-sided (Cheng's published) variant: SHORT/FLAT only, same bands, unhedged.
   Band sensitivities (b_on 0.5 and 2.0) are debate diagnostics the Lead reports; they are NOT grid members and will
   not be implemented; the band was fixed before any number existed (this commit).
5. Expected turnover and cost, stated before the numbers (the Critic's K6 holds the card to it): roll switches ≤ 12/yr
   while in position (≤ 48 contract-sides/yr at S = 2, the V1 figure 48.08), state transitions ≤ 8/yr (≤ 32 sides),
   total ≤ 80 VX sides/yr ≈ $6.4 k/yr at 1× for S = 2 against V1's recorded gross $20.8 k/yr (≤ 31 % of gross);
   G1 adds ≤ 20 ES sides/yr at $10.8 ($216/yr; the hedge leg's own fill cost is negligible — its cost is the equity
   premium forgone while short ES, recorded in debate 2 at ≈ $8 k/yr per VX lot at β̂ 0.41, which the two-sided book
   pays only while SHORT and earns back while LONG).
6. Code (for the Implementer, only on SUBMIT): `src/strategies/f3_premium/{strategy.py, attribution.py}`, features
   `vix_expiry_forecast` and `vx_premium` in `features/registry.yaml`, run config `configs/f3_premium.yaml` with the
   multi-table book (ES.c.0 from `bars_1m` + `VX.F.<expiry>` from `futures_daily`; `docs/infra/engine.md` "Multi-table
   books"), `CANDIDATE.yaml`; ≈ 650 diff lines (plan at the end of this file).

**expected_rubric_move:** D2 up from V1's recorded net 0.47 (the state removes the negative-premium days; the long leg
adds the post-spike reversion weeks the decile table recorded); D9 is the gate (the book must be flat or long before
2018-02-05 and before the 2020-03 second leg, as Cheng's finding (iii) requires; if the state only reacts after the
first spike day the D+2 fill makes it V7 again and the card dies there); D10 ≥ 8/13 years at risk (2017-type years with
a negative premium are flat); D3/D7 reported at the contract's formulas (N = 3 from this grid plus the ledger); D12 by
the decomposition `attribute()` (implied_paid = −Σ pos·1000·Δ(settle − VIX), realized_harvested = Σ pos·1000·ΔVIX,
hedge_cost = −PnL of `hedge`-tagged fills, spread_fees = judge fill costs; residual 0 by identity). May worsen: D2 at
2×/3× if the state switches more than stated (K6); D4 PBO across the three grid members.

**falsification (the Critic writes the pre-committed KILL rules in R2 — commit after this one; the Lead runs them in
R3 with `scripts/f3_000003_premium.py`, Store.as_of only).** The Proposer's own pre-commitment: KILL if the premium does
not predict the next-week VX change with HAC t ≥ 2 and a coefficient in [0.5, 1.5] on the to-expiry regression, or if
the two-sided state does not add alpha over the unconditional short V1 (weekly difference-book intercept on ES, HAC
t ≥ 2, full sample and 2014–25) — a state that only re-labels beta is F3-000002's finding again.

**cost_version:** costs-1.0.0; `configs/costs.yaml` sha256 c7ccbadc3ce60b25… (verified debate 1); ledger label
`configs@dcd585004f7a1dc6` unchanged at this commit. Stand-in costs: $80 per VX contract-side (rth_open bucket, the
F3 panel's convention), $10.8 per ES contract-side, 1×/2×/3×.

**budget:** 3 scored trials if SUBMIT (G0 as the candidate; G1/G2 are GRID members, n_configs 3 into N). 0 spent.

**prior_art (nearest dead hypotheses and the stated difference):**
- `killed/F3-000001.md` (slope-threshold carry): conditioned on `(settle − VIX)/days` (the slope). This card conditions
  on `settle − E[VIX_T]`; the two differ by `VIX_D − E_D[VIX_T]`, the expected mean reversion, which is exactly the
  term that makes backwardation weeks pay shorts (E < VIX after spikes). Clause (i) cleared by a sourced mechanism;
  (ii) no calendar hedge; (iii) fixed S lots, no front-σ sizing; (iv) settle marks, D+2 open fills; (v) the D9 answer
  is the state's exit/long before the spike, tested in the five windows.
- `killed/F3-000002.md` V7 (short while VIX > 20) and V6 (VIX ≤ 20): level switches; V7 passed D2 and died on D9 by
  entering the 2020-03 second leg at D+2. The premium is not the level: at VIX 30 after a spike E[VIX_T] < 30 and the
  premium may be positive or negative depending on the futures price, and at VIX 10 the premium can be negative while
  V6 is fully short. Reopen clause of F3-000002: the ES daily / multi-table engine exists (INFRA-B-000006), D7 SR* = 0
  is the active ruling (`rubric_d_player_interface.md` §9.5), and this is a sourced VX/ES construction — admissible
  only if it passes the V1–V8 lines.
- `docs/knowledge/F1/scripts/f1_pilot_vx_signal_out.md` (F1 pilot, daily VX direction from the RV-forecast-vs-implied
  gap, rank IC −0.075, net Sharpe −0.48 at 49 flips/yr): a different object (a one-day-ahead HAR forecast of SPX
  realised variance against the bias-adjusted VIX², sign-switched daily). This card's forecast object is the VIX level
  at the contract's expiry from the VIX's own mean reversion (no realised-variance input), the horizon is to expiry (a
  month), and the rule holds through a hysteresis band instead of flipping daily. The Lead reports the correlation of
  `P_D` with the F1 pilot's `z` and the daily rank IC of `P_D` against the next-day VX change so the two cannot be
  confused; if `P_D` turns out to be the F1 `z` in disguise (|ρ| ≥ 0.5 and the same daily flip count) the Proposer's
  claimed difference is false and the card is KILLED on prior_art.
- `research/2026-11-12-sweep/R-Papers-009` (slope) and `R-Papers-013` (calendar spreads): DEAD-ON-CONSTRAINTS; this
  card uses neither the slope as a state nor a VX calendar.

## Sources

- [S1] Carr & Wu (2009), RFS 22(3) 1311–1341. PRIMARY, full text verified debate 1.
- [S2] Eraker & Wu (2017), JFE 125(1) 72–98. PRIMARY, abstract (debate 1).
- [S3] Cheng (2019), "The VIX Premium", RFS 32(1) 180–227. PRIMARY, abstract (debates 1–2; `R-Papers-003`).
- [S4] Cheng, "What's happened to volatility trading?" (Tuck, 2018-05-21), author's note; SECONDARY for numbers;
  definition of the object and the end-January-2018 negative estimate (`R-Papers-003`).
- Project records (read-only): `killed/F3-000001.md`, `killed/F3-000002.md`, `debate_2026-11-11_F3-000002.md`
  (V1–V8 table and the weekly β regression), `scripts/f3_000002_counterexample_out.md`, F1 pilot output,
  `research/2026-11-12-sweep/{README, R-Papers-003, R-Papers-009, R-Papers-013, R-Costs-001}.md`,
  `docs/infra/engine.md` (Multi-table books), `docs/infra/futures.md`, `rubric_d_player_interface.md` §1–4, §9.

## Unverified background (kept out of mechanism)

- Cheng's own forecast uses more than the VIX's univariate mean reversion (from memory; paywalled): not used.
- Typical magnitudes (illustration only, replaced by the Lead's table): at VIX ≈ 15 with a one-month horizon the
  expected reversion is ≈ +1 point, so a 1.5-point contango slope is ≈ +0.3–0.5 of premium; at VIX ≈ 30 after a spike
  the expected reversion is ≈ −4 points, so a 3-point backwardation is ≈ +1 of premium; at VIX ≈ 10 the expected
  reversion is ≈ +2 points, so a 2-point contango is ≈ 0 or negative premium.

## Implementation plan (written to the Rubric D player contract; executed only on SUBMIT)

1. `CANDIDATE.yaml`: `trial_id` (from the Orchestrator), `family F3_carry_vx`, `strategy src.strategies.f3_premium`,
   `config configs/f3_premium.yaml`, `fits_in_sample false`, `exposure short_vol` (the D9 skew rule applies; the book is
   two-sided but net short-vol on average), `tail_hedge: {instrument: ES.c.0, tag: hedge, rule: "ES at the trailing
   120-day beta per VX lot, signed with the VX position, re-set on VX position changes"}` for G1 and `null` for G0/G2,
   `intended_size_mult 1.0`, `attribution {module: src.strategies.f3_premium.attribution, function: attribute}`.
2. `configs/f3_premium.yaml` (engine keys only): `instruments: [ES.c.0, {name: VX.F.<expiry>, table: futures_daily,
   bar_seconds: 86400} for every VX contract expiring in 2013-06 … 2025-07]`, `table bars_1m`, `bar_seconds 60`,
   `start 2013-05-20`, `end 2025-06-27`, `costs {path: configs/costs.yaml, version: costs-1.0.0}`, `fill {model:
   next_open, impact: sqrt_Y1, latency_bars: 1, on_cap: reject}` (a decision on the Cboe row of D, processed D+1 08:00
   CT, is eligible from the D+1 row and fills at its open = the D+2 convention of the stand-in? No: per engine.md the
   row of D+1 is processed on D+2 and the order fills at the D+1 row's *open*, booked D+2 — the Implementer must
   reconcile this against the stand-in's "open of D+2" and record which it is; the B6 twin covers the VX leg),
   `risk {max_abs_position: 2 per VX contract, 1 ES}`, `initial_cash 1e6`, `history_days 120`, `strategy_phases [rth]`.
3. `src/strategies/f3_premium/strategy.py`: `CANDIDATE = {"hedge_ratio": 0.0, "two_sided": True}`, `GRID = [CANDIDATE,
   {"hedge_ratio": 1.0, "two_sided": True}, {"hedge_ratio": 0.0, "two_sided": False}]`, `STRATEGY(params=None, *,
   size_mult=1.0, train=None)`; the forecast recomputed causally from `ctx.as_of(VIX, table=index_daily)` on each VX
   daily event; ES orders tagged `hedge`; quantities `ceil(S·size_mult)` VX and `round(β̂·lots·size_mult)` ES (≥ 1
   when nonzero; at 0.25× the ES leg rounds to 1 contract against 1 VX lot — reported, not hidden).
4. `src/strategies/f3_premium/attribution.py`: `attribute(result_dir)` as in expected_rubric_move.
5. `features/registry.yaml`: `vix_expiry_forecast` (inputs VIX close; available_at = VIX row availability; lookback the
   full history ⇒ documented as an expanding feature), `vx_premium` (inputs VX settle + the forecast; available_at =
   the Cboe rule, next calendar day 08:00 America/Chicago, ASSUMED); pure functions in `features/f3_premium.py`.
6. Tests: expect/golden on the state machine (the five stress windows' positions from the Lead's output), the forecast's
   causality (a future-perturbation probe), the D12 identity; property test that the ES leg's sign equals the VX leg's.
7. INFRA dependency: none new (INFRA-B-000006 delivered the multi-table stream, the VX-leg B6 twin and the mixed B11
   scenario). Open: the judge-side mixed B6 fixture (`docs/infra/scenarios.md`, "open item for the judge").
8. D1 prereg payload: counterparty "long-VIX hedgers / ETN long-vol flows paying the ex ante VIX premium (Cheng 2019;
   Carr & Wu 2009; Eraker & Wu 2017)", rules = exact_change items 1–3, cost_version costs-1.0.0, thresholds "D v2.1",
   trial_budget 3, n_configs 3, strategy `src.strategies.f3_premium`, run_config `configs/f3_premium.yaml`.
