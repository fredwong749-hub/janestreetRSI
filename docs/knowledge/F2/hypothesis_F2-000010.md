# Hypothesis card F2-000010 (final, after debate 10, 2026-11-15)

**Status: KILLED in debate (R3, 0 trials spent; `killed/F2-000010.md`).** R1 commit 9a25e99, R2 rules commit f4c933d, R3 run
commit 4233c0a (`scripts/f2_000010_basis.py` → `scripts/f2_000010_basis_out.md`). No trial_request was sent. The fields
below are the R1 text (unchanged); results are in the falsification field and the verdict.

Full Proposer statement: `debate_parts/d10_r1_proposer.md`. Debate record: `debate_2026-11-15_F2-000010.md`. Task
RSI-PANEL-005 (Phase 2 panel; not a trial, no ledger slot, no score). Sweep-3 C9; F2-000009 successor.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F2-000010 — weekly ES timing on the option-implied futures basis: b_t = ES.F(t, T) − F_opt(t, T) at the
Friday 16:00 ET snapshot (F_opt from put–call parity on the SPX-root AM options with the ES contract's expiry T, OLS of
m_C − m_P on K over ≥ 4 two-sided pairs within ±2 % of the forward); state in the paper's per-week unit b^w = 1e4·b/S/τ_w;
z against the 52 preceding weeks; G0 = −1 ES.F.<T> if z ≥ 1, +1 if z ≤ −1, flat otherwise; entered at the next
session's first RTH bar (`available_ts` = next UTC day), held one week on the same contract; front = first quarterly with
> 14 days to expiry.

**mechanism (PRIMARY only):** [S1] liquidity demand for index exposure through futures, absorbed by dealers with
balance-sheet cost: the basis predicts next-week futures returns negatively (−3.9 to −5.1 bp per bp/week, t ≈ −3; 18
indices 2000–2017); Eq. 20 timing SR 0.68, 0.29 at a one-week lag. Who pays: end-users demanding futures exposure.
Mapping: the option forward replaces the paper's benchmark-rate-and-dividend value; b_t is the futures-specific part of
the deviation; sign: b > 0 (futures rich) ⇒ negative predicted return. A coefficient in (−1, 0) on b^w is convergence
only, not the mechanism.

**exact_change (ONE candidate):** `src/strategies/f2_basis/` reading `options_eod` (SPX root, the front quarterly's chain
at the last session of the week) and `bars_1m` `ES.F.<T>`; `configs/f2_basis.yaml`; tests; CANDIDATE.yaml (family
F2_state, directional, delta_one, fits_in_sample false). GRID n_configs 3: G0 extremes |z| ≥ 1; G1 always-in −sign(b^w −
expanding mean) (Eq. 20); G2 always-in −sign(b^w) (raw level). Bridge for 2024-01..2025-06 (OptionsDX ends 2023-12-29):
the ES calendar spread ln(ES_T2/ES_T1) annualised, z-scored (G0/G1 forms only), used only if it agrees with the option
basis on 2010–2023. Diff ≈ 250 lines (not built).

**expected_rubric_move:** SR ≈ 0.2–0.35 if the published size carried over to one index; D6 out of reach; D9 at risk in
2024 (persistent short per CME roll financing).

**falsification:** Critic R2 (`debate_parts/d10_r2_critic.md`); Proposer lines: b(2014–23) not ≤ −2 t; lag-1 not
distinguishable; b > −1; G0 net ≤ 0; DD10 > 15 %. **Result:** K0 0.962 (pass). b(2014–23) −27.4 bp per bp/week, NW t
−1.95 (ex-2022-H2 −25.3, t −1.67); 2010–23 −28.1 (t −2.24); 2018–23 −28.4 (t −1.92); lag-1 joint t(b | c) −1.96, t(b − c)
−0.82. K1-a and K1-b TRUE in both versions ⇒ KILL; K1-c/d false. The state has AR(1) 0.03, 34 % of its variance is the
last-five-minute ES move (snapshot asynchrony); its 4-week mean has t −0.91. Bridge rejected (corr −0.16; G0 agreement
0.10; the calendar spread is 99 % option-implied r − q). Books not computed (R2 order).

**cost_version:** costs-1.3.0.

**budget:** 3 proposed; 0 spent; none requested.

**prior_art:** killed/F2-000009 do_not_retry_unless (quoted in R1); bound (ii) episode lengths and the 2024 path shown first;
bound (i) not applicable (no CFTC state); F2-000005, F2-000007, F1-000001; sweep-3 C9 (block removed by INFRA-A-000014).

## Verdict

Panel vote (R3): KILL by the pre-committed rule (Proposer lines 1–2 met; Critic K1-a, K1-b true with and without the 2022-H2
seam; Lead KILL). Cause: forecast-fails + bridge-rejected. See `killed/F2-000010.md` (bound_on_successors,
do_not_retry_unless, reusable evidence).

## What a SUBMIT would have needed (not dispatched)

A registered pure feature `spx_parity_forward` in `features/registry.yaml` (inputs: `options_eod` SPX-root chain of one
expiry at one session; output F_opt, DF, n_pairs; availability = the row's `available_ts`, next UTC day), a strategy reading
it with `bars_1m` `ES.F.<T>`, the 2022-H2 16:15 source handled explicitly, and option quotes for 2024-01..2025-06. Not
proposed for implementation: the card is killed and the EOD chain is not synchronous with ES (killed record (i)).
