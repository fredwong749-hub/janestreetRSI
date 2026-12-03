# BOOK-DESIGN — a registered volatility book, designed on paper (2026-11-22; revised 2026-11-22 under the coordinator's review)

Worker char (Spark task_51c284c14514; revision task_c930b12036fe), research and design only: no trial, no backtest, no
store read, no new statistic, no ledger append, no judge command, no code, no spending. Every number is from the record
(`research/2026-11-21-refocus/` 01–08, `docs/knowledge/`, `docs/infra/features.md` INFRA-A-000020, the F2-000012
dev-run RESULT, `docs/knowledge/F3/scripts/f3_000011_calendar_out.md`) or from the literature graded in
`research/*/R-*.md`; the arithmetic is closed-form or read off `scripts/dd_arith_out.txt` and `scripts/gate_arith_out.txt`
of the refocus deliverable. All PnL figures are UNVALIDATED (CLAUDE.md rule 6). No fact after 2025-06-30 is used.
Owner rulings of 2026-11-21 taken as given: (1) D3's V[SR] = 1/years, (2) a book may be registered as one candidate
with F2-000012 as a component, (3) T1 is stopped and a successor designed for the book. Coordinator review of
2026-11-22 (`docs/decisions/2026-11-22-book-design-review.md`): amendments A1–A11 applied (§9 lists each); rulings (b)
grid and (c) window applied; **rulings (a) component screens and (d) L3's clause reading are PENDING with the owner and
are not assumed anywhere**. Cards: `cards/`.

---

## 0. OWNER SUMMARY (one page, plain words)

**What the book is.** Two lines, each a different premium with a different payer, held in one account at equal risk:

1. **Pre-FOMC long ES, VIX-gated** (F2-000012, exists, scored on the dev judge: net Sharpe 0.76, in market 3 % of days).
2. **VX second-month contract against the SPX-option-implied forward variance** (the T1 successor): short the second
   VX contract when it is rich against the options forward, long when it is cheap, ES-hedged, one exit a month at the
   roll. The front-month version was stopped because its own entry test failed; the second contract is the one the
   mechanism predicts, and its return has never been measured — the entry tests in its card are on quantities nobody
   has seen.

A third line was designed — a **weekly SPXW at-the-money straddle sold Monday and held to Friday's PM settlement** —
and is **withdrawn before any test**: the coordinator's review pointed to the nearest measured quantity on the store
(the F3-000011 placebo: the short-dated ATM premium increment on 2,138 ordinary weeks 2010-23 is +0.6 bp of the index
gross, +4.3 before 2016, −0.6 after), and against the line's own cost of 10–20 bp a week its honest expectation is
below cost. Every at-the-money short-premium expression measured on the owned option quotes comes out that way; the
premium the record does find sits in the wings, and the wing card is blocked by a kill clause only the owner can
reopen. A fourth line (VIX-option vol-of-vol) stays in reserve: it needs a VIX-option engine and does not raise the
book's Sharpe at its likely correlation.

**What it should earn.** Expected book net Sharpe **0.5–1.1, central ≈ 0.85** (two lines at 0.5–0.7 each, near-zero
correlation). At the rubric's 10 % volatility: **5–11 %/yr, central ≈ 8.5 %**, median 15-year drawdown **≈ 20 %** (one
in twenty paths ≈ 34 %), a worst quarter of −12 to −18 %. To earn **40 %/yr** the same book must run at **≈ 47 %
volatility**: the median 15-year drawdown is then **≈ 96 %** — ruin is the median outcome; at the low end of the Sharpe
range the 40 % target needs 70 % volatility. 20 %/yr needs ≈ 24 % vol with a ≈ 48 % median drawdown. The 40 % goal is a
leverage decision, not a strategy decision, and the book does not change that arithmetic (03 §1).

**Honest chance of passing the frozen gate.** Of clearing D2, the corrected D3, D6, D7 and D10 together: **≈ 40 %** if
line 2 passes its entry tests (≈ 50 % that it does), **≈ 20 % overall**. Of passing **every** scored item including D4
and D9: **≈ 1 %**. D9 (a 15 % drawdown cap at 10 % vol) fails four of five honest Sharpe-1 books over 15 years, and D4
on the registered grid {book, line 1} has little power at the book's expected lead of 0.15 over line 1 (a FAIL there is
a statement about the test, not the edge). So: **probably not the whole gate; a one-in-five chance on the lines that
measure the edge.** What changes it: a declared deployment risk budget that reads the book's D9 at the owner's vol
target (ruling 7B, adopted in principle, not yet declared); a third line with a real premium, which on owned data means
the wing-strip card behind F3-000006r's clause (b).

**Time to a scored book.** 2–4 weeks of worker time if line 2 passes its entry tests: the feature adoption, one unscored
component screen, the book package, one frozen D gate. Three owner actions sit on the path: the **H2.1 freeze** (D3
variance rule plus the `families` line, reconciled by the coordinator), the **ruling that component screens may run
before registration** (without it line 2's entry test cannot be measured and the book cannot register), and the
**149 USD option-chain purchase** (approved, not made; without it line 2 is flat after 2023-12-29 inside the fixed
2010-06..2025-06 window and the lockbox cannot read it).

**Only the owner can decide** (§7, one line each with the recommendation): the H2.1 freeze; component screens before
registration (PENDING); the purchase now; whether the withdrawn third line's screen runs anyway as evidence, and its
kill-clause reading (PENDING); a deployment risk budget declared before the gate; the reserve line's timing; whether the
wing-strip card may be opened with size as its tail control.

**What changed in this summary under the review (and why):** the book is two lines, not three (A9: the third line's
honest expectation is below its cost bar); expected Sharpe central 0.95 → 0.85 and range 0.6–1.4 → 0.5–1.1; return at
10 % vol 6–14 % → 5–11 %; median drawdown 19 % → 20 %; the 40 %/yr volatility 42 % → 47 % and its drawdown 80 % → 96 %;
the edge-item chance 30 % → 20 % and the whole-gate chance "0 / ≈ 4 %" → ≈ 1 % (ruling (b): the two-member grid is
registered, so D4 is on merit again, at low power); time 3–5 weeks → 2–4 weeks (the option-engine trials leave the
path). Unchanged: the 10 % vol worst quarter, the D9 reading, the deployment-budget recommendation.

---

## 1. The lines

### 1.0 Selection logic

Four criteria from the brief: (a) evidence of positive net return on record or in the literature; (b) low mutual
correlation by mechanism and by time in market; (c) testable on owned data (DATA.md: ES 1-minute 2010-06..2025-06;
Cboe VX per-contract settles 2013-05-20..2025-06; `options_eod` SPX/SPXW/VIX/VIXW chains with bid/ask 2010-01..2023-12,
16:00 ET, no OI, vendor volume unreliable; `options_daily` SPX-root prints 2020-01..2025-06; `options_quotes_marks` on
132 cycle days; `index_daily` VIX family, SPX.SET, PUT/WPUT/BXM; `macro_events`; `rates_daily`); (d) cheap expression.

| candidate | (a) evidence | (b) correlation | (c) owned data | (d) expression | verdict |
|---|---|---|---|---|---|
| pre-FOMC VIX-gated long ES (F2-000012) | dev run net SR 0.76; record 0.76/0.78 | ≈ 0 to everything (3.2 % of days) | yes, 2010-06..2025-06 | exists | **Line 1** |
| T1 successor (VX second contract vs forward variance) | mechanism PRIMARY (Van Tassel 2020; Dew-Becker 2017); no return measured; K0 facts known | long/flat into stress by mechanism | yes, 2015-03..2023-12 (+2024-25 with the purchase) | feature exists; engine expresses VX + ES today | **Line 2** |
| short SPX premium to expiry, monthly SPX-root ATM straddle (T2) | P1 gross SR 1.22 on 2010-23 (22-session buy-back); **ATM premium 2020-25 t −0.39 (F3-000005)** | short vol | yes 2010-23 quotes | needs EOD quote fills | **blocked**: F3-000005's clause line is already measured as failing |
| weekly SPXW ATM straddle to the Friday PM settlement (this design's L3) | mechanism PRIMARY (Dew-Becker: shortest claims); weekly premium unsourced; **F3-000011 placebo increment +0.6 bp gross (A9)** | short vol; ρ ≈ 0 to L1, 0.2 to L2 | yes 2010-06..2023-12 | needs EOD quote fills + an SPX daily close | **withdrawn before any screen (A9)**: expected gross 1–8 bp of S a week vs cost 10–20 bp; K2 (m₀ ≥ 3) fails at any supported expectation; ruling (d) PENDING and moot unless the owner wants the screen as evidence |
| VIX-option vol-of-vol, VX band-hedged (T5) | hedged seller +0.98 %/month t 4.15 post-2016 (F3-000012); 2013-16 ≈ 0 | loses with short vol in spikes through its VX hedge (DD10 59 %): ρ 0.3–0.5 in tails | yes 2010-23 | needs the VIXO instrument pair | **reserve** (§1.5) |
| VX curve long/short, mid-curve carry | third-contract naked short net80 0.50, DD 31 %, skew −1.65; Dew-Becker: no premium beyond two months; slope rules banned (F3-000001 i) | short vol, mostly beta | yes | yes | **excluded** |
| short VX carry, ES-hedged, premium-state exit, cap (T4 / F3-000015) | hedged books net ≤ 0.28; on HOLD (F3-000003 a) | overlaps L2's short side | yes | yes | **excluded** |
| monthly put-write option leg, beta-neutralised | PUT 2011-23 7.1 %/yr, beta 0.45, intercept +1.1 pp; ex-beta 0.1–0.3 | short vol + beta | yes | yes | **benchmark only** |
| long-sample wing variance strip (sweep-4 M17) | VIX² − RV t 4.0 on 2020-25 (F3-000005): the premium sits in the wings; band strip t 1.35 on 2022-25 (F3-000006r) | short vol | yes 2010-23 chains | needs EOD quote fills | **BLOCKED-BY-SOURCE on F3-000006r (b)** (a tail hedge that pays on rebound days); the only short index-premium expression the record supports → owner question 7 |

### 1.1 Line 1 — F2-000012, verbatim (exists; no new card)

* **Object.** `src.strategies.f2_prefomc_vix_gate` CANDIDATE `{gate: median, window: 252}`: long 4 ES.c.0 from the open
  of bar m+1 on the NYSE day before a scheduled FOMC decision to the open of bar m−1 on the decision day, only when the
  VIX close two sessions before is at or above its trailing-252-session median. Constants frozen; `Order.tag "L1"`.
* **Evidence.** Dev judge D run (RESULT, 2026-11-21): net SR 0.762 / 0.733 / 0.703 at 1× / 2× / 3×; 59 of 120 meetings
  gated; 118 active days of 3,723; DD 9.5 % at 10 % vol; skew +12; HLZ t 2.93; top-5 54 %; 11/16 positive years;
  2010-15 SR 0.10, 2016-25 SR 0.98; 2024-25 21 bp a meeting. Mechanism Lucca-Moench 2015 (PRIMARY), HPWZ 2022. The
  frozen gate's record, when it exists, supersedes these numbers in the book card.
* **Expected net SR in the book: 0.5–0.9**, central 0.70 (the 15-year Sharpe SE is 0.26; the record's 0.76 is shrunk).
* **Correlation.** ≈ 0 to line 2 by time in market (3.2 % of days). Expected daily ρ 0.0–0.1.
* **Work needed.** None. Its ES lots net against line 2's ES hedge in the engine's single ES.c.0 position (§3, W6).
* **Most likely failure.** The post-2016 drift fades or a year has ≤ 1 gated meeting: the line contributes 0 at ρ 0.
  In a two-line book that leaves line 2 alone, which cannot pass D6 on its own (central 0.5 vs 0.77).

### 1.2 Line 2 — VX second contract vs. option-implied forward variance, monthly roll (card: `cards/hypothesis_L2-vx-second-fwdvar.md`; A1–A4 applied)

* **Object.** Registered feature `vx_fwdvar_dev_second` (INFRA-A-000020), z-scored on an expanding window (≥ 250 valid
  sessions). Weekly decision at the Monday 09:31 ET ES bar (F3-000015 R1). Enter SHORT **4** VX lots if z ≥ +1.0, LONG
  4 if z ≤ −1.0, when flat; **exit only at the roll-week decision** (the first ISO-week Monday after each VX monthly
  expiry), when the held contract has become the front; re-enter the new second contract at that decision if |z| ≥ 1.0.
  NaN z = no decision, hold (08 §5). ES β̂ hedge in the USD-slope form of F3-000015 R5 on the second contract's own
  weekly P&L at 4 lots, floor 1 ES while in position (A3: at 4 lots any β̂ ≥ 0.125 maps to ≥ 1 ES by rounding, so the
  floor only binds below 0.125, where it over-hedges by more than 2× — stated and reported). Fixed lots; no vol
  targeting. Turnover ≤ 12 round trips a year by construction (≤ 96 contract-sides at 4 lots).
* **Why the second contract, stated as known facts (not tests).** INFRA-A-000020 K0: front weekly AR(1) 0.299 / 0.518 /
  0.522 on 2013-17 / 2013-23 / 2018-23 (the spec's STOP line at ≥ 0.5 failed on its window); second 0.545 / 0.610 /
  0.637; coverage second 0.830 / 0.843 (front 0.983 / 0.978); mean deviation front −0.42 (2013-17), −0.76 (2013-23);
  second −1.41, sd 1.03; 250th valid session of the second 2015-03-30. The mechanism (Jensen's gap plus hedger demand
  growing with horizon; Dew-Becker: expected-variance news is unpriced, so the second-month deviation is a pricing
  deviation, not a premium) predicts the larger, more persistent second-contract deviation. **These numbers select the
  object; they are not evidence of return.** The pre-committed lines (card §K) are on quantities never measured: the
  4-week-ahead settle-to-settle return of the second contract on the deviation (K1, the mechanism line), the long leg's
  sign (K1-b), the rule's own Tuesday-open-to-Tuesday-open captured move against three round trips at 4 lots (K2, A2),
  the asynchrony share (K0-c) and the explore-block spike signs 2015-08-24 and 2016-06-27 (K3, A1; the 2018-02-05,
  2020-02-24 and 2024-08-05 signs are reported from the scored run, never read in the screen; 2024-08-05 has no chain
  without the purchase). Sample sizes stated (A4): K1 ≈ 200 weeks 2013-05..2017-12; K1-b/K2 ≈ 140 weeks 2015-03-30..
  2017-12-31, ≈ 45 entries, overlapping 4-week holds, NW(4).
* **Expected net SR: 0.3–0.7**, central 0.5. Sources, each for a different object: Van Tassel 2019 draft ≈ 0.5 for the
  forward-hedged trade (UNVERIFIED secondary; our hedge is ES); Dew-Becker 2017 two-month claim Sharpe −0.5 for the
  buyer (PRIMARY; a small unconditional premium, which a two-sided rule halves); the store's K0 level and persistence.
  No return number exists for this object.
* **Correlation.** To line 1 ≈ 0 (time in market). Long or flat into stress by mechanism (Van Tassel: the deviation
  turns negative in stress) — the K3 explore-block signs test it cheaply; the scored-run signs confirm it.
* **Work needed.** INFRA-A-000020 adoption (frozen A gate, merge of infra-a-fwdvar); the component screen (card §K;
  the coordinator's COMP-L2 brief, review §4.3) — **only after the owner's ruling (a)**; the line module inside the
  book package. Engine: VX daily + ES 1-minute books exist (INFRA-B-000006); INFRA-B-000012 on master (no flatten rule).
* **Most likely failure.** The deviation reverts through the options forward (the 16:00 marks) rather than through the
  VX price: K1's t fails. Second: the Tuesday-open captured move is below three VX round trips (K2). Third, inside the
  gate: D2's 3× leg — at 3× costs the K2 gross is fully consumed (card).
* **Window.** First decision: the first weekly decision on or after 2015-03-30 with a valid z (≥ 52 hedge pairs met from
  2014-05-19); the config runs 2010-06-01..2025-06-30 (A6) and the line is NaN → flat after the last chain (2023-12-29
  without the purchase).

### 1.3 Line 3 — weekly SPXW ATM straddle sold Monday, held to the Friday PM settlement, ES band-hedged (card: `cards/hypothesis_L3-spxw-weekly-straddle-exp.md`; A5, A7, A8, A9, A10 applied; **withdrawn before any screen**)

* **Object (as amended).** Decision Monday 09:31 ET on Friday's chain: the SPXW pair expiring the coming Friday PM at
  the strike nearest Friday's parity forward; sell 2 straddles at Monday's 16:00 ET bid (the first `options_eod` row
  after the decision), **booked Tuesday 00:00:01 UTC**; held to the Friday PM settlement at the SPX close, one crossing;
  entry IV and the F/ES parity ratio **from Friday's chain** (A5), Monday night unhedged (delta ≈ 0, declared), **first
  hedge check Tuesday 15:59 ET**, then a 0.10 delta band per straddle; strike universe **±10 %** of the close two
  Fridays before with a flat-if-missing rule counted in K0 (A7); costs **per week at 2 straddles $450–850 against
  $6–14k of premium, 5–8 % of premium, 10–20 bp of S on the 2010-17 index levels** (A8).
* **The A9 finding.** The nearest measured quantity is the F3-000011 placebo
  (`docs/knowledge/F3/scripts/f3_000011_calendar_out.md`): the Londono–Samadi calendar (short the ATM straddle of the
  first SPXW PM expiry at or after the window's end, long the straddle of the last PM expiry before it, same strike,
  ≤ 7 days apart, delta-hedged at every SPX close) on 2,138 non-release windows of 1–5 sessions, 2010-2023, EOD quotes
  at mids: **+0.60 bp of the index per window gross (whole sample), +4.34 pre-2016, −0.58 on 2016-2023**, against a
  quoted round trip of 8.24 bp. That is the premium of the extra 1–7 days of a short-dated ATM straddle — the same claim
  as L3's, at the margin. Scaled to a 4-session outright, the honest expected gross on 2010-06..2017-12 is **+1 to +8 bp
  of S a week** (t 0.2–1.7 on ≈ 390 weeks), ≈ 0 on 2014-17, against a cost of 10–20 bp a week at the card's lots:
  **m₀ ≈ 0.1–0.8 against the K2 bar of 3; mean net < 0.** Even the literature's proportional premium (Dew-Becker's
  13.7 % of straddle premium ≈ 20 bp of S a week, OTC monthly 1996–2013) gives m₀ < 2, and it is contradicted on these
  quotes by F3-000005 (monthly ATM 2020-25 ≈ 0), F3-000013 (one night ≈ 0) and the placebo. **By the review's rule the
  line is dropped before any screen.** Ruling (d) stays PENDING and is material only if the owner wants the screen as
  evidence (§7 question 6; the recommendation is no).
* **Expected net SR (for the record): 0.1–0.4**, central 0.25 — below the 0.37 at which a third line at ρ 0.2 would
  raise the two-line book (§2.1). **Correlation.** ≈ 0 to L1; 0.2 to L2. **Work it would need.** INFRA-B-000013 (EOD
  quote source + fixed surcharge) and INFRA-A-000021 (SPX daily close) — the coordinator's briefs, review §4.1–4.2 —
  not on the critical path unless the line re-enters. **Most likely failure.** The one just described: the weekly ATM
  premium at the EOD bid is below cost.

### 1.4 Lines table

| line | object | net SR range (central) | source of the range | ρ to L1 | ρ to L2 | data owned | work needed | most likely failure |
|---|---|---|---|---|---|---|---|---|
| L1 | VIX-gated pre-FOMC long ES (F2-000012 verbatim) | 0.5–0.9 (0.70) | dev run 0.76, SE 0.26 | — | 0.0–0.1 | yes, 2010-06..2025-06 | none | drift fades; adds 0 at ρ 0 |
| L2 | VX second contract vs options forward variance, monthly roll, ES-hedged, 4 lots | 0.3–0.7 (0.50) | Van Tassel 0.5 (other object), Dew-Becker two-month −0.5 (buyer), K0 facts | 0.0–0.1 | — | yes, 2015-03..2023-12 (+2024-25 bought) | INFRA-A-000020 adoption; component screen (PENDING ruling a); line module | reversion through the options marks (K1); cost (K2); D2 3× |
| L3 (withdrawn, A9) | weekly SPXW ATM straddle to Friday PM, ES band | 0.1–0.4 (0.25) | F3-000011 placebo +0.6 bp; A8 cost 10–20 bp | 0.0–0.1 | 0–0.4 (0.2) | yes, 2010-06..2023-12 | INFRA-B-000013; INFRA-A-000021; screen only on ruling (d) + question 6 | premium below cost at the EOD bid (expected) |
| L4 (reserve) | VIX puts 0.80–0.90 F sold monthly, VX band-hedged (T5) | 0.3–0.8 post-2016; ≈ 0 2013-16 | F3-000012 record | 0 | 0.1–0.3 | yes 2010-23 VIX chains | VIXO INFRA pair; band-hedge card (F3-000012 clause a) | the 2013-23 leg of its own clause; D7 on 7 years |

### 1.5 The reserve line and why it is not in the base book

The hedged VIX-put seller is the strongest post-2016 gross line in the options record (t 4.15), but (i) its own clause
(F3-000012 a) needs NW t ≥ 2 on 2013-23 AND 2017-23 and the whole-sample option leg is t 1.59 even at zero hedge cost;
(ii) its drawdowns come through the short-VX hedge in spike weeks (2018-02 DD10 59 % recorded for the daily-hedged
version), so it correlates with any short-vol line and with L2's short side; (iii) by the §2.1 arithmetic a third line
at 0.5 with ρ 0.2 to L2 lifts the two-line book from 0.85 to ≈ 0.92 — real but small; (iv) it needs the largest build
item (VIXO parser, VRO settlement, quote fills). It is carded only after the VIXO pair exists and would enter a second
registration (BOOK-000002), never the first.

---

## 2. The arithmetic

### 2.1 Expected book Sharpe

Equal risk, k lines at net Sharpe s_i with pairwise daily correlation ρ_ij: SR_book = Σ s_i / √(k + 2 Σ_{i<j} ρ_ij)
(07 §5.2 generalised to unequal s). ρ_12 = 0 throughout (time in market).

| case | s_1, s_2 (, s_3) | ρ_23 | SR_book |
|---|---|---|---|
| **base, low** | 0.50, 0.30 | — | 0.80 / √2 = **0.57** |
| **base, central** | 0.70, 0.50 | — | 1.20 / √2 = **0.85** |
| base, central with L1 at its recorded 0.76 | 0.76, 0.50 | — | **0.89** |
| **base, high** | 0.90, 0.70 | — | 1.60 / √2 = **1.13** |
| L3 re-entry at its A9 expectation | 0.70, 0.50, 0.25 | 0.2 | 1.45 / √3.4 = **0.79** (lower than the base: a third line helps only at s_3 > 0.37) |
| L3 re-entry at the original design's 0.55 (the pre-review three-line central) | 0.70, 0.50, 0.55 | 0.2 | **0.95** |
| reserve L4 added to the base at 0.5, ρ_24 0.2 | 0.70, 0.50, 0.50 | 0.2 | **0.92** |

Expected: **0.5–1.1, central 0.85.** The sample Sharpe over 15 years adds an SE of 0.26 (03 §1), so the realised gate
number is distributed with sd ≈ 0.36 around the central prior.

### 2.2 The window and the hurdles (A6; ruling (c))

**Window: 2010-06-01 → 2025-06-30 always (15.08 y; H2 rule 5 fixes the gate as the full public window). Staggered
start:** lines enter at their data-determined warm-up (W8; the dates are written in the book card before any number):
L1 from the config start, L2 from the first weekly decision on or after 2015-03-30 with a valid z. Lines leave only when
their data ends (NaN → flat): without the 149 USD chains L2 is flat after 2023-12-29 and L1 runs on; **the purchase
decides whether L2 trades 2024-25 and whether D8 can read it, not the window** (ending the window at 2023-12-29 would
use a seen number — F2-000012's 2024-25 is known positive — to choose what the window contains; A6). How the judge
reads the staggered book: D6's t = SR·√15.08 over the whole window (2010-06..2015-03 is L1 alone and lowers the
full-window Sharpe below the two-line central by ≈ 0.05); D7's T and D3's 1/years use the whole window; D10 counts the
one-line years; D9 reads the whole path. The intersection window (2015-04 → 2023-12, 8.7 y) would be a post-hoc choice
of the strongest sub-period and puts D6 at 3/√8.7 = 1.02.

| item (frozen judge rsi-v4-h1.2 + ruling 1) | 15.08 y, N_raw 7 (5 + the grid's 2) | N_raw 9 (if ruling (a) counts screened lines at full weight) |
|---|---|---|
| D6 HLZ t ≥ 3 ⇔ SR ≥ 3/√years | **0.77** | 0.77 |
| D3 corrected, V = 1/years = 0.066: SR₀ = √V · E[max_N]; hurdle ≈ SR₀ + 1.645/√years (Gaussian) | SR₀ 0.36 → **0.79** (gate_arith: 0.74 at N 5, 0.81 at N 8) | SR₀ 0.39 → **0.82** |
| D7 MinBTL(N, SR) / MinTRL at SR* 0 | 7.6 y at SR 0.5 < 15.08; 2,730 d at 0.5 < 3,800: passes for SR ≥ 0.5 | 9.2 y / passes for SR ≥ 0.5 |
| D9 DD ≤ 15 % at 10 % vol | P(pass) 0.10 at SR 0.8, 0.20 at 1.0, 0.55 at 1.5 (Gaussian, 15 y) | same |
| D4 PBO ≤ 0.05 on {book, L1} (ruling b) | lead ≈ 0.15 (two lines; 0.19–0.25 for three) at ρ ≈ 0.7: P(pass) ≈ 0.2 (07 §4: 0.22 at lead 0.19 ρ 0.8) | same |
| D10 top-5 (Gaussian null) and positive years ≥ 60 % | P ≈ 0.85 at SR ≥ 0.8 (calm years with |z| < 1 all year and ≤ 1 gated meeting are the risk) | same |
| D2 at 1×/2×/3× ≥ 0.5 / 0.3 / > 0 | L2's 3× leg is the risk; P ≈ 0.8 given SR ≥ 0.8 | same |

### 2.3 Drawdown and the return targets (`dd_arith_out.txt`, Gaussian; median 15-y max drawdown scales linearly with vol at fixed SR: 18.7 / 37.5 / 74.1 % at SR 1.0 for 10 / 20 / 40 % vol; at SR 0.85 the ratio is ≈ 2.04, interpolated between SR 0.8: 2.10 and 1.0: 1.87)

| target | vol needed at SR 0.85 | median 15-y DD | p95 DD | at SR 0.57 (low case) | at SR 1.13 (high case) |
|---|---|---|---|---|---|
| rubric vol 10 % | — (return 5–11 %, central 8.5 %) | **≈ 20 %** | ≈ 34 % | return 5.7 %, DD ≈ 24 % | return 11 %, DD ≈ 18 % |
| 20 %/yr | 24 % | **≈ 48 %** | ≈ 80 % | 35 % vol → DD ≈ 85 % | 18 % vol → DD ≈ 31 % |
| 30 %/yr | 35 % | **≈ 72 %** | > 100 % | 53 % vol → ruin | 27 % vol → DD ≈ 47 % |
| 40 %/yr | 47 % | **≈ 96 % (ruin at the median)** | > 100 % | 70 % vol → ruin | 35 % vol → DD ≈ 62 % |

Worst quarter to plan for at 10 % vol: −12 to −18 % (03 §3). The two-line book has no short-vol line, so the Gaussian
table is the right one; with L1's positive skew the tail is, if anything, lighter.

### 2.4 Probability-weighted statement

Conditional on L2 passing its component screen (P ≈ 0.5; if it fails there is no book — L1 alone is F2-000012, already
scored):

| event | P | basis |
|---|---|---|
| realised SR ≥ 0.80 (clears D3 and D6 on 15.08 y at N 7) | 0.56 | prior N(0.85, 0.25) ⊕ sample SE 0.26 → sd 0.36; P(z ≥ −0.14) |
| D2 at 2×/3× given SR ≥ 0.8 | 0.8 | L2's 3× leg |
| D7, D10, D11, D12, D13 given SR ≥ 0.8 | 0.9 | arithmetic above; attribution by construction |
| **passes D2, D3, D6, D7, D10 (the edge items)** | **≈ 0.40** | 0.56 × 0.8 × 0.9 |
| D4 on {book, L1} at a 0.15 lead | 0.2 | 07 §4 |
| D9 at 15 % given SR ≥ 0.8 | 0.15 | dd_arith P(MDD ≤ 15 %) 0.10–0.20 at SR 0.8–1.0 |
| **passes every scored item** | **≈ 0.012** | 0.40 × 0.2 × 0.15 |

Unconditional: **edge items ≈ 0.20; whole gate ≈ 0.01.** Honest answer: **probably not the whole gate; one in five on
the edge.** What would change it, in order of effect: (1) the owner's deployment risk budget (H2 ruling 7B, adopted in
principle, undeclared) read on the book's D9 output at the owner's vol target and DD cap, declared **before** the gate
runs — D9 stays frozen, the deployment decision is separate; (2) a third line with a real premium: on owned data that is
the wing-strip card (VIX² − RV t 4.0 on 2020-25) behind F3-000006r clause (b), an owner ruling (§7 question 7), not a
better ATM design; (3) D4: a reported low-power FAIL on the ruled grid is a statement about the test; (4) the purchase
(L2 trades 2024-25; D8 readable).

---

## 3. WEIGHTING and RISK rules (fixed before any book number; each with its source; none chosen by looking at combined PnL)

| # | rule | source |
|---|---|---|
| W1 | **Equal ex-ante risk.** Each line is targeted at the same annual volatility contribution, 1/k of the book's risk budget (k = lines present). No weight is estimated from combined PnL, correlations or Sharpe; the only input is each line's own volatility. | Maillard, Roncalli & Teiletche 2010 (JPM 36(4), equal risk contribution; cited from the published record, not re-fetched: SECONDARY until a Researcher fetches); DeMiguel, Garlappi & Uppal 2009 (RFS 22(5): naive weights beat estimated optimal weights out of sample; same grade) |
| W2 | **Point-in-time inverse volatility, annual, floored.** σ̂_i = realised annual volatility of line i's own fixed-lot P&L (the card's lots, including flat days), expanding from the line's entry, used only once it spans ≥ 2 years; before that the line runs at its card's lots. Lots are reset on the first NYSE session of each calendar year: lots_i = max(card floor, round_half_up(v · E / σ̂_i · lots_card)), v = 5 % of equity E = 1,000,000 per line. **Three constants — 2 years, annual, 5 % — declared here, never changed after a book number (R6).** | the annual cadence and 2-year floor exist so the rule is not the banned object of F3-000001 (iii) (weekly resizing on a 20-day sigma); Cederburg et al. 2020 (vol-managed resizing adds no OOS gain: a slow cadence loses nothing); the review's W1–W8 check (no free parameter elsewhere) |
| W3 | **The sparse line.** L1's σ̂ is computed over calendar time including its flat days (3.2 % active), so it receives the same annual variance budget as a daily line; its risk is concentrated in ≈ 4 two-day windows a year by construction and is accepted as such (its in-market ES97.5 passed D9 standalone, skew +12). No capital is "re-used" on its flat days; no other line is scaled up because L1 is flat. | F2-000012 RESULT (D9 in-market basis); 07 §6 (overlay, not capital allocation) |
| W4 | **Positions are never traded to rebalance weights.** Weights apply to new positions only; an open L2 contract is not resized intra-year; lines trade on their own clocks. | one logical change per trial (CLAUDE.md rule 4): rebalancing trades would be a second strategy |
| W5 | **No book-level drawdown rule inside the scored object.** A stop-loss is a path-dependent parameter with no source but the combined PnL; D9 is the rubric's tail line. A kill switch belongs to the owner's deployment risk budget (H2 ruling 7B), declared before the gate. | 05 ruling 7; F3-000015's cap is an open owner ruling and is not imported |
| W6 | **ES netting and attribution.** All lines' ES orders hit the one ES.c.0 position; each order carries `Order.tag` = line id (`L1`, `L2`, `L2.hedge`; `L3.hedge` on re-entry); the book's attribution module `{module, function}` sums per-line decompositions (implied_paid / realized_harvested / hedge_cost / spread_fees; L1 delta-one into realized_harvested) and reports the per-line table; `n_roll_held` reported. | F3-000015 R9 (delta_one fails D12 §4 with a vol leg); engine `Order.tag` |
| W7 | **Size and caps.** Fixed lots per line at the annual reset; `risk.max_abs_position` per instrument set to the maximum any annual reset can produce (reported); size_mult (D11) scales every line's lots together. Equity 1,000,000, no compounding. | docs/infra/engine.md risk keys; D11 contract |
| W8 | **Entry and exit of lines.** A line enters at the first decision at which its card's warm-up holds (the dates are in the book card, data-determined, written before any number) and leaves when its input data ends (NaN → flat) — never on performance; the config end is 2025-06-30 for every line (A6). The GRID alternative is L1 alone (§4). | 08 §3 (window), 07 §6; review ruling (c) |

Rules W1–W8 are copied verbatim into the book card (`cards/hypothesis_BOOK-000001.md`) and are part of its prereg
payload; the book's `exact_change` is these eight rules over the pre-registered lines.

---

## 4. The registration (one card, one prereg; ruling (b): the two-member grid; A11: family F6_book)

* **Candidate:** BOOK-000001 = {L1, L2} under W1–W8; family **`F6_book`** (the coordinator's freeze reconciliation:
  `families += [F5_relative_value, F6_book]` on the one yaml line of JUDGE-D-DSR-001; no judge code reads the list, the
  name is ledger bookkeeping); payload `lines: [F2-000012, <L2 id>]`.
* **GRID (ruling (b), n_configs 2):** CANDIDATE = the book; **G1 = L1 alone** (F2-000012 verbatim at 4 lots) — the
  genuine null of the book's claim; no straw man (L1 makes money out of sample on the record). **Declared lead:** two-
  line book central 0.85 vs L1 0.70 → **0.15** (0.09 against the recorded 0.76); the original three-line design's lead
  was **0.19–0.25**. **Power:** at ρ ≈ 0.7 and a 0.15–0.25 lead the 07 §4 Monte Carlo gives P(PBO ≤ 0.05) ≈ 0.2 (0.22
  at lead 0.19, ρ 0.8): **a D4 FAIL is the expected outcome and is reported as a statement about the test's power on
  15 years, not about the edge.** The owner may override to a single-member registration (D4 FAIL by rule; the
  designer's earlier recommendation, superseded by ruling (b)).
* **N:** 5 → 7 (the grid); 9 if ruling (a)'s full-weight counting of screened lines is adopted (hurdle +0.03 under
  1/years).
* **Expected D movements (before any number):** D1 PASS; D2 1× at the central prior PASS, 3× at risk through L2; D3
  PASS iff SR ≥ 0.79 (ruling 1 in force) — FAIL under the frozen ledger-wide V (2.5+); D4 low power (above); D5
  degenerate paths; D6 PASS iff SR ≥ 0.77; D7 PASS at SR ≥ 0.5; D8 owner; D9 the structural FAIL (P ≈ 0.15); D10 PASS
  expected; D11 PASS (lots scale together); D12 PASS by construction (W6); D13 not triggered unless SR ≥ 3; the
  look-ahead probe runs on both lines' orders.
* **Kill clauses the book inherits** (each line's card clears its own family; the book adds none): the book claims
  diversification, not any line's edge; F2-000012's own killed card (if the frozen gate fails) must carry the clause of
  07 §7 ruling 5 for this use.

---

## 5. BUILD ORDER (each task tied to the line it serves; the first line that can register is named first)

L1 exists and needs nothing: it is the first line in the book by construction. **L2 is the only new line on the path.**
The option-engine trials (INFRA-B-000013, INFRA-A-000021; the coordinator's briefs, review §4.1–4.2) serve L3 only and
leave the critical path with it; they are listed as conditional.

| step | task | serves | what it delivers | depends on | effort |
|---|---|---|---|---|---|
| B0 | **Owner: H2.1 ruling → JUDGE-D-DSR-001 as amended (judge dev) → the one freeze (judge_sync + freeze.sh)** | book | `n_info` V[SR] = 1/years; `families += [F5_relative_value, F6_book]`; HARNESS_REVISIONS §H2.1 recorded before the next prereg | the owner | 1 day of judge code + the owner's freeze; parallel with B1–B6; before B7's prereg |
| B1 | INFRA-A-000020 frozen A gate + adoption (merge infra-a-fwdvar) | L2 | `vx_fwdvar_dev_second` on master | frozen judge availability | 1 day |
| Bα | **Owner: ruling (a)** — component screens before registration (`Store.as_of` cap 2017-12-31 23:59:59 UTC as a brief rule, transcript scan, STOP binding, screened lines in the book's `n_configs` at full weight, a ledger note per screen) | L2 | permission for B2 | the owner | — (PENDING; nothing runs before it) |
| B2 | COMP-L2 component screen (the coordinator's brief, review §4.3: explore block 2013-05-20..2017-12-31; K0-c, K1, K1-b, K2 at 4 lots on Tuesday-open fills, K3 on 2015-08-24 / 2016-06-27; STOP binding; unscored; note) | L2 | the five verdict lines | B1; Bα | 2–3 days |
| B5 | **Owner: the 149 USD DiscountOptionData 2020-25 purchase + lockbox staging of the post-cutoff part** → INFRA-A-000022 ingest 2024-01..2025-06 SPX/SPXW/VIX/VIXW into `options_eod` | L2 (2024-25), D8 | L2 trades to the cutoff; D8 readable | the owner | owner + 2 days; parallel |
| B6 | BOOK package `src/strategies/book_v1/` (L1 module imported verbatim from `f2_prefomc_vix_gate`; L2 module; sizing layer W1–W8; attribution; tags), config (ES.c.0 1-minute; every VX.F of the window; `index_daily` VIX; `macro_events`; start 2010-06-01, end 2025-06-30), tests, order-only smokes (no PnL), card + PREREG.json in two commits | book | the candidate | B2 passed; B5 (or the card states L2 flat after 2023-12-29) | 3–5 days |
| B7 | Prereg (coordinator, N 5 → 7) → frozen D gate (one run; ES 1-minute 15 y + 159 VX contracts: the F3-000015 estimate 2–3 h; the Implementer reports the per-year engine time from the smokes first) → D8 (owner) | book | the scored book | B0 frozen; B6 | 1–2 days + the run |
| C3 | *conditional (question 6 yes):* INFRA-B-000013 `options_eod` row + quote source with `eod_fixed_impact_points: 0.50` (costs-1.5.0) + INFRA-A-000021 `index_daily` SPX close | L3 | the 2010-23 chains as a fill source; SPXW settlement | the owner | 4–6 + 1 days |
| C4 | *conditional:* COMP-L3 screen (card §K as amended: Tuesday first hedge, ±10 % universe, A8 cost) → L3 re-entry only on a pass → book config + card amended before the prereg | L3 | the evidence on the weekly claim | C3; Bα; ruling (d) | 2–3 days |
| R1 | Reserve: INFRA-A/B VIXO pair → L4 card → BOOK-000002 | L4 | a second registration | after B7 | not on the path |

Critical path B1 → (Bα) → B2 → B6 → B7: **8–12 working days** if L2 passes; B0 and B5 in parallel. If B2 STOPs L2,
there is no book to register (L1 alone is F2-000012) and the design returns to the owner with §7 question 7.

---

## 6. What the lines are pre-committed on (unseen) versus what they restate (known)

| line | known facts restated in the card (selection, not evidence) | pre-committed lines on unseen quantities (tests) |
|---|---|---|
| L1 | the whole dev-run record | none new: the line is verbatim; the book's D lines test it |
| L2 | second-contract coverage 0.830/0.843, AR(1) 0.545/0.610/0.637, mean −1.41 sd 1.03, start 2015-03-30; front 0.299/0.518/0.522, −0.42/−0.76, coverage 0.983 | K0-c asynchrony share < 20 %; K1 4-week-ahead settle-to-settle return on the deviation NW(4) t ≤ −2; K1-b long-leg sign; K2 the rule's Tuesday-open captured move at 4 lots ≥ 3 round trips, NW(4); K3 signs at 2015-08-24 and 2016-06-27; the second contract's β̂ (reported); the three scored-run spike signs (reported from the gate run) |
| L3 (withdrawn) | P1 gross 1.22 (monthly, 22-session buy-back, 2010-23); ATM monthly premium 2020-25 t −0.39; WPUT public numbers; F3-000013's one-night ≈ 0; **the F3-000011 placebo +0.60 / +4.34 / −0.58 bp (A9)** | K1's expected value written against the placebo before any screen (+1 to +8 bp of S a week, t 0.2–1.7: below the bar) — the writing of that expectation is itself the STOP; K0–K3 remain in the card for the evidence case |
| book | 07 §5.2 arithmetic; the lines' ranges | the realised correlation, the per-line attribution, D9 at 10 % vol, D4 on the declared 0.15 lead, the lots table of every reset |

---

## 7. Rulings only the owner can make (one line each, with the recommendation; the coordinator's rulings (b) grid and (c) window are applied and not re-asked)

1. **H2.1 freeze:** D3 V[SR] = 1/years **and** `families += [F5_relative_value, F6_book]` in the one freeze (the coordinator's reconciliation, review §2)? — **Yes, one freeze.**
2. **PENDING — ruling (a):** may the component entry tests run on the explore block before the book registers (Implementer, `Store.as_of` capped at 2017-12-31 23:59:59 UTC as a brief rule, transcript scan, STOP binding, screened lines in the book's `n_configs` at full weight, a ledger note per screen), given the transitional rule's "no T1 screen"? — **Yes**, as the coordinator recommends; without it L2's entry test cannot be measured and the book cannot register. Nothing runs before the ruling.
3. **Make the 149 USD purchase now and stage the post-cutoff part into the lockbox?** — **Yes, now**; it decides whether L2 trades 2024-25 and whether D8 can read it (the window is 2025-06-30 regardless).
4. **Declare the deployment risk budget (ruling 7B) before the gate** — e.g. "the book is deployable at the vol target at which its D9 drawdown is ≤ X %, if D2/D3/D6/D7/D10 pass" — so a D9/D4-only FAIL is read against a pre-declared line, not argued after. — **Yes, before B7**; D9 itself stays frozen.
5. **Fund the VIXO INFRA pair now (parallel) or after the book's first gate?** — **After**; the reserve line lifts the base book by ≈ 0.07 at ρ 0.2 and is the largest build item.
6. **PENDING — ruling (d) and the withdrawn L3:** (i) may the weekly SPXW claim be read outside F3-000005's clause with the clause's 2020-25 / 2022-25 lines reported from the scored run (the coordinator recommends confirming), and (ii) should its §K screen run anyway **as evidence** although the written expectation is below cost? — **(i) confirm only if (ii) is yes; (ii) no**: a screen expected to fail is what the K-line discipline exists to avoid, it would cost an N under ruling (a)'s counting, and the option-engine trials behind it (C3) serve nothing else. If the owner wants the weekly claim settled anyway, run it unscored and keep it out of `n_configs`.
7. **May the long-sample wing variance strip (sweep-4 M17: short the model-free strip on the 2010-23 chains, held to the SET, ES-hedged) be opened as a T0 card with size as its tail control, i.e. is F3-000006r clause (b) ("a tail hedge that pays on rebound days, not a put strip") waived in favour of the size-only control the record supports (Israelov 2019; F3-000005 K5/K8)?** — **Yes, as a research card only**; it is the one short index-premium expression the owned data supports (VIX² − RV t 4.0 on 2020-25) and the only candidate for a real third line.

---

## 8. Sources (grade; where recorded)

* Lucca & Moench 2015 JF (PRIMARY, record); Hu, Pan, Wang & Zhu 2022 JFE (PRIMARY, record) — L1.
* Van Tassel 2020, FRBNY SR 953 (PRIMARY abstract; 01-COVERAGE); the 2019 draft's Sharpe ≈ 0.5 for the forward-hedged trade (UNVERIFIED secondary, 02 §1) — L2 context only.
* Dew-Becker, Giglio, Le & Rodriguez 2017 JFE (PRIMARY, R-Papers-019) — L2, L3, the exclusion of mid-curve carry.
* Carr & Wu 2009 RFS; Bollerslev, Tauchen & Zhou 2009 (PRIMARY, record) — L3 mechanism. Garleanu, Pedersen & Poteshman 2009 RFS (as cited in trials/T2) — counterparty.
* `docs/knowledge/F3/hypothesis_F3-000011.md` R1 items 3–8 and `scripts/f3_000011_calendar_out.md` (the placebo; A9).
* Cboe PUT methodology v20230405 (R-Events-003, PRIMARY); PUT factsheet arithmetic (R-Events-004); WPUT (R-Peer-002, PRIMARY vendor); Israelov & Nielsen 2015 (R-Papers-073) — benchmark design.
* Whalley & Wilmott 1997 (R-Papers-032, as recorded) — band hedge. Israelov 2019 (R-Peer-001) — size as the tail control.
* Huang, Schlag, Shaliastovich & Thimme 2019 JFQA (HSST; record) — reserve line.
* Maillard, Roncalli & Teiletche 2010 JPM; DeMiguel, Garlappi & Uppal 2009 RFS — W1 (SECONDARY here: not fetched). Cederburg, O'Doherty, Wang & Yan 2020 JFE (01-COVERAGE) — W2.
* Project records: 02-SHORTLIST, 03-THE-40-PERCENT-QUESTION, 07-GATE-ARITHMETIC (+ `gate_arith_out.txt`), 08-T1-READINESS, `docs/infra/features.md` INFRA-A-000020, `docs/knowledge/F2/F2-000012.RESULT.md` (worktree prawn), `docs/knowledge/F3/hypothesis_F3-000015.md` (worktree sixgill), `killed/F3-000001..5, 11, 12, 13, 14`, `killed/F2-000003, 10`, `docs/infra/engine.md`, `configs/costs.yaml` costs-1.4.0, `rsi/HARNESS_REVISIONS.md` §H2, `docs/decisions/2026-11-22-book-design-review.md`.

---

## 9. Amendment log (review §1 A1–A11 and §3 rulings; status of each)

| # | amendment | status | where |
|---|---|---|---|
| A1 | L2 K3 on explore-block spike dates only (2015-08-24, 2016-06-27); 2018 / 2020 / 2024 signs from the scored run | applied | L2 card §K; book card R7 |
| A2 | L2 K2 on the rule's own Tuesday-open fills (entry decision → roll-week decision), not settle to settle; K1 stays settle to settle and says so | applied | L2 card §K |
| A3 | L2 card lots 4; floor stays as a guard; the over-hedge at the floor stated | applied | L2 card (position, hedge, size); book card R3 |
| A4 | sample sizes stated (≈ 140 weeks, ≈ 45 entries, overlapping holds), NW(4) for K2 | applied | L2 card §K |
| A5 | L3 entry IV and parity ratio from Friday's chain; first hedge check Tuesday 15:59 ET; booking instant Tuesday 00:00:01 UTC; Monday night unhedged, declared | applied | L3 card (entry, hedge) |
| A6 | config end 2025-06-30 always; hurdles quoted for 15.08 y only; lines flat when their data ends | applied | §2.2, §4, book card (engine form, R5), both line cards |
| A7 | strike universe ±10 % with a flat-if-missing rule counted in K0 | applied | L3 card (universe, K0) |
| A8 | costs per week at 2 straddles ($450–850 vs $6–14k premium); K2's m₀ on the rule's size | applied | L3 card (costs, K2); §1.3 |
| A9 | L3 prior_art cites F3-000011's placebo with its numbers and the differences; K1's expectation written against it before any screen | applied — **with the consequence the review's rule prescribes: the expectation is below cost, so L3 is withdrawn before any screen**; the book is {L1, L2}; the summary numbers changed accordingly (§0 last paragraph) | L3 card; §0, §1.3, §2, §4–§7 |
| A10 | the F3-000005 translation marked PENDING the owner's ruling (d) | applied | L3 card (status, prior_art); book card PENDING; §7 q6 |
| A11 | family F6_book; payload lines; freeze reconciliation | applied | book card; §4; §5 B0 |
| W2 | R6 names W2's constants (2 y, annual, 5 %) | applied | book card W2, R6; §3 W2 |
| (b) | register the 2-member grid {book, L1 alone}, lead declared, D4 power stated — overrides the single-member recommendation | applied; the lead is **0.15 for the two-line book** (0.19–0.25 for the three-line original), stated with the lower power | book card GRID; §4 |
| (c) | staggered start 2010-06-01, data-determined entry dates written before any number, config end 2025-06-30 | applied | book card W8; §2.2 |
| (a) | component screens before registration | **PENDING** (owner); not assumed | book card; §5 Bα; §7 q2 |
| (d) | L3 as the weekly SPXW claim given F3-000005 | **PENDING** (owner); not assumed; moot unless q6 (ii) | L3 card; §7 q6 |

Amendments the designer believes are wrong: none. One precision on A9's wording: the placebo is the Londono–Samadi
**calendar** (short E2 straddle, long E1 straddle) on non-release windows, i.e. the increment of short-dated ATM premium
over ≤ 7 extra days, not an outright seller; the review's list of differences already says "no calendar leg", and the
increment's sign and era pattern carry over to the outright. The consequence (withdrawal) follows from the review's
own rule and from the card's K2 bar even before the placebo (the literature's proportional premium gives m₀ < 2).
