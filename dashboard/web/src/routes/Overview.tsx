/**
 * Overview app (DASH-UX-004): ONE status table of what the loop is doing now (≈ 20 rows). Enter on a row jumps to
 * the row's app. No panes, no tiles.
 */
import { useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { api, dataOf } from "../api/client";
import type { Overview as O } from "../api/types";
import { useApi } from "../api/useApi";
import { APP_BY_ID } from "../apps/registry";
import { AppFrame, useAppSearch } from "../components/AppFrame";
import { DataTable, type ColumnDef } from "../components/DataTable";
import { ResultView } from "../components/ResultView";
import { IntentChip } from "../components/ui";
import { fmtCompact, fmtDuration, fmtInt, fmtTs } from "../lib/format";
import { useMeta } from "../lib/meta";

export type Health = "ok" | "warn" | "fail" | "none";

/** One row of the Overview status table. */
export interface StatusRow {
  id: string;
  area: string;
  item: string;
  value: string;
  status: Health;
  note: string;
  /** App id (registry) the row jumps to. */
  app: string;
  to: string;
}

const H_INTENT = { ok: "success", warn: "warning", fail: "error", none: "none" } as const;
const H_ICON = { ok: "✓", warn: "▲", fail: "✕", none: "–" } as const;
const H_TEXT = { ok: "ok", warn: "attention", fail: "failing", none: "idle" } as const;

/** Series partitions are `<root>.<YYYY-MM>`: first / last month of a series-partitioned table. */
export function seriesSpan(series: string[] | null | undefined): [string | null, string | null] {
  const months = (series ?? []).map((s) => s.slice(s.indexOf(".") + 1)).filter((m) => /^\d{4}-\d{2}/.test(m)).sort();
  return [months[0] ?? null, months.at(-1) ?? null];
}

export interface StatusInputs {
  o: O;
  tables?: { name: string; rows: number; series?: string[] | null }[];
  raw?: { sources: number; cutoff: string | null; sums: number };
  builds?: { ts: string; wall_s: number | null }[];
  hyps?: { family: string; status: string; trials_spent?: number | null }[];
  gates?: { file: string; ts: string; components: Record<string, { pass: number; total: number }> }[];
  runs?: { total: number; newest: string | null };
  jobs?: { state: string; started_at: string | null; kind: string }[];
  agents?: { available: boolean; error?: string | null; agents: { name: string; status: string }[] };
  sessions?: { state: string }[];
}

/** The status rows (pure; unit-tested). */
export function statusRows(x: StatusInputs): StatusRow[] {
  const { o } = x;
  const row = (id: string, area: string, item: string, value: string, status: Health, app: string, note = "", to?: string): StatusRow => ({ id, area, item, value, status, note, app, to: to ?? APP_BY_ID[app]?.path ?? "/" });
  const a = o.latest_audit?.components ?? {};
  const full = (c: string) => !!a[c] && a[c].pass === a[c].total;
  const audit = (["A", "B", "C", "D"] as const).map((c) => (a[c] ? `${c} ${a[c].pass}/${a[c].total}` : `${c} —`)).join(" · ");
  const fams = [...new Set((x.hyps ?? []).map((h) => h.family))].sort();
  const build = [...(x.builds ?? [])].sort((p, q) => q.ts.localeCompare(p.ts))[0];
  const gs = [...(x.gates ?? [])].sort((p, q) => q.ts.localeCompare(p.ts));
  const dGate = gs.find((g) => g.components.D);
  const running = (x.jobs ?? []).filter((j) => j.state === "running" || j.state === "queued");
  const lastJob = [...(x.jobs ?? [])].sort((p, q) => (q.started_at ?? "").localeCompare(p.started_at ?? ""))[0];
  const ag = x.agents;
  const working = ag?.agents.filter((w) => w.status === "working") ?? [];
  const rows: StatusRow[] = [
    row("snapshot", "data", "snapshot", `${o.snapshot_id?.slice(0, 16) ?? "—"} · built ${fmtTs(o.snapshot_created_at)}`, o.manifest_ready === false ? "warn" : "ok", "snapshots", o.snapshot_id ?? ""),
    row("tables", "data", "tables / rows", `${o.tables} tables · ${fmtCompact(o.rows_total)} rows`, "ok", "tables", `${fmtInt(o.rows_total)} rows`),
    row("quarantine", "data", "quarantine", `${fmtCompact(o.quarantine_rows)} rows quarantined`, "ok", "quarantine", fmtInt(o.quarantine_rows)),
    row("sources", "data", "sources REAL / ASSUMED", `${o.sources.real} REAL · ${o.sources.assumed} ASSUMED`, o.sources.assumed > 0 ? "warn" : "ok", "sources", "ASSUMED = no available_ts in the source: delay is an assumption"),
    row("freshness", "data", "data freshness", `raw cutoff ${x.raw?.cutoff ? x.raw.cutoff.slice(0, 10) : "…"} · snapshot built ${fmtTs(o.snapshot_created_at)} · last build ${build ? fmtTs(build.ts) : "—"}`, "ok", "snapshots", "lockbox: nothing after the raw cutoff enters the warehouse"),
    row("raw", "data", "raw store", x.raw ? `${x.raw.sources} sources · ${fmtInt(x.raw.sums)} SHA256SUMS lines` : "…", "ok", "raw"),
    row("build", "etl", "last warehouse build", build ? `${fmtTs(build.ts)} · wall ${fmtDuration(build.wall_s)}` : "—", build ? "ok" : "none", "builds"),
    row("hypotheses", "research", "hypotheses", `${o.hypotheses.total ?? (x.hyps?.length ?? "…")} cards · ${o.hypotheses.closed} closed · alive ${o.hypotheses.alive} · held ${o.hypotheses.held} · blocked ${o.hypotheses.blocked}`, "warn", "hypotheses"),
    ...fams.map((f) => {
      const hs = (x.hyps ?? []).filter((h) => h.family === f);
      const c = (s: string) => hs.filter((h) => h.status === s).length;
      return row(`fam-${f}`, "research", `family ${f}`, `${hs.length} cards · killed ${c("killed")} · alive ${c("alive")} · held ${c("held") + c("blocked")} · trials ${hs.reduce((n, h) => n + (h.trials_spent ?? 0), 0)}`, c("alive") > 0 ? "ok" : "none", "hypotheses", "", `/research?family=${f}`);
    }),
    row("N", "research", "N (scored trials)", `N = ${o.hypotheses.N}`, o.hypotheses.N > 0 ? "ok" : "warn", "ledger", "no strategy has a scored trial: all PnL is UNVALIDATED"),
    row("ledger", "books", "ledger head + chain", `seq ${o.ledger.head_seq} · chain ${o.ledger.chain_ok ? "ok" : "BROKEN"} · ${o.ledger.head_hash?.slice(0, 12) ?? ""}`, o.ledger.chain_ok ? "ok" : "fail", "ledger"),
    row("audit", "judge", "latest frozen audit A/B/C/D", o.latest_audit ? `${audit} · ${fmtTs(o.latest_audit.ts)}` : "none", full("A") && full("B") && full("C") ? (full("D") ? "ok" : "warn") : "fail", "gates", o.latest_audit?.file ?? "", o.latest_audit?.file ? `/backtest/gates?file=${encodeURIComponent(o.latest_audit.file)}` : undefined),
    row("judge", "judge", "judge state", gs.length ? `${gs.length} gate files · newest ${fmtTs(gs[0].ts)}${dGate ? ` · Rubric D ${dGate.components.D.pass}/${dGate.components.D.total}` : ""}` : "…", dGate && dGate.components.D.pass === dGate.components.D.total ? "ok" : "warn", "audits"),
    row("runs", "backtest", "engine runs", x.runs ? `${x.runs.total} runs · newest ${fmtTs(x.runs.newest)} · toy strategies only` : "…", "warn", "runs"),
    row("jobs", "books", "jobs running", `${o.jobs_running} running${lastJob ? ` · last ${lastJob.kind} ${fmtTs(lastJob.started_at)}` : ""}`, running.length ? "ok" : "none", "jobs"),
    row("workers", "agents", "workers working (hub)", ag ? (ag.available ? `${working.length} working of ${ag.agents.length} live${working.length ? ` · ${working.slice(0, 4).map((w) => w.name).join(", ")}${working.length > 4 ? " …" : ""}` : ""}` : "hub unreachable") : "…", ag ? (ag.available ? "ok" : "fail") : "none", "agents", ag?.error ?? ""),
    row("sim", "execution", "sim sessions", x.sessions ? `${x.sessions.length} sessions · ${x.sessions.filter((s) => s.state !== "archived").length} live · paper only` : "…", "none", "orders"),
    row("api", "system", "dashboard / hub", `api up · code ${o.code_sha?.slice(0, 10) ?? "—"} · hub ${ag ? (ag.available ? "up" : "down") : "…"}`, ag && !ag.available ? "warn" : "ok", "agents"),
  ];
  return rows;
}

export function Overview() {
  const { overview, reload } = useMeta();
  const nav = useNavigate();
  const s = useAppSearch();
  const o = dataOf(overview);
  const [jobs] = useApi(api.jobs, [], { pollMs: 5000 });
  const [agents] = useApi(api.overviewAgents, [], { pollMs: 3000 });
  const [tables] = useApi(api.tables, []);
  const [gates] = useApi(api.gates, []);
  const [raw] = useApi(api.raw, []);
  const [builds] = useApi(api.builds, []);
  const [runs] = useApi(() => api.runs({ limit: 500 }), [], { pollMs: 10_000 });
  const [sessions] = useApi(api.sessions, [], { pollMs: 10_000 });
  const [hyps] = useApi(() => api.hypotheses({ family: "", status: "" }), []);

  const rows = useMemo(() => {
    if (!o) return [];
    const r = dataOf(raw);
    const rs = dataOf(runs);
    return statusRows({
      o,
      tables: dataOf(tables),
      raw: r ? { sources: r.sources.length, cutoff: r.cutoff_utc ?? null, sums: r.sha256sums_lines } : undefined,
      builds: dataOf(builds),
      hyps: dataOf(hyps),
      gates: dataOf(gates),
      runs: rs ? { total: rs.total, newest: rs.items.map((x) => x.started_at).filter(Boolean).sort().at(-1) ?? null } : undefined,
      jobs: dataOf(jobs),
      agents: dataOf(agents),
      sessions: dataOf(sessions),
    });
  }, [o, raw, runs, tables, builds, hyps, gates, jobs, agents, sessions]);

  const cols: ColumnDef<StatusRow, unknown>[] = [
    {
      header: "what",
      columns: [
        { header: "area", accessorKey: "area", meta: { width: 96 } },
        { header: "item", accessorKey: "item", cell: (c) => <b>{c.getValue() as string}</b>, meta: { width: 210 } },
      ],
    },
    {
      header: "state",
      columns: [
        { header: "value", accessorKey: "value", cell: (c) => <span title={c.row.original.note || (c.getValue() as string)}>{c.getValue() as string}</span>, meta: { width: 640 } },
        {
          header: "status",
          accessorKey: "status",
          cell: (c) => {
            const h = c.getValue() as Health;
            return (
              <IntentChip intent={H_INTENT[h]} icon={H_ICON[h]}>
                {H_TEXT[h]}
              </IntentChip>
            );
          },
          meta: { width: 104 },
        },
      ],
    },
    {
      header: "go to (Enter)",
      columns: [
        { header: "app", id: "app", accessorFn: (r) => APP_BY_ID[r.app]?.label ?? r.app, meta: { width: 120 } },
        { header: "function", id: "mn", accessorFn: (r) => `${APP_BY_ID[r.app]?.mn ?? ""} <GO>`, meta: { width: 100 } },
      ],
    },
  ];

  return (
    <AppFrame app="overview" search={s} placeholder="Search the status">
      <ResultView result={overview} onRetry={reload} what="overview" fill>
        {() => <DataTable label="status" data={rows} columns={cols} {...s.table} onOpen={(r) => nav(r.to)} getRowId={(r) => r.id} live />}
      </ResultView>
    </AppFrame>
  );
}
