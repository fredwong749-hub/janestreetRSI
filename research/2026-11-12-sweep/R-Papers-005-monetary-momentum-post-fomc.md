note_id: R-Papers-005
claim: Around FOMC decisions, cumulative stock returns differ by the sign of the policy surprise: the expansionary-minus-contractionary gap is 2.5 % by the decision day and more than 4.5 % fifteen trading days after it (1994–2009, 137 scheduled meetings, CRSP value-weighted index; surprises from fed-funds futures in a 30-minute window); a simple real-time strategy raises the Sharpe ratio by a factor of four over buy-and-hold, with a 9.6 %/yr return unexplained by standard factors or time-series momentum; the drift is stronger in high-uncertainty periods (later versions).
source: Neuhierl & Weber, "Monetary Momentum", NBER WP 24748, June 2018 ( https://nber.org/system/files/working_papers/w24748/w24748.pdf ), abstract, §1 (pp. 1–3: "2.5 % until the day before the announcement", "around 4.5 %", sample "1994 … until 2009, the start of the binding ZLB"), §2 data (CRSP VW index, fed-funds-futures surprises), §4 Sharpe comparison ("increases in Sharpe ratios by a factor of four", "unexplained return of 9.6 % per year"). Later versions: Chicago Booth / BFI WP 2020-39 ( https://econpapers.repec.org/RePEc:bfi:wpaper:2020-39 ) add "more pronounced during periods of high uncertainty" and a similar pre-drift before ECB decisions. Companion: Neuhierl & Weber, "Monetary policy communication, policy slope, and the stock market", Journal of Monetary Economics 108, 2019, 140–155 (slope factor from fed-funds futures predicts weekly returns; predictive power concentrates in high-uncertainty times). Retrieved 2026-11-11.
grade: PRIMARY (NBER working paper by the authors; the JME companion is peer-reviewed).
relevance: F2 (post-event continuation keyed to the FOMC calendar + a surprise sign; the post-decision leg is the only part that is tradable ex ante).
usable_as: mechanism 证据 (slow incorporation of monetary-policy news into equity prices; the pre-decision leg additionally shows that pre-FOMC returns predict the surprise, which a trader cannot use) + 成本数字 for the activity level.

## Published effect size and sample

Gap of cumulative returns, expansionary minus contractionary, 2.5 % at the decision and > 4.5 % at +15 days (so ≈ 2 % of the gap accrues AFTER the surprise is public; per event ≈ ±1 % over 15 days if symmetric); Sharpe × 4 vs buy-and-hold for a strategy that is long after expansionary and short after contractionary decisions; robust to ending the sample in 2004 and to excluding the 8 inter-meeting moves. **Sample ends 2009**: the ZLB years 2009–2015 had near-zero fed-funds surprises by construction, and the 2016–2025 cycles are out of sample. Leombroni–Vedolin's discussion (ECB conference 2019) notes 34 % of events have the "wrong-signed" equity response, i.e. the sign rule is noisy.

## Conversion to the family bounds

- **Tradable part.** Only the post-decision leg: observe the surprise at 14:00 ET (or 14:15/12:30 per `macro_events.time_et`), enter at the 14:02 bar, hold 15 NYSE days, exit; two-sided by the surprise sign ⇒ **beta ≈ 0 on average by construction** (long after cuts/dovish, short after hikes/hawkish); the no-mechanism control is the same hold with the sign shuffled or set to +1 (a 15-day long after every meeting = beta with a calendar filter, F2-000002's lesson).
- **Cost.** 8 round trips a year × 2.1 bp = 17 bp/yr against an expected ≈ 100 bp per event (half the 2 % post-decision gap) ⇒ cost ≈ 2 % of the expected move: clears F2-000001's holding-period bound.
- **Activity.** 8 events × 15 days = 120 in-market days a year (overlaps when meetings are 6 weeks apart are rare at 15 days) ⇒ D10 null needs SR ≈ 0.35; not sparse. D9: a 15-day directional ES hold at 2–4 lots; the in-market basis is benign (120 days), the DD line depends on the sign accuracy.
- **Data not in the store (DATA.md rule 3).** The surprise series. Free source: FRBSF "Monetary Policy Surprises" (Bauer & Swanson 2023 update; raw and orthogonalised 30-minute surprises per FOMC announcement, xlsx at https://www.frbsf.org/research-and-insights/data-and-indicators/monetary-policy-surprises/ ; the R package note says the public file ran through December 2023 as of its vintage — the current file is tagged 2026-11-10 and must be truncated at 2025-06-30 on ingest). The surprise is known at 14:30 ET on the decision day at the latest (A13 REAL-able: available_ts = decision time + 30 min). A model-free alternative inside the store: the ES move in the 14:00–14:30 ET window as the sign (the paper's surprise is a rates move, not an equity move; using the equity move makes it an intraday-momentum claim, which is a different and weaker mechanism — keep as the no-data placebo only).

## Check against the nine killed cards

| killed card | clause | cleared? |
|---|---|---|
| F2-000003 (pre-FOMC) | successor keyed to the uncertainty state; D10; DD | different window (post-decision, 15 days) and a two-sided sign; not the calendar-only pre-window |
| F2-000004 (pre-NFP) | "a post-release continuation rule is bounded by F2-000001's cost finding and by the +2.2 bp (t 0.83) across-the-print mean measured here" | that bound was for a sub-day continuation on NFP; this is a 15-day hold on FOMC with a published 2 % post-decision gap conditional on a rates-based sign; clears on holding period, but the F2-000004 placebo logic (unsigned post-event mean ≈ 0) is the control to run |
| F2-000001 | ≥ 10 bp per trade or a long enough hold | 15-day hold |
| F2-000002 | long leg = beta | two-sided; the all-long control is mandatory |
| F2-000005, F1-*, F3-* | n/a | n/a |

## Verdict: NEEDS-DATA (free: Bauer–Swanson surprises) — rank 4 once the series is in the store

Pilot once the series is ingested: post-decision 15-day ES return by surprise sign, 2010–25 and 2016–25 (the ZLB years will show tiny surprises: pre-register a minimum |surprise| or use the orthogonalised series' sign); KILL if the signed 15-day mean on 2016–25 is < 30 bp per event or its HAC t < 2, or if the all-long control explains it.

## Card sketch (conditional)

`F2-000009` — mechanism: slow diffusion of monetary-policy news into equity prices (Neuhierl–Weber 2018; drift continues 15 days after the decision in the direction of the surprise). exact_change: at the first bar after the decision + 30 min, long (short) 1 ES.c.0 if the Bauer–Swanson surprise is below (above) −x bp (+x bp), hold 15 NYSE days, flat otherwise; x pre-registered from the pre-2010 distribution; GRID {G0 raw surprise, G1 orthogonalised}. budget: 3. prior_art: F2-000003, F2-000004 (post-release continuation bound).
