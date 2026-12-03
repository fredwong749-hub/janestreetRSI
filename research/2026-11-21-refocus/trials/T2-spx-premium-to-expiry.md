# T2 — Short SPX premium held to expiry, ES delta-hedged, one crossing (pre-registration draft)

hypothesis_id: H2-VRP-001 (placeholder; family F3). cost_version: costs-1.4.0 + the pre-registered EOD impact rule
below. budget: 3 (CANDIDATE G4 ATM straddle; GRID G5 25Δ strangle, G6 band hedge width 0.20).

## Mechanism
Index variance risk premium (Carr-Wu 2009; BTZ 2009). On the store: always-short P1 (front ATM straddle, 22-session
buy-back, daily ES hedge) gross SR 1.22 (t 3.83, 2010-23; t 2.79 post-2016), net 1× 0.32 because two option crossings
and a daily hedge cost 73 % of the gross (VOL-RESEARCH-002 §1). Holding to the AM settlement removes the exit crossing
(cash settlement costs 0 in the engine), and a delta band removes most hedge trades. The payer is the buyer of index
protection (GPP 2009 demand pressure). The premium is era-dependent: 2022 gross ≈ 0 (round-1), ATM premium on 2020-25
t −0.39 (F3-000005) — the first screen line is whether the one-crossing premium exists on the book's own strikes.

## Universe and rules (CANDIDATE G4)
* Each SPX-root AM monthly cycle: on the SET day E_k (16:00 chain), sell L = 2 straddles of the next monthly at the
  strike nearest the parity forward, at the 16:00 bid (screen: `options_eod` mids − quoted half spread; scored: engine
  fill rule, see Engine), hold to `SPX.SET` cash settlement. No buy-back, no roll.
* Hedge: ES.c.0 to the straddle's Black delta (F = cutoff SPX, σ = the straddle's own IV, τ = sessions to expiry);
  re-hedge only when |book delta − hedge| > 0.10 per straddle (Whalley-Wilmott band, fixed width, G6 = 0.20), checked
  at the 15:59 ET bar; flatten rule around ES quarterly expiries (same week as the SET: the hedge is flat on the SOQ
  morning by construction).
* Size: L fixed; equity 500,000 USD for the 10 % vol rescale. No vol targeting.
* Tail control: size only (R-Peer-001); G5 (25Δ strangle) is the Critic's "does moving off the money keep the premium
  and shrink the gap risk" member. No put strip bought at the skew it sells (F3-000005/6r lessons).

## Screen lines (explore block, Implementer)
* K0: quoted ATM straddle bid > 0 and spread ≤ 4 index points on ≥ 90 % of cycles 2010-2017; parity forward residual ≤ 1 pt.
* K1 (mark-free): per-cycle seller return = bid − payoff at SET − band-hedge P&L (hedge at `SPX` closes); NW(2) t ≥ 2
  equal- and dollar-weighted on the explore block; the same on the post-2016 part of the block.
* K2: K1 net of the entry half spread + fees + ES costs: mean > 0 and m0 = gross / cost ≥ 3.
* K3: 2015-08 and 2018-02 cycles' P&L printed; the worst cycle's share of the block total ≤ 25 %.

## Engine and INFRA
* Today: SPX root on `options_daily` 2020-01..2025-06 (fill at the next daily row's open, proxy spread max(2 ticks,
  2 %), sqrt impact on the contract's own ADV, cycle-day NBBO fills on 132 days): a 5.5-year scored window (N_max 4).
* For 2010-23: INFRA-B "quote fills from `options_eod`" (16:00 bid/ask as the fill source for instruments declared
  with `quotes: options_eod`) and an ADV rule for EOD data (pre-register: impact = 0 with a fixed per-contract surcharge
  of 0.5 index points, since OptionsDX volume is unreliable; the judge's 2×/3× legs scale it).
* SPX.SET settlement exists; held-roll fix not needed if the flatten rule is kept.

## Rubric D checks and weak points
* D2 possible (one crossing); D9 is the killer: skew < −2 by construction ⇒ the rubric demands a tail hedge or the
  DD line; expect DD at 10 % vol of 20-35 % through 2020-03 unless the strangle member helps. D10: 12 cycles/yr, the
  2020-03 cycle may be > 25 % of a negative total. D12 computable (implied − realised − hedge − costs). D13 unlikely.
* Weak points: 2022 gross ≈ 0 era; the 2024-25 leg is needed for F3-000005's clause ("2020-25 AND 2022-25"), which the
  149 USD bundle supplies; the AM-settlement SOQ gap night (F3-000009's object) is inside the hold.

## Kill-clause clearance
F3-000005: own-strike premium line at NW t ≥ 2 on 2020-25 AND 2022-25 before any book (K1 on those samples once the
2024-25 chains exist; without them the clause cannot be met and the card is a screen only); tail cap not bought at the
same skew (none bought); fills at the engine's rule. F1-000003r: a different payoff whose gross is positive at 0× on real
quotes before any forecast — EXP is the different payoff; K1 is that line. F3-000006r (c) quotes on every session: the
hold is marked daily at EOD mids (owned 2010-23).
