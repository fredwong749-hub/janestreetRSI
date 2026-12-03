# R1 — Proposer statement — F2 debate 10 (2026-11-15): card F2-000010, weekly ES timing on the option-implied futures basis

Authored by the panel worker in the Proposer role (task RSI-PANEL-005, run run_e17ea14a45fa: no helper agents; NOT a
trial, no ledger slot, no score). Read: the task card; research/2026-11-13-sweep-3/README.md row C9; R-Papers-006
(PRIMARY note); docs/knowledge/F2/hypothesis_F2-000009.md, debate_2026-11-12_F2-000009.md, debate_parts/d9_*.md,
killed/F2-000009.md (the template and the reopen clause); docs/07 §3; docs/infra/store.md section "INFRA-A-000014"
(OptionsDX: 16:00 ET snapshot, no open interest, vendor volume unreliable, `close` = vendor last (can be days old), 35
missing SPX sessions, `available_ts` = next UTC day 00:00:01; 2022-07-01..12-30 SPX/SPXW rows are historicaldata.net
closing quotes at 16:15) and "INFRA-A-000006" (dated `ES.F.<expiry>` 1-minute bars, start-labelled, 2010-06..2025-06);
docs/infra/bars.md (ES `rth` = [09:30, 16:00) ET; the bar labelled 15:59 closes at 16:00:00). **No number from the store
is in this statement** (Red Team P3); store facts quoted below come from the documentation only.

## 0. What the paper measures and how this card maps onto it

[S1] Hazelkorn, Moskowitz & Vasudevan (JF 78(1), 2023; NBER WP 26773), as read in debate 9 (full text, 2026-11-12) and in
R-Papers-006: the basis is the futures price minus its no-arbitrage value from spot, a benchmark rate and expected
dividends, normalised per unit of time (R-Papers-006 reports the predictive coefficient "per bp/week of basis"). It is
a liquidity-demand state: end-users who want index exposure through futures push the futures rich; dealers meet the
demand, hedge in spot, bear balance-sheet cost, and are paid by the subsequent convergence AND by a further negative
futures return. Published: basis_t → next-week futures return −3.9 to −5.1 bp per bp/week (t ≈ −3.4 at the top of the
range), spot −2.2 to −3.5 [R-Papers-006; S1 §4, as quoted in killed/F2-000009]; the time-series timing strategy (Eq. 20:
short an index whose basis is above its own expanding mean, long below) has SR 0.68 in futures across 18 indices
2000–2017; lagging the signal one week drops it to 0.29 [S1 §4.2–4.3, Figure 3, as read in d9 R1 §0.2].

**This card's basis.** b_t = ES.F(t, T) − F_opt(t, T), where F_opt is the forward implied by put–call parity on the
SPX-root (AM-settled) options with the same expiry T as the ES contract. Both settle to the same Special Opening
Quotation on T (the ES SET and the SPX AM settlement are the same SOQ; UNVERIFIED in this panel beyond store.md's statement
that root SPX = the AM monthly settlement and `futures_calendar.es_final_settlement` reading `SPX.SET`). Because F_opt
already embeds the options market's financing rate and expected dividends (r − q over (t, T]), b_t needs neither a rate
series nor a dividend forecast: it is the law-of-one-price deviation between two claims on the same terminal value.

**Mapping to the paper (stated up front, and a known difference):** the paper's no-arbitrage value uses a benchmark
interest rate and analyst dividend forecasts; this card's uses the option market's own synthetic forward. b_t =
paper basis − (F_opt − F_paper*). If synthetic (option) forwards carry part of the same liquidity-demand premium — box
spreads embed a financing rate that differs from the benchmark (CME 2025 article in R-Papers-006: box-implied
convenience yield 0–110 bp, explaining 89 % of ES roll-cost changes) — the option-implied basis is the futures-SPECIFIC
part of the demand only. That is a narrower state than the paper's; it is the one the store can measure synchronously.

**Sign convention:** b_t > 0 ⇔ futures rich vs the option forward ⇔ end-user demand for futures ⇒ the paper predicts a
NEGATIVE next-week futures return. Every rule below is −sign(state).

**Units (pre-registered).** Primary: the paper's per-week unit, b^w_t = 1e4 · b_t / S_t / τ_w (bp of spot per week to
expiry; τ_w = calendar days from t to T / 7; S_t = the vendor `underlying_close` at the snapshot). Diagnostic: the raw
level 1e4 · b_t / S_t (bp of spot). Whether the paper's "bp/week" is exactly an annualised deviation divided by 52
(which is what b^w is) is UNVERIFIED in this panel (no network; the full text is not re-read) — the size comparison to
−3.9…−5.1 is therefore indicative; the sign and the t are the test.

**Convergence floor.** b_t converges mechanically to 0 at T (both legs settle to the same SOQ). If it decays linearly,
one week of convergence moves ES relative to F_opt by b_t/τ_w, i.e. a coefficient of exactly −1 on b^w with no premium
at all. The paper's −3.9…−5.1 is 4–5× that (R-Papers-006 "usable_as": "the basis must predict futures returns 4–5×
more than its own convergence would imply; a convergence-only result is not the mechanism"). A coefficient between 0
and −1 is convergence, not the mechanism.

## 1. The card (candidate; GRID below)

**hypothesis_id:** F2-000010 — weekly ES timing on the option-implied futures basis: on the last NYSE session of each week
(Friday, or the session before a Friday holiday) at the 16:00 ET snapshot, b^w_t of the front quarterly; z_t = (b^w_t −
mean)/sd of the 52 preceding weekly values; position for the following week = −1 ES.F.<T> if z ≥ +1, +1 if z ≤ −1, flat
otherwise (G0); entered at the first RTH bar of the next session (Monday 09:30 bar open) and held to the next Monday
open, on the same contract T the state was measured on.

**mechanism (PRIMARY only):** [S1] as in §0: liquidity demand for index exposure through futures, absorbed by dealers
with balance-sheet cost, compensated through the basis: the basis negatively predicts next-week futures returns (−3.9 to
−5.1 bp per bp/week, t ≈ −3, 18 indices with fixed effects, 2000–2017), Eq. 20 timing SR 0.68 (futures), 0.29 at a one-
week lag. Who pays: end-users demanding futures exposure (via the rich futures price) to dealers / spot liquidity
providers. Context for the out-of-sample era (exchange's own publications, PRIMARY for their numbers, via R-Papers-006):
the ES roll's implied financing was +26 bp over SOFR in 2023 and +57 to +71 bp in 2024–25 ⇒ the basis has been
persistently positive (futures rich) since 2023 ⇒ this rule would have been persistently SHORT through 2024.

**exact_change (ONE candidate; what a scored trial would need — not built here):**
- *Forward (method pre-registered).* For session t and expiry T, take every strike K with both the call and the put
  quoted two-sided (bid > 0, ask > 0, ask ≥ bid) in `options_eod` `SPXO.SPX.<T>.<C|P>.<K>`; mids m_C, m_P (never the
  vendor `close`/last). Pass 1: K* = the strike with the smallest |m_C − m_P| among strikes within ±5 % of S_t; F0 = K* +
  (m_C − m_P). Pass 2: OLS of (m_C − m_P) on K over the strike pairs within ±2 % of F0: m_C − m_P = α + βK; DF = −β;
  F_opt = −α/β. Valid iff ≥ 4 pairs and DF ∈ [0.85, 1.02]. (Put–call parity for European options, C − P = DF·(F − K);
  regressing across strikes recovers DF and F without a rate input — the device of e.g. van Binsbergen, Diamond &
  Grotteria (2022, JFE) for box-implied rates and of Golez (2014, RFS) for implied dividends; both citations UNVERIFIED in
  this panel: not re-read.)
- *Front quarterly and roll (pre-registered).* T = the first Mar/Jun/Sep/Dec third-Friday expiry with T − t > 14
  calendar days (so τ ≥ 15 days; the state never uses the last two weeks of a contract, where b^w divides by a small τ).
  The traded contract is the same `ES.F.<T>`; a position never crosses its expiry; when T changes with an unchanged
  sign, two roll legs are paid.
- *ES price (synchronous).* close of the `ES.F.<T>` bar labelled 15:59 ET (closes 16:00:00, the snapshot minute); if
  absent, the latest bar labelled 15:55–15:58 (fallback counted separately in K0). **2022-07-01..12-30 seam:** the option
  rows are historicaldata.net closing quotes (16:15 ET), so the ES price there is the bar labelled 16:14 (closes 16:15).
- *Timing (B3).* The options row of session t has `available_ts` = t+1 00:00:01 UTC, i.e. it is invisible on the
  Friday; the position is set at the first RTH bar of the next session (Monday 09:30 open; Tuesday after a Monday
  holiday) and held to the next week's first-session open. The engine's eligible-row rule gives the same instant.
- *Weeks without a state:* if the last session of the week has no valid forward (35 OptionsDX sessions are absent), use
  the latest session of that week that has one; if none, the week has no state (the regression drops it; the book keeps
  the last target, as an engine would).
- *Turnover and cost (costs-1.3.0, ES):* a side at the Monday open = rth_open half spread 1 tick ($12.50) + fees $2.33
  (+ an ASSUMED $2.50 impact allowance as in debates 7 and 9) = $17.33; at most 52 rebalances/yr; G0 changes only when z
  crosses ±1.
- *GRID (n_configs 3; rulings by this Proposer, recorded):* **G0** = extremes on the 52-week z (|z| ≥ 1, −sign z);
  **G1** = always-in −sign(b^w_t − expanding mean of b^w up to t) — the paper's Eq. 20 form; **G2** = always-in
  −sign(b^w_t) — the raw-level rule (the law-of-one-price zero as the reference, no demeaning). Window 52 (one year of
  weeks) and threshold 1 sd are registered constants, not fitted. Diff estimate ≈ 250 lines (strategy reading
  `options_eod` per session, a forward helper, config, tests, CANDIDATE.yaml).

**Controls and diagnostics (not on the grid):**
1. **Lag-1-week** signal in a joint regression R_{w+1} = a + b·x_w + c·x_{w−1} (the clause's "distinguishable").
2. **Bridge (2024-01..2025-06 path only).** The OptionsDX sample ends 2023-12-29. The pre-registered bridge state is
   R-Papers-006 reduced form (a): CS_t = ES.F.<T2> − ES.F.<T1> at the same 15:59 bars (T1 = the front by the rule above,
   T2 = the next quarterly), as an annualised log spread c_t = 1e4 · ln(ES_T2/ES_T1) · 365/(T2 − T1) (bp/yr; it is
   (r − q) plus the term-structure of the liquidity premium); bridge-z = 52-week trailing z of c_t (G0 form) and c_t −
   expanding mean (G1 form). The raw level of c_t has no zero without r and q (`rates_daily` holds only 2022-H2), so G2
   has NO bridge and no 2024 path. **Agreement test on 2010–2023 before any 2024 use:** corr(bridge-z, basis-z) and the
   sign agreement of the G0 and G1 positions the two states imply; also the option-implied counterpart of the spread,
   (b_T2 − b_T1), as a decomposition diagnostic.
3. **Look-ahead diagnostic** (never a candidate): the Friday 16:00 state applied to the Friday 16:00 → next Friday 16:00
   ES return (zero delay; forbidden by `available_ts`), and the contemporaneous same-week return (the paper's "basis
   rises with returns").
4. Units: the raw level (bp) and the 52-week z of the raw level as regressors.
5. The next-week F_opt return (spot-leg analogue of the paper's spot coefficient) on b^w, to separate convergence
   from a premium.

**Sub-samples:** 2010–2023 whole (first state 2010-06 when ES.F 1-minute bars begin; first z 2011), 2014–2023 (the
clause's post-2014), 2018–2023 (after the paper's sample). Books: 2011–2023 on the option basis, + 2024-01..2025-06 on
the bridge if it passes the agreement test.

**K0 (data coverage):** share of weeks whose state session has a valid forward from ≥ 4 two-sided strike pairs within
±2 % of the forward AND an `ES.F.<T>` bar at 15:59 (16:14 in 2022-H2); reported per sub-sample with the fallback count.

**expected_rubric_move:** if the published −4 bp per bp/week held for ES alone and b^w had an sd of ≈ 1–2 bp/week (a
guess: R-Papers-006 CME numbers ≈ 30–70 bp/yr of financing variation ≈ 0.6–1.4 bp/week), the predicted weekly signal is
≈ 4–8 bp against a ≈ 220 bp weekly sd ⇒ R² ≈ 0.1 % and a timing SR ≈ 0.2–0.35 — the R-Papers-006 single-index prior
"≈ 0.3–0.4". D6 (0.773) is out of reach even at the published size; D9 is at risk in 2024 (persistent short).

**falsification:** the Critic's R2. Proposer's own pre-commitments (any one ⇒ KILL): (1) b on 2014–2023 not negative
with HAC t ≤ −2; (2) the lag-1-week signal not distinguishable; (3) b more positive than −1 (convergence only); (4) G0 net
of costs-1.3.0 ≤ 0; (5) DD at the 10 % rescale > 15 % on the path incl. 2024.

**cost_version:** costs-1.3.0.

**budget:** 3 (default); 0 spent; none requested (this task is not a trial).

**prior_art (quoted, the clause to meet):** killed/F2-000009 `do_not_retry_unless`: "the full futures–spot basis is in the
store (risk-free rate and expected dividends — DATA.md rule 3 — or the ES calendar-spread reduced form of
R-Papers-006/010 as a separate card with its own R1), the state is the BASIS the paper's time-series strategy actually
uses (Eq. 20), and a post-2014 single-index test shows t ≥ 2 with the lag-1-week signal distinguishable". This card: the
basis enters through the parity forward (INFRA-A-000014 made it synchronous and every-day 2010–2023); G1 is Eq. 20; the
test is post-2014 single-index with the lag control. Bound (ii) of F2-000009: "a trailing-z positioning state is a
multi-month regime bet … a successor must show episode lengths and the 2024 path first" — the R3 output shows G0's
episode lengths and the 2024 path (bridge) before any return statistic of the books. Bound (i) (no CFTC TFF
positioning state) does not apply: no CFTC series is used. Bound (iii) (availability) applies by analogy:
`available_ts` governs. Other failure library: F2-000005 (≥ 10 bp per round trip on 2014+ futures), F2-000007 (calendar
long-ES books fail D9), F1-000001 (beta bound). Sweep-3 C9 was BLOCKED-BY-DATA; INFRA-A-000014 (adopt seq 147) removed it.

## Sources

- [S1] Hazelkorn, Moskowitz & Vasudevan, "Beyond Basis Basics: Liquidity Demand and Deviations from the Law of One Price", J. Finance 78(1), 2023 (NBER WP 26773, https://www.nber.org/system/files/working_papers/w26773/w26773.pdf). PRIMARY. Numbers as read in debate 9 (d9_r1_proposer.md §0, killed/F2-000009) and R-Papers-006; not re-read in this panel (no network).
- R-Papers-006 (PRIMARY note; CME quarterly equity-index recaps 2024–25 and CME 2025 "Quantifying and hedging equity financing risk", pre-cutoff, as cited there).
- docs/infra/store.md INFRA-A-000006 and INFRA-A-000014; docs/infra/bars.md (store documentation, A-grade internal).
- van Binsbergen, Diamond & Grotteria (2022, JFE) and Golez (2014, RFS): method precedents, UNVERIFIED (from memory).
