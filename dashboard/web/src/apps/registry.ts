/**
 * DASH-UX-004 workspace model: "one app = one job = one table" (R-Peer-005, the ts_gui picture). The rail, the
 * command palette and the `g` + letter chords list APPS, not pages. Every app is ONE primary view (a table, or one
 * chart with its own table) plus at most ONE detail pane opened with Enter. Pure data (no React) so the registry and
 * the chord map are unit-tested.
 */

export type AppGroup = "system" | "data" | "etl" | "research" | "backtest" | "execution" | "books";

export interface AppKey {
  keys: string[];
  what: string;
  join?: "then" | "or";
}

export interface AppDef {
  id: string;
  /** Bloomberg-style mnemonic typed on the command line (`HYPO <GO>`). */
  mn: string;
  /** Optional command-line arguments (`LDGR [seq]`). */
  args?: string;
  label: string;
  /** Two-letter rail mark (the tooltip carries the label and the chord). */
  initials: string;
  /** Second key of the `g` chord (case-sensitive: `g M` = ML candidates). */
  key: string;
  /** Route the app lives at (deep links below it open the detail pane). */
  path: string;
  group: AppGroup;
  /** One-line description: palette sub-text and rail tooltip. */
  sub: string;
  /** What the primary view is (README regions table, worker_done). */
  primary: string;
  /** Primary view kind: a table, or a chart with its table (Heat map, PnL compare). */
  kind: "table" | "chart+table" | "canvas";
  /** Shortcuts this app adds to the global and table keys (listed in the help overlay). */
  keys?: AppKey[];
}

const ENTER_DETAIL = (what: string): AppKey => ({ keys: ["Enter"], what: `open the focused row's ${what} in the detail pane (Esc closes)` });
const VIEW: AppKey = { keys: ["v"], what: "next table view (the view buttons in the strip)" };

export const APPS: AppDef[] = [
  { id: "overview", mn: "OVRV", label: "Overview", initials: "Ov", key: "o", path: "/", group: "system", sub: "status table: what the loop is doing now", primary: "status table (≈ 20 rows; Enter jumps to the row's app)", kind: "table", keys: [{ keys: ["Enter"], what: "jump to the app of the focused status row" }] },
  // data
  { id: "tables", mn: "DATA", args: "[table]", label: "Tables", initials: "Tb", key: "t", path: "/data", group: "data", sub: "canonical tables (Store.as_of)", primary: "canonical tables", kind: "table", keys: [ENTER_DETAIL("schema, delays and series")] },
  { id: "instruments", mn: "INST", args: "[table] [instrument]", label: "Instruments + as-of", initials: "In", key: "i", path: "/data/instruments", group: "data", sub: "instruments of a table, coverage, Store.as_of query", primary: "instruments of the chosen table (server search)", kind: "table", keys: [ENTER_DETAIL("coverage and as-of query")] },
  { id: "sources", mn: "SRC", label: "Sources", initials: "So", key: "s", path: "/data/sources", group: "data", sub: "REAL / ASSUMED delays per source", primary: "sources with delay quantiles", kind: "table", keys: [ENTER_DETAIL("record")] },
  { id: "snapshots", mn: "SNAP", label: "Snapshots", initials: "Sn", key: "n", path: "/data/snapshots", group: "data", sub: "manifests; diff against the previous snapshot", primary: "snapshot manifests", kind: "table", keys: [ENTER_DETAIL("manifest and diff")] },
  { id: "raw", mn: "RAW", label: "Raw store", initials: "Rw", key: "w", path: "/data/raw", group: "data", sub: "data/raw: CUTOFF.json + SHA256SUMS", primary: "raw sources (CUTOFF.json)", kind: "table", keys: [ENTER_DETAIL("record and the CUTOFF notes")] },
  // etl
  { id: "pipeline", mn: "PIPE", label: "Pipeline", initials: "Pl", key: "e", path: "/etl", group: "etl", sub: "ETL stages and source readers", primary: "ETL stages (view: source readers)", kind: "table", keys: [VIEW, ENTER_DETAIL("record")] },
  { id: "quarantine", mn: "QUAR", label: "Quarantine", initials: "Qu", key: "q", path: "/etl/quarantine", group: "etl", sub: "quarantined rows, by source × reason, rules", primary: "quarantined rows (views: by source × reason, rules)", kind: "table", keys: [VIEW, ENTER_DETAIL("raw row")] },
  { id: "gaps", mn: "GAPS", label: "Gaps", initials: "Gp", key: "g", path: "/etl/gaps", group: "etl", sub: "explained gaps (A5 exceptions)", primary: "explained gaps (server filter)", kind: "table", keys: [ENTER_DETAIL("record")] },
  { id: "recon", mn: "RECN", label: "Recon", initials: "Rc", key: "c", path: "/etl/recon", group: "etl", sub: "dual-source reconciliation: breaks, pairs", primary: "recon breaks (views: unexplained, pairs, by month, informational)", kind: "table", keys: [VIEW, ENTER_DETAIL("record")] },
  { id: "builds", mn: "BLD", label: "Builds", initials: "Bu", key: "u", path: "/etl/builds", group: "etl", sub: "warehouse rebuilds: wall time, peak RSS", primary: "build timeline", kind: "table", keys: [ENTER_DETAIL("record")] },
  // research
  { id: "hypotheses", mn: "HYPO", args: "[id]", label: "Hypotheses", initials: "Hy", key: "h", path: "/research", group: "research", sub: "the hypothesis pool, kill records", primary: "hypothesis pool", kind: "table", keys: [ENTER_DETAIL("card")] },
  { id: "heatmap", mn: "HEAT", label: "Heat map", initials: "Hm", key: "m", path: "/research/heatmap", group: "research", sub: "hypotheses × samples, pre-registered K1 t", primary: "heat map chart (view: its table)", kind: "chart+table", keys: [VIEW, ENTER_DETAIL("card")] },
  { id: "ranking", mn: "RANK", label: "Ranking", initials: "Rk", key: "k", path: "/research/ranking", group: "research", sub: "ranked by the pre-registered K1 line", primary: "ranking table", kind: "table", keys: [ENTER_DETAIL("card")] },
  { id: "features", mn: "FEAT", label: "Features", initials: "Fe", key: "f", path: "/research/features", group: "research", sub: "features/registry.yaml", primary: "feature registry", kind: "table", keys: [ENTER_DETAIL("record")] },
  { id: "ml", mn: "ML", label: "ML candidates", initials: "ML", key: "M", path: "/research/ml", group: "research", sub: "F4 candidates + MinBTL", primary: "F4 ML candidates", kind: "table" },
  { id: "sweeps", mn: "SWP", label: "Sweeps", initials: "Sw", key: "S", path: "/research/sweeps", group: "research", sub: "graded sweep notes", primary: "sweep notes", kind: "table", keys: [ENTER_DETAIL("note (markdown)")] },
  { id: "rsi", mn: "RSI", args: "[live|evo|arch]", label: "RSI tracker", initials: "Rs", key: "z", path: "/rsi", group: "research", sub: "the RSI loop: live round, version tree, two-loop architecture", primary: "full canvas, three sub-views: Live | Evolution | Architecture (5 s poll)", kind: "canvas", keys: [{ keys: ["1", "2", "3"], what: "Live / Evolution / Architecture", join: "or" }, { keys: ["j", "k"], what: "move between steps / versions", join: "or" }, ENTER_DETAIL("step or version")] },
  { id: "volagent", mn: "VOL", label: "Vol agent", initials: "Va", key: "v", path: "/research/volagent", group: "research", sub: "VOL-ML-001 grid: OOS net Sharpe, baselines", primary: "config × payoff × cost Sharpe table (views: per path, baselines)", kind: "table", keys: [VIEW, { keys: ["i"], what: "selection statistics and rules in the detail pane" }] },
  // backtest
  { id: "runs", mn: "RUNS", args: "[run id]", label: "Runs", initials: "Ru", key: "r", path: "/backtest/runs", group: "backtest", sub: "run registry, launch a run", primary: "run registry (5 s poll)", kind: "table", keys: [ENTER_DETAIL("stats, cumulative line, costs, artifacts"), { keys: ["n"], what: "launch a run (form in the detail pane)" }] },
  { id: "gates", mn: "GATE", args: "[file]", label: "Gates", initials: "Ga", key: "G", path: "/backtest/gates", group: "backtest", sub: "judge items of a frozen gate file", primary: "items of one gate file", kind: "table", keys: [ENTER_DETAIL("item and its trend")] },
  { id: "configs", mn: "CFG", label: "Configs", initials: "Cf", key: "C", path: "/backtest/configs", group: "backtest", sub: "costs / risk / run YAML + sha256", primary: "config files", kind: "table", keys: [ENTER_DETAIL("YAML")] },
  // execution
  { id: "orders", mn: "ORD", label: "Sim orders", initials: "Or", key: "x", path: "/execution/orders", group: "execution", sub: "SimVenue session orders (live)", primary: "orders of the sim session (live)", kind: "table", keys: [{ keys: ["n"], what: "order ticket in the detail pane" }, ENTER_DETAIL("record (cancel)")] },
  { id: "fills", mn: "FILL", label: "Sim fills", initials: "Fi", key: "X", path: "/execution/fills", group: "execution", sub: "fills of the sim session (live)", primary: "fills (live)", kind: "table", keys: [ENTER_DETAIL("record")] },
  { id: "positions", mn: "POS", label: "Sim positions", initials: "Po", key: "P", path: "/execution/positions", group: "execution", sub: "positions from fills (live)", primary: "positions (live)", kind: "table" },
  { id: "risk", mn: "RISK", label: "Risk", initials: "Ri", key: "R", path: "/execution/risk", group: "execution", sub: "15c3-5 gateway checks, limits, kill switch", primary: "gateway checks of the last decision (view: limits)", kind: "table", keys: [VIEW] },
  { id: "auditchain", mn: "AUD", label: "Audit chain", initials: "Ac", key: "a", path: "/execution/audit", group: "execution", sub: "hash-chained OMS audit log, verify", primary: "audit records of the sim session", kind: "table", keys: [ENTER_DETAIL("record")] },
  { id: "lifecycle", mn: "LIFE", label: "Lifecycle", initials: "Lc", key: "L", path: "/execution/lifecycle", group: "execution", sub: "OrdStatus transitions, FIX tags", primary: "(from, event, to) transitions", kind: "table", keys: [ENTER_DETAIL("transition and the FIX tags")] },
  { id: "execmodel", mn: "EXEC", label: "Exec model", initials: "Em", key: "E", path: "/execution/model", group: "execution", sub: "candidate contract, deploy gate, exec algos", primary: "candidate contract (views: deploy fields, exec algos)", kind: "table", keys: [VIEW, { keys: ["i"], what: "example CANDIDATE.yaml in the detail pane" }] },
  // books
  { id: "pnl", mn: "PNL", label: "PnL compare", initials: "Pn", key: "p", path: "/pnl", group: "books", sub: "cumulative net PnL of the runs, costs", primary: "cumulative PnL chart + the runs table beneath", kind: "chart+table", keys: [{ keys: ["Space"], what: "plot / unplot the focused run" }, ENTER_DETAIL("daily, drawdown, monthly, costs")] },
  { id: "ledger", mn: "LDGR", args: "[seq]", label: "Ledger", initials: "Le", key: "l", path: "/ledger", group: "books", sub: "TRIAL_LEDGER.jsonl, chain verify", primary: "ledger records", kind: "table", keys: [ENTER_DETAIL("record")] },
  { id: "audits", mn: "AUDT", label: "Audits", initials: "Au", key: "A", path: "/ledger/audits", group: "books", sub: "frozen gate audit files", primary: "gate audit files", kind: "table", keys: [{ keys: ["Enter"], what: "open the file in Gates" }] },
  { id: "jobs", mn: "JOBS", args: "[job id]", label: "Jobs", initials: "Jo", key: "j", path: "/jobs", group: "books", sub: "backtests, sims, checks; live logs", primary: "jobs (3 s poll)", kind: "table", keys: [ENTER_DETAIL("live log")] },
  { id: "agents", mn: "AGNT", label: "Agents", initials: "Ag", key: "b", path: "/agents", group: "books", sub: "Orca hub agents (live)", primary: "hub agents (3 s poll)", kind: "table", keys: [ENTER_DETAIL("record")] },
];

export const APP_BY_ID: Record<string, AppDef> = Object.fromEntries(APPS.map((a) => [a.id, a]));

/** `g` + key → app (case-sensitive). */
export const GOTO_APPS: Record<string, AppDef> = Object.fromEntries(APPS.map((a) => [a.key, a]));

/** Deep routes that open an app's detail pane (`/research/:id`, `/backtest/runs/:id`, …) map onto the app. */
export function appForPath(pathname: string): AppDef | undefined {
  const p = pathname.replace(/\/+$/, "") || "/";
  let best: AppDef | undefined;
  for (const a of APPS) {
    const hit = a.path === "/" ? p === "/" : p === a.path || p.startsWith(a.path + "/");
    if (hit && (!best || a.path.length > best.path.length)) best = a;
  }
  if (best) return best;
  if (p.startsWith("/data/tables/")) return APP_BY_ID.tables;
  if (p.startsWith("/backtest")) return APP_BY_ID.runs;
  if (p.startsWith("/execution")) return APP_BY_ID.orders;
  return undefined;
}

export const APP_BY_MN: Record<string, AppDef> = Object.fromEntries(APPS.map((a) => [a.mn, a]));

/** F-keys (F1 = help): F2 Overview … F10 Agents. */
export const FKEYS: Record<string, string> = { F2: "overview", F3: "tables", F4: "hypotheses", F5: "runs", F6: "orders", F7: "pnl", F8: "ledger", F9: "jobs", F10: "agents" };

export const GROUP_LABEL: Record<AppGroup, string> = {
  system: "System",
  data: "Data",
  etl: "ETL",
  research: "Research",
  backtest: "Backtest",
  execution: "Execution (simulation)",
  books: "Books",
};
