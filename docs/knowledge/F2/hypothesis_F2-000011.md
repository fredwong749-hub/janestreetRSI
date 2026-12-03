# Hypothesis card F2-000011 (R1 committed 02f3996 BEFORE any store number; verdict added after debate 11, 2026-11-15)

**Status: KILLED in debate (R5, 0 trials spent; `killed/F2-000011.md`).** Numbers: `scripts/f2_000011_gate.py` →
`scripts/f2_000011_gate_out.md` (928fbf7). The 8 fields below are the R1 text, unchanged.

Task RSI-PANEL-008 (run run_e17ea14a45fa), sweep-3 C5. Successor of `killed/F2-000003.md` under its do_not_retry_unless
(a)(b)(c). NOT a trial: no ledger slot, no score. Every PnL figure that will follow is an UNVALIDATED Store.as_of
stand-in (iron rule 6). Debate record: `debate_2026-11-15_F2-000011.md`; raw statements `debate_parts/d11_*.md`.

## How this card meets F2-000003's reopen clause

- **(a) the uncertainty state is the CANDIDATE.** The only book is the gated one: long ES over F2-000003's G0 window on
  meetings whose SPXW options-implied event gap is high. The gate's constants (N = 8 meetings, strict ">" median,
  the expiry-selection bounds below) are fixed here. The VIX(t−2) gate of F2-000003 G2 is the CONTROL the state must beat
  (K3), not a GRID member. The beta bound is required on the gated meetings only.
- **(b) D10.** The human adopted rubrics v2.2 D10 on 2026-11-15 (`top5_rule: gaussian_null`, `top5_null_mult: 1.5`;
  committed in the judge dev repo, freeze pending judge_sync). The arithmetic for this book is in `expected_rubric_move`.
  The v2.1 fixed-25 % verdict is reported next to it.
- **(c) drawdown at the whole-series 10 % rescale.** The argument is in `expected_rubric_move` (D9). It comes before any
  number.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F2-000011. Pre-FOMC drift gated on an options-implied FOMC-uncertainty state. Hold long 1 ES.c.0 over
F2-000003's G0 window only when the SPXW ex-ante event gap of the meeting, read from the last 16:00 snapshot that is visible
before entry, is above the median of the previous 8 measured meetings. Flat on all other minutes.

**mechanism:** a premium for heightened uncertainty about the announcement, resolved before the release. Hu, Pan, Wang &
Zhu (NBER WP 25817 rev. 2020 / JFE 145(3) 2022; PRIMARY, full text, R-Papers-004) give a model and evidence. The S&P 500
futures return from the prior 16:00 to 5 minutes before an FOMC release is 27.14 bp (t 5.95, n 190, 1994-09..2018-05).
It is larger when uncertainty rose beforehand: a one-sd rise in VIX over days −3..−1 adds +9.15 bp. Lucca & Moench
(JF 70(1) 2015; SR 512 Table 8; PRIMARY) find that VIX two days before adds +31 bp per sd (1994–2011). Both conditioning
variables are aggregate 30-day vol. Neither isolates uncertainty about this meeting. Londono & Samadi (FRB IFDP 1376,
2023; PRIMARY, R-Papers-024) show that SPX options whose expiry spans an FOMC release are priced higher than neighbouring
expiries: ATM IV +134 bp and ex-ante VRP +63 bp, 2017-01..2023-05. This price is the market's own meeting-specific
uncertainty. The repo's F3-000011 replicated it on this store with the forward vol of the release-spanning interval,
event − placebo: +4.24 vol pts (t 5.40) over 14 years, FOMC +4.55 (`killed/F3-000011.md`, UNVALIDATED store evidence).

The hypothesis: in HPWZ's model the drift is the compensation for exactly the uncertainty that the event gap prices.
Meetings with a high gap should therefore carry the drift, and low-gap meetings should not. The card's counterparty is
unidentified, as in F2-000003 (R2 (c) there): a premium hypothesis, not a flow story. A sell-side argument is not
claimed. Diagnostics, not mechanism: the in-window VIX fall; the press-conference split.

State definition (pre-registered; it reuses F3-000011's `quad()` parity-forward / strike rule and its Black-76
`implied_vol`, `docs/knowledge/F3/scripts/f3_000011_calendar.py`, commit edef5e2; the event-minus-neighbour construction
is the per-meeting form of Londono–Samadi's "spanning vs neighbouring expiry" comparison):

1. Snapshot session s = the latest session before d−1 with an SPXW chain in `options_eod` (normally d−2). Its rows have
   `available_ts` = s + 1 day 00:00:01 UTC (store.md INFRA-A-000014, ASSUMED). That is 20:00 or 19:00 ET on s, before the
   entry fill at 14:01 ET on d−1. The d−1 snapshot (16:00 ET d−1) comes after the entry, so **the gap at D−2 is needed**.
   The script reads with `as_of(entry_ts_utc)` and asserts `available_ts ≤ entry_ts`. If s is more than 3 sessions before
   d−1, the state is unknown.
2. E2 = the first SPXW expiry ≥ D (the decision date) with ≤ 10 NYSE sessions in (s, E2]. E3 = the first SPXW expiry
   with 3 ≤ n(E2, E3] ≤ 10 sessions. SPXW only: it is PM-settled and it is the series partition the brief allows. On a
   third Friday OptionsDX carries only the SPX AM chain, so E2 then moves to the next SPXW expiry.
3. K = the strike nearest E3's parity forward with two-sided C/P mids for both expiries within ±3 % of the SPX close
   (F3-000011 `quad(s, E2, E3)` unchanged). σ2 and σ3 are the mean of the C and P Black-76 IVs at the chain's own parity
   forwards, with τ = calendar days/365 (F3-000011 `ivs()`). Neither the ES nor the SPX print enters the state.
4. Total variances V2 = σ2²τ2 and V3 = σ3²τ3; forward variance V23 = V3 − V2 (≤ 0 ⇒ unknown). Ordinary per-session
   variance v_o = V23 / n(E2, E3]. Event excess x = V2 − n(s, E2]·v_o.
   **gap = 100·[√(252·max(v_o + x, 0)) − √(252·v_o)]**, in vol points: the implied vol of the release session minus the
   implied vol of an ordinary session, both from the same snapshot.
5. Gate G(m) = 1 iff gap(m) > the median of gap over the previous 8 FOMC meetings with a known gap (meetings from
   2010-01 count as history). An unknown gap, or fewer than 8 priors, gives 0 (flat). Constants: N = 8 (one year of
   scheduled meetings, the meeting-count analogue of F2-000003's 252-session VIX median), strict ">", the 10- and 3-session
   expiry bounds. Nothing is fitted.

**exact_change (ONE candidate):** `src/strategies/f2_event/` as F2-000003's plan (target p* = +lots iff 120 s <
event_ts(next scheduled decision) − now ≤ 86,400 s **and** the registered feature `fomc_event_gap_gate` = 1 for that
decision, else 0). The window is exactly F2-000003's G0, bar-to-bar. The BUY is signalled on bar m−1 of d−1 and filled at
the open of bar m+1 (14:01 ET; 14:16 and 12:31 ET in the 14:15 and 12:30 eras). The SELL is signalled on bar m−3 of d and
filled at the open of bar m−1 (13:59 ET). The book holds overnight across d−1's settlement, so there are two in-market
days per gated meeting. The new feature would read `options_eod` SPXW through `ctx.as_of`. It is proposed, not
implemented: no `src/` or `features/` edit is made in this task. GRID: n_configs 1 (the candidate). Controls, not GRID:
C1 = the VIX(t−2) ≥ trailing-252-median gate (F2-000003 G2), C0 = all meetings ungated (F2-000003 G0 on the same
sample). tail_hedge: none; the in-market D9 line is the test.

**sample:** ES.c.0 1-minute bars 2010-06-07..2023-12-29, because the state ends with `options_eod` 2023-12. Scheduled FOMC
decisions in this window: **108** (F2-000008's count from `macro_events`, f2_state_panel_coverage_out.txt; R3 recounts).
The first 5 (2010-06-23..2010-12-14) are warm-up: fewer than 8 measured priors, given options from 2010-01-04 and
meetings 2010-01-27 / 03-16 / 04-28. That leaves ≈ 103 eligible, and the gate selects ≈ half (≈ 51, ≈ 4/yr). Sub-samples:
**2010-2023 whole**; **2016-01..2023-12** (63 meetings; the era where F2-000003 found the drift: 2016–25 22.3 bp, t 2.80);
**ex-2020** (2020 has 7 scheduled decisions; the 03-18 row is absent).

**expected_rubric_move (arithmetic before any number):**
- *Costs* (costs-1.3.0; the ES block is unchanged since 1.0.0): both fills rth_mid, $6.25 + $2.33 fees + ≈ $2.50 impact
  = $11.08 per side, $22.16 per round trip. At ≈ 4 gated meetings a year that is ≈ $89/yr/lot at 1×, against F2-000003
  G2's $2,265/yr gross. Not binding.
- *D6 / Sharpe.* The judge window is 2010-06..2025-06 (15.07 yr), and the state is undefined for 2024-01..2025-06, so a
  scored run is flat for 1.5 years. Zero-padding scales SR by √(13.56/15.07) = 0.949. To clear D6's 0.773 the stand-in on
  2010-06..2023-12 needs **net SR ≥ 0.815**. That is ≈ 0.42 window-sd per gated meeting at 4 a year. F2-000003 G2 had
  30.1 / 74.6 = 0.40 and net SR 0.76. The gap gate has to select better than the VIX gate did, or the card fails D6.
- *D9, drawdown argument (c).* After the whole-series rescale to 10 % a year, a book with ≈ 52 windows in 13.56 years has
  per-window sd = 10 % · √(13.56/52) ≈ **5.1 % of equity**. The rescale factor is k ≈ 30–35 lots per $1M (F2-000003: 30.5
  for G0, 34.7 for G2). One −3 % ES morning costs 9–10 % of equity, and DD ≤ 15 % is ≈ 3 window-sds. Gaussian simulation
  of this book (2 active days per window, 4,000 paths, seed 0, `scripts/f2_000011_r1_arith.py` → `_out.md`, no store data) gives:

  | per-window SR | ann. SR | median DD10 | P(DD10 > 15 %) | null top-5 median | v2.2 line |
  |---|---|---|---|---|---|
  | 0.3 | 0.58 | 19.4 % | 0.77 | 50 % | 75 % |
  | 0.4 | 0.76 | 16.5 % | 0.61 | 39 % | 59 % |
  | 0.5 | 0.92 | 14.1 % | 0.43 | 33 % | 49 % |
  | 0.6 | 1.09 | 12.2 % | 0.28 | 28 % | 42 % |

  At the D6-binding Sharpe (≈ 0.82) a symmetric book fails DD about half the time. The card's case for passing rests on
  two things. (i) The positive skew of the window measured in F2-000003: active-day skew +1.6 for G0 and G2, with the
  losses coming one decision morning at a time (worst G2 day 2024-04-30 at −7.4 % of rescaled equity). (ii) The gate
  selects high-uncertainty meetings, which carry larger means and larger sds. Since the rescale is in sd units, only the
  mean/sd ratio matters, and F2-000003 G2 showed DD 9.6 % at SR 0.76. The book is flat by construction in 2020-03 (no
  scheduled decision) and in 2025-04 (outside the state's sample). These are F2-000007's calendar-long killers. If the
  gated book's DD10 > 15 %, the card dies on K5. No hedge is proposed.
- *D10 under v2.2.* The book has ≈ 103 active days (> 40), so the Gaussian rule applies. With a per-window SR of 0.4–0.5,
  the null median top-5 share is ≈ 33–40 % and the line is max(25 %, 1.5 × null) ≈ 49–59 %. F2-000003 G2 showed 54 % with
  118 active days, a pass under v2.2 at its own null and a fail under the fixed 25 %. Expectation: **v2.2 PASS likely,
  fixed FAIL certain** (25 % is below even the Gaussian median at any reachable Sharpe). Positive years: F2-000003 G2 had
  11/16, with the 0-active years 2012 and 2017 counted as not positive. The gap gate also has years with ≈ 2–6 meetings,
  so ≥ 60 % (≥ 9 of 14) is at risk.
- *Beta.* Long-only on 3–4 % of days, β ≈ 0.01 lots. Mechanical, reported only (F2-000003 lesson (a)).
- Nothing moves to PASS on the judge; no trial is requested; the scored gate needs the v2.2 freeze (judge_sync) and an
  `options_eod` extension past 2023-12, or the 1.5-year flat stretch is accepted.

**falsification (owned by the Critic's R2; the Proposer pre-commits to):** KILL unless the gated window return has NW t ≥ 2
on 2010–2023 and on 2016–2023, and the gated − ungated difference has t ≥ 2. The state must add to the calendar and must
beat the VIX(t−2) gate. If the gap gate does no better than the VIX gate, the card is F2-000003 G2 under another name,
and that is a KILL.

**cost_version:** costs-1.3.0 (configs/costs.yaml; ES block unchanged since 1.0.0).

**budget:** 1 (one candidate, no GRID); 0 spent; none requested.

**prior_art:**
- `killed/F2-000003.md`, quoted: "do_not_retry_unless: (a) the card is re-keyed to the uncertainty state as the CANDIDATE
  (not an alternative), with the gate's constants pre-registered and the beta bound required on the gated meetings only,
  AND (b) the judge side has ruled on D10's top-5 line for sparse books … AND (c) a drawdown argument at the whole-series
  10 % rescale (k ≈ 30) is given before debate." Its G2 result (VIX(t−2) ≥ trailing-252 median: 30.1 bp, t 2.87, n 59;
  net SR 0.76; DD 9.6 %; top-5 54 %) is the control this card must beat. Its window decomposition (decision-day morning
  18.0 bp, t 2.55; pre-day afternoon 0.8 bp) is kept as a diagnostic.
- `killed/F2-000007.md` bound (ii), quoted: "a conditional long-ES successor needs a state that is flat in 2020-03 and
  2025-04 or a tagged hedge, not a calendar". This book is flat in both: there is no 2020-03 scheduled row, and 2025 is
  outside the state.
- `killed/F2-000008.md` bound (ii), quoted: "the FOMC calendar outside the decision-day morning is closed for F2 on free
  evidence". This card trades only F2-000003's window. It signs no post-decision position and does not use
  `macro_surprises`.
- `killed/F3-000011.md`, reusable evidence, quoted: "the Londono-Samadi ex-ante gap replicates on 14 years (forward vol of
  the spanning interval, event - placebo +4.24 vol pts, t 5.40; ex-2022 +2.87, t 4.24; FOMC +4.55, CPI +3.66) - the
  premium is priced and the release move takes it back". F3-000011 sold that premium and died. This card uses the same
  price as a state for a delta-one ES position.
- Nearest dead: F2-000003 G2. The difference is the state variable: a meeting-specific options price instead of 30-day VIX.
  K3 tests whether this difference carries any information.

## Data honesty (declared before numbers)

- `options_eod` OptionsDX quotes are a 16:00 ET snapshot and lag the 16:00 ES print (F2-000010: 34 % of the basis
  variance was the last-5-minute ES move). The gap is a difference of two implied vols from the same snapshot, each at
  its own chain's parity forward, so a common underlying lag cancels to first order. No ES or SPX print enters it.
- 2022-07-01..12-30 rows are historicaldata.net 16:15 closing quotes, not OptionsDX 16:00. Four meetings fall on this
  seam (2022-07-27, 09-21, 11-02, 12-14); R3 reports their gaps and a K1 line excluding them.
- Pre-2016 SPXW lists Fridays and month-ends only. E2 is then 2–9 sessions after D and n(s, E2] is larger, so the
  per-session decomposition does the work. Meetings with no usable E2/E3 pair are counted and stay flat. The vendor
  misses 35 SPX sessions 2010–2023, and the third-Friday PM series is absent (only the AM chain is held).
- Vendor `volume` and `close` (stale LAST) are not used, and there is no open interest.

## Verdict

KILL by the Critic's pre-committed rule (R2 192b73c), 6 of 17 clauses true, unanimous. The gap gate selects drift
meetings: gated 29.2 bp (t 2.24) on 2010–23 and 45.5 bp (t 3.33) on 2016–23; the gated beta bound passes (t 2.69 / 3.48).
The card fails on:
- the VIX(t−2) control: encompassing b_G t 1.63; gated mean 29.2 < 37.9 bp;
- ex-2020 robustness: t 1.90;
- gated − ungated: t 1.82;
- D6: net SR 0.78 < 0.815;
- positive years: 8/14.

Under v2.2 the D10 top-5 line passes (58.1 % vs 60.6 %); the fixed 25 % fails. DD10 is 13.1 % and ES97.5(active) is
1.31 σ: both pass. No SUBMIT payload is produced.
