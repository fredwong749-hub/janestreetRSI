# dashboard/web — system dashboard front end (DASH-WEB-001, integrated in DASH-INT-001, Kado redesign in DASH-UX-002, app layout in DASH-UX-003, condensed to one-table apps in DASH-UX-004)

Vite + React 18 + TypeScript (strict) SPA for the quant-vol-rsi system dashboard. It implements the routes of
`research/2026-11-15-dashboard/DESIGN.md` §3 against the API contract of §4, following the Jane Street practices in
`R-Peer-003` (dense, keyboard-first, live, explicit loading / loaded / empty / error states, large tables rendered
incrementally), styled with **Kado**, Jane Street's own web theme from the open-source Bonsai repository
(`R-Peer-004`; see "Design system (Kado)" below), with chart series coloured by the dataviz method in
`~/quant/refs/dataviz-skill/`.

The backend is `dashboard/api/` (FastAPI on :8765). The UI's API types are **generated from the backend's schema**
(`src/api/openapi.d.ts` from `dashboard/api/openapi.json`); every page has been run against the real API and the real
data (DASH-INT-001, see "Integration" below). The msw mock API in `mock/` remains for UI work without the backend:
**every number in mock mode is MOCK** and `MOCK DATA` is shown on the devbar line only in that mode.

**DASH-UX-004 (current layout): one function = one screen, in the Bloomberg Terminal grammar** (`R-Peer-005` for the
condensation, `R-Peer-006` for the look). A command line at the very top runs mnemonics (`HYPO <GO>`, `LDGR 185
<GO>`); a red function bar carries the numbered actions and the function title; every row, tab and action is
numbered `N)`; each of the 33 functions is ONE primary table — or one chart with its own table (Heat map, PnL
compare) — plus at most ONE detail pane that Enter opens and Esc closes. Pure black, one theme. See "DASH-UX-004"
below; the DASH-UX-003 sections further down describe the superseded pane-grid layout.

## Run modes

| mode | command | what it does |
|---|---|---|
| mock | `npm run dev:mock` | Vite on http://localhost:5173 with the msw service worker answering every `/api/*` route from `mock/handlers.ts` + `mock/fixtures/*.json`. Stateful bits work: launched runs become jobs with a streamed log; OMS sim sessions run risk checks, fill orders, stream `order/fill/position/audit/risk` events, hash-chain an audit log, honour the kill switch. |
| proxy | `npm run dev` | Vite on :5173 with HMR, `/api` proxied to `http://localhost:8765` (`uv run uvicorn dashboard.api.main:app --port 8765` in a second shell). Real data. `QVR_API=http://localhost:8766 npm run dev` points the proxy at a second backend (e.g. one started from a worktree). |
| built | `npm run build` | `tsc -b` (zero errors) + `vite build` → `dist/`, which the FastAPI app serves at `/` (restart the API after the first build) with client-side routing: deep links such as `/research/F3-000012` work on refresh (`dashboard/api/spa.py`). Single command: see `dashboard/README.md`. The mocks are not in the bundle; `public/mockServiceWorker.js` is copied into `dist/` but never registered. |

Other scripts: `npm run gen:types` (regenerate `src/api/openapi.d.ts`), `npm test` (vitest, 116 tests), `npm run lint`
(eslint, clean), `node mock/gen-fixtures.mjs`
(regenerates the deterministic fixtures).

Node 20 / npm 10. No runtime network: the app talks only to `/api` on its own origin; the Inter font is bundled
(`dist/assets/InterVariable-*.woff2`) and IBM Plex Mono (`@fontsource/ibm-plex-mono`, OFL) is the UI font. One theme:
pure black (Bloomberg grammar); there is no light theme and no toggle.

## Layout

```
src/api/openapi.d.ts   generated: openapi-typescript ../api/openapi.json (npm run gen:types; a test fails when stale)
src/api/types.ts       aliases onto the generated schema with the names the pages use (+ the few open-object shapes)
src/api/client.ts      typed endpoint per contract route; Result<T> = loading | loaded | empty | error (pure reducer)
src/api/stream.ts      SSE over fetch + ReadableStream (incremental parser), used for job logs and OMS sessions
src/api/useApi.ts      useApi (fetch + poll, refetch holds the frame), useAction (POST), useStream (SSE)
src/theme/kado.ts      Kado constants verbatim (kado.ml / top_level_styles.ml), CSS variables on :root[data-theme], intents
src/theme/fonts.css    Inter variable font from the inter-ui npm package (OFL), bundled
src/theme/palette.ts   chart SERIES palette only (palette.md light + dark selected steps, diverging, sequential)
src/charts/            SVG charts on d3 scales: LineChart, Bars (HBars / Columns / StackedHBars), HeatMap, Diagrams, Sparkline
src/apps/registry.ts   DASH-UX-004 app registry: 33 apps (id, label, rail initials, g-chord key, path, primary view, app keys)
src/theme/bloomberg.ts Bloomberg colours / font / row height (the only theme), injected over the Kado token layer
src/lib/command.ts     command-line grammar: mnemonic [args] <GO>, numbers, HELP; numbering ranges
src/components/        CommandLine (top line + autocomplete), AppFrame (function bar + honesty line + strip + primary
                       region + optional detail region, useAppSearch, useSel, DetailSection),
                       DataTable (partial-render table; external search, 28-px rows), SplitPane (primary | detail only),
                       CommandPalette (apps first), ShortcutSheet (help overlay of the current app), ResultView,
                       ui (devbar line, key/value tables, status glyph + text, form tables, markdown, FillBox)
src/lib/               keyboard router, shell (Esc stack, app keys, devbar fact, toast), sim (the shared SimVenue session
                       of the execution apps), row/cell-focus registry, tableNav, flash, commands, markdown, formatters,
                       meta (overview poll), measure (?measure=1 regions / rows / first-paint report)
src/routes/            the apps, grouped by area (Overview, Data, Etl, Research, Backtest, Execution, Pnl, Ledger, Jobs, Agents)
mock/                  msw handlers, browser worker, fixture generator, fixtures
screenshots/           the 24 names + apps/<app>.png (33), REAL data, 1440 × 1080, Bloomberg black (one theme);
                       ref/bloomberg-terminal-museum.png = the reference photo (CC BY 2.0)
screenshots/before-ux4/ the DASH-UX-003 set (pane grids), same names (+ its 1920x1080/)
screenshots/before-ux3/ the DASH-UX-002 set; screenshots/before/ the DASH-INT-001 set (pre-Kado)
```

## Keyboard

Everything is reachable from the keyboard. `HELP <GO>`, `F1` or `?` opens the help overlay, which lists the CURRENT
function's own keys first, then the table keys, the command line, the F-keys and every mnemonic.

| keys | action |
|---|---|
| type a mnemonic + `Enter` (= `<GO>`) | run a function: `OVRV` `DATA [table]` `INST [table] [id]` `SRC` `SNAP` `RAW` `PIPE` `QUAR` `GAPS` `RECN` `BLD` `HYPO [id]` `HEAT` `RANK` `FEAT` `ML` `SWP` `VOL` `RUNS [id]` `GATE [file]` `CFG` `ORD` `FILL` `POS` `RISK` `AUD` `LIFE` `EXEC` `PNL` `LDGR [seq]` `AUDT` `JOBS [id]` `AGNT` `HELP`. The old palette is the line's autocomplete (↑/↓ then Enter): mnemonics, actions, tables, hypotheses, runs, instruments |
| `:` / `Ctrl-K` / any digit | focus the command line (a digit starts a number) |
| number + `Enter` | jump to the numbered item of the screen: `1)`–`9)` function-bar actions, `11)`–`19)` table-view tabs, `21)` … rows (row i = 20 + i), `901)` … detail-pane tabs |
| `F1` … `F10` | F1 help · F2 Overview · F3 Data · F4 Research · F5 Backtest · F6 Execution · F7 PnL · F8 Ledger · F9 Jobs · F10 Agents |
| `Esc` | close the overlay, else the detail pane, else back |
| `/` | the yellow search field (as you type; `Enter` / `↓` back to the rows; `Esc` clears, then leaves) |
| `j` `k` / `↓` `↑` · `h` `l` / `←` `→` · `Home` `End` `PgUp` `PgDn` | rows / cells |
| `Enter` | open the focused row in the detail pane (the only second region) · Overview: jump to the row's function |
| `Tab` | move between the primary table and the detail pane |
| `s` · `Space` · `y` · `o` | sort by the focused column · select the row (PnL: plot / unplot) · copy the cell · raw record (JSON) |
| `v` · `n` · `i` · `g` + letter | next table view · Runs launch / Sim orders ticket · info pane · the DASH-UX-004 chords still work |

## DASH-UX-004 — one function = one screen, Bloomberg grammar

Two steps in one task. (1) The user's verdict on DASH-UX-003 — *"too many windows all together, it's hard to see the
stuff; this is not a J-style"* — condensed every route to ONE primary table (or one chart with its table) plus at
most ONE detail pane (`R-Peer-005`; commit `e0ed0b2` has that version in the ts_gui look). (2) The coordinator's
amendment — the user chose *"bloomberg style then"* — kept that structure and replaced the visual and interaction
grammar with the Bloomberg Terminal one read from two photographs of real screens (`R-Peer-006`).

### Side by side

| Bloomberg Terminal (museum photo, Wikimedia Commons, CC BY 2.0) | our **Hypotheses** (HYPO) | our **Runs** (RUNS) with the run detail |
|---|---|---|
| ![Bloomberg Terminal Museum](screenshots/ref/bloomberg-terminal-museum.png) | ![HYPO](screenshots/apps/hypotheses.png) | ![RUNS detail](screenshots/14-backtest-run.png) |

Photo: "Bloomberg Terminal Museum.jpg" by Wikimedia Commons contributors, CC BY 2.0,
https://commons.wikimedia.org/wiki/File:Bloomberg_Terminal_Museum.jpg (downscaled copy).

What matches / what differs:

1. **Matches — the grammar.** Pure black; a red function bar with numbered actions left (`1) Detail 2) Export CSV
   3) Launch run`) and the function title right in white; amber section labels and column headers; white data; yellow
   input fields with dark text; a blue selected row; cyan links; green / red only for signed numbers and PASS / FAIL.
2. **Matches — everything is numbered.** Rows `21)` `22)` …, view tabs `11)` `12)` …, actions `1)`–`9)`, detail tabs
   `901)` …; a number + `<GO>` (Enter) jumps to it, exactly as `21) Jun16` / `300) Edit Panel` do on the photo.
3. **Matches — command line and function keys.** A mnemonic + `<GO>` runs a function (`HYPO F3-000012`, `LDGR 185`,
   `DATA bars_1m`); F1 help, F2–F10 the main functions; an amber status line and a scrolling hub ticker at the bottom.
4. **Differs — one function per screen, always.** Bloomberg screens often hold several panels (the right-hand photo
   shows four); we keep the DASH-UX-004 rule of ONE primary table + ONE optional detail pane (≤ 2 regions, tested),
   which is what the user asked for after DASH-UX-003. We also keep a 40-px rail of mnemonics, which Bloomberg lacks.
5. **Differs — font and content.** IBM Plex Mono 12 px stands in for Bloomberg's proprietary terminal font; there
   are no live prices, so the top line carries snapshot · as-of · api · jobs instead of a security quote, and the
   charts (heat map, cumulative PnL) use the validated Kado/dataviz series palette rather than Bloomberg's yellow bars.

### Per rule of the amendment (what was done)

1. **Pure black, no light theme.** `src/theme/bloomberg.ts` points every token at the Bloomberg colours (`#000`
   background); the light theme, `t` and `?theme=` are gone (`ThemeProvider` always dark, `index.html` black). Kado
   constants stay only as the chart-series palette source (and the verbatim token test).
2. **Command line at the top.** `src/components/CommandLine.tsx` + `src/lib/command.ts`: all mnemonics of the brief
   (+ `PIPE`, `EXEC`), with arguments for DATA / INST / HYPO / RUNS / GATE / LDGR / JOBS; Enter = `<GO>`; the old palette
   is its autocomplete dropdown; a typed number + Enter jumps; `HELP` opens the help; unknown text falls back to the
   best autocomplete match.
3. **Red function bar.** Under the command line in every function: the mnemonic box, `1) Detail` (open the focused
   row), `2) Export CSV` (the filtered, sorted primary table, raw numbers), `3) Table/Chart` or `3) Next view` where
   there are views, then the function's own actions (Launch run, New order, New session, Verify chain, Stats, Example
   YAML, Judge D); the function title right-aligned in white.
4. **Colours.** Amber labels / headers (`#ff9f1c` / `#f5a623`), white data, green / red only via `meta.signed` cells
   (net PnL, Sharpe, K1 t, Δ rows, recon diff, vol-agent SR) and PASS / FAIL glyphs, yellow inputs and selects
   (`#ffd21f` / `#111`), blue selected row (`#1a4fa3`), cyan links and focused-cell outline.
5. **Numbering.** DataTable draws a leading `N)` column on every table (from 21); view tabs 11)–19); actions 1)–9);
   detail-pane sub-tabs 901)+ (`data-jump`).
6. **Font and density.** IBM Plex Mono 400/600 bundled from npm (offline), 12 px; rows and header rows 21 px; cell
   padding 0 × 4 px; no rounded corners, no shadows (a global rule), glyphs only (✓ ✕ ▲ ● ◌).
7. **Bottom lines.** Amber status line (focused table · `N) row i of n` · column · selection · last update age · key
   hints) and, while the hub is up, a one-line scrolling ticker of the hub agents from `GET /api/overview/agents`.
8. **Honesty facts** = ONE amber line under the function bar (UNVALIDATED · N = 0 · SIMULATION + the function's own
   fact: EXPLORATION, TOY, PAPER, EVIDENCE, NOT VALIDATED, ASSUMED LIMITS, NO DEPLOY, GATE 0). The devbar is gone.
9. **F-keys.** F1 help, F2 Overview, F3 Data, F4 Research, F5 Backtest, F6 Execution, F7 PnL, F8 Ledger, F9 Jobs,
   F10 Agents; Esc closes, else goes back; j/k/h/l, `/`, Enter, y, o, Space kept. All documented in HELP.

### What changed structurally (step 1, kept)

- **Workspace model** (`src/apps/registry.ts`): 33 functions — the 31 of the brief plus *Pipeline* (`PIPE`, ETL
  stages + source readers) and *Exec model* (`EXEC`, candidate contract, deploy gate, exec algos), kept so nothing
  that was reachable before is lost. Each has a mnemonic, a rail entry, a `g` chord and a help entry.
- **App frame** (`src/components/AppFrame.tsx`): function bar · honesty line · strip (amber `Search` + yellow field,
  numbered view tabs, yellow selects, row count) over the primary region; `detail` adds ONE region through
  `SplitPane` (60–85 % primary, so the detail is ≤ 40 %). Esc closes it; Tab moves between the regions. Detail state
  lives in the URL where it has an id (`/research/:id`, `/backtest/runs/:id`, `/data/tables/:name`, `/jobs/:id`,
  `?sel=`, `?seq=`, `?item=`).
- **Overview** = ONE status table, 20 rows grouped "what | state | go to": snapshot, tables / rows, quarantine,
  sources REAL / ASSUMED, data freshness, raw store, last build, hypotheses + one row per family, N, ledger head +
  chain, latest frozen audit A/B/C/D, judge state, engine runs, jobs running, workers working (hub), sim sessions,
  dashboard / hub; the last column is the function's mnemonic; Enter jumps to it.
- **Table views instead of panels**: Quarantine rows ⇄ by source × reason ⇄ rules; Recon breaks ⇄ unexplained ⇄
  pairs ⇄ by month ⇄ informational; Risk checks ⇄ limits; Heat map chart ⇄ table; Vol agent grid ⇄ per path ⇄
  baselines; Pipeline stages ⇄ readers; Exec model contract ⇄ deploy fields ⇄ algos.
- **Execution** split into ORD / FILL / POS / RISK / AUD over one shared SimVenue session (`src/lib/sim.tsx`),
  activated only when an execution function opens; the order ticket is the ORD detail pane; the kill switch is in
  the RISK strip.
- **Charts only in chart functions:** HEAT (chart ⇄ table), PNL (cumulative lines over the runs table; Space plots /
  unplots) and the RUNS detail's cumulative line. Removed as charts, kept as tables: ETL stage DAG, OMS lifecycle
  graph, builds lines, coverage bars, ranking bars, PnL drawdown / daily / cost bars, gate trend sparkline.
- **Removed code:** `AppGrid`, `Pane`, `Card`/`Panel`, `ChartFrame`, `SubNav`, `Tabs`, `tablePx`/`px`/`fr`,
  `usePageDetail`, the DASH-UX-003 top bar, status line and devbar strip, the palette overlay, the light theme.
- **Kept:** the API contract and generated types (no `dashboard/api` change), SSE / live flash, cached first paint +
  idle prefetch, the honesty facts, all table behaviours.

### Functions: regions on screen, rows visible, time to first paint

| function | mnemonic | route | primary view | regions on load | after Enter | rows visible / capacity (1440×1080) | time to first paint (cold) |
|---|---|---|---|---|---|---|---|
| Overview | `OVRV` | `/` | status table (≈ 20 rows; Enter jumps to the row's app) | 1 | 1 (Enter jumps to the function) | 20 / 43 | 192 ms |
| Tables | `DATA` | `/data` | canonical tables | 1 | 2 (measured, deep link) | 13 / 43 | 128 ms |
| Instruments + as-of | `INST` | `/data/instruments` | instruments of the chosen table (server search) | 1 | ≤ 2 (jsdom test) | 44 / 44 | 167 ms |
| Sources | `SRC` | `/data/sources` | sources with delay quantiles | 1 | 2 (jsdom test) | 24 / 43 | 136 ms |
| Snapshots | `SNAP` | `/data/snapshots` | snapshot manifests | 1 | 2 (jsdom test) | 14 / 43 | 136 ms |
| Raw store | `RAW` | `/data/raw` | raw sources (CUTOFF.json) | 1 | ≤ 2 (jsdom test) | 43 / 43 | 126 ms |
| Pipeline | `PIPE` | `/etl` | ETL stages (view: source readers) | 1 | ≤ 2 (jsdom test) | 11 / 43 | 122 ms |
| Quarantine | `QUAR` | `/etl/quarantine` | quarantined rows (views: by source × reason, rules) | 1 | ≤ 2 (jsdom test) | 44 / 44 | 355 ms |
| Gaps | `GAPS` | `/etl/gaps` | explained gaps (server filter) | 1 | ≤ 2 (jsdom test) | 44 / 44 | 445 ms |
| Recon | `RECN` | `/etl/recon` | recon breaks (views: unexplained, pairs, by month, informational) | 1 | ≤ 2 (jsdom test) | 32 / 43 | 166 ms |
| Builds | `BLD` | `/etl/builds` | build timeline | 1 | ≤ 2 (jsdom test) | 7 / 43 | 148 ms |
| Hypotheses | `HYPO` | `/research` | hypothesis pool | 1 | 2 (measured, deep link) | 30 / 43 | 142 ms |
| Heat map | `HEAT` | `/research/heatmap` | heat map chart (view: its table) | 1 | ≤ 2 (jsdom test) | 0 / 0 | 124 ms |
| Ranking | `RANK` | `/research/ranking` | ranking table | 1 | 2 (jsdom test) | 30 / 43 | 133 ms |
| Features | `FEAT` | `/research/features` | feature registry | 1 | 2 (jsdom test) | 6 / 44 | 130 ms |
| ML candidates | `ML` | `/research/ml` | F4 ML candidates | 1 | ≤ 2 (jsdom test) | 0 / 0 | 138 ms |
| Sweeps | `SWP` | `/research/sweeps` | sweep notes | 1 | ≤ 2 (jsdom test) | 44 / 44 | 140 ms |
| Vol agent | `VOL` | `/research/volagent` | config × payoff × cost Sharpe table (views: per path, baselines) | 1 | ≤ 2 (jsdom test) | 16 / 43 | 141 ms |
| Runs | `RUNS` | `/backtest/runs` | run registry (5 s poll) | 1 | 2 (measured, deep link) | 4 / 43 | 166 ms |
| Gates | `GATE` | `/backtest/gates` | items of one gate file | 1 | 2 (jsdom test) | 43 / 43 | 178 ms |
| Configs | `CFG` | `/backtest/configs` | config files | 1 | 2 (jsdom test) | 6 / 44 | 221 ms |
| Sim orders | `ORD` | `/execution/orders` | orders of the sim session (live) | 1 | ≤ 2 (jsdom test) | 6 / 43 | 167 ms |
| Sim fills | `FILL` | `/execution/fills` | fills (live) | 1 | ≤ 2 (jsdom test) | 3 / 44 | 129 ms |
| Sim positions | `POS` | `/execution/positions` | positions (live) | 1 | ≤ 2 (jsdom test) | 2 / 44 | 142 ms |
| Risk | `RISK` | `/execution/risk` | gateway checks of the last decision (view: limits) | 1 | ≤ 2 (jsdom test) | 14 / 43 | 150 ms |
| Audit chain | `AUD` | `/execution/audit` | audit records of the sim session | 1 | ≤ 2 (jsdom test) | 39 / 43 | 134 ms |
| Lifecycle | `LIFE` | `/execution/lifecycle` | (from, event, to) transitions | 1 | 2 (jsdom test) | 44 / 44 | 132 ms |
| Exec model | `EXEC` | `/execution/model` | candidate contract (views: deploy fields, exec algos) | 1 | ≤ 2 (jsdom test) | 9 / 44 | 140 ms |
| PnL compare | `PNL` | `/pnl` | cumulative PnL chart + the runs table beneath | 1 | ≤ 2 (jsdom test) | 4 / 31 | 124 ms |
| Ledger | `LDGR` | `/ledger` | ledger records | 2 | 2 (measured, deep link) | 44 / 44 | 123 ms |
| Audits | `AUDT` | `/ledger/audits` | gate audit files | 1 | ≤ 2 (jsdom test) | 20 / 43 | 127 ms |
| Jobs | `JOBS` | `/jobs` | jobs (3 s poll) | 1 | 2 (measured, deep link) | 4 / 43 | 132 ms |
| Agents | `AGNT` | `/agents` | hub agents (3 s poll) | 1 | ≤ 2 (jsdom test) | 29 / 43 | 147 ms |

Summary over the 38 measured screens (33 functions + 5 detail deep links): regions ≤ 2 everywhere (max 2), page overflow 0 px, pane grids 0; time to first paint 122–445 ms (median 142 ms).

Measured with `?measure=1` (`src/lib/measure.ts`) in headless Chrome against the production build served by the API
from this worktree on :8766 (real data; a copy of the live `dashboard/var` so the four toy runs and a sim session
exist), viewport exactly 1440 × 1080, a fresh browser profile per function (cold: no session cache).
*Regions* = `[data-region]` elements (primary, + detail); the "after Enter" column is the deep link of that app's
detail where one exists, else the jsdom test (`App.test.tsx` opens a detail in every table app with `j` + `Enter`
and asserts ≤ 2 regions). *Rows visible / capacity* = data rows fully inside the primary table's viewport / rows
the viewport can hold; a lower first number means the app has fewer rows than fit (e.g. 4 runs, 13 tables).
*Time to first paint* = navigation start → first data row (or the empty / error state) of the primary view.
Page overflow was 0 px and pane grids 0 on every app.

### Screenshots (DASH-UX-004, Bloomberg, dark only)

- `screenshots/01…24-*.png`: the same 24 names, each now the function that took over that page (07 = PIPE, 10 =
  HEAT, 13 = RUNS, 14 = RUNS with a run's detail, 16 = ORD with six orders sent through the ticket's own `POST
  /api/oms/sessions/{id}/orders`, 18 = RISK, 19 = EXEC, …). 23 and 24 keep their names but are dark like the rest:
  there is no light theme any more.
- `screenshots/apps/<app>.png`: every function (33). `screenshots/ref/`: the museum photo used above.
- `screenshots/before-ux4/`: the DASH-UX-003 pane-grid set for comparison.
- A headless capture cannot type, so the Risk screenshot shows the checks before any decision and the command line's
  dropdown is closed.

### Deviations (with reasons)

- **33 functions, not 31:** `PIPE` and `EXEC` added so the ETL stage list and the candidate contract stay reachable.
- **A 40-px rail of mnemonics** is kept (task item 1 of the original brief); Bloomberg has none.
- **Detail panes start closed**: the primary table is the whole screen until Enter / `1) Detail`.
- **Sim sessions list** is a yellow select in the execution strips, not a table.
- **Esc with nothing to close goes back** (history), as the amendment says; at the first page it does nothing.
- **Number ranges** (1–9 / 11–19 / 21+ / 901+) are ours; Bloomberg assigns numbers per screen.

## DASH-UX-003 — an app, not a document (superseded by DASH-UX-004)

Every route is now exactly the viewport below the top bar: a fixed pane grid (`AppGrid` = CSS grid with 1-px Kado
border gutters; `SplitPane` where a divider is useful), nothing scrolls at page level, every pane scrolls inside.
Measured on every route at 1440 × 1080 and 1920 × 1080: **page overflow 0 px everywhere** (table below).

### What changed, per defect

1. **Fixed pane grids.** `Page` = `.k-page` (100 % of `main`, `overflow: hidden`); `AppGrid({cols, rows, areas})` with
   `px(n)` = `minmax(0, n px)` (fixed but shrinkable) and `FR` tracks; `tablePx(rows)` sizes a pane to a table of n
   rows; `Pane` = title strip + body that scrolls internally; `ChartFrame` is a pane too. All 27 routes rebuilt
   (Overview, Data ×4, ETL ×5 tabs, Research ×6, Backtest ×4, Execution ×3 tabs, PnL, Ledger, Jobs).
2. **One 16-px devbar.** `Banner` / `Devbar` render ONE strip: lead chip, the sentence(s) once (`also=[…]` folds a
   second banner into the same strip — Overview: UNVALIDATED + N = 0), the short tokens repeated three times only in a
   right-hand block over the Kado stripes. Warning intent kept; SIMULATION / EXPLORATION the same.
3. **No hero tiles, no prose walls.** `Tile` / `TileRow` are gone; `KvGrid` (label | value, 22-px rows, n pairs per
   row, tooltip per item) replaces them everywhere. Prose (costs history, table description, PIT rule, heat-map
   legend text, API banners, ranking banner, deploy model, recon thresholds, series list) moved to the pane title's
   `notes` toggle (overlay) + title tooltip — never layout space.
4. **Structure on load.** Execution reuses the newest live sim session or creates one (once) and shows ticket, risk
   checks (every gateway check listed with empty observed / limit before the first order), orders, fills, positions,
   audit chain, lifecycle diagram, risk limits and the session list at once. Backtest shows the newest run's detail;
   Data shows the first table + its first instrument's coverage and runs a default as-of query; Research shows the
   top-ranked hypothesis; Ledger the head record; Jobs the newest job's log; gates the first non-PASS item; snapshots
   diff the two newest. Empty tables keep their header and zebra "empty rows" (`.prt-scroll` background).
5. **Navigation layers.** The page-title row and the "Pool · heat map · ranking" style breadcrumb rows are gone. Top
   bar = app · page · detail (run / hypothesis / table id via `usePageDetail`) · snapshot · built · as-of · api · jobs;
   ONE tab row where a page has sub-views (page actions sit at its right or in pane titles). Rail stays 40 px.
6. **Overview** (8 panes, all visible): System key/value · Pipeline status table (stage | input | output | rows | last
   build | status, Enter opens the stage's page; API banners in its notes) · Ledger tail (newest first; fetches 60,
   shows what fits) · Frozen audit A1..D14 as a 4-column grid of status cells (click → gate item) · Data coverage
   (table | rows | instr. | first | last | sources) · Hypotheses by family (N, counts, trials, best pre-registered K1 t)
   · Jobs (live) · Rubric D items of the newest gate file with D · Hub agents (live). The agents come from the new
   **`GET /api/overview/agents`** (`dashboard/api/routers/overview.py`): proxies `http://127.0.0.1:8901/api/activity`
   (`DASH_HUB_URL` overrides), keeps live agents only (status ≠ gone; name, status, task, last tool + arg, last text
   clipped to 300 chars, age, cpu, rss), 2 s server cache, 1 s timeout; hub down → `available: false` + the error,
   HTTP 200 (the pane shows "hub down"). Tests: `dashboard/tests/test_api_overview_agents.py`; `openapi.json` and
   `src/api/openapi.d.ts` regenerated.
7. **Density** (base font 12 px, rows 22 px), at 1440 × 1080 and 1920 × 1080: Ledger shows **43** rows; Research pool
   capacity **41** rows (30 hypotheses exist, all visible); Backtest run registry capacity **31** rows (4 runs exist)
   with the newest run's detail beside it. (Measured with `?measure=1`, below.)
8. Kept: Kado tokens, keyboard layer, palette, PRT tables, charts, SSE, tests (updated, more added).
9. Screenshots: the 24 names at 1440 × 1080 replaced; `screenshots/1920x1080/` = overview, research, backtest-run,
   execution-sim, data-table, ledger; the DASH-UX-002 set is in `screenshots/before-ux3/` (and the DASH-INT-001 set in
   `screenshots/before/`). 18-execution-risk is now the sim grid (risk checks + limits are panes of it) in Kado light.

### Coordinator amendment (same task)

- **Visual style.** Status = glyph + text in the intent colour on the plain surface (`.k-intent` has no fill, no
  radius; light mode uses darker intent text for contrast); fills remain only for the focused row and intent title
  strips (order ticket, launch, risk decision, as-of). Buttons and inputs square and flat. Links in the accent only.
  Header cells Kado header bg + bold 0.9 em (unchanged). Numbers right-aligned tabular (unchanged). Charts thin
  (2-px lines; only the drawdown area is filled), no chart pane taller than 240 px except the two diagram/grid views
  (heat map = a table of coloured cells; ETL stage DAG / OMS lifecycle graphs scroll inside their pane). Removed glyph
  noise: `■` on the kill switch, intent icons in titles, the palette's `:` icon, `ⓘ` (now a small "notes" link).
- **Interaction / speed.** Every successful GET is cached by URL in memory + `sessionStorage` (≤ 512 kB per body);
  `useApi` starts a view from the cached body (`urlOf(fn)` learns the URL without sending) and shows a small
  "● updating…" mark while the request is in flight — no blanking, no dimming; `prefetch()` warms the top-level data
  of every route on `requestIdleCallback` after the first paint. Revisits paint from the cache on the first frame
  (a cold first visit still waits for the API). Tables: Enter opens the detail **in a pane** (Research card, Backtest
  run, Ledger record, Data table / instrument, sources, snapshots, configs, gates, features, sweeps, jobs log, PnL
  daily-bars run) — the full-page routes stay reachable via "full page"; **Space** picks rows, **y** copies the
  focused cell, **o** shows the focused row's raw record (JSON overlay), **Esc** closes it and returns focus to the
  table. Palette actions: launch run (focuses the launcher), new sim session, verify ledger chain, toggle theme.
  Live cells flash on jobs, OMS orders / fills / positions / audit / sessions, overview pipeline / ledger tail /
  agents / families, run registry, PnL comparison. Persistent **status line** (bottom, 18 px): focused table · row /
  rows · column · picked, last update age, key hints.
- **Content.** Overview answers "what is the loop doing": N and hypotheses by family, running Orca workers, frozen
  gate items grid, data coverage, ledger tail, jobs (data freshness per table: first / last month for series tables only — see Known gaps). Research card = the
  status / verdict / 8 card fields / kill record as a two-column key / value first, then the K-line table, markdown
  only in the collapsible Documents pane. Backtest run = stats key / value beside a small cumulative-PnL chart, then
  costs-by-instrument, daily PnL and the fills (artifacts) tables. PnL opens on the all-runs comparison (every
  succeeded run plotted, ≤ 8) with the comparison table as the run picker, plus drawdown, daily, monthly-by-run and
  by-instrument tables. Execution = positions / orders / fills / risk / audit in one grid, lifecycle as a small side
  pane. Banner paragraphs: one strip per page; no explanatory prose in pane bodies.

### Viewport fill (measured)

`?measure=1` loads `src/lib/measure.ts` (code-split, never loaded otherwise); after 6 s it writes a JSON report that a
headless `chrome --headless=new --dump-dom --virtual-time-budget=12000` reads (window sized so `innerWidth × innerHeight`
is exactly 1440 × 1080 / 1920 × 1080). *Page overflow* = max(`documentElement.scrollHeight`, `body.scrollHeight`) −
`innerHeight`. *Empty* = for every leaf pane, the area between its last painted element and its bottom edge, split
into *blank* (panes without a table) and *empty table rows* (zebra rows under a table that has fewer rows than fit —
data-limited, e.g. 4 runs, 6 builds, 0 ML candidates). *Largest empty rect* = the biggest such area (by inspection of
the same report). API from this worktree on :8766 with a copy of the live run registry and six sim orders sent through
`POST /api/oms/sessions/{id}/orders` (the ticket's call) before the Execution capture.

| route | 1440×1080: body scrollH / innerH · overflow | blank | empty table rows | **total empty** | largest empty rect (1440) | 1920×1080: overflow · blank · rows · **total** |
|---|---|---|---|---|---|---|
| `/` | 1080 / 1080 · 0 px | 0.8 % | 1.1 % | **1.9 %** | Hypotheses by family · N = 0 — 444×26 px (0.7 %) | 0 px · 0.8 % · 1.1 % · **1.9 %** |
| `/data` | 1080 / 1080 · 0 px | 0.1 % | 9.8 % | **10 %** | Years — 499×179 px (5.7 %) | 0 px · 0.1 % · 9.5 % · **9.6 %** |
| `/data/tables/options_eod` | 1080 / 1080 · 0 px | 0.1 % | 21.3 % | **21.5 %** | As-of query — Store.as_of(T, i — 999×233 px (15 %) | 0 px · 0.1 % · 23.6 % · **23.8 %** |
| `/data/sources` | 1080 / 1080 · 0 px | 19.9 % | 27.1 % | **47 %** | Sources — readers registered i — 979×431 px (27.1 %) | 0 px · 14.9 % · 30.3 % · **45.3 %** |
| `/data/snapshots` | 1080 / 1080 · 0 px | 0.1 % | 51.9 % | **52.1 %** | Diff two snapshots — 651×670 px (28 %) | 0 px · 0.1 % · 52.3 % · **52.4 %** |
| `/data/raw` | 1080 / 1080 · 0 px | 0.1 % | 21.1 % | **21.2 %** | Notes (CUTOFF.json) — 420×783 px (21.1 %) | 0 px · 0.1 % · 15.9 % · **15.9 %** |
| `/etl` | 1080 / 1080 · 0 px | 0 % | 8.7 % | **8.7 %** | Stages — 791×171 px (8.7 %) | 0 px · 0 % · 8.8 % · **8.8 %** |
| `/etl?tab=quarantine` | 1080 / 1080 · 0 px | 1.4 % | 15.4 % | **16.8 %** | Rules — 622×386 px (15.4 %) | 0 px · 1.4 % · 15.5 % · **16.9 %** |
| `/etl?tab=gaps` | 1080 / 1080 · 0 px | 0 % | 0 % | **0 %** | Explained gaps (A5 completenes — 1400×0 px (0 %) | 0 px · 0 % · 0 % · **0 %** |
| `/etl?tab=recon` | 1080 / 1080 · 0 px | 0.1 % | 25.2 % | **25.3 %** | Breaks by month — 651×299 px (12.5 %) | 0 px · 0.1 % · 25.4 % · **25.5 %** |
| `/etl?tab=builds` | 1080 / 1080 · 0 px | 1.1 % | 54.4 % | **55.5 %** | Builds timeline — 1400×604 px (54.4 %) | 0 px · 1.1 % · 54.8 % · **55.8 %** |
| `/research` | 1080 / 1080 · 0 px | 0.3 % | 0 % | **0.3 %** | Heat map — hypotheses × sample — 503×7 px (0.2 %) | 0 px · 0.3 % · 0 % · **0.3 %** |
| `/research/F3-000012` | 1080 / 1080 · 0 px | 0.1 % | 0 % | **0.1 %** | ? — 700×3 px (0.1 %) | 0 px · 0.1 % · 0 % · **0.1 %** |
| `/research/features` | 1080 / 1080 · 0 px | 22.1 % | 49.6 % | **71.7 %** | Feature registry — features/re — 933×827 px (49.6 %) | 0 px · 22.3 % · 50 % · **72.2 %** |
| `/research/ml` | 1080 / 1080 · 0 px | 85.2 % | 0 % | **85.2 %** | F4 ML candidates — MinBTL: yea — 1400×947 px (85.2 %) | 0 px · 85.9 % · 0 % · **85.9 %** |
| `/research/volagent` | 1080 / 1080 · 0 px | 28.2 % | 24.2 % | **52.3 %** | OOS net Sharpe (mean of 5 CPCV — 763×570 px (28 %) | 0 px · 28.4 % · 24.3 % · **52.7 %** |
| `/research/sweeps` | 1080 / 1080 · 0 px | 0 % | 0 % | **0 %** | Sweep notes (research/<sweep>/ — 733×0 px (0 %) | 0 px · 0 % · 0 % · **0 %** |
| `/backtest` | 1080 / 1080 · 0 px | 2.4 % | 2.1 % | **4.5 %** | Launch a run → job — 325×105 px (2.2 %) | 0 px · 2.4 % · 2.1 % · **4.6 %** |
| `/backtest/runs/20261115T170139-i…` | 1080 / 1080 · 0 px | 0.3 % | 0.1 % | **0.5 %** | Cumulative net PnL (USD) — 839×3 px (0.2 %) | 0 px · 0.3 % · 0.1 % · **0.4 %** |
| `/backtest/configs` | 1080 / 1080 · 0 px | 0 % | 21.9 % | **21.9 %** | Configs (read-only, desk-wide) — 420×811 px (21.9 %) | 0 px · 0 % · 16.4 % · **16.4 %** |
| `/backtest/gates` | 1080 / 1080 · 0 px | 1.2 % | 16.2 % | **17.4 %** | D1 — trend across gate files — 733×344 px (16.2 %) | 0 px · 1.2 % · 16.3 % · **17.6 %** |
| `/execution` | 1080 / 1080 · 0 px | 7.3 % | 21.3 % | **28.6 %** | Sim sessions (this API process — 420×294 px (7.9 %) | 0 px · 5.5 % · 23.4 % · **28.9 %** |
| `/execution?tab=model` | 1080 / 1080 · 0 px | 11.8 % | 34.8 % | **46.6 %** | Candidate contract (CANDIDATE. — 763×591 px (29 %) | 0 px · 11.9 % · 35 % · **46.9 %** |
| `/execution?tab=lifecycle` | 1080 / 1080 · 0 px | 40.3 % | 0 % | **40.3 %** | Order lifecycle — 15 OrdStatus — 933×410 px (24.6 %) | 0 px · 40.6 % · 0 % · **40.6 %** |
| `/pnl` | 1080 / 1080 · 0 px | 0.5 % | 6.2 % | **6.8 %** | Monthly net PnL by run (USD) — 622×146 px (5.8 %) | 0 px · 0.5 % · 6.3 % · **6.8 %** |
| `/ledger` | 1080 / 1080 · 0 px | 4.8 % | 2.4 % | **7.1 %** | Record seq 185 — 531×140 px (4.8 %) | 0 px · 4.8 % · 2.4 % · **7.2 %** |
| `/jobs` | 1080 / 1080 · 0 px | 0 % | 14.5 % | **14.5 %** | Jobs — backtests, OMS sims, ch — 1400×162 px (14.5 %) | 0 px · 0 % · 14.6 % · **14.6 %** |

Reading it: the main pages are ≤ 7 % (Overview 1.9, Research 0.3, hypothesis 0.1, Backtest 4.5, run 0.5, PnL 6.8,
Ledger 7.1, sweeps / gaps 0); what remains above ~5 % elsewhere is almost entirely empty table rows of short tables
(builds 6 rows, snapshot diff 13 rows, sources 23 rows, feature registry, ML candidates = 0 (empty-state text), Vol-agent
heat map and the OMS lifecycle graph whose fixed-size drawings are smaller than their pane). Nothing anywhere is a
page-level scroll.

## Pages (DESIGN §3) and screenshots

| route | page | screenshot |
|---|---|---|
| `/` | Overview: SVG system map raw → ETL → canonical → features → research → engine → judge gates → OMS (nodes navigate), live tiles (10 s poll), latest frozen audit A–D, banners, running jobs | [01](screenshots/01-overview.png) |
| `/data` | tables grid | [02](screenshots/02-data-tables.png) |
| `/data/tables/:name` | schema (contract columns first) + PIT rule, sources with REAL/ASSUMED delay quantiles, instruments (server search, virtualized), coverage (rows by year, thin bars), **as-of query** (T, instruments, fields, limit → virtualized result, server + round-trip ms, truncation) | [03](screenshots/03-data-table-detail.png) |
| `/data/sources` | sources with REAL/ASSUMED badges | [04](screenshots/04-data-sources.png) |
| `/data/snapshots` | list, detail, diff of two (`?a=&b=`) | [05](screenshots/05-data-snapshots.png) |
| `/data/raw` | CUTOFF.json sources, SHA256SUMS count, cutoff | [06](screenshots/06-data-raw.png) |
| `/etl` | tabs: stage DAG (sources → stages, row flows on hover) · quarantine (source × reason sequential count grid → filtered rows table; rules) · explained gaps · recon (pairs / breaks / unexplained / informational) · builds (wall + RSS lines, timeline table) | [07](screenshots/07-etl-dag.png) [08](screenshots/08-etl-quarantine.png) [09](screenshots/09-etl-recon.png) |
| `/research` | banner, ranking panel (pre-registered K1 line, "not a validated model"), **heat map** hypotheses × samples, pool table with family/status filters | [10](screenshots/10-research-ranking-heatmap.png) [23 light](screenshots/23-research-heatmap-light.png) |
| `/research/:id` | card fields, kill record, K-line table, card / debate / killed markdown (tables preserved), script outputs | [11](screenshots/11-research-hypothesis.png) |
| `/research/features` `/research/ml` `/research/sweeps` | registry; F4 candidates + MinBTL; sweep notes + markdown reader | [12](screenshots/12-research-sweeps.png) |
| `/research/volagent` | Vol agent tab (VOL-ML-001): EXPLORATION banner, N / PBO / DSR / MinBTL tiles, SR heat map (HeatMap with `scale={SR_SCALE}`: breaks 0.25 / 0.5 / 1, threshold 0.5 at 1x) by payoff × cost and per CPCV path, baselines table, pre-committed rules | — |
| `/backtest` | engine / costs / risk versions with sha256, config YAML viewer, strategies registry, launch form → job with live SSE log, run registry (5 s poll) | [13](screenshots/13-backtest-engine.png) |
| `/backtest/runs/:id` | stats tiles, cumulative PnL (crosshair tooltip), drawdown area, cost breakdown (stacked, 2 px gaps), PnL by instrument, timing, final positions, fills/orders/positions/settlements virtualized | [14](screenshots/14-backtest-run.png) |
| `/backtest/gates` | gate files table, components × items grid (status colour + icon + label), item detail + metrics, per-item trend sparkline (elapsed_s line + status ticks) | [15](screenshots/15-backtest-gates.png) |
| `/execution` | tabs: **sim session** (create / select session, order ticket, risk decision with each check's observed vs limit, orders / fills / positions live from SSE, cancel, kill switch with confirm, audit chain + verify) · strategy model (candidate contract, deploy gate, enable ticket) · OMS lifecycle (state graph from `transitions`) · risk checks + limits · exec algos | [16](screenshots/16-execution-sim.png) [17](screenshots/17-execution-lifecycle.png) [18](screenshots/18-execution-risk.png) [19](screenshots/19-execution-model.png) |
| `/pnl` | run selector (≤ 8, colour follows the run), cumulative lines (one axis, legend + end labels), daily bars, gross vs costs stacked, by-instrument small multiples on one shared scale, turnover, judge D tiles from a chosen gate file, banner | [20](screenshots/20-pnl.png) [24 light](screenshots/24-pnl-light.png) |
| `/ledger` | records (kind / family / trial filters), payload viewer following row focus, chain verify, gate audit files | [21](screenshots/21-ledger.png) |
| `/jobs`, `/jobs/:id` | jobs list (3 s poll), live log over SSE, cancel | [22](screenshots/22-jobs.png) |

Honesty banners (DESIGN §1.8), rendered as Kado devbars (warning intent): PnL UNVALIDATED (Overview, run detail, PnL — the API's `banner` text wins when
present); hypotheses closed / N = 0 / no Gate 0 (Overview, Research, hypothesis, ML — counts come from
`/api/overview`); toy strategies only (Backtest); simulation only (Execution).

## Design system (Kado)

Source: Jane Street's Bonsai repository v0.17.0 (MIT) — `web_ui/kado/src/{kado.ml,top_level_styles.ml,cards*,tabs*,
buttons*,devbar*}`, `web_ui/view/src/{table.ml,constants.ml}`, `web_ui/partial_render_table/src/*.mli` — summarised in
`research/2026-11-15-dashboard/R-Peer-004-kado-jane-street-ui-design-system.md`. The constants live in one file,
`src/theme/kado.ts`, copied verbatim; `installKadoTokens()` (main.tsx) injects them as CSS variables
(`--kado-*`, `@layer kado-tokens`) on `:root` / `:root[data-theme="dark"]` (default) and `:root[data-theme="light"]`.
`src/theme/kado.test.ts` checks that every hex of the table below is exposed in both modes.

### Constants

| role | dark (`kado`, default) | light (`kado (light)`) | CSS variable |
|---|---|---|---|
| page background / primary fg | `#1a1d21` / `#d1d2d3` | `#e5e2de` / `#101c28` | `--kado-bg` `--kado-fg` |
| extreme (panel body, chart surface) | bg `#14181c`, fg `#e2e3e4` | bg `#f0eeec`, fg `#101c28` | `--kado-extreme-bg` `--kado-extreme-fg` |
| extreme_primary_border (panels, table body) | `#313943` | `#313943` | `--kado-border` `--kado-body-border` |
| table header row | bg `#0b0e11`, fg primary, border `#313943` | bg `#312516`, fg `#f7dec5`, border `#775a34` | `--kado-header-*` |
| table even / odd row | `#21242a` / page bg | `#d9d0c4` (fg `#070e16`) / page bg | `--kado-row-even-*` `--kado-row-odd-*` |
| focused row & cell | bg `#4b3038`, border `#774856` | bg `#7D648A`, border `#313943` | `--kado-focus-*` |
| accent / selection / info | `#1ba1f2` (black text) | same | `--kado-accent` `--intent-info-*` |
| success / warning / error | `#57c961` black / `#ffbe01` black / `#f2581b` white | same | `--intent-*-bg/fg` |
| form error toggle / message | `#f54646`; black on `pink`, border `red` | same | `--kado-form-error-*` |
| tooltip | black on `azure`, border `darkblue`, toggle `blue` | same | `--kado-tooltip-*` |
| devbar first stripe | `#343434` | same | `--kado-devbar-c1` |
| font | Inter, features `"tnum", "zero", "ss02", "cv09"`; base 12 px; small 0.8 em, large 1.2 em | same | `:root` |
| `::selection` / `accent-color` | `#1ba1f2` with white text / `#1ba1f2` | same | `kado-base` layer |

App aliases used by pages and charts: `--surface` = extreme bg, `--plane` = page bg, `--raised` = even-row bg,
`--ink` = primary fg, `--border` = extreme_primary_border, `--focus-row` = focused-row bg, `--status-*` = intents.

CSS layers (`src/index.css`): `kado-tokens, theme, base, kado-base, components, kado-components, utilities, kado-app`
— the Kado element and component rules sit above Tailwind's preflight and below its utilities, so a page can adjust
a panel with a utility class without specificity fights. Nothing is unlayered.

### Components and behaviours

- **Shell**: a 22-px top bar in the table-header colours (app · page · snapshot · built · as-of (flashes on refresh) ·
  api status chip · running-jobs chip · `:` palette · theme · `?`) and a 40-px page rail (shortcut letters; `»` expands
  it to 132 px with labels, persisted). Page margin 2 px.
- **Panels** (`Card`, cards.ml): extreme colours, 1-px `#313943` border, bold 11-px title strip; `intent` colours the
  strip (order ticket = info, risk decision = success / error, API banners = warning). No shadows, no radius, no gaps:
  panels share borders (`.k-stack`, `.k-grid`) or sit in split panes.
- **SplitPane**: two panes, a 3-px divider (`role="separator"`, keyboard-resizable, drag, double-click reset), split
  remembered per pane id. Used by Execution sim (4 nested), Research, Ledger, Jobs.
- **Devbars** (devbar.ml): honesty banners are 14-px strips — lead chip `▲ LABEL` in the warning intent, the full
  sentence, then the label repeated over `#343434` / intent stripes. `wrap` variant inside narrow panels.
- **Tabs** (tabs.ml): text buttons in an hbox with a 0.5 em gap, unselected at 50 % opacity, selected underlined.
- **Tables** (view/table.ml + partial_render_table): header bold 0.9 em in the header colours, 1-px borders, zebra
  rows, 22-px rows (12 px × 1.25 + Kado's 0.3 em padding ≈ 22.6), right-aligned tabular numbers (auto for numeric
  columns), sticky header, two-level header from column groups, single-column sort (click; second click reverses;
  never cleared), an as-you-type filter box on every table (AND of whitespace tokens across cells) with row count,
  sort and focused-row readout, row focus + cell focus in `#4b3038` / `#774856` (light `#7D648A`), column widths
  measured from the header and a 200-row sample, drag-to-resize column edges, virtualized (only rows in view + 10).
- **Flash on change** (`src/lib/flash.tsx`): a cell / value whose content changes gets a 0.9 s background
  transition from the accent `#1ba1f2`. Live tables: OMS orders, fills, positions, audit; jobs (Overview, Jobs); run
  registry; plus the Overview tiles, the sim-session tiles and the top bar. First paint and the first value after a
  loading placeholder never flash.
- **Command palette** (`:` / Ctrl-K): pages (16), tables, hypotheses and runs (loaded once per session), instruments
  (debounced server search on every table's existing `/api/data/tables/{name}/instruments?q=`, ≥ 2 characters),
  ledger seqs; ranking exact > prefix > word prefix > substring > subsequence, label weighted ×2 (`src/lib/commands.ts`).
- **Forms** (view/form.ml): `FormTable` / `FormRow` = label | input rows; a field error shows a `⚠` toggle in
  `#f54646` and a black-on-pink message it hides / shows; `?` toggles show an azure tooltip. Applied to the as-of
  query (T, instruments, limit, fields), the run launcher (strategy, config, seed) and the OMS order ticket
  (instrument vs the session's reference prices, side, qty, type, limit price, tag); invalid forms do not submit.
- **Intents** are reserved for state, always icon + label: PASS ✓ success, FAIL ✕ error, ERROR ! error,
  NOT_IMPL ◌ warning, SKIPPED – neutral outline; jobs running ● info, succeeded ✓ success, failed ✕ error, queued /
  cancelled neutral; risk checks per check; never a chart series.
- **Charts** keep d3 SVG; axis text, grid and chrome use the Kado tokens (`--muted`/`--ink-2` derived from the Kado
  fg, grid = `#313943` in dark), the chart surface is the extreme bg, tooltips are extreme-coloured with an accent
  border. Series colours are unchanged (`palette.ts`), validated against the Kado surfaces below.

### Density, before → after (1080-px-tall viewport)

| measure | before (DASH-INT-001) | after (Kado) |
|---|---|---|
| base font | 12 px system-ui | 12 px Inter (tnum, zero, ss02, cv09) |
| table row | 22 px | 22 px (Kado 0.3 em padding) |
| `/ledger` records visible on one screen | 23 (a 520-px table in a card) | **43** records + 15 gate-file rows + the record detail, no page scroll |
| `/execution` sim session | tiles, ticket, risk, 4 orders, 2 fills, 2 positions, 6 audit rows; page scrolls | tiles, ticket, risk, orders (11-row pane), fills + positions, audit (10-row pane) on one screen; every pane scrolls on its own |
| `/research` heat map | 20-px rows, 2-px gaps, 44-px header, 6-px family bands: 660 px for 30 × 5, below the ranking (≈ 20 rows in the first screen) | 15-px rows, 1-px gaps, 18-px header, 3-px bands: 478 px, all 30 rows beside ranking + K1 bars + pool on the first screen |
| chrome above content | 132-px sidebar; 31-px page header with snapshot / as-of | 40-px rail; 22-px top bar + 20-px page strip |

### Screenshots, before / after

| page | before | after |
|---|---|---|
| Overview | [before](screenshots/before/01-overview.png) | [after](screenshots/01-overview.png) |
| Data · tables / detail / sources / snapshots / raw | [02](screenshots/before/02-data-tables.png) [03](screenshots/before/03-data-table-detail.png) [04](screenshots/before/04-data-sources.png) [05](screenshots/before/05-data-snapshots.png) [06](screenshots/before/06-data-raw.png) | [02](screenshots/02-data-tables.png) [03](screenshots/03-data-table-detail.png) [04](screenshots/04-data-sources.png) [05](screenshots/05-data-snapshots.png) [06](screenshots/06-data-raw.png) |
| ETL · DAG / quarantine / recon | [07](screenshots/before/07-etl-dag.png) [08](screenshots/before/08-etl-quarantine.png) [09](screenshots/before/09-etl-recon.png) | [07](screenshots/07-etl-dag.png) [08](screenshots/08-etl-quarantine.png) [09](screenshots/09-etl-recon.png) |
| Research · heat map / hypothesis / sweeps | [10](screenshots/before/10-research-ranking-heatmap.png) [11](screenshots/before/11-research-hypothesis.png) [12](screenshots/before/12-research-sweeps.png) | [10](screenshots/10-research-ranking-heatmap.png) [11](screenshots/11-research-hypothesis.png) [12](screenshots/12-research-sweeps.png) |
| Backtest · engine / run / gates | [13](screenshots/before/13-backtest-engine.png) [14](screenshots/before/14-backtest-run.png) [15](screenshots/before/15-backtest-gates.png) | [13](screenshots/13-backtest-engine.png) [14](screenshots/14-backtest-run.png) [15](screenshots/15-backtest-gates.png) |
| Execution · sim / lifecycle / risk / model | [16](screenshots/before/16-execution-sim.png) [17](screenshots/before/17-execution-lifecycle.png) [18](screenshots/before/18-execution-risk.png) [19](screenshots/before/19-execution-model.png) | [16](screenshots/16-execution-sim.png) [17](screenshots/17-execution-lifecycle.png) [18](screenshots/18-execution-risk.png) [19](screenshots/19-execution-model.png) |
| PnL / Ledger / Jobs | [20](screenshots/before/20-pnl.png) [21](screenshots/before/21-ledger.png) [22](screenshots/before/22-jobs.png) | [20](screenshots/20-pnl.png) [21](screenshots/21-ledger.png) [22](screenshots/22-jobs.png) |
| other theme | [23 dark](screenshots/before/23-research-heatmap-dark.png) [24 dark](screenshots/before/24-pnl-dark.png) | [23 light](screenshots/23-research-heatmap-light.png) [24 light](screenshots/24-pnl-light.png) |

How they were taken: `npm run build`, the API from this worktree on :8766 (`uv run uvicorn dashboard.api.main:app
--port 8766`, `DASH_VAR` = a copy of the DASH-INT-001 run registry so the four toy runs exist), headless Chrome
`--window-size=1440,1080 --virtual-time-budget=10000 --screenshot` on `http://localhost:8766/<route>?theme=…`. The sim
session's six orders were sent with `POST /api/oms/sessions/{id}/orders` (the call the ticket makes) before the
capture; a headless capture cannot click, so the risk-decision panel shows its empty state. Every route loads with no
console error.

### Palette validator on the Kado surfaces

Run from `~/quant/refs/dataviz-skill/scripts/` (pasted verbatim). No hard gate fails, so the series steps are unchanged.

```
$ node validate_palette.js "#3987e5,#d95926,#199e70,#c98500,#d55181,#0ca30c,#9085e9,#e66767" --mode dark --surface "#14181c"

Palette (dark, surface #14181c, categorical): 8 slots
  [PASS] Lightness band         all 8 inside L 0.48–0.67
  [PASS] Chroma floor           all 8 >= 0.1
  [PASS] CVD separation         worst adjacent #c98500↔#199e70 ΔE 8.4 (protan) · tritan 8.7
  [PASS] Normal-vision floor    worst adjacent #d55181↔#c98500 ΔE 19.3 (normal)
  [PASS] Contrast vs surface    all 8 >= 3:1

  → ALL CHECKS PASS  (CVD in the 6–8 floor band is legal ONLY with secondary encoding: direct labels, gaps, or texture)
  scope: categorical palettes only. For a lone status/text color check text contrast with this script's apca() or contrast(); for a sequential ramp, lightness monotonicity.

exit 0

$ node validate_palette.js "#2a78d6,#eb6834,#1baf7a,#eda100,#e87ba4,#008300,#6250d6,#e34948" --mode light --surface "#f0eeec"

Palette (light, surface #f0eeec, categorical): 8 slots
  [PASS] Lightness band         all 8 inside L 0.43–0.77
  [PASS] Chroma floor           all 8 >= 0.1
  [PASS] CVD separation         worst adjacent #eda100↔#1baf7a ΔE 9.1 (protan) · tritan 5.8
  [PASS] Normal-vision floor    worst adjacent #e87ba4↔#eda100 ΔE 19.6 (normal)
  [WARN] Contrast vs surface    below 3:1 — relief required (visible labels or table view): [["#eb6834",2.77],["#1baf7a",2.43],["#eda100",1.87],["#e87ba4",2.33]]

  → ALL CHECKS PASS  (CVD in the 6–8 floor band is legal ONLY with secondary encoding: direct labels, gaps, or texture)
  scope: categorical palettes only. For a lone status/text color check text contrast with this script's apca() or contrast(); for a sequential ramp, lightness monotonicity.

exit 0
```

Light mode: four slots are below 3:1 against `#f0eeec` (orange is new compared with `#fcfcfb`); the relief is the same
as before — every chart has the table view, multi-series charts have a legend, ≤ 4 line series get end labels, bars
carry value labels.

### Deviations from Kado (with reasons)

1. **Layer names are flat** (`kado-tokens`, `kado-components`, …) instead of Kado's `kado.app`: dotted names nest, so
   every `kado.*` sub-layer sorted with `kado.tokens` below Tailwind's preflight, which reset the panel borders.
2. **Secondary / muted text and the light-mode chart grid** are derived from Kado's own colours with `color-mix`
   (74 % / 55 % fg over bg; 22 % border over the extreme bg in light): Kado defines no muted token, and `#313943`
   gridlines on `#f0eeec` are too heavy for a recessive grid.
3. **Devbars do not scroll** (Kado's marquee animates): static strips are readable and respect reduced motion; the
   stripe layer is at 18 % so the sentence stays legible; the sentence is shown in full, not only the repeated label.
4. **Buttons are flat** (no 3D translate / `::after` depth): extreme colours, primary = info intent, danger = error
   intent, Kado's disabled stripes kept.
5. **Flash colour is the Kado accent** (`#1ba1f2`), not ts_gui's purple, as specified by the task.
6. **Rows are 22 px**, not 24: that is what Kado's own 0.3 em × 0.5 em padding gives at 12 px; 43 ledger rows fit.
7. **Home / End / PgUp / PgDn** go to a table only after it was clicked or focused (otherwise they scroll the page);
   j / k / h / l / arrows go to the active table as before.
8. **`filter={false}`** no longer hides the filter (every table has one); it only narrows the box.
9. **Inter** is the full variable font from the `inter-ui` package (352 kB), not a `@fontsource` subset: the subset
   drops `zero`, `ss02` and `cv09`.
10. **Screenshots are dark** (Kado's default); 23 / 24 are the light variants and were renamed `…-light.png`.
11. Status → intent mapping is ours (Kado has four intents for five gate statuses): ERROR shares the error intent with
    FAIL and is told apart by its `!` icon; SKIPPED and queued / cancelled jobs are neutral outlines.

## Chart rules (dataviz method, unchanged)

- Surfaces, text and borders come from Kado (above). `src/theme/palette.ts` is the only source of chart SERIES
  colours; every hex is from `palette.md`; CSS variables `--series-*` on `:root[data-theme]`; dark steps are selected,
  not flipped.
- Categorical slots in fixed order, never cycled (`seriesColor` throws past 8); colour follows the entity (PnL run
  colour = index in the sorted registry, not its position in the selection).
- Status colours are the Kado intents, reserved for PASS / FAIL / ERROR / NOT_IMPLEMENTED / SKIPPED, job states and
  risk checks, always icon + label.
- Heat map: polarity → diverging blue ↔ red with the neutral gray midpoint for |t| < 1; three equal steps per arm
  (|t| 1–2, 2–3, ≥ 3), extreme step = the documented pole; the pre-registered threshold is a marked line on the scale
  legend; verdict glyph ✓ / ✕ / · in each cell in white or near-black by fill luminance; no-value cells are outlines.
  Quarantine source × reason uses the sequential blue ramp (log scale).
- Marks: 2 px lines, ≥ 8 px end markers with a 2 px surface ring, bars ≤ 24 px with 4 px rounded data ends square
  at the baseline, 2 px surface gaps in stacks and adjacent columns, hairline solid recessive grid, one y-axis only.
- Text wears text tokens (ink / ink-2 / muted), never series colours; identity comes from a swatch or line key.
- Every chart sits in a `ChartFrame` with a chart ⇄ table toggle (the table view is the accessible twin and the
  relief channel required by the light-mode contrast WARN below). Tooltips on hover and keyboard focus;
  crosshair on lines, per-mark hit targets on bars/cells.

### Palette validator output (DASH-WEB-001, against the dataviz reference surfaces)

The Kado-surface run is in "Design system (Kado)" above. Original run from `~/quant/refs/dataviz-skill/` (verbatim):

```
### categorical light (adjacent)
$ node validate_palette.js "#2a78d6,#eb6834,#1baf7a,#eda100,#e87ba4,#008300,#6250d6,#e34948" --mode light

Palette (light, surface #fcfcfb, categorical): 8 slots
  [PASS] Lightness band         all 8 inside L 0.43–0.77
  [PASS] Chroma floor           all 8 >= 0.1
  [PASS] CVD separation         worst adjacent #eda100↔#1baf7a ΔE 9.1 (protan) · tritan 5.8
  [PASS] Normal-vision floor    worst adjacent #e87ba4↔#eda100 ΔE 19.6 (normal)
  [WARN] Contrast vs surface    below 3:1 — relief required (visible labels or table view): [["#1baf7a",2.74],["#eda100",2.11],["#e87ba4",2.62]]

  → ALL CHECKS PASS  (CVD in the 6–8 floor band is legal ONLY with secondary encoding: direct labels, gaps, or texture)
exit 0

### categorical dark (adjacent)
$ node validate_palette.js "#3987e5,#d95926,#199e70,#c98500,#d55181,#0ca30c,#9085e9,#e66767" --mode dark --surface "#1a1a19"

Palette (dark, surface #1a1a19, categorical): 8 slots
  [PASS] Lightness band         all 8 inside L 0.48–0.67
  [PASS] Chroma floor           all 8 >= 0.1
  [PASS] CVD separation         worst adjacent #c98500↔#199e70 ΔE 8.4 (protan) · tritan 8.7
  [PASS] Normal-vision floor    worst adjacent #d55181↔#c98500 ΔE 19.3 (normal)
  [PASS] Contrast vs surface    all 8 >= 3:1

  → ALL CHECKS PASS
exit 0

### first three slots, all pairs (light / dark) — any chart where any two marks can meet
  light: [PASS] band, chroma; CVD worst all-pairs #1baf7a↔#eb6834 ΔE 9.2; normal-vision 24.0; [WARN] contrast #1baf7a 2.74 → relief (table view)
  dark:  [PASS] band, chroma; CVD worst all-pairs #199e70↔#d95926 ΔE 9.4; normal-vision 20.9; contrast all >= 3:1
exit 0 / exit 0
```

Relief for the light-mode contrast WARN (aqua, yellow, magenta < 3:1): every chart has the table view, multi-series
charts always have a legend, ≤ 4 line series get direct end labels, and bars carry value labels at the tip.
The diverging and sequential ramps are not categorical palettes (the validator would fail them by design); they are
covered by `src/theme/palette.test.ts` (monotone lightness per arm, exact neutral midpoint and poles, symmetry, dark
mode selected).

## Tests (`npm test` — 116 passing, 17 files)

DASH-UX-004 rewrote `App.test.tsx` (the primary + detail invariant over all 33 apps on load and after `j` + `Enter`,
deep links into detail panes, old tab URLs, Overview status table and Enter-to-app, Sim orders ticket via `n`, Risk
view toggle, Vol agent, Heat map chart ⇄ table, error / empty states, `g` + letter / Tab / Esc, help overlay with
the current app's keys on `?` / `F1` / `Ctrl ?`, the app palette, the 40-px rail, the one devbar line, theme
toggle, strip search) and added `src/apps/registry.test.ts` (registry uniqueness, chart apps, deep-route mapping,
fuzzy palette over apps, help groups). `layout.test.tsx` now tests the AppFrame (one strip, one primary region, the
detail adds exactly one region ≤ 40 %, table views are tabs of one table) and `statusRows`.

### Tests in DASH-UX-003 (103 passing, 16 files)

DASH-UX-003 adds `src/components/layout.test.tsx` (one-strip devbar, KvGrid, Pane notes overlay, AppGrid tracks,
`tablePx`, the URL cache + `urlOf`, Space / y / o keys, `seriesSpan`) and App tests for the Overview panes, the
hub-down state, the Execution grid with an auto-created session, palette actions, the status line and the single
banner strip; App tests updated for the new layouts. Dashboard pytest: 52 passed (+3 for `/api/overview/agents`).
`npm run build`: 0 errors; `npm run lint`: clean.

### Tests before DASH-UX-003 (91 passing, 15 files)

- `src/theme/kado.test.ts` — every Kado hex of the constants table is exposed as a CSS variable in both modes; spot
  checks against kado.ml; the token stylesheet is layered, dark is the default; surfaces / intents map onto Kado.
- `src/lib/tableNav.test.ts` — row + cell focus moves (j/k/h/l, Home/End, PgUp/PgDn, clamping, first key), clamping
  after filtering, single-column sort (new column ascending, same column reversed, never cleared), as-you-type filter
  (case-insensitive AND of tokens), column width estimate.
- `src/components/DataTable.test.tsx` — with a stubbed layout so rows paint: two-level header from column groups,
  numbers right-aligned, header-click sort and reverse, filter + count + Esc, click focus then j / l / End / k through
  the focus registry, `s` sorts by the focused column, Enter opens, live cells flash only when changed, resize handles.
- `src/lib/flash.test.tsx` — change tracker (no flash on first sight / after a loading placeholder; counts changes),
  `<Flash>` re-keys and gets `.flash` on change.
- `src/lib/commands.test.ts` — palette ranking (exact > prefix > word prefix > substring > subsequence), AND of
  tokens, kind names, pages by name, ledger seq parsing.
- `src/components/SplitPane.test.tsx` — divider keyboard steps and limits; separator role / aria-valuenow.
- `src/components/forms.test.tsx` — form table rows, `#f54646` error toggle hides / shows the message, azure tooltip;
  order-ticket and as-of validation.
- `src/App.test.tsx` — the app against the msw handlers in node: loading → loaded, contract error rendering, empty
  state, `g d` → `j` → `Enter`, `?` sheet, `/` focus + typing isolation, palette (`:` opens, ranks, Enter navigates,
  Ctrl-K, ledger seq, tables from the API), top bar + 40-px rail, banners are warning devbars.
- `src/api/openapi.test.ts`, `src/api/client.test.ts`, `src/api/stream.test.ts`, `src/lib/keyboard.test.ts` (now with
  the table keys and `:`), `src/lib/markdown.test.ts`, `src/theme/palette.test.ts` — as before.
- `src/components/snapshots.test.tsx` — HeatMapChart, OMS lifecycle graph, DataTable snapshots (updated for the Kado
  markup), cell colour / sort / filter assertions.

`npm run build`: 0 TypeScript errors (JS 561 kB, CSS 29 kB, font 352 kB). `npm run lint`: clean. Dashboard pytest
(`uv run pytest dashboard/tests`): 47 passed, unchanged.

## Decisions and deviations from the contract (with reasons)

1. **Types are generated** (`src/api/openapi.d.ts`); `src/api/types.ts` only aliases them
   (`TableSummary = components["schemas"]["TableSummary"]`, …). Hand-written shapes remain where the backend declares
   an open object: the full gate JSON (`GateFile` / `GateComponent` / `GateItem`; the schema's `GateFile` is the list
   row and is exported as `GateFileSummary`), quarantine rows, recon pairs / breaks (mirroring
   `<snapshot>.recon.json`). Request bodies with a server default (`AsOfRequest.limit`, `RunCreate.seed`,
   `SessionCreate`) are made optional on the client (openapi-typescript marks defaulted fields required).
   openapi-typescript 7 declares a TypeScript 5 peer; `package.json` overrides it to the project's TypeScript 6.
2. **SSE** is read with `fetch` + a streaming parser instead of `EventSource` — same wire format (`event:` / `data:`),
   but abortable and testable; the same code reads sse-starlette and the msw mock.
3. **Diverging ramp**: palette.md documents only the two poles and the neutral midpoint, so the inner steps are
   interpolated in CIELAB between documented values (equal steps per arm; extreme step = the pole). Recorded here
   because §6 of the colour formula says "documented palette only".
4. **Ink inside fills**: palette.md picks white/near-black by APCA; `inkOn` uses a 2.4:1 white-contrast cut that
   reproduces every documented categorical and status choice in both modes (tested), and applies it to heat cells.
5. **Coverage** is per instrument (rows by year), because `GET …/coverage?instrument=` is per instrument; the
   instrument × year matrix of §3 would need one request per instrument.
6. **ETL "completeness"** (named in §3) has no endpoint in §4, so it is not a separate section; A5 completeness
   status is visible on the gates page and explained gaps have their own tab.
7. **Gate item trend** is shown for the selected item (`/gates/items?item=` is one item per call), not as a
   sparkline in every grid cell (that would be ~53 requests per file).
8. **Exec algos**: the contract returns names only; the one-line schedule descriptions are static UI text.
9. **Live tiles** poll `/api/overview` every 10 s (no overview stream in §4); polls refresh silently (no dimming),
   explicit reloads hold the previous render at reduced opacity.
10. **Header "as of"** = the wall time the page's live data was last refreshed; "built" = snapshot creation time.
11. Added `g o` (Overview) and `t` (theme) shortcuts; chord window 1.2 s.
12. **Mock fixtures** follow the real API's shapes (regenerated in DASH-INT-001): structural facts are copied from the repo's code/docs (13 table names, nine contract columns,
    21 source names, OMS states + the 69 `transition_triples()`, risk check names, risk.yaml limits, gate item ids,
    hypothesis ids/titles); values are seeded random except a few t-stats quoted in hub messages. They are MOCK and
    must not be cited.

## Known gaps

- DASH-UX-003: see "Viewport fill" — short tables leave zebra rows on secondary pages; the coverage pane's first /
  last month is only known for series-partitioned tables (no API field for instrument-partitioned tables; the brief
  allowed one new endpoint, the hub proxy). The cache makes revisits instant; a cold first visit still waits for the API
  (no server-side render). The risk-decision pane shows a decision only for orders sent from this browser tab (the
  stream's risk events carry pass / fail only).

- Single 534 kB JS chunk (165 kB gzip); no route-level code splitting (every route paints data < 350 ms anyway).
- The ETL stage DAG is wider than the card (11 stage columns): it scrolls horizontally.
- Coverage of an instrument above the backend's Store cap (e.g. ES.c.0, 5.2 M bars) has no rows per year, only files
  per year (backend decision; the page says so).
- OMS sim sessions live in the API process; after an API restart they are `archived` (audit chain + verify only).
- Texture fills (CVD / print / forced-colors channel) are not implemented; identity relies on legend + direct labels
  + table view.
- Sim session cash tile refreshes on the 4 s poll (orders / fills / positions update instantly from the stream).
- In jsdom the virtualizer paints no rows unless the test stubs the element size (`DataTable.test.tsx` does).
- Screenshots are one 1440 × 1080 viewport per page; pages that scroll (Overview, Data detail, Backtest run, PnL) show
  their first screen. The sim-session screenshot cannot show a risk decision (headless capture cannot click Submit).
- Split-pane fractions are stored per browser (`localStorage["qvr.split.<id>"]`), not desk-wide.

## Integration with the real API (DASH-INT-001)

Every field mismatch `tsc` reported after the switch to generated types, and the ones that hid behind `as` casts and
only showed on the real data, was fixed on the **front-end side**: each is a shape DESIGN §4 leaves open, so none is a
backend contract violation.

| field / payload | was (UI assumption) | real API | changed |
|---|---|---|---|
| `OrderCreate.side` | `buy` / `sell` | `BUY` / `SELL` | web (ticket, mock) |
| OMS instrument | `ES.c.0` | session `ref_prices` roots `ES` / `VX` (`ES.c.0` fails `reference_price`) | web |
| OMS order rows | `ts`, `cum_qty`, `leaves_qty` | `submitted_at`, `filled_qty`, `accepted` | web |
| OMS fill rows | `fill_id` | no id → dedupe by (order, ts, qty, price) (every fill after the first was dropped) | web |
| OMS audit rows / events | `ts`; full record on the stream | `ts_ns`; stream sends `{seq, kind, hash}` → refetch | web |
| OMS `risk` stream event | full `checks[]` | `{order_id, ok, failed[]}` (checks come from the POST response) | web |
| `PagedRows.columns` | `string[]` | `{name, dtype}[]` | web |
| recon JSON | `pairs{name,left,right,comparisons,breaks}`, breaks `date/left/right/explained_by`, `silently_accepted[]`, `informational[]` | `pairs{primary,secondary,n_compared,n_exceed_threshold,threshold,window}`, breaks `day/primary/secondary/explained/reason`, `silently_accepted: number`, `informational: {}`, `threshold: {}` | web |
| `SourceInfo.delay_seconds` | number; REAL ⇔ not null | quantiles object; REAL/ASSUMED is `kind` (UI showed all 21 REAL) | web |
| `SourceInfo.raw_files` | count | glob string | web |
| `SnapshotDiff.instruments_added/removed` | id lists | counts; `rows_a/b` nullable | web |
| `SnapshotDetail.quarantine.by_source` | source → rows | source → reason → rows | web |
| `RunDetail.costs_by_instrument` | {half_spread, impact, fees} per instrument | total per instrument; split from `/api/pnl/runs` | web |
| `RunDetail.timing / summary / final_positions / pnl_by_instrument` | required maps | nullable, `timing` values unknown | web |
| `Coverage.years[].rows` | number | null above the Store cap, + `files`, `rows_source` | web |
| `RankItem.verdict` | `PASS/FAIL/NA` | the card's free text (`KILL (…)`) | web |
| `FeatureEntry.inputs` | `string[]` | `{table, instrument, fields}[]` | web |
| `MLCandidate.features` | `string[]` | `string[] \| string \| null` | web |
| `Overview.latest_audit`, `Build.wall_s/peak_rss_gb`, `GatePoint.elapsed_s`, `RunPnlSeries.gross/turnover`, `VersionedFile.history` | required | nullable | web |
| `AsOfResponse.columns[].dtype` | `timestamp[…]` | `datetime64[…]`; plus `total_rows` | web |
| `/api/etl/quarantine/rows?limit` | 5000 | ≤ 2000 (422) | web |
| ETL stages | lockbox guard last | `lockbox_guard` first | web (DAG layering) |
| SPA deep links | — | `StaticFiles(html=True)` 404'd `/research/F3-000012` on refresh | **api** (`spa.py` + test) |
| heat-map row F2-000011 | — | missing from `catalog/models.yaml` (killed after curation; test failing on master) | **catalog** |
