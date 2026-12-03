# Hypothesis card F3-000011 — event-spanning SPXW variance: short the PM expiry that spans an FOMC / CPI release, long the neighbouring PM expiry that does not (Londono–Samadi treatment − control), delta-hedged, 2010–2023

**R1 card. Committed before any number is computed from the store for this card (Red Team P3 rule).** Task RSI-PANEL-003
(Phase 2 panel, run_e17ea14a45fa); no ledger slot, no score, no engine, no evaluator. Source card:
`research/2026-11-13-sweep-3/README.md` POOL-READY-IF-<data> rank 2 (placeholder **F3-OPT-G**). Its data condition is met
by INFRA-A-000014 (adopt seq 147, master 993c9cd): OptionsDX SPX product in `options_eod`, source
`optionsdx.options_eod`, 2010-01-04 .. 2023-12-29. Everything from "The 8 fields" on is fixed at this commit; the Critic's
R2 KILL rules follow in their own commit (`debate_2026-11-15_F3-000011.md`); the R3 scripts are written only after both.
Every later number is a `Store.as_of` stand-in (main-checkout canonical store, snapshot expected `20163b17e003…`, as-of
≤ 2025-06-30 23:59:59 UTC) and UNVALIDATED (CLAUDE.md rule 6).

Before any of this was written the Proposer read `docs/infra/store.md` § INFRA-A-000014 and the panel-2 template
(`hypothesis_F3-000010.md`, `debate_2026-11-13_F3-000010.md`, `killed/F3-000010.md`). Only instrument NAMES and partition
directories were listed (no value read): `index_daily` holds no plain `SPX` instrument (store.md table: VIX, VVIX, VIX3M,
VIX9D, VIX6M, VIX1D, SKEW, SPX.SET); `bars_1m/instrument=SPX` has year partitions 2008–2025.

## Data facts this card is bound by (store.md § INFRA-A-000014, quoted or paraphrased, grade PRIMARY = the project's own infra record)

1. OptionsDX quotes are a **16:00 ET snapshot**, 15 min before the 16:15 index-option close.
2. `close` = the vendor LAST stored flat (O = H = L = C), "not a closing print, and it can be days old" → **never used**;
   every price in this card is a quote mid (bid + ask)/2 or a quoted side.
3. No `open_interest` on OptionsDX rows → not used.
4. Vendor `volume` unreliable ("about half of the vendor's volume > 0 contract-days … have no OPRA print") → **never used**
   as a liquidity or trade filter; coverage = bid > 0 AND ask > 0.
5. Roots inferred: third-Friday chain = SPX (AM), everything else SPXW (PM). So the store has **no SPXW PM chain on a
   third Friday** (the vendor carries the AM series there). SPXW weekday expiries exist only from Wed 2016-02-23,
   Mon 2016-08-15, Tue 2022-04-18, Thu 2022-05-11; before 2016 SPXW = Fridays + end-of-month.
6. 2022-07-01 .. 2022-12-30 SPX / SPXW rows come from historicaldata.net (16:15 quotes, with OI) — the **seam**.
7. The vendor misses 35 SPX sessions (absent, not empty).
8. `available_ts` = next UTC day 00:00:01.

## Reopen conditions this card answers (quoted verbatim from the failure library)

`killed/F3-000010.md` do_not_retry_unless (verbatim): "dead on this data: any SPX-root monthly (>= 7 DTE) straddle or
near-ATM short-vol position held across a scheduled FOMC or CPI release on daily closes, delta-hedged or not, under the
costs-1.3.0 proxy - the release-day seller return does not exceed the non-release-day return at all (t -0.47 / -0.31), so
no cost model rescues it. Retry only on short-dated expiries where the release is most of the option's variance (SPXW
dailies, the Londono-Samadi treatment - control design = F3-OPT-G), with (a) at least 3 years of SPXW chains (DATA-MEMO
M4 or a free OptionsDX file that contains SPXW, R-Costs-005), AND (b) a pre-registered realised line (seller's hedged
calendar P&L, event - placebo) at NW t >= 2 on the whole sample AND outside 2022 (the 2022-H2 pilot is negative, t -1.06,
carried by the 2022-09-13 and 2022-11-10 CPI shocks), AND (c) the cost line priced on quotes, not the 2 % proxy (quoted
half spread is ~ 1/15 of the proxy+impact charge on the 2022-H2 SPXW calendar: 0.58 vs 8.79 pts)."

| clause | how this card meets it |
|---|---|
| short-dated, release = most of the variance | E2 is the FIRST SPXW PM expiry on or after the release day; on 2016+ dailies E2 has 1–2 sessions of life at entry, the release day among them |
| (a) ≥ 3 years of SPXW chains | the free OptionsDX file (R-Costs-005 route) is in the store: SPXW 2010-01-04 .. 2023-12-29 = **14 years** (16,994,072 SPXW rows, store.md counts) |
| (b) pre-registered realised line, NW t ≥ 2 on whole AND outside 2022 | K1 below = the seller's delta-hedged calendar P&L (short E2, long E1, same strike), event − placebo, NW t on **2010–2023** AND on **2010–2023 ex-2022** (calendar year 2022 removed entirely, so both the 2022-H1 OptionsDX and the 2022-H2 hdn rows and both named CPI shocks are out). Fixed here, before any number |
| (c) cost line on quotes | cost = the chain's own (ask − bid)/2 at every crossing (entry 4 legs, early E2 buy-back 2 legs), plus costs-1.3.0 fees and the ES hedge stand-in; the 2 % proxy is **not** used. Settlement legs are cash-settled (no crossing) |

Other records (from `hypothesis_F3-000010.md`, still binding): `killed/F3-000005.md` (own-strike premium line before any
book: K1 is on the book's own strikes, event-conditioned — not a band or a VIX switch); `killed/F2-000004.md` (the traded
object is the options-implied move for the release, not an ES dates-only book). F1-000003r "real quotes": met (bid / ask
on every marked leg).

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F3-000011

**mechanism (PRIMARY sources only):** Option expiries that span a scheduled macro release are priced higher than
adjacent expiries that do not: ATM IV +44 bp (GDP) to +134 bp (FOMC) on 7–21-day S&P 500 options, ex-ante VRP up to
+44 % for FOMC (Londono & Samadi 2023, Fed IFDP 1376, Table 3; R-Papers-024, PRIMARY; caveat in the source itself: an
ex-ante price gap, not a realised seller return). The realised event-day variance premium in one-day E-mini options is
positive and larger on FOMC days (Wright 2020, NBER WP 28306, Table 5; R-Papers-025, PRIMARY for the existence of the
line; **its sign convention is UNVERIFIED** — no network in this task; used for nothing but the claim's direction, and
that direction is UNVERIFIED). Who pays: buyers of release insurance in the expiry that spans it. The seller of the
spanning expiry, hedged by the adjacent non-spanning expiry, is paid the event share of the variance price and carries
the release jump. Project evidence (not a source of the mechanism): the ex-ante SPXW gap replicated on 2022-H2
(+1.16 vol pts, t 5.5) while the realised 2022-H2 calendar was negative (−17.96 pts, t −1.06) (`killed/F3-000010.md`).

**exact_change (single logical change: one strategy config, no engine change; every constant fixed now):**

1. *Releases.* `macro_events`: **primary set** = `MACRO.FOMC` with `scheduled = true` ∪ `MACRO.CPI`; **secondary line**
   = `MACRO.NFP` (reported, carries no verdict). Release session D = NY date of `event_ts` (CPI / NFP 08:30 ET, FOMC
   14:00 ET; both before the 16:00 PM settlement on D). A day carrying FOMC and CPI is one event. D must be a session
   with SPX RTH bars; otherwise the release is out of structure (counted).
2. *Expiry set per era (SPXW, PM-settled only; the AM SPX root is never a leg).*
   - **pre-2016 era (D < 2016-02-23):** SPXW **Friday** expiries only (end-of-month / quarterly SPXW chains excluded:
     the brief's "Fridays only"; they are a different listing family).
   - **2016+ era (D ≥ 2016-02-23):** every SPXW expiry date in the store (Wed from 2016-02-23, Mon from 2016-08-15, Tue
     from 2022-04-18, Thu from 2022-05-11, Fridays, end-of-month), as listed by the `SPXO.SPXW.<expiry>` instrument ids.
   - Third Fridays carry no SPXW PM chain in the store (fact 5); they are simply absent from the set.
3. *Treatment / control legs.* **E2** = the earliest expiry in the set with date ≥ D (settles at the SPX close of E2,
   i.e. after the release). **E1** = the latest expiry in the set with date < D (settled before the release). Structure
   requires E2 − E1 ≤ 7 calendar days (else out of structure, counted; this drops the pre-2016 windows that straddle a
   third Friday). **Entry session Q** = the session immediately before E1 (E1 has one session of life left at entry).
4. *Strike and prices.* At Q's snapshot: mids m = (bid + ask)/2 of rows with bid > 0 AND ask > 0. K = the strike within
   ±3 % of X_Q with all four legs (C/P × E1/E2) two-sided, nearest to the E2 parity forward F2 = K0 + C2 − P2 (K0 =
   the qualifying strike nearest X_Q; then re-chosen once nearest F2; r = q = 0). Same strike for both expiries.
5. *Trade.* At Q: **sell 1 E2 straddle, buy 1 E1 straddle** at K, at the Q mids (gross) — the Londono–Samadi treatment −
   control calendar. E1 cash-settles at |X_E1 − K|. E2: if E2 = D, cash-settles at |X_D − K|; if E2 > D, **bought back
   at D's snapshot mids** (both E2 legs must be two-sided at K on D). No other exit, no stop.
6. *Hedge (instrument and time).* **SPX index, last RTH 1-minute bar of each session (`bars_1m`, the closing-print
   minute, 16:00 ET)**, rebalanced at every session close from Q to the exit session. Why: SPXW PM legs settle to the
   SPX close (R-Micro-001), so the hedge, the marks and the settlement share one price, and it is synchronous with the
   16:00 OptionsDX snapshot; `index_daily` has no SPX close (the brief's alternative does not exist in the store); the
   ES 16:00 bar would add an ES–SPX basis term that has nothing to do with the release. For a scored trial the
   tradable hedge is ES (engine) — its cost is charged here as the ES stand-in (item 7). Hedge ratio: Black-76 deltas
   on F_t = X_t · F2_Q / X_Q with each leg's Q mid IV held fixed (sticky strike), τ = calendar days from the session's
   16:00 to the expiry's 16:00 / 365; position h_t = Δ_E2(t) − Δ_E1(t) SPX units (Δ_E1 = 0 from E1 on).
7. *P&L and costs (per calendar, index points, then bp of X_Q).* g = (C2 + P2)_Q − V2_exit − (C1 + P1)_Q + |X_E1 − K| +
   Σ_t h_t (X_{t+1} − X_t), with V2_exit = |X_D − K| (settled) or the D mid straddle (bought back). r = 10⁴ · g / X_Q
   (bp). **Cost on quotes (clause c):** Σ over crossings of (ask − bid)/2 at that snapshot (Q: 4 legs; D: 2 legs if
   E2 > D), + costs-1.3.0 SPXO fees 1.30 USD per contract per side (0.013 pts) per crossing, + ES stand-in 14.83 USD per
   ES contract per side on |Δh| · 100 / 50 ES at entry, every rebalance and the unwind (points = USD / 100). No proxy,
   no sqrt impact (one lot, quoted size not modelled; stated). m × cost: the half-spread term × m, fees and ES × 1.
8. *Placebo.* Every session D in the sample that is NOT a release day (no FOMC — scheduled or not —, CPI or NFP on D)
   AND has no such release in (E1 16:00, D 16:00], built with items 2–7 unchanged (same era rule, same E1 / E2 / Q
   construction, same exit rule). Event windows that contain another release in (E1 16:00, D) are kept and flagged
   ("adjacent"), and reported with and without.
9. *Sub-samples (by D).* **Whole** = 2010-01-04 .. 2023-12-29; **ex-2022** = whole minus calendar 2022; **2016–2023** =
   D ≥ 2016-02-23 (weekday dailies exist); also reported, no verdict: 2010–2015, 2022 alone, ex-2022-H2 (the hdn seam
   removed only).
10. *Seam (fact 6).* Windows whose Q or exit snapshot lies in 2022-07-01 .. 2022-12-30 use the historicaldata.net
    16:15 quotes against the 16:00 SPX close: the option mids embed up to 15 minutes of post-close ES drift that the hedge
    does not see (pure noise, both signs, event and placebo alike). The line handles it by (i) the ex-2022 verdict
    sample excludes the whole year, (ii) an ex-2022-H2 line is reported, (iii) every seam window is flagged. No
    re-timing or blending of the two sources is attempted.
11. *K0 coverage line.* Share of in-structure primary releases with both legs quoted bid > 0 and ask > 0 at entry (a
    common strike with all four legs two-sided within ±3 %) and at exit (both E2 legs two-sided at K on D when E2 > D;
    settlement exits need no quote), and SPX closes on every session of the window. Same share for placebos.
12. *Grid:* none (budget 1). Expected activity ≈ 8 FOMC + 12 CPI = 20 events / yr ≈ 280 events.

**expected_rubric_move (claims, before any number):** K1 — the event − placebo calendar return (bp of X_Q) is positive,
NW t ≥ 2 on whole AND ex-2022. Proposer's own expectation, honestly stated: the ex-ante gap is very likely there (2022-H2
replicated it); the realised line is a coin with a positive tilt at best. Rough arithmetic (UNVERIFIED inputs): a
+1.3 vol-pt premium on the one-day share of a 1–2-day ATM straddle at σ ≈ 15 % is ≈ 0.4 · 0.013 · √(1/365) · S ≈ 3 bp of
S of extra premium per event, against a per-event realised-move noise sd of the same calendar of order 30–50 bp; with
≈ 280 events the se of the event mean is ≈ 2–3 bp — so t ≥ 2 needs the full premium to survive realisation, which the
2022 pilot did not show. Quoted-spread cost on 2022-H2 was 0.58 pts ≈ 1.5 bp per calendar, so K2 is not expected to be
the binding line; K1 is. Could worsen nothing scored (N = 0).

**falsification:** the Critic's pre-committed KILL rules (R2) applied verbatim by `scripts/f3_000011_*.py`
(`Store.as_of` only). Proposer's own pre-commitment: **KILL if the event − placebo coefficient on r is below 2 × the mean
1× quoted round-trip cost (bp) on ex-2022, or its NW t < 2 there.**

**cost_version:** costs-1.3.0 fees and ES stand-in (`configs/costs.yaml`); option spread = the chain's own quotes (clause
c), not the costs-1.3.0 SPXO proxy. A scored trial would need a quote-fill cost class (proposed INFRA-B item, R5 if SUBMIT).

**budget:** 1 scored trial if SUBMIT. 0 spent.

**prior_art:** nearest killed id **F3-000010** (same release set, front SPX-root monthly straddle, dead at K1: event −
control −0.0075 of premium, t −0.47 / −0.31). Its do_not_retry_unless is quoted above and clauses (a), (b), (c) are met
by construction as shown in the table. Also F3-000005 (unconditional ATM premium, own-strike rule met) and F2-000004
(options-implied move, met). Difference from F3-000010: the treatment − control calendar on the PM expiries adjacent to
the release (the release is most of E2's remaining variance and E1 hedges the pre-release days), 14 years instead of
5.5, quotes instead of prints, quoted costs instead of the proxy.

## Sources

- [R-Papers-024] Londono & Samadi (2023), Fed IFDP 1376 — PRIMARY (ex-ante event pricing; treatment − control design).
- [R-Papers-025] Wright (2020), NBER WP 28306 — PRIMARY for the line's existence; sign convention UNVERIFIED.
- [R-Micro-001] Cboe SPX specifications (SPX root AM-settled to the SOQ, SPXW PM-settled to the 16:00 close) — PRIMARY.
- [R-Costs-005] free OptionsDX SPX file (the route named by clause (a)) — via INFRA-A-000014.
- Project records: `killed/F3-000010.md`, `killed/F3-000005.md`, `killed/F2-000004.md`, `configs/costs.yaml`,
  `docs/infra/store.md` (§ INFRA-A-000005 `macro_events`, § INFRA-A-000013 / -000014 `options_eod`).

## Implementation plan

Written in R5 only if the verdict is SUBMIT.
