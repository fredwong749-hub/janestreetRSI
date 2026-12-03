# T4 — Short VX carry, ES beta-hedged, premium-state exit, hard drawdown cap (pre-registration draft)

hypothesis_id: H2-CARRY-001 (placeholder; family F3). cost_version: costs-1.4.0. budget: 3.
Testable today (engine expresses VX daily + ES 1-minute books); needs the INFRA-B roll fix or the flatten rule.

## Mechanism
VIX premium (Cheng 2019 RFS): short VX earns the premium of VX over the expected VIX at expiry; the premium falls or
turns negative when ex-ante risk rises, so an investor who reduces the short when the estimated premium ≤ 0 earned
higher Sharpe and alpha than short-only (abstract). Store record: naked 1-lot front short net 0.47/0.44 (1× at
$80/side), DD 34 % at 10 % vol, skew −2.2; ≈ 78 % of the premium is equity beta (β̂ 0.41 ES per lot, ρ 0.73; alpha
$2.4k/yr per lot vs $10.7k gross); the Cheng state's to-expiry coefficient 0.55 (t 1.7). F3-000002 closed the family
because no VX/ES-only book cleared D2 and D9 together on V1-V8; this spec is a construction outside V1-V8 (premium-state
exit + hard cap, fixed lots), proposed for a returns-first screen where D9 is reported against the owner's risk budget.

## Rules (CANDIDATE)
* Weekly decision (first session of the ISO week, first ES bar after 09:30 ET): short 1 VX.F front with ≥ 10 sessions
  to expiry, else the second month; roll to the next contract 5 sessions before expiry (never into the VRO).
* Exit to flat for the week when P̂ = settle − exp(E[ln VIX_T]) ≤ 0, with E[ln VIX_T] the expanding-window projection of
  ln VIX_T on [1, ln VIX_D] at horizon T − D (point in time, F3-000003's B1 object, ≥ 250 pairs). No slope rule.
* Hedge: short ES β̂ per lot (expanding weekly OLS, point in time, min 52 weeks), re-hedged weekly.
* Hard cap: if the book's drawdown from its running peak exceeds 15 % of equity, flat for 4 weeks; equity 250,000 USD.
  (A sizing rule, not a VX calendar; F3-000001 (ii).)
* GRID G1: no exit rule (unconditional hedged short + cap) — isolates the state's value. G2: cap at 25 %.

## Screen lines (explore block)
* K1: P̂ > 0 weeks: mean hedged weekly P&L > 0, NW t ≥ 2; P̂ ≤ 0 weeks: mean ≤ 0 (the state must separate).
* K2: gross per week ≥ 3 × the 1× weekly share of the round trip (≈ 100 bp / ≈ 6 weeks held).
* K3: 2015-08, 2018-02, 2020-02/03 weeks: position and P&L printed; the cap's trigger dates.

## Rubric D checks and weak points
* D2: hedged books on the record net ≤ 0.28 (V3-V5) — the premium-state exit must add ≥ 0.25 of Sharpe; the record
  gives the state t 1.7, so **the honest prior is a D2 fail at 1× unless the exit works better than it forecasts**.
* D9: the whole point; the cap converts a 34 % DD into a sequence of 15 % losses followed by 4-week absences, which
  may or may not pass the 15 % line (the rescale to 10 % vol multiplies a low-vol hedged series by 2-3×).
* D10: 2020 concentration; positive years ≥ 8/13. D6 t ≥ 3 on 12 y needs SR 0.87 — likely fail.
* Weak points: it is the family the record calls "equity beta plus a tail"; the realistic outcome is a line with net
  SR 0.2-0.4 and DD 15-25 % that fails D6/D9 and is informative only under a wider risk budget (../05 ruling 7).

## Kill-clause clearance
F3-000001 (i) no slope conditioning (none; the exit is the premium state, a sourced mechanism); (ii) no VX calendar;
(iii) fixed lots; (iv) weekly rule with settle diagnostics; (v) the D9 answer is the cap (sizing); (vi) GRID counted.
F3-000002: a construction outside V1-V8 under D+1/D+2 settle fills; F3-000003 (c): the non-spike drawdown answer is
the cap, "not a band change and not a VIX-level switch".
