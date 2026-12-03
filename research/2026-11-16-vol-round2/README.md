# VOL-RESEARCH-002: round-2 study spec. Payoff / execution rule is the single variable; the model is frozen

> **Researcher deliverable (docs/07 §4). NOT a trial, no ledger slot, no data read.** No file under `~/quant/data`, `data/`,
> `holdout/`, `lockbox/` and no parquet was opened. Every number below comes from one of three places: the committed round-1
> outputs (`research/2026-11-15-vol-agent/summary.md`, `heatmap.json`), `configs/costs.yaml` costs-1.4.0, or killed cards.
> Each number carries a grade. Every PnL is UNVALIDATED (CLAUDE.md rule 6). Run run_e17ea14a45fa, task VOL-RESEARCH-002.

Grades used: **MEASURED-R1** = a number printed by the round-1 run. **CONFIG** = read from `configs/costs.yaml` or `src/volagent/payoffs.py`.
**DERIVED** = arithmetic on those two, with the assumption stated. **PRIMARY** / **SECONDARY** = R-notes in this folder or
earlier sweeps. **CARD** = a killed-card clause, quoted.

**KPI line.** Clauses this round touches:
* F3-000005 own-strike premium line, reported on 2020-23 and 2022-23 only;
* F3-000009 m0 ≥ 3 and DD10 ≤ 15 %;
* F3-000006r hedge-rule wording ("any ES delta hedge at the daily close");
* F3-000012 hedge-rule lesson: report the hedge leg separately;
* F1-000003 base edge, already met by P1.

Clauses it **cannot reopen**:
* F3-000005: its 2024-25 leg is not in the owned EOD data, so the clause's "2020-25 AND 2022-25" samples cannot be met.
* F3-000006 / 000006r: wing strips, a different object.
* F3-000012: VIX options.
* F3-000013 / F3-000011: SPXW short-dated objects.
* Nothing in this round can produce a scorable PnL. The outputs are EXPLORATION and can serve only to choose one spec to
  pre-register.

---

## 1. Cost anatomy of P1 (round-1 outputs only)

P1 is a short SPX-root ATM straddle: the smallest expiry with DTE ≥ 35 calendar days, strike nearest the parity forward.
It is entered at the next session's 16:00 snapshot, bought back after 22 sessions, and delta-hedged with ES at every
snapshot. One lot = one straddle. 3,386 overlapping daily entries, 2010-2023.

### 1.1 What round 1 actually printed

| quantity | value | grade |
|---|---|---|
| mean gross per trade (short, mids, 0×) | **635.40 USD** | MEASURED-R1 (`heatmap.json` P1 `short_0x.mean_usd`) |
| mean net at 1× | 169.32 USD | MEASURED-R1 |
| mean cost per trade at 1× = gross − net | **466.08 USD = 73.4 % of gross** | DERIVED (exact; the 2× line −296.76 = 635.40 − 2 × 466.08 confirms it) |
| SR 0× / 1× / 2× (always short) | 1.2164 / 0.3187 / −0.547 | MEASURED-R1 |
| m0 = gross / cost | **1.36** | DERIVED |
| cost share by era ≈ 1 − SR1×/SR0× (assumes the per-trade cost is roughly constant inside the era, so the dispersion is unchanged) | whole 0.74 · 2011-23 0.73 · **post-2016 0.57** · 2020 0.41 · 2022: gross ≈ 0 (SR0× 0.04) | DERIVED from MEASURED-R1 era rows |

Pre-2016 is where the cost bites. The post-2016 share is 0.57 and the whole-sample share is 0.74, so 2010-15 must sit
near or above 0.9. This matches the F3-000011 measurement on SPXW quotes (CARD-evidence `f3_000011_calendar_out.md`): the
quoted round-trip c₁ was **21.5 bp of the index on 2010-15 vs 6.3 bp on 2016-23**.

### 1.2 Decomposition (the summary does not print it, so it is reconstructed)

The cost formula in `payoffs.p1_straddle` (CONFIG) is:

    cost = 100 × (half_call_entry + half_put_entry + half_call_exit + half_put_exit)   # 4 option half spreads
         + 4 × 1.53                                                                  # option fees: 0.83 exch + 0.05 OCC + 0.65 broker per side
         + ES_contracts_traded × 11.705                                              # 0.75 tick × 12.5 + 2.33 fees, fractional contracts

| component | per trade (USD) | share of the 466 cost | share of the 635 gross | grade |
|---|---|---|---|---|
| option fees (4 sides × 1.53) | **6.12** | 1.3 % | 1.0 % | CONFIG (exact) |
| ES hedge round trips: about 2.5-3.0 delta units traded per cycle, i.e. 5-6 ES contracts × 11.705 | **≈ 59-70 (central 65)** | 13-15 % | 9-11 % | DERIVED (see the note below the table) |
| option half spreads at entry + exit (residual) | **≈ 390-401 (central 395)** | **84-86 %** | **61-63 %** | DERIVED residual |
| of which: entry vs exit | **not emitted**; ≈ 198 each if the two crossings are similar | — | — | DERIVED (equal-split assumption) |

Implied mean quoted half spread ≈ 395 / 4 legs / 100 ≈ **0.99 index points per leg**, i.e. a quoted spread of about 2 points
per ATM leg at the OptionsDX 16:00 snapshot.

How the ES count is derived. A straddle's delta moves by Γ·ΔS per day:

    Γ_straddle = 2φ(d1)/(Sσ√T)
    E|ΔS|      = 0.8·S·σ_d
    → E|Δh| per session ≈ 0.64·(σ_realised/σ_implied)/√τ      (τ = trading days to expiry; S cancels)

* With σ_r/σ_i ≈ 0.8 this is 0.51/√τ.
* Integrate from τ ≈ 33 down to τ ≈ 11 (the 22-session hold): ≈ 2.5 delta units. Add the entry delta and the exit unwind
  (≈ 0.1-0.3), giving ≈ 2.6-2.9 delta units.
* One delta unit is 100 SPX units = 2 ES contracts.

### 1.3 Which component dominates

**Option half spreads, ~85 % of the cost and ~62 % of the gross edge.**

* The ES hedge is second: about one seventh of the cost.
* Fees are irrelevant: 1 %.

So no hedge rule can rescue P1 on its own:

* Even a free hedge (ES = 0) gives cost 401: SR1× ≈ 0.45 < 0.5 and SR2× ≈ −0.32.
* Even free fees change nothing visible.

The binding object is the **number of option crossings × the quoted spread**.

### 1.4 Fields the round-2 run MUST emit, per trade

All of these are missing from round 1:

* `cost_opt_entry`, `cost_opt_exit`, `cost_fees`, `cost_es`
* `es_contracts_traded`, `n_rehedges`
* `pnl_option_leg` (premium minus buy-back or settlement, at mids) and `pnl_hedge_leg`. This is the F3-000012 lesson:
  that card's "edge" sat in the hedge leg, and F3-000005's G0 attribution had the ES hedge at +157,788 vs short legs +8,908.
* `hold_sessions`
* `vega_entry`; `half_spread_entry_pts`, `half_spread_entry_per_vega`
* `es_contracts_traded_int` (integer-lot diagnostic, §2f)

Per era (whole, 2011-23, post-2016, 2020-23, 2022-23), print:

* the sum of each component;
* each component's share of the gross;
* m0.

---

## 2. Levers, with sources, expected cost cut and added risk

| lever | mechanism | expected cost change (DERIVED unless stated) | risk it adds | evidence and grade | in grid? |
|---|---|---|---|---|---|
| **(a) hold to expiry** (EXP) instead of the 22-session buy-back | one option crossing instead of two; cash settlement at SPX.SET; no exit fee (engine rule: cash settlement costs 0) | option half spreads −≈198 and fees −3.06 per trade. ES turnover ≈ **doubles**, because gamma ∝ 1/√τ: the integral from τ 33 to ≈ 0.5 is ≈ 5.2 delta units vs 2.5, so daily-hedge ES ≈ +64. Net ≈ −137 per trade on a longer hold. Per unit of gross, the cost share falls from 0.73 to ≈ 0.35 if gross grows with the hold (×1.5) | <ul><li>Last-week gamma: pin and gap risk.</li><li>The Thursday-close → Friday-SOQ night is unhedged in the option: SPX root stops trading Thursday (R-Costs-010).</li><li>DD10 rises.</li><li>Gross per session in the final 10 sessions is unknown on this data.</li></ul> | <ul><li>R-Costs-010 PRIMARY (last trading day).</li><li>R-Papers-059 PRIMARY: hedged sellers earn over the option's life.</li><li>CARD F3-000009 reusable evidence: the last-night hedged premium into the SOQ is +64 % of the close print, t 4.17 (2020-25, equal weight, prints), but the dollar-weighted line is only t 1.30 / 0.48.</li><li>CARD F3-000005: "the ATM/25-delta short straddle/strangle on the SPX root is dead on this window" (2020-25).</li></ul> | **yes**, axis H |
| **(b1) fixed-time rehedge**: weekly instead of daily | trades ≈ 1/5 as often; turnover ≈ 1/√5 | ES −55 % (H22: ≈ 65 → 29; EXP: ≈ 129 → 58) | hedging-error s.d. ×≈ √5. More directional (equity-drift) exposure inside the week. The gross 0× SR falls by an unknown amount | <ul><li>R-Papers-057 PRIMARY: time-based vs move-based cost/variance frontier, closed form, no numbers in the abstract.</li><li>R-Papers-058 PRIMARY plus a DERIVED √N scaling.</li></ul> | **yes**, axis R |
| **(b2) move-based / delta-threshold band**: rehedge only when \|h − Δ\| > 0.10 per straddle, and then only to the band edge | Whalley-Wilmott "to the edge" rule, with a fixed width | between daily and weekly; turnover concentrates on large moves | same as b1, but the error is bounded in delta. **The WW optimal width needs a risk-aversion parameter**, which would be a tuned knob, so a fixed 0.10 is pre-committed instead | <ul><li>R-Papers-032 PRIMARY (WW 1997/1999 abstracts; Hull-White 2017 empirical delta).</li><li>R-Papers-057 PRIMARY (move-based rule characterised).</li></ul> | **yes**, axis R |
| **(c) strike / expiry for liquidity** | sell where the spread per unit of vega is smallest | **unknown**: no primary SPX number. The round-2 script MEASURES `half_spread / mid` and `half_spread / vega` by moneyness bucket (\|Δ\| 0.10/0.25/0.40/0.50) × DTE bucket (7-20 / 21-34 / 35-63 / 64-120) × era. This is a descriptive table, not a configuration | a 25-delta strangle sells a SMALLER hedged premium per option (R-Papers-059: the hedged underperformance "is less for options away from the money"). It is the killed F3-000005 G0 object | <ul><li>R-Papers-061 PRIMARY: spreads track market-making cost and activity; no moneyness numbers.</li><li>R-Papers-059 PRIMARY.</li><li>CARD F3-000005.</li></ul> | **no** (descriptive table only; optional Grid B, §3.3) |
| **(d) entry timing in the week / month** | calendar rule | — | — | **No primary source found** that supports a weekday or month-cycle entry for a 22-session-or-longer delta-hedged straddle. R-Papers-022 (Jones-Shemesh, weekend effect) is about returns over non-trading days, and every 22-session hold spans ~4 weekends whatever the entry day | **no** (excluded by the brief's own rule) |
| **(e) execution at the mid vs at the touch** | rest orders inside the spread | <ul><li>Timed traders pay < 40 % of conventional effective spreads (R-Papers-060 PRIMARY), but by intraday timing against a moving fair value, on (probably) equity options.</li><li>No primary SPX fill-rate evidence was found (R-Costs-012 SECONDARY lead, not read).</li></ul> | adverse selection: fills happen when the quote moves against you | R-Papers-060, R-Costs-012 | **no**: **the EOD data cannot price it** (one snapshot a day, no queue, no intraday path). Fills stay at bid/ask (`quote_half_spread_mult` 1). The spread-free line `gross − fees − ES` is printed as an upper bound only |
| **(f) size / lot rounding** | fees are per contract (0.83 + 0.05 + 0.65 USD per side, CONFIG), so they do not fall with size. The half spread per contract is constant up to the displayed size, then impact applies (no impact term on EOD). ES rounding: a 1-lot daily Δh of ~0.1 is 0.2 ES. **Round 1 charges fractional ES**, which understates a small book's hedge cost or implementability. MES (5 USD × index, May 2019+, R-Costs-011) makes 1-5 lot hedges tradable only after 2019-05 | fees per unit of vega: no lever (1 % of the cost). Integer ES acts as a de facto band | <ul><li>Before 2019-05, a 1-lot daily hedge as modelled is not implementable.</li><li>MES fees per notional are higher (fees not sourced).</li></ul> | R-Costs-011 PRIMARY-via-snippet; CONFIG | **no**: diagnostic `es_contracts_traded_int` on the control only (round the ES position to whole contracts at a 10-lot book; report the cost and the hedge-error s.d.) |

---

## 3. The round-2 grid (model FIXED: the round-1 always-short rule, no XGBoost, no fit)

### 3.1 Recommended pre-committed grid: **6 configurations** (Grid A)

The fixed object is "what is sold", exactly as P1:

* SPX-root monthly, smallest DTE ≥ 35 at E;
* 1 lot of the ATM straddle at the listed strike nearest the parity forward, both legs two-sided;
* sold at the E 16:00 bid;
* vendor delta, with the Black-delta fallback, unchanged from round 1.

Two axes vary:

| id | H: exit | R: rehedge | note |
|---|---|---|---|
| G1 | H22: buy back at the ask at the 22nd session snapshot (or the last session before expiry) | D: daily, every snapshot | **control = round-1 P1 verbatim** (must reproduce gross 635.40 / cost 466.08 / SR 1.2164 / 0.3187; any difference is a bug, not a result) |
| G2 | H22 | W: weekly, every 5th session snapshot from entry, plus the exit unwind | |
| G3 | H22 | B: band, checked at every snapshot; trade to the edge when \|h − Δ_straddle\| > 0.10 | |
| G4 | EXP: hold to SPX.SET (AM); no option exit trade, no exit fee; ES flat at the last trading session's 16:00 snapshot (Thursday, R-Costs-010) | D | the Thursday-night → SOQ leg is unhedged by construction |
| G5 | EXP | W | |
| G6 | EXP | B | |

**Pre-committed parameters.** Fill rules stay costs-1.4.0 `quote_fill`. The ES rule stays: rth_close half spread + fees,
fractional contracts. The window stays 2010-01-04..2023-12-29.

Block length for the Sharpe:

* H22 = 22 sessions;
* EXP = the median hold in sessions, computed from the calendar before any P&L and written to the manifest.

CPCV stays {6 groups, k 2, embargo 5}. The band 0.10 and the weekly phase (from entry) are fixed here and must not be
retuned.

**Why 6 and not 16.** Every slot costs selection power (§3.4). The brief's third example axis (strikes ATM | 25Δ) changes
what is sold. It has a primary prior against it (R-Papers-059), and it re-enters F3-000005's killed G0 object. A
WW-optimal band would add a risk-aversion knob. A mid-fill axis cannot be priced on EOD.

### 3.2 Pre-committed qualify rule

The coordinator's rule, verbatim. It is applied to the 1× and 2× lines of costs-1.4.0:

1. mean OOS net SR at 1× ≥ 0.5 on **every** CPCV path; **and**
2. SR at 2× ≥ 0.3; **and**
3. DD10 ≤ 15 %: maximum drawdown of the daily P&L scaled to a 10 % annual vol target, the F3 K5/D9 definition.

**Added here (stricter, the coordinator may strike before the run):**

4. **DSR ≥ 0.95 at N = 6 and reported at N = 70** (the cumulative count, below);
5. CSCV PBO over the 6 configurations ≤ 0.5;
6. **m0 = gross / cost ≥ 3** on the selected variant (F3-000009 (c)) and DD10 ≤ 15 % (F3-000009 (d));
7. the option-leg-only line (`pnl_option_leg − option costs`) > 0 at 1×. This is F3-000012's lesson: an edge that lives
   only in the ES hedge leg is equity drift, not a variance premium.

If nothing passes, nothing is proposed.

**Degeneracy warning.** For a rule with no fit, every CPCV path's OOS series is the same full-sample series. "Every
CPCV path ≥ 0.5" then collapses to the single full-sample number. To keep the stability intent, the run must also print
the net SR at 1× for **each of the 6 CPCV groups** (≈ 2.3 years each). Proposed added clause: every group > 0 at 1×.

The 2022 era is −0.72 at 1× on the control, so the group that holds 2022 is the likely failure. That is the honest
reading.

### 3.3 Optional Grid B (12) if the coordinator wants the strike axis

Grid B = Grid A × {ATM straddle, 25Δ strangle (short calls and puts nearest |Δ| 0.25, within 0.05)}.

If chosen:

* the 25Δ half must print **F3-000005's own-strike premium line** (σ²_strike − RV over the hold, NW t) on 2020-23 and
  2022-23;
* those lines are labelled "cannot reopen: 2024-25 missing".

N becomes 12 (MinBTL below).

### 3.4 N accounting (F4 contract, `~/quant/harness-eval-dev/docs/f4_candidate_contract.md`)

These are strategy variants, not model fits. The F4 contract has no "variant" category. If one is later pre-registered:

* its `GRID` lists **all 6 (or 12)** configurations;
* `n_configs_fitted = len(GRID)` (contract lines 44-46: "every fitted configuration is a GRID entry");
* so D4 PBO sees the whole search, and D3/D6/D7 count N = max(1, n_configs, n_configs_fitted) = 6 (12).

Honest cumulative count for the family:

* P1 was chosen in round 1 out of 64 config × payoff variants on the same window. A DSR at N = 6 alone would ignore
  that selection.
* The run reports DSR at N = 6 and at **N = 70** (64 + 6), or 76 for Grid B.

MinBTL (Bailey-López de Prado, the expected-max-SR form used by `src/backtest/stats/minbtl.py`; recomputed here, DERIVED,
for an SR target of 0.5):

| N | MinBTL at SR 0.5 | the SR 14.0 years supports |
|---|---|---|
| 6 | 6.8 y | 0.35 |
| 12 | 11.1 y | 0.44 |
| 16 (round-1 cap) | 13.0 y | 0.48 |
| 70 | 23.1 y | **0.64** |
| 76 | 23.7 y | **0.65** |

So Grid A fits inside the 14-year window at SR 0.5 on its own count. On the cumulative count, a winner needs a full-sample
1× SR ≥ ~0.65 before its Sharpe means more than selection noise.

### 3.5 Clauses each variant must clear

| clause | G1 (control) | G2-G3 (H22, cheaper hedge) | G4-G6 (EXP) |
|---|---|---|---|
| F1-000003 base edge (gross 0× NW t ≥ 2 before any mapping) | met: t 3.83 (MEASURED-R1) | must be re-shown: the gross changes with the hedge rule | must be re-shown |
| F3-000005 own-strike premium line, NW t ≥ 2 on 2020-25 AND 2022-25 | reported on 2020-23 / 2022-23; **cannot be met** (2024-25 missing) | same | same. EXP is the card's own object ("held to the SET"), so this clause applies in full |
| F3-000005 sizing inside the 10 % ADV cap | not checkable: options_eod volume is not used (INFRA-A-000014) | same | same |
| F3-000006r "any ES delta hedge at the daily close" (dead scope for the wing strip) | not this object; the hedge-rule wording is why R is the axis | — | — |
| F3-000009 (c) m0 ≥ 3, (d) DD10 ≤ 15 % | m0 1.36: **fails** | must print m0 | must print m0; (a) "quotes on H_k" is met in kind (the Thursday 16:00 bid/ask exists 2010-23) |
| F3-000012 hedge-rule lesson (edge in the hedge leg) | split must be printed | split must be printed | split must be printed |

---

## 4. Honest expectation

All DERIVED, assuming the gross mean and dispersion are unchanged unless stated: SR_net ≈ SR_gross × (1 − m × cost / gross),
with SR_gross = 1.2164. The formula reproduces the control within 0.02 (0.324 vs 0.3187 at 1×; −0.568 vs −0.547 at 2×).

| scenario | cost / trade | SR 1× | SR 2× | m0 | passes 1× ≥ 0.5 & 2× ≥ 0.3? |
|---|---|---|---|---|---|
| control (round-1 P1) | 466 | 0.32 | −0.57 | 1.36 | no |
| ES hedge free (upper bound of any hedge rule on H22) | 401 | 0.45 | −0.32 | 1.58 | no |
| H22 weekly (G2-like, gross unchanged: optimistic) | 430 | 0.39 | −0.43 | 1.48 | no |
| **dominant component halved** (option spreads 395 → 198) | 269 | **0.70** | **0.19** | 2.37 | 1× yes, **2× no** |
| EXP daily (G4-like; gross × 1.5 with hold, gross SR unchanged) | 330 on a 953 gross | 0.80 | 0.38 | 2.89 | yes on paper; m0 < 3 |
| EXP weekly (G5-like; same assumptions; ignores the hedging-error rise) | 259 on 953 | 0.89 | 0.56 | 3.69 | yes on paper |
| spread-free bound (mid fills, fees + ES only) | 71 | 1.08 | 0.94 | 8.9 | not priceable on EOD |

Thresholds at the round-1 gross (635), DERIVED:

* 1× ≥ 0.5 needs cost ≤ 374 (−20 %);
* **2× ≥ 0.3 needs cost ≤ 239 (−49 %)**;
* m0 ≥ 3 needs cost ≤ 212 (−55 %).

Reading:

1. **Halving the dominant component lifts 1× to ~0.70 (≥ 0.5) but leaves 2× at ~0.19 (< 0.3).** By the brief's test the
   round should not be skipped. On the H22 axis alone, though, it cannot meet the 2× bar.
2. **Only the EXP axis clears the arithmetic.** It does so because it removes a whole crossing and spreads the remaining
   one over a longer premium-earning hold. Both assumptions behind that line are optimistic:
   * the gross may not scale with the hold: the final ~10 sessions are the high-gamma part, and F3-000005 found no ATM
     premium held to the SET on 2020-25;
   * the gross SR may fall: the unhedged SOQ night, last-week pin, and 2022.

   The weekly / band hedge is worth its slot only on top of EXP.
3. **Prior: the best variant lands near 0.5-0.8 at 1× and around 0.2-0.5 at 2×, with DD10 likely > 15 %.** On top of that,
   the cumulative-N bar is ~0.65, and the group stability clause probably fails on the 2022 group. Probability that
   something qualifies under §3.2 with the added clauses: **low (≲ 20 %, judgement)**.
4. **Why run it anyway.** It costs 0 USD and ~1 minute of compute on the cached round-1 inputs (`var/volagent/`). It emits
   the missing decomposition. EXP is the one lever whose sign is not knowable without the data. If EXP fails, the P1
   family is closed on EOD data.

What would change the picture is data, not EOD (prices from `research/2026-11-15-sweep-4/DATA-MEMO.md` and R-Costs-009 /
R-Costs-006):

* **Synchronous close NBBO, SPX root 15:59-16:01 ET on every session 2014-01..2025-06** (Databento cbbo-1m by the window).
  **≈ 39 USD estimated** (≈ 121 USD with SPXW).
  * It tests whether the OptionsDX 16:00 spread overstates the true NBBO. CARD F3-000011 found the 2022 OptionsDX 16:00
    spread ≈ 2× the 16:15 closing spread (1.20 vs 0.60 points per leg pair), so part of the 395 USD may be a vendor
    artefact.
  * It also adds the 2024-25 leg that F3-000005's clause needs.
  * This is the single highest-value purchase for P1.
* **Intraday quotes, to price lever (e)** (R-Papers-060 mechanism):
  * OptionsDX SPX 30-minute snapshots, 42 USD for 2010-23. The first snapshot's clock time is unverified.
  * Databento cbbo-1m full SPX years 2014-2025-06: 820.23 USD (not recommended before the 39 USD window answers the
    first question).
* **2024-25 SPX EOD leg**: DiscountOptionData 2020-25 bundle, **149 USD** (R-Costs-006). It is needed for any F3-000005
  clause reading.

These are human decisions (no purchases in this task).

---

## 5. What the round-2 script must do (for the Implementer; no code written here)

* Reuse `src/volagent/payoffs.p1_straddle` and add only the H and R switches plus the §1.4 fields. Nothing else in the
  engine, features or targets changes: one variable (docs/architecture/09 §"每轮只改一个变量").
* Write the manifest first, listing exactly G1-G6 (or Grid B), N, the block lengths, and these rules.
* G1 must reproduce round-1 P1 to the cent before any other cell is read. Any mismatch stops the run.
* Print the §1.4 decomposition, the §2c spread surface table, the integer-ES diagnostic, the per-CPCV-group SRs, and DSR
  at N = 6 / 70. Print EXP's gross split into "hold to τ = 11" vs "last 11 sessions + SOQ night".
* Data access is `Store.as_of` only, via the existing `src/volagent/cache.py` inputs. Nothing from after 2025-06-30.

## R-notes written (this folder)

| note | claim (short) | grade |
|---|---|---|
| R-Papers-057 | Toft 1996: time-based vs move-based hedge cost/variance frontier, closed form | PRIMARY (abstract) |
| R-Papers-058 | Bertsimas-Kogan-Lo 2000: discrete-hedge replication error shrinks with rebalancing; √N scaling DERIVED | PRIMARY (abstract) + DERIVED |
| R-Papers-059 | Bakshi-Kapadia 2003: delta-hedged S&P 500 option buyers lose; less away from the money; more in high vol | PRIMARY (abstract) |
| R-Papers-060 | Muravyev-Pearson 2020: timed executions pay < 40 % of conventional effective spreads | PRIMARY (abstract); SPX applicability unverified |
| R-Papers-061 | George-Longstaff 1993: OEX spreads track market-making cost and activity | PRIMARY (abstract) |
| R-Costs-010 | Cboe SPX: last trading day is the business day before the settlement value; SPXW to 16:00 on expiry | PRIMARY (Cboe page, 2024-03-19 snapshot) |
| R-Costs-011 | CME MES: 5 USD × index, tick 1.25 USD, May 2019 | PRIMARY-via-snippet |
| R-Costs-012 | SEC DERA SPXW limit-order paper (lead); no primary SPX mid-fill study found | SECONDARY (not read) |

Reused: R-Papers-032 (Whalley-Wilmott band, Hull-White delta), R-Papers-022 (Jones-Shemesh), R-Costs-006 / 009
(data prices).

## Not written

* The full texts of R-Papers-057..061 are paywalled and were not read, so no paper number enters a card. In particular,
  no literature cost/variance numbers for daily vs weekly vs band hedging: the abstracts carry none.
* Leland (1985) has no retrievable abstract (Wiley 403, RePEc "no abstract"). It is cited only through Toft.
* No quoted SPX spread-by-moneyness/maturity statistic was found in a primary source. The round-2 script measures it.
* The CME MES page and the Cboe settlement-value section did not render, and MES fees are not sourced.
