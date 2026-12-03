# Hypothesis card F3-000010 — scheduled-release (FOMC / CPI) variance premium: sell the front SPX-root monthly's delta-hedged ATM straddle across the release

**R1 card. Committed before any number is computed from the store for this card (Red Team P3 rule).** Task RSI-PANEL-002
(Phase 2 panel on the sweep-3 pool, run_e17ea14a45fa), Part A; no ledger slot, no score, no engine, no evaluator.
Source card: `research/2026-11-13-sweep-3/README.md` POOL-READY-ON-OWNED-DATA rank 3 (placeholder F3-OPT-F, `budget: 1`,
"expected R1 kill on cost; kept as the cheap negative control for F3-OPT-G"). Everything from "The 8 fields" on is fixed
at this commit; the Critic's R2 KILL rules follow in their own commit (`debate_2026-11-13_F3-000010.md`); the R3 script is
written only after both. Every later number is a `Store.as_of` stand-in (main-checkout canonical store rebuilt at master
3354e6d, snapshot expected `c8932b48…`, as-of ≤ 2025-06-30 23:59:59 UTC) and UNVALIDATED (CLAUDE.md rule 6).

## Changes against the sweep's placeholder (made by the Proposer at R1, before any number)

1. **The pre-line is measured close-to-close on trade prints, the window that spans the release and nothing else.**
   Release session D (NY date of `event_ts`: CPI 08:30 ET, FOMC 14:00 ET); P = the session before D. The straddle is
   marked at P's `options_daily` close and at D's close; both CPI and FOMC releases fall inside (P 16:00, D 16:00]. The
   engine's daily-row rule (sell at the eligible row's open, buy back at the next eligible open) would add P's session and
   D's night to the hold and dilute the event; the close-to-close window is the most favourable reading for the card, so
   a KILL on it is conservative. A pass would oblige a re-run at the engine fill rule before any prereg.
2. **Matched control.** Control windows = every other P → D pair with the same shape (D = P + 1 calendar day, i.e.
   Tue–Fri windows) and no FOMC (scheduled or not), CPI or NFP release on D. Event windows are restricted to the same
   shape (a release on a Monday or after a holiday is dropped and counted) so that weekend theta (R-Papers-023) does not
   enter either side.
3. **Hedge with the SPX index close** (last RTH 1-minute bar of P and D) as the ES stand-in; the one-day ES–SPX basis
   change is noise common to both groups. Stated, not hidden.
4. **SPXW evidence line (not a second card).** The same object on the 2022-H2 `options_eod` SPXW chains with the
   Londono–Samadi treatment–control design (R-Papers-024): a calendar of the expiry that spans the release against the
   adjacent expiry that does not. Reported as evidence for F3-OPT-G / DATA-MEMO M4; it carries no verdict.

## Reopen conditions this card answers (quoted verbatim from the failure library)

| record | clause (verbatim, abridged with "…" only) | how this card meets it |
|---|---|---|
| `killed/F3-000005.md` | "the claimed premium is measured where the book is short: a successor must pre-register the premium line on its OWN short strikes (skew-inclusive, e.g. the VIX^2 / variance-swap object or per-strike IV - RV) and pass it at NW t >= 2 on 2020-25 AND 2022-25 before any book; AND its tail cap is not bought at the same skew it sells …; AND fills are pre-registered at the engine's daily-row rule (the eligible row's open) …" | K1 is the hedged seller P&L of the sold straddle itself (own strike), event minus control, NW t on 2020–25 AND 2022–25, before any book. Not an unconditional VRP: the conditioning object is a sourced release calendar (README C3: "not a band or a VIX switch"). **Not met at the pre-line: the daily-row fill** (change 1) — a pass re-runs at the open-fill rule. No tail cap (one-day hold; D9 is not the binding line for a cost pre-line) |
| `killed/F2-000004.md` | "the store holds a surprise or consensus series … or an options-implied move for the release (SPX options — rule 3); a dates-only ETH book keyed to CPI/NFP, with any entry time between the settlement and the print and any VIX-change gate, is a duplicate of this kill." | the traded object IS the options-implied move for the release (the straddle across it), not an ES dates-only book |
| `killed/F1-000003.md` (F1-000003r) | "Retry only with a different payoff whose gross on 2022-25 is positive at 0x on real quotes BEFORE any forecast mapping is attached …, and with cost lines that include the engine's sqrt impact." | one-day event window, no forecast; sqrt impact in the cost line. **"Real quotes" not met on 2020–25** (prints only); the SPXW evidence line is on EOD bid/ask mids |

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F3-000010

**mechanism (PRIMARY sources only):** Hedgers of scheduled macro releases pay more for S&P 500 options whose expiry
spans the release: ATM IV +44 bp (GDP) to +134 bp (FOMC) on 7–21-day expiries, ex-ante VRP up to +44 % for FOMC
(Londono & Samadi 2023, Fed IFDP 1376, Table 3; R-Papers-024, PRIMARY; caveat: ex-ante price gap, not a realised seller
return). The realised event-day variance premium in one-day E-mini options is positive, larger on FOMC days (Wright 2020,
NBER WP 28306, Table 5; R-Papers-025, PRIMARY; sign convention flagged in the note, used here for direction only). Who
pays: buyers of event insurance across the release; the seller is paid for carrying the release jump.

**exact_change (single logical change: one strategy config, no engine change; every constant fixed now):**

1. *Events.* `macro_events` rows `MACRO.FOMC` with `scheduled = true` and `MACRO.CPI`, release NY date D in
   [2020-01-02, 2025-06-30]; D must be a session with SPX RTH bars and P = previous session must be D − 1 calendar day.
2. *Contract.* Front SPX-root monthly = the nearest root expiry T with T − D ≥ 7 calendar days (so the hold is never in
   expiry week). Strike K* = the strike nearest F_P with both a call and a put `options_daily` row on P (close > 0),
   searched within ±2 % of the SPX close X_P; F_P = K* + C_P − P_P (parity on the close prints, r = q = 0; iterated
   once: K* re-chosen nearest F_P). IVs from the P closes (Black-76, τ = T 09:30 ET − P 16:00 ET, /365).
3. *Trade.* Sell 1 straddle (1 call + 1 put at K*) at the P close prints, buy it back at the D close prints; hedge long
   Δ_P = Δ_C + Δ_P(put) SPX units at X_P, flat at X_D. No D print on a leg → the window is not marked (K0 count).
4. *Costs (costs-1.3.0 SPXO daily-row proxy, `rth_open` bucket).* Per leg per side: half spread max(2 ticks, 2 % ·
   price) × 100 (price = that row's close; tick 0.05 below 3.00, 0.10 at or above), sqrt impact Y = 1:
   σ·√(1/ADV)·price·100 (σ = sd of daily log close changes over the leg's last 20 rows dated ≤ P, floor 0.05; ADV = mean
   volume of those rows), fees 1.30. Two sides (round trip) × two legs. ES stand-in: |Δ_P|·100/50 ES contracts × 14.83 USD
   per side × 2.
5. *Grid:* none (`budget: 1`). Expected turnover ≈ 8 FOMC + 12 CPI = 20 events/yr, 80 option sides/yr.

**expected_rubric_move (claims, before any number):** K1 — event-day seller return (units of the P straddle premium)
exceeds the control-day return, NW t ≥ 2 on 2020–25 and 2022–25. The Proposer's own expectation (sweep arithmetic,
UNVERIFIED inputs): on a ≈ 21-trading-day monthly the event is one day of its variance; a 7–21-day premium of ≈ 1.3 vol
points dilutes to ≈ 0.6 on the monthly, ≈ 6 index points of crush against ≈ 7.5 points of proxy half spread (four
crossings) before fees and impact — cost ≥ edge at 1×, so the cost pre-line is expected to KILL. Could worsen nothing
scored (N = 0).

**falsification:** the Critic's pre-committed KILL rules (R2) applied verbatim by `scripts/f3_000010_event.py`
(`Store.as_of` only). Proposer's own pre-commitment: KILL if event − control gross per straddle (index points) is below
2 × the mean 1× round-trip cost per event straddle on 2020–25 or on 2022–25.

**cost_version:** costs-1.3.0 (`configs/costs.yaml` sha256 `5754da9fb37210668e78b7e6c6b3b207cd017d7357e0107e30be70bcb04b0575`).

**budget:** 1 scored trial if SUBMIT (R1-only by construction). 0 spent.

**prior_art:** nearest killed id **F3-000005** (same root, ATM short premium over a whole cycle; dead: σ²_ATM − RV t −0.39;
clause quoted above, met by K1 on the own strike, event-conditioned), and **F2-000004** (dates-only ES book keyed to
NFP/CPI; clause quoted above, met: the traded object is the options-implied move). Also F1-000003r (cycle ATM straddle;
"real quotes" not met on prints — stated). Difference: a one-day window across a scheduled release, measured against
matched non-release days; no cycle-length variance, no ES drift.

## Sources

- [R-Papers-024] Londono & Samadi (2023), Fed IFDP 1376 — PRIMARY (ex-ante event pricing; treatment–control design).
- [R-Papers-025] Wright (2020), NBER WP 28306 — PRIMARY (realised event-day VRP; sign convention to confirm).
- [R-Micro-001] Cboe SPX specifications (root AM-settled, SPXW PM-settled) — PRIMARY.
- Project records: `killed/F3-000005.md`, `killed/F2-000004.md`, `killed/F1-000003.md`, `configs/costs.yaml`,
  `docs/infra/store.md` (`macro_events`, `options_daily`, `options_eod`), `DATA.md`, sweep-3 README C3/C4.

## Implementation plan

Written in R5 only if the verdict is SUBMIT.
