# R1 — Proposer statement — F2 debate 8 (2026-11-12): card F2-000008, post-FOMC monetary momentum on ES signed by the Bauer–Swanson surprise

Authored by the F2 Lead in the Proposer role (task F2-PANEL-005: no helper agents). Read: panel brief incl. the
F2-PANEL-004 update, F2 README (status after debates 1–7, every constraint), killed/F2-000001..7, F1/F3 killed,
docs/infra/store.md "INFRA-A-000007" (`macro_surprises` point-in-time rule: available_ts = max(15:00 ET, announcement
+ 30 min), ASSUMED; the FRBSF file itself was published 2022-04-28 / 2024-10-11, so a live strategy assumes the
surprise is computable in real time from public futures prices), engine.md, judge interface §9 rulings 10–22, docs/07
§3, research/2026-11-12-sweep R-Papers-005, R-Regime-001, R-Costs-001. Primary source [S1] read in full text (NBER WP
24748, June 2018, 59 pages, pypdf extraction 2026-11-12); [S2] Bauer & Swanson 2023 is cited through the FRBSF data
description in store.md. **No return statistic is in this statement**; the coverage facts are from
`scripts/f2_state_panel.py` → `f2_state_panel_coverage_out.txt` (Store.as_of only, no PnL).

## 0. Verification of the Researcher's pre-screen (R-Papers-005) against the full text

1. Surprise [S1 §II, eq. (2)]: the scaled 30-minute change of the current-month fed-funds future (next month's
   unscaled change in the last seven days of the month); **negative = expansionary** ("the new target rate is lower
   than predicted"), positive = contractionary; zero surprises are assigned to the expansionary group in the baseline
   and dropped in Table 3 Panel D with the same result. 137 scheduled + intermeeting dates 1994–2009; the baseline
   excludes intermeetings (129 obs).
2. Post-announcement drift [S1 Table 3 Panel A, CRSP VW, 1994–2009, robust t]: cumulative differential return
   expansionary − contractionary from day −15: **1.46 % at day 0 (t 1.78), 1.75 % at +1 (2.01), 2.02 % at +5 (2.19),
   2.68 % at +10 (2.52), 2.92 % at +15 (2.32)**; "all post-meeting estimates of β1 are significant at the 5 % level".
   The post-decision increment of the differential is therefore ≈ 1.46 % over 15 days (≈ 73 bp per event if the two
   groups are symmetric around zero; the contractionary constant is −0.76 % at +15, t −0.69). Panels B–D (with
   intermeetings / without turning points / without zero surprises) give 2.79 / 3.03 / 3.12 % at +15.
3. Real-time strategy [S1 §III.F, Table 7 columns (5)–(6)]: "a strategy that starts investing in the market for 15
   days whenever the monetary policy surprise was negative on the previous day earns an annualized Sharpe ratio of
   0.52" vs 0.13 for buy-and-hold over the same post-meeting windows ("larger by a factor of 4"); the long/short
   version over −15..+15 has SR 0.61 vs 0.20 (columns 1–2) but needs the sign in advance. Columns (7)–(8): buy-and-hold
   plus a 15-day short after contractionary surprises raises the annual Sharpe by 65 %.
4. Sample and regime [S1 §I, §III.B]: "our baseline sample lasts until the start of the binding ZLB" (2009); results
   hold ending in 2004 (Figure 5). Table 2 / §II: the sign of a surprise is not predictable from past surprises or the
   VIX. **There is no post-2009 evidence in [S1]**; the BFI 2020 version (R-Papers-005, not fetched) adds "more
   pronounced in high-uncertainty periods". The whole testable ES sample (2010-06..2023-12) is out of the paper's sample.
5. Mechanism as stated by the authors [S1 §I]: "slow incorporation of monetary policy news", a drift "in the same
   direction for another 15 days" after the announcement; the paper identifies no counterparty. **Who pays** is
   therefore an unverified claim (underreaction by slow-moving holders) and is tagged as such below; it does not enter
   the mechanism field as a fact.

## 1. The card (candidate; GRID below)

**hypothesis_id:** F2-000008 — post-FOMC monetary momentum: on each scheduled FOMC decision day d0 with a surprise row
in `macro_surprises` (MPS.FOMC, `unscheduled` = false), hold −sign(mps) × 1 ES.c.0 (4 lots at `STRATEGY()` default:
long after an expansionary surprise, short after a contractionary one) from the first feasible fill after the surprise
is available (15:00 ET) to the close of NYSE day d0 + 15; flat otherwise; flat on a meeting with no row or mps = 0
(none in the window) and after 2023-12-13 (the series' end).

**mechanism (PRIMARY only):** equity prices incorporate monetary-policy surprises slowly: in 1994–2009 the cumulative
return differential between expansionary and contractionary scheduled decisions rose from 1.46 % on the decision day to
2.92 % fifteen trading days later, every post-meeting estimate significant at 5 % [S1 Table 3 Panel A]; the
implementable version (invest for 15 days after a negative surprise) has SR 0.52 vs 0.13 for the same windows unsigned
[S1 Table 7]. The surprise is the 30-minute rates response to the statement [S1 eq. (2)]; here the Bauer–Swanson `mps`
(first principal component of the 30-minute ED1–ED4 changes, ED4 loading 1, FRBSF update-2023 sheet) replaces it,
because the current-month fed-funds surprise is ≈ 0 by construction through the 2009–15 ZLB and `mps` carries the
path surprise the market traded on in that era [S2 via store.md]. Who pays: tagged UNVERIFIED (the authors interpret
the drift as underreaction; no transfer is identified).

**exact_change (ONE candidate):**
- *Signal.* On the decision day d0 the strategy reads `ctx.as_of(["MPS.FOMC"], ["mps", "unscheduled"],
  table="macro_surprises")` on every RTH bar from 12:30 ET; the row becomes visible at 15:00:00 ET (store rule), i.e.
  on the processing of the 14:59 bar (visible 15:00:01) → market order fills at the open of the **15:01 ET bar**
  (rth_mid, half spread 0.5 tick). Coverage: the 15:01 bar exists on all 108 decision days (no early close, no expiry
  Friday, no roll-in day among them). Sign: position = −sign(mps) (long if mps < 0). Unscheduled rows never trade.
- *Exit.* Signal on the 15:57 bar of NYSE day d0 + 15 → fill at the **15:59 open** (rth_close). Day +15 exists for all
  108 windows; no window overlaps the next decision (minimum spacing > 15 NYSE days); 39 windows span the vendor roll
  (two costed roll legs); 43 window days are expiry Fridays without an ES.c.0 settlement (mark carried to Monday,
  as in debate 7).
- *Turnover and cost (costs-1.0.0, ASSUMED):* 2 sides per event ($11.08 at 15:01 rth_mid + $14.21 at 15:59) + a roll
  on 36 % of windows ($28.42) ⇒ ≈ $35.5 per event, ≈ 8 events/yr ⇒ **$284/yr/lot at 1×**; per event ≈ 2.4 bp of a
  2014–23 median lot ($150k) vs the published post-decision increment ≈ 73 bp ⇒ cost ≈ 3 % of the expected move (the
  F2-000001 bound by holding period: 15 days). The family's per-round-trip line (≥ 10 bp on 2014+ futures) is the
  first R1 line.
- *Activity:* 8 × 16 active days ≈ 128 days/yr in 2010–23; **0 active days after 2023-12-13** (385 NYSE days flat to
  2025-06-30); in-market fraction ≈ 0.46 over the full 2010-06..2025-06 series (1,728 position days + 108 entry days).
- *tail_hedge:* none (two-sided by the sign; the D9 lines are the tests). *exposure* `directional` (the book's sign is
  data-driven, not neutral by construction: 79 of 108 surprises are positive, so the book is short ES 73 % of its
  in-market time); *attribution* `delta_one`; `intended_size_mult` 1; `fits_in_sample` false (no fitted parameter).
- *GRID (n_configs 3):* **G0** = the candidate (sign(mps), all 108 meetings); **G1** = |mps| ≥ 0.011 only (the
  lower quartile of |mps| on the 182 pre-2010 scheduled rows of the same table — a constant read from the store's
  pre-sample, registered here, not fitted; flat on the 44 % of window meetings below it); **G2** = sign(ff1) (the
  paper's own current-month fed-funds measure; flat when ff1 = 0). Diagnostics (not on the grid): sign(mps_orth)
  (null Mar–Dec 2020), the published close-to-close window (day-0 close → day-15 close), the 5- and 10-day exits,
  and sign(sp500_emini) (the 30-minute equity move: an intraday-momentum placebo, R-Papers-005).
  Diff estimate ≈ 220 lines (`src/strategies/f2_event/`, `configs/f2_event.yaml`, tests, CANDIDATE.yaml).

**expected_rubric_move:** D2/D6: the raw book carries a large negative drift component — mean position −0.46 of a lot
over its in-market days (73 % short) against an ES drift of ≈ 5.6 bp/day ⇒ ≈ −3 %/yr of a lot before any edge; at the
published 73 bp/event (5.8 %/yr) the raw gross is ≈ +2.8 %/yr on a 12 %-vol series: **raw SR ≈ 0.25 at the published
edge**, so D2 (0.5) and D6 (0.773) are expected to FAIL even if the mechanism is fully present; the mechanism test is
the beta-adjusted α (family beta bound), reported first. D9: k ≈ 5–6 lots at the 10 % rescale; DD ≤ 15 % over 15
years needs SR ≳ 0.8 on the rescaled series (F1-000001's constant-ES 24.4 % is the floor for SR ≈ 0.6); the book is
flat in 2020-03 (no scheduled decision between 01-29 and 04-29: the cancelled March meeting) and in 2024-08 / 2025-04
(series ended), so the in-market ES97.5 basis is the ordinary-day tail of a two-sided book (expected ≈ 2.5–2.9 σ).
D10: n_active ≈ 1,840 ⇒ Gaussian null ≈ 20–25 % at SR 0.5 (binding at D2's level); calendar years: 2024 and 2025 are
zero by construction, so "≥ 60 % positive years" needs 10 of the 14 live years. D1/D8: **a SUBMIT is not evaluable on
the lockbox**: the series ends 2023-12-13, so the lockbox period (after 2025-06-30) is flat unless INFRA extends the
source (FRBSF vintage or a real-time computation from ED/SOFR and fed-funds futures — DATA.md rule 3). Stated as a
blocker for the Implementer plan, not a reason to skip the free test.

**falsification:** Critic's R2 (b). Proposer's own pre-commitments (any one ⇒ KILL, before the Critic's lines):
1. **Cost / edge line:** the signed post-decision return, −sign(mps) × r(15:01 fill on d0 → 15:59 fill on d0+15),
   averages < 10 bp per event on 2014–23 (n ≈ 63) ⇒ KILL (family cost bound).
2. **Beta bound:** the G0 daily PnL regressed on the ES day return (HAC 5) has α with t < 2 on 2014–23 OR on 2010–23
   ⇒ KILL; equivalently the dummy regression of the 15-day window return on D_exp [S1 eq. (3)] must give β1 > 0 with
   t ≥ 2 on 2010–23 (the paper's own statistic, now out of sample).
3. **No-mechanism controls:** the sign-shuffled permutation p-value of the signed mean (2,000 draws, seed 0) > 0.05 on
   2010–23, OR the same rule on the +20-day shifted window (days +21..+35, no meeting inside) earns a signed mean within
   one HAC standard error of the event window ⇒ KILL.
4. **Era honesty:** report 2010–15 (ZLB, 45 meetings, |mps| median 0.012), 2016–19 (32), 2020–23 (31) separately; if
   the 2016–23 signed mean is < 30 bp per event or t < 2 (the Researcher's pilot line) the card is KILLED even if the
   pooled lines pass (the ZLB era is the one the paper itself excluded).
5. D9 DD at the 10 % rescale > 15 % ⇒ KILL (no REVISE path through sizing).

**cost_version:** costs-1.0.0; ledger label configs@dcd585004f7a1dc6.

**budget:** 3 (default); 0 spent; none requested.

**prior_art:** failure library: F2-000003 (pre-FOMC window: this card trades the window AFTER the decision and is
two-sided by the measured surprise — the opposite of a calendar-only long; the F2-000003 kill named "a surprise /
consensus series" as the reopen condition, which `macro_surprises` is); F2-000004 (post-release continuation bounded
by F2-000001's cost finding and the +2.2 bp across-the-print mean: here the hold is 15 days and the published
post-decision increment is 146 bp differential); F2-000007 (FOMC-cycle weeks: week 0–2 after the decision overlap this
window, but F2-000007 was unsigned and its control out-earned it — the all-long control here is exactly that book
restricted to days 1–15 and is reported); F2-000002 / F1-000001 (long leg = beta: the beta bound is line 2). Nearest
alive: none. Published: [S1] (full text), [S2] (FRBSF description via store.md), R-Regime-001 (decision-day morning
drift 2016–25: the 15:01 entry is after it, so no overlap with debate 3's finding).

## 2. Coverage facts (from `f2_state_panel_coverage_out.txt`, no PnL)

108 scheduled decisions with a surprise on the NYSE panel 2010-06-23..2023-12-13 (announcement minutes 14:15 × 14,
12:30 × 8, 14:00 × 86; available_ts 15:00 ET on all 108); 0 exact-zero mps, 6 null mps_orth, 0 null ff1 /
sp500_emini; sign counts 79 contractionary / 29 expansionary (2010–15: 32/13; 2016–19: 21/11; 2020–23: 26/5); |mps|
quartiles 0.0058 / 0.0156 / 0.0291 (pre-2010: 0.011 / 0.0233 / 0.0533); 15:01 fill present on all 108; 7 unscheduled
rows (2019-10-11, 2020-03-03, 2020-03-15 17:00 ET, 2020-03-19, 2020-03-23, 2020-03-31, 2020-08-27) never traded.

## Sources

- [S1] Neuhierl & Weber, "Monetary Momentum", NBER WP 24748, June 2018, https://www.nber.org/system/files/working_papers/w24748/w24748.pdf (full text, 59 pp.). PRIMARY. Table 3, Table 7, §I, §II, §III.B, §III.F.
- [S2] Bauer & Swanson, "A Reassessment of Monetary Policy Surprises and High-Frequency Identification", NBER Macro Annual 2023; data: FRBSF "Monetary Policy Surprises" (update-2023 sheet, vintage 2024-10-11) as ingested by INFRA-A-000007 (`docs/infra/store.md`). PRIMARY for the series definition.
- R-Papers-005, R-Regime-001, R-Costs-001 (research notes, 2026-11-11/12); docs/infra/store.md; judge interface §9.
