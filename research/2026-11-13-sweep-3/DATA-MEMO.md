# Data memo for the human — what the kills say is missing, what it costs, what it would unlock (2026-11-13)

**No purchase was made or requested.** All prices are Databento `metadata.get_cost` list prices (free metadata calls,
mode historical-streaming), run 2026-11-13 PST with the read-only key; exact parameters and raw outputs in
`scripts/databento_quotes_out.txt` (labels Q1–Q26), reproducible with `scripts/quote.sh <label> <dataset> <schema>
<symbols> <stype_in> <start> <end>`. Every range ends at 2025-07-01 (exclusive), i.e. inside the public set; nothing
after 2025-06-30 is quoted (lockbox). Prices change; re-quote before buying. Source note: R-Costs-002 (PRIMARY, vendor API).

The exact call for each line is:

```
GET https://hist.databento.com/v0/metadata.get_cost
    ?dataset=<dataset>&schema=<schema>&symbols=<symbols>&stype_in=<stype_in>&start=<start>&end=<end>&mode=historical-streaming
(HTTP basic auth: API key as user, empty password; python equivalent: db.Historical(key).metadata.get_cost(dataset=..., schema=..., symbols=..., stype_in=..., start=..., end=...))
```

## Quotes

| id | dataset | schema | symbols (stype_in) | start → end | USD | billable size |
|---|---|---|---|---|---|---|
| Q1 | OPRA.PILLAR | cbbo-1m | SPX.OPT (parent) | 2022-07-01 → 2025-07-01 | **315.36** | 169.3 GB |
| Q2 | OPRA.PILLAR | cbbo-1m | SPX.OPT (parent) | 2020-01-01 → 2025-07-01 | 548.37 | 294.4 GB |
| Q13 | OPRA.PILLAR | cbbo-1m | SPX.OPT (parent) | 2013-04-01 → 2020-01-01 | 296.46 | 159.2 GB |
| Q24 / Q26 / Q22 | OPRA.PILLAR | cbbo-1m | SPX.OPT (parent) | one day: 2022-07-14 / 2024-06-20 / 2025-01-02 | 0.45 / 0.49 / 0.47 | 0.24–0.26 GB |
| — | (derived, not a quote) | cbbo-1m | SPX.OPT | mean per weekday over Q1's 782 weekdays | 0.40 | |
| Q12 | OPRA.PILLAR | ohlcv-1d | SPX.OPT (parent) | 2013-04-01 → 2020-01-01 | **39.82** | 71 MB |
| Q3 | OPRA.PILLAR | ohlcv-1d | SPXW.OPT (parent) | 2020-01-01 → 2025-07-01 | 217.85 | 390 MB |
| Q4 | OPRA.PILLAR | ohlcv-1d | SPXW.OPT (parent) | 2022-07-01 → 2025-07-01 | **135.96** | 243 MB |
| Q5 | OPRA.PILLAR | cbbo-1m | SPXW.OPT (parent) | 2022-07-01 → 2025-07-01 | 655.21 | 351.8 GB |
| Q6 | OPRA.PILLAR | cbbo-1m | SPXW.OPT (parent) | 2024-07-01 → 2025-07-01 | 246.31 | 132.2 GB |
| Q25 | OPRA.PILLAR | cbbo-1m | SPXW.OPT (parent) | one day 2025-01-02 | 0.99 | 0.53 GB |
| Q10 | OPRA.PILLAR | statistics (incl. open interest) | SPX.OPT (parent) | 2020-01-01 → 2025-07-01 | 50.23 | 4.9 GB |
| Q11 | OPRA.PILLAR | statistics | SPXW.OPT (parent) | 2020-01-01 → 2025-07-01 | 104.61 | 10.2 GB |
| Q17 | OPRA.PILLAR | ohlcv-1d | VIX.OPT (parent) | 2013-04-01 → 2025-07-01 | **28.69** | 51 MB |
| Q16 | OPRA.PILLAR | cbbo-1m | VIX.OPT (parent) | 2020-01-01 → 2025-07-01 | 69.66 | 37.4 GB |
| Q8 | XCBF.PITCH | ohlcv-1m | VX.c.0 (continuous) | 2018-11-04 → 2025-07-01 | 309.48 | 133 MB |
| Q18 | XCBF.PITCH | ohlcv-1m | VX.c.0 (continuous) | 2022-07-01 → 2025-07-01 | 132.50 | 57 MB |
| Q19 | XCBF.PITCH | ohlcv-1m | VX.c.0, VX.c.1 (continuous) | 2018-11-04 → 2025-07-01 | 599.05 | 257 MB |
| Q7 | XCBF.PITCH | ohlcv-1m | VX.FUT (parent, all outrights) | 2018-11-04 → 2025-07-01 | 1,756.33 | 754 MB |
| Q9 | XCBF.PITCH | bbo-1m | VX.FUT (parent) | 2018-11-04 → 2025-07-01 | 3,365.81 | 4.0 GB |
| Q23 | XCBF.PITCH | ohlcv-1d | VX.FUT (parent) | 2018-11-04 → 2025-07-01 | 57.53 | 7 MB |
| Q14 | GLBX.MDP3 | trades (aggressor side) | ES.c.0 (continuous) | 2014-01-01 → 2025-07-01 | 1,222.84 | 46.9 GB |
| Q20 | GLBX.MDP3 | trades | ES.c.0 (continuous) | 2022-07-01 → 2025-07-01 | 410.00 | 15.7 GB |
| Q21 | GLBX.MDP3 | ohlcv-1h | ES.c.0 (continuous) | 2014-01-01 → 2025-07-01 | 0.67 | 3.8 MB |
| Q15 | GLBX.MDP3 | ohlcv-1m | VX.c.0 | — | not resolvable (VX is on XCBF, not CME) | |
| VIX 1-min | none on Databento (31 datasets, no index-value feed) | — | — | — | **UNQUOTED** | |

VIX index 1-minute (R-Costs-004): FirstRate Data sells VIX 1/5/30-minute, 1-hour and daily bars from 2008-01-02 (price not
shown on the product page; an annual update subscription of USD 99.95 is mentioned) — UNQUOTED; Cboe publishes daily VIX
values free and points to DataShop for custom data; no 1-minute VIX index product found — UNQUOTED. Dataset availability
(`metadata.get_dataset_range`): OPRA cbbo-1m from 2013-04-01 (cbbo-1s only from 2025-02-20); XCBF.PITCH from 2018-11-04.

## What each dataset would unlock (clause quoted from the failure library)

| memo line | dataset (quote) | killed cards whose clause it addresses | clause text (verbatim, abridged with …) | unlocks a card in README? |
|---|---|---|---|---|
| M1 | SPX-root daily 2013-04..2019-12 (Q12, 39.82) | F3-000006r; every option card (sample length) | F3-000006r: "Retry only with (a) a premium line … on NEW data (an intraday/continuous hedge whose own realised variance is the object, or a longer sample) …" | Lengthens F3-OPT-E/F and any K1 premium line from 5.5 to 12.25 y; MinBTL at SR 0.5 from 4 to 14 trials (`scripts/minbtl_out.txt`). Trade prints only: the K0-b/K0-c mark problems of the root remain for daily-path lines. |
| M2 | Friday + Monday SPX cbbo 2022-07..2025-06 (≈ 312 days × 0.40–0.49 ≈ 125–150 USD, ESTIMATE from Q22/Q24/Q26; quote per day list before buying) or every-day Q1 (315.36) | F3-000006r (c); F1-000003r; F1-000003 | F3-000006r: "(c) quotes on every session of the cycle if any daily-path line is to be read"; F1-000003r: "Retry only with a different payoff whose gross on 2022-25 is positive at 0x on real quotes BEFORE any forecast mapping …" | F3-OPT-D weekly (52 weekends/yr instead of 12) — only after the owned 66-weekend K1 passes. Q1 additionally unlocks F3-OPT-H (weeknights) and the synchronous-parity basis of C9. |
| M3 | SET-eve Thursdays SPX cbbo, 66 days 2020-25 (≈ 31 USD ESTIMATE at 0.45–0.49/day) | F1-000003r; F3-000005 | F1-000003r "… positive at 0x on real quotes …"; F3-000005 "… pre-register the premium line on its OWN short strikes …" | F3-OPT-E's quote line (owned data give only trade prints on Thursdays). |
| M4 | SPXW daily 2022-07..2025-06 (Q4, 135.96) / 2020-25 (Q3, 217.85); SPXW cbbo (Q6 246.31 one year; Q5 655.21 three years) | F3-000006 / F3-000006r ("SPXW is not in the set"); F2-000004; F2-000003 | F3-000006: "the strikes that carry the 2022-25 premium (below 0.80 F) can be SOLD and MARKED - quote data (cbbo) or a root with printed deep wings (SPXW is not in the set …)"; F2-000004: "… or an options-implied move for the release (SPX options — rule 3) …"; F2-000003 (a) uncertainty state + (b) D10 ruling | F3-OPT-G (event-spanning SPXW variance) and the F2 options-implied FOMC-uncertainty state (still needs the D10 ruling). The 2022-25 window is 3 years: MinBTL 3 trials at SR 0.5, 6 at SR 0.8. |
| M5 | VIX options daily 2013-25 (Q17, 28.69); cbbo 2020-25 (Q16, 69.66) | F3-000002; F3-000001; F3-000003; F3-000004 (each lists "SPX/VIX options" as a reopen) | F3-000002: "SPX/VIX options or a variance-swap proxy enter the tradable set (docs/05 decision 2); …" | F3-OPT-I (vol-of-vol premium, R-Papers-026). Needs INFRA work (VIX-option class in costs, VRO settlement, B6/B11 coverage) before any trial — an INFRA-A/B pair, not in N. |
| M6 | Intraday VX: VX.c.0 1-minute 2018-11..2025-06 (Q8, 309.48; 2022-07.. Q18 132.50); front two (Q19, 599.05) | F3-000001/2/3/4; F1-000001/2 | F3-000004: "… AND the book is not a daily D+2 mark on a to-expiry signal (… or intraday VX with a B6 twin and B11 scenario)"; F3-000002: "or intraday VX bars with a B6 twin and B11 scenario" | No card in this sweep: every VX route still has to clear F3-000004's forecast conditions (no implied term structure as a regressor, encompassing t ≥ 2, 5-day t ≤ −2) first; sweep-1 R-Papers-010 (ETP rebalancing) is the only pool note that needs it. |
| M7 | OPRA statistics / open interest SPX (Q10, 50.23), SPXW (Q11, 104.61) | F2-000006; F2-000001 | F2-000006: "the store holds SPX options (open interest / dealer positioning by strike …) … AND a post-2014 futures sample shows ≥ 10 bp per event …" | None: OI is unsigned, the dealer side is not observable from it, and Cboe's own gamma measurement (R-Regime-002) is a downgrade. |
| M8 | ES trades with aggressor side (Q14, 1,222.84; Q20, 410.00) | F2-000005 | "the store holds signed volume / order imbalance for ES … AND … ≥ 10 bp per active night for the conditional (buy-the-dip) version — SR 917 Table IX prices it at … ≈ 4.8 bp … so even the published conditional version fails the bound" | None: the clause's second half fails on its source's own number. |
| M9 | VIX index 1-minute (UNQUOTED) | F1-000001; F1-000002 ("intraday VX/VIX data") | F1-000001: "… or the tradable set gains an instrument whose payoff is realized variance (options, variance swaps) or intraday VX/VIX data …" | None: the VIX index is not tradable, so it adds a signal, never the payoff the clauses ask for. |

## Ranked recommendation (no purchase; for the human's decision)

1. **M1 — SPX-root daily options 2013-04..2019-12, 39.82 USD.** Cheapest line with the widest effect: it is the "longer
   sample" F3-000006r (a) names, and it moves the project's trial budget on option books from 4 to 14 at SR 0.5. Same
   schema and parent as the owned 2020-25 file, so INFRA-A-000011's ingest applies unchanged (an A3/A12 re-run, not new
   code). Weakness: trade prints only.
2. **Run the owned-data K1 tests first** (F3-OPT-D on 66 SET weekends; F3-OPT-E on 66 SET eves; F3-OPT-F's cost
   pre-line). They cost nothing and decide whether M2/M3 are worth buying.
3. **M3 then M2 — targeted cbbo day lists** (≈ 31 USD SET-eve Thursdays; ≈ 125–150 USD Fridays + Mondays 2022-07..2025-06),
   ONLY if the corresponding owned K1 passes. Day lists must be re-quoted per day (the API prices a range; the estimate
   multiplies the 0.40–0.49 USD per-day quotes). Prefer them over Q1 (315.36), which buys 782 days to use ≈ 150.
4. **M5 — VIX options daily, 28.69 USD**, if the human wants a second, independent F3 mechanism (vol-of-vol) — but it
   also needs an INFRA-A/B pair before any card can be scored.
5. **M4 — SPXW daily 2022-07..2025-06, 135.96 USD**, for the event-variance card; only 3 years (N_max 3 at SR 0.5), and a
   scored book would later need SPXW quotes (246–655 USD).
6. **Not recommended now:** M6 intraday VX (309.48; no card clears F3-000004's forecast conditions yet), M7 OPRA statistics
   (50.23 / 104.61; unsigned OI, downgraded route), M8 ES trades (410–1,223; its clause cannot be met), M9 VIX 1-minute
   (UNQUOTED; signal only), Q2 / Q13 full-history cbbo (548 / 296; buy days, not years).

Cumulative if the human follows 1 + 3 (+ 4): ≈ 40 + 31 + 125–150 (+ 29) ≈ 196–250 USD, versus the ≈ 206 USD Phase 1 spent;
each step is gated on an owned-data result.


## Addendum 2026-11-13 20:50 PST (coordinator, after the user's "search HuggingFace, it is old data" direction) -- see R-Costs-005

Free routes found (nothing bought, no account created yet):

| memo line | free substitute | cost | what it changes |
|---|---|---|---|
| M1 SPX-root daily 2013-19 (39.82) | **OptionsDX SPX Option Chains, End of Day, 2010-2023** (every year 0.00 USD; bid/ask/last/greeks/IV/volume, no OI; monthly CSVs) | 0 | longer sample AND close bid/ask on every session 2010-23 (the Databento daily set has prints only); 2020-23 overlap = A10 second source for options_daily |
| M4 SPXW daily (135.96) | possibly inside the OptionsDX SPX product (unverified); confirmed in the historicaldata.net 2022-H2 sample (SPXW 1.64 M rows, PM flag) | 0 | SPXW event-variance card K1 only if OptionsDX carries SPXW; otherwise 6 months of probe data |
| M5 VIX options daily (28.69) | OptionsDX VIX Option Chains End of Day 2011-2023 | 0 | F3-OPT-I K1 on 12 years instead of the Databento 2013-25 set; INFRA-A/B pair still needed |
| M2/M3 cbbo day lists (31 / 125-150) | OptionsDX 30-minute snapshots, 3.00 USD per year (2010-2023) | 3/yr | not the 09:31 / 16:15 NBBO; an intraday spread line on every session; F3-000009's reopen needs the H_k quote at the bid -- the 30-minute file has a 15:30/16:00 snapshot that may serve as the close quote |
| M6 intraday VX (309.48) | none free | -- | unchanged |

Human step: OptionsDX needs an account (e-mail) and a 0-USD checkout per year; files arrive by ShareFile within 24 h. The coordinator has not created an account.


## Addendum 2026-11-14 18:00 PST (coordinator, after the user's "find cheap data, we are only testing" direction) -- see research/2026-11-14-data-search/R-Costs-006

Cheapest route found for every END-OF-DAY option line, one-time purchase, files kept (nothing bought):

| memo line | DiscountOptionData product | cost | vs Databento |
|---|---|---|---|
| M4 SPXW daily + M7 OI + M5 VIX/VIXW + M1 (2020-25 part) | "Bundled 2020-2025" whole US market, root column (SPX / SPXW / VIX / VIXW / XSP / SPY / VXX), bid/ask/sizes/last/volume/OI/underlying, 6.4 GB zipped | **149 USD** | ~506 USD (Q3+Q10+Q11+Q17 + SPX daily) |
| + M1 full (2005-2019 SPX, SPXW from its listing, VIX options from 2006) | "All US data 2005-2026" | 245 USD (295 with Greeks) | Q12 39.82 covers 2013-19 prints only |
| M1 only, SPX root monthlies, no SPXW | "SPX 2005-12/2024" | 69 USD | Q12 39.82 (prints, 2013-19) |

Evidence: the vendor's free 2022-12-30 sample reconciles against our historicaldata.net KO rows at 100 % (ask, OI, volume) -- same feed as the 580-USD archive. Intraday lines (M2, M3, M6, M9) unchanged: OptionsDX 30-min snapshots 3 USD/yr; FinzData VX 1-min 49 USD (unverified vendor); ThetaData STANDARD 80 USD/mo gives SPX/SPXW/VIX tick quotes from 2016 but its licence requires deleting the data within 30 days of cancelling.
Recommendation for the testing phase: buy "Bundled 2020-2025" (149 USD) first; it unlocks F3-OPT-G (SPXW event variance) and F3-OPT-I (VIX options) and gives A10 a second source for options_daily 2020-25. Add "All US 2005-2026" (245) only if a card survives K1 and needs the long sample. OptionsDX (0 USD, 2010-2023, no root/OI) stays the free complement for the pre-2020 years.

**Addendum 2026-11-14 18:40 PST — user decision: "不花钱" (no spending).** Free route executed: OptionsDX account registered with the user's authorized e-mail and order #23824 placed at $0.00 for SPX Option Chains End of Day 2010–2023 (14 years) + VIX Option Chains End of Day 2010–2023 (14 years). Download login arrives by e-mail within 24 h (ShareFile, 100-day access). Next: human forwards the download credentials (or saves the files) into data/raw/incoming/optionsdx/; then INFRA-A ingest (new source `optionsdx.options_eod`, root inferred from expiry: non-3rd-Friday => SPXW; 3rd Friday ambiguous), A10 reconciliation against options_eod 2022-H2 (historicaldata.net) and options_daily 2020-25 (Databento prints). DiscountOptionData (149/245 USD) stays the paid upgrade for OI + explicit roots. Ledger note appended.
