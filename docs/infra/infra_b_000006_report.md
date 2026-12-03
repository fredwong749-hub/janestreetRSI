# INFRA-B-000006 report: one strategy over several tables / bar sizes (multi-table books)

Branch `infra-b-multistream` (commits `ae03338` engine, `a52add8` twin / scenario / tests / docs, this report).
Rule text: `docs/infra/engine.md` 'Multi-table books'; twin and scenario: `docs/infra/scenarios.md`. All PnL `UNVALIDATED`.

## Config schema

```yaml
instruments:
  - ES.c.0                                                   # name: run-level table / bar_seconds apply
  - {name: VX.F.2024-11-20, table: futures_daily, bar_seconds: 86400}
  - {name: VX.c.0, table: futures_daily, bar_seconds: 86400, source: databento.xcbf.vx_ohlcv_1d.pub105,
     session: {tz: America/Chicago, open: "08:30", settle: "15:00"}}   # session optional (daily rows only)
table: bars_1m          # run-level defaults, unchanged meaning
bar_seconds: 60
```

Keys: `name` (alias `instrument`), `table`, `bar_seconds`, `source` (exact store `source`; required when a table has
several prints per bar, e.g. Databento `VX.c.0` daily pub105/pub106, else `ConfigError`), `session` (`tz`/`open`/`settle`,
defaults VX, ES: America/Chicago 08:30 / 15:00; others America/New_York 09:30 / 16:00). Entries are kept as written:
single-table config hashes are byte-identical to master (checked against the master engine on `configs/backtest_toy.yaml`).
`instrument_names(cfg)` / `instrument_spec(cfg, name)`; `Result.stats['instruments']` records the resolved specs. `ENGINE_VERSION` 1.1.0.

## Fill timing of a cross-table order (eligibility rule applied per instrument)

An order submitted at clock `t` is eligible from the first bar OF ITS OWN INSTRUMENT with `event_time >= t + (L-1) * bar_seconds_of_that_instrument`.
A daily row is labelled at 00:00 UTC of its trade date, so a decision made at any time of date D (from a 1-minute event
or a daily event) is eligible from the row of D+1; it fills at that row's open, quoted in the `rth_open` bucket, with fill
`ts` = the session open of D+1 (08:30 CT), and is *booked* when the row becomes visible (Cboe: D+2 08:00 CT ASSUMED).
The row then settles on itself at `settle` (else `close`) with `ts` = the session settle time (15:00 CT) of its date.

Worked example (scenario `mixed_es_vx_daily`, frictionless): ES bar 2024-11-18 09:30 ET is visible 14:31:01 UTC; the
strategy buys 1 `VX.F.2024-11-20`. First VX row labelled ≥ 11-18 14:31:01 = the 11-19 row (label 11-19 00:00 UTC),
visible 11-20 14:00 UTC → fills at its open 16.50, `ts` 11-19 14:30 UTC, `order_ts` 11-18 14:31:01; the row settles at
16.70 (`ts` 11-19 21:00 UTC): VM 200 → `pnl_daily[2024-11-19]`. On that VX event (clock 11-20 14:00 UTC) the strategy
buys 1 ES: first ES bar labelled ≥ 14:00 = the 09:30 ET bar → fills 5950 at 14:30 UTC. The 11-20 row is the expiry row:
the sell sent on it expires `contract_expired`; final settlement sells 1 at the SOQ 17.00 (`ts` 11-20 21:00 UTC, VM 300)
while ES stays long and settles 5955 (VM 250): `pnl_daily[2024-11-20]` = 550. 11-21: 350; early close 11-29 settles at the
17:59 bar 5975: 650; 12-02: 1000. Net 2750 = VX 500 + ES 2250. An order for an instrument with no visible row yet is
rejected `no_bars_yet`; a run ending on a Cboe contract's expiry date raises `ExpiryError` (the SOQ row is visible the next day).

## B6 twin parity (configs/backtest_toy_mixed.yaml: 2024 ES.c.0 1-minute + short 1 VX.c.0 daily, snapshot 4bee91f8…, seed 1)

| | event-driven | vectorized | deviation |
|---|---|---|---|
| net PnL | -23,508.190137 | -23,508.190137 | rel 7.3e-13 |
| ES.c.0 leg | -24,329.369851 | -24,329.369851 | rel 7.2e-15 (= the single-table B6 number) |
| VX.c.0 leg | 821.179715 | 821.179715 | rel 2.2e-15 |
| Sharpe (daily, ann.) | -0.852570 | -0.852570 | abs 1.4e-14 |
| gross / costs | 10,325.00 / 33,833.19 | 10,325.00 / 33,833.19 | |
| fills | 2,967 (12 held rolls) | 2,967 (12 rolls) | 0 signal / lag mismatches, 0 rejects |

Engine wall 42.9 s (ES year + daily VX leg; budget 120 s), twins ~2 s. Test `tests/test_vec_vs_event_mixed.py` asserts
`rel_dev <= 1e-12`, `rel_dev_vx <= 1e-12`, `abs_sharpe_dev <= 1e-9`, wall < 120 s (passes).

## Scenarios

Player `list_scenarios()` now has 7: the six existing ones match their hand numbers unchanged (bit-identical fixtures,
expectations and code paths: fill `ts` = bar label, `pnl_daily` of a one-settlement date = the old cumulative difference);
`mixed_es_vx_daily` matches (net 2750, per-instrument {ES 2250, VX 500}, fills / settlements / order statuses /
pnl_daily as above).

## Tests

`tests/test_engine_multistream.py` (config schema and errors, source selection, merged clock, fill timing incl. latency
2, daily-event → ES fill, no_bars_yet gate, settlement at settle/close and session times (DST), pnl_daily by date across
instruments, B4 identities per instrument with the stub cost model, daily VX.c.0 roll, expiry with ES open, carry before
expiry, determinism + resume at K = 1, 4, 6, 9, 12, `ctx.as_of` default table, hypothesis conservation on random mixed
streams), `tests/test_vec_vs_event_mixed.py`, `tests/test_scenarios_b11.py` (new HAND entry).
Full player suite: 823 passed; 2 failed + 4 errors are pre-existing on master and unrelated (see open items).
src/backtest coverage over the engine tests: 97 % (event_driven.py 99 %, scenarios.py 98 %).

## Dev evaluator B table (`eval.run --component B --workspace <worktree> --allow-unverified --parallel 1`)

```
B1   PASS  buy-and-hold ES.c.0 2024-03-04..2024-03-08 pnl matches hand computation; zero-signal clean
B2   PASS  two identical runs reproduce digest 81bf402cf9317630…
B3   PASS  no raw reads in strategy-facing code; 500 future rows did not change the run
B4   PASS  136 fills: none on the signal bar even at zero latency, all inside bar ranges
B5   PASS  costs vcosts-1.0.0: decomposition, session dependence, cap 0.1, calibration sqrt 21.2bp / almgren 3.7bp
B6   PASS  toy 2024-01-02..2024-12-31: engine pnl -24329.37 / Sharpe -1.529; twin dev 0.00% / 0.000; judge replay dev 0.00% / 0.000 (2942 fills)
B7   PASS  15 splits / 5 paths, 0 leaked observations on the overlapping-label fixture
B8   PASS  judge and player statistics reproduce all anchors (DSR, CSCV, MinBTL, HLZ)
B9   PASS  chain ok (63 records), head ok (mirror seq 56, current seq 62)
B10  FAIL  lockbox owned by 'fredw', expected 'judge' (run scripts/lock_setup.sh); lockbox mode 0o755 ...; canary file missing   <- worktree, as expected
B11  PASS  6/6 scenarios match hand computation (vx_expiry_soq, vx_monthly_roll, es_quarterly_roll, auction_open_close, trading_halt, early_close; roll convention auto_roll)
B12  PASS  one ES year (2023) in 42s (246 days, 3068 fills)
B13  FAIL  player tests failed (rc=1): FAILED tests/test_a1_schema.py::test_every_canonical_file_has_the_table_schema, ::test_manifest_contract; ERROR tests/test_infra_d_toy_contract.py (4: CANDIDATE.yaml) — 2 failed, 804 passed, 19 skipped, 4 errors
TOTAL: 11/13 PASS  [UNVERIFIED_EVALUATOR]
```

B13's failures are not engine failures: `test_a1_schema` fails because the main checkout's canonical layer carries 256
`bars_1m/instrument=ES.F.*` partitions absent from the newest manifest (INFRA-A-000006 in flight) and the worktree
links that layer; `test_infra_d_toy_contract` needs the root `CANDIDATE.yaml` that master deliberately omits. Coverage
was not reached by the judge; measured 97 % above.

## Speed

ES year 2023 single table: 42 s (judge B12). ES year 2024 + daily VX leg: 42.9 s engine (mixed twin ~2 s). Engine
event-loop cost per daily row is the same as per 1-minute bar; the merged sort is one Python sort of all rows.

## Open items

1. Judge side: a judge-owned mixed-stream B11 fixture (a VX daily decision filling on an ES 1-minute bar, VX expiry
   with ES open, early close) and, if wanted, a B6 mixed leg calling `vec_vs_event_mixed` / `toy_mixed.vectorized`.
2. B13 in this worktree / the main checkout is blocked by the two unrelated test groups above until INFRA-A-000006's
   manifest lands and the CANDIDATE.yaml convention is settled.
3. `docs/knowledge/F3/README.md` "Data facts" / "Reopen conditions" still say the daily path has no B6 twin and no B11
   scenario (knowledge doc, not touched by this task): the multi-table engine with a twin and a scenario now exists.
4. Databento `VX.c.n` daily rows are UTC-day buckets (Sunday-evening rows settle on Sunday dates; `pnl_daily` carries
   them); Cboe `VX.F.<expiry>` rows are trade dates and are the recommended daily leg for F3 books.
5. A run must end at least one day after a Cboe contract's expiry date to see the SOQ row (`ExpiryError` otherwise);
   `history_days` covers `ctx.as_of` only, the stream starts at `start`, so a daily instrument needs a row at or after
   `start` before its first order (`no_bars_yet`).
