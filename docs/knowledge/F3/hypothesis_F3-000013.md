# Hypothesis card F3-000013 — last-day SPXW put premium: sell the next-session-expiring PM SPXW puts in [0.98, 1.00] × the chain's underlying at the 16:00 bid, static hedge, hold to the PM cash settlement at the SPX close, every eligible weekday night 2010–2023

**R1 card. Committed before any number is computed from the store for this card (Red Team P3 rule).** Task RSI-PANEL-006
(Phase 2 panel, run_e17ea14a45fa); no ledger slot, no score, no engine, no evaluator. Source card:
`research/2026-11-15-sweep-4/README.md` POOL-READY-ON-OWNED-DATA rank 1 (placeholder **F3-OPT-O**). Everything from "The 8
fields" on is fixed at this commit; the Critic's R2 KILL rules follow in their own commit
(`debate_2026-11-15_F3-000013.md`); the R3 scripts are written only after both. Every later number is a `Store.as_of`
stand-in (main-checkout canonical store, snapshot expected `20163b17e003…`, as-of ≤ 2025-06-30 23:59:59 UTC) and
UNVALIDATED (CLAUDE.md rule 6).

Before any of this was written the Proposer read `docs/infra/store.md` § INFRA-A-000014 (first, as the brief requires),
the panel-3 template (`hypothesis_F3-000011.md`, `debate_2026-11-15_F3-000011.md`, `killed/F3-000011.md`),
`killed/F3-000008.md`, `killed/F3-000009.md`, `killed/F2-000010.md`, the sweep-4 notes R-Papers-027, R-Regime-003,
R-Micro-003, R-Costs-008 and sweep-3 R-Costs-003, and `configs/costs.yaml`. Only instrument NAMES and partition
directories were listed (no value read): `bars_1m` holds `SPX`, `ES.c.0` (year partitions from 2010) and 65 quarterly
`ES.F.<expiry>` contracts from `ES.F.2010-06-18`.

## Coordinator rulings this card is bound by (ledger note, quoted from the task brief)

- **(ii)** "the F3-000009 clause samples '2020-25 AND 2022-25' end in 2023 on owned data — the pre-registered K1 pair is
  **2010-2023 AND 2017-2023**; 2020-2023 and 2022-2023 are reported for the clause's reading; the 2024-25 leg is
  BLOCKED-BY-DATA and would be required before any scored trial."
- **(iii)** "a same-expiry wing justified by AFT counts as a sourced wing construction for F3-000005's clause (relevant to
  G1/G2 variants only)."

## Data facts this card is bound by (store.md § INFRA-A-000014, PRIMARY = the project's own infra record)

1. OptionsDX quotes are a **16:00 ET snapshot** (`QUOTE_READTIME` = 16:00 on every row); 2022-07-01 .. 2022-12-30 SPX /
   SPXW rows are historicaldata.net **16:15** closing quotes (the **seam**; hdn `underlying_close` = official close).
2. `close` = vendor LAST, stale → **never used**. No `open_interest`. Vendor `volume` unreliable → **never a filter**;
   a put is tradable iff **bid > 0** (the sale is at the bid; ask is needed only for the half-spread cost line).
3. Roots inferred: the third-Friday (AM monthly) chain = SPX root; everything else SPXW (PM). The store therefore has no
   SPXW chain on third Fridays (2022-H2 hdn rows may carry one; this card excludes AM-monthly dates in every era).
4. SPXW weekday listings: Wed from 2016-02-23, Mon from 2016-08-15, Tue from 2022-04-18, Thu from 2022-05-11; before
   that Fridays + end-of-month (R-Regime-003, PRIMARY). 2018-12-05 is a listed expiry on a closure (not a session).
5. The vendor misses 35 SPX sessions (absent). `available_ts` = next UTC day 00:00:01 (the 16:00 decision is a
   favourable stand-in timing, recorded, as in every earlier panel).
6. **The chain lags the ES 16:00 print**: in F2-000010, 34 % of the OptionsDX parity-basis variance was the ES move over
   the last five minutes before 16:00 (b_pts = 0.03 + 0.26 × move, t 8.2; `killed/F2-000010.md`). Hence the entry
   reference is the chain's own `underlying_close` S_D, never an ES or SPX price from another clock (R-Micro-003 design
   rule), and K0 reports the lag diagnostic.

## Reopen clauses this card answers (quoted verbatim from the failure library)

`killed/F3-000009.md` do_not_retry_unless: "Retry only with (a) quotes on H_k (DATA-MEMO M3 or more) showing the night
premium at the BID, not at a print (F1-000003r "real quotes"), AND **(b) a DOLLAR-weighted premium line (premium received
- payoff - hedge, over premium) at NW t >= 2 on 2020-25 AND 2022-25 (here t 1.30 / 0.48), AND (c) m0 = gross / cost >= 3
at the engine cost (here 1.81; the 3x leg cannot be positive below 3)**, AND DD10 <= 15 % (here 29.7 %)."

`killed/F3-000008.md` do_not_retry_unless (closed-weekend object): "dead on this data: any equal-weight OTM put set of the
next SPX-root monthly with a band inside [0.80, 1.00] x spot, sold at the SET-day cbbo … Retry only with (a) NEW weekends
… on which the closed-weekend hedged return passes NW t <= -2 on the whole pre-registered sample …". This card holds
**no weekend** (every span is one weekday night) and **no monthly** put: it is not that object. The weekend
close-to-close evidence is produced separately in Part B (`research/2026-11-15-sweep-4/WEEKEND-PROBE.md`), not here.

`killed/F3-000011.md` (event-keyed SPXW calendars, dead at K1-a: event − placebo +3.50 bp, t 0.56): "dead on this data:
any short-dated SPX/SPXW straddle or calendar sold across a scheduled FOMC or CPI release and delta-hedged at daily
closes … Retry only with (a) a conditioning variable that is pre-registered and sourced … AND (b) a tail construction
across the release …". This card is **not event-keyed**: every eligible night is sold, releases included or not; the
release nights are a reported split, never a filter.

| clause | how this card meets it |
|---|---|
| F3-000009 (a) quotes at the bid | the sale is at the 16:00 (seam: 16:15) quoted **bid** of each put; no print is used |
| F3-000009 (b) dollar weighting | K1 = Σ(bid − payoff + hedge P&L) / Σ bid over every sold put, one lot per strike (premium-weighted, i.e. dollar-weighted); equal-weight reported, never used |
| F3-000009 (b) samples | per ruling (ii): **2010–2023 AND 2017–2023** (verdict); 2020–23 and 2022–23 reported; the 2024–25 leg BLOCKED-BY-DATA |
| F3-000009 (c) m0 ≥ 3 | K2: m0 = gross at the mid / (quoted half spread + sourced fees + ES round trip) ≥ 3 |
| F3-000009 DD10 ≤ 15 % | K3 (with skew > −2) |
| difference from F3-000009 | PM **SPXW** contract cash-settled to the SPX close (not the SPX-root SOQ), sold at a quoted bid (not an open print), **every eligible weekday night** 2010–2023 (not 66 monthly SET eves), 14 years of quotes |

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F3-000013

**mechanism (PRIMARY sources only):** Short-dated (weekly, SPXW) S&P 500 options price a negative-jump tail "an order of
magnitude larger than the corresponding return variation estimates obtained from actual equity return data"; at a
one-week tenor deep-OTM relative prices "are largely independent of the level of diffusive volatility" (Andersen,
Fusari & Todorov 2017, JF 72(3), R-Papers-027, PRIMARY; the source's own caveat: not a seller's return after costs).
Delta-hedged S&P 500 option returns are negative over the overnight period (Muravyev & Ni 2020, R-Papers-021, **sign
only**). Who pays: buyers of the shortest-dated near-the-money puts pay the dealer for the overnight jump risk that the
dealer cannot delta-hedge while the cash market is closed. Why it could persist: the night cannot be hedged, and the
event density is set by the listing grid (R-Regime-003). Project evidence (not a source of the mechanism): the expiring
SPX-root put's last-night hedged premium is +64 % of its close print, t 4.17 (2020-25) / 2.72 (2022-25), **equal-weight
on prints** (killed/F3-000009 reusable evidence) — but dollar-weighted only t 1.30 / 0.48.

**exact_change (single logical change: one strategy config, no engine change; every constant fixed now):**

1. *Eligible nights.* D = an SPX session (RTH bars in `bars_1m` SPX) in 2010-01-04 .. 2023-12-28; **E = D + 1 calendar
   day** must (a) be an SPX session, (b) carry an `SPXO.SPXW.<E>` expiry in the store, (c) NOT be an SPX-root AM monthly
   date (any date with an `SPXO.SPX.<E>` series that is a third Friday or its holiday-shifted session — operationally:
   E has an `SPXO.SPX.<E>` series in the store; the AM monthly calendar is the store's own root rule). So weekends
   (Fri → Mon) and holiday spans are excluded by construction, and so are AM-settled dates. Expected count by era
   (from R-Regime-003, before any number): ≈ 40/yr 2010-01 .. 2016-02 (Thu → Fri, plus end-of-month SPXW where D+1 is a
   weekday EOM), ≈ 90/yr 2016-02-23 .. 2022-05-10 (Tue → Wed and Thu → Fri; Monday expiries are reached only across a
   weekend, so they never qualify; Mon → Tue from 2022-04-18), ≈ 190/yr from 2022-05-11 (Mon → Tue, Tue → Wed, Wed → Thu, Thu → Fri).
   Reported by era and by weekday of E.
2. *Put set (G0).* At D's snapshot, every `SPXO.SPXW.<E>.P.<K>` row dated D with **bid > 0** and
   **K / S_D ∈ [0.98, 1.00]**, S_D = the chain's own `underlying_close` on D (median over the E-expiry rows dated D;
   one value per night). One lot of each such strike (**dollar weighting** = premium weighting across strikes and
   nights). Nights with no such put are uncovered (K0).
3. *Entry.* Sell at the **bid** of D's snapshot. *Exit.* None: cash settlement at the **SPX official close on E**,
   payoff max(K − X_E, 0).
4. *Settlement price X_E (stated rule).* X_E = `close` of the **last `rth` 1-minute bar of `bars_1m` SPX on E** (the
   closing-print minute, normally the bar labelled 16:00 ET; 13:00 on a half day). Compared, in the output, with the
   E chain's own `underlying_close` on E (the E-expiry rows dated E; vendor 16:00 snapshot), distribution in bp.
5. *Hedge (two variants, both reported; the verdict uses H-chain).* Static: put on at D, off at E's close, no rebalance.
   Seller position delta = −Δ per put (Δ < 0 for a put, so the seller is long |Δ|); the hedge sells |Δ| index units, so
   **hedge P&L per put = Δ_D × (X_E − ref_D)**, Δ_D = the chain's `delta` on the row (fallback when null or outside
   (−1, 0): Black-76 delta from the mid's own implied vol, F = S_D, τ = 1/365 per calendar day D → E; count reported).
   - **H-chain (verdict):** ref_D = S_D (the chain's `underlying_close`), X_E as item 4 — mark-free, both ends on the
     reference the option was priced against (R-Micro-003 rule), the brief's formula "hedge P&L = −Δ_D × (SPX close_E −
     S_D)" with the seller's sign written out.
   - **H-ES (tradable, reported, sign-checked by R2):** the hedge is ES at the **first ES bar after the snapshot** =
     `ES.c.0` bar labelled 16:00 ET on D (start-labelled, its close is the 16:01 price), closed at the close of the
     `ES.c.0` bar labelled 15:59 ET on E (the 16:00 price); hedge P&L = Δ_D × (ES_exit − ES_entry) in index points
     (ES/SPX one-night carry ignored, stated). Both bars must have the same `contract_id`; on a roll night the entry
     contract's `ES.F.<expiry>` bars are used; if absent the night has no H-ES line (counted).
   - Unhedged line reported (hedge P&L = 0).
6. *P&L.* Per night, one lot of each strike: n_D = Σ_puts (bid − max(K − X_E, 0) + Δ_D (X_E − ref_D)) in index points
   (× 100 = USD); b_D = Σ bid; gross at the mid g_D = n_D + Σ (ask − bid)/2 (rows with ask missing: half spread = 1 tick
   of the bid, counted). Per-put normalised return r_D = 10⁴ · n_D / (k_D · S_D) bp of SPX per put (k_D = puts sold),
   used for skew / drawdown only.
7. *Costs (per night).* (i) quoted half spread Σ (ask − bid)/2 (already paid inside the bid fill; charged in K2 against
   the mid gross); (ii) **sourced fees** per contract (entry only; cash settlement has no fee, costs.yaml): Cboe
   customer SPX/SPXW 0.36 (premium < 1.00) / 0.45 (≥ 1.00) + SPX index-licence surcharge 0.17 + **SPXW execution
   surcharge 0.13** (SR-CBOE-2020-011: R-Costs-003, R-Costs-008, PRIMARY) + clearing 0.05 + broker 0.65 (costs-1.3.0,
   ASSUMED) = **1.36 / 1.45 USD**; costs-1.3.0's 1.30 reported; (iii) **ES hedge round trip**: |Σ Δ_D| · 100 / 50 ES
   contracts × 2 sides × 14.83 USD (costs-1.3.0 ES stand-in: 1 tick half spread + fees), fractional contracts allowed
   (stated).
8. *Samples (by D).* Verdict: **2010–2023** and **2017–2023** (ruling ii). Reported: 2020–2023, 2022–2023, ex-2020,
   ex-2022, ex-seam (2022-07-01 .. 12-30 removed), by era (pre-2016-02-23 / to 2022-05-10 / from 2022-05-11), release
   nights (E carries FOMC / CPI / NFP) vs non-release nights (split only).
9. *Seam.* 2022-H2 nights use hdn 16:15 bids against hdn `underlying_close` (official close): internally consistent;
   flagged and an ex-seam line reported; no blending.
10. *K0 lines.* (a) eligible nights per year and era; (b) quoted coverage = covered nights / eligible nights, and puts
    per covered night; (c) **lag diagnostic**: e_D = S_D − X_D (chain `underlying_close` minus the last RTH SPX bar on
    D), regressed on the ES move 15:55 → 16:00 (`ES.c.0` close of bar 15:59 − close of bar 15:54) and separately on
    the SPX move over the same minutes; slope, NW t, R², and |e_D| p50 / p95 in bp, per source (OptionsDX vs hdn);
    (d) the settlement comparison of item 4; (e) delta fallback share.
11. *Grid (budget 3):* **G0** puts only (verdict). **G1** = G0 + SPXW calls of E with K / S_D ∈ [1.00, 1.02], bid > 0
    (straddle; reported). **G2** = G0 + one same-expiry long put per short put at the strike nearest 0.97 · S_D bought
    at its **ask** (the AFT same-expiry wing, ruling iii; a put spread; reported for K3's skew / DD10 only). Neither G1
    nor G2 can rescue a G0 K1 failure (the mechanism line is G0's).

**expected_rubric_move (claims, before any number):** K1 positive and NW t ≥ 2 on both samples if AFT's one-day tail
price survives realisation at the bid. Proposer's own expectation, honestly stated: positive in premium units (F3-000009's
prints said so equal-weight), **doubtful in dollars** — near-the-money 1-day puts are cheap (UNVERIFIED arithmetic: an
ATM 1-day put at σ ≈ 15 % is ≈ 0.4 · σ · √(1/365) · S ≈ 0.31 % of S; at 98 % moneyness far less), a 2–4 % down night
pays out many nights of premium, and the bid sits one half spread below the mid on a premium of a few points. K2 is
expected to bind: the half spread on a 1-point put is 0.05–0.10 and the ES round trip ≈ 0.6 |Δ| points per put
(UNVERIFIED). D10 friendly by count. D9: 2020-03 and the 2022 CPI mornings are one-night gaps on every lot.

**falsification:** the Critic's pre-committed KILL rules (R2) applied verbatim by `scripts/f3_000013_*.py`
(`Store.as_of` only). **Proposer's own pre-commitment: KILL if the 2017–2023 dollar-weighted H-chain K1 ratio has NW
t < 2, or if m0 < 3 on 2010–2023.**

**cost_version:** costs-1.3.0 (ES stand-in; option fee 1.30 reported) + sourced SPX/SPXW fees (R-Costs-003 / -008) as
the K2 line; the option spread is the chain's own quote, not the costs-1.3.0 SPXO proxy. A scored trial needs a
quote-fill SPXW cost class (proposed INFRA item, R5 if SUBMIT).

**budget:** 3 (G0, G1, G2) if SUBMIT. 0 spent.

**prior_art:**
- **killed/F3-000009** (SET-eve, SPX-root monthly puts at the open print, held to the SOQ, dead on costs): its
  do_not_retry_unless **(b)** "a DOLLAR-weighted premium line (premium received - payoff - hedge, over premium) at NW
  t >= 2 on 2020-25 AND 2022-25 (here t 1.30 / 0.48)" and **(c)** "m0 = gross / cost >= 3 at the engine cost (here
  1.81; the 3x leg cannot be positive below 3)" are met by construction as K1 and K2 (samples per ruling ii).
- **killed/F3-000008** (SET weekends, SPX-root monthly OTM puts, cbbo, dead at K1: closed-weekend hedged return
  +0.0108, t 0.43 on 2020-25; DiD fails). Not this object: no weekend, no monthly.
- **killed/F3-000011** (event-keyed SPXW calendars, dead at K1-a, +3.50 bp t 0.56). Not this object: not event-keyed,
  no calendar, no release conditioning.
- **Difference:** the PM SPXW contract with a cash settlement at the SPX close, sold at the quoted bid, on **every
  eligible weekday night** 2010–2023 (≈ 1,500+ nights expected), not keyed to any event; the premium tested is the
  last-night premium of the expiring weekly, dollar-weighted.

## Sources

- [R-Papers-027] Andersen, Fusari & Todorov (2017), JF 72(3) — PRIMARY (short-dated jump-tail pricing).
- [R-Papers-021] Muravyev & Ni (2020) — sign of the overnight delta-hedged option return only.
- [R-Regime-003] SPXW expiry chronology (Cboe releases / circulars) — PRIMARY.
- [R-Micro-003] Wallmeier (2024), JFM — PRIMARY (EOD quote asynchrony; hedge with the chain's own underlying).
- [R-Costs-003] / [R-Costs-008] SR-CBOE-2020-011 — PRIMARY (customer 0.36 / 0.45, licence 0.17, SPXW surcharge 0.13).
- Project records: `killed/F3-000008.md`, `killed/F3-000009.md`, `killed/F3-000011.md`, `killed/F2-000010.md`,
  `configs/costs.yaml`, `docs/infra/store.md` § INFRA-A-000014.

## Implementation plan

Written in R5 only if the verdict is SUBMIT.
