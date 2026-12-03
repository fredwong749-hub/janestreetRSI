# Coordinator review of the BOOK-000001 design (research-book-design @ 9954417, worker char) — 2026-11-22

Reviewer: coordinator worker paddlefish (Spark task_152030f4d55f). Reviewed against the record as T3, T4 and T1 were:
look-ahead at decision times, cited numbers of other objects, kill-clause clearance, hedge rounding, pre-committed lines
that restate seen numbers, weighting rules tunable on combined PnL, and whether L3's K1 is unseen. Sources: the three
cards and BOOK-DESIGN.md (char worktree), `killed/F3-000005, 008, 009, 011, 012, 013, 014`, `killed/F2-000010`,
`docs/knowledge/F3/scripts/f3_000011_calendar_out.md`, `docs/infra/features.md` (INFRA-A-000020), `docs/infra/engine.md`
("Open item": no `index_daily` SPX), `rsi/HARNESS_REVISIONS.md` §H2 (rule 5: the gate window is the full public window;
the transitional rule) and §H2.1, 07-GATE-ARITHMETIC, 08-T1-READINESS. No store read, no number computed.

Verdict: **sound in structure, not yet registrable.** Eleven amendments (§1), none of which changes the book's object;
two of them (A3, A9) are about what the record already knows; one (A6) is a protocol conflict with H2 rule 5. The
freeze needs one extra yaml token (§2). Rulings a–d in §3. Build briefs in §4 (not dispatched).

## 1. Findings and amendments (each: fault → exact amendment; "card" = the file in `research/2026-11-22-book/cards/`)

**L2 — `hypothesis_L2-vx-second-fwdvar.md`**

* **A1 (K3 reads outside the explore block; one date has no data).** K3 reads the rule's position before 2015-08-24,
  2018-02-05, 2020-02-24 and 2024-08-05. Under H2 rule 5 the Implementer's `Store.as_of` is capped at 2017-12-31
  23:59:59 UTC for a screen; 2018-02 and 2020-02 are decide/gate-block reads, and 2024-08-05 is after the chain ends
  (feature NaN, position undefined without the 149 USD data). The F3-000014 "sign only" practice predates H2's time
  blocks. → K3 = the explore-block spike dates only: **2015-08-24 and 2016-06-27 (Brexit Monday)**, STOP if SHORT on
  both; the 2018-02-05 / 2020-02-24 / 2024-08-05 signs are **reported from the scored run** (book card §"reported"),
  not read in the screen.
* **A2 (K2 measures a settle-to-settle move, not the rule's P&L).** K2's "captured move ≥ 0.48 VIX points" is ΔF from
  the Friday settle D over 4 weeks; the rule fills at Tuesday's open after the Monday decision and exits at the
  roll-week Tuesday open. → K2 = mean of −sign(z)·[open(first row after the roll-week decision) − open(first row after
  the entry decision)]·1000·2 lots, in USD, over the weeks the rule enters (|z| ≥ 1 when flat), 2015-03-30..2017-12-31;
  threshold unchanged (≥ 3 × the 2-lot round trip ≈ $960). K1 stays settle-to-settle (it is the mark-free mechanism
  line) and says so.
* **A3 (hedge floor over-hedges at 2 lots).** With ES target = −max(1, round_half_up(β̂·2)), any β̂ in (0, 0.25) gives 1
  ES = 2–∞ × the regression hedge (the second contract's β̂ is expected below the front's 0.41). → card lots **4**
  (β̂ ≥ 0.125 maps to ≥ 1 ES by rounding, 0.375 → 2); the floor stays as a guard and the card states "at the floor the
  hedge is over-sized by up to 2×"; the book's W2 reset starts from 4. (The sizing layer rescales anyway; the floor
  matters in the first two years.)
* **A4 (sample sizes stated honestly).** K1-b/K2 run on 2015-03-30..2017-12-31 (≈ 140 weeks, ≈ 45 entries at |z| ≥ 1,
  overlapping 4-week holds); say so and use NW(4) for K2's mean as for K1.

**L3 — `hypothesis_L3-spxw-weekly-straddle-exp.md`**

* **A5 (look-ahead in the first hedge check; fill booking time unstated).** Entry is the Monday 16:00 ET `options_eod`
  row, visible Tuesday 00:00:01 UTC (A13). The card's first hedge check at Monday 15:59 ET uses "the straddle's own
  implied vol at entry (from the Monday row's mids)" — not visible then — and the position itself is not booked until
  the row is. → entry IV and the parity ratio taken from **Friday's chain (the selection row)**; the first hedge check is
  **Tuesday 15:59 ET**; the card states the booking instant (Tuesday 00:00:01 UTC) and that Monday night is unhedged
  (delta ≈ 0 at K* ≈ F, declared, reported).
* **A6 (window end contradicts H2 rule 5 and W8).** BOOK-DESIGN §2.2 ends the scored window at 2023-12-29 without the
  purchase "to avoid padding". H2 rule 5 fixes the gate as the full public window 2010-06..2025-06, and W8 says lines
  leave only when their data ends. Ending early also uses a seen number (F2-000012's 2024-25 is known positive) to decide
  what the window contains. → **config end 2025-06-30 always**; without the purchase L2/L3 are NaN → flat after
  2023-12-29 by W8 and L1 runs on; the D6/D3 hurdles are quoted for 15.08 y only.
* **A7 (strike universe can miss the ATM strike).** ±4 % of the SPX close two Fridays before: in 2020-03 (SPX −12 % in
  a week) K* is outside the universe. → **±10 %** (still causal, still ≈ 30k instruments) and an explicit rule: if K* is
  not in the universe the week is flat and counted in K0's coverage.
* **A8 (cost arithmetic per 2 straddles).** "$250–350 per straddle-week" is per straddle; at L = 2 the week's cost is
  half spread 4 legs × (0.5–1.5 pt × $100) + surcharge 4 × $50 + fees 4 × $0.88 + hedge ≈ $450–850 against $6–14k of
  premium (5–8 %); restate per week at the card's lots so K2's m₀ is computed on the rule's size.
* **A9 (K1 is not wholly unseen: F3-000011's placebo).** `f3_000011_calendar_out.md` measured the seller of short-dated
  SPXW options on 2,138 non-event windows (1–5-session holds, EOD quotes, daily-hedged, 2010-2023): placebo mean
  **+0.60 bp of X_Q** whole sample, **+4.34** pre-2016, **−0.58** 2016-2023, against a quoted round trip c₁ 8.24 bp. That is
  the nearest measured quantity to L3's K1 and it is below cost. → the card cites it in prior_art with the numbers, states
  the differences (a full Monday→Friday ATM straddle held to the PM settlement with one crossing vs a 1–5-session
  hold bought back; no calendar leg; band hedge vs daily), and writes K1's expected value against it **before** the
  screen; K1-era's 2014-17 line is then the genuinely unseen part. If the Implementer's honest expectation given the
  placebo is "below cost", the line is dropped before any screen (the card's own STOP logic), not after.
* **A10 (F3-000005's clause and the sample).** The card pre-registers the own-strike premium on 2010-17 and reports the
  clause's 2020-25 / 2022-25 lines from the scored run. That is a change to a kill clause's sample window: ruling (d)
  in §3, owner-only. The card must say "pending ruling (d)" rather than present the translation as settled.

**BOOK — `hypothesis_BOOK-000001.md` and BOOK-DESIGN.md**

* **A11 (family and freeze).** The cards say `F6_book` "after the freeze"; the judge brief adds F5 only. Reconciled in
  §2: F6_book is added to the same yaml line (zero code). The book's prereg family = `F6_book`, payload `lines:
  [F2-000012, <L2 id>, <L3 id>]`, `subfamily` none.
* **W1–W8 (tunable on combined PnL?)** W1/W3/W4/W5/W7/W8 contain no free parameter. **W2** has three: the 2-year
  minimum, the annual cadence and v = 5 %. None is fitted on combined PnL (W2 uses each line's own vol), but the annual
  reset on calendar-year boundaries is itself an untested choice; it is declared before any number and the engine's
  D11 scales all lines together, so it is acceptable **provided the card commits that W2's three constants are never
  changed after a book number (R6 already says so)** and reports the lots table. No amendment beyond R6's wording:
  add "W2's constants (2 y, annual, 5 %) included".
* **Cited numbers of other objects.** L2: Van Tassel's 0.5 and the front's β̂ 0.41 are marked as other objects' — correct.
  L3: P1's gross 1.22 (monthly, 22-session buy-back) and WPUT's 0.71 %/week are other objects' and are marked so —
  correct; add the F3-000011 placebo (A9). L1: the dev-run numbers are the object's own; the frozen record supersedes
  them (the card says so).
* **Kill clauses.** L2 clears F3-000001 (i)–(v), F3-000003 (a)–(c), F3-000004, F3-000014 (after A1), F2-000010 (a
  level feature, not a minute-synchronous basis; K0-c bounds the asynchrony) — correct. F3-000002's reopen clause under
  ruling 4 — correct. L3: F3-000013 (one night; the last night of the hold is that clause's object and is expected ≈ 0:
  disclosed) — correct; F3-000009 (SPX-root SET-eve prints) — different; F3-000011 (release-keyed) — different object
  but the nearest measurement (A9); F3-000005 — ruling (d). No clause names "weekly options" or "the ATM straddle on
  SPXW" as dead; F3-000005's "ATM/25-delta short straddle/strangle on the SPX root is dead on this window" is root-
  and horizon-specific.

## 2. Freeze reconciliation (JUDGE-D-DSR-001)

No judge code enforces the rubric's `families` list (`eval/` reads it nowhere; `Ledger.append` constrains only F4
keys), and the frozen D scores a multi-instrument, multi-rule candidate as one object already (RSI-R-000001; F3-000015's
package). So a book needs no code. The family name is bookkeeping (`n_by_family` in B9/run.py and the ledger's
`families()`), and a prereg under an unlisted family would be accepted silently. To keep the ledger's by-family counts
honest at zero cost: **the JUDGE-D-DSR-001 brief is amended to `families += [F5_relative_value, F6_book]`** — one more
token on the one yaml line already in the brief, test 1e updated accordingly, nothing else. BOOK-000001 registers under
`F6_book` after the freeze (no prereg is made before it anyway, H2.1). Sent to Spark for the lobster worker.

## 3. Rulings a–d

* **(a) Component entry tests on the explore block before the book registers (unscored, STOP binding).** The H2 record's
  transitional rule says "no T1 screen is run" until (b) exists; ruling 4 was adopted explicitly only "as the
  transitional reading for T4" (F3-000002's clause read with D9 reported). The component screens of L2 and L3 are T1
  screens by every feature (explore block, Implementer, `Store.as_of`, pre-committed K-lines, unscored): **the
  transitional rule as adopted forbids them**; INFRA-A-000020's K0 facts were not a screen (no payoff, an INFRA brief).
  This is therefore **owner-only** (it amends an owner-adopted rule). Recommendation, the "smallest (b)" of the
  fast-path plan B2: allow component screens under the transitional rule with (i) the `Store.as_of` cap T ≤ 2017-12-31
  23:59:59 UTC as a brief rule plus the rule-5(b) transcript scan of the screen session (verdict in the line's card),
  (ii) every screened line counted at **full weight** in N by listing it in the book's prereg `n_configs` (book 1 + 2
  screened lines = 3; 4 with the {book, L1} grid) — zero judge code, conservative, (iii) STOP binding with a
  failure-library entry per failed screen, (iv) a ledger note per screen. Until the owner rules, no screen runs.
* **(b) Single member vs the {book, L1} grid — coordinator's remit (grid convention).** Ruling: **register the
  2-member grid {book, L1 alone}**, lead declared 0.19–0.25 at ρ ≈ 0.6, D4 power stated (P(PBO ≤ 0.05) ≈ 0.3–0.5). L1
  alone is the genuine null of the book's claim ("does diversification beat the one line that exists"), makes money out
  of sample (no straw man), and a single-member registration FAILs D4 by rule with no information. The convention's
  0.3 bar was about power, not admissibility; the card states the lead honestly. Cost: N +1 (hurdle +0.02 under 1/years).
  The owner may override to single member.
* **(c) Staggered-start vs intersection window — coordinator's remit (card design; H2 rule 5 fixes the end).** Ruling:
  **staggered start 2010-06-01, lines entering at their data-determined warm-up (W8), config end 2025-06-30 (A6)**.
  How the judge reads it: D6's t = SR·√years over the whole window (a two-line book for 2010-06..2015-03 lowers the
  full-window Sharpe by ≈ 0.03, the design's own estimate); D7's T and D3's 1/years use the whole window (15.08 y, the
  most favourable and the honest one: the book "is what the owner would run"); D10's positive-years counts the two-line
  years; D9's drawdown is read on the whole path. Lines never enter or leave on performance; entry dates are written in
  the card before any number. The intersection window (8.7 y) would be a post-hoc choice of the strongest sub-period and
  puts D6 at 1.02.
* **(d) L3 as the weekly SPXW claim given F3-000005's clause — owner-only.** L3 is not F3-000005's object (SPX root,
  monthly, to the SET), so the clause's "dead on this window" line does not bind it; but the clause's positive
  requirement ("pre-register the premium line on its OWN short strikes and pass it at NW t ≥ 2 on 2020-25 AND 2022-25
  before any book") is a successor rule written before H2's time blocks, and its samples are gate-block dates. Reading
  it as "K1 on the explore block + the 2020-25 / 2022-25 lines reported from the scored run" changes a kill clause's
  sample; docs/07 §3.3 makes that the human's. Recommendation: **confirm the translation**, with A9 (the placebo
  evidence) written into the card first, and with the clause's own 2020-25 line reported from the scored run as a
  pass/fail against t ≥ 2 (not scored, but it decides whether a successor may ever cite L3's era-2020-25 result).

## 4. Build briefs (not dispatched; Spark starts the Implementers; no strategy prereg before the H2.1 freeze)

### 4.1 INFRA-B-000013 — `options_eod` as a row and quote source for `SPXO.*` with a fixed EOD impact surcharge (serves L3)

```
Task INFRA-B-000013 (ledger prereg to be appended by the coordinator; family INFRA-B, counts_in_N false, scored false).
Role: Infra Agent, Rubric B. Run run_e17ea14a45fa. You are an Opus worker in a fresh worktree of ~/quant/quant-vol-rsi
(branch infra-b-eod-quotes from master <current> or later). Report with `orca-ide orchestration worker_done`; `ask` only
for a blocker. No network, no spending, no sudo. Commit with `git -c user.name=INFRA-B-000013 -c user.email=noreply@anthropic.com`.
One heavy job at a time (`pgrep -f '[b]in/pytest|[e]val/run.py|[e]val.rsi' | grep -v $$` empty, `free -g` >= 20 GB).

## Serves line L3 of BOOK-000001 (docs/decisions/2026-11-22-book-design-review.md; research/2026-11-22-book once merged):
a weekly SPXW ATM straddle sold at the Monday 16:00 ET `options_eod` bid and held to the Friday PM settlement. Today the
engine fills options at proxy spreads on `options_daily` prints (costs-1.4.0 SPXO) or at NBBO on `options_quotes_marks`
(INFRA-B-000008, 132 days). The 2010-23 `options_eod` chains (bid/ask, 16:00 ET, no OI, unreliable volume) are a mark
source only. One logical change in src/backtest: make `options_eod` a declared row + quote source for SPXO instruments.

Read first: docs/infra/engine.md (Options, Quotes, "Open item", daily-row fills, Expiry), src/backtest/{event_driven,
fills,options,costs}.py, configs/costs.yaml (SPXO class; `quote_half_spread_mult`), docs/infra/store.md INFRA-A-000014
(options_eod: 16:00 ET snapshot, available next UTC day 00:00:01 ASSUMED, inferred roots, EXPIRE_DATE resolved at ingest,
duplicate chains quarantined, 2022-H2 seam, `close` = stale last, no OI, volume unreliable, AM/PM settlement_time),
docs/knowledge/RSI-R/RSI-R-000001.md "Diagnoses" (D12 mark source; cost anatomy), tests/test_engine_quotes.py and
tests/fixtures/quote_scenarios.py (INFRA-B-000008 pattern), ~/quant/harness-eval/rubrics/rubric_b_backtest.yaml (B4, B5,
B6, B11 read-only), the frozen judge's b_backtest.py fills_outside_bar_range rule (fills keyed on ts.floor('min')).

Rule to implement (coordinator ruling; record every further ruling in engine.md):
1. A run config may declare an SPXO instrument with `{table: options_eod, bar_seconds: 86400, quotes: options_eod}`.
   Rows are the 16:00 ET snapshots; a row is an event at its available_ts (next UTC day 00:00:01); marks/settlement =
   the row's mid (bid + ask)/2 when bid > 0, else no mark that day (carry the last mark; report `unmarked_days`).
2. Fill rule: an order decided at instant t fills at the FIRST options_eod row with event_time > t (the next snapshot),
   at the row's bid (sell) / ask (buy); fill `ts` = the row's event_time (16:00 ET of the quote date) — stamped inside
   that row's "bar" so the judge's ts.floor('min') rule holds — booked when the row is processed (available_ts). No
   fill when bid == 0 on a sell or ask == 0 on a buy (the order waits for the next row; `no_quote_wait` counted).
   Half spread cost = (ask − bid)/2 per contract × `quote_half_spread_mult` (as INFRA-B-000008).
3. Impact: NO sqrt/Almgren term for options_eod fills (vendor volume unreliable); instead a FIXED per-contract
   surcharge declared in costs.yaml as a new SPXO sub-key `eod_fixed_impact_points: 0.50` (index points per contract,
   = $50; ASSUMED, source: this review §1 A8 and R-Costs-008; flagged ASSUMED), booked as cost (in price if inside
   [bid, ask] of the row, else `cost_as_cash`, the existing clamp), linear so the judge's 2×/3× legs scale it. costs.yaml
   version bump costs-1.4.0 → costs-1.5.0 (B5 hashes it); every existing cost number unchanged; toy configs pin 1.5.0.
4. Expiry: SPXW PM options settle at the SPX close of the expiry date through the existing SETTLEMENT_SOURCE path; until
   INFRA-A-000021 lands an `index_daily` SPX close, settlement for `options_eod`-declared SPXW uses the 16:00 ET bar close
   of SPX `bars_1m` (ASSUMED, stated in engine.md) — implement as a config key `settle_source: spx_bars_1600` with the
   default switching to `index_daily SPX close` once that instrument exists (one place, documented). SPX AM options
   through options_eod keep SPX.SET.
5. Instruments declared on `options_daily` or `options_quotes_marks` are byte-identical to today (B6 twin, B11 10/12
   scenarios untouched); a config without the key changes nothing.

Deliver, in this order:
1. Failing test first: a synthetic options_eod fixture (3 SPXW contracts, 6 quote dates, one zero-bid day, one
   expiry at a known SPX close) with a short straddle sold Monday and settled Friday: today's engine refuses the table
   (or marks only); after the fix: fill at Monday's bid, ts = Monday 16:00 ET, booked Tuesday 00:00:01 UTC, costs = half
   spread + 0.50 pt × contracts + fees, settlement payoff at the fixture close, PnL hand-computed in the test comment
   (B11 style), under `frictionless` and the real cost model; the zero-bid day waits; the 2× cost run is exactly linear
   (the judge's D2 rule).
2. The engine change (src/backtest only; configs/costs.yaml 1.5.0; docs/infra/engine.md Options/Quotes sections,
   CHANGELOG). A B11-style scenario `spxw_weekly_straddle_eod` added to src/backtest/scenarios.py with hand numbers.
3. Suite in the background (summary line + wall time).
4. Dev judge B on your worktree (prep as INFRA-B-000012: uv sync --extra ml; cp -rs canonical + quarantine; touch the
   manifest): expected 12/13 (B10 dev pseudo-FAIL); archive json + log under docs/audits/gates/.
5. One branch, commits (test-first, fix), no merge.

Hard rules: no edits to eval/, rubrics/, TRIAL_LEDGER.jsonl, holdout/, lockbox/, data/raw, src/etl, src/data, src/oms,
src/strategies, src/features, rsi/, STATE.md, TASKS.md, research/. No change to futures, ES, options_daily or quote-marks
semantics. One logical change. No numbers from memory about the research period.
worker_done: commits, the rule in one sentence, the fixture's hand-computed PnL and fill ts, the 2× linearity check,
suite line + wall, every dev-judge B line with peak RSS, the archive path, anything touched beyond the fill/mark path.
```

### 4.2 INFRA-A-000021 — `index_daily` SPX daily close for the SPXW PM settlement (serves L3)

```
Task INFRA-A-000021 (ledger prereg by the coordinator; family INFRA-A, not scored, no N). Role: Infra Agent, Rubric A.
Run run_e17ea14a45fa. Opus worker, fresh worktree of ~/quant/quant-vol-rsi (branch infra-a-spx-close from master
<current> or later). worker_done / ask as usual. No network, no spending, no sudo. Commit as INFRA-A-000021.

## Serves L3 of BOOK-000001: SPXW PM-settled options settle at the official SPX close; engine.md "Open item" says the
store has no `index_daily` SPX instrument. Add one, derived from owned data, with its availability stated.

Read first: docs/infra/store.md (index_daily: VIX family, SPX.SET, PUT/WPUT/BXM; A13 table), DATA.md, src/etl/ (the
index_daily builders), docs/infra/engine.md Options (SETTLEMENT_SOURCE), ~/quant/harness-eval/eval/checks/a_data.py
A1/A3/A7/A10/A11/A13 (read-only), the INFRA-A-000019 and -000020 reports for the worktree/judge procedure.

Definition (coordinator ruling): instrument `SPX` in `index_daily`, field `close` = the SPX cash index close of each
NYSE session, built from the SPX `bars_1m` 16:00 ET bar's close (the last RTH bar) — the official close is the 16:00
closing value published by S&P; the 1-minute bar's close differs from it by the closing-auction print (state the
magnitude on the A10 reconciliation below). available_ts = event_time + 15 min (16:15 ET, ASSUMED: the index close is
disseminated within minutes; recorded as ASSUMED in the manifest A13 table). No new raw source. Also field `open`
(09:30 bar open) for symmetry, nothing else.

Deliver: 1. failing A10-style reconciliation test first: on the third Fridays, `SPX.close` vs the next session's
`SPX.SET` is NOT the check (different instants); instead reconcile `SPX.close` against the OptionsDX chain's implied
forward at 16:00 (parity forward of the shortest expiry, through the fwdvar helpers) on 40 sampled dates: median |F −
close·e^{rτ}| / close ≤ 0.2 %, p90 ≤ 0.5 % — STOP and report if larger. 2. The ETL (canonical rebuild: this changes
code_sha → the snapshot id moves; batch with INFRA-B-000011 per TASKS 2026-11-17 and rebuild once; report the new id
and the 25-min rebuild). 3. Dev judge A 14/14 on the worktree; archive. 4. Suite. 5. store.md + DATA.md + A13 lines;
engine.md "Open item" closed with the settle_source default switched (INFRA-B-000013 key).
Hard rules: no edits to eval/, rubrics/, ledger, lockbox/, src/backtest (except the one default), strategies, rsi/,
STATE/TASKS. One logical change. worker_done: commits, reconciliation distribution, new snapshot id, A lines, suite.
```

### 4.3 COMP-L2 — unscored component screen for L2 (runs only after INFRA-A-000020 is on master AND the owner's ruling (a))

> Superseded in part on 2026-11-22 by `docs/decisions/2026-11-22-l2-line-module-brief.md` §3: the screen reproduces the
> rule's fills through the L2-MODULE package (built first; §2 there); the order after the owner's two actions is in §4 there.

```
Task COMP-L2 (unscored component screen of BOOK-000001 line L2; no trial id; ledger note by the coordinator; counts in N
through the book's prereg n_configs per ruling (a)). Run run_e17ea14a45fa. Opus worker, fresh worktree of
~/quant/quant-vol-rsi (branch comp-l2-screen from master <INFRA-A-000020 merge> or later). worker_done / ask as usual.
No network, no spending, no sudo, no judge command. Commit as COMP-L2.

## Rules of the screen (H2 rule 5 as a RULE on you; H2.1 rule 3; the transcript scan runs on your session):
- `Store.as_of` ONLY with T ≤ 2017-12-31 23:59:59 UTC in every call; no read of any date after it, no label, no zone
  file, nothing under ~/quant/ext or ~/quant/rsi-archive; the coordinator's scan flags any later date in a tool call.
- Commit the K-lines (verbatim from research/2026-11-22-book/cards/hypothesis_L2-vx-second-fwdvar.md §K as amended by
  docs/decisions/2026-11-22-book-design-review.md A1–A4) in your script's header BEFORE the first store read; one
  commit before any number, one after.
- STOP binding: if K0-c, K1 or K2 fails or K3 trips, write docs/knowledge/F3/killed/<L2 id>.md with do_not_retry_unless
  and stop; the book registers without L2.

Compute, through the feature runtime and Store.as_of, on 2013-05-20..2017-12-31 (weekly D = last NYSE session of the
ISO week, as the K0 script scripts/infra_a_000020_fwdvar_k0.py): K0-c the OLS R² of weekly Δdev_second on the ES move
15:15–16:00 ET of D (< 20 %); K1 NW(4) t of ΔF(D+4w) − F(D) on dev_second(D), same contract (t ≤ −2); K1-b mean ΔF over
4 weeks on weeks with dev_second ≤ expanding mean − 1 sd from 2015-03-30 (> 0); K2 the rule's own captured move from the
first Cboe row open after the entry decision to the first row open after the roll-week decision, −sign(z)·Δopen·1000·4
lots, NW(4) mean ≥ 3 × the 4-lot round trip (costs-1.4.0: quote the number); K3 the rule's position before 2015-08-24
and 2016-06-27 (STOP if SHORT on both); reported: β̂ of the second contract at 2017-12-31 with 4 lots, share of weeks with
a valid z, in-market share, roll-week exits, the per-week table (CSV). Output docs/knowledge/F3/scripts/comp_l2_out.md
+ the script. No PnL, no Sharpe, no engine run, no decision-block date.
worker_done: the five verdict lines with the numbers, the reported lines, the script and output paths, commits, every
ruling you had to make.
```

## 5. Re-review of the revision (research-book-design @ 618f035, 2026-11-22)

**Amendments.** A1–A11, W2/R6 and rulings (b), (c) landed as written (BOOK-DESIGN §9; L2 card §K: K3 = 2015-08-24 /
2016-06-27, K2 on Tuesday-open fills at 4 lots, NW(4), sample sizes; L3 card: Friday-chain IV, Tuesday first hedge,
±10 % universe, costs per 2 straddles, the placebo cited; book card: F6_book, {book, L1} grid with the lead 0.15 declared,
W8 entry dates written, config end 2025-06-30; (a) and (d) marked PENDING and not assumed). Two arithmetic nits for the
card, not blocking: (i) the D3 hurdle at N_raw 7 on 15.08 y is **0.77** (SR₀ = √(1/15.08) · E[max 7] = 0.2575 × 1.352 =
0.35; + 1.645/√15.08 = 0.42), the card says 0.79; (ii) "N 9 if ruling (a) counts screened lines" is **N 8** now that only
L2 would be screened (L3 withdrawn). The two-line arithmetic is right (0.70 + 0.50)/√2 = 0.85; lead over L1 alone 0.15;
N 5 → 7 with the grid; L1 enters at the config start (first FOMC window 2010-06-23), L2 at the first weekly decision on
or after 2015-03-30 with a valid z (hedge pairs met from 2014-05-19).

**A9 and the withdrawal — ruling.** The designer's precision is correct: F3-000011's placebo is the Londono–Samadi
calendar (short the E2 ATM straddle, long the E1 straddle, same strike, E2 − E1 ≤ 7 days, delta-hedged at each close)
on 2,138 non-release windows, i.e. the premium **increment** of 1–7 extra days of a short-dated ATM straddle — not an
outright seller. So an outright Monday→Friday ATM straddle seller's premium is, as an outright, **unmeasured on the
store**. It is nevertheless **bounded** by what was measured: the outright week's delta-hedged premium is the sum of its
day increments, and the measured increments are +0.60 bp of the index per 1–5-session window (whole 2010-23), +4.34
pre-2016, −0.58 on 2016-23, against a 8.24 bp quoted round trip; one crossing instead of two saves cost, not gross. The
L3 card's own pre-committed K2 bar (mean net > 0 **and** m₀ = gross/cost ≥ 3 at the rule's lots: cost 10–20 bp of S a
week at 2010-17 levels) cannot be met at any scaling of the increments (+1 to +8 bp a week gives m₀ 0.1–0.8), and the
literature's proportional premium (Dew-Becker's 13.7 % of straddle premium) gives m₀ < 2. A screen would therefore spend
an explore-block read to confirm a sign and magnitude the record already gives; by the review's rule ("if the honest
expectation given the placebo is below cost, the line is dropped before any screen") the withdrawal is **forced by the
record and the card's own bar, not a convenient reading**. Ruling: **WITHDRAWN stands** — no screen, no kill clause
(nothing was tested), the card kept as the record; L3 may re-enter only with a mechanism argument for why the outright
week's premium exceeds the sum of its measured day increments (none exists in the record), and then under ruling (a)
and (d). INFRA-B-000013 and INFRA-A-000021 are therefore suspended, not opened (below).

**INFRA-B-000013 — SUSPENDED** (ledger note; precedent: INFRA-B-000011 HELD, note 209). Pre-registered at seq 237 to
serve L3; Spark stopped its Implementer minutes after dispatch (ctx_7ce2625783a6, exited; worktree porbeagle on branch
infra-b-eod-quotes holds one uncommitted scenarios.py edit and no commit beyond master 4eb4ed2; untouched). Reason: the
owner's rule that no code is written unless it serves a strategy line in play; L3 withdrawn. Condition to resume: an
option line re-enters a book design or a standalone option card passes its T0 review (the brief in §4.1 stands as
written; a new prereg is not needed — the seq 237 record remains the trial's, with this note as its status).

**COMP-L2 brief (§4.3)** already carries the amended L2 card (4 lots, K2 on the rule's Tuesday-open fills, K3 on
2015-08-24 / 2016-06-27); no change. It stays held until the owner rules (a) and INFRA-A-000020 is adopted on master.

**The wing variance strip (BOOK-DESIGN §7 question 7; F3-000006r clause (b)).** Owner-only: F3-000006r's
`do_not_retry_unless` is a kill clause and docs/07 §3.3 reserves waiving one to the human. What the record supports: the
clause's (a) already allows "a longer sample" as the new data on which the own-strike premium must pass NW t ≥ 2 against
close-to-close RV — the 2010-23 EOD chains are that longer sample and were never used for the strip; (c) is met by the
EOD chains (quotes every session); (b) — a tail hedge that pays on rebound days, not a put strip — is the part a
size-only tail control does not meet, and it was written because the strip lost 414 k USD on the 15 rebound days among
its worst. The evidence for the wing premium is thinner than §7 states: F3-000005's VIX² − RV **t 4.00 is the ex-2020-03
line** (a post-hoc exclusion); the whole 2020-25 line is t 1.03 and 2022-25 t 2.13, on prints; the strip's own band
version was t 1.35 on 2022-25 (F3-000006r). Recommendation to the owner: **a research-only T0 card, no screen and no
registration**, under clause (a)'s longer-sample wording, with its tail line pre-committed as a question (what a
rebound-paying hedge would cost against the strip's premium on 2010-17) rather than a waiver of (b); the waiver is asked
only if that card's lines, written before any number, show the premium survives the hedge's cost. No code, no data read,
no spending until then.
