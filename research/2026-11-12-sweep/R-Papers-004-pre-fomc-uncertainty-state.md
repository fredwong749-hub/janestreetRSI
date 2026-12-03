note_id: R-Papers-004
claim: The pre-announcement equity drift is a premium for heightened uncertainty: over September 1994–May 2018 the S&P 500 futures return from the prior 16:00 ET close to 5 minutes before the release is 27.14 bp for FOMC (t 5.95, n 190), 10.10 bp for NFP (t 3.63, n 243), 9.14 bp for ISM manufacturing (t 2.10, n 277), 7.46 bp for GDP (t 2.08, n 233), and ≈ 0 for IP, personal income, housing starts, claims, PPI, CPI and consumer sentiment; the drift is larger when VIX rose in the days before (a one-sd rise in VIX over days −3..−1 adds 9.15 bp to the pre-FOMC return; the −6..−1 change has coefficient 3.63, t 2.50), and the top-30 % "high-return" FOMC group earns 97 bp with a 1.04-point VIX drop. Lucca & Moench's own conditioning: the VIX level two days before the meeting has coefficient 0.31 (a one-sd higher VIX ⇒ +31 bp pre-FOMC return, 1994–2011).
source: Hu, Pan, Wang & Zhu, "Premium for Heightened Uncertainty: Explaining Pre-Announcement Market Returns", NBER WP 25817 rev. March 2020 ( https://www.nber.org/system/files/working_papers/w25817/revisions/w25817.rev2.pdf ), §1, §3 and Table 1 (p. 16), §4.2 (accumulation window); published as Journal of Financial Economics 145(3), 2022. Lucca & Moench, "The Pre-FOMC Announcement Drift", FRBNY Staff Report 512 (2013 version, https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr512.pdf , §3.8 and Table 8 column 5 "VIX 0.31"; Table 7 for the nine macro releases on a close-to-close basis: all insignificant), published JF 70(1), 2015. Retrieved 2026-11-11.
grade: PRIMARY (both peer-reviewed; numbers from the authors' working-paper versions).
relevance: F2 — this is the "open lead" in `docs/knowledge/F2/README.md` and the (a)+(b)+(c) reopen conditions of `killed/F2-000003.md`.
usable_as: mechanism 证据 (uncertainty about the announcement's impact accumulates, VIX rises, price falls; the uncertainty resolves before the release and the premium is paid as a drift; HPWZ §2 model) + 证伪证据 design (HPWZ's accumulation-window predictive regression is the state test; Lucca–Moench Table 7 is the placebo: no close-to-close premium on macro days).

## Published effect size and sample (HPWZ Table 1, bp, 1994-09..2018-05, S&P 500 futures 16:00 → release − 5 min)

| release | mean | t | sd | n | trimmed 1 % mean (t) |
|---|---|---|---|---|---|
| FOMC | 27.14 | 5.95 | 62.9 | 190 | 25.05 (6.35) |
| NFP | 10.10 | 3.63 | 43.4 | 243 | 9.80 (4.00) |
| ISM mfg | 9.14 | 2.10 | 72.5 | 277 | 10.31 (2.69) |
| GDP | 7.46 | 2.08 | 54.7 | 233 | 6.09 (2.24) |
| IP / PI / HST / claims / PPI / CPI / CSI | 5.2 / 3.5 / 2.5 / 1.6 / −0.6 / −2.1 / −4.0 | all |t| < 1.2 | | | |
| non-event days (close-to-close) | −0.85 | −0.56 | 106 | 4814 | |

HPWZ note the FOMC number is "on average smaller for the period after 2011" (p. 15). The F2 panel's own ES measurements (killed/F2-000003, F2-000004): pre-FOMC absent 2010–15 (−2.2 bp), present 2016–25 (22.3 bp, t 2.80), concentrated in the decision-day morning; VIX(t−2) ≥ trailing-252 median: 30.1 bp (t 2.87, n 59) vs −3.4 bp below; the NFP night carries 0.1 bp on ES 2010–25 (vs HPWZ's 10.1 bp on 1994–2018) and CPI/PPI nothing, consistent with Table 1's CPI/PPI rows. ISM and GDP are the two documented carriers the store cannot test (no calendar).

## Conversion to the family bounds

- **Cost.** One round trip per gated meeting: $31 = 2.1 bp vs 30 bp per gated meeting (panel) → cost 7 %: clears F2-000001's bound; the panel measured the G2 book at net SR 0.76, DD 9.6 %, top-5 54 %.
- **Activity and D10 — the arithmetic that decides this family.** The gated book is ≈ 4 meetings a year (59 over 15 years): the Gaussian null needs SR ≈ 1.8 for a median top-5 ≤ 25 % (`scripts/d10_null_out.md`, 4/yr row) — unreachable; at 8/yr (all meetings) SR ≈ 1.2; the panel's closed form gives 0.84 at 16/yr. Dilution arithmetic with HPWZ's carriers, taking σ_active ≈ 60 bp and the published means at face value: 8 FOMC × 22 bp (2016–25 ES) + 12 ISM × 9.1 bp + 4 advance-GDP × 7.5 bp ⇒ n = 24/yr, μ̄ ≈ 13.2 bp, daily SR 0.22, annual SR ≈ 1.07 vs the 24/yr null line of ≈ 0.75: **clears D10 by the null — if and only if the ISM and GDP nights hold on ES after 2010**, which the NFP precedent (10.1 bp published → 0.1 bp on ES 2010–25) argues against. Adding events that carry nothing (NFP, CPI) lowers μ̄ faster than it raises n: with NFP+CPI added at 0 bp, n = 48, μ̄ ≈ 6.6 bp, annual SR ≈ 0.76 vs the 48/yr line 0.55 — still clears the null, but D6 (t ≥ 3) and D2 (0.5 net) become the binding lines. The VIX-state gate on top of dilution halves n again. All three objects (gate, dilution set, judge convention on `n_active_days`) must be fixed in the card before debate (F2-000003 clause (a)+(b)).
- **Beta by construction.** Long-only on event nights: the beta bound binds on the gated set (F2-000003 clause (a): "required on the gated meetings only"). HPWZ's non-event control (−0.85 bp, t −0.56) is the published no-mechanism control.
- **D9.** In-market ES97.5 basis passed for the FOMC book (2.10 σ_active) and failed for NFP nights (4.2 σ: crisis first Fridays). ISM/GDP nights are untested; at k ≈ 20–30 the DD arithmetic is mandatory (clause (c)).
- **Data not in the store (DATA.md rule 3).** (1) ISM manufacturing release dates 2010–2025 — rule-based (first business day of the month, 10:00 ET; services third business day) per ISM ( https://www.ismworld.org/supply-management-news-and-reports/reports/ism-report-on-business/ ), but the official calendar page is behind a member login, so exceptions (holidays, the 2013 shutdown did not affect ISM) have to be verified from the archived monthly reports; (2) BEA GDP release schedule (advance / second / third) 2010–2025: free, https://www.bea.gov/news/schedule/full and the archived annual schedules (e.g. https://www.bea.gov/newsreleases/2015rd.htm , UNT web archive for 2007–2013); (3) optionally the full BLS schedule archive for PPI/claims as placebos ( https://www.bls.gov/bls/archived_sched.htm , 2000–2025). All three are dates only, same A13 ASSUMED treatment as `macro_events`. (4) A surprise series would turn the night book into a direction book (F2-000004 clause): Bauer–Swanson FOMC surprises are free (R-Events-001); macro consensus surprises are not free (Scotti's index is not posted as data).
- **Judge-side blocker (unchanged):** the D10 top-5 reading for sparse books (decision doc 2026-11-12, two candidate revisions; revision 1 = observed ≤ max(25 %, 1.5 × Gaussian-null median at the same n/μ/σ)). Under revision 1 the 59-meeting gated book (null median ≈ 0.45 at 4/yr, SR 0.76 → 1.5 × ≈ 0.6) would pass with its 54 %; under the signed rule it fails.

## Check against the nine killed cards

| killed card | clause | cleared? |
|---|---|---|
| F2-000003 | (a) state as the CANDIDATE with pre-registered constants and the beta bound on gated meetings; (b) D10 ruling or dilution via ISM/GDP/PCE calendars; (c) DD arithmetic at k ≈ 30 | (a) yes by construction (HPWZ's ΔVIX(−6..−1) or Lucca–Moench's VIX(t−2) level: pick ONE, pre-register); (b) **not yet**: needs the ISM + BEA calendars (free) or the judge's ruling; (c) required in R1 |
| F2-000004 | surprise/consensus series or options; dates-only ETH books keyed to CPI/NFP are duplicates | this card must NOT include NFP/CPI nights unless as placebos; ISM/GDP nights are new dates with a published premium; the eve-day counting rule still to ask |
| F2-000002 | not month-end calendar-only; ES97.5 | not month-end; in-market basis ruled |
| F2-000005 | daily clock windows | not daily, not a clock |
| F2-000001, F1-*, F3-* | n/a | n/a |

## Verdict: NEEDS-DATA (ISM + BEA calendars, free) AND pending the D10 ruling; otherwise DEAD-ON-CONSTRAINTS (D10 at 4–8 events/yr)

Order of operations the panel should follow: (1) acquire the two free calendars as an INFRA-A task (same pipeline as `macro_events`, ASSUMED 60-day visibility); (2) Store.as_of pilot of the ISM and GDP nights on ES 2010–25 with the F2-000004 script (eve 18:02 → 09:56 ET for 10:00 releases; → 08:26 for GDP's 08:30), era-split; KILL the dilution if the pooled ISM+GDP night mean on 2014–25 is < 5 bp or its HAC t < 2 (the NFP precedent); (3) only then write the gated card with the dilution set fixed.

## Card sketch (conditional)

`F2-000008` — mechanism: premium for heightened uncertainty resolved before scheduled macro releases (HPWZ 2022); state = ΔVIX over days −6..−1 above a pre-registered threshold (or VIX(t−2) above its trailing-252 median: one of the two, chosen before the pilot). exact_change: long 1 ES.c.0 from the eve 16:00 ET bar to the bar before the release for scheduled FOMC decisions, ISM manufacturing (10:00) and BEA advance GDP (08:30) when the state is on; flat otherwise; GRID {G0 gated, G1 ungated dilution set}. expected_rubric_move: D10 and D6 binding; D9 at the active-day basis; beta bound on the gated set. budget: 3. prior_art: F2-000003 (G2 variant), F2-000004 (NFP night, the dilution warning).
