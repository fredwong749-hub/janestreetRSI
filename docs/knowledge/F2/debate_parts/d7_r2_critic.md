# R2 — Critic — F2 debate 7 (2026-11-12): audit of card F2-000007 (FOMC-cycle even weeks, long-only ES, flat in odd weeks)

Authored by the F2 Lead in the Critic role (task F2-PANEL-004: no helper agents). Read: R1 (`d7_r1_proposer.md`, commit
eb4513f), the brief incl. the F2-PANEL-004 update, F2 README, killed/F2-000001..5 and the debate-6 output
(`scripts/f2_000006_falsify_out.md`, commit 20c6589), F1/F3 killed, `scripts/f2_000003_falsify.py` (the even-week
control it used: NYSE days since the decision, `cyc // 5`), store.md (macro_events), engine.md (rolls), judge
interface §9, [S1] full text. **No data, engine or evaluator run; no Store call; no number below is measured.** The
KILL boolean in (b) is committed before any script exists in run form (Red Team P3).

## (a) Rubric items at risk, by number

1. **Beta bound = the published statistic, and it is one bet on ≈ 10 bp/day.** The card's own arithmetic: a 10 bp/day
   even-minus-odd gap on ES 2014–25 gives an expected HAC t ≈ 2.7; 5 bp ≈ 1.3. The family line (t ≥ 2 on 2014–25 AND
   2010–25) therefore passes only if the post-2013 gap is at least ≈ 75 % of the published one. Three facts argue
   against: (i) debate 3 found the week-0 part (pre-announcement 24 h) absent on ES 2010–15 and present 2016–25 in the
   decision-day morning (22 bp/meeting ≈ 4 bp/day over week 0); (ii) the long bull market 2010–21 earned the premium on
   most days — the odd-week mean need not be ≈ 0 any more; (iii) R-Regime-001's decay literature. The REVISE path is
   G2 (weeks 2/4/6 only, the genuinely new claim), which must clear the same lines on its own.
2. **D9 drawdown is structural for a half-time long book.** At the 10 % rescale (k ≈ 5–6 lots on $1 M) the book is a
   2× levered ES position on its active days. 2020-03: the cancelled March meeting stretches the Jan-29 cycle, and by
   the card's own rule days 29–33 = **2020-03-10..16 are even (long)**: 03-12 (−9.5 % SPX) and 03-16 (−12 %) are both in
   the block, ≈ −21 % × 2 leverage ≈ −40 % of equity in one week unless the 03-09 (−7.6 %, day 28, odd) is also
   dodged. **The DD line is expected to fail on 2020-03 alone** (the F1-000001 constant-ES benchmark lost 24.4 % at
   10 % vol). 2022: 8 cycles of a bear market, ≈ 46 % long. The Proposer pre-committed on DD ≤ 15 %.
3. **ES97.5 in-market basis.** 115 active days/yr with the crash days inside: ES97.5/σ_active ≈ 2.34 Gaussian, ≈ 3 if
   the 2020-03 days are in-market. Reported; gated at 3.0.
4. **D10.** Non-binding by count (null ≈ 0.35 at 125/yr); the observed share of a long-ES book is dominated by the
   2020-03-13 / 03-24 rebounds if they are in-market; ≥ 60 % positive years is the bull-market count (11–13 of 16).
5. **Free choices / D4.** The week numbering has two readings ([S1] is not explicit): (A) the six weekdays before the
   next meeting are −6..−1 and override days ≥ 29 (the card's reading, supported by Table 3's week-6 sd 1.57 %);
   (B) days-since-last-meeting only, week 0 = {−1 (n = 1), 0..3}. Both are reported; (A) is the candidate. Debate 3's
   control used NYSE days (not weekdays) — a third variant, diagnostic only. The 15:59 fill (vs the 16:00 cash close
   of the paper) is the engine's convention ✓. G1 (long/short) is in the grid as the published Strategy D; G2 (weeks
   2/4/6) is the "new claim" alternative. n_configs 3 ✓.
6. **Engine / B11.** Signal on the 15:57 bar (visible 15:58:01) → the 15:58 bar opened 15:58:00 < 15:58:01 → ineligible
   → fills at the 15:59 open ✓ (rth_close). Early-close days (13:00 ET): the signal on the 12:57 bar fills at the 12:59
   open; the strategy must use "the bar two before the last RTH bar" rather than a clock — the stand-in uses the open
   of the last RTH bar. Rolls while in market: the Monday after a quarterly expiry is day 2–3 of some cycle only by
   accident; the stand-in prices the two roll legs at $14.21 each when a block spans a roll (`es_roll_in`). The
   visibility of the next decision (needed for n ≤ 6) is the 60-day lead ✓ (cycles ≤ 9 weeks = 63 days: day −6 is 8
   calendar days before the meeting, so the row has been visible ≥ 52 days ✓). Unscheduled rows (2019-10-11,
   2020-03-03, 2020-03-15 in the ES window) never reset ✓. B3 ✓ (ctx.as_of on macro_events + bars). A12: no new
   feature needed (`days_to_next_fomc` gives n; s needs the previous decision — a lookback of 70 days on the table) ✓.
7. **Costs** are not the question ($770/yr vs ≈ $17k gross on a $150k lot at 11.6 %); the judge's expensive impact
   convention adds < $3/side ✓. 2× / 3× costs cannot kill a 5-day-hold book; D2 at 2×/3× is the level gate again.
8. **Data.** ES.c.0 15:59 closes within contract + the roll legs (f2_daily_panel); SPX close-to-close as the cash
   cross-check (the published series is the CRSP VW index: SPX is the closest in-store proxy). macro_events scheduled
   rows ✓. Nothing new ✓.

## (b) Falsification (Lead, one script on the daily panel + macro panel, Store.as_of only; thresholds pre-committed here)

Definitions. Daily panel = `f2_daily_panel.build()` (NYSE days 2008-01-02..2025-06-30; ES from 2010-06-07); scheduled
decision days from `f2_macro_panel.load_macro` (scheduled = true, decision date = the NY date of event_ts). Cycle
numbering (A), candidate: for weekday w (Mon–Fri incl. holidays) s = weekdays since the last decision D0 ≤ w (s = 0 on
D0), n = weekdays to the next decision D1 > w; cycle day c = −n if 1 ≤ n ≤ 6 else s. Even(A) = c ∈ {−1, 0..3, 9..13,
19..23, 29..33}. Numbering (B): c = s except c = −1 when n = 1; same even set (diagnostic). Shifted control: Even(A)
evaluated at w − 5 weekdays (the cycle moved one week later). Odd(A) = NYSE days not Even(A). r_ES(d) =
ln(es_c1559(d)/es_c1559(d−1)) within contract (on `es_roll_in` days: ln(roll_out/prev close) + ln(close/roll_in)); r_SPX =
ln(spx_close(d)/spx_close(d−1)). Eras: 2010-06..2013, 2014–18, 2019–25, 2014–25, 2010–25, 2010–16, 2017–25; SPX
2008–25. HAC(5) throughout.

Tables. (i) **Era table**: mean bp/day, HAC t, n, sd for even / odd / all days, by week (0, 2, 4, 6, −1, 1, 3, 5) and
pooled, ES and SPX. (ii) **Beta bound**: y = μ + δ·Even(A) + ε (HAC 5) on ES 2014–25, ES 2010–25, SPX 2008–25, SPX
2014–25; variants: + day-of-week dummies; + week-0 dummy separately (δ_0, δ_246); Even(B); the shifted control
(y = μ + δ·Even(A) + δ_s·Even_shift + ε, and the difference test on δ − δ_s); the even-day excess over the all-day
mean. (iii) **Stand-ins** G0 (long even), G1 (long even / short odd), G2 (long weeks 2/4/6 only), C (long odd), S
(long shifted-even): 1 lot, $14.21 per side, roll legs $14.21 each, daily $ on all ES sessions; pooled $/yr, SR
gross / net 1×/2×/3×, top-5, positive years. (iv) **D9**: k, DD10, ES97.5/σ on in-market days, skew, worst 5 active
days dated, the 2020-03 and 2022 windows (brief (d) windows + 2011-08). (v) **D10** observed vs Gaussian null (judge
convention, 400 draws, seed 0). (vi) **Decay**: δ on 2010-06..2016-12 vs 2017-01..2025-06 with HAC 95 % CIs; yearly
table of G0 net 1×. (vii) **DSR** judge formula over the three GRID series. (viii) **Week-0 vs 2/4/6 split** by era
(the F2-000003 overlap).

**KILL(G0) = ANY of:**
1. t_δ(ES 2014–25) < 2.0 OR t_δ(ES 2010–25) < 2.0 [plain even dummy, HAC(5); beta bound, R1 line 2];
2. t_δ(SPX 2008–25) < 2.0 [the cash cross-check over the longest in-store sample, as in debate 3];
3. t(δ − δ_shift, ES 2010–25) < 2.0 [the shifted-cycle control, R1 control line];
4. decay: δ(ES 2017–25) < 0.5 · max(δ(ES 2010–16), 0) [R1 line 1];
5. SR_net1×(G0) < 0.773 [D6; subsumes D2 1× and D7];
6. SR_net2× < 0.3 OR SR_net3× ≤ 0 [D2];
7. DD10 > 15 % [D9, R1 line 3];
8. ES97.5(active) > 3.0 · σ(active) [D9 in-market basis];
9. top-5 share of net 1× > 25 % OR positive years < 10 of 16 [D10];
10. DSR_judge(G0) < 0.95 at N = 3.
Decisive by expectation: lines 1 and 7. **REVISE** = KILL(G0) AND some V ∈ {G1, G2} has every clause of KILL(V)
false on its own series (G1: lines 1–4 on the same δ (its edge is the same contrast) plus |β| of its daily PnL on the
ES day return ≤ 0.2 reported; G2: δ_246 in place of δ in lines 1–4 (weeks 2/4/6 vs odd), its own stand-in in 5–10) AND
DSR_judge(V) ≥ 0.95; one return to R1. **PASS** = KILL(G0) false ⇒ SUBMIT with the (c) edits.

## (c) Card audit (to apply on SUBMIT; none affects the boolean)

8 fields present. The Even(d) rule text in R1 ("n ≤ 1 and n ≥ 1") should read "n = 1"; week-6 clause "and n > 6" is
right under numbering (A). Mechanism: "who pays: holders who reduce exposure ahead of Fed news" is the authors'
conjecture (§2f "selling pressure in odd weeks … could result"), tag as such; the "$ transfer" language of debate 6
is absent ✓. CANDIDATE.yaml: `instruments: [ES.c.0, MACRO.FOMC]`, `table: bars_1m` (macro_events through
`ctx.as_of(..., table="macro_events", lookback=70 d)`), `strategy_phases [rth]`, `tradable_phases [rth]`,
`history_days 70`, `max_wait_bars 5`, `risk.max_abs_position 4` (G1: 4 long / 4 short), `initial_cash 1000000`,
exposure `directional` (G1 `neutral`), tail_hedge null, fits_in_sample false, attribution delta_one. The weekday
counter must be a pure function of (decision dates visible at T, T); never read `time_et`; never type dates. Tests:
golden on a synthetic 7-week cycle (days −6..−1 override), a 6-week cycle, the cancelled-meeting gap, a held roll,
an early close.

## Provisional vote

**KILL unless the run clears the boolean; REVISE to G2 only if weeks 2/4/6 alone carry a t ≥ 2 contrast on both ES
samples and the G2 book clears DD ≤ 15 %.** Expectation: line 7 fails on 2020-03 by construction of the rule; line 1
is the real test of the mechanism after 2013 and is a coin flip at best; lines 5–6 follow line 1.
