# F2 panel brief (shared by Proposer and Critic; written by the F2 Lead, 2026-11-12; updated 2026-11-12 for F2-PANEL-002, debates 3 and 4)

You are one member of the F2 family panel of a SPX/VIX volatility research project run as an RSI loop with a
frozen evaluator (docs/03 §6 Rubric D, docs/07 §3 debate protocol). This is a DEBATE (free, no trial slot, no
backtest, no score). The repo is at /home/fredw/orca/workspaces/quant-vol-rsi/f2-panel-2 (read-only for you except
the one output file you are told to write).

## What changed since F2 closed (read this first; F2-PANEL-002, 2026-11-12)

1. **A macro release calendar is in the store** (INFRA-A-000005, canonical table `macro_events`, instruments
   `MACRO.FOMC` / `MACRO.CPI` / `MACRO.NFP`, read only through `Store.as_of(T, [...], fields, table="macro_events")`;
   docs/infra/store.md "INFRA-A-000005"). Rows are release DATES and TIMES only (no outcomes, no consensus, no
   surprises): `event_ts` (UTC release instant), `time_et`, `scheduled` (false for 7 unscheduled FOMC statements),
   `reference_period` (CPI/NFP reference month), `time_known`. Point in time (ASSUMED): a scheduled row is visible from
   release date − 60 calendar days 00:00 UTC (`event_time = available_ts`), so at T a strategy sees the schedule up to
   T + 60 days and never beyond; unscheduled statements are visible only from the statement itself (never a signal).
   Counts in the public cut: 139 scheduled FOMC decisions (8/yr; 7 in 2020, the March 2020 meeting was cancelled;
   release time 14:15 ET until early 2013 (33 rows), 12:30 ET on the 8 press-conference meetings of 2011–12, 14:00 ET
   since (98 rows)); 210 CPI and 210 NFP releases, all 08:30 ET. This satisfies the first F2 reopen condition.
   Registered feature `days_to_next_fomc` (features/registry.yaml, `src/features/macro.py`): calendar days from T to
   the earliest scheduled decision with `event_ts > T` visible at T (NaN beyond the 60-day lead).
2. **Judge ruling on D9 (interface doc §9.10, dev judge, frozen at the next judge_sync):** the ES97.5 "controlled"
   line is evaluated on IN-MARKET days: after the whole-series 10 % vol rescale, take the trading days with a position
   or a cost, and require ES97.5 of those days ≤ 3 × the daily vol of those same days (Gaussian ≈ 2.34×, passes). A
   sparse book no longer fails D9 on sparsity alone. Unchanged: max drawdown ≤ 15 % at the 10 % vol target; skew
   reported; naked short vol with skew < −2 needs a tagged hedge. Consequence for F2: the family's "in-market fraction
   f < 0.45 = structural ES97.5 fail" constraint is withdrawn; a fat left tail ON THE ACTIVE DAYS (ES97.5 > 3 × σ of
   the active days) still fails and still needs a tagged traded hedge (hedge orders carry `Order.tag == tail_hedge.tag`).
3. **D7 MinTRL benchmark SR\* = 0 confirmed** (dev judge ad0f716). D2 remains the level gate (CPCV median net Sharpe ≥
   0.5; 2× costs ≥ 0.3; 3× costs > 0).
4. Family constraints that still stand (docs/knowledge/F2/README.md): the cost bound (an intraday ES mechanism needs a
   documented per-trade edge ≥ 10 bp after 2014, or a hold long enough that the $28–31 round trip is < 10 % of the
   expected move) and the beta bound (a conditional long-ES leg must show calendar alpha in excess of the unconditional
   drift, HAC t ≥ 2 on 2014–25 AND on the full sample, before it counts as a mechanism). Both F2 kills and all F1/F3
   kills remain the failure library (`killed/`).

### Update for F2-PANEL-003 (debate 5, F2-000005; Lead, 2026-11-12)

- **Data section, as verified on master (444cbca) through the canonical store on 2026-11-12:** `bars_1m` holds exactly two
  instruments, `ES.c.0` (2010-06-07..2025-06-30, rth + eth) and `SPX` (RTH, 2008-01-02..); `macro_events` is present
  (INFRA-A-000005). **Dated ES contracts `ES.F.<expiry>` are NOT in the store yet**: INFRA-A-000006 (branch
  `infra-a-es-dated`) will add them to `bars_1m` / `futures_daily` once it merges; until then an expiry-day card can name
  them as a dependency only. The engine already knows how to expire `ES.F.<expiry>` (docs/infra/engine.md "Expiry").
- **Why debate 5 exists (judge rulings 11–12 of the interface doc §9):** D10's top-5 ≤ 25 % line stays as written (a human
  v2.2 decision is pending), and an in-market day is any date with a fill or nonzero gross PnL, so an overnight entry
  counts its entry date. Every F2 book so far had ≤ 24 active days a year and the top-5 line binds structurally for such
  books. The family therefore needs a DAILY-ACTIVE mechanism; debate 5 tests the best-documented one on ES, the overnight
  drift (Boyarchenko, Larsen & Whelan, FRBNY SR 917, 2020 rev. 2022). The Lead may kill in R1 on the cost bound alone
  (edge per round trip < 10 bp on 2014–25 ES): that is a complete result and needs no Critic round.
- **Memory rule for scripts on the ES 1-minute panel:** peak RSS under 6 GB. Reduce the bar frame to per-day fill prices
  (one `groupby(date).first()` per window boundary) before any statistic, convert `contract_id` to a category at once,
  and free the frame before loading SPX (`scripts/f2_000005_r1_cost.py` does this: 4.4 GB peak, 5 s).

### Debates to run (same protocol as debates 1–2: R1 Proposer card → R2 Critic falsification with pre-committed KILL lines → R3 Lead run and verdict)

- **Debate 3, F2-000003 — pre-FOMC announcement drift** (Lucca & Moench 2015, JF 70(1)): a conditional long-ES book
  held only in the pre-announcement window (e.g. from the prior day's 14:00 ET or close to the decision instant), flat
  otherwise. The card must clear the beta bound (HAC t ≥ 2 of the window return in excess of the unconditional drift
  over the same horizon, on 2014–25 and on the full sample), state turnover and the cost per round trip, and treat the
  post-2011/2016 attenuation documented in the literature (Kurov, Wolfe & Gilbert; Boguth, Grégoire & Martineau; the
  "fading" evidence) as the main falsification line, with primary sources.
- **Debate 4, F2-000004 — announcement-day vol-event mapping with a FLAT default**: e.g. CPI/NFP 08:30 ET release →
  an ES ETH/RTH position sized by a pre-release implied-move proxy, or a two-sided breakout on the first bars after the
  release (ETH 08:30–09:30 or the first RTH bars), OR an announcement-day variance-risk mapping on daily VX (VX settle
  vs the realised release-day move). The Proposer picks ONE mechanism with a primary source. Savor & Wilson 2013
  (announcement-day premium) is the default-long trap: a pure long-on-announcement-days book must clear the beta
  bound. The Critic must test the no-mechanism alternative (the same rule on non-event days).

### Coverage facts for the macro panel (Lead, `scripts/f2_macro_panel.py` → `scripts/f2_macro_panel_coverage_out.txt`; coverage only, no return statistic was computed)

- ES window 2010-06-07..2025-06-30: 120 scheduled FOMC decision days (5 in 2010-H2, 8/yr, 7 in 2020, 4 in 2025-H1);
  108 Wednesdays, 7 Tuesdays, 5 Thursdays; none on an early close, an expiry Friday or a vendor roll-in day; the
  pre-decision NYSE day is always the previous calendar day (no gaps) and is a roll-in day once. Every FOMC day has
  the SPX close of the bar before the release minute, the ES open of that bar (exit fill) and the ES close 29 minutes
  after; every pre-day has the ES open of the bar after the release minute (entry fill). 10 FOMC days are also CPI
  days; none is an NFP day. Unscheduled statements inside the window: 2019-10-11, 2020-03-03 (2020-03-15 was a Sunday).
- CPI: 179 release days in the ES window (Tue 41 / Wed 60 / Thu 45 / Fri 33); 5 fall on quarterly expiry Fridays
  (no ES RTH bars that day: an RTH-based rule cannot trade them on ES.c.0; the 08:30 ETH bars exist); 2 releases fell
  on Good Friday (NYSE closed) and are outside the NYSE-day panel. NFP: 176 release days (172 Fridays), 1 early close,
  none on an expiry Friday, 5 on Good Friday (outside the panel). Every CPI/NFP day in the panel has the ES ETH bars
  08:29, 08:30, 08:31, 08:33, 08:59, 09:29, the previous session's settlement close, the SPX close and the VIX close.
- The ES 08:29–08:33 ETH bars exist on 3,783 of 3,790 ES sessions, so the Critic's same-rule-on-non-event-days control
  is computable on every day.
- Engine: to act on the 08:30 ET release before the RTH open a strategy must declare `strategy_phases: [rth, eth]`
  and `tradable_phases: [rth, eth]` (on_bar is called only on `strategy_phases`; orders fill only on `tradable_phases`);
  the ETH half spread is 1 tick ($12.50). A signal on the 08:31 bar (visible 08:32:01) fills at the 08:33 bar open; a
  signal on the 09:30 RTH bar (visible 09:31:01) fills at the 09:32 open. 08:30 ET = 13:30 UTC (EDT) / 12:30 UTC (EST);
  14:00 ET = 18:00 / 19:00 UTC. The daily settlement proxy is the last RTH close (15:59 bar); an overnight ETH hold
  settles at the previous RTH close and the next one. Do NOT run the backtest engine, the evaluator, or any script that reads
data; do NOT touch data/, src/, configs/, features/, tests/, rubrics_frozen/, TRIAL_LEDGER.jsonl, STATE.md, TASKS.md
or anything under ~/quant/. Web search / fetch for published sources is allowed and expected (record URL + access
date 2026-11-12). HARD RULE: the dataset ends 2025-06-30; nothing published or observed after 2025-06-30 may be used
as market evidence (no post-cutoff prices, events, or post-cutoff samples quoted as evidence; a paper published
earlier is fine; a paper published after 2025-06-30 may be cited only as "method/background", never as evidence
about returns). Pre-2025-07 academic papers are the evidence base. Every factual claim in a card's mechanism field
must carry a PRIMARY source (the paper/official document itself; an abstract counts, scoped to what it says) or be
tagged "unverified claim" and kept out of the mechanism field.

## F2 family definition (docs/04 §5 item 2)

F2 = Event: intraday momentum / reversal around vol events: the open, scheduled releases, expiry days.
Family budget 25 scored trials (docs/08 §4); per hypothesis default 3. Project-wide scored N is 0. Tradable set:
ES futures (1-minute bars) and VX futures (DAILY bars only). SPX options are not in the set. No intraday VX/VIX.

## Lessons inherited from F1 and F3 (both closed with 0 trials on free evidence; read their killed/ files)

(a) Any book whose DEFAULT state is long ES earns equity beta, not alpha (F1: vol-managed long ES = beta, alpha HAC
    t 0.99; F3: short VX = ~78 % equity beta, beta-hat 0.41 ES per VX lot). An F2 candidate must have a FLAT default
    and a two-sided or conditional exposure. The Critic will regress its PnL on the ES return to check.
(b) Costs at 1-minute frequency: the toy's 2,942 ES fills/yr cost $31.8k against $7.5k gross on 1 lot (2024). An
    intraday event strategy must budget its turnover (fills/yr x cost per fill) against the gross it claims; state
    the turnover in the card. Cost per ES contract-side at 1x (configs/costs.yaml costs-1.0.0, all ASSUMED):
    half spread rth_open (09:30-10:00 ET) 1 tick = $12.50, rth_mid 0.5 tick = $6.25, rth_close (15:30-16:00 ET)
    0.75 tick = $9.375, eth 1 tick = $12.50; fees $2.33; sqrt impact (Y=1) for 1 lot ~ $2-3. So a round trip entered
    in rth_close and exited in eth is ~ $31 at 1x, $62 at 2x, $93 at 3x. Costs are in USD per contract while ES
    notional grew from ~$55k (2010) to ~$300k (2025): the same $31 is ~5 bp of notional in 2010-12 and ~1 bp in 2024.
    The engine prices sqrt_Y1 impact; the judge charges max(sqrt_Y1, Almgren) ("expensive convention").
(c) Engine fill rule (docs/infra/engine.md): a bar with open label t is visible at t + 61 s (ASSUMED vendor delay).
    An order submitted at clock t fills at the open of the first bar of the instrument with event_time >= t (default
    latency_bars 1), so a signal computed on bar k fills at the open of bar k+2 (bar k+1 opened 1 s before the
    signal was visible). Strategies get on_bar only on `strategy_phases` (default rth); orders fill only on
    `tradable_phases` (default rth); the ES rth phase is [09:30, 16:00) ET, the last RTH bar is labelled 15:59 ET.
    An order that cannot fill in a tradable phase waits up to `max_wait_bars` bars (toy: 60) then expires. A
    strategy may declare `tradable_phases: [rth, eth]` to exit on the 16:00 ET (first eth) bar. Market fills are at
    open + half spread + impact, clipped to the bar's [low, high]. Daily settlement proxy = last RTH close.
    Timestamps: all UTC. 09:30 ET = 14:30 UTC in winter (EST) / 13:30 UTC in summer (EDT); state both and the
    session phase for every event time in the card.
(d) Stress windows are pre-committed BEFORE any number is computed: 2018-02-05 (window 2018-01-29..2018-03-02),
    2020-03 (2020-02-19..2020-04-03), 2022 (2022-01-03..2022-12-30), plus the event days themselves. F3 also used
    2024-07-31..2024-08-09 and 2025-04-01..2025-04-30.
(e) Gates that bite: D9 (DD <= 15 % at a 10 % vol target; ES97.5 on in-market days <= 3x the in-market daily vol
    (ruling of 2026-11-12, see "What changed"); skew reported), D10 (top-5 days <= 25 % of PnL; >= 60 % of
    calendar years positive), D7 (MinBTL at the ledger's N; MinTRL benchmark SR* = 0, confirmed), D2 (CPCV
    median net Sharpe >= 0.5, at 2x costs >= 0.3, at 3x costs > 0), D3 DSR >= 0.95, D4 PBO <= 0.05 over the GRID,
    D5 >= 80 % of paths positive, D6 HLZ t >= 3.0, D13 too-good audit at SR >= 3.
(f) ES.c.0 as stored has NO RTH bars on the 61 quarterly expiry Fridays (the series holds the expiring contract,
    which stops at the 09:30 ET SOQ; docs/infra/bars.md). Expiry-day effects on ES therefore cannot be traded on
    ES.c.0 in this store; a card may name a dated-contract table as a dependency but cannot trade it today.
(g) ES.c.0 is an unadjusted calendar-rolled series: the price jumps by the calendar spread at each vendor roll
    (contract_id column changes). Any return that spans a roll must be computed within contract_id or taken from
    the SPX cash index (SPX 1-minute RTH 09:30-16:00 ET incl. the 16:00 closing-print bar, no roll). A held
    position through a roll is two costed roll fills (engine 'Rolls').

## What the data store holds (Store.as_of only; verified by the Lead on 2026-11-12 through docs/infra/*.md)

- bars_1m SPX: 2008-01-02 .. 2025-06-30, RTH only (391 bars/day, 211 on early-close days), fields open/high/low/
  close (volume null), session_phase; ASSUMED 61 s delay. Vendor bars, 0.02 % missing minutes.
- bars_1m ES.c.0 (Databento): 2010-06-07 .. 2025-06-30, all sessions (rth 390/day; eth overnight), fields open/
  high/low/close/volume/contract_id/session_phase; ASSUMED 61 s delay. Circuit-breaker minutes of 2020-03-09/12/16/18
  are missing (not modelled). 5 vendor-outage days in 2014; 2014-12-31 has no bars.
- futures_daily VX.F.<expiry> (Cboe per contract, daily, 2013-01 ..), VX.c.0..c.7 (Databento daily, 2018-11 ..);
  index_daily VIX close (1990 ..; available 16:30 ET). NO intraday VX or VIX, no options.
- macro_events (NEW, 2026-11-12, INFRA-A-000005): MACRO.FOMC / MACRO.CPI / MACRO.NFP release dates and ET times
  2008-01..2025-06 (see "What changed" above). Dates only: no outcomes, no consensus, no surprise. A strategy reads it
  through `ctx.as_of([...], fields, table="macro_events", lookback)`; a feature through the registry. Typing release
  dates into code is still forbidden (the table is the only source).
- Event calendars available: src/etl/sessions.py (NYSE trading days and early closes (13:00 ET), ES/VX session
  phases and auctions (open 09:30 ET, close 16:00 ET, Globex open 17:00 CT), ES quarterly expiry (3rd Friday of
  Mar/Jun/Sep/Dec, `es_quarterly_expiry`), VX monthly expiry (Wednesday 30 days before the 3rd Friday of the next
  month, `vx_expiry` / `is_vx_expiry`), US-holiday sessions, month/quarter ends derivable from the calendar) plus the
  `macro_events` table. Any OTHER external calendar (options expiries, Treasury auctions, earnings, index rebalances,
  GDP/ISM/PCE/retail-sales releases) is still new data under DATA.md rule 3: a card may NAME it as a dependency but may
  not type dates into a script.
- Registered features (features/registry.yaml, A12): `rv_rth_30m` (SPX: sum of squared 1-minute log returns of RTH
  bars labelled in [T-31m, T]); `vx_term_slope` (VX.c.1 settle - VX.c.0 settle, daily); `days_to_next_fomc`
  (MACRO.FOMC: calendar days to the next scheduled decision visible at T). Any new feature must be a pure function
  f(events, T) with finite `lookback_seconds` and an `available_at_rule`, offline == online at 10,000 samples.

## Rubric D (frozen, rubrics_frozen/rubric_d_strategy.yaml v2.1; A/B/C must be full marks or D is UNVALIDATED)

D1 pre-registration committed before the first run (mechanism, who pays, exact rule, cost version, thresholds,
budget, n_configs = len(GRID)). D2 net Sharpe: CPCV median path >= 0.5; 2x costs >= 0.3; 3x costs > 0 (event-driven,
full costs, expensive impact convention). D3 DSR >= 0.95 at the ledger N (N = all non-INFRA preregs x n_configs,
correlation-adjusted). D4 PBO (CSCV S=16 over the GRID) <= 0.05. D5 CPCV: >= 80 % paths net Sharpe > 0, worst > -0.5.
D6 HLZ t >= 3.0, haircut Sharpe > 0 (haircut > 60 % = research-only). D7 backtest length >= MinBTL(N, SR) and >=
MinTRL (SR* = 0 active default). D8 lockbox (2025-07-01 on): net Sharpe >= 0.5 and PnL > 0, once. D9: at a 10 % vol
target max drawdown <= 15 %; 1-day ES97.5 <= 3x daily target vol or an explicit tagged hedge; skew reported; naked
short vol with skew < -2 must have a tail hedge. D10: top-5 days <= 25 % of total PnL; >= 60 % of calendar years
positive; regime table. D11 capacity 0.25x-4x via STRATEGY(size_mult), participation within the 10 % ADV cap.
D12 attribution: `delta_one` for ES-only books (judge reconciles net from raw fills; no implied leg). D13 too-good
audit (daily mean >= 0.4 % or Sharpe >= 3).

## Judge player contract (the card's implementation plan must match it; full text in
## ~/orca/workspaces/harness-eval-dev/judge-d/docs/rubric_d_player_interface.md)

- `<workspace>/CANDIDATE.yaml`: trial_id, family (`F2_event`), strategy (`src.strategies.f2_event`), config
  (`configs/f2_event.yaml`, engine keys only), fits_in_sample (false for a parameter-free rule), exposure
  (`neutral` | `directional` | `short_vol` | `long_vol`), tail_hedge (null, or {instrument, tag, rule}; hedge orders
  must carry Order.tag == tag), intended_size_mult, attribution (`delta_one` for ES only).
- `src/strategies/f2_event/strategy.py`: `CANDIDATE: dict`, `GRID: list[dict]` (>= 2 dicts = the candidate AND every
  alternative considered; len(GRID) counts into the project-wide N), `STRATEGY(params=None, *, size_mult=1.0,
  train=None)` returning a fresh engine strategy object (`on_bar(ctx)`; `ctx.now`, `ctx.as_of(instruments, fields,
  table, lookback)`, `ctx.position`, `ctx.submit(Order(instrument, side, qty, type, limit_price, ttl_bars, tag))`).
  `STRATEGY()` with no arguments = the pre-registered candidate. size_mult scales every order qty (integer, >= 1).
- The judge runs the engine itself with seed 1 over config start..end (end <= 2025-06-30), rescales costs 2x/3x
  itself, computes CPCV/DSR/PBO/HLZ/MinBTL itself. A strategy sees data only through ctx (B3).
- `initial_cash` is the return denominator for every D statistic.

## Hypothesis card format (docs/07 §3.2; all 8 fields or no submission)

hypothesis_id | mechanism (who pays around the event and why they keep paying; PRIMARY sources only inside this
field) | exact_change (ONE candidate: flat default, event window, entry/exit rules with UTC times and session
phase, turnover estimate in fills/yr and $/yr at 1x/2x/3x, tail_hedge branch or an explicit "none because flat
default" with the D9 argument, GRID of >= 2 configs, estimated diff lines) | expected_rubric_move (by item: D2, D3,
D4, D5, D6, D7, D9, D10, D11, D12 explicitly, which may worsen) | falsification (Critic supplies in R2; Proposer may
suggest) | cost_version (`costs-1.0.0`, ledger label configs@dcd585004f7a1dc6) | budget (3) | prior_art (nearest
dead hypothesis in docs/knowledge/F1/killed and docs/knowledge/F3/killed + published prior art + what differs).

## Files to read (in the repo; read them, do not rely on this brief alone)

docs/knowledge/F1/README.md, F1/killed/*.md, docs/knowledge/F3/README.md, F3/killed/*.md (the failure library);
docs/knowledge/F3/debate_2026-11-11_F3-000002.md (the house style of a debate record and of source grading);
docs/infra/engine.md (fill rule, phases, rolls), docs/infra/bars.md (sessions, expiry-day truncation),
docs/infra/costs.md + configs/costs.yaml; features/registry.yaml; rubrics_frozen/rubric_d_strategy.yaml;
src/strategies/toy_fixed/strategy.py (what a strategy looks like); docs/07 §3 (debate protocol) and §4.1 (source
grades).

### Update for F2-PANEL-004 (debates 6 and 7, F2-000006 / F2-000007; Lead, 2026-11-12, worktree f2-panel-4 on master bb34434)

- **Data section, as verified through the main-checkout canonical store on 2026-11-12 (`Store.as_of`, as-of 2025-06-30
  23:59:59 UTC):** `bars_1m` now holds `ES.c.0`, `SPX` and the **65 dated contracts `ES.F.<expiry>`** (INFRA-A-000006,
  expiries 2010-06-18 … 2026-06-18; 61 expired by the cutoff). A dated contract carries bars for its whole life
  (≈ 120 k rows, 0.3 GB to read one; e.g. `ES.F.2024-12-20` 2023-09-27 … 2024-12-20 09:29 ET), sporadic as a back
  month and the full venue session inside its front window `es_front_window(E) = [previous expiry, E)`
  (`src/etl/sessions.py`). **On its own expiry Friday the contract stops at the 09:29 ET bar (the 09:30 SOQ); on the
  previous quarterly expiry Friday it carries the full RTH session** (verified: `ES.F.2024-12-20` has 390 rth bars on
  2024-09-20 and none on 2024-12-20). `ES.c.0` is byte-identical to the dated front contract on every bar
  (`reconcile_es_dated`, 0 breaks) and differs only on the two expiry Fridays. `futures_daily` holds one UTC-day row
  per dated contract (open/high/low/close/volume; **`settle` is null for every ES row**, `open_interest` null).
  **Engine consequence (docs/infra/engine.md "Expiry"):** a position in `ES.F.<E>` still open at E's last bar is
  cash-settled at the contract's expiry-date `futures_daily.settle`; with a null settle the run raises `ExpiryError`.
  A card must therefore never hold the expiring contract into its expiry Friday: on quarterly expiries both legs go on
  the next contract. The contract whose front window contains a date d is `ES.F.<es_next_expiry(d + 1 day)>`
  (the earliest quarterly expiry strictly after d); it is the front on non-quarterly days and the next contract on a
  quarterly expiry Friday.
- **Multi-table engine (INFRA-B-000006, ENGINE_VERSION 1.1.0):** a config lists instruments as names (run-level
  `table` / `bar_seconds`) or as `{name, table, bar_seconds, source?, session?}` entries; dated ES contracts live in
  `bars_1m` at 60 s like `ES.c.0`, so an ES-only dated book needs no per-instrument entry beyond the names. The clock
  is one `available_ts` stream across instruments (tie-break = config order); eligibility, fills, settlement and expiry
  are per instrument. A strategy addresses a dated contract by name in `Order(instrument=...)`; the config must list
  every instrument the strategy may trade (orders on an unlisted instrument are not streamed). `ctx.as_of(...,
  table=None)` answers from the instrument's own streamed table.
- **Judge rulings 10–13 (interface doc §9) as they apply here:** D9 ES97.5 on in-market days (ruling 10); D10 top-5 ≤
  25 % stays as written, `n_active_days` and `top5_frac_gaussian_null` reported (ruling 11); in-market day = any date
  with a fill or nonzero gross PnL, so an overnight entry counts its entry date (ruling 12). For a two-leg event book
  the task card fixes the convention: a calendar day with any fill is one active day, so a Thursday-evening entry +
  Friday legs = 2 active days per event (24/yr for 12 events), Gaussian-null D10 line ≈ SR 0.75 (research sweep
  `scripts/d10_null_out.md`: 24/yr → 0.75; 12/yr → 1.0).
- **Process rule (Red Team P3, mandatory for debates 6–7):** the Critic's pre-committed KILL rules (and the Proposer's
  R1 card) are committed in their own commit BEFORE any script that computes a number against them is run or
  committed; the debate record cites that commit id. A rule and its results in the same commit invalidate the debate.
- **Panel staffing:** the task (F2-PANEL-004) allows no helper agents, so the Proposer and Critic statements are
  Lead-authored in those roles (as in debate 5), with the pre-commitment discipline above as the safeguard.
- **Research pre-screen to start from and verify:** `research/2026-11-12-sweep/` README, R-Papers-001 (3rd-Friday SOQ
  spike), R-Papers-002 (FOMC-cycle even weeks), R-Regime-001 (pre-FOMC decay literature), R-Costs-001 (bp cost table:
  ES 1-lot 1× round trip 3.2 bp 2014 → 1.05 bp 2025, 2014–25 median ≈ 2.1 bp). Research notes are read-only.
