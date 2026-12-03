# COMP-L2 — the pre-committed component screen of BOOK-000001 line L2, final brief for dispatch (ruling (a) granted 2026-11-22)

Coordinator (worker paddlefish), 2026-11-23. Authority: the owner's ruling (a) of 2026-11-22 PST ("yes to all your
recommendations, continue"; `rsi/HARNESS_REVISIONS.md` "Owner rulings of 2026-11-22"; ledger note seq 249). Supersedes
the COMP-L2 texts of `docs/decisions/2026-11-22-book-design-review.md` §4.3 and `docs/decisions/2026-11-22-l2-line-module-brief.md`
§3. Base: the L2 module branch `l2-vx-second-fwdvar` @ **c35fb8e** (A4 applied: ids through `ctx.instruments`; on master
cd4d2b2), config `configs/backtest_l2_screen_2013_2017.yaml` (start 2013-05-20, end 2017-12-31). The screen's opening
ledger note is seq 250; its closing note follows the result. Not dispatched by the coordinator; Spark starts the worker.

## What the screen is and is not

It measures **exactly the five pre-committed K lines of the L2 card as amended and merged** (`research/2026-11-22-book/cards/
hypothesis_L2-vx-second-fwdvar.md` §K: K0-c, K1, K1-b, K2, K3) on the explore block, each against its pre-written
threshold, plus the card's "reported, no verdict" lines. Nothing else is computed: no full-window number, no Sharpe or
drawdown of the line, no number beyond what a K line defines, no parameter variation, no second look, no alternative
definition when a line fails. The worker does not interpret a failure and proposes no rescue. A STOP shelves the book
package (with L1 killed standalone, nothing registers; the coordinator records it). Pass or STOP, the line counts at
full weight in the book's prereg `n_configs` (ruling (a)(iii)).

## The brief (fenced, for dispatch)

```
Task COMP-L2 (unscored component screen of BOOK-000001 line L2; no trial id; ledger notes seq 250 (opened) and the
closing note by the coordinator; the line counts in N through the book's prereg n_configs, pass or fail). Run
run_e17ea14a45fa. Opus worker, fresh worktree of ~/quant/quant-vol-rsi, branch comp-l2-screen from l2-vx-second-fwdvar
@ c35fb8e (do not merge, do not rebase). No network, no spending, no sudo, no judge command, no dispatch. Commit as
COMP-L2 (git -c user.name=COMP-L2 -c user.email=comp@local). worker_done / ask as usual; a blocker is an `ask`.

## THE RULES (each a hard rule; a breach voids the screen and is reported, never patched)
R1 Store.as_of ONLY with T <= 2017-12-31 23:59:59 UTC in EVERY call of this session, including any engine run (the
   screen config's end enforces it there) and any feature evaluation; no read of any store date after 2017-12-31; no
   label file, no zone file, nothing under ~/quant/ext or ~/quant/rsi-archive; nothing from memory. The coordinator's
   rule-5(b) transcript scan runs on your session afterwards.
R2 Commit the K lines VERBATIM (the card's section K table as it stands on master: definitions, thresholds, the STOP
   sentence) in the header of your script BEFORE the first store read (commit 1 = the script with its header and no
   output). Commit 2 = the outputs. No other commit; no edit of any constant after commit 1.
R3 Compute exactly the five K lines and the "reported, no verdict" lines below. Nothing else: no pnl_daily, no
   positions value, no summary.json field, no Sharpe, no drawdown, no full-window or decide/gate-block number, no
   parameter variation, no second definition of a line, no re-run with a change. If a line cannot be computed as
   written, STOP computing, say exactly why in an `ask`, and wait.
R4 You do not interpret a failure, do not propose a rescue, do not suggest a threshold or window. You report the
   measured value and the verdict per line and stop.
R5 Data path: the registry feature through src/features/runtime (the K0 script's loader) and Store.as_of at T =
   2017-12-31 23:59:59 UTC (or earlier); the module src/strategies/l2_vx_second_fwdvar for the rule's own decisions
   through an ORDER-ONLY engine run of configs/backtest_l2_screen_2013_2017.yaml (seed 1, size_mult 1.0, run dir in
   your scratch; read orders.parquet and fills.parquet ONLY: ts/submit_ts, instrument, side, qty, tag, price — never
   pnl_daily.parquet, positions.parquet, summary/stats).

## THE LINES (the card's section K verbatim is in your header; this is the operational reading, nothing added)
Weekly sample: ISO weeks; D = the last NYSE session of the week (as scripts/infra_a_000020_fwdvar_k0.py); dev_second(D)
= the registry feature vx_fwdvar_dev_second evaluated through the runtime at the K0 script's instant for D; `_second`
valid rows only; the contract designated second on D = fwdvar.designate(D)[1]; F(.) = that contract's Cboe settle
(null -> close, R4 of the module) from futures_daily.
K0-c  asynchrony: OLS R^2 of weekly d(dev_second) on the ES move 15:15-16:00 ET of D (bars_1m, the 15:15 open to the
      16:00 bar close, as R-Micro-003), 2013-05-20..2017-12-31 over the valid weeks. PASS iff R^2 < 0.20.
K1    mechanism: OLS of dF = F(D+4w) - F(D) (VIX points, the same contract designated second on D; D+4w = the D of the
      ISO week four weeks later; weeks with no settle at D+4w dropped) on dev_second(D), 2013-05-20..2017-12-31,
      Newey-West t with 4 lags. PASS iff t <= -2.
K1-b  long leg: weeks with dev_second(D) <= expanding mean - 1 expanding sd (moments over the valid values up to and
      including D, sample sd; defined from the 250th valid value, i.e. from 2015-03-30), 2015-03-30..2017-12-31: the
      NW(4) mean of dF over the following 4 weeks. REPORTED with its verdict (PASS iff mean > 0); NOT a STOP line (the
      card's STOP sentence names K0-c, K1, K2, K3).
K2    cost (the rule's own fills): from the order-only run's orders.parquet, every VX entry decision of the rule
      (tag L2, the opening order of a contract: side gives sign(z): sell = short, buy = long) and its closing decision
      (the order that closes that contract at the roll-week decision), 2015-03-30..2017-12-31; for each: captured =
      -sign(z) x [open of the FIRST Cboe row of that contract dated AFTER the closing decision date - open of the
      first Cboe row dated after the entry decision date] x 1000 x 4 lots, in USD, the opens read with Store.as_of
      (T = 2017-12-31 23:59:59 UTC, futures_daily, field open) - NOT the fill prices (they carry costs). NW(4) mean over
      the entries. PASS iff mean >= 1,920 USD (3 x the 4-lot round trip at costs-1.4.0; quote the round-trip number you
      read from configs/costs.yaml in the output, with its derivation 8 sides x the per-side cost at 4 lots).
K3    tail signs: the rule's VX position at the open of 2015-08-24 and of 2016-06-27 = the cumulative signed VX
      quantity from orders.parquet with submit_ts strictly before 09:30 ET of that date (the position decided at the
      preceding Monday's decision). STOP iff SHORT (net negative) on BOTH dates; else PASS.
Reported, no verdict: the module's beta_hat at the last weekly decision of 2017 (from the order-only run's DIAG
record, 1-lot slope; state 'per lot'); share of weekly decisions 2015-03-30..2017-12-31 with a valid z; in-market share
of those weeks; count of roll-week exits; the per-week table (CSV: D, dev_second, z or NaN, contract, F(D), dF_4w,
in_market, action) under docs/knowledge/F3/scripts/comp_l2_weekly.csv.

## VERDICT RULE
Per line: PASS / FAIL (K3: PASS / STOP) against the threshold above, the measured value stated. Screen: **PASS iff
K0-c PASS and K1 PASS and K2 PASS and K3 PASS**; otherwise **STOP** (K1-b does not bind). No partial pass, no 'near
miss', no re-measurement.

## OUTPUTS (commit 2)
- docs/knowledge/F3/scripts/comp_l2_screen.py (the script; header = the K table verbatim, committed first) and
  docs/knowledge/F3/scripts/comp_l2_out.md: one table (line, definition as read, sample size, measured value,
  threshold, verdict), the screen verdict line, the reported lines, the K2 round-trip derivation, the run dir listing
  (names only), the exact Store.as_of T used, wall time.
- The L2 card research/2026-11-22-book/cards/hypothesis_L2-vx-second-fwdvar.md: in section K, the 'seen before?'
  column of each line becomes 'screened 2026-11-23: <value>, PASS|FAIL|STOP' and a 'Screen result' paragraph under the
  table with the screen verdict, the script and output paths and the opening note seq 250; the header's '(a) PENDING'
  becomes '(a) GRANTED 2026-11-22'. No other edit of the card; no edit of the book card (the book Implementer's).
- On STOP only: docs/knowledge/F3/killed/L2-vx-second-fwdvar.md (the failure-library entry: the failed line(s) and
  values, the K lines as pre-committed, `do_not_retry_unless`: (a) a new T0 card with a different mechanism line or
  object, written before any number; (b) new data (the 149 USD chains or intraday VX) that changes the measured input)
  — written without interpretation.

## WHAT YOU MAY PRINT / COMMIT
The K values and verdicts, sample sizes, counts, dates, the reported lines, the CSV, the opens you read for K2 (by
contract and date), the round-trip cost derivation, orders/fills counts of the order-only run. Nothing else.

worker_done (three sentences + facts): the five verdict lines with values, the screen verdict, the reported lines,
commits (header first), the output paths, the Store.as_of T used, anything you could not compute as written.
```

## After the screen (for Spark; the coordinator's own steps)

* Coordinator: rule-5(b) scan of the screen session (verdict recorded), the closing ledger note (verdict and values),
  merge of comp-l2-screen as research (card §K filled), TASKS line. On STOP: the killed card merged, the package shelved,
  the owner told.
* **On PASS — the book Implementer (dispatch of the book package) changes, in one commit on book-000001:** (1) the card
  copy `docs/knowledge/F6/hypothesis_F6-000001.md`: the PENDING paragraph on ruling (a) becomes "GRANTED 2026-11-22
  (owner: 'yes to all your recommendations, continue'); COMP-L2 PASSED <date>: K0-c <v>, K1 <v>, K1-b <v>, K2 <v>,
  K3 <signs> (notes seq 250/<closing seq>)"; `budget`: n_configs **3** (CANDIDATE, G1, the screened L2 at full weight),
  N_raw **5 → 8**; `expected_rubric_move`: the hurdles at N 8 (D3 under V = 1/years ≈ 0.80 between the card's N 7
  0.79 and N 9 0.82; D6 0.77; D7 at SR ≥ 0.5 unchanged); the line L2 entry quotes the screen values; ruling (2)
  recorded as a new ruling row R8 "W2/W3 confirmed by the owner 2026-11-22 for the scored trial; event-day exposure
  disclosed (review §4)"; (2) `F6-000001.PREREG.json`: `n_configs` 3, `trial_budget` 3, `transitional_rule` replaced by
  "H2 transitional rule with the component-screen clause (ruling (a) granted 2026-11-22): COMP-L2 passed on the
  explore block (notes seq 250/<closing>), screened line at full weight; no other screen"; `expected_gates` at N 8;
  `lines[1]` gains "screened PASS"; (3) the research book card's PENDING paragraph is the design worker's (char) —
  the same sentence, through Spark. The GRID stays two members (D4's PBO runs on the grid; the ledger's N counts
  `n_configs`; the judge checks `n_configs ≥ 1` only).
* **Order after a pass:** ask the owner about the 149 USD purchase → WITH a purchase: the INFRA-A ingest trial (options_eod
  2024-01..2025-06, brief from the coordinator), rebuild, frozen A gate, adopt, then the prereg on the NEW snapshot
  (the PREREG's `snapshot_id` and the book's `data_window` updated; L2 runs to 2025-06-30 by W8); WITHOUT: the prereg
  on snapshot 0cd7bc2c… with L2 flat after 2023-12-29 (W8), as drafted. Then the coordinator registers
  (`prereg_strategy.sh`, two commits before numbers) and runs the frozen D on rsi-v4-h2.1 on an idle box (hours).
* The post-merge frozen audit A/B on master (owed since INFRA-B-000012): the coordinator runs it as the one heavy job
  immediately after the screen's result is in and before the prereg (≈ 50 min: A ≈ 25, B ≈ 22), so it delays neither
  the screen nor the gate (the prereg waits on the owner's purchase answer anyway).
