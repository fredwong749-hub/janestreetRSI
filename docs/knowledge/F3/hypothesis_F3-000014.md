# Hypothesis card F3-000014 — VVIX (vol-of-vol) state → next-week same-contract VX return, STAGE 1 ONLY (a regression; no book)

**R1 card. Committed before any number is computed from the store for this card (Red Team P3 rule).** Task RSI-PANEL-007
(Phase 2 panel, run_e17ea14a45fa); no ledger slot, no score, no engine, no evaluator. Source card:
`research/2026-11-15-sweep-4/README.md` POOL-READY-ON-OWNED-DATA rank 4 (placeholder F3-OPT-L, pool row M5); source notes
`R-Papers-028-park-vvix-tail-hedge-returns.md` (PRIMARY) and `R-Papers-029-yoon-ruan-zhang-vix-option-iv-slope.md`
(PRIMARY, abstract only, sign NOT read). Everything from "The 8 fields" on is fixed at this commit; the Critic's R2 KILL
rules follow in their own commit (`debate_2026-11-15_F3-000014.md`); the R3 scripts are written only after both. Every
later number is a `Store.as_of` stand-in (main-checkout canonical store, snapshot expected `20163b17…`, as-of ≤ 2025-06-30
23:59:59 UTC) and UNVALIDATED (CLAUDE.md rule 6).

## Data facts this card relies on (from `DATA.md` / `docs/infra/store.md`, not re-derived)

- `index_daily` `VVIX`: Cboe VVIX history, close-only, stored as flat OHLC rows, 2006-03-06 on (store.md §INFRA-A-000007
  table row; DATA.md `cboe_indices`). `available_ts` = trade date 16:30 ET (A13 ASSUMED, same as VIX).
- `index_daily` `VIX`: Cboe VIX close, 1990 on. It carries rows on some 2022–23 exchange holidays (recorded by the
  F3-000012 Lead, `debate_2026-11-15_F3-000012.md` R3 ruling (ii)) → **the calendar of this card is the VX settle dates**,
  never the VIX dates.
- `futures_daily` `VX.F.<expiry>` (Cboe per contract): settle owned from 2013-05-20 (null before; project A8/A9 notes,
  `f3_000002_counterexample.py` START). Roll rule: a contract leaves the eligible set ON its expiry date (`f3_lib.vx_panel`).
- `bars_1m` `ES.c.0` RTH, aggregated to daily open/close by `f3_000002_counterexample.es_daily` (reused, cited).
- `options_eod` `VIXO.VIX.<expiry>.<C|P>.<strike>`: OptionsDX 16:00 ET snapshot, 2010-01..2023-12, bid/ask/IV
  (store.md §INFRA-A-000014; used for the secondary IV-slope line only).

## Reopen conditions this card answers (quoted verbatim from the failure library)

| record | clause (verbatim, abridged with "…" only) | how this card meets it (Stage 1 only) |
|---|---|---|
| `killed/F3-000003.md` (c) | "AND (c) for the one-sided form, a sourced answer to the non-spike drawdown (short through 2021-09..2022-03 at premium +0.8..+3.2) and the 3.35x in-market tail that is not a band change (b_on 0.5 / 2.0 fail the same lines) and not a VIX-level switch (V6/V7)." | Not answered by this card; it is the condition a Stage-2 book must meet. Stage 1 PRODUCES the evidence the clause asks for: the state on the four spike dates and over 2021-09-02..2022-03-07 (exact_change 6). The state is not a VIX level (VIX enters as a control) and not a band on P. |
| `killed/F3-000003.md` (a) | "(a) the forecast of VIX at expiry is NOT the univariate ln-VIX projection …: a pre-registered single specification using more than the VIX (the VX curve, realised variance, or the CFTC TFF hedging-demand series the mechanism names) that reaches HAC t >= 2 … BEFORE a book is built" | Single pre-registered specification using more than the VIX (VVIX, from the VIX-option surface); tested at HAC t before any book. |
| `killed/F3-000004.md` | "… AND the book is not a daily D+2 mark on a to-expiry signal (…). The encompassing line (HAC t >= 2 vs B1 on 2014-25 and full) and the 5-day line (t <= -2) stay the Stage-1 bar." | The signal is a 1-week horizon state (Park's horizon), not a to-expiry forecast, and the target IS the 5-day path (settle D+1 → D+6). The encompassing line vs B1 is adopted as S1-b verbatim. No implied term structure and no realised-variance regressor is used. |
| `killed/F3-000002.md` | "… the premium is mostly equity beta: weekly regression of a 1-lot short-VX PnL on the ES contract's PnL, 632 weeks: beta-hat 0.41 contracts per lot, rho 0.73, alpha-hat $2.4k/yr per lot against $10.7k gross …" | A beta line is pre-registered (exact_change 7): the state's loading on the next-week ES return and the VVIX coefficient on the ES-hedged VX return. If the state only times equity beta it is F3-000002's death and this card says so. |

**Difference from F3-000002 / F3-000003 / F3-000004.** Those cards used the VX curve or a VIX projection as the state.
This card's state is **vol-of-vol from the VIX-option surface** (VVIX = the VIX-of-VIX, Cboe's 30-day model-free implied
vol of VIX options), with a **sourced sign** (Park 2015: high VVIX ⇒ lower next-1-to-20-day returns to tail hedges), with
**ln VIX and P_B1 (the F3-000003 premium) as controls**, and the claim is on the **long-VX side**: the expected return of a
long VX position (a tail hedge) is LOWER when VVIX is high, i.e. the VVIX coefficient is negative.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F3-000014 (sweep placeholder F3-OPT-L)

**mechanism (PRIMARY sources only):** High vol-of-vol makes tail hedges dear: a one-sd rise in VVIX lowers the next day's
residual return of OTM S&P 500 puts by 1.32–2.19 % (NW t −4.48..−5.54) and of OTM VIX calls by 0.68–1.01 % (t
−3.55..−4.44), predictability lasting to 3–4 weeks, 2006-05..2012-01 daily (Park 2015, JFM 26; FEDS 2013-54 text;
R-Papers-028, PRIMARY, working-paper numbers; the returns are residual returns from in-sample regressions, not a
tradable P&L — the dollar size is NOT usable, the SIGN is). A long VX future is a tail hedge (it gains in VIX spikes);
by the same pricing argument the buyer of that hedge pays more when VVIX is high, so the long-VX next-week return should
fall in VVIX holding the VIX level and the VX premium fixed. Who pays: hedgers who buy VX / VIX calls when vol-of-vol is
high; who is paid: the liquidity provider short VX. Out of sample: the owned window 2013-05..2025-06 is after Park's
sample ends (2012-01). **Secondary state, no sign claimed:** the VIX-option IV slope predicts VX returns 1 day–1 month
(Yoon–Ruan–Zhang 2022, R-Papers-029, PRIMARY abstract only — the SIGN, sample and slope definition were NOT read: Wiley
bot wall); it is reported two-sided as a descriptive line and carries no verdict.

**exact_change (single logical change: a Stage-1 regression; every constant fixed now):**

1. *Calendar.* Days = the VX settle dates: dates on which `futures_daily` holds ≥ 1 Cboe `VX.F.*` row with a non-null
   settle, from 2013-05-20 to the last such date ≤ 2025-06-30. Sessions are counted on this calendar only.
2. *Decision dates (weekly, non-overlapping).* D = the last VX session of each ISO calendar week. Needed at D: VVIX_D and
   VIX_D (`index_daily` close dated D; no forward fill — a missing value drops the week) and the held contract's settle_D.
3. *Held contract and target.* At D, C = the nearest `VX.F.<T>` with ≥ 10 sessions in (D+1, T] (the F3-000002/3 MIN_TD
   rule, counted from the entry session). Entry session D+1 and exit session D+6 = the 1st and 6th VX sessions after D
   (the engine's availability rule: a state known after the close of D acts at the next session; settle-to-settle).
   **Target y = (settle_{D+6}(C) − settle_{D+1}(C)) / settle_{D+1}(C)**, the long-VX same-contract return (no roll
   inside the window by construction). Secondary target: the same in VX points. Missing settle on D+1 or D+6 → week dropped.
4. *Regressors at D.* VVIX_D (index points; the coefficient is also reported per one full-sample sd); ln VIX_D;
   **P_D = settle_D(C) − E_D[VIX_T(C)]**, the F3-000003 B1 projection premium of the held contract, computed by
   `f3_000003_premium.vix_forecasts` / `expected_vix` / `horizon` unchanged (expanding OLS of ln VIX_{t+h} on ln VIX_t
   from 1990, ≥ 1000 pairs, lognormal correction; reused and cited, not re-implemented).
5. *Main regression (S1-a object).* y_w = a + b_VVIX·VVIX_D + b_V·ln VIX_D + b_P·P_D + e, OLS, Newey–West t with 4 lags
   (weekly, non-overlapping). Samples: **A = D in 2013-05-20..2023-12-31**, **B = D in 2016-01-01..2023-12-31** (both
   binding); **C = D in 2013-05-20..2025-06 with D+6 ≤ the last VX date** (reported). Claim: b_VVIX < 0.
6. *Stress table (F3-000003 (c) evidence).* VVIX_D, VIX_D, P_D and the Critic's gate on 2018-02-01, 2020-02-21,
   2020-02-24, 2024-08-02, 2025-04-03 (each a VX session; if not, the last VX session before it), and over
   2021-09-02..2022-03-07 (daily share of sessions on which the gate says "short VX", mean VVIX).
7. *Beta line.* The same regressors on the next-week ES return over the same entry/exit sessions (ES.c.0 RTH close at
   D+1 → close at D+6, roll-day pnl as in `es_daily`), and on the ES-hedged VX return (definition in R2).
8. *Secondary IV-slope line (descriptive, no verdict, run only if `options_eod` VIXO.VIX reads cost < 2 min).* At D in
   2013-05..2023-12: front monthly VIX-root expiry with ≥ 10 sessions to expiry; F = parity forward (F3-000012 exact_change
   2 rule); slope = OLS slope of the vendor IV on ln(K/F) over OTM options (puts K < F, calls K ≥ F) with bid > 0 and
   ask > 0 and 0.80 ≤ K/F ≤ 1.50, ≥ 4 strikes. Reported: its coefficient beside the main regressors, two-sided t.
9. *Grid:* none. One state, one target, one horizon, one contract rule.

**expected_rubric_move:** none (Stage 1 is not a trial). If Stage 1 passes, a Stage-2 VX book card is written for the
next panel (the F3 carry family's D9 tail-hedge problem, F3-000002 V1–V8 lines). Proposer's expectation (UNVERIFIED):
b_VVIX negative on A; the main risk named by the Proposer is that VVIX is high exactly when the VIX is about to spike
(VVIX rises with the VIX into stress), so a gate on it shorts into spikes — F3-000004's death — which is what S1-c tests.

**falsification:** the Critic's pre-committed KILL rules (R2) applied verbatim by `scripts/f3_000014_*.py` (`Store.as_of`
only). Proposer's own pre-commitment: KILL if b_VVIX has NW t > −2 on sample B (the post-2016 sample).

**cost_version:** costs-1.3.0 (`configs/costs.yaml`), VX numbers ASSUMED; not used in Stage 1 (no book). Sourced CFE VX
fees (R-Costs-007, 1.40–1.51 USD per side) are the sensitivity a Stage-2 card must carry.

**budget:** 1 (Stage 1, this panel, 0 scored trials). 0 spent.

**prior_art:** nearest killed ids **F3-000003**, **F3-000004**, **F3-000002** (and F3-000001, F3-000012).

- F3-000003 (c), verbatim: "AND (c) for the one-sided form, a sourced answer to the non-spike drawdown (short through
  2021-09..2022-03 at premium +0.8..+3.2) and the 3.35x in-market tail that is not a band change (b_on 0.5 / 2.0 fail the
  same lines) and not a VIX-level switch (V6/V7)."
- F3-000004's encompassing bar, verbatim: "The encompassing line (HAC t >= 2 vs B1 on 2014-25 and full) and the 5-day line
  (t <= -2) stay the Stage-1 bar."
- F3-000002 closure, verbatim: "Every ES beta-hedged book has gross SR 0.0-0.4 and net <= 0.28 because the premium is
  mostly equity beta".

Difference: a state from the **VIX-option surface** (vol-of-vol), with a **PRIMARY-sourced sign** (Park), the **VIX level
and P_B1 as controls** (so it is neither a VIX switch nor the F3-000003 premium), a **1-week target on the long-VX
side** (not to-expiry), and a pre-registered beta line against F3-000002's cause. F3-000001 (term-structure slope) and
F3-000004 (implied term structure) are not used as regressors. F3-000012 traded VIX options; this card only reads the
option surface (VVIX) as a state for the VX future.

## Sources

- [R-Papers-028] Park, Y.-H. (2015), JFM 26, 38–63; FEDS 2013-54 text read — PRIMARY (working-paper numbers; residual
  returns; sign usable, size not).
- [R-Papers-029] Yoon, Ruan & Zhang (2022), JFM 42(6), 1002–1038 — PRIMARY abstract only; sign UNVERIFIED (仅背景).
- Project records: `killed/F3-000002.md`, `killed/F3-000003.md`, `killed/F3-000004.md`, `killed/F3-000012.md`,
  `scripts/f3_000003_premium.py` (B1 projection), `scripts/f3_000002_counterexample.py` (es_daily, MIN_TD),
  `scripts/f3_lib.py`, `DATA.md` (cboe_indices), `docs/infra/store.md` (index_daily, §INFRA-A-000014), sweep-4 README M5 /
  rank 4.

## Implementation plan

None at Stage 1. If Stage 1 passes, the Stage-2 card proposal is written in the debate file (R5).
