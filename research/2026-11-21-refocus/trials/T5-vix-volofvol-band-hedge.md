# T5 — VIX-option vol-of-vol premium, VX band-hedged (F3-OPT-M; pre-registration draft)

hypothesis_id: H2-VOV-001 (placeholder; F3-000012 successor (a)). cost_version: costs-1.4.0 (VIXO cost class exists;
VIXO instrument does not). budget: 1 (as the clause prescribes) + 1 GRID member if the coordinator allows.
Screen possible off-engine today (F3-000012's script path on `Store.as_of`); scored gate needs the INFRA-A/B VIXO pair.

## Mechanism
Vol-of-vol premium (HSST 2019 JFQA Table 6B): OTM VIX puts lose −2.44 % of the index per month for the buyer (t −3.24).
Store: VX-hedged seller of 0.80-0.90 F monthly VIX puts earned +0.98 % of VIX per month post-2016 (t 4.15), −0.20 %
net after the quoted half spread (0.11 of mid) and a daily Black-76 VX hedge costing 0.53 % of VIX per cycle; 2013-16
≈ 0; unhedged seller loses (t −2.09). The hedge rule is the lever: a band hedge (Whalley-Wilmott 1997/99; Hull-White 2017
minimum-variance delta, R-Papers-032) trades a fraction as often.

## Rules
* Each monthly VIX cycle, first session after the previous expiry: sell 1 lot of each VIX put with K/F in [0.80, 0.90)
  (F = parity forward of the same-expiry chain) and bid > 0, at the 16:00 bid; hold to the VRO (cash settle at the VX
  final settle of `futures_daily`).
* Hedge: VX.F of the same expiry, Black-76 delta on the 16:00 chain's own IV; re-hedge only when |Δ_book − hedge| > 0.15
  per lot-equivalent (G1: 0.30); hedge trades at the next Cboe row's open.
* Size fixed; equity 100,000 USD for the rescale.

## Screen lines (explore block; the clause's samples 2013-23 AND 2017-23 at the gate)
* K1: hedged seller return per cycle (mids, band hedge at settles) NW t ≥ 2 on the explore block and on its post-2016 part.
* K2: net of the quoted half spread + sourced fees + band-hedge VX costs: mean > 0, hedge cost ≤ 0.25 % of VIX per cycle.
* K3: 2018-02 and 2020-03 cycles printed (the hedge leg's loss is the tail).

## Rubric D checks and weak points
* D7: the premium exists post-2016 only (7 y: N_max 6 at SR 0.5); the clause demands 2013-23 at t ≥ 2 — likely fail on
  the whole sample. D9: DD10 59 % recorded for the daily-hedged book — the band version must show < 15 %, which is
  doubtful. D2 plausible post-2016. D12 computable (option premium − payoff − hedge − costs).
* INFRA: VIXO parser + VRO settlement + `options_eod` quote fills (shared with T2) before any scored run.

## Kill-clause clearance
F3-000012 (a): a different, pre-registered hedge rule whose cost is a fraction of 0.53 % (band), net line at NW t ≥ 2 on
2013-23 AND 2017-23 (the gate lines), INFRA pair before a scored trial. Route (b) (fees) is dead by arithmetic (R-Costs-008).
