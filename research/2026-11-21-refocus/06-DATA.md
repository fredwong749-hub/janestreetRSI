# 06 — Data: the one or two purchases that unlock the most return-relevant testing (2026-11-21)

Prices are the ones recorded in the existing cost cards (R-Costs-006, 2026-11-14; R-Costs-009 and DATA-MEMO, 2026-11-15;
R-Costs-002, 2026-11-13); nothing was re-quoted, nothing bought, the Databento key was not used.

## Recommendation 1 (149 USD): DiscountOptionData "Bundled 2020-2025", EOD option chains with root column and OI

* What: whole-market EOD chains 2020-01..2025 (439 M rows; SPX, SPXW, VIX, VIXW, SPY, XSP, VXX … with bid/ask/sizes,
  last, volume, open interest, underlying; Greeks variant also 149). One-time, files kept. R-Costs-006 reconciled it
  against the owned historicaldata.net sample (ask/OI/volume identical on 100 % of KO rows).
* What it unlocks for the shortlist: the **2024-01..2025-06 leg** of `options_eod` for SPX/SPXW/VIX/VIXW (today the chains
  stop at 2023-12-29), which (a) lets T1's signal and T2/T5's quotes run to the cutoff so D8 (lockbox 2025-07..) has a
  continuous input, (b) meets F3-000005's "2020-25 AND 2022-25" clause and F2-000011 (a), (c) supplies **open interest**
  (dealer positioning by strike: the F2-000006 / sweep-3 C11 clause) and a vendor root column (no inferred roots), and
  (d) extends the O′ last-day band card. It is EOD only: it fixes none of the synchronicity / open-quote needs.
* Judge side: the lockbox needs the post-cutoff part of the same file; the vendor delivers the whole 2020-2025 range,
  so the human must stage it through the lockbox build (as with the OPRA pull).

## Recommendation 2 (≈ 36-121 USD, estimate ± 50 %): Databento OPRA cbbo-1m by minute window

* What: SPX + SPXW consolidated NBBO for 2-minute windows on chosen sessions (R-Costs-009): every Monday 09:30-09:32 +
  every Friday 15:59-16:01, 2014-01..2025-06 ≈ 36 USD; the 15:59-16:01 window on **every** session ≈ 39 USD (SPX) /
  121 USD (SPX + SPXW); re-quote the exact day list before buying.
* What it unlocks: a minute-synchronous 16:00 quote on every session, which (a) removes the EOD asynchrony caveat
  (R-Micro-003) from T1's signal and T2's fills on 2014-25, (b) reopens the weekend / weeknight objects (F3-OPT-J′, H)
  and the option-implied basis (F2-000010) if ever wanted, (c) covers 2024-25 at the quote level. It does not give
  volume (impact) — OPRA statistics would be separate.
* Priority below recommendation 1 because T1-T5 can be screened without it on the 2010-23 chains.

## Not recommended now

* Intraday VX 1-minute (Databento XCBF.PITCH, 309 USD continuous / 1,756 USD all outrights; FinzData 49 USD unverified
  vendor): reopens only the ETP end-of-day flow (decaying mechanism) and execution timing; no shortlisted line needs it.
* VIX index 1-minute (FirstRate, unquoted; Portara 220-330 USD): signal only, never a payoff.
* ThetaData / Massive / marketdata subscriptions: licence forbids keeping the archive or dominated for EOD.
* Full-year cbbo-1m (820 / 1,727 USD per root): only 0DTE (parked) needs it.

## What can be done for free instead

1. **Engine work, not data**: `options_eod` quote fills (14 years of SPX/SPXW/VIX quotes already owned are not a fill
   source), the held-roll fix, the VIXO instrument, SPXW PM settlement — these unlock T1, T2, T5 and rank 8 on owned data.
2. **Reconciliation lines from owned Cboe benchmark indices** (`index_daily` PUT, BXM, WPUT, BXMW, CNDR, CLL): any option
   candidate's engine P&L on 2020-25 should first reproduce the matching index's option leg within costs; a free
   calibration of the EOD fill and mark conventions.
3. **Cboe VX per-contract files** (owned 2013-25) already carry every month of the curve for rank 6; Databento
   `VX.c.0..7` adds 2018-25 continuous series for a second source.
4. **FRED/Treasury rates, SPY dividends, Shiller** (owned) give the point-in-time forward and the parity rate for T1's
   strip; no purchase.
5. **Free 30-minute OptionsDX snapshots (3 USD/yr)** are not free but near it; their clock is unverified — not before a
   sample shows a 09:30 stamp.
