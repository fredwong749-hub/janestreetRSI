# First trials (pre-registration-ready specs), 2026-11-21

Five specs for the top candidates testable on owned data, in the order the Researcher recommends they be screened.
Each follows the hypothesis-card fields of docs/07 §3.2 plus the Rubric D items it will face. None has been run; every
number quoted is from the library or the literature. A spec becomes a trial only after the H2 rulings in `../05` and
the coordinator's prereg record.

| id | candidate | file | engine / INFRA needed before a scored gate | screen possible today |
|---|---|---|---|---|
| T1 | VX vs option-implied forward variance RV (02 rank 1) | T1-vx-vs-options-forward-rv.md | INFRA-B held-ES roll fix (or flatten rule); feature registration of the forward strip (A12) | yes (Implementer, explore block, `Store.as_of`) |
| T2 | Short SPX premium to expiry, delta-hedged, one crossing (rank 2) | T2-spx-premium-to-expiry.md | INFRA-B `options_eod` quote fills + ADV rule (for 2010-23); SPX-root 2020-25 runs today | yes |
| T3 | Pre-FOMC drift, VIX-gated long ES (rank 4) | T3-prefomc-vix-gated-es.md | none (roll fix if ES is held through a quarterly expiry: it is not) | yes, now |
| T4 | Short VX carry, ES-hedged, premium-state exit, hard cap (rank 5) | T4-vx-carry-hedged-capped.md | INFRA-B roll fix | yes, now |
| T5 | VIX-option vol-of-vol, VX band-hedged (rank 3) | T5-vix-volofvol-band-hedge.md | INFRA-A/B VIXO instrument (parser, VRO settlement, quote fills) | screen yes (off-engine, as F3-000012's script) |

## INFRA-B fix needed by T1, T2, T4 (and any ES-hedged candidate): held continuous-contract roll on a `closed` print

Finding (RSI-R-000001, decisions R12 (1)): `event_driven._roll` closes the outgoing `ES.c.0` leg at that contract's last
bar whatever its phase; on 2023-06-16 the outgoing June contract's last bar is the 09:30 ET SOQ final-settlement print
(13:30 UTC, phase `closed`), and `costs.py` raises `NonTradablePhase`, so every run holding ES through that roll fails
(the D3/D4/D6/D7 re-runs of RSI-R-000001 died there). Proposed INFRA-B trial (one logical change, B6 twin + B11 scenario):

* Rule: when the outgoing contract's last bar is not in a tradable phase, price the close leg at the **last tradable
  bar** of that contract (same fill model, that bar's `[low, high]`, `ts` = that bar's end), and record
  `stats['n_roll_closed_print']`; when no tradable bar exists on the roll date, fall back to the contract's expiry
  settlement (`SPX.SET` for ES, `settle` for VX) through the expiry path with a warning.
* Scenario: a position held through a roll whose outgoing last print is `closed` (fixture from 2023-06-16); the
  frictionless twin must equal `p · (last_tradable − entry) + p · (mark − first_new)`.
* Expected judge movement: B6 PASS unchanged, B11 adds one scenario; the D3/D4/D6/D7 snippets of any ES-hedged
  candidate stop raising. Until merged, every spec below carries a **flatten rule**: ES hedge target 0 from the decision
  two sessions before the third Friday of Mar/Jun/Sep/Dec until the first session after it.
