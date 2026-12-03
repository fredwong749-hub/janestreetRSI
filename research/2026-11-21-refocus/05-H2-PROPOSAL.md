# 05 — Refocusing the loop: what blocks return-testing today, and the H2 proposal (2026-11-21)

Proposal only. Only the human changes the harness (docs/10 "外层循环"; rsi/HARNESS_REVISIONS.md is append-only). Nothing
here edits a rubric, a brief, a rule or code.

## 1. What in the current protocol prevents strategies from being tested for return

| # | rule (where) | effect on return-testing | evidence |
|---|---|---|---|
| P1 | **Unit of iteration = forecast version scored on paired QLIKE** (H1, docs/10 §先定目标, docs/11 §2) | a round can only improve a variance forecast; PnL is "变现只在最后" and never selects | 10 rounds, 2 accepted, 1 realisation trial |
| P2 | **H1.1 rule 8**: a realisation trial runs only when the champion's cumulative gate gain vs IV² is established and no inner acceptance happened for 4 rounds | strategies are tested only as monetisations of the forecast champion; a strategy whose edge is not a forecast (carry, relative value, event premia) has no path to a trial | RSI-R-000001 is the only trial and it tested v006, not a strategy |
| P3 | **Phase-1 panel protocol**: Proposer → Critic → Lead falsification on `Store.as_of` with pre-committed KILL rules before any slot; a card dies at the first failing K-line | 31 cards killed with 0 trials; the K-lines are mostly Rubric D proxies (D9 DD, D10 top-5, D6 t) applied on the whole public window, so a positive-return book with a tail problem dies before a scored run | naked VX short (net 0.47, DD 34 %), VIX > 20 switch (D2 pass, DD 38 %), gated pre-FOMC (net 0.76, D6 by 0.01) |
| P4 | **do_not_retry_unless clauses** bind every successor (docs/07 §3.3) | correct in spirit; in practice they name data the project does not buy ("不花钱"), so whole families are frozen | 9 BLOCKED-BY-DATA clauses; the OptionsDX chains unlocked 3 cards and all died |
| P5 | **Trial budget N with MinBTL / DSR / HLZ on the frozen window** (docs/07 §5, D3/D6/D7) | every GRID member and every scored run counts; 14 y supports N_max 18 at SR 0.5; the discipline is right, but with N = 1 after a year the budget was never the constraint — the gate was never reached | ledger N = 1 |
| P6 | **One round at a time, gate queue ≤ 3** (H1 cost control) | one forecast round occupies the box for 4-6 h of judge time; strategy screens cannot run in parallel | rounds 9/10 waited on the freeze and a 56 s/sample cache bug |
| P7 | **D9 = max DD ≤ 15 % at 10 % vol over the whole public window** (frozen) | for a Gaussian SR-1.0 book the median 15-year max DD is 18.7 % (P(MDD > 15 %) = 0.80); SR 1.5 is needed for a coin-flip pass (`scripts/dd_arith_out.txt`). The line is stricter than D2 (0.5) by a factor of three in Sharpe and kills honest books that would pass every other item | every short-vol and carry book in the record died here first |
| P8 | **D6 t ≥ 3 and D7 MinTRL** on a 15-year window | needs SR ≥ 0.77 on 15 y; combined with D9 the effective bar is SR ≈ 1.5, far above the docs' own credible band (0.8-1.5 as a *ceiling*) | gated pre-FOMC fails by 0.01 |
| P9 | **Researcher may not touch data** (docs/07 §4.2 rule 3); **Implementer runs only pre-registered trials** | no cheap, honest sizing step exists between a paper number and a frozen-judge trial except the panel's K-lines, which are kill-only | this task could not run a single explore-zone number |
| P10 | **The human is in the loop for every judge_sync, migration and rule change** | correct, but every revision costs a day; H1 → H1.2 took five days of freezes | TASKS 2026-11-17..21 |

Net effect: the protocol selects forecasts (P1-P2), kills strategies before a score (P3-P4, P7-P8), and has no explore tier
for strategies (P9). The owner's complaint is accurate.

## 2. H2 — strategy candidate scored on net return after costs as the unit of iteration

### 2.1 Unit, zones, tiers

* **Unit.** A *strategy candidate* = `src/strategies/<id>/` + config + a card (docs/07 §3.2 fields) + a pre-registered
  cost version. Scored on **net return after costs** through the frozen engine: primary ruler = CPCV median net Sharpe
  at 1×/2×/3× (D2 as is), with D9/D10/D12/D13 reported on every run and D3/D4/D6/D7 computed from the ledger N.
* **Zones (time blocks, not weeks).** Strategies hold for days to months, so the h1s1 interleaved weeks do not apply.
  Proposed: **explore block 2010-06..2017-12** (7.5 y; everything the Implementer may look at), **decide block
  2018-01..2021-12** (4 y; the coordinator's one comparison line per screen), **gate = the full public window
  2010-06..2025-06 under CPCV on the frozen judge** (the frozen Rubric D as is), **lockbox 2025-07.. one shot (D8)**.
  The explore block is in-sample for the gate; that is why every screened configuration counts in N (2.3).
  Alternative B (interleaved quarter blocks with a 1-month embargo) keeps regime coverage but breaks monthly holds;
  ruling 5.
* **Three tiers.**
  * **T0 research card** (free, Researcher, no data): mechanism with PRIMARY source, nearest killed clause, cost bound,
    expected D moves — as today.
  * **T1 explore screen** (cheap, Implementer, explore block only, `Store.as_of`, costs-1.4.0 or the card's cost rule,
    pre-committed K0-K3 lines committed before the run, unscored, logged in a **screen ledger** that counts toward N
    for D3/D7 of the family): a candidate passes to T2 only if its explore-block net SR ≥ 0.5 at 1× and > 0 at 2× and
    K-lines pass; the coordinator then runs **one decide-block line** (net SR at 1×, no threshold other than > 0) and
    records it. A failed screen is a failure-library entry with its own `do_not_retry_unless` (kills stay cheap).
  * **T2 frozen gate** (counts in N as today): prereg commit before any gate PnL; GRID ≤ 3; the frozen judge's Rubric D
    on the full window; D8 lockbox once; D14 paper gate for the one route to capital.
* **Candidate flow.** T0 → T1 → T2, at most 3 candidates in T1 at once, one in T2 at a time (the box), N budget per
  family re-cut to {F3 carry/RV 30, F3 options 20, F2 events 10, F5 relative value 15} out of the 100 total, screens
  included at half weight (correlation-adjusted by the judge's D3 rule) — ruling 6.

### 2.2 What stays (the anti-overfitting discipline)

1. Prereg before any PnL that will be scored (D1); no edit after a gate number (failed family retires on D8).
2. N counts every T2 run and every T1 screen configuration (half weight); DSR/PBO/HLZ/MinBTL unchanged (D3/D4/D6/D7).
3. One logical change per trial; GRID ≤ 3 members, all pre-registered; diff lines recorded.
4. Zone isolation by structure: the Implementer's `Store.as_of` views in T1 are bound to the explore block's end
   (the H1 `ctx.data` device, reused as a `Store` wrapper with a fixed cutoff); the transcript scan (rule 5(b)) runs on
   every T1 session; decide/gate caches stay judge-owned.
5. The failure library and `do_not_retry_unless` bind; but a clause that names data the owner has declined to buy is
   marked `DATA-DECLINED` and does not block a different expression on owned data (ruling 4).
6. D13 "too good" audit, B3 leakage scan, A/B/C full marks before any D number is believed: unchanged.
7. The lockbox is never read; the test tail of H1 stays "exposed" and is not used by T1/T2.

### 2.3 What changes

| component | H1/H1.1 | H2 | why |
|---|---|---|---|
| unit | forecast version | strategy candidate | the owner's goal is return |
| ruler | paired QLIKE vs champion | net Sharpe after costs (D2) with D9/D10/D12 reported | selects on what is wanted; the A/A noise problem of docs/10 is answered by the three-tier filter and N accounting, not by a proxy metric |
| rule 8 | realisation only for a forecast champion | removed; a forecast is a registered feature a candidate may use | P2 |
| zones | h1s1 interleaved weeks | time blocks (2.1) | holding periods |
| explore tier | none for strategies | T1 screen, Implementer, pre-committed lines, screen ledger | P9 |
| concurrency | one round | ≤ 3 screens, 1 gate | screens are cheap (minutes), gates are hours |
| panels | kill-only K-lines on the whole window | K-lines on the explore block; a book with a tail problem reaches the decide line and is reported against the owner's risk budget | P3, P7 |
| D9 reading | 15 % at 10 % vol kills | **unchanged as the frozen gate** (ruling 7 decides whether to add a second, owner-declared risk budget for deployment sizing) | the Researcher does not propose lowering a bar; the arithmetic in P7 is given to the human |
| forecast loop | the loop | a feature supplier (2.4) | |

### 2.4 The forecast loop (rounds 9 and 10 await decide; round 11 not started)

Recommendation: **keep as a feature supplier, pause new rounds.** (a) Let the human read the two rule-5(b) scans and
let v010/v011 decide → rerun → gate finish on the frozen h1.2 judge: they are already past explore, cost nothing new,
and settle whether the point-in-time champion (v010) and the gap candidate (v011) stand. (b) No round 11. (c) Register
the champion pair's outputs (h_rth, h_gap, IV² and the s = ln h − ln IV² signal) as A12 features computed point in time
at the 16:00 trading cutoff (the RSI-R-000001 adapter already does this), so any H2 candidate can use them as a sizing
input. (d) Re-open forecast rounds only if an H2 candidate's screen shows that a forecast input moves its net Sharpe
(a monetisation-driven trigger replacing rule 8). The information-first argument of docs/10 is not refuted — it is
simply not where the owner's objective lives; the forecast loop's product (a champion that beats IV² by 0.02 QLIKE)
has been built and proved not to pay on EOD options.

### 2.5 Build list (in order; each an INFRA trial, prereg'd, no scoring freedom)

1. INFRA-B: held-roll on a `closed` print (trials/README). 2. INFRA-A: block zones + `Store` cutoff wrapper for T1
   (reuse eval/rsi/api.py's device player-side). 3. Judge: screen-ledger format + N half-weight in D3/D7 (judge dev,
   human judge_sync). 4. INFRA-B: `options_eod` quote fills + EOD impact rule (T2, T5). 5. INFRA-A/B: VIXO instrument
   (T5). 6. INFRA-B: SPXW PM settlement (rank 8). 7. A12: forward-variance strip and VIX-premium features (T1, T4).

## 3. Rulings only the human can make (yes/no or A/B, with the Researcher's recommendation)

1. Adopt H2 (strategy candidate on net return as the unit; H1 forecast loop demoted to feature supplier)? — **yes**.
2. Delete H1.1 rule 8 (forecast champion prerequisite for a realisation trial)? — **yes**.
3. Rounds 9/10: A finish decide/rerun/gate on the frozen judge after reading the scans, B abandon? — **A**; then no round 11.
4. Allow a T1 explore screen run by the Implementer on an explore block with pre-committed lines, unscored, logged
   (overrides docs/07 §4.2 rule 3 for the Implementer only, not the Researcher)? — **yes**.
5. Zones: A time blocks (explore 2010-06..2017-12, decide 2018-21, gate full window CPCV, lockbox 2025-07) or
   B interleaved quarter blocks with embargo? — **A**.
6. Count T1 screen configurations in N at half weight (correlation-adjusted) for D3/D7? — **yes**.
7. Risk budget: A keep D9 (15 % DD at 10 % vol) as the only tail line, or B keep D9 frozen for validation and add an
   owner-declared deployment risk budget (vol target and DD cap, e.g. 20 % / 30 %) recorded as a decision, applied
   only after D8/D14 when sizing the book? — **B**; nothing is lowered inside the gate.
8. Fund INFRA-B held-roll fix as the next INFRA trial? — **yes**.
9. Fund INFRA-B `options_eod` quote fills + EOD impact rule, then VIXO, then SPXW PM settlement (three INFRA trials)? — **yes, in that order**.
10. Spend 149 USD on the DiscountOptionData 2020-25 bundle (SPX/SPXW/VIX/VIXW EOD with roots and OI to 2025-06)? — **yes** (06-DATA); the cbbo day-lists (36-121 USD) second, intraday VX (309 USD) no.
11. May a near-duplicate of a killed GRID member (F2-000003 G2 / the VIX gate) be re-registered as an H2 candidate (T3)? — **yes, once, as its own card with the 2024-25 meetings added**.
12. May a beta-heavy line (put-write) enter the book, or only its beta-neutralised option leg? — **option leg only for N; the raw line is the reconciliation benchmark**.
13. Open a family "F5 relative value" (T1) with its own budget 15, or file it under F3? — **F5**, so F3's closure card does not have to be reopened by debate.
14. Family budgets re-cut to {F3 30, F3-options 20, F2 10, F5 15} of the 100? — **yes**.
15. Concurrency: ≤ 3 T1 screens in parallel, 1 T2 gate at a time? — **yes**.
