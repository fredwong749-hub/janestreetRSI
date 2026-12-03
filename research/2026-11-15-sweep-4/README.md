# Research sweep 4 (2026-11-15) — EOD-option mechanisms after the OptionsDX round (RESEARCH-SWEEP-004, run_e17ea14a45fa)

Researcher output per docs/07 §4 (notes only: no trial, no ledger slot, no score, no data read, no purchase). Context:
`docs/decisions/2026-11-15-optionsdx-round.md` (27 closed, N = 0) and `2026-11-13-phase1-negative-result.md`; every
`do_not_retry_unless` and `bound_on_successors` clause of the 25 files under `docs/knowledge/F{1,2,3}/killed/` (27 kills
counting the re-kills F1-000003r and F3-000006r) was read and binds below. Owned option data: `options_eod` OptionsDX SPX /
SPXW / VIX / VIXW 16:00 ET chains 2010-01..2023-12 (docs/infra/store.md §INFRA-A-000014: bid/ask/sizes/last/IV/greeks, no
OI, vendor volume unreliable, roots inferred, third-Friday chains are the SPX AM series, chain lags the ES 16:00 print).

Every PnL-like number here is a published or recorded figure, never a new store measurement; nothing here is evidence of
PnL (CLAUDE.md rule 6). Retrieval date of every source: 2026-11-15. Rule 5: every market fact used is dated on or before
2025-06-30 (the newest fee document used is CFE-2024-022, effective 2024-10-14); 2026 fee filings seen in searches were not
opened or used.

## Notes written (numbering continues sweeps 1-3 and the 2026-11-14 data search)

| note | beat | claim (short) | grade | used for |
|---|---|---|---|---|
| R-Papers-027 | Papers | Andersen-Fusari-Todorov 2017 JF: weekly SPXW options price a negative jump tail ~10x its physical counterpart; NTJV predicts 5/10-day returns (t 4.5 / 4.2, 2011-15); SPXW share < 8 % (2011) → > 50 % (2015) | PRIMARY | F3-OPT-K/O mechanism; ES-timing use = DUPLICATE |
| R-Papers-028 | Papers | Park 2015 JFM: high VVIX ⇒ lower next 1-20-day returns of OTM SPX puts and OTM VIX calls (t −4.5..−5.5 / −3.6..−4.4; 2006-05..2012-01) | PRIMARY | F3-OPT-L gate sign; F3-OPT-N |
| R-Papers-029 | Papers | Yoon-Ruan-Zhang 2022 JFM: VIX-option IV slope predicts VX returns 1 day-1 month | PRIMARY (abstract; sign NOT read) | F3-OPT-L alternative state, sign pending |
| R-Papers-030 | Papers | van Binsbergen-Diamond-Grotteria 2022 JFE: SPX box rates exceed Treasuries by ~40 bp (65 bp < 3 m; 2004-18); parity holds to 1-2 bp | PRIMARY | implied-dividend / box-rate mechanisms DROPPED |
| R-Papers-031 | Papers | Hu-Pan-Wang-Zhu 2022 JFE: pre-NFP/ISM/GDP 10.1/9.1/7.5 bp (1994-2018) tied to the contemporaneous VIX reduction (102.7 vs −7.7 bp) — resolution, not an ex-ante state | PRIMARY | F2 event-gap ES card DROPPED |
| R-Papers-032 | Papers | Whalley-Wilmott 1997/1999 band hedging; Hull-White 2017 minimum-variance delta | PRIMARY (abstracts) | F3-000012 successor F3-OPT-M (hedge rule only) |
| R-Micro-003 | Microstructure | Wallmeier 2024 JFM: EOD option quotes (OptionMetrics 15:59 since 2009-07-30) are not synchronous with the close; artefactual parity / IV-spread anomalies, worst in 2020-03 | PRIMARY | K0 design rule for every EOD card; C9 |
| R-Costs-007 | Costs | CFE VX fees per side: customer 1.40 (2018) / 1.47 (2022) / 1.51 (2024-10); TPH 1.00-1.14; all above the ASSUMED 0.75 | PRIMARY | F3-000012 clause (b) |
| R-Costs-008 | Costs | Cboe VIX-option customer fee 0.10/0.25/0.40/0.45 by premium (2020); SPXW surcharge 0.13, SPX licence 0.17; sourced fees move F3-000012 K2 by +0.014 % of VIX ⇒ cannot flip | PRIMARY | kills F3-000012 route (b) |
| R-Costs-009 | Costs | Databento cbbo-1m priced by 2-minute window (≈ 0.006-0.028 USD/day); OptionsDX intraday 3/5/20/50 USD per year | PRIMARY (vendor API / store) | DATA-MEMO |
| R-Regime-003 | Regime | SPXW grid: Fridays only → +Wed 2016-02-23 → +Mon 2016-08-15 → +Tue 2022-04-18 / Thu 2022-05-11 | PRIMARY | structural sub-samples for J/K/O |
| R-Peer-002 | Peer Practice | Cboe WPUT (weekly ATM put-write, unhedged): 0.71 %/week premium, 37.1 %/yr gross 2006-18, max DD −24.2 % | PRIMARY (index owner) | background for F3-OPT-K/O |

Arithmetic (no data access): `scripts/minbtl.py` → `scripts/minbtl_out.txt` (sweep-3 method, exact Bailey et al.
E[max_N]); `scripts/quote.sh` → `scripts/databento_quotes_out.txt` (Databento metadata only).

**MinBTL on the 14-year EOD window (stated as the brief asks):** N_max at a claimed SR 0.5 is **18** for T = 14.0 y
(2010-01..2023-12) and 16 for T = 13.0 y (2011-2023, the liquid-SPXW window); 11 for the VX-hedged 10.6 y (2013-05..2023-12);
7 for 8.0 y (2016-2023, M/W/F SPXW); 6 for 7.0 y (2017-23). At SR 0.8: 411 / 289 / 123 / 48 / 33. The old owned window
(5.5 y) gave 4. The docs/07 approximation 2 ln N / SR² ≤ T gives the same order (N = 18 ⇒ SR ≥ 0.64 by that rule; the
exact form is the one the judge's D7 should be compared with).

## a. Failure-library cross-check (every mechanism considered)

Verdicts: **CLEARED** (clause met or out of scope — why), **BLOCKED-BY-DATA** (data named), **BLOCKED-BY-SOURCE** (the clause
needs a sourced construction none was found for), **DUPLICATE** (dropped, not re-proposed), **DROPPED** (no PRIMARY mechanism
source, or dead by recorded numbers). Clause text verbatim from `docs/knowledge/F{1,2,3}/killed/<id>.md`, abridged with "…".

| # | mechanism | nearest killed id(s) | clause it must clear (verbatim) | verdict and why |
|---|---|---|---|---|
| M1 | **Last-day SPXW premium**: sell next-session-expiring PM SPXW puts near the money at the 16:00 BID, hold over the night and the expiry session to the PM settlement (SPX close), static delta hedge (F3-OPT-O) | F3-000009; F3-000008; F1-000003r | F3-000009: "dead on this data: equal-weight near-the-money expiring SPX-root puts (band inside [0.95, 1.00] F) … sold at the last session's open (or close) print, ES-hedged at the daily bars, held to the SOQ, under the costs-1.3.0 proxy. Retry only with (a) quotes on H_k (DATA-MEMO M3 or more) showing the night premium at the BID, not at a print (F1-000003r "real quotes"), AND (b) a DOLLAR-weighted premium line … at NW t >= 2 on 2020-25 AND 2022-25 …, AND (c) m0 = gross / cost >= 3 at the engine cost …, AND DD10 <= 15 %." F1-000003r: "Retry only with a different payoff whose gross on 2022-25 is positive at 0x on real quotes BEFORE any forecast mapping is attached …" | **CLEARED (conditional)**. Different contract (SPXW PM, settles at the 16:00 close, not the root SOQ) and dead scope excluded by construction (the Thursday before an SPX-root AM expiry is dropped). (a) met in kind: the 16:00 bid IS a quote on H_k for every event 2010-2023 (owned). (b) adopted as K1, dollar-weighted; **open for the panel**: the clause's samples 2020-25 / 2022-25 extend past the OptionsDX end (2023-12) — the card pre-registers 2010-2023 AND 2017-2023 (and reports 2020-23, 2022-23); the 2024-25 leg is BLOCKED-BY-DATA (DiscountOptionData 2020-25 bundle, R-Costs-006). (c) adopted as K2/K3. Different from F3-OPT-K (one night + one session, not a week). |
| M2 | **Every-weekend premium, close-to-close** (Terstegge window, Fri 16:00 → Mon 16:00) on OTM SPX/SPXW puts, delta-hedged with the chain's own underlying, 2010-2023 (F3-OPT-J) | F3-000008; F3-000006r; F3-000005 | F3-000008: "dead on this data: any equal-weight OTM put set of the next SPX-root monthly with a band inside [0.80, 1.00] x spot, sold at the SET-day cbbo … and bought back at the next session's cbbo …. Retry only with (a) NEW weekends (e.g. every Friday/Monday pair, cbbo, DATA-MEMO C7, or a longer quote sample) on which the closed-weekend hedged return passes NW t <= -2 on the whole pre-registered sample, not on a sub-era chosen after this result …, AND the weekend leg is shown more negative than the adjacent session (the DiD line), AND an engine round trip (half spreads + sqrt impact + fees) below one third of the measured weekend decay on the book's own strikes … so a larger-ADV strike set is the first thing to show." | **CLEARED (conditional) for K1/DiD; cost line partly BLOCKED-BY-DATA.** ~700 new weekends from "a longer quote sample" (the clause's own words). **Open for the panel:** the decision note reads the closed-weekend object as Fri close → Mon OPEN (M3); this card is the published close-to-close window (F3-000008 measured it: −0.0778, t −5.31 on 2022-25) with the DiD against the Thursday→Friday close-to-close of the same puts — the panel must rule whether it counts as "the closed-weekend hedged return". The sqrt-impact part of the cost line needs ADV, which EOD files cannot give (vendor volume unreliable; options_daily has no SPXW): K2 is run on quoted half spreads + fees as a LOWER bound, so a K2 failure kills, a pass does not clear. Recorded warning: on F3-000008's cbbo the half spreads alone were ≈ 2.7 % of premium (349,768 / 1,350,645 × 10.4 %) vs one third of the 2022-25 close-to-close decay ≈ 2.6 %, and OptionsDX 16:00 spreads were ~2 × the 16:15 closing spread in 2022 (F3-000011): an R1 kill on K2 is likely. |
| M3 | Closed weekend Fri 16:00 → Mon 09:31 on new weekends | F3-000008 | as M2 | **BLOCKED-BY-DATA: Monday-open / 09:31 quotes** (DATA-MEMO D1; ≈ 4-11 USD of Databento windows). Only after M2's K1 passes. |
| M4 | **Weekly SPXW short-dated OTM put spread** held to the PM settlement (jump-tail premium, R-Papers-027) (F3-OPT-K) | F3-000005; F3-000006 / 06r; F3-000011; F3-000008 | F3-000005: "a successor must pre-register the premium line on its OWN short strikes (skew-inclusive …) and pass it at NW t >= 2 on 2020-25 AND 2022-25 before any book; AND its tail cap is not bought at the same skew it sells … - a sourced wing construction, not a band or a VIX switch; AND fills are pre-registered at the engine's daily-row rule …, sized inside the 10 % participation cap". F3-000011 (b): "a tail construction across the release (a wing bought in the same expiry) that brings the event-only skew above -2 and DD10 under 15 %". F3-000006r: "dead on this data: the equal-1/K OTM strip of the SPX-root monthly …" | **CLEARED (conditional)**: weekly SPXW (not the root monthly strip of F3-000005/6), unconditional weekly cadence (not event-keyed, so not F3-000011's object), held to cash settlement (no path marks). Own-strike premium line = K1 (dollar-weighted). Wing: same-expiry long put further OTM — the construction F3-000011 (b) itself names; the "not at the same skew" point is answered by AFT's finding that at a one-week tenor deep-OTM prices load on the jump tail, not diffusive skew (R-Papers-027) — **open for the panel** whether that suffices as "sourced". Same sample caveat as M1 (2020-25 leg ends 2023-12 on owned data). Participation cap: BLOCKED for the scored book (no SPXW ADV, see "INFRA lacks"). |
| M5 | **VVIX (or VIX-option IV slope) state → weekly VX returns**, Stage 1 only (F3-OPT-L) | F3-000003; F3-000004; F3-000001; F3-000002 | F3-000003: "(a) the forecast of VIX at expiry is NOT the univariate ln-VIX projection …: a pre-registered single specification using more than the VIX (the VX curve, realised variance, or the CFTC TFF hedging-demand series …) that reaches HAC t >= 2 … BEFORE a book is built; AND (b) no long leg sized by the premium sign alone …; AND (c) for the one-sided form, a sourced answer to the non-spike drawdown (short through 2021-09..2022-03 …) and the 3.35x in-market tail that is not a band change … and not a VIX-level switch (V6/V7)." F3-000004: "… AND the book is not a daily D+2 mark on a to-expiry signal …". F3-000001: "the rule no longer conditions on the term-structure slope … AND the tail hedge is not a VX calendar; AND the sizing is not the front's 20-day sigma with weekly resizing." | **CLEARED for Stage 1 only.** New state variable with a PRIMARY sign (Park, R-Papers-028: high VVIX ⇒ hedges dear ⇒ lower next-1-4-week returns to holding them); not a VIX level (VIX enters as a control), not the VX slope (F3-000001), not the implied term structure (F3-000004). Payoff horizon 1-4 weeks (Park), not to-expiry. **(c) is NOT answered**: a book stays blocked until the Stage-1 table shows the state on 2018-02-01, 2020-02-21/24, 2024-08-02, 2025-04-03 (F3-000003 K8 dates; the last two are outside OptionsDX but VVIX is in `index_daily` to 2025-06) and on 2021-09..2022-03. Expected risk: Park's sign shorts VX when VVIX is high, i.e. possibly into spikes (F3-000004's death). The IV-slope variant waits for its sign (R-Papers-029). |
| M6 | VIX-call tail hedge for a short-VX book, bought only when VVIX is low (F3-OPT-N) | F3-000001 (v); F3-000002 | F3-000001: "(v) address the unconditional short's D9 failure … with a hedge that does not consume the ~0.5 gross"; F3-000002: "SPX/VIX options or a variance-swap proxy enter the tradable set (docs/05 decision 2) …" | **CLEARED on the clauses, BLOCKED for a scored trial by INFRA (VIXO class)**. Prior is poor: OTM VIX calls lose 2.27-2.44 %/day residual unconditionally (R-Papers-028) — the hedge's cost is the question. IF-pool only. |
| M7 | ES long into CPI/NFP eves gated on the ex-ante option-implied event variance (Londono-Samadi gap from SPXW calendars) | F2-000004; F2-000003; F2-000002 | F2-000004: "the store holds a surprise or consensus series … or an options-implied move for the release (SPX options — rule 3); a dates-only ETH book keyed to CPI/NFP … is a duplicate of this kill." F2-000002 (ii): "a delta-one ES book in the market < 45 % of days fails D9's ES97.5 line … such a card needs an explicit tail-hedge design or a judge-side ruling before debate." | **DROPPED.** The clause's data condition is now met (the gap replicates at t 5.40, killed/F3-000011), but no PRIMARY source gives an ex-ante sign: HPWZ's conditioning is the contemporaneous VIX reduction inside the window (R-Papers-031), F2-000004 measured 0.1 bp (t 0.04) on NFP nights and the wrong sign for a ΔVIX gate, and F3-000011 shows the priced gap is "taken back" by the release move. Also needs a tail design (F2-000002 (ii)). |
| M8 | FOMC version of M7 (C5, F2-000003 successor) | F2-000003 | "(b) the judge side has ruled on D10's top-5 line for sparse books …" | **BLOCKED-BY-RULING** (rubrics v2.2 D10, decision point 1 of the 2026-11-15 note) — unchanged; not re-proposed. |
| M9 | Implied-dividend / box-rate (option-implied r − q) term structure as an ES or VX state | F2-000010; F2-000009; F1-000001 | F2-000010 (i): "No F2 card may time ES weekly on an end-of-day option-implied basis … built from the OptionsDX / historicaldata.net EOD chains … a different unit … is a duplicate." (ii): "any card that uses it as a liquidity-demand state must first remove the policy rate (DATA.md rule 3 …)". F1-000001: "the mapping is no longer delta-one ES exposure scaling …" | **DUPLICATE / DROPPED.** An ES position on any r − q state is F1-000001's mapping; the weekly version is F2-000010 (i); removing r needs a rate series (rule 3) and the option-implied rate itself carries a 35-65 bp convenience wedge to Treasuries (R-Papers-030), the size of the signal. Golez-type dividend-yield predictability is an annual-horizon claim (≤ 14 independent observations on 14 y). |
| M10 | Short-dated negative tail (AFT NTJV) or SPX skew as an ES timing signal | F1-000001; sweep-3 C15 | as M9 (F1-000001) | **DUPLICATE** (sweep-3 C15). AFT's t 4.5 is on 2011-15 only and on excess market returns. |
| M11 | SPX-root AM vs SPXW PM third-Friday relative pricing / the SOQ bias | F2-000006; sweep-1 R-Papers-001 | F2-000006: "the store holds SPX options (open interest / dealer positioning by strike …) … AND a post-2014 futures sample shows ≥ 10 bp per event …; or the expiring contract's own SOQ print becomes tradable …" | **DUPLICATE** (the 18 bp SOQ-over-close bias found in the AEA 2025 program, https://www.aeaweb.org/conference/2025/program/paper/N7rsBN2N , is the Baltussen-Terstegge-Whelan third-Friday object of R-Papers-001/F2-000006) **and BLOCKED-BY-DATA** (the vendor's third-Friday chain is the AM series only; no PM chain on those dates, store.md "Ambiguity"). |
| M12 | End-of-month / quarterly SPXW expiry structures (EOM, SPXQ) | none killed; F2-000002 nearest (month-end calendar) | F2-000002 (i): "no F2 card may hold a calendar-only ES position keyed to the month end …" | **DROPPED**: no PRIMARY source found (searched 2026-11-15) for a premium specific to EOM/quarterly PM expiries; closest charter F3. |
| M13 | VIX put-call-parity forward vs the VX settle (relative value) | F2-000010 (asynchrony); F3-000012 K0-d | F3-000012 recorded: "parity forward matches the VX settle (median 0.05 pts)" | **DROPPED**: the gap is one tick (0.05) at the median, inside VX's ASSUMED 1-1.5-tick half spread, and VX settles (15:15 CT) and the 16:00 VIX-option snapshot are not synchronous (R-Micro-003). No PRIMARY mechanism. |
| M14 | **F3-000012 successor (a): cheaper pre-registered hedge rule** (band hedge, R-Papers-032) (F3-OPT-M) | F3-000012 | "Retry only with (a) a different, pre-registered hedge rule whose cost is a fraction of the 0.53 % of VIX per cycle the daily Black-76 hedge costs here (e.g. a band or weekly rebalance, or an empirical delta - its own card, budget 1) AND its net line at NW t >= 2 on 2013-23 AND 2017-23 (the whole-sample leg fails even with zero hedge cost: option leg only +0.33 % t 1.59, because 2013-16 is ~0) … AND in either case the INFRA pair below exists before a scored trial." | **CLEARED (budget 1), expected R1 KILL by arithmetic.** PRIMARY support exists for the RULE (Whalley-Wilmott band). But a band changes the hedge's cost and error, not the option leg's mean: with zero hedge cost the 2013-23 line is t 1.59 < 2 (the clause's own number), so it passes only if the band hedge's GROSS is materially better than the daily hedge's on 2013-16. Included because the brief allows it; ranked last. |
| M15 | F3-000012 successor (b): sourced VX and VIX-option fees, K2 re-run unchanged | F3-000012 | "OR (b) sourced VX and VIX-option fees replacing the ASSUMED costs-1.3.0 VX numbers and the SPXO fee stand-in, re-running this card's K2 unchanged" | **DEAD BY ARITHMETIC (research kill).** Fees found (R-Costs-007/008): VX customer fee 1.40-1.51 > ASSUMED 0.75 (+0.0008 pts per put per cycle), VIX customer fee 0.25 < stand-in exchange 0.60 (−0.0035 pts). Net −0.0027 pts on a 0.136-pt cost = +0.014 % of VIX: K2 whole −0.20 % → ≈ −0.19 % (t ≈ −0.86), POST +0.21 % → ≈ +0.22 % (t ≈ +0.95). 98 % of the VX hedge cost is the ASSUMED half spread, which the clause does not reopen. |
| M16 | Front- vs second-month SPX variance calendar (Dew-Becker front-claim premium, sweep-2 R-Papers-019) | F3-000005; F3-000006r; F3-000001 (ii) | F3-000005: "the ATM/25-delta short straddle/strangle on the SPX root is dead on this window"; R-Papers-019: claims from two months out carry ≈ 0 premium | **DUPLICATE (adjacent)**: the long second-month leg carries ≈ 0 premium (R-Papers-019), so the calendar's gross ≤ the dead short front leg's (ATM t −0.39); a wing version is F3-000006r's dead scope. |
| M17 | Long-sample (2010-2023) wing variance strip — F3-000006r (a)'s "longer sample" route | F3-000006r; F3-000006 | F3-000006r: "Retry only with (a) a premium line on the book's own sold strikes … on NEW data (… or a longer sample), AND (b) a tail hedge that pays on rebound days (not a put strip), AND (c) quotes on every session of the cycle …" | **BLOCKED-BY-SOURCE**: (a) and (c) are now met by the 14-year EOD chain, but no PRIMARY source was found for a tail hedge that "pays on rebound days" (candidates considered: long VIX puts — overpriced per HSST (R-Papers-026) and unsourced as a hedge; long OTM calls — unsourced). Not proposed; the panel may reopen it if a Researcher finds (b). |
| M18 | Weeknight short of delta-hedged SPX options (F3-OPT-H) | F3-000006r (c); F1-000003r | as sweep-3 C6 | **BLOCKED-BY-DATA** (every-day open quotes, DATA-MEMO D1 extended to every session ≈ 55 USD SPX + SPXW): unchanged; M1 is the EOD-measurable part (night + expiry session). |

## b. Ranked pool

Common to every card: `cost_version: costs-1.3.0` (for SPXW/VIXO options the engine has no quote fill from `options_eod`
and no ADV — every K2 below is a quoted-spread + sourced-fee LOWER bound, never a pass of the engine cost line). `budget: 3`
unless stated. Ids are placeholders (letters continue after F3-OPT-I); the panel assigns real ids. Every K-line reads only
`options_eod`, `index_daily`, `bars_1m`, `futures_daily`, `macro_events` through `Store.as_of`. Sub-sample rule (panel
practice): whole 2010-2023 AND a structural post-2016 sample (exchange dates, R-Regime-003), with ex-2020 and ex-2022
reported; no sub-era chosen after a result.

**What the engine / INFRA lacks for a SCORED trial on any options card below (K-lines need none of it):** (1) SPXW PM
settlement (cash settle to the official SPX 16:00 close on the expiry date; the engine settles SPXO at `SPX.SET` only);
(2) quote fills from `options_eod` bid/ask at the 16:00 snapshot (engine quote fills read only `options_quotes_marks`, the
2020-25 cycle days); (3) an ADV/volume source for SPXW sqrt impact and the 10 % participation cap (`options_daily` holds the
SPX root only; OptionsDX volume is unreliable) — an INFRA-B ruling is needed on what replaces it; (4) for VIX options: the
INFRA-A/B VIXO pair of killed/F3-000012 (parser, VRO settlement, costs.yaml VIXO class with sourced fees — R-Costs-008);
(5) the chain's 16:00 asynchrony correction (R-Micro-003) for any hedge executed in ES.

### POOL-READY-ON-OWNED-DATA (falsifiable with Store.as_of on the public set, EOD quotes only, no purchase)

**Rank 1 — F3-OPT-O: last-day SPXW premium (sell next-session-expiring PM puts at the 16:00 bid, hold to the PM settlement)**

| field | content |
|---|---|
| hypothesis_id | F3-OPT-O (placeholder) |
| mechanism | Who pays: buyers of the shortest-dated S&P 500 puts pay dealers for jump-tail and overnight inventory risk that cannot be delta-hedged while the market is closed. PRIMARY: short-dated deep-OTM S&P puts price a negative jump tail ~an order of magnitude above its physical counterpart (Andersen-Fusari-Todorov 2017, R-Papers-027); delta-hedged SPX option returns are negative overnight (Muravyev-Ni 2020, R-Papers-021, sign only). Store evidence already recorded: the expiring SPX-root put's last-night hedged premium is +64 % of its close print, t 4.17 (2020-25) / 2.72 (2022-25) equal-weight (killed/F3-000009 reusable evidence) — that card died on costs and dollar weighting, on the root/SOQ contract. Why persistent: the night cannot be hedged; the event density (≈ 40/yr Thursday→Friday pairs 2010-16 after dropping the 12 SPX-root expiry weeks, ≈ 90/yr Tue→Wed and Thu→Fri 2016-08..2022-04, ≈ 190/yr every weekday pair from 2022-05; weekend spans excluded) is set by the listing grid (R-Regime-003). |
| exact_change | One strategy config + INFRA items (1)-(3): on each session D whose next session E = D + 1 calendar day has a PM SPXW expiry (exclude E = an SPX-root AM expiry date and every weekend/holiday span), sell L lots of each SPXW put with K / S_D in [0.98, 1.00] (S_D = the chain's `underlying_close`) and bid > 0 at the 16:00 bid; static ES hedge of the entry delta at the first ES bar after the snapshot, closed at 16:00 on E; options cash-settle at the SPX close on E. GRID G0 puts, G1 = G0 + calls in [1.00, 1.02] (straddle). Diff ≈ 80-120 lines of strategy/config once INFRA exists. |
| expected_rubric_move | D2/D6: the recorded premium is large in premium units but small in dollars (F3-000009: dollar-weighted t 1.30 / 0.48); D10 friendly (≈ 40 → 90 → 190 events/yr by era); D9: one-night gap risk on every event (2020-03, 2022 CPI mornings) — skew must be shown first. |
| falsification (cheapest Critic line, owned) | K0: per-year count of eligible events and quoted strikes; share of the entry-reference error explained by the last-5-minute ES move (R-Micro-003; F2-000010 diagnostic). K1 (mark-free, DOLLAR-weighted per F3-000009 (b)): Σ(bid − payoff − static-hedge P&L) / Σ bid over events, hedge P&L = −Δ_D × (SPX close_E − S_D); NW t ≥ 2 on 2010-2023 AND 2017-2023 (ex-2020 and ex-2022 reported; 2020-23 and 2022-23 reported for the clause's samples); unhedged line reported. K2: K1 net of the quoted half spread at entry (no exit: cash settlement), sourced fees (SPX customer + SPXW surcharge 0.13 + licence 0.17, R-Costs-008 / sweep-3 R-Costs-003) and the ES hedge round trip; m0 = gross / cost ≥ 3 (F3-000009 (c)). K3: event-P&L skew > −2 and DD10 ≤ 15 % at the 10 % rescale on G0 (stress days listed). KILL if K1 fails on either sample or m0 < 3. |
| cost_version | costs-1.3.0 (+ sourced fees as a sensitivity line) |
| budget | 3 |
| prior_art | F3-000009 (root monthly, trade prints, SOQ, dead on costs: m0 1.81, dollar-weighted t 1.30); F3-000008 (weekend, dead); F3-000011 (event-keyed SPXW calendars, dead). Difference: PM SPXW contract with a cash close settlement, sold at a quoted bid, every eligible weekday night 2010-2023, not event-keyed. |

**Rank 2 — F3-OPT-J: every-weekend OTM put premium, close-to-close (Terstegge window) on 14 years of EOD quotes**

| field | content |
|---|---|
| hypothesis_id | F3-OPT-J (placeholder) |
| mechanism | Dealers' unhedgeable weekend inventory risk in S&P 500 puts (Terstegge 2025 WP, R-Papers-023: weekend delta-hedged OTM-put −495.9 bp of price vs −53.4 bp intra-week post-2006, DiD t 4.05; Jones-Shemesh 2018 JF, R-Papers-022). Store evidence: close-to-close weekend decay of OTM SPX-root puts −7.8 % of mid per weekend, t −5.31, on 2022-25 cbbo (killed/F3-000008 reusable evidence). |
| exact_change | Strategy config: each last session of a week D (Friday or holiday-shifted) to the next session M, the put set = every SPX/SPXW put with K / S in [0.85, 0.97] (F3-000008's band, held fixed) of the nearest expiry with ≥ 5 sessions remaining after M, quoted bid > 0 at D; sell at the D 16:00 bid, buy back at the M 16:00 ask; delta hedge at D with the chain's delta and `underlying_close` (ES at the first bar after the snapshot in the book). Diff ≈ 80 lines once INFRA (2)-(3) exists. |
| expected_rubric_move | D10 friendly (≈ 50/yr); D2 doubtful: two quoted crossings per weekend against a ≈ 5-8 % of premium decay; D9: crash weekends are in sample (2020-02-28 → 03-02, 2020-03 weekends). |
| falsification (cheapest Critic line, owned) | K0 as F3-OPT-O. K1 (mark-free, mids at both 16:00 snapshots, hedge with the chain's own underlying): buyer's delta-hedged return over the weekend, equal- and dollar-weighted, NW t ≤ −2 on 2010-2023 (the "whole pre-registered sample" of F3-000008 (a)) AND on 2016-08..2023 (Monday SPXW era). DiD: weekend minus the same puts' Thursday 16:00 → Friday 16:00 return, NW t ≤ −2 on both samples. K2 (lower bound): quoted half spreads at both snapshots + sourced fees < one third of the measured weekend decay on the book's own strikes — if the quoted spread ALONE fails, KILL; a pass is not an engine pass (sqrt impact not computable on EOD). |
| cost_version | costs-1.3.0 |
| budget | 3 |
| prior_art | F3-000008 (SET weekends only, 66 on 2020-25 cbbo; close-to-close passed on 2022-25 but the whole sample and the DiD failed); sweep-1 R-Papers-012 (VX weekend, dead). Difference: every weekend 2010-2023 (~700), the published close-to-close window, quoted bid/ask at both ends. |

**Rank 3 — F3-OPT-K: weekly SPXW put spread held to the Friday PM settlement (short-dated jump-tail premium)**

| field | content |
|---|---|
| hypothesis_id | F3-OPT-K (placeholder) |
| mechanism | Short-dated deep-OTM S&P 500 puts price the negative jump tail at ~10× its physical size, separately from diffusive volatility (AFT 2017, R-Papers-027, PRIMARY); weekly options isolate it because at a one-week tenor deep-OTM relative prices are "largely independent of the level of diffusive volatility". Peer precedent for the weekly cadence: Cboe WPUT (R-Peer-002, background only). |
| exact_change | Each Friday D whose next Friday E is an SPXW PM expiry that is not an SPX-root AM date (≈ 40 weeks/yr), sell 1 SPXW put at moneyness m = ln(K/F)/(σ_ATM √τ) nearest −0.5 and buy 1 at m nearest −2.0 (same expiry; F = parity forward from the D chain, F2-000010 helper), at the D 16:00 bid / ask; unhedged (G0) or static ES delta hedge (G1); cash-settled at the SPX close on E. ≈ 80 lines once INFRA (1)-(3) exists. |
| expected_rubric_move | D10 friendly (40/yr); D9 bounded by the wing (max loss = strike width − credit); D2 doubtful (two quoted entries, the wing costs part of the credit). |
| falsification (cheapest Critic line, owned) | K0: coverage by year (SPXW < 8 % of volume in 2011 — expect gaps 2010-11). K1 (own short strike, dollar-weighted, F3-000005): Σ(bid − payoff) / Σ bid on the short leg alone, NW t ≥ 2 on 2011-2023 AND 2016-2023 (2020-23 and ex-2020 reported). K1b: the spread's gross (short − long, at quotes) > 0 at NW t ≥ 2 on both samples. K2: net of quoted half spreads + sourced fees, m0 ≥ 3. K3: event skew > −2, DD10 ≤ 15 %, 2020-02/03 and 2022 weeks listed. |
| cost_version | costs-1.3.0 |
| budget | 3 |
| prior_art | F3-000005 (front-month root strangle + 10-delta cap, premium t −0.39), F3-000006/06r (root monthly 1/K strip), F3-000011 (event-keyed SPXW calendars). Difference: one-week SPXW, unconditional cadence, same-expiry wing, held to cash settlement. Overlaps F3-OPT-O in mechanism; the panel should run O first and count both in N. |

**Rank 4 — F3-OPT-L: VVIX state → weekly VX returns (Stage 1 only; no book)**

| field | content |
|---|---|
| hypothesis_id | F3-OPT-L (placeholder) |
| mechanism | High vol-of-vol makes tail hedges dear and lowers their subsequent 1-4-week returns (Park 2015, R-Papers-028, PRIMARY; t −3.6..−5.5 on 2006-12); a long VX position is a tail hedge, so its expected return should fall in VVIX after controlling for the VIX level. Alternative state (sign pending): VIX-option IV slope (Yoon-Ruan-Zhang 2022, R-Papers-029). |
| exact_change | Stage 1 is a regression, not a strategy: weekly same-contract VX return (nearest with ≥ 10 sessions, settle at D+1 → settle at D+6, the engine's availability) on VVIX_D (index_daily), with ln VIX_D and the F3-000003 B1 projection premium P_D as controls. No book before Stage 1 passes AND F3-000003 (c) is answered. |
| expected_rubric_move | none (Stage 1). A later VX book is the F3 carry family's D9 problem. |
| falsification (cheapest Critic line, owned) | S1-a: coefficient on VVIX NW t ≤ −2 (long-VX sign) on 2013-05..2023-12 AND 2016-2023 (2013-05..2025-06 reported: VVIX and VX run to 2025-06 in the store). S1-b (F3-000004's bar): encompassing beyond P_B1, HAC t ≥ 2 on 2014-25 and the full sample. S1-c: the state table on 2018-02-01, 2020-02-21, 2020-02-24, 2024-08-02, 2025-04-03 and over 2021-09-02..2022-03-07 (F3-000003 (c)); if the gate says "short" on ≥ 2 of the four spike dates, KILL regardless of t. |
| cost_version | costs-1.3.0 (VX numbers ASSUMED; sourced fees R-Costs-007 as a sensitivity) |
| budget | 1 (Stage 1) |
| prior_art | F3-000003 (Cheng premium state, t 1.70), F3-000004 (implied-term-structure forecast, short into spikes). Difference: a state from the VIX-OPTION surface (vol-of-vol), sign sourced, VIX level as a control. |

**Rank 5 — F3-OPT-M: F3-000012 successor, band VX hedge (budget 1; expected R1 kill by arithmetic)**

| field | content |
|---|---|
| hypothesis_id | F3-OPT-M (placeholder) |
| mechanism | Unchanged from F3-000012 (HSST vol-of-vol premium, R-Papers-026; store: +0.98 %/month t 4.15 POST); the only change is the hedge RULE: Whalley-Wilmott no-trade band around the Black-76 delta, rehedging to the band edge (R-Papers-032, PRIMARY for the rule). |
| exact_change | F3-000012 line H with the daily rehedge replaced by: rehedge only when |Δ_target − Δ_held| > 0.25 × |Δ_target at entry|, to the band edge (one fixed width, no grid). ≈ 15 lines in the F3-000012 script. |
| expected_rubric_move | none scored (INFRA pair absent); K-lines only. |
| falsification (cheapest Critic line, owned) | F3-000012's K2 unchanged except the hedge: net line NW t ≥ 2 on 2013-05..2023 AND 2017-23 (clause). Pre-stated arithmetic: with zero hedge cost the 2013-23 line is +0.33 %, t 1.59 (clause text) ⇒ the band passes only if its hedge GROSS on 2013-16 beats the daily hedge's by enough to lift t above 2; otherwise KILL in R1. Report the band's hedge cost as a share of the daily 0.0898 pts. |
| cost_version | costs-1.3.0 (+ R-Costs-007/008 fees as the sourced line) |
| budget | 1 (the clause's own budget) |
| prior_art | F3-000012 (daily Black-76 hedge, K2 net t −0.93 / +0.91). |

### POOL-READY-IF-<data> (prices in DATA-MEMO.md)

| rank | card | IF dataset (price) | mechanism (PRIMARY) | cheapest falsification once bought | clause it reopens |
|---|---|---|---|---|---|
| 1 | **F3-OPT-J′** closed weekend Fri 16:00 → Mon 09:31 on 2014-2025 weekends | IF Monday-open 09:30-09:32 cbbo-1m (D1, ≈ 3.7 USD SPX / 11.3 USD SPX + SPXW, estimate) — only if F3-OPT-J's K1 passes | R-Papers-023 / -022 | F3-000008 (a) on ~600 weekends, DiD vs the Friday session | F3-000008 (a) |
| 2 | **F3-OPT-O / J / K extended to 2024-01..2025-06** (the clauses' "2022-25" legs) | IF SPXW EOD 2024-25 (DiscountOptionData 2020-25 bundle 149 USD, R-Costs-006; not in the reopen map) | as above | the same K1 on 2022-25 | F3-000009 (b), F3-000005 (2020-25 / 2022-25 samples) |
| 3 | **F3-OPT-N** VVIX-timed VIX-call tail hedge on a fixed short-VX book | IF the INFRA-A/B VIXO pair (no data purchase; K1 owned: VIX-call returns 2010-23 split by VVIX) | R-Papers-028 | hedge's cost per year vs the short's ≈ 0.5 gross (F3-000001 (v)) | F3-000002, F3-000001 (v) |
| 4 | **F3-OPT-H** weeknights | IF every-session open window (D1 extended, ≈ 55 USD) | R-Papers-021 | as sweep-3 C6 | F3-000006r (c) |
| 5 | **C9** option-implied ES basis | IF synchronous close NBBO 2014..2025-06 (D2, ≈ 39 USD SPX root, estimate) | Hazelkorn-Moskowitz-Vasudevan | the slow component, NW t ≤ −2 on 2014-23, lag-1 distinguishable | F2-000010 — low prior: the EOD slow component had t −0.91 |

Pool count: 5 owned-data cards (O, J, K, L; M expected to die in R1), 5 data/INFRA-conditional items; 1 BLOCKED-BY-RULING
(M8), 1 BLOCKED-BY-SOURCE (M17), 5 DUPLICATE/DROPPED (M7, M9-M13, M16 — the panel must not see them again), 1 route killed
by arithmetic (M15).

## c. F4 (ML) candidates — single pre-registered specifications on alive base cards

Every setting is one trial in the global N; no grids. Features: `features/registry.yaml` (six features on this branch:
`rv_rth_30m`, `vx_term_slope`, `days_to_next_fomc`, `vix_term_state`, `cftc_dealer_net_es`, `spx_option_volume_total`;
the HAR4 features are still NOT registered) plus ONE named addition each, which INFRA-A must register first (unscored).

MinBTL (`scripts/minbtl_out.txt`): the base cards' window is 2010-2023 (14.0 y ⇒ N_max 18 at SR 0.5, 411 at SR 0.8); the
post-2016 samples the cards must also pass are 8.0 y (7 / 48). The whole project shares these numbers: O, J, K at budget 3
plus L and M at 1 = 11 trials; two F4 trials make 13 ≤ 18 at SR 0.5 — but only 7 fit if a claim is made on 2016-2023
alone, so at most ONE F4 card may be run unless a base card's claim is on the full 14 years.

| id | model (fixed, one trial) | target and book | features (registry + one addition) | MinBTL statement | gate before any slot |
|---|---|---|---|---|---|
| F4-D | ridge regression, λ = 1 on inputs z-scored with expanding means/sds, expanding window from the 250th event, no tuning | F3-OPT-O's per-event dollar-weighted hedged seller return; book = O G0 sized L × clip(ŷ / σ̂_ŷ, 0, 1) (never long options) | `vix_term_state`, `rv_rth_30m`, `days_to_next_fomc`, `spx_option_volume_total` + addition `vvix_close` (index_daily VVIX, R-Papers-028) | T 14.0 y: 18 trials at SR 0.5 project-wide; O uses ≤ 3 ⇒ F4-D is trial 4 of the O line | O's K1 passes on both samples (F1-000003r: "the forecast cannot sign a book whose gross is negative") |
| F4-E | logistic regression, L2 penalty C = 1.0, expanding window from the 100th weekend, threshold p > 0.5 fixed | P(weekend buyer's hedged return < 0) for F3-OPT-J; book = J only on weekends with p > 0.5 | `vix_term_state`, `vx_term_slope`, `rv_rth_30m` + addition `put_iv_minus_rv_fri` (Friday 0.85-0.97 put-set IV² − rv_rth_30m, from options_eod; must be registered by INFRA-A) | same 18 / 7 arithmetic; a claim restricted to 2016-08..2023 tolerates 7 project-wide | J's K1 and DiD pass on 2010-2023 |

No F4 card on F3-OPT-K (same mechanism family as O; its gate would duplicate F4-D) or on F3-OPT-L (Stage 1 is itself the
forecast). No ES or VX-daily F4 card (F1-000001 mapping; F3-000004 "not a daily D+2 mark").

## d. Data memo

`DATA-MEMO.md`: exactly the three datasets of the reopen map — Monday-open / 09:31 SPX option quotes (D1), minute-synchronous
SPX NBBO 2014..2025-06 (D2), sourced VX and VIX-option fee schedules (D3, free, done in this sweep). Headline: D3 closes
route (b) of F3-000012 by arithmetic; D1 and D2 are purchasable by the minute-window for ≈ 4-11 USD and ≈ 39-121 USD
(estimates) instead of 820-1,727 USD a year-range — but neither should be bought before an owned K1 passes.

## Research KPI (docs/07 §4.2 rule 4): which pool items this sweep's evidence kills or downgrades

1. **Killed: F3-000012 successor route (b)** ("sourced VX and VIX-option fees … re-running this card's K2 unchanged",
   reopen map row 4): the sourced fees move K2 by +0.014 % of VIX per cycle; the VX fee is HIGHER than assumed. Source:
   R-Costs-007, R-Costs-008.
2. **Downgraded: F3-000012 successor route (a)** (hedge rule): carried as F3-OPT-M with an R1 kill expected — a hedge rule
   cannot lift the option leg's own 2013-23 t 1.59 (killed/F3-000012 clause; R-Papers-032 supports the rule only).
3. **Downgraded: reopen-map C7 / F3-OPT-H via "OptionsDX 30-min snapshots 3 USD/yr"**: the first snapshot's clock time is
   unverified (the public sample is an SPY EOD file) and the EOD file's own 16:00 lag may carry over; the sourced route
   is Databento 09:30-09:32 windows (≈ 3.7-11.3 USD). Source: R-Costs-009, R-Micro-003.
4. **Downgraded: reopen-map C9 via OptionsDX intraday**: OptionsDX minutely exists for 2019-2023 only (5-minute 2016-23), so
   it cannot meet F2-000010's "every session from 2014 … AND … 2024-01..2025-06". Source: R-Costs-009.
5. **Dropped before debate: the F2-000004 reopen route "options-implied move for the release"** for CPI/NFP ES eves (data
   condition met, no PRIMARY ex-ante sign). Source: R-Papers-031 (+ killed/F3-000011 reusable evidence).
6. **Pre-empted duplicates:** AFT's NTJV and box-rate / implied-dividend states as ES timing (M9, M10), the SOQ bias (M11).
   Sources: R-Papers-027, R-Papers-030, the AEA 2025 program entry.

## Open items for the coordinator

1. Panel rulings needed before debates: (i) F3-OPT-J — does F3-000008 (a)'s "closed-weekend hedged return" admit the
   close-to-close window with the Thursday→Friday DiD; (ii) F3-OPT-O/K — the clause samples "2020-25 AND 2022-25" end in
   2023 on owned data: accept 2010-2023 + 2017-2023 as the pre-registered pair, or treat the 2024-25 leg as BLOCKED-BY-DATA;
   (iii) F3-OPT-K — whether a same-expiry wing justified by AFT counts as a "sourced wing construction" (F3-000005).
2. INFRA-B ruling needed for any scored SPXW trial: what replaces ADV for sqrt impact and the participation cap when the only
   volume is the unreliable vendor field.
3. R-Papers-029's sign must be read from the open-access typeset paper by someone whose host passes Wiley's bot wall.
4. HAR4 features still absent from `features/registry.yaml` (same as sweep 3).

## Not written

- **SPXW quoted spreads by era from a published source**: none found (AFT Figure 6 plots spreads by moneyness for 2011-2015
  but gives no table). The owned `options_eod` bid/ask is the measurement; every K0/K2 above reports it by year.
- Fee schedules before 2018 (CFE) and for VIX options after 2020-02 (Cboe Options) were not read; the arithmetic in R-Costs-008
  shows no plausible fee level changes the F3-000012 verdict.
- No PRIMARY source found for EOM/quarterly SPXW-specific premia (M12) or for a rebound-day tail hedge (M17).
