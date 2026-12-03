# L2 line module before its screen and before the freeze — protocol decision and Implementer brief (2026-11-22)

Coordinator (worker paddlefish, Spark task_152030f4d55f). Owner: "继续" (continue the two-line book). Pending with the
owner: the rsi-v4-h2.1 freeze and ruling (a) (component screens before registration). This note decides whether the L2
line's code may be built now, and if so briefs it. Card: `research/2026-11-22-book/cards/hypothesis_L2-vx-second-fwdvar.md`
(master, amended A1–A4); design: `research/2026-11-22-book/BOOK-DESIGN.md`; review: `docs/decisions/2026-11-22-book-design-review.md`.

## 1. Is building the L2 module now permitted? Yes, under these constraints

| rule | what it forbids | this task |
|---|---|---|
| H2.1 "no new strategy prereg until the freeze" | a prereg | none: no PREREG.json, no ledger append, no `ask` to register |
| D1 / REDTEAM P3 (prereg before any PnL) | any PnL, return or Sharpe of the object before its prereg | none computed: synthetic-fixture tests and order-and-fill-only smokes, as the F2-000012 package did before seq 230 (`pre_prereg_smokes` disclosed in its card) |
| H2 transitional rule ("no T1 screen is run") | computing the pre-committed K-lines on store data | no K-line, no statistic on store data; the COMP-L2 screen stays held for ruling (a) |
| H2 rule 5 (zones) | reading past the explore block in a screen | smokes capped at `Store.as_of` T ≤ 2017-12-31 23:59:59 UTC; the rule-5(b) transcript scan runs on the session |
| B3 (as-of only; features through ctx) | strategy code reading the store or files directly | the signal is the adopted registry feature `vx_fwdvar_dev_second` read through `ctx`; VX rows and ES bars through the engine's event stream |
| CLAUDE.md rule 2 / 6 | unregistered runs counting; PnL as a result | nothing counts, nothing is reported as a result |
| owner rule (no code unless it serves a line in play) | speculative code | L2 is the line the owner said to continue; the module is needed by both the screen (K2 is defined on the rule's own fills) and the book package, whichever way (a) is ruled |
| no merge to master before registration (precedent: F2-000012 lived in its worktree until seq 230; RSI-R-000001 likewise) | — | one branch, no merge; the book's prereg will pin the code_sha of the tree that contains this module |

Decision: **permitted**. What stays out: the book's weights W1–W8 and sizing layer, the GRID, the PREREG payload, the
attribution of the book (the line ships its own `attribute()` only), and any number from store data.

## 2. Brief — L2-MODULE (not dispatched; Spark starts the Implementer)

```
Task L2-MODULE (code only; serves BOOK-000001 line L2 = the VX second contract vs the SPX-option-implied forward variance;
no trial id, no prereg, no N, no PnL). Run run_e17ea14a45fa. You are an Opus worker in a fresh worktree of
~/quant/quant-vol-rsi (branch l2-vx-second-fwdvar from master 10731dd or later: INFRA-A-000020 and INFRA-B-000012 are
on it). Report with `orca-ide orchestration worker_done`; `ask` only for a blocker. No spending, no network, no sudo, no
judge command. Commit with `git -c user.name=L2-MODULE -c user.email=noreply@anthropic.com`. One heavy job at a time
(`pgrep -f '[b]in/pytest|[p]ython -m pytest|[e]val.run|[e]val.sh' | grep -v $$` empty — note the `python -m pytest`
form — and `free -g` >= 20 GB) before the suite. The user may be away: decide and record.

## HARD RULE OF THIS TASK (REDTEAM P3; D1; H2.1): you must not compute, print, log, plot or commit ANY PnL, return,
Sharpe, drawdown, hit rate, mean move, regression or K-line statistic of this rule on store data — not in a smoke, not
in a test, not in a scratch script, not "just to see". Smokes print ORDERS and FILLS only (timestamps, instrument, side,
qty, price, tag). Every `Store.as_of`/engine run on store data uses T <= 2017-12-31 23:59:59 UTC (config end
2017-12-31). The coordinator runs the rule-5(b) transcript scan on your session; a PnL number in a tool call is a
protocol breach that voids the module. Synthetic fixtures (tests) may of course assert P&L arithmetic.

Read first: the card (every constant below is the card's; record every further ruling in the card's "Rulings" table
in a NEW file docs/knowledge/F3/L2-MODULE-rulings.md — the card itself stays unedited until the book's prereg),
BOOK-DESIGN §1.2 / §3 W6 (tags, netting), the review §1 A1–A4 and §4.3, docs/infra/features.md "T1 forward-variance
features" (the feature, its NaN rules, availability), src/features/fwdvar.py (designate(), expiry_windows: the
contract the feature priced), docs/infra/engine.md (Strategy API: on_bar(ctx), ctx.submit(Order(..., tag)), ctx
features, multi-table books `{name: VX.F.<expiry>, table: futures_daily, bar_seconds: 86400}`, daily-row fills at the
next row's open, Expiry at the VRO settle, Rolls rule 1 after INFRA-B-000012), src/strategies/f2_prefomc_vix_gate/
(the on-master contract example: CANDIDATE / GRID / STRATEGY(params, size_mult, train), scaled qty, Calendar), the
F3-000015 package in worktree sixgill src/strategies/f3_carry_capped/{strategy,attribution}.py (R1 decision clock, R2
fills, R4 null settle, R5 beta, R8 in-flight orders, R9 attribution, R10 lots, R11 contract list: reuse the code
patterns verbatim where this brief says "as F3-000015"; that worktree is read-only for you), configs/backtest_f3_000015.yaml
(sixgill) for the VX.F list form, src/data/futures_calendar.py / src/etl/sessions.py (vx_expiry, trading_days),
configs/costs.yaml (costs-1.4.0), ~/quant/harness-eval/docs/rubric_d_player_interface.md §1–§4 (read-only).

## The object (card "exact_change", verbatim; no constant is yours to choose)
- Signal: ctx feature `vx_fwdvar_dev_second` at the decision instant; z = (dev − expanding mean)/expanding sd over all
  valid past values, defined only once >= 250 valid sessions exist (first possible z 2015-03-30); the expanding
  moments are updated from the feature's own visible history (every value the feature returned at past decision
  instants or at the daily evaluation you choose — state which; it must be point in time: no value later than the
  decision instant enters).
- Clock: decision = the first ES.c.0 RTH 1-minute event at or after 09:31 ET of the first NYSE session of each ISO
  week (as F3-000015 R1). Roll-week decision = the weekly decision of the first ISO week whose Monday is after a VX
  monthly final settlement (sessions.vx_expiry).
- Contract: the feature's *second* designation on its chain date D (`fwdvar.designate(D)[1]`); every VX.F.<expiry>
  with a Cboe row in the config window listed in the config (generated by script; say how many).
- Position rule: flat + valid z: SHORT 4 lots if z >= +1.0, LONG 4 lots if z <= −1.0, else stay flat; in position:
  hold until the roll-week decision whatever z does (no z-band exit, no stop); at the roll-week decision close the
  held contract and, at that same decision, re-enter the newly designated second contract iff |z| >= 1.0. NaN z = no
  entry decision, position held; the roll-week exit executes on NaN too. Never held into a VRO. Only the weekly
  decision moves the VX target.
- Fills: VX orders fill at the next Cboe row's open after the decision (Tuesday), never at a settle; null settle →
  mark at close (R4); orders = target − effective with in-flight tracking (R8); VX cost bucket rth_open.
- Hedge (A3; F3-000015 R5 with the contract swapped and lots 4): β̂ = −(expanding OLS slope of the weekly 4-lot
  long-VX settle-to-settle P&L in USD of the contract designated second that week on the weekly 1-contract ES RTH
  close-to-close P&L in USD), >= 52 weekly pairs from 2013-05-20; ES target while SHORT VX = −max(1, round_half_up(β̂·4))
  if β̂ > 0, while LONG VX = +max(1, round_half_up(β̂·4)), 0 while flat, β̂ <= 0 → 0 (never a same-sign hedge);
  re-hedged at the weekly decision only; `Order.tag "L2.hedge"`; VX orders `Order.tag "L2"`. No flatten rule
  (INFRA-B-000012). The β̂ regression inputs are the engine's own visible rows (settles and ES closes already seen);
  it is a point-in-time calculation inside the strategy — no store read, no file.
- Size: fixed 4 lots; size_mult scales lots (D11) as F3-000015 R10 (round_half_up, min 1) — the hedge formula then uses
  the scaled lots; no vol targeting; equity (initial_cash) 1,000,000 in the line's own config (the book sets its own).
- Window: config start 2013-05-20, end 2025-06-30 for the line's own config (the feature is NaN → flat after
  2023-12-29 without the 149 USD chains); the smokes use a separate config ending 2017-12-31.
- Attribution (D12; F3-000015 R9, VX legs make `delta_one` fail §4): `src/strategies/l2_vx_second_fwdvar/attribution.py`
  `attribute(result_dir) -> dict` with implied_paid / realized_harvested / hedge_cost / spread_fees, identity exact by
  construction; realised = −Σ pos(prev settle)·1000·ΔVIX over held days read after the run with `# judge:allow` (as
  R9); hedge_cost = −gross of the `L2.hedge` fills; spread_fees = Σ fill costs. The function is per line, so the book's
  attribution can sum it.

## Package shape (usable unchanged as a line of the book and by COMP-L2)
src/strategies/l2_vx_second_fwdvar/{__init__.py, strategy.py, attribution.py}:
- `CANDIDATE = {"entry_z": 1.0, "lots": 4}`; `GRID = [CANDIDATE]` (one member here; the book's GRID is the book's);
  `STRATEGY(params=None, *, size_mult=1.0, train=None)` → a picklable object with `on_bar(ctx)` (the contract);
  the same object exposes a pure, engine-free core the book and the screen can call:
  `plan(decision_ts, z, designated_second, held_contract, beta_hat, lots) -> {vx_target_by_contract, es_target}` and
  `zscore(history, value)`, `beta_hat(pairs)`, `is_roll_week(monday, vx_expiries)`, `decision_instants(sessions)` —
  all deterministic functions of their arguments, no ctx, no Store (the screen's K2 reproduces the rule's fills from
  them; the book composes lines through them).
- `configs/backtest_l2_vx_second_fwdvar.yaml` (ES.c.0 bars_1m + every VX.F of 2013-05..2025-06 as futures_daily rows,
  history_days 14, phases rth, costs-1.4.0, initial_cash 1,000,000, risk.max_abs_position ES 8 / VX 8 at size_mult 1 —
  state the numbers) and `configs/backtest_l2_smoke_2015_2017.yaml` (the same instruments, start 2015-03-30, end
  2017-12-31) — the smoke config is the only one you run on store data.
- NO CANDIDATE.yaml at the root (the line is never registered standalone); no PREREG.json; no card edits.

## Deliver, in this order (tests first; commit 1 = the failing tests)
1. tests/test_l2_vx_second_fwdvar.py on synthetic fixtures (tests/engine_util.bars and a synthetic futures_daily frame
   with 3–4 VX contracts over two monthly expiries; a synthetic feature series injected through the ctx feature hook
   the F2-000012 tests use — if none exists, a small adapter in the test, not in src/):
   a. contract: CANDIDATE/GRID/STRATEGY signature, picklable, deterministic (two runs, same digest).
   b. designation and roll: the held contract is closed at the first roll-week decision after the VRO and only then; a
      re-entry happens iff |z| >= 1 at that decision; never a VX position across a VRO; the hedge is re-targeted at the
      same decision; `n_roll_held` 0 for VX (dated contracts, no .c.0) and the ES.c.0 hedge held through a synthetic
      quarterly expiry with a closed-phase last print closes at the last tradable print (INFRA-B-000012 behaviour,
      scenario from tests/test_engine_roll_phase.py).
   c. hedge sizing across the plausible beta range: for β̂ in {−0.2, 0, 0.05, 0.125, 0.2, 0.3, 0.375, 0.41, 0.6} at
      lots 4 the ES target is {0, 0, 1 (floor), 1, 1, 1, 2, 2, 2} while SHORT, the opposite sign while LONG, 0 while
      flat; at size_mult 0.25 (1 lot) the floor gives 1 ES for every β̂ > 0 (assert and document); at size_mult 2
      (8 lots) 0.41 → 3.
   d. z warm-up: no entry before 250 valid values; NaN feature = hold; a valid z inside the band leaves the position.
   e. visibility: appending feature values, VX rows and ES bars dated AFTER the decision instant changes nothing in the
      orders up to that instant (the F2-000012 PIT test pattern); the β̂ at a decision uses only settles and ES closes
      with event_time < the decision instant.
   f. fills and marks: a Monday decision's VX order fills at Tuesday's open row (never a settle); a null settle marks at
      close; in-flight orders are not re-sent (R8).
   g. attribution identity on a synthetic run: implied_paid + realized_harvested + hedge_cost + spread_fees == engine net
      to 1e-6 (the D12 §4 contract), hedge fills identified by tag.
   h. size_mult: lots scale with round_half_up, min 1; the hedge uses the scaled lots.
2. The package + the two configs (commit 2).
3. Order-only smokes on store data (the ONLY store runs; `Store.as_of` cap by the smoke config's end 2017-12-31):
   `backtest_l2_smoke_2015_2017.yaml` at CANDIDATE: print the first 20 and last 20 orders and fills (ts, instrument,
   side, qty, price, tag), the count of orders/fills per instrument, the first decision with a valid z, the number of
   roll-week exits, the contract list; and the same for size_mult 0.25. NOTHING ELSE: no pnl_daily read, no
   positions-value read, no summary.json pnl field printed (redirect the run dir to scratch and `ls` it only). Commit
   the smoke output (orders/fills tables) under docs/knowledge/F3/L2-MODULE-smokes.md; the card's future
   `pre_prereg_smokes` field will cite it.
4. Full player suite in the background (summary line + wall).
5. One branch l2-vx-second-fwdvar, no merge, no rebase unless master moved (then with the identity above).

Hard rules: no edits to eval/, rubrics/, TRIAL_LEDGER.jsonl, holdout/, lockbox/, STATE.md, TASKS.md, rsi/, src/etl/,
src/backtest/, src/oms/, src/data/, src/features/, features/registry.yaml, data/, research/, docs/knowledge/F2/, the
card; ctx only, no Store import in the strategy; every constant sourced to the card; no number from memory; no
K-line, no PnL (above); no read of any store date after 2017-12-31 in any tool call.
worker_done (three sentences + facts): commits (tests-first, package, smokes), the test list with the hedge table (1c)
reproduced, the smoke order/fill counts and the first valid-z decision date, the contract count, the suite line + wall,
every ruling you had to make (the z history source, the β̂ pair construction at a roll week, the config risk caps).
```

## 3. COMP-L2 brief, updated to use the module (held: runs only on the owner's ruling (a); INFRA-A-000020 is adopted)

Replaces §4.3 of the review for the parts below; everything else there stands.

```
Task COMP-L2 (unscored component screen of BOOK-000001 line L2; no trial id; ledger note by the coordinator; counts in N
through the book's prereg n_configs per ruling (a)). Branch comp-l2-screen from the L2-MODULE branch head (or master if
it has been merged with the book). Rules: `Store.as_of` ONLY with T <= 2017-12-31 23:59:59 UTC in every call; no read
of any later date; no label, no zone file, nothing under ~/quant/ext or ~/quant/rsi-archive; the coordinator's scan runs
on the session; K-lines (the card's §K as amended A1–A4) committed in the script header BEFORE the first store read;
one commit before any number, one after; STOP binding (a failure-library entry docs/knowledge/F3/killed/<L2 id>.md).
Use the module: K2 reproduces the rule's own fills with `src.strategies.l2_vx_second_fwdvar.strategy` core functions
(decision_instants, zscore, is_roll_week, plan) and the Cboe rows' opens, 4 lots, 2015-03-30..2017-12-31; K0-c, K1,
K1-b, K3 as the card; reported: β̂ at 2017-12-31 (the module's beta_hat on the same pairs), valid-z share, in-market
share, roll-week exits, the per-week CSV. Output docs/knowledge/F3/scripts/comp_l2_out.md + the script. No engine
PnL, no Sharpe, no decision-block date.
```

## 4. Order after the two owner actions

* **Ruling (a) granted:** L2-MODULE (now) → COMP-L2 screen (explore block; STOP binding) → BOOK package (`src/strategies/
  book_v1/` composing L1 verbatim + the L2 module through W1–W8; card + PREREG in two commits; order-only smokes) →
  the owner's freeze (rsi-v4-h2.1) → prereg (the coordinator; N 5 → 7, + the screened line at full weight → 8) → frozen D.
* **Ruling (a) refused:** L2-MODULE (now) → BOOK package → the freeze → prereg (N 5 → 7) → frozen D, with no screen; the
  card's §K lines are then reported from the scored run only.
* In both: nothing registers before the freeze; the module is never merged on its own — it reaches master inside the
  book's artefact merge after the gate, as F2-000012's package did.
