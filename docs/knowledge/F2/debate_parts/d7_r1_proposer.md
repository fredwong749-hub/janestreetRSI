# R1 — Proposer statement — F2 debate 7 (2026-11-12): card F2-000007, FOMC-cycle even weeks on ES (long-only calendar book, flat default in odd weeks)

Authored by the F2 Lead in the Proposer role (task F2-PANEL-004: no helper agents). Read: panel brief incl. the
F2-PANEL-004 update, F2 README, killed/F2-000001..6 (F2-000006 killed in debate 6 today, commit of record pending),
F1/F3 killed, engine.md, store.md "INFRA-A-000005" (macro_events), judge interface §9, docs/07 §3,
research/2026-11-12-sweep R-Papers-002, R-Regime-001, R-Costs-001. Primary source [S1] read in full text (the authors'
first draft of 23 April 2014, NYU Stern copy, PDF retrieved 2026-11-12, pypdf extraction); the JF 2019 version [S1b] is
paywalled and cited at abstract level. **No Store number is in this statement**; coverage facts are the brief's.

## 0. Verification of the Researcher's pre-screen (R-Papers-002) against the full text

1. Cycle time [S1 §2a, Figure 1 caption]: days are **weekdays** (weekends omitted, holidays set to zero return), day 0 =
   the scheduled announcement day (the second day of a two-day meeting). **Week 0 = days −1 to 3; week 2 = days 9–13;
   week 4 = days 19–23; week 6 = days 29–33; week −1 = days −6 to −2; weeks 1/3/5 = days 4–8 / 14–18 / 24–28.**
   Footnote 5: 3 days in 20 years fall in "what would be week 7". Table 3's "week 6 only" row has an annual sd of
   1.57 % (vs 6.7–9.1 % for weeks 0/2/4), so week 6 occurs rarely: the six weekdays before the next meeting are
   numbered −6..−1 and take precedence over days 29–33 of the previous cycle (my reading of the text and of that sd;
   the Critic may test the alternative numbering as a diagnostic).
2. Published effect [S1 §2a–b, Table 1, 1994–2013, 160 meetings, CRSP value-weighted excess returns]: 5-day excess
   returns 0.57 / 0.30 / 0.42 / 0.61 % in weeks 0/2/4/6 vs ≈ 0 / −0.17 / −0.17 / −0.12 % in weeks −1/1/3/5; dummy
   regression: **+13.6 bp/day in week 0 and +10 bp/day in weeks 2/4/6 relative to odd-week days, both at the 1 % level**
   (robust SE); day-of-week and day-of-month fixed effects leave the coefficients "with little effect" (§4b).
3. Strategies [S1 Table 3, annual excess returns 1994–2013]: A buy-and-hold 8.47 % / sd 19.99 / SR 0.42; **B even weeks
   only 11.58 % / 13.92 / SR 0.83**; week 0 only 4.76 / 9.06 / 0.53; week 2 only 2.44 / 6.78 / 0.36; week 4 only
   3.02 / 6.69 / 0.45; week 6 only 0.93 / 1.57 / 0.59; C odd weeks only −2.67 / 15.04 / −0.18; **D long even / short
   odd 14.24 % / 21.78 / SR 0.65** ("worse than that of Strategy B"). Implementation claim: "could be implemented with
   very low transactions costs using an existing ETF".
4. Mechanism [S1 §3–5]: fed-funds volatility peaks in even weeks; Board of Governors meetings and discount-rate
   requests cluster bi-weekly; the even-week return is driven by days following Board meetings; pre-1994 intermeeting
   target changes fell disproportionately in even weeks; implied volatility is higher going into even weeks and
   predicts even-week returns. [S1b] abstract (JF 74(5), 2019): the pattern holds in the 1994–2016 extension.
5. **No post-2016 evidence exists in the sources available** (R-Papers-002; R-Regime-001 is about week 0's
   pre-announcement part only). The post-2016 split is therefore the first R1 line.

## 1. The card (candidate; GRID below)

**hypothesis_id:** F2-000007 — long 1 ES.c.0 on every NYSE trading day that falls in an even week of FOMC cycle time
(weeks 0, 2, 4, 6 as defined above, from the scheduled decisions in `macro_events`), flat on every odd-week day. No
parameter; calendar derived from the table and the weekday count.

**mechanism (PRIMARY only):** the US equity premium since 1994 has been earned in the even weeks of the FOMC cycle:
+13.6 bp/day (week 0) and +10 bp/day (weeks 2/4/6) over odd-week days, 1 % level, 1994–2013 [S1 Table 1], holding in
1994–2016 [S1b abstract]; the proposed source is bi-weekly Fed information flow — Board of Governors meetings and
discount-rate decisions cluster on a bi-weekly schedule, fed-funds volatility peaks in even weeks, and the stock
return is concentrated on days after Board meetings [S1 §3–5]; the premium is compensation for Fed-news risk that
arrives on that schedule (implied volatility rises into even weeks and predicts even-week returns, [S1 §2e]). Who pays:
holders who reduce equity exposure ahead of Fed news (odd-week returns are negative in the sample, [S1 §2a]). The
week-0 part overlaps the pre-FOMC drift (F2-000003, killed); weeks 2/4/6 are the new claim.

**exact_change (ONE candidate):**
- *Calendar.* For each NYSE day d: s = weekdays (Mon–Fri, holidays included) since the most recent scheduled FOMC
  decision day D0 ≤ d (day 0 = D0); n = weekdays to the next scheduled decision D1 > d visible at d (60-day lead;
  always visible, cycles are ≤ 8 weeks). Even(d) = (n ≤ 1 and n ≥ 1, i.e. d is day −1) OR (s ∈ 0..3) OR (s ∈ 9..13)
  OR (s ∈ 19..23) OR (s ∈ 29..33 and n > 6). Unscheduled statements (`scheduled = false`) never reset the cycle. The
  cancelled March-2020 meeting has no row, so the Jan-29 → Apr-29 2020 cycle runs 65 weekdays (days 34–58 are flat by
  the rule; days 29–33 = 2020-03-10..16 are even).
- *Position.* Target +1 lot (4 lots at `STRATEGY()` default) for day d iff Even(d), held from the previous NYSE day's
  close to d's close: the engine signal is on the 15:57 ET RTH bar of the day before the first even day of a block
  (visible 15:58:01), filled at the open of the **15:59 bar (rth_close, 0.75 tick)** = 19:59 UTC (EDT) / 20:59 (EST);
  the exit signal on the 15:57 bar of the block's last even day, filled at its 15:59 open. Settlement at the 15:59
  close. The position is held across the vendor roll of `ES.c.0` when a block spans the Monday after a quarterly
  expiry (engine `Rolls`: two costed legs). `strategy_phases [rth]`, `tradable_phases [rth]`, `history_days 61`.
- *Turnover and cost (costs-1.0.0, ASSUMED):* ≈ 25 blocks/yr (weeks 0, 2, 4 of 8 cycles plus rare week 6) ⇒ 50
  sides at $14.21 = **$710/yr/lot at 1×** ($1,420 / $2,130 at 2× / 3×) plus ≈ 2 held rolls/yr × $28 ≈ $57; ≈ 0.5 %
  of a 2014–25 median lot per year against a published gross of ≈ 11.6 %/yr (Strategy B's mean): **cost ≈ 5 % of the
  expected gross**, and the hold (5 days) makes the fixed round trip 2 × 1 % of the expected weekly move: the F2-000001
  cost bound is met by holding period.
- *Activity:* ≈ 46 % of weekdays ⇒ ≈ 115 in-market NYSE days/yr (D10 non-binding: the Gaussian null needs SR ≈ 0.35
  at 125/yr); every day in the block is a settlement day with PnL.
- *tail_hedge:* none — the book is a conditional long-ES book (F2-000002's "long leg is beta" lesson applies): the
  D9 DD ≤ 15 % line at the 10 % rescale and the beta bound are the pre-committed kill lines; no in-set instrument
  hedges a 5-day ES leg (debate-2 finding). *exposure* `directional`; *attribution* `delta_one`; `intended_size_mult` 1.
- *GRID (n_configs 3):* **G0** = the candidate (Strategy B); **G1** = long even / short odd (Strategy D, two-sided,
  reported as the alternative on the GRID, not the candidate); **G2** = weeks 2/4/6 only (week 0 excluded: the part of
  the claim that does not overlap F2-000003). Diff estimate ≈ 240 lines.

**expected_rubric_move:** D2: at the published level (Strategy B SR 0.83 on the cash index, 1994–2013) net SR ≈ 0.8
on ES; at a halved post-2016 gap ≈ 0.4–0.5 (D2 1× marginal, D6 fails). D6 needs net SR ≥ 0.773: the published level
with no margin. D3 at N = 3; D4 PBO over three correlated configs; D5 = D2; D7 passes for SR ≥ 0.42. **D9:** a
half-time long-ES book at the 10 % rescale is a ≈ 5.5-lot book on $1 M (whole-series vol ≈ 12 % of a lot's
notional); the constant-fraction ES benchmark has a 24.4 % DD at 10 % vol (F1-000001 F-m3) and the published
"sd down by a third" gives no DD; the March-2020 week 6 (days 29–33 of the extended cycle) is long by the rule:
**DD ≤ 15 % is the line most likely to kill**; ES97.5 on active days vs 3 σ_active ≈ Gaussian (115 days/yr) unless
the crash days are in-market. **D10:** non-binding by activity; ≥ 60 % positive years is the equity-premium count.
**Beta bound (family):** the even-week alpha over the unconditional same-horizon drift must have HAC t ≥ 2 on 2014–25
AND on 2010–25; the published statistic is the even-minus-odd contrast (t > 2.6 on 1994–2013); with 20 years the
authors' t ≈ 3 for +10 bp/day at a daily sd ≈ 1 %: on ES 2014–25 (≈ 1,330 even and 1,560 odd days) a 10 bp/day gap
gives an expected t ≈ 10/(1.0·√(1/1330 + 1/1560))·0.01 ≈ 2.7; a 5 bp gap ≈ 1.3: **a halved effect fails the line**.

**falsification (Proposer's pre-commitment; the Critic's R2 lines are added on top):**
- **R1 line 1 (post-published split, first by the task card):** KILL if the even-minus-odd daily contrast on ES
  2017-01..2025-06 (the years after the published 1994–2016 sample) is < 50 % of max(the 2010-06..2016-12 contrast, 0),
  or if the 2014–25 contrast has HAC t < 2.
- **R1 line 2 (beta bound):** KILL if HAC(5) t of δ (even-day dummy on daily ES settle-to-settle returns) is < 2 on
  2014–25 OR on 2010–25.
- **R1 line 3 (D9 drawdown):** KILL if the G0 stand-in's max drawdown at the 10 % whole-series rescale exceeds 15 %.
- **Controls:** the same rule on odd weeks (Strategy C) and on the cycle shifted by +1 week (+5 weekdays): KILL if the
  shifted-cycle book's even dummy is not distinguishable from the true one (δ_true − δ_shift HAC t < 2 on 2010–25).

**cost_version:** costs-1.0.0 (ledger label configs@dcd585004f7a1dc6). **budget:** 3.

**prior_art:** failure library: F2-000003 (pre-FOMC drift: the 24 h before the decision ⊂ week 0; killed on the
full-sample beta line and D10/D9; here the book is 46 % of days, so D10 is non-binding and the test is the beta
line on ≈ 2,900 days instead of 120 windows); F2-000002 (month-end calendar: calendar-only long = the equity premium
with a filter; here the published contrast is a within-sample even-vs-odd difference of 10–14 bp/day, 3–4× the
unconditional drift, with day-of-month controls in the source); F1-000001 (vol-managed ES = beta; here the exposure
is a fixed calendar on/off, not a forecast mapping; the DD prior 24.4 % is inherited); F2-000006 (killed today:
calendar-keyed two-leg book without a post-2014 edge; here the hold is 5 days and the cost 5 % of gross). Published:
[S1], [S1b]; R-Regime-001's decay literature covers only the week-0 part.

## Sources (access 2026-11-12; grades per docs/07 §4.1)

- [S1] Cieslak, Morse & Vissing-Jorgensen, "Stock Returns over the FOMC Cycle", first draft 23 April 2014, NYU Stern copy
  http://www.stern.nyu.edu/sites/default/files/assets/documents/cycle_paper_cieslak_morse_vissingjorgensen.pdf
  (retrieved 2026-11-12, 70 pages, pypdf). PRIMARY (authors' working paper; full text). Used for: cycle definition,
  Table 1 regression, Table 3 strategies, §3–5 mechanism.
- [S1b] Cieslak, Morse & Vissing-Jorgensen, Journal of Finance 74(5), 2019, 2201–2248,
  https://econpapers.repec.org/RePEc:bla:jfinan:v:74:y:2019:i:5:p:2201-2248 (abstract only; paywalled). PRIMARY
  (peer-reviewed), scoped to the abstract's 1994–2016 claim.
- R-Regime-001 (research note, 2026-11-11): Lucca & Moench 2018 Liberty Street post; Kurov, Wolfe & Gilbert 2021 FRL —
  the week-0 decay literature; PRIMARY sources listed there, not re-fetched.
- Project documents (PRIMARY): docs/infra/engine.md (rolls), store.md (macro_events point-in-time rule), configs/costs.yaml,
  judge interface §9, research/2026-11-12-sweep/R-Papers-002, R-Costs-001.
