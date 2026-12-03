# F3 debate 2 brief (Lead, 2026-11-11) — read AFTER the shared brief (brief.md), the debate-1 R1 (R1_proposer.md) and R2 (R2_critic.md)

## Debate-1 verdict (Lead R3): F3-000001 KILLED on free evidence, 0 trials spent

The Lead ran the Critic's R2 (b) test as docs/knowledge/F3/scripts/f3_000001_falsify.py (Store.as_of only, Cboe VX
per-contract settle/open 2013-05-20 … 2025-06-27 = 12.10 years, VIX close; weekly Friday decision, Monday-open to
Monday-open same-contract PnL, $80 and $52 per contract-side, 1×/2×/3×; vol-targeted N from the front contract's 20-day
sigma; 630 weekly decisions). Full output: docs/knowledge/F3/scripts/f3_000001_falsify_out.md. Headline numbers
(all UNVALIDATED stand-ins, never engine results):

| book (θ rule, $80/side, 1×) | gross SR | net SR | net 2×/3× | DD at 10 % vol | skew | pos. years /13 |
|---|---|---|---|---|---|---|
| A naked, unconditional short | 0.28 | 0.08 | −0.11 / −0.31 | 27 % | −3.3 | 8 |
| A naked, θ = 0 | 0.25 | 0.00 | −0.24 / −0.48 | 21 % | −2.0 | 6 |
| A naked, θ = 0.05 / 0.10 | 0.22 / 0.10 | −0.04 / −0.16 | worse | 29 % / 40 % | −2.2 / −2.5 | 5 / 4 |
| B calendar (1:1 long next contract), any θ | 0.19–0.28 | −0.91 to −1.19 | worse | 114–144 % (!) | −1.8 to −3.3 | 1–2 |
| B sized on the spread's own sigma | 0.32–0.48 | −0.78 to −1.10 | worse | 99–134 % | −1.3 to −3.0 | 1–3 |
| two-sided (short r>θ, long r<−θ), θ = 0 | 0.16 | −0.09 | worse | 28 % | −0.4 | 5 |
| long VX only in backwardation (r<0) | −0.10 | −0.18 | −0.26 / −0.34 | 34 % | +4.6 | 3 |
| sensitivity: settle-to-settle execution, unconditional | 0.42 | 0.19 ($52: 0.27) | −0.05 / −0.28 | 22 % | −1.7 | 8 |

Critic's pre-committed thresholds: K1 (D9: B DD ≤ 15 % pooled and in both spike windows) FAIL for every B; K2 (D2:
net ≥ 0.5 / 0.3 / > 0 at $80) FAIL for every book; K3 (θ rule beats the unconditional short by ≥ 0.1 net SR pooled
and in ≥ 8/13 years) FAIL: θ = 0 beats it only in 2020 and 2025; K4 (D10) FAIL (6/13 positive years); K5 (D12 carry
share) degenerate: carry accrued under a static curve $3.06 M vs spot (−N·ΔVIX) −$2.98 M vs curve +$0.47 M on a gross
of $0.55 M (unconditional, as sized), i.e. the static-curve roll-down is almost entirely given back by VIX rising from
the low states where contango is steepest; K6: the long-in-backwardation row has a negative Sharpe but POSITIVE
10 %-vol PnL in all six stress windows (+26 % in 2020-03, +7.6 % in 2018-02: it is a tail hedge with a −0.18 net SR
carry drag); K7 PASS (N = 0 in 1 % of weeks; the ADV cap never binds; but N ranged 4 … 53, with the largest sizes in
2017 right before Feb-2018: vol-targeting on the front's sigma is pro-cyclical, as the Critic said).
Weekly short return by r-decile (gross, USD per contract): the TWO LOWEST r deciles (backwardation) earn the most
(+568, +406, t ≈ 1), deciles 5–7 (r 0.08–0.13) are ≈ 0; r > 0 weeks +139 (t 2.0), r < 0 weeks +394 (t 1.0). At a
weekly horizon in 2013–2025 the slope does NOT rank the short-VX premium; a positive-slope filter removes the best
weeks (post-spike mean reversion). Flips 9–14/yr, contract switches 8–12/yr, 400–830 contract-sides/yr (resizing).

Lead pilot after the vote (docs/knowledge/F3/scripts/f3_pilot_carry_ceiling.py → _out.md): the plainest book,
SHORT 1 CONTRACT fixed (no resizing), settle-to-settle marks, switching only when the ≥ 10-trading-day rule forces it
(12 switches/yr) and paying $80 per side on switches only:

| contract rank | gross SR | gross $/yr per contract | net SR at $80 | skew | DD at 10 % vol | pos. years /13 | 2020-03 at 10 % vol |
|---|---|---|---|---|---|---|---|
| nearest (≥ 10 td) | 0.59 | 10,709 | 0.48 | −2.1 | 33.5 % | 11 | −19 % |
| second, hold (6 switches/yr) | 0.50 | 8,146 | 0.44 | −1.9 | 33.3 % | 10 | −21 % |
| third, hold (4 switches/yr) | 0.54 | 7,844 | 0.50 | −1.7 | 30.7 % | 10 | −17 % |

So the unconditional front short has gross 0.59 / net ≈ 0.48 (just under D2's 0.5 at 1×; 2× ≈ 0.38, 3× ≈ 0.27 would
pass) but fails D9 by a factor of two (33.5 % vs 15 %) with skew −2.1 (hedge mandatory). Everything above is a
Store stand-in; the engine fills at the next daily open under the Cboe availability rule (D+2 open), and the Monday
open was a materially worse mark than settle in the stand-in (unconditional 0.28 vs 0.42 gross).

## What is DEAD for F3 on free evidence after debate 1 (do not resubmit without a stated difference)

1. Slope-threshold filters (θ > 0 on daily roll, weekly) on a short-front book: subtract vs unconditional (K3).
2. The VX calendar (long next contract) as the tail hedge: the hedge leg costs 71 % of the short's gross, doubles
   fills, fails D9 after the 10 %-vol rescale (DD > 100 %) at any sizing.
3. Vol-targeting on the front contract's 20-day sigma with weekly resizing: pro-cyclical (N 53 in 2017-10) and
   400+ contract-sides/yr of cost.
4. Weekly open-to-open execution of a daily-decided rule: the daily `open` is a bad mark; any engine trial inherits it.

## What debate 2 must decide

Either (a) the next-best F3 card F3-000002 with a mechanism for the UNCONDITIONAL (or near-unconditional) short — who
pays a premium that does not depend on the slope (Eraker & Wu 2017; Cheng 2019; Dew-Becker et al. 2017), a fixed-size
or slowly-varying position, ≤ 12 switches/yr, and a tail-hedge branch that can plausibly take DD at 10 % vol from
33 % to ≤ 15 % without eating the 0.5 gross: candidates are the long-VX-in-backwardation overlay (state switch, free
numbers above), a short-ES hedge at a fixed ratio (Simon & Campasano's actual hedge, per the Critic), or a VIX-level
/ forecast-vs-implied (F1's h = 5 har4_log_fc_1d) sizing rule; or (b) an honest closure of F3 on the current tradable
set (as F1 did), with the exact counterexample criteria a future card must meet. The 3-trial budget, the 14-trial
project-wide MinBTL cap at SR 0.5 on 12.1 years (Critic R2), and D7/D5 (24 % of CPCV paths contain a spike window)
apply. Same rules: PRIMARY sources only in mechanism, nothing after 2025-06-30, no data runs by Proposer/Critic.
