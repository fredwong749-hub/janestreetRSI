note_id: R-Events-003
claim: The Cboe S&P 500 PutWrite Index (PUT) is a ONE-CROSSING, HOLD-TO-EXPIRY short ATM put. Its mechanics, per the methodology:
* **Roll date.** The roll is on the third Friday of each month (the preceding business day if it is a holiday).
* **Strike and sale.** The new one-month SPX put is struck at the listed strike closest to, but not above, the last S&P 500 value before 11:00 ET. It is deemed sold at the VWAP of its OPRA trades between 11:30 and 12:00 ET. If it does not trade in that window, it is deemed sold at the last bid before 12:00.
* **Settlement.** The put is held to maturity and cash-settled at the SOQ: max(0, K − SOQ).
* **Collateral.** Collateral sits in 1-month and 3-month T-bills, compounded daily at the Treasury 4-week and 13-week bank-discount rates. The number of puts is set by the collateral, so the book is fully funded.
* **Daily marks.** Daily closing values mark the put at the average of the last bid and ask before 16:00 ET.
* **PWT.** The same construction sold at the TWAP of BIDS over 11:30-12:00, i.e. a quote-side fill.
source: Cboe Global Indices, "Cboe S&P 500 PutWrite Indices Methodology" (PUT, PWT, PUTCAD), version v20230405, https://cdn.cboe.com/resources/indices/governance/Cboe_SP_500_PutWrite_Indices_Methodology.pdf : §1.1 index objectives, §2.1 constituents, §2.2 rebalance table and roll text, §3 formulas (Treasury-bill balance, closing mark). Retrieved 2026-11-16 (text extracted with pypdf; scratchpad copy only). WPUT (one-week, every Friday, 1-month T-bills) has no methodology document on the same page; its description is R-Peer-002.
grade: PRIMARY (index provider's own methodology).
relevance: beat (e) and beat (c): an exchange-calculated, publicly reproducible benchmark for the vol agent's payoff lines, specifically round-2's EXP axis (G4-G6, "hold to SPX.SET, one option crossing"). PUT and WPUT/BXM/BXMW/CNDR/CLL daily closes are now in `index_daily` (INFRA-A-000016).
usable_as: 成本数字 / benchmark spec (not a mechanism):
* PUT is the closest public object to "P1 put leg, EXP, no hedge". It enters at a TRADED VWAP near midday, which embeds part of the spread, not at the 16:00 bid. It exits at the SOQ with no exit cost. It carries T-bill collateral.
* So (PUT − T-bill) per roll is a public, vendor-independent check on the engine's EXP short-put leg. The README §(e) gives the reconciliation line and the beta-neutralised benchmark.
* PUT is NOT tradable in the engine (an index, not a contract). It cannot carry a PnL claim and cannot be a strategy.
