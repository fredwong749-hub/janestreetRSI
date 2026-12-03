# Volatility models: the complete catalogue mapped to the store and the failure library (VOL-RESEARCH-001, 2026-11-15)

Researcher task, docs/07 §4, run_e17ea14a45fa. Not a trial: no ledger slot, no score, no data read, no purchase, no code under
`src/`.

The user's request (2026-11-15): "把全部波动率模型算法都学会，整理出来" (learn every volatility model and organise them).
This directory is the knowledge base of the new VOLATILITY AGENT. Its first instrument is a small, pre-registrable XGBoost
study, whose engine the sibling task VOL-ML-001 builds. These files touch none of its code.

Read first, and binding throughout:
- `docs/knowledge/F1/README.md` and `killed/F1-00000{1,2,3}.md` (including the F1-000003r re-kill);
- `docs/knowledge/F3/README.md` and its fourteen killed files;
- `features/registry.yaml` and `src/features/{rv,term_structure,vol_indices}.py`;
- `docs/infra/store.md`;
- `~/quant/harness-eval-dev/docs/f4_candidate_contract.md` (read only);
- the sweep 1–4 notes, which are cited by id and not duplicated.

Every PnL-like number here is a published figure or a figure already recorded in `docs/knowledge/`. None is a new store
measurement, and none is evidence of PnL (rule 6). Every source was retrieved on 2026-11-15. Rule 5: no market fact after
2025-06-30 is used.

## KPI line (docs/07 §4.2 rule 4: kills, downgrades, reopens)

**Kills: 3 routes. Downgrades: 4. Reopens: 0. One new precondition (K0) is attached to the only open route.**

| effect | route / card | why (source) |
|---|---|---|
| **KILL (duplicate)** | "XGBoost / ML vol forecast → vol-managed or vol-timed ES" | This is F1-000001's mapping with a different forecaster. K-F1-1 says "with or without a forecast". BHHP's economic gains are vol-targeting gains (R-Papers-055), and on this store managed beats constant in 1/14 years. No ML model changes a delta-one mapping. |
| **KILL (duplicate)** | GARCH-in-mean / regime-probability ES timing | It is the same mapping: K-F1-1, CATALOG c7/g1. |
| **KILL (research)** | "the vol agent's edge will come from model class (trees/NNs) on the SPX RV target" | Branco–Rubesam–Zevallos 2024: nonlinear ML does not statistically beat linear models on ten indices, and simpler models win economically at monthly horizons (R-Papers-052). Audrino–Knaus: HAR ≈ LASSO out of sample (R-Papers-053). NN gains need cross-sectional pooling we lack (R-Papers-056). CSV 2023's positive result is on single stocks at long horizons (R-Papers-051). So a T2 study is a forecast-quality exercise and not a source of alpha. Any edge must come from the implied/option features and from a payoff that already passes K0. |
| **DOWNGRADE** | FIGARCH / HYGARCH / long-memory GARCH as a separate route | Under rough volatility, classical tests spuriously indicate long memory, so HAR/RFSV cover it (R-Papers-045). |
| **DOWNGRADE** | Plain GARCH(1,1) as the daily benchmark | Replace it with GJR / EGARCH, because leverage models dominate on equity data (R-Papers-044). Prefer HEAVY / Realized GARCH, since realised measures beat daily-return GARCH (R-Papers-042, R-Papers-043). |
| **DOWNGRADE** | The encompassing-λ line as a sufficient Stage-1 test | Add an OOS R² or DM gain (K-F3-14 lesson; MCS, R-Papers-050). Use QLIKE (or MSE in levels), not MSE_log, as the ranking loss (R-Papers-049; the named-member detail is UNVERIFIED this session). |
| **DOWNGRADE** | VVIX and the implied term structure as features | VVIX stays reserve-only (K-F3-14). The term structure enters only after the K8 spike-date table (K-F3-4). The VIX9D/VIX6M placeholder rows before 2013-11 must be NaN. |
| **REOPEN: none** | — | No primary source found here supplies K-F3-6r(b), "a tail hedge that pays on rebound days". F1-000003r's clause "a different payoff whose gross … is positive at 0x on real quotes BEFORE any forecast" is not met by any new evidence here. It is turned into the explicit precondition K0 (MODEL-MAP §2.0) on the one payoff family with a recorded positive premium. That family is the skew-inclusive variance-swap object (F3-000005: VIX² − RV t 4.00 / 2.13) and the short-dated wing (F3-000013 second look; AFT R-Papers-027). The proposed vehicle is the SPXW-weekly model-free strip on 2011–2023 quotes. It is outside every dead scope, but it is untested, and D9 is its expected failure. |

## Deliverables

| file | content |
|---|---|
| `CATALOG.md` | 8 families, ≈ 57 models and measures: definition, inputs, what is forecast, estimation and horizon, strengths and failures, primary source with grade, COMPUTABLE-on-store or NEEDS, and the nearest killed clause. |
| `MODEL-MAP.md` | A model → store inputs → status → cost → role → clause table. Ranked ≤ 12 features and ≤ 3 targets for a ≤ 16-configuration XGBoost study on an option payoff, the 16-entry grid, and the MinBTL arithmetic for 14 and 5.5 years. |
| `scripts/minbtl_vol.py` → `scripts/minbtl_vol_out.txt` | Pure arithmetic (sweep-4 method). N = 16 needs SR ≥ 0.481 on 14.0 years and ≥ 0.768 on 5.5 years. MinBTL(16, SR 0.5) = 12.97 years. N_max(14 y, 0.5) = 18; N_max(5.5 y, 0.5) = 4. |
| `R-*.md` (25 notes) | Listed below. |

## Notes written

Numbering continues from R-Papers-032 (sweep 4) and R-Events-001 (sweep 2). Every note is PRIMARY on its abstract or on
the official document. No typeset body was read: each note names what was not read, and no number from a body is used.

| note | claim (short) | used in |
|---|---|---|
| R-Papers-033 | Corsi 2009: HAR-RV, a cascade approximation of long memory | b1/b2, benchmark |
| R-Papers-034 | ABD 2007: jumps are important and less persistent; HAR-CJ forecasts better | a2, b3, feature #7 |
| R-Papers-035 | BNS 2004/2006: bipower variation; jump tests | a2, feature #7 |
| R-Papers-036 | Lee–Mykland 2008: intraday jump times; index jumps line up with market news | a4 |
| R-Papers-037 | Aït-Sahalia–Jacod 2009: two-frequency power-variation jump test | a4 |
| R-Papers-038 | BNHLS 2008: realised kernels under noise | a6 (robustness) |
| R-Papers-039 | Patton–Sheppard 2015: negative semivariance and negative jumps raise future vol; SHAR | a5, b4, feature #6 |
| R-Papers-040 | BPQ 2016: HARQ, measurement-error-aware HAR | a9, b5, feature #8 |
| R-Papers-041 | Busch–Christensen–Nielsen 2011: IV adds to HAR-CJ, including about jumps | b6, features #1/#3 |
| R-Papers-042 | Hansen–Huang–Shek 2012: Realized GARCH | c9 benchmark |
| R-Papers-043 | Shephard–Sheppard 2010: HEAVY | c10 benchmark |
| R-Papers-044 | Hansen–Lunde 2005: nothing beats GARCH(1,1) on FX; leverage models win on equity; SPA > RC | c, h6 |
| R-Papers-045 | Gatheral–Jaisson–Rosenbaum 2018: volatility is rough, H ≈ 0.1; long memory may be spurious | d6, c6 downgrade |
| R-Papers-046 | Bayer–Friz–Gatheral 2016: rBergomi fits SPX better than Markovian SV | d6′ |
| R-Papers-047 | Gatheral–Jacquier 2014: arbitrage-free SVI / SSVI | e2 |
| R-Events-002 | Cboe VIX mathematics methodology: the exact model-free variance formula and strike rules | e3, feature #3, targets T1/T3 |
| R-Papers-048 | Britten-Jones–Neuberger 2000: model-free implied variance | e3 |
| R-Papers-049 | Patton 2011: robust loss functions for noisy proxies (QLIKE / MSE) | h2, objective |
| R-Papers-050 | Hansen–Lunde–Nason 2011: model confidence set | h4 |
| R-Papers-051 | Christensen–Siggaard–Veliyev 2023: ML ≥ HAR on DJIA stocks, more at long horizons | f1 |
| R-Papers-052 | Branco–Rubesam–Zevallos 2024: on indices nothing reliably beats linear models | f1, KPI kill |
| R-Papers-053 | Audrino–Knaus 2016: LASSO ≈ HAR out of sample; HAR's lags are not structural | b7 |
| R-Papers-054 | Bekaert–Hoerova 2014: VIX² = conditional variance + premium; the premium predicts returns | e4, feature #1 |
| R-Papers-055 | Bollerslev–Hood–Huss–Pedersen 2018: panel HAR; utility-based economic evaluation | h7, KPI kill |
| R-Papers-056 | Zhang–Zhang–Cucuringu–Qian 2024: NNs beat trees on intraday multi-asset RV; intraday commonality | f1 |

Cited and not duplicated: R-Papers-009, -014, -016, -017, -018, -019, -020, -021, -023, -024, -027, -028, -030;
R-Micro-003; R-Regime-003.

## Hand-off notes for VOL-ML-001 and the Orchestrator

1. **Features before the model.** The f4 contract requires every `FEATURES` id to be in `features/registry.yaml`. Today
   only `rv_rth_30m`, `vix_term_state`, `vx_term_slope` and `days_to_next_fomc` of the twelve are registered.
   `har4_log_fc_1d` and `rv_1010_*` are specified (F1-000002) but not merged. The INFRA-A registration of about 1,150
   lines is the critical path.
2. **K0 before any scored prereg.** Run the unconditional P1 gross line by a panel with its rules committed first. If it
   fails, the scored XGBoost study has no payoff to attach to (K-F1-3r).
3. **Engine gaps for a scored P1 trial** (unchanged from sweep 4): SPXW PM settlement, quote fills from `options_eod`, and
   SPXW ADV for sqrt impact and the participation cap.
4. **Rate for the model-free IV.** `rates_daily` covers only 2022-H2. Use the parity-implied rate (fine at ≤ 1 month,
   R-Papers-030) or file a rule-3 request for a free CMT series.

## Not written

- The typeset bodies of the papers (all paywalled from this host or not attempted). Each note says what its claim rests
  on.
- PRIMARY-bib-only entries in CATALOG.md (Engle 1982, Bollerslev 1986, Nelson 1991, GJR 1993, Ding–Granger–Engle 1993,
  BBM 1996, Engle–Lilien–Robins 1987, Engle–Ghysels–Sohn 2013, Haas–Mittnik–Paolella 2004, Engle 2002, Hamilton 1989,
  Hamilton–Susmel 1994, Heston 1993, Bates 1996, El Euch–Rosenbaum 2019, Mancini 2009, Parkinson / Garman–Klass /
  Rogers–Satchell / Yang–Zhang, Diebold–Mariano 1995, Hansen–Lunde 2006, Zhang–Mykland–Aït-Sahalia 2005) have no R-note.
  Their bibliographic records were checked on Crossref. Their results may not enter a card until somebody reads them.
- SABR (Hagan et al. 2002), the 3/2 model, Taylor 1986 SV and the Rahimikia LSTM papers: not retrieved this session.
- GAS / score-driven models, BEKK and realised covariance: out of scope.

## Framework integration (docs/architecture/09, layer L7)

The vol harness is a deliverable in its own right (docs/09 §1). This directory is its knowledge layer L7, and it is
consumable by code, not only by readers:

| file | role in the framework |
|---|---|
| `catalog.yaml` | Registry form of CATALOG + MODEL-MAP: 48 model rows (every CATALOG section/row is mapped), the store-input shorthand with each table's PIT availability rule, 17 killed-card clause keys with card paths, the 12 proposed L1 features (each with inputs and `available_at_rule`), the L3 payoff P1 with its clauses and its 0x gate K0, the L2 targets T1–T3 (each naming its payoff and clauses), and the benchmark set. |
| `scripts/check_catalog.py` | Static validator (no data read): ids unique and present in CATALOG.md / MODEL-MAP.md; clause keys defined and card files present; `registered` ⇔ `features/registry.yaml`; every feature has an `available_at_rule`; every target/payoff declares clauses; scored targets name a payoff and its 0x gate; every write-back entry is complete. |
| `tests/test_vol_catalog.py` | Runs the validator and 11 mutation cases (each rule must fire). |

**Write-back protocol (docs/09 §4 step 6; V10).** A round that fits, kills, adopts or downgrades a model, feature,
target or payoff appends one entry to that item's `tried` list: `{round, ref, verdict, summary, do_not_retry_unless}`
with `verdict` from the enum. Earlier entries are never edited. A new model, feature or payoff is a new item (an L1–L4
addition), not a schema change. Changing the schema or the validator is an INFRA task. The seed entries record the
verdicts already in the failure library and this note (b2 validated / F1-000001; e4 killed / F1-000003; e6 killed /
F3-000014; c6 downgraded; c7 and f1→ES duplicates).

**Checklist items served.** V7 (the catalogue covers every family and maps each model to the store and the failure
library, now machine-checked). V10 (the write-back target and its format exist and are tested). V2, in part: every
target and payoff declares its killed clauses, and P1 states its 0x gate before any model. The ordering ("the 0x line
is reported before the model") is enforced by VOL-ML-001's summary, not here. V1, in part: the 12 features have proposed
PIT rules; purity, unit tests and A12 parity come with INFRA-A registration.

**PIT finding (new with this layer).** No daily table is visible at its own 16:00 close (`ID` 16:30 NY, `OE` next UTC
day). Daily features enter a 16:00 decision with a one-session lag, and P1's day-t fill is an engine rule, not a
feature input. See MODEL-MAP §2.1.
