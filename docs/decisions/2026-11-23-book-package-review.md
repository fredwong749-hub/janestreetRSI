# BOOK PACKAGE review — branch `book-000001` @ 467dadf (worktree galeocerdo, dispatch ctx_104a6f27f12f): rulings 1–5, amendments, the sequence to the prereg

Coordinator (worker paddlefish), 2026-11-23 (UTC; the box slept 2026-11-22 ≈ 17:15–23:15 UTC). Brief under review:
`docs/decisions/2026-11-22-book-package-brief.md`. Nothing on the branch was edited; amendments go through Spark. No
store date was read for this review; the exposure arithmetic in §4 uses the smoke's own printed fill quantities and
prices (orders and fills are what the smokes are allowed to show).

## 0. Verdict

**Accepted as the registrable package, with the amendments of §6 (BA1–BA4, all small) and the three player-test guards
the coordinator put on master (§2).** Scope: from the L2 head 23e2da2 rebased onto e1b7c30; five commits (965899a
tests first → 3024963 package + configs → 6ef1e2c card copy, PREREG draft, root handle → 80c1198 smokes → 467dadf the
shared loader); `src/strategies/book_v1/{__init__,strategy,lines,sizing,attribution}.py`, two generated configs (159
VX.F, risk ES 120 / default 40 / order 80), `tests/test_book_v1.py` (18 book tests + the loader test, synthetic fixtures
only), `docs/knowledge/F6/{hypothesis_F6-000001.md, F6-000001.PREREG.json, BOOK-000001-smokes.md, scripts/}`, root
`CANDIDATE.yaml` on the branch only. Hard rules kept: L1 imported from master unchanged (B2); ctx only; the book's
attribution reads the run files through the L2 module's one allow-marked reader; no PnL, return, Sharpe, drawdown,
σ̂ or K-line number in any committed file (the smokes print orders, fills, counts, dates and the reset lots as order
quantities, which the brief allows). Order-only smokes on 2013-05-20..2017-12-31: CANDIDATE 76 orders / 84 fills (the
8 extra fills are the 4 vendor-roll legs × 2) / 0 rejected; L1 entry 2013-05-20, L2 first valid-z weekly decision
2015-04-13 (inside the window: the first Monday after the feature's 250th valid session, as review (iii) said);
resets 2016-01-04 L1 → 36 lots, 2017-01-03 L1 → 39 (no L2 reset inside the window: its entry is < 2 years before
2017-01-03); G1 36 orders, no reset. Suite 1745 passed / 8 failed (§2) / 3 skipped.

## 1. P15 — confirmed: the shared loader, not a cap change

`tests/test_engine_lookahead.py::test_no_raw_table_reads_in_engine_or_strategies` caps `# judge:allow` lines across
`src/backtest` + `src/strategies` at 10 so "a sprawl of exemptions is visible"; the engine's 8 and the L2 module's 2
fill it. The package reads `fills.parquet` / `positions.parquet` through `l2_vx_second_fwdvar.attribution.load_run`, a
public wrapper of the module's existing marked line (467dadf: no new marker, no behaviour change; the L2 test pins the
four attribution components before / after on its costed synthetic fixture). **Confirmed.** Moving the cap would have
been the first relaxation of a player guard for a strategy's convenience; the loader is option-free and the coupling
(the book already composes L2) is real. The judge's own per-file cap of 3 is untouched (L2's file holds 2).

## 2. The 8 suite failures — handle-dependent tests of other trials; guards on master, nothing weakened

`test_f2_prefomc_vix_gate.py::test_candidate_yaml_and_run_config` (1), `test_infra_d_toy_contract.py` (4, through its
`candidate` fixture) and `test_rsi_monet_v006.py` (3, `registered_trial`) read the root `CANDIDATE.yaml` whenever it
exists and assume it is theirs; they skip on master (no root handle, coordinator rule) and fail on any trial branch that
carries its own handle — the book's branch is the first such branch with other trials' handle tests on it. Ruling (the
F2-000012 precedent generalised): **each test keys on the handle's identity, not its existence** — F2's test skips
unless `strategy == src.strategies.f2_prefomc_vix_gate`; the toy fixture uses the live handle only when its `strategy`
is the toy's, else the committed example (as on master); RSI-R-000001's three run only when the handle's `trial_id` /
`strategy` is theirs. What they protect is unchanged: in the trial's own registered worktree each still runs against
the real handle; elsewhere it uses the example or skips, as it already did on master. Verified in this worktree with no
handle and with the book's handle copied in: 41 passed / 6 skipped both ways. On master in this merge; **the book branch
rebases onto it** (BA3) and its suite should then show 0 failures on a cp -rs canonical mirror. The book's own
`test_candidate_yaml` already skips on master and on another trial's handle. **The frozen judge's D run never sees
them** (D runs no player tests: D13 is the look-ahead probe, B3 a static scan); B13 (`pytest tests/` in the workspace)
runs only under `--component B` / `all`, i.e. an INFRA gate on a worktree whose handle is the toy's or none, or a
post-merge audit on master — in both the guards skip or fall back.

## 3. Rulings P1–P15, one line each

| # | verdict | note |
|---|---|---|
| P1 | sound, with BA2 | submit-time ES sub-ledgers; the one gap (a rejected ES order desynchronises the line) is real but observable: BA2 records a `desync` DIAG line when the engine's ES position ≠ Σ sub-ledgers at a session start with no ES order in flight; the judge's run reports `n_rejected` (0 in the smokes; caps sized for it). |
| P2 | sound | shadow positions at card lots = sub-ledger × card / lots-in-force; exact for L1, within rounding for L2's whole-contract hedge (tested at size_mult 2). |
| P3 | sound | fills at the open of the first visible print at or after the submit (ES next 1-minute bar, VX next Cboe row), marks ES RTH close / VX settle (null → close), vendor-roll day open → close in the new contract, flat days 0, costs excluded; `test_annual_reset_on_the_engine_path` shows the shadow series equals each line's standalone frictionless `pnl_daily` at card lots before the first reset — the convention is the engine's, not a free choice. |
| P4 | sound | sample sd × √252 over NYSE sessions, CFE-only VX rows booked into the next NYSE session (W3). |
| P5 | sound | "≥ 2 calendar years" by date arithmetic: L1 first reset 2013-01-02 in the registered config (2016-01-04 in the smoke), L2 2018-01-02 at the earliest. |
| P6 | sound | L1 enters at the run's first decision instant, 2010-06-07 (the first ES RTH bar; the card's "config start 2010-06-01" names the window; L1's warm-up — the 252-session VIX median and the FOMC calendar — holds from the start). BA4 puts the date in the card copy's W8 sentence. |
| P7 | sound | reset at the year's first session start before any line decides; L2 `set_lots` at its next weekly decision (W4 keeps the open contract); L1 re-instantiated when its sub-ledger is 0, else deferred to the first later flat session start — a pre-FOMC window can straddle a year start only if a meeting falls on Jan 2–3, which the FOMC calendar does not do, so the deferral is a safe generality (the fixture exercises it with a synthetic Tuesday 2023-01-03 meeting). |
| P8 | sound as the literal rule; a note | σ̂ = 0 or undefined → the cap (the inverse-vol limit) — it cannot occur for either line before the lockbox (both trade inside any 2-year window from entry), so no behaviour is at stake; recorded so the owner sees the edge. |
| P9 | sound and required | G1 = "L1 alone (F2-000012 verbatim at its 4 lots)" is the card's text; no reset for a one-line book; `test_g1_reproduces_f2_standalone` is order-for-order; D4's PBO is scale-free, so G1 at 4 lots against the book's 36 is a fair null. |
| P10 | sound, with BA1 | roll legs pro rata by the lines' signed sub-positions with cost columns by absolute share (they sum to the engine's); L1 delta-one `realized_harvested = −gross` is the sign the judge's identity (implied − realized − hedge − spread = net) forces when implied and hedge are 0 — correct for the check, unreadable in the per-line table, so BA1 adds `net` / `gross` per line inside `by_line` (the judge reads only the four keys). |
| P11 | sound | 159 contracts from the undated listing (expiry after 2010-06-01); the four pre-2013-05-20 contracts stream and never trade; the null-print facts were read at T ≤ 2017-12-31 (the scan confirms, §5). |
| P12 | sound | rounding per module (L1 half-even on exact multiples, L2 half up); the book's own scaling half up ≥ 1; D11's grid gives whole numbers. |
| P13 | sound | L1 sees the VX daily-row events (09:00 ET, phase rth) under the book's config: F2's logic keys on ES bar labels in its 13:57–14:01 ET windows, a 08:59 label only advances `_new_session`; test (d) and the smokes (36 L1 orders in both CANDIDATE and G1 at the same instants and sides) agree. |
| P14 | sound | DIAG: entries and resets (dates, lines, lots); the shadow series stays on the instance and is read by synthetic tests only. |
| P15 | confirmed | §1. |

## 4. The design fact for the owner: what 36–39 ES lots for L1 means (no number tuned, nothing to change here)

Arithmetic from the smoke's printed fills: at the 2016 resets L1 traded **36 ES** at fill prices 2,012–2,098, i.e. a
notional of 36 × 50 USD × 2,012–2,098 = **3.6–3.8 million USD, about 3.6–3.8× the 1 M equity**, held for the one-day
pre-FOMC window (14:01 ET of d−1 to 13:59 ET of d) on each gated meeting; the 2017 reset set 39 lots (3.9× at the
same index level; the window's 2017 meetings were not gated, so 39 never traded in the smoke). In the registered run the
index is higher after 2017, so the same lots are more notional per equity; the lots themselves fall as σ̂ (in USD per
point × points) rises with the index level, which is what the formula does. Per event, a 1 % adverse move in the
window costs 3.6–3.9 % of equity; a 3 % move 11–12 %; a 5 % gap 18–20 % — one event. That is the sparse-line
concentration W3 names and accepts ("its risk is concentrated in ≈ 4 two-day windows a year by construction and is
accepted as such"): W2 gives every line the same annual budget (v·E = 50,000 USD of annual P&L sd), and for a line active
n days a year that budget sits entirely on those n days (sd per active day = 50,000 / √n: 12,500 USD at n 16, 17,700 at
n 8), which the inverse-vol formula then converts into a large notional on a calm-looking line. **Nothing in the card
was misapplied**: the lots are `max(4, round_half_up(50,000 / σ̂ × 4))` on L1's calendar-time σ̂ at 4 lots, exactly W2 +
W3; the smoke shows the rule doing what it says. **Will the cap bind?** 36 and 39 sit at 90–98 % of the declared cap
(40 = 10 × 4). The cap binds whenever the calendar-time σ̂ at 4 lots falls a further 10 % below its 2016 level; σ̂ is
expanding from the entry, so it moves slowly and only towards the realised event-day variance of L1's whole history —
a run of calm years lowers it, 2018–2020 raise it. By construction the cap is a live constraint in calm stretches, not
a formality; every clip is reported (P8). **How the judge reads it:** D2–D10 are computed on the book's net series
rescaled to 10 % annual vol, so the *absolute* lot count is scale-free there — what matters is L1's weight relative to
L2 (equal annual risk by W1/W2), and D9's in-market ES97.5 line (interface §9.30 item 10: the tail shape of the active
days) plus the DD ≤ 15 % line read the per-event concentration directly; D11 scales every lot by 0.25–4 (L1 up to
144–156 lots at 4×, caps ×4) and asks only that fills and positions scale, which ES liquidity makes trivial; D12 is per
line. **The question for the owner, not a change** (changing W2/W3 after seeing lots would be a new card): is "equal
annual risk for a line active ≈ 3 % of days" the intended object — a line that is flat 97 % of the time but carries
≈ 4–5× equity notional on its ≈ 8 event days a year — or should a future card budget the sparse line on its
active-day variance (W3's alternative, which the review of the design left to the owner)? Either way the registered
object is this one.

## 5. Rule-5(b) transcript scans — both FLAG, every flag a false positive under H2 (recorded for the owner's look)

Run on the frozen judge (`eval.rsi scan-transcript --split h1s1`): L2 module session (pickerel, 195 tool calls)
**FLAG n=18**; book package session (galeocerdo, 189 tool calls) **FLAG n=17**. Verdicts archived as
`docs/audits/gates/2026-11-22_L2-MODULE_scan_pickerel-23e2da2.json` and
`2026-11-23_BOOK-PACKAGE_scan_galeocerdo-467dadf.json`. Every flag was read: they are the scanner's h1s1 label-date
heuristic on dates written into configs (2013-05-20, 2025-06-30), the cards and rulings files (2015-04-06, the smoke
dates), synthetic test fixtures (2019-12..2023-07 and the engine test util's `2024-03-04T15:00:00Z` base, an existing
file), commit messages and worker_done texts, plus the book Implementer's two ad-hoc null-count checks of the early VX
contracts through `Store.as_of` at **T = 2013-05-19 and T = 2017-12-31 23:59:59 UTC** (metadata-style, inside the
explore cap, as ruling P11 states). No sealed path, no read of any date after 2017-12-31, no PnL / positions-value /
summary read in either session. Under H2 the gate is the full window by rule 5 and the Implementers' cap is
2017-12-31; both held.

## 6. Amendments to the book Implementer (through Spark, dispatch ctx_104a6f27f12f; branch only)

* **BA1** `attribution.py`: inside `by_line[<line>]` add `gross` and `net` (the line's delta-one gross and net from its
  sub-book; L2's from its own identity) so the per-line table reads; the four top-level keys unchanged; extend test (g).
* **BA2** `strategy.py`: at each session start, when no ES order of either line was submitted in the previous 3 ES
  bars, compare `ctx.position(ES)` (the engine's) with Σ sub-ledgers; on a difference append
  `DIAG[...]["desync"] = [{date, engine, ledgers}]` (dates and counts only; no correction). One synthetic test with a
  forced rejection (`max_abs_position` 1 for ES) showing the record; smokes print the count (expected 0).
* **BA3** Rebase onto master ≥ the merge of this review (the three handle-aware test guards); after INFRA-B-000014 is
  merged and the L2 module's A4 has landed, rebase again so the book's L2 copy is the switched one; suite line each
  time (expected 0 failed on a cp -rs mirror).
* **BA4** Card copy and PREREG nits: W8's L1 sentence carries "entry = the first decision instant, 2010-06-07 (P6)";
  PREREG `rules` says "P1–P15" (P15 exists); `expected_gates` keeps the N 7 / N 9 wording until the owner's (a) fixes
  `n_configs`.

## 7. The sequence to the prereg (what is still missing at each step)

Common path, in order: (1) INFRA-B-000014 (stickleback ddf98e3; suite 1724 passed; dev judge B rerun with
`--allow-unverified` pending) → Spark forwards → coordinator: frozen B gate, merge, merged-master suite, ADOPT —
*missing: the dev B lines, then my gate*. (2) L2 module A4 (switch to `ctx.instruments`; re-run the smoke equality) —
*missing: the code, after (1)*. (3) Book BA1–BA4 + the two rebases — *missing: the code; the second rebase waits on (2)*.
(4) The owner's purchase decision (B11; default: current snapshot, L2 flat after 2023-12-29; buying = INFRA-A ingest +
rebuild + adopt before the prereg) — *missing: the answer*. (5) The coordinator registers: `prereg_strategy.sh` on the
book worktree (root `CANDIDATE.yaml` ✓, PREREG draft ✓ with `snapshot_id` ✓, needs the worktree's gitignored
`TRIAL_LEDGER.jsonl` symlink and the two-commits-before-numbers order: package + card commit ✓, then the payload commit
pinning `code_sha` / `config_hash` / `tree_sha256` / `files_sha256`) → ledger prereg seq → (6) the frozen D gate on
rsi-v4-h2.1 (`--component D` on the book worktree; expect hours: the L2 feature through ctx costs ≈ 0.3 s per session
over ≈ 3,800 sessions per engine run, and D runs several engine runs; the box must be idle).

**Ruling (a) granted:** before (5): COMP-L2 on the L2 branch with the 2013–2017 screen config (brief in
`2026-11-22-l2-line-module-brief.md` §3 + A3; STOP binding — a STOP kills L2 and, with L1 killed standalone, nothing
registers and the package is shelved) → the L2 card's §K filled with the verdicts → the book's PREREG: `n_configs` 3
(CANDIDATE, G1, the screened L2 at full weight), N_raw 5 → 8, `transitional_rule` replaced by the screen record.
*Missing: the ruling; the COMP-L2 dispatch; its scan.*
**Ruling (a) refused or unanswered when (1)–(4) are done:** the transitional route as drafted: `n_configs` 2 (N 7);
the L2 card's §K header and the book card's PENDING paragraph amended to "unrun; reported from the scored run only,
after the gate, under R7"; the PREREG's `transitional_rule` text as the draft has it. *Missing: nothing but the
amendment text (BA4 can carry it once Spark confirms the route).* After the prereg (a) is moot for BOOK-000001.
