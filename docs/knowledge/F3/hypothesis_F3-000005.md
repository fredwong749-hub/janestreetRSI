# Hypothesis card F3-000005 — front-month SPX variance risk premium, capped and ES-hedged, held to the SET

**R1 card. Committed before any number is computed from the options data (Red Team P3 rule).** Task F3-PANEL-004,
debate A (family F3), Phase 1: no ledger slot, no score, no engine, no evaluator. Every number later in the debate record
will be a `Store.as_of` stand-in (main-checkout canonical store, as-of 2025-06-30 23:59:59 UTC) and UNVALIDATED
(CLAUDE.md rule 6). The numbers this card quotes are from the research sweep and the free VIX² proxy
(`research/2026-11-12-sweep-2/scripts/vrp_proxy_arith_out.md`), which uses no option price. Everything from "The 8 fields" on
is fixed at this commit. The Critic's R2 KILL rules follow in their own commit; the Phase 2 script is written only after
both, and after `options_daily` (INFRA-A-000011) is merged.

## Reopen conditions this card answers

| record | clause | how this card meets it |
|---|---|---|
| `killed/F3-000002.md` (family closure on VX + ES) | "SPX/VIX options or a variance-swap proxy in the tradable set"; any F3 card must pass V1–V8's lines (D2 0.5 / 0.3 / > 0 at 1× / 2× / 3×; DD10 ≤ 15 %; top-5 ≤ 25 %; positive-year share) | the instrument is SPX options (OPRA daily, `options_daily`). **The tradable set is NOT yet amended**: docs/05 decision 2 deferred options "to the F3 pre-registration decision", which needs the human's signature (R-Options-001 §5 item 1). This debate can end at SUBMIT-plan; it cannot end at a trial |
| `killed/F3-000003.md` | (b) no long leg sized by the premium sign; (c) a sourced answer to the non-spike drawdown and the 3.35× in-market tail that is not a band or a VIX-level switch; or options | fixed-size short, no long leg; the tail is capped by a long put held to the same SET (a payoff, not a band); the non-spike window (2021-09..2022-03) becomes a stress line here |
| `killed/F3-000004.md` | "the book is not a daily D+2 mark on a to-expiry signal (a payoff held to expiry — options …)"; no term-structure regressor | the option legs are held to the SET; no forecast, no term structure, no regressor of any kind in the CANDIDATE |
| `debate_2026-11-11_F3-000003.md` G2 (reopen target) | the one-sided premium gate | grid member G2 below is the one-sided gate on the store's own implied-minus-realised proxy |
| R-Papers-019 (Dew-Becker et al.) | hedge the realised-variance tail, not the curve; hold the FRONT expiry | front monthly only; the tail hedge is an OTM put of the same expiry; no VX, no second expiry |

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F3-000005

**mechanism (PRIMARY):** Carr & Wu (2009) [S1]: the 30-day S&P 500 variance swap rate exceeds subsequent realised variance
on average (mean 100 × (RV − SW) −2.279, t −7.19; ln(RV/SW) −0.594, t −9.48; 1996–2003), and the premium is mostly NOT equity
beta in their sample (alpha of ln(RV/SW) on the S&P return −0.577, t −12.3). Dew-Becker, Giglio, Le & Rodriguez (2017) [S2]:
the whole premium sits in the front (one-month) claim and is compensation for the transitory realised-variance shock;
claims of three months and more earn ≈ 0. Who pays: index-variance buyers (put buyers hedging equity books, structured
products, vol-target programmes) [S1][S2]. The store's own free proxy (VIX² at the previous close minus the next month's SPX
realised variance) shows the premium at Carr–Wu's log size on 2008–25 (mean ln(RV/IV²) −0.68) but post-2014 it is half beta
(alpha on SPX t 0.99) and on the OPRA window 2020-01..2025-06 one month (2020-03, −5,398 %²) is −83 % of the total
(naked SR 0.44, t 1.14; ex-2020-03 1.83). **Those two facts are what the design answers: the ES delta hedge removes the
first-order beta mechanically, and the long put caps the crash month.** Whether the premium net of the cap, the hedge and
the ASSUMED spread survives on 2020–25 is the claim under test.

**exact_change (single logical change: the instrument — the VRP held to the SET with a capped tail and an ES delta hedge
replaces every VX construction the family has tried; all constants fixed now):**

1. *Universe.* `options_daily` rows with `option_root = SPX` (AM-settled, third Friday or the holiday-shifted Thursday). The
   cycle's expiry T_k is the **next SPX-root monthly expiry** read from the table's `expiry_date` (never computed), i.e. the
   one whose SET follows the previous cycle's SET; SPXW rows are not used (no weekly, no PM-settled leg).
2. *Calendar.* Cycle k starts on the SET date T_{k−1} (decision day D_k = T_{k−1}; for the first cycle the SET of
   2020-01-17) and **fills at the close of the first trading day after it (E_k = D_k + 1 session)**: the "first trading
   day after each expiry" of R-Papers-016. Held to the SET of T_k; payoff max(0, K − SET) / max(0, SET − K) from
   `index_daily` `SPX.SET` (close of the row dated T_k). ≈ 12 cycles a year, 19–24 trading days each, always in the market.
3. *Strikes (information of D_k only).* S_D = the SPX 16:00 ET RTH close of D_k (`bars_1m` SPX, last RTH bar). σ_ATM =
   Black–Scholes implied vol (r = 0, q = 0, ASSUMED; time in calendar days/365 to T_k 09:30 ET) of the T_k straddle at the
   listed strike nearest S_D, from that strike's put and call `close` on D_k (the mean of the two IVs; if either leg has
   no row on D_k, the nearest listed strike with both rows). Short put strike K_sp / short call K_sc = the listed strikes
   nearest the Black–Scholes 25-delta strikes at σ_ATM (put delta −0.25, call +0.25); long put K_lp = the listed strike
   nearest the 10-delta put strike at σ_ATM. Strikes are on the $5 grid of what is listed for T_k on D_k (only strikes with
   a row on D_k or D_k − 1 qualify). One vol for all three strikes (no skew input: the skew is a parameter the panel would
   otherwise choose).
4. *Size (fixed).* S = 4 contracts per leg. The research card says 1 strangle; 4 is chosen only for the hedge granularity:
   one SPX option is $100 × index, one ES is $50 × index, so 1 option-delta = 2 ES; with S = 4 the whole-contract ES rounding
   leaves ≤ 0.5 ES = ≤ 6 % of the 4-strangle spot notional unhedged (≤ 25 % at S = 1). Scale-free otherwise (per-contract
   costs scale with S).
5. *Fills and marks.* Every option leg is filled once, at the `close` of its row on E_k (sell short legs, buy the long put),
   ± the cost proxy (item 8). If a leg has no row on E_k, it fills at the close of its first row within the next 2 sessions;
   a leg still without a row → the cycle is **skipped** and counted (data line, not a P&L line). Daily marks at each leg's
   `close`; a leg-day without a row carries the last close forward and is counted as a flagged mark. No option is closed
   before the SET (no roll, no stop, no early exit).
6. *ES delta hedge.* Each session t from E_k through the session before T_k: book delta in ES contracts Δ_t = 2 · S ·
   Σ_legs sign · δ_leg, δ from Black–Scholes at the SPX 16:00 close of t and each leg's own implied vol solved from its
   **previous** row's close (the option row of t is not available at 16:00; first session: σ_ATM). Target ES = −round(Δ_t);
   trade only when |target − held| ≥ 1 contract; fill at the close of the `ES.c.0` 1-minute bar of 16:02 ET (signal at
   16:00 + 61 s + one bar, the engine's 60-s fill rule); ES marked at its daily RTH close; flat ES at the last session before
   T_k (the option delta is settled at the SET). ES fills tagged `hedge` (not `tail_hedge`).
7. *Grid (n_configs = 3; each member counts into the project-wide N):*
   - **G0 = CANDIDATE**: short S 25-delta strangle + long S 10-delta put (put tagged `tail_hedge`) + ES hedge.
   - **G1**: short S ATM straddle (strike nearest S_D) + long S 10-delta put (`tail_hedge`) + ES hedge. (The card's "or" in
     the brief, made a grid member so it is paid for, not chosen afterwards.)
   - **G2 = one-sided premium gate (debate 3's reopen target)**: G0, but cycle k is skipped (flat, no option, no ES) when the
     store's own ex-ante premium is not positive: π̂_k = σ_ATM,D_k² − RV22_D_k ≤ 0, RV22 = annualised mean of the last 22
     sessions' SPX 10:00→10:00 chain variance (the F1 chain, `docs/knowledge/F1/scripts/f1_000001_falsify.py::chain_1010`,
     overnight included). No band, no threshold other than zero.
8. *Costs (ASSUMED; proxy for the missing bid/ask, R-Options-001 §4).* Per option contract per side: half-spread =
   max(tick, s · premium) with tick $0.05 below a $3.00 premium and $0.10 at or above (Cboe SPX), s by moneyness at fill:
   |ln(K/S)| ≤ 2 %: s = 0.5 %; 2–6 %: s = 1.5 %; > 6 %: s = 4 %; plus fees $1.10 per contract per side (exchange + broker,
   ASSUMED). ES: $10.8 per contract-side (costs-1.0.0 stand-in of debates 2–4). Held-to-expiry legs pay one side only (cash
   settlement, no exercise fee assumed). If INFRA-B-000007 has merged an option cost proxy into `configs/costs.yaml` before
   Phase 2, both proxies are computed and every cost line is read on the more expensive one. The 1× / 2× / 3× legs multiply
   the half-spreads and fees (ES included).
9. *Expected turnover (the Critic holds the card to it):* 3 legs × 4 × ≈ 12 cycles = ≈ 144 option sides/yr; ES ≈ 150–250
   sides/yr (a 1 % SPX move shifts a 25-delta strangle's delta by ≈ 0.15–0.25 per strangle, ≈ 1.2–2 ES at S = 4).

**expected_rubric_move (claims, written before any option number):** D2 net SR (daily PnL, annualised) ≥ 0.80 at 1×,
≥ 0.6 at 2×, > 0.3 at 3× on 2020-01..2025-06 (arithmetic of R-Papers-016: the cap keeps ≈ half the gross and loses ≈ 2–3
months of carry in 2020-03 instead of 36); D7: net SR ≥ 0.70 is the MinTRL bar on 5.5 years (`d7_arith_out.md`), so the
claim clears it by 0.1 — the binding line; D9: DD at 10 % vol ≤ 15 % by the cap (max cycle loss on the downside ≤ (K_sp −
K_lp) · 100 · S − credit), in-market ES97.5 ≤ 3× in-market σ, main-book skew < −2 expected (short options) so the tagged put
must pass the hedge-effect test (§9.31: Σ put PnL on the main book's worst-2.5 % days ≥ 25 % of the main book's loss there);
D10: always in market (n_active_days ≈ 1,370), top-5 share ≤ 25 % only if 2020-03 is capped — the put must turn the crash
month from the proxy's −83 % of total into a loss of the order of a few months' carry; ≥ 4/6 calendar years positive (2025
counts: > 60 days); beta: the weekly alpha over SPX with HAC t ≥ 2 on 2020–25 and 2022–25 (the proxy's unhedged t is 0.26 on
2020–25: the delta hedge is what must lift it); D12: computable (credit − debit at traded prices, SET payoff, ES hedge
P&L, costs). May worsen: D2 at 2×/3× if the wing spreads are wider than the proxy; D10 if the put makes 2020-03 a gain
large enough to be the top-5.

**falsification:** the Critic's pre-committed KILL rules (R2, next commit) are applied verbatim by the Lead in Phase 2 with
`scripts/f3_000005_vrp.py` (Store.as_of only). The Proposer's own pre-commitment: KILL if G0's net SR at 1× is below 0.70
(D7 on 5.5 years), or if the weekly alpha over SPX has HAC t < 2 on either 2020–25 or 2022–25, or if the per-cycle premium
σ_ATM² − RV(E_k, T_k] measured on the store's own straddle is not positive with t ≥ 2 (then the instrument does not carry
the premium the mechanism names, whatever the book does).

**cost_version:** costs-1.0.0 for ES ($10.8 per side, configs@dcd585004f7a1dc6 label unchanged); the option proxy of item 8
is ASSUMED and is NOT in `configs/costs.yaml` (a new cost version is a prerequisite of any trial, R-Options-001 §5 item 2).

**budget:** 3 scored trials if SUBMIT (G0 candidate; G1, G2 grid; n_configs 3). 0 spent. On 5.5 years the options programme
has room for ≤ 4 independent trials at SR 0.5 and ≤ 18 at SR 0.8 (`d7_arith_out.md`): this card uses 3; with debate B's
card the project N rises by 3 more.

**prior_art (nearest dead hypotheses and the stated difference):**
- `killed/F3-000002.md` V1 (naked fixed-size short VX, net 0.47, DD10 34 %, 78 % equity beta) — nearest by mechanism.
  Difference: the payoff is realised SPX variance over a fixed window (an option book held to the SET), the left tail is
  capped by a put of the same expiry, and the first-order beta is hedged daily with ES; no VX, no daily D+2 mark.
- `killed/F3-000003.md` G2 (one-sided Cheng premium gate on VX) — the reopen target. Difference: the premium is σ_ATM² − RV
  on the traded option (the Carr–Wu object), not VX settle minus a VIX forecast; the gate is G2 here, not the candidate.
- `killed/F3-000004.md` — no forecast and no term structure in any member; held to expiry.
- `docs/knowledge/F1/killed/F1-000001.md` (vol-managed long ES = beta) — the ES leg is a delta hedge whose standalone P&L
  must be ≈ 0 (Critic line), not a sized exposure.
- Sibling in this panel: F1-000003 (debate B) uses the same instrument set with an ATM straddle and the HAR4 forecast deciding
  sign and size; it is a different card (a forecast mapping) and is paid for separately.

## Sources

- [S1] Carr, P. & Wu, L. (2009), "Variance Risk Premiums", Review of Financial Studies 22(3) 1311–1341. PRIMARY (manuscript
  tables, `research/2026-11-12-sweep-2/R-Papers-016`).
- [S2] Dew-Becker, I., Giglio, S., Le, A. & Rodriguez, M. (2017), "The price of variance risk", JFE 123(2) 225–250. PRIMARY
  (NBER w21182 tables, `R-Papers-019`).
- [S3] Bakshi, G. & Kapadia, N. (2003), RFS 16(2) 527–566; Coval, J. & Shumway, T. (2001), JF 56(3) 983–1009 — the
  delta-hedged form (abstract level, `R-Papers-017`); used for the hedge design only.
- Project records: `research/2026-11-12-sweep-2/{README, R-Options-001, R-Papers-016, -017, -019, -020}.md`,
  `scripts/{d7_arith_out, vrp_proxy_arith_out}.md`, `research/2026-11-12-sweep/R-Costs-001`, `killed/F3-00000{1..4}.md`,
  `debate_2026-11-11_F3-000002.md` (V1–V8 lines), `debate_2026-11-11_F3-000003.md` (G2),
  `docs/knowledge/F1/killed/F1-000001.md`, `rubric_d_player_interface.md` §8–9 (D7 SR* = 0; D9 in-market basis and the
  §9.31 hedge-effect test; D10 fixed top-5 rule in force, gaussian_null prepared and NOT in force), docs/05 decision 2.

## Unverified background (kept out of the mechanism)

- Listed SPX option spreads (≈ 0.5–1 % of premium ATM, wider in the wings and 3–10× wider on stress days) are the research
  note's estimates, not measurements; the store has no bid/ask. Every cost line is therefore ASSUMED and the Critic's rule
  must name the proxy multiple at which the edge dies.
- Pre-2023-03-28 OPRA rows are built from subsampled captures (Databento); daily OHLCV of liquid front-month strikes should be
  unaffected, but the flagged-mark count is the check.

## Implementation plan (executed only on SUBMIT AND after the human signs the tradable-set amendment)

Prerequisites (none is a player decision): (1) the human's signature on the tradable-set amendment to docs/05 decision 2
(SPX/SPXW options, daily closes, held to expiry, ES hedge) — **the SUBMIT plan must list it as an open item and may not
assume it**; (2) a cost version with the option proxy (`configs/costs.yaml`) and B5 re-run; (3) INFRA-A-000011
(`options_daily`) adopted with Rubric A full marks; (4) INFRA-B-000007 (options in the engine: daily rows, premium accounting,
SET payoff, cost proxy) adopted with B full marks; (5) a trial_id from the Orchestrator.

Then: `CANDIDATE.yaml` (`family F3_carry_vx`, `strategy src.strategies.f3_vrp_options`, `exposure short_vol`, `tail_hedge
{instrument: SPX options, tag: tail_hedge, rule: "long S 10-delta puts of the cycle's expiry, held to the SET"}`,
`fits_in_sample false`); `configs/f3_vrp_options.yaml` (ES.c.0 1-minute + `options_daily` rows of the SPX root, start
2020-01-17, end 2025-06-30); strategy GRID = [G0, G1, G2] exactly as item 7; `attribution.attribute` → implied_paid = credit −
debit, realized_harvested = SET payoff, hedge_cost = ES `hedge` P&L + put P&L, spread_fees; features: `bs_implied_vol` and
`bs_delta` pure functions registered in `features/registry.yaml`; tests: golden strikes on three dated cycles from the Phase 2
output, SET payoff identity, D12 identity, causality probe on the option rows.
