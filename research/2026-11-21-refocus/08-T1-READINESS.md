# 08 — T1 readiness: can the VX-vs-forward-variance trial be registered, and as what? (2026-11-22)

Coordinator note (worker paddlefish, Spark task_152030f4d55f), written before any T1 strategy code, from: the T1 spec
(`trials/T1-vx-vs-options-forward-rv.md`), INFRA-A-000020's delivered features and K0 facts (`docs/infra/features.md`
"T1 forward-variance features", branch infra-a-fwdvar @ 90ebc66, dev judge A 14/14; the frozen A gate is pending), the
gate arithmetic (`07-GATE-ARITHMETIC.md`), the H2 record (`rsi/HARNESS_REVISIONS.md` §H2, transitional rule) and the
F3-000015 (T4) rulings (worktree sixgill, card `hypothesis_F3-000015.md` R5, R9). No store data read here; every number
is INFRA-A-000020's, the spec's, or 07's.

## 0. Answer

**T1 should not be registered as a standalone trial now.** Two independent reasons, each sufficient:

1. **Its own pre-committed K0 line fails.** The spec pre-commits "AR(1) of weekly dev ≥ 0.5 (persistence the mechanism
   needs)" on the explore block 2013-05..2017-12 and says "STOP if any of K0–K2 fails; nothing proceeds to a prereg".
   INFRA-A-000020 measured the traded contract's weekly AR(1) at **0.299** on that window (232 pairs). Coverage passes
   (0.983 ≥ 0.90). The third K0 line (the 45-minute ES-move share) is unmeasured (it needs ES bars; strategy-side).
2. **The frozen gate cannot be passed by this object at any plausible Sharpe** (07 §2): on its 9.5 usable years D6 needs
   net SR ≥ 0.97 against a prior of 0.4–0.9, and D3 needs ≥ 2.6 under the ledger-wide V[SR] (≥ 3.1 once the GRID adds
   N). A standalone registration spends 2–3 of N for a certain D3 FAIL and a near-certain D6 FAIL.

What is honest to do instead: (a) put the K0 question to the owner as a ruling (§1), not as a reinterpretation; (b) if
the owner wants the object scored anyway, the brief in §4 registers it correctly (the spec's faults fixed) and the card
says in advance which lines it will fail; (c) the route that can produce a deployable result is T1 as a pre-registered
line of a multi-line book (07 §5.1 route 1) after 07 §7 rulings 1 and 2 — the brief in §4 is written so the same package
serves as that line unchanged.

INFRA-A-000020 itself is not affected by any of this: the features are infrastructure (not scored, no N) and are the
right object (the reconciliation against the VIX close is 0.4 % median / 2.0 % p90 on 40 settlement dates).

## 1. What the K0 facts mean for the spec's pre-committed lines

| spec line (K0, "explore block only", 2013-05..2017-12) | measured (INFRA-A-000020, `Store.as_of` through the runtime) | status |
|---|---|---|
| weeks with a valid dev for the traded contract ≥ 90 % | `_front` (= the spec's traded contract: front with ≥ 7 sessions, else next) 237/241 = **0.983**; 2013-23 0.978 | PASS |
| AR(1) of weekly dev ≥ 0.5 | `_front` **0.299** (232 pairs); 2013-23 0.518; 2018-23 0.522. `_second` 0.545 / 0.610 / 0.637 | **FAIL on the window it was written for** |
| share of dev variance from the last-45-minute ES move < 20 % | not measured (needs ES bars; the strategy's K0) | open |
| `_second` coverage (if the second contract were the traded one) | 200/241 = 0.830; 2013-23 0.843 | would FAIL ≥ 0.90 |

**What kind of line it is.** The spec's heading is "Pre-committed screen lines (explore block only, Implementer,
`Store.as_of`; see ../05 tier T1)" and its last line "STOP if any of K0–K2 fails; nothing proceeds to a prereg". These are
the T1-tier screen lines of the H2 design. The transitional rule (H2 record) says "no T1 screen is run; a candidate goes
from its T0 card ... straight to a T2 prereg". That suspends the *tier* (K1–K3 are not computed); it does not say that a
pre-committed STOP line that has in fact been measured is void. K0 was measured because the coordinator's INFRA-A brief
asked for exactly these facts (coverage, AR(1), tradable start) as "K0 facts, cheap, written to features.md" — i.e. the
measurement was itself pre-committed and is on record before any strategy number exists. The protocol's reading
(docs/07 §3.2–3.3: a card's pre-committed lines bind the card; a line written before the number is the only overfitting
protection a trial has) is therefore: **the object as specified has failed its own entry test and must not proceed to a
prereg unless a human rules otherwise.** Moving the window to 2013-23 (where AR(1) is 0.518) or switching to the second
contract (0.545, but coverage 0.83) after seeing the numbers is the post-hoc reinterpretation the line exists to prevent;
either is a new T0 card with its own pre-commitment, not T1.

**Which window the line is meant on.** The explore block 2013-05..2017-12 (the heading and the coverage line both say
so). Under the transitional rule the explore block is not otherwise used, but the K0 line names it explicitly.

**What the 0.299 means for the mechanism.** A weekly AR(1) of 0.3 means the deviation's half-life is about half a week:
a weekly-rebalanced z-band rule (enter at |z| ≥ 1, exit at |z| < 0.25) will enter and exit on consecutive decisions far
more often than the spec assumed ("≈ 20–30 trades/yr"), paying the VX round trip (K2 asked for gross ≥ 3× the round
trip) on a signal that has largely reverted by the next decision. The mechanism the spec describes (persistent ETP/hedger
demand) shows up in the level (mean dev −0.42 VIX points on 2013-17, −0.76 on 2013-23, sd 0.7–0.9) more than in the
persistence. The second contract is more persistent (0.545) and has the larger mean deviation (−1.41), which is the
mechanism's own prediction (Jensen's gap grows with horizon) — but it is a different object.

**The ruling only the owner can make (added to 07 §7 as ruling 7):** "T1's pre-committed K0 line (AR(1) ≥ 0.5 on
2013-05..2017-12) has failed at 0.299 for the traded contract: (A) STOP as the spec says — T1 is not registered; a
successor is a new T0 card (second contract, or a monthly rule) with its own pre-committed lines written before any
further number; or (B) rule the T1-tier screen lines suspended with the tier and let the object register at T2 with the
failure stated in its card." Recommendation: **A**, and the successor card is worth writing only as a line of a book
(§0 c). (B) is the owner's prerogative but it is the first time a pre-committed STOP would be overridden after the
number was seen; if taken, the card must say so in its first paragraph.

## 2. Candidate: front, second, or both?

The feature pair is one definition on two contracts. The traded contract of the spec ("the second month if the front has
< 7 sessions, else the front") **is** `vx_fwdvar_dev_front` by construction (the designation rule is in the feature, not
in the strategy). So the candidate reads `_front` and trades the contract the feature designated on D (the contract id is
recoverable from the designation rule `fwdvar.designate(D)`, no data). `_second` as a GRID member would be a second
object (different contract, coverage 0.83, larger mean deviation, higher persistence), not a configuration of the same
rule; it belongs in the GRID only if the card declares it as the alternative the Implementer genuinely considered and
states its expected Sharpe lead or lag (07 §4: a tie has no D4 power; a 2-member grid needs a ≥ 0.35 lead at ρ 0.8).
Under ruling A of §1 the question is moot for T1; for a successor card the honest design is **candidate = second**
(the contract that passes the persistence line) with the front as the alternative, coverage 0.83 stated as its weakness.

## 3. Usable window and the D7 arithmetic, redone

* Signal: `_front` valid from 2013-05-20 (Cboe settle starts; chains from 2010 but no VX settle before); the 250th valid
  session (the strategy's expanding z needs ≥ 250) is **2014-06-17**; `_second` 2015-03-30.
* Hedge: β̂ needs 52 weekly VX settle-to-settle pairs from 2013-05-20 → first hedge the week of **2014-05-19** (the same
  date F3-000015's smoke found).
* First decision: the first ISO-week session on or after 2014-06-17 with both ⇒ **2014-06-23**.
* End: `options_eod` ends **2023-12-29**; after that the feature is NaN and the book is flat. The scored window should end
  there (padding 18 flat months onto 9.5 y multiplies the Sharpe by √(9.5/11) ≈ 0.93 and adds nothing); with the 149 USD
  2024-25 chains (approved, not bought) the window extends to 2025-06-30 and D8 becomes runnable (the lockbox needs the
  2025-07.. chain, which the purchase must include).
* **Usable: 2014-06-23..2023-12-29 = 9.52 years, T ≈ 2,400 sessions.**

D7 (judge code, `min_backtest_length_years`, `max_trials_for_length`): on 9.52 y, N_max = 9 at SR 0.5, 18 at 0.6, 37 at
0.7, 86 at 0.8. With N_raw 5 today and a 2-member GRID (N 7) or 3 (N 8), D7 passes for any SR ≥ 0.5 (MinBTL(8, 0.5) =
8.5 y < 9.5). MinTRL at SR* 0: 2,730 days at SR 0.5 (> T ≈ 2,400: **D7 would FAIL at SR 0.5** on this window; passes at
SR ≥ 0.54 where MinTRL ≈ 2,380), 1,394 at 0.7. So D7 binds at the bottom of the prior but not above ≈ 0.55.
D6: t ≥ 3 ⇔ SR ≥ 3/√9.52 = **0.97**. D3: 2.64 now, 3.1 with GRID 3 (07 §2, "9.6 y" rows).

The spec's "10.6–12.1 years, N_max 11–14 at SR 0.5" counted from 2013-05 without the z warm-up and hedge warm-up; the
corrected figure is 9.5 y, N_max 9.

## 4. Implementer brief (full; dispatch only on the owner's ruling of §1 and, for a standalone score, with eyes open on §0.2)

The brief registers the spec's object with its faults fixed. Fault list, each with the fix in the brief: (1) look-ahead in
"computed at the D 20:00:01 ET availability of the D chain" → the feature's same-date latest-visible pairing (both rows are
Friday's at the Monday 09:31 decision); (2) family → `F3_carry_vx` with payload `subfamily: F5_relative_value` (transitional
rule); (3) the flatten rule around ES quarterly expiries is dropped: INFRA-B-000012 is on master (a616aeb), a held ES.c.0
roll closes at the last tradable print; (4) hedge sizing that rounds to zero (F3-000015 R5: at 1 lot the hedge is 0 ES
whenever β̂ < 0.5, and the record's β̂ is 0.41) → 2 VX lots and a floor of 1 ES while in position; (5) the spec's hedge
formula mixes a USD-P&L slope with a notional ratio → the USD-slope form of F3-000015 R5 only; (6) `attribution: delta_one`
fails the D12 contract for books with a vol leg (F3-000015 R9) → the `{module, function}` attribution of F3-000015;
(7) GRID chosen with 07 §4 in mind: 2 members with a declared expected lead, not 3 near-ties; (8) the cited Sharpe ≈ 0.5
(Van Tassel 2019 draft) belongs to the forward-hedged trade, not to this object — cited as context only; F3-000002's β̂ 0.41
belongs to a daily short-VX book — a prior for the hedge, not a number of this object; (9) window 2014-06-23..2023-12-29.

```
Task F3-TRIAL-016 (strategy trial T1; trial id F3-000016 — next free F3 id at dispatch, family F3_carry_vx with payload
subfamily F5_relative_value; SCORED, counts in N; budget 2 = CANDIDATE + G1; transitional H2 rule: no T1 screen, full-window
T2, every GRID member in N). Run run_e17ea14a45fa. You are an Opus worker in a fresh worktree of ~/quant/quant-vol-rsi
(branch f3-vx-fwdvar-rv from master <the INFRA-A-000020 merge commit> or later). Report with `orca-ide orchestration
worker_done`; `ask` only for a blocker. No spending, no network, no sudo. Commit with `git -c user.name=F3-000016 -c
user.email=noreply@anthropic.com`. One heavy job at a time (`pgrep -f '[b]in/pytest|[e]val/run.py|[e]val.rsi' | grep -v $$`
empty, `free -g` >= 20 GB). The user may be away: decide and record.

Read first: research/2026-11-21-refocus/trials/T1-vx-vs-options-forward-rv.md (the spec), 08-T1-READINESS.md (this note:
the K0 verdict, the window, the nine fixes) and 07-GATE-ARITHMETIC.md §2, §4 (what the gate needs; write the expected
D lines from it), docs/infra/features.md "T1 forward-variance features (INFRA-A-000020)" (the signal: definition, rulings
1-8, K0 facts, cost), features/registry.yaml (vx_fwdvar_dev_front), src/features/fwdvar.py (designate(), the contract the
feature prices), docs/knowledge/F3/killed/F3-000001.md, F3-000002.md, F3-000003.md, F3-000004.md (clauses to clear),
docs/knowledge/F3/hypothesis_F3-000015.md (worktree sixgill, unregistered; reuse its R1 decision clock, R2 VX fill
convention, R5 β̂ definition, R8 in-flight orders, R9 attribution, R10 lots, R11 contract list verbatim where this brief says
"as F3-000015"), rsi/HARNESS_REVISIONS.md §H2, ~/quant/harness-eval/docs/rubric_d_player_interface.md §1-§5 and
rubrics/rubric_d_strategy.yaml (read-only), src/strategies/rsi_monet_v006/ and toy_fixed (the contract), docs/infra/engine.md
(multi-table books, daily-row fills, Expiry at the VRO settle, Rolls — INFRA-B-000012 rule 1), configs/costs.yaml.

Question the trial answers: does a weekly VX futures position against the SPX-option-implied forward variance (the
registered feature vx_fwdvar_dev_front, z-scored), ES beta-hedged, earn a net return on 2014-06-23..2023-12-29 at
costs-1.4.0, and which Rubric D lines does it fail? 08 §0 says D3 (needs SR 2.6+) and D6 (needs 0.97) will fail at any
plausible Sharpe and that the spec's own K0 persistence line failed (AR(1) 0.299); the card states both in its first
paragraph. The wanted result is the scored line and its diagnostics, for use as a component (07 §6, §5.1 route 1).

Design (spec rules with the nine fixes of 08 §4; record every further ruling in the card before any number):
- Signal: ctx feature `vx_fwdvar_dev_front` read at the decision instant (registered feature through ctx; B3 forbids any
  other route). z = (dev − expanding mean) / expanding sd over all valid past values, >= 250 valid sessions else no signal
  (spec §Signal 4); the expanding window starts 2013-05-20 (first valid value) and is point in time by construction.
- Decision clock (as F3-000015 R1): the first ES RTH bar at or after 09:31 ET of the ISO week's first NYSE session; at that
  instant the latest visible chain and VX row are both Friday's (the feature's same-date rule), so no look-ahead and no
  "20:00:01 ET" computation. One decision per week; only the weekly decision moves the VX target (R13).
- Contract: the one the feature designated on its D (fwdvar.designate(D)[0]: front monthly with >= 7 NYSE sessions in
  (D, T_n], else the next); every VX.F.<expiry> of 2013-05..2024-01 listed in the config (generate from
  futures_calendar.vx_expiry; say how many; as F3-000015 R11).
- Position: SHORT 2 VX lots if z >= +1.0; LONG 2 VX lots if z <= −1.0; a valid z inside the band leaves the position
  unchanged (entries only at the band edges); a NaN feature (no same-date chain / VX row, missing vendor day, < 250 valid
  sessions) = no decision this week, position held (never "flat on NaN"). Exit to flat when |z| < 0.25, or at
  the decision when the held contract has < 7 sessions to expiry (the feature then designates the next contract: the
  position is re-opened in it only if |z| >= 1.0 at that decision — no automatic roll, never held into the VRO).
  Fixed 2 lots (F3-000001 iii; 2 lots so the hedge below never rounds to 0), no vol targeting; equity (initial_cash)
  250,000 USD for the D9 rescale.
- VX fills (as F3-000015 R2): at the next Cboe row's open after the decision (D+1 row), never at a settle; null settle ->
  mark at close (R4); orders = target − effective, VX in flight until a later-dated row is visible (R8).
- Hedge (fix 4, 5): β̂ = −(expanding OLS slope of the weekly 2-lot long-VX settle-to-settle P&L in USD on the weekly
  1-contract ES RTH close-to-close P&L in USD), >= 52 weekly pairs from 2013-05-20 (first hedge 2014-05-19), the VX leg =
  the contract designated that week (as F3-000015 R5 verbatim, with lots = 2). ES target while SHORT VX = −max(1,
  round_half_up(β̂ × 2)) if β̂ > 0, while LONG VX = +max(1, round_half_up(β̂ × 2)), 0 while flat (β̂ <= 0 -> 0, never a
  same-sign "hedge"); re-hedged at the weekly decision only; Order.tag "hedge" (D9 reads hedge fills by tag). No flatten
  rule (fix 3): ES.c.0 may be held through quarterly expiries; the engine closes the outgoing leg at its last tradable print
  (INFRA-B-000012); report n_roll_held.
- GRID (fix 7): CANDIDATE as above; G1 = entry |z| >= 1.5, exit |z| < 0.5 (the spec's G1). n_configs 2. The card states
  the expected lead before any number: G1 trades roughly half as often on a signal whose weekly AR(1) is 0.3, so G1 is
  expected to have the LOWER cost drag and the HIGHER net Sharpe — i.e. the Implementer should declare whether the
  candidate is expected to lead or lag G1 and by how much; if the honest expectation is a tie (|lead| < 0.3), say so and
  that D4 then has no power (07 §4). The spec's G2 (short-only) is dropped: it is expected to tie the candidate (the long
  leg trades a handful of weeks) and would only add N.
- Rubric D contract: exposure "relative_value" (use the interface's enum; if it has none, "directional" with the card
  saying the book is long/short VX against an ES hedge), tail_hedge {instrument: "ES.c.0", tag: "hedge", rule: "beta
  hedge, weekly"}, intended_size_mult 1.0, fits_in_sample false; attribution (fix 6): {module, function} as F3-000015 R9
  (implied_paid / realized_harvested / hedge_cost / spread_fees; realised = −Σ pos(prev settle)·1000·ΔVIX read after the
  run with `# judge:allow`, identity exact); config start 2013-05-20 (data), end 2023-12-29 (fix 9: the feature is NaN after
  the last chain; say in the card that the 149 USD 2024-25 chains would extend it and make D8 runnable), instruments: every
  VX.F.<expiry> {table: futures_daily, bar_seconds: 86400}, ES.c.0 bars_1m, history_days 14, phases rth; costs-1.4.0;
  snapshot_id = the FULL 0cd7bc2c… manifest id (or the current master snapshot if INFRA-A-000020's adoption changed it —
  it does not: no ETL change).
- Card docs/knowledge/F3/hypothesis_F3-000016.md (docs/07 §3.2 fields): first paragraph = the 08 §0 verdict (K0 AR(1)
  0.299 failed; D3/D6 unpassable; registered on the owner's ruling <quote it>); the kill-clause clearance paragraph of the
  spec plus F3-000002's reopen clause under ruling 4 (D9 reported, V1-V8 lines listed with the D items they map to) and
  F3-000003 (a) (n/a: the signal is an options-implied forward, not a VIX regression — say why); the expected D movements
  from 07: D2 open (prior 0.4-0.9; K2 asked gross >= 3× the VX round trip — report the realised ratio), D3 FAIL (hurdle
  2.6+), D4 per the declared lead, D6 FAIL unless SR >= 0.97, D7 FAIL below SR ≈ 0.54 (MinTRL 2,730 d at 0.5 > T ≈ 2,400),
  D9 the question (hedged; print the 2015-08-24, 2018-02-05, 2020-02-24..03-23 positions — the spec's K3), D10 20-30
  trades/yr non-binding, positive years 2014-16 at risk (dev small), D12 identity by construction, D13 not triggered;
  the transitional-rule note; subfamily F5_relative_value; `pre_prereg_smokes` (orders/fills only, no PnL) and
  `deviations_from_spec` (the nine fixes + your rulings) in the PREREG.json payload (keys as F2-000012's seq 230 payload:
  hypothesis, single_change, mechanism, counterparty, rules, cost_version "costs-1.4.0", thresholds "D v2.2", trial_budget 2,
  n_configs 2, grid, expected_gates, snapshot_id, orca_run, exposure, tail_hedge, fits_in_sample, attribution, card,
  data_window, subfamily, rulings, transitional_rule). Unit tests as F2-000012's (contract, z arithmetic on synthetic
  values, hedge sizing incl. the floor and β̂ <= 0, the < 7-session exit, PIT of the z: appending future feature values
  changes nothing). Commit card + PREREG.json + package + config + CANDIDATE.yaml BEFORE any PnL (two commits: code + card,
  then the payload pinning code_sha; REDTEAM P3); `ask` once: "PREREG.json committed at <sha>, please register".
- After the prereg seq: worktree prep (uv sync --extra ml; cp -rs the main checkout's data/canonical and data/quarantine as
  symlinked file trees; touch the manifest); dev judge D on an idle box:
  `cd ~/quant/harness-eval-dev && uv run --frozen --no-sync python -m eval.run --component D --workspace <worktree> --allow-unverified --parallel 1 --json /tmp/harness-gates/f3-000016_D_dev.json`
  (background, log beside it; VX daily + ES 1-min 10.6 y ≈ 2-3 h; the feature is evaluated weekly through ctx — if a run
  exceeds 4 h, report the per-decision feature time before anything else). Player suite in the background.
- Report honestly: gross/net SR at 1×, 0× and 2× (unscored), cost anatomy (VX half spread + fees, ES hedge, spread of the
  D+1 open fills), trades/yr and mean hold, the K2 ratio, the K3 positions, n_roll_held, the 45-minute asynchrony line of
  the spec (share of weekly dev variance explained by the 15:15-16:00 ET ES move; needs ES bars — the one K0 line
  INFRA-A could not compute; report it, it does not gate), yearly table, D9 at the 10 % rescale and the raw drawdown
  (ruling 7), every dev-D line with status / elapsed / peak RSS; a RESULT file as F2-000012's; the card unchanged after
  registration.

Hard rules: no edits outside src/strategies/f3_vx_fwdvar_rv/, configs/backtest_f3_vx_fwdvar_rv.yaml, CANDIDATE.yaml,
docs/knowledge/F3/, PREREG.json, scripts/f3_000016_*.py, tests/test_f3_vx_fwdvar_rv.py; no edits to src/features/ or
features/registry.yaml (the feature is adopted infrastructure; a defect goes to the coordinator as a blocker); ctx only,
no Store import in the strategy; every constant sourced (spec, features.md, F3-000015 rulings); no number from memory;
no T1 screen, no explore/decide block; no PnL before the prereg seq. worker_done: commits, card and PREREG.json paths,
the contract count, dev-D lines, the economics table, deviations, the K2/K3/asynchrony lines.
```

## 5. What INFRA-A-000020's open points mean (for the record)

* Front AR(1) 0.299 on 2013-17 — §1: it is the spec's STOP line; owner ruling 7.
* `_second` coverage 0.83 — the listing horizon of the vendor chain (few deferred SPXW weeklies 2013-14 and 2020-22); a
  successor card that trades the second contract must carry it as a declared weakness (D10 positive-years risk where the
  signal is absent for weeks at a time).
* Vendor chain days missing (e.g. 2019-06-07) → NaN that week: the strategy must treat NaN as "no decision, hold" (not
  "flat"), else every missing chain day forces a round trip; the brief's "else flat" applies to a *valid* z inside the
  band, not to NaN — make this explicit in the Implementer's rulings (added to the brief by reference here).
