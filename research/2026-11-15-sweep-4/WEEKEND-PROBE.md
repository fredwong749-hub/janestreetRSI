# WEEKEND-PROBE — every-weekend close-to-close OTM put decay on 14 years of EOD quotes (RSI-PANEL-006 Part B)

**Evidence only.** No hypothesis id, no debate, no verdict (coordinator ruling (i)). F3-000008's clause (a) names the
closed-weekend object (Friday close → Monday OPEN), which EOD quotes cannot measure. The close-to-close window measured
here (D 16:00 → M 16:00) is **not a reopen** of F3-000008, and F3-OPT-J′ (the closed weekend) stays BLOCKED-BY-DATA
(Monday-open quotes, DATA-MEMO D1). Task RSI-PANEL-006 (run_e17ea14a45fa), 2026-11-15. Every number is a `Store.as_of`
stand-in and UNVALIDATED (CLAUDE.md rule 6).

**Source.** One script: `docs/knowledge/F3/scripts/f3_weekend_probe.py` → `f3_weekend_probe_out.md` (full tables, by
year). `Store.as_of` only, main-checkout canonical store, snapshot `20163b17e003…` (asserted), as-of ≤ 2025-06-30
23:59:59 UTC; `options_eod` read one series partition per call (put ids of the needed expiries, strikes in
[0.83, 0.99] × X_D); fields bid, ask, strike, underlying_close, delta; never the vendor LAST, volume or OI. Wall 36 s,
peak RSS 1.63 GB.

## Object (fixed by the brief; plumbing rulings recorded)

- **Weekends:** every pair of consecutive SPX sessions (D, M) with a Saturday between them, D in 2010-01-04 .. 2023-12-29:
  730 (holiday Fridays / Mondays shift D / M). Measured: **704** (26 with no chain quoted on D and M among the first four
  candidate expiries).
- **Expiry:** the nearest SPX or SPXW expiry with ≥ 5 sessions after M **that is quoted on both D and M** (ruling: the
  nearest one is used on 88.6 % of weekends; the rest skip an expiry not yet listed on D, mostly 2010–2012 SPXW weeklies).
  Root SPX (AM monthly) on 19.9 % of weekends; median DTE at D 12 days.
- **Puts:** F3-000008's band K / S_D ∈ [0.85, 0.97] (S_D = the chain's `underlying_close`), bid > 0 and ask > bid at D,
  chain delta in (−1, 0), ask > 0 at M; median 47 puts per weekend, mean moneyness 0.917. Mid at M = (bid + ask)/2, or
  ask/2 when the M bid is 0 (535 of 34,186 marks; the costs.yaml mark convention, ASSUMED).
- **Return:** buyer's delta-hedged (mid_M − mid_D − Δ_D (S_M − S_D)) / mid_D, chain delta at D, the chain's own
  underlying at both ends (R-Micro-003 rule). Equal-weight = per-weekend mean, NW(5) over weekends; dollar-weighted =
  Σ / Σ mid_D, t = NW(5) t of the per-weekend dollar sum. 26 weekends use the 2022-H2 hdn 16:15 quotes (seam).
- **Weekday leg (DiD):** the same put ids from T = D − 1 calendar day (Thursday → Friday) with Δ_T, S_T; 682 weekends.
  Dollar DiD = Σ weekend P&L − Σ weekday P&L rescaled to the D premium base.

## (1) Buyer's delta-hedged close-to-close weekend return

| sample | weekends | equal-weight (NW t) | dollar-weighted (NW t) |
|---|---|---|---|
| **2010–2023** | 704 | **−0.177 (−7.07)** | **−0.110 (−2.32)** |
| **2016-08..2023** (Monday SPXW era) | 374 | **−0.183 (−4.12)** | **−0.105 (−1.60)** |
| 2010–2016-07 (reported) | 330 | −0.170 (−9.72) | −0.123 (−5.96) |
| 2022–2023 (reported; F3-000008's era) | 100 | −0.298 (−9.20) | −0.201 (−4.74) |
| ex-2020 (reported) | 653 | −0.197 (−9.46) | −0.167 (−5.43) |

The decay has Terstegge's sign on both samples equal-weight; dollar-weighted it is t −2.32 on 2010–2023 and **t −1.60 on
2016-08..2023**. Positive years (the buyer gained): 2018 and 2020.

## (2) DiD: the weekend minus the same puts' Thursday → Friday

| sample | weekends | weekday eq (t) | weekend eq (t) | **DiD eq (t)** | **DiD dollar (t)** |
|---|---|---|---|---|---|
| **2010–2023** | 682 | −0.047 (−2.26) | −0.171 (−6.67) | **−0.123 (−4.18)** | **−0.098 (−1.56)** |
| **2016-08..2023** | 362 | −0.122 (−6.02) | −0.175 (−3.83) | **−0.053 (−1.28)** | **−0.018 (−0.25)** |
| 2022–2023 (reported) | 98 | −0.130 (−4.17) | −0.291 (−9.54) | −0.161 (−3.62) | −0.157 (−2.72) |

After 2016-08 the weekend is not distinguishable from a weekday on the same puts (equal-weight t −1.28, dollar t −0.25).

## (3) Quoted half spreads at both ends vs the measured decay (the clause's one-third line, lower bound)

| sample | measured decay (dollar, share of mid) | half spreads D + M | + sourced fees | entry half spread alone | spreads / decay |
|---|---|---|---|---|---|
| **2010–2023** | 0.110 | **0.108** | 0.117 | 0.060 | **0.98** |
| **2016-08..2023** | 0.105 | **0.073** | 0.081 | 0.041 | **0.69** |

Fees: Cboe customer 0.36 / 0.45 + licence 0.17 + SPXW surcharge 0.13 (R-Costs-003 / R-Costs-008, PRIMARY) + clearing
0.05 + broker 0.65 (costs-1.3.0, ASSUMED), per contract per side. The clause asks for an engine round trip (half spreads
+ sqrt impact + fees) **below one third** of the decay; the quoted spreads alone are 69–98 % of it, so the line fails
before any impact term (which EOD data cannot price: no ADV). Spreads narrowed a lot over the sample (D + M half spreads
≈ 18–26 % of mid in 2010–2013, 4–5 % in 2022–2023; by-year table in the output file), so the most recent years are
the least unfavourable, and 2022–23 is also the era with the largest measured decay.

## Data-honesty lines

- 16:00 snapshot at both ends (OptionsDX); 2022-H2 = hdn 16:15 at both ends on 26 weekends (seam, not separated).
- The close-to-close window adds Friday's post-16:00 minutes and the whole Monday session to the closed weekend; per the
  Part A K0 line the OptionsDX quotes lag ≈ 20 % of the last-five-minute move at 16:00 (the underlying column does not),
  noise at both ends that the hedge does not see.
- Roots inferred (store.md INFRA-A-000014); AM monthlies (19.9 % of weekends) and PM weeklies are mixed by the
  nearest-expiry rule.

## For the human (one sentence)

Under these numbers the ≈ 36 USD Monday-open windows (DATA-MEMO D1) would not be worth buying: DATA-MEMO's own gate
(close-to-close K1 and DiD passing) is not met on 2016-08..2023 (dollar t −1.60, DiD t −1.28 / −0.25), and on these
strikes the quoted spreads at the two ends already take 69–98 % of the measured weekend decay, against the clause's
one-third limit.
