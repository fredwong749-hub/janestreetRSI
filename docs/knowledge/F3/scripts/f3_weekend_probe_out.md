# RSI-PANEL-006 Part B — weekend close-to-close probe output (evidence only)

Snapshot `20163b17e0035423256c282adf51e7f5882429c817f5760f480e396e0b36285c`, Store.as_of only, as-of 2025-06-30 23:59:59+00:00. UNVALIDATED (rule 6). Weekends (consecutive sessions with a Saturday between) with D in 2010-01-04..2023-12-29: 730; with an expiry >= 5 sessions after M: 730; with a Thursday->Friday pair (T = D - 1 day a session): 712.
options_eod rows read (puts, needed expiries, strikes in [0.83, 0.99] x X_D): 4,934,014
Weekends measured: 704 of 730 (reasons {'no_chain': 26}); puts per weekend median 47; mean moneyness 0.917; DTE at D median 12 days; M marks at ask/2 (bid 0 at M): 535 of 34186; hdn seam weekends 26; expiry used = nearest candidate on 0.886 of weekends (else the next one quoted on D and M); root SPX (AM monthly) on 0.199.

## (1) buyer's delta-hedged weekend return (close-to-close, mids, chain delta, chain underlying)

| sample | weekends | equal-weight (NW t) | dollar-weighted Σ/Σmid (NW t of Σ$) |
|---|---|---|---|
| 2010-2023 | 704 | -0.1771 (-7.07) | -0.1100 (-2.32) |
| 2016-08..2023 | 374 | -0.1833 (-4.12) | -0.1049 (-1.60) |
| 2010-2016-07 (reported) | 330 | -0.1700 (-9.72) | -0.1230 (-5.96) |
| 2022-2023 (F3-000008's era, reported) | 100 | -0.2984 (-9.20) | -0.2014 (-4.74) |
| ex-2020 (reported) | 653 | -0.1971 (-9.46) | -0.1673 (-5.43) |

## (2) DiD: weekend (D -> M) minus the same puts' Thursday -> Friday (T -> D)

| sample | weekends | weekday eq (t) | weekend eq, same puts (t) | **DiD eq (t)** | weekday $ | weekend $ | **DiD $ (t)** |
|---|---|---|---|---|---|---|---|
| 2010-2023 | 682 | -0.0474 (-2.26) | -0.1708 (-6.67) | **-0.1234 (-4.18)** | -0.0777 | -0.0984 | **-0.0983 (-1.56)** |
| 2016-08..2023 | 362 | -0.1218 (-6.02) | -0.1745 (-3.83) | **-0.0528 (-1.28)** | -0.0998 | -0.0893 | **-0.0182 (-0.25)** |
| 2022-2023 (F3-000008's era, reported) | 98 | -0.1298 (-4.17) | -0.2907 (-9.54) | **-0.1609 (-3.62)** | -0.0608 | -0.1963 | **-0.1573 (-2.72)** |

## (3) quoted half spreads at both ends (+ sourced fees) vs the measured decay, book's own strikes

| sample | decay = −Σnum/Σmid | half spreads D+M / Σmid | + fees / Σmid | entry half spread only | spread / decay | one-third line |
|---|---|---|---|---|---|---|
| 2010-2023 | +0.1100 | 0.1083 | 0.1171 | 0.0598 | 0.98 | FAILS (spread+fees >= decay/3, or no decay) |
| 2016-08..2023 | +0.1049 | 0.0727 | 0.0805 | 0.0412 | 0.69 | FAILS (spread+fees >= decay/3, or no decay) |

| year | weekends | eq mean | dollar | half spreads D+M / mid |
|---|---|---|---|---|
| 2010 | 46 | -0.1331 | -0.1191 | 0.1807 |
| 2011 | 47 | -0.0660 | -0.0251 | 0.1982 |
| 2012 | 52 | -0.1907 | -0.1500 | 0.2554 |
| 2013 | 52 | -0.1666 | -0.1349 | 0.2555 |
| 2014 | 50 | -0.2655 | -0.2635 | 0.1927 |
| 2015 | 53 | -0.1386 | -0.0948 | 0.1907 |
| 2016 | 51 | -0.2339 | -0.2409 | 0.1351 |
| 2017 | 52 | -0.2844 | -0.2912 | 0.2042 |
| 2018 | 52 | +0.0421 | +0.0590 | 0.1493 |
| 2019 | 49 | -0.2052 | -0.1893 | 0.1239 |
| 2020 | 51 | +0.0794 | +0.0681 | 0.0613 |
| 2021 | 49 | -0.3234 | -0.2913 | 0.0797 |
| 2022 | 49 | -0.3004 | -0.1844 | 0.0394 |
| 2023 | 51 | -0.2965 | -0.2563 | 0.0539 |

Wall 36 s, peak RSS 1.63 GB.
