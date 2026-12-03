# DATA-SCOUT-001 report (2026-11-15)

Free public sources only. No account was registered, no key used, no money spent, no personal e-mail used. Nothing
downloaded was executed. Files were parsed with csv / xlrd / pandas only.

## Deviation from the brief: public cuts, not whole files

The brief said to keep raw files whole and count the post-cutoff rows. `DATA.md` (the raw set is truncated at
2025-06-30), the `cboe_indices/` precedent and iron rule 5 point the other way, so **every staged file is a public cut**:
- FRED: cut server-side (`coed=2025-06-30`).
- Cboe CSVs: byte-identical prefix.
- Treasury 2025 files: post-cutoff lines removed.
- xls / xlsx / ALFRED txt: derived CSVs.

`CUTOFF_ENTRY.json` still records the full-download sha256 and `rows_dropped`. The post-cutoff originals were not kept
anywhere player-visible, so the judge must re-fetch them for the lockbox (commands in each PROVENANCE.md). If the
coordinator wants whole files in raw instead, that is a one-line change per source, but it puts lockbox-period values
in the player tree.

## Sources acquired (staged-not-ingested, `~/quant/data/raw/<dir>/`)

| dir | content | rows (public) | range | size | licence |
|---|---|---|---|---|---|
| `fred/` | 15 daily rate series (DTB4WK/3/6/1YR, DGS1MO..30, SOFR, EFFR, DFF) | 198,039 (incl. blank holiday rows) | from each series' start (1954-2018) to 2025-06-30 | 3.1 MB | FRED terms: non-commercial, cite |
| `treasury/` | par yield curve 1990-2025 + bill rates 2002-2025, per year | 14,758 dates (8,880 + 5,878) | 1990-01-02..2025-06-30 | 1.1 MB | public domain |
| `shiller/` | ie_data Yale vintage 2023-09 (xls whole) + nominal CSV of vintage 2026-10 | 1,833 + 1,854 months | 1871-01..2025-06 | 1.8 MB | no licence; cite, no redistribution |
| `ssga/` | SPDR ETF distributions (SPY 131 rows from 1993-03-19) | 11,778 | ex-date ≤ 2025-06-27 | 1.4 MB | SSGA: no redistribution |
| `alfred/` | release dates of 14 releases (GDP, PCE, CPI, NFP, PPI, retail, INDPRO, JOLTS, claims, UMich, housing, M3, FOMC press, H.15) | 16,162 | ≤ 2025-06-30 | 0.7 MB | FRED terms |
| `fed_fomc/` | 121 FOMC statements, 123 minutes, 11 calendar pages (HTML) | 244 docs | 2010-01..2025-06 | 27 MB | public domain |
| `cboe_indices_ext/` | 17 vol indices (VXN, RVX, VXD, VXTLT, OVX, GVZ, VXEEM, VXEFA, VXEWZ, VXFXI, VXSLV, VXHYG, VXAPL, VXAZN, VXGOG, VXIBM, VXGS) + PUT/BXM/WPUT/BXMW/CNDR/CLL | 94,808 | 1986..2025-06-30 | 3.5 MB | Cboe T&C |
| `cboe_putcall/` | Cboe put/call volume archives | 23,119 | 2003-10..2019-10 | 0.95 MB | Cboe T&C |

Total added: 39,513,805 bytes (8 dirs, including provenance files).

## Root files

- Backup: `~/quant/data/raw/_backup/20261115T173744Z/`.
- `CUTOFF.json` sources: 225 → 336 (+111 keys, plus one `notes` line).
- `SHA256SUMS`: 723 → 1106 lines (+383).
- `sha256sum -c` passes on the root file and on every per-source file. Both root files are 0444 again.

## Scouted only (not fetched)

- **Stooq:** robots.txt disallows all non-search bots.
- **BLS schedule pages:** bot "Access Denied".
- **ISM:** the calendar shows the current/next year only, with no archive.
- **DoltHub post-no-preference/options:** SPY only, ~120-160 quotes/day, no SPX/SPXW.
- **HF roshnicdave/options-data:** SPY/QQQ/IWM OPRA cbbo-1m. It is an unlicensed re-upload of Databento data.
- **HF fabhaus/equities_5m_options:** equity options 5-min, licence "other", no SPX.
- **HF paperswithbacktest/Options-Daily-Price:** gated.
- **FinzData sample:** 2025-09 only.
- **FirstRate VIX sample:** last two weeks only, post-cutoff, discarded.
- **Cboe CDN refusals:** VXTYN and indexPCarchive returned 403.
- **VXSMH:** starts 2025-09.

Details and paid alternatives are in the DATA-CATALOG gap list.

## Human items

- HuggingFace login to accept the paperswithbacktest gate.
- A Kaggle account (no SPX chain dataset found by search).
- Databento signup credit (would still be a purchase decision).
- Optional FRED API key for ALFRED vintages.
- FirstRate free account. Useless here: it covers the latest year only.

## Clauses

| clause | status |
|---|---|
| F2-000010 bound (ii) / F2-000009 risk-free 2010-2025 | data closed |
| F2-000009 expected dividends | NOT closed: realised dividends only; free proxy = option-implied r − q |
| F2-000003 (b) GDP / PCE calendars | closed |
| F2-000003 (b) ISM calendar | NOT closed |
| Monday-open quotes, minute NBBO, SPXW 2024-25, VIX 1-min, VX intraday | still no free source |

## Paths

- Catalogue: `~/quant/data/raw/DATA-CATALOG.md` and
  `/mnt/c/Users/fredw/OneDrive/Documents/Quant Lab/JaneStreet-RSI/DATA-CATALOG.md`.
- Ingest plan: `research/2026-11-15-data-scout/INGEST-PLAN.md`. Its INFRA-A list, in order:
  1. rates-fred-treasury
  2. cboe-indices-ext
  3. macro-alfred
  4. dividends
  5. putcall
  6. fomc-text

## Failures

None blocking. The Treasury server was slow (~20 min for 60 files). FRED tarpits browser-like user agents, so curl's
default UA was used.
