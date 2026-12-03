# Refocus on returns — research deliverable (2026-11-21, task task_f87ad05b04f5)

Researcher output (docs/07 §4): no trial, no scored run, no ledger append, no judge command, no rubric / brief / rule /
code change, no spending, Databento key unused, no store read (docs/07 §4.2 rule 3). Every PnL figure is published or
already recorded in `docs/knowledge/` / `research/`; all UNVALIDATED (CLAUDE.md rule 6). No fact after 2025-06-30 is used.

| file | content |
|---|---|
| `01-COVERAGE-taxonomy.md` | 17 families / 54 sub-families vs the library: covered, trialled, killed by evidence / debate / missing data |
| `02-SHORTLIST.md` | ten ranked candidates with trade, published and recorded performance, costs, data, engine, chance at frozen D |
| `03-THE-40-PERCENT-QUESTION.md` | the Sharpe / vol / drawdown arithmetic behind 40 %/yr and a realistic target range |
| `trials/` | five pre-registration-ready specs (T1-T5) and the INFRA-B held-roll fix |
| `05-H2-PROPOSAL.md` | what blocks return-testing today; the H2 harness revision; 15 human rulings |
| `06-DATA.md` | the two purchases worth making (149 USD; 36-121 USD) and the free alternatives |
| `scripts/dd_arith.py` → `dd_arith_out.txt` | drawdown-by-Sharpe arithmetic (no data) |
| `07-GATE-ARITHMETIC.md` (coordinator, 2026-11-22) | what a strategy must show to pass the frozen Rubric D at the current ledger state: D3/D6/D7 hurdles by N, D3's V[SR] vs the DSR literature and the principled alternatives, D4 on 2–3 member grids, the book / longer-sample / ruling routes, F2-000012 as a component, the rulings only the owner can make |
| `scripts/gate_arith.py` → `gate_arith_out.txt` | the judge's own `eval.stats` code on the ledger state (no data) |
| `08-T1-READINESS.md` (coordinator, 2026-11-22) | T1 after INFRA-A-000020: the spec's pre-committed K0 persistence line failed (AR(1) 0.299 vs ≥ 0.5 on the explore block), the gate cannot be passed by the object at any plausible Sharpe, front vs second, the usable window (2014-06-23..2023-12-29, 9.5 y) and D7 redone, the full Implementer brief with the spec's nine faults fixed, the owner ruling (STOP vs register with the failure stated) |

## Compressed report

**Coverage.** The library covers 15 of 17 families (54 sub-families): 1 scored trial (RSI-R-000001, v006-conditioned
straddle, gross SR +0.01, net −3.07), 31 sub-families killed on store evidence under pre-committed rules, 12 on debate /
cost arithmetic, 9 blocked on data (intraday quotes, SPXW 2024-25, VIX options engine). Never considered: **VX futures
vs SPX-option-implied forward variance (relative value)** and the **one-crossing (hold-to-expiry) VRP expressions**.
Three "kills" are tail-rubric kills of positive-return books: naked short VX (net 0.47, DD 34 %), the VIX > 20 short-VX
switch (D2 pass, DD 38 %), the VIX-gated pre-FOMC ES drift (net 0.76, DD 9.6 %, D6 fail by 0.01).

**Shortlist** (expected net SR = prior; details in 02):

| rank | strategy | net SR range | return at vol | data owned | testable now | chance at frozen D |
|---|---|---|---|---|---|---|
| 1 | VX vs option-implied forward variance RV (futures) | 0.4-0.9 | 6-12 % at 12-15 % | yes | yes | 25 % |
| 2 | short SPX premium to expiry, ES band-hedged, one crossing | 0.4-0.8 | 4-8 % at 10 % | yes (2010-23 quotes; 2020-25 prints) | screen yes; scored needs quote fills | 20 % |
| 3 | VIX-option vol-of-vol, VX band-hedged | 0.3-0.8 (post-2016) | 3-8 % at 10 % | yes | screen yes; needs VIXO engine | 15 % |
| 4 | pre-FOMC drift, VIX-gated long ES | 0.6-0.8 | 6-8 % at 10 % | yes | yes | 15 % |
| 5 | short VX carry, ES-hedged, premium exit, hard cap | 0.2-0.5 | 3-6 % at 10-15 % | yes | yes | 10 % |
| 6 | VX curve long/short, mid-curve carry | 0.2-0.5 | 3-5 % at 10 % | yes | yes | 10 % |
| 7 | monthly put-write / 30Δ buy-write, beta-neutralised | 0.1-0.3 ex-beta | 1-3 % ex-beta (7-9 % raw) | yes | screen yes | 5 % |
| 8 | weekly SPXW put spread to PM settle | 0.2-0.5 | 2-5 % at 10 % | partly | needs SPXW settle + quote fills | 10 % |
| 9 | vol-managed ES (benchmark line) | 0.5-0.9 (= beta) | 5-9 % | yes | yes | 0 % as alpha |
| 10 | constant-maturity short VX at high vol (reference) | 0.3-0.6 | 15-40 % at 40-80 % vol | yes | yes | 0 % (D9) |

**The 40 % answer.** (1) 40 %/yr at the rubric's 10 % vol needs net Sharpe 4; nothing in the literature or the record is
above ≈ 1 net, and the one scored trial is −3. (2) The only arithmetic path is a book of 3-4 independent validated lines at
SR ≈ 1 levered to ≈ 30 % vol, with a median 15-year drawdown of 40-50 % and a one-quarter loss of a third of the capital in
a 2020-type event. (3) Zero validated lines exist; each gate attempt is ≈ 15 % likely on the record, so 3-4 lines is a
year of H2 iteration with no guarantee. (4) A credible target is 10-25 %/yr at 10-20 % vol with 15-35 % drawdowns (the
docs' original band with its drawdown price). (5) The owner's real choice is the risk budget: keep D9 and accept ≈ 10 %/yr,
or declare 20-30 % vol for deployment and accept the drawdowns above.

**First trials** (`trials/`): T1 `T1-vx-vs-options-forward-rv.md`, T2 `T2-spx-premium-to-expiry.md`,
T3 `T3-prefomc-vix-gated-es.md`, T4 `T4-vx-carry-hedged-capped.md`, T5 `T5-vix-volofvol-band-hedge.md`; INFRA-B held-roll
fix in `trials/README.md`. T3 and T4 run on the frozen engine today; T1 needs the roll fix (or its flatten rule) and an
A12 feature; T2 and T5 need `options_eod` quote fills and the VIXO instrument for a scored gate.

**H2 in ten lines.** (1) Unit = strategy candidate scored on net return after costs (D2 at 1×/2×/3×), not a forecast
version. (2) Rule 8 (forecast champion before a realisation trial) removed; forecasts become registered features.
(3) Zones = time blocks: explore 2010-06..2017-12, decide 2018-21, gate = full-window CPCV on the frozen judge, lockbox
2025-07 one shot. (4) Three tiers: T0 research card (free) → T1 explore screen by the Implementer with pre-committed K-lines,
unscored, logged in a screen ledger → T2 frozen gate (counts in N). (5) Screens count in N at half weight; prereg, GRID ≤ 3,
DSR/PBO/HLZ/MinBTL, D13 and B3 unchanged. (6) Zone isolation by structure (Store cutoff wrapper) and transcript scans on T1
sessions. (7) Kill clauses bind, but a clause naming declined data does not block a different owned-data expression.
(8) ≤ 3 screens in parallel, 1 gate at a time. (9) D9 stays frozen; the owner declares a deployment risk budget outside
the gate (the arithmetic: a Gaussian SR-1 book fails D9's 15 % line in 80 % of 15-year paths). (10) Forecast loop: finish
rounds 9/10 after the human reads the scans, no round 11, champion outputs registered as point-in-time features.

**Human rulings** (recommendation in bold): 1 adopt H2 — **yes**; 2 delete rule 8 — **yes**; 3 rounds 9/10 A finish /
B abandon — **A**, no round 11; 4 Implementer explore screens — **yes**; 5 zones A time blocks / B interleaved quarters —
**A**; 6 screens count in N at half weight — **yes**; 7 risk budget A D9 only / B D9 frozen + owner's deployment budget —
**B**; 8 fund the INFRA-B held-roll fix — **yes**; 9 fund quote fills, VIXO, SPXW settle — **yes, in that order**;
10 buy DiscountOptionData 2020-25 (149 USD) — **yes**; cbbo day-lists second; intraday VX no; 11 re-register the
VIX-gated pre-FOMC card once with 2024-25 meetings — **yes**; 12 put-write: option leg only in N — **yes**; 13 open family
F5 relative value — **yes**; 14 budgets {F3 30, F3-options 20, F2 10, F5 15} — **yes**; 15 concurrency 3 screens / 1 gate — **yes**.

**Data.** 149 USD DiscountOptionData 2020-25 (SPX/SPXW/VIX/VIXW EOD with roots and OI to 2025-06: the 2024-25 leg, D8
continuity, OI) first; Databento cbbo-1m minute windows (36-121 USD, re-quote) second; free: engine quote fills on the
owned 14-year chains, Cboe benchmark indices as reconciliation lines.
