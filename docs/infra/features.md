# Feature registry and offline/online parity (Rubric A12)

Code: `features/registry.yaml`, `src/features/runtime.py`, `src/features/rv.py`, `src/features/term_structure.py`, `src/features/macro.py`, `src/features/vol_indices.py`, `src/features/positioning.py`. Tests: `tests/test_features.py`, `tests/test_free_data_sources.py`. Trials: INFRA-A-000004, -000005, -000007.

## Contract

`features/registry.yaml` lists, per feature: `name, owner, version, inputs, horizon, available_at_rule` (plus `module`, `function`, `instruments`, `lookback_seconds`, `output`). Each feature is one pure function `f(events, T) -> float`. `events` is what `Store.as_of(T, ...)` returns; `T` is the as-of time.

```python
from src.features.runtime import offline, online
offline("rv_rth_30m", T, "SPX");  online("rv_rth_30m", T, "SPX")
offline("vx_term_slope", T, "VX"); online("vx_term_slope", T, "VX")
```

Both paths read only via `Store.as_of` (never raw or canonical files) and call the same `f`. `offline` hands `f` all history visible at T; `online` hands it only the last `lookback_seconds`. Equality therefore checks the declared horizon, and `as_of` guarantees no future data. `runtime.configure(store)` selects the store (default `$EVAL_WS/data/canonical`, else the repo's).

## Features

| name | instrument | definition |
|---|---|---|
| `rv_rth_30m` v1 | `SPX` | Sum of squared 1-minute log returns of RTH (`session_phase == 'rth'`) bars labelled in `[T-31m, T]`. Only consecutive-minute pairs count; a missing minute drops that return. NaN if there is none. Bars become visible at open label + 61 s (ASSUMED vendor delay), so the window holds about 30 returns. |
| `vx_term_slope` v1 | `VX` | `VX.c.1.settle - VX.c.0.settle` (unadjusted, see `docs/infra/futures.md`) on the latest trade date with a visible Cboe row. NaN if either settle is null (no forward fill) or the two series end on different dates. |
| `days_to_next_fomc` v1 | `MACRO.FOMC` | `(event_ts - T)` in fractional calendar days for the earliest *scheduled* FOMC decision with `event_ts > T` among the `macro_events` rows visible at T (`docs/infra/store.md`, INFRA-A-000005). A decision dated D is on the calendar from D − 60 days 00:00 UTC (ASSUMED), so the value is NaN when the next meeting is more than 60 days out (e.g. after the cancelled March 2020 meeting). Unscheduled statements are ignored. `lookback_seconds` = 62 days covers every visible row with a future `event_ts`. |

| `vix_term_state` v1 | `VIX9D` (reads VIX9D and VIX3M) | `VIX9D.close / VIX3M.close` on the latest trade date with a visible VIX9D row; NaN if VIX3M has no row that date, a close is null or nothing is visible (VIX9D starts 2011-01-04). Both rows become visible at trade date 16:30 ET (ASSUMED, `cboe.index_history`). INFRA-A-000007. |
| `cftc_dealer_net_es` v1 | `CFTC.ES` | `dealer_positions_long_all - dealer_positions_short_all` (contracts) of the latest visible `positioning_weekly` report. A report with as-of Tuesday D is visible only from `ingest.cftc_release_ts(D)` (Friday 15:30 ET, next business day after a federal holiday, shutdown embargoes up to 82 days), so on a Wednesday the value is the previous week's. `lookback_seconds` = 100 days covers the longest embargo. INFRA-A-000007. |
| `spx_option_volume_total` v1 | `SPXO` (reads `options_daily`) | Sum of `volume` over every SPX/SPXW option contract with a row on the latest UTC date visible at T (a bar of date D is visible from D + 1 day 00:00:01 UTC, ASSUMED). The runtime passes only contracts expiring on or after T's date − 10 days; a contract that traded on the latest visible day (at most ~6 days before T) cannot have expired earlier, so nothing that contributes is dropped (checked against the all-contract sum). NaN before the first visible bar (2020-01-03 00:00:01). INFRA-A-000011. |

Undefined values are `float('nan')`; NaN != NaN under `==`, so a comparison must treat two NaNs as equal.

`vx_term_slope` fetches only the 4 contracts expiring on or after (T's date - 7 days). The result equals the difference of the full `continuous_series` (tested at 4 dates).

Tests: registry schema, hand-computed values, 1,000 offline/online samples (half in US trading hours), and a perturbation probe (a far-future row appended to a writable store copy leaves the output at T unchanged).

## Vol-agent L1 features (INFRA-A-000017, docs/architecture/09 §5 V1)

Code: `src/features/realised.py`, `src/features/har.py`, `src/features/implied.py`; runtime branches in `src/features/runtime.py` (`SPX_BAR_FIELDS`, `_spxw_contracts`). Tests: `tests/test_features_volreg.py`. Source list: `research/2026-11-15-vol-models/catalog.yaml` `features` (the twelve ranked L1 features; all now `registered`). `owner: volagent`, `version: 1`.

One implementation: `src/volagent/data.spx_session_stats` is `src.features.realised.session_stats`, and the vol-agent features `jump_share_22d`, `neg_semivar_share_5d`, `on_share_22d`, `skew_idx`, `r_on_d` (and the `rvtot` helpers) call the `src/features` reducers. The vol-agent matrix on the VOL-ML-001 base cache is identical before and after (3,584 x 45, exact equality), so the grid was not re-run. The registry value at T = `decision_ts(D)` (next session 09:30 ET) equals the vol-agent value of row D (60 random dates on the real store, 0 mismatches; synthetic-frame test).

Session rules for the SPX bar features: a session counts once complete at T (NY date before T's, or T >= 16:01:01 ET on its date) and only with >= 150 RTH bars (the vol-agent session calendar). Chain features use d* = the latest session whose 10:00 bar is visible (10:01:01 ET <= T). Rows outside `(T - lookback, T]`, and sessions dated on or before T - lookback's NY date (possibly cut), are ignored, so offline == online by construction.

| name | catalogue | inputs | lookback | definition (units) |
|---|---|---|---|---|
| `rs_neg_share_5d` | a5, rank 6 | `bars_1m` SPX close, session_phase | 14 d | sum RS- / sum RV over the last 5 complete sessions (dimensionless). = vol-agent `neg_semivar_share_5d`. |
| `jump_share_22d` | a2, rank 7 | same | 45 d | clip(1 - sum BV / sum RV, 0, 1) over 22 sessions. = vol-agent `jump_share_22d`. |
| `rq_ratio` | a9, rank 8 | same | 10 d | sqrt(RQ) / RV of the last complete session, RQ = (n/3) sum r^4 (BPQ 2016). |
| `overnight_share_22d` | a8, rank 10 | `bars_1m` SPX open, close, session_phase | 45 d | sum r_on^2 / sum (RV + r_on^2) over 22 sessions, r_on = ln(first RTH open / previous RTH close). = vol-agent `on_share_22d`. |
| `rv_1010_1d` | a1', (rank 5 input) | `bars_1m` SPX close, session_phase | 10 d | 10:00 -> 10:00 ET chain variance Y_{d*} (daily variance), F1-000002 rules: overnight gap = one return, missing 10:00 bar -> NaN for that window and the next, missing close -> gap from the last bar, early close unscaled. |
| `rv_1010_5d`, `rv_1010_22d` | a1' | same | 14 d / 45 d | strict means of the last 5 / 22 windows (NaN if any is NaN). |
| `rv_ratio_d_m` | a1', rank 5 | same | 45 d | ln rv_1010_1d - ln rv_1010_22d. |
| `har4_log_fc_1d` | b2, rank 2 | same | 1,600 d | rolling-1000 log-HAR4 forecast of Y_{d*+1}: OLS of ln Y_{s+1} on ln [Y, 5-mean, 22-mean, O] (lstsq, fixed order), exp(x'b + s^2/2) (daily variance). |
| `skew_index` | e7, rank 9 | `index_daily` SKEW close | 10 d | (SKEW - 100) / 10 of the latest SKEW row (16:30 ET rule). Same scale as vol-agent `skew_idx`. |
| `mfiv_h` | e3, rank 3 | `options_eod` SPXW bid, ask, strike, cp_flag | 10 d | ln annualised Cboe model-free variance of the next SPXW expiry after the latest visible chain date (next-UTC-day rule). |
| `vrp_gap_h` | e3 + e4 + b2, rank 1 | `options_eod` SPXW + `bars_1m` SPX | 1,600 d | mfiv_h - ln(252 x har4_log_fc_1d). |

Already registered and unchanged: `vix_term_state` (rank 4), `rv_rth_30m` (rank 11), `days_to_next_fomc` (rank 12).

Deviations from the catalogue proposals (all documented in the registry `output` text):

- `jump_share_22d` uses the vol-agent form clip(1 - sum BV / sum RV) rather than sum max(RV - BV, 0) / sum RV (one implementation, names stable).
- `overnight_share_22d` is SPX-only (first RTH open vs previous RTH close), as in the vol agent; the catalogue's ES1 night leg is not used, so there is no 2010-06-07 start.
- `skew_index` is rescaled (SKEW - 100) / 10 (the vol-agent scale), not the raw close.
- `har4_log_fc_1d` O_d is the point-in-time `rv_rth_30m` at 10:01:01 ET: 29 returns (bars 09:31-10:00). The F1 script passed the whole session to `rv_rth_30m`, which also counted the 10:00 -> 10:01 return (a one-bar look-ahead). Reproduction against the F1-000002 baseline: `docs/knowledge/F1/scripts/f1_000002_registered_repro_out.md`.
- `mfiv_h` horizon h = the next SPXW expiry after the chain date (MODEL-MAP §2.1 T1), r = 0 (no rate series before 2022-H2), tau on 365 calendar days. `vrp_gap_h` puts both legs on a 252-session year.

Cost under the judge's A12 (10,000 samples split over 18 features = 555 each, 4 shard processes, 900 s per process): measured warm per-call times are 0.05-0.25 s for the bar features (whole SPX history fetched offline), ~0.1-0.15 s for `har4_log_fc_1d` (vectorised chain; the F1 reference took 2.5-3 s), and 0.1-1 s for `mfiv_h` / `vrp_gap_h`, dominated by the first load of each `options_eod` series slice (one root-month, all columns, kept in the 3 GB slice cache). `_spxw_contracts` keeps the sorted SPXW listing per Store (the full `instruments()` listing costs ~0.5 s per call).

## F2-BASIS-FULL / F4 features (INFRA-A-000019)

Code: `src/features/basis.py`, `src/features/xasset.py`; runtime branches `BASIS_FEATURES` / `_basis_events` and `xasset_iv_gap` in `src/features/runtime.py`. Tests: `tests/test_features_basis.py`. K0 script: `scripts/infra_a_000019_basis_k0.py` → `docs/infra/features_basis_k0_out.md`. Source card: `research/2026-11-16-sweep-5/README.md` §b rank 1 and "Ordered INFRA-A ingests" item 2. Roll and expiry rules follow `docs/knowledge/F2/scripts/f2_000010_basis.py` (`front_next`: front = first ES quarterly with > 14 calendar days to expiry). The expiries come from `src.data.futures_calendar.es_expiry_calendar`, so holiday-adjusted expiries such as 2026-06-18 are handled. `owner: f2-basis`, `version: 1`. The registry now has 22 entries.

| name | instrument key | inputs | lookback | definition (units) |
|---|---|---|---|---|
| `es_basis_full_bpw` | `ES` | `bars_1m` SPX + `ES.F.<front>` close; `rates_daily` `RATES.USD.TBILL.3M`; `corporate_actions` `ETF.SPY` | 540 d | b^w = 1e4 [ln(F1/S) − r τ + q̂τ] / (τ_days/7), bp of spot per week |
| `es_calspread_minus_r_bpw` | `ES` | `bars_1m` SPX + `ES.F.<front>`, `ES.F.<next>`; `rates_daily` 3M bill | 25 d | c^w = 1e4 · 7/365 · [(ln F2 − ln F1)/((E2 − E1)/365) − r], bp per week (reduced form: no q̂ differential) |
| `es_basis_full_bpw_chg4` | `ES` | as `es_basis_full_bpw` | 580 d | b^w(d) − b^w(d4), d4 = latest SPX-15:59 session on or before d − 28 days (d − d4 ≤ 38 days) |
| `xasset_iv_gap` | `VIX` | `index_daily` VIX, OVX, GVZ, VXTLT, VXEEM close | 10 d | ln VIX − mean(ln OVX, ln GVZ, ln VXTLT, ln VXEEM) on the latest VIX date; all four receivers must have a row that date (VXEEM starts 2011-03-16; VXFXI is not used) |

Rules shared by the three basis features:

- **Session d.** d is the latest NY date whose SPX bar labelled exactly 15:59 ET is visible at T (bar + 61 s, ASSUMED). The value is NaN if d is more than 10 days before T's NY date. Both legs come from the same minute: F1 (and F2) are the `ES.F.<expiry>` bars labelled 15:59 ET on d. If that bar is missing the value is NaN; there is no other minute and no earlier day. Half days have no 15:59 bar and are skipped. Because the value depends on d only, it is stable from d 16:00:01 ET until the next session's bar.
- **τ.** τ = calendar days from d to E1 (the front expiry, > 14), /365 for years and /7 for weeks.
- **r.** r is the continuously compounded 3-month bill rate, from `RATES.USD.TBILL.3M` (FRED H.15 secondary market, bank discount): P = 1 − d·91/360, r = −ln P · 365/91. The row used is the last one visible at the 15:59 bar's visibility time. A FRED row of date D becomes visible the next federal business day at 16:15 ET (INFRA-A-000015, ASSUMED), so this is normally d − 1's rate, and it stays so even when T is later. The value is NaN if the row is dated more than 10 days before d.
  - Why TBILL.3M and not CMT 3M: the card names the T-bill on its discount basis, and the bill quote is the money-market rate a futures dealer finances at. CMT 3M is a bond-equivalent par yield read off a fitted curve. Both cover 2010-2025.
  - Deviation from the README: the README interpolates between the 4-week and 13-week bills. The brief says "the 3-month T-bill", and the brief is followed. The front τ is 15-112 days, so the 3M tenor is the closer single tenor.
- **q̂ (coordinator ruling: SPY only, no Shiller).** The dividends expected in (d, E1], in SPX points, are taken as 10 × the SPY distributions of the same window one year earlier, (d − 365, E1 − 365]. Then q̂τ = −ln(1 − Div/S). Only distributions with ex-dates before d − 250 days are involved, so every input is visible at d.
  - **Deviation (decided and recorded):** each SPY distribution is *accrued* uniformly over its own quarter, (previous ex-date, ex-date], and the window takes the accrued share. The value is NaN if the window is not fully covered.
  - Why: the literal reading ("distributions with ex-dates in the window") counts either 0 or 1 whole quarterly distribution. Which one depends on whether last year's third Friday falls one day inside or outside E1 − 365. SPY goes ex on the quarterly expiry Friday, and E1 − 365 is a Thursday, or a Wednesday after a leap day.
  - Effect of the literal reading: b^w jumps by up to ~20 bp/week when τ is short. Its weekly sd is 3.0 vs 0.98 bp/week on 2014-01..2025-06 and its mean is −1.5 bp/week. The literal form is kept as `div_points(..., mode="exdate")` for the K0 comparison only.
  - SPY's quarterly distribution passes through the constituents' dividends that went ex during the preceding quarter, which is why accrual over the quarter is the matching timing.

**Cost under A12.** Measured warm per-call times are about 0.06-0.11 s offline or online. The runtime keeps only the columns the functions read before its single concat; the wide bitemporal frame cost 0.2-0.27 s per call. The judge's 10,000-sample A12 now gives 454 samples to each of 22 features.

### K0 facts (Store.as_of, as of 2025-06-30 23:59:59 UTC; weekly D = last NYSE session of the week; full output `docs/infra/features_basis_k0_out.md`)

No strategy, no payoff, no verdict.

- **Coverage of the strict 15:59 ET bars on weekly D.**
  - 2010-06..2023-12: 708 weeks. SPX 0.976, ES front 0.975, b^w defined 0.975. 17 of the 18 misses are half days (Thanksgiving Friday, Christmas Eve, Jul 3) and 1 is a missing ES bar.
  - 2010-06..2025-06: 787 weeks, b^w defined 0.976.
  - 2014-01..2025-06: b^w defined 0.975.
  - The card's ≥ 0.95 line holds for b^w.
  - **c^w (next contract at the same minute) is defined on only 0.76 of weeks** (0.78 on 2014-25). It is 0.31 when the front has 91-120 days left, i.e. the 2-3 weeks after each roll, when the deferred contract rarely trades at 15:59. This is recorded as measured: the feature is strict by design (no stale back-month price). A G1 reading would need a coverage ruling.
- **Persistence (AR(1) of weekly b^w).**

  | window | AR(1) |
  |---|---|
  | 2010-06..2023-12 | **0.378** |
  | 2014-01..2023-12 | **0.377** |
  | 2014-01..2025-06 | **0.436** |
  | 2010-06..2025-06 | 0.431 |
  | 2024-01..2025-06 | 0.619 |

  F2-000010's EOD option basis had 0.03. The level form (bp of spot) has AR(1) 0.642 on 2014-25. c^w is far more persistent, at 0.84-0.88.
- **Distribution.** Weekly b^w on 2014-01..2025-06 has mean +0.06 and sd 0.98 bp/week. 2024 has mean +0.87, the richest year in the sample, consistent in sign with the CME roll-financing reports cited in the card.
- **corr(b^w, c^w), weekly.**

  | window | corr | n |
  |---|---|---|
  | 2010-06..2023-12 | 0.13 | 537 |
  | 2014-01..2023-12 | 0.09 | 409 |
  | 2014-01..2025-06 | 0.16 | 468 |
  | 2010-06..2025-06 | 0.19 | 596 |

  The reduced-form spread is mostly the q term that b^w removes, so the two are not interchangeable.
- **4-week change.** On 2014-25 its sd is 1.21 bp/week and its AR(1) is 0.29.
- **Literal ex-date variant (diagnostic).** Its AR(1) is 0.69-0.75, higher than the registered form. That persistence is most likely the calendar artefact: a fixed 0 or 1 quarter counted while τ shrinks makes a within-cycle sawtooth. It is not basis persistence.
- **Registry check.** `runtime.offline` at D 16:00:01 ET equals the panel value on 40/40 random weeks, for both b^w and c^w.

## T1 forward-variance features (INFRA-A-000020)

Code: `src/features/fwdvar.py`; runtime loader `fwdvar_events` / `_spx_option_ids` and the `FWDVAR_FEATURES` branch in `src/features/runtime.py`. Tests: `tests/test_features_fwdvar.py` (the reconciliation test was committed first, failing). K0 script: `scripts/infra_a_000020_fwdvar_k0.py` → `docs/infra/features_fwdvar_k0_out.md`. Source: `research/2026-11-21-refocus/trials/T1-vx-vs-options-forward-rv.md` §Signal steps 1-3 and §Universe; the Cboe VIX formula is `src.features.implied.model_free_variance` (R-Events-002), reused unchanged. Under H2's transitional rule (`rsi/HARNESS_REVISIONS.md` §H2) T1 registers under `F3_carry_vx` with subfamily `F5_relative_value`; B3 requires its signal to be a registered feature read through ctx. These two entries are that signal only: no strategy, no payoff, no verdict, no z-score (the strategy keeps its own expanding z). `owner: f5-relative-value`, `version: 1`. The registry now has 24 entries.

| name | instrument key | inputs | lookback | definition (units) |
|---|---|---|---|---|
| `vx_fwdvar_dev_front` | `VX` | `options_eod` SPX + SPXW bid, ask, strike, cp_flag; `futures_daily` `VX.F.<expiry>` settle (Cboe); `rates_daily` `RATES.USD.BILL.4W.BDR`, `RATES.USD.BILL.13W.BDR` | 20 d | settle_front(D) − 100·√FwdVar over [T_front 09:30 ET, (T_front + 30 d) 09:30 ET], annualised VIX points |
| `vx_fwdvar_dev_second` | `VX` | the same | 20 d | the same for the monthly VX contract after the front |

Definition (the coordinator's, INFRA-A-000020 brief; every further ruling is listed below):

- **D.** D_opt = the latest `options_eod` quote date visible at T within 10 days (row of quote date D usable iff D + 1 day 00:00:01 UTC ≤ T, ASSUMED, `optionsdx.options_eod`); D_vx = the latest Cboe `futures_daily` VX.F row date visible at T within 10 days (usable iff next calendar day 08:00 America/Chicago ≤ T, ASSUMED, `cboe.vx_contracts`). The value is defined only when D_opt = D_vx =: D, else NaN. The spec's "computed at the D 20:00:01 ET availability of the D chain" would pair the D chain with settle(D), which is not visible until D+1 08:00 CT (a look-ahead); at T1's Monday 09:31 ET decision both are Friday's rows. Between the chain's 00:00:01 UTC and the VX row's 08:00 CT availability the two dates differ and the value is NaN (about half of the judge's uniformly drawn T; `defined` in A12 counts the rest).
- **Designation on D.** front = the monthly VX expiry T_n > D with the smallest T_n that has ≥ 7 NYSE sessions in (D, T_n], else the next monthly; second = the monthly after the front. Expiries from `sessions.vx_expiry` (rule + holiday calendar), sessions from `sessions.trading_days("SPX", …)`; no data enters the designation. settle_n(D) = that contract's Cboe `settle` on D; null or 0 → NaN, never the close (settle is null before 2013-05-20).
- **Chain on D.** SPX (AM monthly) and SPXW root rows of quote date D; mid = (bid + ask)/2 where bid > 0 and ask ≥ bid; a duplicated (contract, D) prefers `optionsdx.options_eod`, then the lowest `source_seq`; expiry and root from the id. Per expiry E with ≥ 1 NYSE session in (D, E]: σ²(E) = `model_free_variance` (forward from put-call parity at min |C − P|, K0 = largest strike ≤ F, OTM walk stopped after two consecutive zero bids), τ(E) in 365-day years from D 16:00 ET (the vendor snapshot) to the settlement instant, w(E) = σ²τ.
- **FwdVar.** [w(τ₂) − w(τ₁)] / (τ₂ − τ₁) with τ₁ = T_n 09:30 ET (the VX final settlement instant) and τ₂ = (T_n + 30 d) 09:30 ET (the Cboe VX rule: the following SPX AM monthly expiration, so the second bracket is normally the exact node). w(τᵢ) is the node's own w when a valid node sits at τᵢ, else linear in total variance between the nearest valid nodes below and above, both within 10 calendar days. NaN when a bracket is missing or FwdVar ≤ 0.
- **Purity.** Every row filter restates visibility (event_time ≤ T, available_ts ≤ T) and the 20-day lookback, so offline = online bit for bit; no file, no Store call inside the functions; the per-(frame, T) parse is cached by the frame's identity, checked through a weak reference (never a file).

Rulings made in this trial (beyond the definition above):

1. **Rate ids.** The brief names `RATES.USD.TBILL.4W` / `3M` with "usable iff its date 18:00 America/New_York ≤ T, treasury.bill_rates ASSUMED". Those ids are FRED H.15 rows (visible the next federal business day 16:15 ET, INFRA-A-000015); the availability sentence describes the Treasury file. The Treasury ids `RATES.USD.BILL.4W.BDR` (τ ≤ 45 d) and `RATES.USD.BILL.13W.BDR` (else) are used, so the sentence holds as written and D's own rate (visible D 18:00 ET) is already known when D's VX row becomes visible (D+1 08:00 CT). The row used is the latest dated ≤ D within 10 days of D among the rows visible at T, so the value is a function of D alone. No rate → the node is invalid (r = 0 is not substituted).
2. **Rate convention.** Bank discount → continuous: P = 1 − d/100 · n/360, r = −ln(P) · 365/n, n = 28 (4-week) or 91 (13-week). r enters exactly as the Cboe formula's e^{Rτ}: F = K* + e^{rτ}(C − P) and Q(K)·e^{rτ}, implemented by scaling the mids by e^{rτ} before `model_free_variance` (which is otherwise unchanged; its r = 0 was a 2022-H2 limitation). τ for the rate choice is the node's own τ.
3. **AM / PM clock.** The root decides the settlement instant: SPX → 09:30 ET on E (AM, the SOQ), SPXW → 16:00 ET on E (PM). The vendor `settlement_time` column is not read (the store infers the root from the expiration calendar, INFRA-A-000014). An SPX AM and an SPXW PM expiry on the same date are two nodes 6.5 h apart.
4. **Invalid nodes are dropped.** A node whose strip is not computable (fewer than 2 OTM puts or 2 OTM calls after the zero-bid walk, hence fewer than 4 OTM quotes; no forward; σ² ≤ 0; no rate) is removed from the chain before the bracket search, so a thin exact node falls back to its neighbours within 10 days and NaN results only when no valid bracket exists.
5. **Exactness.** All instants are integer epoch seconds (`fwdvar.wall_sec`), so "τᵢ is itself an expiry" is an exact integer comparison; the snapshot instant itself carries w = 0 (used only by the reconciliation helper `strip_forward_variance`, whose window starts at D 16:00 ET).
6. **Fetch window (metadata narrowing).** The brief's declaration pattern "contracts expiring in [D, D + 75 days]" does not reach `_second` (its τ₂ is up to ~108 days out) and 4-5 expiry months per call cost ~0.1-0.25 s per series slice under the judge's random-T A12. The runtime instead reads the Cboe VX rows first (cheap), designates T_n on the latest visible VX date and fetches only the SPX / SPXW contracts expiring in [T_n − 10 d, T_n + 10 d] ∪ [T_n + 20 d, T_n + 40 d]: every node the 10-day bracket rule can use lies inside, so the value equals the whole-chain value bit for bit (`test_runtime_window_equals_the_full_chain`, three dates × two features against a 140-day window). No VX row within 10 days → no option read (the value is NaN either way).
7. **Lookback.** 20 days (`fwdvar.LOOKBACK`): D within 10 days of T, the rate row within 10 days of D.
8. **Cache key.** (id(frame), T) with a weak reference to the frame; at most 8 entries. The two features called on one frame at one T share the parse; a new frame (every runtime call) parses again (~0.05 s).

Reconciliation (committed first, `test_strip_reproduces_vix_close`): on 40 of the ~120 VX final settlement dates 2014-2023 (seed 20261121) the strip's 30-day forward variance over [D 16:00 ET, + 30 d] (steps 3-5, w(0) = 0) vs the `index_daily` VIX close of D: all 40 defined, median |100√FwdVar − VIX| / VIX = **0.0041**, p90 = **0.0195**, max 0.0277 (2021-08-18). The 16:00 snapshot vs the 16:15 VIX close and Cboe's 23-37-day term selection explain the residual; nothing was loosened (thresholds 3 % / 8 %).

Cost under the judge's A12 (10,000 samples over 24 features = 416 each, 4 shards, 900 s per shard; the last shard holds `vix_term_state, vrp_gap_h, vx_fwdvar_dev_front, vx_fwdvar_dev_second, vx_term_slope, xasset_iv_gap`): measured on 100 random T over the `options_eod` span with a fresh 3 GB store cache, offline + online per sample: front 0.35 s mean (p50 0.24, p90 0.75), second 0.25 s (p50 0.24, p90 0.52) → ≈ 150 + 105 s per 416; `vrp_gap_h` 0.61 s mean → ≈ 250 s. Warm per call ≈ 0.12-0.15 s (fetch ≈ 0.05-0.07 s, parse ≈ 0.05 s, 3 strips ≈ 0.07 s with cProfile on). Samples before 2013-01 (no VX rows) and the D_opt ≠ D_vx hours cost nothing beyond the VX read.

### K0 facts (Store.as_of through the runtime; weekly D = last NYSE session of the ISO week, evaluated at D + 1 day 15:00 UTC; full output `docs/infra/features_fwdvar_k0_out.md`, weekly / daily values in the two CSVs next to it)

No strategy, no payoff, no verdict; the ES-move asynchrony line is the strategy's K0 (it needs ES bars) and is not computed here.

- **Weekly coverage of a valid value.**

  | window | weeks | `_front` valid | share | `_second` valid | share |
  |---|---|---|---|---|---|
  | 2013-05-20..2017-12-31 (the spec's K0 window, asks ≥ 0.90) | 241 | 237 | **0.983** | 200 | 0.830 |
  | 2013-05-20..2023-12-29 | 554 | 542 | **0.978** | 467 | 0.843 |
  | 2018-01-01..2023-12-29 | 313 | 305 | 0.974 | 267 | 0.853 |

  The `_second` gaps are the chain's listing horizon: its τ₁ bracket needs an expiry within 10 days of a Wednesday 5-10 weeks out, and the vendor chain carries SPXW weeklies only a few weeks ahead in 2013-2014 (4 valid weeks in 2013, 40 of 52 in 2014) and again fewer deferred weeklies in 2020-2022 (39-43 of 52). The `_front` misses (24 of the first 469 sessions, e.g. 2013-07-09..17 and 2013-10-08..14) are the weeks just before a VX expiry when the designation rolls to the next monthly and the bracket around that T_n is not yet listed.
- **Persistence (AR(1) of the weekly dev, consecutive valid pairs).**

  | window | `_front` | pairs | `_second` | pairs |
  |---|---|---|---|---|
  | 2013-05..2017-12 (the spec asks ≥ 0.5) | **0.299** | 232 | 0.545 | 187 |
  | 2013-05-20..2023-12-29 | **0.518** | 530 | 0.610 | 424 |
  | 2018-01..2023-12 | 0.522 | 297 | 0.637 | 236 |

- **Level.** Weekly `_front` dev has mean −0.76 and sd 0.91 VIX points on 2013-2023 (−0.42 / 0.70 on 2013-2017); `_second` −1.41 / 1.03. The sign is the Jensen direction of the mechanism (the future sits below the root of the forward variance); per-year means run from −0.05 (2014) to −1.79 (2020) for the front.
- **Tradable start (250-session history of valid dev, the strategy's expanding z).** `_front`: the 250th valid session is **2014-06-17** (445 valid of the first 469 sessions from 2013-05-20); `_second`: **2015-03-30**.
- **Reconciliation** (above): 40 settlement dates, median 0.0041, p90 0.0195, max 0.0277.

Gate: dev judge A (judge 88815d2, `--allow-unverified --parallel 1`, worktree octopus at f13d3a5, snapshot 0cd7bc2c) **14/14 PASS**; A12 PASS 399.5 s / 5,160 MB: 9,984 samples over 24 features, 0 mismatches, 0 perturbation changes, defined `vx_fwdvar_dev_front` 204 / 416 and `vx_fwdvar_dev_second` 169 / 416 (the rest are the pre-2013 and the D_opt ≠ D_vx hours); A14 PASS 372.7 s (1,626 tests, 95.1 % coverage; its 8,801 MB peak is the known over-budget warning). Archive `docs/audits/gates/2026-11-21_INFRA-A-000020_A_dev-88815d2.*`. The run's wall clock spans a 20-hour machine suspend (started 2026-11-21 08:56 UTC, finished 2026-11-22 05:30 UTC); every per-check elapsed is process time and under its cap. The frozen A gate is the coordinator's.
