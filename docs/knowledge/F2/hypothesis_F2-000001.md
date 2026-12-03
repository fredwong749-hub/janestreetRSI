# Hypothesis card F2-000001 (final, after debate 2026-11-12)

**Status: KILLED in debate (R3, 0 trials spent; `killed/F2-000001.md`).** Debate record: `debate_2026-11-12_F2-000001.md`.
Falsification: `scripts/f2_000001_falsify.py` → `scripts/f2_000001_falsify_out.md`. No trial_request was sent. The
Critic's R2 (c) edits are applied below; the implementation plan is kept so the judge-contract mapping is on record for
any F2 successor.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F2-000001 — ES last-half-hour timing on the sign of the SPX rest-of-day return, traded only on
high-opening-volatility days.

**mechanism (PRIMARY only, as audited in R2):** The last 30 minutes before the cash close are positively predicted by
the return from the previous close to 15:30 ET: pooled equity-index futures 1974–2020, β_ROD 4.18 (t 7.29), R² 2.45 %,
OOS R² 2.88 % (Baltussen, Da, Lammers & Martens 2021, JFE 142(1) 377–403, full text [S2]). On SPY 1993–2013 the
first-half-hour predictor has R² 1.6 %; sign-timing earns 6.67 %/yr at 6.19 % vol (SR 1.08 gross), rising with
first-half-hour volatility (0.54 % / 4.75 % / 14.73 % per year by tercile) (Gao, Han, Li & Zhou 2018, JFE 129(2)
394–414, full draft [S1]). Who pays: option market makers with negative net gamma exposure (β_ROD 6.63, t 4.78 when
NGE < 0 vs 0.82 when NGE ≥ 0, S&P 500 futures 1996–2020 [S2]) and leveraged/inverse ETFs that rebalance mechanically
with the day's move, mostly in the last hour (≈ $1.04 bn per 1 % index move at end-2011 AUM, ≈ 6.9 bp end-of-day price
effect per 1 % move; Tuzun 2013, FEDS 2013-48 [S4]); end-of-day volatility rises with potential LETF rebalancing
(Shum, Hejazi, Haryanto & Rodier 2016, Rev. Finance 20(6), abstract [S5]). Infrequent rebalancing generates intraday
return autocorrelation patterns (Bogousslavsky 2016, JF 71(6), abstract [S3]). Struck or tagged unverified (R2 (c)):
"before the 16:00 ET option settlement", "delta-hedging obligations [S4]", "no decay through 2020" (the 2000–2020 split
of [S2] is in-sample), and the vol-tercile interaction carried from SPY's first-half-hour predictor to r_ROD on ES (an
inference, tested directly in R3 and found absent after 2019).

**exact_change (ONE candidate, as proposed):** `src/strategies/f2_event/` + `configs/f2_event.yaml` +
`src/features/f2_event.py` + registry entries + tests + `CANDIDATE.yaml`. Default flat; in the market ≤ 28 min on ≈ ⅓
of sessions. Signal from SPX cash bars: r_ROD = ln(SPX close of the 15:29 ET bar / previous session's last RTH close);
gate = `rv_rth_30m` at the 09:59 bar in the top tercile of the trailing 63 sessions (today excluded). On the SPX 15:29
bar event (visible 15:30:01 ET = 20:30:01 UTC EST / 19:30:01 UTC EDT, phase rth): if gated, market 1 ES.c.0 BUY if
r_ROD > 0, SELL if < 0; fill at the 15:31 ET bar open (20:31 / 19:31 UTC, bucket rth_close). Exit signal on the 15:57
bar (visible 15:58:01 ET), fill at the 15:59 bar open (20:59 / 19:59 UTC). No trade on early-close days, ES expiry
Fridays, missing bars, NaN features. Turnover ≈ 82 round trips/yr = 164 fills at ≈ $14.2/side: $2.3k / $4.7k / $7.0k
per year at 1× / 2× / 3×. tail_hedge: none (flat default, two-sided, no overnight gap; the Critic's D9 arithmetic
showed the ES97.5 line would still fail at a 10 % vol rescale of a 2/3-zero series). GRID n_configs 3: G0 (candidate),
G1 ungated, G2 gated + first-half-hour sign agreement. Diff ≈ 400 lines.

**expected_rubric_move (R1 expectation vs the free test):** R1 expected D2 marginal at 1×, 2× a coin flip, 3× failing,
D6 binding (t ≥ 3 needs net SR ≥ 0.77), D9/D10 at risk from the early-era cost bleed. The free test: gross SR 0.16
before any cost, net −0.29 / −0.75 / −1.19 at 1× / 2× / 3×; D9 DD 65 %, ES97.5 2.31 %; D10 5/16 positive years, total
PnL negative; indicative DSR 0.05. Nothing moves to PASS.

**falsification (Critic R2 (b), run by the Lead in R3; thresholds pre-committed):** KILL(G0) = SR1 < 0.5 OR SR2 < 0.3
OR SR3 ≤ 0 OR t_HAC(β_LH,ROD | gated) < 3 OR R² < 1 % OR DD10 > 15 % OR ES975_10 > 1.89 % OR top5 > 25 % OR pos_years
< 10/16 OR gross SR late < 0.5 × early OR α̂ on the ES day return ≤ 0.75 × mean net. Result: every clause true for G0
and for N1–N5 and G2; REVISE clause (a neighbour passing with judge-formula DSR ≥ 0.95) not met. KILL.

**cost_version:** costs-1.0.0; `configs/costs.yaml` sha256 c7ccbadc3ce60b25…; ledger label configs@dcd585004f7a1dc6
(unchanged by this card).

**budget:** 3 proposed; 0 spent; none requested.

**prior_art:** failure library: F1-000001 (vol-managed long ES = beta; here flat default, two-sided, 28-minute hold),
F1-000002 (closure; hands F2 a "delta-one rebalancing grid", not this), F3-000001/000002 (short VX = 78 % beta, D9
from spikes; different instrument, no overnight state). Published: [S1] Gao et al. 2018, [S2] Baltussen et al. 2021,
[S3] Bogousslavsky 2016, [S4] Tuzun 2013, [S5] Shum et al. 2016, [S6] McLean & Pontiff 2016 (58 % post-publication
decay; search-snippet verified), [S7] Zarattini, Aziz & Barbon 2024 (SECONDARY, unrefereed). Full list with URLs and
access dates in the debate record R1.

## Verdict

Panel vote (R3): Proposer KILL, Critic KILL, Lead KILL (unanimous). Cause: forecast-fails + cost-dominated. See
`killed/F2-000001.md` for the bound on successors.

## Implementation plan (NOT dispatched; kept as the judge-contract mapping for F2 successors)

1. `CANDIDATE.yaml`: `trial_id: F2-00000N`, `family: F2_event`, `strategy: src.strategies.f2_event`, `config:
   configs/f2_event.yaml`, `fits_in_sample: false`, `exposure: directional`, `tail_hedge: null`, `intended_size_mult: 1`
   (default lot = 1; 0.25×/0.5× round to 1 and are reported as identical series), `attribution: delta_one`.
2. `configs/f2_event.yaml` (engine keys only): `instruments: [ES.c.0, SPX]`, `start: 2010-09-17`, `end: 2025-06-30`,
   `table: bars_1m`, `costs: {path: configs/costs.yaml, version: costs-1.0.0}`, `fill: {model: next_open, impact:
   sqrt_Y1, on_cap: reject, latency_bars: 1, max_wait_bars: 5}`, `risk: {max_abs_position: 1, max_order_qty: 1}`,
   `initial_cash: 1000000`, `strategy_phases: [rth]`, `tradable_phases: [rth, eth]` (so a late exit fills on the 16:00
   eth bar instead of expiring and carrying overnight: Critic R2 item 10), `history_days: 110`, `adv: {days: 20,
   fallback: 1000000}`.
3. `src/strategies/f2_event/strategy.py`: `CANDIDATE = {"gate": "top_tercile_63", "entry": "15:31", "exit": "15:59"}`,
   `GRID = [CANDIDATE, {"gate": None, ...}, {"gate": "top_tercile_63", "agree_fh": True, ...}]`,
   `STRATEGY(params=None, *, size_mult=1.0, train=None)` → `F2Event(params, lots=max(1, round(size_mult)))`; `on_bar`
   keyed on `ctx.now` minute-of-day in ET (signal at 15:30:01 and 15:58:01 bars; hard exit submit on the 15:56 bar if a
   position is open and no exit is in flight); all reads via `ctx.as_of("SPX", ["close", "session_phase"],
   table="bars_1m", lookback=...)`; no Store import.
4. Features (`src/features/f2_event.py`, registry entries, owner f2-lead, version 1, `available_at_rule` identical to
   `rv_rth_30m`): `spx_ret_rod` (lookback 432,000 s: Friday close → Monday 15:29 incl. a 3-day weekend), `spx_ret_first30`
   (432,000 s), `rv30_rank63` (100 days = 8,640,000 s per Critic item 11; 63 completed sessions, NaN below 63).
5. Tests: registry schema, hand-computed goldens on synthetic bars (early close, missing 15:29 bar, missing previous
   close), offline/online parity at 10,000 samples per feature, determinism; strategy golden on a synthetic week
   (entry/exit bar labels, no trade on early close, hard exit path). Estimated diff ≈ 420 lines.
6. Expected evaluator movement if it were ever run: A12 +3 features; D items as the free test says: none to PASS.
