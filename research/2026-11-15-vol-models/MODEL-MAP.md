# MODEL-MAP — what we can build from the store, what each model should be used for, and which killed-card clause binds it

VOL-RESEARCH-001, 2026-11-15. Companion to `CATALOG.md`. The store shorthand (`B1`, `ES1`, `ID`, `OE`, `OD`, `OQ`, `FD`,
`RD`) and the clause keys (K-F1-1 … K-F3-14) are defined at the top of CATALOG.md.

Status values:
- **registered** — an entry in `features/registry.yaml` at f37e6dd.
- **F1/F3 script** — the code exists under `docs/knowledge/F*/scripts`, but it is a falsification script, not a feature.
- **not implemented** — no code yet.

Cost is a rough estimate of new lines of Python (feature function + tests), assuming numpy/pandas only, unless noted.

Roles:
- **feature** — an XGBoost input.
- **target** — what the model is trained to predict.
- **benchmark** — what the model must beat.
- **plumbing** — needed to build another row.
- **—** — no role in the first study.

## 1. Map

| # | model / measure | store inputs | status | cost (lines) | role in the vol agent | clause it must respect |
|---|---|---|---|---|---|---|
| a1 | RV (RTH 1-min, 30-min window) | `B1` SPX close | **registered** `rv_rth_30m` | 0 | feature (opening-window regressor) | K-F1-1 |
| a1′ | RV 10:00→10:00 chain, 1/5/22-day | `B1` (+ the overnight gap) | F1 script (`chain_1010`); registration spec submitted (F1-000002) | ≈ 250 of the 430 | feature + target building block | K-F1-2 |
| a2 | bipower variation, jump share | `B1` | not implemented | 40 | feature `jump_share_22d` | K-F1-1 |
| a3 | threshold RV | `B1` | not implemented | 50 | — (a2 is enough for v1) | — |
| a4 | Lee–Mykland / ASJ jump tests | `B1` | not implemented | 60 each | — (reserve: jump-count feature) | K-F3-10/11 if release-keyed |
| a5 | realised semivariance | `B1` | not implemented | 30 | feature `rs_neg_share_5d` | encompass vs SKEW (K-F3-7) |
| a6 | realised kernel / TSRV | `B1`, `ES1` | not implemented | 50 | — (robustness only) | — |
| a7 | Parkinson / GK / RS / YZ | `B1` daily OHLC; `ID` VIX OHLC; `FD` VX OHLC | not implemented | 30 | — (dominated by RV); the YZ vol-of-VX is the only realised vol-of-vol | K-F3-14 |
| a8 | overnight / intraday split | `B1` + `ES1` (2010-06+) | inside the F1 chain (one gap return) | 60 | feature `overnight_share_22d` | F3-000008 / K-F3-6r(c) for night books |
| a9 | realised quarticity | `B1` | not implemented | 10 | feature `rq_ratio` (√RQ/RV) | — |
| b1 | HAR-RV (level) | a1′ | F1 script (`har3_*`) | 0 | benchmark (secondary) | K-F1-1, K-F3-4 |
| b2 | log-HAR4 (opening window) | a1′ + `rv_rth_30m` | F1 script; spec `har4_log_fc_1d` submitted | ≈ 180 of the 430 | **feature #2 and primary benchmark** | K-F1-1/2/3r |
| b3 | HAR-J / HAR-CJ | a1′ + a2 | not implemented | 80 | benchmark variant (MCS member) | as b2 |
| b4 | SHAR | a1′ + a5 | not implemented | 40 | benchmark variant | as b2 |
| b5 | HARQ | a1′ + a9 | not implemented | 30 | benchmark variant; XGBoost gets `rq_ratio` | as b2 |
| b6 | HAR-IV | b2 + e3 or `ID` VIX | not implemented (F1-000003 Stage-1 regression is a script) | 40 | **benchmark the XGBoost must beat** (the linear model with the same implied inputs) | K-F3-4 |
| b7 | ridge / LASSO HAR | a1′ + features | not implemented | 60 | benchmark (linear ML) | as b2 |
| c1–c5 | ARCH, GARCH, EGARCH, GJR, APARCH | `B1` daily closes | not implemented | 60–100 with `arch` (new dependency) or 150 in numpy | GJR as a benchmark (R-Papers-044); the others are — | K-F1-1 (GARCH-M ES timing = DUPLICATE) |
| c6 | FIGARCH / HYGARCH | `B1` | not implemented | 150 | — (downgraded by R-Papers-045) | — |
| c7 | GARCH-M | `B1` | not implemented | 80 | — (ES timing = F1-000001) | K-F1-1 |
| c8 | GARCH-MIDAS | `B1` + monthly RV (macro data not in the store) | not implemented | 200 | — | data: no monthly macro series |
| c9 | Realized GARCH | `B1` returns + a1 | not implemented | 150 | benchmark (MCS member) | — |
| c10 | HEAVY | `B1` returns + a1 | not implemented | 120 | benchmark (MCS member) | — |
| c11 | MS-GARCH | `B1` | not implemented | 250 | — | F3-000003 (c) |
| c12 | DCC | `ES1` + `FD` VX | not implemented | 150 | — (F3 hedge-ratio route is closed: F1-000002) | F3-000002 |
| d1 | Taylor SV | `B1` | not implemented | 150 | — | — |
| d2 | Heston calibration | `OE` SPX/SPXW + parity rate | not implemented | 250 | — (v2: v0/θ as features) | K-F1-3r, K-F3-5 |
| d3 | Bates | `OE` | not implemented | 300 | — (the short-dated jump tail is F3-OPT-O′, BLOCKED-BY-DATA) | K-F3-13 |
| d4 | SABR | `OE` per expiry | not implemented | 80 | — | K-F3-7 |
| d5 | 3/2 | `OE` SPX + VIX chains | not implemented | 300 | — | K-F3-12 |
| d6 | rough vol: H estimate + RFSV forecast | `B1` daily RV | not implemented | 60 | benchmark (MCS member, optional) | K-F1-1 |
| d6′ | rBergomi / rough Heston calibration | `OE` | not implemented | 400 + Monte Carlo | — | K-F1-3r |
| e1 | BS IV surface | `OE` vendor `iv`/`iv_bid`/`iv_ask`; `OD`/`OQ` by inversion | vendor field (in the store) | 0 (vendor) / 80 (inversion) | plumbing | K-F3-5; R-Micro-003 asynchrony |
| e2 | SVI / SSVI | `OE` | not implemented | 150 | reserve feature (ATM skew) | K-F3-7 |
| e3 | model-free IV at horizon h (Cboe formula) | `OE` SPX/SPXW OTM bid/ask; parity rate; recon to `ID` VIX | F3 script (`wing_lib.py`, `vrp_options_lib.py`: strip code) | 200 | **feature #3 and target denominator** | K-F3-6r (as a book), K-F3-5 (the right premium object) |
| e4 | VRP (IV² − E[RV]) ex ante | e3 + b2 | F1-000003 gap script (σ_ATM-based) | 40 on top of e3 + b2 | **feature #1**; the ex-post log ratio is **target T1/T3** | K-F3-5, K-F1-3r |
| e5 | term structure VIX9D/VIX3M, VIX/VIX3M | `ID` | **registered** `vix_term_state`; `vx_term_slope` (VX) | 0 / 20 | feature #4 | K-F3-4 (not short into the K8 spikes — table first) |
| e6 | VVIX | `ID` (2006+) / `OE` VIX chains | not implemented | 20 | reserve only | **K-F3-14** |
| e7 | SKEW index / BKM / KNS skew | `ID` SKEW; `OE` (`wing_lib.py` KNS) | F3 script (KNS) | 20 (SKEW) / 150 (BKM at h) | feature #9 (SKEW close) | K-F3-7 |
| e8 | implied forward / r − q from parity | `OE`, `OQ` | inside e3 | (in e3) | plumbing only | sweep-4 M9 DUPLICATE as a state |
| f1 | XGBoost / LightGBM | registered features | engine = VOL-ML-001 (sibling) | (sibling) | the learner | K-F1-1, K-F1-3r, K-F3-14; f4 contract |
| f2 | random forest | as f1 | — | 20 (sklearn) | optional second learner (counts in n_configs_fitted) | as f1 |
| f4–f5 | LSTM / GRU / transformer | as f1 | — | 300+ | — (not deterministic by default; too little data) | f4 contract §4 |
| g1–g2 | Markov switching / HMM | `B1`, `ID` | not implemented | 120 | — (trees subsume it; filtered probabilities only) | F3-000003 (c); B3 (no smoothed probabilities) |
| g3 | threshold / STAR | any | — | — | covered by trees | F3-000001 |
| h1–h6 | MZ, QLIKE, DM, MCS, encompassing, SPA | forecasts + RV | QLIKE / DM / MZ in the F1 script | 150 for MCS | evaluation protocol | K-F3-14 (OOS R² beside λ) |
| h7 | option-payoff economic test | `OE` quotes + SPX settlement | F3 strip scripts | (book code is VOL-ML-001 / engine) | the economic loss | K-F1-3r (gross at 0x positive first) |

## 2. Recommendation for the first ≤ 16-configuration XGBoost study

### 2.0 The payoff comes first (precondition K0, run before any model)

The F1-000001 and F1-000003r reopen clauses decide the design. The forecast "cannot sign a book whose gross is negative",
so the payoff must have a **positive gross at 0x on real quotes before any forecast is attached**.

**The candidate payoff (P1):** a short model-free variance strip on the **SPXW weekly** chain. Cboe e3 weights over the
quoted OTM strikes, sold at the 16:00 **bid**, held to the PM cash settlement, delta-hedged at closes. From `OE`,
2011–2023.

These are the only owned-EOD option objects with a recorded positive premium at t ≥ 2. Both are in the failure library:

| object | recorded premium | source |
|---|---|---|
| the skew-inclusive variance-swap object | VIX² − RV t 4.00 ex-2020-03; 2.13 on 2022–25 | F3-000005 |
| the short-dated deep-OTM put tail | 0.95–0.98 one-day puts +47 % of bid, t 3.6, m0 4.3 (a second look) | F3-000013 |

The AFT mechanism ties the two together: weekly options price the jump tail at about 10× its physical counterpart
(R-Papers-027). Sweep-4's F3-OPT-K finding also points the same way: near-the-money weekly legs are flat and the wing is
rich (G2 net t −2.35 when the wing was *bought*). An e3-weighted strip *sells* the wing.

Why P1 is not a dead scope:
- It is not the SPX-root monthly 1/K band (K-F3-6r).
- It is not ATM (K-F3-5).
- It is not near-the-money last-day (K-F3-13).
- It is not release-keyed (K-F3-10/11).

**K0, the binding gate (pre-registered before any number is seen):**
- The unconditional P1 gross at 0x passes NW t ≥ 2 on its OWN sold strikes, at bids, dollar-weighted, on 2011–2023 AND on
  the structural post-2016 sample (Mon/Wed/Fri listing, R-Regime-003).
- 2020 and 2022 are reported separately.
- K0 is computed by a panel with its rules committed first; it is not part of this note.

**If K0 fails**, no XGBoost study on an option payoff exists on owned data. The forecast-only study (T2) can still run as
an *unscored* INFRA/feature-quality exercise, but it maps to nothing (K-F1-1).

**Expected obstacles, stated up front:**
- **Tail.** P1 is short the jump tail. D9 / DD10 is where F3-000005/6/13 died. K-F3-6r(b) requires "a tail hedge that pays
  on rebound days (not a put strip)", and no PRIMARY source for one was found by sweep 4 or by this sweep.
- **Missing engine pieces.** The engine lacks SPXW PM settlement, `OE` quote fills and SPXW ADV (sweep-4 "What the engine
  lacks"), so a *scored* trial needs that INFRA work first.

### 2.1 Targets (≤ 3, ranked)

| rank | target | definition (all ex post, aligned to the strip's life) | why | evaluation |
|---|---|---|---|---|
| **T1** | weekly variance-premium realisation | y = ln RV_{(t, E_k]} − ln IV²_{MF}(t, E_k). Here E_k is the next SPXW Friday (or next listed weekly) PM expiry. RV is the 1-minute SPX RTH RV plus the overnight gaps (the hedge's own RV). IV² is from e3 on the same expiry at the 16:00 bid/ask mid. | It is the log P1 payoff per unit vega notional, so the forecast directly gates or sizes the book that passed K0. | QLIKE-style loss on RV vs IV²·exp(ŷ). Gate book: size ∈ {0, 1} (short or flat, never long: K-F1-3r). |
| **T2** | 5-session RV | y = ln RV_{(t, t+5]} (10:00 chain, F1 convention) | A pure forecast-quality target with a validated benchmark (log-HAR4, QLIKE 0.2557 at h = 1). It isolates "forecasts well" from "trades well" (docs/04 F1 charter). | QLIKE DM vs log-HAR4 and HAR-IV; MZ; OOS R²; MCS. |
| **T3** | 1-session variance premium | y = ln RV_{(t, t+1]} − ln IV²_{MF}(t, next-session SPXW expiry) | The F3-OPT-O′ object (one-day tail). | **Report only.** The 2010–2023 data already produced the F3-000013 second look, so a clean test needs the 2024–25 SPXW leg (BLOCKED-BY-DATA). It may not be a selection criterion. |

**PIT correction (added with `catalog.yaml`, docs/09 re-dispatch).** No daily table is visible at the 16:00 ET close
of its own trade date: `ID` rows are available at 16:30 New York, `OE` rows at the next UTC day 00:00:01 (store.md
"Delay assumptions"), `FD` the next morning. So at a 16:00 decision on day t, the IV² *feature* (#1, #3) and every `ID`
feature (#4, #9) come from day t−1. In T1/T3, IV² on the day-t chain is part of the *label* (the payoff the book
earns), not a feature, and the P1 fill at day-t 16:00 quotes is an engine fill rule (INFRA), which must be stated in
the engine contract before K0 is run. Every feature row in `catalog.yaml` carries its `available_at_rule`.

### 2.2 Features (≤ 12, ranked by prior evidence × cost)

All must be registered A12 features before the study. The f4 contract §1 requires `FEATURES` to be registry ids. Each is
read through `Store.as_of` and available at T by its rule. Horizon-dependent features use the target's horizon h (to E_k).

| rank | feature id (proposed) | definition | inputs | status / cost | evidence | clause |
|---|---|---|---|---|---|---|
| 1 | `vrp_gap_h` | ln IV²_MF(t, h) − ln(h · har4 daily forecast) | e3 + b2 | not impl. / 40 (after 2, 3) | BTZ (R-Papers-018), Bekaert–Hoerova (R-Papers-054); store: F1-000003 g on σ_ATM had no dollar power (b 0.013, t 0.66), so this uses the skew-inclusive IV that K-F3-5 names | K-F3-5, K-F1-3r |
| 2 | `har4_log_fc_1d` | the F1 log-HAR4 forecast | `B1` | spec submitted / ≈ 430 incl. `rv_1010_*` | R-Papers-033; store QLIKE 0.2557, 14/14 years vs rw | K-F1-2 |
| 3 | `mfiv_h` | ln IV²_MF(t, h), the Cboe formula on `OE` | `OE` | F3 script / 200 | R-Events-002, R-Papers-048, R-Papers-041 | K-F3-6r (measurement, not a book) |
| 4 | `vix_term_state` | VIX9D / VIX3M | `ID` | **registered** / 0 | R-Papers-009 (prior) | K-F3-4: the S1-c table (state on the K8 spike dates) runs first. Real values only from 2013-11-15: a missing value is NaN, never back-filled. |
| 5 | `rv_ratio_d_m` | ln RV_d − ln RV^{(22)} (spike / decay position) | a1′ | 20 (after 2) | Corsi cascade (R-Papers-033); answers F1-000001 F-e (under-reaction) by letting trees react | K-F1-1 bound |
| 6 | `rs_neg_share_5d` | Σ_5 RS⁻ / Σ_5 RV | `B1` | 30 | R-Papers-039 | encompass vs #9 |
| 7 | `jump_share_22d` | Σ_22 max(RV − BV, 0) / Σ_22 RV | `B1` | 40 | R-Papers-034, R-Papers-035 | — |
| 8 | `rq_ratio` | √RQ_t / RV_t | `B1` | 10 | R-Papers-040 | — |
| 9 | `skew_index` | SKEW close | `ID` | 20 | R-Papers-020 (prior); K-F3-7 K1 (KNS skew measurable, t −4.4) | K-F3-7 (a feature, not a trade) |
| 10 | `overnight_share_22d` | Σ_22 (overnight gap²) / Σ_22 RV^{chain} | `B1` + `ES1` | 60 | R-Papers-021, R-Papers-023 (prior) | F3-000008 (not a night book) |
| 11 | `rv_rth_30m` | opening 30-minute RV | `B1` | **registered** / 0 | F1-000001 F-b (b4 t 5.00) | — |
| 12 | `days_to_next_fomc` | (also: a CPI-in-window flag, 20 lines) | `macro_events` | **registered** / 0 | R-Papers-024 (prior: release expiries priced higher) | K-F3-10/11: priced and taken back, so it is a conditioning input only, never a release-keyed book |

Reserve features, not in the twelve: VVIX (K-F3-14: an OOS R² gain is required); SSVI skew / curvature (e2; overlaps #9);
the 5-day SPX return (leverage; overlaps #6); ln VIX² from `ID` (a fallback for #3 where a chain is missing); the HMM
filtered state (g2).

Registration cost:
- About **1,150 new lines** for #1–3 and #5–8, #10.
- About **240 of those** are already specified in F1-000002 and F3 scripts.
- #4, #11 and #12 cost 0.

That makes INFRA-A feature work the critical path, not the model. Each new feature must pass A12 parity at the judge's
sample count, and F1-000002 flagged the wall-clock risk of about 0.65 s per Store fetch.

### 2.3 The ≤ 16-configuration grid (proposal; the panel and VOL-ML-001 decide)

**16 = 2 feature sets × 2 depths × 2 learning-rate/rounds pairs × 2 seeds.**

| dimension | values |
|---|---|
| feature set | F_core = {#1, #2, #3, #4, #5, #11}; F_full = all 12 |
| `max_depth` | 2, 3 |
| (η, rounds) | (0.05, 300), (0.02, 800) |
| seeds | {11, 12} |

Fixed settings: `subsample` 0.8, `colsample` 0.8, `min_child_weight` large (≥ 50 rows), monotone constraint +1 on #2 and
#3 for T2, `nthread` 1, objective QLIKE-consistent (custom gradient, or gamma deviance on RV levels).

Notes on the grid:
- Per the f4 contract §3, the seed variants are GRID entries: `n_configs_fitted = len(GRID) = 16`.
- N (D3/D6/D7) counts max(1, n_configs, n_configs_fitted) = 16 for this prereg, plus every earlier prereg (N is global,
  docs/07 §5.2).
- The F4 budget is 15 scored trials (docs/08 §4).
- One target per prereg. T2 should be a separate *unscored* forecast-quality run, so it does not spend N on a book.

### 2.4 MinBTL arithmetic (sweep-4 method)

Computed by `scripts/minbtl_vol.py` → `scripts/minbtl_vol_out.txt`. This is the exact Bailey et al. E[max_N]
(R-Papers-014) and identical to `research/2026-11-15-sweep-4/scripts/minbtl.py`.

| N configurations | E[max_N] | MinBTL (years) at SR 0.5 / 0.8 / 1.0 | SR needed on T = 14.0 y | SR needed on T = 5.5 y |
|---|---|---|---|---|
| 4 | 1.052 | 4.43 / 1.73 / 1.11 | 0.281 | 0.449 |
| 8 | 1.459 | 8.51 / 3.33 / 2.13 | 0.390 | 0.622 |
| 12 | 1.665 | 11.09 / 4.33 / 2.77 | 0.445 | 0.710 |
| **16** | **1.801** | **12.97 / 5.07 / 3.24** | **0.481** | **0.768** |

N_max is the largest N whose best zero-skill configuration stays below SR·√T:

| T | SR 0.5 | SR 0.6 | SR 0.8 | SR 1.0 |
|---|---|---|---|---|
| 14.0 years (`OE` 2010–2023) | 18 | 46 | 411 | 6,187 |
| 5.5 years (2020–2025 window) | 4 | 7 | 18 | 59 |

Reading:
- On the 14-year EOD window, a 16-configuration study is admissible for a claimed annual SR ≥ 0.48. MinBTL at SR 0.5 is
  12.97 years, inside the 14 available.
- On the SPXW-weekly window that P1 actually uses (13.0 years, 2011–2023; sweep-4 N_max = 16 at SR 0.5), it is exactly
  at the edge.
- On 5.5 years it would need SR ≥ 0.77, or N ≤ 4 at SR 0.5. So **no 16-configuration study may be run on the 2020–25
  window alone.**
- These are per-study numbers. The judge's D7 uses the project-global N, which only grows.

## 3. Ranked list (summary)

**Targets:** T1 weekly variance-premium realisation (scored candidate, only after K0); T2 5-session ln RV (unscored
forecast quality); T3 1-session premium (report only; BLOCKED-BY-DATA for a clean test).

**Features:**
1. `vrp_gap_h`
2. `har4_log_fc_1d`
3. `mfiv_h`
4. `vix_term_state`
5. `rv_ratio_d_m`
6. `rs_neg_share_5d`
7. `jump_share_22d`
8. `rq_ratio`
9. `skew_index`
10. `overnight_share_22d`
11. `rv_rth_30m`
12. `days_to_next_fomc`

**Benchmarks:** log-HAR4 (primary), HAR-IV (b6, same implied inputs, linear), ridge-HAR, GJR-GARCH, HEAVY. Report the
MCS on QLIKE.
