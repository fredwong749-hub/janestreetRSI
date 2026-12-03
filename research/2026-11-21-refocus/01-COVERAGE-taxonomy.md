# 01 — Coverage: taxonomy of volatility strategy families against the library (2026-11-21)

Researcher output (docs/07 §4). No trial, no ledger entry, no judge run, no data read (docs/07 §4.2 rule 3 forbids the
Researcher to touch the store; the brief's "if permitted" clause therefore resolves to no store diagnostics, and every
number below is a published figure or one already recorded in `docs/knowledge/` / `research/`). Every PnL figure is
UNVALIDATED (CLAUDE.md rule 6). Retrieval date of every web source: 2026-11-21; no market fact after 2025-06-30 is used
(rule 5): figures from post-cutoff factsheets were not copied.

Legend. **Lib** = covered by an R-note or a hypothesis card. **Trial** = a scored Rubric D trial exists (N counts).
**Killed by** = E (store evidence through `Store.as_of`, pre-committed rules), D (debate / research arithmetic alone,
no store number), M (blocked on missing data), — (open). Card ids are in `docs/knowledge/F{1,2,3}/killed/`.

## Taxonomy

| # | family | sub-families considered | Lib | Trial | status / killed by | what the record says (recorded numbers) |
|---|---|---|---|---|---|---|
| 1 | **Variance risk premium (VRP) harvesting, SPX options** | 1a short ATM straddle held to SET (F3-000005 G1, F1-000003/r); 1b short 25Δ strangle + 10Δ cap (F3-000005); 1c model-free variance strip / synthetic swap (F3-000006/6r, vol-agent P4); 1d delta-hedged straddle 22-session hold (vol-agent P1, round-2 spec); 1e put-writing PUT/WPUT-style (R-Events-003/004, R-Peer-002); 1f covered calls (R-Papers-073) | yes | **1** (RSI-R-000001, v006-conditioned daily straddle: gross SR +0.01, net −3.07) | 1a E (ATM premium t −0.39 on 2020-25; NBBO entries gross < 0); 1b E (cost + beta); 1c E (band premium t 1.35; 41 % of the premium below 0.80 F unprinted; 0 proxy fills); 1d **open**: P1 always-short gross SR 1.22 (t 3.83, 2010-23), net 1× 0.32, 2× −0.55; cost = 73 % of gross, 85 % of it option half spreads; 1e **open, beta**: PUT 1986-2015 10.13 %/yr at 10.16 % sd vs SPX 9.85 % at 15.26 % (Cboe); PUT 2011-23 beta 0.45, intercept ≈ +1 pp (R-Events-004); 1f not tested | The premium is real and sits in the wings (VIX² − RV t 4.0 ex-2020-03), but every expression that crosses the spread twice dies; one-crossing (hold-to-expiry) expressions are the one untested axis (VOL-RESEARCH-002 G4-G6). |
| 2 | **VIX futures term-structure carry / roll-down** | 2a naked short front / third contract (F3-000001/2); 2b slope-filtered (F3-000001); 2c ES beta-hedged (F3-000002 V3-V5); 2d VIX-level switch (V6/V7); 2e long-in-backwardation overlay (V2); 2f Cheng premium state (F3-000003/4); 2g VX calendar RV (R-Papers-013); 2h mid-curve (4th-7th month) carry; 2i curve long/short (Avellaneda) | yes | 0 | 2a-2f E (naked net 0.47 / 0.44, DD 34 % at 10 % vol, skew −2.2, beta 0.41 ES/lot, rho 0.73; hedged books net ≤ 0.28; VIX > 20 switch passes D2 0.56/0.44/0.33 but DD 38 %; Cheng state to-expiry b 0.55 t 1.7, 2020 = 76 % of net); 2g D (4 legs × 57-134 bp); 2h, 2i **not tested** (F3-000001 tested nearest and third only) | "VX carry on daily data is equity beta plus a D9 tail" (phase-1 note). The return exists (≈ 0.45 net SR naked); it fails D9/D10, not D2. |
| 3 | **VIX ETP-style (constant-maturity short, daily rebalanced; levered/inverse)** | 3a −1× / −0.5× constant-maturity short (XIV/SVXY replication); 3b ETP end-of-day rebalancing flow (R-Papers-010) | partly | 0 | 3a D (duplicate of 2a with daily resizing, which F3-000001 (iii) bans as pro-cyclical); 3b M (intraday VX, ETP AUM) | XIV: ≈ 40 %/yr with ≈ 6× SPX vol, Sharpe ≈ 0.65, beta ≈ 4.6 (single blog, WEAK); −90 %+ on 2018-02-05 (FAJ 2021). Highest raw return in the taxonomy, dead on D9 by construction. |
| 4 | **Volatility-timing of equity exposure (vol targeting, VRP-timed beta)** | 4a 1/σ or 1/σ² managed ES (F1-000001); 4b BTZ VRP → ES timing (R-Papers-018, sweep-3 C16); 4c SKEW / tail-implied ES timing (C15); 4d GARCH-in-mean / regime timing (vol-models KPI) | yes | 0 | 4a E (managed SR 0.908 vs constant 0.879; beats constant in 1/14 years; DD 19.2 % in 2022); 4b-4d D (duplicate of the F1-000001 mapping) | Moreira-Muir: +25 % Sharpe on the market factor (1926-2015); Cederburg et al. 2020: no out-of-sample gain. It is beta at a chosen vol, not a vol strategy. Useful only as the book's benchmark line. |
| 5 | **Dispersion / correlation** | 5a index vs single-stock options (DMV 2009); 5b implied-correlation timing | no (new) | 0 | M (no single-stock options beyond the 2022-H2 SPY/TSLA/KO sample; no engine class); literature: correlation premium large and negative, dispersion loses when correlation spikes (stress) | Not testable here; many legs; capacity fine but cost-heavy. Out of scope until equity options exist in the store. |
| 6 | **Skew and tail** | 6a static risk reversal (KNS, F3-000007); 6b dynamic skew swap (clause of F3-000007); 6c put spreads (vol-agent P3; F3-OPT-K); 6d tail hedging as an overlay (R-Peer-001, VXTH, PPUT); 6e short OTM VIX puts / vol-of-vol (F3-000012, HSST) | yes | 0 | 6a E (premium t −4.4 confirmed; hedged gross ≈ 0; SR 1× −0.15); 6b M/D (daily OTM-ladder rebalancing, cost); 6c partly E (P3 short 0× 0.44 / 1× 0.32, no base edge; F3-OPT-K untested, SPXW engine gaps); 6d D (Israelov: protection costs more than divesting; PPUT 708 % vs PUT 1835 % cumulative; OTM VIX calls lose 2.3-2.4 %/day residual, Park 2015); 6e E (hedged premium +0.98 %/month t 4.15 post-2016, net t −0.93 after quoted spread + daily VX hedge, DD10 59 %; successor F3-OPT-M = band hedge, free, **not debated**) | Tail hedging is a cost centre, not a return family. The vol-of-vol premium is the one skew object with a surviving post-2016 gross line. |
| 7 | **Calendar / term-structure spreads** | 7a SPX variance front vs second month (R-Papers-019, M16); 7b event-spanning SPXW calendars (F3-000011); 7c VX calendar (2g) | yes | 0 | 7a D (second-month claim carries ≈ 0 premium, so the calendar = the dead short front leg at two legs' cost); 7b E (+3.5 bp t 0.56 over placebo on 14 years); 7c D | Dead on recorded evidence and arithmetic. |
| 8 | **Overnight / weekend / intraday option return patterns** | 8a SET-weekend puts (F3-000008); 8b every-weekend close-to-close (F3-OPT-J); 8c SET-eve night (F3-000009); 8d last-day SPXW puts (F3-000013; O′ successor); 8e weeknight short (F3-OPT-H); 8f day/night switch (Muravyev-Ni) | yes | 0 | 8a E (+0.011 t 0.43 on 2020-25); 8b D (sweep-4 addendum: spreads take 69-98 % of the decay); 8c E (K1 passes t 4.11, cost-dominated m0 1.81); 8d E (t 0.47; O′ second look +47 % of bid t 3.64 needs the 2024-25 SPXW leg); 8e M (every-day open quotes); 8f M + D (two crossings per day; CXO/M-N: frictions swamp) | Muravyev-Ni: delta-hedged SPX option −0.7 %/day, −1 % overnight, +0.3 % intraday (JFE 2020). The sign is real; no owned expression clears one quoted crossing per night. |
| 9 | **0DTE** | 9a short 0DTE straddles/strangles/condors; 9b 0DTE covered call timing; 9c intraday trend with 0DTE | partly (R-Regime-002, R-Papers-070) | 0 | M (no intraday SPXW quotes; options_eod is a 16:00 snapshot; 0DTE in the store only as EOD rows 2010-23 and the 2022-H2 sample) + D (Vilkov WP 2016-23: median returns of most popular 0DTE strategies negative; BBG 2023: retail losses ≈ 60 % transaction costs) | Needs minute quotes on SPXW (≈ 1.7 k USD/yr-range on Databento; by-window lists cheaper). Not a near-term line. |
| 10 | **Event premia (FOMC, CPI, NFP; earnings-season index effects)** | 10a pre-FOMC drift ES (F2-000003, F2-000011); 10b release-day straddles SPX root (F3-000010); 10c SPXW event calendars (F3-000011); 10d announcement-day premium (Savor-Wilson; R-Papers-063); 10e FOMC-cycle weeks (F2-000007); 10f post-FOMC momentum (F2-000008); 10g earnings season | yes | 0 | 10a E but **near miss on return**: VIX-gated pre-FOMC long ES net SR 0.76, DD 9.6 %, 30 bp/meeting t 2.9 (2016-25 driven); fails D6 (t ≥ 3 / SR 0.773) and the positive-years line, not D2; 10b E (−0.75 % of premium t −0.47); 10c E; 10d D (only FOMC survives day-of-month controls); 10e, 10f E; 10g not considered (index-level earnings-season vol effect has no PRIMARY source in the library) | Wright 2020 / Londono-Samadi: event-spanning VRP +44 %, large on FOMC days, in IV units; the store finds the realised crush ≈ the realised move on monthlies. The only live return object is the gated ES drift. |
| 11 | **Gamma scalping driven by RV forecasts (long vol when forecast > IV)** | 11a HAR4-signed straddle (F1-000003/r); 11b v006 vs IV² (RSI-R-000001); 11c intraday-only long gamma (8f) | yes | **1** (RSI-R-000001) | 11a E; 11b **E, scored**: s = ln h − ln IV² < 0 on 95 % of days, so the book is short-only; conditioning adds nothing to short-always; gross 0-77 USD/lot-day vs ≈ 150 USD quoted round trip; 11c M | The forecast loop's information gain (gate d_iv2 0.03 QLIKE) is not monetisable on EOD SPX options at costs-1.4.0. |
| 12 | **Cross-asset vol (rates, FX, commodities vol indices)** | 12a VIX/GVZ/EVZ/OVX spillovers (R-Papers-064-066); 12b global VRP (R-Papers-067); 12c VSTOXX-VIX, TYVIX | partly | 0 | D (receivers, not leaders; crisis-only spillovers) + M (no tradable instrument in the store: OVX/GVZ futures illiquid or delisted; VSTOXX not owned) | F4 features only. |
| 13 | **Relative value VIX futures vs SPX options** | 13a VX vs option-implied forward variance (Van Tassel, NY Fed SR 953: VX bounded above by the variance-swap forward; deviations predict VX returns, 2004-2020); 13b VX settle vs VIX-option parity forward (sweep-4 M13) | **no** (13a absent; 13b dropped) | 0 | 13a **open, untested**; 13b D (median gap 0.05 pt = one tick) | The one listed family with a PRIMARY mechanism, a futures expression, and owned data (options_eod SPX chains 2010-23 + VX settles) that the library never considered. Published Sharpe: ≈ 0.5 in the 2019 preliminary draft (a secondary summary quotes 3.0 for the forward-hedged version; UNVERIFIED, the hedge leg is not tradable here). |
| 14 | **ML surface / forecast-driven strategies** | 14a XGBoost on option payoffs (VOL-ML-001/002: 16 configs × 4 payoffs); 14b cross-sectional option-return ML (BBMW RFS 2023); 14c the RSI forecast loop as a signal (11b) | yes | 1 (11b) | 14a E (nothing qualifies; best cell SR 0.11 at 1×, DSR 0.22); 14b M (single-stock options); 14c E | ML adds no OOS skill on the index target (BRZ 2024, Audrino-Knaus); any edge must come from the payoff, not the model. |
| 15 | **VIX-option relative value / VIX IV slope states** | 15a VIX-option IV slope → VX (Yoon-Ruan-Zhang 2022); 15b VVIX state (F3-000014) | partly | 0 | 15b E (shorts into 4/4 spikes; t −0.02); 15a not tested (sign not read) | Reserve. |
| 16 | **Futures basis / financing (ES)** | 16a HMV basis timing (F2-000009/10; sweep-5 rank 1 reopen); 16b box-rate / implied-dividend states | yes | 0 | 16a E twice; the full point-in-time basis card (sweep-5) is dispatchable but has a prior SR 0.3-0.4 (below D6); 16b D | Not a vol family; listed because the sweeps spent effort on it. |
| 17 | **Scheduled ES calendar/clock effects (F2 rest)** | last-half-hour, month-end, overnight windows, SOQ spike, positioning | yes | 0 | E (ten cards) | Dead on evidence; costs 2.1 bp per ES round trip vs ≈ 1.5-3 bp edges after 2014. |

Families the brief listed and the taxonomy covers: VRP (1), VX carry (2), VIX ETP (3), vol-timing (4), dispersion (5),
skew/tail (6), calendar (7), overnight/weekend/intraday (8), 0DTE (9), event premia (10), gamma scalping (11),
cross-asset (12), VIX-vs-SPX RV (13), ML (14). Added: VIX-option states (15), ES basis (16), ES clock effects (17),
mid-curve and curve long/short VX (2h, 2i), put/covered-call benchmarks (1e, 1f).

## Counts

| | families | sub-families |
|---|---|---|
| in the library | 15 of 17 | 54 |
| with a scored trial | 1 (RSI-R) | 1 |
| killed on store evidence (E) | — | 31 |
| killed by debate / arithmetic alone (D) | — | 12 |
| blocked on missing data (M) | — | 9 |
| open and testable on owned data | — | 1d (hold-to-expiry premium), 1e (put-write, beta), 2h/2i (mid-curve, curve L/S), 6e-successor (F3-OPT-M band hedge), 10a (gated pre-FOMC, near miss), **13a (VX vs options forward, never considered)** |

## Reading of the coverage

1. The library is wide and the kills are mostly honest: 31 of 52 closures carry a store number computed under rules
   committed before the number. The two families that were never considered are the ones a returns-first programme
   would start from: **VX-vs-options relative value (13a)** and the **one-crossing VRP expressions (1d EXP, 1e)**.
2. Three "kills" are really risk-rubric kills of positive-return books: naked short VX (net 0.45, DD 34 %), the VIX > 20
   short-VX switch (D2 pass, DD 38 %), and the gated pre-FOMC ES drift (net 0.76, DD 9.6 %, fails D6 by 0.01). Under a
   returns-first H2 they are candidates with a known tail problem, not dead ideas.
3. Nothing in the library was killed "on debate alone" without either a store number or an arithmetic cost bound; the
   weakest closures are the D-class cost-bound ones (2g, 7a, 8b, 8f), where the bound used ASSUMED spreads.
4. Every options family that needs two quoted crossings per holding period is dead on the owned EOD quotes; every
   family that needs intraday quotes (8e, 8f, 9, 3b) is data-blocked. The futures families (2, 13) are the only ones
   where the cost model is a sourced fee plus a one-tick spread.

## Sources (beyond the library; retrieved 2026-11-21)

* Muravyev, D. and Ni, X. (2020), "Why do option returns change sign from day to night?", JFE 136(1), 219-238
  (abstract: −0.7 %/day; overnight −1 %, intraday +0.3 %). https://ideas.repec.org/a/eee/jfinec/v136y2020i1p219-238.html
* Van Tassel, P. (2020), "The Law of One Price in Equity Volatility Markets", FRBNY Staff Report 953 (abstract; the
  Liberty Street post gives the deviation definition and the 2004-03..2020-06 chart). https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr953.pdf ;
  https://libertystreeteconomics.newyorkfed.org/2021/02/the-law-of-one-price-in-equity-volatility-markets
* Moreira, A. and Muir, T. (2017), "Volatility-Managed Portfolios", NBER w22208 (abstract: +25 % Sharpe). Cederburg,
  O'Doherty, Wang, Yan (2020), JFE, "On the performance of volatility-managed portfolios" (no OOS gain).
  https://www.nber.org/papers/w22208 ; https://www.lehigh.edu/~xuy219/research/COWY.pdf
* Cheng, I.-H. (2019), "The VIX Premium", RFS 32(1), 180-227 (abstract). https://ideas.repec.org/a/oup/rfinst/v32y2019i1p180-227..html
* Simon, D. and Campasano, J., "The VIX Futures Basis: Evidence and Trading Strategies" (EFMA 2013 version; hedge ≈ 1 ES
  per VX; results in Sortino, SECONDARY summaries claim 53 % CAGR 2006-11, not used as a bound).
  https://www.efmaefm.org/0EFMAMEETINGS/EFMA%20ANNUAL%20MEETINGS/2013-Reading/papers/EFMA2013_0164_fullpaper.pdf
* Avellaneda, M. and Papanicolaou, A., "Statistics of VIX futures and their applications to trading volatility ETPs",
  J. Investment Strategies (static short-vol ETP Sharpe < 0.5). https://www.risk.net/node/5460971
* Bondarenko, O. (2019), "Historical Performance of Put-Writing Strategies" via Cboe (PUT Sharpe 0.65 vs 0.49; WPUT DD
  −24.2 %, PUT −32.7 %, 2006-18). https://www.cboe.com/insights/posts/new-research-shows-options-based-strategies-can-generate-higher-gross-premiums-with-less-volatility-over-traditional-asset-classes
* Cboe (2016), PUT 1986-2015: 10.13 %/yr at 10.16 % sd vs SPX 9.85 % at 15.26 %. https://ir.cboe.com/news/news-details/2016/New-Study-On-Weekly-Monthly-SP-500-PutWrite-Indexes-Released-01-27-2016/default.aspx
* Bali, Beckmeyer, Moerke, Weigert (2023), "Option Return Predictability with Machine Learning and Big Data", RFS 36(9)
  (equity options; profits survive costs in the long-short portfolios; Sharpe not read). https://econpapers.repec.org/RePEc:oup:rfinst:v:36:y:2023:i:9:p:3548-3602.
* Driessen, Maenhout, Vilkov (2009), "The Price of Correlation Risk", JF (abstract-level only). https://www.netspar.nl/wp-content/uploads/061_Driessen.pdf
* Vilkov, G. (WP, 2016-2023 0DTE data; unofficial copy only): median returns of most popular 0DTE strategies negative.
  https://studylib.net/doc/27681122/paper-on-0dte-options-strategies (WEAK: unofficial host)
* "Volmageddon" (2021), Financial Analysts Journal: > 90 % one-day loss of short-vol ETPs on 2018-02-05.
  https://rpc.cfainstitute.org/research/financial-analysts-journal/2021/volmageddon-failure-short-volatility-products
* Volatility-timing working paper (2024, PHBS host; title/authors not verified from the host page): timing raises the
  VIX-futures Sharpe 0.61 → 0.78 (0.51 → 0.62 with margin), 1990-2023, robust to transaction costs. SECONDARY until read.
  https://english.phbs.pku.edu.cn/uploadfile/2024/0530/20240530092144610.pdf
