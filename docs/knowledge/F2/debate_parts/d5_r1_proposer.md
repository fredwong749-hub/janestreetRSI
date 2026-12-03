# R1 — Proposer statement — F2 debate 5 (2026-11-12): card F2-000005, daily-active overnight-drift windows on ES, flat default

Authored by the F2 Lead in the Proposer role (task F2-PANEL-003 allows no helper agents; the task card also lets the
Lead kill in R1 on the cost bound alone, so the Proposer round is written as the cost-bound opening the card requires,
with the measurement that decides it). Read: panel brief incl. the F2-PANEL-003 update, F2 README (constraints after
debates 3–4), killed/F2-000001..4, F1/F3 README + killed, docs/infra/engine.md, bars.md, costs.md + configs/costs.yaml,
store.md, src/etl/sessions.py (ES regimes), judge interface doc §9 rulings 10–13, docs/07 §3. Primary source [S1] read in
full text (PDF retrieved 2026-11-12). Numbers below are published [S1], the brief's, or the Lead's Store.as_of
measurement in `scripts/f2_000005_r1_cost.py` → `scripts/f2_000005_r1_cost_out.md` (UNVALIDATED stand-in, not a score).

## 1. The cost-bound arithmetic (the card must open with it; F2 README cost bound: edge ≥ 10 bp per round trip on 2014–25 ES)

**Documented edge.** [S1] Table I (ES mid-quote hourly log returns, January 1998 – December 2020): the 02:00–03:00 ET
hour earns **1.48 bp per day** (HAC t 7.13; 3.7 % annualised); the neighbouring hours 24–01 and 01–02 earn 0.46 and
0.43 bp (t 2.77, 2.75); the "opening hour" 09:00–10:00 earns −1.24 bp (t −2.60) and 17:00–18:00 −0.43 bp (t −3.62);
every other hour is flat. [S1] §II.C: the opening-hour return is negative only in recessions (2000–03, 2007–09, 2020)
and "slightly positive and insignificant" in 2011–2020. [S1] Table IX (2004.1–2020.12): the long-OD strategy
(02:00 → 03:00) earns 3.75 % p.a. at Sharpe **1.10 before costs and −0.54 after bid-ask** (the one-tick overnight
spread); OD+ (01:30 → 03:30) 6.21 % p.a., Sharpe 1.30 → 0.26 after costs; the authors' own conclusion: "With
transaction costs, the OD is not profitable in practice" (§VI). No post-2014 subsample magnitude is published; the
2011–2020 panel of figure 5 is described as "large, positive, and significant at the 5 %" without a number.

**Cost per round trip (task-card convention, costs-1.0.0, eth phase):** $31 at 1×, $62 at 2×, $93 at 3× per 1-lot
round trip (half spread 1 tick = $12.50 + fees $2.33 per side, plus ≈ $1 impact); the impact-inclusive debate-4 figure
is $34.66. On the contemporaneous ES notional (entry price × $50) that is:

| era | ES notional (mean, $k) | cost 1× bp | 2× | 3× | impact-incl. |
|---|---|---|---|---|---|
| 2010-06..2013 | 67 | 4.59 | 9.17 | 13.76 | 5.13 |
| 2014–19 | 115 | 2.69 | 5.38 | 8.07 | 3.01 |
| 2020–25 | 212 | 1.46 | 2.93 | 4.39 | 1.64 |
| 2014–25 | 148 | 2.10 | 4.20 | 6.30 | 2.35 |

**Measured edge on ES.c.0 (fill-to-fill with the engine's timing, within contract, HAC(5) t; Table 2 of the output):**

| window | 2010–13 | 2014–19 | 2020–25 | **2014–25** | full 2010–25 | edge / cost 1× (2014–25) |
|---|---|---|---|---|---|---|
| OD long 02:00–03:00 ET (the pre-registered window) | 1.18 (2.4) | 0.49 (1.7) | 0.64 (1.2) | **0.57 (1.9, n 2,957)** | 0.71 (2.8) | 0.27 |
| OD+ long 01:30–03:30 | 1.86 (2.1) | 1.75 (3.7) | 0.75 (0.8) | 1.27 (2.5) | 1.41 (3.2) | 0.60 |
| ON3 long 00:00–03:00 | 1.98 (2.4) | 1.41 (3.2) | 1.77 (1.8) | 1.58 (3.0) | 1.68 (3.7) | 0.75 |
| LSE long 08:00–09:00 Europe/London | 0.32 (0.5) | 0.28 (0.7) | 0.41 (0.7) | 0.34 (1.0) | 0.34 (1.1) | 0.16 |
| OPEN short 09:00–10:00 ET | −0.20 (−0.2) | −0.70 (−1.1) | −0.62 (−0.5) | −0.66 (−1.0) | −0.55 (−1.0) | −0.32 |
| control: OD shifted +3 h (05:00–06:00) | 0.50 (0.9) | 0.30 (0.9) | 0.13 (0.3) | 0.22 (0.8) | 0.28 (1.1) | 0.10 |

The pre-registered window's edge on 2014–25 is **0.57 bp per round trip against a 2.10 bp cost at 1×: 17.5× below
the family's 10 bp bound and 3.7× below the cost itself.** The widest documented window (00:00–03:00, three hours,
one round trip) reaches 1.58 bp: 6.3× below the bound and still below the 1× cost. In the 24 × era table (Table 1 of
the output) no hour of the ES day has a 2014–25 mean of 1.0 bp or more (largest: 14–15 ET 0.94 bp, t 1.9; 11–12 ET
0.83 bp, t 1.6; 02–03 ET 0.57 bp): no fixed clock-time hourly window on ES clears even the 1× cost after 2014, in
either direction. The short leg of the two-sided design has the wrong sign: the opening hour is **+0.66 bp** on 2014–25
(the published −1.24 bp was a recession artefact, as [S1] §II.C itself says), so shorting it loses 0.66 bp plus 2.10 bp
of cost per day.

**R1 cost line (pre-committed in the script header before the run): KILL-in-R1-on-cost if the OD edge on 2014–25 is
below 10 bp per round trip. It is 0.57 bp. The documented figure (1.48 bp) already fails the bound; the measurement
only shows the contemporaneous number is lower still and the cost in bp of notional is above the edge in every era.**

## 2. Engine timing, session phases, DST (stated for the record)

- Fill rule (docs/infra/engine.md): the bar labelled 01:59 ET is visible at 02:00:01; an order placed then fills at the
  open of the 02:01 bar (bar 02:00 opened one second before the signal was visible); the exit signal on the 02:59 bar
  fills at the 03:01 open. Stand-in fills = open of the first bar labelled in [H:01, H:06]. The 02:00–03:00 ET hour is
  in the **eth** phase on every ES session (Globex 18:00 ET → 17:00 ET; 17:15 before 2015-09-21, 17:30 before
  2012-11-19; the 16:15–16:30 ET halt until 2021-06-25). The opening hour spans eth (09:00–09:30, half spread 1 tick)
  and rth_open (09:30–10:00, 1 tick). A strategy must declare `strategy_phases: [rth, eth]` and
  `tradable_phases: [rth, eth]` or no fill can happen in the window.
- UTC: 02:00 ET = 07:00 UTC under EST (UTC−5) and 06:00 UTC under EDT (UTC−4); 03:00 ET = 08:00 / 07:00 UTC; 09:00 ET =
  14:00 / 13:00 UTC; 10:00 ET = 15:00 / 14:00 UTC. Windows are defined on the America/New_York clock (the paper's);
  the European open on its own clock (08:00 Europe/London = 03:00 ET, 04:00 ET in the asynchronous-DST weeks) is the
  LSE variant above; it is weaker (0.34 bp).
- Coverage: the window exists on 2,957 of 2,958 weekday dates in 2014–25 (ES trades US-holiday mornings; the holiday
  window's PnL settles with the next CME trade date), 256.8 active days a year; 0 windows span a vendor roll (the roll
  happens at the first bar of the new contract's session, before 02:00).

## 3. Beta-bound design and the no-mechanism control

Net exposure over a full day is zero by construction for the two-sided book (+1 lot-hour, −1 lot-hour) and 1/24 of a
day for the long-only window; the contemporaneous SPX close-to-close beta of the 02–03 window return is 0.01 (Table 5
of the output), so nothing here is equity beta. The mechanism test is the window's excess over the same rule shifted
+3 h: **0.35 bp (t 0.82) on 2014–25, 0.43 bp (t 1.13) on the full sample**: the beta-bound line (HAC t ≥ 2 on both)
fails. [S1]'s inventory channel (reversal of the previous day's move) is visible as a negative loading of the 02–03
return on the lagged SPX day return in 2010–13 (t −2.0) and 2014–19 (t −2.6) and absent in 2020–25 (t +0.6); it would
make the book conditional (buy-the-dip), and [S1] Table IX prices that at 6.07 % p.a. on ≈ 50 % of days, i.e. ≈ 4.8 bp
per active day before costs: also below the 10 bp bound.

## 4. D9 / D10 arithmetic for a book active ≈ 257 days a year (1 lot, net 1×)

- Per-day net sd of the 1-h hold ≈ 15 bp of notional ≈ $235 on 2010–25 (sd of the OD window 15 bp, n 3,869). The
  whole-series 10 % vol rescale is k ≈ 27 on the $1 M base (Table 3): one −3 % overnight hour is −12 % of equity.
- At that scale the net 1× book's drawdown is 273 % of equity (B0), 286 % (two-sided), 108 % (00–03); the gross mean
  is 0.72 bp/day against a cost of 2.1–4.6 bp/day, so the equity line is a −$6k to −$10k/yr/lot straight line
  (Table 7: 2 positive calendar years of 16, both 2020 and the 2025 half-year).
- ES97.5 of the in-market days (every day) is 3.1–3.5 × their daily vol for every book and both controls: hourly ES
  returns are fat-tailed (skew +0.4, the 2020-03 hours), so even the tail line fails for a clock book.
- D10: the design goal is met in form, n_active ≈ 3,869 and the Gaussian null for the top-5 share on gross is 12.8 %
  (observed 38.5 % on gross for the OD book: the 2020 crisis hours), but the net total is negative, so the share is
  undefined; 2 of 16 years positive.

## 5. The card (docs/07 §3.2; recorded for the failure library; not submitted)

**hypothesis_id:** F2-000005 — daily-active overnight-drift windows on ES, flat default, two-sided: long 1 ES.c.0 from
the 02:01 ET fill to the 03:01 ET fill (the [S1] overnight-drift hour), short 1 ES.c.0 from the 09:01 to the 10:01 ET
fill (the [S1] opening hour), flat on every other minute; pre-registered window edges from [S1] Table I, not fitted.

**mechanism (PRIMARY only):** market makers absorb the U.S. close's order imbalance and unwind it into the arrival of
European participants, demanding a positive expected return for the inventory risk; the drift is concentrated in the
02:00–03:00 ET hour (1.48 bp/day, t 7.13, positive in 20 of 23 years 1998–2020), is tied to closing relative signed
volume with an asymmetric response (sell-offs reverse more than rallies), shifts with the Tokyo and London opens
under DST, and is not explained by scheduled macro, monetary or earnings releases [S1 abstract, §II.A–C, §IV, Tables
I, VIII]. The opening-hour short leg's mechanism is NOT documented outside recessions [S1 §II.C]. Who pays: liquidity
demanders at the U.S. close pay the market makers' inventory premium [S1 §I, Grossman–Miller framing].

**exact_change:** new `src/strategies/f2_event/strategy.py` + `configs/f2_event.yaml` (ES.c.0 bars_1m only;
`strategy_phases: [rth, eth]`, `tradable_phases: [rth, eth]`, `initial_cash` 500k, 2010-06-07..2025-06-30); target-
position rule p* = +1 iff 02:00 ≤ ET clock < 03:00, −1 iff 09:00 ≤ ET < 10:00, else 0, submitted as p* − own target on
every on_bar (idempotent); 2 round trips a day, ≈ 514 fills/yr/lot, cost ≈ $15.8k/yr/lot at 1×
(Table 3) against a gross of −$0.4k (two-sided) or +$1.9k (long-only); tail_hedge none (flat default, zero net
daily exposure); GRID {G0 two-sided, G1 long-OD only, G2 long 00:00–03:00}; ≈ 120 diff lines.

**expected_rubric_move:** D2 fails at every cost multiple (net SR −1.8 / −3.6 / −5.3 two-sided; −1.6 / −3.7 / −5.8
long-only); D6/D7 moot; D9 DD 270–290 % at the rescale; D10 2/16 positive years; D11/D12 delta_one, no capacity
issue at 1 lot; D13 none.

**falsification:** the R1 cost line (above); Critic lines pre-committed in the script header and evaluated for the
record: 9 of 9 true for every book and both controls.

**cost_version:** costs-1.0.0 (ledger label configs@dcd585004f7a1dc6). **budget:** 0 (killed in R1).

**prior_art:** F2-000001 (sub-hour ES hold on a same-day return sign; cost-dominated, gone after 2013) — here no
signal at all, a clock window with a documented hour-specific drift; the cost finding is the same. F2-000004 (ETH
overnight hold keyed to NFP eves; no mechanism) — here the hold is one hour on every night, not an event night; the
unconditional overnight drift that debate 4 measured at 3.6 bp over 14.4 h is the same object, now resolved by hour:
1.68 bp sits in 00–03 ET, nothing is tradable at 1 lot. F1-000001 / F2-000002 beta bound — met by construction here
(beta 0.01), which is why the kill is on cost and on the shifted control, not on beta. Published prior art: [S1];
Lou–Polk–Skouras 2019 (firm-level overnight vs intraday, cited by [S1]; background only); Knuteson 2020–22
(unrefereed; background only); Bondarenko–Muravyev 2020 (cited by [S1] as replicating the European-open finding;
not retrieved).

## Sources (access 2026-11-12)

1. [S1] Boyarchenko, Larsen, Whelan, "The Overnight Drift", Federal Reserve Bank of New York Staff Report 917, February
   2020, revised August 2022. PRIMARY, **full text** (98-page PDF, text extracted locally: abstract, §I–II, §VI, Tables I,
   II, VIII, IX): https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr917.pdf ; landing page
   https://www.newyorkfed.org/research/staff_reports/sr917 (gives no journal reference; the task card cites RFS 2023,
   not verified here). Sample January 1998 – December 2020, ES mid quotes, Refinitiv tick data.
2. Lou, Polk, Skouras, "A tug of war: Overnight versus intraday expected returns", JFE 134(1) 2019. Citation only (via
   [S1]'s related-literature section; firm-level); background.
3. Knuteson, "They Still Haven't Told You" (2020) / "Celebrating Three Decades of Worldwide Stock Market Manipulation"
   (2022), arXiv, unrefereed. Not retrieved; method/background only, as the task card requires.
4. Bondarenko & Muravyev (2020), "Market Return Around the Clock: A Puzzle", working paper. Citation only via [S1].

## Unverified background (kept out of mechanism)

- The ES notional path per era is the Lead's measurement of the entry fills (Table 2), not a published figure.
- [S1]'s bid-ask cost in Table IX is the quoted overnight spread of 2004–2020 (one tick after 2004); the store's cost
  model charges 1 tick half spread + fees + impact, i.e. more than [S1]'s spread alone.
- The journal (RFS 2023) version of [S1] may differ from the August 2022 staff report read here.
