# R1 — Proposer statement — F2 debate 6 (2026-11-12): card F2-000006, ES third-Friday SOQ price spike (two-leg book on the dated ES contracts)

Authored by the F2 Lead in the Proposer role (task F2-PANEL-004: no helper agents). Read: panel brief incl. the
F2-PANEL-004 update, F2 README (constraints after debates 1–5), killed/F2-000001..5, F1/F3 killed, docs/infra/engine.md
(multi-table, rolls, expiry), bars.md (dated contracts, SOQ truncation), futures.md (ES calendar, front window),
judge interface doc §9 rulings 10–13, docs/07 §3, research/2026-11-12-sweep R-Papers-001 and R-Costs-001. Primary
source [S1] read in full text (PDF retrieved 2026-11-12 from the AFA site; pypdf extraction). **No Store number is in
this statement** beyond the coverage facts of the brief; every return figure is published.

## 0. Corrections to the Researcher's pre-screen (R-Papers-001), from the full text

1. The version read is **"This version: January 2024"** (not September 2024); the sample is 2003.2–2021.12 (227 events).
2. The quarterly / off-quarterly split (**Table III**) is computed on the SOQ/SPX series (panel (a) of Table II), not on
   the E-mini: quarterly 26.44 bp overnight (t 4.36) / −37.23 intraday (t −3.54); off-quarterly 14.45 (t 2.81) / −6.74
   (t −1.03). No futures split by expiry type is published.
3. The transaction-cost table is **Table V** (not A.4): the strategy buys ES at the 3rd-Thursday close, reverses to
   short at the 3rd-Friday open and closes **at the Friday close** (not noon): gross 27.48 bp/event (t 3.94, sd 104.6,
   **SR 0.90** at 12 periods/yr), net of bid/ask 24.19 bp (t 3.47, **SR 0.80**); alpha on a long-ES regression 27.55
   gross / 24.26 net, beta −0.32; the same strategy on all non-OPEX days: 0.07 bp gross (t 0.04), −3.21 net (t −1.92).
4. "The average overnight cumulative return in the active futures contract is equal to 14 bps which completely reverses
   by 12:00" (§IV, Figure 1); the strategy table nevertheless exits at the close. Returns are 5-minute VWAP prices; on
   quarterly dates the authors "track the front month (about to expire) contract then roll into the next-to-delivery
   contract at 9:30 a.m."; footnote 13: using the next-to-delivery contract throughout "we obtain very similar results".
5. Year-by-year: "positive returns in all years except 2008, 2013 and 2016 … Although the highest Sharpe ratios occur
   in the early part of our sample, the high Sharpe ratios in 2019 to 2021 show that the 3rd price spike is present
   until the end of our sample" (§IV.D). **No post-2014 subsample magnitude is printed**; Figure 4(b) is a bar chart.

## 1. Published effect (all [S1], E-mini unless stated)

| quantity | value | where |
|---|---|---|
| all days, close-to-open / open-to-close, bp | 2.69 (t 2.75, sd 67) / 0.91 (t 0.68, sd 92) | Table II (c) |
| 3rd-Thursday close → 3rd-Friday 09:30 (CTO) | **+14.30 bp, t 3.54, sd 60.5** | Table II (c) |
| 3rd-Friday 09:30 → 16:00 (OTC) | **−12.89 bp, t −2.40, sd 80.5** | Table II (c) |
| SOQ series, quarterly: CTO / OTC | +26.44 (t 4.36) / −37.23 (t −3.54) | Table III (a) |
| SOQ series, off-quarterly: CTO / OTC | +14.45 (t 2.81) / −6.74 (t −1.03) | Table III (b) |
| strategy (long night, short day), gross / net | 27.48 bp (t 3.94, SR 0.90) / 24.19 bp (t 3.47, SR 0.80); sd 104.6 | Table V |
| same strategy, all other days | 0.07 bp gross (t 0.04) / −3.21 net (t −1.92) | Table V col. 2 |
| reversal complete by | 12:00 ET | §IV, Figure 1 |
| mechanism evidence | market-maker and index-arbitrage positioning before expiry (Tables VII–VIII); order imbalance in the overnight window (OA) | §V–VI |
| p.m.-settled expiries (post-2010) | +11.02 (t 2.25) / −17.62 (t −2.58); no weekend reversal | Table IV |

Prior published literature on the same window: Stoll & Whaley 1987 / 1991 (FAJ; expiration-day reversal before and
after the 1987 move of the SPX settlement to the open) [S2].

## 2. The card (candidate; GRID below)

**hypothesis_id:** F2-000006 — a two-leg book on the dated ES contracts around every monthly a.m. SPX option expiration
(the third Friday of the month, or the preceding NYSE day when that Friday is an NYSE holiday): long 1 lot from the eve's
16:00 ET bar to the 09:30 ET open, short 1 lot from the 09:30 open to the 12:00 open, flat otherwise. No parameter.

**mechanism (PRIMARY only):** option market-makers and index arbitrageurs carry a.m.-settled SPX / ES positions into the
09:30 SOQ; in the illiquid overnight period before settlement their hedging (and, the authors argue, possible
manipulation by holders of expiring positions) pushes S&P 500 prices up by ≈ 14 bp from the Thursday close to the
Friday open, and the pressure reverts by noon once the settlement print is fixed; the pattern exists only since
overnight equity trading became material (2003), only around a.m. settlement (not p.m., not the weekend), is stronger
on triple-witching days, and shows in order imbalances and in the pre-expiry positions of market makers [S1 §I, §IV–VI,
Tables II–V, VII–VIII]. Who pays: the holders of expiring a.m.-settled derivatives on the other side of the settlement
(the authors estimate a ≈ $4 bn/yr payoff transfer in SPX options) and the liquidity demanders at the open.

**exact_change (ONE candidate):**
- *Calendar.* Event date F = the third Friday of each calendar month if it is an NYSE trading day, else the preceding
  NYSE trading day (the SPX monthly expiration rule; identical to `es_quarterly_expiry` in quarterly months). Eve date
  = the NYSE trading day before F. Both derive from `src/etl/sessions.py` (NYSE days) — no dates typed. In the ES
  window 2010-06..2025-06 there are 181 events (4 of them Thursday expirations because the third Friday was Good
  Friday, by the rule).
- *Contract (the one rule for both legs).* C(F) = `ES.F.<es_next_expiry(F + 1 day)>`, the contract whose front window
  contains F: on the 8 non-quarterly expirations a year this is the front contract (the same bars as `ES.c.0`); on
  the 4 quarterly expiration Fridays it is the **next** contract (the expiring one stops at the 09:29 bar and would be
  cash-settled by the engine at a null `settle` → `ExpiryError`), which already carries the full RTH session that day
  and the eve's evening session. Both legs of an event are on C(F); the book never holds a contract on its own expiry
  date and never sees a vendor roll (it is flat across the Monday roll of `ES.c.0`, which it does not trade). This is
  [S1] footnote 13's "next-to-delivery throughout on quarterly dates" variant, which the authors report as "very
  similar".
- *Leg 1 (long overnight).* Signal on the eve's 15:58 ET RTH bar (visible 15:59:01), BUY 1 C(F), eligible from the
  first bar with event_time ≥ 15:59:01 → fills at the open of the **16:00 ET bar (eth; half spread 1 tick)** =
  20:00 UTC (EDT) / 21:00 UTC (EST). The eve's settlement (15:59 close) precedes the fill: the eve books a fill and
  zero settled PnL (ruling 12: an in-market day).
- *Leg 2 (reverse to short at the open).* Signal on F's 09:28 ET eth bar (visible 09:29:01), SELL 2 C(F), eligible
  from the first bar with event_time ≥ 09:29:01 → fills at the open of the **09:30 ET RTH bar (rth_open, 1 tick)** =
  13:30 UTC (EDT) / 14:30 UTC (EST). If the 09:28 bar is missing the signal is the last eth bar before 09:30 (same
  fill). `strategy_phases: [rth, eth]`, `tradable_phases: [rth, eth]`.
- *Leg 3 (cover).* Signal on the 11:58 bar, BUY 1, fills at the **12:00 ET bar open (rth_mid, 0.5 tick)** = 16:00 /
  17:00 UTC. Flat until the next eve. On an early-close event day (none expected: third Fridays are not NYSE early
  closes) the exit is the last RTH bar.
- *Turnover and cost (costs-1.0.0, ASSUMED):* 4 contract-sides per event: eth $12.50 + $2.33 + ≈ $2.50 = $17.33; two
  rth_open sides $17.33 each; one rth_mid side $6.25 + $2.33 + $2.50 = $11.08 → **$63 per event at 1×** ($126 / $189
  at 2× / 3×), 48 sides/yr, $757 / $1,514 / $2,271 per lot-year. In bp of the 2014–25 median lot ($148 k): **4.3 bp per
  event** (8.5 / 12.8 at 2× / 3×), against a published gross of 27.5 bp (close exit) ⇒ 15 % of the expected move at 1×,
  46 % at 3×. The F2-000001 bound (≥ 10 bp per round trip documented on futures after 2014) is met by each published leg
  on the full 2003–21 sample (14.3 / 12.9) and **not documented after 2014**: see the R1 kill line.
- *tail_hedge:* none (two-sided inside the event; the in-market D9 line is the test). *exposure:* `neutral` in intent
  (net +1 lot × 17.5 h − 1 lot × 2.5 h per event; the Critic may insist on `directional` since the long leg dominates
  the hours), *attribution* `delta_one`, `intended_size_mult` 1 with a 4-lot `STRATEGY()` default (D11 0.25×–4×).
- *GRID (n_configs 3):* **G0** = the candidate (noon exit); **G1** = quarterly expirations only (4 events/yr; the
  stronger half in [S1] Table III); **G2** = close exit (signal 15:57, fill at the 15:59 open; the published Table V
  strategy). Diff estimate ≈ 280 lines (`src/strategies/f2_event/strategy.py`, `configs/f2_event.yaml`, tests).

**expected_rubric_move:** D2 from a flat book to a positive net Sharpe if the post-2014 futures edge is ≥ 10 bp per
event (published full-sample SR 0.80 net at 12 periods; the noon exit removes ≈ 4 h of variance with no published
mean); D6 needs net SR ≥ 0.773 (HLZ t 3 at 15.07 years), i.e. the published level with no margin; D3 at N = 3; D4 PBO
over a 3-config grid; D5 = D2; D7 MinTRL at SR\* = 0 passes for any SR ≥ 0.42; **D9**: 24 active days/yr, whole-series
rescale k ≈ 19 lots on a $1 M base (per-event sd ≈ 1 % of notional ⇒ ≈ 3.5 % annual vol per lot), so one −3 % event is
≈ −8.5 % of equity: DD ≤ 15 % needs SR ≳ 0.8 or positive event skew; ES97.5 on active days vs 3 σ_active (published
per-leg sds 60 / 80 bp are *below* the all-day sds, which argues against fat active-day tails); **D10**: 24 active
days/yr (eve + F, ruling 12 and the task card's convention) ⇒ the Gaussian null needs SR ≈ 0.75 for a median top-5
share ≤ 25 %; with Fridays only (12/yr) ≈ 1.0. The published 0.80–0.90 sits on the 24-day line with ≈ 0.1 of margin
and on the 12-day line with none. ≥ 60 % positive years: [S1] reports 16 of 19. D11 fine (4–16 lots vs ADV ≈ 1.5 M);
D12 delta_one; D13 not triggered.

**falsification (Proposer's own pre-commitment; the Critic's R2 lines are added on top):**
- **R1 kill line 1 (post-2014 futures split, the first line by the task card):** KILL if the two-leg event return
  (leg 1 + leg 2, noon exit, engine fills on C(F)) averages **< 10 bp per event on 2014-01..2025-06** (n ≈ 138), or
  if **either leg's 2014–25 mean has the wrong sign**.
- **R1 kill line 2 (beta / no-mechanism control):** KILL if the long leg's excess over the same 16:00 → 09:30 window
  on all non-event Thursday→Friday pairs of the same era has HAC(5) t < 2 on 2014–25 **and** on the full 2010–25
  sample (both must pass), or if the two-leg book on the second and fourth Fridays (the no-mechanism control) is not
  distinguishable from the event book (difference HAC t < 2 on the full sample).
- **R1 kill line 3 (quarterly concentration):** if the 2014–25 edge sits only in the 4 quarterly events (monthly-only
  mean < 5 bp per event with t < 1), the book is a 4-event/yr book and D10 needs SR ≈ 1.8 (8 active days/yr): KILL
  unless the quarterly-only G1 clears every D9/D10 line on its own.

**cost_version:** costs-1.0.0 (ledger label configs@dcd585004f7a1dc6). **budget:** 3.

**prior_art:** failure library: F2-000005 (overnight drift, killed on cost: 0.57 bp per round trip; here the night is
calendar-conditioned, 12/yr, with a documented 14 bp mean ≈ 20× the unconditional 02–03 ET hour and a documented
reversal leg), F2-000004 (dates-only ETH book keyed to CPI/NFP eves: here the key is the option-expiry calendar with a
published futures number and a sourced dealer-hedging mechanism, and the book is two-sided inside the event),
F2-000002 (calendar-only long = beta: here the long leg is 17.5 h on 12 nights/yr and must beat the same-window
control at HAC t ≥ 2 before it counts), F2-000001 (sub-hour sign rules: not a return-sign rule; 17.5 h and 2.5 h
holds). Published prior art: [S1], [S2]. F2 README reopen condition "a dated ES contract table … for expiry-day
effects" is satisfied by INFRA-A-000006.

## 3. Engine / timing facts the Implementer must honour (from the brief; verified in docs/infra)

- The expiring contract has **no bar at or after 09:30 ET on its expiry Friday**; the next contract has ≥ 388 of 390
  RTH bars on every one of the 61 expiry Fridays (bars.md). `ES.c.0` is not used: it holds the expiring contract on
  quarterly Fridays.
- `futures_daily.settle` is null for every ES row: a dated ES position must be closed before its contract's last bar.
  C(F) is never the expiring contract on F, so the book is unaffected; a bug that leaves a lot open into a quarterly
  expiry would abort the run (`ExpiryError`), which is the safe failure.
- The 16:00 ET bar is `eth` (ES settlement 15:00 CT; the 16:15–16:30 ET maintenance halt before 2021-06-25 does not
  touch 16:00). 09:28 ET is `eth`, 09:30 `rth` (rth_open bucket to 10:00), 12:00 `rth_mid`.
- A missing 16:00 bar (vendor outage) fills at the next eth bar; a missing 09:30 bar at the next RTH bar; the stand-in
  counts such cases.

## 4. Implied Sharpe from the primary source (the D10 arithmetic the task card asks for)

Per-event gross 27.48 bp, sd 104.6 bp ⇒ per-event SR 0.263 ⇒ annual √12 × 0.263 = **0.91** (the authors print 0.90);
net of their bid/ask 0.80. Against the D10 Gaussian-null table: 12 active days/yr needs ≈ 1.0 (fails by 0.1–0.2);
24 active days/yr (eve + Friday, the task card's convention) needs ≈ 0.75 (passes by 0.05–0.15). The noon exit (G0)
removes the 12:00–16:00 hours, whose published mean is ≈ 0 (the reversal is complete by noon) but whose variance is
≈ half of the 80 bp intraday sd; if the mean is unchanged the per-event sd falls to ≈ 90 bp and the implied SR rises to
≈ 1.0. All of this is the 2003–21 level; the R1 kill line asks the Store for the 2014–25 level.

## Sources (access 2026-11-12; grades per docs/07 §4.1)

- [S1] Baltussen, Terstegge & Whelan, "The Derivative Payoff Bias", working paper, this version January 2024; PDF
  served by the AFA site https://afajof.org/management/viewp.php?n=98196 (retrieved 2026-11-12, 73 pages, text extracted
  with pypdf); AEA 2025 programme listing https://www.aeaweb.org/conference/2025/program/paper/N7rsBN2N . PRIMARY (full
  text, unrefereed working paper). Used for: mechanism, Tables II–V, VII–VIII, Figure 1 and 4, §IV.D.
- [S2] Stoll & Whaley, "Expiration-Day Effects: What Has Changed?", Financial Analysts Journal 47(1), 1991,
  https://rpc.cfainstitute.org/research/financial-analysts-journal/1991/expiration-day-effects-what-has-changed (not
  re-fetched; abstract-level, as in R-Papers-001). PRIMARY (published), background.
- Project documents (PRIMARY): docs/infra/engine.md, bars.md, futures.md, configs/costs.yaml (costs-1.0.0), judge
  interface doc §9, research/2026-11-12-sweep/R-Papers-001, R-Costs-001, scripts/d10_null_out.md.
