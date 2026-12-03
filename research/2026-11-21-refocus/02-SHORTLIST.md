# 02 — Ranked shortlist: ten candidates for net return (2026-11-21)

Ranking key = expected net Sharpe per unit of tail risk × how soon it can be tested on owned data. Every "expected net
SR" is this Researcher's prior from the recorded numbers (01-COVERAGE) and the literature; none is a measurement.
"Chance at frozen D" = subjective probability that one pre-registered configuration passes every scored D item
(D2-D13) on the first gate, given the recorded bars (D2 0.5/0.3/>0, D6 t ≥ 3, D9 DD ≤ 15 % at 10 % vol, D10). For
calibration: a Gaussian SR 1.0 strategy has a median 15-year max drawdown of 18.7 % at 10 % vol
(`scripts/dd_arith_out.txt`), so D9 alone fails most honest SR-1 books; see 03 and 05.

Data columns: "owned" = in the canonical store (`docs/infra/store.md` tables); engine = `src/backtest/event_driven.py`
as frozen (INFRA-B-000001..010). Known store gaps: no SPXW in `options_daily`; `options_eod` quotes (SPX/SPXW/VIX/VIXW
2010-01..2023-12, 16:00 ET, no OI, vendor volume unreliable) are not a fill source; no option bid/ask after 2023-12 except
132 cycle days; no VIX 1-minute; no VX intraday.

| rank | strategy (family) | expected net SR (prior) | return at what vol | data owned | testable now | chance at frozen D |
|---|---|---|---|---|---|---|
| 1 | VX futures vs SPX-option-implied forward variance, relative value (13a) | 0.4-0.9 | 6-12 % at 12-15 % | yes (options_eod 2010-23 + VX.F settles 2013-25) | yes, futures-only book; signal built from EOD chains | 25 % |
| 2 | Short SPX premium held to expiry, ES delta-hedged, one crossing (1d EXP) | 0.4-0.8 | 4-8 % at 10 % | yes 2010-23 quotes (not a fill source), 2020-25 prints | screen yes; scored needs INFRA-B quote fills | 20 % |
| 3 | VIX-option vol-of-vol premium, VX band-hedged (6e, F3-OPT-M) | 0.3-0.8 (post-2016) | 3-8 % at 10 % | yes (options_eod VIX 2010-23) | screen yes; scored needs VIXO engine class | 15 % |
| 4 | Pre-FOMC drift, VIX-gated long ES (10a near miss) | 0.6-0.8 | 6-8 % at 10 % | yes (ES 1-min, VIX, macro_events to 2025-06) | yes, now | 15 % (D6, positive-years) |
| 5 | Short VX carry, ES beta-hedged, premium-state exit, hard DD cap (2c+2f) | 0.2-0.5 | 3-6 % at 10-15 % | yes | yes, now | 10 % (D9) |
| 6 | VX curve long/short and mid-curve carry (2h, 2i) | 0.2-0.5 | 3-5 % at 10 % | yes (Cboe per-contract 2013-25) | yes, now | 10 % |
| 7 | Monthly ATM put-write / 30Δ buy-write, one crossing, beta-neutralised (1e) | 0.1-0.3 ex-beta (0.6 raw) | 7-9 % raw at 10 %; ≈ 1-3 % ex-beta | yes (SPX root prints 2020-25; quotes 2010-23) | screen yes | 5 % ex-beta; raw fails beta/D9 |
| 8 | Weekly SPXW put spread to the PM settlement, jump-tail premium (6c, F3-OPT-K) | 0.2-0.5 | 2-5 % at 10 % | partly (SPXW EOD 2010-23; no 2024-25) | screen yes; scored needs SPXW PM settlement + quote fills | 10 % |
| 9 | Vol-managed / VRP-timed ES exposure (4a) | 0.5-0.9 raw (= beta) | 5-9 % at 10 % | yes | yes | 0 % as alpha (duplicate of F1-000001); benchmark line only |
| 10 | Constant-maturity short VX, ETP-style, at high vol (3a) | 0.3-0.6 | 15-40 % at 40-80 % vol; −90 % days | yes | yes | 0 % (D9); listed as the raw-return reference |

Parked (not in the ten): dispersion (no single-stock options), 0DTE (no intraday SPXW quotes), weekend/weeknight option
premia (spreads take 69-98 % of the decay on owned data), event straddles on monthlies (no mechanism on the store), cross-asset
vol (no tradable instrument), ML on the index target (nothing qualifies), gamma scalping on the RSI forecast (scored negative).

## Candidate cards

### 1. VX futures vs option-implied forward variance (relative value)

* **Trade.** Each session, compute from the 16:00 SPX chain the synthetic variance-swap forward over each VX contract's
  30-day window (Cboe VIX-formula strips on the two expiries bracketing the VX expiry and the one 30 days later). Sell
  the VX contract whose price exceeds that forward by more than a band (and buy when it sits below), hedge the equity
  beta with ES, hold until the deviation closes or expiry; one decision per week.
* **Mechanism (PRIMARY).** Carr-Wu 2006 / Van Tassel 2020: a VX price is bounded above by the forward variance-swap rate
  (Jensen); the deviation is persistent, widens in stress and predicts VX returns in excess of the forward
  (FRBNY SR 953, 2004-03..2020-06). The payer is the VIX-ETP / hedging flow that bids VX above the options-implied
  forward (Asensio 2020 traces calendar-spread profits to the same channel).
* **Published performance.** Van Tassel (2019 AEA draft): a strategy that sells/buys VX against the signal and hedges
  with the forward earned Sharpe ≈ 0.5; a secondary summary of a later draft quotes 3.0 for the forward-hedged version
  (UNVERIFIED; the forward leg is not tradable for us, so the relevant figure is the lower one). Crash episodes: the
  deviation turns negative in stress, i.e. the rule is **flat or long** VX into 2018-02 and 2020-03 by construction
  (the same property F3-000003's G2 had and failed on D9 only through its D+2 timing).
* **Turnover and cost.** Weekly decisions, median holding 2-6 weeks: ≈ 10-25 VX round trips a year at 57-134 bp of
  notional each (R-Costs-001, costs-1.4.0 fees sourced) plus ES hedge trades at 1-2 bp. A 2-4 vol-point edge per
  trade against ≈ 1 point of cost. Cost sensitivity: the 2× leg bites when the band is narrow; pre-register a band
  wide enough that the median trade's expected deviation ≥ 3 × the 1× round trip.
* **Capacity.** Small account fine: 1-5 VX contracts; VX ADV tens of thousands.
* **Data.** Owned: `options_eod` SPX/SPXW chains 2010-01..2023-12 (bid/ask, 16:00 ET, R-Micro-003 asynchrony: the
  signal is a level, not a minute-synchronous basis, so the last-5-minute ES move matters less than for F2-000010 but must
  be reported), `futures_daily` VX.F.* settles 2013-05.., `rates_daily`, VIX. Missing: 2024-01..2025-06 option chains
  (DiscountOptionData 149 USD, 06-DATA) — without it the scored window is 2013-05..2023-12 (10.6 y; MinBTL N_max 11 at SR 0.5).
* **Engine.** VX daily + ES 1-minute multi-table books exist (INFRA-B-000006); dated VX.F contracts expire at the VRO
  settle (INFRA-B-000005). Needs: the held-ES.c.0 roll fix (INFRA-B, trials/T1) or a flatten-before-expiry rule;
  the signal computed off-engine as a registered feature (A12, point in time) so B3 passes.
* **Frozen D prior.** D2 plausible (one-leg futures costs); D9 is the open question (the hedged book's skew should be
  mild because it is not short into spikes; DD unknown); D10 fine (≈ 20 trades/yr); D6 t ≥ 3 on 10.6 y needs SR ≈ 0.9
  — the binding line. Chance 25 %.
* **Kill clauses to clear.** F3-000001 (i) bans slope-threshold conditioning: the deviation is VX minus an
  options-implied forward, not the VX curve slope — a different, sourced object; F3-000002 asks for "a sourced VX/ES
  construction [that] passes the pre-committed V1-V8 lines" — this is one; F3-000004 "not a daily D+2 mark on a to-expiry
  signal" — weekly decisions, settle fills.

### 2. Short SPX premium held to expiry, delta-hedged (EXP)

* **Trade.** On each monthly cycle sell the front SPX-root ATM straddle (G4) or 25Δ strangle (G5) at the 16:00 bid,
  hold to the AM settlement at `SPX.SET` (one crossing), delta-hedge with ES on a fixed band (|Δ| > 0.10) or weekly;
  size by a fixed fraction of vega per unit of equity (no vol targeting on the option's own sigma).
* **Mechanism.** VRP (Carr-Wu 2009, BTZ 2009): recorded on the store as P1 always-short gross SR 1.22 (t 3.83, 2010-23;
  t 2.79 post-2016), VIX² − RV t 4.0 ex-2020-03. The two crossings cost 73 % of the gross; cash settlement costs 0.
* **Published / recorded performance.** Dörries-Korn-Power (CFR WP 23-06, 1996-2020): straddles, strangles and variance
  swaps "attractive if properly designed", with sharp crisis losses; PUT 1986-2015: 10.1 %/yr at 10.2 % sd (unhedged);
  store: P1 net 1× 0.32 (22-session buy-back). Round-2 arithmetic: hold-to-expiry cuts the cost share from 0.73 to ≈ 0.35
  if the gross grows ×1.5 with the longer hold — i.e. net SR ≈ 0.6-0.8 **if** that holds (DERIVED, unvalidated). Crash
  episodes: 2018-02 (one −4 % day) and 2020-03 are in sample; the hedged straddle's 2020-03 loss is a gamma loss of
  several months of premium.
* **Turnover and cost.** 12 entries/yr, one option crossing each (quoted half spread ≈ 1 index point per ATM leg at the
  16:00 snapshot), ES band hedge ≈ 5 delta units per cycle (≈ 10 ES round trips at 1.05-2.1 bp). Cost sensitivity: the
  2× leg doubles the entry half spread; the sqrt impact term is undefined on EOD quotes (no reliable volume) — must be
  pre-registered as a fixed per-contract surcharge or the trial stays UNVALIDATED on B5.
* **Capacity.** 1-20 straddles; irrelevant for a small account.
* **Data.** Owned: `options_eod` 2010-23 quotes (not a fill source), `options_daily` SPX prints 2020-25 (fill source,
  trade prints + proxy spread), `options_quotes_marks` on 132 cycle days (NBBO fills), `SPX.SET`.
* **Engine.** Expresses the SPX-root version today on `options_daily` (2020-01..2025-06, 5.5 y: MinBTL N_max 4 at
  SR 0.5). The 14-year version needs INFRA-B: quote fills from `options_eod` (gap 2 of sweep 4) and an ADV rule for
  impact (gap 3). Also the held-ES roll fix.
* **Frozen D prior.** D2 doubtful but possible; D9 is the killer: short-vol skew < −2 ⇒ a tail hedge is mandatory
  (F3-000005's cap cost 45 % of the credit; Israelov: size is the cheaper hedge). D13 may trigger. Chance 20 %.
* **Kill clauses.** F3-000005 bans "the ATM/25-delta short straddle/strangle on the SPX root on this window [2020-25]"
  unless the premium line passes on the book's own strikes at NW t ≥ 2 on 2020-25 AND 2022-25 — the 2022 gross ≈ 0 makes
  this the first screen line; F1-000003r's "a different payoff whose gross is positive at 0× on real quotes" — EXP is a
  different payoff from the 22-session buy-back. The 2024-25 leg (149 USD) is needed to meet the clause's samples.

### 3. VIX-option vol-of-vol premium, VX band-hedged (F3-OPT-M)

* **Trade.** Each monthly VIX cycle, sell 0.80-0.90 F puts on VIX (parity forward F from the VIX chain) at the 16:00
  bid, hedge the VX delta with the matching VX contract re-hedged only outside a ±0.15 delta band, hold to the VRO.
* **Mechanism.** HSST 2019 JFQA: OTM VIX puts earn −2.44 % of the index/month for the buyer (t −3.24). Store: unhedged
  seller −0.84 %/month (t −2.09, no mechanism), **VX-hedged +0.98 %/month (t 4.15) post-2016**, net after quoted
  spread + daily Black-76 hedge −0.19 % (t −0.86); the daily hedge costs 0.53 % of VIX per cycle.
* **Performance prior.** Post-2016 gross t 4.15 on 7 years; if the band hedge cuts the hedge cost by half (R-Papers-032
  Whalley-Wilmott, DERIVED), net ≈ +0.3 %/month: SR 0.5-0.8 at ≈ 8 % vol. 2018-02: VIX puts expire worthless (seller
  wins), the VX hedge loses — the hedged book's 2018-02 and 2020-03 are the first lines to read (DD10 59 % recorded
  for the daily-hedged version).
* **Turnover and cost.** 12 option crossings/yr; VIXO fees sourced (0.45/contract top tier), quoted half spread
  measured 0.11 of mid (costs-1.4.0); VX hedge 4-10 round trips/yr.
* **Data.** Owned: `options_eod` VIXO.VIX/VIXW 2010-01..2023-12, VX.F settles. Missing: 2024-25 (149 USD bundle).
* **Engine.** Not expressible: no VIXO instrument (parser, VRO settlement, quote fills) — INFRA-A/B pair named in
  killed/F3-000012; costs-1.4.0 already has the VIXO cost class.
* **Frozen D prior.** D7 binds hard: post-2016 is 7 y (N_max 6 at SR 0.5); whole-sample gross ≈ 0 (2013-16 flat).
  D9 uncertain. Chance 15 %.
* **Kill clause.** F3-000012 (a): "a different, pre-registered hedge rule whose cost is a fraction of the 0.53 % … AND
  its net line at NW t ≥ 2 on 2013-23 AND 2017-23" — the 2013-23 leg is the problem.

### 4. Pre-FOMC drift, VIX-gated long ES (near miss)

* **Trade.** Long 1 ES from the close two sessions before a scheduled FOMC decision to 14:00 ET on the decision day,
  only when VIX(t−2) is above its trailing-8-meeting median; flat otherwise; no overnight ES roll exposure (flatten
  before quarterly expiries).
* **Mechanism.** Lucca-Moench 2015 (49 bp/meeting 1994-2011); HPWZ 2022 heightened-uncertainty resolution. Store:
  2010-25 ungated drift absent on the full sample (F2-000003), **VIX gate 30 bp/meeting t 2.9, net SR 0.76, DD 9.6 %,
  top-5 share 54 % (58 % vs a 61 % v2.2 line)**; F2-000011: the same VIX gate 37.9 bp t 3.18 on 88 meetings (2010-23),
  beta bound passes on gated meetings (δ t 2.7-3.5).
* **Performance.** ≈ 8 meetings/yr, ≈ 4 gated: 7-8 %/yr at 10 % vol by the recorded SR; 2020-03 (unscheduled cuts are
  excluded by `scheduled=true`); 2022 positive (hiking-cycle meetings gated in).
* **Turnover and cost.** 4-8 ES round trips/yr at 1.05-2.1 bp: negligible; 3× costs change nothing.
* **Data.** All owned to 2025-06 (ES 1-min, VIX, `macro_events`). Lockbox adds 2025-07.. meetings for D8.
* **Engine.** Expressible today (toy-style ES strategy; the F2 panel ran engine G2 books).
* **Frozen D prior.** D2 passes on the record; **D6 (t ≥ 3 / SR 0.773 on 15 y) fails by 0.01-0.03**; D10
  positive-years line binds when a year has no gated meeting; D9 passes (DD 9.6 %). Chance 15 %. Honest reading: this
  is a real but small line (≈ 8 %/yr) whose statistical margin is thin; it buys the book diversification, not 40 %.
* **Kill clauses.** F2-000003 was killed by its own pre-committed rule; F2-000011's clause (a) asks for SPXW EOD 2024-25
  for the options gate — the VIX gate needs nothing new. Re-registering a near-duplicate of a killed GRID member is a
  human/Orchestrator ruling (F2 README) — ruling 11 in 05.

### 5. Short VX carry, ES beta-hedged, premium-state exit, hard cap

* **Trade.** Short 1 front VX (≥ 10 sessions to expiry) hedged with β̂ ≈ 0.4 ES per lot (expanding-window weekly
  regression, point in time), exit to flat when the Cheng premium estimate (VX − expanding ln-VIX projection) ≤ 0 or
  when the contract is in backwardation; re-enter after 5 sessions; fixed 1-lot size, hard stop at −15 % of equity.
* **Record.** Naked: net 0.47/0.44, DD 34 %, skew −2.2; hedged books net ≤ 0.28; V7 VIX > 20 D2 0.56/0.44/0.33 DD 38 %;
  the Cheng state's to-expiry coefficient 0.55 (t 1.7); 2020-03 alone −34 % at 10 % vol. Published: Cheng 2019 (higher
  Sharpe than short-only when exiting on negative premium; numbers paywalled); Simon-Campasano (hedge ≈ 1 ES per VX;
  Sortino only); vol-timing WP 2024: VX Sharpe 0.61 → 0.78 with timing.
* **Why still listed.** It is the cheapest expression of the largest documented premium and every owned-data book in
  the record earned a positive net return; it died on the tail lines. Under H2 the question is whether a hard cap
  (sizing, not a VX calendar) brings DD inside the owner's risk budget at a known cost in SR.
* **Chance 10 %** at the frozen D9 15 % line; higher if the owner adopts a wider risk budget (05, ruling 7).
* **Kill clauses.** F3-000001 (i)-(vi): no slope-threshold filter (the exit is on the premium state and backwardation,
  (i) names "any threshold" on the slope — the backwardation exit must be dropped or argued as the Cheng state);
  no VX-calendar hedge (none); no sigma-targeting (fixed lots); F3-000002 V1-V8 under D+2 — the construction must be
  new (the premium-state exit plus hard cap was not among V1-V8).

### 6. VX curve long/short and mid-curve carry

* **Trade.** (a) Short the 4th-6th month VX, ES-hedged (lower vol-of-vol, lower beta than the front; roll-down per
  month smaller but spread cost similar); (b) long front / short 5th month in contango, reversed in backwardation
  (Avellaneda et al. 2021 DNN paper's dominant action, arXiv 2103.02016). Weekly decisions, settle fills.
* **Record / literature.** F3-000001 tested nearest and third contracts only; Avellaneda-Papanicolaou: static ETP
  short Sharpe < 0.5; the calendar spread as the trade (Asensio) was DEAD-ON-CONSTRAINTS on 4-leg cost. Mid-curve
  short is a 2-leg book (VX + ES), so the cost bound is the front's. Expected net 0.2-0.5; DD lower than the front's.
* **Data / engine.** Owned (Cboe VX.F.* 2013-25 all months); engine expresses it. Chance 10 %.

### 7. Monthly put-write / 30Δ buy-write, one crossing, beta-neutralised

* **Trade.** PUT-methodology: sell the next monthly ATM SPX put at the 16:00 bid on the SET day (or the Thursday row's
  open on the engine), fully collateralised, hold to the SOQ; beta-neutralise with a fixed short ES of 0.45 of the
  notional (R-Events-004's annual beta) so the scored line is the option leg.
* **Record / literature.** PUT 1986-2015 10.13 %/yr at 10.16 % sd (Cboe); Sharpe 0.65 vs SPX 0.49 through 2018
  (Bondarenko); DD −32.7 % (2008); 2011-23 beta 0.45, intercept ≈ +1 pp (R-Events-004); store: the ATM premium on the
  SPX root 2020-25 is t −0.39 (F3-000005), F3-000009 SET-eve K1 passes but is cost-dominated. The ex-beta line is small.
* **Why listed.** It is the industry's reference return line, one crossing, expressible on the engine today, and the
  natural reconciliation line (index_daily holds PUT/BXM/WPUT/BXMW/CNDR/CLL): if the engine cannot reproduce PUT's
  option leg on 2020-25 within costs, no option candidate's engine number should be believed.
* **Chance 5 %** ex-beta (the raw line fails the beta bound and D9).

### 8. Weekly SPXW put spread to the PM settlement (F3-OPT-K)

* **Trade.** Each Friday sell the −0.5 σ SPXW put, buy the −2.0 σ put of the next Friday's PM expiry, hold to the SPX
  close settlement; unhedged (G0) or static ES hedge (G1). AFT 2017: short-dated deep-OTM puts price the negative jump
  tail ≈ 10× its physical size. WPUT 2006-18: 37 %/yr gross premium, −24.2 % DD, beta 0.54 (unhedged ATM).
* **Record.** Vol-agent P3 (SPX-root 25/10Δ put spread to the AM settle, unhedged): short SR 0× 0.44, 1× 0.32, no base
  edge by the 0× t rule (t 1.47); the SPXW weekly version is untested. Bounded max loss (strike width − credit) helps D9.
* **Data / engine.** SPXW EOD 2010-23 only (no 2024-25; 149 USD); engine lacks SPXW PM settlement and EOD quote fills
  (INFRA-B). Chance 10 %.

### 9. Vol-managed / VRP-timed ES exposure (benchmark line)

Managed SR 0.908 vs constant 0.879 on the store (F1-000001); Cederburg et al.: no OOS gain. It is the equity premium at
a chosen vol. Not a candidate for N; it is the line every delta-one or beta-heavy candidate must beat (the beta bound).

### 10. Constant-maturity short VX at high vol (raw-return reference)

XIV-style: ≈ 40 %/yr with ≈ 6× equity vol pre-2018 (Sharpe ≈ 0.65, beta ≈ 4.6, WEAK source), −90 %+ in one day on
2018-02-05 (FAJ 2021). On the store the naked short's DD is 34 % at 10 % vol; at the 40 %/yr level (vol ≈ 80 %) the
median 15-year drawdown exceeds the capital (`scripts/dd_arith_out.txt`). Listed so the 40 % question has its honest
reference point: this is what "40 % from volatility" has historically looked like.
