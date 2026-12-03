# BOOK-000001 package brief (build step B6): `src/strategies/book_v1/` composing L1 (F2-000012 verbatim) and the L2 module under W1–W8 — code and tests only, nothing registered

Coordinator (worker paddlefish), 2026-11-22. Inputs: the merged book card `research/2026-11-22-book/cards/hypothesis_BOOK-000001.md`
(W1–W8, R1–R7, the {book, L1} grid, entry dates), `research/2026-11-22-book/BOOK-DESIGN.md` §3–§5, the review
`docs/decisions/2026-11-22-book-design-review.md`, the L2 module brief and review (`2026-11-22-l2-line-module-brief.md`,
`2026-11-22-l2-module-review.md`), the killed card `docs/knowledge/F2/killed/F2-000012.md` (component clause),
`~/quant/harness-eval/docs/rubric_d_player_interface.md` §1–§5 (read-only), the F2-000012 PREREG payload
`docs/knowledge/F2/F2-000012.PREREG.json` (the template), `scripts/prereg_strategy.sh` of the judge (what the
coordinator runs at registration). H2.1 is in force (rsi-v4-h2.1 @ 06ebc7d; family `F6_book` frozen).

## 1. Decisions the brief fixes (each recorded as a book ruling before the prereg; the card is corrected by char through Spark)

| # | decision | why |
|---|---|---|
| B1 | **Trial id `F6-000001`**, family `F6_book`, hypothesis_id alias `BOOK-000001` in the payload; card and PREREG under `docs/knowledge/F6/` on the branch (`hypothesis_F6-000001.md`, `F6-000001.PREREG.json`); root `CANDIDATE.yaml` committed on the branch only (precedent: prawn / a85af46; never on master). | ledger ids are `<family prefix>-<6 digits>`; D1 reads `CANDIDATE.yaml.trial_id` |
| B2 | **L1 is master's `src.strategies.f2_prefomc_vix_gate` imported, not copied** (`git diff a85af46 master` on the package and config: identical to the registered tree); `f2.STRATEGY(f2.CANDIDATE, size_mult=m)` with `m` = book size_mult × lots_L1 / 4. The book never edits, subclasses or monkey-patches it. | the killed card's component clause: verbatim constants and code |
| B3 | **Per-line Context.** The engine gives the book one `Context`; the book builds one `Context(now, as_of, position, submit, cancel)` per line (the class takes callables; `src/backtest/strategy_api.py`): `now` / `as_of` / `cancel` pass through; `submit` stamps `tag` = the line id when the order's tag is empty (`dataclasses.replace`, Order is frozen) and keeps `L2.hedge` as is, then forwards to the engine and updates the line's **own ES ledger** (signed qty of its submitted ES orders); `position(inst)` returns the line's own ES ledger for `ES.c.0` and the engine position for every other instrument (only L2 trades VX). | W6 tags without touching L1's code; L2 re-sends an ES order whenever `ctx.position(ES) != es_target` and must see its own sub-position, not the net; L1 never reads a position |
| B4 | **ES netting = pass-through.** Each line's ES order is sent as the change in that line's own target, so the engine's one ES.c.0 position is Σ of the lines' sub-positions and "the order sent is the change in the sum" (R4) holds order by order; no cross-line order cancelling; the engine's vendor roll legs (tag `roll`, order_id 0) belong to the lines pro rata to their ES sub-positions at the roll (attribution only). | R4 as written; INFRA-B-000012 roll rule |
| B5 | **W2 from the book's own point-in-time shadow P&L (R2 corrected).** The card's R2 ("from the book's own `pnl_by_instrument` by tag") cannot run inside the engine (a strategy sees no fills or P&L). The sizing layer keeps, per line, a daily gross P&L at the line's **card lots**: positions at card lots (the sub-ledger rescaled by card_lots / current_lots) marked at the daily marks visible to the strategy — ES RTH close from `bars_1m`, VX `settle` (null → close) from `futures_daily`, both through `ctx.as_of` with the 14-day lookback at the next session's first decision instant (the L2 module's `_update_es` pattern); a fill is booked at the first visible mark after its submit (ES: the next bar's open; VX: the next Cboe row's open); costs excluded (the vol estimate, not a return). σ̂_i = sd of that daily series over NYSE sessions from the line's entry (flat days = 0, W3) × √252, expanding; used once the window spans ≥ 2 calendar years; reset at the first NYSE session of each calendar year: lots_i = max(card floor, round_half_up(50,000 / σ̂_i × lots_card)) clipped at **10 × card lots** (declared cap; every clip reported); size_mult multiplies the result. The shadow series is never read by any other decision and never printed, logged or committed on store data. | W2's three constants unchanged; R2's source replaced by the only point-in-time one; the cap is W7's "maximum any reset can produce" made declarable |
| B6 | **Applying a reset.** L1: a new `f2.STRATEGY(f2.CANDIDATE, size_mult=m)` instance at the reset when L1 is flat (its state is per meeting; `self.target` 0; it re-reads the VIX median from ctx), else at the first later session it is flat; L2: `set_lots(lots)` (module amendment A5), effective at its next weekly decision; open positions are never resized (W4). | verbatim L1; L2's expanding history must survive |
| B7 | **Entry / exit (W8).** L1 from the config start; L2 by its own warm-up (no seeding, review (iii)): first weekly decision with a valid z and ≥ 52 pairs, 2015-04-06 at the earliest; NaN feature → L2 flat by its own rule (the roll-week exit still executes), L1 runs on (R5). The book never ends early; config end 2025-06-30. | W8, R5, review (iii) |
| B8 | **Config** `configs/backtest_book_000001.yaml`: `ES.c.0` on `bars_1m` (clock, L1's instrument, the shared hedge) + every `VX.F.<expiry>` the store lists with expiry after 2010-06-01 as `{name, table: futures_daily, bar_seconds: 86400}` (the L2 generator with start 2010-06-01; say how many); `index_daily` VIX and `macro_events` are read through `ctx.as_of` (not streamed), as F2-000012's config; start 2010-06-01, end 2025-06-30; history_days 14; phases rth; costs-1.4.0; `fill: {model: next_open, impact: sqrt_Y1, on_cap: reject, latency_bars: 1, max_wait_bars: 60}`; `adv: {days: 20, fallback: 1000000}`; initial_cash 1,000,000; **risk: max_abs_position ES.c.0 120 (L1 ≤ 40 + L2 hedge ≤ 80 = 2 × 40 lots), default 40 (VX per contract), max_order_qty 80** (L2's largest flip at the cap); the judge scales by size_mult. | W7; the L2 config's engine keys; F2's |
| B9 | **Attribution** `src/strategies/book_v1/attribution.py::attribute(result_dir)`: split the judge-written `fills.parquet` by tag (`L1`; `L2` + `L2.hedge`; ES `roll` legs pro rata to the sub-positions at the roll, from `positions.parquet` and the tags' cumulative quantities); write each line's filtered `fills.parquet` / `positions.parquet` (ES rows = the line's sub-position with the book's mark; VX rows unchanged) into a temporary directory and call the line's own decomposition — L1 delta-one (implied 0, realized_harvested = its gross, hedge 0, spread_fees = its costs; W6), L2 `src.strategies.l2_vx_second_fwdvar.attribution.attribute` unchanged; return the four summed keys (`implied_paid`, `realized_harvested`, `hedge_cost`, `spread_fees`; identity to the engine net within the judge's 1 %) plus `by_line` (a nested dict; the judge reads the four). | W6; interface §4; the L2 module assumes a run directory of its own fills |
| B10 | **Handle.** `CANDIDATE = {"lines": ["L1", "L2"]}`, `GRID = [CANDIDATE, {"lines": ["L1"]}]` (G1 = L1 alone, ruling (b)); `STRATEGY(params=None, *, size_mult=1.0, train=None)`; `CANDIDATE.yaml`: `trial_id F6-000001, family F6_book, strategy src.strategies.book_v1, config configs/backtest_book_000001.yaml, fits_in_sample false, exposure directional, tail_hedge null, intended_size_mult 1.0, attribution {module: src.strategies.book_v1.attribution, function: attribute}`. `tail_hedge` is null because L2's ES leg is a beta hedge, not a tail hedge (the D9 hedge-effect test is not invoked); exposure `directional` (L1 long-only ES; L2 two-sided) is the coordinator's call at registration. | interface §1; card GRID |
| B11 | **The 149 USD chains and the snapshot.** The prereg pins `snapshot_id`; a purchase after it cannot enter the registered run (new snapshot = new registration). The owner's purchase decision must therefore precede the prereg; **default if unanswered when the package is ready: register on the current snapshot (0cd7bc2c…), L2 flat after 2023-12-29 by W8** (the card's "registration needs the chains" is corrected to this). | D1 snapshot check; W8 |
| B12 | **Prereg timing.** The book's prereg waits for INFRA-B-000014 merged and the L2 module switched (review (v), A4), and for the ruling-(a) sequence of §3; it never waits on the package alone. | review (v) |

## 2. Brief — BOOK-PACKAGE (not dispatched; Spark starts the Implementer when A1–A3/A5 of the L2 module are on its branch)

```
Task BOOK-PACKAGE (BOOK-000001 = trial F6-000001, family F6_book; CODE AND TESTS ONLY; nothing registers in this task).
Run run_e17ea14a45fa. Opus worker, fresh worktree of ~/quant/quant-vol-rsi, branch book-000001 from the L2 module branch
head l2-vx-second-fwdvar (after its amendments A1–A3, A5; rebased on master >= 660a1a4); later rebased by you onto master
once INFRA-B-000014 is merged and the module's A4 has landed (Spark tells you). No network, no spending, no sudo, no judge
command (the coordinator runs the judge). Commit as BOOK-000001 (git -c user.name=BOOK-000001 -c user.email=book@local).
worker_done / ask as usual; a blocker is an `ask`, not a workaround.

## HARD RULE (REDTEAM P3; D1; H2.1): you must not compute, print, log, plot or commit ANY PnL, return, Sharpe, drawdown,
## correlation, volatility (sigma-hat), reset lots table or K-line number of this book or of either line on store data.
## The only store runs are the ORDER-ONLY smokes of step 4 on a config ending 2017-12-31 (every Store.as_of at
## T <= 2017-12-31 23:59:59 UTC; the engine enforces it through the config end); you may print orders, fills, counts,
## dates and the reset lots as they appear IN ORDERS (quantities), nothing derived. The W2 shadow P&L and sigma-hat
## exist inside the strategy and are asserted on SYNTHETIC fixtures only; on store runs they are never read out.
## The coordinator's transcript scan runs on your session. A breach voids the package.

Read first: the book card (every W/R below is the card's; the coordinator's decisions B1–B12 in
docs/decisions/2026-11-22-book-package-brief.md section 1 correct R2, add the cap, the id, the handle), BOOK-DESIGN §3–§5,
the L2 module (src/strategies/l2_vx_second_fwdvar/, its rulings file, its brief and review), F2-000012's package on master
(src/strategies/f2_prefomc_vix_gate/strategy.py: it never reads ctx.position, orders untagged, re-instantiable when flat),
src/backtest/strategy_api.py (Context takes callables; Order is a frozen dataclass with tag), docs/infra/engine.md
(multi-table configs, risk keys, rolls, history_days), ~/quant/harness-eval/docs/rubric_d_player_interface.md §1–§5
(read-only), docs/knowledge/F2/F2-000012.PREREG.json (the payload template), docs/knowledge/F2/killed/F2-000012.md.

## The object (W1–W8 verbatim from the card; no constant is yours)
- Lines: L1 = f2_prefomc_vix_gate CANDIDATE {gate: median, window: 252}, 4 ES card lots, imported from master (B2);
  L2 = the l2_vx_second_fwdvar module, CANDIDATE {entry_z 1.0, lots 4}, 4 VX card lots, hedge floor 1 ES.
- W1 equal ex-ante risk (1/k each; no weight from combined PnL / correlation / Sharpe). W2 point-in-time inverse vol,
  annual, floored: sigma-hat_i from the line's own fixed-lot (card lots) daily gross P&L, flat days included, expanding
  from the line's entry, used once >= 2 years; reset on the first NYSE session of each calendar year:
  lots_i = max(card floor, round_half_up(0.05 * 1,000,000 / sigma-hat_i * lots_card)), clipped at 10 * lots_card (B5;
  every clip reported); before 2 years the card lots. W3 L1's sigma over calendar time. W4 positions never traded to
  rebalance; weights apply to new positions; lines on their own clocks. W5 no book-level drawdown rule. W6 one ES.c.0
  position; Order.tag = line id (L1 / L2 / L2.hedge); attribution per line summed (B9). W7 fixed lots between resets;
  risk caps as B8; size_mult scales every line together; equity 1,000,000; no compounding. W8 entry/exit as B7.
- R1 clocks are the lines'; R3 floors 4 ES / 4 VX (hedge floor 1 ES); R4 netting as B4; R5 a line's data ending makes
  it flat, the book runs to 2025-06-30; R6 nothing changes after a book number; R7 spike-date signs only from the
  scored run (you never read them).

## Package shape (src/strategies/book_v1/)
- __init__.py: CANDIDATE, GRID (B10), STRATEGY(params=None, *, size_mult=1.0, train=None) -> Book; train ignored.
- lines.py: LineSlot = {id, factory, card_lots, floor, cap, instance, es_ledger, entry_date, sizing state}; the per-line
  Context builder (B3); the L1 re-instantiation rule and the L2 set_lots rule (B6).
- strategy.py: class Book(on_start(seed, config) -> passes config to the lines' on_start where they have one;
  on_bar(ctx) -> for each line in order [L1, L2]: line.on_bar(line_ctx); the sizing layer's daily update and the annual
  reset at the first NYSE session of the year before any line decides). Picklable (the engine deep-copies); DIAG sink
  as the L2 module (module-level dict by diag_id) recording per reset: date, line, sigma-window span in days, lots_new,
  clipped (bool) — on store runs the smoke prints the DATE, LINE and LOTS only (the lots appear in orders anyway).
- sizing.py: the pure functions: reset_lots(sigma_hat, lots_card, floor, cap, v=0.05, E=1_000_000) ; sigma_hat(daily
  pnl at card lots, from entry) ; shadow P&L bookkeeping (positions at card lots x visible marks; fills at the first
  visible mark after submit; ES vendor-roll day: open -> close within the new contract, as the L2 module's _update_es).
- attribution.py: attribute(result_dir) as B9 (tag split; roll legs pro rata; per-line temp dirs; L1 delta-one; L2's own
  function; four keys + by_line). Reads only the judge-written run files (`# judge:allow`, <= 3 lines per file).
- configs/backtest_book_000001.yaml (B8; generated by a script under docs/knowledge/F6/scripts/, do not hand-edit) and
  configs/backtest_book_smoke_2013_2017.yaml (same instruments; start 2013-05-20, end 2017-12-31; the ONLY config you run
  on store data).
- CANDIDATE.yaml at the worktree root (B10), committed on the branch; docs/knowledge/F6/hypothesis_F6-000001.md = the
  book card copied from research/2026-11-22-book/cards/hypothesis_BOOK-000001.md with the corrections B1/B5/B8/B11
  applied and a "Rulings" table (B1–B12 + yours); docs/knowledge/F6/F6-000001.PREREG.json drafted from
  F2-000012.PREREG.json's keys with hypothesis / single_change / mechanism / counterparty / rules / cost_version
  costs-1.4.0 / thresholds "D v2.3" / trial_budget 2 / n_configs 2 / grid / expected_gates (the card's
  expected_rubric_move) / exposure / tail_hedge / fits_in_sample / intended_size_mult / attribution / data_window /
  transitional_rule or screen note (section 3) / diagnostics_unscored / pre_prereg_smokes / card / lines
  ["F2-000012", "L2 (card path)"] / snapshot_id = the current manifest id in data/snapshots (full 64 hex) — WITHOUT
  code_sha, config_hash, tree_sha256, files_sha256 (the coordinator's prereg_strategy.sh fills them at registration).
  NOT registered: no ledger write, nothing in TASKS/STATE.

## Deliver, in this order (tests first; commit 1 = the failing tests)
1. tests/test_book_v1.py on synthetic fixtures (tests/engine_util; the L2 tests' SeriesFeature for L2's feature; a
   synthetic macro_events + index_daily VIX frame for L1 as tests/test_f2_prefomc_vix_gate.py builds them):
   a. contract: CANDIDATE / GRID / STRATEGY signature, picklable, deterministic (two runs, same digest).
   b. composition: on a fixture where both lines trade, the book's orders == the union of each line's standalone orders
      (same instruments, sides, qtys, submit_ts) with tags L1 / L2 / L2.hedge; the engine ES position == L1 + L2
      sub-ledgers at every bar.
   c. L2 sees its own ES sub-position: with L1 long 4 ES, L2's hedge is sent once and not re-sent; L1's orders are
      unaffected by L2's position.
   d. G1 (lines [L1]) reproduces f2.STRATEGY(f2.CANDIDATE) standalone orders and fills exactly on the same fixture.
   e. W2: a synthetic shadow series with known sd -> reset lots per the formula; floor; cap and the clipped flag; no
      reset before 2 years of history; the reset applies to new positions only (an open L2 position keeps its lots to
      its roll-week exit); L1 re-instantiated only when flat; size_mult 2 doubles every line's lots and the reset.
   f. W8: L2 enters only once its warm-up holds; L1 trades from the start; a NaN L2 feature makes L2 flat and leaves L1
      trading; the run reaches the config end.
   g. attribution: on a costed synthetic run with both lines and an ES vendor roll, Σ lines == engine net to 1e-6 and
      spread_fees == Σ fill costs; by_line has both lines; the roll legs are split pro rata.
   h. visibility: rows appended after a decision instant change nothing up to it (both lines).
   i. configs: instruments (ES first, the VX list), window, caps, keys; the smoke config differs only in start/end.
2. The package + the two configs + the generator (commit 2).
3. The card copy, the Rulings table and the PREREG draft (commit 3; no number anywhere).
4. Order-only smokes (the ONLY store runs): backtest_book_smoke_2013_2017.yaml at CANDIDATE and at G1, size_mult 1:
   print the first 20 and last 20 orders and fills (ts, instrument, side, qty, price, tag), counts per instrument and
   per tag, L2's first weekly decision with a valid z, the reset dates with the lots they set (per line), roll-week
   exits, n_roll_held; NOTHING ELSE (no pnl_daily, positions value, summary field; run dir in scratch, `ls` only).
   Commit under docs/knowledge/F6/BOOK-000001-smokes.md (the PREREG's pre_prereg_smokes cites it).
5. Full player suite in the background (summary line + wall; the manifest test needs a cero-style canonical mirror or
   the main workspace, see the L2 review (ii)).
6. One branch, no merge, no rebase unless told.

Hard rules: no edits to eval/, rubrics/, TRIAL_LEDGER.jsonl, holdout/, lockbox/, STATE.md, TASKS.md, rsi/, src/etl/,
src/backtest/, src/oms/, src/data/, src/features/, features/registry.yaml, data/, research/, docs/knowledge/F2/,
src/strategies/f2_prefomc_vix_gate/ (verbatim), src/strategies/l2_vx_second_fwdvar/ (the L2 Implementer's; an `ask` if
you need a change); ctx only; every constant sourced; no number from memory; no PnL (above); no store date after
2017-12-31 in any tool call.
worker_done (three sentences + facts): commits, the test list, the smoke counts per tag and the reset dates/lots, the
VX contract count, the suite line + wall, every ruling you had to make (the shadow-P&L fill convention, the
re-instantiation moment of L1, the roll-leg split), the PREREG draft path.
```

## 3. The two sequences after the package (so nothing waits on a missing answer)

**With ruling (a) granted:** COMP-L2 first (the L2 module brief §3 as amended: the 2013–2017 screen config; explore block;
`Store.as_of` ≤ 2017-12-31; transcript scan; **STOP binding** — a STOP kills L2 (failure-library entry) and, with L1
killed standalone, nothing registers: the book package is then shelved, not merged) → the L2 card's §K filled with the
verdicts and the screened line listed in the book's `n_configs` at full weight (n_configs 3: CANDIDATE + G1 + the
screened L2; N_raw 5 → 8; the hurdles move to the card's "N 9" column less one) → INFRA-B-000014 merged, A4 landed, the
book branch rebased → the owner's purchase decision (B11; default: current snapshot) → the coordinator registers
(`prereg_strategy.sh`; two commits before any number, as F2-000012 R11: the package + card, then the payload pinning
code_sha) → the frozen D gate on rsi-v4-h2.1.

**With no ruling by the time the package is ready:** the default under the rules in force is the **H2 transitional rule**
(T0 card → T2 prereg on the full window, no screen; H2.1 rule 3 stops T1 only). Then: the L2 card's §K header is
amended to "pre-committed, UNRUN: no screen ran (ruling (a) not given); every K line is reported from the scored run
only, after the gate, under R7's rule; no STOP line binds before the gate" and the book card's PENDING paragraph says
the same; the PREREG carries `transitional_rule` (as F2-000012's) with the K lines under `diagnostics_unscored`;
n_configs 2 (N_raw 5 → 7; the card's "N 7" hurdles: D3 ≈ 0.79, D6 0.77, D7 at SR ≥ 0.5). The rest of the sequence is
the same (INFRA-B-000014 + A4 → purchase decision → prereg → frozen D). If the owner grants (a) after the prereg, the
screen cannot run on a registered line's explore block (the registration pins the object; a screen then is a
post-registration look at the sample) — so **(a) must be answered before the prereg or it is moot for BOOK-000001**;
Spark should say so to the owner once, with this brief.

In both: nothing registers before INFRA-B-000014 + A4; the module and the package reach master only inside the book's
artefact merge after the gate; the order-only smokes are the only numbers anyone sees before the frozen D.
