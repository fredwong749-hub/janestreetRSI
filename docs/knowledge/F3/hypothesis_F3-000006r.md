# Hypothesis card F3-000006r — re-open of F3-000006 on cbbo quotes: the model-free wing strip, sold at the bid and bought at the ask of the 09:31 ET NBBO

**R1 card (Proposer). Committed before any option number of this re-open exists (Red Team P3 order, task F3-PANEL-006
debate A, family F3 debate 8).** Phase 1 debate: no ledger slot, no score. The only numbers quoted below are from the
closed record (`killed/F3-000006.md`, `debate_2026-11-12_F3-000006.md`, `scripts/f3_000006_strip_out.md`,
`scripts/f3_panel5_fillcheck_out.md`) and the infra docs; no quote row has been read for this card. Everything from
"The 8 fields" on is fixed at this commit. The Critic's R2 KILL rules follow in their own commit; numbers come only after.
Every later number is UNVALIDATED (CLAUDE.md rule 6): engine `run()` on snapshot `c596a2d136de…` (as-of 2025-06-30
23:59:59 UTC) or a `Store.as_of` stand-in where the engine cannot express a line.

## Why this is re-opened (the do_not_retry_unless clause of `killed/F3-000006.md`, half by half)

| clause | status at this commit |
|---|---|
| "the strikes that carry the 2022–25 premium (below 0.80 F) can be SOLD and MARKED — quote data (cbbo) …" | **data half met for the cycle days only.** `options_quotes_1m` / `options_quotes_marks` (INFRA-A-000012, adopt seq 121, snapshot `c596a2d136de…`) hold the OPRA cbbo-1m NBBO of every listed SPX-root contract on the 132 cycle days (each SET date + the next session), and the engine (INFRA-B-000008, ENGINE_VERSION 1.3.0, adopt seq 122) fills a quoted option at the 09:31 ET open sample (sell = bid, buy = ask, real half spread + sqrt impact + fees) and marks it at the 16:15 ET close-sample mid on those days (`docs/infra/engine.md` "Options: quote fills"). **Not met:** the ~18 sessions between E_k and T_k are NOT quoted; there the engine still marks at the trade close (carried when the strike does not print). The intermediate-day mark problem (old K0-c) is therefore unchanged by this purchase; the entry price and the end value (SET payoff) of every leg now are real. |
| "AND the pre-registered premium line on the book's own sold strikes passes at NW t ≥ 2 on 2022–25 and ex-2020-03 with the hedge's own (close-to-close) realised variance" | open — Critic K1, computed first (cheapest) |
| "AND the tail hedge passes the §9.31 effect test on a main book whose worst days include rebounds" | open — Critic K5 |
| "AND the 1-lot legs carry the engine's sqrt impact (~2× the spread proxy)" | met by construction: the engine charges `sqrt_toth` impact on every quote fill (costs-1.2.0 `quote_fill.rule`) and books it as `cost_as_cash`; the Critic's K2 reads the engine's own cost columns |

## What is DIFFERENT from F3-000006 (and what is not)

1. **Qualification by quote, not by print.** A strike is tradable when its NBBO shows a bid (sell) or an ask (buy) at the
   decision and at the sale, not when it happened to print on D_k. F3-000006 lost 26–32 % of tail-strip cycles to
   "no fill row" and dropped short strikes that did not print; quoted strikes need no print (the engine's ADV rule still
   applies: a 1-lot needs a 20-row mean volume ≥ 10, `docs/infra/engine.md` "Options" liquidity rule).
2. **Fill price = the 09:31 ET NBBO side**, not the UTC-day `open` of the trade bar (often a GTH print from the evening
   before) ± a 2 %-of-premium proxy. The judge's cbbo calibration memo (harness-eval-dev
   `docs/decisions/2026-11-13-cbbo-calibration.md` §1) finds the proxy understates the real half spread on most deep
   wings (< 0.80 K_atm) and overstates it near the money; which way the book's total moves is a number this card does
   not have.
3. **Premium priced at quote mids**, not at D_k trade closes that for an OTM strike may be hours stale.
4. **Not different:** the band [0.80 F, 1.10 F], the equal-1/K grid, the tail ratio, the hedge, the expiry, the grid
   G0/G1/G2. The kill's cause was K1 (t 1.35 on 2022–25) on inputs that did not depend on marks; with mids instead of
   trade closes that line can move, but the Proposer's prior is that it does not move enough (see expected_rubric_move).
   The sub-0.80 F premium (≈ 41 % of the 2022–25 all-strike premium, R4 erratum of debate 6) is what the clause wants
   sellable; this card does NOT move the band floor (that would be a new card: a band floor in [0.75, 0.88] F is in the
   "dead on this data" list and a lower floor is a different design). The card instead pre-declares a labelled
   diagnostic that measures how much of that premium is quotable with a bid (R3), as evidence for or against a successor.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F3-000006r (re-open of F3-000006; same family budget line, new debate record
`debate_2026-11-13_F3-000006.md`).

**mechanism:** unchanged from `hypothesis_F3-000006.md` (Carr & Wu 2009 [S1] variance-swap premium from the 1/K²
strip; Kozhan, Neuberger & Schneider 2013 [S2] eq. (23) fixed leg, xv −22 %/month; Dew-Becker et al. 2017 [S3] front
claim; payers = index-variance buyers). Store evidence carried from the record: the skew-inclusive integral's premium
VIX² − RV(E,T] is t 4.00 ex-2020-03 and 2.13 on 2022–25 while σ_ATM² − RV is t −0.39 (`killed/F3-000005.md`), and the
wing-minus-ATM premium difference is t 8.6 on 2022–25 (debate 6 R3) — but the tradable band's own premium was t 1.35 on
2022–25 and t 0.47 with close-to-close RV (debate 6 R3). The re-open claim is narrow: priced at the NBBO mid on the
strikes the book can actually SELL (bid > 0), the band premium is larger than the trade-close measurement showed.
Unverified claim (labelled): trade closes of OTM SPX-root strikes are biased low against the 16:15 ET quote mid because
the last print of a deep put is often a sell at the bid hours before the close.

**exact_change (single logical change: the F3-000006 G0 book with every option price, qualification and fill taken
from the cbbo NBBO instead of trade prints; constants fixed now):**

1. *Universe and cycles.* `options_daily` / `options_quotes_marks` contracts with root `SPX`. T_k = the next SPX-root
   expiry after D_k, read from the table; D_1 = 2020-01-17, D_k = T_{k−1}, last T = 2025-06-20: 65 cycles (as debate 6).
   E_k = the next NYSE session after D_k (a purchased cycle day by construction).
2. *Decision* at D_k + 1 00:00:01 UTC (the engine event after the D_k daily rows become visible; the D_k 16:15 ET close
   sample is visible since 16:15:01). Inputs: the D_k close samples (bid, ask) of every T_k contract, the
   `options_daily` rows dated ≤ D_k (volume for ADV), the SPX 1-minute bars up to D_k 16:00 ET. S_D = SPX last RTH bar
   close of D_k. Forward F_D = K_a + m_C(K_a) − m_P(K_a), m = close-sample mid (bid + ask)/2, at the listed strike K_a
   nearest S_D whose put AND call both have bid > 0 (r = q = 0, ASSUMED; none within ±2 % of S_D → F_D = S_D, counted).
3. *Tradable strike* (replaces F3-000006 item 3). A strike qualifies for a SHORT leg on D_k iff its OTM contract (put
   below F_D, call at/above) has a D_k close sample with bid > 0, AND its engine ADV — mean volume of its last 20
   `options_daily` rows dated ≤ D_k (= the ADV the engine computes for a fill on E_k: rows dated before the fill date) —
   is ≥ 10 × the lots assigned. A strike qualifies for a TAIL (long) leg iff it has a D_k close sample with ask > 0 and
   the same ADV rule. No print on D_k is required.
4. *Short strip* (unchanged): band [0.80 F_D, 1.10 F_D], equal grid in 1/K with c = 0.01 / F_D, 1 lot per target,
   nearest qualifying strike within ±1.5 c, same-strike targets add lots (ADV re-checked), unassigned targets dropped
   and counted.
5. *Tail strip* `tail_hedge` (unchanged rule, new qualification): long puts continuing the grid below 0.80 F_D,
   n_p = h × the short put lots assigned (h = 1), qualifying strikes in [0.60 F_D, 0.80 F_D), overflow to the nearest
   strike with spare ADV capacity, unassigned lots counted. Not delta-hedged.
6. *Fills (engine quote fills).* Every option order is a market order submitted at the decision event; the first fill
   opportunity is the E_k 09:31 ET open sample: sells fill at the bid, buys at the ask, cost = real half spread +
   `sqrt_toth` impact on the mid premium (ADV and sigma from rows dated before E_k) + 1.30 USD fees per contract-side,
   costs-1.2.0. **A short leg whose E_k open sample has bid = 0 is not sold:** the engine makes the sell wait
   (`no_bid`) and the strategy cancels every option order still unfilled at its first event after 09:31:01 ET on E_k
   (counted per leg kind). Orders rejected by the engine (`no_adv`, `participation_cap`) are counted, never re-sent.
   Hence no option fill can be a proxy fill (count reported; expected 0). Held to the SET: payoff from `index_daily`
   `SPX.SET` of T_k (engine expiry rule). No early exit.
7. *Marks* (engine): E_k close-sample mid (ask/2 if bid = 0), the trade close on every other session (carried when the
   strike does not print), the SET payoff on T_k.
8. *ES delta hedge* `hedge` (unchanged): `ES.c.0` 1-minute; at the bar labelled 16:00 ET of every session from E_k to
   the session before T_k (engine: decision visible 16:01:01, fill at the 16:02 ET bar open), target
   −round(2 · Σ_short legs sign · position · δ_BS(S_t, K, τ_t, σ_leg)), S_t = SPX 16:00 ET bar close, σ_leg = the
   leg's Black–Scholes IV of its latest `options_daily` close dated < t (first session: the E_k open-sample fill-day
   mid's IV is NOT used — only rows dated ≤ D_k), trade when |target − held| ≥ 1; target 0 at the session before T_k.
   The tail strip's delta is excluded. Only legs the engine actually filled (ctx.position) enter Δ.
9. *Grid (n_configs = 3):* **G0 = CANDIDATE** (h = 1); **G1** h = 2; **G2** = G0 flat in cycle k (no option, no ES)
   when σ²_band,D − 252 · HAR4_D ≤ 0, σ²_band,D = KNS eq. (23) over the qualifying band strikes at the D_k close-sample
   mids (band edges as ends, −(F/K₀ − 1)², / τ_D), HAR4_D = the registered F1-000002 rolling log-HAR forecast made at
   D_k 10:00 (`vrp_options_lib.har_forecast`).
10. *Costs:* costs-1.2.0 as the engine charges (quote fill: half spread × `quote_half_spread_mult` 1.0 + sqrt impact +
    fees; proxy rule on an unquoted day; ES 10.8 USD per contract-side). The D2 2× / 3× legs multiply every cost term
    (half spread, impact, fees, ES) — the judge's D2 convention.
11. *Size and turnover (claims):* 1 lot per target; ≈ 35 short + ≈ 26 tail contracts a cycle at h = 1 (debate 6 R3:
    2,272 short and 1,690 tail orders over 65 cycles); ≈ 720 option sides/yr (h = 1), ≈ 1,030 (h = 2); ES ≈ 530 sides/yr
    (debate 6 R3: 534).

**expected_rubric_move (claims, written before any number of this re-open):** honestly weak. The Proposer's prior is
that K1 FAILS again: the old line was t 1.35 (chain RV) and 0.47 (close-to-close RV) on 2022–25, and a mid-vs-close
repricing of the band strikes moves σ²_band by a few percent of itself (median band/all capture 0.894), not by the
≈ 0.004–0.006 of annual variance a t of 2 on 42 cycles needs. If K1 passes: D2 net SR ≥ 0.70 / 0.3 / > 0 at 1× / 2× / 3×
(m₀ ≥ 3), weekly alpha t ≥ 2 on 2020–25 and 2022–25, DD10 ≤ 15 % with the tail strip ≥ 25 % of the main book's worst-day
loss. Expected to worsen versus the proxy: tail-strip cost (deep wings: the memo's < 0.80 K_atm bucket has a median half
spread wider than the 2 %-of-premium proxy) and the 2020-03 and 2025-04 cycles (the same path).

**falsification:** the Critic's R2 rules, applied verbatim. The Proposer's own pre-commitment: KILL if the premium on the
book's own sold strikes at quote mids is below NW t 2 on 2022–25 or ex-2020-03 against EITHER the chain RV (debate-6
object) or the close-to-close RV (the hedge's); or G0's engine net SR at 1× < 0.70; or the weekly alpha t < 2 on either
sample. The cheapest test is K1: no engine run, `Store.as_of` reads of `options_quotes_marks` + SPX bars only.

**cost_version:** costs-1.2.0, `configs/costs.yaml` sha256 = `CostModel.config_hash` =
`982f37829bb37586bc25ffa2c45cb8baa45ed3dfe41c9a7bcf7727bb031427b7` (quote fills on cycle days, proxy elsewhere; ES block
= costs-1.0.0). INFRA-B-000009 (in flight) will raise the unquoted-day proxy floor to 2 ticks (costs-1.3.0); a book with 0
proxy fills is unaffected.

**budget:** 3 scored trials if SUBMIT (G0 candidate; G1, G2 grid; n_configs 3) from the F3 budget (30, 0 spent). No trial
before the human signs options into the tradable set (docs/05 decision 2).

**prior_art:**
- `killed/F3-000006.md` (this card's own kill, 2026-11-13): same book on trade prints and the 2 %-premium proxy; KILL
  no-mechanism (K1 t 1.35 on 2022–25), BLOCKED on data K0-b (tail strip incomplete 26 %) and K0-c (20 % / 35 % carried).
  Difference: quote-based qualification, NBBO fills, premium at mids (above). Dead-on-that-data list respected: no band
  or entry-day change.
- `killed/F3-000005.md` (ATM/25-delta strangle + σ_ATM 10-delta put): the premium is not at the money (t −0.39); this
  card keeps that card's ATM control line.
- `killed/F3-000007.md` (KNS static skew, same panel as F3-000006): skew premium confirmed (t −4.44) but hedged gross ≈ 0;
  its cycle P&L correlated −0.48 with F3-000006 — not a hedge for this book, not used.
- `killed/F1-000003.md`: its Stage-1 HAR4 forecast is G2's gate (unchanged from F3-000006).

## Sources

[S1]–[S3] as in `hypothesis_F3-000006.md` (grades unchanged). Infra: `docs/infra/store.md` INFRA-A-000012,
`docs/decisions/2026-11-13-options-quotes-layout.md`, `docs/infra/engine.md` "Options: quote fills", `configs/costs.yaml`
costs-1.2.0. Calibration memo: harness-eval-dev `docs/decisions/2026-11-13-cbbo-calibration.md` (judge side, read-only,
cited not copied).
