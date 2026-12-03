## Reading of the run (hand-written, VOL-ML-002 Implementer; appended verbatim by round2.py)

**Bottom line: nothing qualifies under the pre-committed rule. No spec is proposed for pre-registration.** As the README
expected, nothing reaches SR 0.3 at 2×. EXP changes the cost arithmetic but not the outcome: the closest variant, G4
(EXP, daily hedge), has SR 0.47 at 1× and 0.15 at 2×. All P&L is UNVALIDATED (CLAUDE.md rule 6) and EXPLORATION.

`configs_round2.yaml` was committed (fd8bc62) before `round2.py` existed. The code was committed (fd58a91) before the
first run. The model is fixed: always short, no fit, fit log = none.

1. **G1 reproduces round-1 P1 bit for bit.** This was checked before any other configuration was evaluated.
   * 3,386 trades. Mean gross 635.396402 and mean cost 466.077126 USD. SR 1.216407 / 0.318706 / −0.546998 at 0× / 1× / 2×.
   * Row by row against `payoffs.p1_straddle` on the same cache: same valid rows, and gross and cost are float-equal
     (max abs diff 0.0).
   * The snapshot id is 257b63c4… where round 1 had 20163b17…. Later tables were added to the store in between. The
     chain read is identical: 30,330,461 rows read, 7,331,621 kept.

2. **Where P1's 466 USD goes** (§1.4, measured; round 1 only had a reconstruction):
   * option half spreads: 177.86 at entry + 219.34 at exit = 397.2 (85 %);
   * ES: 62.75 (13 %), 5.36 contracts per trade over 21.4 rehedges;
   * fees: 6.12 (1 %).

   The README's equal entry/exit split is wrong. Exit crossings cost 1.23× the entry, because after 22 sessions the
   strike is usually off the money and its quoted spread is wider in points.

3. **The rehedge axis (G2, G3) cuts ES cost by 45 % / 42 %** (62.75 → 34.63 / 36.48). The gross also changes, and its
   dispersion rises:

   | | SR 0× | SR 1× | SR 2× |
   |---|---|---|---|
   | G1 daily | 1.22 | 0.32 | −0.55 |
   | G2 weekly | 0.96 | 0.31 | −0.33 |
   | G3 band | 1.19 | 0.38 | −0.40 |

   This matches §1.3: no hedge rule can rescue H22, because the binding cost is the two option crossings.

4. **The exit axis (G4-G6) removes the exit crossing (−219 USD) and half the fees.**
   * Daily-hedge ES cost rises to 95.93 (8.2 contracts, 30.8 rehedges over a 34-session hold). Cost per trade falls to
     276 and m0 rises to 2.49.
   * But the gross SR falls from 1.22 to 0.78: gross s.d. per trade is 3,367 vs 2,406 USD on a similar mean of 686.
     So SR is 0.47 at 1× and 0.15 at 2×.
   * **The extra hold adds variance, not premium.** G4's gross splits at τ = 11:
     - E → τ 11: 550 USD per trade, 91 %, NW t 3.01;
     - the last 11 sessions + SOQ night: 56 USD per trade, NW t 0.35.

     Under the weekly and band hedges the last leg is negative (−128 and −67 USD). EXP's whole improvement comes from
     skipping the buy-back. Holding through the high-gamma tail earns nothing measurable on 2010-23.

5. **F3-000012's lesson bites EXP.** Held to settlement, the option leg (premium minus settlement value, at mids) is
   +85 USD per trade gross and −95 at 1×. The hedge leg is +601.
   * By era, the option leg's share of the gross is −0.26 on 2020-23 and −0.96 on 2022-23.
   * The leg split of a delta-hedged straddle held to settlement mostly measures how much of the equity drift the long
     ES hedge captured while the short call went in the money. Rule 7 exists to reject exactly this, and it fails for
     G4-G6.
   * On H22 the option leg carries the edge (+409 at 1×; hedge leg −240).

6. **Stability.** Every CPCV path equals the full-sample series (no fit), so the six groups carry the information.
   * Group 4 (2016-12-30 .. 2019-05-02, which holds 2018-02) is negative at **0×** in every configuration.
   * At 1× group 3 (2014-09 .. 2016-12) is also negative for EXP, and group 2 for G1.
   * No configuration has every group > 0 at 1×.
   * DD10 at 1× is 21-39 % everywhere (≤ 15 % required); the lowest is G4 at 21.1 %.

7. **Multiplicity.**
   * DSR at N = 6: best G4 0.91 at 1× (≥ 0.95 required). At N = 70: 0.15.
   * PBO over the 6 at 1×: 0.45 (passes ≤ 0.5, the only rule any configuration passes besides rule 7 on H22).
   * MinBTL for G4's 0.47 at N = 70 is 26.6 years against 14.0 available.

8. **Descriptive tables.**
   * **Spread surface (§2c).** The ATM 35-63 DTE quoted half spread is 1.05 points on 2010-15, 0.555 on 2016-19 and 0.50
     on 2020-23. Per unit of vega it falls from 0.45 to 0.15 to 0.09 vol points. Pre-2016 quotes cost 3-5× more per vega,
     consistent with F3-000011's 21.5 vs 6.3 bp. By era, G4's m0 is 7.6 on 2020-23 against 2.49 on the whole window. The
     cost problem is concentrated in 2010-15, but choosing a post-2016 window would be a new selection. This round does
     not make that choice.
   * **Integer ES (§2f, G1, 10-lot book).** Integer cost per straddle is 62.64 vs 62.75 fractional. Hedge-error s.d. is
     194 USD against a gross s.d. of 2,406. Rounding is immaterial at 10 lots. 2,291 of 3,386 control trades predate
     MES, where the modelled 1-lot fractional hedge is not implementable.
   * **F3-000005 own-strike premium (σ_K² − RV over the hold).**
     - H22: t −0.69 on 2020-23, 0.08 on 2022-23.
     - EXP: t −0.68 / 0.05.
     - Labelled "cannot reopen: 2024-25 missing". The sign agrees with the killed card.

9. **What a round 3 would need.** On owned EOD data, the P1 family is closed by this round's own logic (README §4,
   point 4): EXP was the one lever whose sign could not be known in advance, and it fails.
   * The remaining dominant cost is the 16:00 OptionsDX quoted spread on the one entry crossing: 177 USD, 64 % of EXP's
     cost.
   * A round 3 is a data decision, not a rule decision. The candidate is the synchronous close NBBO window (SPX root
     15:59-16:01 ET, about 39 USD estimated, human approval needed). It would test whether the 16:00 vendor spread
     overstates the tradable spread: F3-000011 saw about 2× in 2022.
   * With that data, the single variable would be the fill price, holding G4's exit/hedge rule fixed. The cumulative N
     would be 71+.
   * Separately, the 2024-25 leg (149 USD bundle) is needed before any F3-000005 clause can be read.
   * Without new data, nothing here should be pre-registered.

**How many times the round ran.** All runs used the same 6 configurations. `variant_log.jsonl` holds one line per
configuration per run with 6 distinct hashes, so N stays 6.
* Run 1 had no notes file.
* Runs 2 and 3 add these notes and are the determinism pair.
* No code change between runs touched payoffs, paths or rules.
