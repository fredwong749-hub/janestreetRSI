note_id: R-Papers-007
claim: On the trading day after an unexpected VIX spike (daily VIX increase above a constant cutoff chosen so that ≈ 8 days a year qualify, EWMA-selected), the S&P 500 close-to-close return averages 57.22 bp (t 3.24, sd 251 bp, n 202, min −762 bp, max +1158 bp) over September 1994–May 2018; trimming 1 % tails leaves 54.73 bp (t 3.73); the authors read it as the same premium for heightened uncertainty that pays before scheduled announcements, triggered stochastically.
source: Hu, Pan, Wang & Zhu, NBER WP 25817 rev. March 2020 ( https://www.nber.org/system/files/working_papers/w25817/revisions/w25817.rev2.pdf ), §1 p. 4–5, §3 p. 15 and Table 1 row "HVIX", §5 (selection rule). Published JFE 145(3), 2022. Retrieved 2026-11-11. Related: Boyarchenko, Larsen & Whelan, "The Overnight Drift", FRBNY SR 917 rev. August 2022 ( https://www.newyorkfed.org/research/staff_reports/sr917 ): "market selloffs generate robust positive overnight reversals, while reversals following market rallies are much more modest" (abstract) — the overnight half of the same state. Retrieved 2026-11-11.
grade: PRIMARY.
relevance: F2 (state-conditioned ES book, state = VIX daily change, in the store) / F1 (the tail input F1-000001's bound_on_successors asked for).
usable_as: mechanism 证据 (uncertainty premium after stochastic uncertainty shocks; dealer inventory after sell-offs, SR 917) + 证伪证据 (the published active-day distribution: sd 251 bp, min −762 bp — the D9 arithmetic is given by the source itself).

## Conversion to the family bounds

- **Cost.** One round trip ($31, 2.1 bp) per active day vs 57 bp documented ⇒ 4 %; clears F2-000001's ≥ 10 bp line on the index 1994–2018; the post-2014 futures split is not published → falsify.
- **Activity and D10.** ≈ 8 active days a year by construction ⇒ the Gaussian null needs SR ≈ 1.2 for a median top-5 share ≤ 25 % (`scripts/d10_null_out.md`). Published per-day SR = 57.2/251 = 0.23 ⇒ annual ≈ 0.23 × √8 = 0.64, so **under the signed D10 rule the book fails the top-5 line even if the effect is fully real**, before fat tails; under candidate revision 1 (1.5 × null median ≈ 0.8 at 8/yr) it would pass. Raising the activity by lowering the cutoff dilutes μ (HPWZ chose 8/yr to match FOMC frequency; no dose–response table is reported).
- **D9.** Active-day sd 251 bp vs the ES daily sd ≈ 100 bp: the in-market ES97.5 basis (≤ 3 × active-day vol) is set by the active days themselves; the published min of −762 bp is 3.0 σ_active — on the line; at the whole-series 10 % rescale (k ≈ 30 for 3 % in-market) a −762 bp day is −23 % of equity: **the DD ≤ 15 % line kills the 1-lot book on one bad day**, exactly F2-000004's death (2020-03-06 −343 bp = −16 %). A tagged hedge (long VX? long the next-day straddle is not in the set) or sizing by the state's own vol would be needed and is a new mapping.
- **Beta.** Long ES on 8 panic days a year: the beta bound against the unconditional next-day drift (3.6 bp) is trivially passed on magnitude; the right control is "next day after a VIX *fall* of the same size" (sign symmetry) and the SR 917 asymmetry says it should be flat.
- **Data in the store.** VIX daily (1990–), ES.c.0 / SPX. Nothing new.

## Check against the nine killed cards

| killed card | clause | cleared? |
|---|---|---|
| F1-000002 (closure; "tail gate: default state constant long ES … fires the day after the loss; free threshold with 2–3 events") | sourced counterexample mapping meeting (i)–(iv) | this is the mirror image: flat by default, long only on the ~8 spike days; the "free threshold" objection stands unless the cutoff is pre-registered as a quantile (HPWZ: constant cutoff ⇒ 8/yr) |
| F2-000005 | the conditional buy-the-dip version needs ≥ 10 bp per active night on a post-2014 futures sample (SR 917's ≈ 4.8 bp on 50 % of days fails) | a 3 %-of-days extreme version with 57 bp documented clears the magnitude but not the activity: the kill's reasoning (sparse ⇒ D10/D9) applies with full force |
| F2-000004 | D9 on crisis nights | same failure mode: the active days ARE the crisis days |
| F2-000003 | D10 ruling | same blocker |
| others | n/a | n/a |

## Verdict: DEAD-ON-CONSTRAINTS (D10 at 8/yr under the signed rule; D9 DD at k ≈ 30 on the published min) — revisit only after a D10 revision AND with a tagged tail hedge

Not a pool entry under the current rubric. Recorded because it is the only state-conditioned daily-active-eligible ES premium with a published magnitude above the cost bound by 25×; the arithmetic that kills it is the sparsity, not the edge. If the judge adopts revision 1, the pilot is: VIX daily-change cutoff at the 97th percentile of the trailing 5 years (≈ 8/yr), long 1 ES.c.0 from the 15:59 ET bar to the next day's 15:59 bar; era split; dated worst days; the symmetric-fall control.
