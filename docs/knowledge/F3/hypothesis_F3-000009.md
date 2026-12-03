# Hypothesis card F3-000009 — SET-eve premium: sell the expiring SPX-root monthly's near-the-money puts at the last trading session's open, ES-hedged, held to the SOQ

**R1 card. Committed before any number is computed from the store for this card (Red Team P3 rule).** Task RSI-PANEL-001
(Phase 2 debate panel on the sweep-3 pool, run_e17ea14a45fa), debate B; no ledger slot, no score, no engine, no evaluator.
Source card: `research/2026-11-13-sweep-3/README.md` POOL-READY-ON-OWNED-DATA rank 2 (placeholder F3-OPT-E). Everything
from "The 8 fields" on is fixed at this commit; the Critic's R2 KILL rules follow in their own commit
(`debate_2026-11-13_F3-000009.md`); the R3 script is written only after both. Every later number is a `Store.as_of`
stand-in (snapshot `c596a2d136de…`, as-of ≤ 2025-06-30 23:59:59 UTC) and UNVALIDATED (CLAUDE.md rule 6).

## Changes against the sweep's placeholder (made by the Proposer at R1, before any number)

1. **"Thursday" = the last session before the SET date (H_k), "Wednesday" = the session before it (W_k).** Good-Friday
   months settle on Thursday, so the root's last trading day is then a Wednesday (R-Micro-001: root options stop trading
   the business day before expiry).
2. **Hedge deltas use W_k information only.** The H_k `options_daily` row is visible at H_k + 1 00:00:01 UTC (A13
   ASSUMED, DATA.md), i.e. after the 16:02 re-hedge; the re-hedge therefore uses each put's W_k-close IV with the 16:00
   SPX bar. The placeholder left this open.
3. **Grid: G0 (puts) and G1 (put + call straddle band), budget 2** (the owned window affords ≈ 4 trials project-wide at
   SR 0.5 and the panel has two cards).
4. **The owned test is on trade prints; a SUBMIT needs quotes on H_k.** F1-000003r's clause names "real quotes"; owned
   cbbo covers S_k and N_k only, not H_k. The verdict rule (R2) must treat a full pass as conditional on DATA-MEMO M3
   (H_k cbbo, ≈ 31 USD quoted, nothing bought).

## Reopen conditions this card answers (quoted verbatim from the failure library)

| record | clause (verbatim, abridged with "…" only) | how this card meets it |
|---|---|---|
| `killed/F3-000005.md` | "… a successor must pre-register the premium line on its OWN short strikes (skew-inclusive, e.g. the VIX^2 / variance-swap object or per-strike IV - RV) and pass it at NW t >= 2 on 2020-25 AND 2022-25 before any book; AND its tail cap is not bought at the same skew it sells …; AND fills are pre-registered at the engine's daily-row rule (the eligible row's open), sized inside the 10 % participation cap …" | K1 is the hedged seller P&L of the sold puts themselves (own strikes, premium − SET payoff − hedge), NW t on 2020–25 AND 2022–25; fills at the H_k row's open (the eligible row after the W_k decision) with ADV ≥ 10 per lot; no cap is bought (tail control = size and a one-session hold; D9 decides) |
| `killed/F1-000003.md` (F1-000003r) | "Retry only with a different payoff whose gross on 2022-25 is positive at 0x on real quotes BEFORE any forecast mapping is attached …, and with cost lines that include the engine's sqrt impact." | different payoff (one session + one night to the SOQ, not a cycle-length ATM straddle); no forecast; sqrt impact in the cost line. **Not met: "real quotes"** — the owned test is on H_k trade prints; quotes need DATA-MEMO M3. Hence a full pass can only be "SUBMIT-READY conditional on M3", never a prereg on prints |
| `killed/F2-000006.md` | "… or the expiring contract's own SOQ print becomes tradable in the engine (an SPX SOQ series for the final settlement, so the long leg can be held into the settlement itself …)" | the SOQ is now the option payoff (`SPX.SET`, engine expiry rule); F2-000006 was an ES-drift event, this is option variance — different object, the clause's own reopen route |
| `killed/F3-000006.md` (F3-000006r) | "(c) quotes on every session of the cycle if any daily-path line is to be read" | no daily-path mark: the hold is one session + one night ending in the payoff; no intermediate mark exists |

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F3-000009

**mechanism (PRIMARY sources only):** Same payer as F3-000008 at the shortest maturity. Delta-hedged SPX option returns are
negative overnight (Muravyev & Ni 2020 JFE, abstract; R-Papers-021, PRIMARY for the sign; its "−2.6 %/night for
short-dated" magnitude is WEAK and not used); closed-market variance is over-priced (Jones & Shemesh 2018 JF; R-Papers-022,
PRIMARY); dealers price the inventory risk of periods they cannot hedge (Terstegge 2025 WP; R-Papers-023, PRIMARY). The
last night of an AM-settled root monthly ends in the opening auction (SOQ) after the options have stopped trading (Cboe
SPX specifications; R-Micro-001, PRIMARY): from H_k's close the holder of the expiring put cannot trade it again, and the
payoff is fixed by `SPX.SET`. Who pays: holders of expiring near-the-money puts who keep them into the SOQ (hedgers rolling
late, or holding the settlement exposure deliberately) pay the dealer for an unhedgeable overnight gap.

**exact_change (single logical change: one strategy config, no engine change; every constant fixed now):**

1. *Calendar.* S_k = the k-th SPX-root monthly SET date with an `SPX.SET` row, 2020-01-17 … 2025-06-20 (66); T_k = the
   root expiry on S_k; H_k = the last session before S_k; W_k = the session before H_k.
2. *Decision (W_k row information, visible H_k 00:00:01 UTC).* X_W = SPX last RTH bar close of W_k; F_W = put–call parity
   forward from the W_k `options_daily` closes at the strike nearest X_W with both a put and a call row (within ±2 % of
   X_W), else X_W. Candidate set C_k = every T_k put with K ∈ [0.97 F_W, 1.00 F_W] that has a W_k row (close > 0, so a
   finite own IV σ_K from the W_k close, τ from W_k 16:00 ET to S_k 09:30 ET / 365, r = q = 0) and engine ADV (mean
   volume of its last 20 rows dated ≤ W_k) ≥ 10 × L. L = 1 lot per strike, equal weight.
3. *Sale.* Each candidate is sold at the `open` of its H_k row (the engine's daily-row rule: the eligible row after the
   decision). No H_k row → not filled (the order expires with the contract). Held to the SET: payoff max(K − SET_k, 0) ×
   100 per lot (no closing trade, no closing cost).
4. *ES hedge (tag `hedge`).* At the H_k 09:31 ET SPX bar: Δ_K = BS put delta at F = F_W · (SPX_{09:31} / X_W), σ_K,
   τ to S_k 09:30; target short round(2 · L · Σ |Δ_K|) ES, filled at the close of the next ES 1-minute bar. Re-hedge at
   the H_k 16:00 ET SPX bar with the same σ_K (W_k information; the H_k row is not visible before H_k + 1 00:00:01 UTC),
   filled at the 16:02 ET bar. Flat at the ES bar after S_k 09:31 ET (if the held ES contract expires on S_k and has no
   bar then, it is settled at `SPX.SET`, its final settlement).
5. *Costs.* costs-1.3.0 SPXO daily-row proxy (bucket `rth_open`): half spread = max(2 ticks, 2 % · premium) × 100 per
   lot, premium = the H_k row's close (engine convention), tick 0.05 below 3.00 and 0.10 at or above; sqrt_toth impact
   Y = 1 with ADV and σ (20 closes, floor 0.05) from rows dated before H_k; fees 1.30 per lot; one side only. ES per
   costs-1.3.0.
6. *Grid (n_configs = 2):*
   - **G0 = CANDIDATE**: items 1–5 (puts in [0.97, 1.00] F_W).
   - **G1**: G0 plus the T_k calls in [1.00, 1.03] F_W under the same rules (a near-the-money short strangle/straddle
     band), deltas netted in the same ES hedge.
7. *Expected turnover:* ≈ 10–30 puts per expiry × 12 ≈ 120–360 option sides/yr (one side each); ES ≈ 3 trades per
   expiry. Diff ≈ 60–90 lines, no engine change.

**expected_rubric_move (claims, before any number):** K1 — the seller's delta-hedged P&L of the sold puts, from the H_k
open print to the SET payoff, is positive at NW t ≥ 2 on 2020–25 and 2022–25 (gross, 0×); the night-only version (from
the H_k close print) is positive. D2: the 2-tick floor on cheap one-day options and 2 % of premium is the binding cost; the
claim is net cycle SR ≥ 0.5 / 0.3 / > 0 at 1× / 2× / 3×. D6, D10 (12 events/yr) and D9 (one-night gap risk, 2020-03,
2025-04) expected to bind. The hold contains H_k's session, the buyer's positive leg per R-Papers-021 — a source of
weakness the card states rather than hides. Could worsen nothing scored (N = 0).

**falsification:** the Critic's pre-committed KILL rules (R2) applied verbatim by `scripts/f3_000009_seteve.py`
(`Store.as_of` only). Proposer's own pre-commitment: KILL if the hedged seller P&L from the open print is not positive at
NW t ≥ 2 on both 2020–25 and 2022–25, or the night-only P&L is not positive on 2020–25, or the net cycle SR at 1× < 0.5.

**cost_version:** costs-1.3.0 (`configs/costs.yaml` sha256 `5754da9fb37210668e78b7e6c6b3b207cd017d7357e0107e30be70bcb04b0575`).

**budget:** 2 scored trials if SUBMIT (G0 candidate; G1 grid). 0 spent.

**prior_art:** nearest killed id **F3-000005** (same root, ATM short premium held to the SET over a whole cycle; dead:
σ²_ATM − RV t −0.39; clause quoted above, met by K1 on the own strikes over the hold), also F1-000003r (ATM straddle held
to the SET, gross negative on quotes; its "real quotes" clause is NOT met on owned data — stated), F2-000006 (SOQ event as
ES drift). Difference: one session + one night ending in a payoff fixed by the SOQ, no intermediate mark, no cycle-length
variance; the premium claimed is the closed-market one, not the monthly VRP that F3-000005 failed to find at the money.

## Sources

- [R-Papers-021] Muravyev & Ni (2020), JFE — PRIMARY (sign only).
- [R-Papers-022] Jones & Shemesh (2018), JF — PRIMARY (abstract).
- [R-Papers-023] Terstegge (2025), WP — PRIMARY (mechanism: unhedgeable inventory periods).
- [R-Micro-001] Cboe SPX contract specifications: root stops trading the business day before expiry, settles to the SOQ — PRIMARY.
- [R-Regime-002] Cboe 2023: 0DTE share of SPX volume > 40 % (2022) → liquidity migrating from the root (K0 risk) — PRIMARY.
- Project records: `killed/F3-000005.md`, `killed/F1-000003.md`, `killed/F2-000006.md`, `killed/F3-000006.md`,
  `docs/infra/engine.md` (daily-row fills, costs-1.3.0 proxy), `DATA.md`.

## Implementation plan

Written in R5 only if the verdict is SUBMIT (conditional on M3 quotes, see change 4).
