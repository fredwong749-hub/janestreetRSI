# Volatility model catalogue (VOL-RESEARCH-001, 2026-11-15, run_e17ea14a45fa)

Researcher output under docs/07 §4. It is a knowledge base, not a trial: no ledger slot, no score, no data read, no purchase.
Every number here is either a published figure (with its R-note) or a figure the project has already recorded in
`docs/knowledge/` (with its file). Nothing here is evidence of PnL (CLAUDE.md rule 6). Retrieval date of every web source:
**2026-11-15**. Rule 5: every market fact used is dated on or before 2025-06-30. The one document that may be a post-cutoff
edition (the Cboe VIX mathematics methodology) is used only for a formula unchanged in substance since 2003 (R-Events-002).

## How to read an entry

Each model has seven fields: **Def** (equation or algorithm), **In** (inputs), **Fc** (what it forecasts or measures:
RV / IV / VRP / jumps / regime), **Est** (how it is estimated, typical horizon), **+/−** (strengths / known failure modes),
**Src** (primary source and grade), **Store** (COMPUTABLE now from which table, or NEEDS which missing data) and **Kill**
(the nearest killed card and the clause that binds).

Source grades follow docs/07 §4.1:
- **PRIMARY (note)**: the abstract or the official document was read this session. The R-note is in this directory.
- **PRIMARY (prior note)**: an earlier sweep's R-note, cited by its id and not duplicated.
- **PRIMARY-bib**: only the bibliographic record was checked (Crossref, retrieved 2026-11-15; DOI given). The definition
  is the standard one. The paper's own results were NOT read and may not enter a card's mechanism field until somebody
  reads it.

### Store shorthand
- `B1` = `bars_1m` SPX (index, RTH only, 2008-01-02 on, ASSUMED +61 s).
- `ES1` = `bars_1m` ES.c.0 (2010-06-07 on, nearly 24 h) and the 65 dated `ES.F.*` contracts.
- `ID` = `index_daily`: VIX from 1990; VVIX from 2006-03 (close only); VIX3M from 2009-09; VIX9D (real values only from
  2013-11-15); VIX6M (real only from 2013-11-26); VIX1D (real only from 2023-03-31); SKEW (close only); SPX.SET.
- `OE` = `options_eod`: OptionsDX 16:00 ET SPX / SPXW / VIX / VIXW chains 2010-01..2023-12, with bid/ask, vendor IV and
  greeks, roots inferred, no open interest. Plus historicaldata.net for 2022-H2.
- `OD` = `options_daily`: OPRA SPX-root trades 2020-01..2025-06, no SPXW, no bid/ask.
- `OQ` = `options_quotes_*`: cbbo quotes on the 132 cycle days.
- `FD` = `futures_daily` VX.
- `RD` = `rates_daily`: 2022-H2 only.

All of it is read through `Store.as_of`.

### Killed-card clauses referred to below (verbatim fragments; full text in `docs/knowledge/F{1,3}/killed/`)
| key | clause (abridged, verbatim words in quotes) |
|---|---|
| **K-F1-1** | F1-000001: "the mapping is no longer delta-one ES exposure scaling (any rebalance frequency, 1/sigma or 1/sigma^2, with or without a forecast), or the tradable set gains an instrument whose payoff is realized variance (options, variance swaps)". Bound on successors: "the forecast under-reacts in spikes by 3-12x (F-e), so no delta-one or short-vol mapping may rely on a one-session reaction; any successor needs a tail input (VIX-type or explicit hedge) and D9 tested on 2022-style grinds." |
| **K-F1-2** | F1-000002: no mapping inside {ES, VX}. The forecast survives as an INFRA-A feature registration (`rv_1010_*`, `har4_log_fc_1d`). Those features are **not yet in `features/registry.yaml`** (checked at f37e6dd). |
| **K-F1-3r** | F1-000003/3r: "Retry only with a different payoff whose gross on 2022-25 is positive at 0x on real quotes BEFORE any forecast mapping is attached (the forecast cannot sign a book whose gross is negative), and with cost lines that include the engine's sqrt impact." Stage 1 stands: the HAR4 forecast adds to the ATM implied level (λ t 2.29 options window; 4.91 on 2012–25 VIX²). |
| **K-F3-4** | F3-000004: a forecast must be pre-registered "WITHOUT the implied term structure as a regressor OR with a sourced mechanism for why the inverted curve should not be followed in a spike"; "does not rely on realised-variance regressors at monthly horizons (loadings 0.04 / 0.00 out of sample)"; and it must use "a payoff held to expiry". |
| **K-F3-5** | F3-000005: "the claimed premium is measured where the book is short … premium line on its OWN short strikes (skew-inclusive, e.g. the VIX^2 / variance-swap object …) … NW t >= 2 on 2020-25 AND 2022-25 before any book". σ_ATM² − RV is t −0.39. VIX² − RV is t 4.00 ex-2020-03 and 2.13 on 2022–25. |
| **K-F3-6r** | F3-000006/6r: the SPX-root monthly equal-1/K strip is dead. Retry only with "(a) a premium line on the book's own sold strikes … on NEW data (… or a longer sample), AND (b) a tail hedge that pays on rebound days (not a put strip), AND (c) quotes on every session of the cycle". |
| **K-F3-7** | F3-000007: the static skew trade is dead. The KNS skew premium is measurable (t −4.4 / −7.1) but "lives in the daily-rebalanced swap". |
| **K-F3-10/11** | F3-000010/11: release premia are priced and then taken back by the release move. Any release-keyed straddle or calendar is dead unless "a conditioning variable that is pre-registered and sourced … splits the realised line at NW t >= 2". |
| **K-F3-12** | F3-000012: VX-hedged short VIX puts have a gross of t 4.15 (2017–23), but the hedge cost kills the net. Retry needs a cheaper pre-registered hedge rule, plus the VIXO INFRA pair first. |
| **K-F3-13** | F3-000013: near-the-money last-day SPXW puts are dead. The reported line (one-day puts at 0.95–0.98 of spot: +47 % of bid, t 3.6, m0 4.3) was a second look on the same data, so it is recorded as successor F3-OPT-O′. Its clean test is 2024–25 (BLOCKED-BY-DATA). |
| **K-F3-14** | F3-000014: VVIX is dead as a VX-return state. "future Stage-1 R2s should also require an OOS R² gain" (the λ line passed mechanically on collinear forecasts). |

---

## (a) Realised-measure family

All realised measures are *measurements* of past variation. They are not forecasts. In the vol agent they feed features
and define targets.

### a1. Realised variance (RV)
- **Def**: RV_t = Σ_{i=1..n} r_{t,i}², where r_{t,i} are intraday log returns on a grid (1, 5 min). Under no noise and no
  jumps, RV → ∫σ² ds (quadratic variation). With jumps, RV → IV + Σ J².
- **In**: intraday prices. **Fc**: measures RV (the target of every forecast below).
- **Est**: none (nonparametric). Daily. The project's chain is 10:00→10:00 including the overnight gap as one return
  (F1-000002).
- **+/−**: + model-free and consistent. − Microstructure noise biases it upward at very high frequency. Our 1-minute
  *index* bars have stale-component (positive autocorrelation) noise instead, which biases it down. Overnight is not
  covered by an RTH-only index series.
- **Src**: Andersen–Bollerslev 1998 / ABDL 2003 (PRIMARY-bib, cited in the F1 records). Noise: Hansen & Lunde 2006,
  JBES 24(2) 127-161, DOI 10.1198/073500106000000071 (PRIMARY-bib).
- **Store**: COMPUTABLE. `B1` (RTH, 2008+). Overnight from `ES1` (2010-06+). Registered: `rv_rth_30m` only. The
  `rv_1010_{1,5,22}d` chain exists as an F1 script (`docs/knowledge/F1/scripts/f1_000001_falsify.py::chain_1010`) and is
  submitted for registration (K-F1-2).
- **Kill**: K-F1-1 (no delta-one mapping); K-F1-2.

### a2. Bipower variation (BV) and the BNS jump test
- **Def**: BV_t = (π/2) Σ_{i≥2} |r_{t,i}||r_{t,i−1}| → ∫σ² ds even with finite-activity jumps. Jump estimate
  J_t = max(RV_t − BV_t, 0). The BNS test standardises (RV − BV)/RV, or a log-ratio, by an integrated-quarticity
  estimate (tripower or quadpower).
- **In**: intraday returns. **Fc**: separates continuous variation from jumps.
- **Est**: nonparametric, daily. Significance usually at α = 0.999 for "significant jump days" (ABD 2007 practice).
- **+/−**: + simple and robust to rare jumps. − Biased by zero returns and staleness at fine grids, so it is common to
  skip one return (staggered BV). Low power for small jumps at 5-minute sampling.
- **Src**: Barndorff-Nielsen & Shephard 2004, 2006: **R-Papers-035** (PRIMARY, abstracts).
- **Store**: COMPUTABLE on `B1`. Not implemented. ≈ 40 lines.
- **Kill**: none directly. As a feature it inherits K-F1-1.

### a3. Truncated / threshold RV (Mancini)
- **Def**: TRV_t = Σ r_{t,i}² · 1{|r_{t,i}| ≤ u_{t,i}}, with u = c·σ̂_{t,i}·Δ^ϖ (ϖ ∈ (0, ½), c ≈ 3–4 and σ̂ a local
  BV-based spot vol). It converges to the continuous part. The complement gives the jumps.
- **In**: intraday returns plus a local vol estimate. **Fc**: continuous variance and jumps.
- **Est**: nonparametric, daily. The tuning constants (c, ϖ) are free parameters, so they must be pre-registered.
- **+/−**: + more efficient than BV and handles infinite-activity jumps better. − Threshold choice matters, and time of
  day matters (U-shape), so σ̂ needs an intraday periodicity adjustment.
- **Src**: Mancini 2009, Scand. J. Stat. 36(2) 270-296, DOI 10.1111/j.1467-9469.2008.00622.x (PRIMARY-bib).
- **Store**: COMPUTABLE on `B1`. Not implemented. ≈ 50 lines.
- **Kill**: as a2.

### a4. Jump tests: Lee–Mykland; Aït-Sahalia–Jacod
- **Def (LM)**: L_{t,i} = r_{t,i} / σ̂_{t,i}, with σ̂ = local BV over K ≈ √(n·252) previous returns. The maximum of |L|
  over the sample is compared with a Gumbel critical value. It gives each jump's TIME and SIZE.
- **Def (ASJ)**: Ŝ(p, k, Δ) = B(p, kΔ) / B(p, Δ), with B(p, Δ) = Σ|r|^p and p > 2. It → 1 under jumps and → k^{p/2−1}
  without (e.g. 2 for p = 4, k = 2).
- **In**: intraday returns. **Fc**: jump arrival and size (LM), jump presence (ASJ).
- **Est**: nonparametric, intraday or daily.
- **+/−**: LM + locates jumps and links them to news. − Needs a periodicity correction and over-rejects with staleness.
  ASJ + model-free. − Low power at 1-minute vs 2-minute frequencies with only ≈ 390 returns a day.
- **Src**: LM **R-Papers-036**. ASJ **R-Papers-037** (PRIMARY, abstracts). Index jumps line up with general market news
  (LM).
- **Store**: COMPUTABLE on `B1`. ASJ uses k = 2 (1 min vs 2 min). Not implemented. ≈ 60 lines each.
- **Kill**: K-F3-10/11 if used to key a release book.

### a5. Realised semivariance (RS⁺ / RS⁻) and signed jumps
- **Def**: RS⁻_t = Σ r_{t,i}² 1{r<0} and RS⁺_t = Σ r_{t,i}² 1{r>0}. Signed jump variation ΔJ² = RS⁺ − RS⁻.
- **In**: intraday returns. **Fc**: the asymmetric part of RV. RS⁻ predicts future RV more than RS⁺.
- **Est**: nonparametric, daily. Used inside SHAR (b4).
- **+/−**: + carries the leverage asymmetry at high frequency. − Overlaps with option skew (SKEW, KNS) and with the past
  return.
- **Src**: Patton & Sheppard 2015: **R-Papers-039** (PRIMARY, abstract).
- **Store**: COMPUTABLE on `B1`. Not implemented. ≈ 30 lines.
- **Kill**: K-F1-1 (no delta-one use). Encompassing vs SKEW and KNS skew is required (K-F3-7 recorded the KNS skew at
  t −4.4).

### a6. Realised kernels (and TSRV / pre-averaging)
- **Def**: RK_t = Σ_{h=−H..H} k(h/(H+1)) γ_h, with γ_h = Σ_i r_i r_{i−|h|} and k a Parzen-type kernel. TSRV is the
  subsampled RV minus a noise-bias correction.
- **In**: tick or high-frequency prices. **Fc**: noise-robust integrated variance.
- **Est**: bandwidth H ∝ n^{3/5} (flat-top) or n^{1/2}. Daily.
- **+/−**: + efficient under noise. − Designed for tick data. On 1-minute index bars the gain over 5-minute RV is a
  robustness check only.
- **Src**: BNHLS 2008: **R-Papers-038** (PRIMARY, abstract). Zhang–Mykland–Aït-Sahalia 2005, JASA 100(472) 1394-1411,
  DOI 10.1198/016214505000000169 (PRIMARY-bib).
- **Store**: COMPUTABLE on `B1` / `ES1` (1-minute only). Not implemented. ≈ 50 lines.
- **Kill**: none. 仅背景 for the first study.

### a7. Range-based estimators (daily OHLC)
- **Def**, with h = ln H/O, l = ln L/O, c = ln C/O, o = ln O/C_{−1}:
  - Parkinson σ²_P = (h − l)² / (4 ln 2).
  - Garman–Klass σ²_GK = ½(h − l)² − (2 ln 2 − 1)c².
  - Rogers–Satchell σ²_RS = h(h − c) + l(l − c), which is drift-free.
  - Yang–Zhang σ²_YZ = σ²_o + k σ²_c + (1 − k) σ²_RS, with k = 0.34/(1.34 + (n+1)/(n−1)). It handles the opening jump
    and drift.
- **In**: daily (or intraday-bar) OHLC. **Fc**: RV (as a proxy).
- **Est**: closed form, rolling n days.
- **+/−**: + much more efficient than close-to-close and needs no intraday data. − Biased down by discrete sampling and
  stale opens. Parkinson and GK assume zero drift and no opening gap. Dominated by RV when 1-minute bars exist.
- **Src**: Parkinson 1980, J. Business 53(1) 61-65, DOI 10.1086/296071. Garman–Klass 1980, J. Business 53(1) 67-78,
  DOI 10.1086/296072. Rogers–Satchell 1991, Ann. Appl. Prob. 1(4) 504-512, DOI 10.1214/aoap/1177005835. Yang–Zhang
  2000, J. Business 73(3) 477-492, DOI 10.1086/209650 (all PRIMARY-bib).
- **Store**: COMPUTABLE. SPX OHLC from `B1` daily aggregation. VIX OHLC in `ID` (VVIX and SKEW are close-only). VX daily
  OHLC in `FD`: a **range-based vol-of-VX** is the only realised vol-of-vol on the store, since there is no intraday VX.
  Not implemented. ≈ 30 lines.
- **Kill**: K-F3-14 for vol-of-vol as a VX state.

### a8. Overnight / intraday decomposition
- **Def**: RV^{24h}_t = r²_{close→open} + RV^{RTH}_t. Or the 10:00 chain of F1 (median overnight share of Y 0.184,
  `f1_000001_falsify_out.md`). With ES: RV^{ETH} from 1-minute ES bars outside RTH.
- **In**: SPX RTH bars plus the ES overnight or the SPX open gap. **Fc**: RV components. The overnight share is a feature.
- **Est**: nonparametric. Weights are estimated (Hansen–Lunde-type scaling) or kept as a raw sum.
- **+/−**: + nights carry the option premium (R-Papers-021 Muravyev–Ni, R-Papers-023 Terstegge). − The ES and SPX bases
  differ, and ES rolls need the absolute-adjusted series.
- **Src**: R-Papers-021, R-Papers-023 (PRIMARY, prior notes) for why nights matter to options. Hansen & Lunde 2006
  (PRIMARY-bib) for the combination.
- **Store**: COMPUTABLE. `B1` plus `ES1` (2010-06+). The F1 chain already does it with one squared gap return.
- **Kill**: K-F3-6r (c) and F3-000008 (closed-weekend lines) when used for a night book. As a feature: none.

### a9. Realised quarticity (RQ) — measurement error of RV
- **Def**: RQ_t = (n/3) Σ r_{t,i}⁴. Then Var(RV − IV) ≈ 2Δ·IQ.
- **In / Fc / Est**: as a1. It feeds HARQ (b5) and the BNS test.
- **Store**: COMPUTABLE on `B1`. ≈ 10 lines. **Src**: R-Papers-040. **Kill**: none.

---

## (b) HAR family (forecasts of RV; the project's validated benchmark)

### b1. HAR-RV (Corsi)
- **Def**: RV_{t+1} = β0 + βd RV_t + βw RV^{(5)}_t + βm RV^{(22)}_t + ε, where RV^{(k)} is the k-day mean. Direct
  h-step versions regress the mean RV over (t, t+h].
- **In**: daily RV. **Fc**: RV at 1–22 days.
- **Est**: OLS (HAC errors). Rolling or expanding windows. h = 1, 5, 22.
- **+/−**: + hard to beat, parsimonious, approximates long memory. − Level OLS gives non-positive forecasts in spikes
  (the project hit this in 2020: F1-000002 chose the log form "post hoc by positivity"). It under-reacts in spikes by
  3–12× (F1-000001 F-e). Lags are a convention (R-Papers-053).
- **Src**: Corsi 2009: **R-Papers-033** (PRIMARY, abstract).
- **Store**: COMPUTABLE. F1 script (`har3_*` in `f1_000001_falsify.py`). Not registered.
- **Kill**: K-F1-1, K-F1-2. K-F3-4: "does not rely on realised-variance regressors at monthly horizons" for a VIX-level
  forecast.

### b2. log-HAR (and HAR4 with the opening window: the project's validated model)
- **Def**: ln Y_{t+1} = x_t′b + ε, with x = [1, ln Y_t, ln Y^{(5)}_t, ln Y^{(22)}_t, ln O_t] and O = opening 30-minute RV.
  The forecast is exp(x′b + s²/2).
- **Store numbers (recorded, not new)**: pooled OOS QLIKE 0.2557 vs rw 0.4024 vs bias-adjusted VIX 0.3260. DM vs
  vix_adj −3.99. MZ slope 0.85. It beats rw in 14/14 years (`f1_000001_falsify_out.md`, rolling 1,000).
- **+/−**: + positive by construction and the best recorded model on the store. − The s²/2 correction and the 1,000-day
  window are load-bearing (F1-000002 S1). Log-MSE ranks differently from QLIKE (use QLIKE: R-Papers-049).
- **Src**: R-Papers-033 plus project validation (`debate_2026-11-11_F1-000001.md`).
- **Store**: COMPUTABLE. F1 script. Registration spec `har4_log_fc_1d` (≈ 430 lines) is submitted and not merged.
- **Kill**: K-F1-1, K-F1-2, K-F1-3r (Stage 1 stands; no straddle mapping survives).

### b3. HAR-J and HAR-CJ
- **Def**:
  - HAR-J adds β_J J_t, with J = max(RV − BV, 0).
  - HAR-CJ replaces the RV lags with continuous lags (C = RV − J_sig, with only significant jumps removed) and jump lags:
    RV_{t+1} = β0 + Σ_k βC_k C^{(k)}_t + Σ_k βJ_k J^{(k)}_t + ε.
- **Fc**: RV. Jumps are less persistent, so βJ is small.
- **Src**: ABD 2007: **R-Papers-034** (PRIMARY, abstract).
- **Store**: COMPUTABLE on `B1`. Not implemented. ≈ 80 lines on top of b2.
- **Kill**: as b2.

### b4. SHAR (semivariance HAR)
- **Def**: RV_{t+1} = β0 + β⁺ RS⁺_t + β⁻ RS⁻_t + βw RV^{(5)} + βm RV^{(22)} + ε. Typically β⁻ ≫ β⁺. The signed-jump
  variant uses ΔJ².
- **Src**: **R-Papers-039**. **Store**: COMPUTABLE. ≈ 40 lines. **Kill**: as b2. Encompass vs SKEW (K-F3-7).

### b5. HARQ
- **Def**: RV_{t+1} = β0 + (β1 + β1Q √RQ_t) RV_t + βw RV^{(5)} + βm RV^{(22)} + ε, with β1Q < 0: it trusts noisy RV less.
- **Src**: **R-Papers-040**. **Store**: COMPUTABLE. ≈ 30 lines. **Kill**: as b2.
- A tree model can learn this interaction from the feature `√RQ/RV`.

### b6. HAR with implied-vol regressors (HAR-IV, HAR-CJ-IV)
- **Def**: add ln IV²_t (VIX², or a model-free IV at the target horizon) to b2/b3:
  ln RV_{t,t+h} = … + γ ln IV²_{t,h} + ε.
- **Fc**: RV. IV adds information beyond past C and J, including about future jumps.
- **Store evidence (recorded)**: the converse encompassing direction holds on the store. HAR4 adds to σ²_ATM (λ t 2.29)
  and to VIX² (λ t 4.91), F1-000003 Stage 1. At 22 sessions bias-adjusted VIX beats HAR alone (F1-000001 F-d).
- **Src**: Busch–Christensen–Nielsen 2011: **R-Papers-041** (PRIMARY, abstract). Bekaert–Hoerova 2014: **R-Papers-054**.
- **Store**: COMPUTABLE. `ID` VIX/VIX9D/VIX3M, and `OE` model-free IV at any horizon 2010–2023. Not implemented as a
  feature (≈ 40 lines on top of b2 and e3).
- **Kill**: K-F3-4. A *VIX-level* forecast may not lean on the term structure in a spike. An RV forecast may, but the
  payoff must be held to expiry.

### b7. Ridge / LASSO / adaptive-LASSO HAR
- **Def**: penalised regression on many lags of (log) RV and extra regressors. min ‖y − Xb‖² + λ‖b‖₁ (or ‖b‖²).
- **+/−**: + data-driven lags. − It picks lags unlike HAR, sees structural breaks, and forecasts equally well OOS.
- **Src**: Audrino–Knaus 2016: **R-Papers-053** (PRIMARY, abstract).
- **Store**: COMPUTABLE. ≈ 60 lines (numpy). Proposed role: the linear-ML benchmark beside XGBoost.
- **Kill**: as b2.

---

## (c) ARCH / GARCH family (daily returns → conditional variance)

These use daily returns only, unless realised measures are added (c8, c9). On this store they are **benchmarks**. The
1-minute data make realised-measure models dominant: HEAVY / Realized GARCH beat GARCH (R-Papers-042, R-Papers-043).

| # | model | definition (σ²_t conditional variance, ε_t = r_t − μ) | adds | source (all PRIMARY-bib unless noted) |
|---|---|---|---|---|
| c1 | ARCH(q) | σ²_t = ω + Σ α_i ε²_{t−i} | volatility clustering | Engle 1982, Econometrica 50(4) 987-1007, DOI 10.2307/1912773 |
| c2 | GARCH(1,1) | σ²_t = ω + α ε²_{t−1} + β σ²_{t−1} | persistence α + β ≈ 0.98 | Bollerslev 1986, J. Econometrics 31(3) 307-327, DOI 10.1016/0304-4076(86)90063-1 |
| c3 | EGARCH | ln σ²_t = ω + β ln σ²_{t−1} + α(\|z_{t−1}\| − E\|z\|) + γ z_{t−1} | asymmetry, positivity without constraints | Nelson 1991, Econometrica 59(2) 347-370, DOI 10.2307/2938260 |
| c4 | GJR / TGARCH | σ²_t = ω + (α + γ 1{ε_{t−1}<0}) ε²_{t−1} + β σ²_{t−1} | leverage effect | Glosten–Jagannathan–Runkle 1993, JF 48(5) 1779-1801, DOI 10.1111/j.1540-6261.1993.tb05128.x |
| c5 | APARCH | σ^δ_t = ω + α(\|ε_{t−1}\| − γ ε_{t−1})^δ + β σ^δ_{t−1} | power δ estimated; nests GARCH and GJR | Ding–Granger–Engle 1993, J. Empirical Finance 1(1) 83-106, DOI 10.1016/0927-5398(93)90006-D |
| c6 | FIGARCH / HYGARCH | (1 − βL) σ²_t = ω + [1 − βL − (1 − φL)(1 − L)^d] ε²_t; HYGARCH mixes in a stationary part | long memory, d ∈ (0, 1) | Baillie–Bollerslev–Mikkelsen 1996, J. Econometrics 74(1) 3-30, DOI 10.1016/S0304-4076(95)01749-6 |
| c7 | GARCH-in-mean | r_t = μ + λ σ_t (or σ²_t) + ε_t | risk–return trade-off | Engle–Lilien–Robins 1987, Econometrica 55(2) 391-407, DOI 10.2307/1913242 |
| c8 | GARCH-MIDAS | σ²_t = τ_t g_t: GARCH short-run g_t times a MIDAS long-run τ_t driven by monthly RV or macro data | slow component from macro data | Engle–Ghysels–Sohn 2013, REStat 95(3) 776-797, DOI 10.1162/REST_a_00300 |
| c9 | Realized GARCH | r_t = μ + σ_t z_t; ln σ²_t = ω + β ln σ²_{t−1} + γ ln x_{t−1}; x_t = ξ + φ ln σ²_t + τ(z_t) + u_t | realised measure x in a measurement equation | Hansen–Huang–Shek 2012: **R-Papers-042** (PRIMARY, abstract) |
| c10 | HEAVY | σ²_t = ω + α RM_{t−1} + β σ²_{t−1}; μ_t = E[RM_t] = ω_R + α_R RM_{t−1} + β_R μ_{t−1} | realised measure drives the daily variance; fast adjustment | Shephard–Sheppard 2010: **R-Papers-043** (PRIMARY, abstract) |
| c11 | MS-GARCH | GARCH parameters switch with a hidden Markov state s_t ∈ {1..K}; Haas–Mittnik–Paolella runs K parallel GARCH recursions to avoid path dependence | regime-dependent persistence | Haas–Mittnik–Paolella 2004, J. Fin. Econometrics 2(4) 493-530, DOI 10.1093/jjfinec/nbh020 |
| c12 | DCC (brief) | Q_t = (1 − a − b) Q̄ + a z_{t−1} z′_{t−1} + b Q_{t−1}; R_t = diag(Q)^{−½} Q diag(Q)^{−½} | time-varying correlation (e.g. ES–VX) | Engle 2002, JBES 20(3) 339-350, DOI 10.1198/073500102288618487 |

Common fields for c1–c12:
- **In**: daily SPX (or ES) close-to-close returns. Add realised measures for c9 and c10, monthly macro or RV for c8, and
  two or more series for c12.
- **Fc**: RV (conditional variance) at 1 to about 22 days. Multi-step forecasts come from the recursion. Persistence
  makes them mean-revert to ω/(1 − α − β).
- **Est**: Gaussian or Student-t (quasi-)MLE. Rolling refits. c6 and c11 need numerical filters. c11 can use the
  Haas–Mittnik–Paolella likelihood or Bayesian MCMC.
- **+/−**:
  - + Daily-only inputs, so the history is long (VIX-era SPX 1990+ is not in the store, but `B1` gives 2008+).
  - − Slow to react to spikes (one squared return per day). Plain GARCH(1,1) is beaten by leverage models on equity data
    (Hansen–Lunde 2005: **R-Papers-044**, PRIMARY abstract). FIGARCH's long memory may be spurious under rough vol
    (R-Papers-045). GARCH-M's λ is fragile in the literature (PRIMARY-bib only; no claim here). MS-GARCH has
    identification and label-switching problems and overfits with K ≥ 3.
- **Store**: all COMPUTABLE from `B1` daily closes (2008+), or from VIX in `ID` for VIX-GARCH. c12 can use ES and VX
  daily. None is implemented. ≈ 60–150 lines each with `arch` (not a project dependency; adding it is a pyproject change).
  c8 needs monthly macro data (not in the store; `macro_surprises` ends 2023-12, `macro_events` has dates only) or
  monthly RV (computable).
- **Kill**: K-F1-1 for any ES mapping. GARCH-M as an ES-timing signal = F1-000001's mapping, so DUPLICATE. Proposed
  role: GJR-GARCH and HEAVY as benchmarks only.

---

## (d) Stochastic volatility (continuous-time / latent-state models)

### d1. Discrete-time SV (Taylor)
- **Def**: r_t = exp(h_t/2) ε_t, h_t = μ + φ(h_{t−1} − μ) + σ_η η_t, with ε and η i.i.d. N(0, 1) (corr ρ for leverage).
- **In**: daily returns. **Fc**: latent log-variance, hence RV.
- **Est**: the likelihood is intractable. Use QML through ln r² (Kalman), MCMC, or particle filters.
- **+/−**: + a cleaner statistical model than GARCH. − Heavy estimation. With RV available, h_t is nearly observed, which
  is why log-HAR / RFSV do as well.
- **Src**: Taylor 1986, *Modelling Financial Time Series* (Wiley), a book. PRIMARY-bib, not checked online this session.
- **Store**: COMPUTABLE (`B1` daily). Not implemented. ≈ 150 lines (Kalman QML). **Kill**: as c.

### d2. Heston
- **Def**: dS = μS dt + √v S dW₁; dv = κ(θ − v) dt + ξ√v dW₂; d⟨W₁, W₂⟩ = ρ dt. Closed-form characteristic function,
  so options price by Fourier inversion.
- **In**: an option surface (calibration) and/or the return history. **Fc**: prices and IV surface. Risk-neutral E[v];
  under P with a premium λ it gives the VRP.
- **Est**: calibrate (κ, θ, ξ, ρ, v0) daily to the chain by least squares on IV or price. Joint P/Q estimation by MCMC or
  EMM.
- **+/−**: + tractable, with skew through ρ < 0. − It cannot fit the short-dated skew (the ATM skew term structure
  explodes as T → 0 empirically, which Heston cannot match). Parameters are unstable day to day. The Feller condition
  is often violated.
- **Src**: Heston 1993, RFS 6(2) 327-343, DOI 10.1093/rfs/6.2.327 (PRIMARY-bib).
- **Store**: COMPUTABLE. `OE` SPX/SPXW chains 2010–2023 (bid/ask mids and vendor IV), rates from parity. Not implemented.
  ≈ 250 lines with a calibrator.
- **Kill**: none directly. A daily Heston v0 or θ used as a VRP state must still pass K-F1-3r / K-F3-5 through a payoff.

### d3. Bates (SVJ)
- **Def**: Heston plus compound-Poisson log-normal jumps in S (intensity λ_J, mean μ_J, sd σ_J).
- **Fc**: short-dated skew and the jump-risk premium.
- **Src**: Bates 1996, RFS 9(1) 69-107, DOI 10.1093/rfs/9.1.69 (PRIMARY-bib).
- **Store**: as d2. ≈ 300 lines.
- **Kill**: K-F3-13. The short-dated jump tail (AFT, R-Papers-027) is the object of F3-OPT-O′, BLOCKED-BY-DATA for its
  clean leg.

### d4. SABR
- **Def**: dF = σ F^β dW₁; dσ = α σ dW₂; ⟨dW₁, dW₂⟩ = ρ dt. Hagan's asymptotic gives σ_BS(K, T) in closed form.
- **Fc**: the smile per expiry (an interpolation and hedging model), not a time-series forecast.
- **Est**: calibrate (α, ρ, ν; β fixed) per expiry.
- **+/−**: + fast and fits a single smile well. − The asymptotic formula admits arbitrage in the far wing and at long T.
  It has no term-structure dynamics.
- **Src**: Hagan, Kumar, Lesniewski, Woodward 2002, *Wilmott Magazine* "Managing smile risk" (PRIMARY-bib, not
  retrieved this session).
- **Store**: COMPUTABLE per `OE` expiry. ≈ 80 lines. **Kill**: none. A smile parameter as a feature: K-F3-7.

### d5. 3/2 model
- **Def**: dv = κ v (θ − v) dt + ξ v^{3/2} dW. Variance mean-reverts faster when high and has an upward-sloping vol-of-vol
  in v, which matches VIX-option skew better than Heston.
- **Fc**: joint SPX / VIX option pricing.
- **Src**: Heston 1997 working paper; Lewis 2000 (book); Carr–Sun 2007. All PRIMARY-bib, **not retrieved this session**,
  so they cannot enter a card.
- **Store**: COMPUTABLE in principle (`OE` SPX plus VIX chains). Not implemented. **Kill**: K-F3-12 for VIX-option
  books.

### d6. Rough volatility (RFSV; rBergomi; rough Heston) and the roughness evidence
- **Def (RFSV)**: ln σ_t = ν W^H_t + (mean reversion), with W^H fractional Brownian motion and H ≈ 0.1.
- **Def (rBergomi)**: v_t = ξ_0(t) exp(η W̃^H_t − ½η² t^{2H}), with W̃^H a Volterra fBm correlated with the price
  Brownian motion.
- **Def (rough Heston)**: the variance is a Volterra integral of the Heston drift and diffusion with kernel
  (t − s)^{H−½}/Γ(H+½). Its characteristic function solves a fractional Riccati equation (El Euch–Rosenbaum 2019,
  Math. Finance 29(1) 3-38, DOI 10.1111/mafi.12173, PRIMARY-bib).
- **Evidence**: the increments of log RV scale as E|ln σ_{t+Δ} − ln σ_t|^q ∝ Δ^{qH} with H "of order 0.1" across assets
  (GJR, **R-Papers-045**). rBergomi fits SPX "markedly better than conventional Markovian" SV with fewer parameters, and
  variance-swap curves are consistent with its forecasts (BFG, **R-Papers-046**).
- **In**: an RV history (H estimation, the RFSV forecast) and the SPX surface (rBergomi / rough Heston calibration).
- **Fc**: RFSV forecasts RV via the fBm conditional expectation (a power-law kernel over past ln RV). rBergomi and rough
  Heston price the IV surface, with the ATM skew ∝ T^{H−½}.
- **Est**: H by the log-log regression of the q-th moments of Δ ln RV. Pricing by Monte Carlo (hybrid scheme) or the
  fractional Riccati equation.
- **+/−**: + explains the short-dated skew explosion and gives a principled long-memory-looking forecast with few
  parameters. − Pricing is computationally heavy. H estimated from RV is biased by measurement noise in RV.
  For forecasting, the RFSV kernel is close to what HAR already approximates, so the expected gain over log-HAR4 on the
  store is small (no store number exists).
- **Store**: H and the RFSV forecast are COMPUTABLE on `B1` daily RV (≈ 60 lines). rBergomi calibration is COMPUTABLE on
  `OE` (≈ 400 lines plus MC). Neither is implemented.
- **Kill**: K-F1-1 (no ES mapping); K-F1-3r (an ATM surface model's richness/cheapness signal must sit on a payoff with
  positive gross). **Downgrades** FIGARCH/HYGARCH (c6) as a separate route.

---

## (e) Implied / option-based measures

### e1. Black–Scholes IV surface
- **Def**: σ_imp(K, T) solves C_BS(S, K, T, r, q, σ) = C_mkt. Quoted by moneyness k = ln K/F and by delta.
- **In**: option mids (or bid/ask IVs), F, r. **Fc**: risk-neutral variance at each (K, T), which is a biased forecast of
  RV (the bias is the VRP).
- **Store**: COMPUTABLE. `OE` carries vendor `iv`, `iv_bid`, `iv_ask` and greeks (2010–2023). `OD` (SPX root 2020–25,
  trades only) needs IV inversion. `OQ` gives quote IVs on the 132 cycle days. Caveat (R-Micro-003): the 16:00 EOD
  quotes are not synchronous with the close, and the OptionsDX chain lags ≈ 20 % of the last-five-minute move
  (killed/F3-000013 data facts).
- **Kill**: K-F3-5 (the ATM premium does not exist on 2020–25: σ²_ATM − RV t −0.39).

### e2. SVI / SSVI parameterisation
- **Def (raw SVI, per expiry)**: total variance w(k) = a + b{ρ(k − m) + √((k − m)² + σ²)}.
- **Def (SSVI)**: w(k, θ_t) = (θ_t/2){1 + ρ φ(θ_t) k + √((φ(θ_t) k + ρ)² + 1 − ρ²)}, with θ_t the ATM total variance.
  Explicit no-arbitrage conditions on φ (e.g. power-law φ(θ) = η θ^{−γ}).
- **In**: an IV slice per expiry. **Fc**: a smooth surface. Features: ATM level θ, skew ρφ, curvature.
- **Est**: least squares per slice (quasi-explicit), with arbitrage constraints.
- **+/−**: + robust and arbitrage-free, and it gives 3–5 interpretable features per day. − SVI wings misprice deep tails at
  short T. The features are a re-description of the chain.
- **Src**: Gatheral–Jacquier 2014: **R-Papers-047** (PRIMARY, abstract).
- **Store**: COMPUTABLE on `OE`. ≈ 150 lines.
- **Kill**: K-F3-7. Skew features need Stage 1 against SKEW and the KNS moments, and a skew *trade* must be dynamic.

### e3. Model-free implied variance (VIX methodology; Britten-Jones–Neuberger; BKM moments)
- **Def (Cboe)**: σ²_T = (2/T) Σ_i (ΔK_i/K_i²) e^{RT} Q(K_i) − (1/T)(F/K_0 − 1)². Q uses OTM bid/ask mids. F comes from
  parity at min|C − P|. Puts and calls are truncated after two consecutive zero bids. A 30-day (or any h) constant
  maturity is interpolated from the two bracketing expiries (**R-Events-002**, PRIMARY official).
- **Def (BJN)**: E^Q[∫σ²] = 2 ∫ (C(K) − (F − K)⁺)/K² dK, i.e. the risk-neutral expected integrated variance under
  continuous prices (**R-Papers-048**, PRIMARY abstract).
- **Def (BKM)**: risk-neutral variance, skewness and kurtosis from the prices of the quadratic, cubic and quartic
  contracts V, W, X, each an integral of OTM option prices with strike weights. The store already computes the KNS skew
  swap from these (R-Papers-020, prior note; K-F3-7 K1 t −4.4).
- **In**: a full OTM strip with quotes. **Fc**: IV at horizon h, the variance-swap rate. With RV: the VRP.
- **Store**: COMPUTABLE.
  - **Recorded recon**: all printed OTM strikes reproduce VIX² (corr 0.998, ratio 1.001; F3-000006). On `OE` 2010–2023
    it can be computed for ANY horizon: SPXW weeklies give 1–9 days, Mon/Wed/Fri expiries from 2016, daily expiries
    from 2022 (R-Regime-003).
  - **Rate**: `RD` covers only 2022-H2. Use the parity-implied rate (box rate exceeds Treasuries by about 40 bp,
    R-Papers-030, which is negligible for T ≤ 1 month) or request free CMT data (DATA.md rule 3).
  - Implementation: `wing_lib.py` / `vrp_options_lib.py` in `docs/knowledge/F3/scripts` have strip code. It is not a
    registered feature. ≈ 200 lines.
- **Kill**: K-F3-6r (the strip *as a book* on the SPX-root monthly is dead; as a measurement and a target denominator it
  is the reusable object). K-F3-5 names "the VIX^2 / variance-swap object" as the right premium line.

### e4. Variance risk premium (VRP)
- **Def**: VRP_t(h) = E^Q_t[RV_{t,t+h}] − E^P_t[RV_{t,t+h}]. Ex post: IV²_t − RV_{t,t+h} (or the log ratio).
  - BTZ: VIX² − RV from 5-minute returns; it predicts stock returns at a quarterly hump (R-Papers-018, prior note).
  - Carr–Wu: the synthetic variance-swap rate minus realised; large, negative for the buyer, not explained by beta
    (R-Papers-016, prior note).
  - Bekaert–Hoerova: the premium estimate depends on the physical forecasting model (**R-Papers-054**).
  - Dew-Becker et al.: only the shortest claims carry the premium (R-Papers-019, prior note).
  - Bakshi–Kapadia: delta-hedged option gains are negative (R-Papers-017).
- **In**: IV (e3) and an RV forecast (b2 or ML). **Fc**: the premium. Its *realisation* is the variance-swap PnL.
- **Store evidence (recorded)**: VIX² − RV22 NW t 4.00 ex-2020-03 and 2.13 on 2022–25 (F3-000005). ATM σ² − RV t −0.39.
  Band [0.80, 1.10]F t 1.35 (2022–25); the premium sits below 0.80 F (F3-000006). On the strikes actually sold at the
  09:31 NBBO: t 1.78 chain / 0.88 close-to-close (F3-000006r).
- **Store**: COMPUTABLE (`OE` + `B1`). Not registered.
- **Kill**: K-F3-5, K-F3-6r, K-F1-3r. This is the **target family** recommended in MODEL-MAP.md, held to expiry.

### e5. Implied term structure (VIX9D / VIX / VIX3M / VIX6M; VX curve)
- **Def**: slope ln(VIX3M/VIX) and ratio VIX9D/VIX3M (registered `vix_term_state`). The VX curve slope is registered as
  `vx_term_slope`. The PCA level/slope of the curve prices variance risk (R-Papers-009, prior note).
- **Fc**: the expected path of IV. It also proxies the state of the VRP (an inverted curve signals stress).
- **Store**: COMPUTABLE in `ID`. Caveats: VIX9D is real only from 2013-11-15 and VIX6M from 2013-11-26 (placeholder rows
  earlier), so a feature using them starts in 2013-11. Model-free IV at any horizon from `OE` (e3) covers 2010–2023
  without that gap.
- **Kill**: K-F3-4. The term structure "forecasts the expiry level well … and the 5-day path wrongly". A daily D+2 book
  on it is dead. As an RV/VRP *feature* with a payoff held to expiry it is allowed, but it must show it is NOT short into
  the K8 spike dates (the K-F3-14 table rule).

### e6. VVIX (vol of VIX)
- **Def**: the model-free 30-day IV of VIX options, computed with the VIX formula on VIX options.
- **Fc**: vol-of-vol. Park's sign: high VVIX means lower subsequent returns on OTM SPX puts and VIX calls (R-Papers-028,
  prior note).
- **Store**: COMPUTABLE in `ID` (close only, 2006+). It can be rebuilt from `OE` VIX chains 2010–2023.
- **Kill**: **K-F3-14**: "dead on this data: VVIX … as a state for weekly long-VX returns". It is retryable only with "a
  target that is the option itself" and the VIXO INFRA pair. As an RV/VRP feature: reserve only, it must show an OOS R²
  gain.

### e7. Skew (SKEW index; KNS / BKM skew)
- **Def**: SKEW = 100 − 10·S, with S the BKM risk-neutral skewness at 30 days (Cboe). KNS skew swap: the realised vs
  implied third moment.
- **Fc**: tail risk and the skew risk premium (KNS: negative, measurable on the store, t −4.4).
- **Store**: COMPUTABLE. SKEW in `ID` (close only, 1990+). BKM/KNS from `OE` (code in `wing_lib.py`, SKEW recon 0.95,
  F3-000007).
- **Kill**: K-F3-7 (a static skew trade grosses ≈ 0). As a feature: encompass vs a5/b4.

### e8. Implied forward and dividend from put–call parity
- **Def**: C − P = e^{−rT}(F − K). Then F = K* + e^{rT}(C − P) at the strike K* where |C − P| is smallest (Cboe), and
  the implied q = r − ln(F/S)/T. With r unknown, regress C − P on K across strikes: the slope is −e^{−rT} (box rate) and
  the intercept is e^{−rT}F.
- **Fc**: F (needed by e3) and the implied r − q.
- **Store**: COMPUTABLE on `OE` (and on `OQ`). The F part is inside e3.
- **Kill**: as a *state* it is **DUPLICATE / DROPPED** in sweep-4 M9 (F2-000010 (i), F1-000001). The convenience wedge is
  about the size of the signal (R-Papers-030). Use it only as e3 plumbing.

---

## (f) ML / statistical learners

### f1. Gradient-boosted trees (XGBoost / LightGBM) on realised and implied features
- **Def**: an additive ensemble of shallow regression trees fitted stagewise to the gradient of a loss. ŷ = Σ_m η f_m(x),
  with regularisation (depth, λ, γ, subsampling).
- **In**: the feature vector (families a, b, e). **Fc**: whatever target is chosen: ln RV, the VRP log ratio, or the sign
  or size of the payoff.
- **Est**:
  - Walk-forward or CPCV with embargo (f4 contract §5: PIT folds, 5-day embargo).
  - Loss: QLIKE on a variance level. Use a custom objective; do not train MSE on ln RV and evaluate on QLIKE without
    saying so (R-Papers-049).
  - Determinism: `nthread = 1`, fixed seeds (f4 contract §4).
- **Literature, honestly**:
  - CSV 2023 (**R-Papers-051**): ML is competitive and beats HAR on DJIA *stocks* with minimal tuning, more so at long
    horizons.
  - Branco–Rubesam–Zevallos 2024 (**R-Papers-052**): on ten *indices* (2000–2021) nonlinear ML does not statistically
    beat linear models. Extra predictors help at 1–5 days. For monthly vol timing, simpler models work better
    economically.
  - Zhang et al. 2024 (**R-Papers-056**): NNs beat trees and linear models on intraday multi-asset RV, but the gain comes
    from cross-sectional pooling we do not have.
  - Net reading for one index at 1–5 days: expect XGBoost ≈ log-HAR4 plus implied features. The gain, if any, comes from
    the implied/option features, not from nonlinearity.
- **+/−**: + handles interactions (HARQ-type, regime) and is robust to monotone transforms. − Overfits with few
  independent observations (a 14-year daily sample is about 3,500 rows, strongly autocorrelated). Extrapolates flat in
  spikes, the same failure as F1-000001 F-e. Not monotone by default (use monotone constraints on the HAR terms).
- **Store**: COMPUTABLE once features are registered (the f4 contract requires every FEATURE to be a registry id). Engine
  is the sibling task VOL-ML-001.
- **Kill**: K-F1-1 (any ES mapping of an ML vol forecast is F1-000001 again: DUPLICATE). K-F1-3r (the payoff's gross
  must be positive at 0x before the model is attached). K-F3-14 (Stage 1 requires an OOS R² gain, not only λ).

### f2. Random forests
- **Def**: the average of deep trees on bootstrap samples with random feature subsets.
- **+/−**: + low variance and few hyperparameters. − Biased toward the mean in the tails (spikes again) and weaker than
  boosting on smooth targets. Included in CSV 2023's tree set (R-Papers-051).
- **Store**: as f1. **Role**: an optional second learner. Each counts in n_configs_fitted.

### f3. Ridge / LASSO HAR
- See b7. This is the linear-ML benchmark (R-Papers-053, R-Papers-052).

### f4. LSTM / GRU
- **Def**: recurrent nets on sequences of RV (and intraday buckets), trained by backpropagation through time.
- **Literature**: LSTM with limit-order-book or news inputs beats HAR in the Rahimikia line of work. Only the
  arXiv / thesis summaries were seen (arXiv 2108.00480; PRIMARY-bib/abstract, no note), and the inputs we lack (LOB,
  news) drive it.
- **+/−**: − Non-deterministic on GPU, which the f4 contract §4 forbids unless pinned. Needs far more data than 14 years
  of one index.
- **Store**: COMPUTABLE in principle. **Not recommended** for the first study.

### f5. Transformers (temporal fusion, attention on RV sequences)
- **Literature**: no PRIMARY OOS evidence was found this session that beats HAR on an index at 1–5 days. Background only.
- **Store / role**: not recommended. **Kill**: as f1.

---

## (g) Regime / state models

### g1. Markov-switching (Hamilton) and SWARCH
- **Def**: y_t | s_t ~ N(μ_{s}, σ²_{s}), with s_t a K-state Markov chain with transition matrix P. Filtered
  probabilities come from the Hamilton filter. SWARCH: ARCH parameters scaled by the regime.
- **In**: returns, ln RV or ln VIX. **Fc**: the regime probability, which conditions the RV/VRP forecast.
- **Est**: EM / MLE. K = 2–3.
- **+/−**: + captures calm/stress clustering. − Filtered probabilities react late (after the first spike day), the same
  failure as the forecast's 3–12× under-reaction. Smoothed probabilities look ahead and must never enter a feature (B3).
- **Src**: Hamilton 1989, Econometrica 57(2) 357-384, DOI 10.2307/1912559. Hamilton–Susmel 1994, J. Econometrics 64
  307-333, DOI 10.1016/0304-4076(94)90067-1 (PRIMARY-bib).
- **Store**: COMPUTABLE (`B1`, `ID`). ≈ 120 lines.
- **Kill**: F3-000003, the one-sided premium gate. Its clause (c) asks for "a sourced answer to the non-spike drawdown …
  that is not a band change … and not a VIX-level switch (V6/V7)", and a regime filter on VIX is such a switch. Also the
  K-F3-14 table rule.

### g2. HMM on volatility
- **Def**: as g1, with emission ln RV_t (or the vector [ln RV, ln VIX², slope]). Filtered state probabilities are used as
  features.
- **Store**: COMPUTABLE. **Role**: optional feature. A tree model on the same raw inputs largely subsumes it, so it is not
  in the top-12.
- **Kill**: as g1.

### g3. Threshold / smooth-transition models (TAR, STAR, threshold HAR)
- **Def**: coefficients switch when an observed variable crosses a threshold c: y_t = x′b₁ 1{z ≤ c} + x′b₂ 1{z > c}. STAR
  uses a logistic transition.
- **+/−**: + the regime is observable, with no filtering lag beyond z itself. − c is a free parameter. Each tried c
  counts in N (docs/07 §5.2).
- **Store**: COMPUTABLE. A depth-limited tree *is* a threshold model with data-chosen c, so XGBoost covers g3.
- **Kill**: F3-000001 (slope thresholds dead at a weekly cadence); the K-F3-14 table rule.

---

## (h) Forecast evaluation (what "good" means)

### h1. Mincer–Zarnowitz regression
- **Def**: RV_{t+h} = a + b·F_t + u. Unbiased and efficient means a = 0, b = 1 (HAC t). R² measures informativeness. It
  can be run on levels (consistent with QLIKE/MSE) or logs.
- **Store practice**: F1-000001 F-c (MZ slope 0.884; band [0.7, 1.3]).
- **Src**: Mincer & Zarnowitz 1969, NBER chapter (PRIMARY-bib, not retrieved).

### h2. Loss functions: QLIKE vs MSE
- **Def**: QLIKE(y, F) = y/F − ln(y/F) − 1. MSE(y, F) = (y − F)².
- **Robustness**: both are robust to a noisy unbiased proxy for ranking (Patton 2011: **R-Papers-049**, PRIMARY abstract;
  the named-member detail is UNVERIFIED this session).
- **Use**: QLIKE penalises under-prediction more, which is the economically costly side for a short-vol book. It is the
  project's primary loss (F1 records).

### h3. Diebold–Mariano
- **Def**: d_t = L(y, F¹) − L(y, F²). DM = d̄ / √(HAC var). Asymptotically N(0, 1). It compares forecasts, not models
  (nested-model caveat: Clark–West).
- **Src**: Diebold & Mariano 1995, JBES 13(3) 253-263, DOI 10.1080/07350015.1995.10524599 (PRIMARY-bib).
- **Store practice**: F1 DM tables (NW lag 5).

### h4. Model confidence set
- **Def**: iteratively eliminate the worst model until an equivalence test fails. The survivors contain the best model at
  level 1 − α.
- **Src**: **R-Papers-050** (PRIMARY, abstract).
- **Use**: report the MCS of {log-HAR4, GJR, HEAVY, ridge-HAR, the XGBoost configs} on QLIKE.

### h5. Encompassing tests
- **Def**: y = a + λ F¹ + (1 − λ) F² (or unrestricted). λ significantly ≠ 0 means F¹ adds to F².
- **Store practice**: F1-000003 Stage 1 (HAR4 adds to IV: λ t 2.29 / 4.91).
- **K-F3-14 lesson**: λ can pass "mechanically on collinear forecasts with negative OOS R²". Require an OOS R² gain (or a
  DM win) with it.

### h6. SPA / Reality Check (data-snooping control across many models)
- **Src**: Hansen–Lunde 2005: **R-Papers-044** (the RC lacks power relative to SPA).
- **Use**: alongside the judge's D3/D4/D7. It is not a substitute.

### h7. Economic evaluation
- **Def (BHHP)**: realised utility of a vol-targeting investor using each forecast, net of costs and turnover
  (**R-Papers-055**, PRIMARY abstract).
- **Def (option payoff, this project)**: the PnL of a variance swap / OTM strip or a delta-hedged straddle sized or gated
  by the forecast. It is held to expiry, at quoted bids/asks, with the engine's sqrt impact.
- **Why the option payoff**: the project has already shown that vol-targeting delta-one ES is not a valid economic loss
  (K-F1-1: managed beats constant in 1/14 years). The economic test must be an **option payoff whose gross at 0x is
  positive before the forecast is attached** (K-F1-3r). In the project's ledger, "good" is therefore judged in three
  stages:
  1. Statistical: QLIKE DM ≤ −2 vs log-HAR4, MZ b ∈ [0.7, 1.3], and an OOS R² gain.
  2. Payoff precondition: unconditional gross at 0x, NW t ≥ 2 on the whole sample and the structural post-2016 sample.
  3. Conditional: the forecast-gated book beats the unconditional book (shuffle p, ΔSR, alpha t), then D2–D13 on the
     frozen judge.

---

## Not written (scope honestly omitted)

- GAS/score-driven volatility, Beta-t-EGARCH, multivariate realised kernels / realised covariance and BEKK: outside the
  brief's minimum list, with no store use.
- The typeset bodies of the papers were not read; each R-note says so. Equations above are the standard forms. Every
  PRIMARY-bib entry needs a page citation before it enters a card's mechanism field.
- The 3/2 model, SABR, Taylor SV and Rahimikia et al. LSTM were not retrieved online this session (PRIMARY-bib only).
