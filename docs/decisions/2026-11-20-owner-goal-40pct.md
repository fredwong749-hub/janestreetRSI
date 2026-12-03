# 2026-11-20 Owner goal: 40% PnL target for the RSI loop

**Summary:** the owner's stated goal for the JaneStreet-RSI loop is 40% PnL per year; it is recorded here as a
programme-level aspiration that maps to about Sharpe 4 at the 10% vol target, far above the docs' credible band of
Sharpe 0.8–1.5, and it changes no rubric, brief, ledger rule or per-trial threshold.

Decider: the owner (human). Recorder: Spark (Orca bot), worker `seagrass`, task `task_d868e2286481`. Docs-only
change; no code, brief, rubric or ledger edit. Status: active.

## The statement

On 2026-11-20 the owner described the project as follows: JaneStreet-RSI is a recursive self-improvement loop
that iterates infra, data ETL and the trading algorithm for live trading, and the owner's target for it is **40%
PnL** (read as 40% per year on deployed capital). A read-only survey by Spark found that no project document
records this number:

* `docs/03-HARNESS-设计-v2.md` §0/§1 and `JaneStreet-RSI/docs/01` §3 set the credible small-team target at
  **net Sharpe 0.8–1.5, i.e. 10–25% per year at a 10% vol target**, and Rubric D is gated on that framing;
* the inner loop (`docs/architecture/10`, `11`) optimises **paired QLIKE** against the champion, HAR-RV and IV²,
  not PnL;
* the realisation layer is Rubric D (`rubrics_frozen/rubric_d_strategy.yaml`): D2 CPCV median net Sharpe ≥ 0.5,
  ≥ 0.3 at 2× costs and > 0 at 3×; D9 max drawdown ≤ 15% at the 10% vol target; D3 DSR ≥ 0.95; D6 PSR t ≥ 3;
  D7 MinBTL/MinTRL; D8 one-shot lockbox from 2025-07-01; D13 over-performance audit; D14 paper gate (≥ 20 trading
  days on the production OMS path, realised costs within 2× of the model).

Offered the choice between rewriting the docs' target and recording the goal as a decision that maps onto Rubric
D, the owner chose the latter. This note is that mapping.

## How 40% per year maps onto Rubric D

| quantity | value | source |
|---|---|---|
| vol target used by Rubric D | 10% annualised | D9 `vol_target: 0.10` |
| 40%/yr at that vol | net Sharpe ≈ 4.0 | arithmetic, no cost or skew adjustment |
| docs' credible band | net Sharpe 0.8–1.5 (10–25%/yr) | doc 03 §0, doc 01 §3 |
| D2 pass bar | CPCV median net Sharpe ≥ 0.5 | rubric D |
| D13 audit trigger | Sharpe ≥ 3 or daily mean ≥ 0.4% | rubric D `sharpe_trigger: 3.0` |

Consequences, all accepted by the recorder as the plain reading of the rubrics:

1. **40%/yr is a long-horizon aspiration, not a per-trial threshold.** At the 10% vol target it sits at roughly
   three times the top of the credible band and above the D13 trigger, so any single backtest that reaches it is,
   by the project's own rules, audited for leakage before it is believed (doc 01 §3: "a diagnostic, not a stretch
   goal").
2. **Reaching it means a book of several independent validated lines, or a higher vol target, not a single line
   that passes D2 at Sharpe 4.** Either path still goes through Rubric D line by line: each line passes D2–D14 on its
   own merits, then the book's realised vol and drawdown are judged under D9 and D11 at the deployed size.
3. **Progress toward the goal is measured in the realisation layer only** (ledger gate records, D8 lockbox
   results, D14 paper days), never in explore or decide numbers of the information layer.

## What this decision changes

* Nothing in `rubrics_frozen/`, `rsi/BRIEF_TEMPLATE.md`, any dispatch brief, or any ledger rule.
* It may guide **which tracks get priority** at the programme level: work that could add an independent validated
  line to the book (new tradable instruments, cost reductions that move a line across D2 at 2×/3×, realisation
  trials of the champion) ranks above work that only improves the information-layer score.
* It defines **"done" at the programme level**: a deployed book whose realised, net, post-D14 performance is on a
  credible path to 40%/yr. Until a line has passed D8 and D14 the programme is not "done" at any PnL figure.

## What this decision does not change

* **Rubric D bars** stay as frozen (D2 0.5 / 0.3 / > 0; D9 15% DD at 10% vol; D3 0.95; D6 t ≥ 3; D8; D13; D14).
  No bar is raised to "40%" and none is lowered to make the goal reachable sooner.
* **MinBTL / deflated-Sharpe discipline** (D3, D4, D6, D7) stays. N counts every scored trial; the goal does not
  buy extra trials and does not excuse a short backtest.
* **The no-spend rule** (owner, 2026-11-14: "不花钱") stays. The goal is not an authorisation to buy data.
* **The D14 paper gate** stays the only route to live capital.
* **Briefs and rubrics stay free of the number.** AUDIT-RSI-001 (`docs/rsi-audits/AUDIT-RSI-001.md`, findings
  on rounds 4–8, proposal 3) found that rules and numeric targets legislated inside dispatch briefs steer agents
  toward overfitting. The 40% figure therefore lives only in this note; the brief template and the rubrics are not
  to quote it.

## Where the programme stands against the goal (2026-11-20)

The survey's finding for the record: the latest and only scored realisation trial, **RSI-R-000001** (champion v006
monetised on EOD SPX monthly straddles at costs-1.4.0), was rejected on merit at the frozen D gate on 2026-11-19
with **CPCV median net Sharpe −3.07**, 0% of paths positive, net −1.39 M and 123% drawdown at the 10% vol target
(card `docs/knowledge/RSI-R/RSI-R-000001.md`; rulings `2026-11-17-rsi-monet-001.md`; TASKS.md 2026-11-19 07:15 UTC).
Gross Sharpe was +0.01; the whole shortfall is cost. The book therefore holds **zero validated lines**, and the
distance to the goal is the distance from no tradable edge to a book of several, not the distance from 25% to 40%.

## Pointers

* Credible-target framing: `docs/03-HARNESS-设计-v2.md` §0 "目标校准", §1; `JaneStreet-RSI/docs/01` §3 "Reality
  check on the target".
* Loop objectives: `docs/architecture/10-RSI指南-信息指标优先与两层循环.md` "先定目标"; `docs/architecture/11`.
* Rubric D: `rubrics_frozen/rubric_d_strategy.yaml` (frozen); `docs/06-RUBRICS-签字版-v2.1.md`.
* Audit on briefs carrying targets: `docs/rsi-audits/AUDIT-RSI-001.md` proposal 3.
* Prior human decisions this note sits beside: `2026-11-13-phase1-negative-result.md` (Phase 1 negative result),
  `2026-11-15-optionsdx-round.md` (no-spend standing direction).
