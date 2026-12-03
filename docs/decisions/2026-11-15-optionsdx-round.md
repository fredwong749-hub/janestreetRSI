# OptionsDX round closed as a negative result on owned data (coordinator, 2026-11-15)

**Standing user direction:** no spending ("不花钱", 2026-11-14); the loop runs autonomously ("交给你"). This note records
what the free OptionsDX chains bought the project, what they cannot support, and the decision points that remain for the
human. Ledger: INFRA-A-000014 adopt seq 147, post-merge audit seq 148, verdict notes seq 150 (F3-000012), 151/152
(F3-000011), 155 (F2-000010), reopen rulings seq 153/154.

## What was done

| step | result |
|---|---|
| Data | OptionsDX SPX + VIX Option Chains EOD 2010-01..2023-12 (0 USD, order #23824), 44 archives, staged read-only at `~/quant/data/raw/optionsdx/` (root CUTOFF/SHA256SUMS merge still pending for the human) |
| INFRA-A-000014 | `options_eod` now holds SPXO.SPX 11.6 M / SPXO.SPXW 17.0 M / VIXO.VIX 1.7 M / VIXO.VIXW 0.6 M rows (30.9 M kept, 0.5 M quarantined, 2.0 M withheld on the 2022-H2 overlap where historicaldata.net stays canonical); roots inferred (`root_inferred`); frozen judge 0c335a1 A 14/14 on the worktree; master 993c9cd rebuild reproduced snapshot 20163b17; suite 1395 passed; post-merge frozen audit A 14/14, B 13/13, C 12/12 |
| RSI-PANEL-003 | F3-000011 (event-spanning SPXW calendar, Londono–Samadi): KILL, no mechanism on 14 years (+3.5 bp of SPX over placebo, t 0.56; ex-2022 +10.6 t 2.21 but under 2× quoted costs 17.6 bp) |
| RSI-PANEL-004 | F3-000012 (short OTM VIX puts, HSST 6B): KILL — unhedged no mechanism (t −2.09); VX-hedged premium real post-2016 (+0.98 %/month, t 4.15) but the quoted half spread + VX daily hedge take it (net t −0.93), DD10 59 % |
| RSI-PANEL-005 | F2-000010 (option-implied ES basis timing, HMV 2023): KILL — the EOD basis is snapshot-asynchrony noise (34 % of its variance is the last-5-minute ES move; AR(1) 0.03; t −1.95 with the lag not distinguishable); calendar-spread bridge rejected |

**27 hypotheses closed (F1 4 / F2 10 / F3 13), 0 scored trials, N = 0.** Every card that the sweep-3 pool said the SPXW
or VIX-option data would unlock has now been debated and killed under pre-committed rules.

## What the 14-year EOD chains can and cannot support (data facts from the three debates and store.md)

Can: end-of-day quote-based lines on SPX, SPXW and VIX options (bid/ask/IV/greeks every session 2010-2023; coverage of
quoted strikes 95-99 % in all three cards); put–call-parity forwards and the option-implied r − q term structure
(F2-000010 helper, DF ≈ 1.00, residual 0.2-0.3 pt); ex-ante event IV gaps (Londono–Samadi replicates, t 5.4); monthly
VIX-option payoffs to the VRO (parity forward matches the VX settle, median 0.05 pt).

Cannot: anything that needs a synchronous intraday print (the "16:00" chain lags the ES 16:00 bar, slope 0.26 on the
last-5-minute move); overnight or weekend objects that need a Monday OPEN or 09:31 quote; trade volume (vendor volume
unreliable vs OPRA); open interest (absent); the 2024-25 era (sample ends 2023-12-29); SPX-root vs SPXW on third Fridays
before 2022-07 (inferred, unverifiable).

## Reopen map after this round

| card / clause | what it needs now | free? |
|---|---|---|
| C5 options-implied FOMC-uncertainty state (F2-000003 (b)) | the human's rubrics v2.2 D10 decision (`top5_rule: gaussian_null`, prepared judge-side, §9.30); data no longer blocks | yes (a signature + judge_sync) |
| C7 weekend weekly (F3-000008 (a)) and F3-OPT-H weeknight | Monday-open / 09:31 quotes (OptionsDX 30-min snapshots 3 USD/yr, or OPRA cbbo-1m) | no |
| C9 option-implied basis (F2-000010) | minute-synchronous SPX NBBO 2014..2025-06 (OPRA cbbo-1m, DATA-MEMO Q1/Q13) | no |
| F3-000012 successor | a cheaper pre-registered hedge rule (own card, budget 1) or sourced VX / VIX-option fees; INFRA-A/B VIXO pair before any scored trial | partly (the hedge-rule card is free) |
| F3-000011 successor | sourced conditioning variable + same-expiry wing + intraday/16:15 SPXW quotes 2010-21 | no |
| DiscountOptionData 149 / 245 USD (R-Costs-006) | adds roots + OI, but is EOD too: it fixes none of the synchronicity / open-quote needs above | — |

## Decision points for the human (none taken by the coordinator)

1. **Rubrics v2.2 D10** (the only free reopen that is a signature): edit `rubrics/rubric_d_strategy.yaml` D10 params to
   `{top5_max_frac: 0.25, min_positive_years_frac: 0.60, top5_rule: gaussian_null, top5_null_mult: 1.5}` + `version: "2.2"`,
   run judge_sync; the coordinator then opens the C5 panel. Not signing keeps C5 closed (player decision 2026-11-12).
2. **Spending**: the kills name intraday / open quotes, not more EOD data. Under "不花钱" nothing is bought.
3. **Phase 2 closure**: if the human wants to stop here, this note is the Phase 2 counterpart of
   `2026-11-13-phase1-negative-result.md` (27 closed, N = 0, ~0 USD spent in this round).

## Coordinator action under the standing autonomy

RESEARCH-SWEEP-004 (free, Researcher role, no data access): new mechanisms that the 14-year chains can falsify on EOD
quotes alone, clearing all 27 `do_not_retry_unless` clauses, plus the free F3-000012 hedge-rule successor and a refreshed
DATA-MEMO that prices exactly the quote data the reopen map names. No panel is opened before the sweep returns.

## Addendum (2026-11-15 09:00 PST): the sweep-4 round is also closed on owned data

RESEARCH-SWEEP-004 (merge da06b9d) produced five owned-data cards. Outcome: F3-000013 (last-day SPXW put premium, rank 1)
KILL no-mechanism (dollar-weighted +2 % of bid, t 0.47 / 0.31; m0 0.9; ledger 159); F3-000014 (VVIX → VX, Stage 1)
KILL (gate short into 4/4 spikes; t −0.02; equity beta; ledger 158); F3-OPT-J not a reopen of F3-000008 and the
close-to-close probe says the Monday-open windows (D1, ≈ 36 USD) are not worth buying (spreads take 69–98 % of the decay);
F3-OPT-K dropped by the F3-000013 panel (as specified it buys the rich wing and sells the flat leg, G2 net t −2.35);
F3-OPT-M closed by arithmetic (both F3-000012 routes); F4-D/E have no live base card. **29 hypotheses closed
(F1 4 / F2 10 / F3 15), 0 scored trials, N = 0, 0 USD spent.** The coordinator opens no further panel on owned data.

One successor is recorded, not debated: F3-OPT-O′ (the deep band [0.95, 0.98) of the same last-day construction,
+47 % of bid, t 3.64, m0 4.28, 13 of 14 years, but found as a second look on the same data, DD10 16.2 %, top-5 share 33 %,
t 1.27 after 2022-05). It needs the 2024-25 SPXW EOD leg before any debate (DiscountOptionData 2020-25 bundle, 149 USD,
R-Costs-006) — a human purchase decision, declined by default under "不花钱".

Human decision points now: (1) rubrics v2.2 D10 (opens C5, free); (2) F3-OPT-O′: buy the 149 USD 2024-25 leg or not;
(3) Phase 2 closure as a negative result (this note), or a new direction (new mechanisms need data the kills name).

## User decision (2026-11-15 ~09:30 PST): "执行全部，不花钱"

Executed by the coordinator: (1) rubrics v2.2 D10 (`top5_rule: gaussian_null`, `top5_null_mult: 1.5`) edited in the
judge dev repo — the freeze still needs the human's `judge_sync`; (2) the raw-store CUTOFF side entries merged into the
root CUTOFF.json / SHA256SUMS; (3) C5 opened as RSI-PANEL-008 → F2-000011 under the v2.2 D10 line (both verdicts reported);
(4) INFRA-B-000010 costs-1.4.0 with the sourced fees dispatched. Not executed: the 149 USD 2024-25 SPXW leg for F3-OPT-O′
(no spending). Phase 2 continues on free work; this note remains the record of the two negative rounds.
