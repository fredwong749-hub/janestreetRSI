# Hypothesis card F3-000006 — model-free variance premium harvested on the wing: short 1/K²-weighted OTM strip of the front SPX monthly, tail strip below it, ES delta hedge, held to the SET

**R1 card. Committed before any number is computed from the options data for this card (Red Team P3 rule).** Task
F3-PANEL-005, debate A (family F3, debate 6), Phase 1: no ledger slot, no score, no engine, no evaluator. The numbers this
card quotes are from the closed record (F3-PANEL-004: `killed/F3-000005.md`, `debate_2026-11-12_F3-000005.md`, ledger seq
111) and the research sweep; no new option price has been read. Everything from "The 8 fields" on is fixed at this commit.
The Critic's R2 KILL rules follow in their own commit; the Phase 2 script is written only after both. Every later number is
a `Store.as_of` stand-in (snapshot `07f15f015d78…`, as-of 2025-06-30 23:59:59 UTC) and UNVALIDATED (CLAUDE.md rule 6).

## Reopen conditions this card answers

| record | clause | how this card meets it |
|---|---|---|
| `killed/F3-000005.md` do_not_retry_unless (a) | "the claimed premium is measured where the book is short … pre-register the premium line on its OWN short strikes (skew-inclusive, e.g. the VIX² / variance-swap object …)" | the book IS the variance-swap object: the short leg is the Carr–Madan / Bakshi–Madan replicating strip (weights ΔK/K²) over a strike band, and the pre-registered premium line (Critic K1) is that strip's own model-free implied variance minus realised variance |
| `killed/F3-000005.md` (b) | "its tail cap is not bought at the same skew it sells (the σ_ATM-struck '10-delta' put …)" | no strike is located by a one-vol delta. The short strip ends at a fixed moneyness floor (0.80 F); the tail strip is bought **below** the floor (0.80 F down to ≈ 0.67 F), i.e. strikes the short strip does not sell, held unhedged (R-Papers-019: the priced shock is the realised-variance jump, which only a convex claim hedges). Its cost is measured, not assumed, and is a Critic line |
| `killed/F3-000005.md` (c) | "fills pre-registered at the engine's daily-row rule (the eligible row's open), sized inside the 10 % participation cap" | every option fill is at the `open` of the contract's first row on/after the first session after the SET (engine "Options": decision on row D at D+1 00:00:01 UTC → eligible from the next row → its `open`); 1 lot per strike target and a strike qualifies only with ADV ≥ 10 × its assigned lots (no fill > 10 % ADV by construction) |
| `killed/F3-000005.md` (d) | D2 lines 0.70 / 0.3 / > 0 at 1× / 2× / 3× costs-1.1.0; K5/K8 of 7e57a02 | carried unchanged into the Critic's table (the brief); the cost line is costs-1.1.0 SPXO **including** the engine's sqrt impact on contract ADV (the engine's own 1× line), not the impact-free B proxy |
| `killed/F1-000003.md` nearest_alive | "the Stage 1 result (HAR4 encompasses the ATM implied level) as the forecast leg of an F3 wing book (F3-000006 …)" | grid member G2 gates the cycle on the strip's implied variance minus the HAR4 forecast (the registered F1-000002 forecast), the only forecast in the card |
| `killed/F3-000002/3/4.md` | options in the tradable set; payoff held to expiry; no term structure / slope / VX | SPX options held to the SET; no VX, no term-structure input; **the tradable-set amendment is NOT signed** (docs/05 decision 2): this debate can end at SUBMIT-plan, never at a trial |
| R-Papers-019 | hold the FRONT expiry; hedge the realised-variance tail, not the curve | front monthly only; the tail hedge is a deep OTM put strip of the same expiry; no second expiry |

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F3-000006

**mechanism (PRIMARY):** Carr & Wu (2009) [S1]: the 30-day S&P 500 synthetic variance swap rate — replicated from the
1/K²-weighted OTM strip, not from the ATM straddle — exceeds realised variance (100 × (RV − SW) −2.279, t −7.19;
ln(RV/SW) −0.594; alpha on the S&P return t −12.3; 1996–2003). Kozhan, Neuberger & Schneider (2013) [S2] eq. (9)/(23): the
fixed leg of the variance swap is v^L = 2 Σ Q(K_i)/K_i² ΔI(K_i) over OTM puts below and OTM calls above the forward; its
excess return xv = rv/v^L − 1 averages −22.25 % a month (1996–2012). Dew-Becker et al. (2017) [S3]: the premium is in the
FRONT claim and compensates the transitory realised-variance shock. Who pays: index-variance buyers (put buyers hedging equity
books, structured products). **The store already separated where it is on 2020–25 (F3-PANEL-004 R4, labelled diagnostic):**
VIX² − RV(E,T] is +0.0197 at NW t 4.00 ex-2020-03 and +0.0100 at t 2.13 on 2022–25, while σ_ATM² − RV is t −0.39
(−0.02 on 2022–25): the premium is in the skew-inclusive integral (the wings), and F3-000005 died because it was short the
ATM/25-delta region and long the 18–20-delta put. This card is short the integral itself over the strikes the store can
trade, and long only the far tail beyond them.

**exact_change (single logical change: the short leg is the model-free variance strip over a tradable band instead of an
ATM/25-delta strangle; all constants fixed now):**

1. *Universe.* `options_daily` rows with `option_root = SPX` (AM-settled monthlies; the set has no SPXW). Cycle expiry
   T_k = the next SPX-root expiry after D_k, read from the table's expiry dates (never computed). D_1 = the SET of
   2020-01-17; D_k = T_{k−1}; the cycle whose T is after 2025-06-30 is not entered (65 cycles, as F3-000005).
2. *Decision (information of D_k only; the D_k rows are available at D_k + 1 00:00:01 UTC).* S_D = SPX 16:00 ET RTH close
   of D_k. Forward F_D = K_a + C(K_a) − P(K_a) at the listed strike K_a nearest S_D with both a put and a call row on D_k
   (r = q = 0, ASSUMED; if no such pair within ±2 % of S_D, F_D = S_D, counted). τ = calendar days from D_k 16:00 ET to
   T_k 09:30 ET / 365.
3. *Tradable strike.* A listed strike of T_k qualifies for a leg on D_k iff the contract (put below F_D, call at/above F_D)
   has a row on D_k with volume > 0 (a print on the decision day) AND its engine ADV — the mean volume of its last 20 rows
   up to and including D_k (the ADV the engine will use for a fill on the next row) — is ≥ 10 × the lots assigned to it.
4. *Short strip (the fixed leg).* Band [0.80 F_D, 1.10 F_D]. Targets on an equal grid in 1/K: 1/K_j = 1/F_D + j·c for the
   puts (j = 0, 1, … while K_j ≥ 0.80 F_D) and 1/K_j = 1/F_D − j·c for the calls (j = 1, 2, … while K_j ≤ 1.10 F_D), with
   c = 0.01 / F_D. Because Δ(1/K) = ΔK/K², one lot per target IS the 1/K² weighting (≈ 25 puts, ≈ 9 calls per cycle).
   Each target is assigned to the nearest qualifying strike (in 1/K) within ±1.5 c; targets landing on the same strike add
   lots there (ADV ≥ 10 × lots re-checked); a target with no qualifying strike within ±1.5 c is dropped and counted (its
   weight is not moved further: "renormalised" = absorbed only by a neighbour within 1.5 c). Sell 1 lot per assigned target.
5. *Tail strip (tag `tail_hedge`).* Long puts below the band: targets continue the put grid, 1/K_j = 1/(0.80 F_D) + j·c,
   j = 1 … n_p where n_p = the number of short put lots actually assigned in item 4 (tail ratio h = 1: below the lowest
   tail strike the expiry payoff of the put side is flat, so the expiry loss of the book is bounded by construction),
   assigned to qualifying strikes in [0.60 F_D, 0.80 F_D) with the same rule; lots that find no strike within ±1.5 c go to
   the nearest qualifying strike in that range with spare ADV capacity (floor(0.1 · ADV) − assigned); lots still
   unassigned are counted (cap incomplete; a data line). The tail strip is **not** delta-hedged (convex realised-variance
   hedge, R-Papers-019).
6. *Fills (engine daily-row rule).* Every option order is decided at D_k + 1 00:00:01 UTC and fills at the `open` of the
   contract's first row dated on/after E_k = the first session after D_k (normally the Monday after the SET Friday), waiting
   at most 3 rows of that contract within E_k … E_k + 4 sessions (`max_wait_bars` 3); an order still unfilled is cancelled
   and counted. Zero-volume rows never fill. Held to the SET: payoff max(K − SET, 0) / max(SET − K, 0) from `index_daily`
   `SPX.SET` of T_k. No early exit, no roll, no stop. Marks: each leg's daily `close` (carried, flagged, on a day without a
   row).
7. *ES delta hedge (tag `hedge`).* Each session t from E_k to the session before T_k at 16:00 ET: Δ_t = 2 · Σ_short-strip
   legs sign · lots · δ_BS(S_t, K, τ_t, σ_leg), σ_leg = the leg's IV from its last row dated < t (first session: from D_k);
   target ES = −round(Δ_t); trade when |target − held| ≥ 1 contract; fill at the close of the `ES.c.0` 1-minute bar
   labelled last-SPX-RTH-bar + 2 min (16:02 ET); flat at the last session before T_k. The tail strip's delta is excluded.
8. *Grid (n_configs = 3; each member counts into the project-wide N):*
   - **G0 = CANDIDATE**: items 1–7 (tail ratio h = 1).
   - **G1**: tail ratio h = 2 (n_p = 2 × the short put lots; the expiry payoff below the tail is net long puts).
   - **G2** (the F1-000003 Stage-1 forecast as a gate): G0, but cycle k is flat (no option, no ES) when
     σ²_band,D − 252 · HAR4_D ≤ 0, where σ²_band,D is the band strip's annualised model-free implied variance on D_k (Critic
     K1 object) and HAR4_D the registered F1-000002 rolling log-HAR forecast of next-day 10:00→10:00 variance made at D_k
     (`vrp_options_lib.har_forecast`). No band, no threshold other than zero.
9. *Costs.* costs-1.1.0 `SPXO` as the engine charges a daily-row fill (`rth_open` bucket): half spread
   qty · max(1 tick, 2 % · premium) · 100 (tick 0.05 below 3.00, 0.10 at or above; premium = the row's close, the engine's
   quote convention) + fees 1.30 per contract-side + sqrt_toth impact Y 1.0 · max(own 20-row log-close vol, 0.05) ·
   √(qty/ADV) · qty · premium · 100. ES 10.8 per contract-side (costs-1.0.0 = 1.1.0 ES block). Held-to-SET legs pay one
   side. 2× / 3× multiply every option and ES cost term.
10. *Size.* 1 lot per target (the lot), ≈ 34 short + ≈ 25 long contracts a cycle at h = 1. At F = 5,000 one target carries
    c-weight ⇒ the strip's dollar gamma ≈ 100 / c = 5·10⁷ USD per unit squared return ⇒ ≈ 2 ES of delta per 1 % SPX move:
    the ES rounding leaves ≤ 0.5 ES unhedged.
11. *Expected turnover (the Critic holds the card to it):* ≈ 59 option contracts a cycle × 12 ≈ 710 option sides/yr at
    h = 1 (≈ 1,000 at h = 2); ES ≈ 300–500 sides/yr.

**expected_rubric_move (claims, written before any option number of this card):** K1 — the band strip's premium
σ²_band − RV(E,T] reproduces the VIX² diagnostic: NW t ≥ 2 on 2022–25 and ex-2020-03, mean > 0 on 2020–25, and the
tradable band captures ≥ 70 % of the all-printed-strike integral on the median cycle; D2 net SR ≥ 0.80 / ≥ 0.5 / > 0.2 at
1× / 2× / 3× costs-1.1.0 on 2020-01..2025-06 (arithmetic: per cycle the strip credit is ≈ σ²τ/(2c) · 100 USD ≈ 13 % of
F in index points, the premium ≈ 25 % of the credit (xv −22 %), option costs ≈ 2–3 % of the credit at 1×); D9 DD10 ≤ 15 %
with the tail strip carrying ≥ 25 % of the main book's loss on its worst 2.5 % days (§9.31); beta: weekly alpha over SPX
t ≥ 2 on 2020–25 and 2022–25 (the ES hedge removes first-order beta; the premium's ex-2020-03 alpha t on the free proxy is
3.74); D7 MinTRL with the series' own moments ≤ 5.5 y; D10 ≥ 4/6 years positive, top-5 ≤ 25 % (always in market). May
worsen: D9 in 2020-03 (the strip is the variance swap: a truncated short-variance loss of ≈ 2–4 years of carry is the
arithmetic before the tail strip pays); D2 at 3× (deep tail puts sit on the tick floor: 0.05 · 100 + 1.30 per contract).

**falsification:** the Critic's pre-committed KILL rules (R2, next commit) applied verbatim in Phase 2 with
`scripts/f3_000006_strip.py` (Store.as_of only). The Proposer's own pre-commitment: KILL if the band strip's premium is not
at NW t ≥ 2 on 2022–25 or ex-2020-03; or G0's net SR at 1× is below 0.70; or the weekly alpha t < 2 on either sample.

**cost_version:** costs-1.1.0 (`SPXO` block + ES block; the engine's sqrt impact included; ASSUMED, uncalibrated, no
bid/ask in the set).

**budget:** 3 scored trials if SUBMIT (G0 candidate; G1, G2 grid; n_configs 3). 0 spent. With debate B's card the project
N rises by 6; the 5.5-year D7 table (`research/2026-11-12-sweep-2/scripts/d7_arith_out.md`) allows ≤ 4 independent trials
at SR 0.5, ≤ 18 at 0.8.

**prior_art (nearest dead hypotheses and the stated difference):**
- `killed/F3-000005.md` (short 25-delta strangle + σ_ATM "10-delta" put, ES hedge, held to SET) — nearest. Difference: the
  short leg is the whole 1/K²-weighted strip from 0.80 F to 1.10 F (the variance-swap fixed leg), not two strikes at the
  money; the cap is a strip strictly below the short band (strikes the book does not sell), not a put inside it; fills at
  the engine's row open inside the ADV cap. If K1 fails here the wing story is dead too.
- `killed/F1-000003.md` (delta-hedged ATM straddle signed by the HAR4 gap) — the HAR4 forecast appears only in G2, as a
  gate on the strip's premium, not on the ATM level.
- `killed/F3-000002.md` V1 / `F3-000003` / `F3-000004` — no VX, no term structure, held to expiry.
- `killed/F1-000001.md` — the ES leg is a delta hedge whose standalone P&L must not be the edge (Critic line).
- 17 killed cards searched (F1 ×3, F2 ×9, F3 ×5); none is a strip/variance-swap book; F2-000001..9 are ES event books.

## Sources

- [S1] Carr, P. & Wu, L. (2009), RFS 22(3) 1311–1341. PRIMARY (`research/2026-11-12-sweep-2/R-Papers-016`).
- [S2] Kozhan, R., Neuberger, A. & Schneider, P. (2013), RFS 26(9) 2174–2203, eqs. (9), (11), (23), (25), (29); Table 1.
  PRIMARY (accepted manuscript text, `R-Papers-020`).
- [S3] Dew-Becker, I., Giglio, S., Le, A. & Rodriguez, M. (2017), JFE 123(2) 225–250. PRIMARY (`R-Papers-019`).
- Project records: `killed/F3-000005.md`, `debate_2026-11-12_F3-000005.md` (R4 item 2: the VIX² diagnostic), F1
  `killed/F1-000003.md` (main checkout eaab3b2; ledger seq 111), `R-Options-001` §2(a)–(b) (what daily closes cannot do:
  the traded grid is gappy and non-synchronous, missing wing rows bias the replicated variance DOWN), `docs/infra/engine.md`
  "Options", `docs/infra/costs.md`, `rubric_d_player_interface.md` §4 (D12 options rule), §9.31–9.33, §10.

## Unverified background (kept out of the mechanism)

- The OPRA daily close is the last trade of the UTC day; `open` can be a GTH print from the previous evening. A strip of
  ≈ 34 non-synchronous opens is not a quote-synchronous variance swap; the D12 decomposition is still exact (the judge marks
  each leg on its own closes).
- Pre-2023-03-28 OPRA rows are built from subsampled captures; the wing print count is a data line.

## Implementation plan (executed only on SUBMIT AND after the human signs the tradable-set amendment)

Written in R5 only if the verdict is SUBMIT-plan; its first open item is the human signature on the docs/05 decision 2
tradable-set amendment.
