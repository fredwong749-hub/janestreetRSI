note_id: R-Papers-054
claim: Squared VIX decomposes into the conditional variance of stock returns (estimated with a horse race of volatility forecasting models) and the equity variance premium; the premium predicts stock returns, the conditional variance predicts economic activity and has relatively higher predictive power for financial instability.
source: Bekaert, G. and Hoerova, M., "The VIX, the variance premium and stock market volatility", Journal of Econometrics 183(2), 2014, 181-192, DOI 10.1016/j.jeconom.2014.05.008. Abstract via https://ideas.repec.org/a/eee/econom/v183y2014i2p181-192.html . Retrieved 2026-11-15.
grade: PRIMARY (abstract). Cited inline in hypothesis_F1-000002.md; this is its first §4.1 note.
relevance: F1 / F3 / VOL-ML-001 (the variance-premium target VIX^2 - E_t[RV] needs a physical forecast; the paper's point is that the premium estimate depends on the forecasting model).
usable_as: mechanism evidence for the two-leg design (forecast leg = HAR/XGBoost, premium leg = model-free IV minus forecast); NOT evidence of an ES-timing route (killed/F1-000001.md; F3-000002 equity beta).
