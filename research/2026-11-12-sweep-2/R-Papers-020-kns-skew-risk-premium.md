note_id: R-Papers-020
claim: On monthly S&P 500 index options 1996-01..2012-01 (OptionMetrics closing bid/ask mids, non-overlapping monthly periods from the first trading day after one expiry to the next expiry) the excess return of the daily-rebalanced skew swap (buyer, "receives realised skew, pays implied skew") averages −42.09 % per month (std 117.55 %, Q1/median/Q3 −83 / −68 / −45 %) and of the variance swap −22.25 % (std 66.06 %); the two are 0.897 correlated when rebalanced daily, so each hedged against the other and the market earns an insignificant premium, but in the STATIC (buy-and-hold, delta-hedged with forwards, options never rebalanced) version the correlation drops to 0.31 and the skew premium hedged against variance and market is −33 % per month (constant −0.331, t −5.65) while the hedged variance premium is +14 % (t 2.47); the skew premium accounts for "almost half (42.09 %)" of the implied skew, the rest being the return–volatility asymmetry.
source: Kozhan, R., Neuberger, A. and Schneider, P., "The Skew Risk Premium in the Equity Index Market", Review of Financial Studies 26(9), 2013, 2174–2203; accepted manuscript (dated 2012-11-27) https://openaccess.city.ac.uk/id/eprint/15209/1/RFS%20Skew%20Risk%20Premium%20with%20Kozhan%20and%20Schneider.pdf (§3 data, Table 1, §4.3 and Table 8, Appendix C interpolation: 1,500 prices from $10 to $3,000 in $5 steps, flat wings; pypdf extraction, retrieved 2026-11-12). Published record https://econpapers.repec.org/RePEc:oup:rfinst:v:26:y:2013:i:9:p:2174-2203 .
grade: PRIMARY (peer-reviewed; manuscript tables quoted; the printed version states "over 40 %" where the manuscript says 42.09 %).
relevance: F3 (a second premium in the same instrument set; reopen conditions as R-Papers-016). Candidate card F3-OPT-C below.
usable_as: mechanism 证据 (the skew premium is paid by buyers of crash protection; it is distinct from the variance premium only in the static, un-rebalanced form) and 证伪证据 for any "skew swap" card that rebalances daily (it is the variance premium again).

## What the daily set can and cannot do here (R-Options-001 §2(f))

- The daily-rebalanced skew swap "sells options at all strikes" every day: it needs synchronous prices across the ladder daily = quotes. **Not supported.**
- The static strategy (§4.3 of the paper): at the start of the month the writer buys OTM calls and writes OTM puts, goes short forwards to be delta-neutral, and holds; the forward hedge is the only thing rebalanced. With two strikes at inception and the SET payoff at expiry, plus the ES hedge at the daily close, the daily set carries it. The paper's static numbers (Table 8) are the ones that apply, and they are the ones where skew and variance separate.

## Published effect converted to our units

The writer of the static skew swap = short a risk reversal (short OTM put, long OTM call), delta-hedged. KNS report the premium as a fraction of the fixed leg (the implied skew contract's price), not of spot; converting needs the price of the skew contract, which the paper reports in normalised units only. What converts directly: the writer's hedged mean of +33 % of the fixed leg per month with t 5.65 on 193 months ⇒ a per-month t of 0.41 ⇒ an annual Sharpe of ≈ 1.4 for the hedged static premium (gross, mids, 1996–2012). The naked (unhedged-for-variance) static writer carries the variance exposure too (R² 38 % on xv and the market).

Where the premium sits in a crash: the buyer's xs has Q3 −44.79 % and a max well above zero (the crash months). For the writer the crash month is the −(max) tail; with a 25-delta short put the loss is ≈ spot move beyond the strike; D9 needs the far-OTM put wing (a put spread instead of a naked put), which converts the structure into: short 25-delta put, long 10-delta put, long 25-delta call, ES delta hedge — the "capped risk reversal".

## Conversion to the family bounds (card F3-OPT-C: static capped risk reversal, held to expiry)

- **Instrument / exact_change.** Day after each monthly expiry: short the 25-delta put, long the 10-delta put, long the 25-delta call of the next monthly SPX expiry; ES delta hedge at |Δ| ≥ 0.5; hold to SET. One parameter family (the short put's delta). Fixed size 1.
- **Beta bound.** A delta-hedged risk reversal is long the market in a rally (the call) and short in a crash (the put) beyond the hedge: the residual beta is convex, not linear; the F2 beta line (alpha on the ES monthly return, HAC t ≥ 2 on 2014–25 and full) is R1 line 1; KNS's hedged intercept (t −5.65) is the published version of that line on 1996–2012. **Orthogonality line vs R-Papers-016 (mandatory, because the Critic will call this card the strangle with the put wing sold instead of bought): regress the risk reversal's monthly PnL on the capped strangle's; HAC t ≥ 2 of the intercept on 2014–25 or the card is a duplicate.** KNS Table 8 is that regression on 1996–2012 (static skew on static variance + market: intercept −0.331, t −5.65).
- **Cost bound.** Three option legs ≈ 3 × 1–2 bp of spot per month + the ES hedge ≈ 1 bp; against a gross of (ASSUMED from the skew contract's size relative to the variance contract's, ≈ 1/3 of R-Papers-016's gross) ≈ 30–60 bp of spot a month: 10–20 % at 1×, 30–60 % at 3×. The 3× leg is the risk.
- **D9.** The capped structure bounds the loss at (25-delta strike − 10-delta strike) − credit ≈ 3–4 % of spot per month, worse than the capped strangle's (which caps both sides) but bounded; skew of the monthly series expected ≈ −2 to −3 (the put spread) → the tag is the 10-delta put and it is inside the structure. Stress months to show in R1: 2018-02, 2020-03, 2025-04 (the proxy's three worst since 2014), and 2020-04 (the skew collapse month: the writer's best).
- **D10.** Daily activity; null SR 0.25; years-positive ≥ 60 %: the skew premium's year series is not in the sources — R1 line.
- **D7.** Net SR ≥ 0.70 on 5.5 y; the published hedged gross is ≈ 1.4; a capped and costed version at half is at the bar.
- **D12.** Implied payment = net credit of the three legs; realised harvest = SET payoff; hedge = ES fills; computable.

## Check against the 15 killed cards

| killed card | clause | cleared? |
|---|---|---|
| F1-000001 / F1-000002 | not delta-one ES scaling; forecast consumer | the ES leg is a hedge; no forecast used (G0); a G1 could gate on the free `SKEW` index level (Cboe, in `index_daily`), which is a quote-based implied-skew state — R1 must report its IC |
| F3-000001 / -000002 / -000003 / -000004 | as R-Papers-016 | same answers; held to SET, no VX, no slope, fixed size, capped |
| F2-000001..000009 | ES event/calendar/surprise/positioning | n/a; ES standalone PnL ≈ 0 line |
| R-Papers-016 (this pool, alive) | duplicate risk | the orthogonality line above is the card's admission ticket |

Nearest dead hypothesis for `prior_art`: F3-000002 V1 (fixed short vol) and the pool's own R-Papers-016. Difference: an asymmetric payoff whose premium is the crash-protection price net of the variance premium (KNS static −33 % with variance hedged), tested by the orthogonality line.

## Verdict: POOL-READY-IF-OPTIONS, rank 3 (second debate if R-Papers-016's Stage-1 alpha line fails; otherwise third)

Why rank 3: the premium is distinct from variance only in the static form, the conversion to spot units is not in the paper, and the D9 cap is one-sided. Why in the pool: it is the only card whose premium is not the variance premium, so it survives a world where the 2014-25 variance alpha is beta (the proxy's t 0.99).

## Card sketch

`F3-OPT-C` — mechanism: buyers of index crash protection pay for implied skew beyond what the return–volatility asymmetry justifies (≈ 42 % of implied skew is premium, KNS Table 1); the static writer of the skew contract earns 33 % of the fixed leg a month after hedging variance and market (t 5.65, 1996–2012). exact_change: static capped risk reversal (short 25-delta put, long 10-delta put, long 25-delta call), ES delta hedge at |Δ| ≥ 0.5, held to SET. expected_rubric_move: D2 ≥ 0.7 net if half the hedged premium survives post-2014; D9 the cap; the orthogonality line vs F3-OPT-A is the kill line. budget: 3. prior_art: F3-000002 V1, R-Papers-016.
