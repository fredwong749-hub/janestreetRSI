# L2-MODULE review — branch `l2-vx-second-fwdvar` @ 862b546 (worktree pickerel, dispatch ctx_813f47295c65): rulings (i)–(v), amendments, INFRA-B-000014

Coordinator (worker paddlefish), 2026-11-22. Brief under review: `docs/decisions/2026-11-22-l2-line-module-brief.md` §2.
Nothing on the branch was edited; amendments go to the Implementer through Spark. No store date after 2017-12-31 was read
for this review; the one store call made is the undated instrument **listing** of `options_eod` (metadata, §2 (v)).

## 0. Verdict

**Accepted as the L2 line module for the book package, with amendments A1–A5 below (A3 held until INFRA-B-000014 is on
master) and three card corrections C1–C3 for the card's owner (worker char) before the book's prereg.** The diff is
inside the brief's scope (`src/strategies/l2_vx_second_fwdvar/{__init__,strategy,attribution}.py`, two generated
configs, `tests/test_l2_vx_second_fwdvar.py`, `docs/knowledge/F3/L2-MODULE-{rulings,smokes}.md`, two scripts under
`docs/knowledge/F3/scripts/`; 1,946 lines, no edit elsewhere). Hard rules kept: ctx only (no `Store` import; the
attribution reads the judge-written run files and the VIX closes on two `# judge:allow` lines, the F3-000015 R9 pattern,
under the judge's cap of 3; the engine's private `_default_store` helper is the same device F3-000015 uses); every
constant sourced to the card; no PnL, return, Sharpe, drawdown, regression or K-line number in any committed file (the
smoke doc holds orders, fills, counts and dates only — the hedge quantity 3 ES at 4 lots is an order quantity the brief
asked for; it bounds β̂ coarsely and is noted, not a result). Tests a–h of the brief are present (19 synthetic tests
pass; the hedge table across β̂ ∈ {−0.2, 0, 0.05, 0.125, 0.2, 0.3, 0.375, 0.41, 0.6} → {0, 0, 1, 1, 1, 1, 2, 2, 2} signed
by the VX side; the 1-lot floor; 8 lots 0.41 → 3; z warm-up; NaN → hold; PIT on future rows; β̂ from rows before the
decision; fills at the next row's open; in-flight orders not re-sent; the D12 identity on a costed synthetic run with the
ES roll legs; size_mult; the configs). Smokes: order-only on 2015-03-30..2017-12-31 (16 orders / 16 fills / 0 rejected
at size_mult 1; the ctx feature path equal to the registry runtime on 142 of 144 weekly instants, the other 2 NaN on
both sides). The Implementer's rulings 1–13 are consistent with the card as amended (A1–A4) except where §2 says
otherwise. The transcript scan of the Implementer's session (the brief's "scan to follow") runs when Spark forwards the
session file; the committed artefacts are clean.

## 1. Facts checked (so the next reader need not)

| item | checked | result |
|---|---|---|
| commits | d4fea70 (tests first) → 06b557d (package + configs) → e54a55b (smokes + rulings 1–12) → 862b546 (ruling 13) from a0f7d87 | as reported |
| scope | `git diff --stat a0f7d87..862b546` | 10 files, +1,946; nothing under eval/, rubrics/, src/backtest, src/data, src/features, src/etl, research/, the card |
| ctx only | grep `Store(`, `src.data.store` in the package | none; `_default_store().as_of` once in attribution.py on a `# judge:allow` line (2 such lines in the file) |
| no number | read `L2-MODULE-smokes.md`, `L2-MODULE-rulings.md`, the smoke script | orders / fills / counts / dates only; no pnl_daily, positions value or summary read |
| constants | strategy.py header | each sourced to the card / costs.yaml / the brief |
| suite | the Implementer's 2 failed / 1728 passed / 7 skipped | the two failures are (i) and (ii) below; neither is a defect of the module |
| F2-000012 code on master vs the registered tree a85af46 | `git diff a85af46 master -- src/strategies/f2_prefomc_vix_gate configs/backtest_f2_prefomc_vix_gate.yaml` | identical (the book's L1 "verbatim" can import master's package) |

## 2. Rulings

### (i) `tests/test_engine_lookahead.py::test_strategies_import_no_store_or_pandas_readers` — narrowed on master (660a1a4), not weakened

The guard (INFRA-B-000001) asserted three raw substrings over every file under `src/strategies`: `src.data.store`,
`Store(` and `read_`. The third matched the rubric's **mandated** D12 key `spread_fees` and the §4-contract
`pd.read_parquet` of the judge-written `fills.parquet` / `positions.parquet` — every `{module, function}` attribution
module trips it by construction (F3-000015's `attribution.py` in worktree sixgill has the identical strings). Ruling:
the guard now matches reader **calls** (`read_<name>(` not preceded by a word character, so `spread_fees` is not a
hit) and exempts lines carrying `# judge:allow <reason>` exactly as the judge's B3 scan does, with the judge's cap of
3 such lines per file asserted; `src.data.store` and `Store(` stay absolute. What it protects — no strategy module
imports the Store or reads a file on its own — is unchanged; the reader-call form is strictly what the old substring
meant. Done on master by the coordinator (commit 0068736, merge 660a1a4; 30 passed with `test_infra_d_toy_contract.py`),
so the L2 branch needs no test edit: **A1** rebase onto master ≥ 660a1a4.

### (ii) `tests/test_a1_schema.py::test_manifest_contract` — environmental, no gap

The test hashes `data/canonical/**/*.parquet` with `Path.rglob` and compares with the newest manifest. In the pickerel
worktree `data/canonical/` holds **per-table symlinks** (`bars_1m -> ~/quant/quant-vol-rsi/data/canonical/bars_1m`, …);
Python 3.12's `rglob` does not descend a symlinked directory, so it sees 0 parquet files (verified read-only: 0 in
pickerel vs 91,373 on the real tree). The cero and prawn worktrees mirror the **directory tree** (real
`instrument=…` directories under each table, leaves linked) and the same test passed there under the frozen judge's B13
(INFRA-B-000012: 1,624 tests, B13 PASS). The test keeps its purpose (the manifest describes the real tree); it is not
changed. **A2 (environment):** set the worktree up as cero's (`cp -rs` of the canonical tree, or run the suite from the
main workspace); report the suite line again. Not a code gap of the module.

### (iii) Seeding — not needed; the card's entry rule is honoured by the line's own config and by the book's

The feature is evaluated at every session's decision instant (ruling 1), and its chain date is the **previous** session
(at Monday 09:31 ET both the chain and the Cboe row are Friday's). The feature's tradable-start fact — the second
contract's 250th valid session is 2015-03-30 — therefore means: the 250th valid value becomes visible at the
2015-03-31 decision, and the **first weekly decision that can carry a valid z is Monday 2015-04-06**, not 2015-03-30
itself (whose visible chain is 2015-03-27, at most the 249th). The card's "first z 2015-03-30" is the feature's own date;
the book card's W8 wording ("2015-03-30 itself if its z is valid, else the first later Monday with one — the Implementer
reports the realised date") already covers it, so no W8 change is needed (C3 records the convention). With the line's
own config (start 2013-05-20) and the book's (start 2010-06-01; the feature is NaN before 2013-05-20) the history runs
from the first valid value and reaches 250 exactly where the feature does: **no seeding**. The smoke window's
2016-04-04 is an artefact of starting the history at 2015-03-30 and is correctly labelled as such. One consequence for
the screen: COMP-L2's K2 must not run on the smoke config. **A3 (config):** add `configs/backtest_l2_screen_2013_2017.yaml`
(start 2013-05-20, end 2017-12-31, otherwise the generated config; the `Store.as_of` cap holds) and run the same
order-only smoke on it, reporting the first weekly decision with a valid z and the first hedged decision (explore-block
dates; allowed by the brief) and the counts; COMP-L2 (§4 of the module brief) uses that config.

Ruling 1's choice "the current value inside the moments, sample sd" is a definitional choice the card leaves open ("over
all valid past values" reads as exclusive). Either is point in time; what matters is that the registered object says
which. The module's reading stands; **C2** corrects the card to it.

### (iv) Hedge β̂ — per VX lot, confirmed; the card is corrected before registration (C1)

The card's hedge sentence regresses the "weekly **4-lot** long-VX P&L" and then multiplies β̂ by 4 again. Taken
literally that is 16× the per-lot hedge and contradicts the card's own A3 arithmetic ("at 4 lots β̂ ≥ 0.125 maps to
≥ 1 ES; 0.375 → 2"), its comparison with the front's per-lot 0.41 (F3-000015 R5, a 1-lot regression) and the brief's
hedge table (0.41 at 4 lots → 2 ES). The module's ruling 2 (β̂ = the per-lot slope; ES = sign(VX) × max(1,
round_half_up(β̂ × lots))) is the only reading consistent with all three and is what `test_hedge_table_at_four_lots`
asserts. **Confirmed.** C1: the card's sentence becomes "weekly **1-lot** long-VX settle-to-settle P&L in USD"
(everything else unchanged). The smoke's 3 ES per 4-lot entry is consistent with the per-lot reading (it would read
12, capped at 8, under the 16× one).

### (v) The feature through ctx on a generated strike grid — accepted for the explore block and the package build; an engine listing hook (INFRA-B-000014) is required before the book's prereg

Facts from the `options_eod` instrument **listing** (undated metadata; no row read): 633,885 `SPXO.*` ids (SPX 96,293,
SPXW 537,592); every strike is an integer multiple of 5 for every expiry **except SPXW 2023-09-11** (38 ids at
1206, 1407, 1608, …, 5628: 19 strikes × C/P), and that expiry falls inside a second-contract expiry window of 2023;
the largest strike of any expiry ≤ 2025-06-30 is 9,200 (12,000 only on 2025–2028 expiries), so the 12,000 ceiling is
safe on owned data. Hence the generated grid returns exactly the registry's rows for 2010–2022 and 2024–2025 (and the
smoke's 2015–2017, as the 142/144 equality shows) and **diverges from the registry feature on the decision dates whose
windows contain 2023-09-11** by those 38 contracts' contribution (whether their quotes pass the feature's bid > 0 filter
was not checked: that would be a dated row read in the decide/gate block). The lockbox listing is unknown.

This is not a B3 (look-ahead) matter — both paths use the same undated listing and `ctx.as_of` gates every row — it is a
**fidelity** matter: the registered object says "the ctx feature `vx_fwdvar_dev_second`", and the book's gate runs
through 2023. Ruling: (1) the grid path is acceptable for everything that stays inside the explore block (COMP-L2's K
lines, the order-only smokes) and for building and testing the book package; (2) **the book does not register on the
grid path**: an engine listing hook is the clean fix, named **INFRA-B-000014** (§5 brief), one small `src/backtest`
change with its frozen B gate, after which the module switches (**A4**, held until the hook is on master) and the smoke
equality is re-run. A step-1 grid (×5 ids per instant) was rejected as a cost without a guarantee (a vendor id can be
anything); a hard-coded list of the 38 ids was rejected as a data-derived constant that does not cover the lockbox.
The hook also makes the ctx path cheaper (the registry's ≈ 1–2 k ids per instant instead of ≈ 50 k generated).

Point-in-time form of the hook (the reason it is not a bare listing): the undated listing of an expiry's strikes grows as
the index moves, so a raw listing read at T would reveal strikes added after T — a channel the generated grid does not
have. INFRA-B-000014 therefore returns the ids with **at least one row visible at `ctx.now`**; for the registered feature
that is the same set of rows (ids without visible rows contribute nothing to `fwdvar.details`), and a strategy learns
nothing it could not learn from `ctx.as_of`.

## 3. Amendments to the Implementer (through Spark, dispatch ctx_813f47295c65; branch only, no card edit)

* **A1** Rebase (or merge master) onto master ≥ 660a1a4; the guard failure is gone; the suite's remaining failure is (ii).
* **A2** Environment: mirror the canonical tree as cero's worktree does (real directories, linked leaves) or run the suite
  from the main workspace; report the suite line once more (expected: 0 failed).
* **A3** Add `configs/backtest_l2_screen_2013_2017.yaml` by the same generator (start 2013-05-20, end 2017-12-31; the
  config's end is the `Store.as_of` cap); run the order-only smoke on it at size_mult 1 and append the output to
  `L2-MODULE-smokes.md` (orders / fills / counts; the first weekly decision with a valid z, the first hedged decision, the
  roll-week exits; nothing else). Ruling 12 in `L2-MODULE-rulings.md` gains one line: "coordinator 2026-11-22: no seeding;
  the line's own and the book's configs honour the card; COMP-L2 uses the 2013–2017 config".
* **A4 (held until INFRA-B-000014 is on master)** `FwdvarSecondFeature.dev` requests the option ids from
  `ctx.instruments("options_eod", prefix="SPXO.", windows=...)` (the hook's exact signature from its merge), filtered to
  the expiry windows as `src/features/runtime._spx_option_ids` filters (replicate the bisect filter in the strategy; do
  not import runtime); `option_id_grid` is removed; the smoke equality (ruling 3) is re-run and the count reported;
  ruling 3 is rewritten to state the hook. One commit, one test (a synthetic listing with an off-grid strike and an
  unlisted-at-T id).
* **A5** Add `set_lots(lots: int) -> None` to `L2VxSecondFwdvar`: changes `self.lots` for the **next** weekly decision
  onward; the held VX target and the ES target are untouched until that decision (BOOK W4: open positions are never
  resized); `STRATEGY()` unchanged. One test: after `set_lots(6)` the next entry is 6 lots and the hedge uses 6; a
  position open at the call keeps its lots until the roll-week exit. (Needed by the book's annual reset, which cannot
  re-instantiate L2 without losing its expanding history.)
* In `L2-MODULE-rulings.md` ruling 3 add the listing facts of §2 (v) (2023-09-11; 9,200) and the pending hook.

## 4. Card corrections (worker char, through Spark; the L2 card `research/2026-11-22-book/cards/hypothesis_L2-vx-second-fwdvar.md`, before the book's prereg; recorded in the card's amendment log as the coordinator's R-corrections)

* **C1** Hedge: "weekly **1-lot** long-VX settle-to-settle P&L in USD" (β̂ is per lot; ES = sign(VX) × max(1,
  round_half_up(β̂ × 4))); A3's arithmetic is then literally true.
* **C2** Signal: "z = (dev − mean) / sd over the valid values at all decision instants **up to and including this
  one** (sample sd, ddof 1), defined once that count is ≥ 250 and sd > 0".
* **C3** Clock: add "the chain date of a decision is the previous session; the first weekly decision that can carry a
  valid z is the first Monday after the feature's 250th valid session (2015-04-06 at the earliest), which the book card's
  W8 already allows". The book card's W8 needs no change.

## 5. INFRA-B-000014 — `ctx.instruments`: a point-in-time instrument listing on the engine Context (serves L2 / BOOK-000001)

Not dispatched; Spark starts the Implementer; the coordinator pre-registers (INFRA-B family, not in N) when the brief is
accepted. Precedent for the shape: INFRA-B-000012 (one engine change, failing test first, dev judge B on the worktree,
frozen B gate, merge, merged-master suite, adopt).

```
Task INFRA-B-000014 (engine; INFRA-B family, logged, not in N). Run run_e17ea14a45fa. Opus worker, fresh worktree of
~/quant/quant-vol-rsi (branch infra-b-ctx-instruments from master >= 660a1a4). No network, no spending, no sudo except
the dev judge wrapper on your worktree, no edit outside src/backtest/, tests/, docs/infra/engine.md, CHANGELOG.md.
One logical change. Commit as INFRA-B-000014. worker_done / ask as usual.

## Serves: docs/decisions/2026-11-22-l2-module-review.md section 2 (v). The registered feature vx_fwdvar_dev_second lists
## the SPX/SPXW option ids from the Store's instrument listing (src/features/runtime._spx_option_ids); a strategy may not
## call the Store (B3, ctx only) and the Context has no listing, so the L2 line module today generates a strike grid
## that misses the vendor's 38 off-grid ids of SPXW 2023-09-11 and cannot cover the lockbox listing.

## The change (src/backtest/strategy_api.py Context + src/backtest/event_driven.py wiring):
- `ctx.instruments(table: str, prefix: str | None = None) -> list[str]`: the sorted ids of `table` (any table the
  Store holds, streamed or not) that start with `prefix` AND have at least one row visible at `ctx.now`
  (`available_ts <= now`), i.e. exactly the ids for which `ctx.as_of(ids, ...)` could return a row now. An id whose rows
  are all available after `now` is absent. No dates, no rows, no fields are returned.
- Point in time by construction: implement with a per-(table, id) FIRST VISIBLE available_ts index built once per run
  from the Store (parquet statistics / one pass over the partition metadata at run start, not per call; state how long it
  takes on options_eod's 634 k ids and cache it per snapshot under the run's scratch), compared with `now` at each call.
  The engine's deep copy / checkpoint must keep it picklable or rebuild it.
- The judge's D13 look-ahead probe and B3 scan are unchanged (nothing new is read by the strategy); the engine docs
  (docs/infra/engine.md "ctx has exactly") gain the method with its PIT rule; CHANGELOG line.

## Tests first (tests/test_engine_ctx_instruments.py, synthetic stores via tests/engine_util):
a. a table with ids A (rows from day 1), B (first row day 5), C (prefix mismatch): at now = day 3 `instruments(t, "X")`
   == [A]; at day 5 after B's available_ts == [A, B]; C never; a table the Store lacks -> ValueError.
b. an id with rows only AFTER the run end is never listed; appending future rows to the store changes nothing before
   their available_ts (the F2-000012 PIT test pattern).
c. equality with the Store: for every event of a short run, `set(ctx.instruments(t, p))` == {ids of Store.as_of(now,
   all ids with prefix p, ...) that returned a row}.
d. Context stays read-only and __slots__; pickling a strategy that cached nothing from the call still works.
e. existing suites: tests/test_engine_lookahead.py and the B-rubric player tests unchanged and green.

## Verification: full player suite in the background (summary line + wall); dev judge `--component B` on the worktree
## (B3, B6, B11, B13 expected unchanged; paste the lines). Delivery: tests commit, change commit, docs commit; no merge.
## The coordinator runs the frozen B gate, merges, runs the merged-master suite, adopts; then the L2 module's A4 lands.
```

## 6. Sequence from here (the module side)

1. A1–A3 now (Implementer, hours); A5 with them (small). COMP-L2 (if ruling (a) is granted) runs on the module with the
   2013–2017 config; the book package (`docs/decisions/2026-11-22-book-package-brief.md`) is built against the module as
   it stands.
2. INFRA-B-000014 in parallel (engine; frozen B gate; merge).
3. A4 after the merge; the book branch rebases onto that master; the book's prereg pins the switched module.
4. The module is never merged alone: it reaches master inside the book's artefact merge after the gate, as F2-000012's
   package did (precedent 5766546).
