# Hypothesis card F3-000012 — vol-of-vol premium: sell OTM VIX puts (moneyness 0.80–0.90 of the same-expiry VX forward), monthly, held to the VRO, unhedged and VX-delta-hedged

**R1 card. Committed before any number is computed from the store for this card (Red Team P3 rule).** Task RSI-PANEL-004
(Phase 2 panel, run_e17ea14a45fa); no ledger slot, no score, no engine, no evaluator. Source card:
`research/2026-11-13-sweep-3/README.md` POOL-READY-IF-<data> rank 3 (placeholder F3-OPT-I, pool row C8), source note
`research/2026-11-13-sweep-3/R-Papers-026-hsst-vol-of-vol-vix-options.md`. The card's data condition is now met:
INFRA-A-000014 (adopt seq 147, master 993c9cd) put the OptionsDX VIX product into `options_eod` (source
`optionsdx.options_eod`, ids `VIXO.VIX.<expiry>.<C|P>.<strike>`; facts in `docs/infra/store.md` §INFRA-A-000014).
Everything from "The 8 fields" on is fixed at this commit; the Critic's R2 KILL rules follow in their own commit
(`debate_2026-11-15_F3-000012.md`); the R3 scripts are written only after both. Every later number is a `Store.as_of`
stand-in (main-checkout canonical store, snapshot expected `20163b17…`, as-of ≤ 2025-06-30 23:59:59 UTC) and UNVALIDATED
(CLAUDE.md rule 6).

## Data facts this card relies on (from `docs/infra/store.md` §INFRA-A-000014, not re-derived)

- `options_eod` VIX rows are a **16:00 ET snapshot** (bid / ask / sizes / vendor last / IV / greeks / `underlying_close`
  = spot VIX at the snapshot), 2010-01-04 .. 2023-12-29; `available_ts` = next UTC day 00:00:01 (ASSUMED).
- `close` is the vendor last as a flat OHLC row, can be days old → **never used as a price**. No open interest. Vendor
  volume is unreliable → **never a liquidity filter**; "quoted" = `bid > 0 AND ask > 0` (bid/ask 0 are stored null).
- Monthly root `VIX` = expiry on the VX final-settlement Wednesday (AM, VRO settled); `VIXW` weeklies are out of scope.
- The vendor misses 61 VIX sessions (store.md); the entry rule below tolerates them explicitly.
- Hedge / settlement legs owned: `futures_daily` `VX.F.<expiry>` (Cboe per-contract, 2013+; settle null before 2013-05-20
  per the project's A8/A9 notes) whose final settlement is the VRO the VIX option of the same expiry settles to;
  `index_daily` `VIX` (Cboe history, open/close).

## Changes against the sweep's placeholder (made by the Proposer at R1, before any number)

1. **Sample.** The sweep priced 2013-04..2025-06 (Databento Q17). The owned chain is 2010-01..2023-12; whole sample =
   2010–2023 for the unhedged line, 2013–2023 (VX settles owned) for the hedged line, plus 2017–2023 for both (HSST's
   sample ends 2016-12: 2017–2023 is the post-publication test).
2. **Moneyness reference = the same-expiry VX forward, measured causally.** R-Papers-026 states the bucket as
   "moneyness 0.80–0.90" without a written definition (the note does not settle K/F vs K/VIX). HSST price VIX options
   off VIX futures (the option's underlying is the future of the same expiry; R-Papers-026 says "delta-hedged VIX
   option gains", and a VIX option's delta is with respect to that future). **Pre-registered: m = K / F_t0, F_t0 = the
   put–call-parity forward of the same expiry on the entry snapshot** (see exact_change 2), which is the VX price the
   option market uses at 16:00 ET. The VX.F settle of the same expiry (16:15 ET; `available_ts` the next morning) is not
   visible at the 16:00 decision and is used only as a recon line (|F_parity − VX settle|, 2013+). **Secondary (reported,
   no verdict): m_spot = K / VIX_t0** (`underlying_close`); this is the reading under which 0.80–0.90 puts are deep OTM
   in contango, and it is listed so that no reader confuses the two.
3. **Settlement value before VX settles are owned (2010-01 .. 2013-05).** The VRO is read from `futures_daily`
   (`VX.F.<E_k>` final settlement) where owned. Where it is not, the stand-in is the `index_daily` VIX **open** on E_k
   (the VRO is a special opening quotation of the same SPX options; not identical). A recon line |VIX open − VRO| on
   2013–2023 is reported; the 2010–2013-05 cycles are flagged as stand-in-settled.
4. **Delta hedge.** HSST Table 6B uses "empirical deltas" (R-Papers-026; the estimation details are UNVERIFIED here, the
   note does not reproduce them). Pre-registered: Black-76 delta on the VX settle F_d of the same expiry with the put's
   entry IV held fixed, rebalanced at each daily VX settle. The difference from HSST is stated, not hidden.

## Reopen conditions this card answers (quoted verbatim from the failure library)

| record | clause (verbatim, abridged with "…" only) | how this card meets it |
|---|---|---|
| `killed/F3-000002.md` | "do_not_retry_unless: SPX/VIX options or a variance-swap proxy enter the tradable set (docs/05 decision 2); or intraday VX bars with a B6 twin and B11 scenario; …" | VIX options are now in the store (`options_eod`, INFRA-A-000014). They are **not yet in the tradable set**: the engine's option parser accepts only `SPXO.` ids and costs-1.3.0 has no VIX-option class. The card is therefore a panel pre-line; a SUBMIT carries the INFRA-A/B pair as proposed items (R5). |
| `killed/F3-000003.md` | "(a) the forecast of VIX at expiry is NOT the univariate ln-VIX projection (it gives b 0.55, t 1.7 on the to-expiry line): a pre-registered single specification … that reaches HAC t >= 2 on T1(a)/(b) and T3 BEFORE a book is built; … Or the tradable set gains SPX/VIX options or intraday VX (docs/05 decision 2)." | No forecast of the VIX at expiry is used: the position is unconditional (every monthly cycle, fixed band). The clause's last branch (VIX options) is the route taken. |
| `killed/F3-000004.md` | "… AND the book is not a daily D+2 mark on a to-expiry signal (a payoff held to expiry - options, a variance-swap proxy, docs/05 decision 2 - or intraday VX with a B6 twin and B11 scenario). The encompassing line (HAC t >= 2 vs B1 on 2014-25 and full) and the 5-day line (t <= -2) stay the Stage-1 bar." | The payoff is held to expiry and settled at the VRO; there is no daily VX mark-to-market book and no to-expiry forecast signal, so the encompassing / 5-day forecast lines have no object here. |

**Difference from the VX-premium deaths (F3-000003 / F3-000004).** Those cards were short the VX future on a forecast of
the VIX at expiry and died on the forecast lines (to-expiry b 0.55 t 1.70; 5-day path t −1.2) and on daily-mark
drawdowns. This card is short a payoff held to the VRO, priced on the option's own skew (the OTM-put wing of the VIX
smile), and claims a premium in the **option** over its hedge (vol-of-vol), not a premium of the VX future over the
expected VIX. The unhedged line does carry VX-direction exposure (a short put is long the VIX future below K); the hedged
line removes it to first order, which is why both are pre-registered.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F3-000012

**mechanism (PRIMARY sources only):** Volatility-of-volatility is priced separately from volatility: delta-hedged VIX
option gains are negative on average, most strongly for OTM VIX puts (moneyness 0.80–0.90: −2.44 % of the VIX per month,
NW t −3.24, negative in 77 % of months; −67.3 % of the option price, t −3.07), 2006-02..2016-12 monthly (Huang, Schlag,
Shaliastovich & Thimme 2019, JFQA 54(6); SSRN 3183610 Table 6 Panel B; R-Papers-026, PRIMARY, working-paper numbers).
Who pays: buyers of VIX puts (hedgers of a vol-level decline / sellers of VIX upside via structured products) pay a
premium for vol-of-vol insurance; the seller of the OTM put is paid for carrying the risk that the VIX keeps falling
below the strike, not the crash (R-Papers-026 usable_as).

**exact_change (single logical change: one strategy config, no engine change; every constant fixed now):**

1. *Cycles.* E_k = the monthly VIX-root expiries (instrument ids `VIXO.VIX.<E_k>.P.<K>`), consecutive. Entry session t0(k)
   = the first session after E_{k−1} on which the vendor has a VIX-root chain for E_k, at most 3 sessions after
   E_{k−1}; else the cycle is unmarked (K0). Exit = E_k's VRO (cash settlement, no closing trade). First cycle: the
   first E_k whose E_{k−1} ≥ 2010-01-04; last: E_k ≤ 2023-12-29.
2. *Forward and moneyness.* On t0's snapshot, mid = (bid + ask)/2 for sides with bid > 0 and ask > 0. F_t0 = K' +
   C_mid(K') − P_mid(K') at the strike K' minimising |C_mid − P_mid| among strikes with both sides quoted (r = 0, ≤ 5
   weeks; stated). m = K / F_t0. Band: 0.80 ≤ m ≤ 0.90 (closed). Secondary m_spot = K / `underlying_close`.
3. *Universe per cycle.* Every E_k put with 0.80 ≤ m ≤ 0.90, bid > 0 and ask > 0 at t0. Equal weight, 1 contract each
   (HSST average the bucket).
4. *Unhedged line (U).* Seller gain per put g_U = P_mid,t0 − max(K − S_k, 0), S_k = VRO of E_k (`futures_daily`
   `VX.F.<E_k>` final settlement; before it is owned, `index_daily` VIX open on E_k, flagged).
5. *Hedged line (H, only cycles where every VX.F.<E_k> settle on [t0, E_k) is owned: 2013-05+).* Δ_d = Black-76 put
   delta (≤ 0) at (F = VX settle_d of E_k, K, τ_d, σ_t0), σ_t0 = Black-76 IV of P_mid,t0 on F_t0,
   τ_d = (E_k 09:30 ET − d 16:00 ET)/365 days. The short put is long Δ-exposure −Δ_d ≥ 0 VX points per VX point; the
   seller hedges by holding Δ_d (short |Δ_d|) VX points per put, set at each daily settle d ∈ [t0, E_k).
   g_H = g_U + Σ_d Δ_d · (F_{d+1} − F_d), with F_{E_k} = S_k (VX settles to the same VRO). The R3 script asserts
   |corr(g_H, S_k − F_t0)| < |corr(g_U, S_k − F_t0)| as a sign check.
6. *Normalisation.* Per cycle: r_idx = mean over the band's puts of g / VIX_t0 (`underlying_close` at t0; HSST
   "% of index"), r_prem = mean of g / P_mid,t0 (HSST "% of option price"). Monthly series; seller sign (HSST report the
   buyer: their −2.44 % is a seller +2.44 %).
7. *Costs (no VIX-option class in costs-1.3.0; priced on the chain's own quotes).* Entry: sell at the bid = mid − h,
   h = (ask − bid)/2 on t0. Exit: cash settlement, 0. Fee stand-in: the costs-1.3.0 SPXO fee 1.30 USD per contract per
   side (= 0.013 VIX points at multiplier 100; the Cboe VIX-option fee is UNVERIFIED). Hedge: costs-1.3.0 VX class,
   `rth_close` 1.5 ticks × 0.05 + fees 1.70 USD / 1000 per VX contract per side, on |ΔΔ| × 100/1000 VX contracts per
   put at each rebalance (entry, each day, unwind at E_k; the final unwind is cost-free because VX also settles to the VRO).
8. *Grid:* none. One band, one roll rule, one hedge rule. Turnover: 12 cycles/yr × (number of band strikes) option sides.

**expected_rubric_move (claims, before any number):** K1 — the seller's r_idx on the hedged line (the Table 6B object) is
positive at NW t ≥ 2 on 2013–2023 and on 2017–2023, and the unhedged line likewise on 2010–2023 and 2017–2023. HSST's
+2.44 % of the VIX per month on a VIX ≈ 20 is ≈ 0.5 VIX points per put per month; the Proposer's UNVERIFIED expectation of
the quoted half spread on a 0.85-moneyness VIX put is 0.05–0.15 points (a few ticks on a ≈ 0.5–1.5 point option), so the
premium should clear K2 at 1× if it exists after 2016. Main risk named by the Proposer: post-2016 the VIX ETP/structured
complex changed who buys VIX puts; and the unhedged line loses in long VIX declines (2017, 2019-H2, 2023). Could worsen
nothing scored (N = 0).

**falsification:** the Critic's pre-committed KILL rules (R2) applied verbatim by `scripts/f3_000012_*.py` (`Store.as_of`
only). Proposer's own pre-commitment: KILL if the hedged seller r_idx net of the quoted entry half spread is ≤ 0 on
2017–2023.

**cost_version:** costs-1.3.0 (`configs/costs.yaml` sha256
`5754da9fb37210668e78b7e6c6b3b207cd017d7357e0107e30be70bcb04b0575`) for the VX hedge and the fee stand-in; the option
half spread from the `options_eod` quotes (no class exists — stated).

**budget:** 1 scored trial if SUBMIT (no grid). 0 spent.

**prior_art:** nearest killed ids **F3-000002** (VX carry book; its reopen clause names VIX options — quoted above),
**F3-000003** (VX premium vs a forecast of the VIX at expiry; dead on the forecast line b 0.55 t 1.70) and **F3-000004**
(term-structure forecast; dead on the 5-day path line and the daily D+2 mark). Difference: a payoff held to expiry on the
option's own skew (vol-of-vol premium in the OTM VIX put over its VX hedge), no forecast, no VX mark-to-market book.
Also F3-000005 / F3-000006r (SPX-option premium cards): different underlying (VIX vs SPX), and the sold wing is the
**low**-vol side, whose loss regime is a calm market, not a crash.

## Sources

- [R-Papers-026] Huang, Schlag, Shaliastovich & Thimme (2019), JFQA 54(6) 2423–2452; SSRN 3183610 Table 6 Panel B —
  PRIMARY (working-paper numbers; "empirical deltas" and the exact moneyness definition UNVERIFIED in the note).
- Project records: `killed/F3-000002.md`, `killed/F3-000003.md`, `killed/F3-000004.md`, `configs/costs.yaml` (VX, SPXO),
  `docs/infra/store.md` §INFRA-A-000014, sweep-3 README C8 / rank 3, `DATA.md`.

## Implementation plan

Written in R5 only if the verdict is SUBMIT.
