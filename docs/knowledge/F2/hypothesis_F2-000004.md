# Hypothesis card F2-000004 (final, after debate 4, 2026-11-12)

**Status: KILLED in debate (R3, 0 trials spent; `killed/F2-000004.md`).** Debate record: `debate_2026-11-12_F2-000004.md`.
Falsification: `scripts/f2_000004_falsify.py` → `scripts/f2_000004_falsify_out.md` (panel: `scripts/f2_macro_panel.py`).
No trial_request was sent. The Critic's R2 (c) edits are applied below.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F2-000004 — announcement-eve "heightened-uncertainty" premium on ES: long ES.c.0 from the Globex open of
the eve of each scheduled NFP release to four bars before the 08:30 ET print, flat otherwise; dates from `macro_events`
(visible 60 days ahead); no parameter.

**mechanism (PRIMARY only, as audited in R2):** On E-mini S&P 500 futures (Sep 1994–May 2018) the return from the 16:00
close to 5 minutes before the release is 10.10 bp for NFP (t 3.63, sd 43.4 bp, N 243), 9.14 for ISM, 7.46 for GDP, vs
0.69 bp (t 0.78) for the close-to-open of non-announcement days; CPI −2.14 bp (t −0.69); the non-FOMC pre-release return
is 6.98 bp (t 2.27) in 2012–18 while the pre-FOMC one falls to 3.96 bp (t 0.74); the model's second risk, uncertainty
about the impact of the news, accumulates before the release (top-quintile VIX build-up events: pre-release return
16.95 bp vs 7.09) (Hu, Pan, Wang & Zhu, JFE 2022 / July-2021 draft, full text [S1]). No pre-announcement drift on the
surprise in second-by-second ES 2008–14 for NFP ([S4]). Premium hypothesis, counterparty unidentified (R2 (c)); the
pre-NFP window rests on ONE primary source. Prior art, not this window's size: announcement-day close-to-close premium
11.4 vs 1.1 bp, 1958–2009 (Savor & Wilson 2013 JFQA, abstract [S2]); the unemployment-day premium is insignificant with
day-of-month effects (Ernst, Gilbert & Hrdlicka 2021 [S5]); no drift on the day before NFP/CPI 1994–2011 (Lucca & Moench
2015 Table 7 [S3]); a non-negative premium ON the announcement under non-time-separable preferences (Ai & Bansal 2018,
abstract [S9]).

**exact_change (ONE candidate, as corrected in R2):** `src/strategies/f2_event/strategy.py`, `configs/f2_event.yaml`
(ES.c.0 bars_1m + MACRO.NFP macro_events + VIX index_daily for G1; `strategy_phases [rth, eth]`, `tradable_phases [rth,
eth]`, `history_days 61`, `max_wait_bars 3`, `initial_cash 1000000`, 2010-06-07..2025-06-30), tests, `CANDIDATE.yaml`
(family F2_event, exposure directional, fits_in_sample false, attribution delta_one, tail_hedge null, intended_size_mult
1). Target p\* = +4 lots iff 300 s < (event_ts of the next scheduled NFP − ctx.now) ≤ 52,200 s and the release date is a
NYSE trading day, else 0; every on_bar submits p\* − own target (idempotent; the schedule is read once per session and
cached; on_bar returns immediately outside [17:55, 18:10] and [08:15, 08:35] ET). With the 61 s delay: BUY signalled on
the 18:00 ET bar of the eve (22:00 UTC EDT / 23:00 EST), filled at the 18:02 open (eth, 1-tick half spread); SELL signalled
on the 08:24 bar, filled at the 08:26 open (12:26 / 13:26 UTC; eth); a fill at or after 08:30 is B11-flagged. The night's
PnL lands in the release day's settlement; the eve carries the entry fill (both D9 active-day bases reported). No NFP
night spans a vendor roll; 172 of 176 are Thursday → Friday, 1 Tuesday, 3 Thursdays (no Sunday entry). Turnover 24
sides/yr/lot at $17.33: ≈ $35 / $69 / $104 per night, $416 / $832 / $1,248 per lot-year at 1×/2×/3×. tail_hedge:
none on the release-only basis (the in-market line is the test; no in-set instrument hedges an overnight ES gap). GRID
n_configs 2 (+1 conditional): G0 (candidate), G0′ = entry at the eve's 16:00 settlement (the published window,
rth_close $19.04 side), G1 = G0 gated on VIX(T−1) − VIX(T−7) > 0 only once `vix_chg_6d` is registered under A12. CPI
nights are the in-table placebo (table only, not a GRID member). Diff ≈ 260 lines.

**expected_rubric_move (R1 expectation vs the free test):** R1: costs 2.3 bp/night after 2014; gross SR 0.81, net 0.62 /
0.44 / 0.26 at the published size; D6 fails (HLZ t 2.4); D9 DD and D10 top-5 probable fails for any 12-night book under
the whole-series rescale. Free test: NFP nights 0.1 bp vs 3.6 bp on other nights; gross SR −0.08, net −0.21 / −0.34 /
−0.46; DD 47 %; ES97.5(active) 4.2 σ (release-only) / 4.3 (eve-inclusive); top-5 undefined (total < 0); 8/16 years; DSR
0.20. Nothing moves to PASS.

**falsification (Critic R2 (b), run by the Lead in R3; thresholds pre-committed):** KILL(G0) = SR_net1 < 0.773 OR
SR_net2 < 0.3 OR SR_net3 ≤ 0 OR t(δ_NFP ∣ B, 2014–25) < 2 OR t(δ_NFP ∣ B, full) < 2 OR t(δ_NFP ∣ A, 2014–25) < 2 OR
mean(C_k, 2014–25) ≥ 0.5 × mean(NFP) OR DD10 > 15 % OR ES975/σ > 3 (eve-inclusive) OR top5 > 25 % OR pos_years < 10 OR
SR_gross OOS < 0.5 × IS OR DSR < 0.95 at N = 2. Result: 13 of 13 true for G0 and for G0′; REVISE clauses not met. KILL.

**cost_version:** costs-1.0.0; ledger label configs@dcd585004f7a1dc6 (unchanged by this card).

**budget:** 3 proposed; 0 spent; none requested.

**prior_art:** failure library: F2-000001 (sub-hour ES hold, cost-dominated: here a 14-hour hold with a documented 10 bp
edge — which turned out absent), F2-000002 (calendar-only ES long = the equity premium with a filter: here the eve
dummy is negative against the overnight drift, so not even beta), F1-000001, F3-000001/2 (no VX leg). F2-000003 (killed
the same day): the FOMC branch of the same model. Published: [S1] Hu–Pan–Wang–Zhu (full text), [S2] Savor & Wilson
2013, [S3] Lucca & Moench 2015, [S4] Kurov, Sancetta, Strasser & Wolfe 2019, [S5] Ernst–Gilbert–Hrdlicka 2021, [S9]
Ai & Bansal 2018, Andersen–Bollerslev–Diebold–Vega 2003/2007; full list with URLs and access dates in the debate record.

## Verdict

Panel vote (R3): KILL, unanimous 3–0 (the Proposer pre-committed to KILL if any beta-bound line failed; all three did).
Cause: no-mechanism + D9-tail. See `killed/F2-000004.md` for the bound on successors (a surprise/consensus series or
options-implied moves are the only data that would make an announcement-day ES card new).

## Implementation plan (NOT dispatched; what a SUBMIT would have handed to the Implementer)

1. `CANDIDATE.yaml`: `trial_id: F2-000004`, `family: F2_event`, `strategy: src.strategies.f2_event`, `config:
   configs/f2_event.yaml`, `fits_in_sample: false`, `exposure: directional`, `tail_hedge: null`, `intended_size_mult: 1`,
   `attribution: delta_one`.
2. `configs/f2_event.yaml`: `instruments: [ES.c.0, MACRO.NFP]`, `start: 2010-06-07`, `end: 2025-06-30`, `table: bars_1m`,
   `costs: {path: configs/costs.yaml, version: costs-1.0.0}`, `fill: {model: next_open, impact: sqrt_Y1, on_cap: reject,
   latency_bars: 1, max_wait_bars: 3}`, `risk: {max_abs_position: 4, max_order_qty: 4}`, `initial_cash: 1000000`,
   `strategy_phases: [rth, eth]`, `tradable_phases: [rth, eth]`, `history_days: 61`, `adv: {days: 20, fallback: 1000000}`.
3. `src/strategies/f2_event/strategy.py`: `CANDIDATE = {"entry": "globex_open", "gate": None}`, `GRID = [CANDIDATE,
   {"entry": "prev_settle"}]` (+ `{"gate": "vix_chg_6d>0"}` once registered); `STRATEGY(params=None, *, size_mult=1.0,
   train=None)` → `F2PreNfp(params, lots=max(1, round(4 * size_mult)))`; the cached-schedule target rule above; never reads
   `contract_id`.
4. Tests: golden on a synthetic release (18:02 entry, 08:26 exit, a missing 08:24 bar → late fill flagged, a Good-Friday
   release skipped, the 60-day visibility boundary), determinism, session-start reconciliation. Estimated diff ≈ 260 lines.
5. Expected evaluator movement if it were ever run: none to PASS (free test).
