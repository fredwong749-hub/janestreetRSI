/**
 * Typed fetch wrapper for the dashboard API (DESIGN.md §4). Every endpoint of the contract has one function
 * here; pages never build URLs themselves.
 *
 * `Result<T>` is the sum type every view renders (R-Peer-003: "sum types for loading/loaded/errored"):
 *   loading  — a request is in flight; `prev` keeps the last loaded value so a refetch holds the frame
 *   loaded   — data arrived and is non-empty
 *   empty    — data arrived and is empty (an empty list, a Paged with total 0)
 *   error    — transport or API error ({error: {code, message}})
 */
import type * as T from "./types";
import type * as R from "./rsi";

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  constructor(code: string, message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
  }
}

export type Result<D> =
  | { state: "loading"; prev?: D }
  | { state: "loaded"; data: D; stale?: false }
  | { state: "empty"; data: D }
  | { state: "error"; error: ApiError; prev?: D };

export type ResultEvent<D> =
  | { type: "start" }
  | { type: "cached"; data: D }
  | { type: "success"; data: D; isEmpty?: (d: D) => boolean }
  | { type: "failure"; error: ApiError };

/** Default emptiness: empty arrays, Paged/objects whose `items` is empty, null. */
export function defaultIsEmpty(d: unknown): boolean {
  if (d === null || d === undefined) return true;
  if (Array.isArray(d)) return d.length === 0;
  if (typeof d === "object" && "items" in (d as object) && Array.isArray((d as { items: unknown }).items)) {
    return (d as { items: unknown[] }).items.length === 0;
  }
  return false;
}

/** Last data a result holds (loaded/empty data, or the previous value kept across loading/error). */
export function dataOf<D>(r: Result<D>): D | undefined {
  switch (r.state) {
    case "loaded":
    case "empty":
      return r.data;
    case "loading":
    case "error":
      return r.prev;
  }
}

/** Pure state machine; `useApi` drives it, tests exercise it directly. */
export function resultReducer<D>(state: Result<D>, ev: ResultEvent<D>): Result<D> {
  switch (ev.type) {
    case "start":
      return { state: "loading", prev: dataOf(state) };
    case "cached":
      return { state: "loading", prev: ev.data };
    case "success": {
      const empty = (ev.isEmpty ?? defaultIsEmpty)(ev.data);
      return empty ? { state: "empty", data: ev.data } : { state: "loaded", data: ev.data };
    }
    case "failure":
      return { state: "error", error: ev.error, prev: dataOf(state) };
  }
}

export const initialResult = <D>(): Result<D> => ({ state: "loading" });

// ---------------------------------------------------------------- transport

const BASE = "/api";

type Query = Record<string, string | number | boolean | undefined | null | string[]>;

export function qs(q?: Query): string {
  if (!q) return "";
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(q)) {
    if (v === undefined || v === null || v === "") continue;
    p.set(k, Array.isArray(v) ? v.join(",") : String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}

// ---------------------------------------------------------------- last-response cache (first paint < 150 ms)
//
// Every successful GET is remembered by URL in memory and in sessionStorage (bodies ≤ 512 kB). `useApi` starts
// a view from the cached body ("updating…" while the request is in flight, then swaps), and `prefetch` warms the
// other routes on idle. `urlOf(fn)` learns which URL an endpoint call would fetch without sending it.

const SS_PREFIX = "qvr.c:";
const SS_MAX = 512 * 1024;
const mem = new Map<string, unknown>();

export function cacheGet<D>(url: string): D | undefined {
  if (mem.has(url)) return mem.get(url) as D;
  try {
    const t = sessionStorage.getItem(SS_PREFIX + url);
    if (t == null) return undefined;
    const v = JSON.parse(t) as D;
    mem.set(url, v);
    return v;
  } catch {
    return undefined;
  }
}

function cacheSet(url: string, text: string, body: unknown) {
  mem.set(url, body);
  if (text.length > SS_MAX) return;
  try {
    sessionStorage.setItem(SS_PREFIX + url, text);
  } catch {
    /* quota: memory only */
  }
}

/** Test hook / logout: forget every cached body. */
export function clearApiCache() {
  mem.clear();
  try {
    for (const k of Object.keys(sessionStorage)) if (k.startsWith(SS_PREFIX)) sessionStorage.removeItem(k);
  } catch {
    /* ignore */
  }
}

let capturing: { url: string | null } | null = null;
const CAPTURE = Symbol("capture");

/** The URL a GET endpoint call would fetch (null for POSTs or calls that build no request synchronously). */
export function urlOf(fn: () => Promise<unknown>): string | null {
  const box = { url: null as string | null };
  capturing = box;
  try {
    const p = fn();
    p?.catch?.(() => undefined);
  } catch {
    /* ignore */
  } finally {
    capturing = null;
  }
  return box.url;
}

export async function request<D>(path: string, init?: RequestInit & { query?: Query }): Promise<D> {
  const { query, ...rest } = init ?? {};
  const url = `${BASE}${path}${qs(query)}`;
  const isGet = !rest.method || rest.method === "GET";
  if (capturing) {
    capturing.url = isGet ? url : null;
    throw CAPTURE;
  }
  let res: Response;
  try {
    res = await fetch(url, {
      ...rest,
      headers: { Accept: "application/json", ...(rest.body ? { "Content-Type": "application/json" } : {}), ...rest.headers },
    });
  } catch (e) {
    throw new ApiError("network", e instanceof Error ? e.message : String(e), 0);
  }
  const text = await res.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      throw new ApiError("bad_json", `non-JSON response from ${path} (HTTP ${res.status})`, res.status);
    }
  }
  if (!res.ok) {
    const err = (body as T.ApiErrorBody | null)?.error;
    throw new ApiError(err?.code ?? `http_${res.status}`, err?.message ?? res.statusText ?? "request failed", res.status);
  }
  if (isGet) cacheSet(url, text, body);
  return body as D;
}

const get = <D>(path: string, query?: Query) => request<D>(path, { query });
const post = <D>(path: string, body?: unknown) =>
  request<D>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
const enc = encodeURIComponent;

// ---------------------------------------------------------------- endpoints (DESIGN §4, same order)

export const api = {
  overview: () => get<T.Overview>("/overview"),
  overviewAgents: () => get<T.HubAgents>("/overview/agents"),

  // RSI tracker (DASH-RSI-001)
  rsiArchitecture: () => get<R.RsiArchitecture>("/rsi/architecture"),
  rsiEvolution: () => get<R.RsiEvolution>("/rsi/evolution"),
  rsiLive: () => get<R.RsiLive>("/rsi/live"),
  rsiJournal: () => get<R.RsiJournal>("/rsi/journal"),

  tables: () => get<T.TableSummary[]>("/data/tables"),
  table: (name: string) => get<T.TableDetail>(`/data/tables/${enc(name)}`),
  tableInstruments: (name: string, q: { q?: string; offset?: number; limit?: number } = {}) =>
    get<T.Paged<T.InstrumentRow>>(`/data/tables/${enc(name)}/instruments`, q),
  tableCoverage: (name: string, instrument: string) =>
    get<T.Coverage>(`/data/tables/${enc(name)}/coverage`, { instrument }),
  asOf: (name: string, body: T.AsOfRequest) => post<T.AsOfResponse>(`/data/tables/${enc(name)}/as_of`, body),
  sources: () => get<T.SourceInfo[]>("/data/sources"),
  snapshots: () => get<T.SnapshotSummary[]>("/data/snapshots"),
  snapshot: (id: string) => get<T.SnapshotDetail>(`/data/snapshots/${enc(id)}`),
  snapshotDiff: (a: string, b: string) => get<T.SnapshotDiff>("/data/snapshots/diff", { a, b }),
  raw: () => get<T.RawStore>("/data/raw"),

  pipeline: () => get<T.Pipeline>("/etl/pipeline"),
  quarantineSummary: () => get<T.QuarantineSummary>("/etl/quarantine/summary"),
  quarantineRows: (q: { source?: string; reason?: string; table?: string; offset?: number; limit?: number }) =>
    get<T.Paged<T.QuarantineRow>>("/etl/quarantine/rows", q),
  gaps: (q: { instrument?: string; kind?: string; offset?: number; limit?: number }) =>
    get<T.Paged<T.ExplainedGap>>("/etl/gaps", q),
  recon: () => get<T.ReconReport>("/etl/recon"),
  builds: () => get<T.BuildRecord[]>("/etl/builds"),

  hypotheses: (q: { family?: string; status?: string } = {}) => get<T.HypothesisSummary[]>("/research/hypotheses", q),
  hypothesis: (id: string) => get<T.HypothesisDetail>(`/research/hypotheses/${enc(id)}`),
  heatmap: () => get<T.Heatmap>("/research/heatmap"),
  ranking: () => get<T.Ranking>("/research/ranking"),
  features: () => get<T.FeatureEntry[]>("/research/features"),
  ml: () => get<T.MlResponse>("/research/ml"),
  sweeps: () => get<T.Sweep[]>("/research/sweeps"),
  md: (path: string) => get<T.MarkdownDoc>("/research/md", { path }),
  volagent: () => get<T.VolAgent>("/research/volagent"),

  engine: () => get<T.EngineInfo>("/backtest/engine"),
  config: (path: string) => get<T.ConfigFile>("/backtest/config", { path }),
  runs: (q: { strategy?: string; offset?: number; limit?: number } = {}) => get<T.Paged<T.RunSummary>>("/backtest/runs", q),
  launchRun: (body: T.LaunchRunRequest) => post<T.LaunchRunResponse>("/backtest/runs", body),
  run: (id: string) => get<T.RunDetail>(`/backtest/runs/${enc(id)}`),
  runPnl: (id: string) => get<T.RunPnl>(`/backtest/runs/${enc(id)}/pnl`),
  runArtifact: (id: string, kind: T.RunArtifact, q: { offset?: number; limit?: number; instrument?: string } = {}) =>
    get<T.PagedRows>(`/backtest/runs/${enc(id)}/${kind}`, q),
  gates: () => get<T.GateFileSummary[]>("/backtest/gates"),
  gate: (file: string) => get<T.GateFile>(`/backtest/gates/${enc(file)}`),
  gateItemTrend: (item: string, limit?: number) => get<T.GateItemTrend>("/backtest/gates/items", { item, limit }),

  omsModel: () => get<T.OmsModel>("/oms/model"),
  omsCandidate: () => get<T.OmsCandidate>("/oms/candidate"),
  createSession: (body: T.CreateSessionRequest = { venue: "sim" }) => post<{ session_id: string }>("/oms/sessions", body),
  sessions: () => get<T.OmsSession[]>("/oms/sessions"),
  session: (id: string) => get<T.OmsSession>(`/oms/sessions/${enc(id)}`),
  submitOrder: (id: string, body: T.OrderRequest) => post<T.OrderResponse>(`/oms/sessions/${enc(id)}/orders`, body),
  cancelOrder: (id: string, oid: string) => post<{ ok: boolean; status: string }>(`/oms/sessions/${enc(id)}/orders/${enc(oid)}/cancel`),
  kill: (id: string) => post<{ ok: boolean }>(`/oms/sessions/${enc(id)}/kill`),
  sessionRows: (id: string, kind: "orders" | "fills" | "audit", q: { offset?: number; limit?: number } = {}) =>
    get<T.PagedRows>(`/oms/sessions/${enc(id)}/${kind}`, q),
  verifyAudit: (id: string) => get<T.AuditVerify>(`/oms/sessions/${enc(id)}/audit/verify`),
  sessionStreamUrl: (id: string) => `${BASE}/oms/sessions/${enc(id)}/stream`,

  pnlRuns: (ids: string[]) => get<T.PnlRuns>("/pnl/runs", { ids }),
  pnlJudge: (file: string) => get<T.PnlJudge>("/pnl/judge", { file }),

  ledger: (q: { kind?: string; family?: string; trial_id?: string; offset?: number; limit?: number } = {}) =>
    get<T.Paged<T.LedgerRecord>>("/ledger", q),
  ledgerVerify: () => get<T.LedgerVerify>("/ledger/verify"),
  ledgerRecord: (seq: number) => get<T.LedgerRecord>(`/ledger/${seq}`),

  jobs: () => get<T.Job[]>("/jobs"),
  job: (id: string) => get<T.JobDetail>(`/jobs/${enc(id)}`),
  jobStreamUrl: (id: string) => `${BASE}/jobs/${enc(id)}/stream`,
  cancelJob: (id: string) => post<unknown>(`/jobs/${enc(id)}/cancel`),

  health: () => get<T.Health>("/health"),
};

export type Api = typeof api;

/** Top-level data of every route, fetched on idle so the first paint of the next page comes from the cache. */
export function prefetch(): void {
  const calls: (() => Promise<unknown>)[] = [
    api.overview, api.jobs, api.overviewAgents, api.tables, api.sources, api.snapshots, api.raw, api.pipeline,
    api.quarantineSummary, api.recon, api.builds, () => api.hypotheses({ family: "", status: "" }), api.heatmap, api.ranking,
    api.features, api.ml, api.sweeps, api.engine, () => api.runs({ strategy: "", limit: 500 }), api.gates, api.omsModel,
    api.omsCandidate, api.sessions, () => api.ledger({ kind: "", family: "", trial_id: "", limit: 5000 }),
  ];
  let i = 0;
  const idle: (cb: () => void) => void =
    typeof window !== "undefined" && "requestIdleCallback" in window
      ? (cb) => (window as unknown as { requestIdleCallback: (f: () => void) => void }).requestIdleCallback(cb)
      : (cb) => setTimeout(cb, 50);
  const next = () => {
    if (i >= calls.length) return;
    const f = calls[i++];
    const u = urlOf(f);
    if (u && cacheGet(u) !== undefined) return idle(next);
    f().then(
      () => idle(next),
      () => idle(next),
    );
  };
  idle(next);
}
