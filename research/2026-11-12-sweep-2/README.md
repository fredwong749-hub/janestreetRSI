# Research sweep 2 (2026-11-12) — options-contingent hypothesis pool (RESEARCH-SWEEP-002)

Researcher output per docs/07 §4 (notes only: no trial, no ledger slot, no score; nothing here is evidence of PnL). Scope: what the Databento OPRA SPX daily set (`ohlcv-1d` per option contract, roots SPX/SPXW, 2020-01-02..2025-06-30) can support, and the published mechanisms it would let F1/F3 reopen. The worker that wrote the six notes stopped before writing this index and the purchase section; the coordinator added the index. The purchase question is moot: the user approved the 2020-25 set (Databento job OPRA-20261112-YRCPYYEURL, $81.75) and it is in the raw store as `databento/opra_spx_ohlcv-1d_2020-2025.parquet` (2,612,417 rows, 62,374 contracts); INFRA-A-000011 ingests it as `options_daily`.

## Ranked pool (POOL-READY-IF-OPTIONS)

| rank | note | card | mechanism (instrument) | status |
|---|---|---|---|---|
| 1 | R-Papers-016 | F3-OPT-A | Carr–Wu variance risk premium: short the front-month synthetic variance (ATM straddle / strangle) held to the SET, ES delta hedge, tagged tail hedge | POOL-READY-IF-OPTIONS → debate F3-000005 (F3-PANEL-004) |
| 2 | R-Papers-017 | F1-OPT-A | Bakshi–Kapadia / Coval–Shumway delta-hedged option gains as the realised-variance payoff; HAR4 (F1-000002) as the forecast leg | POOL-READY-IF-OPTIONS → debate F1-000003 (F3-PANEL-004) |
| 3 | R-Papers-020 | F3-OPT-C | Kozhan–Neuberger–Schneider static skew premium (capped risk reversal held to expiry; the daily-rebalanced version is the variance premium again) | POOL-READY-IF-OPTIONS, reserve |
| — | R-Papers-019 | F3-OPT-B | Dew-Becker variance term structure: design evidence only (hedge the realised-variance tail, not the curve; hold the FRONT expiry); weekly-claim variant NEEDS-SOURCE | design input |
| — | R-Papers-018 | — | Bollerslev–Tauchen–Zhou VRP return predictability: NOT options-contingent (free regressors); expected dead on beta / D9 as an ES timing book | not in the options pool |
| — | R-Options-001 | — | what one `ohlcv-1d` row is and is not; cost proxy for the missing bid/ask; D7 arithmetic on 5.5 vs 2.5 years (`scripts/d7_arith_out.md`); VRP proxy 2008–25 in the same units (`scripts/vrp_proxy_arith_out.md`) | capability note |

## Not written by the sweep
§3 (intraday VX $309 alternative) and §4 (purchase recommendation / Databento request spec) of the task were not produced before the worker stopped; the purchase was made on the coordinator's quote (OPRA.PILLAR, ohlcv-1d, SPX.OPT parent, 2020-01-01..2025-07-01), so §4 is closed. Intraday VX stays unpurchased (no-spend direction from the user, 2026-11-12 09:30 PST).
