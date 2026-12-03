note_id: R-Papers-056
claim: For multi-asset intraday realised volatility of US equities, neural networks dominate linear regressions and tree-based models, intraday RV commonality (adjusted R^2 on market RV) is strong and stable while daily commonality is turbulent, and past intraday volatilities add information for daily forecasts with time-of-day effects.
source: Zhang, C., Zhang, Y., Cucuringu, M. and Qian, Z., "Volatility forecasting with machine learning and intraday commonality", Journal of Financial Econometrics 22(2), 2024, 492-530; preprint https://arxiv.org/abs/2202.08962 (abstract/summary only). Retrieved 2026-11-15.
grade: PRIMARY (abstract).
relevance: VOL-ML-001 (intraday-bucket RV features from SPX `bars_1m`; tree models are NOT the strongest learner in this paper).
usable_as: mechanism evidence for intraday-bucket features (opening-window RV is already registered as `rv_rth_30m`); the cross-sectional pooling that drives NN gains is unavailable on one index.
