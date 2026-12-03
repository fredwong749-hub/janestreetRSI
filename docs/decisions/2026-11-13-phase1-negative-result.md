# Phase 1 closed as a documented negative result (decision C, 2026-11-13)

**人决定（2026-11-13，用户："record the negative result, go with C"）：Phase 1 按选项 C 结束，记为有记录的负结果；harness 为交付物。**
Options A/A′/B of `2026-11-12-phase1-blocked.md` are declined; no further research dispatch under Phase 1. Ledger: note seq 125.

## Result

21 hypotheses across the three families were closed under pre-committed KILL rules with **0 scored trials (N = 0)**. Every
kill is in a failure-library entry (`docs/knowledge/<family>/killed/<id>.md`; 19 entries plus the two closure cards
F1-000002 and F3-000002 in their README indexes). All PnL numbers below are UNVALIDATED stand-ins or engine runs on
the player side; the frozen judge scored no strategy.

| id | killed by | cause (from the failure library) |
|---|---|---|
| F1-000001 | debate R3 | mapping killed; HAR4 forecast component validated (VIX wins at 22 sessions for delta-one scaling) |
| F1-000002 | mapping closure | forecast registered as unscored A12 features; no mapping claim |
| F1-000003 | judge ruling (seq 111) | cost-dominated / one-era on mark-free daily evidence (1x/2x/3x SR 0.46 / 0.13 / -0.20) |
| F1-000003r | F3-PANEL-006 B | cost-dominated, mark-free on real NBBO entries: G0 SR 0x..3x -0.069 / -0.278 / -0.484 / -0.684; forecast sign p 0.51 |
| F2-000001 | debate R3 | forecast-fails + cost-dominated (last-half-hour timing) |
| F2-000002 | debate 2 | forecast-fails + D9-tail + mostly-beta (month-end liquidity cycle) |
| F2-000003 | debate 3, by rule | forecast-fails on the full sample + D2/D6 + D10 + D9 (pre-FOMC drift present 2016-25 only); near-miss replay: no D9/D10 amendment reopens it |
| F2-000004 | debate 4 | no-mechanism + D9-tail (pre-NFP overnight premium) |
| F2-000005 | debate 5 R1 | cost-dominated (0.57 bp per round trip vs 2.10 bp cost) |
| F2-000006 | debate 6 | forecast-fails + cost + D9 + D10 (expiry-Friday night leg absent after 2013) |
| F2-000007 | debate 7 | forecast-fails + mostly-beta + D9 (FOMC even weeks reversed 2017-25) |
| F2-000008 | debate 8 | no-mechanism + mostly-beta + D9 (post-decision drift +20 bp vs published +146 bp) |
| F2-000009 | debate 9 | forecast-fails + D9 + D10 (dealer positioning z, t 1.0) |
| F3-000001 | debate R3 | D9-tail + cost-dominated (VX roll-down short) |
| F3-000002 | closure card | no VX/ES book clears D2 and D9 together; the premium is mostly equity beta 2013-25 (V1-V8) |
| F3-000003 | debate 3 | forecast-fails + D10 (2020 = 76 % of net) + G2 fails D9; near-miss replay: no amendment reopens it |
| F3-000004 | debate 4, stage 1 | forecast-fails (non-univariate VIX-at-expiry projection adds nothing beyond the curve) |
| F3-000005 | F3-PANEL-004 A | no-mechanism (ATM straddle premium t -0.39) + cost + beta + D7 + D10 |
| F3-000006 | human ruling (seq 111) | no-mechanism on the tradable band (t 1.35 on 2022-25); 41 % of the premium beyond 0.80 F unprinted on daily data |
| F3-000007 | F3-PANEL-005 B | cost-dominated: hedged static skew book grosses ~0 although the KNS premium is confirmed (t -4.4) |
| F3-000006r | F3-PANEL-006 A | no-mechanism on the strikes actually sold at the 09:31 NBBO mid (t 1.78 / 0.88 on 2022-25); engine G0 SR 1x -0.125; 0 proxy fills |

## Research conclusion (what the negative result says)

1. **The SPX variance / volatility risk premium is real and sits in the wings** (VIX² − RV t 4.0 ex-2020-03; KNS skew
   premium t −4.4), but on the SPX root with monthly data it is **not harvestable after costs and tail gates**: the ATM
   premium is zero (t −0.39), the band premium that a 1/K² ladder can sell is weak (t 1.35 / 1.78), and everything
   wider than 0.80 F is unprinted or quoted at spreads that eat the premium (cbbo: 2.1x proxy over-charge in aggregate,
   yet 35 % of OTM ≤ 70 DTE samples under-charged by the 1-tick proxy; 0 proxy fills on the purchased cycle days).
2. **VX carry on daily data is equity beta plus a D9 tail**: no naked, overlaid or hedged VX/ES book clears D2 and D9
   together; the Cheng premium state and the forecast-based filters add nothing to the unconditional short.
3. **Scheduled-event drifts on ES are either absent after 2013, mostly beta, or too small for a 1-lot round trip
   (≈ 2 bp)**; the pre-FOMC drift exists only 2016-25 and fails the concentration and tail lines; the v2.2 rubric
   amendments (D10 gaussian_null, D9 null p) were replayed on the two real near-miss books and reopen neither.
4. **The HAR4 realised-variance forecast is the one validated component** (λ 0.177, HAC t 2.29 on 2020-25; t 4.91 on
   2012-25 with VIX²) and is registered as unscored A12 features; it does not forecast the straddle's dollar premium and
   its sign does not beat its own permutations on NBBO entries.

## Data used

Free: SPX 1-minute 2008+, Cboe VX per-contract daily 2013+, Cboe VIX-family indices, Cboe SET series, FRBSF Bauer-Swanson
surprises, CFTC TFF, FOMC/CPI/NFP calendars. Purchased (Databento, user-approved each time): ES.c.0 1-minute + VX
statistics/definitions/continuous daily (44.63 USD, seq 0-10), ES.FUT dated 1d + 1m (29.55 USD, seq 49/53), OPRA SPX
daily option bars 2020-25 (81.75 USD, seq 97-101), OPRA SPX cbbo-1m on 132 monthly cycle days (quote 50.22 USD under the
55 USD cap, seq 114/117). Total ≈ 206 USD. Remaining quotes not taken: every-day cbbo 2022-07..2025-06 ≈ 300 USD,
2020-25 548 USD, intraday VX 309 USD.

## Deliverable: the harness

- Frozen evaluator (`~/quant/harness-eval` 15d6673, tag phase0.5-infra-r2): **A 14/14, B 13/13, C 12/12** on player
  master (audit seq 47, re-confirmed seq 54/96); D 2/13 = the toy baseline (D12/D13 PASS, D1-D11 real FAIL, D14 human gate).
- Dev judge 507a4fa (+ 7c05bc9 docs/scripts) carries the options and quote checks (a8_options, a8_quotes, b12_quote_fills,
  B11 fixtures 9-12, D12 marking, D2 quote scaling, G2 hedge-effect, D10/D9 v2.2 variants behind default-off params);
  the next judge_sync freezes it (changelog `harness-eval-dev/docs/judge_sync_changelog_2026-11-13.md`).
- Player infrastructure adopted through pre-registered INFRA trials: INFRA-A-000001..000012 (bitemporal store,
  bars, calendars, macro/positioning/options/quotes tables, lockbox build mode, LRU cache), INFRA-B-000001..000008
  (event-driven engine, cost model, twins, rolls, settlement, multi-table books, options, quote fills; INFRA-B-000009
  = the 2-tick proxy floor, prereg seq 123, pending merge), INFRA-C-000001..000005 (OMS, risk gateway, wiring,
  FIX edges, cancel/replace), INFRA-D-000001 (Rubric D candidate plumbing).
- Ledger `TRIAL_LEDGER.jsonl`: hash chain seq 0-125, append-only (chattr +a), 27 preregs / 26 adopts / 19 gates /
  7 audits; N(scored) = 0. Two red-team rounds (docs/audits/2026-11-12-redteam-00{1,2}.md) with fixes merged.
- Lockbox: judge-side pinned-ETL build runbook (`harness-eval-dev/docs/lockbox_build.md`); raw_full fill and the first
  build remain human steps.

## Open after the close (maintenance only, no research dispatch)

1. INFRA-B-000009 merge + adopt (worker running at the time of this record).
2. Human: `sudo bash ~/quant/harness-eval-dev/scripts/human_sudo_steps_2026-11-13.sh` (raw_full, ledger +a, judge_sync
   freeze at 7c05bc9, optional frozen A+B audit of master = the frozen_gate_owed of seq 121/122/123).
3. Residual judge risks recorded by REDTEAM-002 (N2 absolute-path reads, G2 hedge-effect rerun, D8 one-shot) stay listed
   in TASKS.md; none blocks the negative result because no strategy was scored.

## Reopening conditions

A new Phase would need (a) a new mechanism claim not already in the failure library (each entry's `do_not_retry_unless`
binds), and (b) data the kills named as missing: every-day NBBO quotes (not cycle days only), SPXW weeklies, or intraday
VX. Nothing in this record forbids that; it records that the free data plus 206 USD of purchases did not produce a
single pre-registrable strategy under the rubric as signed.
