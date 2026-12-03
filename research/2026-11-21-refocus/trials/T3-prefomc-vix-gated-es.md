# T3 — Pre-FOMC drift, VIX-gated long ES (pre-registration draft)

hypothesis_id: H2-EVT-001 (placeholder; family F2). cost_version: costs-1.4.0. budget: 2 (CANDIDATE + 1 GRID).
Testable today on owned data with the frozen engine; nothing to build.

## Mechanism
Lucca-Moench 2015 pre-FOMC drift (49 bp/meeting 1994-2011) concentrated in high-uncertainty meetings (HPWZ 2022). On
the store the ungated drift is absent on 2010-25 (F2-000003), but the VIX(t−2)-gated version is real: 30 bp/meeting
t 2.9 (F2-000003 G2), 37.9 bp t 3.18 on 88 meetings 2010-23 (F2-000011 control), net SR 0.76, DD 9.6 %, gated-meeting beta
bound passes (δ t 2.7-3.5). It was killed by its own pre-committed rule on D6 (t ≥ 3 / SR 0.773) and D10, not on
mechanism or cost.

## Rules (CANDIDATE)
* Meetings: `macro_events` MACRO.FOMC with `scheduled = true`, event_ts known.
* Gate: VIX close two sessions before the decision day > the median VIX(t−2) of the previous 8 scheduled meetings
  (point in time, index_daily).
* Position: long 4 ES.c.0 (≈ 1 M notional at 2020 prices; equity 1 M for the rescale) from the 15:59 ET bar two sessions
  before the decision, flat at the bar at or before 14:00 ET on the decision day (before the release), limit-less market
  orders, 1-bar latency.
* Never held through a quarterly ES expiry (an FOMC never falls on a third-Friday SOQ morning; assert in the strategy).
* GRID G1: gate = VIX(t−2) > 20 (the F3-000002-style level switch) — the Critic's "is the median gate just a level".

## Screen lines (explore block; here only to re-confirm the block numbers under the H2 zones; no new freedom)
* K1: gated-meeting mean ES return (NW 2) t ≥ 2 on the explore block; ungated ≈ 0. K2: cost 2 × 2.1 bp vs 30 bp: pass by
  construction. K3: gated meetings per year ≥ 2 in every year of the block (D10 positive-years risk).

## Rubric D checks and weak points
* D2: passes on the record (0.76 ≥ 0.5; costs negligible so 2×/3× pass).
* **D6: t ≥ 3 over 15 years needs SR ≥ 0.773; the record is 0.76-0.78 — a coin flip.** Adding 2024-01..2025-06
  meetings (owned, not yet in any card) moves it either way.
* D10: top-5 share 58 % vs the v2.2 Gaussian-null line 61 %: passes narrowly; positive years ≥ 60 %: fails when a year has
  ≤ 1 gated meeting (2017, 2019 are the risk years).
* D9: DD 9.6 % at 10 % vol: passes; ES97.5 on the in-market basis passes (positive active-day skew +1.7).
* D7: 15.1 y of ES supports N_max ≈ 22 at SR 0.5. D12: delta-one attribution.
* Weak points: 2016-25 concentration (the drift is a post-2016 phenomenon on ES); a sparse book (≈ 4 windows/yr) whose
  Sharpe standard error over 15 years is ≈ 0.26 — the true SR could be 0.3 or 1.3.

## Kill-clause clearance
F2-000003: killed by its pre-committed rule; re-registering a near-duplicate of a killed GRID member is the open
human ruling (F2 README after debate 11; ../05 ruling 11). F2-000011 (a)-(b) concern the options gate, not this one.
The beta bound (F1-000001 / F2-000002) applies on gated meetings and passed in F2-000011.
