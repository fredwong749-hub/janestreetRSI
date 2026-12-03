# Research sweep 2026-11-12 — ranked hypothesis pool for the next debates (RESEARCH-SWEEP-001)

Researcher output per docs/07 §4 (notes only: no trial, no ledger slot, no score; nothing here is evidence of PnL). Scope: mechanisms tradable with ES futures (ES.c.0 + the 65 dated `ES.F.<expiry>` contracts, 1-minute), VX futures (daily settles) and the macro calendar in the store (`macro_events`: FOMC / CPI / NFP), that are not duplicates of the nine killed cards in `docs/knowledge/F1|F2|F3/killed/`, scored ex ante against the family constraints (cost ≥ 10 bp per round trip after 2014 on futures; beta bound; D9 in-market basis; D10 top-5 for sparse books; clock-window bound; dates-only calendars carry no premium). Every note carries a graded source with URL and retrieval date (2026-11-11); numbers after 2025-06-30 are not used as evidence (rule 5). Two Store.as_of-only arithmetic scripts (daily tables, 0.33 GB) and one pure-arithmetic script live in `scripts/`.

## Ranked table

Expected net edge = published edge converted to ES/VX notional with `R-Costs-001` minus 1× costs; "data" = what is missing from the store; "D10" = the annual Sharpe of the active-day series that the Gaussian null needs for a median top-5 share ≤ 25 % at that activity (`scripts/d10_null_out.md`) vs what the source implies.

| rank | note | mechanism (instrument) | published edge → our bp per round trip | cost 1× (2014–25) | active days/yr | D10 need vs implied | beta by construction | data missing | verdict |
|---|---|---|---|---|---|---|---|---|---|
| 1 | R-Papers-001 | 3rd-Friday SOQ price spike: long ES Thu 16:00 → Fri 09:30, short → noon (ES.F front/next) | +14.3 bp night (t 3.5) and −12.9 bp morning (t −2.4), 2003–21; quarterly 26/−37 bp; ≈ 27 bp per event gross, 24 net in the paper | 4.2 bp (two legs) | 12 events, 18–24 days | ≈ 1.0 (12/yr) vs ≈ 1.0 implied; ≈ 0.75 if two legs count as two days | ≈ 0 net over the event; long leg must beat the Thursday-night control | none | **POOL-READY** |
| 2 | R-Papers-002 | FOMC-cycle even weeks: long ES in weeks 0/2/4/6 (long/short variant) | +10–13.6 bp/day over odd weeks, 1 % level, 1994–2013(16); strategy SR 0.8 vs 0.4 | 55 bp/yr (26 RT) vs ≈ 11 %/yr gross | ≈ 125 | ≈ 0.35 vs ≈ 0.8 | 0.5 (long-only) → beta bound binds; long/short variant ≈ 0 | none | **POOL-READY** (D9 DD is the kill line; no post-2016 evidence found) |
| 3 | R-Papers-003 | VIX premium (VX − forecast VIX) sizes a short-VX book; exit when premium ≤ 0 (Cheng 2019) | coefficient ≈ 1 of premium on realised VX return; Sharpe > unconditional short (numbers paywalled) | 57–134 bp per VX round trip ⇒ hysteresis mandatory | ≈ 200+ | ≈ 0.25 (non-binding); ≥ 8/13 years binds | short-vol beta 0.41 ES/lot; the state is the exit | none (CFTC TFF optional) | **POOL-READY**, V1–V8 pilot gate |
| 4 | R-Papers-005 | Post-FOMC monetary momentum: ±1 ES for 15 days by surprise sign | ≈ 2 % expansionary-minus-contractionary gap after the decision, 1994–2009; Sharpe ×4 | 2.1 bp per 15-day hold | ≈ 120 | ≈ 0.35 vs unknown post-2009 | ≈ 0 (two-sided) | Bauer–Swanson surprises (free) | NEEDS-DATA (free) |
| 5 | R-Papers-006 | Futures–spot basis / dealer-positioning timing of ES (weekly) | −3.9…−5.1 bp next week per 1 bp/week basis; timing SR 0.68 (18 indices), 2000–17 | ≤ 1.1 %/yr | ≈ 250 | ≈ 0.25 | two-sided; persistently short since 2023 (financing regime) | CFTC TFF (free), FRED rates (free); dividends proxy | NEEDS-DATA (free); calendar-spread reduced form testable now |
| 6 | R-Papers-004 | Pre-FOMC drift in the heightened-uncertainty state, diluted with ISM/GDP nights | FOMC 27 bp (t 6.0) 1994–2018; panel: gated 30 bp (t 2.9, n 59); ISM 9.1, GDP 7.5 bp | 2.1 bp | 4 (gated) → 24 (diluted) | 1.8 (4/yr) / 0.75 (24/yr) vs 0.76 gated / ≈ 1.07 diluted if ISM+GDP hold on ES | long-only; beta bound on gated set | ISM + BEA calendars (free); D10 ruling | NEEDS-DATA + judge ruling; else DEAD (D10) |
| 7 | R-Papers-008 | ES roll-week calendar spread (dealer balance sheet) | financing +26 → +71 bp/yr across 2023–25 rolls (CME); roll-week path undocumented | 4.2 bp (two legs) | 4 weeks (≈ 20 days) | 1.8 (events) / 0.8 (days) | ≈ 0 | FRED rates, CFTC TFF; **no primary effect size** | NEEDS-DATA + NEEDS-SOURCE |
| 8 | R-Papers-007 | Next-day ES after unexpected VIX spikes (≈ 8/yr) | 57 bp (t 3.2), sd 251 bp, 1994–2018 | 2.1 bp | 8 | 1.2 vs 0.64 implied | long on panic days | none | DEAD-ON-CONSTRAINTS (D10 signed rule; D9 DD at k ≈ 30) |
| 9 | R-Papers-010 | VX ETP end-of-day rebalancing | significant EOD VX predictability, decaying (numbers paywalled) | 57–134 bp | ≈ 250 | n/a | n/a | intraday VX ($309+), ETP AUM | NEEDS-DATA (paid) |
| 10 | R-Papers-009 | VIX term-structure SLOPE → VX or ES | SLOPE prices variance risk; ES quarterly R² 4.8 → 8.9 % (1996–2010) | VX 57–134 bp; ES 2.1 bp | — | — | long-biased (ES) / short-vol (VX) | Cboe VIX3M/9D (free) as a state | DEAD-ON-CONSTRAINTS (F3-000001 (i) + panel decile table; beta bound) |
| 11 | R-Papers-013 | VX calendar-spread relative value (Asensio 2020) | Sharpe ≥ ETN vol-writing (table paywalled) | 115–270 bp per two-leg round trip | — | — | vega-neutral in theory | flow series | DEAD-ON-CONSTRAINTS (VX two-leg cost; F3-000001 (i); D9 record) |
| 12 | R-Papers-011 | VX settlement (SOQ) deviation | ≈ 0.31 VIX pt at settlement (press); sign undocumented | 57–134 bp | 12 | 1.0 | — | SPX options | DEAD-ON-CONSTRAINTS (no sign; D10; cost) |
| 13 | R-Papers-015 | Announcement-day premium (Savor–Wilson) | 11.4 vs 1.1 bp/day 1958–2009; ≈ 2 bp on ES 2010–25 (panel) | 2.1 bp | ≈ 35 | 0.6 | long-only beta | none | DEAD-ON-CONSTRAINTS (duplicate of F2-000004; beta; cost) |
| 14 | R-Papers-012 | VIX weekday / weekend effect via VX | VIX-index effect only; no VX primary | 57–134 bp | 52 | 0.5 | — | — | DEAD-ON-CONSTRAINTS; no primary ⇒ not in pool |
| 15 | R-Papers-014 | F4 ML outlets | MinBTL: ES 15.1 y supports ≈ 22 independent trials at SR 0.5, VX 12.1 y ≈ 14 | — | — | — | — | — | DEAD-ON-CONSTRAINTS (D7) for any grid; one pre-registered model as an unscored feature only |
| — | R-Regime-001 | pre-FOMC drift decay literature (falsification exhibit) | | | | | | | not a hypothesis |
| — | R-Costs-001 | cost bounds in bp from the Store | | | | | | | cost numbers |
| — | R-Events-001 | free data list | | | | | | | acquisition list |

## Count of notes by verdict

| verdict | n | notes |
|---|---|---|
| POOL-READY | 3 | R-Papers-001, -002, -003 |
| NEEDS-DATA (free sources exist) | 3 | R-Papers-005 (Bauer–Swanson surprises), -006 (CFTC TFF + FRED), -004 (ISM + BEA calendars; also needs the D10 ruling) |
| NEEDS-DATA (paid) or NEEDS-SOURCE | 2 | R-Papers-010 (intraday VX), -008 (no primary effect size; FRED + TFF) |
| DEAD-ON-CONSTRAINTS | 7 | R-Papers-007 (D10/D9), -009 (F3-000001 (i), beta), -011 (sign, D10, cost), -012 (cost, no primary), -013 (VX two-leg cost), -014 (D7), -015 (duplicate of F2-000004) |
| supporting notes (not hypotheses) | 3 | R-Regime-001, R-Costs-001, R-Events-001 |
| **total** | **18** | |

## Which killed-card clauses each POOL-READY note clears (summary; details in the notes)

| note | F2-000001 (sign rule / ≥ 10 bp) | F2-000002 (month-end calendar = beta) | F2-000003 (uncertainty state, D10, DD) | F2-000004 (dates-only ETH book) | F2-000005 (clock windows) | F1-000001/2 (delta-one mapping) | F3-000001 (slope filter, calendar hedge, sizing) | F3-000002 (V1–V8 reopen) |
|---|---|---|---|---|---|---|---|---|
| R-Papers-001 | not a return-sign rule; ≥ 10 bp post-2014 **to be shown in R1** | expiry calendar, not month end; two legs | different mechanism; D10 arithmetic given | expiry calendar with a sourced dealer mechanism and a published futures number | calendar state, 12 nights, 14 bp documented vs 1.5 bp clock drift | n/a | n/a | n/a |
| R-Papers-002 | 5-day holds | the "long leg is beta" lesson is carried as the mandatory beta bound + long/short G1 | week 0 is contained; weeks 2/4/6 are new; D10 non-binding at 125 days | not release-keyed | not a clock | not a forecast mapping | n/a | n/a |
| R-Papers-003 | n/a | n/a | n/a | n/a | n/a | different forecast object from the dead RV-gap pilot | state is the mean-reversion-adjusted premium, not the slope: the sourced mechanism clause (i) asks for; no calendar hedge; fixed 1 lot | ES daily table exists + D7 SR* = 0 confirmed ⇒ admissible iff the V1–V8 pilot passes |

## D10 Gaussian-null table (for the judge's `top5_frac_gaussian_null` and for card writers)

Active days per year → annual SR of the active-day series at which the median top-5 share equals 25 % (15 years, Gaussian): 4 → 1.8; 8 → 1.2; 12 → 1.0; 16 → 0.9; 24 → 0.75; 48 → 0.55; 125 → 0.35; 252 → 0.25 (`scripts/d10_null_out.md`; the F2 panel's closed form (n−20)μ ≳ 46σ agrees at 16/yr ≈ 0.84). Any F2 card with ≤ 16 active days a year must argue from this table or from a judge ruling.

## Cost table (R-Costs-001)

ES 1-lot 1× round trip: 5.5 bp (2010) → 3.2 (2014) → 2.1 (2019) → 1.05 bp (2025) of notional. VX 1-lot round trip at $80/side: 57–134 bp (median ≈ 100 bp); one VX tick 18–42 bp. Two-leg trades double these.

## Free data worth acquiring (official URLs; details and ingest notes in R-Events-001)

1. FRBSF Bauer–Swanson monetary-policy surprises (xlsx) — https://www.frbsf.org/research-and-insights/data-and-indicators/monetary-policy-surprises/ — the surprise series named in killed/F2-000003 and F2-000004; feeds R-Papers-005.
2. CFTC Traders in Financial Futures historical files — https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm — dealer / asset-manager / leveraged-fund positions in ES and VX, 2006–; feeds R-Papers-003/006/008 (the "sourced flow series" of killed/F2-000002).
3. FOMC minutes release dates — https://www.federalreserve.gov/monetarypolicy/fomchistorical2012.htm (per-year pages) and https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm .
4. BEA release schedules (GDP/PCE) — https://www.bea.gov/news/schedule/full and archived annual pages (e.g. https://www.bea.gov/newsreleases/2015rd.htm ); ISM by rule (first/third business day, https://www.ismworld.org/supply-management-news-and-reports/reports/ism-report-on-business/ ; calendar behind login); BLS archive https://www.bls.gov/bls/archived_sched.htm ; Census https://www.census.gov/economic-indicators/calendar-listview-2025.html — feed R-Papers-004's dilution set.
5. Cboe index histories: VVIX https://cdn-api.cboe.com/api/global/us_indices/daily_prices/VVIX_History.csv (2006–), VIX3M …/VIX3M_History.csv (2009– in the CSV), VIX9D, VIX6M, SKEW …/SKEW_History.csv (1990–) — constant-maturity term structure and vol-of-vol states (R-Papers-009 as a state; F1's tail input).
6. Cboe put/call archives — https://cboe.com/us/options/market_statistics/historical_data/ (2006-11 → 2019-10 files; daily pages after).
7. FRED DTB3 / SOFR — https://fred.stlouisfed.org/series/DTB3 — the carry leg of the basis (R-Papers-006/008).

Not free: macro consensus surprises (Scotti's index is not posted; Bloomberg/Citi paid); dealer net gamma; ETP AUM history; intraday VX ($309 for VX.c.0 1-minute); SPX options ($42–82 daily).

## Method and limits

Searched and fetched on 2026-11-11 (WebSearch + WebFetch; PDFs text-extracted locally with pypdf). Paywalled full texts (Cheng 2019 RFS; O'Neill–Whaley 2023 JFM; Asensio 2020 QF; Johnson 2017 JFQA; Lucca–Moench 2018 beyond the blog) are cited at abstract level and their notes say so; where a number comes from press coverage or an aggregator it is graded SECONDARY/WEAK and not used in a bound. No source reports a post-2014 futures split for the three POOL-READY mechanisms: that split is the first R1 line in each. Store use was limited to `futures_daily` and `macro_events` through `Store.as_of` for notional and activity counts (no bars, no engine, no evaluator); the effect-size tests belong to the panels (docs/07 §4.2 rule 3).

## Corrections from the panels (coordinator, 2026-11-12)

- R-Papers-001: the Baltussen-Terstegge-Whelan version used by F2-PANEL-004 is the Jan-2024 draft; the cost table is Table V with a close exit; the quarterly/monthly split in the paper is on the SOQ/SPX series, not ES. Debate 6 found the ES pattern present 2010-13 and absent 2014-25 (killed/F2-000006.md).
- R-Papers-006: the dealer sign is backwards in the note. Hazelkorn-Moskowitz-Vasudevan Table 5 Panel B: dealer net +6.1 bp/sd (t 3.52), hedge funds −6.7 (t −3.45), both cross-index with time fixed effects. The single-index ES series reproduces the size and not the significance (killed/F2-000009.md).
- R-Papers-005: the Bauer-Swanson series ends 2023-12-13 with research-vintage loadings; the mps / ed4 / ff1 sign readings disagree on 27-39 % of meetings. Any future card needs an extended raw-change source (DATA.md rule 3) and would score a flat lockbox today.
- R-Papers-003 successor (F3-000004): a non-univariate VIX forecast built from VIX, the implied term structure and realised variance does not encompass the univariate projection (t 1.72); the to-expiry convergence is predictable (t 5) but the path is not. F3 reopen needs information beyond the implied curve (options-implied skew/variance, intraday VX).
