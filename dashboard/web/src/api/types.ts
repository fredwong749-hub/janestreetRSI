/**
 * API types: aliases onto the schema generated from the backend (`npm run gen:types` →
 * `openapi-typescript ../api/openapi.json -o src/api/openapi.d.ts`). The backend's pydantic models are the
 * contract (DESIGN §4 → dashboard/api/models.py → openapi.json); this file only gives the generated schema
 * types the names the pages use. Do not add fields here: change the backend model, re-export openapi.json
 * (`uv run python -m dashboard.api.export_openapi`) and regenerate.
 *
 * Hand-written types remain only where the backend declares an open object (`additionalProperties`):
 * the full gate JSON (`GET /api/backtest/gates/{file}`), quarantine / recon rows (Paged rows), SSE payloads.
 * Those mirror the real files and are rendered defensively.
 */
import type { components } from "./openapi";

type S = components["schemas"];

// ---------------------------------------------------------------- common

/** Generic page; every generated `Paged_X_` schema is structurally `Paged<X>`. */
export interface Paged<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}

export type Column = S["Column"];
export type ColumnDef = Column;
/** `Paged<row>` with typed columns (backtest artifacts, OMS rows, quarantine rows). */
export type PagedRows<T = Record<string, unknown>> = Omit<S["PagedRows"], "items"> & { items: T[] };

export type Status = "PASS" | "FAIL" | "NOT_IMPLEMENTED" | "ERROR" | "SKIPPED";
export type JobState = S["JobInfo"]["state"];
export type ApiErrorBody = S["ErrorResponse"];
/** ISO-8601 UTC string. */
export type IsoTime = string;

// ---------------------------------------------------------------- overview

export type PassTotal = S["PassTotal"];
export type Overview = S["Overview"];
export type HubAgents = S["HubAgents"];
export type HubAgent = S["HubAgent"];
export type Health = S["Health"];

// ---------------------------------------------------------------- warehouse

export type ValueColumn = S["ValueColumn"];
export type TableSummary = S["TableSummary"];
export type TableDetail = S["TableDetail"];
export type TableDelay = S["TableDelay"];
export type DelayKind = TableDelay["kind"];
export type DelayQuantiles = S["DelaySeconds"];
export type InstrumentRow = S["InstrumentRows"];
export type Coverage = S["Coverage"];
/** Request body: fields with a server default are optional on the wire. */
export type AsOfRequest = Omit<S["AsOfRequest"], "limit"> & { limit?: number };
export type AsOfResponse = S["AsOfResponse"];
export type SourceInfo = S["SourceInfo"];
export type SnapshotSummary = S["SnapshotSummary"];
export type SnapshotDetail = S["SnapshotDetail"];
export type SnapshotDiff = S["SnapshotDiff"];
export type RawStore = S["RawInfo"];

// ---------------------------------------------------------------- ETL

export type PipelineStage = S["Stage"];
export type Pipeline = S["Pipeline"];
export type QuarantineSummary = S["QuarantineSummary"];
export type ExplainedGap = S["Gap"];
export type BuildRecord = S["Build"];
export type ReconReport = S["Recon"];

/**
 * A row of data/quarantine/quarantine.parquet as served by `/api/etl/quarantine/rows` (columns listed in the
 * page's `columns`): ids, event/available times, source, OHLC/settle/volume, bid/ask, reason, salvaged, raw ref.
 */
export interface QuarantineRow {
  instrument_id: string;
  event_time: IsoTime;
  available_ts: IsoTime;
  source: string;
  source_seq: number;
  table: string;
  reason: string;
  salvaged: boolean;
  raw_row_ref: string;
  [k: string]: unknown;
}

/** One `pairs[]` entry of `<snapshot>.recon.json` (src/validate/recon.py). */
export interface ReconPair {
  primary: string;
  secondary: string;
  instrument: string;
  field: string;
  n_days?: number;
  n_compared: number;
  window?: [string, string];
  n_exceed_threshold: number;
  threshold: number;
  [k: string]: unknown;
}

/** One `breaks[]` / `unexplained[]` entry of the recon JSON. */
export interface ReconBreak {
  instrument: string;
  day: string;
  field: string;
  primary: number | null;
  secondary: number | null;
  diff: number | null;
  explained: boolean;
  reason?: string;
  source?: string;
  [k: string]: unknown;
}

// ---------------------------------------------------------------- research

export type HypothesisSummary = S["HypothesisSummary"];
export type HypothesisStatus = HypothesisSummary["status"];
export type CauseClass = NonNullable<HypothesisSummary["cause_class"]>[number];
export type HypothesisDetail = S["HypothesisDetail"];
export type KLine = S["KLine"];
export type KStatistic = KLine["statistic"];
export type Verdict = KLine["verdict"];
export type Heatmap = S["Heatmap"];
export type HeatmapCell = S["HeatCell"];
export type RankingItem = S["RankItem"];
export type Ranking = S["Ranking"];
export type FeatureEntry = S["FeatureEntry"];
export type MlCandidate = S["MLCandidate"];
export type MlResponse = S["MLInfo"];
export type SweepNote = S["SweepNote"];
export type Sweep = S["Sweep"];
export type MarkdownDoc = S["MarkdownDoc"];
export type VolAgent = S["VolAgent"];
export type VolAgentBaseline = S["VolAgentBaseline"];
export type VolAgentRound = S["VolAgentRound"];

// ---------------------------------------------------------------- backtest

export type StrategyInfo = S["StrategyInfo"];
export type EngineInfo = S["EngineInfo"];
export type ConfigFile = S["ConfigFile"];
export type RunStats = S["RunStats"];
export type RunSummary = S["RunSummary"];
export type RunDetail = S["RunDetail"];
export type RunPnl = S["RunPnl"];
export type RunArtifact = "fills" | "orders" | "positions" | "settlements";
export type LaunchRunRequest = Omit<S["RunCreate"], "seed"> & { seed?: number };
export type LaunchRunResponse = S["RunCreated"];
/** Row of `GET /api/backtest/gates` (the schema calls it GateFile; the full file is `GateFile` below). */
export type GateFileSummary = S["GateFile"];
export type GateItemTrend = S["GateItemSeries"];
export type GatePoint = S["GatePoint"];

/** Item of a gate JSON (docs/audits/gates/*.json) — the endpoint returns the file as-is. */
export interface GateItem {
  id: string;
  title?: string;
  threshold?: string;
  status: Status;
  detail?: string;
  metrics?: Record<string, unknown> | null;
  scored?: boolean;
  elapsed_s?: number | null;
  peak_rss_mb?: number | null;
  [k: string]: unknown;
}

export interface GateComponent {
  title?: string;
  version?: string;
  pass?: number;
  total?: number;
  items: GateItem[];
  [k: string]: unknown;
}

/** `GET /api/backtest/gates/{file}`: the gate JSON as written by the judge. */
export interface GateFile {
  ts?: IsoTime;
  workspace?: string;
  evaluator?: string;
  components: Record<string, GateComponent>;
  [k: string]: unknown;
}

// ---------------------------------------------------------------- OMS

export type OmsModel = S["OmsModel"];
export type OmsCandidate = S["OmsCandidate"];
export type CreateSessionRequest = Partial<S["SessionCreate"]>;
export type OmsSession = S["SessionInfo"];
export type OrderRequest = S["OrderCreate"];
export type OrderSide = OrderRequest["side"];
export type RiskCheckResult = S["CheckOut"];
export type RiskDecision = S["RiskDecisionOut"];
export type OrderResponse = S["OrderCreated"];
export type CancelResult = S["CancelResult"];
export type OkResult = S["OkResult"];
export type AuditVerify = S["AuditVerify"];
export type OmsStreamEvent = "order" | "fill" | "position" | "audit" | "risk";

// ---------------------------------------------------------------- PnL

export type PnlRun = S["RunPnlSeries"];
export type PnlRuns = S["PnlRuns"];
export type PnlJudge = S["PnlJudge"];

// ---------------------------------------------------------------- ledger

export type LedgerRecord = S["LedgerRecord"];
export type LedgerVerify = S["LedgerVerify"];

// ---------------------------------------------------------------- jobs

export type Job = S["JobInfo"];
export type JobKind = Job["kind"];
export type JobDetail = S["JobDetail"];
