# Hypothesis card F3-000004 — non-univariate VIX-at-expiry forecast (Stage 1) and a forecast-gap VX book (Stage 2)

**Status: KILLED at Stage 1 in debate 4 (R3, 2026-11-12, 0 trials spent, no book computed; unanimous by
pre-commitment).** Debate record: `debate_2026-11-12_F3-000004.md`. Failure entry: `killed/F3-000004.md`. Falsification:
`scripts/f3_000004_forecast.py` → `scripts/f3_000004_forecast_out.md` (commit faaccaa). Rule commits: R1 card 0b6041d,
R2 KILL rules d05b8b5 — everything below this paragraph is the R1 card exactly as committed before any number existed;
nothing in it was edited afterwards. Cause: forecast-fails (encompassing λ vs the univariate projection t 1.72 / 1.68,
vs the HAR-augmented projection t 1.22; 5-day line t −1.18; the to-expiry line passes at b 0.61, t 5.3). The Stage-2
book and the Implementer plan at the end were NOT executed.

*(Original R1 status line:)* **R1 card, committed before any number is computed (Red Team P3 rule).** Task F3-PANEL-003, debate F3-000004,
Phase 1 debate: no ledger slot, no score. Every number that will appear in the debate record is a `Store.as_of`
stand-in (main-checkout canonical store, as-of 2025-06-30 23:59:59 UTC) and UNVALIDATED (CLAUDE.md rule 6). No engine,
no evaluator. The debate has two stages inside one record: Stage 1 tests the forecast with no book; Stage 2 (the book)
runs only if Stage 1 passes the Critic's pre-committed lines. Everything in this card from "The 8 fields" on is fixed
at this commit; the Critic's R2 rules follow in their own commit; the script is written only after both.

## Reopen target this card answers (`killed/F3-000003.md`, `do_not_retry_unless`)

(a) The forecast of the VIX at expiry is NOT the univariate ln-VIX projection: one pre-registered specification using
more than the VIX, reaching HAC t ≥ 2 on the to-expiry and 5-day lines BEFORE a book is built. (b) No long leg sized by
the premium sign alone. (c) For the one-sided form, a sourced answer to the non-spike drawdown 2021-09-02 → 2022-03-07
and the 3.35× in-market tail that is not a band change and not a VIX-level switch. The reopen target on record is
debate 3's G2 (one-sided premium gate).

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F3-000004

**mechanism (PRIMARY only; wording as verified in debates 1–3, not re-fetched):** Index-variance buyers pay a premium
(Carr & Wu 2009 [S1]; Eraker & Wu 2017 [S2]); Cheng (2019) [S3] defines the tradeable part as the VX futures price
minus a real-time statistical forecast of the VIX at expiry, finds that it predicts ex post VX returns with a
coefficient near one, and that it falls or stays flat when ex ante risk rises. Debate 3 showed that with a univariate
ln-VIX projection the coefficient is 0.55 at t 1.7: the futures price knows something the univariate forecast does not
(the forecast error is negatively correlated with the premium). This card's single change is the forecast. Two sourced
facts say what the VIX's own history leaves out: (1) the VIX mean-reverts toward the level implied by *realised*
variance — the VIX−RV gap (the variance risk premium) is the strongest known predictor of VIX changes at monthly
horizons (Carr & Wu 2009 [S1]: the premium is a gap between implied and realised variance, which closes from the
implied side when realised stays low); (2) the implied-volatility term structure (VIX3M vs VIX) carries the market's
own expectation of the VIX path plus a term premium (Johnson 2017 [S5], abstract-level: the slope of the VIX term
structure predicts VIX-futures returns, i.e. the expectations hypothesis fails in the direction of a premium; the
*level* information in the ratio is still the market's forecast). Who pays: unchanged from F3-000003 — long-vol hedgers
and the ETN long-vol channel (Cheng [S3]/[S4]); the CFTC TFF dealer series is the hedging-demand variable the mechanism
names, but it is a predictor of the *premium*, not of the VIX level, so it enters this card only as a diagnostic (see
exact_change 6), never as a regressor.

**exact_change (single logical change: the forecast; the book is F3-000003's with the new forecast and
uncertainty-scaled bands, declared in full before any number):**

1. *Stage-1 object.* For a decision at the Cboe settle of trade date D (information set: everything with
   `available_ts ≤ D+1 08:00 America/Chicago`, i.e. index closes of D, SPX bars of D, VX settles of D, and the latest
   CFTC report released by then) and a contract with expiry T, h = trade dates in (D, T] (the F3-000003 horizon
   rule), the forecast of ln VIX_T is the **rolling-window direct projection per horizon h ∈ {1,…,60}**:
   `ln VIX_{t+h} = a_h + b1_h · ln VIX_t + b2_h · ln(VIX3M_t / VIX_t) + b3_h · (ln σ_m,t − ln VIX_t) + b4_h · (ln σ_w,t − ln σ_m,t) + e`
   with `σ_m,t = 100·sqrt(252 · mean of the last 22 sessions' SPX RTH realised variance)`, `σ_w,t` the same over the
   last 5 sessions (realised variance = sum of squared 1-minute RTH log returns of `bars_1m` SPX, the `rv_rth_30m`
   convention summed over the session, sessions with ≥ 300 returns, the F1 helper definition), VIX and VIX3M closes
   from `index_daily`. Fitted by OLS on the **last 1,500 pairs (t, t+h) whose t+h ≤ D** (rolling window of 1,500 known
   pairs; minimum 750 pairs, else no forecast), refit every trade date, one regression per h, no iteration, no
   selection of regressors, window or horizon. Forecast of the level: `E_D[VIX_T] = exp(f̂ + ½ ŝ_h²)` with ŝ_h² the
   window residual variance (the F3-000003 lognormal convention). **No VX price enters the forecast** so that the
   premium keeps its meaning (futures minus a physical-measure forecast). VIX9D / VIX6M / VIX1D are not used: their
   Cboe back-histories are flat placeholders until 2013-11 (`docs/infra/store.md`), which leaves no training window.
   VVIX and SKEW are not used (no sourced direction for the VIX level). One specification, no alternatives.
2. *Benchmarks (fixed now).* B1 = the F3-000003 forecast exactly (expanding univariate ln-VIX direct projection from
   1990, lognormal correction; `scripts/f3_000003_premium.vix_forecasts`). B2 = the F1 HAR forecast made comparable:
   the rolling log-HAR forecast of the next session's SPX realised variance (the object debate 3 T5 rebuilt with the F1
   helpers: `ols_forecast(rv.shift(−1), [d, w, m], "rolling", window 1000, log)`), used as the single extra regressor
   of a rolling direct projection `ln VIX_{t+h} = a + b1 ln VIX_t + b2 ln HARfc_t` with the same 1,500/750 window as
   the new forecast. The claim is that the term-structure ratio and the realised-vs-implied gaps add information over
   both; the Critic names the tests.
3. *Premium and standardised gap.* `P_D = settle_D(C) − E_D[VIX_T(C)]` (VIX points) for the contract C the book holds
   or will hold (the V1 convention: nearest `VX.F` with ≥ 10 trade dates from the acting day to expiry, held until the
   rule forces a switch). `z_D = P_D / (E_D[VIX_T] · ŝ_h)`: the gap in units of the forecast's own horizon-h standard
   error in VIX points. A gap is evidence only relative to the forecast's uncertainty; this is the (b) answer: the
   long leg is not sized by the sign of P but by the size of the gap relative to the forecast error, with a band twice
   the short's (the premium is positive on average [S1]–[S3], so a negative gap needs more evidence).
4. *Book (Stage 2, only if Stage 1 passes; S = 2 lots, D+2 open fill, settle-to-settle marks, the debate-2/3
   simulator conventions so every number is comparable with V1–V8 and G0–G2):* hysteresis on z, bands fixed now:
   - FLAT → SHORT S lots when z ≥ **+0.33**; SHORT → FLAT when z ≤ **0** (→ LONG directly if z ≤ −0.67);
   - FLAT → LONG S lots when z ≤ **−0.67**; LONG → FLAT when z ≥ **−0.33** (→ SHORT directly if z ≥ +0.33);
   - contract rule as in 3. (At ŝ_h ≈ 0.2 and E ≈ 16 one z-unit is ≈ 3.2 points, so +0.33 ≈ +1.0 point at a normal
     VIX, the F3-000003 band, and ≈ 2 points at VIX 30; the long band is ≈ 2 points at a normal VIX.)
5. *Grid (n_configs = 3; every alternative the Implementer would consider; each counts into the project-wide N):*
   **G0 = CANDIDATE** two-sided, unhedged (β-neutral by its states: debate 3 measured β̂ 0.003 for the two-sided
   book); **G1** = G0 + ES at the trailing causal 120-day OLS β̂ of a 1-lot short-VX daily PnL on a 1-contract ES daily
   PnL, signed with the VX position, re-set only on VX position changes, fills tagged `hedge` (the "ES β hedge if
   needed" member); **G2** = one-sided SHORT/FLAT on the same bands (Cheng's cut rule, the debate-3 reopen target).
   Band sensitivities are NOT reported this time (debate 3 showed they move nothing; the Critic may ask for one
   diagnostic and it will be labelled as such and counted in the panel's own N).
6. *Diagnostics declared now (reported, never used in the rule):* corr of P_new with P_B1 and with the slope; the
   CFTC.VX dealer net (long − short)/open interest, latest report visible at D+1 08:00 CT, regressed on P_new and on
   the realised to-expiry change (is hedging demand a predictor of the premium?); corr(P_new, F1 z) for prior art; the
   positions on the debate-3 T0 stress dates and the non-spike window 2021-09-02 → 2022-03-07 (share of days short,
   window PnL at 10 % vol, the premium's path there) — this is the (c) answer to be tested: with realised vol rising
   and the term structure flattening through 2021-Q4/2022-Q1, a forecast that uses σ_m and VIX3M should have expected
   a higher VIX than the univariate mean-reverting projection and so a smaller or negative premium; the diagnostic
   says whether it did.
7. *Expected turnover and cost (the Critic holds the card to it):* ≤ 80 VX contract-sides/yr at S = 2 (≤ 48 roll + ≤
   32 state), state transitions ≤ 16/yr (debate 3 measured 16.2 for the point band; the z band is at least as wide),
   ≈ $6.4 k/yr at 1×; G1 ≤ 30 ES sides/yr.
8. Code (Implementer, only on SUBMIT): `src/strategies/f3_forecast_gap/{strategy.py, attribution.py}`, features
   `vix_expiry_forecast_mv` (inputs VIX, VIX3M closes and SPX 1-minute RTH bars) and `vx_forecast_gap_z` in
   `features/registry.yaml`, `configs/f3_forecast_gap.yaml` (multi-table book), `CANDIDATE.yaml`; plan at the end.

**expected_rubric_move:** Stage 1: the to-expiry coefficient from 0.55 (t 1.7) toward 1 with t ≥ 2, the 5-day line
from t −1.8 to ≤ −2, the forecast's OOS log-MSE below B1's and B2's with a positive encompassing weight at t ≥ 2.
Stage 2: D2 from G2's 0.69 / 0.54 / 0.40 at least held; D9 is the gate (G2's DD10 15.4 % in the non-spike window and
3.35× in-market ES97.5 are the targets; the better forecast must make the book flat in 2021-Q4/2022-Q1 or the card
dies there); D10: top-5 ≤ 25 % needs the long leg's spike gains to be a smaller share — the long band at −0.67 is
meant to keep the long leg out of ordinary contango days so that its gains are not 76 % of net; D3/D7 at the contract's
formulas; D12 by the decomposition `attribute()` as in F3-000003. May worsen: D2 at 2×/3× if z chatters more than P
did (K7); D4 PBO across three correlated members.

**falsification:** the Critic writes the pre-committed KILL rules in R2 (next commit); the Lead runs them in R3 with
`scripts/f3_000004_forecast.py` (Store.as_of only). The Proposer's own pre-commitment: Stage 1 KILL if the new
forecast does not beat B1 AND B2 by the encompassing test at HAC t ≥ 2 on 2014–25 and on the full available sample, or
if the to-expiry line with P_new has b outside [0.5, 1.5] or t < 2 on either sample. Stage 2 KILL if G0 (or, by the
Critic's REVISE rule, G1/G2) does not pass D2 / D9 / D10 / the non-spike window / the alpha-over-V1 line.

**cost_version:** costs-1.0.0; `configs/costs.yaml` sha256 c7ccbadc3ce60b25… (verified debate 1); ledger label
`configs@dcd585004f7a1dc6` unchanged. Stand-in costs: $80 per VX contract-side (rth_open bucket; 57–134 bp of notional
per round trip, R-Costs-001), $10.8 per ES contract-side, 1×/2×/3×.

**budget:** 3 scored trials if SUBMIT (G0 as the candidate; G1/G2 GRID members, n_configs 3 into N). 0 spent.

**prior_art (nearest dead hypotheses and the stated difference):**
- `killed/F3-000003.md` (the nearest: same book structure, univariate forecast). Difference: the forecast uses the
  implied term structure and realised variance (clause (a)); the long leg is gated by the uncertainty-scaled gap at
  twice the short band (clause (b)); the (c) answer is the forecast's reaction to rising realised vol in 2021-Q4/
  2022-Q1, tested as a declared diagnostic, not a band or a level switch. If P_new has corr ≥ 0.95 with P_B1 on the held
  contract the change is cosmetic and the Critic's rule kills on prior art.
- `killed/F3-000001.md` (slope-threshold carry): clauses (i)–(v) as cleared by F3-000003 (the state is futures minus a
  forecast, not the slope; no calendar hedge; fixed S lots; settle marks, D+2 fills; the D9 answer is the state).
- `killed/F3-000002.md` V6/V7 (VIX-level switches): the state is not a level; reopen clause satisfied as in debate 3
  (multi-table engine exists, D7 SR* = 0 ruling, sourced construction) — admissible only if it passes the V1–V8 lines.
- `docs/knowledge/F1/killed/F1-000001.md` and the F1 pilot (RV-forecast-vs-implied gap, daily flips, IC −0.075): the
  F1 object is a one-day-ahead RV forecast against the bias-adjusted VIX²; this card's forecast is of the VIX level at
  expiry and uses the RV components as *regressors* of that level, with a monthly horizon and a hysteresis band.
  The F1 forecast is benchmark B2 here, so the encompassing test is exactly the test that the two are not the same
  object; if λ_new is not significant against B2 the card dies on that line.

## Sources

- [S1] Carr & Wu (2009), RFS 22(3) 1311–1341. PRIMARY, full text verified debate 1.
- [S2] Eraker & Wu (2017), JFE 125(1) 72–98. PRIMARY, abstract (debate 1).
- [S3] Cheng (2019), "The VIX Premium", RFS 32(1) 180–227. PRIMARY, abstract (`R-Papers-003`).
- [S4] Cheng, "What's happened to volatility trading?" (Tuck, 2018-05-21). SECONDARY (`R-Papers-003`).
- [S5] Johnson, T. L. (2017), "Risk Premia and the VIX Term Structure", Journal of Financial and Quantitative Analysis
  52(6) 2461–2490. PRIMARY, abstract-level from memory (not fetched in this debate: the panel has no web access);
  used only for the direction "the VIX term-structure slope carries a premium and the expectations hypothesis fails",
  which is a reason to include the ratio as a regressor, not a number the card relies on. **Unverified** beyond that.
- Project records (read-only): `killed/F3-00000{1,2,3}.md`, `debate_2026-11-11_F3-000003.md` (T0–T5, K1–K10, the
  G0–G2 table), `scripts/f3_000003_premium.py` (forecast B1, simulator, statistics), `docs/knowledge/F1/README.md`,
  `killed/F1-000001.md`, `scripts/f1_000001_falsify.py` (RV and HAR helpers), `research/2026-11-12-sweep/{R-Papers-003,
  R-Papers-006, R-Costs-001}.md`, `docs/infra/engine.md` (Multi-table books), `docs/infra/store.md` (INFRA-A-000007),
  `DATA.md` (Cboe indices: internal research use only), `rubric_d_player_interface.md` §1–5, §9 (rulings 1–22).

## Unverified background (kept out of mechanism)

- Cheng's own forecast specification is paywalled; from memory it is a regression of the future VIX on the current VIX,
  the term structure and realised measures — consistent with, but not evidence for, this card's regressor set.
- The HAR literature (Corsi 2009) motivates the (d, w, m) decomposition of realised variance; here only the weekly and
  monthly levels enter, as log ratios, so the forecast stays a four-regressor rolling OLS.

## Implementation plan (to the Rubric D player contract; executed only on SUBMIT)

1. `CANDIDATE.yaml`: `trial_id` (Orchestrator), `family F3_carry_vx`, `strategy src.strategies.f3_forecast_gap`,
   `config configs/f3_forecast_gap.yaml`, `fits_in_sample false` (the rolling OLS is a causal feature, not a fit on
   train groups), `exposure short_vol` (the D9 skew rule applies), `tail_hedge: null` for G0/G2 and `{instrument:
   ES.c.0, tag: hedge, rule: "ES at the trailing 120-day β̂ per VX lot, signed with the VX position, re-set on VX
   position changes"}` for G1 (judge ruling 18: the hedge must also cover ≥ 80 % of the worst-2.5 % days within 20
   trading days and be ≥ 5 % of traded notional, else it is "tagged but ineffective"), `intended_size_mult 1.0`,
   `attribution {module: src.strategies.f3_forecast_gap.attribution, function: attribute}`.
2. `configs/f3_forecast_gap.yaml` (engine keys only): `instruments: [ES.c.0, {name: VX.F.<expiry>, table:
   futures_daily, bar_seconds: 86400} for every VX contract expiring 2013-06 … 2025-07]`, `table bars_1m`,
   `bar_seconds 60`, `start 2013-05-20`, `end 2025-06-27`, `costs {path: configs/costs.yaml, version: costs-1.0.0}`,
   `fill {model: next_open, impact: sqrt_Y1, latency_bars: 1, on_cap: reject}` — per engine.md "Multi-table books" a
   decision taken when the Cboe row of D is processed (D+1 08:00 CT) is eligible from the row of D+2 and fills at its
   open, which is the stand-in's "open of D+2" exactly; `risk {max_abs_position: {default: 2, ES.c.0: 2}}`,
   `initial_cash 1e6`, `history_days 1600` (the rolling window needs 1,500 pairs + 60 horizons of VIX/VIX3M/SPX
   history before `start`; SPX 1-minute bars start 2010-06, so the first forecast is later than `start` and the book is
   flat until the feature returns a value), `strategy_phases [rth]`.
3. `src/strategies/f3_forecast_gap/strategy.py`: `CANDIDATE = {"two_sided": True, "hedge_ratio": 0.0}` (first in
   GRID), `GRID = [CANDIDATE, {"two_sided": True, "hedge_ratio": 1.0}, {"two_sided": False, "hedge_ratio": 0.0}]`,
   `STRATEGY(params=None, *, size_mult=1.0, train=None)`; on each VX daily event: `ctx.as_of` for VIX/VIX3M
   (`index_daily`) and SPX bars (`bars_1m`, 23 sessions) → the registered pure features; the rolling OLS is recomputed
   causally from the as-of history (1,500 pairs; the feature's `lookback_seconds` documents it); ES orders tagged
   `hedge`; quantities `ceil(S·size_mult)` VX and `round(β̂·lots·size_mult)` ES (≥ 1 when nonzero; the 0.25× integer
   caveat as in F3-000003). No `# judge:allow` lines are needed (strict tier: no `Store(` in the strategy module).
4. `src/strategies/f3_forecast_gap/attribution.py`: `attribute(result_dir)` → implied_paid = −Σ pos·1000·Δ(settle −
   VIX), realized_harvested = Σ pos·1000·ΔVIX, hedge_cost = −PnL of `hedge`-tagged fills, spread_fees = judge fill costs.
5. `features/registry.yaml`: `vix_expiry_forecast_mv` (inputs VIX, VIX3M close; SPX bars_1m close; available_at = the
   later of the index rule (D 16:30 ET) and the bar rule (+61 s); lookback 1,560 trade dates documented as a long
   rolling feature), `vx_forecast_gap_z` (inputs the forecast and VX settle; available_at = the Cboe rule, next
   calendar day 08:00 America/Chicago, ASSUMED). Pure functions in `src/features/f3_forecast_gap.py`.
6. Tests: expect/golden on the state machine at the debate-3 T0 dates and the non-spike window from the Lead's output;
   forecast causality (future-perturbation probe on VIX3M and SPX rows); D12 identity; property test that the ES leg's
   sign equals the VX leg's; a parity test that the offline rolling OLS equals the online one on 20 random dates.
7. INFRA dependency: none new (INFRA-A-000007 delivered VIX3M; INFRA-B-000006 the multi-table stream).
8. D1 prereg payload: counterparty "long-VIX hedgers / ETN long-vol flows paying the ex ante VIX premium (Cheng 2019;
   Carr & Wu 2009; Eraker & Wu 2017)", rules = exact_change 1–5, cost_version costs-1.0.0, thresholds "D v2.1",
   trial_budget 3, n_configs 3, strategy `src.strategies.f3_forecast_gap`, run_config `configs/f3_forecast_gap.yaml`,
   `config_hash` / `files_sha256` / `code_sha` per judge ruling 22.
