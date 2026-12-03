# SPXW-PROBE — what the 2022-H2 `options_eod` sample says about buying SPXW (task RSI-PANEL-002 Part B, 2026-11-13)

Data: `Store.as_of` only, main-checkout canonical store at master 3354e6d, snapshot `c8932b486a63…` (INFRA-A-000013:
historicaldata.net free EOD sample, 127 sessions 2022-07-01 .. 2022-12-30; licence: internal research, no redistribution —
this memo reports aggregates only). Script `scripts/spxw_probe.py` → `scripts/spxw_probe_out.md` (commit c3c4fc8); the
realised-return line is in `docs/knowledge/F3/scripts/f3_000010_event_out.md` (design pre-committed in
`docs/knowledge/F3/debate_2026-11-13_F3-000010.md` R2 (d), commit a9d8d7a, before any number). No network, no purchase.
Every number is a descriptive stand-in, UNVALIDATED (CLAUDE.md rule 6). Grades: [S] = this store (snapshot above),
[P] = PRIMARY source note, [V] = vendor page / quote already in the sweep notes.

## Bottom line for the human

**Two decisions, in order.**

1. **GO (0 USD, needs your e-mail):** open an OptionsDX account and check out one free End-of-Day SPX year (2022 or 2023)
   to see whether the SPX product contains SPXW (R-Costs-005 [V]: every EOD year is 0.00 USD; SPXW coverage "NOT stated
   on the page"). If it does, 2022-07..2023-12 of SPXW with bid/ask is free, and the event card (F3-OPT-G) gets a K1 on
   ≈ 18 months (≈ 30 FOMC + CPI releases) at no cost. OptionsDX ends in 2023, so 2024-01..2025-06 would still be missing.
2. **NO-GO for now on Databento SPXW daily (Q4, 135.96 USD, DATA-MEMO M4 [V]).** Reasons: (a) it is `ohlcv-1d` trade
   prints, no bid/ask, and the probe shows the quote matters — on the 2022-H2 calendar the quoted half spread is 0.58
   points per 4-leg position against 8.79 points of costs-1.3.0 proxy + sqrt impact [S], so a prints-only K1/K2 would be
   judged on the wrong cost scale either way; (b) the only realised pilot in the store is negative (below); (c) 3 years
   afford exactly 3 trials at SR 0.5 (MinBTL(3, 0.5) = 2.91 y [S]), so it can host one card with no grid slack. Revisit
   Q4 only if OptionsDX lacks SPXW, and decide it together with the quote set a scored book would need anyway (SPXW cbbo,
   Q6 246.31 USD for one year / Q5 655.21 for three [V]).

## (1) Capability of the chain [S]

| item | 2022-H2 value |
|---|---|
| SPXW expiries per week | **5 in 22 of 27 weeks**, 4 in 4 holiday weeks, 1 in the partial first week; every one of the 127 sessions is an SPXW expiry date (Mon 23, Tue 26, Wed 26, Thu 25, Fri 27) |
| strikes per expiry | median 167 listed (p10 145, p90 268); on the session before expiry, median 76 strikes within ±5 % of spot with bid > 0 on both sides |
| bid/ask coverage (share of rows with bid > 0) | 0.937 overall (= share with both bid and ask > 0); within ±5 % of spot 0.954 at DTE 1, 0.996 at DTE 2–7, 1.000 beyond; expiry-day rows 0.504 |
| quoted width, ATM ±1 % (median (ask − bid)/mid) | DTE 1: 1.6 %; DTE 2–7: 1.0 %; 8–30: 0.7 %; > 30: 0.5 % — i.e. a half spread of 0.25–0.8 % of mid near the money, well inside the costs-1.3.0 proxy's 2 % (the proxy was calibrated on root OTM ≤ 70-DTE cbbo, `configs/costs.yaml`) |
| open interest | share of rows with OI > 0: 0.83 at DTE 1, 0.82 at 2–7, 0.73 at 8–30; median OI within ±2 % of spot 242 contracts at DTE 1, 112 at 2–7, 23 at 8–30 |
| volume, ATM ±2 % | median 1,510 contracts at DTE 1, 124 at 2–7, 8 at 8–30, 10,068 on expiry day: the SPXW book lives inside the last week |
| PM settlement handling | `settlement_time` = PM on all 1.62 M SPXW rows, AM on all 0.82 M root rows; on each third Friday both an SPXW PM and a root AM expiry exist (6 / 6). Expiry-day rows (3.0 % of SPXW rows) are the post-close snapshot — half have bid 0 — so they are NOT usable marks; the panel settles SPXW to the SPX RTH close of the expiry day (Cboe: SPXW PM-settled to the closing index value, R-Micro-001 [P]) |

Caveats [S]: EOD snapshot time is not stamped (A13 ASSUMED, next UTC day 00:00:01 visibility; `docs/infra/store.md`), so
mids and the 16:00 SPX close are asynchronous by up to the 16:15 option close; the probe uses each expiry's own parity
forward at the strike, not the index, for IVs.

## (2) Londono–Samadi treatment − control implied-variance gap [S]

Design (pre-committed R2 (d)): for each pair of consecutive daily expiries (E₁ on P, E₂ on D = P + 1 day), at every session
t with 7 ≤ E₁ − t ≤ 21 calendar days (the paper's 7–21-day horizon, R-Papers-024 [P]), ATM mid IV gap σ(E₂) − σ(E₁) at the
strike nearest E₂'s parity forward; averaged per pair; release days vs placebo (no release on D), OLS on an event dummy,
NW(2) over pairs in date order. 96 pairs measured, 15 releases (2022-07-08 NFP has no measurement date in the window).

| releases | n | IV gap event (vol pts) | placebo | **event − placebo (NW t)** | forward-day variance, event / placebo |
|---|---|---|---|---|---|
| all | 15 | +1.39 | +0.23 | **+1.16 (5.5)** | 2.01 × |
| FOMC | 4 | +1.72 | +0.23 | +1.49 (t not meaningful at n = 4) | 2.36 × |
| CPI | 6 | +1.87 | +0.23 | +1.63 (5.8) | 2.32 × |
| NFP | 5 | +0.57 | +0.23 | +0.34 (2.4) | 1.35 × |

**Sign and size replicate the paper** (FOMC +134 bp ATM IV on 7–21-day expiries, R-Papers-024 [P]; here +149 bp FOMC,
+163 bp CPI, NFP smallest). The market prices a release day at about twice the variance of an ordinary day.

**But the seller does not collect it on this sample** (F3-000010 R3, SPXW evidence line [S]): the short-E₂ / long-E₁
calendar entered at the mids two sessions before and held to cash settlement loses −17.96 pts per release relative to
placebo days (t −1.06; FOMC + CPI −34.8, t −1.36; 8 of 16 releases positive), carried by the 2022-09-13 CPI (−190 pts) and
2022-11-10 CPI (−147 pts) shocks. 2022-H2 was the CPI-surprise regime; R-Papers-024 is an ex-ante price gap and R-Papers-025
(realised event-day VRP > 0) covers 2011/2017–2020 [P]. Six months cannot settle it either way; they can only say the
premium is priced and was not earned in 2022-H2.

## (3) Go/no-go arithmetic

- **Sample length vs trials** [S, `src.backtest.stats.minbtl`, exact Bailey et al. E[max_N]]: 3.0 years (2022-07..2025-06)
  → N_max = 3 at SR 0.5; MinBTL(3, 0.5) = 2.91 y, MinBTL(3, 0.8) = 1.14 y. The owned 5.45-year window holds N_max = 4.
  An SPXW card on 3 years therefore gets budget ≤ 3 at SR 0.5 and no grid beyond that; the D10 activity at ≈ 20 FOMC + CPI
  releases/yr needs an active-series SR ≈ 0.8 (sweep-1 null, sweep-3 README [S]), so in practice the card must be strong.
- **What each route buys** (prices [V], DATA-MEMO / R-Costs-005):

| route | cost | gives | missing | verdict |
|---|---|---|---|---|
| OptionsDX SPX EOD 2022, 2023 (if SPXW inside) | 0 USD + account | bid/ask EOD 2022-07..2023-12 (≈ 18 months, ≈ 30 FOMC/CPI) | 2024-01..2025-06; OI; SPXW presence unverified | **GO: check first** |
| Databento SPXW ohlcv-1d 2022-07..2025-06 (Q4) | 135.96 USD | 3 y of trade prints | bid/ask (the cost line), quotes for any scored book | **NO-GO now**; revisit only if OptionsDX lacks SPXW |
| Databento SPXW cbbo one year (Q6) / three years (Q5) | 246.31 / 655.21 USD | quotes for a scored book | — | only after a free K1 passes |
| historicaldata.net full archive | 580 USD (one recent year 160, which year unverified; a post-2025-06 year would be lockbox territory) | EOD bid/ask + OI incl. SPXW | — | not recommended before the free check |

**Recommendation:** do step 1 (free OptionsDX year, verify SPXW) in the morning; no money until a free ≥ 18-month K1 of
the pre-registered calendar line (event − placebo, NW t ≥ 2, on quotes) is positive outside 2022-H2. Nothing was bought.

## Addendum (coordinator, 2026-11-14 14:50 PST): OptionsDX SPX chain field list [S]
Checked without an account (product 74 store JSON, product page, "Included Fields and Definitions" page optionsdx.com/?p=128):
- Fields: QUOTE_UNIXTIME, QUOTE_READTIME, QUOTE_DATE, QUOTE_TIME_HOURS, UNDERLYING_LAST, EXPIRE_DATE, EXPIRE_UNIX, DTE,
  C_/P_ {DELTA, GAMMA, VEGA, THETA, RHO, IV, VOLUME, LAST, SIZE, BID, ASK}, STRIKE, STRIKE_DISTANCE, STRIKE_DISTANCE_PCT.
  One row = one strike x expiry with call and put side by side.
- **No root / series / OSI / settlement field**: SPX vs SPXW cannot be read from the file. A weekly (non-third-Friday)
  expiry is SPXW by construction, but third-Friday rows cannot be split into AM-settled SPX and PM-settled SPXW, and the
  product text ("all expirations and strikes") never says whether SPXW rows are included at all.
- **No open interest** (volume only), no settlement price, no AM/PM flag. The historicaldata.net sample has OI and roots.
- "End of Day" snapshot time is not defined anywhere public; DTE is measured to an assumed 16:00 expiry.
- The public sample (spy_sample-1.csv, SPY minutely, > 10 MB) is behind a bot filter; not inspected.
Consequence for the go/no-go: the free check is still worth one download (cost 0), but a positive result would give
SPXW weeklies **without OI and without a clean root split on third Fridays**; any card needing OI depth or the
SPX/SPXW third-Friday distinction still needs a vendor with a root field (historicaldata.net, Databento OPRA definitions).
