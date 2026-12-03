# Data memo refresh — the three datasets the 2026-11-15 reopen map names (2026-11-15)

**No purchase was made or requested.** Standing user direction: no spending ("不花钱", 2026-11-14). Scope is exactly the reopen
map of `docs/decisions/2026-11-15-optionsdx-round.md`: D1 Monday-open / 09:31 SPX option quotes; D2 minute-synchronous SPX
NBBO 2014..2025-06; D3 sourced VX and VIX-option fee schedules. Prices: Databento `metadata.get_cost` (free metadata call,
read-only key, mode historical-streaming; `scripts/quote.sh`, raw output `scripts/databento_quotes_out.txt`) and the OptionsDX
public store API / product page (R-Costs-009). Every range ends ≤ 2025-07-01 (lockbox untouched). Sweep-3's DATA-MEMO
(Q1-Q26, M1-M9) remains the reference for everything else; this memo does not repeat it.

## New fact: Databento prices cbbo-1m by the time window

`get_cost` accepts intraday `start` / `end`, and the price scales with the bytes in the window. A 2-minute window costs a few
tenths of a cent to a few cents per day, so the day lists the clauses need cost a small fraction of a year-range:

| label | dataset / schema | symbols | window (UTC) | USD |
|---|---|---|---|---|
| P2 | OPRA.PILLAR cbbo-1m | SPX.OPT | 2023-03-06 whole day | 0.348 |
| P1 | OPRA.PILLAR cbbo-1m | SPX.OPT | 2023-03-06 14:30-14:35 (09:30-09:35 ET) | 0.0077 |
| P3 | OPRA.PILLAR cbbo-1m | SPX.OPT | 2023-03-06 20:59-21:01 (15:59-16:01 ET) | 0.0172 |
| P6 / P7 | OPRA.PILLAR cbbo-1m | SPXW.OPT | same day, 09:30-09:32 / 15:59-16:01 ET | 0.0169 / 0.0375 |
| Y-* (12 days) | OPRA.PILLAR cbbo-1m | SPX.OPT / SPXW.OPT | first Monday of June 2014..2025, 09:30-09:32 and 15:59-16:01 ET | mean per day: SPX open 0.0061, SPXW open 0.0127, SPX close 0.0135, SPXW close 0.0282 (SPX close 0.0066 in 2014 → 0.0235 in 2025) |
| P8 | OPRA.PILLAR cbbo-1m | SPX.OPT | 2014-01-01 → 2025-07-01 (all minutes) | 820.23 |
| P9 | OPRA.PILLAR cbbo-1m | SPXW.OPT | 2014-01-01 → 2025-07-01 (all minutes) | 1,727.13 |

Day-list totals are ESTIMATES (12-day mean × day count; ±50 %), not quotes; Databento bills each request, so a list means one
request per day (600-2,900 requests; minimum-charge rules not checked). Re-quote the exact list before any purchase.

## D1 — Monday-open / 09:31 SPX option quotes

| route | coverage | price | notes |
|---|---|---|---|
| **Databento cbbo-1m, 09:30-09:32 ET on every first session of a week 2014-01..2025-06 (600 days)** | SPX root / SPX + SPXW, NBBO per minute | **≈ 3.7 USD (SPX) / ≈ 11.3 USD (SPX + SPXW)**, estimate | same schema as the owned `options_quotes_1m` (INFRA-A ingest exists); add Friday 15:59-16:01 windows for a same-source close: ≈ 8.1 / 25.0 USD |
| Databento, same window on EVERY session (weeknights, F3-OPT-H) | 2,893 sessions | ≈ 17.6 (SPX) / ≈ 54.4 (SPX + SPXW) USD, estimate | |
| OptionsDX 30-minute snapshots, SPX product | 2010-2023 | 3 USD/yr = **42 USD** for 14 years (VIX product also 3 USD/yr) | clock time of the first snapshot NOT verified (09:30 / 09:45 / 10:00?); a 10:00 snapshot is not "09:31"; snapshot lag unknown (R-Micro-003); no 2024-25 |
| OptionsDX 15-minute / 5-minute | 2016-2023 | 5 / 20 USD per yr = 40 / 160 USD | same caveats |

Clauses it unlocks: F3-000008 (a) on the closed-weekend object (Fri 16:00 → Mon 09:31) for ~600 new weekends — README
F3-OPT-J′; F3-000006r (c) / sweep-3 C6 weeknights (F3-OPT-H) with the every-session window. Gate: F3-OPT-J's owned
close-to-close K1 and DiD must pass first; the cost line of F3-000008 (a) still needs ADV (sqrt impact), which neither route
supplies (cbbo has no volume; OPRA statistics/trades would be a separate quote).

## D2 — minute-synchronous SPX NBBO 2014..2025-06 (F2-000010 clause)

| route | coverage | price | notes |
|---|---|---|---|
| **Databento cbbo-1m, 15:59-16:01 ET on every session 2014-01..2025-06** | SPX root (the AM quarterlies F2-000010 used) | **≈ 39 USD**, estimate (≈ 121 USD with SPXW) | timestamps on the same clock as the owned ES 1-minute bars — the "truly synchronous measurement" the clause asks for; covers 2024-01..2025-06 |
| Databento full years (P8 / P9) | 2014-2025-06 | 820.23 / 1,727.13 USD | not needed: the clause needs one minute per day |
| OptionsDX minutely | 2019-2023 only | 50 USD/yr = 250 USD | **does not meet the clause** (no 2014-18, no 2024-25); synchronicity of its stamps unverified |

Clause it unlocks: F2-000010 "a truly synchronous measurement exists — SPX option quotes (consolidated NBBO) time-stamped at
the same minute as the ES print on every session from 2014 … AND option quotes cover 2024-01..2025-06 … AND, on that data,
the slow (multi-week) component of the basis predicts next-week ES returns with NW t ≤ −2 on 2014–2023 with the lag-1-week
signal distinguishable". The data part becomes cheap; the result part has a weak prior (the EOD slow component carried t −0.91;
the ES calendar spread is 99 % r − q). Not recommended unless the human wants the C9 question answered for its own sake.

## D3 — sourced VX and VIX-option fee schedules (free; DONE in this sweep)

| item | sourced value | costs-1.3.0 value | source note |
|---|---|---|---|
| VX futures, CFE customer fee per side | 1.40 (2018) / 1.47 (2022-01) / 1.51 (2024-10-14) USD | exchange 0.75 ASSUMED | R-Costs-007 (CFE Exhibit 1 filings at cftc.gov) |
| VX futures, CFE TPH fee per side | 1.00 (2018-01) / 1.10 (2018-09..2023) / 1.14 (2024-10), volume rebates | — | R-Costs-007 |
| VIX options (Cboe Options), customer, per contract | 0.10 / 0.25 / 0.40 / 0.45 by premium (≤ 0.10 / 0.11-0.99 / 1.00-1.99 / ≥ 2.00), complex 0.05 / 0.17 / 0.30 / 0.45; VIX licence surcharge 0.10 for non-customers only (2020-02) | SPXO stand-in exchange 0.60 | R-Costs-008 (SR-CBOE-2020-011) |
| SPX / SPXW surcharges | SPX licence 0.17, SPXW execution 0.13, SPX execution 0.21 (2020-02) | inside the 0.60 stand-in | R-Costs-008; customer SPX fees in sweep-3 R-Costs-003 |

Clause it addresses: F3-000012 (b) "sourced VX and VIX-option fees replacing the ASSUMED costs-1.3.0 VX numbers and the SPXO
fee stand-in, re-running this card's K2 unchanged". Result (arithmetic on the recorded F3-000012 numbers, R-Costs-008): the
re-run moves the net line by ≈ +0.014 % of VIX per cycle (whole −0.20 % → ≈ −0.19 %, POST +0.21 % → ≈ +0.22 %, t < 1):
**route (b) cannot reopen the card**. The numbers should still enter `configs/costs.yaml` (VX `exchange` fee, a future VIXO
class) through an INFRA-B change, because the ASSUMED VX fee is understated by ≈ 2×.

## Ranked recommendation (for the human; nothing bought)

1. **D3 — done, 0 USD.** Adopt the sourced fees in the next INFRA-B costs version (VX exchange fee 0.75 → 1.47-1.51 customer;
   VIXO class fee 0.10-0.45 by premium when the VIXO pair is built). It closes F3-000012 route (b) without a debate.
2. **Run the owned K1 lines first** (README pool: F3-OPT-O, F3-OPT-J, F3-OPT-K, F3-OPT-L; 0 USD). None of D1/D2 helps a card
   whose owned K1 fails.
3. **D1 by the window, only if F3-OPT-J's close-to-close K1 and DiD pass:** Databento 09:30-09:32 Mondays + 15:59-16:01 Fridays,
   SPX + SPXW 2014-01..2025-06, ≈ 36 USD estimated (11.3 + 25.0), re-quoted per day before buying. Prefer it to OptionsDX
   30-minute (42 USD) because its clock is known and it covers 2024-25; OptionsDX is the fallback only after a free sample
   shows a 09:30 stamp.
4. **D2 — not recommended now** (≈ 39 USD by the window; the C9 card's prior is weak; no live card needs it).
5. Outside the reopen map but named by this sweep's open items: the 2024-01..2025-06 SPXW EOD leg that F3-000009 (b) /
   F3-000005's "2022-25" samples ask for exists in DiscountOptionData's 2020-25 bundle (149 USD, R-Costs-006) — only if
   F3-OPT-O or K passes K1 on 2010-2023.
