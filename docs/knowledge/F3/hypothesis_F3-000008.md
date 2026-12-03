# Hypothesis card F3-000008 — SET-weekend variance premium: short delta-hedged OTM puts of the next SPX-root monthly over the closed weekend that follows each SET

**R1 card. Committed before any number is computed from the store for this card (Red Team P3 rule).** Task RSI-PANEL-001
(Phase 2 debate panel on the sweep-3 pool, run_e17ea14a45fa), debate A; no ledger slot, no score, no engine, no evaluator.
Source card: `research/2026-11-13-sweep-3/README.md` POOL-READY-ON-OWNED-DATA rank 1 (placeholder F3-OPT-D). Everything
from "The 8 fields" on is fixed at this commit; the Critic's R2 KILL rules follow in their own commit
(`debate_2026-11-13_F3-000008.md`); the R3 script is written only after both. Every later number is a `Store.as_of`
stand-in (snapshot `c596a2d136de…`, as-of ≤ 2025-06-30 23:59:59 UTC) and UNVALIDATED (CLAUDE.md rule 6).

## Changes against the sweep's placeholder (made by the Proposer at R1, before any number)

1. **Strike band anchored on the previous session's SPX close, not "F at the 09:31 sample".** The placeholder locates the
   band with the parity forward of the very sample the sale fills on; the engine never fills a decision on the sample it
   was taken on (docs/infra/engine.md "Quote fill": a decision on an open-sample event never fills on that sample). The
   decision is therefore taken on the previous session's information (visible S_k 00:00:01 UTC) and the band is
   [0.85, 0.97] × the SPX last RTH close of that session (one-month forward − spot is a fraction of one band step).
2. **Grid reduced to two members (G0, G1).** The placeholder's G2 (Fri close → Mon close, the published window) needs a
   quote fill at the 16:00–16:15 close sample, which ENGINE 1.3.0 does not do (INFRA-B change); it is not a member and is
   computed only as a labelled diagnostic. Budget 2 instead of 3 (the owned 5.5-year window affords ≈ 4 trials
   project-wide at a claimed SR 0.5 — sweep-3 `scripts/minbtl_out.txt` — and this panel has two cards).
3. **One ES re-hedge at the SET-day close sample**, so that the weekend leg is hedged at Friday's close exactly as the
   published object (Terstegge hedges at the Friday 16:00 mid and holds).

## Reopen conditions this card answers (quoted verbatim from the failure library)

| record | clause (verbatim, abridged with "…" only) | how this card meets it |
|---|---|---|
| `killed/F3-000006.md` re-kill (F3-000006r) | "dead on this data: the equal-1/K OTM strip of the SPX-root monthly over any band with a floor in [0.75, 0.88] F and a ceiling in [1.04, 1.15] F, sold at the E_k NBBO, h = 1 or 2, with or without the HAR4 gate, with any ES delta hedge at the daily close. Retry only with (a) a premium line on the book's own sold strikes that passes NW t >= 2 on 2022-25 against close-to-close RV on NEW data (an intraday/continuous hedge whose own realised variance is the object, or a longer sample), AND (b) a tail hedge that pays on rebound days (not a put strip), AND (c) quotes on every session of the cycle if any daily-path line is to be read." | **Not in the dead scope**: the dead object is a strip held a whole cycle (h counts cycles, payoff at the SET); this book holds one put set for ONE closed weekend (S_k 09:31 → N_k 09:31), entry and exit both on quoted sessions. (c) is met (no un-quoted session inside the hold: both ends are purchased cycle days, no daily-path mark is read). (a) is read by the Proposer as binding a retry of the strip's cycle premium; the Critic rules on it in R2 (open item 3 of the sweep). The card's own premium line (K1) is on its own sold strikes, at NW t ≥ 2 on 2022–25, measured over the closed period itself. (b): no put strip; G0's tail control is size, G1's is ONE far-OTM put strike (≈ 0.80 X) that must pass the effect test |
| `killed/F1-000003.md` (F1-000003r) | "Retry only with a different payoff whose gross on 2022-25 is positive at 0x on real quotes BEFORE any forecast mapping is attached …, and with cost lines that include the engine's sqrt impact." | different payoff (one weekend, OTM puts, not an ATM straddle to the SET); gross at 0× on cbbo mids on 2022–25 is a pre-registered line; no forecast leg; costs-1.3.0 quote fills incl. the sqrt impact |
| `killed/F3-000005.md` | "… a successor must pre-register the premium line on its OWN short strikes … and pass it at NW t >= 2 on 2020-25 AND 2022-25 before any book; AND its tail cap is not bought at the same skew it sells …; AND fills are pre-registered at the engine's daily-row rule (the eligible row's open), sized inside the 10 % participation cap …" | K1 is the delta-hedged return of the sold puts themselves, NW t on 2020–25 AND 2022–25; G1's cap is a single strike below the sold band (0.80 X vs [0.85, 0.97] X); fills are the engine's quote-fill rule (cbbo open sample: sell at bid, buy at ask — the successor of the daily-row rule on quoted dates, ENGINE 1.3.0), 1 lot per strike with ADV ≥ 10 |
| sweep-1 R-Papers-012 (DEAD-ON-CONSTRAINTS) | VIX Friday→Monday decay traded through VX | not a duplicate: the VX does not inherit the option weekend decay (sweep-3 C14); this book holds the options |

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F3-000008

**mechanism (PRIMARY sources only; magnitudes are published, gross, not store numbers):** Buyers of S&P 500 puts (hedgers)
pay option dealers for the equity-inventory risk dealers carry while they cannot delta-hedge; the weekend is the one
window in which neither equities nor SPX options trade (Cboe SPX specifications: RTH 09:30–16:15, curb to 17:00, GTH from
20:15 Sunday — R-Micro-001, PRIMARY). Delta-hedged OTM S&P 500 put portfolios returned −495.9 bp of the option price per
weekend (Fri 16:00 → Mon 16:00) after 2006 against −53.4 bp intra-week (Terstegge 2025 WP, Table I; DiD t 4.05, 1996–2023;
R-Papers-023, PRIMARY, working paper). Option returns are lower over non-trading periods, i.e. closed-market variance is
over-priced (Jones & Shemesh 2018 JF, abstract; R-Papers-022, PRIMARY) — a mispricing reading that predicts the same sign.
Delta-hedged SPX option returns are negative overnight and positive intraday (Muravyev & Ni 2020 JFE, abstract; R-Papers-021,
PRIMARY for the sign only). Why it persists: the weekend closure is institutional (the paper's natural experiment); the
payer is a hedger who keeps the put through the weekend because selling and re-buying costs two spreads.

**exact_change (single logical change: one strategy config, no engine change; every constant fixed now):**

1. *Calendar.* S_k = the k-th SPX-root monthly SET date with an `index_daily` `SPX.SET` row, 2020-01-17 … 2025-06-20
   (66 dates; Good-Friday weeks settle on Thursday); N_k = the next session (SPX RTH bars) after S_k = the purchased
   second cycle day; P_k = the session before S_k. Series: T⁺_k = the first SPX-root expiry after S_k (the next monthly).
2. *Decision (visible S_k 00:00:01 UTC, P_k information only).* X_k = SPX last RTH bar close of P_k. Candidate set C_k =
   every T⁺_k put with strike K ∈ [0.85 X_k, 0.97 X_k] whose engine ADV (mean volume of the contract's last 20
   `options_daily` rows dated ≤ P_k) ≥ 10 × L. L = 1 lot per strike, equal weight (size control, R-Peer-001).
3. *Sale (G0).* A sell order per candidate fills at the S_k open sample (`options_quotes_marks` `open`, first cbbo sample
   in [09:31, 09:35] ET) at the bid; a candidate with bid 0 there is not sold (cancelled after one opportunity — never
   carried to N_k). The sold set is U_k.
4. *ES hedge (tag `hedge`).* Each sold put's delta from its own Black–Scholes IV at the open-sample mid (r = q = 0; F =
   put–call parity forward from the open-sample mids at the strike nearest the SPX open-sample-minute bar with both bids
   > 0 within ±2 %, else that SPX bar; τ = calendar time to T⁺_k 09:30 ET / 365). Short puts are long delta, so
   the ES target is short round(2 · L · Σ_U |Δ_put|) contracts (SPX multiplier 100 / ES 50), filled at the close of
   the ES 1-minute bar after the sample minute. Re-hedge once at the S_k close sample (last cbbo sample in [16:00,
   16:15] ET, deltas from the close-sample mids, the same rule), filled at the next ES bar. ES flattened at the bar after
   the N_k open sample. The ES contract is the one held from inception (front quarterly by `ES.c.0` at inception).
5. *Buy-back.* Decision on the S_k close sample (16:15:01 ET) → each sold put is bought at the N_k open-sample ask.
6. *Costs.* costs-1.3.0 quote fill: half spread = the observed NBBO half spread (fill at bid / ask), impact = sqrt_toth
   Y = 1 on the mid premium with ADV and σ (20 daily closes, floor 0.05) from rows dated before the fill date, fees 1.30
   per contract per side; ES per costs-1.3.0 (half spread ticks by session bucket × 12.50 + 2.33 fees per side).
7. *Grid (n_configs = 2; each member counts into the project-wide N):*
   - **G0 = CANDIDATE**: items 1–6.
   - **G1**: G0 plus a cap (tag `tail_hedge`, unhedged): long ceil(|U_k| / 4) lots of the T⁺_k put whose strike is
     nearest 0.80 X_k among strikes with ADV ≥ 10 × qty, bought at the S_k open-sample ask, sold at the N_k open-sample
     bid. It exists only to answer D9 if G0's tail requires a hedge.
   - Labelled diagnostic (not a member, needs an INFRA-B quote fill at the close sample): the same set from the S_k close
     sample to the N_k close sample — the published Fri 16:00 → Mon 16:00 window.
8. *Expected turnover:* |U_k| ≈ 20–60 puts per cycle × 2 sides × 12 cycles ≈ 500–1,500 option sides/yr; ES ≈ 3 trades
   per cycle. Diff ≈ 80–110 lines (one strategy module + config), no engine change.

**expected_rubric_move (claims, before any number):** K1 — the equal-weight delta-hedged return of the sold puts is
negative for the buyer over the closed weekend (S_k close → N_k open) and over the G0 hold (S_k open → N_k open), NW t
≤ −2 on 2020–25 AND 2022–25 (published ≈ −5 % of the put's mid per weekend, close-to-close); the weekend leg is more
negative than the Friday-session leg on the same set (Terstegge's DiD; Muravyev–Ni intraday sign). D2: at 12 weekends a
year the cost line is the binding one — the claim is that a ≈ 5 % weekend decay on OTM puts that trade at a few percent
quoted spread survives one full spread (bid → ask) plus impact; net cycle SR ≥ 0.5 / 0.3 / > 0 at 1× / 2× / 3× is the
claim and the expected weak point. D6 (t ≥ 3) and D10 (top-5 ≤ 25 % at 12 events/yr needs SR ≈ 1.0, sweep-1 d10 null)
are expected to bind. D9: crash weekends — the premium IS crash compensation; 2020-03-20 → 03-23 is in the sample.
D7: MinBTL with the panel's N. Could worsen nothing scored (N = 0).

**falsification:** the Critic's pre-committed KILL rules (R2) applied verbatim by `scripts/f3_000008_weekend.py`
(`Store.as_of` only). Proposer's own pre-commitment: KILL if the closed-weekend delta-hedged return of the sold puts is not
negative at NW t ≤ −2 on both 2020–25 and 2022–25; or the G0 seller's net cycle SR at 1× < 0.5; or the weekend leg is not
more negative than the Friday-session leg.

**cost_version:** costs-1.3.0 (`configs/costs.yaml` sha256 `5754da9fb37210668e78b7e6c6b3b207cd017d7357e0107e30be70bcb04b0575`).

**budget:** 2 scored trials if SUBMIT (G0 candidate; G1 grid). 0 spent.

**prior_art:** nearest killed id **F3-000006r** (same root, same cbbo cycle-day quotes, OTM wing sold at the open-sample
bid, ES hedge; dead: sold-strike premium t 1.78 / 0.88 on 2022–25 against chain / close-to-close RV, net SR 1× −0.125).
Clause cleared: quoted in the table above — this is a different payoff (one closed weekend, not a cycle-length strip
held to the SET), so the "dead on this data" scope does not cover it, and (c) is met by construction. Also F3-000005
(ATM premium held to the SET, t −0.39), F1-000003r (ATM straddle on NBBO entries, gross negative), F3-000007 (static risk
reversal). Difference: the payoff is a single closed-market period whose own published premium (≈ −5 %/weekend) is an
order of magnitude larger per day than the cycle premium the strips tried to harvest across ≈ 20 nights and ≈ 20 positive
intraday sessions.

## Sources

- [R-Papers-023] Terstegge, J. (2025), "Intermediary Option Pricing", WP, Univ. of Michigan, Table I — PRIMARY (WP).
- [R-Papers-022] Jones, C. & Shemesh, J. (2018), "Option Mispricing Around Nontrading Periods", JF 73(2) — PRIMARY (abstract).
- [R-Papers-021] Muravyev, D. & Ni, X. (2020), "Why do option returns change sign from day to night?", JFE 136(1) — PRIMARY (sign).
- [R-Micro-001] Cboe SPX contract specifications (hours, AM settlement) — PRIMARY.
- [R-Peer-001] Israelov (2019), "Pathetic Protection", JAI — PRIMARY (qualitative; tail control by size).
- Project records: `killed/F3-000006.md` (incl. the re-kill), `killed/F3-000005.md`, `killed/F1-000003.md`,
  `docs/infra/engine.md` (quote fill, marks), `DATA.md` (132 purchased cycle days).

## Implementation plan

Written in R5 only if the verdict is SUBMIT.
