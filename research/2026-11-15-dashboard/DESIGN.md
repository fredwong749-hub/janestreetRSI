# System dashboard — design and API contract (coordinator, 2026-11-15)

Requested by the user 2026-11-15: a complete front-end + back-end web app that shows the whole system — data warehouse
(data types, ETL pipeline, cleaned data), modelling pages (research results, which model is best via a heat map), the
backtest engine with its full history, execution engine (strategy management, OMS), PnL — "按照 Jane Street 的做法".
Sources for the design principles: `R-Peer-003-jane-street-internal-tools.md` (same directory). Inventory of what exists:
the coordinator's read-only survey of 2026-11-15 (summarised in §2). No spending; everything runs on this machine.

## 1. Principles carried over (each traceable to R-Peer-003)

1. **One access layer.** The backend reads tables only through `src/data/store.py` (`Store.as_of`, `Store.tables`,
   `Store.instruments`, `Store.snapshots`) and the snapshot manifests / recon JSON. It never opens `data/canonical`
   parquet files directly (judge B3 scans `src/`; the dashboard lives outside `src/` but follows the same rule).
2. **Everything is logged, nothing is edited.** The ledger, gate JSONs and OMS audit chain are displayed as they are;
   the dashboard appends only to its own run/job registry.
3. **Point in time is visible.** Every table page shows the nine contract columns, the as-of rule, the source delay
   (REAL/ASSUMED) and lets the user query `as_of(T)`.
4. **Positions and PnL are derived from fills**, never typed in: the PnL pages compute from the engine's `fills` /
   `settlements` / `pnl_daily` artifacts and the OMS `PositionKeeper`.
5. **Typed contract shared by both sides.** FastAPI + pydantic models → `openapi.json` committed → TypeScript types
   generated (`openapi-typescript`). The contract in §4 is the source of truth for both workers.
6. **Dense, keyboard-first, live.** Virtualized tables (render rows in view), `j/k` row focus, `/` filter, `g` + letter
   page jumps, SSE streams for running jobs, explicit loading / empty / error states, light + dark from one palette.
7. **Charts follow the dataviz method** (`~/quant/refs/dataviz-skill/`): form first, color by job, validated palette,
   one axis, legend + selective labels, tooltips, dark mode selected not flipped. Heat map = diverging or sequential by
   the cell's job; status colors reserved.
8. **Honesty banners.** The UI must say, where relevant: all PnL is UNVALIDATED (player side); 29 hypotheses closed,
   0 scored trials, N = 0; no model has passed Gate 0; toy strategies are the only engine runs.

## 2. What exists (facts the implementation relies on)

- Player repo `~/quant/quant-vol-rsi`, Python 3.12, uv; `src/data/schema.py` (13 tables, 9 contract columns, `TABLES`
  registry), `src/data/store.py` (`Store(root, snapshots_dir, cache_mb)`; `as_of(T, instruments, fields, table=)`),
  `data/snapshots/<id>.json` (84 MB for the newest — parse once, cache in memory, never per request) and
  `<id>.recon.json`, `data/quarantine/quarantine.parquet` (1.22 M rows, columns listed in the inventory),
  `src/etl/ingest.py` (stages: verify_raw → readers → split_quarantine → stamp_session_phase → write_partitions →
  write_quarantine → build_manifest → lockbox_guard; `SourceSpec` registry; quarantine reason lists), `src/validate/*`.
- Research: `docs/knowledge/F{1,2,3}/` — `hypothesis_<id>.md` (8 bold-labelled fields + K-rule table),
  `debate_<date>_<id>.md` (R1/R2/R3, "Rule table", K tables), `killed/<id>.md` (key: value text with multi-line
  values; keys id, title, killed_on, killed_by, cause, evidence, trials_spent, nearest_alive, do_not_retry_unless,
  votes, bound_on_successors, reusable_evidence), `scripts/*_out.md`; `research/<sweep>/README.md` pool tables and
  `R-*.md` notes (header keys note_id, claim, source, grade, relevance, usable_as); `features/registry.yaml`.
- Engine: `src/backtest/event_driven.py` (`run(...)`, `Result.write(out)` → fills/pnl_daily/positions/orders/settlements
  parquet + summary.json; CLI `python -m src.backtest.event_driven --strategy --config --seed --out`), ENGINE_VERSION
  1.3.0, `configs/costs.yaml` (costs-1.3.0; 1.4.0 in progress by INFRA-B-000010), `configs/risk.yaml`, strategies
  `src/strategies/{toy_fixed,toy_mixed,infra_d_toy}` (STRATEGY/CANDIDATE/GRID), stats in `src/backtest/stats/`.
- OMS: `src/oms/{types,state_machine,risk_gateway,audit,replay,recovery,recon,position_keeper,exec_algos,kill_switch,
  deploy_gate,alerts,wiring}.py`; `transition_triples()` is the lifecycle table; `RiskGateway` check names;
  `SimVenue` + `WiredOms` allow a local simulated session; audit = hash-chained JSONL.
- Judge: `~/quant/harness-eval` (frozen, read-only) rubrics A–D yaml; gate JSONs in `docs/audits/gates/*.json`
  (components → items with status/detail/metrics/elapsed_s/peak_rss_mb); `TRIAL_LEDGER.jsonl` (kinds genesis, prereg,
  gate, adopt, rollback, lockbox, audit, note; hash chain).
- No run registry exists; no web code exists; the Orca hub (port 8901) is unrelated.

## 3. Information architecture (routes)

| route | page | content |
|---|---|---|
| `/` | Overview | system map (raw → ETL → canonical → features → research → engine → judge gates → OMS) with live tiles: snapshot id, tables/rows, quarantine rows, sources REAL/ASSUMED, hypotheses closed / N, ledger head + chain ok, latest frozen audit A/B/C/D, running jobs |
| `/data` | Warehouse | tables grid (name, description, rows, instruments, files, partitioning, PIT columns); `/data/tables/:name` schema (contract + value columns with dtypes), instruments (search, virtualized), coverage (rows by instrument × year), sources + delay, **as-of query** panel; `/data/sources`; `/data/snapshots` (list + diff of two); `/data/raw` (CUTOFF.json sources, SHA256SUMS count, cutoff) |
| `/etl` | Pipeline | stage DAG with per-source reader nodes and row flows; quarantine explorer (by source × reason, rule text, sample rows with filters); explained gaps table; recon report (pairs / breaks / unexplained); completeness; build history (rebuild wall/RSS from gate logs and ledger adopt payloads) |
| `/research` | Modelling | pool table (all hypotheses: family, id, title, status, killed_by, cause class, trials_spent, nearest_alive); `/research/:id` card + debate + killed record rendered (markdown) with the K-line tables; **heat map** hypotheses × samples (t-stat, diverging palette; pre-registered threshold marked; verdict glyph); ranking panel ("best model" by the pre-registered line, with the honesty banner); `/research/features` registry; `/research/ml` F4 candidates + MinBTL; `/research/sweeps` notes with grade |
| `/backtest` | Engine | engine + costs + risk versions (yaml viewers with hashes); strategies registry (CANDIDATE/GRID); **run registry** (table) and `/backtest/runs/:id` (stats, cumulative PnL, drawdown, fills, positions, orders, settlements, cost breakdown, timing); launch a run (strategy, config, seed) → job with SSE log; `/backtest/gates` judge gate history (every JSON: components × items, status, detail, metrics, elapsed) with per-item trend |
| `/execution` | Execution | strategy model management (candidate contract, deploy gate / enable ticket model, intended size); OMS: order lifecycle diagram (from `transition_triples()`), risk gateway checks + limits (risk.yaml), **sim session** (start `WiredOms` + `SimVenue`, submit sample orders, watch orders/fills/positions stream), audit chain viewer (verify), recon report, kill switch state, exec algos (twap/vwap/pov schedules) |
| `/pnl` | PnL | per run and across runs: cumulative, daily, by instrument, gross vs costs (half spread / impact / fees), turnover; judge D metrics from gates (D2 CPCV Sharpe paths, D9 drawdown, D10 top-5 share, D6 t) when present; banner UNVALIDATED |
| `/ledger` | Ledger & audits | records table (filters kind / family / trial), record detail, chain verification, gate audit files |
| `/jobs` | Jobs | running / finished jobs with logs (SSE) |

## 4. API contract (FastAPI, prefix `/api`; all responses JSON; errors `{error: {code, message}}`; times ISO-8601 UTC)

Common types
```
Paged<T> = { items: T[], total: number, offset: number, limit: number }
Status   = "PASS" | "FAIL" | "NOT_IMPLEMENTED" | "ERROR" | "SKIPPED"
JobState = "queued" | "running" | "succeeded" | "failed" | "cancelled"
```

Overview
- `GET /api/overview` → `{ snapshot_id, snapshot_created_at, code_sha, tables: number, rows_total, quarantine_rows,
  sources: {real, assumed}, hypotheses: {closed, alive, held, blocked, N}, ledger: {head_seq, head_hash, chain_ok},
  latest_audit: {file, ts, components: {A:{pass,total}, B:…, C:…, D:…}}, jobs_running: number, banners: string[] }`

Warehouse
- `GET /api/data/tables` → `TableSummary[]` = `{ name, description, rows, instruments, files, partitioning: "instrument"|"series",
  series?: string[], value_columns: {name, dtype, nullable}[], contract_columns: {name, dtype}[], sources: string[] }`
- `GET /api/data/tables/{name}` → `TableSummary & { pit_rule: string, delay: {source, kind: "REAL"|"ASSUMED", seconds: {min,p50,p90,p99,max}|null, assumed_delay_seconds: number|null}[] }`
- `GET /api/data/tables/{name}/instruments?q=&offset=&limit=` → `Paged<{instrument_id, rows}>`
- `GET /api/data/tables/{name}/coverage?instrument=` → `{ instrument_id, years: {year, rows}[] }` (from manifest; per-instrument)
- `POST /api/data/tables/{name}/as_of` body `{ as_of: string, instruments: string[] (≤ 20), fields?: string[], limit?: number ≤ 5000, start?: string, end?: string }` → `{ columns: {name, dtype}[], rows: any[][], truncated: boolean, elapsed_ms }` (through `Store.as_of`)
- `GET /api/data/sources` → `{ name, kind, table, tables?: string[], rows, raw_files, note, delay_seconds, assumed_delay_seconds }[]`
- `GET /api/data/snapshots` → `{ snapshot_id, created_at, code_sha, git_head, build_mode, cutoff_used, rows_by_table: {[t]: number}, files, size_bytes }[]`
- `GET /api/data/snapshots/{id}` → the above + `{ quarantine: {rows, by_source}, explained_gaps: number, sources: string[] }`
- `GET /api/data/snapshots/diff?a=&b=` → `{ tables: {name, rows_a, rows_b, instruments_added, instruments_removed}[], files_changed: number }`
- `GET /api/data/raw` → `{ cutoff_utc, generated_at, sources: {path, sha256_full, rows_kept, rows_dropped, public_file, added?}[], sha256sums_lines, notes: string[] }`

ETL
- `GET /api/etl/pipeline` → `{ stages: {id, name, module, function, description, inputs: string[], outputs: string[]}[], edges: {from, to}[], sources: {name, reader, table, rows}[] }`
- `GET /api/etl/quarantine/summary` → `{ rows, rows_salvaged, by_source: {source, reason, rows}[], rules: {table, reason, text}[] }`
- `GET /api/etl/quarantine/rows?source=&reason=&table=&offset=&limit=` → `Paged<QuarantineRow>` (read from `data/quarantine/quarantine.parquet` with pyarrow filters; columns as in the inventory)
- `GET /api/etl/gaps?instrument=&kind=&offset=&limit=` → `Paged<{instrument, date, kind, reason, source, booked_to_trade_date, notes}>`
- `GET /api/etl/recon` → the recon JSON (`pairs`, `breaks`, `unexplained`, `silently_accepted`, `informational`) for the current snapshot
- `GET /api/etl/builds` → `{ ts, snapshot_id, trigger, wall_s, peak_rss_gb, source: "ledger"|"gate-log", ref }[]`

Research
- `GET /api/research/hypotheses?family=&status=` → `HypothesisSummary[]` = `{ id, family, title, status: "killed"|"alive"|"held"|"blocked"|"closed", killed_on?, killed_by?, cause_class?: ("no-mechanism"|"cost"|"forecast-fails"|"D9"|"D10"|"D2"|"beta"|"other")[], trials_spent, nearest_alive?, files: {card?, debate?, killed?, outputs: string[]} }`
- `GET /api/research/hypotheses/{id}` → summary + `{ fields: {hypothesis_id, mechanism, exact_change, expected_rubric_move, falsification, cost_version, budget, prior_art}, kill_record: {[key]: string}, lines: KLine[], markdown: {card, debate, killed} }`
  `KLine = { id, name, sample, statistic: "t"|"share"|"ratio"|"bp"|"pct"|"other", value: number|null, threshold: number|null, direction: ">="|"<=", verdict: "PASS"|"FAIL"|"NA", text }`
- `GET /api/research/heatmap` → `{ rows: {id, family, title, status}[], columns: {sample}[], cells: {row, col, value: number|null, verdict, line_id, text}[], legend: string }` — rows = hypotheses, columns = the canonical samples (whole | post-2016/2017 | ex-2020 | ex-2022 | clause readings), value = the pre-registered K1 statistic (t); sourced from `dashboard/catalog/models.yaml` (curated) merged with parsed lines
- `GET /api/research/ranking` → `{ items: {id, title, family, k1_t: number|null, k2_m0: number|null, verdict, gate0: "not reached"|"…"}[], banner: string }`
- `GET /api/research/features` → registry entries as in `features/registry.yaml` + `{module_exists: boolean}`
- `GET /api/research/ml` → `{ candidates: {id, model, target, features, minbtl: {sample_years, sr05, sr08}, status, base_card}[] }`
- `GET /api/research/sweeps` → `{ dir, date, notes: {note_id, file, grade, claim, relevance}[], pool_readme }[]`
- `GET /api/research/md?path=` → `{ path, markdown }` (restricted to `docs/`, `research/`, `*.md` under the repo)

Backtest
- `GET /api/backtest/engine` → `{ engine_version, costs: {version, path, sha256, history: string[]}, risk: {version, path, sha256}, configs: {name, path}[], strategies: {name, dir, has_candidate, has_grid, grid_size, candidate: object|null}[] }`
- `GET /api/backtest/config?path=` → `{ path, yaml, sha256 }` (restricted to `configs/`)
- `GET /api/backtest/runs?strategy=&offset=&limit=` → `Paged<RunSummary>` = `{ run_id, strategy, config_path, config_hash, snapshot_id, seed, engine_version, state: JobState, started_at, finished_at, out_dir, stats: {net_pnl, gross_pnl, costs_paid, fees, turnover, n_fills, n_orders, n_rejected, n_bars, sharpe_annual?, max_drawdown?} | null, origin: "ui"|"seed"|"import" }`
- `POST /api/backtest/runs` body `{ strategy, config_path, seed, snapshot_id? }` → `{ run_id, job_id }` (spawns `uv run python -m src.backtest.event_driven …` as a subprocess; stdout/stderr streamed as a job)
- `GET /api/backtest/runs/{id}` → `RunSummary & { summary: object, timing, pnl_by_instrument, costs_by_instrument, final_positions }`
- `GET /api/backtest/runs/{id}/pnl` → `{ dates: string[], pnl: number[], cum: number[], drawdown: number[] }`
- `GET /api/backtest/runs/{id}/fills|orders|positions|settlements?offset=&limit=&instrument=` → `Paged<row>` with `columns`
- `GET /api/backtest/gates` → `{ file, ts, workspace, evaluator, components: {[c]: {pass, total, version}} , ledger_head_seq }[]`
- `GET /api/backtest/gates/{file}` → the gate JSON (components → items)
- `GET /api/backtest/gates/items?item=A3&limit=` → `{ item, points: {ts, file, status, elapsed_s, peak_rss_mb, metrics}[] }`

Execution / OMS
- `GET /api/oms/model` → `{ states: string[], transitions: {from, event, to}[], terminal: string[], fix_tags: object, risk_checks: {name, description}[], limits: object (risk.yaml), exec_algos: string[] }`
- `GET /api/oms/candidate` → `{ contract: {field, type, description}[], example_yaml, live: object|null, deploy_gate: {fields: string[]}, enable_ticket: {fields: string[]} }`
- `POST /api/oms/sessions` body `{ seed?, venue?: "sim" }` → `{ session_id }` (builds `WiredOms` + `SimVenue` in-process; audit JSONL under `dashboard/var/oms/<session>/`)
- `GET /api/oms/sessions` / `GET /api/oms/sessions/{id}` → `{ session_id, created_at, state, n_orders, n_fills, positions: {instrument, qty, avg_px}[], cash, kill_switch: {armed, triggered}, audit_head: {seq, hash} }`
- `POST /api/oms/sessions/{id}/orders` body `{ instrument, side, qty, type: "limit"|"market", limit_price?, tag? }` → `{ order_id, risk_decision: {ok, checks: {name, ok, observed, limit, detail}[]} }`
- `POST /api/oms/sessions/{id}/orders/{oid}/cancel` → `{ ok, status }`
- `POST /api/oms/sessions/{id}/kill` → `{ ok }`
- `GET /api/oms/sessions/{id}/orders|fills|audit?offset=&limit=` → `Paged<row>`
- `GET /api/oms/sessions/{id}/audit/verify` → `{ ok, n, head_hash, first_bad_seq: number|null }`
- `GET /api/oms/sessions/{id}/stream` → SSE events `order|fill|position|audit|risk`

PnL
- `GET /api/pnl/runs?ids=a,b,c` → `{ runs: {run_id, strategy, dates, cum, daily, by_instrument: {[i]: number}, gross, costs: {half_spread, impact, fees}, turnover, drawdown_max, sharpe_annual}[] , banner }`
- `GET /api/pnl/judge?file=` → `{ D2?: {cpcv_median_sharpe, paths: number[]}, D6?: {t}, D9?: {max_dd, es975}, D10?: {top5_frac, positive_years_frac}, raw_metrics }` from a gate JSON's D items

Ledger / audits
- `GET /api/ledger?kind=&family=&trial_id=&offset=&limit=` → `Paged<{seq, ts, kind, trial_id, family, payload, prev_hash, hash}>`
- `GET /api/ledger/verify` → `{ ok, n, head_seq, head_hash, first_bad_seq }`
- `GET /api/ledger/{seq}` → the record

Jobs
- `GET /api/jobs` → `{ job_id, kind: "backtest"|"oms-sim"|"etl-check", state, started_at, finished_at, ref }[]`
- `GET /api/jobs/{id}` → above + `{ log_tail: string[] }`; `GET /api/jobs/{id}/stream` → SSE `log|state`
- `POST /api/jobs/{id}/cancel`

Meta
- `GET /api/health` → `{ ok, snapshot_id, store_root, uptime_s }`; `GET /api/openapi.json` (FastAPI default `/openapi.json`)

## 5. Layout, tooling, run

```
dashboard/
  api/        FastAPI app (main.py, routers/, adapters/, parsers/, registry.py (sqlite), jobs.py, settings.py)
  catalog/    models.yaml (curated hypothesis lines for the heat map), pipeline.yaml (stage DAG text), oms_contract.yaml
  web/        Vite + React 18 + TypeScript; src/{routes,components,charts,api(generated types),lib}
  tests/      pytest for the API (fixtures: a small fake snapshot manifest, a tiny quarantine parquet, sample markdown)
  var/        runtime (sqlite registry, job logs, oms sessions, run outputs) — git-ignored
  README.md   how to run, the contract, the honesty banners
```
Run: `uv run uvicorn dashboard.api.main:app --port 8765` (serves `/api/*` and, when `dashboard/web/dist` exists, the
built SPA at `/`); dev UI `cd dashboard/web && npm run dev` (proxy `/api` → 8765). Python deps are added to the player
`pyproject.toml` as an optional group `dashboard` (fastapi, uvicorn, pydantic, sse-starlette, python-multipart) so the
scored tree is untouched. Frontend deps: react, react-dom, react-router, @tanstack/react-table, @tanstack/react-virtual,
d3 (scales/shape/axis) or visx, openapi-typescript (dev), vitest, tailwindcss.

Hard rules for the implementers: no edits under `src/`, `eval/`, `rubrics/`, `configs/`, `features/`, `TRIAL_LEDGER.jsonl`,
`holdout/`, `lockbox/`, `data/`; no direct parquet reads of `data/canonical`; the 84 MB manifest is parsed once and
cached; nothing in `dashboard/` may be imported by `src/`; the player test suite must still pass; no network calls at
runtime (local only); no spending.
