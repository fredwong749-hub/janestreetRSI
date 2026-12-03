# Hypothesis card F2-000003 (final, after debate 3, 2026-11-12)

**Status: KILLED in debate (R3, 0 trials spent; `killed/F2-000003.md`).** Debate record: `debate_2026-11-12_F2-000003.md`.
Falsification: `scripts/f2_000003_falsify.py` → `scripts/f2_000003_falsify_out.md` (panel: `scripts/f2_macro_panel.py`).
No trial_request was sent. The Critic's R2 (c) edits are applied below.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F2-000003 — pre-FOMC announcement drift: long ES.c.0 only inside the 24-hour window ending one minute
before each scheduled FOMC decision, flat on every other minute; schedule from the `macro_events` table (visible 60 days
ahead); no parameter.

**mechanism (PRIMARY only, as audited in R2):** The S&P 500 rose on average 49 bp in the 24 hours before scheduled FOMC
announcements (2 pm-to-2 pm, Sep 1994–Mar 2011, 131 meetings, t > 4.5) against < 0.5 bp in all other 24-hour windows;
the E-mini shows the same return; realised vol and volume are lower in the window; skew +3.2, 98/131 windows positive
(Lucca & Moench, FRB NY SR 512 / JF 2015, full text [S1]). Premium hypothesis, counterparty unidentified (R2 (c)):
Hu, Pan, Wang & Zhu (NBER WP 25817 rev. 2020 / JFE 2022, full text [S5]) model a premium for uncertainty about the
announcement's impact, resolved before the release; ex-ante conditioning: ΔVIX[−3,−1] +9.15 bp/sd (t 2.20) [S5], VIX
two days before +31 bp/sd 1994–2011 ([S1] Table 9); theory: a non-negative scheduled-announcement premium under
non-time-separable preferences (Ai & Bansal 2018 Econometrica, abstract [S7]). The comparable post-2011 figures:
[S5]'s 4 pm→release mean 27.1 bp (t 5.95, 1994–2018, ES) vs [S1]'s 33.5 bp close→2 pm; Ying 2020 (JMP, full text [S8]):
Apr 2011–Nov 2019 25.4 bp (t 3.31) on 34 press-conference meetings vs 1.4 bp (t 0.16) on 35 non-PC meetings. Counter-
evidence: the drift "essentially disappeared after 2015" (Kurov, Wolfe & Gilbert 2021 FRL, abstract only [S2]); PC
meetings carry the premium (Boguth, Grégoire & Martineau 2019 JFQA, abstract only [S3]). Demoted to diagnostics: the
in-window VIX fall; the 2013–18 quarterly-month PC proxy (unverified).

**exact_change (ONE candidate, as corrected in R2):** `src/strategies/f2_event/strategy.py`, `configs/f2_event.yaml`
(ES.c.0 bars_1m + MACRO.FOMC macro_events; `strategy_phases [rth]`, `tradable_phases [rth]`, `history_days 61`,
`max_wait_bars 5`, `initial_cash 1000000`, 2010-06-07..2025-06-30), tests, `CANDIDATE.yaml` (family F2_event, exposure
directional, fits_in_sample false, attribution delta_one, tail_hedge null, intended_size_mult 1; "features:
days_to_next_fomc (registered); calendars: none; time_et never read"). Target p\* = +4 lots iff 120 s < (event_ts of the
next scheduled decision − ctx.now) ≤ 86,400 s, else 0; every on_bar submits p\* − own target, reconciled against
ctx.position at each session start (idempotent). With the 61 s delay: BUY signalled on bar m−1 of the previous NYSE
session, filled at the open of bar m+1 (14:01 ET = 18:01 UTC EDT / 19:01 EST; 14:16 / 12:31 ET in the 14:15 / 12:30
eras), SELL signalled on bar m−3 of the decision day, filled at the open of bar m−1 (13:59 ET = 17:59 / 18:59 UTC), all
rth / rth_mid; a missing m−3 bar fills at the release bar's open and is counted as n_late (0 on the panel). Overnight
hold settles at the pre-day's 15:59 close; no window spans a vendor roll; 2020-03 flat by construction (no scheduled
row). Turnover 16 sides/yr/lot at ≈ $11.08: ≈ $22 / $44 / $67 per round trip, $177 / $355 / $533 per lot-year at
1×/2×/3×. tail_hedge: none — the in-market D9 line is the test (ES97.5(active) ≤ 3 σ(active)); no in-set instrument
hedges a 22-hour ES leg. GRID n_configs 3: G0 (candidate), G1 = entry at the pre-day's 15:59 open (rth_close, $14.21
side), G2 = G0 only when VIX(t−2) ≥ its trailing-252-session median (two declared constants). Diff ≈ 260 lines.

**expected_rubric_move (R1 expectation vs the free test):** R1: costs 2–8 % of gross; D2 passes at the published size,
fails at the 2011–19 ≈ 13 bp level; D6 needs ≥ 27–33 bp/window; D9 DD at risk at k ≈ 3.6; D10 fails below ≈ 25 bp.
Free test: window mean 13.1 bp (2010–25), 22.3 bp (2016–25); gross SR 0.67, net 0.62 / 0.56 / 0.51; DD 16.7 %;
ES97.5(active) 2.10 σ (passes the in-market line); top-5 59 %; 11/16 years; DSR 0.997 (prior-0.5: 0.52). G2: net 0.76
/ 0.73 / 0.70, DD 9.6 %, top-5 54 %. Nothing moves to PASS; the D9 in-market line is the one gate that does.

**falsification (Critic R2 (b), run by the Lead in R3; thresholds pre-committed):** KILL(G0) = t_δ(ES 2014–25) < 2 OR
t_δ(ES 2010–25) < 2 OR t_δ(SPX 2008–25) < 2 OR SR_net1 < 0.773 OR SR_net2 < 0.3 OR SR_net3 ≤ 0 OR DD10 > 15 % OR
ES975_act > 3 σ_act OR top5 > 25 % OR pos_years < 10 OR mean(2016–25) < 0.5·max(mean(2010–15), 0) OR DSR < 0.95.
Result: G0 4 of 12 true (t_δ ES 2010–25 1.15; SR_net1 0.62; DD 16.7 %; top-5 59 %); G1 4 of 12; G2 2 of 12 (SR_net1
0.76; top-5 54 %). REVISE clause (a variant clears every line) not met. KILL.

**cost_version:** costs-1.0.0; ledger label configs@dcd585004f7a1dc6 (unchanged by this card).

**budget:** 3 proposed; 0 spent; none requested.

**prior_art:** failure library: F2-000002 (calendar-only conditional long = the equity premium with a calendar filter:
here the window is an information event, 6 % of days, β 0.013 lots, α t 2.2 — not beta, but not enough alpha on the
full sample), F1-000001 (vol-managed long ES = beta), F2-000001 (intraday ES cost-dominated: here $177/yr vs $2.2k gross).
Published: [S1] Lucca & Moench 2015 (full text), [S5] Hu–Pan–Wang–Zhu 2022 (full text), [S8] Ying 2020 (full text),
[S6] Ernst–Gilbert–Hrdlicka 2021 (full text, unrefereed), [S2] Kurov–Wolfe–Gilbert 2021, [S3] Boguth–Grégoire–Martineau
2019, [S4] Cieslak–Morse–Vissing-Jorgensen 2019, [S7] Ai–Bansal 2018 (abstracts); the Critic added the FRB NY Liberty
Street 2018 post and BGM's 2019 working paper. Full list with URLs and access dates in the debate record R1 / R2.

## Verdict

Panel vote (R3): KILL by the pre-committed rule (Lead KILL; Critic KILL; the Proposer's own pre-committed lines pass but
its card accepted the Critic's boolean). Cause: forecast-fails (full-sample beta line) + D2/D6-below-gate +
D10-concentration + D9-drawdown. See `killed/F2-000003.md` for the successor condition (uncertainty-state candidate +
a judge reading of D10 for sparse books).

## Implementation plan (NOT dispatched; what a SUBMIT would have handed to the Implementer)

1. `CANDIDATE.yaml`: `trial_id: F2-000003`, `family: F2_event`, `strategy: src.strategies.f2_event`, `config:
   configs/f2_event.yaml`, `fits_in_sample: false`, `exposure: directional`, `tail_hedge: null`, `intended_size_mult: 1`,
   `attribution: delta_one`.
2. `configs/f2_event.yaml`: `instruments: [ES.c.0, MACRO.FOMC]`, `start: 2010-06-07`, `end: 2025-06-30`, `table: bars_1m`
   (macro_events read through `ctx.as_of(..., table="macro_events", lookback=61 d)`), `costs: {path: configs/costs.yaml,
   version: costs-1.0.0}`, `fill: {model: next_open, impact: sqrt_Y1, on_cap: reject, latency_bars: 1, max_wait_bars: 5}`,
   `risk: {max_abs_position: 4, max_order_qty: 4}`, `initial_cash: 1000000`, `strategy_phases: [rth]`,
   `tradable_phases: [rth]`, `history_days: 61`, `adv: {days: 20, fallback: 1000000}`.
3. `src/strategies/f2_event/strategy.py`: `CANDIDATE = {"entry": "release_minus_24h", "vix_gate": None}`, `GRID =
   [CANDIDATE, {"entry": "prev_close"}, {"entry": "release_minus_24h", "vix_gate": {"window": 252, "quantile": 0.5}}]`;
   `STRATEGY(params=None, *, size_mult=1.0, train=None)` → `F2PreFomc(params, lots=max(1, round(4 * size_mult)))`;
   `on_bar` reads the next scheduled decision through `days_to_next_fomc` (registered feature) once per session and
   applies the target rule above; never reads `time_et` or `contract_id`.
4. Tests: golden on a synthetic meeting (entry at m+1, exit at m−1, 14:15 and 12:30 eras, the 60-day visibility boundary,
   a missing m−3 bar → n_late), determinism, session-start reconciliation. Estimated diff ≈ 260 lines.
5. Expected evaluator movement if it were ever run: none to PASS (free test).
