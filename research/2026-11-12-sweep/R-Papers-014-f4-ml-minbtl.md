note_id: R-Papers-014
claim: The minimum backtest length (in years) needed so that the best of N independent configurations with zero true skill does not reach an in-sample Sharpe of E[max_N] is MinBTL ≈ [((1−γ)Z⁻¹(1−1/N) + γZ⁻¹(1−1/(Ne)))/E[max_N]]² < 2 ln N / E[max_N]², with γ the Euler–Mascheroni constant; with 5 years of data no more than 45 independent configurations may be tried before an in-sample Sharpe of 1 is "almost guaranteed" with zero expected out-of-sample Sharpe; MinBTL is a necessary, not sufficient, condition.
source: Bailey, Borwein, López de Prado & Zhu, "Pseudo-Mathematics and Financial Charlatanism: The Effects of Backtest Overfitting on Out-of-Sample Performance", Notices of the AMS 61(5), May 2014, 458–471; Theorem 3.1 and Eq. (3.2), §3 pp. 10–12 of the preprint ( https://carmamaths.org/jon/backtest.pdf ). Retrieved 2026-11-11.
grade: PRIMARY.
relevance: F4 (ML) and the project-wide N (docs/07 §5).
usable_as: 成本数字 (the statistical budget) + 证伪证据 for any grid.

## The arithmetic on this data set

Solve E[max_N] = SR* × √T for N with the exact form (γ = 0.5772):

| data | T (years) | SR* = 0.5 (D2 gate) | SR* = 0.773 (D6 line) | SR* = 1.0 |
|---|---|---|---|---|
| ES 1-minute 2010-06..2025-06 | 15.1 | E = 1.94 ⇒ **N ≈ 22** | E = 3.00 ⇒ N ≈ 400 | E = 3.89 ⇒ N ≈ 10⁴ |
| VX settles 2013-05..2025-06 | 12.1 | E = 1.74 ⇒ **N ≈ 14** (the F3-000001 bound) | E = 2.69 ⇒ N ≈ 150 | |

(Upper-bound form 2 ln N / E² gives N ≈ 6.6 on ES at SR 0.5, i.e. the exact form is ≈ 3× more permissive; both are "independent" trials — the ledger's correlation-adjusted N is what D7 reads.) Interpretation: at the level of edge this family can hope for (D2's 0.5), **the whole project supports ≈ 22 independent scored trials on ES and ≈ 14 on VX over its life**; each family budget of 25–30 (docs/08 §4) already exceeds the independent count and relies on correlation adjustment.

## F4 outlets on the tradable set

Every F4 model must exit through one of the books in this sweep (a state-conditioned ES book, an announcement book, a VX premium book): there is no instrument whose payoff is a forecastable quantity other than ES/VX direction. Consequences:
1. **A hyper-parameter grid is impossible.** A 3 × 3 × 3 grid (27 configs) of a GBM on daily ES already exceeds the ES budget at SR 0.5 on its own; D7 fails before the first Gate. Each config is a ledger entry (docs/07 §5.2: "换种子重跑 = 新试验").
2. **The only admissible F4 shape** is F1-000002's: one pre-registered model (architecture, features, lookback, seed all fixed in the card before the first run) trained as a *forecast* and registered as an unscored INFRA-A feature, with any trading mapping counted as a trial of the consuming family (F2/F3) under that family's budget. Nested CV inside one trial does not create new ledger entries only if the judge's N reading accepts the inner loop as one configuration — ask before, not after.
3. **Where an ML state could add value with an exit:** a learned classifier of the HPWZ uncertainty state (R-Papers-004) or of the FOMC-cycle even-week premium's conditional strength (R-Papers-002) — both have a sourced linear version that must be tried first (the linear version is the no-ML control).

## Verdict: DEAD-ON-CONSTRAINTS (D7) for any F4 grid on the current tradable set; one pre-registered model as an unscored feature is the only admissible form; do not open F4 as a family
