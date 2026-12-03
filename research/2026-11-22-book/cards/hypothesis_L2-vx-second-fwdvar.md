# Hypothesis card L2 — VX second-month contract against the SPX-option-implied forward variance, monthly roll, ES β-hedged (T1 successor; T0 card, line 2 of BOOK-000001)

**Status: T0 research card (worker char, 2026-11-22; revised 2026-11-22 under the coordinator's review
`docs/decisions/2026-11-22-book-design-review.md` A1–A4). Not registered. No store read, no number computed.** Written as a
line of the book `hypothesis_BOOK-000001.md`; it has no GRID of its own and is never scored standalone (08 §0: on its own
9.5-year window D6 needs 0.97 and D7 binds below SR 0.54). Family at registration: `F3_carry_vx` with payload
`subfamily: F5_relative_value` (transitional rule) until the H2.1 `families` line exists. Successor of the stopped T1
(`trials/T1-vx-vs-options-forward-rv.md`; 08-T1-READINESS §1: the front contract's pre-committed K0 persistence line
failed at AR(1) 0.299 vs ≥ 0.5 on 2013-05..2017-12; owner ruling 7 recommendation A: STOP, successor = a new T0 card
with its own lines written before any further number). The nine T1 spec faults of 08 §4 are fixed below by reference.

## First paragraph the protocol requires: what is known and what is not

**Known (INFRA-A-000020 K0 facts, `docs/infra/features.md`; restated here as the reason this object is chosen, NOT as
evidence of return):** weekly AR(1) of the deviation — front 0.299 / 0.518 / 0.522 on 2013-05..2017-12 / 2013-05..2023-12 /
2018-01..2023-12; second 0.545 / 0.610 / 0.637 on the same windows. Weekly coverage — front 0.983 / 0.978; second
0.830 / 0.843 (the vendor chain's listing horizon: few deferred SPXW weeklies in 2013-14 and 2020-22). Level — front mean
−0.42 (2013-17) and −0.76 (2013-23) VIX points, sd 0.70 / 0.91; second −1.41, sd 1.03. Tradable start (250 valid
sessions) — front 2014-06-17, second 2015-03-30. Reconciliation — the strip reproduces the VIX close, median 0.41 %,
p90 1.95 % on 40 settlement dates. **No return, P&L, regression or Sharpe of either contract on the deviation has been
computed.** A successor designed after these numbers is post hoc unless its pre-committed lines test something not yet
measured (coordinator brief): the lines in §K are (K1) the 4-week-ahead return of the second contract on its deviation,
(K1-b) the sign of the long leg, (K2) the cost coverage of the monthly rule, (K0-c) the asynchrony share, (K3) the
spike-date signs. None has been seen. The choice of the second contract and of the monthly clock is made from the
mechanism and the known facts; the switch from the front after seeing 0.299 is declared openly, as 08 §1 asks.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** L2 (placeholder H2-RV-002; the coordinator assigns the F3 id at the book's registration).

**mechanism (PRIMARY unless marked):** A VX futures price F_n = E^Q[VIX_{T_n}] is bounded above by the root of the
option-implied forward variance over [T_n, T_n + 30 d] (Jensen; Carr & Wu 2006; Van Tassel 2020, FRBNY SR 953,
abstract). The deviation dev_n = F_n − 100·√FwdVar_n is negative on average (the convexity gap), persistent, widens in
stress and predicts VX returns in excess of the forward (Van Tassel, 2004-03..2020-06). Dew-Becker et al. 2017 (JFE,
R-Papers-019): the priced variance factor is the transitory realised-variance shock, loading 0.32 on the one-month
claim and 0.05 on the two-month; expected-variance news is unpriced. Hence the **second** contract's deviation from its
forward is a pricing deviation with little risk premium inside it — the object a two-sided relative-value rule should
trade — and the mechanism predicts a larger, more persistent deviation at the longer horizon, which is what the K0
facts show. **Counterparty:** the long-vol ETP and systematic-hedger flow that bids deferred VX above or below the
options forward (Asensio 2020, R-Papers-013, abstract: the basis traced to the ETN channel); the ES hedge pays the
equity premium back to the market (≈ $8k/yr per front lot at β̂ 0.41 on the record — a front number, cited as a prior
for the sign only).

**exact_change (one object; every constant declared here):**

* **Signal.** ctx feature `vx_fwdvar_dev_second` read at the decision instant (B3: registered feature through ctx
  only). **z = (dev − mean) / sd over the valid values at all decision instants up to and including this one (sample
  sd, ddof 1), defined once that count is ≥ 250 and sd > 0** (C2; the module's ruling 1), point in time by construction.
* **Clock.** Decision = the first ES.c.0 RTH 1-minute event at or after 09:31 ET of the first NYSE session of each ISO
  week (F3-000015 R1); at that instant the latest visible chain and VX row are both Friday's (the feature's same-date
  rule: fix 1 of 08 §4, no "20:00:01 ET" computation). **The chain date of a decision is the previous session; the
  first weekly decision that can carry a valid z is the first Monday after the feature's 250th valid session
  (2015-04-06 at the earliest), which the book card's W8 already allows** (C3; review (iii): no seeding). The
  **roll-week decision** is the weekly decision of the first
  ISO week whose Monday is after a VX monthly final settlement (the Wednesday VRO, `sessions.vx_expiry`).
* **Contract.** The one the feature designated as *second* on its date D (`fwdvar.designate(D)[1]`: the monthly after
  the front; front = smallest T_n > D with ≥ 7 NYSE sessions in (D, T_n]). Every `VX.F.<expiry>` with a Cboe row in the
  window is listed in the config (as F3-000015 R11).
* **Position rule.** When flat and z is valid: SHORT 4 lots if z ≥ +1.0; LONG 4 lots if z ≤ −1.0; otherwise stay flat
  until the next weekly decision. When in position: **hold until the roll-week decision**, whatever z does (no
  intra-month exit, no z-band exit, no stop); at the roll-week decision close the held contract (it has become the
  front with ≈ 4 weeks left) and, at the same decision, re-enter the newly designated second contract if |z| ≥ 1.0.
  NaN z (no same-date chain / VX row, vendor gap, < 250 valid sessions) = no entry decision this week and the position
  held; the roll-week exit is a calendar rule and executes on NaN too. Never held into a VRO (the exit precedes it by
  ≈ 4 weeks). **Turnover is bounded by construction: ≤ 12 VX round trips a year** (one exit per roll), i.e. ≤ 96
  contract-sides at 4 lots.
* **Fills (as F3-000015 R2).** A VX order decided Monday 09:31 ET fills at the next Cboe row's `open` after the decision
  (Tuesday's open), booked when that row is processed (Wednesday 08:00 CT), costed `rth_open`; never at a settle. Null
  settle → mark at close (R4). Orders = target − effective position with in-flight tracking (R8).
* **Hedge (fixes 4 and 5 of 08 §4; F3-000015 R5 verbatim with the contract swapped; C1).** β̂ = −(expanding OLS slope
  of the weekly **1-lot** long-VX settle-to-settle P&L in USD of the contract designated *second* that week on the
  weekly 1-contract ES RTH close-to-close P&L in USD) — **β̂ is per VX lot** —, ≥ 52 weekly pairs from 2013-05-20
  (first hedge the week of 2014-05-19; not binding, the first weekly z is 2015-04-06 at the earliest, C3). **ES target
  = sign(VX position) × max(1, round_half_up(β̂ × lots)), lots = 4**, i.e. while SHORT VX −max(1, round_half_up(β̂ × 4))
  if β̂ > 0, while LONG VX +max(1, round_half_up(β̂ × 4)), 0 while flat (β̂ ≤ 0 → 0, never a same-sign "hedge"; the
  module's hedge table: β̂ 0.05 / 0.125 / 0.375 / 0.41 / 0.6 → 1 / 1 / 2 / 2 / 2 ES at 4 lots); re-hedged at the
  weekly decision only; `Order.tag "L2.hedge"`. No flatten rule (fix 3: INFRA-B-000012 is on master). The second
  contract's β̂ has not been measured; it is reported, not tested. **A3:** at 4 lots β̂ ≥ 0.125 maps to ≥ 1 ES by rounding
  (0.375 → 2); the floor of 1 ES is a guard only, and **at the floor (β̂ < 0.125) the hedge is over-sized by more than
  2×** (between 0.125 and 0.375 by at most 2×) — stated, reported; the book's W2 reset starts from 4 lots.
* **Size.** Fixed 4 lots (A3; fix 4 of 08 §4: the hedge never rounds to 0 and, at 4 lots, the 1-ES floor no longer
  over-hedges for any β̂ ≥ 0.125); no vol targeting (F3-000001 iii). In the book the lot count is the book's sizing
  layer (W2 of BOOK-DESIGN §3), applied at the annual reset only.
* **Window.** Config start 2013-05-20 (data) inside the book's 2010-06-01..**2025-06-30** window (A6; H2 rule 5); the
  feature is NaN → flat after the last chain (2023-12-29 without the 149 USD bundle) by W8.
* **Exit rule note (coordinator fault list).** The exit is a calendar rule (the roll). No ln-VIX projection, no VIX
  level, no slope, no VVIX enters anywhere (F3-000003 a, F3-000001 i, F3-000014 are untouched by construction).

**expected_rubric_move (inside the book; written before any number):** net SR 0.3–0.7, central 0.5 (BOOK-DESIGN §1.2).
D2 contribution: in market ≈ 30–60 % of months (|z| ≥ 1 at entry on ≈ 32 % of weeks under a Gaussian z; persistence
raises the in-market share); cost ≤ $7,680/yr at 4 lots (96 sides × ≈ $80: half spread 1.5 ticks $75 + fees $2.46 +
impact) against a 4-lot notional of ≈ $72k at VIX 18 — at 3× costs the K2 gross (≥ $1,920 per trade) is fully consumed,
so D2's 3× leg is this line's binding engine line. D9: long or flat into spikes if the mechanism holds (K3); the
hedged daily series should have mild skew (report). D10: positive-years risk in calm years when |z| < 1 all year
(2017-type). D12: `{module, function}` decomposition as F3-000015 R9 (implied_paid = VX gross + realised; realised =
−Σ pos(prev settle)·1000·ΔVIX over held days read after the run with `# judge:allow`; hedge_cost = −gross of the
`L2.hedge` fills; spread_fees). D13: the look-ahead probe on the book's orders.

**falsification (pre-committed; the component screen of BOOK-DESIGN §5 B2):** see §K. STOP binds: if K1 or K2 fails
the line is not built and the book registers without it. The frozen judge decides the book.

**cost_version:** costs-1.4.0 (`configs/costs.yaml`, sha256 ff420a13c886eea4…; VX half spread 1.5 ticks `rth_open`,
fees 1.51 SOURCED + 0.10 + 0.85 ASSUMED per side; ES 1 tick `rth_open` + 2.33).

**budget:** 0 of its own (the book's prereg carries n_configs 2 for {book, L1}, coordinator ruling (b); if the owner
adopts ruling (a)'s counting, this screened line is listed in the book's n_configs at full weight). The component
screen itself is unscored and runs only on the owner's ruling (a) — **PENDING**.

**prior_art (nearest dead hypotheses and the difference — kill-clause clearance):**
* **T1 (stopped, not killed; 08 §1):** same feature family, the **front** contract, weekly z-band exit, |z| < 0.25.
  Difference: the second contract (a different object: coverage 0.83, mean −1.41, AR(1) 0.55–0.64), a monthly roll
  exit with bounded turnover, 4 lots with an ES floor. The front's K0 numbers are not cited for this object.
* **F3-000001 (i)** no slope conditioning: the signal is VX minus an options-implied forward; the VX curve enters
  nowhere; (ii) no VX calendar hedge: ES only; (iii) fixed lots; (iv) weekly rule with settle diagnostics, engine
  fills at the next row's open; (v) the D9 answer is the sign of the state in stress (K3) and the ES hedge, not a
  hedge that consumes the gross; (vi) no GRID of its own.
* **F3-000002** (closure): "an ES daily table / multi-table engine exists AND a sourced VX/ES construction passes the
  pre-committed V1–V8 lines under D+2" — the construction is sourced (Van Tassel, Dew-Becker); V1–V8's D2/D9/D10 lines
  are the book's D items, reported per line through the attribution (W6).
* **F3-000003 (a)** no univariate ln-VIX projection: none; the forecast object is the options forward; (b) no long
  leg sized by the premium sign: the long leg is sized by z of a pricing deviation, fixed 4 lots; (c) n/a (no
  one-sided premium gate).
* **F3-000004**: not a daily D+2 mark on a to-expiry signal — weekly decisions, monthly hold, the deviation is a
  forward-variance object, not a VIX-at-expiry forecast; no term-structure regressor.
* **F3-000014**: no VVIX; the K3 spike-date sign check follows that clause's practice (sign read before any regression),
  restricted under A1 to explore-block dates.
* **F2-000010** (option-implied ES basis, AR(1) 0.03, 34 % of its variance the last-5-minute ES move): a different
  object (a level, not a minute-synchronous basis); K0-c bounds the analogous asynchrony share here.

## §K Pre-committed component lines (Implementer, explore block 2013-05-20..2017-12-31 for VX objects, `Store.as_of` with T ≤ 2017-12-31 23:59:59 UTC in every call, committed in this card before the script; unscored; STOP binding; runs only on the owner's ruling (a) — GRANTED 2026-11-22; A1–A4 applied)

Weekly sample: ISO weeks; D = the last NYSE session of the week (as the K0 script); `_second` valid rows only.

| line | definition | threshold | seen before? |
|---|---|---|---|
| K0-c asynchrony | share of the variance of weekly Δdev_second explained (OLS R²) by the ES move 15:15–16:00 ET of D (the settle-to-chain gap, R-Micro-003) | < 20 % | screened 2026-11-23: R² 0.0005 (n 168), PASS |
| K1 mechanism (mark-free, settle to settle — the mechanism line, not the rule's P&L) | regress the 4-week-ahead settle-to-settle change of the contract designated *second* on D (ΔF = F(D+4w) − F(D), VIX points, same contract) on dev_second(D), NW(4), 2013-05-20..2017-12-31 (≈ 200 valid weeks, overlapping 4-week horizons) | t ≤ −2 (richer VX → lower VX) | screened 2026-11-23: slope −0.876, NW(4) t −5.378 (n 196), PASS |
| K1-b long leg | weeks with dev_second ≤ expanding mean − 1 sd (≥ 250 valid sessions, i.e. 2015-03-30..2017-12-31: ≈ 140 weeks, ≈ 20 such weeks, overlapping 4-week holds; A4): NW(4) mean ΔF over 4 weeks | > 0 (sign) | screened 2026-11-23: mean ΔF +1.459 VIX pt, t +2.684 (17 low weeks of 143), PASS (reported, not binding) |
| K2 cost (the rule's own fills; A2) | over the weeks the rule enters (|z| ≥ 1 when flat, 2015-03-30..2017-12-31: ≈ 140 weeks, ≈ 45 entries, overlapping holds; A4): NW(4) mean of −sign(z)·[open(first Cboe row after the roll-week decision) − open(first Cboe row after the entry decision)]·1000·4 lots, in USD — Tuesday open to Tuesday open, the rule's P&L, not settle to settle | ≥ 3 × the 4-lot round trip ≈ $1,920 (costs-1.4.0: 8 sides × ≈ $80; i.e. a captured move ≥ 0.48 VIX points) | screened 2026-11-23: NW(4) mean +8,426.67 USD per 4-lot trip, t +5.319 (12 entries), PASS |
| K3 tail signs (A1: explore-block dates only) | the position the rule holds at the open of **2015-08-24 and 2016-06-27** (the Brexit Monday), i.e. decided at the preceding Monday's decision | STOP if SHORT on both | screened 2026-11-23: 2015-08-24 LONG +4 (VX.F.2015-09-16), 2016-06-27 flat 0, PASS |
| reported, no verdict | second-contract β̂ at 2017-12-31 with 4 lots; share of weeks with a valid z; in-market share of weeks; count of roll-week exits; the per-week table (CSV) | — | screened 2026-11-23: β̂ +0.6434 per lot at 2017-12-26 (240 pairs); valid z 141/144 weeks (0.979); in market 42/144 (0.292); 12 roll-week exits; CSV written |
| reported from the **scored run** (book card), never read in the screen | the rule's positions at the open of 2018-02-05, 2020-02-24 and 2024-08-05 (the last is NaN → the position is whatever was held, without the 149 USD chains) | — | no |

STOP if K0-c, K1 or K2 fails, or K3 trips. A failed screen is a failure-library entry with its own
`do_not_retry_unless`. Coverage and persistence of the second contract are **not** lines: they are known. No read of
any date after 2017-12-31 in the screen (H2 rule 5 as a rule on the Implementer; the rule-5(b) transcript scan runs on
the session).

**Screen result (COMP-L2, 2026-11-23): PASS** — K0-c PASS, K1 PASS, K2 PASS, K3 PASS (K1-b PASS, reported). Script `docs/knowledge/F3/scripts/comp_l2_screen.py` (header = this table verbatim, commit 1 before any store read); output `docs/knowledge/F3/scripts/comp_l2_out.md` and `docs/knowledge/F3/scripts/comp_l2_weekly.csv`; opening ledger note seq 250; every `Store.as_of` at T ≤ 2017-12-31 23:59:59 UTC (engine run at the config's own end instant); snapshot 0cd7bc2ce855…; order-only run 40 orders / 48 fills / 0 rejected.

## Amendment log

* Coordinator review `docs/decisions/2026-11-22-book-design-review.md` (2026-11-22): A1–A4 applied (K3 explore-block
  dates; K2 on Tuesday-open fills; 4 lots; sample sizes / NW(4)).
* Coordinator L2-module review `docs/decisions/2026-11-22-l2-module-review.md` §4 (2026-11-22), the R-corrections:
  **C1** the hedge β̂ is the per-lot slope (1-lot VX P&L on 1-contract ES P&L) and ES = sign(VX) × max(1,
  round_half_up(β̂ × lots)) — the earlier "4-lot regression × 4" wording read literally was 16× and is withdrawn;
  **C2** the z moments include the current value and use the sample sd (ddof 1), ≥ 250 valid values, sd > 0;
  **C3** the chain date of a decision is the previous session, so the first weekly z is the Monday on or after
  2015-04-06 (the book card's W8 wording stands). Nothing else changed; no store read.

## Data facts relied on

Cboe `VX.F.<expiry>` rows 2013-01-02..2025-06-27 (159 contracts; settle null before 2013-05-20; availability ASSUMED
next day 08:00 CT; a decision on Monday fills at Tuesday's open, booked Wednesday 08:00 CT); `options_eod` SPX + SPXW 2010-01-04..2023-12-29 (16:00 ET, bid/ask; the feature's chain);
`rates_daily` Treasury bill BDR ids (feature ruling 1); `ES.c.0` 1-minute (61 s); `index_daily` VIX for the attribution
only. Chain missing 2024-01..2025-06 unless the 149 USD bundle is bought (feature NaN → the line is flat after
2023-12-29).

## Expected D movements for the line inside the book (before any number)

Contribution to the book's D2 at the central prior ≈ +0.15–0.25 of book Sharpe; D9: the long leg is the book's crash
offset — if K3 shows the state short into spikes the line is a short-vol duplicate of L3 and is dropped before
registration; D10: possible flat calm years; D12 identity exact; D13 not triggered.

## Sources

Van Tassel 2020 FRBNY SR 953 (PRIMARY abstract; 01-COVERAGE sources); Dew-Becker, Giglio, Le & Rodriguez 2017 JFE
(PRIMARY, R-Papers-019); Carr & Wu 2006 (as cited in trials/T1); Asensio 2020 QF (PRIMARY abstract, R-Papers-013);
`docs/infra/features.md` INFRA-A-000020; 08-T1-READINESS §1–§5; `hypothesis_F3-000015.md` R1, R2, R4, R5, R8, R9, R11
(worktree sixgill); `killed/F3-000001..4, 14`, `killed/F2-000010`; `configs/costs.yaml` costs-1.4.0.
