# Hypothesis card BOOK-000001 — a volatility book {L1 pre-FOMC VIX-gated ES, L2 VX second contract vs options forward variance; L3 weekly SPXW straddle withdrawn before any screen} at equal point-in-time risk (T0 card; the registered candidate)

**Status: T0 research card (worker char, 2026-11-22; revised 2026-11-22 under the coordinator's review
`docs/decisions/2026-11-22-book-design-review.md`: A6, A11, rulings (b) and (c) applied; rulings (a) and (d) PENDING
with the owner). Not registered. No store read, no number computed.** The object the owner's ruling 2 of 2026-11-21
allows: a book of pre-registered lines scored as one candidate, with F2-000012 as a component. Registration needs the
H2.1 freeze (JUDGE-D-DSR-001 as amended: D3 V[SR] = 1/years; `families += [F5_relative_value, F6_book]`), the L2
component screen (which itself waits on ruling (a)), and INFRA-B-000014 merged with the L2 module switched to the ctx
listing (B12). **The 149 USD chains are not a prerequisite (B11, corrected):** the prereg pins `snapshot_id`, so the
owner's purchase decision must precede the prereg; **default if unanswered when the package is ready: register on the
current snapshot (0cd7bc2c…), L2 flat after 2023-12-29 by W8.** Design: `../BOOK-DESIGN.md`.

**Base composition after the review: {L1, L2}.** L3 (`cards/hypothesis_L3-spxw-weekly-straddle-exp.md`) is
withdrawn before any screen under A9 (its honest K1 expectation against the F3-000011 placebo is below its own K2
cost bar); it re-enters only on the owner's ruling that its screen may run as evidence **and** a pass (BOOK-DESIGN §7
question 6). Everything below is written for the two-line book; the three-line numbers are given in BOOK-DESIGN §2
for the re-entry case.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** trial id **`F6-000001`** under family **`F6_book`** (B1; ledger ids are `<family prefix>-<6
digits>`; `BOOK-000001` is the hypothesis_id alias in the payload; card and PREREG under `docs/knowledge/F6/` on the
package branch as `hypothesis_F6-000001.md` / `F6-000001.PREREG.json`; root `CANDIDATE.yaml` on the branch only);
payload `lines: [F2-000012, <L2 id>]` (`<L3 id>` appended only on re-entry), no `subfamily`.

**mechanism:** two premia with different payers, uncorrelated by mechanism and by time in market: (1) the pre-FOMC
uncertainty premium (Lucca & Moench 2015; HPWZ 2022), in market 3 % of days; (2) a pricing deviation between the second
VX contract and the SPX-option-implied forward variance paid by the long-vol ETP / hedger flow (Van Tassel 2020;
Asensio 2020; Dew-Becker 2017 for why the second-month deviation carries no premium of its own), long or flat into
stress by mechanism. The book's claim is the diversification — SR_book = Σ s_i / √(k + 2 Σ ρ_ij) — not any line's edge;
each line's own card carries its mechanism and clearance. **Counterparty:** each line's (its card).

**exact_change (one object = rules W1–W8 over the pre-registered lines; verbatim from BOOK-DESIGN §3):**

* W1 equal ex-ante risk: each line targeted at 1/k of the book's risk budget; no weight from combined PnL, correlation
  or Sharpe.
* W2 point-in-time inverse volatility, annual, floored: σ̂_i = realised annual vol of line i's own fixed-lot P&L (card
  lots, flat days included), expanding from the line's entry, used once it spans ≥ 2 years, else the card's lots; lots
  reset on the first NYSE session of each calendar year: lots_i = max(card floor, round_half_up(v·E/σ̂_i · lots_card))
  **clipped at 10 × card lots (the declared cap, B5; every clip reported)**, v = 5 % of E = 1,000,000 per line
  (50,000 / σ̂_i). **W2's constants — the 2-year minimum, the annual cadence, v = 5 %, the 10× cap — are declared here
  and never changed after a book number (R6).** σ̂_i comes from the strategy's own point-in-time shadow P&L at card
  lots (R2 as corrected, B5).
* W3 the sparse line: L1's σ̂ over calendar time (flat days included); no capital re-use on its flat days.
* W4 positions never traded to rebalance weights; weights apply to new positions; lines trade on their own clocks.
* W5 no book-level drawdown rule inside the scored object; a kill switch belongs to the owner's deployment budget.
* W6 one ES.c.0 position; `Order.tag` = line id; attribution `{module: src.strategies.book_v1.attribution, function:
  attribute}` summing per-line decompositions, per-line table reported; `n_roll_held` reported.
* W7 fixed lots between resets; `risk.max_abs_position` = the maximum any reset can produce — now declarable as
  10 × card lots per line (B5) — (reported); size_mult scales every line together; equity 1,000,000; no compounding.
* W8 a line enters at the first decision at which its card's warm-up holds and leaves when its input data ends
  (NaN → flat); never on performance. **Entry dates, data-determined and written here before any number (ruling (c)):**
  L1 — the config start 2010-06-01 (first possible window: the 2010-06-23 decision; `macro_events` + ES 1-minute from
  2010-06-07); L2 — the first weekly decision on or after **2015-03-30** (the 250th valid session of
  `vx_fwdvar_dev_second`, INFRA-A-000020) at which z is valid, with ≥ 52 hedge pairs (met from 2014-05-19): 2015-03-30
  itself (a Monday) if its z is valid, else the first later Monday with one — the Implementer reports the realised date
  (by the chain-date convention, C3 of the L2-module review, the earliest such Monday is 2015-04-06);
  L3 (re-entry case only) — 2010-06-07, the first ISO-week Monday with ES bars. Exit dates: L2 is flat after the last
  chain (2023-12-29 without the 149 USD bundle, 2025-06-30 with it); L1 runs to the config end.

Lines: **L1** = `src.strategies.f2_prefomc_vix_gate` CANDIDATE `{gate: median, window: 252}` verbatim (constants
frozen; 4 lots = its card floor); its frozen-gate record quoted here when it exists (dev run: net SR 0.762 / 0.733 /
0.703, DD 9.5 % at 10 % vol, HLZ t 2.93, top-5 54 %, 11/16 positive years). **L2** = `cards/hypothesis_L2-vx-second-
fwdvar.md` (**4 VX lots** floor, A3; hedge floor 1 ES). **L3** (withdrawn) = `cards/hypothesis_L3-spxw-weekly-
straddle-exp.md` (2 straddles floor).

Engine form: `src/strategies/book_v1/` (line modules, sizing layer, attribution; ≈ 500 lines for two lines), config
`configs/backtest_book_000001.yaml` (ES.c.0 `bars_1m`; every `VX.F.<expiry>` with a Cboe row in the window,
`futures_daily`; `index_daily` VIX; `macro_events`; `history_days` 14; phases rth; **start 2010-06-01, end 2025-06-30
always** (A6; H2 rule 5: the gate is the full public window) — without the purchase L2 is NaN → flat after 2023-12-29
by W8 and L1 runs on). On L3 re-entry the config adds the causal SPXW universe on `options_eod` with `quotes:
options_eod` (±10 %, A7) and `index_daily` SPX.

**GRID (coordinator ruling (b), n_configs 2): CANDIDATE = the book; G1 = L1 alone** (F2-000012 verbatim at its 4
lots) — the genuine null of the book's claim ("does diversification beat the one line that exists"); L1 makes money out
of sample on the record (no straw man). **Declared expected lead, before any number:** two-line book central 0.85 vs
L1 central 0.70 → **0.15** (0.09 against L1's recorded 0.76); for the three-line book of the original design the
review's **0.19–0.25** (0.95 vs 0.70–0.76). **D4 power stated:** daily correlation book–L1 ≈ 0.7 for two lines (L1 is
half the book's variance; ≈ 0.6 for three), so distinct under the 0.98 rule; by the 07 §4 Monte Carlo a 0.19 lead at
ρ 0.8 gives median PBO 0.31 and P(PBO ≤ 0.05) ≈ 0.22, a 0.36 lead ≈ 0.53; at the two-line lead of 0.15 **P(PBO ≤ 0.05)
≈ 0.2** — a D4 FAIL is the expected outcome and is a statement about the test's power on 15 years, not about the edge.
The owner may override to a single-member registration (D4 FAIL by rule). A leave-one-out alternative (book minus
L2) is L1 alone — the same G1.

**expected_rubric_move (before any number; hurdles from 07 / gate_arith for 15.08 y, N_raw 7 = 5 + this grid's 2;
N 9 if ruling (a)'s full-weight counting of screened lines is adopted):** D1 PASS; D2 1× PASS at the central prior
(0.85 ≥ 0.5), 2× PASS, **3× at risk through L2's cost share** (at 3× the K2 gross is fully consumed); D3 PASS iff
SR ≥ ≈ 0.79 under V = 1/years at N 7 (≈ 0.82 at N 9; FAIL under the frozen ledger-wide V: hurdle 2.5+); D4 low power
(above; FAIL expected); D5 degenerate paths; D6 PASS iff SR ≥ 0.77; D7 PASS at SR ≥ 0.5 (MinBTL(7, 0.5) 7.6 y; MinTRL
2,730 d < 3,800); D8 owner (needs the purchase for L2); **D9 the structural risk: P(DD ≤ 15 % at 10 % vol) ≈ 0.1–0.2 at
SR 0.8–1.0 over 15 years**; D10 PASS expected (L2 is daily in ≈ half the months, L1 sparse: positive years ≥ 60 % is the
line to watch in calm years); D11 PASS (lots scale together); D12 PASS by construction (W6); D13 not triggered; look-
ahead probes on both lines' orders. Probability-weighted (BOOK-DESIGN §2.4): edge items (D2/D3/D6/D7/D10) ≈ 0.40 given
L2 passes its screen, ≈ 0.20 overall; every scored item ≈ 0.03 / 0.015.

**falsification:** the frozen judge on the book; per-line attribution and the realised correlation reported (the
book's claim — ρ_12 ≈ 0 — is falsified if ρ_12 > 0.3 or if L2 is short VX at the open of ≥ 2 of the 3 scored-run spike
dates 2018-02-05, 2020-02-24, 2024-08-05: then the book is a short-vol line with an overlay and the card says so). No
book-level number before the prereg; order-only smokes.

**cost_version:** costs-1.4.0 (costs-1.5.0 once INFRA-B-000013 lands; its only change is the SPXO EOD surcharge, unused
by the two-line book). The judge's 2×/3× legs scale every linear cost.

**budget:** 2 (CANDIDATE + G1), both in N at full weight (transitional rule): N_raw 5 → 7; +2 (N 9) if ruling (a)
counts the screened lines in `n_configs` at full weight (then L2 and, on re-entry, L3 are listed there).

**prior_art:** no book has been registered (07 §5.1 route 1 is the design). Nearest dead per line: L1's own killed
card if the frozen gate fails (07 §7 ruling 5: its `do_not_retry_unless` must carry the component clause); L2:
T1 (stopped), F3-000001/2/3/4/14, F2-000010; L3 (withdrawn): F3-000005, F3-000011 (the placebo), F3-000013,
F1-000003r, RSI-R-000001. The book adds no new clearance and relies on none.

## Rulings to record before the prereg (the book's own, beyond the lines')

| # | ruling |
|---|---|
| R1 | Decision clocks are the lines' (the 09:31 ET Monday ES bar for L2; L1's event windows; on L3 re-entry its Tuesday-onward 15:59 ET hedge checks); ties in the engine's event order broken by config order (ES first). |
| R2 (corrected, B5) | The annual reset (W2) is computed from the strategy's own **point-in-time shadow P&L at card lots**: per line, a daily gross P&L at the card's lots — positions at card lots (the sub-ledger rescaled by card_lots / current_lots) marked at the daily marks visible to the strategy through `ctx.as_of` (ES RTH close from `bars_1m`; VX `settle`, null → close, from `futures_daily`; 14-day lookback, at the next session's first decision instant); a fill is booked at the first visible mark after its submit (ES the next bar's open, VX the next Cboe row's open); costs excluded (a vol estimate, not a return). σ̂_i = sd of that series over NYSE sessions from the line's entry (flat days = 0, W3) × √252, expanding; used once the window spans ≥ 2 calendar years; reset at the first NYSE session of each year: lots_i = max(card floor, round_half_up(50,000 / σ̂_i × lots_card)) **clipped at 10 × card lots (declared cap; every clip reported)**; size_mult multiplies the result. The shadow series is never read by any other decision and never printed, logged or committed on store data. The earlier source ("the book's own `pnl_by_instrument` by tag") cannot run inside the engine — a strategy sees no fills or P&L — and is withdrawn; the card-lots convention (a reset never feeds back into the next estimate) is unchanged. |
| R3 | Lot floors: L1 4 ES; **L2 4 VX** (A3; hedge floor 1 ES, over-sized by more than 2× only when β̂ < 0.125, reported); L3 on re-entry 2 straddles. A reset that would go below the floor is clipped and reported. |
| R4 | ES netting: the engine holds one ES.c.0 position; each line's ES target is tracked separately in the strategy and the order sent is the change in the sum; attribution assigns fills to lines by tag pro rata to the targets' changes (reported identity check). |
| R5 | A line's data ending (NaN feature, chain end) makes that line flat; the other lines continue; the book never ends early and the config end is 2025-06-30 (A6). |
| R6 | No parameter of W1–W8 is changed after any book number — **W2's constants (the 2-year minimum, the annual cadence, v = 5 %, the 10 × card-lots cap) included**; if the owner changes a rule, it is a new registration. The lots table of every annual reset is reported. |
| R7 | Spike-date signs read only in the scored run: L2's positions at the open of 2018-02-05, 2020-02-24 and 2024-08-05 are reported from the book's run (A1), never from the screen. |

## Window, hurdles, expected book numbers (two lines; A6: one window)

Window 2010-06-01..2025-06-30 (15.08 y; the purchase decides whether L2 runs past 2023-12-29, not the window). D6
0.77; D3 (V = 1/years) ≈ 0.79 at N 7 (≈ 0.82 at N 9); D7 passes at SR ≥ 0.5. Expected net SR 0.5–1.1, central 0.85
(0.89 with L1 at its recorded 0.76); at 10 % vol 5–11 %/yr, median 15-y DD ≈ 20 % (p95 ≈ 34 %). Three-line re-entry
case: BOOK-DESIGN §2.1. Return targets and the drawdowns they carry: BOOK-DESIGN §2.3.

## PENDING with the owner (not assumed anywhere in this card)

* **Ruling (a)** — whether the component entry tests (L2's §K; L3's if ever) may run on the explore block before the
  book registers (unscored, STOP binding, `Store.as_of` capped at 2017-12-31 23:59:59 UTC, transcript scan, screened
  lines counted at full weight in the book's `n_configs`). Until ruled, no screen runs and the book cannot register
  (its line L2 has an unmeasured entry test).
* **Ruling (d)** — whether L3 as the weekly SPXW claim may be read outside F3-000005's clause with the clause's
  2020-25 / 2022-25 lines reported from the scored run. Material only if L3 re-enters (question 6).

## Amendment log

* Coordinator review `docs/decisions/2026-11-22-book-design-review.md` (2026-11-22): A6, A11, rulings (b), (c) applied;
  (a), (d) PENDING.
* Coordinator package brief `docs/decisions/2026-11-22-book-package-brief.md` §1 (2026-11-22), the corrections the
  brief names: **B1** trial id F6-000001 under F6_book (BOOK-000001 the payload alias; card/PREREG under
  docs/knowledge/F6/ on the package branch); **B5 / R2** W2's σ̂ from the strategy's own point-in-time shadow P&L at
  card lots, cap 10 × card lots declared (W2, W7, R6 updated); **B11** the 149 USD chains are not a registration
  prerequisite — the purchase decision precedes the prereg, default register on snapshot 0cd7bc2c… with L2 flat after
  2023-12-29; **B12** the prereg also waits on INFRA-B-000014 and the module's switch. The L2-module review's C3 noted
  in W8 (wording unchanged). No store read.

## What is reported after the run (honest, unscored)

Per-line net and gross SR, cost anatomy, active days, the realised correlation, each line's standalone DD at the
book's rescale, the annual reset lots table, L2's three scored-run spike-date positions (R7), `n_roll_held`, R4's
identity, dev-judge D lines with status / elapsed / peak RSS, the engine time per simulated year.

## Sources

BOOK-DESIGN §8; the line cards; 07-GATE-ARITHMETIC §4–§7; `scripts/gate_arith_out.txt`; `scripts/dd_arith_out.txt`;
F2-000012 RESULT (worktree prawn); `docs/decisions/2026-11-22-book-design-review.md` §1 A3, A6, A11, §2, §3 (a)–(d);
Maillard, Roncalli & Teiletche 2010; DeMiguel, Garlappi & Uppal 2009 (both cited from the published record, not
re-fetched: SECONDARY until fetched).
