# R1 — Proposer — F2 debate 11 (2026-11-15): card F2-000011

The card is `docs/knowledge/F2/hypothesis_F2-000011.md` (8 fields, the state definition, data-honesty lines), and the
drawdown / D10 arithmetic is `scripts/f2_000011_r1_arith.py` → `_out.md` (Gaussian, no store data). Committed before any
store number (Red Team P3). The Proposer's statement in brief:

1. **What is new versus F2-000003 G2.** The state is the meeting's own price of uncertainty: the SPXW implied vol of
   the release session minus an ordinary session's, both from the d−2 16:00 snapshot. F2-000003 G2 used the 30-day VIX
   level, which mixes FOMC uncertainty with all other vol. HPWZ's mechanism is about uncertainty concerning the
   announcement, and Londono–Samadi show that this uncertainty has a price in spanning expiries. If the drift is that
   premium, the gap should sort meetings better than VIX.
2. **What I expect.** The drift is present on 2016–2023 gated meetings. Whether the gap beats VIX (K3) is a genuine coin
   flip, because the gap in vol points scales with the vol level, so it is correlated with VIX. D6 at 0.815 is the
   hardest line; DD is roughly 50/50 at that Sharpe unless the positive skew of F2-000003 reappears.
3. **Pre-commitment.** I accept the Critic's R2 boolean as binding. My own lines: KILL if the gated 2016–2023 t < 2, or
   if the gap gate adds nothing over the VIX gate in the encompassing regression.
4. **Free choices declared.** N = 8 meetings; strict ">"; E2 ≤ 10 sessions; 3 ≤ n(E2, E3] ≤ 10; strike and IV machinery
   copied from F3-000011 unchanged; the window is F2-000003 G0 unchanged; 1 lot; $11.08 per side.
