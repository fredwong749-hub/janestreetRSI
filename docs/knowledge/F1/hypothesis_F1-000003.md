# Hypothesis card F1-000003 — the HAR4 forecast mapped to a delta-hedged ATM straddle (the realised-variance payoff)

**R1 card. Committed before any number is computed from the options data (Red Team P3 rule).** Task F3-PANEL-004, debate B
(family F1; the dispatched worker writes it as the F1 Lead under the F1 README's constraints), Phase 1: no ledger slot, no
score, no engine, no evaluator. Every Phase 2 number will be a `Store.as_of` stand-in (main-checkout canonical store, as-of
2025-06-30 23:59:59 UTC) and UNVALIDATED (CLAUDE.md rule 6). The F1 README's rule applies: "forecasts well" is judged
(Stage 1, no book) before "trades well" (Stage 2, the book). Everything from "The 8 fields" on is fixed at this commit; the
Critic's R2 KILL rules follow in their own commit; the Phase 2 script is written only after both and after `options_daily`
(INFRA-A-000011) is merged.

## Reopen conditions this card answers

| record | clause | how this card meets it |
|---|---|---|
| `killed/F1-000001.md` | "the tradable set gains an instrument whose payoff is realized variance (options, variance swaps)"; bound on successors: "the forecast under-reacts in spikes by 3–12× … any successor needs a tail input (VIX-type or explicit hedge) and D9 tested on 2022-style grinds" | the payoff is a delta-hedged ATM straddle (gains ≈ Σ ½ Γ S² (realised − implied variance) dt, Bakshi–Kapadia); the short state carries a tagged long put (explicit hedge); 2022 is a stress line. **The tradable set is NOT yet amended** (docs/05 decision 2: options deferred to the F3 pre-registration decision; the human's signature is required, R-Options-001 §5) |
| `killed/F1-000002.md` | "a consumer family … names `har4_log_fc_1d` in a card"; and the debate-2 caveat "F3 cannot use it as its 22-session E[RV] leg without its own definition" | this card names the F1-000002 forecast and gives the cycle-horizon definition explicitly (exact_change 3); the forecast is computed with the F1-000002 specification from the F1 helpers (it is not yet a registered feature in `src/features/`) |
| F1 README "closed outlets" | delta-one ES scaling; daily VX direction from the forecast-vs-implied gap | the ES leg is a delta hedge with ≈ 0 standalone P&L (a Critic line), not a sized exposure; no VX |

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F1-000003

**mechanism (PRIMARY):** A discretely delta-hedged option's gain over its life is, to second order, Σ ½ Γ_t S_t² (realised −
implied variance) Δt; S&P 500 index options' delta-hedged gains are significantly negative on average, most negative at the
money and when volatility is high (Bakshi & Kapadia 2003 [S1], abstract level); a zero-beta ATM straddle loses ≈ 3 % a week
to its buyer (Coval & Shumway 2001 [S2], abstract). The average sign is the variance risk premium (Carr & Wu 2009 [S3]:
mean ln(RV/SW) −0.594, t −9.48). The F1 claim is the forecast leg: the validated rolling log-HAR4 (F1-000001 F-a..F-d,
registered by F1-000002) knows something about realised variance over the option's life that the option's implied
variance does not, so the SIGN and SIZE of the delta-hedged straddle position, chosen by the gap between implied variance
and the HAR forecast, earn more than the unconditional short. Who pays: the same variance hedgers as F3-000005 on the short
side; on the long side nobody pays a premium — the long state is a bet that the forecast is right where the market is not.
The F1 records bound the claim: the forecast's edge over bias-adjusted VIX was at 1–5 session horizons and VIX won at 22
(F1-000001 F-d; F1-000002 mechanism (3)), and the forecast under-reacts in spikes by 3–12× (F-e). The card's horizon is a
monthly option cycle; whether the edge survives at that horizon is Stage 1.

**exact_change (single logical change: the F1 forecast gets its first non-delta-one mapping — the sign/size of a
delta-hedged ATM straddle; every other element is F3-000005's machinery, fixed now):**

1. *Universe, calendar, fills, marks, ES hedge, costs, size:* identical to `docs/knowledge/F3/hypothesis_F3-000005.md`
   exact_change items 1, 2, 5, 6 and 8 (SPX root monthly; decision on the SET day D_k, fill at the close of E_k = D_k + 1
   session; held to `SPX.SET` of T_k; leg `close` fills ± the ASSUMED proxy (half-spread max(tick, s·premium), s 0.5 / 1.5 /
   4 %, fees $1.10 per contract-side); daily marks, carried and flagged; ES at the 16:02 ET bar, target −round(Δ), trade
   when off by ≥ 1 contract, tag `hedge`; ES $10.8 per side), S = 4 contracts per leg. Copied, not re-chosen: the two cards
   share one instrument contract so the only difference between them is the forecast.
2. *Instrument:* the ATM straddle of T_k at the listed strike nearest the SPX 16:00 close of D_k (both legs). In a SHORT
   state the book also holds S long 10-delta puts of T_k (Black–Scholes at σ_ATM, nearest listed strike, tag `tail_hedge`);
   a LONG state holds no put (it is long gamma).
3. *Forecast (F1-000002 specification, no refit choices):* Y_d = the 10:00→10:00 chain variance of SPX
   (`docs/knowledge/F1/scripts/f1_000001_falsify.py::chain_1010`); har4_fc_d = `ols_forecast(Y.shift(−1), [ln Y_d, ln rv5_d,
   ln rv22_d, ln O_d], "rolling", window 1000, log=True)` exactly as validated (O_d the 09:30–10:00 opening-window variance;
   exp(x′b + s²/2)); the value used at D_k is the forecast made at D_k's 10:00 window (visible from 10:01, i.e. before the
   16:00 decision). Cycle-horizon definition (the "own definition" F1-000002 asks a consumer for): V̂_k = 252 · har4_fc_D_k,
   annualised variance, flat across the cycle (no term structure, no second model).
4. *Implied level:* σ_ATM,D_k² from the D_k ATM straddle closes (Black–Scholes, r = q = 0, calendar days/365 to T_k 09:30
   ET; mean of the put and call IVs at the strike nearest the SPX close), as in F3-000005 item 3.
5. *Gap:* g_k = ln σ_ATM,D_k² − ln V̂_k. g > 0: the option is priced above the forecast → sell; g < 0 → buy.
6. *Grid (n_configs = 3):*
   - **G0 = CANDIDATE** (sign): SHORT S straddles + S puts if g_k > 0; LONG S straddles if g_k < 0; delta-hedged in both
     states. One decision per cycle; no change within a cycle.
   - **G1** (one-sided): SHORT S straddles + S puts if g_k > 0, else flat for the cycle.
   - **G2** (size): SHORT q_k straddles + q_k puts with q_k = round(S · min(2, max(0, g_k / 0.594))) (0.594 = Carr–Wu's mean
     log premium, 1996–2003: out of this sample), 0 → flat.
   - Unconditional benchmark U (NOT a grid member; it is F3-000005's G1 exactly): SHORT S straddles + S puts every cycle.
     The forecast's value is measured against U.
7. *Expected turnover:* option sides ≈ 2–3 legs × 4 × 12 ≈ 96–144 a year; ES ≈ 200–300 sides a year (ATM gamma is the
   highest on the chain).

**expected_rubric_move (claims, before any option number):** Stage 1: the HAR forecast adds to the implied level in a
regression of realised cycle variance on both (encompassing weight on ln V̂ positive at HAC t ≥ 2), on the options window and
on the long VIX² sample. Stage 2: G0 net SR ≥ 0.75 / ≥ 0.5 / > 0.2 at 1× / 2× / 3× on 2020–25 (the U book's premium plus the
forecast's switch out of the short in the cycles the forecast flags; R-Papers-017: ≈ 40–60 bp of spot a month gross on a
Coval–Shumway scale, ≈ 6 bp of costs at 1×); G0 net SR above U's; D7 (net SR ≥ 0.70 on 5.5 years) is the binding line;
D9: the straddle is the weaker cap (R-Papers-017: the 10-delta put leaves ≈ 7–9 % of spot between the short strike and the
wing), so DD10 ≤ 15 % depends on the forecast keeping the book out of, or long in, the crash cycle — the F-e under-reaction
says it will not be long BEFORE the crash, but it should be flat/long in the cycle AFTER a spike if the HAR's persistence
exceeds the implied's; D10: always in market except flat cycles (n_active_days ≈ 1,300–1,370); era split: positive in
2020–21 and in 2022–25. May worsen relative to U: the long state in a post-spike cycle where implied stays above realised
(2020-04 in the free proxy: VRP +1,416 %², the largest harvest of the sample).

**falsification:** the Critic's pre-committed KILL rules (R2, next commit), applied verbatim by the Lead in Phase 2 with
`scripts/f1_000003_straddle.py` (Store.as_of only). The Proposer's own pre-commitment: Stage 1 KILL if the encompassing weight
on ln V̂ has HAC t < 2 on either sample (then the forecast adds nothing to the implied level at the option's horizon and the
card is F3-000005 G1 with noise); Stage 2 KILL if G0 does not beat U, or if the forecast-sign shuffle control produces G0's
net SR in ≥ 5 % of draws.

**cost_version:** as F3-000005: costs-1.0.0 ES; the option proxy is ASSUMED and not in `configs/costs.yaml` (a new cost
version is a prerequisite of any trial).

**budget:** 3 scored trials if SUBMIT (G0 candidate; G1, G2 grid; n_configs 3) from the F1 budget (30, 0 spent). With
F3-000005 the project N for the options programme becomes 6; MinBTL(N = 6) at SR 0.7 is 3.45 years < 5.5 (`vrp_proxy_arith_out.md`
E[max_6] 1.300), so N is not the binding line; MinTRL is.

**prior_art (nearest dead hypotheses and the stated difference):**
- `killed/F1-000001.md` (vol-managed long ES): the forecast now prices a variance payoff (the straddle) instead of scaling a
  delta-one position; the ES leg is a hedge with ≈ 0 standalone P&L (Critic line).
- `killed/F1-000002.md` and `scripts/f1_pilot_vx_signal_out.md` (forecast-vs-implied gap as daily VX direction, IC −0.075):
  same gap object, different payoff — a held-to-expiry delta-hedged straddle whose P&L IS (implied − realised) variance
  weighted by gamma, instead of a next-day VX move that the gap does not forecast.
- `docs/knowledge/F3/killed/F3-000004.md`: realised-variance regressors added nothing to a VIX-LEVEL forecast at monthly
  horizons (loadings 0.04 / 0.00). That is a different target (the VIX at expiry); here the target is realised variance over
  the cycle, which HAR forecasts by construction. But it is the nearest evidence that a monthly horizon dilutes the RV
  information — the reason Stage 1 comes first.
- Sibling `docs/knowledge/F3/hypothesis_F3-000005.md` (same instrument contract, no forecast): U is its G1. If g_k never
  turns negative (or the straddle sign equals U's on all but ≤ 2 cycles) this card is that one — the Critic's duplicate line.

## Sources

- [S1] Bakshi, G. & Kapadia, N. (2003), "Delta-Hedged Gains and the Negative Market Volatility Risk Premium", RFS 16(2)
  527–566. PRIMARY at abstract level (`research/2026-11-12-sweep-2/R-Papers-017`); no table value used.
- [S2] Coval, J. & Shumway, T. (2001), "Expected Option Returns", JF 56(3) 983–1009. PRIMARY at abstract level (−3 %/week).
- [S3] Carr, P. & Wu, L. (2009), RFS 22(3) 1311–1341. PRIMARY (manuscript tables, `R-Papers-016`); sizes.
- [S4] Corsi, F. (2009), HAR-RV, J. Financial Econometrics 7(2) 174–196 — the (d, w, m) structure; background only, the
  specification used is the project's validated one (F1-000001 / F1-000002).
- Project records: `docs/knowledge/F1/{README, hypothesis_F1-000001, hypothesis_F1-000002, debate_2026-11-11_F1-000001,
  debate_2026-11-11_F1-000002}.md`, `killed/F1-00000{1,2}.md`, `scripts/f1_000001_falsify.py` (chain, HAR, HAC helpers),
  `scripts/f1_000002_stability_out.md`, `docs/knowledge/F3/hypothesis_F3-000005.md`, the sweep-2 notes, `rubric_d_player_interface.md`
  §8–9, docs/05 decision 2.

## Implementation plan (executed only on SUBMIT AND after the human signs the tradable-set amendment)

Prerequisites as F3-000005 (human signature on the tradable set — listed as an open item, never assumed; option cost
version; INFRA-A-000011 and INFRA-B-000007 adopted; trial_id), plus the F1-000002 INFRA-A registration of `har4_log_fc_1d`
(and its inputs) as A12 pure features, because a scored strategy may not carry its own forecast code outside the registry.
Then `CANDIDATE.yaml` (`family F1_har_rv`, `strategy src.strategies.f1_har_straddle`, `exposure short_vol` (short state),
`tail_hedge` {SPX 10-delta puts, tag `tail_hedge`}), `configs/f1_har_straddle.yaml` (ES.c.0 and SPX 1-minute + SPX-root
`options_daily`), GRID = [G0, G1, G2], `attribution.attribute` (implied paid, realised harvested = SET payoff + ES hedge P&L,
hedge cost = put P&L, spread/fees), tests (golden gaps and states on three dated cycles from Phase 2; the forecast's offline ==
online parity is the registry's).
