# Hypothesis card L3 — weekly SPXW at-the-money straddle sold Monday, held to the Friday PM settlement, ES band-hedged (the short-premium line; T0 card; **WITHDRAWN from BOOK-000001's base composition before any screen under amendment A9**)

**Status: T0 research card (worker char, 2026-11-22; revised 2026-11-22 under the coordinator's review
`docs/decisions/2026-11-22-book-design-review.md` A5, A7, A8, A9, A10). Not registered. No store read, no number
computed.** Family at registration (if ever): `F3_carry_vx` (options subfamily). The card is kept as the record of the
design and of why the line is not in the base book: under A9 the designer's honest expectation of K1 against the
nearest measured quantity is **below the card's own K2 cost bar**, and the review's rule ("if the honest expectation
given the placebo is below cost, the line is dropped before any screen, not after") then withdraws it. Ruling (d) of
the review (whether this weekly SPXW claim may be read outside F3-000005's clause) is **PENDING with the owner** and is
only material if the owner also wants the screen run as evidence (BOOK-DESIGN §7, question 6).

## Why the weekly SPXW claim and not the monthly SPX-root straddle (unchanged)

The monthly SPX-root straddle of `trials/T2-spx-premium-to-expiry.md` (G4) cannot be registered: `killed/F3-000005.md`
requires "the premium line on its OWN short strikes … at NW t ≥ 2 on 2020-25 AND 2022-25 before any book", and that
number for the ATM straddle is already measured (σ²_ATM − RV = −0.0034, t −0.39 on 2020-25, F3-000005 K-line).
The weekly claim is a different root and horizon; its premium has never been measured as an outright on the store. The
nearest measurement is the F3-000011 placebo (A9, below).

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** L3 (placeholder H2-VRP-002).

**mechanism (PRIMARY unless marked):** the index variance risk premium (Carr & Wu 2009 RFS; Bollerslev, Tauchen & Zhou
2009). Horizon: Dew-Becker, Giglio, Le & Rodriguez 2017 JFE (R-Papers-019): on the S&P 500 variance curve 1996–2013
only the shortest claims are priced — the one-month zero-coupon variance claim returns −25.6 % a month to the buyer
(Sharpe −1.4), the two-month forward claim −5.6 % (−0.5), three months and beyond ≈ 0; the priced factor is the
transitory realised-variance shock. The one-week claim is the shortest listed claim; its premium is **not sourced**
(R-Papers-019 §3). Store record for the same premium at other horizons: P1 (front ATM SPX-root straddle, 22-session
buy-back, daily ES hedge) gross SR 1.22, t 3.83 on 2010-23 (t 2.79 post-2016; VOL-RESEARCH-002), net 0.32; the ATM
monthly premium on the SPX root 2020-25 ≈ 0 (F3-000005); the one-night near-the-money SPXW premium ≈ 0 (F3-000013);
**the F3-000011 placebo (A9)**: the short-dated SPXW calendar increment on 2,138 non-release windows 2010-2023 is
+0.60 bp of the index at entry per window gross at mids, +4.34 bp pre-2016, −0.58 bp on 2016-2023, against a quoted
round trip c₁ of 8.24 bp. **Counterparty:** buyers of short-dated index protection (Garleanu, Pedersen & Poteshman
2009 RFS, as cited in trials/T2); the post-2022 short-dated buyer base (Beckmeyer, Branger & Gayda 2023, R-Papers-070,
SECONDARY, background only). Public benchmark: Cboe WPUT (weekly ATM put-write, unhedged, R-Peer-002 PRIMARY vendor:
2006-18 gross premium 37 %/yr, DD −24.2 %, beta 0.54) is in `index_daily`; its beta-neutralised leg
(WPUT − T-bill − β·(SPXTR − T-bill), R-Papers-073 design) is this line's reconciliation line, never a PnL claim. All of
P1, WPUT and the placebo are other objects' numbers and are cited as such.

**exact_change (one object; every constant declared; A5, A7, A8 applied):**

* **Clock.** Decision = the first ES.c.0 RTH 1-minute event at or after 09:31 ET of the first NYSE session of each ISO
  week (F3-000015 R1); the latest visible `options_eod` chain is Friday's 16:00 ET row (visible Saturday 00:00:01 UTC,
  A13 ASSUMED).
* **Contract selection (on Friday's chain, point in time).** Among SPXW (PM-settled) contracts expiring on the coming
  Friday (if that Friday is an NYSE holiday, the Thursday PM expiry if listed, else the week is flat), the strike K*
  nearest the parity forward F of that expiry on Friday's chain (forward at min |C − P| as the fwdvar feature does;
  ties → the lower strike) with bid > 0 on both legs. If no such expiry is listed the week is **flat** (no substitution
  by the AM SPX root: that is F3-000005's object).
* **Entry (A5).** SELL L = 2 straddles (the call and the put at K*) at the **first `options_eod` row after the
  decision** (Monday's 16:00 ET quote): quote fill at the bid of each leg (INFRA-B-000013 rule), fill `ts` = 16:00 ET
  of the quote date, **booked when that row is processed, Tuesday 00:00:01 UTC** (A13: the Monday row is not visible
  before then). If Monday is a holiday the first row is Tuesday's (a 3-session hold). One crossing.
* **Exit.** None. Held to the Friday PM cash settlement: payoff max(S_T − K*, 0) + max(K* − S_T, 0) at the official SPX
  close of the expiry date (`index_daily` `SPX` `close`, INFRA-A-000021; until it exists, the INFRA-B-000013
  `settle_source: spx_bars_1600` default); zero exit cost (engine expiry fill).
* **Hedge (A5).** ES.c.0; `Order.tag "L3.hedge"`. The entry IV σ and the parity ratio F/ES are taken from **Friday's
  chain (the selection row)** and the Friday 15:59 ET ES bar — both visible at the decision; they are constants per
  cycle. **Monday night is unhedged** (declared: the straddle's delta at K* ≈ F is ≈ 0; the realised overnight delta is
  reported). The **first hedge check is Tuesday 15:59 ET** (the position is booked at Tuesday 00:00:01 UTC) and then at
  each session's 15:59 ET ES bar to the Thursday of the expiry week: the long straddle's delta is Δ = 2·N(d₁) − 1 per
  straddle, with S = the ES price of that bar × (F_Friday / ES_Friday), K = K*, σ as above, τ = NYSE sessions to the
  Friday close / 252. Hedge target in ES contracts = +L · Δ · 100 / 50 (long ES when the short straddle is short
  delta, S < K*, and vice versa). Re-hedge only when |target − hedge_ES| > 0.10 · L · 100 / 50 (a 0.10 delta band per
  straddle in ES-contract units; Whalley-Wilmott 1997 band form, R-Papers-032; the width is declared, not fitted), to
  the rounded target; fills at the next bar (16:00 ET, `rth_close`). On the expiry Friday the hedge is flattened by
  the 15:59 ET bar order (fill 16:00). No hedge trades on days without a 15:59 bar (half-days: the last RTH bar).
* **Size.** L = 2 straddles fixed (so a half-size D11 run is 1); equity 1,000,000; no vol targeting; the book's sizing
  layer sets the lot count at its annual reset (W2).
* **Tail control.** Size only (Israelov 2019, R-Peer-001; F3-000005's lesson: a put bought at the skew it sells cost
  45 % of the credit). No wing, no VIX switch, no stop.
* **Universe in the config (A7).** Generated causally by script (the RSI-R-000001 pattern): for each Friday PM expiry
  in the window, SPXW calls and puts at the listed strikes within **±10 %** of the SPX close of the Friday two weeks
  before (known before the cycle); ≈ 30k short-lived instruments over 2010-06..2025-06, each with ≤ 10 rows. **If K* is
  not in the universe the week is flat and the miss is counted in K0's coverage.** The engine-time cost is reported from
  the smokes before any gate.
* **Window.** Config start 2010-06-01, **end 2025-06-30 always** (A6; H2 rule 5); the line is NaN → flat after the last
  chain (2023-12-29 without the 149 USD bundle) by W8.

**Costs per week at the card's lots (A8; costs-1.4.0 SPXO + the INFRA-B-000013 quote-fill rule):** half spread 4 legs
× (0.5–1.5 index points × $100) = $200–600 (K0 bounds the quoted spread at ≤ 3 points per leg) + the pre-registered
fixed impact surcharge 4 × 0.50 pt × $100 = $200 (vendor volume unreliable; linear, so the judge's 2×/3× legs scale it)
+ fees 4 × $0.88 = $3.5 + ES hedge ≈ 2–3 trades a week ≈ $30 → **$450–850 a week against a premium of ≈ 1.5 % of S ×
$100 × 2 ≈ $6–14k (5–8 % of premium)**; in index terms **≈ 10–20 bp of S a week per straddle on the 2010-17 index
levels** (S 1,100–2,700; the points-denominated spread and surcharge do not shrink with S), ≈ 5–9 bp at S 4,500. K2's
m₀ is computed on exactly this cost at L = 2.

**expected_rubric_move (written before any number; A9 applied):** see "K1's expected value against the placebo"
below. If the line were run: D2's 3× leg (15–24 % of premium) is the binding engine line; D9: negative skew, a
2020-03-type fortnight loses ≈ 10 % of S per straddle before the hedge; D10 not sparse; D12 `{module, function}`
(implied_paid = Σ premium received; realized_harvested = −Σ payoffs; hedge_cost = −gross of `L3.hedge` fills;
spread_fees); D13 look-ahead probe on the orders.

**falsification:** §K, STOP binding — and, per A9, the expectation written below is itself the first STOP.

**cost_version:** costs-1.4.0 SPXO (fees 0.83 SOURCED + 0.05 ASSUMED per contract-side; `quote_half_spread_mult 1.0`)
plus INFRA-B-000013's `eod_fixed_impact_points: 0.50` (costs-1.5.0 once that trial lands). ES unchanged.

**budget:** 0 of its own; never screened unless the owner rules it (question 6).

**prior_art (nearest dead and the difference — kill-clause clearance; A9, A10 applied):**
* **F3-000011 (A9) — the nearest measured quantity.** `docs/knowledge/F3/scripts/f3_000011_calendar_out.md`:
  the Londono–Samadi calendar (sell 1 ATM straddle of the first SPXW PM expiry E2 on or after the window's end, buy 1
  straddle of the last PM expiry E1 before it, same strike nearest the E2 parity forward, E2 − E1 ≤ 7 days, delta-hedged
  at every SPX close at Black-76 deltas, E1 cash-settled, E2 settled or bought back at the end-day mids), on 2,138
  **placebo** (non-release) windows of 1–5 sessions, 2010-2023, EOD quotes at mids: **placebo mean +0.60 bp of the
  index at entry per window (whole sample), +4.34 bp pre-2016 (515 windows), −0.58 bp on 2016-2023 (1,623 windows)**;
  quoted round trip c₁ 8.24 bp (half spreads 6.72 + fees/ES 1.52). That placebo is the premium of the extra 1–7 days of
  a short-dated ATM straddle, gross at mids, with a daily hedge: the closest thing on the store to L3's weekly claim.
  **Differences:** L3 is a full Monday→Friday outright ATM straddle (no long E1 leg) held to the PM settlement with one
  crossing (no buy-back at the mid), band-hedged (fewer ES trades), sold at the bid (the half spread then sits in K2,
  not in K1). None of these differences adds premium: the long E1 leg of the placebo gives back E1's decay, so the
  outright's gross is larger than the increment's in proportion to its longer life, but its sign and era pattern are the
  same claim's; the last night of the hold is F3-000013's object (≈ 0); the hold-to-settlement removes an exit crossing
  (a cost, not a premium).
* **F3-000005**: see above and A10: the clause's positive requirement (own-strike premium at NW t ≥ 2 on 2020-25 AND
  2022-25 before any book) was written before H2's time blocks; reading it as "K1 on the explore block + the 2020-25 /
  2022-25 lines reported from the scored run" changes a kill clause's sample window and is **PENDING the owner's ruling
  (d)**; the translation is not settled here.
* **F3-000013** (near-the-money next-session SPXW puts at the EOD bid to the PM settlement, last-night premium +1.5–2 %
  of the bid, t ≤ 0.5): the clause's object is the final night of this hold, expected ≈ 0; the premium claimed here would
  be Monday→Thursday. The clause's "retry only with intraday SPXW quotes" binds the one-night object.
* **F3-000009** (SET-eve expiring root puts, prints): one night, SPX root — different. **F1-000003r**: a different payoff
  whose gross is positive at 0× on real quotes — K1 is that line. **F3-000006r (c)**: quotes on every session (owned).
  **RSI-R-000001**: the cost anatomy ($1,277 per fill on proxy spread + impact) is why quote fills and a fixed surcharge
  are pre-registered.

## K1's expected value against the placebo, written before any screen (A9) — and the consequence

* **Gross (K1).** The placebo says the marginal short-dated ATM premium on these quotes is ≈ +0.6 bp of the index per
  1–7-day increment over 2010-23 (+4.3 pre-2016, −0.6 after). Scaling the increment to a 4-session outright claim
  (life ≈ 1.5–4 × the increment's) gives an expected weekly gross of **≈ +1 to +8 bp of S on 2010-06..2017-12** (the
  upper end only if the pre-2016 rate persists through 2016-17), against a weekly r_w sd of ≈ 90 bp on ≈ 390 weeks
  (SE ≈ 4.6 bp): **K1's t is expected in 0.2–1.7, i.e. below 2.** The literature's proportional premium (Dew-Becker:
  13.7 % of straddle premium, ≈ 20 bp of S a week) is the OTC monthly claim of 1996–2013 and is contradicted on these
  quotes by F3-000005 (monthly ATM 2020-25 ≈ 0), F3-000013 (one night ≈ 0) and the placebo (increment ≈ 0 after 2015).
* **Era (K1-era, 2014-17).** Expected ≈ 0 to +4 bp (the 2016-23 placebo is negative): **t ≥ 1.5 not expected.**
* **Cost (K2).** Expected gross +1 to +8 bp against a cost of 10–20 bp of S a week at L = 2 (A8): **m₀ ≈ 0.1–0.8, far
  below the ≥ 3 bar; mean net < 0.** Even at the literature's 20 bp of S the bar needs 30–60 bp: **K2 fails at any
  expectation the record or the literature supports.**
* **Consequence (the review's rule).** The honest expectation given the placebo is below cost → **the line is dropped
  before any screen.** BOOK-000001's base composition is {L1, L2}. L3 re-enters only if the owner rules (BOOK-DESIGN §7
  question 6) that the §K screen may run as **evidence** (unscored; it would settle the weekly claim on 2010-17 at the
  cost of an Implementer day) **and** K1/K2 pass — in which case ruling (d) becomes material. The designer's
  recommendation is not to run it: a screen expected to fail is exactly what the K-line discipline exists to avoid, and
  under ruling (a)'s recommended counting a screened line costs N.
* **What this says about the family.** Every ATM or near-the-money short-premium expression measured on the owned EOD
  quotes (monthly SPX root 2020-25, one-night SPXW, the ≤ 7-day SPXW increment) is at or below cost; the recorded premium
  on 2020-25 sits in the wings (VIX² − RV t 4.0, F3-000005) and the long-sample wing strip (sweep-4 M17) is
  BLOCKED-BY-SOURCE on F3-000006r clause (b) (a tail hedge that pays on rebound days). A short index-premium line on
  owned data therefore needs an owner ruling on clause (b), not a better ATM design (BOOK-DESIGN §7 question 7).

## §K Pre-committed component lines (the record of the design; run only on the owner's ruling as evidence; Implementer, explore block 2010-06-01..2017-12-31, `Store.as_of` with T ≤ 2017-12-31 23:59:59 UTC, committed before the script; unscored; STOP binding)

Weekly sample: every ISO week with a listed SPXW Friday PM expiry; the sold pair = the rule's K* on Friday's chain;
"sold at" = Monday's 16:00 bid; payoff at the Friday SPX close (from the SPX 1-minute 16:00 bar until INFRA-A-000021
exists, ASSUMED); band-hedge P&L at the SPX 15:59 bars with the rule's band, first check Tuesday (A5).

| line | definition | threshold | expected (A9) |
|---|---|---|---|
| K0 coverage and quotes | share of weeks with a listed expiry, both legs bid > 0 at Monday 16:00, quoted spread ≤ 3 index points per leg, K* inside the ±10 % universe; parity-forward residual at K* ≤ 1 point | ≥ 85 % of weeks; residual ≤ 1 | pass |
| K1 premium, own strikes (mark-free) | r_w = (bid_call + bid_put at Monday 16:00 − payoff at Friday's close − band-hedge P&L) / S_Monday; NW(1) t of the mean, equal-weighted, 2010-06..2017-12 | t ≥ 2 | t 0.2–1.7: **fail expected** |
| K1-era | the same on 2014-01..2017-12 | t ≥ 1.5 | fail expected |
| K2 cost | K1 net of the A8 cost at L = 2 (Monday half spread per leg + 0.50 pt per contract + fees 0.88 per contract-side + ES hedge costs): mean > 0; m₀ = gross / cost | mean > 0; m₀ ≥ 3 | m₀ 0.1–0.8: **fail expected** |
| K3 tail | the 2011-08-01..08-12 and 2015-08-17..08-28 weeks printed; the worst week's share of the block's total | ≤ 25 % | — |
| reported, no verdict | the 25Δ strangle's K1 on the same weeks (where the weekly premium sits); hedge trades per week; the Monday-night realised delta; the straddle's entry IV vs the Friday VIX | — | — |

## Data facts relied on

`options_eod` SPX + SPXW 2010-01-04..2023-12-29 (OptionsDX, 16:00 ET snapshot, bid/ask/sizes, no OI, vendor volume
unreliable; empty = unavailable, bid 0 = no bid; a row of quote date D is visible D + 1 day 00:00:01 UTC, ASSUMED);
`ES.c.0` 1-minute; `index_daily` `SPX` daily close **does not exist** (engine.md "Open item") → INFRA-A-000021;
`SPX.SET` is the AM root's value, not used. 2024-01..2025-06 chains need the 149 USD bundle.

## Sources

Dew-Becker, Giglio, Le & Rodriguez 2017 JFE (PRIMARY, R-Papers-019); Carr & Wu 2009 RFS; Bollerslev, Tauchen & Zhou
2009 RFS (R-Papers-018); Garleanu, Pedersen & Poteshman 2009 RFS (as cited in trials/T2); Whalley & Wilmott 1997
(R-Papers-032); Israelov 2019 (R-Peer-001); Cboe WPUT (R-Peer-002), PUT methodology (R-Events-003), Israelov & Nielsen
2015 (R-Papers-073); VOL-RESEARCH-002 §1 (P1 record); `docs/knowledge/F3/hypothesis_F3-000011.md` R1 items 3–8 and
`scripts/f3_000011_calendar_out.md` (the placebo); `killed/F3-000005, 9, 11, 13`, `killed/F3-000006r`,
`killed/F1-000003r`, `docs/knowledge/RSI-R/RSI-R-000001.md`; `docs/infra/engine.md`; `configs/costs.yaml` costs-1.4.0;
`docs/decisions/2026-11-22-book-design-review.md` §1 A5–A10, §3 (d), §4.1–4.2.
