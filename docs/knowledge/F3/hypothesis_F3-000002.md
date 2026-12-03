# Hypothesis card F3-000002 (final, after debate 2026-11-11, debate 2)

**Status: F3 CLOSED on the current tradable set (closure card; 0 scored trials; `killed/F3-000002.md`).** Debate record:
`debate_2026-11-11_F3-000002.md`. Counterexample test: `scripts/f3_000002_counterexample.py` → `_out.md`. The Critic's
R2 edits are applied below.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F3-000002 — F3 carry closure on {VX daily, ES futures} without options or intraday VX.

**mechanism (PRIMARY only, at abstract/full-text wording):** The premium is real and unconditional in sign: index
variance buyers accept a negative average excess return, mean ln(RV/SW) = −0.594 (t −9.48), 1996–2003, "to hedge
away upward movements in the index return variance" (Carr & Wu 2009, RFS 22(3), full text); constant-maturity
one-month VIX futures lost about 30 %/yr over 2006–2013 (Eraker & Wu 2017, JFE 125(1), abstract). Delta-hedged S&P 500
index option positions "underperform zero", larger in high-volatility periods (Bakshi & Kapadia 2003, RFS 16(2),
abstract; scope: options delta-hedged with stock, not VX or a static β-hedge — the bridge to an ES-hedged VX short is
an inference, tagged). Only unexpected, transitory realised variance is priced; hedging news about future variance
was costless on average 1996–2014 (Dew-Becker, Giglio, Le & Rodriguez 2017, JFE 123(2), abstract). Ex-ante VX premiums
"fall or stay flat when ex ante measures of risk rise" and predict ex-post VX returns with a coefficient near one
(Cheng 2019, RFS 32(1), abstract). Tagged inference (not sourced): "no VX/ES instrument delivers the premium without
the shock". Recorded corroboration (Store stand-in, background): the full-sample weekly regression of a 1-lot short-VX
PnL on the ES contract's PnL gives β̂ 0.41 contracts per lot, ρ 0.73, α̂ $2.4 k/yr per lot against $10.7 k gross.

**exact_change:** none in `src/`, `configs/`, `features/` (0 diff lines; ledger label configs@dcd585004f7a1dc6
unchanged). Deliverables: `killed/F3-000002.md`, README index row, this record. No INFRA-B request today (the
daily-table B6 twin / B11 scenario and an ES daily table have no consumer until a counterexample passes).

**expected_rubric_move:** nothing scored; A/B/C and D untouched; project N stays 0; F3 budget 30/30; no CANDIDATE.yaml,
no GRID.

**falsification (Critic R2 (b), run by the Lead in R3; thresholds pre-committed at rubric values, D+2 execution,
$80/VX side, $10.8/ES side, 1×/2×/3×):** V1–V8 (nearest / third naked; + long in backwardation 1:1; + short ES at the
causal trailing beta and at half of it; on only while VIX ≤ 20 / > 20; the β-hedged third contract). KILL-confirmed
if none passes D2 (≥ 0.5 / 0.3 / > 0) AND D9 (DD ≤ 15 % at 10 % vol pooled; skew ≥ −2 for unhedged) AND D10 (top-5 ≤
25 %, ≥ 8/13 years). Result: none passes; V7 (VIX > 20) passes D2 only (0.56 / 0.44 / 0.33) with DD 38 % and top-5
34 %; every β-hedged book has net ≤ 0.28. Closure confirmed.

**cost_version:** costs-1.0.0; `configs/costs.yaml` sha256 c7ccbadc3ce60b25…; ledger label configs@dcd585004f7a1dc6
(unchanged).

**budget:** 0 scored trials. Both base books fail D9 by 2× before a hedge; the hedge that D9 requires removes most of
the premium because most of the premium is equity beta on this sample; a card from the eight-variant grid would carry
n_configs 8 into the project-wide N (12.1 years support ≤ 14 independent trials at SR 0.5; the indicative DSR of the
best variant is 0.70 and its MinTRL at SR* = 0.5 is infeasible under the judge contract's formula).

**prior_art:** F3-000001 (dead, debate 1: D9-tail, cost-dominated, the slope filter subtracts). F1-000001 (beta, not
forecast; its bound "any successor needs a tail input or explicit hedge" is what F3 cannot satisfy inside the set).
F1-000002 (closure, 0 trials; its hand-offs "ES + VX hedge ratio" and "VX sized by the forecast" were tested here as
V4/V5/V8 and rejected). Published: Simon & Campasano 2014 (SECONDARY as used; ES hedge at regression ratios ≈ 1;
unhedged "higher profits, lower Sortinos"), Alexander & Korovilas 2012 (long-VX diversification seldom beats equity
alone except in extreme crises), Bakshi & Kapadia 2003, Dew-Becker et al. 2017, Cheng 2019, Eraker & Wu 2017,
Carr & Wu 2009 (PRIMARY).

## Reopen criteria (what a future F3 card must show)

(i) A hedge convex on the spike day: SPX/VIX options or a variance-swap proxy entering the tradable set (docs/05
decision 2), or intraday VX bars with a B6 twin and B11 scenario; or an ES daily table (INFRA-A, `build_bars`) or
multi-table engine streaming (INFRA-B) AND a sourced VX/ES construction passing the V1–V8 lines above. (ii) Under the
judge's Rubric D contract: one CANDIDATE.yaml (family F3_carry_vx, exposure short_vol, tail_hedge {instrument, tag
"tail", rule}), hedge orders tagged `tail`, STRATEGY(params, size_mult, train) scaling both legs with integer ES at
0.25×, attribute(result_dir) exact by construction (implied_paid = −N·1000·ΣΔ(F − VIX) over held days,
realized_harvested = N·1000·ΣΔVIX, hedge_cost = −PnL of `tail`-tagged fills, spread_fees = the judge's fill costs;
the static-curve carry share reported beside it). (iii) GRID length and hedge-alternative correlation stated against
the 14-trial cap, and the D7 MinTRL reading confirmed with the judge side.
