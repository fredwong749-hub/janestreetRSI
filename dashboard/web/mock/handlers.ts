/**
 * msw handlers for EVERY endpoint of DESIGN.md §4, backed by mock/fixtures/*.json (node mock/gen-fixtures.mjs).
 * Stateful parts (launched runs → jobs with a streamed log, OMS sim sessions with risk checks, fills and an
 * audit hash chain) live in memory for the lifetime of the page. All values are MOCK.
 */
import { http, HttpResponse, delay } from "msw";
import type * as T from "../src/api/types";
import builds from "./fixtures/builds.json";
import configs from "./fixtures/configs.json";
import engine from "./fixtures/engine.json";
import features from "./fixtures/features.json";
import gaps from "./fixtures/gaps.json";
import gates from "./fixtures/gates.json";
import heatmap from "./fixtures/heatmap.json";
import hypotheses from "./fixtures/hypotheses.json";
import instruments from "./fixtures/instruments.json";
import jobsFx from "./fixtures/jobs.json";
import ledger from "./fixtures/ledger.json";
import ml from "./fixtures/ml.json";
import omsCandidate from "./fixtures/oms_candidate.json";
import omsModel from "./fixtures/oms_model.json";
import overview from "./fixtures/overview.json";
import pipeline from "./fixtures/pipeline.json";
import quarantineRows from "./fixtures/quarantine_rows.json";
import quarantineSummary from "./fixtures/quarantine_summary.json";
import ranking from "./fixtures/ranking.json";
import raw from "./fixtures/raw.json";
import recon from "./fixtures/recon.json";
import runsFx from "./fixtures/runs.json";
import snapshots from "./fixtures/snapshots.json";
import volagent from "./fixtures/volagent.json";
import sources from "./fixtures/sources.json";
import sweeps from "./fixtures/sweeps.json";
import tables from "./fixtures/tables.json";
import rsiArchitecture from "./fixtures/rsi_architecture.json";
import rsiEvolution from "./fixtures/rsi_evolution.json";
import rsiLive from "./fixtures/rsi_live.json";
import rsiJournal from "./fixtures/rsi_journal.json";

const API = "/api";
const LATENCY = { min: 40, max: 160 };
const lag = () => delay(LATENCY.min + Math.floor(Math.random() * (LATENCY.max - LATENCY.min)));

const err = (status: number, code: string, message: string) => HttpResponse.json({ error: { code, message } }, { status });
const num = (v: string | null, d: number) => (v === null || v === "" || Number.isNaN(Number(v)) ? d : Number(v));

/** PagedRows.columns in the real API are {name, dtype}; infer a dtype from the first row. */
function colsOf(names: string[], first?: Record<string, unknown>): T.Column[] {
  return names.map((name) => {
    const v = first?.[name];
    return { name, dtype: typeof v === "number" ? (Number.isInteger(v) ? "int64" : "double") : typeof v === "boolean" ? "bool" : "object" };
  });
}

function page<R>(items: R[], url: URL, extra: Record<string, unknown> = {}) {
  const offset = num(url.searchParams.get("offset"), 0);
  const limit = Math.min(num(url.searchParams.get("limit"), 500), 5000);
  return { items: items.slice(offset, offset + limit), total: items.length, offset, limit, ...extra };
}

async function sha256(s: string): Promise<string> {
  const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");
}

// ---------------------------------------------------------------- SSE plumbing

type Push = (event: string, data: unknown) => void;

function sseResponse(start: (push: Push, close: () => void) => () => void) {
  const enc = new TextEncoder();
  let stop: () => void = () => {};
  const stream = new ReadableStream<Uint8Array>({
    start(ctrl) {
      let closed = false;
      const push: Push = (event, data) => {
        if (closed) return;
        ctrl.enqueue(enc.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
      };
      const close = () => {
        if (closed) return;
        closed = true;
        stop();
        ctrl.close();
      };
      ctrl.enqueue(enc.encode(": connected\n\n"));
      stop = start(push, close);
    },
    cancel() {
      stop();
    },
  });
  return new HttpResponse(stream, { headers: { "Content-Type": "text/event-stream", "Cache-Control": "no-cache" } });
}

// ---------------------------------------------------------------- jobs + runs (stateful)

type RunFx = (typeof runsFx)[number];
const runs: RunFx[] = [...runsFx];
const jobs: T.JobDetail[] = (jobsFx as T.JobDetail[]).map((j) => ({ ...j }));
const jobListeners = new Map<string, Set<Push>>();

function jobLog(job: T.JobDetail, line: string) {
  job.log_tail = [...job.log_tail, line].slice(-400);
  jobListeners.get(job.job_id)?.forEach((p) => p("log", { line, ts: new Date().toISOString() }));
}
function jobState(job: T.JobDetail, state: T.JobState) {
  job.state = state;
  if (state !== "running" && state !== "queued") job.finished_at = new Date().toISOString();
  jobListeners.get(job.job_id)?.forEach((p) => p("state", { state }));
}

function launch(body: T.LaunchRunRequest): T.LaunchRunResponse {
  const n = runs.length + 1;
  const run_id = `run-${String(n).padStart(4, "0")}-${body.strategy}`;
  const job_id = `job-${String(jobs.length + 1).padStart(4, "0")}`;
  const base = runs.find((r) => r.summary.strategy === body.strategy) ?? runs[0];
  const now = new Date().toISOString();
  const run: RunFx = JSON.parse(JSON.stringify(base));
  Object.assign(run.summary, { run_id, seed: body.seed, config_path: body.config_path, state: "running", started_at: now, finished_at: null, origin: "ui", out_dir: `dashboard/var/runs/${run_id}` });
  const finalStats = run.summary.stats;
  run.summary.stats = null as unknown as typeof finalStats; // no stats while running
  runs.unshift(run);
  const job: T.JobDetail = { job_id, kind: "backtest", state: "running", started_at: now, finished_at: null, ref: run_id, log_tail: [] };
  jobs.unshift(job);
  const lines = [
    `$ uv run python -m src.backtest.event_driven --strategy ${body.strategy} --config ${body.config_path} --seed ${body.seed} --out ${run.summary.out_dir}`,
    `engine 1.3.0 · costs-1.3.0 · snapshot ${body.snapshot_id ?? overview.snapshot_id}`,
    "loading bars via Store.as_of …",
    ...Array.from({ length: 10 }, (_, i) => `day ${(i + 1) * 25}/${run.pnl.dates.length} · fills ${(i + 1) * 61}`),
    `wrote fills/orders/positions/settlements parquet + summary.json`,
    `net ${run.summary.stats?.net_pnl.toFixed(2)} · sharpe ${run.summary.stats?.sharpe_annual}`,
  ];
  let i = 0;
  const h = setInterval(() => {
    if (job.state === "cancelled") {
      clearInterval(h);
      run.summary.state = "cancelled";
      return;
    }
    if (i < lines.length) jobLog(job, lines[i++]);
    else {
      clearInterval(h);
      run.summary.state = "succeeded";
      run.summary.stats = finalStats;
      run.summary.finished_at = new Date().toISOString();
      jobState(job, "succeeded");
    }
  }, 350);
  return { run_id, job_id };
}

// ---------------------------------------------------------------- OMS sim (stateful)

interface SimOrder {
  order_id: string;
  ts: string;
  instrument: string;
  side: "BUY" | "SELL";
  qty: number;
  type: "limit" | "market";
  limit_price: number | null;
  status: string;
  cum_qty: number;
  leaves_qty: number;
  avg_px: number | null;
  tag: string | null;
}
interface Session {
  info: T.OmsSession;
  orders: SimOrder[];
  fills: Record<string, unknown>[];
  audit: { seq: number; ts: string; ts_ns: number; kind: string; payload: unknown; prev_hash: string; hash: string }[];
  listeners: Set<Push>;
  stamps: number[];
}
const sessions = new Map<string, Session>();
const REF: Record<string, number> = { ES: 5462.25, VX: 15.85 };
const MULT: Record<string, number> = { ES: 50, VX: 1000 };
const root = (ins: string) => ins.split(".")[0];

async function audit(s: Session, kind: string, payload: unknown) {
  const prev_hash = s.audit.at(-1)?.hash ?? "0".repeat(64);
  const seq = s.audit.length;
  const ts = new Date().toISOString();
  const hash = await sha256(JSON.stringify({ seq, ts, kind, payload, prev_hash }));
  const rec = { seq, ts, ts_ns: Date.parse(ts) * 1e6, kind, payload, prev_hash, hash };
  s.audit.push(rec);
  s.info.audit_head = { seq, hash };
  s.listeners.forEach((p) => p("audit", { seq, kind, hash })); // the API streams {seq, kind, hash}; rows carry the rest
}

/** The API's order row: submitted_at / filled_qty / accepted (no ts / cum_qty / leaves_qty). */
function orderRow(o: SimOrder) {
  return { order_id: o.order_id, instrument: o.instrument, side: o.side, qty: o.qty, type: o.type, limit_price: o.limit_price, tag: o.tag, accepted: o.status !== "REJECTED_BY_RISK", status: o.status, filled_qty: o.cum_qty, avg_px: o.avg_px, submitted_at: o.ts };
}

function emit(s: Session, ev: string, data: unknown) {
  s.listeners.forEach((p) => p(ev, data));
}

function riskChecks(s: Session, o: T.OrderRequest): T.RiskDecision {
  const lim = omsModel.limits as { instruments: Record<string, { max_order_qty: number; max_position: number }>; max_order_notional_usd: number; price_collar_frac: number; rate_limit: { max_orders: number; window_seconds: number }; max_capital_usd: number; daily_loss_limit_usd: number; restricted: string[] };
  const r = root(o.instrument);
  const il = lim.instruments[r];
  const ref = REF[r] ?? 100;
  const px = o.type === "limit" && o.limit_price != null ? o.limit_price : ref;
  const pos = s.info.positions.find((p) => p.instrument === o.instrument)?.qty ?? 0;
  const openSame = s.orders.filter((x) => x.instrument === o.instrument && x.side === o.side && ["NEW", "PARTIALLY_FILLED", "PENDING_NEW"].includes(x.status)).reduce((a, x) => a + x.leaves_qty, 0);
  const signed = (o.side === "BUY" ? 1 : -1) * (o.qty + openSame);
  const now = Date.now();
  const inWindow = s.stamps.filter((t) => now - t <= lim.rate_limit.window_seconds * 1000).length;
  const gross = s.info.positions.reduce((a, p) => a + Math.abs(p.qty) * (REF[root(p.instrument)] ?? 0) * (MULT[root(p.instrument)] ?? 1), 0) + o.qty * px * (MULT[r] ?? 1);
  const collar = Math.abs(px - ref) / ref;
  const checks: T.RiskCheckResult[] = [
    { name: "restricted", ok: !!il && !lim.restricted.includes(r), observed: r, limit: il ? "allowed" : "no entry → reject", detail: il ? "" : `${r} has no risk.yaml entry` },
    { name: "max_order_qty", ok: !!il && o.qty <= il.max_order_qty, observed: o.qty, limit: il?.max_order_qty ?? 0, detail: "" },
    { name: "max_position", ok: !!il && Math.abs(pos + signed) <= il.max_position, observed: Math.abs(pos + signed), limit: il?.max_position ?? 0, detail: "position + open same-side + order" },
    { name: "max_order_notional", ok: o.qty * px * (MULT[r] ?? 1) <= lim.max_order_notional_usd, observed: Math.round(o.qty * px * (MULT[r] ?? 1)), limit: lim.max_order_notional_usd, detail: "USD" },
    { name: "price_collar", ok: collar <= lim.price_collar_frac, observed: +collar.toFixed(4), limit: lim.price_collar_frac, detail: `reference ${ref}` },
    { name: "rate_limit", ok: inWindow + 1 <= lim.rate_limit.max_orders, observed: inWindow + 1, limit: lim.rate_limit.max_orders, detail: `per ${lim.rate_limit.window_seconds}s` },
    { name: "max_capital", ok: gross <= lim.max_capital_usd, observed: Math.round(gross), limit: lim.max_capital_usd, detail: "gross notional USD" },
    { name: "daily_loss", ok: true, observed: 0, limit: lim.daily_loss_limit_usd, detail: "USD" },
    { name: "kill_switch", ok: !s.info.kill_switch.triggered, observed: s.info.kill_switch.triggered ? "triggered" : "armed", limit: "not triggered", detail: "" },
  ];
  return { ok: checks.every((c) => c.ok), checks };
}

function applyFill(s: Session, o: SimOrder, qty: number, px: number) {
  o.avg_px = o.avg_px == null ? px : (o.avg_px * o.cum_qty + px * qty) / (o.cum_qty + qty);
  o.cum_qty += qty;
  o.leaves_qty -= qty;
  o.status = o.leaves_qty === 0 ? "FILLED" : "PARTIALLY_FILLED";
  const fill = { order_id: o.order_id, instrument: o.instrument, side: o.side, qty, price: px, ts: new Date().toISOString() };
  s.fills.push(fill);
  s.info.n_fills = s.fills.length;
  let p = s.info.positions.find((x) => x.instrument === o.instrument);
  if (!p) {
    p = { instrument: o.instrument, qty: 0, avg_px: 0 };
    s.info.positions.push(p);
  }
  const d = o.side === "BUY" ? qty : -qty;
  const nq = p.qty + d;
  p.avg_px = nq === 0 ? 0 : Math.sign(nq) === Math.sign(p.qty) || p.qty === 0 ? ((p.avg_px ?? 0) * Math.abs(p.qty) + px * qty) / Math.abs(nq) : p.avg_px;
  p.qty = nq;
  s.info.cash -= d * px * (MULT[root(o.instrument)] ?? 1);
  emit(s, "fill", fill);
  emit(s, "order", orderRow(o));
  emit(s, "position", { instrument: p.instrument, qty: p.qty });
  void audit(s, "fill", fill);
}

function createSession(seed: number): string {
  const id = `sess-${(sessions.size + 1).toString().padStart(3, "0")}`;
  const s: Session = {
    info: { session_id: id, created_at: new Date().toISOString(), state: "trading", n_orders: 0, n_fills: 0, positions: [], cash: 0, kill_switch: { armed: true, triggered: false }, audit_head: { seq: -1, hash: "" }, ref_prices: { ...REF } },
    orders: [],
    fills: [],
    audit: [],
    listeners: new Set(),
    stamps: [],
  };
  sessions.set(id, s);
  void audit(s, "session_start", { venue: "sim", seed, limits_version: "risk-1.0.0" });
  return id;
}
createSession(1); // a demo session exists from the start

// ---------------------------------------------------------------- handlers

type Hyp = (typeof hypotheses)[number];
const hypSummary = (h: Hyp) => {
  const { fields: _f, kill_record: _k, lines: _l, markdown: _m, ...rest } = h;
  return rest;
};
type GateFx = (typeof gates)[number];
const gateSummary = (g: GateFx): T.GateFileSummary => ({
  file: g.file,
  ts: g.ts,
  workspace: g.workspace,
  evaluator: g.evaluator,
  components: Object.fromEntries(Object.entries(g.components).map(([c, v]) => [c, { pass: v.pass, total: v.total, version: v.version }])),
  ledger_head_seq: (g.ledger as { head_seq?: number }).head_seq ?? null,
});

export const handlers = [
  // RSI tracker (DASH-RSI-001): snapshots of the real endpoints with the agents / messages replaced by MOCK ones
  http.get(`${API}/rsi/architecture`, async () => {
    await lag();
    return HttpResponse.json(rsiArchitecture);
  }),
  http.get(`${API}/rsi/evolution`, async () => {
    await lag();
    return HttpResponse.json(rsiEvolution);
  }),
  http.get(`${API}/rsi/live`, async () => {
    await lag();
    return HttpResponse.json(rsiLive);
  }),
  http.get(`${API}/rsi/journal`, async () => {
    await lag();
    return HttpResponse.json(rsiJournal);
  }),
  http.get(`${API}/health`, () => HttpResponse.json({ ok: true, snapshot_id: overview.snapshot_id, store_root: "data/canonical (mock)", uptime_s: Math.round(performance.now() / 1000) })),
  http.get(`${API}/overview`, async () => {
    await lag();
    return HttpResponse.json({ ...overview, jobs_running: jobs.filter((j) => j.state === "running").length });
  }),

  // warehouse
  http.get(`${API}/overview/agents`, async () => {
    await delay(40);
    const now = new Date().toISOString().slice(0, 19) + "+00:00";
    const names = ["dash-ux3", "vol-ml", "infra-a-rates", "rsi-panel-3", "data-scout"];
    return HttpResponse.json({
      available: true,
      error: null,
      source: "mock",
      fetched_at: now,
      agents: names.map((name, i) => ({
        name,
        status: i < 2 ? "working" : "idle",
        kind: "worktree",
        task: `MOCK task ${i + 1}`,
        last_tool: i % 2 ? "Edit" : "Bash",
        last_tool_arg: "MOCK",
        last_text: `MOCK last text of ${name}`,
        age_s: 5 + i * 90,
        cpu: i < 2 ? 12.5 : 0,
        rss_mb: 300 + i * 20,
      })),
    });
  }),
  http.get(`${API}/data/tables`, async () => {
    await lag();
    return HttpResponse.json(tables.map(({ pit_rule: _p, delay: _d, ...t }) => t));
  }),
  http.get(`${API}/data/tables/:name`, async ({ params }) => {
    await lag();
    const t = tables.find((x) => x.name === params.name);
    return t ? HttpResponse.json(t) : err(404, "not_found", `no table ${params.name}`);
  }),
  http.get(`${API}/data/tables/:name/instruments`, async ({ params, request }) => {
    await lag();
    const url = new URL(request.url);
    const list = (instruments as Record<string, T.InstrumentRow[]>)[params.name as string];
    if (!list) return err(404, "not_found", `no table ${params.name}`);
    const q = (url.searchParams.get("q") ?? "").toLowerCase();
    return HttpResponse.json(page(q ? list.filter((i) => i.instrument_id.toLowerCase().includes(q)) : list, url));
  }),
  http.get(`${API}/data/tables/:name/coverage`, async ({ params, request }) => {
    await lag();
    const inst = new URL(request.url).searchParams.get("instrument") ?? "";
    const list = (instruments as Record<string, T.InstrumentRow[]>)[params.name as string];
    const row = list?.find((i) => i.instrument_id === inst);
    if (!row) return err(404, "not_found", `no instrument ${inst} in ${params.name}`);
    let h = 0;
    for (const c of inst) h = (h * 31 + c.charCodeAt(0)) >>> 0;
    const years = Array.from({ length: 12 }, (_, i) => 2014 + i).filter((_, i) => ((h >> i) & 3) !== 0 || i > 8);
    const w = years.map((_, i) => 0.5 + (((h >> (i % 16)) & 7) / 7) * (years[i] === 2025 ? 0.5 : 1));
    const ws = w.reduce((a, b) => a + b, 0);
    return HttpResponse.json({ instrument_id: inst, years: years.map((year, i) => ({ year, rows: Math.round((row.rows * w[i]) / ws), files: 1 })), rows_source: "Store.as_of" });
  }),
  http.post(`${API}/data/tables/:name/as_of`, async ({ params, request }) => {
    const t0 = performance.now();
    await lag();
    const t = tables.find((x) => x.name === params.name);
    if (!t) return err(404, "not_found", `no table ${params.name}`);
    const body = (await request.json()) as T.AsOfRequest;
    if (!body.as_of || Number.isNaN(Date.parse(body.as_of))) return err(422, "bad_as_of", "as_of must be an ISO-8601 UTC timestamp");
    if (!body.instruments?.length || body.instruments.length > 20) return err(422, "bad_instruments", "1 to 20 instruments required");
    if (Date.parse(body.as_of) > Date.parse("2025-06-30T23:59:59Z")) return err(422, "after_cutoff", "as_of is after the dataset cutoff 2025-06-30 (lockbox)");
    const allCols = [...t.contract_columns, ...t.value_columns.map(({ name, dtype }) => ({ name, dtype }))];
    const cols = body.fields?.length ? allCols.filter((c) => c.name === "instrument_id" || c.name === "event_time" || c.name === "available_ts" || body.fields!.includes(c.name)) : allCols;
    const limit = Math.min(body.limit ?? 1000, 5000);
    const asOf = Date.parse(body.as_of);
    const step = t.name.includes("1m") || t.name === "bars_1m" ? 60_000 : 86_400_000;
    const rows: unknown[][] = [];
    const per = Math.ceil(limit / body.instruments.length) + 3;
    for (const ins of body.instruments) {
      for (let k = per; k >= 1 && rows.length < limit + 1; k--) {
        const ev = asOf - k * step - 30_000;
        const avail = ev + 15_000;
        const base = ins.startsWith("VX") ? 16 : ins.startsWith("ES") ? 5400 : 100;
        const px = +(base * (1 + Math.sin(ev / 9e7) * 0.02)).toFixed(2);
        const rec: Record<string, unknown> = {
          instrument_id: ins, event_time: new Date(ev).toISOString(), available_ts: new Date(avail).toISOString(), valid_from: new Date(ev).toISOString(), valid_to: "2200-01-01T00:00:00Z",
          knowledge_from: new Date(avail).toISOString(), knowledge_to: "2200-01-01T00:00:00Z", source: t.sources[0], source_seq: k,
        };
        for (const v of t.value_columns) rec[v.name] = v.dtype === "double" ? +(px * (v.name === "high" ? 1.001 : v.name === "low" ? 0.999 : v.name.includes("volume") ? 0.3 : 1)).toFixed(2) : v.dtype === "bool" ? true : "RTH";
        rows.push(cols.map((c) => rec[c.name]));
      }
    }
    return HttpResponse.json({ columns: cols, rows: rows.slice(0, limit), truncated: rows.length > limit, elapsed_ms: Math.round(performance.now() - t0) });
  }),
  http.get(`${API}/data/sources`, async () => {
    await lag();
    return HttpResponse.json(sources);
  }),
  http.get(`${API}/data/snapshots`, async () => {
    await lag();
    return HttpResponse.json(snapshots.map(({ quarantine: _q, explained_gaps: _e, sources: _s, ...x }) => x));
  }),
  http.get(`${API}/data/snapshots/diff`, async ({ request }) => {
    await lag();
    const u = new URL(request.url);
    const a = snapshots.find((x) => x.snapshot_id === u.searchParams.get("a"));
    const b = snapshots.find((x) => x.snapshot_id === u.searchParams.get("b"));
    if (!a || !b) return err(404, "not_found", "unknown snapshot id(s)");
    const names = [...new Set([...Object.keys(a.rows_by_table), ...Object.keys(b.rows_by_table)])];
    return HttpResponse.json({
      tables: names.map((name) => {
        const ra = (a.rows_by_table as Record<string, number>)[name] ?? 0;
        const rb = (b.rows_by_table as Record<string, number>)[name] ?? 0;
        const inst = (instruments as Record<string, T.InstrumentRow[]>)[name] ?? [];
        const k = ra === rb ? 0 : Math.min(5, Math.ceil(Math.abs(rb - ra) / 1e6));
        return { name, rows_a: ra, rows_b: rb, instruments_added: rb > ra ? Math.min(k, inst.length) : 0, instruments_removed: rb < ra ? Math.min(k, inst.length) : 0 };
      }),
      files_changed: Math.abs(a.files - b.files) + 37,
    });
  }),
  http.get(`${API}/data/snapshots/:id`, async ({ params }) => {
    await lag();
    const s = snapshots.find((x) => x.snapshot_id === params.id);
    return s ? HttpResponse.json(s) : err(404, "not_found", `no snapshot ${params.id}`);
  }),
  http.get(`${API}/data/raw`, async () => {
    await lag();
    return HttpResponse.json(raw);
  }),

  // ETL
  http.get(`${API}/etl/pipeline`, async () => {
    await lag();
    return HttpResponse.json(pipeline);
  }),
  http.get(`${API}/etl/quarantine/summary`, async () => {
    await lag();
    return HttpResponse.json(quarantineSummary);
  }),
  http.get(`${API}/etl/quarantine/rows`, async ({ request }) => {
    await lag();
    const u = new URL(request.url);
    const f = (k: string) => u.searchParams.get(k);
    const rows = (quarantineRows as T.QuarantineRow[]).filter((r) => (!f("source") || r.source === f("source")) && (!f("reason") || r.reason === f("reason")) && (!f("table") || r.table === f("table")));
    return HttpResponse.json(page(rows, u, { columns: colsOf(Object.keys(rows[0] ?? {}), rows[0]) }));
  }),
  http.get(`${API}/etl/gaps`, async ({ request }) => {
    await lag();
    const u = new URL(request.url);
    const f = (k: string) => u.searchParams.get(k);
    return HttpResponse.json(page((gaps as T.ExplainedGap[]).filter((g) => (!f("instrument") || g.instrument === f("instrument")) && (!f("kind") || g.kind === f("kind"))), u));
  }),
  http.get(`${API}/etl/recon`, async () => {
    await lag();
    return HttpResponse.json(recon);
  }),
  http.get(`${API}/etl/builds`, async () => {
    await lag();
    return HttpResponse.json(builds);
  }),

  // research
  http.get(`${API}/research/hypotheses`, async ({ request }) => {
    await lag();
    const u = new URL(request.url);
    const fam = u.searchParams.get("family");
    const st = u.searchParams.get("status");
    return HttpResponse.json(hypotheses.filter((h) => (!fam || h.family === fam) && (!st || h.status === st)).map(hypSummary));
  }),
  http.get(`${API}/research/hypotheses/:id`, async ({ params }) => {
    await lag();
    const h = hypotheses.find((x) => x.id === params.id);
    return h ? HttpResponse.json(h) : err(404, "not_found", `no hypothesis ${params.id}`);
  }),
  http.get(`${API}/research/heatmap`, async () => {
    await lag();
    return HttpResponse.json(heatmap);
  }),
  http.get(`${API}/research/ranking`, async () => {
    await lag();
    return HttpResponse.json(ranking);
  }),
  http.get(`${API}/research/features`, async () => {
    await lag();
    return HttpResponse.json(features);
  }),
  http.get(`${API}/research/ml`, async () => {
    await lag();
    return HttpResponse.json(ml);
  }),
  http.get(`${API}/research/volagent`, async () => {
    await lag();
    return HttpResponse.json(volagent);
  }),
  http.get(`${API}/research/sweeps`, async () => {
    await lag();
    return HttpResponse.json(sweeps);
  }),
  http.get(`${API}/research/md`, async ({ request }) => {
    await lag();
    const p = new URL(request.url).searchParams.get("path") ?? "";
    if (!/^(docs|research)\/.*\.md$/.test(p) || p.includes("..")) return err(403, "forbidden", "path must be a .md under docs/ or research/");
    const h = hypotheses.find((x) => Object.values(x.files).includes(p));
    const md = h ? (p.includes("/killed/") ? h.markdown.killed : p.includes("debate_") ? h.markdown.debate : h.markdown.card) : `# ${p}\n\n(MOCK) note body for \`${p}\`.\n\n| key | value |\n|---|---|\n| grade | PRIMARY |\n| relevance | see sweep |\n`;
    return HttpResponse.json({ path: p, markdown: md ?? "" });
  }),

  // backtest
  http.get(`${API}/backtest/engine`, async () => {
    await lag();
    return HttpResponse.json(engine);
  }),
  http.get(`${API}/backtest/config`, async ({ request }) => {
    await lag();
    const p = new URL(request.url).searchParams.get("path") ?? "";
    if (!p.startsWith("configs/")) return err(403, "forbidden", "path must be under configs/");
    const c = (configs as Record<string, T.ConfigFile>)[p];
    return c ? HttpResponse.json(c) : err(404, "not_found", `no config ${p}`);
  }),
  http.get(`${API}/backtest/runs`, async ({ request }) => {
    await lag();
    const u = new URL(request.url);
    const st = u.searchParams.get("strategy");
    return HttpResponse.json(page(runs.filter((r) => !st || r.summary.strategy === st).map((r) => r.summary), u));
  }),
  http.post(`${API}/backtest/runs`, async ({ request }) => {
    await lag();
    const b = (await request.json()) as T.LaunchRunRequest;
    if (!engine.strategies.some((s) => s.name === b.strategy)) return err(422, "bad_strategy", `unknown strategy ${b.strategy}`);
    if (!(b.config_path in configs)) return err(422, "bad_config", `unknown config ${b.config_path}`);
    if (!Number.isInteger(b.seed)) return err(422, "bad_seed", "seed must be an integer");
    return HttpResponse.json(launch(b));
  }),
  http.get(`${API}/backtest/runs/:id`, async ({ params }) => {
    await lag();
    const r = runs.find((x) => x.summary.run_id === params.id);
    return r ? HttpResponse.json({ ...r.summary, ...r.detail }) : err(404, "not_found", `no run ${params.id}`);
  }),
  http.get(`${API}/backtest/runs/:id/pnl`, async ({ params }) => {
    await lag();
    const r = runs.find((x) => x.summary.run_id === params.id);
    return r ? HttpResponse.json(r.pnl) : err(404, "not_found", `no run ${params.id}`);
  }),
  http.get(`${API}/backtest/runs/:id/:kind`, async ({ params, request }) => {
    await lag();
    const r = runs.find((x) => x.summary.run_id === params.id);
    const kind = params.kind as T.RunArtifact;
    if (!r || !(kind in r.artifacts)) return err(404, "not_found", `no ${kind} for run ${params.id}`);
    const a = r.artifacts[kind] as { columns: string[]; items: Record<string, unknown>[] };
    const u = new URL(request.url);
    const ins = u.searchParams.get("instrument");
    return HttpResponse.json(page(ins ? a.items.filter((x) => x.instrument === ins) : a.items, u, { columns: colsOf(a.columns, a.items[0]) }));
  }),
  http.get(`${API}/backtest/gates`, async () => {
    await lag();
    return HttpResponse.json([...gates].reverse().map(gateSummary));
  }),
  http.get(`${API}/backtest/gates/items`, async ({ request }) => {
    await lag();
    const u = new URL(request.url);
    const item = u.searchParams.get("item") ?? "";
    const limit = num(u.searchParams.get("limit"), 50);
    const points = gates
      .flatMap((g) => Object.values(g.components).flatMap((c) => c.items.filter((i) => i.id === item).map((i) => ({ ts: g.ts, file: g.file, status: i.status, elapsed_s: i.elapsed_s, peak_rss_mb: i.peak_rss_mb ?? null, metrics: i.metrics }))))
      .slice(-limit);
    return HttpResponse.json({ item, points });
  }),
  http.get(`${API}/backtest/gates/:file`, async ({ params }) => {
    await lag();
    const g = gates.find((x) => x.file === params.file);
    return g ? HttpResponse.json(g) : err(404, "not_found", `no gate file ${params.file}`);
  }),

  // OMS
  http.get(`${API}/oms/model`, async () => {
    await lag();
    return HttpResponse.json(omsModel);
  }),
  http.get(`${API}/oms/candidate`, async () => {
    await lag();
    return HttpResponse.json(omsCandidate);
  }),
  http.post(`${API}/oms/sessions`, async ({ request }) => {
    await lag();
    const b = ((await request.json().catch(() => ({}))) ?? {}) as T.CreateSessionRequest;
    return HttpResponse.json({ session_id: createSession(b.seed ?? 0) });
  }),
  http.get(`${API}/oms/sessions`, async () => {
    await lag();
    return HttpResponse.json([...sessions.values()].map((s) => s.info).reverse());
  }),
  http.get(`${API}/oms/sessions/:id`, async ({ params }) => {
    await lag();
    const s = sessions.get(params.id as string);
    return s ? HttpResponse.json(s.info) : err(404, "not_found", `no session ${params.id}`);
  }),
  http.post(`${API}/oms/sessions/:id/orders`, async ({ params, request }) => {
    await lag();
    const s = sessions.get(params.id as string);
    if (!s) return err(404, "not_found", `no session ${params.id}`);
    const o = (await request.json()) as T.OrderRequest;
    if (!o.instrument || !(o.qty > 0) || !["BUY", "SELL"].includes(o.side)) return err(422, "bad_order", "instrument, side and qty > 0 are required");
    if (o.type === "limit" && !(o.limit_price! > 0)) return err(422, "bad_order", "limit orders need limit_price > 0");
    const decision = riskChecks(s, o);
    const order_id = `O${s.orders.length + 1}`;
    await audit(s, "risk_decision", { cl_ord_id: order_id, decision: decision.ok ? "accept" : "reject", check: decision.ok ? "all" : decision.checks.find((c) => !c.ok)!.name });
    emit(s, "risk", { order_id, ok: decision.ok, failed: decision.checks.filter((c) => !c.ok).map((c) => c.name) });
    const ord: SimOrder = { order_id, ts: new Date().toISOString(), instrument: o.instrument, side: o.side, qty: o.qty, type: o.type, limit_price: o.limit_price ?? null, status: decision.ok ? "PENDING_NEW" : "REJECTED", cum_qty: 0, leaves_qty: decision.ok ? o.qty : 0, avg_px: null, tag: o.tag ?? null };
    s.orders.push(ord);
    s.info.n_orders = s.orders.length;
    emit(s, "order", orderRow(ord));
    if (decision.ok) {
      s.stamps.push(Date.now());
      const ref = REF[root(o.instrument)] ?? 100;
      setTimeout(() => {
        ord.status = "NEW";
        emit(s, "order", orderRow(ord));
        void audit(s, "exec_report", { order_id, exec_type: "NEW" });
        const crosses = o.type === "market" || (o.side === "BUY" ? o.limit_price! >= ref : o.limit_price! <= ref);
        if (!crosses) return; // rests until cancelled
        const first = o.qty > 1 ? Math.ceil(o.qty / 2) : o.qty;
        const tick = root(o.instrument) === "ES" ? 0.25 : 0.05;
        setTimeout(() => ord.status !== "CANCELED" && !s.info.kill_switch.triggered && applyFill(s, ord, first, +(ref + (o.side === "BUY" ? tick : -tick) * 0).toFixed(2)), 350);
        if (o.qty > first) setTimeout(() => ord.status === "PARTIALLY_FILLED" && !s.info.kill_switch.triggered && applyFill(s, ord, o.qty - first, +(ref + (o.side === "BUY" ? tick : -tick)).toFixed(2)), 900);
      }, 200);
    }
    return HttpResponse.json({ order_id, risk_decision: decision });
  }),
  http.post(`${API}/oms/sessions/:id/orders/:oid/cancel`, async ({ params }) => {
    await lag();
    const s = sessions.get(params.id as string);
    const o = s?.orders.find((x) => x.order_id === params.oid);
    if (!s || !o) return err(404, "not_found", "no such order");
    if (!["NEW", "PARTIALLY_FILLED", "PENDING_NEW"].includes(o.status)) return HttpResponse.json({ ok: false, status: o.status });
    o.status = "CANCELED";
    o.leaves_qty = 0;
    emit(s, "order", orderRow(o));
    await audit(s, "cancel", { order_id: o.order_id });
    return HttpResponse.json({ ok: true, status: o.status });
  }),
  http.post(`${API}/oms/sessions/:id/kill`, async ({ params }) => {
    await lag();
    const s = sessions.get(params.id as string);
    if (!s) return err(404, "not_found", `no session ${params.id}`);
    s.info.kill_switch = { armed: true, triggered: true };
    s.info.state = "halted";
    for (const o of s.orders)
      if (["NEW", "PARTIALLY_FILLED", "PENDING_NEW"].includes(o.status)) {
        o.status = "CANCELED";
        o.leaves_qty = 0;
        emit(s, "order", orderRow(o));
      }
    await audit(s, "kill_switch", { action: "reject-new + cancel-all", operator: "dashboard" });
    return HttpResponse.json({ ok: true });
  }),
  http.get(`${API}/oms/sessions/:id/audit/verify`, async ({ params }) => {
    await lag();
    const s = sessions.get(params.id as string);
    if (!s) return err(404, "not_found", `no session ${params.id}`);
    let first_bad_seq: number | null = null;
    let prev = "0".repeat(64);
    for (const r of s.audit) {
      const h = await sha256(JSON.stringify({ seq: r.seq, ts: r.ts, kind: r.kind, payload: r.payload, prev_hash: r.prev_hash }));
      if (r.prev_hash !== prev || h !== r.hash) {
        first_bad_seq = r.seq;
        break;
      }
      prev = r.hash;
    }
    return HttpResponse.json({ ok: first_bad_seq === null, n: s.audit.length, head_hash: s.audit.at(-1)?.hash ?? "", first_bad_seq });
  }),
  http.get(`${API}/oms/sessions/:id/stream`, ({ params }) => {
    const s = sessions.get(params.id as string);
    if (!s) return err(404, "not_found", `no session ${params.id}`);
    return sseResponse((push) => {
      s.listeners.add(push);
      const hb = setInterval(() => push("position", { heartbeat: true, positions: s.info.positions }), 5000);
      return () => {
        s.listeners.delete(push);
        clearInterval(hb);
      };
    });
  }),
  http.get(`${API}/oms/sessions/:id/:kind`, async ({ params, request }) => {
    await lag();
    const s = sessions.get(params.id as string);
    if (!s) return err(404, "not_found", `no session ${params.id}`);
    const u = new URL(request.url);
    const kind = params.kind as string;
    const rows = kind === "orders" ? s.orders.map(orderRow) : kind === "fills" ? s.fills : kind === "audit" ? s.audit : null;
    if (!rows) return err(404, "not_found", `unknown collection ${kind}`);
    const cols = colsOf(Object.keys((rows[0] as Record<string, unknown> | undefined) ?? {}), rows[0] as Record<string, unknown> | undefined);
    return HttpResponse.json(page(rows as unknown[], u, { columns: cols }));
  }),

  // PnL
  http.get(`${API}/pnl/runs`, async ({ request }) => {
    await lag();
    const ids = (new URL(request.url).searchParams.get("ids") ?? "").split(",").filter(Boolean);
    const sel = ids.length ? runs.filter((r) => ids.includes(r.summary.run_id)) : runs.slice(0, 3);
    return HttpResponse.json({
      runs: sel.map((r) => ({
        run_id: r.summary.run_id, strategy: r.summary.strategy, dates: r.pnl.dates, cum: r.pnl.cum, daily: r.pnl.pnl,
        by_instrument: r.detail.pnl_by_instrument, gross: r.summary.stats!.gross_pnl, costs: r.costs, turnover: r.summary.stats!.turnover,
        drawdown_max: Math.min(...r.pnl.drawdown), sharpe_annual: r.summary.stats!.sharpe_annual ?? 0,
      })),
      banner: "All PnL is UNVALIDATED (player side): Rubric D not passed, N = 0, toy strategies only.",
    });
  }),
  http.get(`${API}/pnl/judge`, async ({ request }) => {
    await lag();
    const f = new URL(request.url).searchParams.get("file");
    const g = gates.find((x) => x.file === f) ?? gates.at(-1)!;
    const D = (g.components as Record<string, { items: { id: string; metrics: Record<string, unknown> }[] }>).D;
    if (!D) return HttpResponse.json({ raw_metrics: {} });
    const m = (id: string) => D.items.find((i) => i.id === id)?.metrics ?? {};
    const out: T.PnlJudge = { raw_metrics: Object.fromEntries(D.items.map((i) => [i.id, i.metrics])) };
    if ("cpcv_median_sharpe" in m("D2")) out.D2 = m("D2") as T.PnlJudge["D2"];
    if ("t" in m("D6")) out.D6 = m("D6") as T.PnlJudge["D6"];
    if ("max_dd" in m("D9")) out.D9 = m("D9") as T.PnlJudge["D9"];
    if ("top5_frac" in m("D10")) out.D10 = m("D10") as T.PnlJudge["D10"];
    return HttpResponse.json(out);
  }),

  // ledger
  http.get(`${API}/ledger/verify`, async () => {
    await lag();
    const last = ledger.at(-1)!;
    return HttpResponse.json({ ok: true, n: ledger.length, head_seq: last.seq, head_hash: last.hash, first_bad_seq: null });
  }),
  http.get(`${API}/ledger/:seq`, async ({ params }) => {
    await lag();
    const r = ledger.find((x) => String(x.seq) === params.seq);
    return r ? HttpResponse.json(r) : err(404, "not_found", `no ledger record ${params.seq}`);
  }),
  http.get(`${API}/ledger`, async ({ request }) => {
    await lag();
    const u = new URL(request.url);
    const f = (k: string) => u.searchParams.get(k);
    const rows = [...ledger].reverse().filter((r) => (!f("kind") || r.kind === f("kind")) && (!f("family") || r.family === f("family")) && (!f("trial_id") || r.trial_id === f("trial_id")));
    return HttpResponse.json(page(rows, u));
  }),

  // jobs
  http.get(`${API}/jobs`, async () => {
    await lag();
    return HttpResponse.json(jobs.map(({ log_tail: _l, ...j }) => j));
  }),
  http.get(`${API}/jobs/:id/stream`, ({ params }) => {
    const job = jobs.find((j) => j.job_id === params.id);
    if (!job) return err(404, "not_found", `no job ${params.id}`);
    return sseResponse((push, close) => {
      push("state", { state: job.state });
      if (job.state !== "running" && job.state !== "queued") {
        setTimeout(close, 50);
        return () => {};
      }
      const set = jobListeners.get(job.job_id) ?? new Set();
      const p: Push = (e, d) => {
        push(e, d);
        if (e === "state" && (d as { state: string }).state !== "running") setTimeout(close, 50);
      };
      set.add(p);
      jobListeners.set(job.job_id, set);
      // the demo oms-sim job keeps logging slowly
      const h = job.kind === "oms-sim" ? setInterval(() => jobLog(job, `heartbeat · audit seq ${sessions.get("sess-001")?.info.audit_head.seq ?? 0}`), 2000) : undefined;
      return () => {
        set.delete(p);
        if (h) clearInterval(h);
      };
    });
  }),
  http.get(`${API}/jobs/:id`, async ({ params }) => {
    await lag();
    const job = jobs.find((j) => j.job_id === params.id);
    return job ? HttpResponse.json(job) : err(404, "not_found", `no job ${params.id}`);
  }),
  http.post(`${API}/jobs/:id/cancel`, async ({ params }) => {
    await lag();
    const job = jobs.find((j) => j.job_id === params.id);
    if (!job) return err(404, "not_found", `no job ${params.id}`);
    if (job.state === "running" || job.state === "queued") {
      jobLog(job, "cancel requested from the dashboard");
      jobState(job, "cancelled");
    }
    return HttpResponse.json({ ok: true, state: job.state });
  }),
];
