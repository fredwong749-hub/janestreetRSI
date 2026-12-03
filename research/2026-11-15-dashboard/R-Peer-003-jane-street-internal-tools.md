note_id: R-Peer-003
claim: Jane Street's internal data and trading tooling (as described publicly by Jane Street engineers) rests on a few
       principles that a research/trading dashboard should copy: one access layer over wide columnar tables, every read and
       write logged; raw data kept with its receipt time so "what was known when" is reconstructible; data pipelines are
       code with staged, tested transforms; one normalized stream of orders/outs/fills from which positions and PnL are
       derived for hundreds of consumers; trader UIs that are dense, keyboard-first, live-updating, desk-configured, with
       explicit loading/loaded/error states and snapshot tests; large tables rendered incrementally.
source: Signals and Threads (Jane Street podcast) episodes, retrieved 2026-11-15:
       "Building a data warehouse from scratch" (Jacob Baskin) https://signalsandthreads.com/building-a-data-warehouse-from-scratch/ ;
       "Building tools for traders" (Ian Henry, ep. 23) https://signalsandthreads.com/building-tools-for-traders/ ;
       "Swapping the engine out of a moving race car" (Ella Ehrlich, Gord) https://signalsandthreads.com/swapping-the-engine-out-of-a-moving-race-car ;
       "Wrestling the world into rows" (Eric Mannes) https://signalsandthreads.com/wrestling-the-world-into-rows ;
       Jane Street tech talk "Introduction to Incr_dom" https://www.janestreet.com/tech-talks/intro-to-incr-dom/ ;
       open-source Bonsai / Incr_dom https://github.com/janestreet/incr_dom , https://opensource.janestreet.com/incr_dom .
grade: PRIMARY for what Jane Street says it does (first-person engineers on the firm's own podcast/talks); the mapping to
       our project below is the coordinator's design, not a source claim. No Jane Street source describes a research
       "model heat map" or a backtest registry UI; those parts of the user's request are designed from our own harness.
relevance: DASHBOARD (the system web app requested 2026-11-15): information architecture and engineering choices.
usable_as: 设计依据 (principles with quotes) for research/2026-11-15-dashboard/DESIGN.md; not a hypothesis source.

## What the sources say (quotes verbatim where available)

**Data warehouse (Superstore, Baskin).** Parquet files behind one access layer; "Direct access to the underlying Parquet files
is not allowed"; "we get to build an access control layer and have ACLs"; every read and write is logged, which is how a
table's users are found before it is deprecated. Wide tables are cheap because columnar reads skip columns — no "schema
council". "So we decided to make all writes in this database asynchronous"; consistency is per table, writes are mostly
appends. SQL is the primary read interface; most writes come from systems; small ad-hoc tables are uploaded whole and
re-uploaded rather than edited row by row. Contents: daily trade lists, fees and positions across accounts, symbology,
and "trading systems' records of what they believed when they sent an order". Streaming data should be queryable in
"less than a second". Scale: ~10 PB bought up front; metadata in CockroachDB (being replaced by Aria, a sequencer +
ordered multicast); the research cluster (Hive) is separate from the warehouse.

**Data modelling and point in time (Mannes).** "What we try to do is save all the data that we have access to along with the
time we received it." Backtesting on revised data is "simulating what you would've done if you had a time machine."
Instrument metadata (multipliers, currency, quoting conventions, identifiers per listing) is where size errors of 100×
come from. "Data pipelines are code"; dbt-style staged transforms with per-stage tests; Trino as the query engine;
on-prem for cost. Hiring: people "who care about the data first".

**Trading data backbone (Gord, Ehrlich).** One system "takes in all of the trading data of our firm's activity", normalizes
symbology and identities, enforces protocol invariants, and distributes to "hundreds of clients"; "if Gord is down, the
firm isn't trading." Core types: orders, outs, fills; synthesized records are flagged as such. Positions are derived
(100 bought, 20 sold → 80) and drive risk, regulatory, clearing and end-of-day reporting. A separate monitoring stream
exposes normalized data to people who must not affect bookings. Lessons: a flexible string-map message format "made it
easy to add fields but hard to change anything consumers depended on" → move to typed schemas; snapshots produced by a
sidecar; pull-based delivery (Kafka) instead of push buffers; explicit contracts; no manual time-sensitive procedures.

**Trader tools (Henry).** Four tool types: exploration/aggregation (charts of the day, one option, a whole expiry),
attention management (alerts), workflow routing (who owns what), control (configure automated systems, manual orders).
Design: information density ("I want this to be about six pixels high because then I can see more of it on my screen"),
"Traders don't ever want to touch their mouse", desk-wide rather than per-user configuration, intraday-tunable
thresholds. Engineering: OCaml front and back with shared types and generated serializers ("one line" to get a server
value to the client), streaming RPC over persistent sockets instead of REST, browser apps with forced refresh on deploy,
Bonsai = "React but principled" (explicit incremental graph), sum types for loading/loaded/errored, snapshot tests whose
diffs are reviewed, developers sitting next to users and shipping next-day.

**Large tables (Incr_dom talk).** The canonical internal app is "a mock up of a trading system GUI": ~10,000 rows with
frequent updates, movable focus kept in view, inline editing, column filtering and sorting; render only rows in view;
incremental recomputation proportional to the change; "tooling for graphs is lacking and would need to be built".

## Mapping to this project (coordinator design; see DESIGN.md)

| Jane Street practice | Our counterpart (already in the repo) | Dashboard consequence |
|---|---|---|
| one access layer over Parquet, no direct file reads | `src/data/store.py` `Store.as_of`, series-partitioned canonical tables, snapshot manifests | the backend reads tables through the player's Store/reader modules and shows the manifest (snapshot id, files, row counts) as the warehouse's identity |
| every read/write logged | `TRIAL_LEDGER.jsonl` (append-only, hash-chained), `docs/audits/gates/*.json` | a Ledger page is the audit trail of every prereg/gate/adopt/note; gate JSONs are first-class records |
| receipt time kept; no time machine | `event_time` / `available_ts` / `knowledge_from` columns; A3/A4 PIT probes; delay table (A13) | every table page shows the PIT columns and the ASSUMED/REAL delay; an "as-of" control queries the store at a timestamp |
| pipelines are code, staged, tested | `src/etl/ingest.py` stages, quarantine rules, `tests/` | an ETL page shows stages → tables, quarantine counts by reason, rebuild wall time / RSS, last snapshot |
| orders/outs/fills → positions → PnL, typed | `src/oms/*` order lifecycle, fills, `pnl_daily`; `src/backtest/event_driven.py` | OMS page = order/fill/position views from the same records the engine writes; PnL page derives from fills + settlements, never a separate number |
| dense, keyboard-first, live-updating UIs; sum-type states | — (new) | virtualized tables, `j/k` + `/` filters, SSE for running jobs, explicit loading/empty/error states, dark/light |
| shared types client/server | — (new) | FastAPI + pydantic models → OpenAPI → generated TypeScript types (one source of truth for the API) |
| snapshot tests | existing pytest snapshot patterns in the judge | API snapshot tests on fixtures; frontend component snapshot tests |
| desk-wide config | `configs/costs.yaml`, `features/registry.yaml`, rubrics | config pages are read-only views of the versioned YAML with their hashes |
