# F3 panel brief (shared by Proposer and Critic; written by the F3 Lead, 2026-11-11)

You are one member of the F3 family panel of a SPX/VIX volatility research project run as an RSI loop with a
frozen evaluator (docs/03 §6 Rubric D, docs/07 §3 debate protocol). This is a DEBATE (free, no trial slot, no
backtest, no score). The repo is at /home/fredw/orca/workspaces/quant-vol-rsi/f3-panel (read-only for you except
the output file you are told to write). Do NOT run the backtest engine, the evaluator, or any script that reads
data; do NOT touch data/, src/, configs/, features/, tests/, rubrics_frozen/, TRIAL_LEDGER.jsonl, STATE.md, TASKS.md
or anything under ~/quant/. Web search / fetch for published sources is allowed and expected (record URL + access
date 2026-11-11). HARD RULE: the dataset ends 2025-06-30; nothing published or observed after 2025-06-30 may be used
as market evidence (no post-cutoff prices, events, papers' post-cutoff samples quoted as evidence; a paper published
earlier is fine). Pre-2025-07 academic papers are the evidence base.

## F3 family definition (docs/04 §5 item 3, docs/05 decision 2)

F3 = Carry: VIX term structure / variance-risk-premium harvesting, MUST carry a tail-hedge variant branch (Rubric
D9 is the gate carry strategies fail). Tradable set: VX futures + ES futures only (SPX options are NOT in the set;
docs/05 decision 2 defers the options decision to F3 pre-registration, so a card may NAME options as a dependency but
cannot trade them now). Family budget 30 scored trials (docs/08 §4); per hypothesis default 3. Project-wide scored
N is currently 0. D7: with ~12 years of VX daily data a candidate claiming SR ≈ 0.5 tolerates only a small number
of independent trials (docs/05 §2 table: 18 y → 33 at SR 0.5; 7 y → 6; 12 y is in between), so every scored trial
is expensive.

## Rubric D (frozen, rubrics_frozen/rubric_d_strategy.yaml; A/B/C must be full marks or everything is UNVALIDATED)

D1 pre-registration committed before the first run (mechanism, who pays, exact rule, cost version, thresholds, budget).
D2 net Sharpe: CPCV median path ≥ 0.5; at 2× costs ≥ 0.3; at 3× costs > 0 (event-driven, full costs, expensive impact).
D3 DSR ≥ 0.95 at the true ledger N. D4 PBO ≤ 0.05 (0.05–0.10 needs DSR ≥ 0.97 + lockbox). D5 CPCV: ≥ 80 % of paths
net Sharpe > 0, worst path > −0.5. D6 HLZ t ≥ 3.0, haircut Sharpe > 0. D7 backtest length ≥ MinBTL(N, SR) and ≥ MinTRL.
D8 lockbox (2025-07-01 on): net Sharpe ≥ 0.5 and PnL > 0, once. D9 tails: at a 10 % vol target max drawdown ≤ 15 %;
1-day ES97.5 controlled or explicitly hedged; skew must be reported; naked short vol with skew < −2 MUST have a tail
hedge. D10: top-5 days' PnL ≤ 25 % of total; ≥ 60 % of years positive; regime table required. D11 capacity curve
0.25×–4×, participation within the 10 % ADV cap. D12 attribution for vol trades: implied paid − realized harvested −
hedge cost − spread/fees = net PnL, residual ≤ 1 % of gross. D13 too-good audit (daily mean ≥ 0.4 % or Sharpe ≥ 3).
Other items that bite: B3 (data only via Store.as_of), B11 (rolls / expiry handled by the engine: a held VX.c.0
roll is two costed legs; a dated VX.F.<expiry> is cash-settled at the Cboe SOQ on expiry), A12 (every feature is a
registered pure function f(events, T) with finite lookback_seconds and an available_at_rule; offline == online).

## Hypothesis card format (docs/07 §3.2; all 8 fields or no submission)

hypothesis_id | mechanism (who pays and why they keep paying; PRIMARY sources only inside this field; every factual
claim sourced or tagged "unverified claim") | exact_change (ONE logical change: one parameter family / one feature /
one code region, estimated diff lines) | expected_rubric_move (which D items move, which may worsen; name D2, D3, D5,
D9, D10, D11, D12 explicitly) | falsification (Critic supplies in R2; Proposer may suggest) | cost_version |
budget (default 3) | prior_art (nearest dead hypothesis in the failure library + published prior art + what differs).
Source grades (docs/07 §4.1): PRIMARY = the paper/official document itself (abstract counts, scoped to what the
abstract says); SECONDARY = textbook / credible third-party processing; WEAK = blogs, aggregators, GitHub notes
(background only). State for each source what you actually verified (abstract vs full text).

## What the data store holds (Store.as_of only; facts the Lead verified 2026-11-11)

- futures_daily, Cboe per-contract VX: instruments VX.F.<expiry> (159 contracts, expiries 2013-01-16 … 2026-03-18),
  trade dates 2013-01-02 … 2025-06-27; fields open/high/low/close/settle/volume/open_interest/efp; 852 null settles
  (mostly 2013, back months). available_ts ASSUMED = next calendar day 08:00 America/Chicago (conservative, because
  the row carries open interest). VX point value $1000, tick 0.05.
- futures_daily, Databento VX.c.0 … VX.c.7 continuous daily 2018-11-06 … 2025-06-30 (available 16:01 CT same day).
- index_daily VIX close 1990-01-02 … 2025-06-30 (available 16:30 ET same day).
- bars_1m: SPX 1-minute 2008-01 …, ES.c.0 1-minute 2010-06 … (61 s delay). No SPX options, no intraday VX/VIX.
- Continuous series helper: src/data/futures_calendar.py continuous_series('VX', n, 'unadjusted'|'absolute'|'ratio',
  as_of=T): VX.c.n on trade date D = the n-th contract with expiry > D (a contract leaves the series ON its expiry
  date). Expiry rule: Wednesday 30 days before the third Friday of the following month.
- Registered features today: rv_rth_30m (SPX 30-minute realized variance), vx_term_slope (VX.c.1 settle − VX.c.0
  settle, unadjusted, latest common trade date). Any new feature must be registered the same way.

## Costs (configs/costs.yaml, version costs-1.0.0, ledger label configs@dcd585004f7a1dc6)

VX: half-spread 1.0 tick = $50 per contract per side (rth_mid; 1.5 ticks at open/close, 2.5 overnight; ASSUMED, no
bid/ask data), fees $1.70 per side, sqrt impact Y=1 (≈ $2–5 for 1 lot). ≈ $52–56 per side per contract ≈ 26–37 bp of
notional at VX 15–20 (the F1 panel measured ≈ 25 bp/side). ES: half-spread 0.5 tick = $6.25 mid-session, fees $2.33,
≈ $10.8 per fill. Participation cap 10 % of ADV. Every PnL figure in the project is UNVALIDATED until A/B/C are full
marks on the frozen judge.

## Engine facts that matter for a VX strategy (docs/infra/engine.md, scenarios.md)

- Engine streams one `table` per config (default bars_1m, bar_seconds 60). A daily-table run (table futures_daily,
  bar_seconds 86400) is CONFIGURABLE BUT UNTESTED (no B11 scenario, no B6 twin for a daily VX strategy yet).
- Fill = first bar whose event_time ≥ signal available_ts (+ latency). With Cboe rows (available D+1 08:00 CT) a
  decision on settle D fills at the OPEN of D+2 in the engine; with Databento VX.c.n rows (2018-11+) at the open of
  D+1. A falsification should use the conservative convention or state which it uses.
- Held roll on VX.c.0 = two costed fills (close old at its last print, open new at its first print). Dated contract
  VX.F.<expiry> held into expiry is cash-settled at the Cboe SOQ (the expiry-date `settle`), costless.
- Risk caps: risk.max_abs_position / max_order_qty per instrument; initial_cash default 1e6.

## What F1 already established (docs/knowledge/F1/, read it; the numbers below are from its scripts, Store.as_of only)

- A rolling log-HAR4 forecast of next-session SPX variance is validated as a FORECAST: pooled OOS QLIKE 0.256 vs random
  walk 0.402 vs bias-adjusted VIX²/252 0.326, beats the random walk 14–16/16 years, DM t vs bias-adjusted VIX −4.0; it
  under-reacts 3–12× on spike days (2018-02-05, 2020-03-06, 2025-04-02). Its edge over the option market is at 1–5
  session horizons; at h = 5 HAR beats bias-adjusted VIX (QLIKE 0.166 vs 0.200); at 22 sessions bias-adjusted VIX wins
  (0.234 vs 0.252). The feature (har4_log_fc_1d) is NOT yet registered; registering it is an unscored INFRA-A task a
  consumer card may name as a dependency.
- Delta-one ES exposure scaling by any function of the forecast is DEAD (beta, not forecast; D9 DD 19.2 % in 2022).
- Daily VX DIRECTION from forecast-vs-implied is DEAD: rank IC −0.075 (negative = contrarian), sign strategy net
  Sharpe −0.48 to −0.59 at 49 flips/yr with $52/side; the contrarian sign is "short vol after spikes" = F3 carry with
  a realized-vol filter, handed to F3. The h = 5 weekly-holding variant (≈ 10 flips/yr) was the strongest near-miss.
- F1 debate 2 explicitly handed to F3: "ES + VX hedge ratio" (F3's tail-hedge branch) and "VX sized by the forecast"
  (sizing a constant short VX = F3 carry).

## Panel rules (docs/07 §3.3)

No rhetoric in place of evidence; every factual claim carries a source or the tag "unverified claim"; unverified
claims may not enter the mechanism field. A card that cannot name the nearest dead hypothesis is not submittable.
Statements are ≈ 1200 words (hard cap 1600) plus the sources list. Only the Lead runs data; you reason and cite.
