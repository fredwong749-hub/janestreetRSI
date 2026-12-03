note_id: R-Papers-018
claim: The variance risk premium (VIX² minus realised variance from 5-minute S&P 500 returns, monthly) predicts aggregate stock returns with a hump at the quarterly horizon: on 1990-01..2007-12 the slope on IV−RV is 0.39 (Hodrick t 1.76, adj. R² 1.07 %) at one month, 0.47 (t 2.86, R² 6.82 %) at three months, 0.30 (t 2.15, R² 5.42 %) at six, and fades to 0.01 (t 0.11) at 24 months; adding log(P/E) raises the monthly R² to 3.77 %; the sample mean of IV is 33.23 and of RV 14.93 (monthly %²), a premium of 18.30. This is an ES-timing claim whose predictor is already in the store; it is NOT options-contingent, and as a conditional long-ES rule it is the F1-000001 / F2 calendar-long family that the beta bound and the D9 drawdown line have closed on 2010–25.
source: Bollerslev, T., Tauchen, G. and Zhou, H., "Expected Stock Returns and Variance Risk Premia", Review of Financial Studies 22(11), 2009, 4463–4492; text from the CREATES research paper 2008-48 version https://repec.econ.au.dk/repec/creates/rp/08/rp08_48.pdf (Table 1 §3.2, Table 2, Table 3; pypdf extraction, retrieved 2026-11-12). Published record https://econpapers.repec.org/RePEc:oup:rfinst:v:22:y:2009:i:11:p:4463-4492 .
grade: PRIMARY (peer-reviewed; the working-paper tables are quoted, the published tables may differ slightly).
relevance: F1 (the RV side) / F2-style ES timing; listed in the task as an options card "mapped to a VX/ES book". The mapping to VX is R-Papers-003/F3-000003's territory (dead); the mapping to ES is below.
usable_as: 证伪证据 for the idea that options are needed for this mechanism (they are not), and 仅背景 for the VRP's magnitude in monthly units (18.30 %² monthly = 220 %² annualised, the same size as Carr–Wu's 228 and the store proxy's 2008–25 mean of 146).

## Why this card is not options-contingent

Both regressors are free: VIX² (`index_daily` VIX) and the 5-minute SPX realised variance (`bars_1m` SPX; the F1 scripts and `scripts/vrp_proxy_arith.py` compute it). The OPRA set would only replace VIX² with a traded-strike replication, which R-Options-001 §2(a–b) shows is a noisier version of the same quantity. So the card's data gate is nil; its problem is the mapping.

## Conversion to our bounds (ES book: long ES when the lagged VRP is high)

- **Mapping.** The published regression is a long-only return forecast: a book that is long ES when VRP_t is above its trailing median (or scaled by VRP_t) and flat otherwise is a conditional long-ES book with ≈ 50 % activity. The published quarterly R² of 6.8 % (1990–2007) translates to an information coefficient of ≈ 0.26 at the quarterly horizon, ≈ 0.10 monthly.
- **Beta bound** (F1-000001, F2-000002, F2-000003, F2-000007): "a conditional long-ES leg must show alpha in excess of the unconditional same-horizon drift (HAC t ≥ 2 on 2014–25 AND on the full sample)". The ES drift on 2010–25 is ≈ 5 bp/day (F2-000008 debate); a VRP-gated long book must beat the same-horizon unconditional drift on the gated days. F2-000007 found a calendar-gated 50 % long book at β 0.48, α ≈ 0; the VRP state is not a calendar, but the proxy's own ρ(SPX) of 0.54 says the state is high AFTER drawdowns (RV high) — a contrarian long that is the same object F3-000002's V7 (short VX when VIX > 20) was: D2 pass, D9 fail (DD 38 %).
- **D9**: a long-ES book active ≈ 50 % of days has structural DD 27–37 % at the 10 % rescale on 2010–25 (calendar-long bound, F2-000007), and the VRP state is long into 2020-03 (VRP was +310 %² at end-2020-02 from a VIX of 40) — the same trap. The in-market ES97.5 basis (decision 2) does not help: the gated days are the fat-tailed ones.
- **D10**: activity ≈ 125 days/yr → null SR 0.35; a quarterly-horizon signal has ≈ 60 regime episodes in 15 years; the ≥ 60 % years line is the ES drift's (F2-000007: controls out-earned the rule).
- **D7**: 17.5 years free (SR 0.5 feasible, N ≤ 31). Not binding.
- **Cost**: 2.1 bp per ES round trip, monthly switching: nil.
- **Post-2010 evidence**: the published sample ends 2007; the published-coefficient transfer rule (F2 README) requires the single-instrument post-2010 version as line 1; none is in this sweep's sources.

## Duplicate check

| killed card | overlap |
|---|---|
| F1-000001 | delta-one ES exposure scaled by a variance state ("any rebalance frequency, 1/σ or 1/σ², with or without a forecast model"): **the VRP-scaled long ES is inside this clause** unless the state is shown to be a return forecast and not a vol forecast; the sourced-mechanism escape ("why vol-timing should earn alpha on ES after 2010") is exactly what BTZ offer (time-varying risk aversion), but Cederburg et al. 2020 and the F1-000001 sample say the mapping did not pay on 2010–25 |
| F2-000007 | calendar-long bound: ≈ 50 % long-ES books fail D9's DD line in 2010–25 "for every variant" |
| F3-000002 V7 / F3-000003 | the state is high when VIX is high after a drawdown: V7's D2-pass / D9-fail shape |

## Verdict: FREE-TEST-FIRST; expected DEAD-ON-CONSTRAINTS (beta bound + D9 calendar-long bound); not an options card

If the panel wants it, it is a Store.as_of pilot on the free proxy (VRP_t from `vrp_proxy_arith.py` → next-quarter ES return; the 2014-25 alpha over the unconditional drift) before any card; it costs no data and no slot. Expected outcome by the F1-000001 and F2-000007 records: the sign survives, the alpha does not. It is listed here so that no Proposer counts it as a reason to buy options.
