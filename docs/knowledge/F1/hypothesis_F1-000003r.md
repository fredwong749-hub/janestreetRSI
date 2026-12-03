# Hypothesis card F1-000003r — re-open of F1-000003 on cbbo quotes: the HAR4-signed delta-hedged ATM straddle, entered at the 09:31 ET NBBO

**R1 card (Proposer). Committed before any option number of this re-open exists (Red Team P3 order, task F3-PANEL-006
debate B, family F1 debate 4).** Phase 1 debate: no ledger slot, no score. Numbers quoted are from the closed record
(`killed/F1-000003.md`, `debate_2026-11-12_F1-000003.md`, `scripts/f1_000003_straddle_out.md`); no quote row has been read
for this card. Everything from "The 8 fields" on is fixed at this commit; the Critic's R2 rules follow in their own commit.
Every later number is UNVALIDATED (CLAUDE.md rule 6).

## The do_not_retry_unless clause of `killed/F1-000003.md`, half by half

| clause | status |
|---|---|
| "quote data (Databento cbbo or equivalent bid/ask) or a fill model that prices the unprinted ITM leg enters the store" | **met for the cycle days**: `options_quotes_marks` (snapshot `c596a2d136de…`, adopt seq 121) quotes every listed SPX-root contract — ITM legs included — on each SET date and the next session; the engine fills at the 09:31 ET NBBO side and marks at the 16:15 ET mid on those days (ENGINE_VERSION 1.3.0, adopt seq 122). **Not met between cycle days**: the engine marks there at the trade close, and an ITM leg that does not print is still carried (the old K0-b). |
| "AND a design whose 1× edge survives 3× costs-1.1.0 on 2022–25 with alpha t ≥ 2" | open; this is the debate's substance |

## What is DIFFERENT now (the kill note asks the Proposer to say it, or to recommend re-kill)

The kill note is right that marks alone cannot rescue a cost-dominated one-era book: on the old record the mark-free
cycle totals were SR 0.464 / 0.133 / −0.198 at 1× / 2× / 3× and 2022–25 was negative (−0.13, 42 cycles, −30,234 USD;
debate 2026-11-12 R4 item 3). Two things are different, and both are about COST and ENTRY, not marks:

1. **The cost line was a proxy and the binding one.** Old Stage 2 ran on proxy B: half spread max(1 tick, 2 % of
   premium) on every leg at a trade print (G0 cost 116,629 USD vs gross 280,309; m₀ 2.40 < 3). An ATM straddle is the
   most liquid part of the chain; the judge's calibration memo (harness-eval-dev
   `docs/decisions/2026-11-13-cbbo-calibration.md` §1, 0.97–1.03 K_atm bucket) finds the proxy OVERSTATES the real NBBO
   half spread near the money, so the real 1× cost of this book is lower; the engine's sqrt impact is added on top
   (the old line had none: `Bi` was diagnostic). The net effect on the 1× / 3× ladder is a number this card does not
   have.
2. **The entry is a real price at a defined time** (the 09:31 ET NBBO of E_k: sell at the bid, buy at the ask) instead of
   the E_k trade close ± proxy, and the ITM leg is marked at its NBBO mid on E_k.

**What is NOT different:** the gross. A cheaper cost cannot lift 2022–25 above its gross, and the old 2022–25 net era SR
was −0.043 (carried marks) / −0.13 (cycle totals) with weekly alpha t 0.04. The Proposer therefore states the prior plainly:
**the most likely outcome is re-kill on (i)** — the 2022–25 alpha line — and the card is submitted to the debate only
because the record's 2022–25 numbers were computed at a proxy cost that overstated ATM spreads; the cheapest test
(Critic R2) is the 2022–25 line at 0× and 1× real costs, and if it fails the Proposer votes KILL without argument.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F1-000003r (re-open of F1-000003; new debate record `debate_2026-11-13_F1-000003.md`).

**mechanism:** unchanged from `hypothesis_F1-000003.md` (Bakshi & Kapadia 2003 [S1], Coval & Shumway 2001 [S2], Carr & Wu
2009 [S3]; the F1 HAR4 forecast signs and sizes a delta-hedged straddle). **Stage 1 (the forecast) is passed and is not
redone** — cited from `debate_2026-11-12_F1-000003.md` R3 / `scripts/f1_000003_straddle_out.md`: S1-1 λ on ln V̂ 0.177,
HAC t 2.29 (options sample, 1,364 sessions); S1-2 0.282, t 4.91 (2012–25 VIX²); S1-3 era λ 0.189 / 0.131 (> 0 both);
S1-4 corr with the F3-000005 gate 0.293 (< 0.95); S1-5 18 cycles with g < 0. The per-cycle premium regression π_k on g_k
was flat (b 0.013, t 0.66) — the warning the Critic recorded: the information is in log levels, not in dollars.

**exact_change (single logical change: the F1-000003 book with fills and cycle-day marks from the cbbo NBBO via the
engine; every other element unchanged and fixed now):**

1. *Universe, cycles, forecast, gap.* As `hypothesis_F1-000003.md` items 1, 3, 4, 5: SPX root monthly; D_1 = 2020-01-17,
   65 cycles to T = 2025-06-20; V̂_k = 252 · har4_fc made at D_k 10:00 (F1-000002 specification,
   `vrp_options_lib.har_forecast`, parity 2e-15 with `f1_000001_falsify.ols_forecast` on the record); σ_ATM,D² = mean of
   the Black–Scholes IVs (r = q = 0, τ from D_k 16:00 ET to T_k 09:30 ET) of the ATM put and call; **new:** priced at the
   D_k 16:15 ET close-sample MIDS (was: D_k trade closes); g_k = ln σ_ATM,D² − ln V̂_k.
2. *Instrument.* ATM strike K_A = the listed strike nearest the SPX 16:00 ET close of D_k whose put and call both have a
   D_k close sample with bid > 0. SHORT state: sell S straddles at K_A + buy S puts at the listed strike nearest the
   Black–Scholes 10-delta put strike at σ_ATM,D (tag `tail_hedge`; must have a D_k close sample with ask > 0); LONG
   state: buy S straddles. S = 4 contracts per leg (unchanged). Every leg needs engine ADV (mean volume of its last 20
   `options_daily` rows dated ≤ D_k) ≥ 10 × its lots, else the next listed strike outward (put: lower, call: higher)
   that meets it (counted).
3. *Decision and fills (engine quote fills).* Decided at D_k + 1 00:00:01 UTC; market orders; first opportunity = the
   E_k 09:31 ET open sample: sells at the bid, buys at the ask, real half spread + `sqrt_toth` impact + 1.30 USD fees per
   contract-side (costs-1.2.0). A sell facing bid 0, or any order still unfilled at the strategy's first event after
   09:31:01 ET on E_k, is cancelled (counted; a straddle with one leg unfilled keeps the filled leg and the Critic
   counts it). No proxy fill by construction (count reported). Held to `SPX.SET` of T_k (engine expiry, payoff).
4. *Marks* (engine): E_k close-sample mid, trade close on other sessions (carried if no print), SET payoff on T_k.
5. *ES delta hedge* `hedge`: as F3-000006r item 8 (16:00 ET decision, 16:02 ET fill, target −round(2 · Σ sign ·
   position · δ_BS), own IV from the latest `options_daily` close dated < t, threshold 1, flat at the session before
   T_k); all straddle legs enter Δ; the `tail_hedge` put does not (as F3-000005 / F1-000003: "the put is not hedged").
   Old card: hedge at the 16:02 ET bar close; now the engine fills at that bar's open (labelled difference).
6. *Grid (n_configs = 3, unchanged):* **G0 = CANDIDATE** sign (short S + S puts if g > 0, long S if g < 0); **G1** short
   if g > 0 else flat; **G2** short q_k = round(S · min(2, max(0, g_k/0.594))) straddles + q_k puts, 0 → flat.
   Benchmark **U** (not a member) = short S + S puts every cycle.
7. *Costs:* costs-1.2.0 as the engine charges; 2× / 3× multiply every cost term (half spread, impact, fees, ES).
8. *Turnover (claims):* option sides ≈ 131 / 104 / 79 / 144 a year (G0 / G1 / G2 / U, the record's S2-10), ES ≈ 311 /
   214 / 161 / 301.

**expected_rubric_move:** the Proposer claims only what the record supports: Stage 1 stands (cited). Stage 2 claim, to be
falsified: G0 at real NBBO costs has net SR ≥ 0.70 / 0.3 / > 0 at 1× / 2× / 3× on 2020–25 AND > 0 at 3× on 2022–25
with weekly alpha t ≥ 2 on 2022–25. Prior probability that the 2022–25 line passes: low (the gross was ≈ 0 there).

**falsification:** the Critic's R2 rules, verbatim. Proposer's own pre-commitment: KILL if G0's 2022–25 cycle-total P&L
at 0× (gross at real NBBO entry, SET exit, ES hedge) is ≤ 0, or its 2022–25 alpha t < 2 at 1×, or G0 ≤ U at 1×.

**cost_version:** costs-1.2.0, sha256 `982f37829bb37586bc25ffa2c45cb8baa45ed3dfe41c9a7bcf7727bb031427b7`
(`CostModel.config_hash`).

**budget:** 3 scored trials if SUBMIT (G0; G1, G2) from the F1 budget (30, 0 spent); none before the human signs options
into the tradable set (docs/05 decision 2).

**prior_art:**
- `killed/F1-000003.md` (this card's own kill, 2026-11-12, ledger seq 111): cost-dominated / one-era on proxy B and carried
  marks. Difference: real NBBO entry and costs (+ impact), quote mids for σ_ATM and the E_k mark. Same book, same grid.
- `docs/knowledge/F3/killed/F3-000005.md` (= U, the unconditional short): no ATM premium (σ_ATM² − RV t −0.39).
- `docs/knowledge/F3/killed/F3-000006.md` / `hypothesis_F3-000006r.md` (debate A of this panel): the wing book that used
  this card's Stage 1 as its G2 gate.

## Sources

[S1]–[S3] as in `hypothesis_F1-000003.md`. Infra and calibration as `docs/knowledge/F3/hypothesis_F3-000006r.md` Sources.
