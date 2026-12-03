note_id: R-Costs-001
claim: Converting the project's ASSUMED cost model (configs/costs.yaml, costs-1.0.0) into basis points of notional with the Store's own front-contract prices: a 1-lot ES round trip ($31 at rth_mid: 2 × (half-spread $6.25 + fees $2.33 + impact $2.50 + …)) is 5.5 bp of notional in 2010, 3.2 bp in 2014, 2.1 bp in 2019, 1.05 bp in 2025 (the 2014–25 median ≈ 2.1 bp used by the F2 panel); a 1-lot VX round trip at the F3 panel's $80 per side ($160) is 57 bp (2020) to 134 bp (2017) of notional, median ≈ 100 bp, and one VX tick ($50) alone is 18–42 bp; the macro calendar in the store holds 8 FOMC (9 in 2010/2019/2020), 12 CPI and 12 NFP dates a year.
source: `configs/costs.yaml` (version costs-1.0.0; every spread and fee marked ASSUMED; tick sizes from CME/Cboe specs); `scripts/activity_arith.py` → `scripts/activity_arith_out.md` (Store.as_of only, `futures_daily` + `macro_events`, as-of 2025-06-30 23:59:59 UTC, run 2026-11-11, peak RSS 0.33 GB); F2 README fill-cost line; F3-000001 ($80 / $52 per side). Retrieved/run 2026-11-11.
grade: PRIMARY for the notional (Store), ASSUMED for the costs (documented assumption, not a measurement — docs/infra/costs.md).
relevance: all families; every note in this sweep converts published edges with these numbers.
usable_as: 成本数字.

## Tables (from `scripts/activity_arith_out.md`)

ES front-contract median close, 1-lot notional and the 1× round trip in bp: 2010 1125 / $56k / 5.51 bp; 2012 1377 / 4.50; 2014 1932 / 3.21; 2016 2098 / 2.96; 2018 2744 / 2.26; 2020 3276 / 1.89; 2022 4042 / 1.53; 2024 5464 / 1.13; 2025 5923 / $296k / 1.05 bp. Multiply by 2 and 3 for the D2 2×/3× cost legs.

VX front median settle, notional ($1,000 × settle), $160 round trip in bp, one tick in bp: 2013 14.8 / 108 / 34; 2015 16.4 / 97 / 30; 2017 12.0 / 134 / 42; 2018 15.9 / 101 / 32; 2020 27.9 / 57 / 18; 2022 25.8 / 62 / 19; 2024 15.0 / 107 / 33; 2025 19.2 / 83 / 26.

## Consequences used across the pool

- **ES:** the F2-000001 "≥ 10 bp per round trip documented on futures after 2014" line is ≈ 3–5× the 1× cost and ≈ 1.1–1.6× the 3× cost in 2014–25; a holding period of ≥ 5 days makes the fixed cost < 10 % of an expected weekly move of ≈ 40–60 bp (R-Papers-002/005/006).
- **VX:** any VX rule must earn ≈ 1 vol point per round trip to pay 1× costs at VIX 15–20; daily or weekly switching rules are dead by construction (R-Papers-003's hysteresis requirement; R-Papers-012/013 kills). Two-leg VX spreads pay 115–270 bp of one-leg notional per round trip.
- **Costs are per contract, edges per notional**: MES or fractional sizing does not change any ratio (F2-000001).
