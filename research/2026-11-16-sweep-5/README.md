# Research sweep 5 (2026-11-16): new free data vs the 30 kill clauses (RESEARCH-SWEEP-005, run_e17ea14a45fa)

> **Researcher deliverable (docs/07 §4). NOT a trial, no ledger slot, NO data access.**
> * No file under `~/quant/data`, `data/`, `holdout/`, `lockbox/` and no parquet was opened.
> * Every store fact below is quoted from committed docs: `DATA.md`, `STATE.md`/`TASKS.md`, killed cards, `research/*`.
> * Every new number is either a sourced R-note (grade given) or DERIVED by `scripts/` (pure arithmetic, outputs committed).
> * No PnL here is a result. CLAUDE.md rule 6 applies: everything is UNVALIDATED.
> * No purchase. Public web reading only.
> * Post-cutoff guard: one source (the Cboe PUT factsheet) prints 2025 and trailing figures. Only its 2011-2024 calendar
>   years were copied (R-Events-004).

**Rulings taken without the (sleeping) user, recorded here:**
1. "Owned data" includes sources staged in `~/quant/data/raw/` but not yet ingested (Shiller, SPY dividends, put/call).
   A card that needs one is POOL-READY-ON-OWNED-DATA, with the ingest named in its "what INFRA lacks" line. It is not
   POOL-READY-IF.
2. A mechanism whose literal clauses are cleared but which has no PRIMARY evidence for its direction is listed as
   **CLEARED-NO-MECHANISM** and is not pooled. docs/07 §4.2 rule 1: the mechanism field needs PRIMARY evidence.
3. The F2-000003 (b) dilution route is judged on the per-type evidence (R-Papers-062/063) and the D10 v2.2 arithmetic.
   It is not judged on data availability, which is now complete.

## Headline

1. **(a) Dilution route: dead on free evidence. The data is complete, but no premium exists to dilute with.**
   * Across 21 release types, 1990-2018, the release days carry no premium beyond the day-of-month calendar once the
     calendar is controlled for. Only FOMC stays significant: joint F-test p 0.28, day-purged Sharpe 0.011 per day
     (R-Papers-063).
   * The ES pre-release drift that does exist (KSSW, ES 2008-14) is signed by the surprise. It lasts 30 minutes. It sits
     mostly in releases the store lacks: ISM, NAR home sales, Conference Board (R-Papers-062).
   * Under rubrics v2.2, D10's top-5 line is relative to a Gaussian null (`scripts/arithmetic_out.txt`). Dilution no longer
     buys anything on that line. It costs D6: adding 52 zero-premium events to an 8-meeting book multiplies the annual
     SR by 0.37.
2. **(b) Cross-asset vol indices are receivers, not leaders.**
   * The identified spill-over runs VIX → GVZ / EVZ / OVX (R-Papers-064/065).
   * Bond → other spillovers are crisis-only, post-Lehman (R-Papers-066).
   * A global VRP needs foreign realised variance, which the store lacks (R-Papers-067).
   * Result: no F3 gate and no F1 state. The indices are F4 features only.
3. **(c) Arithmetic vs "who pays" conflict.** The region the cost arithmetic allows (one crossing, narrow near-ATM
   short-DTE spreads) is where end-user demand pressure is smallest (R-Papers-068). It is also where the store already
   measured ≈ 0 (F3-000013, F3-000009). The only open object there is round-2's EXP axis (VOL-RESEARCH-002, G4-G6),
   which this sweep does not duplicate.
4. **(d) Basis card reopens.** The full futures–spot basis is now computable point-in-time: ES and SPX 1-minute bars at
   the same minute, daily rates (INFRA-A-000015), and staged dividends. **This is the one new pool card (rank 1)**, behind
   one ingest (INFRA-A-dividends) and one feature registration.
5. **(e) Benchmark, not strategy.** PUT (R-Events-003) is a public, exchange-calculated, one-crossing hold-to-SOQ ATM
   put-write. It becomes a benchmark/reconciliation line for the vol agent. Put/call is BLOCKED-BY-DATA (archive ends
   2019-10).

## Notes written (numbering continues after R-Papers-061 / R-Costs-012 / R-Events-002)

| note | claim (short) | grade | beat |
|---|---|---|---|
| R-Papers-062 | Kurov-Sancetta-Strasser-Wolfe 2019: 7/18 releases drift 30 min pre-release in ES 2008-14, signed by the surprise; no slope for CPI/PPI/GDP-adv/retail/claims/UMich | PRIMARY (WP full text) | a |
| R-Papers-063 | Ernst-Gilbert-Hrdlicka 2021: with day-of-month FE only FOMC is significant (F-test p 0.28); per-type coefficients; Sharpe equal on announcement days | PRIMARY (WP full text) | a |
| R-Papers-064 | Badshah-Frijns-Tourani-Rad 2013: VIX → GVZ/EVZ unidirectional | PRIMARY (abstract) | b |
| R-Papers-065 | Liu-Ji-Fan 2013: OVX responds to VIX/EVZ/GVZ shocks, short-lived | PRIMARY (abstract) | b |
| R-Papers-066 | Diebold-Yilmaz 2012: spillovers limited until 2007; bond → others after Lehman | PRIMARY (abstract) | b |
| R-Papers-067 | Bollerslev-Marrone-Xu-Zhou 2014: global VRP predicts 2-4-month equity returns | PRIMARY (abstract) | b |
| R-Papers-068 | Gârleanu-Pedersen-Poteshman 2009: end users net long index OTM puts; demand pressure ∝ unhedgeable variance | PRIMARY (abstract) | c |
| R-Papers-069 | Bondarenko 2014: overpriced-puts puzzle (−40 %/month figure SECONDARY, unused) | PRIMARY (abstract) | c |
| R-Papers-070 | Beckmeyer-Branger-Gayda 2023: retail 0DTE losses, ≈ 60 % transaction costs | SECONDARY | c |
| R-Papers-071 | Golez 2014: derivative-implied dividend growth is time-varying and forecasts dividends | PRIMARY (abstract) | d |
| R-Papers-072 | Simon-Wiggins 2001: put/call, VIX, TRIN as contrarian S&P futures predictors 1989-99 | PRIMARY (abstract) | e |
| R-Papers-073 | Israelov-Nielsen 2015: covered call = equity + short vol + uncompensated reversal timing | PRIMARY (abstract) | e |
| R-Events-003 | Cboe PUT/PWT methodology v20230405: ATM put, 11:30-12:00 VWAP, held to SOQ, T-bill collateral, 16:00 mid marks | PRIMARY | e, c |
| R-Events-004 | Cboe PUT factsheet: calendar-year returns 2011-2024 (post-cutoff figures excluded); DERIVED beta 0.45 | PRIMARY | e |

Reused without duplication: R-Papers-004 / 031 (HPWZ), R-Papers-015 (Savor-Wilson; Brusa et al.), R-Papers-018 (BTZ),
R-Papers-021, R-Papers-024 (Londono-Samadi: CPI/FOMC/NFP/GDP-spanning SPXW premia), R-Papers-006 (HMV basis),
R-Papers-030 (box rates), R-Papers-054 (Bekaert-Hoerova), R-Papers-059 (Bakshi-Kapadia), R-Peer-001 / 002 (Israelov;
WPUT), R-Regime-001 (pre-FOMC decay), R-Costs-010 (SPX last trading day).

Scripts (pure arithmetic, no data):
* `scripts/arithmetic.py` → `arithmetic_out.txt`: D10 v2.2 Gaussian-null top-5 by events/yr; MinBTL SR floors.
* `scripts/put_factsheet.py` → `put_factsheet_out.txt`: PUT vs SPXTR on 2011-2024 calendar years.

---

## a. Failure-library cross-check (every mechanism considered vs its nearest killed clause)

Status:
* **CLEARED**: the literal do_not_retry_unless is met.
* **BLOCKED-BY-DATA**: the clause names data that is not owned, staged or free.
* **DUPLICATE**: the clause names this object as dead.
* **CLEARED-NO-MECHANISM**: see ruling 2.

| # | mechanism (beat) | nearest killed clause (quoted) | status | why |
|---|---|---|---|---|
| M1 | Dates-only long ES before / on GDP, PCE, PPI, retail, claims, UMich, housing, INDPRO, JOLTS, M3 releases (a) | F2-000004: "a dates-only ETH book keyed to CPI/NFP, with any entry time between the settlement and the print and any VIX-change gate, is a duplicate of this kill"; F2-000002 (i) / F2-000007 (ii) calendar-beta bounds | **DUPLICATE** (in substance; the new types are not named, but the object is) | R-Papers-063: no type other than FOMC carries a premium beyond the day-of-month calendar (retail −0.01×, CPI −0.64×, PCE −0.86×, PPI 1.66× an average day, all ns; joint p 0.28). R-Papers-062: the KSSW pre-window intercept is significant only for claims / NFP, sign untabled, and the drift is surprise-signed. A calendar-only ES book on these days is F2-000002 (i)'s beta |
| M2 | F2-000003 (b) "dilute the book": the FOMC pre-drift window plus the new release windows, to raise events/yr ≥ 60 (a) | F2-000003 (b): "…or the design dilutes the book (more scheduled events per year, which needs ISM/GDP/PCE calendars — a DATA.md rule-3 blocker)" | **CLEARED on data, dead on arithmetic** (not pooled) | (i) D10 v2.2: the line is max(25 %, 1.5 × Gaussian null). At 60 events/yr on 14 y the null is 0.17-0.26, so the line is ≈ 25 %. At 8-16 events/yr it is 42-55 %. Dilution makes the relative line no easier; a near-Gaussian book passes at any count (DERIVED, `arithmetic_out.txt`). (ii) D6: adding k zero-premium events (R-Papers-063) scales the annual SR by √(8/(8+k)); k = 52 gives 0.37, so F2-000011's ≈ 0.78 becomes ≈ 0.29 (DERIVED). (iii) ISM, the one release with a documented ES pre-drift that a calendar could key to, is NOT in the store (data-scout REPORT: no archive) |
| M3 | Surprise-signed 30-min pre-release ES drift on INDPRO / GDP-preliminary (KSSW) (a) | F2-000004: "the store holds a surprise or consensus series… new data under DATA.md rule 3"; F2-000001: "an intraday ES mechanism needs a per-trade edge ≥ 10 bp documented on futures after 2014" | **BLOCKED-BY-DATA** (consensus series; paid) | KSSW slopes are 0.07-0.15 % per 1-sd surprise, 2008-14, and need the surprise sign ex ante. No post-2014 futures number exists |
| M4 | Release-type variance premium on event-spanning SPXW (GDP / NFP, Londono-Samadi R-Papers-024) (a) | F3-000011: "Do NOT reopen as: FOMC-only…, pre-2016 Fridays…, ex-2022…, NFP…"; F3-000010: "any SPX-root monthly… straddle… held across a scheduled FOMC or CPI release… dead" | **DUPLICATE** | A GDP-only or all-new-types split of the F3-000011 construction is the post-hoc split the clause forbids. The retry route there is "a conditioning variable that is pre-registered and sourced", not more release types |
| M5 | Multi-release pre-print overnight long ES gated by the SPXW ex-ante event gap (HPWZ heightened-uncertainty premium, R-Papers-004/031) (a) | F2-000011 (i) "No F2 card may gate the pre-FOMC window on an options-implied FOMC event gap…" (FOMC-only, literally); F2-000004 G1 (ΔVIX gate ran the wrong way) | **CLEARED (literal), not pooled** | (i) The non-FOMC release nights earn nothing on ES 2010-25 (F2-000004: NFP +0.1 bp, CPI ≤ 0), and R-Papers-063 shows no type premium. (ii) A per-release gap needs a daily SPXW expiry spanning the release: MWF from 2016, daily from 2022-05 (R-Regime-003). That gives an 8-y window, where the SR floor at N = 24 is 0.70 (`arithmetic_out.txt`). (iii) F2-000011's K3 lesson: VIX(t−2) dominated the gap (b_V t 3.60 vs b_G 1.63). Expected kill at R1; a panel slot would be waste |
| M6 | OVX / GVZ / VXEEM / VXTLT → VIX/VX lead as an F3 carry gate (b) | F3-000003 (a): "a pre-registered single specification using more than the VIX… that reaches HAC t ≥ 2… BEFORE a book is built"; F3-000004: not the implied term structure; F3-000014 (a): "a state whose value on the four F3-000003 K8 spike dates is shown NOT short BEFORE any regression" | **CLEARED-NO-MECHANISM** | Clauses: cross-asset IV is "more than the VIX" and not the VX curve, so (a) is literally open. Mechanism: the only identified directions are VIX → GVZ/EVZ (R-Papers-064) and VIX/EVZ/GVZ → OVX, short-lived (R-Papers-065). No PRIMARY source gives a cross-asset lead INTO VIX. F4 feature only (§c) |
| M7 | VXTLT (Treasury vol) → equity vol (b) | F3-000014 (a) spike table; F3-000002 (VX/ES-only overlays) | **CLEARED-NO-MECHANISM** | R-Papers-066: bond → others spillovers are crisis-concentrated (post-Lehman, 1999-2010 sample). No post-2010 predictive lead is published. A VXTLT gate would have to pass the spike table first |
| M8 | Global VRP (VXEFA / VXEEM) as an F1 ES-timing state (b) | F1-000001: "the mapping is no longer delta-one ES exposure scaling… or the tradable set gains an instrument whose payoff is realized variance" | **BLOCKED-BY-DATA** + DUPLICATE mapping | R-Papers-067's object needs foreign REALISED variance (no EFA/EEM/foreign-index prices in the store). Its target is a 2-4-month equity return, i.e. delta-one ES timing, which is dead scope |
| M9 | One-crossing short near-ATM SPXW puts held to the PM settlement (c) | F3-000013: "dead on this data: near-the-money… next-session-expiring SPXW puts… sold at the EOD bid and held to the PM cash settlement"; F3-000009 (root, SOQ) | **DUPLICATE** | R-Papers-068 explains why: demand pressure, the payer of the premium, concentrates in OTM puts, not near-ATM. R-Papers-070 (SECONDARY): retail 0DTE losses are mostly the spread, paid to the quote provider, not to a 16:00-bid seller |
| M10 | Monthly ATM straddle / put held to SET with ES hedge, the round-2 EXP axis (c) | F3-000005: "the ATM/25-delta short straddle/strangle on the SPX root is dead on this window (2020-25)"; round-2 README §3.5 | **DUPLICATE (of VOL-RESEARCH-002 G4-G6)** | Already specified in the merged round-2 study (5cb5568). Not re-pooled. This sweep adds the PUT benchmark line for it (§e) |
| M11 | Weekly/monthly unhedged ATM put-write (WPUT / PUT replica) (c, e) | F3-000002: "mostly beta"; F1-000001 delta-one | **DUPLICATE** | R-Events-004: PUT 2011-2023 is a 0.45-beta book with an annual-OLS intercept of +1.06 pp, ≈ 0.5 pp after the T-bill term (DERIVED). R-Peer-002: WPUT's −24 % drawdown is above D9 before rescale |
| M12 | **Full futures–spot basis** b = ln(F/S)/τ − (r − q̂), ES 15:59 vs SPX 15:59, daily T-bill r, point-in-time dividend proxy q̂ → next-week ES (HMV Eq. 20) (d) | F2-000009: "the full futures–spot basis is in the store (risk-free rate and expected dividends…), the state is the BASIS the paper's time-series strategy actually uses (Eq. 20), and a post-2014 single-index test shows t ≥ 2 with the lag-1-week signal distinguishable"; F2-000010: "…or the full benchmark basis (a daily risk-free series and expected dividends, rule 3) is in the store as a separate R1"; F2-000010 (i) bans the EOD OPTION-implied basis | **CLEARED** (after INFRA-A-dividends) → **pool rank 1** | Rates 2010-25 are in `rates_daily` (INFRA-A-000015 adopted). ES and SPX 1-minute bars give a same-minute F and S, curing F2-000010's 34 % asynchrony variance; the option chains are not used. Dividends are staged (Shiller D, SPY ex-dates). "Expected dividends" is met by a point-in-time proxy, not a forecast vendor; the card carries a dividend-error line (R-Papers-071) |
| M13 | ES calendar spread minus the policy rate as a liquidity-demand state (d) | F2-000010 (ii): "any card that uses it as a liquidity-demand state must first remove the policy rate (… a daily rate series 2010–2025…)" | **CLEARED** → GRID G1 of rank 1 (not a separate card) | Same mechanism as M12; one card, one N. Kept as G1 because it needs no dividend proxy except the q differential between the two contract periods |
| M14 | Basis built with REALISED future dividends (d) | — (iron rule 3 / B3) | **forbidden** (look-ahead) | Diagnostic-only line inside M12's falsification; never a state |
| M15 | Put/call ratio contrarian state (e) | F1-000001 (delta-one); F3-000002 (VIX-level switch, D9) | **BLOCKED-BY-DATA** | R-Papers-072: the documented use is delta-one long-ES timing. The staged archive ends 2019-10, so post-2016 is 3.8 y and ex-2020/2022 cannot be read |
| M16 | PUT / BXM / WPUT / BXMW / CNDR / CLL as benchmark lines for the vol agent (e) | none (not a strategy) | **CLEARED (eval/benchmark use only)** | §e |

---

## b. Ranked pool

### POOL-READY-ON-OWNED-DATA (≤ 5; one card survives the cross-check)

**Rank 1 — F2-BASIS-FULL: weekly ES timing on the full futures–spot basis (HMV 2023 Eq. 20) with a daily rate and a
point-in-time dividend proxy**

| field | content |
|---|---|
| hypothesis_id | F2-BASIS-FULL (placeholder; F2-000012 if registered) |
| mechanism | Who pays: end users who demand index exposure through futures (levered, balance-sheet-constrained) pay futures dealers. The dealers hedge in cash and are paid through the basis. A rich basis (futures above the no-arbitrage price from spot, the benchmark rate and expected dividends) therefore predicts LOWER next-week futures returns. Source: Hazelkorn-Moskowitz-Vasudevan, JF 2023 (R-Papers-006, PRIMARY): 18 indices 2000-17, −3.9 to −5.1 bp per bp/week, Eq. 20 Sharpe 0.68 for the futures portfolio; single-index prior ≈ 0.3-0.4. Convenience-yield context: R-Papers-030 (box rate − Treasury 35-65 bp) and CME's roll-financing over SOFR of +26 → +71 bp across 2023-25 rolls (R-Papers-006, pre-cutoff). Owned prior: F2-000010's EOD option-implied basis had the paper's sign (−27.4 bp per bp/week, t −1.95, 2014-23) but no persistence (AR(1) 0.03), because the EOD snapshot was not synchronous. This card measures F and S at the same minute and adds 2024-25, the persistent-rich era F2-000010 could not see. |
| exact_change | One strategy config + two registered features (INFRA items 1-2 below). Weekly D = the last NYSE session of each week. F = ES.F front quarterly with > 14 days to expiry (F2-000010's roll rule; reuse the dated-contract plumbing verified in F2-000006), close of the 15:59 ET 1-minute bar. S = SPX 15:59 ET 1-minute close (`bars_1m`, thillsss source, A13 ASSUMED). τ = calendar days to the ES final settlement / 365. r(τ) = linear interpolation of the 4-week and 13-week T-bill rates (`rates_daily` RATES.USD.TBILL.4W / 3M, bank discount converted to continuous compounding) from the latest row VISIBLE at D 15:59 (FRED rows: next federal business day 16:15 ET, ASSUMED ⇒ effectively D−1's rate). q̂(D, T) = the dividends expected in (D, T], see "what INFRA lacks". State b^w_D = [ln(F/S) − (r − q̂)·τ] / (τ in weeks), in bp of spot per week. Book: −sign(b^w_D − expanding mean of b^w through D−1) × 1 ES.c.0 (4 lots at STRATEGY() default), entered at the next session's first RTH bar and held one week on the same contract (HMV Eq. 20, always-in). **GRID {G0 = the above; G1 = same rule on c^w = (ln F_next − ln F_front)/Δτ − r(Δτ) + q̂-differential, the F2-000010 (ii) calendar-spread form}**. Window 2010-06..2025-06 (ES 1-min from 2010-06). ≈ 120-150 lines of strategy + feature code. |
| expected_rubric_move | D10: always in the market, ≈ 52 decisions/yr; the top-5 line is not binding (DERIVED, `arithmetic_out.txt`). D2: weekly turnover is at most 52 round trips × 2.1 bp ≈ 1.1 %/yr at 1×, fewer when the sign persists. The single-index prior SR 0.3-0.4 is BELOW D6's ≈ 0.773-0.815; the honest prior is a D6 fail. D9: F2-000009 (ii) says a trailing-z positioning state is a multi-month regime bet (DD 33-68 %). Eq. 20's expanding-mean form is also a regime bet when the basis is persistently rich, as in 2024 per CME. The 2024 path is the first line to read. |
| falsification (cheapest Critic line; all on Store.as_of, 0 trials) | **K0** (data): weekly coverage of the strict 15:59 ES and SPX bars (≥ 0.95 of weeks); r visible at D 15:59; q̂ rows visible (no ex-date or Shiller value with available_ts > D). Print the AR(1) of b^w (F2-000010 found 0.03 on the EOD basis; HMV's mechanism needs a persistent state; AR(1) < 0.3 on 2014-2025 ⇒ STOP). Print the share of b^w variance explained by the last-5-minute ES move (F2-000010 diagnostic; must be ≪ 34 %). **K1** (paper's line): next-week ES.F return on b^w, NW(4) t ≤ −2 on 2014-01..2025-06 (the F2-000009 clause sample) AND 2010-06..2025-06 whole; reported on post-2016, ex-2020, ex-2022 (2010-2023 also reported, for comparability with F2-000010). **K1-lag** (F2-000009/000010 clauses): joint regression on b^w_D and b^w_{D−1w}: t(b − c) distinguishable at \|t\| ≥ 2. **K1-div** (R-Papers-071 dividend-error line): (i) corr of b^w (q̂ point-in-time) with the same state built from the option-implied r − q (F2-000010 helper, 2010-2023 only) ≥ 0.5; (ii) the K1 slope re-estimated with realised-in-window dividends (perfect foresight, DIAGNOSTIC ONLY, never a state) keeps its sign and ≥ half its size. Failing either ⇒ the "persistent component" is dividend-forecast error ⇒ KILL. **K2**: G0 net of costs-1.4.0 ES (2× and 3× legs): net SR whole and 2014-25; the beta line (α on the ES week return, HAC t ≥ 2 on 2014-25). **K3** (F2-000009 (ii)): episode-length table and the 2024-01..2025-06 path BEFORE any Sharpe; DD10 ≤ 15 % at the 10 % rescale; ES97.5. KILL if K0's persistence fails, K1 fails on either clause sample, K1-lag is not distinguishable, or K1-div fails. |
| cost_version | costs-1.4.0 (ES block unchanged; 1×/2×/3× as the judge scales) |
| budget | 2 (G0, G1); 0 scored trials until K0-K3 pass on Store.as_of |
| prior_art | F2-000009 (CFTC TFF positioning, the paper's corollary predictor: dead, t ≤ 1.3); F2-000010 (EOD option-implied basis: sign right, t −1.95, no persistence, asynchronous); R-Papers-006 pilot note (calendar-spread reduced form). Difference: a minute-synchronous cash–futures basis with a daily rate and a point-in-time dividend proxy, through 2025-06. It is the "full benchmark basis as a separate R1" that F2-000010's clause names. |
| what the engine / INFRA lacks | (1) **INFRA-A-dividends** (INGEST-PLAN #4): `fundamentals_monthly` (Shiller D in index points; available_ts = month end + 6 months, ASSUMED) and `corporate_actions` (SPY ex-dates and amounts; available_ts = ex-date − 1 business day, ASSUMED). (2) A registered pure feature `es_basis_full_bpw` (+ `es_calspread_minus_r_bpw` for G1) in `features/registry.yaml`, with **q̂(D, T) = D_Shiller(latest visible) × s(D, T)**, where s(D, T) is the share of SPY's trailing-365-day dividend total whose ex-dates fall in the window (D − 365, T − 365]. That is last year's same-window seasonal share; both inputs are point-in-time; no SPY price is needed. (3) A rates helper for T-bill bank-discount → continuous conversion and τ-interpolation; nothing else in the engine changes (ES fills, weekly hold, dated contracts all exist). (4) Verification that the SPX 1-minute instrument is the one `rv_rth_30m` already reads (registry: manifest `sources.hf.thillsss.spx_1m`). |

**Not pooled (reasons in §a):**
* M2 dilution: arithmetic.
* M5 multi-release SPXW-gap gate: expected R1 kill, 8-y window.
* M6/M7 cross-asset gates: no mechanism.
* M9-M11 one-crossing option payoffs: duplicates.
* M15 put/call: data ends 2019-10.

A pool of one is the honest output. The new data mostly closes clause wording; it does not create premia.

### POOL-READY-IF-\<data\>

| card | data needed | free? | clause it would meet |
|---|---|---|---|
| F2-PRE-SURPRISE: KSSW surprise-signed pre-release ES drift on INDPRO / GDP-prelim (+ ISM, NAR, CB if calendars added) | consensus / survey-median series 2010-2025 (Bloomberg/Refinitiv; DATA.md rule 3) **and** ISM / NAR / Conference Board calendars | no (consensus); ISM calendar has no archive (data-scout) | F2-000004 "surprise or consensus series"; it must still clear F2-000001's ≥ 10 bp post-2014 sub-hour bound. Expected value low: 2008-14 slopes 0.07-0.15 %/sd, sign needed ex ante |
| F1-GVRP feature: global VRP = Σ w_i (VX*_i² − RV_i) | daily EFA / EEM (or MSCI EAFE / EM index) closes 2010-2025 for realised variance | possibly (FRED carries some foreign equity indices; not checked) | not a card: a feature for F4 on an alive base. F1-000001 forbids the delta-one mapping |
| F3-PCR: put/call state | Cboe daily put/call 2019-11..2025-06 (archive stops 2019-10; the current pages are not archived) | no free archive found (data-scout: indexPCarchive 403) | would only reach F3-000002's VIX-level-switch D9 problem; low value |
| F3-000011 / F2-000011 successors | SPXW 2024-25 EOD (149 USD, R-Costs-006) or intraday SPXW | no (declined, "不花钱") | unchanged from the optionsdx-round note |

---

## c. F4 (ML) candidates: single pre-registered specifications on alive base cards

Alive base cards: **F2-BASIS-FULL** (rank 1 above) and the vol agent's **P1 EXP axis** (VOL-RESEARCH-002 G4-G6, specified,
not yet run). Each F4 card is one trial with no grid. Features come from `features/registry.yaml` (12 L1 features after
INFRA-A-000017) plus ONE named addition, which INFRA-A must register first (unscored).

**N accounting.**
* N cumulative = 16 (round-1 fitted) + 6 (round-2 grid) = 22.
* Pooling F2-BASIS-FULL at budget 2 gives 24. Each F4 card adds 1.
* MinBTL SR floors, i.e. the annual SR reached by luck (DERIVED, `arithmetic_out.txt`):

| N | 14.0 y | 15.0 y | 11.5 y (2014-25-06) | 8.0 y |
|---|---|---|---|---|
| 22 | 0.519 | — | — | 0.687 |
| 24 | 0.529 | 0.511 | 0.584 | 0.700 |
| 26 | 0.538 | 0.520 | 0.594 | 0.712 |

* MinBTL at SR 0.5 is 15.1 y (N 22) → 15.7 y (N 24), already above the 14.0-y options window.
* So on the 14-y window **no claim at SR 0.5 is supportable**. A winner needs ≥ 0.53-0.54 full-sample, and ≥ 0.70 on a
  post-2016-only claim.
* Only the basis card's window is 15.0 y (ES/SPX 1-minute + rates to 2025-06).

| id | model (fixed, one trial) | target and book | features (registry + one addition) | MinBTL statement | gate before any slot |
|---|---|---|---|---|---|
| F4-F | ridge regression, λ = 1, inputs z-scored with expanding means / sds, expanding window from the 100th week, no tuning | next-week ES.F return; book = F2-BASIS-FULL G0 sized clip(ŷ / σ̂_ŷ, −1, 1) (sign from the model; the size must not exceed G0's 1 unit) | `vix_term_state`, `days_to_next_fomc`, `vx_term_slope` + addition **`es_basis_full_bpw_chg4`** (4-week change of the rank-1 state, i.e. the slow vs fast component F2-000010 found missing) | trial 25 of the project count; 15.0-y window ⇒ SR floor 0.516 (N 25); a 2014-25-only claim ⇒ 0.589 | F2-BASIS-FULL K0-K1-div pass (F1-000003r: "the forecast cannot sign a book whose gross is negative") |
| F4-G | ridge regression, λ = 1, expanding window from the 36th cycle, no tuning | P1 EXP per-cycle hedged seller return (round-2 G4 or G5, whichever qualifies); book = that variant sized clip(ŷ / σ̂_ŷ, 0, 1) (short or flat, never long: K-F1-3r) | the round-1 feature set's L1 subset (`rv_rth_30m`, `vix_term_state`, `vx_term_slope`, `days_to_next_fomc`) + addition **`xasset_iv_gap`** = ln VIX − mean(ln OVX, ln GVZ, ln VXTLT, ln VXEEM) from `index_daily` (INFRA-A-000016). Cross-asset IV is a feature here, not a sourced state (M6): R-Papers-064/065 say VIX leads, so a high VIX relative to the receivers marks an equity-specific shock | trial 25 or 26; 14.0-y window ⇒ SR floor 0.534-0.538. The round-2 README's cumulative 70-76 (variants) still governs P1's own reading: 0.64-0.65 | round-2 qualifies a G4-G6 variant under its §3.2 rule (incl. m0 ≥ 3 and the option-leg-only line > 0); otherwise F4-G is void |

No F4 card on M5/M6/M15 (no alive base). No ES daily-return F4 card other than F4-F: F1-000001's mapping applies to any
ES model without the basis base card.

---

## d. Beat (e): PUT / BXM as PRIMARY benchmark lines for the vol agent's payoff lines (spec, not code)

Data: `index_daily` PUT, WPUT, BXM, BXMW, CNDR, CLL daily closes (INFRA-A-000016). T-bill rates come from `rates_daily`.
SPXTR is NOT in the store; its substitute is the SPX price index plus the Shiller-D dividend yield, after
INFRA-A-dividends.

1. **Reconciliation line, B-PUT-REC (engine sanity, before any EXP verdict).**
   * The round-2 G4 short-put leg (put half of the straddle, no hedge, 1 lot per roll) uses PUT's own roll calendar
     (third Fridays) and strike rule (R-Events-003).
   * It must reproduce the PUT index's roll-to-roll option-leg return, (PUT_{roll k+1} / PUT_{roll k}) − T-bill accrual,
     within a pre-registered tolerance per roll.
   * The engine sells at the 16:00 bid of the roll date; PUT sells at the 11:30-12:00 VWAP. The expected wedge is about
     one quoted half spread plus the 11:30 → 16:00 index move, so the line is a correlation (≥ 0.95 on roll returns) plus
     a mean-wedge print, not equality.
   * This is the vendor-independent check on the OptionsDX 16:00 spread artefact flagged in round-2 §4. CARD F3-000011
     found 2022's OptionsDX 16:00 spread ≈ 2× the 16:15 close.
2. **Benchmark line, B-PUT-β (for every P1 payoff line).** Option-leg premium of the public put-write =
   PUT − T-bill − β̂·(SPX_TR − T-bill), where β̂ uses an expanding window (R-Papers-073: strategy indices are mostly
   beta).
   * The vol agent's delta-hedged P1 / G4-G6 lines are compared with B-PUT-β on the same rolls (2010-2023 whole, post-2016,
     ex-2020, ex-2022).
   * A payoff line that does not beat B-PUT-β gross at 0× adds nothing beyond a public index.
   * Owned annual points (R-Events-004, DERIVED): PUT 7.11 %/yr vs SPXTR 12.98 % on 2011-23, β 0.45, intercept ≈ +0.5 pp
     after the bill term. The bar is low, but P1 must clear it after costs; the index pays none.
3. **WPUT / BXMW for the weekly cadence.** The same two lines apply to any future weekly SPXW payoff. These are benchmarks
   only; R-Peer-002's −24 % WPUT drawdown already fails D9 unhedged.
4. **Put/call** (staged, 2003-10..2019-10) is NOT a benchmark: it is a volume ratio, not a payoff, and the archive stops
   before 2020 (R-Papers-072).

---

## Research KPI (docs/07 §4.2 rule 4): kills and downgrades of earlier pool items

1. **KILLED on free evidence: the F2-000003 (b) dilution route.**
   * Data-scout REPORT and the brief listed it as "data closed / data-complete".
   * R-Papers-063 + R-Papers-062 + the D10 v2.2 / D6 arithmetic close it: the new release types carry no premium to dilute
     with, and dilution no longer helps D10.
   * Saves the coordinator a panel.
2. **DOWNGRADED: cross-asset vol indices (INFRA-A-000016's 23 indices) as F3 gates / F1 states → F4 features only.** No
   PRIMARY lead into VIX exists (R-Papers-064/065/066).
3. **DOWNGRADED: put/call as a state** (staged INGEST-PLAN #5) → BLOCKED-BY-DATA; ingest priority last.
4. **DOWNGRADED: one-crossing near-ATM short-DTE option payoffs** (the brief's beat (c)). R-Papers-068 + F3-000013 /
   F3-000009 locate the paid premium away from the money, where spreads are wide. Prior for round-2 EXP on top of
   round-2 §4's ≲ 20 %: unchanged in sign, lowered (judgement).
5. **UPGRADED (one reopen): F2-000009 / F2-000010's full-basis clause** → pool rank 1, behind one free ingest.
6. **No change:** F1 (all three kills hold: no realised-variance payoff added), F3-000002/3/4/14 (no VX-intraday or
   options-on-VX data added).

## Ordered INFRA-A ingests this pool needs (from the staged sources)

1. **INFRA-A-dividends** (INGEST-PLAN #4): Shiller `fundamentals_monthly` (both vintages; D/E available_ts = month end
   + 6 months, P/CPI/GS10 + 20 days, ASSUMED) and SSGA `corporate_actions` for ETF.SPY (available_ts = ex-date − 1
   business day, ASSUMED). A10 pairs as in INGEST-PLAN (Shiller P vs SPX 1-minute monthly mean; SPY D×4/P vs Shiller D/P).
   Unblocks F2-BASIS-FULL (q̂) and the SPXTR substitute for B-PUT-β.
2. **Feature registration** (INFRA-A-000017 follow-on, unscored): `es_basis_full_bpw`, `es_calspread_minus_r_bpw`,
   `es_basis_full_bpw_chg4`, and `xasset_iv_gap`. Pure functions with available_at rules stated above; A12 sampling
   applies (A14 900-s whole-suite cap: vectorise).
3. **INFRA-A-000016 follow-up (no new ingest): record release TIMES as ASSUMED** from KSSW Table 1 (R-Papers-062): 08:30 ET
   BEA/BLS/Census/claims, 09:15 INDPRO, 10:00 UMich / JOLTS / M3. This matters only if a future card keys intraday to these
   releases; ALFRED gives dates only (`time_known = false`). Also note the VXFXI break after 2022-02-11 (DATA.md) for any
   feature that uses it; `xasset_iv_gap` does not.
4. **INFRA-A-putcall** (INGEST-PLAN #5): last, optional. Ends 2019-10; no card in this pool needs it.
5. **INFRA-A-fomc-text** (INGEST-PLAN #6): not needed by this pool.

## Open items for the coordinator

* Register F2-BASIS-FULL as an F2 panel only after ingest 1 and features 2 land. Its K0 (persistence) and K1-div lines are
  cheap and run first.
* VOL-RESEARCH-002's round-2 run should add B-PUT-REC and B-PUT-β (§d) as two extra printed lines. They are benchmarks, not
  grid entries (N unchanged).

## Not written

* **Full texts.**
  * R-Papers-064..069, 071..073 were read at abstract level only (paywalls). No coefficient from them enters a card; they
    are used for direction / who-pays / design.
  * The JFQA 2019 KSSW tables may differ from the 2015 draft used here; the published abstract says ≈ 40 % (draft "about
    half").
* **Beckmeyer-Branger-Gayda.** The SSRN page returned 403, so the note is SECONDARY.
* **Release-type variance-premium magnitudes.** No primary source with per-type magnitudes on S&P 500 options beyond
  Londono-Samadi (R-Papers-024, CPI/FOMC/NFP/GDP) was retrieved. The OptionMetrics 0DTE VRP blog (SPX mean 0.0028) was
  seen in search results only and not used.
* **CME BTIC** (a same-close basis execution route). Its page timed out. It is not in the tradable set anyway.
* **Missing data sources.**
  * No primary source was found for a free consensus / survey-median series (M3).
  * No free foreign-index price source was checked (F1-GVRP).
* **Basis card's single-index SR prior.** It (0.3-0.4) is R-Papers-006's judgement, not a published single-index
  number.
