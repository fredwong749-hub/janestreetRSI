# F1 family knowledge (HAR-RV / realized-volatility baseline)

Family F1 per docs/04 §5: realized-volatility / HAR-RV forecasting of SPX variance, time-of-day conditioned, with
the trading mapping stated separately so "forecasts well" is judged before "trades well". Family budget 30 scored
trials (docs/08 §4); each hypothesis defaults to 3 trials. This directory is the family's Knowledge Forest slice
(docs/07 §7.3): hypothesis cards, debate records, falsification scripts and the failure library. Nothing here is a
score; scores come only from the frozen evaluator. All PnL mentioned anywhere in this directory is UNVALIDATED until
Rubrics A/B/C show full marks on the frozen judge.

## Layout

| path | content |
|---|---|
| `hypothesis_<id>.md` | the hypothesis card (docs/07 §3.2, 8 fields) plus the implementation plan handed to the Implementer |
| `debate_<date>_<id>.md` | the debate record: R1 Proposer, R2 Critic, R3 Lead falsification + verdict, sources with grades |
| `scripts/` | falsification scripts (read ONLY via `Store.as_of`; never a backtest; never under `src/`) and their output files |
| `killed/<id>.md` | failure-library entry, one file per killed hypothesis (format below) |

## Failure-library entry format (`killed/<id>.md`)

Every killed hypothesis gets exactly one file. Proposers must search this directory (and the ledger families) before
any new card; a card that cannot name the nearest dead hypothesis here and say how it differs may not be submitted
(docs/07 §3.2 `prior_art`, §3.3 rule 2).

```
id: F1-00000N
title: one line
killed_on: YYYY-MM-DD (debate verdict date or Gate date)
killed_by: debate | gate0 | gate1 | gate2 | lockbox
cause: one of {no-mechanism, forecast-fails, cost-dominated, D2-below-gate, D3/D4-overfit, D7-minbtl, D9-tail,
       D10-concentration, B3-leakage, A12-parity, duplicate, other} + one sentence
evidence: the numbers (table or bullets) and where they came from (script path + commit, or evaluator output lines)
trials_spent: n (scored trials consumed before the kill; 0 if killed in debate)
nearest_alive: hypothesis ids still alive that share the mechanism, if any
do_not_retry_unless: what would have to be different for a resubmission to count as a new hypothesis
```

## Index

| id | status | title | record |
|---|---|---|---|
| F1-000001 | KILLED (debate R3, 0 trials; forecast component validated) | HAR4 forecast of SPX 10:00->10:00 variance with the opening-window regressor; vol-managed long ES mapping | `hypothesis_F1-000001.md`, `debate_2026-11-11_F1-000001.md`, `killed/F1-000001.md` |
| F1-000002 | mapping CLOSED (0 trials); forecast registration SUBMITTED to the Orchestrator as an unscored INFRA-A task | Register the validated rolling log-HAR4 forecast and its RV components as A12 pure features; no mapping claim, 0 scored trials | `hypothesis_F1-000002.md`, `debate_2026-11-11_F1-000002.md` |
| F1-000003 | KILLED by judge ruling 2026-11-12 (ledger seq 111; killed/F1-000003.md: cost-dominated / one-era on mark-free evidence; panel verdict was BLOCKED data K0-b): Stage 1 PASSES (λ on ln V̂ t 2.29 options window, 4.91 on 2012–25 VIX²); Stage 2 on carried marks and on mark-free cycle totals fails S2-1 cost (G0 SR 0.137; cycle-total 0.46) and S2-9 era (2022–25 negative) | HAR4 gap g = ln σ_ATM² − ln(252·HAR fc) choosing the sign / side / size of a delta-hedged SPX-root ATM straddle held to the SET | `hypothesis_F1-000003.md`, `debate_2026-11-12_F1-000003.md`, `scripts/f1_000003_straddle*` |
| F1-000003r | KILLED (debate 4 = F3-PANEL-006 B, 2026-11-13, 0 trials; re-open on cbbo quotes + engine quote fills; cost-dominated / the kill note's (i), mark-free: G0 SR 0×/1×/2×/3× −0.069 / −0.278 / −0.484 / −0.684, gross −80,049 USD at 0×; 2022–25 3× SR −0.815, alpha t −1.55 weekly / −2.43 cycle; real half spread 38,960 vs proxy 98,485 but sqrt impact 175,502; DD10 22.5 %; 0 proxy fills; K0-b still STOPs (8.6 %)) | F1-000003's HAR4-signed delta-hedged ATM straddle, σ_ATM at D_k close mids, fills at the E_k 09:31 ET NBBO | `hypothesis_F1-000003r.md`, `debate_2026-11-13_F1-000003.md`, `killed/F1-000003.md` (re-kill section), `scripts/f1_000003r_*` |

Closed outlets for F1 on free evidence (2026-11-11): delta-one ES exposure scaling by the forecast (1/sigma, 1/sigma^2,
daily, monthly, with or without a forecast model) and daily VX direction from the forecast-vs-implied gap. See
`killed/F1-000001.md` and `scripts/f1_pilot_vx_signal_out.md`.

Killed: F1-000001 (mapping), F1-000002 (mapping closure).

After F1-000003 (2026-11-12, F3-PANEL-004 B): the validated rolling log-HAR4 forecast DOES add to the option-implied
level at the monthly-cycle horizon (ln RV(D,T] on ln σ_ATM² and ln V̂: λ 0.177, HAC t 2.29 on 2020–25; on the long
sample with VIX², λ 0.282, t 4.91; positive in 2020–21 and 2022–25) — the F1-000001 F-d "VIX wins at 22 sessions" result
does not exclude it as an encompassing input. It does not forecast the straddle's dollar premium (π_k on g_k b 0.013,
t 0.66), and the straddle book it steers is BLOCKED on data (the ITM leg of the SPX root is unprinted on 9.5–15.7 % of
leg-days) and, on mark-free cycle totals, fails cost (SR 0.46 / 0.13 / −0.20 at 1×/2×/3×) and era (2022–25 −0.13).
Unblock only with bid/ask (cbbo) or SPXW rows AND a new card: the BLOCKED evidence says this book would be killed
cost-dominated / one-era. The forecast-vs-U switch is worth +0.34 SR (weekly t 2.2, shuffle p 0.005) on a dead U.

After F1-000003r (2026-11-13, F3-PANEL-006 B): on real NBBO entries the HAR4-signed straddle grosses negative at 0× (2020–25 and 2022–25); the forecast's sign does not beat its own permutations (p 0.51) and adds +0.03 SR over the unconditional short. Stage 1 (the forecast adds to the implied level) stands; no straddle mapping of it survives.
