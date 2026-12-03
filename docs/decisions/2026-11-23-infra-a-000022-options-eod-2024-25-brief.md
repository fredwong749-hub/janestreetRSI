# INFRA-A-000022 — the 2024-01..2025-06 leg of `options_eod` from the DiscountOptionData "Bundled 2020-2025" EOD chains (brief, NOT executed until the owner buys and Spark confirms)

Coordinator (worker paddlefish), 2026-11-23. Trigger: COMP-L2 passed (ledger notes 250/251); the owner is being asked whether
to buy the 149 USD bundle (06-DATA recommendation 1, approved in principle 2026-11-21 under H2 ruling 10, not bought). This
brief exists so the ingest can start the hour the owner says yes; nothing here runs before that. If the owner says no, the
book registers on snapshot 0cd7bc2c… with L2 flat after 2023-12-29 (W8) and this brief is parked.

## What the owner does first (human steps; the coordinator cannot)

1. Buy and download the bundle (one-time, files kept). The vendor delivers the whole 2020-01..2025-xx range in one set of
   files.
2. **Split at the cutoff.** The player side gets only rows with quote date ≤ **2025-06-30** (`~/quant/data/raw/CUTOFF.json`
   `cutoff_utc 2025-06-30 23:59:59+00:00`). Stage them under `~/quant/data/raw/discountoptiondata/` (0444, like every raw
   source) with `SHA256SUMS` (every delivered file), `PROVENANCE.md` (order id, date, licence, layout, header), and a
   `CUTOFF_ENTRY.json` side entry (rows_kept / rows_dropped by the cutoff, the sha256 rule) for the later merge into the root
   `CUTOFF.json` / `SHA256SUMS`, exactly as `optionsdx/` was staged (its `CUTOFF_ENTRY.json`, `STAGING_REPORT.json`,
   `PROVENANCE.md` are the templates). Rows after the cutoff never enter the player tree: the owner stages them through the
   judge's lockbox build (`docs/infra/store.md` "HARNESS_LOCKBOX_BUILD=1 …", as the OPRA pull was), at any time before the
   one-shot D8.
3. Tell Spark the staging path, the file list and whether Greeks are included; Spark dispatches the Implementer from the
   fenced brief below. The coordinator pre-registers INFRA-A-000022 (INFRA-A family, not in N) at dispatch.

## The brief (fenced, for dispatch after the owner's yes)

```
Task INFRA-A-000022 (ETL; INFRA-A family, logged, not in N). Run run_e17ea14a45fa. Opus worker, fresh worktree of
~/quant/quant-vol-rsi (branch infra-a-dod-2024-25 from master >= <sha Spark names>), canonical mirrored as cero's (cp -rs).
No network, no spending, no sudo except the DEV judge through the dev clone (`cd ~/quant/harness-eval-dev && uv run
--frozen --no-sync python -m eval.run --component A --workspace <your worktree> --allow-unverified --parallel 1 --json
<scratch>/a_dev.json`); never the frozen wrapper (that is the coordinator's gate). ~/quant/data/raw is READ-ONLY (0444):
you read the staged files, you never edit, rename or add anything there. One logical change. Commit as INFRA-A-000022.
worker_done / ask as usual; a blocker is an `ask` (e.g. a vendor header that does not match PROVENANCE.md).

## HARD RULES
- You ingest rows; you compute NO feature value, NO signal, NO PnL and no statistic of any strategy on the new leg
  (2024-01..2025-06 is the decide / gate block of every registered or pending candidate; the ETL may read it, an analysis
  may not). The only numbers you print are row counts, quarantine counts, reconciliation agreement rates on the overlap,
  A-rubric lines and timings.
- The source stays inside the cutoff: assert at parse time that no row's quote date is after 2025-06-30 and refuse the
  file otherwise (a staging error is an `ask`, not a filter).
- features/registry.yaml, src/features, src/backtest, src/strategies: untouched. The registered feature
  vx_fwdvar_dev_second reads options_eod through the runtime by id prefix; it needs no change (SPX / SPXW ids keep the
  options_daily scheme).

## THE CHANGE (src/etl/ingest.py, one new Source + its reader; docs/infra/store.md; DATA.md; CHANGELOG)
- Source id `discountoptiondata.options_eod`, table `options_eod`, raw glob `discountoptiondata/<as staged>`,
  extra_files = the vendor README / licence / PROVENANCE.md, kind ASSUMED, latency rule = the options_eod convention
  (`event_time` = quote date 00:00 UTC, `available_ts = event_time + 86,400 s + 1 s`, ASSUMED: the bundle was compiled
  after every quote date), the same note form as `optionsdx.options_eod`.
- Roots: the vendor root column decides SPX / SPXW / VIX / VIXW (`root_inferred = false`; the OptionsDX calendar
  inference is NOT used here); every other symbol in the bundle (SPY, XSP, VXX, …) is skipped and counted, not stored.
  instrument_id `SPXO.<SPX|SPXW>.<expiry YYYY-MM-DD>.<C|P>.<strike as shortest decimal>` and `VIXO.<VIX|VIXW>....`
  (schema.py options_eod id rule); settlement_time SPX AM / SPXW PM / VIX, VIXW AM; style E.
- Columns: bid, ask, bid_size, ask_size, volume, **open_interest** (new, non-null where the vendor has it), close = the
  vendor last (> 0 else null) stored as a flat OHLC row (the close-only convention; A6 rejects partial-null OHLC),
  underlying_close, iv / greeks if the delivered variant carries them (vendor units converted to the stored units
  exactly as the OptionsDX reader documents: theta × 365, vega and rho × 100; else null), last_trade_date if present.
  Quarantine reasons = the OptionsDX list (unparsable_row, non_session_quote_date, nonpositive_strike,
  expiry_before_quote, negative_price, negative_size, negative_volume, crossed_quote, null_last_with_volume,
  duplicate_contract_row) + `unknown_root`; a side with bid, ask and last all blank / 0 is an empty side, not a row.
- OVERLAP RULE (the existing one, extended): a (root, session) pair held by `historicaldata.options_eod` (2022-07-01 ..
  2022-12-30) or by `optionsdx.options_eod` (2010-01-04 .. 2023-12-29) is NOT written from this source; those rows are
  reconciled instead (join on session, expiry, cp, strike; agreement rates for bid, ask, sizes, last, volume,
  underlying, and open_interest vs historicaldata.net where it has OI) and the rates go into the manifest note as
  `overlap_reconciliation`. So the rows WRITTEN are 2024-01-02 .. 2025-06-30 only (plus nothing else: optionsdx is
  gapless), and the 2020-2023 part of the bundle is a four-year reconciliation sample of the vendor against the chains
  the registered feature already uses — report the agreement rates by year; do not "fix" either source.
- source_seq: a documented rule (file ordinal × 10^9 + row ordinal × 2 + side), as the OptionsDX one.
- Partitioning as the table has it (`series=<root>.<YYYY-MM of expiry>/year=<YYYY of quote date>`).
- docs/infra/store.md: the source paragraph (layout, root column, overlap, OI, limitations); DATA.md: the raw row;
  CHANGELOG line; the manifest `sources` entry carries the reader report as the OptionsDX one does.

## TESTS FIRST (tests/test_etl_discountoptiondata.py, synthetic vendor files)
a. parser goldens: a 6-row synthetic file -> the expected options_eod rows (ids, roots from the column, sides, sizes,
   OI, flat OHLC from last, nulls), each quarantine reason once, an unknown symbol skipped, the cutoff assertion
   (a row dated 2025-07-01 refuses the file).
b. overlap: a synthetic optionsdx-held session is withheld and reconciled; a session after 2023-12-29 is written.
c. point in time: available_ts = quote date + 86,401 s on every row; Store.as_of at 2024-01-02 00:00:00 UTC returns no
   2024-01-02 row, at 2024-01-03 00:00:02 UTC it does.
d. the A-rubric expectations: A6 (no partial-null OHLC), A3/A5 table-name rules, A13 latency record (REAL/ASSUMED with
   p50/p90/p99/max), the registry untouched (tests/test_features.py set unchanged).

## BUILD AND VERIFY
1. `uv run python -m src.etl.ingest --out <scratch>/canonical --snapshots <scratch>/snapshots` (a scratch rebuild first,
   A11 style; report rows written per root per year for 2024-2025, quarantine counts, wall time), then the worktree rebuild
   `uv run python -m src.etl.ingest --rebuild` (new snapshot id; say it).
2. The dev judge A on the worktree (command above): expect 14/14 except the known dev quirks (a lone A5 ERROR is transient:
   re-run once; A14 must stay under its 900 s cap — if the new leg pushes A12/A14 over it, sample as INFRA-A-000020 did
   and say so). Paste the A lines.
3. Full player suite in the background (summary line + wall; --extra ml if the env needs it).
4. Delivery: tests commit, reader commit, docs commit; no merge. worker_done: rows written by root and year, quarantine
   by reason, the overlap agreement rates by year, the new snapshot id, the A lines, the suite line, every ruling you
   had to make (vendor header, units, root column values, OI semantics).
```

## After delivery (the coordinator)

Frozen A gate through the wrapper on the worktree (one heavy job) → merge → master rebuild (`--rebuild`; new snapshot id)
→ merged-master suite → ADOPT with `canonical_rebuilt: true` → the book branch rebases, the PREREG's `snapshot_id` and
`data_window` are updated by the book Implementer (L2 runs to 2025-06-30 by W8), the registration follows. The lockbox leg
(2025-07-01 ..) is the owner's judge-side staging and may follow the prereg at any time before D8.

## Staging protocol — the owner only buys, downloads and names the folder (added 2026-11-23 at Spark's request)

**Precedent allows a worker to do the split and the public staging; the lockbox part still needs the owner's one sudo
line.** DATA-SCOUT-001 (2026-11-15, merged 7bff965, ledger note 176) was a dispatched worker that staged eight sources
under `~/quant/data/raw/` as public cuts ≤ 2025-06-30, each with `PROVENANCE.md`, `SHA256SUMS` and `CUTOFF_ENTRY.json`,
and merged the side entries into the root `CUTOFF.json` / `SHA256SUMS` with a backup under `raw/_backup/<stamp>/` (the
coordinator spot-checked 40 sums). The OPRA pull (2026-11-12/13) set the lockbox convention: the public files were staged
in `raw/databento/` by the session, the full-history files were parked in **`~/quant/data/incoming/<source>/`**, and the
owner ran one script (`sudo bash ~/quant/harness-eval-dev/scripts/human_sudo_steps_2026-11-13.sh`) whose step 1 moves
`incoming/*` into `~/quant/harness-eval/lockbox/raw_full/` (judge-owned, 700/400) and appends its `SHA256SUMS` lines.
Nothing in the rules requires a human for the split itself: the ingest already enforces the cutoff on every raw file
(`cutoff_used`, `rows_dropped_after_cutoff` in each manifest), the public-cut convention of `raw/` is a staging rule,
and a mechanical filter that discards rows by date and prints nothing of them is what the 2026-11-10 session did for
the Cboe files (`rows_dropped` in `CUTOFF.json`). The lockbox move is root/judge-only by construction (the lockbox
directory is `judge` 0700), so it stays the owner's.

**The owner's steps, complete:** (1) buy; (2) download the bundle and tell Spark the folder's path on the Windows
side (e.g. `C:\Users\<user>\Downloads\<folder>`; nothing to rename, nothing to unzip); (3) later, after INFRA-A-000022
is adopted and before the one-shot D8, run one line in a real terminal:
`sudo bash ~/quant/harness-eval-dev/scripts/human_sudo_steps_<date>_discountoptiondata.sh` — the coordinator writes it
at adoption (precedent: the 2026-11-13 script, same shape), it prints what it moved, the `SHA256SUMS` lines it added, the
lockbox build's summary line and the public-prefix check, and asks before the build. Nothing else is asked of the owner.

**The staging task (STAGE-DOD-001, fenced; dispatched by Spark the hour the owner names the folder; precedes
INFRA-A-000022, which reads the staged public cut):**

```
Task STAGE-DOD-001 (raw staging of the DiscountOptionData "Bundled 2020-2025" bundle; no trial, no N; ledger note by the
coordinator at merge). Run run_e17ea14a45fa. Opus worker, fresh worktree of ~/quant/quant-vol-rsi (branch stage-dod from
master >= <sha Spark names>), precedent DATA-SCOUT-001 (research/2026-11-15-data-scout/INGEST-PLAN.md, REPORT.md). No
network, no spending, no sudo, no judge command. Commit as STAGE-DOD-001.

## HARD RULES (iron rule 5: the lockbox does not exist for the player)
- The vendor files extend past the cutoff 2025-06-30 23:59:59 UTC. You never display, print, log, grep, head, cat,
  open in an editor, sample or summarise ANY row of them; you never print a date later than 2025-06-30 (not even the
  vendor's last date). The only facts about the post-cutoff part you may emit are: the number of rows dropped per
  file, and the sha256 of each full vendor file. Everything you print or commit is counts, hashes, file names, sizes
  and the header line.
- One script does the whole job (docs/knowledge/data/stage_discountoptiondata.py, committed BEFORE it runs on the
  vendor files, with its own synthetic test); you do not improvise at the shell on the vendor files. The script is
  streaming (CSV row by row or chunked parquet), never loads a whole file into a printed frame.
- Writes: ONLY (a) ~/quant/data/raw/discountoptiondata/ (new; the public cut, 0444 files), (b)
  ~/quant/data/incoming/discountoptiondata/ (new; the UNCHANGED vendor files, copied byte for byte, plus their
  SHA256SUMS; this is the lockbox hand-over the owner's sudo line moves), (c) the root ~/quant/data/raw/CUTOFF.json
  and SHA256SUMS (merge of the side entry, with a backup copy under raw/_backup/<UTC stamp>/ first, as DATA-SCOUT-001),
  (d) your branch (script, test, report, DATA.md row). No other raw file is touched; no canonical build; no ingest.
- If the vendor header does not carry an unambiguous quote-date column (name candidates: quote_date, date, QUOTE_DATE,
  trade_date, as_of; exactly one must match) or a root/symbol column, STOP and `ask` with the header line only.

## WHAT THE SCRIPT DOES (per vendor file, in name order)
1. sha256 of the full vendor file (the CUTOFF_ENTRY `sha256_full`); byte-for-byte copy into incoming/discountoptiondata/
   (same relative name) and a line in incoming/discountoptiondata/SHA256SUMS.
2. Header: read once, print once (names only). Determine the quote-date column by the candidate list; parse dates
   strictly (ISO or the vendor's one documented format; a row that does not parse is counted as unparsable and KEPT
   OUT of the public cut, never printed).
3. Split: rows with quote date <= 2025-06-30 are written, unchanged and in their original order, with the original
   header, to raw/discountoptiondata/<same relative name> (same format and compression as the vendor file: CSV stays
   CSV, parquet stays parquet, gzip stays gzip); rows after the cutoff are counted and discarded. A file with no
   public row is not written (counted). Files are set 0444 when complete.
4. Counts printed per file: rows_total, rows_kept, rows_dropped_after_cutoff, rows_unparsable, bytes_in, bytes_out,
   sha256 of the written public file; per symbol/root over the PUBLIC part only: rows by year (2020..2025 keys only);
   the set of distinct symbols seen in the public part (names only, no values).
5. Side files under raw/discountoptiondata/: SHA256SUMS (every public file, paths relative to ~/quant/data/raw);
   PROVENANCE.md (vendor, product, order id and date as the owner reports them, licence, the folder as downloaded, the
   layout, the header, the split rule and this script's commit); CUTOFF_ENTRY.json in the optionsdx form
   (sha256_full_rule, rows_kept, rows_dropped, public_file glob, added-by line). Then the root merge: backup raw/CUTOFF.json
   and raw/SHA256SUMS to raw/_backup/<stamp>/, append the SHA256SUMS lines, add the source entry under CUTOFF.json
   "sources" and a dated line under "notes", restore 0444.
6. Report research/2026-11-23-stage-dod/REPORT.md: the tables of 4, the side files, the incoming listing (names, sizes,
   hashes), the exact command run, wall time. DATA.md gains the raw row (layout, columns, limits, "public cut <= 2025-06-30;
   full files in incoming/ pending the owner's lockbox step").

## TESTS FIRST (tests/test_stage_discountoptiondata.py): a synthetic 3-file vendor folder (CSV + gzip CSV; rows across
2025-06-29..2025-07-02; an unparsable date; two symbols) -> the public files hold exactly the <= cutoff rows byte-identical
to the input lines, the counts are right, the incoming copy is byte-identical to the source, 0444 is set, the side files
have the right keys, the root merge is idempotent (a second run changes nothing and says so).

worker_done: the per-file count table, the symbol set, the side file paths, the incoming listing, the root CUTOFF.json /
SHA256SUMS line counts before and after, the backup path, commits. Nothing else.
```

**What the transcript scan must cover (rule 5(b), run by the coordinator on the staging session):** every tool input
of the session — no `head`, `cat`, `less`, `grep`, `python -c` or notebook line touching a vendor file outside the
committed script; no date string after 2025-06-30 anywhere in a command or a written file (the scan's label-date flags
are read one by one; a post-cutoff date is a breach, a 2025-06-30 cutoff constant is not); and the worker's printed
outputs (the REPORT, worker_done) carry counts, hashes and names only. The coordinator also spot-checks the sums
(`sha256sum -c` on a sample of the SHA256SUMS lines) before INFRA-A-000022 is dispatched, as DATA-SCOUT-001 was checked.

**The owner's later sudo script (written by the coordinator at adoption; shown here so its shape is known; it asks
before the build):** step 1 `mv ~/quant/data/incoming/discountoptiondata ~/quant/harness-eval/lockbox/raw_full/` and
append its `SHA256SUMS` lines to `raw_full/SHA256SUMS`, `chown -R judge:judge`, dirs 700, files 400 (the 2026-11-13
script's step 1 verbatim); step 2 the lockbox build from the judge's checkout at the adopted commit
(`HARNESS_LOCKBOX_BUILD=1 uv run python -m src.etl.ingest --raw ~/quant/harness-eval/lockbox/raw_full --out
~/quant/harness-eval/lockbox/canonical --snapshots ~/quant/harness-eval/lockbox/snapshots --lockbox-cutoff <last
lockbox session>`), then `scripts/verify_public_prefix.py` against the player's canonical; it prints the moved file
names and sizes, the `SHA256SUMS` lines added, the build's manifest id and row counts, and the prefix check's verdict
— never a row. Any time before D8; nothing else waits on it.
