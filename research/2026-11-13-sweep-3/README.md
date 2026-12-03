# Research sweep 3 (2026-11-13) — hypothesis pool for the RSI-loop reopening (RESEARCH-SWEEP-003, run_e17ea14a45fa)

Researcher output per docs/07 §4 (notes only: no trial, no ledger slot, no score, no data read). Phase 1 closed as a
documented negative result (`docs/decisions/2026-11-13-phase1-negative-result.md`: 21 hypotheses killed, N = 0). The
reopening memo binds: a new Phase needs (a) a mechanism claim not already in the failure library — every
`do_not_retry_unless` clause binds — and/or (b) the data the kills named as missing. This sweep produces (1) 13 graded
notes, (2) the failure-library cross-check of every mechanism considered, (3) a ranked pool split into cards that can be
falsified on the owned public set through `Store.as_of` only and cards that need named data, (4) an F4 section with the
MinBTL arithmetic, (5) a priced data memo (`DATA-MEMO.md`, Databento metadata quotes only, nothing bought), (6) the
research KPI line.

Every PnL-like number in this directory is a published, gross-of-cost figure from a source, never a store measurement;
nothing here is evidence of PnL (CLAUDE.md rule 6). Retrieval date of every source: 2026-11-13 (PST). Rule 5: no market
fact dated after 2025-06-30 is used; the two post-cutoff documents seen (Terstegge's 2025-11 working-paper version, whose
data end in 2023; a 2026 Cboe fee filing) are flagged in their notes, and the second is not used.

## Notes written (continuing the numbering of sweeps 1–2)

| note | beat | claim (short) | grade | used for |
|---|---|---|---|---|
| R-Papers-021 | Papers | Muravyev–Ni 2020 JFE: delta-hedged SPX option returns −0.7 %/day, negative overnight, positive intraday | PRIMARY (abstract); magnitudes WEAK | F3-OPT-D/E/H mechanism (sign only) |
| R-Papers-022 | Papers | Jones–Shemesh 2018 JF: option returns lower over nontrading periods (weekends), mispricing of closed-market variance | PRIMARY (abstract) | F3-OPT-D mechanism |
| R-Papers-023 | Papers | Terstegge 2025 WP: weekend OTM-put delta-hedged −495.9 bp vs intra-week −53.4 bp post-2006 (DiD t 4.05); dealers' unhedgeable inventory risk | PRIMARY | F3-OPT-D mechanism + effect size |
| R-Papers-024 | Papers | Londono–Samadi 2023 Fed IFDP 1376: event-spanning SPX expiries priced +44..+134 bp IV, FOMC VRP +44 % | PRIMARY | F3-OPT-F/G, F2-000003 successor |
| R-Papers-025 | Papers | Wright 2020 NBER 28306: one-day E-mini options carry a realised event-day VRP, larger on FOMC days | PRIMARY (sign convention to confirm) | F3-OPT-G |
| R-Papers-026 | Papers | Huang–Schlag–Shaliastovich–Thimme 2019 JFQA: VIX-option vol-of-vol premium, OTM VIX puts −2.44 % of index/month, t −3.24 | PRIMARY | F3-OPT-I |
| R-Micro-001 | Microstructure | Cboe SPX hours (RTH / curb / GTH 20:15–09:25), root stops Thursday and settles to the SOQ, SPXW to 16:00 on expiry | PRIMARY | card design (weekend = the only fully closed window) |
| R-Micro-002 | Microstructure | Muravyev–Pearson 2020 RFS: timed traders pay < 40 % of conventional option spreads | SECONDARY | background only: no cost relaxation |
| R-Costs-002 | Costs | Databento metadata quotes Q1–Q26 (cbbo, SPXW, VIX options, VX 1-minute, ES trades, OPRA statistics) | PRIMARY (vendor API) | DATA-MEMO |
| R-Costs-003 | Costs | Cboe SR-CBOE-2020-011: customer SPX 0.36/0.45, licence 0.17, SPX execution surcharge 0.21 per contract | PRIMARY | costs-1.3.0 SPXO fee 0.60 check (gap ≤ 0.23/side, immaterial) |
| R-Costs-004 | Costs | VIX index 1-minute: not on Databento; FirstRate Data 2008+ (price not shown); Cboe daily only | PRIMARY (vendor pages) | DATA-MEMO (UNQUOTED) |
| R-Regime-002 | Regime | Cboe 2023: 0DTE 5 % (2016) → > 40 % (2022) → 50 % (Aug 2023) of SPX volume; MM net gamma small; "no discernible market impact" | PRIMARY | root-liquidity caveat; downgrades gamma cards |
| R-Peer-001 | Peer Practice | Israelov (AQR) 2019: protective puts ineffective vs divesting when options carry a VRP | PRIMARY (qualitative) | tail-hedge design of every short-premium card |

Arithmetic scripts (no data access): `scripts/quote.sh` (Databento `metadata.get_cost` / `get_billable_size`, REST,
read-only) → `scripts/databento_quotes_out.txt`; `scripts/minbtl.py` (exact Bailey et al. E[max_N]) → `scripts/minbtl_out.txt`.

## a. Failure-library cross-check (every mechanism considered)

Verdicts: **CLEARED** (the clause is met or the mechanism is outside its scope — why given), **BLOCKED-BY-DATA** (data
named), **BLOCKED-BY-RULING** (a judge-side ruling the clause names), **DUPLICATE** (dropped; not re-proposed),
**DROPPED** (no PRIMARY source or fails a family bound on recorded numbers). Clause text is quoted verbatim from
`docs/knowledge/F{1,2,3}/killed/<id>.md` (abridged with "…" only).

| # | candidate mechanism | nearest killed id(s) | clause it must clear (verbatim) | verdict and why |
|---|---|---|---|---|
| C1 | **Weekend variance premium on SPX-root OTM puts, SET Friday → next trading day** (F3-OPT-D) | F3-000006r; F1-000003r; F3-000005 | F3-000006r: "dead on this data: the equal-1/K OTM strip of the SPX-root monthly over any band with a floor in [0.75, 0.88] F and a ceiling in [1.04, 1.15] F, sold at the E_k NBBO, h = 1 or 2 … Retry only with (a) a premium line on the book's own sold strikes that passes NW t >= 2 on 2022-25 against close-to-close RV on NEW data …, AND (b) a tail hedge that pays on rebound days (not a put strip), AND (c) quotes on every session of the cycle if any daily-path line is to be read." F1-000003r: "Retry only with a different payoff whose gross on 2022-25 is positive at 0x on real quotes BEFORE any forecast mapping is attached …, and with cost lines that include the engine's sqrt impact." F3-000005: "… pre-register the premium line on its OWN short strikes … NW t >= 2 on 2020-25 AND 2022-25 before any book; AND its tail cap is not bought at the same skew it sells …" | **CLEARED (conditional)**. Different payoff: a one-weekend hold (≈ 66 h of closed market), not a cycle-length strip (h counts cycles in F3-000006r) — the dead scope lists strips held h = 1–2 cycles. (c) met: both sessions are purchased cycle days with NBBO. F1-000003r's line is the card's K1 (gross > 0 at 0x on the cbbo mids before any mapping; cost line with sqrt impact). F3-000005's premium-line obligation is K1 on the card's own strikes. **Open for the panel:** whether F3-000006r (a) "NEW data" binds a different payoff on the same quotes (this sweep reads it as binding the strip's cycle premium only); (b)/F3-000005 cap: the card pre-registers size control (R-Peer-001) and a far-OTM cap that must pass the §9.31 effect test — no put strip. Not a duplicate of R-Papers-012 (sweep 1, VX version of the same weekend decay, dead because VX does not inherit it). |
| C2 | **SET-eve night premium of the expiring root monthly** (Thursday row → Friday SOQ) (F3-OPT-E) | F3-000005; F1-000003r; F2-000006 | F3-000005 (as above, own-strike premium line + cap not at the same skew + "fills are pre-registered at the engine's daily-row rule (the eligible row's open)"); F1-000003r (as above); F2-000006: "… or the expiring contract's own SOQ print becomes tradable in the engine (an SPX SOQ series for the final settlement, so the long leg can be held into the settlement itself …)" | **CLEARED (conditional)**. One session + one night held to the SOQ, payoff fixed by the owned `SPX.SET` row: no intermediate mark (K0-c cannot bind). Engine rule: eligible row = Thursday's row open → the hold mixes Thursday's session (positive leg per R-Papers-021) with the night — the card states it. F2-000006 is an ES-drift kill; this is option variance, and the SOQ is now the payoff (the clause's own reopen object). F1-000003r's "real quotes" cannot be met on Thursdays with owned data (cycle days are Fri + next day): owned test = trade prints; quotes = DATA-MEMO item M3 (≈ 31 USD). |
| C3 | **Scheduled-release (FOMC/CPI) variance premium on SPX-root monthlies, 1-day hold** (F3-OPT-F) | F3-000005; F2-000004 | F3-000005: "… a sourced wing construction, not a band or a VIX switch …"; F2-000004: "the store holds a surprise or consensus series … or an options-implied move for the release (SPX options — rule 3); a dates-only ETH book keyed to CPI/NFP … is a duplicate of this kill." | **CLEARED on the clauses** (options are in the store; the event is a sourced premium object — R-Papers-024/025 — not a band or a VIX switch; not an ES dates-only book) **but expected KILL in R1 on cost** (arithmetic under the card): on a ~21-trading-day monthly the event is one day of the variance, so the crush is a fraction of a vol point against four proxy half-spreads. Kept in the owned pool only as the cheap falsification of the SPXW version. |
| C4 | Event-spanning short-dated (SPXW) variance premium, treatment − control expiry (F3-OPT-G) | F3-000005; F2-000004 | as C3 | **BLOCKED-BY-DATA: SPXW** (the `SPX.OPT` parent holds no SPXW; DATA.md). R-Papers-024 measures it on 7–21-day dailies/weeklies, R-Papers-025 on one-day options. |
| C5 | Pre-FOMC drift re-keyed to an options-implied FOMC-uncertainty state (F2-000003 successor) | F2-000003; F2-000007 | F2-000003: "(a) the card is re-keyed to the uncertainty state as the CANDIDATE …, AND (b) the judge side has ruled on D10's top-5 line for sparse books … or the design dilutes the book …, AND (c) a drawdown argument at the whole-series 10 % rescale (k ≈ 30) is given before debate." | **BLOCKED-BY-DATA: SPXW** (an FOMC-specific implied variance needs the expiry grid around the meeting; monthlies cannot isolate one day) **and BLOCKED-BY-RULING** (D10 sparse-book ruling still owed). |
| C6 | Weeknight short of delta-hedged SPX options (Muravyev–Ni night leg) (F3-OPT-H) | F3-000006r; F1-000003r | F3-000006r (c) "quotes on every session of the cycle if any daily-path line is to be read"; F1-000003r (as C1) | **BLOCKED-BY-DATA: every-day SPX cbbo-1m** (Q1, 315.36 USD). Owned quotes contain no weeknight (cycle days are Fri + Mon). Expected cost-heavy: two crossings per night (the WEAK summary of R-Papers-021 says spreads defeat it). |
| C7 | Weekly weekend book (C1 on every weekend: 52/yr) | as C1 | as C1 | **BLOCKED-BY-DATA: Friday + Monday SPX cbbo** (≈ 125 USD estimate from Q22/Q24/Q26 per-day quotes; or Q1). Raises the D10 activity from 12 to ~52/yr (Gaussian-null SR need 1.0 → ≈ 0.55, sweep-1 table). Only after C1's K1 passes. |
| C8 | Vol-of-vol premium: short OTM VIX puts (F3-OPT-I) | F3-000002; F3-000001 | F3-000002: "SPX/VIX options or a variance-swap proxy enter the tradable set (docs/05 decision 2); or intraday VX bars with a B6 twin and B11 scenario; …" | **BLOCKED-BY-DATA: VIX options** (Q17 28.69 USD daily 2013-25; Q16 69.66 USD cbbo 2020-25) **plus INFRA** (no VIX-option class in costs-1.3.0 / engine; settlement to the VRO SOQ). The clause itself names VIX options as the reopen. |
| C9 | ES timing on the option-implied futures basis (forward from put–call parity vs the ES quarterly with the same SET) (F2 successor of F2-000009) | F2-000009; F1-000001 | F2-000009: "the full futures–spot basis is in the store (risk-free rate and expected dividends — DATA.md rule 3 — or the ES calendar-spread reduced form …), the state is the BASIS the paper's time-series strategy actually uses (Eq. 20), and a post-2014 single-index test shows t ≥ 2 with the lag-1-week signal distinguishable; …" | **BLOCKED-BY-DATA: synchronous every-day quotes + a longer option sample** (parity forward needs synchronous C/P/ES; owned trade closes are asynchronous and the signal is ≲ 1 index point; options start 2020, the clause asks post-2014: Q12 + Q1/Q13). Also bound by F2-000009 (ii) (multi-month regime bet fails D9 structurally) — a resubmission must show episode lengths first. |
| C10 | ES calendar spread vs option-implied box rate at the quarterly roll | F2-000009; sweep-1 R-Papers-008 | as C9 ("… or the ES calendar-spread reduced form of R-Papers-006/010 as a separate card with its own R1") | **DROPPED**: no PRIMARY effect size found for the roll-week path (R-Papers-008 was NEEDS-SOURCE and still is); the store drops the ES spread symbols (DATA.md: 150 spread symbols discarded), so legging costs 2 × 2.1 bp; 4 events/yr (D10 need SR 1.8). |
| C11 | Dealer net gamma (from OPRA open interest) conditioning intraday ES or the SOQ event | F2-000001; F2-000006 | F2-000001: "… or an external dataset documents the option-dealer gamma state directly (net gamma exposure) so that the conditioning is the sourced mechanism rather than a vol proxy, AND a post-2014 futures sample shows >= 10 bp per trade …"; F2-000006: "the store holds SPX options (open interest / dealer positioning by strike …) …, AND a post-2014 futures sample shows ≥ 10 bp per event …" | **BLOCKED-BY-DATA: OPRA statistics** (Q10 50.23 / Q11 104.61 USD) — and **downgraded**: open interest is unsigned (dealer side needs Cboe Open-Close data, not on Databento), and Cboe's own measurement finds small, two-sided MM gamma and no market impact (R-Regime-002). Not proposed. |
| C12 | Signed ES order flow (aggressor side) for the overnight drift | F2-000005 | "the store holds signed volume / order imbalance for ES … AND a post-2014 futures sample shows ≥ 10 bp per active night for the conditional (buy-the-dip) version — SR 917 Table IX prices it at … ≈ 4.8 bp per active day before costs …, so even the published conditional version fails the bound" | **DUPLICATE / dead by its own clause**: the data exist (Q14 1,222.84 USD; Q20 410.00) but the clause's second half fails on the source's own number. Not proposed; not recommended for purchase. |
| C13 | VX ETP end-of-day rebalancing | none killed; sweep-1 R-Papers-010 | — (closest charter F3; F3-000004 clause applies to any daily-path VX book: "… the book is not a daily D+2 mark on a to-expiry signal (… or intraday VX with a B6 twin and B11 scenario)") | **DUPLICATE of an existing pool note** (R-Papers-010, NEEDS-DATA paid): not re-proposed; its price is updated in DATA-MEMO (Q8 309.48 USD). |
| C14 | VIX Friday→Monday pop traded through VX | sweep-1 R-Papers-012 (DEAD-ON-CONSTRAINTS) | — | **DUPLICATE** (dead in sweep 1; C1 is the option-side version of the same decay, which the VX does not inherit). |
| C15 | SKEW / option-implied tail as an ES timing signal | F1-000001; F2-000009 | F1-000001: "the mapping is no longer delta-one ES exposure scaling …, or … a sourced mechanism explains why vol-timing should earn alpha on ES after 2010 …"; F2-000009 (ii) regime bet fails D9 | **DUPLICATE** (delta-one ES timing by an option-implied state = the F1-000001 mapping; no sourced post-2010 ES alpha found). |
| C16 | BTZ variance premium → ES return predictability | F1-000001; sweep-2 R-Papers-018 | as C15 | **DUPLICATE** (sweep-2 R-Papers-018 already "expected dead on beta / D9"). |
| C17 | Time-series momentum on VX futures | F3-000002; F3-000003 | F3-000003 (c): "… a sourced answer to the non-spike drawdown … that is not a band change … and not a VIX-level switch (V6/V7)"; F3-000002 V1–V8 lines | **DROPPED**: no PRIMARY source on VX-specific momentum found (Moskowitz–Ooi–Pedersen's universe has no VIX futures); a daily VX book remains bound by F3-000004's "not a daily D+2 mark". |
| C18 | 0DTE / VIX1D implied − realised variance | none killed | — (closest charter F3) | **BLOCKED-BY-DATA: SPXW** (folded into C4; VIX1D in the store is an index, not a payoff). |
| C19 | HAR4-sized version of C1/C2 (F1 forecast leg) | F1-000003r | "the forecast cannot sign a book whose gross is negative" (F1-000003r) | **CLEARED only after C1/C2 K1 passes**; carried as F4-A/F4-C below, never as the candidate. |

Note on `features/registry.yaml`: at master 376bf37 the registry lists six features (`rv_rth_30m`, `vx_term_slope`,
`days_to_next_fomc`, `vix_term_state`, `cftc_dealer_net_es`, `spx_option_volume_total`); the HAR4 features
(`rv_1010_*`, `har4_log_fc_1d`) named in the task brief and in killed/F1-000002 are NOT in it on this branch. Any card or
F4 model that uses them needs the INFRA-A registration first (unscored, not in N). Reported to the coordinator.

## b. Ranked pool

Common to every card: `cost_version: costs-1.3.0` (SPXO quote fills on the purchased cycle days, 2-tick proxy floor
elsewhere, sqrt impact on contract ADV, 10 % participation cap; ES as in costs-1.3.0). `budget: 3` (docs/07 §3.2 default)
unless stated. D10 activity thresholds from sweep 1 (`research/2026-11-12-sweep/scripts/d10_null_out.md`): 12 events/yr →
annual SR of the active series ≈ 1.0 for a median top-5 share ≤ 25 %; 20/yr ≈ 0.8; 52/yr ≈ 0.55. Ids are placeholders;
the panel assigns real ids.

### POOL-READY-ON-OWNED-DATA (falsifiable with Store.as_of on the public set; no purchase)

**Rank 1 — F3-OPT-D: SET-weekend variance premium (short delta-hedged OTM puts of the next monthly over the closed weekend)**

| field | content |
|---|---|
| hypothesis_id | F3-OPT-D (placeholder) |
| mechanism | Who pays: buyers of S&P 500 puts (hedgers) pay option dealers for the inventory risk dealers carry when the equity market is closed and delta-hedging is impossible; the weekend is the one window in which neither equities nor SPX options trade (R-Micro-001). Delta-hedged OTM S&P 500 put portfolios returned −495.9 bp of the option price per weekend (Fri 16:00 → Mon 16:00) after 2006 vs −53.4 bp intra-week (Terstegge 2025, Table I col. 1, DiD t 4.05; 1996–2023; R-Papers-023, PRIMARY). Why persistent: weekends stay closed (the paper's natural experiment); the competing "mispricing" reading (Jones–Shemesh 2018 JF, R-Papers-022, PRIMARY) predicts the same sign. Overnight-negative / intraday-positive split: Muravyev–Ni 2020 JFE abstract (R-Papers-021, PRIMARY). |
| exact_change | One strategy config, no engine change: on each SET day E_k (66 cycles 2020-01..2025-06), sell L lots of each next-monthly SPX-root put with quoted bid > 0 in [0.85 F, 0.97 F] (equal weight; F = parity forward at the 09:31 sample) at the engine's quote fill (09:31 ET `options_quotes_marks.open`, sell at bid), ES short to delta-neutral at the same bar, buy back at the next trading day's 09:31 sample (buy at ask), ES flattened then; tail control = size (L fixed small, R-Peer-001) — G1 adds a long 0.80 F put only if it passes §9.31 on the main book's worst days. G2 (needs one INFRA-B change: a quote fill at the [16:00, 16:15] close sample) = the published window Fri close → Mon close. Diff ≈ 60–90 lines of config/strategy (G0). |
| expected_rubric_move | D2: unlikely ≥ 0.5 (12 events/yr; the paper's 5 % of premium per weekend must survive a full NBBO spread + sqrt impact per round trip); D10: needs active-series SR ≈ 1.0 at 12/yr; D9: crash weekends (the premium IS crash compensation) — the 2020-03-20 → 03-23 cycle is in-sample; D7: 5.5 y supports ≤ 4 trials at SR 0.5 (`scripts/minbtl_out.txt`). Could worsen nothing scored (N = 0). |
| falsification (cheapest, owned) | K1 (mark-free, before any book): mean delta-hedged return of the equal-weight put set from the E_k 16:00–16:15 close-sample mid to the next day's 09:31 mid (pure weekend) and from E_k 09:31 to next-day 09:31 (G0 window), ES-delta from the same samples; NW t ≤ −2 (buyer's sign) on 2020-25 AND 2022-25, ex-2020-03 reported. K2: the same with sell-at-bid / buy-at-ask + costs-1.3.0 fees + the engine's sqrt impact: seller's mean > 0. K3: share of the 2020-03 cycle in the 66-cycle total ≤ 25 %. K4: K1 on the 0.97–1.03 F (ATM) set as a control — if ATM shows the same, the effect is not the OTM-put inventory story. Data: `options_quotes_marks`, `options_quotes_1m`, `bars_1m` ES — all owned. |
| cost_version | costs-1.3.0 |
| budget | 3 |
| prior_art | Nearest dead: F3-000006r (same quotes, strip held a full cycle: premium t 1.78 / 0.88), F3-000005 (ATM premium held to the SET: t −0.39), F1-000003r (ATM straddle on NBBO entries, gross negative). Difference: the payoff is ONE closed-market period, whose own published premium (−5 %/weekend) is an order larger than the per-day cycle premium; the cycle books mixed ~20 nights with ~20 positive intraday sessions. Sweep-1 R-Papers-012 (VIX weekend via VX, dead) is the VX shadow of this effect. |

**Rank 2 — F3-OPT-E: SET-eve night premium (sell the expiring monthly's near-the-money puts at the Thursday row, held to the SOQ)**

| field | content |
|---|---|
| hypothesis_id | F3-OPT-E (placeholder) |
| mechanism | Same payer as F3-OPT-D at the shortest maturity: the overnight loss of delta-hedged SPX options is largest for short-dated options (Muravyev–Ni 2020, R-Papers-021: overnight negative, PRIMARY sign; the "−2.6 %/night under three weeks" magnitude is WEAK and not used), and the last night of an AM-settled monthly ends in the opening auction (SOQ) that dealers cannot hedge into (R-Micro-001: root options stop trading Thursday, payoff = Friday SOQ = owned `SPX.SET`). |
| exact_change | One strategy config: decision on Wednesday's `options_daily` row (visible Thursday 00:00:01 UTC), sell L lots of each expiring-monthly put in [0.97 F, 1.00 F] at the Thursday row's open (engine daily-row rule), ES delta hedge at the 09:31 bar and the 16:02 bar, ES flattened at the Friday 09:31 bar; options settle at `SPX.SET` (engine expiry). G1: calls in [1.00 F, 1.03 F] (straddle). Diff ≈ 50–80 lines. |
| expected_rubric_move | D2 doubtful (12/yr, D10 SR ≈ 1.0); D9: one-night gap risk (2020-03 SET weeks); the hold contains Thursday's session, which the source says is the option buyer's positive leg. |
| falsification (cheapest, owned) | K0: the Thursday row exists for ≥ 90 % of the selected strikes on ≥ 90 % of the 66 expiries (root liquidity is migrating, R-Regime-002). K1 (mark-free): (Thursday open-print premium − payoff at SET) − ES-hedge P&L, NW t ≥ 2 for the seller on 2020-25 AND 2022-25, 0x; K1′ the same from the Thursday CLOSE print (the night-only object). K2: K1 net of costs-1.3.0 (2-tick floor on these cheap options binds) > 0. |
| cost_version | costs-1.3.0 |
| budget | 3 |
| prior_art | F3-000005 (same root, held a whole cycle, ATM premium t −0.39), F1-000003r (ATM straddle held to the SET), F2-000006 (SOQ event on ES futures: dead as ES drift). Difference: one session + one night to a known SOQ payoff; no intermediate marks. Owned data are trade prints, not quotes; F1-000003r's "real quotes" line needs DATA-MEMO M3 (SET-eve Thursday cbbo, ≈ 31 USD) before any scored trial. |

**Rank 3 — F3-OPT-F: scheduled-release variance premium on SPX-root monthlies (expected R1 kill on cost; kept as the cheap negative control for F3-OPT-G)**

| field | content |
|---|---|
| hypothesis_id | F3-OPT-F (placeholder) |
| mechanism | Hedgers of scheduled releases pay more for options whose expiry spans the release (Londono–Samadi 2023, R-Papers-024: +134 bp ATM IV for FOMC on 7–21-day expiries, VRP +44 %, PRIMARY); the realised event-day premium is positive in one-day E-mini options (Wright 2020, R-Papers-025, PRIMARY, sign convention to be confirmed). |
| exact_change | Sell 1 delta-hedged ATM straddle of the front SPX-root monthly at the eligible row before each scheduled FOMC/CPI release (`macro_events`), buy back at the row after; ES hedge 16:02. ≈ 40 lines. |
| expected_rubric_move | Expected D2 FAIL at 1× (arithmetic below); D10 20 events/yr (need ≈ 0.8). |
| falsification (cheapest, owned) | R1 cost pre-line (no data needed beyond `options_daily`): mean event-day delta-hedged straddle return on 2020-25 (≈ 44 FOMC + 66 CPI) minus the same on non-event days, vs the costs-1.3.0 round trip. Illustrative arithmetic (UNVERIFIED inputs, not store numbers): S 4,500, front IV 18 %, 21 trading days → ATM straddle ≈ 0.8·0.18·√(21/252)·4,500 ≈ 187 pts, vega ≈ 10 pts per vol point; if a 7–21-day premium of 1.34 vol pts dilutes to ≈ 0.6 on a 21-day expiry the crush pays ≈ 6 pts, against 2 legs × 2 sides × 2 % × ≈ 94 pts ≈ 7.5 pts of proxy half spread before fees and sqrt impact ⇒ cost ≥ edge at 1×. Kill line: event − non-event gross < 2 × the 1× round trip. |
| cost_version | costs-1.3.0 |
| budget | 1 (R1-only by construction) |
| prior_art | F3-000005 (unconditional ATM premium t −0.39 — this conditions on a sourced event, not a band or VIX switch); F2-000004 (ES dates-only book: different instrument; this uses the "options-implied move" the clause names). |

### POOL-READY-IF-<data> (name the dataset; prices in DATA-MEMO.md)

| rank | card | IF dataset (quote) | mechanism (PRIMARY) | cheapest falsification once bought | clause it reopens |
|---|---|---|---|---|---|
| 1 | **F3-OPT-D weekly** (C7): every weekend, same construction as rank-1 owned card | IF Friday + Monday SPX cbbo-1m 2022-07..2025-06 (≈ 125 USD est. from per-day quotes 0.45–0.49) or every-day Q1 315.36 | R-Papers-023 / -022 | K1/K2 of F3-OPT-D on ≈ 156 weekends; D10 at 52/yr (need ≈ 0.55) | F3-000006r (c), F1-000003r — only if the owned 66-weekend K1 passes first |
| 2 | **F3-OPT-G: event-spanning SPXW variance** — short the SPXW expiry that spans an FOMC/CPI release, long the neighbouring control expiry (Londono–Samadi treatment − control), delta-hedged | IF SPXW ohlcv-1d 2022-07..2025-06 (Q4 135.96) for K1 on trade prints; SPXW cbbo (Q6 246.31 for 2024-07..25; Q5 655.21 for 3 y) for a scored book | R-Papers-024, R-Papers-025 | K1: treatment − control delta-hedged return across the release, NW t ≥ 2 on 2022-25 (≈ 100 releases); K2 net of costs-1.3.0 | F2-000004 ("options-implied move"), F3-000005 (own-strike premium line) |
| 3 | **F3-OPT-I: vol-of-vol premium, short OTM VIX puts** (moneyness 0.80–0.90), unhedged or VX-delta-hedged at daily settles; tail profile: loses when the VIX keeps falling, not in spikes | IF VIX.OPT ohlcv-1d 2013-04..2025-06 (Q17 28.69) / cbbo 2020-25 (Q16 69.66); AND INFRA: VIX-option class in costs/engine (VRO settlement) | R-Papers-026 (Table 6B: −2.44 % of index/month, t −3.24, 2006–16) | K1: the HSST Table 6B put line on the store, 2013-25 and 2020-25, NW t ≥ 2; K2 vs the cbbo spread | F3-000002 ("SPX/VIX options … enter the tradable set") |
| 4 | **F3-OPT-H: weeknight short** (C6) | IF every-day SPX cbbo Q1 315.36 | R-Papers-021 (sign PRIMARY) | K1 night-only delta-hedged return on 2022-25 weeknights, then K2 with two crossings per night | F3-000006r (c) |
| 5 | **F2 options-implied FOMC-uncertainty state** (C5) | IF SPXW (Q4) AND the D10 sparse-book ruling | R-Papers-024 (event pricing), F2-000003's own sources | F2-000003 (a)–(c) | F2-000003 |
| 6 | **F2 option-implied basis timing** (C9) | IF every-day cbbo (Q1) AND SPX 2013-19 (Q12 39.82 daily / Q13 296.46 cbbo) | Hazelkorn–Moskowitz–Vasudevan (killed/F2-000009 source) | F2-000009 clause test on 2014-25 | F2-000009 |

Pool count: 3 owned-data cards (one expected to die in R1 by design), 6 data-conditional cards; 2 BLOCKED-BY-RULING/DATA
routes; 6 DUPLICATE/DROPPED (C10, C12, C13, C14, C15/C16, C17) that the panel must not see again.

## c. F4 (ML) candidates — single pre-registered specifications

Ledger accounting (docs/07 §5.2): every hyperparameter setting, seed and feature set is one trial in the global N; none
below has a grid. Features are restricted to `features/registry.yaml` (six features at 376bf37) plus ONE named addition
each. The scored book of every F4 candidate is an option book, so its sample is the options window, not the 17.5-year
SPX window.

MinBTL arithmetic (docs/05 §2; exact Bailey et al. form of sweep-1 R-Papers-014, `scripts/minbtl_out.txt`; N_max = most
independent trials whose expected maximum Sharpe stays ≤ the claimed SR):

| sample | T (y) | SR 0.5 | SR 0.8 | SR 1.0 |
|---|---|---|---|---|
| SPX 1-minute (docs/08 §4 figures) | 17.5 | 33 (docs/08); 31 by this script | 1,645 (docs/08); 1,385 by this script | 39,322 |
| ES 2010-06.. | 15.1 | 22 | 603 | 11,089 |
| options 2013-04..2025-06 (IF Q12) | 12.25 | 14 | 222 | 2,433 |
| VX settle 2013-05.. | 12.1 | 14 | 210 | 2,245 |
| options 2020-01..2025-06 (owned) | 5.5 | 4 | 18 | 59 |
| options / SPXW 2022-07..2025-06 | 3.0 | 3 | 6 | 13 |

(The script reproduces sweep-1's 22 and 14; the small gap to docs/08's 33 / 1,645 at 17.5 y is a formula-variant
difference recorded, not resolved — the judge's D7 is authoritative.) Consequence: the long windows hold only ES delta-one
(dead, F1-000001) and VX daily books (dead, F3-000002/3/4: "not a daily D+2 mark"); every live payoff is an option book
on 5.5 years, where the WHOLE project can afford 4 trials at a claimed SR 0.5 — the F4 card and its base card share them.

| id | model (fixed spec, one trial) | target and book | features (registry + one addition) | MinBTL statement | gate before any slot |
|---|---|---|---|---|---|
| F4-A | ridge regression, λ = 1 on z-scored inputs, expanding window from the 24th cycle, no tuning | weekend delta-hedged put-set return of F3-OPT-D; book = F3-OPT-D G0 sized L × clip(−ŷ/σ̂, 0, 1) (never long) | `vix_term_state`, `rv_rth_30m`, `spx_option_volume_total`, `days_to_next_fomc` + addition `har4_log_fc_1d` (must be registered by INFRA-A first) | 66 cycles, 5.5 y: SR 0.5 tolerates 4 trials project-wide; F3-OPT-D uses ≤ 3 ⇒ F4-A only if D used ≤ 2 and passed K1 | F3-OPT-D K1 passes (F1-000003r: "the forecast cannot sign a book whose gross is negative") |
| F4-B | gradient-boosted trees, 200 trees, depth 3, learning rate 0.05, subsample 0.8, seed 0 (sklearn HistGradientBoosting, early stopping off) | P(release-day realised variance < event-implied variance) for F3-OPT-G; trade only when p > 0.5 | `days_to_next_fomc`, `vix_term_state`, `cftc_dealer_net_es`, `rv_rth_30m` + addition VVIX close (`index_daily`) | SPXW 3.0 y: SR 0.5 tolerates 3, SR 0.8 tolerates 6 ⇒ F4-B is viable only with a claimed SR ≥ 0.8 and G's own budget ≤ 2 | IF SPXW bought and F3-OPT-G K1 passes |
| F4-C | MLP, one hidden layer of 8 tanh units, L2 1e-3, Adam lr 1e-3, 200 epochs, seed 0; trained ONCE on 2008–2019 SPX RV and frozen | 22-session SPX RV forecast replacing HAR4 as the size leg of F3-OPT-E (sell more when implied ≫ forecast) | registered `rv_rth_30m` + addition `rv_1010_22d` lagged components (the HAR inputs); no option data in training | the forecast regression is not a strategy trial; the book is on 2020-25: ≤ 4 at SR 0.5. Stage 1 must beat HAR4 by encompassing (F1-000003's λ line, HAC t ≥ 2) BEFORE any book | F3-OPT-E K1 passes; Stage-1 encompassing passes |

No F4 candidate on ES or VX daily is proposed: each would be a duplicate of F1-000001 (delta-one ES mapping) or of
F3-000004 ("does not rely on realised-variance regressors at monthly horizons … the book is not a daily D+2 mark").

## d. Data memo

`DATA-MEMO.md` (this directory): Databento quotes for every dataset the kills name, the clause each would unlock, and a
ranked recommendation. Headline: the cheapest, most consequential purchase is the SPX-root daily option set 2013-04..2019-12
(39.82 USD), which lifts every option card's sample from 5.5 to 12.25 years (MinBTL at SR 0.5: 4 → 14 trials); quote
purchases (Friday/Monday or SET-eve day lists, ≈ 0.40–0.49 USD per day) should follow, not precede, the owned-data K1 tests.

## Research KPI (docs/07 §4.2 rule 4)

**Kills of live sweep-1/2 pool cards: 0** — every POOL-READY card of sweeps 1 and 2 (R-Papers-001/002/003, F3-OPT-A/C,
F1-OPT-A) had already been killed by a debate before this sweep. **Downgrades: 2 pool items + 1 reopen route.**
(1) Sweep-1 R-Papers-004 (pre-FOMC drift in the uncertainty state, "NEEDS-DATA + judge ruling"): the event-uncertainty
state it needs is priced on 7–21-day expiries (R-Papers-024), so the route now needs SPXW in addition to the D10 ruling —
BLOCKED-BY-DATA + RULING (C5). (2) Sweep-2 F3-OPT-B weekly-claim variant ("NEEDS-SOURCE"): the premium it would harvest
is concentrated in short-dated options and closed-market periods (R-Papers-021 sign, R-Papers-023), i.e. in SPXW or in
every-day quotes the store lacks — downgraded to BLOCKED-BY-DATA. (3) The dealer-gamma reopen route of F2-000001/F2-000006:
Cboe's own measurement (R-Regime-002: MM net 0DTE gamma small and two-sided, no discernible impact) plus unsigned OPRA
open interest make it a poor use of 50–105 USD — not proposed (C11). Self-kill: F3-OPT-F is pre-registered to die in R1
on the cost arithmetic. Sources for each are the notes named.

## Open items for the coordinator

1. HAR4 features are not in `features/registry.yaml` at 376bf37 (the brief says they are): F4-A/F4-C need the INFRA-A
   registration first.
2. MinBTL at 17.5 y: this sweep's exact-form script gives 31 / 1,385 (SR 0.5 / 0.8) vs docs/08's 33 / 1,645 — the judge's
   D7 implementation should be the reference; the owned options window (4 / 18) is the binding one either way.
3. F3-000006r (a) "NEW data" — the panel should rule whether it binds a different payoff (F3-OPT-D) on the same cycle-day
   quotes before F3-OPT-D's debate.
4. R-Papers-025's sign convention (eq. 4.2 vs the abstract) must be confirmed from the typeset PDF before F3-OPT-G uses it.

## Not written

Nothing in the deliverable list is missing. Not attempted (by the hard rules): any store measurement — every
falsification line above is for a Critic/Implementer through `Store.as_of`.
