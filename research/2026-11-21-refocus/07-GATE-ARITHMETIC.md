# 07 — Gate arithmetic: what a strategy must show to pass the frozen Rubric D, and why (2026-11-22)

Coordinator note (worker paddlefish, Spark task_152030f4d55f), written for the owner after the first H2 trial
(F2-000012) reached the dev judge at 8 PASS / 5 FAIL. Pure arithmetic on the frozen judge's own code
(`~/quant/harness-eval` at `88815d2`, tag rsi-v4-h1.2; `eval/checks/d_strategy.py`, `eval/stats/{dsr,hlz,minbtl,pbo}.py`)
and the ledger state at seq 232. No store data read, no trial, no rule changed. Script:
`scripts/gate_arith.py` → `scripts/gate_arith_out.txt` (run from `~/quant/harness-eval-dev`, same commit as the frozen
judge, with `uv run --frozen --no-sync python <path>`). Every number below is from that output unless it says "dev run"
(the F2-000012 dev judge D run of 2026-11-21, `/tmp/harness-gates/f2-000012_D_dev.json`) or "frozen run" (the frozen
gate of 2026-11-22, when it exists). Nothing here changes a threshold; §7 lists what only the owner can rule.

## 0. The answers in ten lines

1. **D3 as implemented is unpassable for any single strategy at the current ledger state.** The judge's V[SR] is the
   sample variance of the annualised Sharpe across every daily series it holds (candidate, grid, archived trials); with
   RSI-R-000001's −3.07 in that set V[SR] ≈ 3.1 and the "expected max" SR₀ is 2.10 at N_eff 4.5. The standalone net
   Sharpe that gives DSR ≥ 0.95 is then **2.5 on 15 years** (2.6 on T1's 9.6 years), and it rises to 2.7 / 3.0 / 3.3 /
   3.8 at N_raw 6 / 8 / 11 / 20. The shortlist's priors are 0.4–0.9. No volatility strategy in the literature nets 2.5.
2. **D6 (t ≥ 3) needs net SR ≥ 0.78 on 14.77 y and ≥ 0.97 on 9.6 y.** This is the gate the literature intends and it is
   reachable only by the top of the priors on the long sample.
3. **D7 does not bind** before N ≈ 20 (SR 0.5) / 159 (SR 0.7) on 15 y; 9 / 37 on 9.6 y.
4. **D4 on a 2–3 member grid can pass**, but only when the alternatives are clearly worse in a way that survives every
   CSCV half-split: with daily correlation 0.8 between members, a lead of ≈ 0.35 Sharpe gives median PBO 0.04 (2 members)
   or 0.02 (3 members); the 0.19 lead of F2-000012 gives 0.31 / 0.15. The straw-man rule caps the lead at 1.0.
5. The ledger-wide V[SR] is a judge implementation choice, not the Bailey–López de Prado definition (§3). Of the
   alternatives, two are defensible on their own grounds (the within-search V of the paper; the zero-skill
   sampling-variance V = 1/years that the paper's null actually implies), one is a reasonable documented prior (0.5, the
   code default), and the rest are tuning. Picking any of them **after** seeing that it lets F2-000012 pass is p-hacking
   the gate; adopting one for every future trial, before the next prereg, is a rule change the owner can make (judge code
   + a new freeze).
6. Under the code-default prior V = 0.5 the standalone hurdle is SR 1.27 on 15 y at N_raw 5 (1.46 at N 8, 1.77 at
   N 20); under V = 1/years it is 0.74 (0.81 / 0.92). Only the latter two are inside the shortlist's range.
7. **No single shortlisted strategy passes the frozen gate as it stands** (D3 alone decides that; D6 would also fail every
   prior below 0.78). Honest routes: a registered multi-line book (§5.2), a longer sample (helps D6/D7, not D3), or an
   owner ruling on D3's V[SR] and on D4's grid design (§5.3). The book route needs no judge code if the book registers
   under one frozen family; a cross-family book needs the `families` line of part (b)(i).
8. A book of k lines at net SR 0.6–0.8 with pairwise ρ ≤ 0.3 reaches SR ≈ 0.8–1.2 at k = 3–4 (√k law): enough for D6,
   for D3 under V = 1/years or V = 0.5 at k = 4 and ρ ≈ 0, **never** for D3 under the ledger-wide V while RSI-R-000001
   is in the sample.
9. F2-000012 is worth ≈ +0.3 Sharpe to a book: in market 3.2 % of days, so ρ ≈ 0 with any daily short-vol or
   relative-value line; sqrt(0.6² + 0.76²) = 0.97 against 0.6 alone. It can be carried as a line only through a new
   registration of the book (its own card, its own N), which the owner must allow explicitly because ruling 11 granted
   one registration of the object (§6).
10. Rulings the owner alone can make are in §7, each with a recommendation.

## 1. What the frozen judge computes (quoted)

**N.** `eval/ledger.py::count_configs`: "Raw N for Rubric D: every non-INFRA prereg counts max(1, n_configs,
n_configs_fitted)". Ledger at seq 232: RSI-R-000001 (n_configs 3) + F2-000012 (n_configs 2) → **N_raw 5**; F2-000012's
frozen gate adds nothing (its prereg is already counted). Every future prereg adds its `n_configs` the moment it is
registered, before any result.

**N_eff and V[SR].** `eval/checks/d_strategy.py::n_info` (l. 1280–1342): "N_eff = (N_raw − M) + ρ̄ + (1−ρ̄)·M over the M daily
return series the judge holds (archive + current + grid)"; "V[SR]: sample variance of the annualised Sharpe across the M
series; fewer than 2 series → `var_sr_prior` (default 0.5, the DSR paper's example). Archive:
`<judge_root>/trials/<trial_id>.json`". The archive is written by the judge after each D run; `_archived_series` skips only
families whose name starts with INFRA, so the F4_ml toy (`INFRA-D-000003.json`, family `F4_ml`, SR −0.51, 248 days) is in
the sample. On the frozen judge the archive today is {RSI-R-000001: −3.07 (1,006 days), INFRA-D-000003: −0.51}; after
F2-000012's frozen gate it gains F2-000012 (+0.76).

**SR₀ and DSR.** `eval/stats/dsr.py`: SR₀ = √V[SR] · [(1−γ)·Z⁻¹(1−1/N) + γ·Z⁻¹(1−1/(N·e))], DSR = PSR(SR₀) with the
skew/kurtosis-adjusted PSR, N = ⌈N_eff⌉. Dev run for F2-000012: M 4 (candidate, G1, RSI-R, toy), ρ̄ 0.158, N_eff 4.53,
V[SR] 3.10, SR₀ 2.10 annualised, DSR 0.0000 (PSR of 0.76 against a 2.10 benchmark over 3,723 days).

**D6.** `eval/stats/hlz.py`: t = SR_per_period · √T, floor 3.0; the Bonferroni haircut over ⌈N_eff⌉ only has to leave a
positive Sharpe (not binding: 18.5 % haircut at N 5). t ≥ 3 ⇔ **SR_annual ≥ 3/√years**.

**D7.** `eval/stats/minbtl.py`: MinBTL(N, SR) = (E[max_N]/SR)² years; MinTRL at SR* = 0 (orchestrator default
2026-11-11).

**D4.** `eval/stats/pbo.py`: CSCV with S = 16 blocks, C(16,8) = 12,870 half-splits; PBO = share of splits where the IS
winner's OOS rank is below the median; `d4_pbo`: PBO ≤ 0.05 PASS; (0.05, 0.10] only with DSR ≥ 0.97 **and** a lockbox
PASS; > 0.10 FAIL; near-duplicates (corr > 0.98) excluded; straw-man rule: IS lead > 1.0 Sharpe over every alternative
**and** alternatives' OOS median Sharpe < 0 → FAIL.

## 2. (a) The hurdles, by ledger state

Standalone candidate, daily Gaussian returns (the "F2 moments" column uses F2-000012's skew 12.1 / kurtosis 247: a sparse
event book's positive skew lowers the PSR denominator, so its hurdle is a little lower). N_eff = N_raw − 0.5 (the observed
pattern: ρ̄ ≈ 0.16 over the archive). "Now" = N_raw 5.

| sample | N_raw (what adds it) | V[SR] variant | SR₀ | **D3 hurdle SR** (Gaussian / F2 moments) | D6 SR | D7 |
|---|---|---|---|---|---|---|
| 15 y | 5 (now) | ledger-wide sample 3.10 | 2.10 | **2.53** / 2.43 | 0.78 | not binding |
| 15 y | 6 (+1 trial, 1 config) | 3.10 | 2.29 | 2.72 / 2.65 | 0.78 | |
| 15 y | 8 (+1 trial, GRID 3) | 3.10 | 2.57 | 3.00 / 2.97 | 0.78 | |
| 15 y | 11 (+2 trials, GRID 3) | 3.10 | 2.86 | 3.29 / 3.32 | 0.78 | |
| 15 y | 20 | 3.10 | 3.35 | 3.78 / 3.92 | 0.78 | MinBTL binds at SR 0.5 |
| 15 y | 5 | code-default prior 0.5 | 0.84 | 1.27 / 1.13 | 0.78 | |
| 15 y | 8 | 0.5 | 1.03 | 1.46 / 1.31 | 0.78 | |
| 15 y | 20 | 0.5 | 1.34 | 1.77 / 1.62 | 0.78 | |
| 15 y | 5 | zero-skill V = 1/years = 0.068 | 0.31 | 0.74 / 0.65 | 0.78 | |
| 15 y | 8 | 0.068 | 0.38 | 0.81 / 0.71 | 0.78 | |
| 15 y | 20 | 0.068 | 0.50 | 0.92 / 0.81 | 0.78 | |
| 15 y | 5 | within-family V 0.018 (F2: 0.76 vs 0.57) | 0.16 | 0.59 / 0.51 | 0.78 | |
| 15 y | 5 | RSI-R winsorised to −1 (V 0.72) | 1.01 | 1.44 / 1.29 | 0.78 | |
| 9.6 y (T1) | 5 | sample 3.10 | 2.10 | **2.64** / 2.52 | 0.97 | not binding |
| 9.6 y | 8 | 3.10 | 2.57 | 3.11 / 3.10 | 0.97 | |
| 9.6 y | 11 | 3.10 | 2.86 | 3.39 / 3.46 | 0.97 | MinBTL binds at SR 0.5 |
| 9.6 y | 5 | 0.5 | 0.84 | 1.38 / 1.19 | 0.97 | |
| 9.6 y | 5 | 1/years = 0.104 | 0.39 | 0.92 / 0.78 | 0.97 | |

How the sample V[SR] itself moves: it is dominated by RSI-R-000001. For the next trial (candidate 0.7, G1 0.6) the sample is
[0.76, −3.07, −0.51, 0.7, 0.6] → V 2.66, SR₀ 2.26; with 2 / 4 / 8 / 16 further archived series at 0.6 it is 1.97 / 1.55 /
1.09 / 0.69 and SR₀ 2.13 / 2.02 / 1.85 / 1.63 (N_eff rising at the same time). Without RSI-R the same sample has V 0.36.
In words: **the −3.07 keeps the D3 hurdle above 2 for the next ~20 trials, and N growth offsets the dilution.**

D7 N_max on 14.77 y: 20 at SR 0.5, 54 at 0.6, 159 at 0.7; on 9.6 y: 9 / 18 / 37. MinTRL at SR* 0 is 2,730 / 1,394 /
684 days for SR 0.5 / 0.7 / 1.0 (passes on both samples). D7 is the right size for this programme; D3 is not.

## 3. (b) Is D3's behaviour what the deflated-Sharpe literature intends?

**The definition.** Bailey & López de Prado (2014, "The Deflated Sharpe Ratio", JPM 40(5); SSRN 2460551): the researcher
runs N backtests (trials) of strategy configurations; under the null that none has skill, the Sharpe estimates are draws
with variance V{ŜR_n}; the expected maximum of those N draws is SR₀ (their Eq. with the Euler–Mascheroni weights, as the
judge codes it), and DSR = PSR(SR₀) asks whether the selected ŜR exceeds what selection alone would produce. V{ŜR_n} is
the variance **across the trials of that search** — the paper's "A Numerical Example" uses N = 100 trials with
V{ŜR_n} = 0.5 (annualised²) over 5 years; App. A.3 gives the correlation-adjusted N̂ that the judge implements. The paper's
trials are configurations of one strategy explored by one researcher, under one null (zero skill), and V{ŜR_n} is their
spread, which under the null is the sampling spread of a zero-skill Sharpe (≈ 1/years ≈ 0.07 on 15 y, 0.2 on 5 y) plus
whatever true-skill dispersion the trials carry. The paper's Section "What if V{ŜR_n} cannot be estimated" is the origin
of the 0.5 default.

**The judge.** `n_info` (quoted in §1) pools **every** daily series it holds — the candidate, its grid, and every archived
trial of every family, whatever its mechanism, cost structure or sample length — and takes their sample variance. The
`_archived_series` filter excludes only `INFRA*` families, not toys registered under a real family. This is the
"orchestrator decision, 2026-11-11" documented in the same docstring for N ("ALL non-INFRA preregs × n_configs ... counting
preregs only makes DSR/MinBTL/HLZ harder, never easier"); the V[SR] pooling has no separate decision record (the
docstring states it as the method). It is therefore an implementation choice: a conservative global prior on "how
dispersed are the Sharpes this programme produces", not the paper's within-search variance.

**What it does here.** RSI-R-000001's −3.07 is not a draw from a zero-skill null (SE of a 4-year Sharpe ≈ 0.5, so it is
≈ −6 SE from zero): it is a cost-destroyed book, scored as such (gross +0.01, net −3.07). Entering it into V[SR] says "the
programme's search produces Sharpes with SD 1.8", so the expected maximum of five such draws is 2.1 and nothing with a
realistic Sharpe can clear it. The same V applies to every later trial in every family (§2), until ~20 ordinary trials dilute
it. The DSR paper never contemplates a V[SR] dominated by one far-negative draw from a different strategy; its null is
symmetric and its SR₀ is the max of draws that look like the candidate's.

**Principled alternatives**, with the standalone 15-y hurdle at N_raw 5 (Gaussian) and what F2-000012 (SR 0.762) gets:

| variant | definition | V here | SR₀ | hurdle SR | F2-000012 DSR | on its own grounds |
|---|---|---|---|---|---|---|
| A. ledger-wide sample (frozen) | var across every held series | 3.10 | 2.10 | 2.53 | 0.000 | global prior; punishes everyone for one cost-killed trial; not the paper's V |
| B. within-search (paper) | var across the candidate's own GRID (and any prior configurations of the same object) | 0.018 (F2: 0.762 vs 0.572) | 0.16 | 0.59 | 0.999 | the paper's definition, but with GRID ≤ 3 it is estimated from 2–3 numbers and the Implementer controls it; needs a floor to be safe |
| C. within-family archive | var across archived series of the same frozen family + the grid | F2 today = B | — | — | — | between A and B; empty for a new family (falls to the prior) |
| D. zero-skill sampling variance | V = 1/years (SE² of a zero-skill annualised Sharpe over the candidate's own T) | 0.068 | 0.31 | 0.74 | 0.990 | the null the paper's SR₀ is defined under; depends only on T and N; cannot be gamed; strict enough that N = 20 needs SR 0.92 |
| E. code-default prior | 0.5 (the paper's example) | 0.5 | 0.84 | 1.27 | 0.339 | documented, candidate-independent; harsh (needs SR 1.3–1.8); what the judge would use with < 2 series |
| F. floor-and-cap on V | clip V to [1/years, 0.5] | 0.5 | 0.84 | 1.27 | 0.339 | = E whenever an outlier is present; only the cap matters here |
| G. winsorise archived SRs | clip each archived SR to [−1, 3] before the variance | 0.72 | 1.01 | 1.44 | 0.100 | arbitrary clip points; still fails F2; tuning |
| H. exclude |SR| > 3 series (symmetric D13) | drop series the "too good" logic would flag, both signs | 0.36 | 0.72 | ≈ 1.15 | — | an ad-hoc exclusion rule written to remove one record |

Defensible on their own grounds: **B** (it is the paper, but with a floor such as D's 1/years so a 2-member grid cannot
set V ≈ 0), **D** (the null's own variance; candidate-independent; the strictest of the candidate-independent choices
that are still inside the literature), and **E** as a documented conservative prior. **A** is defensible only as a
deliberate programme-level prior, and then the owner should know it means "no single strategy passes D3 for the next
~20 trials". **G** and **H** are tuning: they are defined by the one record they remove. **C** is B with a different
window and inherits B's problem.

What would be p-hacking the gate: choosing among A–H by which one passes F2-000012 (every row above shows that number
precisely so that the choice is made with eyes open), or changing V after a result and re-scoring that result as if the
rule had been in force. What is not: ruling, before the next prereg, that D3's V is B-with-floor or D for every future
trial, recording the ruling in `rsi/HARNESS_REVISIONS.md`, and letting the frozen verdict of F2-000012 stand as scored
under the rule in force at its gate (its card may say what the number would have been). The DSR literature is explicit
that the deflation must be fixed before the test, not after.

## 4. (c) D4 on small grids

The mechanics: with 2 distinct members the IS winner's OOS rank is 1 or 2, ω̄ = 1/3 or 2/3, so λ < 0 exactly when the IS
winner is OOS-worst; PBO = the share of the 12,870 half-splits in which the candidate loses to the alternative out of
sample. With 3 members (ω̄ ∈ {1/4, 1/2, 3/4}) λ < 0 only when the IS winner is OOS-worst of three; the middle rank gives
λ = 0 and does not count. With 4 members the bottom two ranks count. So a 2- or 3-member grid passes iff the candidate is
OOS-worst in ≤ 5 % of half-splits (≤ 10 % with DSR ≥ 0.97 and a lockbox PASS, which D3 makes unreachable today). On
15 years each half is ≈ 7.4 y; the SE of a Sharpe difference between two members with daily correlation ρ is
≈ √(2(1−ρ)/7.4), i.e. 0.23 at ρ 0.8, 0.52 at ρ 0.

Monte Carlo on the judge's `cscv_pbo` (Gaussian daily returns, 14.77 y, 60 draws per cell; median PBO and the share
of draws with PBO ≤ 0.05):

| members | SR candidate | SR alternatives | ρ | median PBO | P(PBO ≤ 0.05) |
|---|---|---|---|---|---|
| 2 | 0.76 | 0.57 | 0.8 | 0.31 | 0.22 |
| 2 | 0.76 | 0.57 | 0.0 | 0.56 | 0.07 |
| 2 | 0.76 | 0.40 | 0.8 | 0.04 | 0.53 |
| 2 | 0.76 | 0.20 | 0.8 | 0.00 | 0.92 |
| 3 | 0.76 | 0.57 | 0.8 | 0.15 | 0.23 |
| 3 | 0.76 | 0.40 | 0.8 | 0.02 | 0.67 |
| 3 | 0.76 | 0.20 | 0.8 | 0.00 | 0.95 |
| 3 | 0.76 | 0.00 | 0.0 | 0.04 | 0.55 |
| 4 | 0.76 | 0.40 | 0.8 | 0.03 | 0.60 |
| 2 | 1.20 | 0.76 | 0.8 | 0.00 | 0.82 |

F2-000012's observed 0.384 (lead 0.19, ρ 0.80) sits where the first row says it should. **A 2- or 3-member grid can pass**
when the alternatives are worse by ≈ 0.35 Sharpe or more at ρ ≈ 0.8 (a coin flip at 0.5 lead with independent members)
and the alternatives still make money out of sample (straw-man rule: lead ≤ 1.0 **or** alternatives' OOS median ≥ 0).
Near-duplicates (corr > 0.98) are excluded from PBO but still paid for in N.

The smallest honest design: **3 members = the candidate plus the two pre-registered "nearest sensible variants" that the
Implementer genuinely considered** (a slower and a faster version of the one free constant, or the gate on and off),
chosen so that each alternative is expected to be worse by at least 0.3 Sharpe at the candidate's correlation — and
declared with that expectation in the card before any number. A grid whose alternatives are expected to tie (lead
≈ 0.1–0.2) cannot pass D4 at 15 years whatever the mechanism: the test has no power there, and the right answer to a tie
is to register one member. A grid whose alternatives are expected to lose money is a straw-man grid and fails by rule.
What D4 cannot do with S = 16 on 15 years is distinguish a true 0.2 Sharpe lead from selection noise; that is the test's
power, not a defect.

## 5. (d) Can a single shortlisted strategy pass the frozen gate as it stands? No. The honest routes.

Shortlist priors (02-SHORTLIST): net SR 0.4–0.9 per line. Against §2: D6 needs 0.78 on 15 y (0.97 on 9.6 y) — only the
top of ranks 1, 2 and 4 reach it, on the long sample only; D3 needs 2.5+ under the frozen V and is unreachable by any
line; D4 needs a grid with a ≥ 0.35 lead, which is a design choice; D7, D9, D10 are passable (F2-000012 passed D7/D9).
**Under the gate as frozen the expected number of single-line passes is zero, whatever is built.** That is the fact the
owner needs: it is the ledger state (one cost-killed trial in V[SR]) and the D3 pooling rule, not the strategies.

### 5.1 Routes and what each needs

| route | what it changes | D3 | D6 | D4 | needs judge code + a new freeze | only the owner can rule |
|---|---|---|---|---|---|---|
| 1. Registered multi-line book under one frozen family | the candidate is a book `src/strategies/<book>/` trading k pre-registered lines with pre-committed risk weights; one card, one prereg (n_configs = its GRID), one N | book SR 0.8–1.2 at k 3–4: passes D3 only under V = 1/years or 0.5 (k 4, ρ 0); **never** under the frozen V | passes at SR ≥ 0.78 | GRID = weight sets with a real lead, or a single config (then D4 = FAIL by the "GRID ≥ 2" rule: a 2-member grid of {book, best single line} is the natural honest design) | **none** if the book's lines belong to one frozen family (F3_carry_vx for carry/RV/options lines; F2_event for event lines); a cross-family book (ES event line + VX carry line) has no `families` entry → (b)(i) one rubric line + freeze | that a book composed of separately registered lines is a new logical object (it is: new weights, new rebalancing, new D9), and whether its lines must each have passed their own gate first (nothing in the rubric says so; D12 attribution per line is reported anyway) |
| 2. Longer sample | 2010-06..2025-06 is already the full public window for ES/VIX lines; T1's lines start 2013-05 (VX settles) + warm-up; only data purchases extend options lines backwards | no effect on the frozen V hurdle (SR₀ is T-free; PSR's √T term is already large) | lowers 3/√years: 0.78 → 0.71 at 18 y | more blocks' worth of power | none | which data to buy (06-DATA) |
| 3. Owner ruling on D3's V[SR] | adopt B-with-floor, D, or E (§3) for every future trial, recorded in HARNESS_REVISIONS before the next prereg | hurdle 0.59–0.74 (B, D) or 1.27 (E) at N 5; 0.68–0.92 (D) at N 20 | unchanged | unchanged | `n_info` ≈ 10 lines + tests + judge_sync (a human freeze) | the ruling itself; whether F2-000012 stays scored under A (recommended: yes) |
| 4. Owner ruling on D4's conditional band | the (0.05, 0.10] band requires a lockbox PASS; D8 is a one-shot the owner triggers; nothing to change unless the owner wants (0.05, 0.10] to pass on DSR alone | — | — | widens the pass band by 0.05 | rubric D4 params + freeze | yes |
| 5. Reset of the archive (drop RSI-R-000001 from V) | — | = variant H | — | — | judge code; and it is tuning (§3) | not recommended |

### 5.2 The book arithmetic

k lines at net SR s with pairwise daily correlation ρ, equal risk: SR_book = s·√(k/(1+(k−1)ρ)).

| s | k=2 ρ0/0.3 | k=3 ρ0/0.3 | k=4 ρ0/0.3 | k=5 ρ0/0.3 |
|---|---|---|---|---|
| 0.6 | 0.85 / 0.74 | 1.04 / 0.82 | 1.20 / 0.87 | 1.34 / 0.90 |
| 0.7 | 0.99 / 0.87 | 1.21 / 0.96 | 1.40 / 1.02 | 1.57 / 1.06 |
| 0.8 | 1.13 / 0.99 | 1.39 / 1.10 | 1.60 / 1.16 | 1.79 / 1.21 |

03-THE-40-PERCENT's correlation caveat holds: ranks 2, 3, 5, 6, 7, 10 are all short volatility and lose in the same
quarters, so their pairwise ρ is nearer 0.5 than 0.3 (book SR 0.7–0.9 at k 3–4, not 1.2); the diversifiers are rank 1
(long/flat into stress) and rank 4 (in market 3 % of days). A 3-line book {rank 1, one short-vol line, F2-000012} at
0.7 / 0.6 / 0.76 with ρ ≈ 0.1 gives ≈ 1.1. That passes D6 with room, passes D3 under variants B, D or E (E needs k ≥ 4 or
SR ≥ 1.3 at N 5), and still fails D3 under the frozen V (hurdle 2.5). The ledger treats the book as one trial: its prereg
adds n_configs to N (so the lines' own registrations and the book's both count — a book of three separately registered
lines with a 2-member GRID costs N 3 + 2 + 2 + 2 = 9 over its life), D12 must reconcile the book's net to the engine, D9
reads the book's drawdown, and D13's look-ahead probes run on the book's orders.

### 5.3 Reading

Routes 1 and 3 are complementary: the book is the right object to deploy (03 §2 route B), and only a V[SR] ruling makes
any object scorable. Route 1 without route 3 produces a book that passes D2/D6/D7/D9/D10 and fails D3 by construction;
the honest report then says so and the owner decides whether a documented D3 FAIL under the global prior is a deployment
blocker. Route 3 without route 1 lets single lines at 0.8+ pass D6 only on the full 15-year window.

## 6. (e) What F2-000012 is worth as a component, and how it may be carried

Facts (dev run; the frozen gate is the official record): net SR 0.762 at 1×, 0.733 at 2×, 0.703 at 3×; 118 active days of
3,723 (3.2 %); 59 gated meetings of 120; net +$130.8k on 4 ES lots; DD 9.5 % at 10 % vol; skew +12; 2016-25 SR 0.98,
2010-15 SR 0.10; 2024-25 (the 12 new meetings) 21 bp a meeting, SR 0.85 — the record reproduced, not a new finding.

As a component: a line that is flat 97 % of days has daily correlation ≈ 0 with any daily carry, relative-value or
short-premium line (the only overlap is the 59 two-day windows, in which a short-vol line is usually also long the
market's drift). The optimal-weight Sharpe of two uncorrelated lines is √(s₁² + s₂²): 0.6 + F2 → 0.97; 0.5 + F2 → 0.91;
0.8 + F2 → 1.10. Its capital use is small (4 lots for two sessions, ≈ 4 windows a year), so in a book it is an overlay on
the ES hedge leg rather than a capital allocation; its risk contribution at the book's 10 % vol target is a few percent.
Its own weaknesses carry over: post-2016 concentration, D10 top-5 54 % of its PnL (2022 alone is $50k of $131k), and the
D6 miss by 0.07 of t.

How it may be carried legitimately, given its own gate failed and ruling 11 allowed one registration:

1. **Not as a re-registration of the line.** Ruling 11 is spent on F2-000012; its killed card (if the frozen gate fails)
   binds a standalone successor the way F2-000003's did.
2. **As a pre-registered line of a book candidate** — a different logical object (a weights-and-rebalancing rule over k
   lines) with its own card, GRID, prereg and N — **if and only if the owner rules that a killed line may be a component
   of a book registered later.** The rubric does not forbid it (nothing in Rubric D or docs/07 §3.3 says a book's lines must
   have passed individually; the kill clause binds "successors" of the line, and the book's claim is the diversification,
   not the line's own edge). The honest way to write it: the book's card declares F2-000012's line verbatim (constants
   frozen at the registered values, no re-tuning), with the line's own frozen D numbers quoted, and the book's GRID
   contains the book without that line as an alternative, so D4 and D12 measure whether the line earns its place.
3. **As a feature or overlay without registration** — no: that would be using a scored object outside the ledger, which
   CLAUDE.md rule 6 and D1 exist to prevent.

The frozen D record of F2-000012 is the first H2 datum on a ledger whose D3 cannot be passed, which is itself the reason
to put §7's first ruling to the owner now rather than after the next trial.

## 7. Rulings only the owner can make (one line each, with the recommendation)

1. **D3's V[SR] for every future trial: keep the ledger-wide sample (A), or adopt the zero-skill 1/years (D), or the
   paper's within-search variance with a 1/years floor (B+floor), or the 0.5 prior (E)?** — Recommend **D** (candidate-
   independent, inside the literature, strict at scale: SR 0.74 at N 5, 0.92 at N 20 on 15 y); recorded in
   HARNESS_REVISIONS as H2.1 before the next prereg; F2-000012 stays scored under A.
2. **May a book of separately registered lines be registered as its own candidate, and may a line whose own gate failed
   be a pre-registered component of it (the line's constants frozen, the book-minus-line as a GRID alternative)?** —
   Recommend **yes to both**, with the book under one frozen family where possible; the cross-family `families` line
   waits for (b)(i).
3. **Grid design rule for H2 trials: must the card state the expected Sharpe lead of each GRID alternative (≥ 0.3 at
   the candidate's correlation) before any number, with a 2–3 member grid as the default and a single-member
   registration allowed when no honest alternative exists (D4 then FAILs by rule and is reported as such)?** — Recommend
   **yes**; it is a brief rule, not judge code.
4. **D4's conditional band (0.05, 0.10]: keep the lockbox-PASS requirement (one-shot D8 the owner triggers) or let
   DSR ≥ 0.97 alone carry it?** — Recommend **keep**; it is the one place the lockbox earns its existence.
5. **F2-000012 after the frozen gate: killed card with a clause that permits ruling 2's use, or killed without it?** —
   Recommend the clause (written in the killed card under `do_not_retry_unless`), contingent on ruling 2.
6. **The 149 USD DiscountOptionData purchase** (approved, not yet made) still gates T1's lockbox (D8) and T2/T5 — the
   owner makes it personally; nothing here changes that.
7. **T1's pre-committed K0 line has failed** (08-T1-READINESS §1: weekly AR(1) 0.299 vs ≥ 0.5 on 2013-05..2017-12 for the
   traded contract; coverage passes): **(A) STOP as the spec says — T1 is not registered; a successor is a new T0 card
   (second contract, or a monthly rule) with its own lines written before any further number; or (B) rule the T1-tier
   screen lines suspended with the tier and register at T2 with the failure stated in the card?** — Recommend **A**, with
   the successor written as a line of a book (ruling 2).

Everything in §§2–6 is reproducible from `scripts/gate_arith.py`; the only inputs are the frozen judge's code, the
ledger's N (5) and the two archived Sharpes (−3.07, −0.51) plus F2-000012's dev-run numbers.
