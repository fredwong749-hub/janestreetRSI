## Reading of the run (hand-written, VOL-ML-001 Implementer; appended verbatim by grid.py)

**Bottom line: nothing qualifies. No spec is proposed for pre-registration.**

The rules in `src/volagent/configs.yaml` (mapping, base edge, qualify) were committed before the grid ran. The
baselines below involve no fitted model.

1. **Base edge (F1-000003 rule) is found on one payoff only: P1, the delta-hedged SPX-root ATM straddle.**
   Always-short gross at 0x: SR 1.22, NW t 3.83 over 2010-2023 (post-2016: t 2.79). At 1x costs-1.4.0 (sold at the
   bid, bought at the ask, plus fees and ES hedge cost) it falls to SR 0.32, t 0.99. At 2x it is negative. In 2022 it
   is -0.72 at 1x. This repeats F1-000003's finding, "cost-dominated / one-era", on a longer window. Mean cost per
   trade is about 465 USD against a mean gross of about 630 USD. Note: F3-000005's "no premium at the money" reading
   was on 2020-25; on 2010-23 the hedged ATM straddle's mid P&L is positive.
   * P2 (SPXW weekly ATM straddle to Friday) has no base edge. Its short side is negative (t -1.21). Its long side is
     +0.34 at 0x and 0.07 at 1x. This is consistent with F3-000013 and F3-000011.
   * P3 (25d/10d put spread to the SET) has no base edge: short t 1.47. 2022 is -1.31.
   * P4 is MODEL-MAP's SPXW weekly model-free strip (research/2026-11-15-vol-models/MODEL-MAP.md section 2.0), added
     on the coordinator's instruction. It fails the base-edge rule and also MODEL-MAP's K0 gate:
     - gross 0x t is 1.67 on 2011-2023 and 1.00 post-2016;
     - at bids (the 1x line) t is 0.59 and 0.31.
     Caveat: our strip is truncated at K/S in [0.88, 1.08] (the chain read band). The far wing that MODEL-MAP expects
     to be rich is not in it. A full-wing K0 still needs the panel MODEL-MAP describes. This run does not settle K0.
     It only shows that the near-wing strip carries no edge at t >= 2.

2. **The models do not beat the unconditional book on the one payoff with an edge.**
   * On P1, the model-signed position gives OOS 0x SR 0.61-1.03 across the 16 configurations, against 1.22 for
     always-short.
   * At 1x every P1 cell is negative (-0.03 .. -0.42).
   * The models go long variance on 9-22 % of days. Those days lose: the forecasts carry almost no OOS information.
     corr(pred, y) is 0.01-0.04 for T1 and 0.05-0.10 for T2. The sign hit rate sits below the base rate of y < 0.
   * T1's top gain feature is `days_to_fomc`, a cyclic calendar count. That looks like the trees fitting noise.
   * T2 leans on `dd_63d`, `yz_22d_log` and `vvix_log`. Deeper trees (depth 4) are worse than depth 2 on P1 for
     every target and feature set.

3. **Best and worst cells at 1x.**
   * Best: C15 (T2, full, depth 4, seed 11) on P4, SR 0.11. Its paths are [0.10, 0.22, 0.32, -0.03, -0.08]. Hit rate
     0.61 on 2,663 trades. This is an informational cell: P4 has no base edge.
   * Worst: C03 on P2, SR -0.71.

4. **Multiplicity.**
   * N = 16 fitted configurations. N = 64 config x payoff variants were evaluated.
   * PBO (CSCV, 16 blocks) on the path-averaged daily 1x P&L: P1 0.25, P2 0.02, P3 0.35, P4 0.04, all 64 = 0.51.
     The low P2/P4 PBOs mean the in-sample ranking persists. They do not mean there is profit: those cells are
     negative or near zero.
   * DSR of the best cell: 0.22 at N = 16 (SR0 0.34) and 0.03 at N = 64. Its block returns have skew -3.5 and
     kurtosis 50.
   * MinBTL: 14.0 years supports at most 18 trials at SR 0.5. The best SR (0.11) would need 275 years at N = 16.
   * Effective trials on P1: N_hat 3.2 (rho 0.86). The seed pairs are near-duplicates, as the contract expects.

5. **What a pre-registration would need (for the coordinator; none is proposed).**
   * The only object with a recorded gross edge here is the unconditional hedged ATM straddle. Its cost (about 74 % of
     the gross at 1x) is the binding problem, not its timing.
   * A forecast cannot fix a cost-dominated book whose sign it predicts worse than "always short". A K1 that is
     honest for this family would be a cheaper fill: quote-level (cbbo) entry inside the spread, or fewer legs/rolls.
     That is an engine/cost question, not an ML one.
   * Next step for the strip: MODEL-MAP's K0 panel on the full wing, using rules committed first.

Window 2010-01-04 .. 2023-12-29. All P&L is UNVALIDATED (CLAUDE.md rule 6) and is EXPLORATION.

**How many times the grid ran.** The grid ran three times, always on the same 16 configurations.
`fit_log.jsonl` has 48 lines with 16 distinct hashes, so N stays 16.
* Run 1 reported a wrong worker RSS: `ru_maxrss` survives fork+exec, so it showed 1.85 GB per worker.
* Runs 2 and 3 measure VmHWM and add the y < 0 base rate, the renamed DSR key and this notes file.
* None of these code changes touched features, targets, payoffs or fits. Cells, PBO and DSR are identical across all
  three runs, which is a real-data determinism check on top of the synthetic test.
