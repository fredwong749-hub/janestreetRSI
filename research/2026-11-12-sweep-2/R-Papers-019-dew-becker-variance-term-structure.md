note_id: R-Papers-019
claim: On the S&P 500 variance-swap curve 1996-01..2013-10 (dealer quotes, confirmed with synthetic claims from CBOE options and with VIX futures) only the shortest claims are priced: the one-month zero-coupon variance claim has a mean monthly return of −25.6 % (std 69.0, skew 6.1, excess kurtosis 54.3; annual Sharpe −1.4), the two-month forward claim −5.6 % (std 47.8; Sharpe −0.5), and every claim from three to twelve months has a mean within ±2 % of zero (Sharpe insignificantly different from zero); in a three-factor decomposition the priced factor is the transitory realised-variance shock (risk price −2.72, s.e. 0.47) whose beta is 0.32 on the one-month claim, 0.05 on the two-month and ≈ 0 beyond, while news about future expected variance (the two persistent factors) carries risk prices of −0.51 and −0.33 (insignificant); typical OTC bid-ask spreads are 1–2 % for maturities up to one year. Consequence for this project: the whole premium is in the realised-variance exposure of the front claim; a longer-dated variance (or VX calendar) position is not a hedge of the priced risk and carries no premium of its own, and the curve's slope is information about expected variance, which is unpriced.
source: Dew-Becker, I., Giglio, S., Le, A. and Rodriguez, M., "The price of variance risk", Journal of Financial Economics 123(2), 2017, 225–250; text from the NBER working paper w21182 https://www.nber.org/papers/w21182.pdf (§2.1 data and spreads, §3.2 and Table 2 returns, Figure 4 Sharpe ratios, Table 3 reduced-form pricing, §3.3 options / VIX-futures confirmation; pypdf extraction, retrieved 2026-11-12). Published record https://econpapers.repec.org/RePEc:eee:jfinec:v:123:y:2017:i:2:p:225-250 .
grade: PRIMARY (peer-reviewed; working-paper tables quoted; the JFE version's wording changed from "indifferent to news about future variance" to "costless on average to hedge news about future variance", the numbers are the same stylised fact).
relevance: F3 (sourced reason for two dead designs: the VX calendar as a tail hedge, killed/F3-000001 clause (ii); the term structure as a forecast of the path, killed/F3-000004) and the design of every options card in this pool (hedge the realised-variance tail, not the curve). Candidate card F3-OPT-B (weekly-claim variant) is NEEDS-SOURCE.
usable_as: mechanism 证据 for the hedge choice in R-Papers-016/017/020; 证伪证据 for any card that proposes a forward-variance or VX-calendar hedge or a slope-sized book; 成本数字 only for OTC variance swaps (not our instrument).

## What it says about the cards in this pool

1. **Hedge design.** D9 demands a tagged tail hedge for a short-vol book with skew < −2. The F3 panel tried the VX calendar (long the second contract against the short front) and it failed (F3-000001: DD unchanged, the calendar adds cost). Dew-Becker's Table 3 is the reason: the priced shock loads 0.32 on the one-month claim and 0.05 on the two-month, so a 1:1 calendar removes ≈ 15 % of the priced exposure and all of the premium's hedgeable part is the realised-variance jump itself — which only an instrument convex in the realised path (an OTM put, a put spread, a wing) hedges. Hence R-Papers-016's capped strangle and R-Papers-017/020's put wing. A VX long against an options short is the same mistake and must not appear in a card.
2. **State design.** F3-000004 found that ln(VIX3M/VIX) forecasts the expiry level (t 5.3) and the 5-day path wrongly (t −1.2). Dew-Becker: the slope is expected-variance news, and expected-variance news is unpriced; so the slope cannot size the premium (it is not the premium) and following it into a spike is following an unpriced quantity. A card that sizes the short by the slope or by a forward-variance claim repeats F3-000001 clause (i) with a sourced reason not to.
3. **Maturity choice.** The premium is at the front: one-month Sharpe −1.4 vs two-month −0.5 and nothing beyond. All cards in this pool hold the FRONT monthly expiry. The natural extension is the end-of-week SPXW claim (one week to expiry, 52 cycles a year): more activity, more independent observations per year (helps D7's MinTRL via the per-period SR but not the calendar length), and the same realised-variance exposure; **no primary source in this sweep gives the weekly claim's premium or Sharpe**, so it is a G-variant of R-Papers-016, NEEDS-SOURCE, not a card.
4. **Units cross-check.** Table 2's one-month mean of −25.6 % per month is the KNS xv of −22.25 % (1996–2012) and the store proxy's ln(RV/IV²) of −0.68 (2008–25): one premium, three measurements.

## Conversion to our bounds (as a design note; the bounds are carried by R-Papers-016)

- Beta: the one-month claim's return correlates with the market (the realised-variance shock is the crash); the alpha line is R-Papers-016's.
- Cost: OTC 1–2 % of the fixed leg per round trip; the listed-option proxy of R-Options-001 §4 is the same order (1 % of premium).
- D9: the one-month claim's skew of 6.1 to the buyer is −6.1 to the seller — the store proxy's −6.06 exactly; the kurtosis of 54 says the Gaussian D9 arithmetic (ES97.5 ≈ 2.34 σ in-market) is wrong for the naked claim by a factor of ≈ 3; only the capped structure brings it back to the line.
- D7: the one-month claim's annual Sharpe of −1.4 (gross, OTC mids, 1996–2013) is the ceiling; a capped, costed book at half of it is ≈ 0.7, which is the 5.5-year MinTRL bar — the sample question of R-Options-001 §3 is not academic.

## Duplicate check

| killed card | overlap |
|---|---|
| F3-000001 | the VX calendar hedge (clause ii) — this note is the sourced reason it failed; a forward-variance hedge is the same object |
| F3-000004 | the term structure as a path forecast — this note is the sourced reason (expected-variance news is unpriced) |
| F3-000002 V2/V3 (backwardation overlay) | sizing on the sign of the curve = sizing on an unpriced quantity |
| R-Papers-009 / -013 (sweep 1, dead) | slope state; VX calendar relative value — same |

## Verdict: SUPPORTING (design evidence for the pool; not a card). F3-OPT-B (weekly claim) NEEDS-SOURCE.
