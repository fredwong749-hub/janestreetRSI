# F2 family knowledge (Event: intraday momentum / reversal around vol events: the open, scheduled releases, expiry days, month ends)

Family F2 per docs/04 §5 item 2. Tradable set: ES futures (1-minute bars) and VX futures (daily only); no SPX options,
no intraday VX/VIX. Since 2026-11-12 the store holds the macro release calendar `macro_events` (FOMC / CPI / NFP dates
and times, INFRA-A-000005; dates only, no outcomes), the Bauer–Swanson FOMC surprises `macro_surprises` (MPS.FOMC, 108 scheduled
decisions 2010-06..2023-12 in the ES window, visible 15:00 ET; INFRA-A-000007) and the CFTC TFF positioning `positioning_weekly`
(CFTC.ES / ES_CONS / VX, Tuesday positions visible from the Friday 15:30 ET release; INFRA-A-000007); any other external series is
still new data under DATA.md rule 3. Family budget 25 scored trials (docs/08 §4); each hypothesis defaults to 3. This directory is the
family's Knowledge Forest slice (docs/07 §7.3): hypothesis cards, debate records, falsification scripts and the
failure library. Nothing here is a score; scores come only from the frozen evaluator. All PnL mentioned anywhere in
this directory is UNVALIDATED (Store.as_of stand-ins, not engine runs) and stays so until Rubrics A/B/C show full marks
on the frozen judge and a candidate is pre-registered.

## Layout

| path | content |
|---|---|
| `panel_brief_<date>.md` | the shared brief given to the Proposer and Critic subagents (rules, data, engine, costs, rubric, contract) |
| `hypothesis_<id>.md` | the hypothesis card (docs/07 §3.2, 8 fields) plus the implementation plan mapped to the judge's Rubric D player contract |
| `debate_<date>_<id>.md` | the debate record: R1 Proposer, R2 Critic, R3 Lead falsification + verdict, sources with grades (`debate_parts/` holds the raw statements) |
| `scripts/` | falsification scripts (read ONLY via `Store.as_of`; never a backtest; never under `src/`) and their output files; `f2_lib.py` is the shared plumbing, `f2_panel_build.py` the intraday per-session panel, `f2_daily_panel.py` the daily month-end panel, `f2_macro_panel.py` the macro-event panel (FOMC / CPI / NFP minute columns; coverage in `f2_macro_panel_coverage_out.txt`), `f2_000005_r1_cost.py` the 24 × era hourly clock table of ES fill-to-fill returns (reduces the 5.2 M-row bar frame to 28 per-day fill prices before any statistic; 4.4 GB peak), `f2_000006_falsify.py` the per-contract reader of the dated `ES.F.<expiry>` table (one contract at a time through a fresh Store, reduced to the event/control dates; 0.71 GB peak), `f2_000007_falsify.py` the FOMC-cycle weekday counter on the daily panel (5.3 GB peak), `f2_state_panel.py` the daily panel plus the INFRA-A-000007 tables (`macro_surprises` decision-day 15:01 fills; `positioning_weekly` with the `signal_asof` accessor that uses `available_ts` only; coverage in `f2_state_panel_coverage_out.txt`), `f2_000008_falsify.py` the post-FOMC surprise-signed event book, `f2_000009_falsify.py` the CFTC positioning state book (both 5.3 GB peak) |
| `killed/<id>.md` | failure-library entry, one file per killed hypothesis (format below, identical to F1/F3) |

## Failure-library entry format (`killed/<id>.md`)

Every killed hypothesis gets exactly one file. Proposers must search this directory, `docs/knowledge/F1/killed/`,
`docs/knowledge/F3/killed/` and the ledger families before any new card; a card that cannot name the nearest dead
hypothesis and say how it differs may not be submitted (docs/07 §3.2 `prior_art`, §3.3 rule 2).

```
id: F2-00000N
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

## Data and engine facts every F2 card must respect (verified 2026-11-12 through Store.as_of and docs/infra)

- ES.c.0 1-minute 2010-06-07..2025-06-30 (rth 390 bars/day, eth overnight; 61 s ASSUMED delay); 3,692 full sessions
  with ES RTH bars in the window; 31 NYSE early closes (last RTH bar 12:59 ET); 67 sessions with no ES RTH bars (the
  quarterly expiry Fridays, when the series holds the expiring contract that stops at the 09:30 ET SOQ, and holidays).
- The Databento ES.c.0 vendor roll is on the Monday after the quarterly expiry Friday (61 rolls, all 3 (59) or 4 (2)
  days after expiry); relative to the month end it lands on T−9..T−4, i.e. inside any "last two weeks of the quarter"
  window. A position held across it pays two costed roll legs (engine 'Rolls').
- SPX 1-minute RTH 2008-01-02..2025-06-30 (391 bars incl. the 16:00 closing print; 211 on early closes), no roll:
  use it for any return that spans the previous close.
- Fill rule: a signal on bar k fills at the open of bar k+2 (61 s delay + latency 1 bar); the 15:31, 15:46, 15:59 ET
  RTH labels and the 16:00 ET eth label exist on every usable session. Costs per ES contract-side at 1× (ASSUMED):
  half spread $12.50 (rth_open / eth), $6.25 (rth_mid), $9.375 (rth_close); fees $2.33; sqrt impact ≈ $2.50 for 1 lot.
  A 1-lot round trip is ≈ $28–31, i.e. 5.6 bp of notional in 2010 ($54k) and 1.0 bp in 2025 ($292k).
- Event calendars: `src/etl/sessions.py` (NYSE days, early closes, ES quarterly expiry, VX monthly expiry, month/quarter
  ends derived from the trading-day index) and, since 2026-11-12, the canonical table `macro_events` (MACRO.FOMC /
  MACRO.CPI / MACRO.NFP; `event_ts`, `time_et`, `scheduled`, `reference_period`; scheduled rows visible 60 calendar days
  ahead, the 7 unscheduled FOMC statements only from the statement itself; registered feature `days_to_next_fomc`).
  In the ES window: 120 scheduled FOMC decisions (14:15 ET to early 2013, 12:30 on the 8 press-conference meetings of
  2011–12, 14:00 since; none on an early close, an expiry Friday or a roll-in day; 10 coincide with CPI days), 179 CPI
  days (5 on expiry Fridays, no ES RTH bars), 176 NFP days (172 Fridays; the 5 Good-Friday releases are outside the
  NYSE-day panel). The ES 08:29–08:33 ETH bars exist on 3,783 of 3,790 sessions; the eve-18:02 → 08:26 overnight pair
  on 3,745. Databento VX.c.n daily rows carry `close`, their `settle` column is null.

## Index

| id | status | title | record |
|---|---|---|---|
| F2-000001 | KILLED (debate R3, 0 trials; forecast-fails + cost-dominated) | ES last-half-hour timing on sign(SPX prev close → 15:29), top-tercile opening-vol gate; mechanism: intraday momentum paid by short-gamma dealers / LETF rebalancing | `hypothesis_F2-000001.md`, `debate_2026-11-12_F2-000001.md`, `killed/F2-000001.md` |
| F2-000002 | KILLED (debate 2 R3, 0 trials; forecast-fails + D9-tail + mostly-beta) | ES month-end liquidity cycle: short T-8..T-4, long T-3..T-1 (Etula et al. 2020 "Dash for Cash"), calendar-only | `hypothesis_F2-000002.md`, `debate_2026-11-12_F2-000002.md`, `killed/F2-000002.md` |
| F2-000003 | KILLED by rule (debate 3 R3, 0 trials; forecast-fails on the full-sample beta line + D2/D6-below-gate + D10-concentration + D9-drawdown; the drift is PRESENT 2016–25, absent 2010–15; the VIX-gated variant missed by 2 lines) | Pre-FOMC announcement drift (Lucca & Moench 2015): long ES in the 24 h before each scheduled decision from `macro_events`, flat otherwise | `hypothesis_F2-000003.md`, `debate_2026-11-12_F2-000003.md`, `killed/F2-000003.md` |
| F2-000004 | KILLED (debate 4 R3, 0 trials, 13/13 lines; no-mechanism + D9-tail) | Pre-NFP overnight premium (Hu–Pan–Wang–Zhu 2022): long ES from the eve's Globex open to 08:26 ET before the print, flat otherwise; CPI nights as placebo | `hypothesis_F2-000004.md`, `debate_2026-11-12_F2-000004.md`, `killed/F2-000004.md` |
| F2-000005 | KILLED in R1 on the cost bound (debate 5, 0 trials, no Critic round; cost-dominated: 0.57 bp per round trip vs 2.10 bp cost on 2014–25) | Daily-active overnight-drift windows on ES (Boyarchenko–Larsen–Whelan, FRBNY SR 917): long 02:01 → 03:01 ET, short 09:01 → 10:01 ET, flat otherwise; +3 h shifted windows as control | `hypothesis_F2-000005.md`, `debate_2026-11-12_F2-000005.md`, `killed/F2-000005.md`, `scripts/f2_000005_r1_cost_out.md` |
| F2-000006 | KILLED (debate 6 R3, 0 trials; forecast-fails + cost-dominated + D9-tail + D10-concentration; the published night leg is absent on ES after 2013: 1.6 bp vs 1.9 bp control, two-leg 7.4 bp/event on 2014–25 vs 32 bp on 2010–13) | ES third-Friday SOQ price spike (Baltussen, Terstegge & Whelan 2024): two-leg book on the dated ES contracts, long eve 16:00 → 09:30 open, short 09:30 → 12:00; next contract on quarterly Fridays | `hypothesis_F2-000006.md`, `debate_2026-11-12_F2-000006.md`, `killed/F2-000006.md`, `scripts/f2_000006_falsify_out.md` |
| F2-000007 | KILLED (debate 7 R3, 0 trials; forecast-fails + mostly-beta + D9-tail; the even-week premium is in ES 2010–16 (+10.9 bp/day, t 2.2) and reversed 2017–25 (−9.3 bp/day, t −1.8); β 0.48, α ≈ 0; DD 27.5 %) | FOMC-cycle even weeks (Cieslak, Morse & Vissing-Jorgensen 2019): long ES.c.0 in weeks 0/2/4/6 of cycle time from `macro_events`, flat in odd weeks | `hypothesis_F2-000007.md`, `debate_2026-11-12_F2-000007.md`, `killed/F2-000007.md`, `scripts/f2_000007_falsify_out.md` |
| F2-000008 | KILLED (debate 8 R3, 0 trials, 11/12 lines; no-mechanism + mostly-beta + D9-tail; the post-decision differential is +20 bp (t 0.28) vs a published +146 bp; the signed rule −27 bp/event; the unsigned window is the equity drift (+75 bp, t 2.8, β 0.40); 73 % short ⇒ DD 77 %) | Post-FOMC monetary momentum (Neuhierl & Weber 2018): −sign(Bauer–Swanson mps) × ES.c.0 from the 15:01 fill on the decision day to day +15, from `macro_surprises` | `hypothesis_F2-000008.md`, `debate_2026-11-12_F2-000008.md`, `killed/F2-000008.md`, `scripts/f2_000008_falsify_out.md` |
| F2-000009 | KILLED (debate 9 R3, 0 trials, 9/11 lines; forecast-fails + D9-tail + D10-concentration; dealer z → next-week ES +6.8 bp/sd, t 1.0 (published cross-index +6.1, t 3.5); 4-week-lagged state indistinguishable (t 0.8); −1.8 bp per round trip; DD 52 %, short 237 days of 2024) | Weekly ES timing on CFTC dealer net-positioning extremes (Hazelkorn, Moskowitz & Vasudevan 2023): 104-report z of dealer net/OI from `positioning_weekly` at the Friday release, ±1 lot at |z| ≥ 1 | `hypothesis_F2-000009.md`, `debate_2026-11-12_F2-000009.md`, `killed/F2-000009.md`, `scripts/f2_000009_falsify_out.md` |
| F2-000010 | KILLED (debate 10 R3, 0 trials; forecast-fails + bridge-rejected; option-implied basis → next-week ES.F −27.4 bp per bp/week, t −1.95 on 2014–23 (ex-2022-H2 −1.67); lag-1 not distinguishable (t(b − c) −0.82); state AR(1) 0.03, 34 % of its variance is the last-5-minute ES move; calendar-spread bridge = option r − q (G0 agreement 0.10)) | Weekly ES timing on the option-implied futures basis (Hazelkorn, Moskowitz & Vasudevan 2023): ES.F − put–call-parity forward of the same-expiry SPX AM chain (OptionsDX EOD, 2010–2023), 52-week z, ±1 lot at \|z\| ≥ 1 | `hypothesis_F2-000010.md`, `debate_2026-11-15_F2-000010.md`, `killed/F2-000010.md`, `scripts/f2_000010_basis_out.md` |
| F2-000011 | KILLED (debate 11 R5, 0 trials, 6/17 clauses; forecast-fails + D6-below-gate + D10 positive years; the SPXW event-IV gap gate selects drift meetings (gated 29.2 bp t 2.24, 2016–23 45.5 bp t 3.33, ungated 2.4 bp) but not better than VIX(t−2): encompassing b_G t 1.63 vs b_V t 3.60, gated mean 29.2 < 37.9 bp; ex-2020 t 1.90; net SR 0.78 < 0.815; 8/14 positive years; D10 v2.2 PASS (58 % vs 61 %), fixed FAIL; DD10 13.1 %) | Pre-FOMC drift gated on an options-implied FOMC-uncertainty state (F2-000003 successor): long ES over F2-000003's window only when the d−2 SPXW event gap (release-session implied vol − ordinary-session vol) exceeds its trailing-8-meeting median | `hypothesis_F2-000011.md`, `debate_2026-11-15_F2-000011.md`, `killed/F2-000011.md`, `scripts/f2_000011_gate_out.md` |

## Family status (2026-11-15, after debate 11): eleven F2 mechanisms closed on free evidence, 0 trials spent; the options-implied FOMC-uncertainty state (sweep-3 C5) does not beat VIX

**After debate 11** (task RSI-PANEL-008; record `debate_2026-11-15_F2-000011.md`; Red Team P3 process: R1 02f3996,
Critic rules 192b73c, R3 run 928fbf7). INFRA-A-000014's SPXW grid and the human's 2026-11-15 adoption of D10 v2.2
together lifted both blocks on F2-000003's reopen clause, so the clause was tested as written.

The candidate trades F2-000003's window, but only on meetings whose ex-ante SPXW event gap is high. The gap is the
release session's implied vol minus an ordinary session's, from the d−2 16:00 snapshot, using F3-000011's
parity-forward/IV machinery. The gate is above the trailing-8-meeting median, and the beta bound is required on gated
meetings only.

Coverage (108 decisions 2010-06..2023-12; 96 with a gap; 88 eligible; 46 gated) and the gated beta bound (δ t 2.69 /
3.48) pass. The state does pick drift meetings: gated 29.2 bp (t 2.24) against ungated 2.4 bp, and 45.5 bp (t 3.33) on
2016–23. But it loses to the control it was meant to replace:
- the VIX(t−2) gate on the same 88 meetings averages 37.9 bp (t 3.18);
- in the encompassing regression b_G has t 1.63 against b_V's t 3.60 (b_G t 2.60 on 2016+ only, a post-hoc split);
- ex-2020 t is 1.90, and gated − ungated t is 1.82.

Three findings outlive the card:
1. Under v2.2 the top-5 line no longer kills gated pre-FOMC books: candidate 58 % vs a 61 % line, VIX book 58 % vs 61 %;
   the fixed 25 % still fails.
2. Clause (c) is answered: positive active-day skew (+1.7) keeps gated books at DD10 8–13 % and ES97.5(active)
   1.2–1.3 σ. The ungated book is 18.9 %.
3. **The binding line for every gated pre-FOMC book is now D6.** Net SR is ≈ 0.78 for both gates on 2010–23, against
   0.773, or 0.815 once the stateless 2024-01..2025-06 is zero-padded. The positive-year count binds when gating leaves
   whole years flat.

F2-000003 G2 (the VIX gate on 2010–25) would, under v2.2, fail only net SR 0.76 vs 0.773. It stays killed by its own
pre-committed rule; whether a near-duplicate of a killed GRID member may be re-registered is a human/Orchestrator
decision, flagged, not taken here.

Reopen needs SPXW EOD for 2024-01 onward (fresh meetings for the unchanged gate) or intraday SPXW for a trading-time event
variance. A 2016+-only or weekend-corrected re-run on the same data is a duplicate.

Reusable: the per-meeting event-gap table (96 meetings) and the gap ↔ drift slope (17.6 bp/sd, t 2.97; corr with VIX(t−2)
0.27). Free evidence for F2 is again exhausted; the Lead's recommendation to close F2 debates until new data arrives
stands.

### Previous status (2026-11-15, after debate 10): ten F2 mechanisms closed on free evidence, 0 trials spent; the option-implied basis (sweep-3 C9) is dead on the EOD chains

**After debate 10** (task RSI-PANEL-005; record `debate_2026-11-15_F2-000010.md`; Red Team P3 process: R1 9a25e99, Critic
rules f4c933d, R3 run 4233c0a). INFRA-A-000014 removed C9's data block (synchronous call and put quotes on every session
2010–2023), so the F2-000009 reopen clause was tested directly: b = ES.F − the put–call-parity forward of the same-expiry
SPX AM chain at the 16:00 snapshot, in bp of spot per week to expiry. Coverage is fine (K0 0.962; median 22 two-sided pairs
within ±2 %; DF ≈ 1.00; residual 0.25 pt), and the next-week ES.F return carries the paper's sign beyond the −1 convergence
floor, but the clause is missed: −27.4 bp per bp/week, t −1.95 on 2014–23 (ex-2022-H2 −1.67; 2018–23 −1.92), lag-1 not
distinguishable (t(b − c) −0.82). The measured state is not the paper's persistent liquidity state: AR(1) 0.03, mean ≈ 0
until 2021 and ≈ +1.1 bp (futures rich) in 2022–23, and 34 % of its variance is the ES move over the last five minutes
(the OptionsDX "16:00" chain lags the ES print; slope 0.26, t 8.2); its 4-week mean has t −0.91. The ES calendar-spread bridge
for 2024–25 is the option-implied r − q (corr 0.994), not a basis (G0 sign agreement 0.10), so the 2024 path is unobservable
from the store. Episodes are short (G0 1.2 weeks, max 4): F2-000009's regime-bet bound is not the failure mode here; noise
is. Constraints added: **EOD-basis bound** — no weekly ES card on an `options_eod`-based parity basis (any unit / window /
band / grid); **bridge bound** — the ES calendar spread is not a liquidity state until a daily rate series 2010–25 is in the
store (rule 3). Reopen needs minute-synchronous SPX option quotes on every session from 2014 and through 2025-06 (OPRA
cbbo-1m, DATA-MEMO Q1/Q13, paid) with the slow basis component at t ≤ −2, or the full benchmark basis as its own R1.
Reusable: the parity-forward helper and the option-implied r − q term structure (`scripts/f2_000010_basis.py`), and the
measured 16:00 snapshot lag of OptionsDX against ES (every intraday-synchronous use of `options_eod` must correct for it).
What is left on free evidence for F2: still nothing; the Lead's recommendation to close F2 debates until new data arrives
stands.

### Previous status (2026-11-12, after debates 8 and 9): nine F2 mechanisms closed on free evidence, 0 trials spent; both NEEDS-DATA leads of the research sweep are dead on the new tables

Debates 8 and 9 (F2-PANEL-005; records `debate_2026-11-12_F2-000008.md`, `debate_2026-11-12_F2-000009.md`; Red Team P3
process: R1 cards 8e70085, Critic rules e7cdd08, R3 runs 2accff5) tested the two leads that INFRA-A-000007 unblocked and
killed both by their pre-committed booleans:

- **F2-000008, post-FOMC monetary momentum** (−sign(mps) × ES from the 15:01 fill on the decision day to day +15; the
  published expansionary − contractionary differential +1.46 % over the 15 post-decision days, 1994–2009). On ES 2010-06..
  2023-12 (108 scheduled decisions, the whole sample out of the paper's) the differential is +20 bp (t 0.28; 2014–23 +31,
  t 0.40), the signed return −27 bp/event (t −0.91; 95 % CI [−86, 31]; permutation p 0.62 with power to see 73 bp), the
  continuous slope has the wrong sign after 2013, and the three surprise readings in the store (mps / ed4 / ff1) disagree on
  27–39 % of meetings with none reaching t 2. ES rose +70 bp after contractionary and +90 bp after expansionary surprises:
  the only significant quantity is the unsigned 15-day drift (+75 bp, t 2.8 = 5 bp/day = the all-day mean; β 0.40). 79 of
  108 surprises are positive, so the sign rule is a 73 %-short book (β −0.17, t −3.7; DD 77 %; 2020–21 −$56k). G0 11/12,
  G1 (|mps| ≥ 0.011) 11/12, G2 (ff1) 11/12.
- **F2-000009, CFTC dealer-positioning extremes** (104-report z of dealer net/OI at the Friday 15:30 ET release, ±1 lot at
  |z| ≥ 1, weekly). The published +6.1 bp per sd-week (t 3.5) is a cross-index number with time fixed effects; in the
  single-index ES series it is +6.8 bp/sd (t 1.02) on 2014–25, +14 (t 1.25) on 2018–25, −0.9 on 2010–17; a 4-week-stale
  state does as well (t(b − b4) 0.77; corr 0.88); the extremes week earns +7 bp (t 0.46) against a 24 bp unconditional week;
  leveraged funds carry the wrong sign; asset managers −11 bp/sd (t −1.7). The book: −1.8 bp per round trip, net SR −0.02,
  DD 52 % at the rescale (episodes of 44 days on average, max 319; short 237 of 252 days in 2024, −$37k; 2020 +$77k is 13×
  the next-best year). The look-ahead (Tuesday) variant adds only $2.8k/yr: the availability rule is not what kills it.
  G0 9/11, G1 10/11, G2 10/11. Research-note correction: R-Papers-006's "dealer −15 bp" is wrong in sign; [S1] Table 5
  Panel B gives dealer +6.1 (t 3.5), hedge funds −6.7 (t −3.5).

Constraints added by debates 8–9 (on top of the lists below):
- **Surprise-sign bound (F2-000008):** no F2 card may sign a multi-day ES position after an FOMC decision by the measured
  policy surprise (mps / mps_orth / ed4 / ff1 / the 30-minute equity move; any hold 5–15 days; any size gate). With debate 7
  (week 0) and debate 3 (decision-day morning only), the FOMC calendar outside the decision-day morning is closed on free
  evidence; the post-decision days (+1..+15) are the all-day ES mean. A card using `macro_surprises` must show its realised
  position mix (the series is 73 % contractionary 2010–23) and the α line before any other number; the series ends
  2023-12-13 and its PCA loadings are a research vintage, so a SUBMIT needs an extended raw-change source (DATA.md rule 3).
- **Positioning-state bound (F2-000009):** no F2 card may time ES weekly on a CFTC TFF net-positioning state of the S&P 500
  contracts (any group, normalisation, window, threshold or contract): the single-index coefficient is ≤ 14 bp per sd-week
  at t ≤ 1.3 and a 4-week-stale state is as good. A trailing-z positioning state is a multi-month regime bet (52 % of days
  active, 44-day episodes) and fails D9's DD line structurally (33–68 % for every variant): a successor must show episode
  lengths and the 2024 position path first. Reopen needs the futures–spot basis itself (risk-free rate + expected
  dividends, rule 3) or the ES calendar-spread reduced form as its own card, or a cross-sectional index-futures book
  (Nasdaq / Russell / Dow futures, rule 3), which is not an F2 design.
- **Published-coefficient transfer rule (both debates):** a card whose primary evidence is a pooled / fixed-effects panel
  coefficient (cross-index, cross-country) or a pre-2010 sample must state in R1 that the single-instrument, post-2010
  time-series version is untested and carry it as line 1; both debates found the published size reproduced and the
  significance gone, which is the expected outcome of dividing a panel t by the square root of the number of units.
- **Availability-rule verification (F2-000009):** the `positioning_weekly` Friday rule is enforced by `Store.as_of` and by
  the panel's `signal_asof` accessor (assert in code; median staleness 7 days at the signal close); `f2_state_panel.py` is
  the reusable reader for CFTC.VX (F3) under the same rule.

What is left on free evidence for F2: nothing. Every ES event / calendar / surprise / positioning mechanism documented in
the research sweep is now in the failure library with 0 trials spent. The remaining leads are data-gated (DATA.md rule 3):
the uncertainty-state successor of F2-000003 (needs ISM/GDP/PCE calendars to dilute the book or a judge-side D10 reading),
the ES calendar-spread basis (R-Papers-010, a separate R1), SPX options positioning (expiry and announcement effects), and
ES signed volume (the overnight-drift conditional). The Lead recommends the Orchestrator close F2 debates until one of
these enters the store.

### Previous status (after debates 6 and 7): seven F2 mechanisms closed on free evidence, 0 trials spent; the two POOL-READY calendars of the research sweep are dead

Debates 6 and 7 (F2-PANEL-004; records `debate_2026-11-12_F2-000006.md`, `debate_2026-11-12_F2-000007.md`; Red Team P3
process: R1 card, Critic rules and R3 run in separate commits — 2b1f71d / 693e4db / 20c6589 and eb4513f / 77ce66b / 69d6bc6)
tested the research sweep's two highest-ranked ES calendars on the new data (dated `ES.F.<expiry>` contracts, `macro_events`)
and killed both by their pre-committed booleans:

- **F2-000006, third-Friday SOQ price spike** (two legs on the dated contracts; next contract on quarterly Fridays). The
  published 2003–21 pattern is in ES 2010–13 (32 bp/event, t 3.3) and absent on 2014–25 (7.4 bp, t 1.05; overnight leg
  1.6 bp vs 1.9 bp on ordinary Thursday nights, δ t −0.06; 2014–18 negative; the surviving morning reversal −5.8 bp is
  1.4× a two-side cost). G0 9/11 lines, quarterly-only 11/11, close-exit 6/11. The dated-contract plumbing is verified
  (181 events, 0 missing fills; the next contract carries the quarterly-Friday RTH session with 10× the expiring
  contract's evening volume; `futures_daily.settle` is null for ES, so no card may hold a dated contract into its expiry).
- **F2-000007, FOMC-cycle even weeks** (long ES in weeks 0/2/4/6, flat otherwise). The published even-over-odd premium is
  reproduced on ES inside the published sample (2010–16: +10.9 bp/day, t 2.2; weeks 2/4/6 +13.7, t 2.6) and reversed
  after it (2017–25: −9.3 bp/day, t −1.8); 2014–25 −1.8 (t −0.4); β 0.48 on the ES day return with α ≈ 0; DD 27.5 % at
  the 10 % rescale (long in 2020-03-10..16 by the rule); the odd-week and one-week-shifted controls out-earn it (net SR
  0.47 / 0.51 vs 0.30). 10/10 lines for every variant.

Constraints added by debates 6–7 (on top of the list below):
- **Expiry-calendar bound (F2-000006):** no dates-only book on the monthly a.m. SPX expiration calendar on ES futures
  (either leg, any exit noon–close, quarterly or all). Reopen needs SPX options positioning / overnight order imbalance
  (DATA.md rule 3) or a tradable SOQ print, plus a post-2014 futures sample at ≥ 10 bp per event.
- **Calendar-long bound (F2-000007, generalising F2-000002):** a calendar on/off long-ES book of ≈ 50 % activity cannot
  clear D9's DD ≤ 15 % at the 10 % rescale in 2010–25 (27–37 % for every variant and both controls; F1-000001's
  constant-ES 24.4 % is the floor). A conditional long-ES successor needs a state that is flat in 2020-03 and 2025-04
  or a tagged hedge; a calendar alone cannot deliver it. No F2 card may key a long-ES position to FOMC-cycle week parity.
- **Post-2013 pattern (now five of seven cards):** the last-half-hour effect, the month-end cycle, the third-Friday spike
  and the even-week premium are all present in ES to about 2013–16 and absent or reversed afterwards; a card whose only
  evidence is a sample ending before 2016 must carry the post-2016 futures split as its first R1 line (it is the line
  that killed debates 6 and 7 in R3, and the Proposer can run it before a Critic round).
- **Eve-day in-market rule (ruling 12), measured:** on the two-leg event book the ES97.5/σ ratio rose from 3.04 (PnL days)
  to 3.39 (eve + Friday) with zeros on the eve; the Orchestrator has the number for the judge-side question.

What is left on free evidence for F2: nothing in the research sweep's POOL-READY list for ES; the NEEDS-DATA items
(Bauer–Swanson surprises for post-FOMC momentum, CFTC TFF + FRED for the basis timing, ISM/BEA calendars for the
uncertainty-state dilution) and the F2-000003 uncertainty-state successor are the remaining leads, each gated on a
DATA.md rule-3 decision.

### Previous status (after debate 5): five F2 mechanisms closed on free evidence, 0 trials spent; the ES clock is flat net of cost

Debate 5 (F2-000005, `debate_2026-11-12_F2-000005.md`) tested the family's only documented DAILY-ACTIVE mechanism on
ES, the overnight drift (FRBNY SR 917: 1.48 bp/day in the 02:00–03:00 ET hour, 1998–2020; post-cost Sharpe −0.54 in the
authors' own table), and killed it in R1 by the cost bound: on ES.c.0 2014–25 the hour earns 0.57 bp per round trip
(t 1.9) against a 2.10 bp cost of notional at 1×; the three-hour 00:00–03:00 window 1.58 bp; the opening-hour short leg
has the wrong sign (+0.66 bp; the published −1.24 bp is recession-only). The 24 × era table in
`scripts/f2_000005_r1_cost_out.md` shows **no hour of the ES day with |mean| ≥ 1.0 bp on 2014–25**, so no fixed
clock-time window on ES (any hour, direction, or clock incl. Europe/London) is tradable at 1 lot. Debate 4's 3.6 bp
unconditional overnight drift decomposes as 1.68 bp in 00–03 ET and the rest spread thinly. A daily-active ES book must
therefore carry a STATE signal with ≥ 10 bp per round trip documented on futures after 2014; SR 917's own state (closing
signed volume, not in the store) is priced below that bound (≈ 4.8 bp per active day).

### Previous status (after debates 3 and 4): all four event mechanisms closed on free evidence

Dead on free evidence for F2: (1) same-day return-sign rules mapped to sub-hour ES holds at any gate / window / exit
(the published last-half-hour effect is absent in ES after 2013 and 5–10× below a 1-lot round-trip cost where present);
(2) calendar-only ES positions keyed to the month end with any window edges (the short leg pays nothing; the long leg
is the equity premium with a calendar filter); (3) the calendar-only pre-FOMC window on ALL scheduled meetings (absent
2010–15, present 2016–25 at 22 bp/meeting, t 2.8; net Sharpe 0.62 on the full sample, DD 16.7 %, top-5 share 59 %);
(4) any dates-only ETH book keyed to CPI / NFP eves (NFP nights earn 0.1 bp vs 3.6 bp on other nights 2010–25; every
announcement-eve dummy ≤ 0; active-night skew −2.6). Numbers in the four killed entries.

Family constraints every future F2 card must satisfy before debate:
- **D9 in-market basis (judge ruling 2026-11-12, replaces the former "f < 0.45 structural fail"):** after the
  whole-series 10 % vol rescale, ES97.5 of the active days must be ≤ 3 × the active days' own daily vol. Debate 3's
  book passed it (2.10 σ, skew +1.6); debate 4's failed it (4.2 σ: crisis-month first Fridays). The DD ≤ 15 % line is
  now the binding D9 clause for sparse books: the rescale factor is k ≈ 30 for a 1-lot book in the market 6 % of days,
  so one −3 % active day is −9 % of equity. A card must give its drawdown arithmetic at the rescale before debate.
- **D10 top-5 bound for sparse books (debates 3–4):** with n active days of mean μ and sd σ, top-5 ≤ 25 % needs
  (n − 20) μ ≳ 46 σ: annual SR ≈ 0.84 for 16 active days/yr over 15 years, ≈ 1.0 for 12, above D6's 0.773. Reported to
  the Orchestrator as a judge-side question (an in-market reading like D9's); not a relaxation. Until a ruling, an F2
  card with ≤ 16 active days a year must show how it clears top-5 ≤ 25 %.
- **Judge "position or cost" day rule for overnight entries** (debate 4): an ETH position entered after the settlement
  gives the eve a fill and zero settled PnL; whether the eve counts as an in-market day changes the ES97.5 basis. Ask
  before any ETH card is scored; report both bases meanwhile.
- **Cost bound (F2-000001):** an intraday ES mechanism needs a per-trade edge ≥ 10 bp documented on futures after 2014
  or a holding period long enough that the fixed $28–35 round-trip cost is < 10 % of the expected move.
- **Clock bound (F2-000005):** no F2 card may trade a fixed clock-time window on ES at 1 lot; every hourly mean on
  2014–25 is below the 1× round-trip cost (2.1 bp of notional), in both directions, on the New York and the London
  clock. A daily-active ES hour book also fails the in-market ES97.5 line on its own (3.1–3.5 σ: hourly ES returns are
  fat-tailed) and shows top-5 gross shares of 27–65 % (crisis hours), so a daily-active successor needs a longer hold
  or a tagged hedge as well as a state signal.
- **Beta bound (F1-000001, F2-000002, F2-000003):** a conditional long-ES leg must show alpha in excess of the
  unconditional same-horizon drift (HAC t ≥ 2 on 2014–25 AND on the full sample) before it counts as a mechanism; the
  no-mechanism control (the same rule on non-event days) is mandatory for event cards.

Open lead on free evidence (not a hypothesis yet): the pre-FOMC drift conditioned on the uncertainty state — meetings with
VIX(t−2) above its trailing-252 median earn 30 bp (t 2.9, n 59) vs −3 bp below; press-conference meetings carry it; the
return sits in the decision-day morning. A successor must make the state the CANDIDATE (pre-registered constants), pass
the beta bound on the gated meetings, and clear D10's top-5 line or carry a judge ruling (`killed/F2-000003.md`).

Reopen conditions (what would make a new F2 card a new hypothesis): a judge-side reading of D10 (and of the eve-day
rule) for sparse books; more scheduled events per year (ISM / GDP / PCE / retail-sales calendars — DATA.md rule 3) to
dilute a sparse book; a surprise / consensus series or SPX options for announcement-day effects (the sign of the move is
the only documented quantity; dates alone carry no premium in 2010–25); a dated ES contract table or options for
expiry-day effects (ES.c.0 has no RTH bars on expiry Fridays; VX SOQ effects need options or intraday VX); an
option-dealer net-gamma series; a sourced monthly flow series for the month end; ES signed volume / order imbalance
(SR 917's RSV) for a conditional overnight-drift book, together with a post-2014 futures sample at ≥ 10 bp per active day.
