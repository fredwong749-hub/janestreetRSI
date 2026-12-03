note_id: R-Papers-073
claim: A covered call (Cboe BXM-type) decomposes into three exposures:
* long equity, which supplies most of the risk and return;
* short equity volatility, which collects the volatility risk premium;
* a long "equity reversal" (dynamic market-timing) component that is material, uncompensated and unnecessary for earning the volatility premium.
Hedging out the reversal component (delta-hedging the option leg) gives a higher Sharpe ratio, lower volatility and lower downside beta. A secondary summary reports 0.52 vs 0.37 for BXM over 1996-03..2014-12, gross of frictions.
source: Israelov, R. and Nielsen, L. N., "Covered Calls Uncovered", Financial Analysts Journal 71(6), 2015, 44-57, abstract via https://rpc.cfainstitute.org/research/financial-analysts-journal/2015/covered-calls-uncovered and https://ideas.repec.org/a/taf/ufajxx/v71y2015i6p44-57.html . Retrieved 2026-11-16. The Sharpe numbers are from CXO Advisory, https://www.cxoadvisory.com/equity-options/enhancement-of-index-covered-calls-via-hedging (SECONDARY). Both authors managed option portfolios at AQR (FAJ disclosure).
grade: PRIMARY for the decomposition (abstract); the Sharpe figures are SECONDARY.
relevance: beat (e): BXM / BXMW / PUT / WPUT as benchmarks for the vol agent's payoff lines; R-Peer-001 (Israelov "pathetic protection") is the same author's put-side piece.
usable_as: benchmark DESIGN:
* A Cboe strategy index is mostly equity beta. Its option-leg premium shows only after the equity exposure is removed.
* So the vol agent's delta-hedged payoff lines (P1 and round-2 G1-G6) must be benchmarked against the BETA-NEUTRALISED index return, not the raw index. A raw-index comparison would credit beta.
* See README §(e) for the benchmark line: PUT's option leg = PUT return − T-bill − β·(SPXTR − T-bill).
