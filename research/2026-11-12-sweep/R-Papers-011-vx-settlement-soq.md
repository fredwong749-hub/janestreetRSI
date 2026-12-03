note_id: R-Papers-011
claim: At the monthly VIX futures/option settlement (the Wednesday SOQ computed from a 07:30–08:30 CT SPX-option auction), SPX option volume spikes only in the out-of-the-money strikes that enter the VIX formula, more so where a strike's weight is discontinuous, consistent with manipulation of the settlement value; the resulting transient deviations are large enough that settlement design matters (Griffin & Shams 2018); a press statement by the authors puts the average VIX move at settlement at "about 31 basis points" under their most conservative measure; a later study (Saha) disputes artificiality.
source: Griffin & Shams, "Manipulation in the VIX?", Review of Financial Studies 31(4), 2018, 1377–1417 (DOI 10.1093/rfs/hhx085; abstract via https://econpapers.repec.org/RePEc:oup:rfinst:v:31:y:2018:i:4:p:1377-1417. ); magnitude from press coverage (Newswise/ScienceDaily May 2017, https://www.sciencedaily.com/releases/2017/05/170525085445.htm ) = SECONDARY. Retrieved 2026-11-11.
grade: PRIMARY for the mechanism; SECONDARY for the 31 bp magnitude; the sign of the deviation is undocumented (manipulation can be either way).
relevance: F3 (VX expiry Wednesday; the per-contract file carries the final settlement row).
usable_as: 仅背景 (no exploitable sign); 证伪证据 for any card that assumes the VX front converges smoothly into the SOQ.

## Conversion and clauses

- **What the store can see.** The day-before settle of the expiring `VX.F.<expiry>` and its final settlement (the SOQ), monthly from 2013-05 (≈ 145 expiries). A rule "hold the expiring contract into the SOQ" is executable (fill at D+2 convention is a problem: the decision on the day before expiry fills at the open of expiry day, i.e. before the 08:30 CT settlement — the F3 data-fact list says Cboe availability is next-day 08:00 CT, so a position can be opened at the 08:00–08:30 CT window only if the engine's daily-table path supports it; not verified).
- **Sign.** Undocumented: the paper shows *volume* spikes and *transient* deviations, not a systematic direction; without a sign the only trade is a straddle-like one, which needs options.
- **Cost / D10.** 12 events a year; a 1-lot VX round trip is 57–134 bp of notional vs a 0.31-VIX-point deviation ≈ 150–210 bp at VIX 15–20 (if the "31 basis points" means 0.31 points; if it means 31 bp of the VIX level it is ≈ 5–6 bp and 20× below cost). D10 null at 12/yr needs SR ≈ 1.0.
- **Killed-card clauses.** F3-000001 (iv) bans daily Cboe `open` fills; F3-000002 reopen needs options or intraday VX for "VX SOQ effects" (F2 README reopen list says the same).

## Verdict: DEAD-ON-CONSTRAINTS (no documented sign; D10 at 12/yr; cost) — reopens only with SPX options (the auction legs) per F3-000002
