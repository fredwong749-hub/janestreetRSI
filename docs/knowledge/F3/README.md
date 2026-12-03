# F3 family knowledge (Carry: VIX term structure / variance-risk-premium harvesting, with a mandatory tail-hedge branch)

Family F3 per docs/04 §5 item 3: harvesting the VIX-futures roll-down / variance risk premium with VX futures (ES
futures as the only other tradable instrument; SPX options are not in the set, docs/05 decision 2). Rubric D9 is the
gate carry strategies fail, so every F3 card must carry an explicit tail-hedge variant as a separate config. Family
budget 30 scored trials (docs/08 §4); each hypothesis defaults to 3. This directory is the family's Knowledge Forest
slice (docs/07 §7.3): hypothesis cards, debate records, falsification scripts and the failure library. Nothing here is
a score; scores come only from the frozen evaluator. All PnL mentioned anywhere in this directory is UNVALIDATED until
Rubrics A/B/C show full marks on the frozen judge, and the falsification numbers are Store.as_of stand-ins, not engine
runs.

## Layout

| path | content |
|---|---|
| `hypothesis_<id>.md` | the hypothesis card (docs/07 §3.2, 8 fields) plus the implementation plan handed to the Implementer |
| `debate_<date>_<id>.md` | the debate record: R1 Proposer, R2 Critic, R3 Lead falsification + verdict, sources with grades |
| `scripts/` | falsification scripts (read ONLY via `Store.as_of`; never a backtest; never under `src/`) and their output files; `f3_lib.py` is the shared data plumbing |
| `killed/<id>.md` | failure-library entry, one file per killed hypothesis (format below, identical to F1's) |

## Failure-library entry format (`killed/<id>.md`)

Every killed hypothesis gets exactly one file. Proposers must search this directory, `docs/knowledge/F1/killed/` and
the ledger families before any new card; a card that cannot name the nearest dead hypothesis and say how it differs
may not be submitted (docs/07 §3.2 `prior_art`, §3.3 rule 2).

```
id: F3-00000N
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

## Data facts every F3 card must respect (verified 2026-11-11 through Store.as_of)

- Cboe per-contract VX daily rows (`VX.F.<expiry>`): trade dates 2013-01-02 … 2025-06-27, 159 contracts; the
  `settle` column is null before 2013-05-20 (close only), so settle-based tests start 2013-05-20. Availability is
  ASSUMED next calendar day 08:00 America/Chicago, so in the engine a decision on settle D fills at the open of D+2.
- Databento `VX.c.0 … VX.c.7` daily (2018-11-06 on, available 16:01 CT same day) and `VIX` daily (1990 on).
- No SPX options, no intraday VX/VIX.
- **Multi-table books (INFRA-B-000006, `docs/infra/engine.md` "Multi-table books", ENGINE_VERSION 1.1.0):** one config
  may hold `ES.c.0` from `bars_1m` (60 s) with `{name: VX.F.<expiry>, table: futures_daily, bar_seconds: 86400}` entries
  in one book; a Cboe row of trade date D is processed at its `available_ts` (D+1 08:00 CT), a decision taken then is
  eligible from the row of D+2 and fills at its `open` (the panel's "D+2 open" convention exactly), the row settles on
  itself at `settle`, the expiry row is replaced by the final settlement at the SOQ; `pnl_daily` of a mixed book is summed
  by New York date; B4 identities hold per instrument. The VX leg has a B6 twin and a B11 mixed scenario
  (`mixed_es_vx_daily`); the judge-side mixed B6 fixture is an open item. No F3 consumer config has been executed.
- **VIX-family indices (INFRA-A-000007, `index_daily`, verified 2026-11-12 through Store.as_of):** `VIX3M` 2009-09-18
  on (3,969 rows, no nulls), `VVIX` 2006-03-06 on (close-only, stored flat), `SKEW` 1990-01-02 on (close-only, flat),
  `VIX9D` 2011-01-04 on but flat placeholder rows until 2013-11-15, `VIX6M` 2008-01-02 on but flat until 2013-11-26,
  `VIX1D` 2022-05-13 on (flat until 2023-03-31). Use `close` only. Availability ASSUMED = trade date 16:30
  America/New_York, as VIX. **Licensing (DATA.md): Cboe terms allow personal non-commercial / internal research use
  only; no redistribution, no derivative product** — these series are research inputs, never a product's.
- **`macro_surprises` (INFRA-A-000007):** `MPS.FOMC` (FRBSF Bauer–Swanson, update-2023 sheet, 361 rows 1988-02-04..
  2023-12-13) and `MPS.FOMC@original` (second source, ..2019-12-11); `mps`, `mps_orth`, the 30-minute futures window
  changes and the six predictors; availability ASSUMED = max(announcement day 15:00 ET, announcement + 30 min); the
  file vintage is recorded (`vintage`) because `mps` is re-estimated on each vintage. Ends 2023-12: not usable as a
  daily state through 2025.
- **`positioning_weekly` (INFRA-A-000007):** `CFTC.VX` (1170E1, 953 rows 2006-08-29..2025-06-24), `CFTC.ES`
  (13874A), `CFTC.ES_CONS`; all 87 TFF columns, lower-cased. `event_time` = the Tuesday as-of date; `available_ts` =
  the Friday 15:30 ET release (next business day after a federal holiday; the 2013 and 2018-19 shutdown backlogs are
  released at the end of the catch-up, max delay 81.8 days). A decision at the Cboe D+1 08:00 CT time sees a report
  with median staleness 8 days, max 87 (debate 4 T7). Dealer net/OI in VX: mean +0.08; leveraged funds −0.16.
- Debate scripts read the main checkout's canonical store (`f3_lib.STORE_ROOT`) because a worktree's `data/canonical`
  is empty; the SPX and ES 1-minute tables each cost 1.5–2.5 GB of RSS (debate 4: 4.8 GB peak with both; load SPX
  first and release it).

## Index

| id | status | title | record |
|---|---|---|---|
| F3-000001 | KILLED (debate R3, 0 trials; D9-tail + cost-dominated + the slope filter subtracts from the unconditional short) | Weekly short of the nearest VX contract when the daily roll (settle − VIX)/days > θ, vol-targeted; tail hedge = 1:1 VX calendar | `hypothesis_F3-000001.md`, `debate_2026-11-11_F3-000001.md`, `killed/F3-000001.md` |
| F3-000002 | F3 CLOSED (debate 2, 0 trials; no VX/ES book clears D2 and D9 together; the premium is mostly equity beta on 2013–2025) | Closure card: counterexample test V1–V8 (naked, backwardation overlay, ES β-hedges, VIX switches) all fail | `hypothesis_F3-000002.md`, `debate_2026-11-11_F3-000002.md`, `killed/F3-000002.md` |
| F3-000003 | KILLED (debate 3, 0 trials; forecast-fails: to-expiry coefficient 0.55 at t 1.7, alpha over V1 t 0.9–1.0; D10-concentration: 2020 = 76 % of G0's net; G2 fails D9 by 0.4 pp and 3.35× ES97.5) | VIX premium state (Cheng 2019): VX settle − E[VIX_T] from an expanding ln-VIX projection, two-sided hysteresis book (G0), ES β̂ leg (G1), one-sided cut rule (G2); the first F3 state flat or long before every spike at D+2, still dead on the lines | `hypothesis_F3-000003.md`, `debate_2026-11-11_F3-000003.md`, `killed/F3-000003.md`, `scripts/f3_000003_premium*` |
| F3-000004 | KILLED at Stage 1 (debate 4, 0 trials, no book run; forecast-fails: encompassing λ vs the univariate projection t 1.7, vs the HAR-augmented projection t 1.2, 5-day line t −1.2; the to-expiry line passes at b 0.6, t 5.3) | Non-univariate VIX-at-expiry forecast (rolling direct projection on ln VIX, ln(VIX3M/VIX), realised-vol ratios) as the premium's forecast; z-band two-sided book pre-registered for Stage 2, never computed | `hypothesis_F3-000004.md`, `debate_2026-11-12_F3-000004.md`, `killed/F3-000004.md`, `scripts/f3_000004_forecast*` |
| F3-000005 | KILLED (debate 5 = F3-PANEL-004 A, 0 trials; no-mechanism: the ATM straddle premium σ_ATM² − RV is −0.0034, t −0.39; co-failures cost (SR 1x −0.067), beta, D7, D10, random-design control; K5 and every K8 window pass) | Front-month SPX-root VRP held to the SET: short 25-delta strangle + long 10-delta put (one vol), ES delta hedge; G1 ATM straddle (BLOCKED, K0-b), G2 premium gate | `hypothesis_F3-000005.md`, `debate_2026-11-12_F3-000005.md`, `killed/F3-000005.md`, `scripts/f3_000005_vrp*`, `scripts/vrp_options_lib.py` |
| F3-000006 | KILLED (human ruling 2026-11-13 converting the debate-6 table verdict BLOCKED (data: K0-b tail strip incomplete in 26 % of cycles, K0-c 20 % / 35 % carried marks), as at seq 111; 0 trials); no-mechanism: band premium σ²_band − RV t 1.35 on 2022–25 (ex-2020-03 3.39), ≈ 41 % of the premium beyond 0.80 F; G0 SR 1× −0.240, 0/200 random bands > 0) | Model-free variance strip on the wing: short equal-1/K strip over [0.80 F, 1.10 F], long tail strip below, next-row-open fills, ES hedge, held to the SET | `hypothesis_F3-000006.md`, `debate_2026-11-12_F3-000006.md`, `killed/F3-000006.md`, `scripts/f3_000006_strip*`, `scripts/wing_lib.py` |
| F3-000007 | KILLED (debate 7 = F3-PANEL-005 B, 0 trials; cost-dominated: the hedged static risk reversal grosses ≈ 0, SR 1× −0.15 / −0.22 / −0.29; K1 PASSES: KNS xs −0.63, t −4.4 on 2022–25) | Static skew premium (KNS §4.4): short 25Δ put, long 25Δ call at own-IV deltas, 5Δ / 10Δ / no cap, ES hedge, held to the SET | `hypothesis_F3-000007.md`, `debate_2026-11-12_F3-000007.md`, `killed/F3-000007.md`, `scripts/f3_000007_skew*`, `scripts/f3_panel5_fillcheck*` |
| F3-000006r | KILLED (debate 8 = F3-PANEL-006 A, 2026-11-13, 0 trials; re-open on cbbo quotes + engine quote fills; no-mechanism (K1, mark-free): premium on the strikes actually sold at the 09:31 NBBO mid − RV t 1.78 (chain) / 0.88 (close-to-close) on 2022–25; engine G0 SR 0×/1×/2×/3× −0.027 / −0.125 / −0.223 / −0.320, cycle SR 1× −0.361, alpha t −0.52 / −0.74, DD10 12.5 %, 0 proxy fills; K0-c still STOPs (23.9 % / 43.8 % carried); tail strip fails §9.31 (18 of 35 worst days are rebounds)) | F3-000006's strip with quote qualification (bid > 0), fills at the E_k 09:31 ET NBBO (sell bid / buy ask), engine ES hedge | `hypothesis_F3-000006r.md`, `debate_2026-11-13_F3-000006.md`, `killed/F3-000006.md` (re-kill section), `scripts/f3_000006r_*`, `scripts/quote_lib.py`, `scripts/quote_book.py`, `scripts/book_lines.py` |
| F3-000008 | KILLED (debate 9 = RSI-PANEL-001 A, 2026-11-13, 0 trials; no-mechanism (K1, mark-free on cbbo mids): closed SET-weekend hedged buyer return of the next-monthly OTM puts +0.011, t 0.43 on 2020–25 (−0.035, t −3.52 on 2022–25 only), not worse than the Friday session; m₀ 0.12, SR 1× −1.59) | SET-weekend variance premium (sweep-3 F3-OPT-D): short 1 lot of every [0.85, 0.97] X put at the SET-day 09:31 bid, ES-hedged, bought back at the next session's 09:31 ask; G1 + 0.80 X cap | `hypothesis_F3-000008.md`, `debate_2026-11-13_F3-000008.md`, `killed/F3-000008.md`, `scripts/f3_000008_weekend*`, `scripts/rsi_panel1_lib.py` |
| F3-000009 | KILLED (debate 10 = RSI-PANEL-001 B, 2026-11-13, 0 trials; cost-dominated (K2): SR 1×/2×/3× 0.29 / −0.07 / −0.43, m₀ 1.81; K1 PASSES on prints: seller's hedged return +0.52 of premium, t 4.11 / 2.74, night-only +0.64, t 4.17; dollar-weighted t 1.30) | SET-eve premium to the SOQ (sweep-3 F3-OPT-E): sell the expiring root puts in [0.97, 1.00] F_W at the last session's open print, ES-hedged twice, held to SPX.SET; G1 + calls to 1.03 F | `hypothesis_F3-000009.md`, `debate_2026-11-13_F3-000009.md`, `killed/F3-000009.md`, `scripts/f3_000009_seteve*` |
| F3-000010 | KILLED (debate 11 = RSI-PANEL-002 A, 2026-11-13, 0 trials; no-mechanism (K1): event − control seller return −0.0075 of premium, t −0.47 / −0.31; cost pre-line K2 fails by sign: −2.4 pts vs 2·c₁ 29.6) | Scheduled-release variance premium (sweep-3 F3-OPT-F): sell the front root monthly ATM straddle at the close print before each FOMC / CPI release, buy back at the release-day close, SPX-close hedge | `hypothesis_F3-000010.md`, `debate_2026-11-13_F3-000010.md`, `killed/F3-000010.md`, `scripts/f3_000010_event*` |

Dead on free evidence for F3 (2026-11-11): slope-threshold filters at a weekly cadence; the VX calendar as a tail
hedge; vol-targeting on the front's sigma with weekly resizing; open-to-open execution of a daily rule. Ceiling of the
unconditional fixed-size short (gross 0.54–0.59, DD 31–34 % at 10 % vol) in `scripts/f3_pilot_carry_ceiling_out.md`.

Killed: F3-000001 (slope-filtered carry), F3-000002 (family closure on the current tradable set), F3-000003 (Cheng VIX
premium state, debate 3: 0 trials; rule commits e35bca8 / 3331305 before the script 5ae6014, per the Red Team P3 rule),
F3-000004 (non-univariate VIX-at-expiry forecast, debate 4: 0 trials, killed at Stage 1 before any book; rule commits
0b6041d / d05b8b5 before the script faaccaa).

Also dead on free evidence (2026-11-12, debate 4, Stage 1 only — `scripts/f3_000004_forecast_out.md`): realised-variance
(HAR-type) regressors as inputs to a VIX-level forecast at monthly horizons (rolling loadings 0.04 / 0.00 out of sample);
the implied term structure ln(VIX3M/VIX) as a VIX-at-expiry forecast input for a *daily* VX book (loading +0.62: it
forecasts the expiry level well — to-expiry b 0.6, t 5.3, robust ex-2020 and winsorised — and the 5-day path wrongly, so
the premium is positive into every spike and a D+2 book is short through 2020-02-25..03; 5-day t −1.2 with 2020-03,
−3.7 without); the CFTC.VX dealer / leveraged-funds net position as a predictor of the premium's realisation at the
Friday-release lag (t −1.0 / −0.5 beside P); the uncertainty-scaled z-band's long side (z min −0.49 vs the −0.67 band,
never fires). Univariate vs term-structure forecast of ln VIX at expiry: OOS log-RMSE 0.2367 vs 0.2304, Mincer–Zarnowitz
slope 1.85 vs 0.80 (the univariate projection under-reacts by half).

Also dead on free evidence (2026-11-11, debate 3): the univariate ln-VIX projection as the "statistical forecast" of
the VIX at expiry (coefficient 0.55, t 1.7 instead of Cheng's ≈ 1); a long-VX leg sized by the premium sign (one event);
the one-sided premium gate at any band (D2 0.69 / 0.54 / 0.40 but DD10 15.4 %, in-market ES97.5 3.35×, top-5 31.5 %).
The debate-3 script peaks at 4.2 GB RSS (ES + SPX 1-minute bars); `f3_000003_premium.py` has the generalised simulator
(`simulate2(decide=...)`) that reproduces the debate-2 V-variants exactly.

Reopen conditions (2026-11-11, after debate 3): SPX/VIX options or a variance-swap proxy in the tradable set (docs/05
decision 2); intraday VX with a B6 twin and B11 scenario; or (the multi-table engine now exists, INFRA-B-000006, and D7 is
read at SR* = 0 per `rubric_d_player_interface.md` §9.5) a sourced VX/ES construction that passes the V1–V8 lines in
`debate_2026-11-11_F3-000002.md` AND the `do_not_retry_unless` of `killed/F3-000003.md` — in particular a pre-registered
forecast of the VIX at expiry that reaches HAC t ≥ 2 on the to-expiry and 5-day lines before any book is built. The
reopen target on record is debate 3's G2 (one-sided premium gate).

After debate 4 (2026-11-12) the forecast half of that condition is sharpened by `killed/F3-000004.md`: the to-expiry
line is now met by a term-structure forecast (t 5.3) and the 5-day line is not (t −1.2), because the curve forecasts the
expiry level and not the path; a Stage-1 reopen must pass the encompassing line (HAC t ≥ 2 vs the univariate projection
B1 on 2014–25 and full) AND the 5-day line (t ≤ −2) with a forecast that does not use the term structure, or must show a
sourced reason not to follow the inverted curve in a spike, or must hold a payoff to expiry (options / variance-swap
proxy / intraday VX) instead of a daily D+2 mark. The 4-regressor forecast's coefficient paths, the stress-date
premiums under both forecasts and the CFTC diagnostics are in `scripts/f3_000004_forecast_out.md`.

After debate 5 (2026-11-12, F3-PANEL-004 A, first debate on SPX options, `options_daily` = OPRA SPX.OPT ohlcv-1d, SPX
root only): the payoff held to expiry was the named reopen target and it was tested. The cap works (same-expiry long put
held to the SET: DD10 12 %, every stress window inside its line, the put covers 66 % of the main book's worst days); the
premium at the money does not exist on 2020–25 (σ_ATM² − RV t −0.39), while the skew-inclusive VIX² − RV is positive
(t 4.00 ex-2020-03, 2.13 on 2022–25). Reopen condition now: a card that is short where the premium is (pre-registered
premium line on its own short strikes at NW t ≥ 2 on 2020–25 and 2022–25) without buying the tail back at the same skew,
with engine-rule fills (eligible row's open) inside the 10 % participation cap. Data facts for any options card: the set
has no SPXW (all AM-settled SPX-root monthlies/quarterlies, 86 expiries); rows exist only on days with a trade, so ITM
legs of the SPX root go unprinted (ATM call carried 18–24 % of leg-days a year; 2025 worse on every leg as volume moves to
SPXW) — a straddle book fails K0-b-type mark lines; `available_ts` = next UTC day 00:00:01; no bid/ask (costs-1.1.0 SPXO
is a proxy; the engine's sqrt impact on contract ADV triples it and rejects ≈ 17 % of 4-lot wing fills on the cap).

After debates 6–7 (2026-11-12, F3-PANEL-005, rules d9fbb5f before any number): the two sourced wing constructions the debate-5 reopen condition asked for were tested at the engine's fill rule (next row's `open`) inside the 10 % ADV cap (0 breaches at 1 lot per strip target / 4 lots per RR leg). **Variance strip (F3-000006):** the store measures the variance-swap rate (all printed OTM strikes reproduce VIX², corr 0.998, ratio 1.001; the 0.80–1.10 F tradable band holds 89 % of it), but the band's own premium is t 1.35 on 2022–25 (t 0.47 against the hedge's close-to-close RV): the t-carrying part sits below 0.80 F, where strikes do not print (K0-b/K0-c BLOCK the book) and where any tail hedge must buy; a put strip also fails the §9.31 effect test because 15 of the main book's 35 worst days are rebounds. **Skew (F3-000007):** the KNS skew premium is measurable on the SPX-root ladder (xs −0.63 at t −4.4 on 2022–25, −0.66 at t −7.1 ex-2020-03; SKEW recon 0.95) but lives in the daily-rebalanced swap; the static risk reversal grosses ≈ 0 (KNS Table 7: static/dynamic corr 0.03). The fill rule is not the cause in either book (row-close fills give the same SRs). Data facts: ≈ 20 % of the leg-days of a deep-OTM SPX-root strip carry no row; own-IV 5Δ puts carry none on 24 % of leg-days, 10Δ on 14 %; the engine's sqrt impact doubles the cost of 1-lot legs. Reopen condition now: quote data (cbbo) or a root with printed deep wings (both need a data spend the user has not approved), or a sourced construction whose gross on the store is positive at NW t ≥ 2 before costs; the K1 skew result and the strip capture facts are reusable evidence. `wing_lib.py` has the next-row-open fill simulator, the engine cost line and the KNS moments.

After debate 8 (2026-11-13, F3-PANEL-006, rules 59e9b9f before any number): with Databento cbbo quotes on the 132 cycle days and the engine's quote fills (ENGINE_VERSION 1.3.0), the F3-000006 strip is sellable and markable at entry and exit (0 proxy fills, b12 clean, tail strip complete in every cycle; the sub-0.80 F puts are quoted with a bid: ≈ 10 % of the integral, 76 strikes a cycle), but the premium on the strikes actually sold is not established on 2022–25 (t 1.78 chain, 0.88 against the hedge's close-to-close RV); NBBO mids do not enrich the band (ratio to trade closes 0.996); the engine's sqrt impact is 2.2× the real half spread; the put strip still loses on the rebound days. Intermediate-session marks remain trade closes (K0-c), the remaining data gap for any daily-path line.


After debates 9–10 (2026-11-13, RSI-PANEL-001, run_e17ea14a45fa; rules db37f52 before any number): the two owned-data cards of sweep 3 are both dead. **Weekend (F3-000008):** on cbbo mids the close-to-close weekend decay of next-monthly OTM puts is −7.8 % of mid on 2022–25 (t −5.31, Terstegge's sign and size), but the pre-registered closed-period line fails on 2020–25 (2020–21 weekends were positive for the buyer even ex the 2020-02-21 crash weekend) and one engine round trip costs ≈ 10.4 % of premium (sqrt impact 3.7 % per side alone exceeds the decay). **SET-eve (F3-000009):** on trade prints the expiring root put's last night to the SOQ pays the seller +64 % of its close print (equal weight, t 4.17), but dollar-weighted the edge is t 1.30 and m₀ 1.81 < 3, so the D2 3× leg cannot pass. Consequences: sweep-3 F4-A and the weekly C7 purchase lose their K1 precondition; F4-C is not recommended (no sizing leg lifts m₀ above 3).

After debate 11 (2026-11-13, RSI-PANEL-002, rules a9d8d7a before any number): the third owned-data card of sweep 3 is dead as designed. **Release straddle (F3-000010):** on the front root monthly the FOMC/CPI release day pays the seller nothing over matched non-release days (−0.75 % of premium, t −0.47; the extra IV crush +0.7 pts is smaller than the extra realised move −3.2 pts), so the cost pre-line fails by sign. On the 2022-H2 SPXW chains (`options_eod`) the Londono–Samadi ex-ante gap replicates (+1.16 vol pts, t 5.5) but the realised calendar is negative (−18 pts, t −1.06; two CPI shocks). F3-OPT-G stays IF-SPXW; see `research/2026-11-13-sweep-3/SPXW-PROBE.md`.
After debate 12 (2026-11-15, RSI-PANEL-003, rules bf09d37 before any number): F3-OPT-G, the card F3-000010's reopen clause pointed to, was tested on the 14 years of SPXW chains INFRA-A-000014 put in `options_eod`, and it is dead. **Event-spanning SPXW calendar (F3-000011):** short the first PM expiry on or after an FOMC / CPI release day, long the last one before it, same strike, delta-hedged at SPX closes, quotes and quoted costs throughout. Event − placebo +3.5 bp of SPX (t 0.56) on 2010–2023 and +10.6 (t 2.21) ex-2022, both below twice the quoted round trip (16.5 / 17.6 bp); the event-only book has SR +0.12 before costs, skew −2.6 and a 57 % drawdown at the 10 % vol target, carried by the 2022-09-13 and 2022-11-10 CPI days. The Londono–Samadi ex-ante gap is in the store on 14 years (forward vol of the spanning interval +4.2 vol pts, t 5.4), so on three samples now (monthly, 2022-H2 SPXW, 2010–2023 SPXW) the release premium is priced and the release move takes it back. Data facts for any `options_eod` card: the OptionsDX 16:00 snapshot spread was about twice the 16:15 closing spread in 2022 and equal in 2023; pre-2016 Friday SPXW chains are missing on most weeks (93 of 120 pre-2016 releases have no adjacent pair within 7 days); vendor volume, LAST and open interest are not used. Reopen only with a pre-registered conditioning variable that splits the realised line and a tail construction inside the same expiry (`killed/F3-000011.md`).

After debate 13 (2026-11-15, RSI-PANEL-004, rules 056d576 before any number; numbered 13 on the assumption that RSI-PANEL-003's debate 12 merges first — this branch was cut before it): the first VIX-option card, on the OptionsDX VIX-root chains INFRA-A-000014 added, is dead. **Vol-of-vol (F3-000012):** short 0.80–0.90 F OTM VIX puts held to the VRO lose unhedged (−0.84 % of VIX/month, t −2.09; the VX rolls down and 39 % of the puts finish in the money — the loss regime 2016–17 / 2019 / 2023 shows up as pre-registered), while the VX-delta-hedged put line reproduces HSST's sign after their sample (+0.98 % of VIX/month, t 4.15 on 2017–23; +0.60 %, t 2.92 on 2013–23; not the VX premium leaking through the over-hedge: intercept ex VX move t 3.79) at ≈ 0.4× their size, but the daily VX hedge (costs-1.3.0, ASSUMED) costs twice the quoted option spread and the net is t −0.93 / 0.91. Reopen: a cheaper pre-registered hedge rule as its own card, or sourced VX / VIX-option fees, with the INFRA-A (VIXO class, VRO settlement) and INFRA-B (VIXO costs class) pair first; see `killed/F3-000012.md`.

After debate 14 (2026-11-15, RSI-PANEL-006 Part A, rules 7027838 before any number): sweep-4's rank-1 owned-data card is dead. **Last-day SPXW put premium (F3-000013):** selling the next-session-expiring PM SPXW puts in [0.98, 1.00] × the chain's underlying at the 16:00 bid on every eligible weekday night 2010–2023 (1,125 nights, ≈ 40 → 94 → 185 per year by listing era, coverage 0.991), statically hedged and held to the SPX close, keeps +2.1 % of the premium (dollar-weighted, NW t 0.47) on 2010–2023 and +1.5 % (t 0.31) on 2017–2023; the tradable ES hedge gives the same; m0 0.89 / 0.80 (the ES round trip costs as much as the quoted half spread), DD10 27.8 %. F3-000009's equal-weight +64 % on prints does not survive quoted bids and dollar weighting. The one strong line is a reported one: one-day puts at 0.95–0.98 of spot earn ≈ +47 % of their bid (t 3.6, m0 4.3, 13 of 14 years), i.e. AFT's deep-OTM tail premium is in the store, but it was a second look on the same 14 years, fails DD10 (16.2 %) and the top-5 share, and fades to t 1.27 after 2022-05; it is recorded as successor F3-OPT-O′, whose only clean test is the 2024–25 SPXW leg (BLOCKED-BY-DATA, a human purchase decision). F3-OPT-K is not a duplicate by the pre-committed rule, but as specified it buys the rich wing and sells the flat near-the-money leg (G2 net t −2.35), so it is not recommended. Data facts: the OptionsDX `underlying_close` is the 16:00 close (|S − X| p50 0.6 bp); the option quotes lag ≈ 20 % of the last-five-minute move (hdn 16:15 quotes do not). See `killed/F3-000013.md`. The weekend close-to-close evidence for F3-000008's clause is a separate probe, not a debate: `research/2026-11-15-sweep-4/WEEKEND-PROBE.md`.

After debate 15 (2026-11-15, RSI-PANEL-007, rules 6f6dc2d before any number; numbered 15 by the brief, RSI-PANEL-006 = debate 14 runs in parallel): sweep-4's F3-OPT-L, the first state taken from the VIX-option surface, is dead at Stage 1. **VVIX state (F3-000014):** the next-week same-contract long-VX return on VVIX with ln VIX and the B1 premium as controls has b_VVIX t −0.02 (2013-05..2023-12), −0.17 (2016–23), −0.41 (to 2025-06); the univariate tilt (t −1.3) is the VIX level. A Park-sign gate ("short VX when VVIX is high", raw or VIX-residual) is short on 4/4 (raw) and 3/4 (residual) of the F3-000003 K8 spike dates and on ≈ 60 % of the 2021-09..2022-03 non-spike window — VVIX rises before and with the VIX, so it repeats F3-000004's death from the option surface. Hedging the VX return's equity beta (weekly corr −0.73) flips the VVIX sign (t +1.46 / +1.31): what is there is F3-000002's equity beta. The encompassing λ line passed mechanically on collinear forecasts with negative OOS R²; future Stage-1 R2s should also require an OOS R² gain. No Stage-2 card; Park's residual-return sign is about the options, which is F3-OPT-N's object (IF-VIXO). See `killed/F3-000014.md`.
