# Hypothesis card F3-000007 — static skew premium: capped risk reversal at own-IV deltas, front SPX monthly, ES delta hedge, held to the SET

**R1 card. Committed before any number is computed from the options data for this card (Red Team P3 rule).** Task
F3-PANEL-005, debate B (family F3, debate 7), Phase 1: no ledger slot, no score, no engine, no evaluator. Everything from
"The 8 fields" on is fixed at this commit; the Critic's R2 KILL rules follow in their own commit; the Phase 2 script is
written only after both. Every later number is a `Store.as_of` stand-in (snapshot `07f15f015d78…`, as-of 2025-06-30
23:59:59 UTC) and UNVALIDATED (CLAUDE.md rule 6).

## Reopen conditions this card answers

| record | clause | how this card meets it |
|---|---|---|
| `killed/F3-000005.md` (a) | premium measured on the book's OWN short strikes, skew-inclusive | the pre-registered mechanism line is the KNS skew-swap excess return xs = rskew/skew − 1 on the cycle's own ladder (implied skew from the D_k strip, realised skew from the daily path), the object whose static form the book harvests |
| `killed/F3-000005.md` (b) | the cap is not bought at the same skew it sells; no one-vol delta strike | every strike is located by its OWN implied vol (the delta of each listed strike from its own D_k close), so a "5-delta" put is a 5-delta put under the smile; the cap is further OTM than the short put |
| `killed/F3-000005.md` (c) | engine fill rule, inside the 10 % ADV cap | fills at the `open` of the first row on/after the first session after the SET; a strike qualifies only with ADV ≥ 10 × lots |
| brief / F3-000005 record | "any daily-rebalanced skew swap is explicitly dead" (R-Papers-020: daily rebalanced skew ≈ variance, corr 0.897) | the options are never rebalanced: static KNS §4.4 strategy (buy OTM call, write OTM put, short forwards to delta-neutral, hold); only the ES hedge moves |
| sibling F3-000006 (this panel) | duplicate risk (both are short the put wing) | a Critic line: corr of the two books' cycle P&L ≥ 0.9 = duplicate, keep the better one |
| R-Papers-019 | front expiry; hedge the realised-variance tail with a convex claim | front monthly; the cap is a long deep OTM put of the same expiry, unhedged |

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F3-000007

**mechanism (PRIMARY):** Kozhan, Neuberger & Schneider (2013) [S1]: implied skew in one-month S&P 500 options
(s = 3(v^E − v^L), eqs. (13)–(14), (23)–(24)) overstates realised skew (floating leg Σ 3 δv^E (e^r − 1) + h(r), eq. (16)):
skew swap excess return xs = rskew/skew − 1 averages −42.09 % a month (median −68 %; 1996–2012); in the STATIC form —
writer buys OTM calls, writes OTM puts, shorts forwards to delta-neutral, holds to expiry (§4.4) — the skew premium
survives hedging variance and market: xs_stat = −0.331 + 1.023 xv_stat + 16.59 xm, constant t −5.65 (Table 8), and the
static skew and static variance swaps correlate only 0.31 (Table 7) — the static book is NOT the variance premium again.
Who pays: buyers of crash protection relative to upside (put-skew demand beyond the return–volatility asymmetry, which
accounts for the other half of implied skew). The store's skew-inclusive premium (VIX² − RV t 4.00 ex-2020-03, ATM t −0.39;
F3-PANEL-004 R4) says the put wing is rich on 2020–25; this card sells the put wing against the call wing instead of
against realised variance.

**exact_change (single logical change: the option book is a static risk reversal at own-IV deltas, capped by a further OTM
put; all constants fixed now):**

1. *Universe and calendar.* As F3-000006 items 1–2: SPX-root monthlies, D_1 = SET 2020-01-17, D_k = T_{k−1}, 65 cycles to
   the 2025-06-20 SET; S_D, F_D (put–call parity at the strike nearest S_D, else S_D), τ to T_k 09:30 ET.
2. *Own-IV delta.* For every listed strike of T_k with a row (volume > 0) on D_k: σ_K = Black–Scholes IV of its D_k close
   (F_D, τ, r = q = 0), δ_K = BS delta at σ_K. Qualifying = a print on D_k, a finite σ_K and engine ADV (mean volume of the
   last 20 rows up to D_k) ≥ 10 × L.
3. *Legs (L = 4 lots each, G0):* short L puts at the qualifying put with |δ| nearest 0.25; long L calls at the qualifying
   call with δ nearest 0.25; long L puts (the cap, tag `tail_hedge`) at the qualifying put with |δ| nearest 0.05 and strike
   below the short put. A leg whose nearest qualifying |δ| is more than 0.05 from its target (cap: outside [0.02, 0.08])
   makes the cycle skipped (flat, counted; a data line).
4. *Fills.* Decided at D_k + 1 00:00:01 UTC; each leg fills at the `open` of the contract's first row on/after E_k (first
   session after D_k), at most 3 rows within E_k … E_k + 4 sessions. A cycle in which any leg has no row in its window is
   skipped in the stand-in (flat, counted, a K0 data line); the engine cannot see that in advance, so the Implementer's
   rule (if SUBMIT) is that an unfilled cap cancels the cycle and an already filled leg is closed at its next row's open —
   the count tells how often that path exists. Held to the SET (payoff from `SPX.SET` of T_k); marks at each leg's
   `close`, carried and flagged on days without a row.
5. *ES hedge (tag `hedge`).* Inception: at the 09:30 ET `ES.c.0` bar of E_k the strategy targets −round(2 · L · (δ_put,short
   + δ_call)) (own-IV deltas from D_k: the risk reversal is long delta), filled at the next 1-minute bar; then each session t
   from E_k to the session before T_k at 16:00 ET: Δ_t from the short put and the long call (BS at S_t, each leg's IV from
   its last row dated < t), target −round(2Δ_t), trade when off by ≥ 1 contract, fill at the 16:02 ET bar; flat at the last
   session before T_k. The cap's delta is excluded (convex tail hedge, unhedged).
6. *Grid (n_configs = 3; each member counts into the project-wide N):*
   - **G0 = CANDIDATE**: short 25Δ put, long 25Δ call, long 5Δ put cap (L = 4), ES hedge.
   - **G1**: G0 without the cap (the uncapped static KNS writer; it exists so that the cap line is paid for, not a free
     diagnostic; it cannot pass D9 without a tag unless its own tail is controlled).
   - **G2**: G0 with the cap at 10Δ (target |δ| 0.10, window [0.07, 0.13]): a tighter, dearer cap.
7. *Costs.* costs-1.1.0 SPXO incl. the engine's sqrt impact, as F3-000006 item 9; ES 10.8 per side.
8. *Expected turnover:* 3 legs × 4 × 12 = 144 option sides/yr; ES ≈ 150–300 sides/yr (inception ≈ 4 ES, a 1 % move shifts
   the hedged risk reversal by ≈ 0.5–1 ES at L = 4 because the put and call gammas largely offset).

**expected_rubric_move (claims, before any option number of this card):** K1 — the KNS xs on the cycle ladder is negative,
NW t ≤ −2 on 2022–25 and ex-2020-03 (published mean −42 %, median −68 %); D2 net SR ≥ 0.70 / ≥ 0.4 / > 0 at 1× / 2× /
3× on 2020-01..2025-06 (published static hedged premium ≈ 1.4 SR gross on mids; three legs at 2 % of premium + fees);
beta: weekly alpha t ≥ 2 on 2020–25 and 2022–25 (static KNS: the market loading is explicit, 16.59, and the ES hedge
removes the first-order part); D9: DD10 ≤ 15 % with the cap (expiry loss bounded by (K_sp − K_cap) · 100 · L − credit);
D10 ≥ 4/6 years; duplicate: cycle-P&L corr with F3-000006 G0 < 0.9 (KNS static corr 0.31). May worsen: K1's realised
skew needs the daily v^E from non-synchronous closes (noisy, R-Options-001 §2(f)); the 2020-04/2020-11/2024 rallies (the
long call pays, the risk reversal earns in rallies too, so beta is convex).

**falsification:** the Critic's pre-committed KILL rules (R2) applied verbatim with `scripts/f3_000007_skew.py`. Proposer's
own pre-commitment: KILL if xs is not negative at t ≤ −2 on 2022–25 and ex-2020-03; or net SR at 1× < 0.70; or the cycle
P&L correlation with F3-000006 G0 ≥ 0.9 and F3-000006 is the better book.

**cost_version:** costs-1.1.0 (SPXO incl. sqrt impact; ES block).

**budget:** 3 scored trials if SUBMIT (G0 candidate; G1, G2 grid). 0 spent.

**prior_art:**
- `killed/F3-000005.md` — same instrument, same calendar, same hedge. Difference: the book is a risk reversal (short put,
  LONG call) at own-IV deltas, i.e. short skew with the variance exposure largely netted, not short a strangle (short
  variance at the money); the cap is a true 5-delta put.
- F3-000006 (this panel) — both are short the put wing; F3-000007 finances the put with a call instead of the variance
  strip, so its premium is the skew premium net of variance (KNS Table 8). Duplicate line in R2.
- `killed/F3-000002/3/4`, `F1-000001/2/3`, `F2-000001..9` — no VX, no forecast, no ES sizing; the ES leg is a delta hedge.

## Sources

- [S1] Kozhan, R., Neuberger, A. & Schneider, P. (2013), RFS 26(9) 2174–2203: eqs. (9), (13), (14), (16), (17), (23)–(28);
  Table 1, Table 7, Table 8, §4.4 static strategies. PRIMARY (accepted manuscript, `research/2026-11-12-sweep-2/R-Papers-020`;
  text re-read for this card from the sweep's pypdf extraction).
- [S2] Dew-Becker et al. (2017) for the hedge design (`R-Papers-019`).
- Project records as F3-000006.

## Implementation plan

Written in R5 only if the verdict is SUBMIT-plan; first open item: the human signature on the docs/05 decision 2
tradable-set amendment.
