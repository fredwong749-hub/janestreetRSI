# System dashboard — backend (`dashboard/api`)

FastAPI + pydantic v2 backend of the system dashboard (task DASH-API-001). It shows the whole player system — data
warehouse, ETL, research forest, engine runs, judge gates, OMS, PnL, ledger — and writes nothing except its own
run/job registry and OMS paper-session audit files. The frontend (`dashboard/web/`, DASH-WEB-001) uses TypeScript types
generated from this API's `openapi.json` and was integrated against the real API and data in DASH-INT-001 (mismatch
list: `dashboard/web/README.md` "Integration with the real API").

**Contract:** `research/2026-11-15-dashboard/DESIGN.md` §4 (binding) → generated schema
`dashboard/api/openapi.json` (committed; `dashboard/tests/test_contract.py` fails when it is stale).
Design rationale: `research/2026-11-15-dashboard/R-Peer-003-jane-street-internal-tools.md`.

## Run

```sh
uv sync --extra dashboard                          # optional dependency group 'dashboard' in pyproject.toml
uv run uvicorn dashboard.api.main:app --port 8765  # API at http://127.0.0.1:8765/api/* , schema at /openapi.json and /api/openapi.json
uv run python -m dashboard.api.export_openapi      # regenerate dashboard/api/openapi.json after a model/route change (--check to verify)
uv run python -m dashboard.api.seed                # seed the run registry: the 3 toy strategies, seed 1, origin "seed"
uv run pytest -q dashboard/tests -p no:cacheprovider
```

### Production: one process, API + built UI on 8765

```sh
uv sync --extra dashboard && (cd dashboard/web && npm ci && npm run build)   # once, and after UI changes
uv run uvicorn dashboard.api.main:app --port 8765                            # http://127.0.0.1:8765/
```

The API mounts `dashboard/web/dist` at `/` when it exists at startup (restart after the first build; later rebuilds
are picked up on reload because `index.html` is served `no-cache`). Client-side routes work on refresh / deep link
(`/research/F3-000012`, `/backtest/runs/<id>`): `dashboard/api/spa.py` falls back to `index.html` for extension-less
paths outside `/api`; unknown `/api/*` paths and missing assets stay 404 with the contract error body.

### Development: two processes (HMR)

```sh
uv run uvicorn dashboard.api.main:app --port 8765     # shell 1
cd dashboard/web && npm run dev                       # shell 2: http://localhost:5173, /api proxied to 8765
cd dashboard/web && npm run dev:mock                  # or: no backend, msw mocks (MOCK DATA badge)
```

After a model/route change: `uv run python -m dashboard.api.export_openapi` then `cd dashboard/web && npm run
gen:types` (the UI's types are generated from `openapi.json`; `npm run build` reports every mismatch, and
`src/api/openapi.test.ts` fails when `openapi.d.ts` is stale).

Ports: API **8765**; dev UI 5173. The Orca hub (8901) is unrelated. No network at runtime.

Measured on this machine (DASH-INT-001, production build, real data, browser Performance API): every §3 route paints
its data within 60–330 ms of navigation; heavy endpoints server-side: `/api/data/snapshots` 275 ms (12 manifests,
disk-cached summaries), `/api/data/snapshots/diff` 1.2 s, `/api/etl/quarantine/rows?limit=2000` 120–190 ms,
`/api/backtest/runs/<id>/fills?limit=5000` 80–100 ms (1.4 MB), `/api/data/tables/options_eod/instruments` (728,928
ids, search) ≤ 60 ms, `POST …/bars_1m/as_of` ES.c.0 1000 rows ≈ 1.0 s, `POST …/options_eod/as_of` 3.9 s on the first
query (the Store indexes the series table once) then ~10 ms.

Environment (all optional; see `dashboard/api/settings.py`): `DASH_DATA_ROOT` (dir with `canonical/`, `snapshots/`,
`quarantine/`), `DASH_LEDGER`, `DASH_RAW_ROOT` (default `~/quant/data/raw`, only `CUTOFF.json` / `SHA256SUMS` are read),
`DASH_VAR` (default `dashboard/var`), `DASH_STORE_CACHE_MB` (Store slice cache, default 1024), `DASH_MAX_JOBS`
(concurrent engine subprocesses, default 2). **A worktree has an empty `data/canonical` and no ledger**, so by default
the data root and `TRIAL_LEDGER.jsonl` fall back to the main checkout `~/quant/quant-vol-rsi` (the research scripts'
rule), and engine subprocesses get `EVAL_WS=<main checkout>`.

## Layout

```
dashboard/
  api/        main.py (app, error handlers), settings.py, models.py (pydantic = the contract), services.py,
              registry.py (sqlite runs/jobs), jobs.py (subprocess runner), seed.py, export_openapi.py, openapi.json
    adapters/ store, manifests, quarantine, recon, knowledge, ledger, gates, configs, engine, runs, oms
    parsers/  knowledge.py (killed records, hypothesis cards, K-line tables, status)
    routers/  overview, data, etl, research, backtest, oms, pnl, ledger, jobs, meta
  catalog/    models.yaml (curated heat-map lines, every number cites its file), pipeline.yaml (ETL DAG),
              oms_contract.yaml (CANDIDATE.yaml / prereg fields from rubric_d_player_interface.md §1, §5)
  tests/      pytest (fake manifests + tiny quarantine parquet; real repo files for knowledge/gates/engine)
  var/        runtime, git-ignored: registry.sqlite, jobs/<id>.log, runs/<run_id>/, oms/<session>/audit.jsonl,
              manifest_summaries.json (list cache)
```

## Data flow (what each page reads)

| page | endpoints | reads |
|---|---|---|
| Overview | `/api/overview`, `/api/health` | newest manifest (compact), knowledge forest, ledger (verify), newest full A–D gate JSON, job registry |
| Warehouse | `/api/data/*` | manifest (tables, instruments, rows, files per instrument-year, sources/delays); `src.data.schema.TABLES`; **`Store.as_of`** for the as-of panel and per-year coverage rows; `~/quant/data/raw/CUTOFF.json` |
| ETL | `/api/etl/*` | `catalog/pipeline.yaml` + manifest source rows; manifest quarantine summary + `data/quarantine/quarantine.parquet` (pyarrow filters; it lives outside `data/canonical`); rule texts from `src.etl.ingest`; `explained_gaps`; `<snapshot>.recon.json`; build history from ledger `adopt` payloads + `docs/audits/gates/*rebuild*.log` |
| Research | `/api/research/*` | `docs/knowledge/F*/` (cards, debates, killed, `scripts/*_out.md`), `catalog/models.yaml`, `features/registry.yaml`, `research/*/R-*.md` |
| Backtest | `/api/backtest/*` | `configs/*.yaml` (+ sha256, git history), `src.strategies.<dir>.strategy` (CANDIDATE / GRID), run registry + the engine's own artifacts under `dashboard/var/runs/`, `docs/audits/gates/*.json` |
| Execution | `/api/oms/*` | `src.oms` (state machine table, FIX tags, risk-check table, exec algos), `configs/risk.yaml`, `catalog/oms_contract.yaml`, in-process `WiredOms` paper sessions |
| PnL | `/api/pnl/*` | run artifacts (`pnl_daily`, `fills`) ; D2/D5/D6/D9/D10 metrics of a gate JSON |
| Ledger | `/api/ledger*` | `TRIAL_LEDGER.jsonl` (read-only; chain verified with the judge's canonicalisation, reimplemented) |
| Jobs | `/api/jobs*` | job registry + log files (SSE tail) |

Rules kept: fact rows only through `Store.as_of` (no parquet reader points at `data/canonical`; test-enforced);
the 84 MB manifest is parsed once in a background thread (503 `{error}` until ready); nothing under `src/` imports
`dashboard/` (test-enforced); no edits under src/, configs/, data/, docs/knowledge/, docs/audits/, the ledger.

## Honesty banners (`GET /api/overview` → `banners`, computed per request)

1. **All PnL is UNVALIDATED (player side)** — with the newest full frozen audit's A/B/C/D pass counts.
2. **N hypotheses closed of M in the knowledge forest; S scored trials, N = S** — closed/alive/held/blocked from the
   forest + catalog; S = strategy (F1–F4) pre-registrations in the ledger that have a `gate` record (0 today).
3. **No model has passed Gate 0** — unless a F1–F4 ledger `gate` record says it passed.
4. **Toy strategies are the only engine runs** — from the run registry (DESIGN §1.8 lists this as its own item).

`/api/research/ranking` and `/api/pnl/*` carry their own banner; every run row carries `label: "UNVALIDATED"`.

## Endpoint notes (decisions within the contract)

- `POST /api/data/tables/{name}/as_of`: ≤ 20 instruments, `limit` ≤ 5000 (default 1000), instruments must be in the
  manifest. Without `start` the **last** `limit` rows visible at T are returned (latest facts); with `start` the
  first `limit` from it. Adds `total_rows`.
- `coverage`: years and files per year from the manifest file list (series tables: the instrument's series
  partition); rows per year through `Store.as_of` for instruments up to 2 M rows, else `rows: null`
  (`rows_source` says which).
- `snapshots`: oldest first (the order of `Store.snapshots()`); summaries are disk-cached by (name, size, mtime).
- Runs: `uv run --no-sync python -m src.backtest.event_driven --strategy S --config C --seed N --snapshot <newest>
  --out dashboard/var/runs/<run_id>`; `sharpe_annual = mean/std(ddof 1)·√252` of `pnl_daily`; `max_drawdown` is in
  USD of cumulative PnL (≤ 0). Queue: 2 concurrent runs; restart marks orphaned `running` jobs failed.
- OMS sessions: `WiredOms.build` + `SimExchangeLink`, trading enabled with an in-process deploy-gate ticket for build
  `dashboard-sim-<id>`. The sim venue never fills on its own, so the dashboard fills on submit: MARKET in full at the
  session reference price, LIMIT at its limit if it crosses the reference, else it rests. Reference prices are
  synthetic (default ES 4000, VX 20 — the player's OMS tests' values), never market data. `kill` = gateway
  `cancel_all` + a `KILL_SWITCH:dashboard` halt. Sessions live in memory; after a restart they are listed as
  `archived` (audit file + verify still served; order entry 409).
- Additions beyond §4 (all optional fields): `manifest_ready`, `hypotheses.total/killed`, `files.debates`,
  `catalog`, `KLine.source`, `Heatmap.thresholds`, `RunSummary.job_id/wall_s/error/label`, `JobInfo.returncode`,
  `MLInfo.note`, `OmsModel.state_names/event_names`, `OmsCandidate.prereg_fields`, `SessionInfo.ref_prices`.

## Known limits

- K-line parsing of debate / `_out.md` tables is best effort (statistic inferred from the text; unparsable cells keep
  `value: null` + `text`). The heat map uses the curated `catalog/models.yaml`, not the parser.
- `catalog/models.yaml` is hand-curated: numbers are copied from killed cards / debate tables (each block cites its
  file) and must be updated by hand when a card changes. `post2016` holds each card's post-publication sample
  (2014-25, 2016-23, 2017-23 …; `labels` gives the exact one).
- `/api/research/ml` is empty: no F4 card exists.
- `/api/research/volagent` (VOL-ML-001) serves `research/2026-11-15-vol-agent/heatmap.json` + `manifest.json`: the EXPLORATION
  heat map in the existing `Heatmap` shape (value = mean OOS net Sharpe over 5 CPCV paths, verdict glyph PASS iff SR >= 0.5
  on the 1x columns), a per-path map, the unconditional baselines, PBO / DSR / MinBTL and the run summary; `available:
  false` when the files are absent.
- A query on a series-partitioned table (`options_eod`, `options_daily`, `options_quotes_marks`) makes the Store
  index the whole table's instrument ids once (tens of seconds, a few hundred MB).
- Adding the `dashboard` group changed `pyproject.toml` and `uv.lock`, which are inputs of `ingest.code_sha`: the next
  canonical rebuild will get a new `code_sha` / `snapshot_id` even with byte-identical data.
- SSE streams poll (jobs 0.5 s, OMS 0.25 s); fine for one user on this machine.
