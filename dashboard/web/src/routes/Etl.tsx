/**
 * ETL apps (DASH-UX-004): Pipeline, Quarantine, Gaps, Recon, Builds — one primary table each; table views (`v`)
 * switch what the ONE table shows instead of putting tables side by side.
 */
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, dataOf } from "../api/client";
import type { BuildRecord, ExplainedGap, Pipeline, QuarantineRow, ReconBreak, ReconPair } from "../api/types";
import { useApi } from "../api/useApi";
import type { GEdge, GNode } from "../charts/Diagrams";
import { AppFrame, countText, useAppSearch, useSel } from "../components/AppFrame";
import { DataTable, columnsFromKeys, type ColumnDef } from "../components/DataTable";
import { ResultView } from "../components/ResultView";
import { KvGrid } from "../components/ui";
import { cellText, fmtCompact, fmtDuration, fmtInt, fmtNum, fmtTs } from "../lib/format";

const right = { align: "right" as const };
type R = Record<string, unknown>;

/** KV of any record (detail pane of a generic row). */
function RecordKv({ r, label = "record" }: { r: R; label?: string }) {
  return <KvGrid label={label} items={Object.entries(r).map(([k, v]) => [k, cellText(v), cellText(v)])} />;
}

/** Stage DAG data (kept for the chart helpers / tests; the app shows the stages as a table). */
export function pipelineGraph(p: Pipeline): { nodes: GNode[]; edges: GEdge[] } {
  const first = p.stages.find((s) => s.id === "readers") ?? p.stages[0];
  const depth = new Map<string, number>(p.stages.map((s) => [s.id, 0]));
  for (let i = 0; i < p.stages.length; i++) for (const e of p.edges) depth.set(e.to, Math.max(depth.get(e.to) ?? 0, (depth.get(e.from) ?? 0) + 1));
  const srcLayer = Math.max(0, (depth.get(first.id) ?? 1) - 1);
  const nodes: GNode[] = [
    ...p.stages.map((s) => ({ id: s.id, label: s.name, sub: s.function, kind: "stage" as const, layer: depth.get(s.id) })),
    ...p.sources.map((s) => ({ id: `src:${s.name}`, label: `${s.name} · ${fmtCompact(s.rows)}`, kind: "source" as const, layer: srcLayer, sub: undefined })),
  ];
  const edges: GEdge[] = [
    ...p.sources.map((s) => ({ from: `src:${s.name}`, to: first.id, label: undefined, detail: `${s.reader} → ${s.table}: ${fmtInt(s.rows)} rows` })),
    ...p.edges.map((e) => ({ from: e.from, to: e.to, label: undefined, detail: p.stages.find((s) => s.id === e.from)?.outputs.join(", ") })),
  ];
  return { nodes, edges };
}

// ---------------------------------------------------------------- Pipeline

export function PipelineApp() {
  const [res, reload] = useApi(api.pipeline, []);
  const s = useAppSearch();
  const [view, setView] = useState("stages");
  const [sel, open, close] = useSel();
  const p = dataOf(res);
  const rec: R | undefined = view === "stages" ? p?.stages.find((x) => x.id === sel) : p?.sources.find((x) => x.name === sel);
  return (
    <AppFrame
      app="pipeline"
      search={s}
      placeholder="Search stages"
      views={[
        { key: "stages", label: "stages" },
        { key: "readers", label: `source readers${p ? ` (${p.sources.length})` : ""}` },
      ]}
      view={view}
      onView={(v) => (setView(v), close())}
      detail={rec ? { title: String(rec.name ?? sel), body: <RecordKv r={rec} /> } : null}
      onClose={close}
    >
      <ResultView result={res} onRetry={reload} what="pipeline" fill>
        {(p) =>
          view === "stages" ? (
            <DataTable
              label="stages"
              data={p.stages}
              {...s.table}
              getRowId={(x) => x.id}
              onOpen={(x) => open(x.id)}
              selected={(x) => x.id === sel}
              columns={[
                { header: "stage", accessorKey: "name" },
                { header: "function", id: "fn", accessorFn: (x) => `${x.module}.${x.function}`, meta: { mono: true } },
                { header: "flow", columns: [{ header: "inputs", id: "in", accessorFn: (x) => x.inputs.join(", ") }, { header: "outputs", id: "out", accessorFn: (x) => x.outputs.join(", ") }] },
                { header: "description", accessorKey: "description" },
              ]}
            />
          ) : (
            <DataTable
              label="source readers"
              data={p.sources}
              {...s.table}
              getRowId={(x) => x.name}
              onOpen={(x) => open(x.name)}
              selected={(x) => x.name === sel}
              initialSort={[{ id: "rows", desc: true }]}
              columns={[
                { header: "source", accessorKey: "name", meta: { mono: true } },
                { header: "reader", accessorKey: "reader", meta: { mono: true } },
                { header: "table", accessorKey: "table", meta: { mono: true } },
                { header: "rows", accessorKey: "rows", cell: (c) => fmtInt(c.getValue() as number), meta: right },
              ]}
            />
          )
        }
      </ResultView>
    </AppFrame>
  );
}

// ---------------------------------------------------------------- Quarantine

const Q_COLS: (keyof QuarantineRow)[] = ["source", "table", "reason", "salvaged", "instrument_id", "event_time", "open", "high", "low", "close", "volume", "bid", "ask", "raw_row_ref", "available_ts", "source_seq"];

export function Quarantine() {
  const [params, setParams] = useSearchParams();
  const source = params.get("source") ?? "";
  const reason = params.get("reason") ?? "";
  const table = params.get("table") ?? "";
  const view = params.get("view") ?? "rows";
  const s = useAppSearch();
  const [sum, reloadSum] = useApi(api.quarantineSummary, []);
  const [rows, reloadRows] = useApi(() => api.quarantineRows({ source, reason, table, limit: 2000 }), [source, reason, table]);
  const [sel, setSel] = useState<R | null>(null);
  const set = (k: string, v: string) =>
    setParams((p) => {
      if (v) p.set(k, v);
      else p.delete(k);
      return p;
    });
  const sm = dataOf(sum);
  const srcs = [...new Set((sm?.by_source ?? []).map((x) => x.source))].sort();
  const reasons = [...new Set((sm?.by_source ?? []).map((x) => x.reason))].sort();
  const tables = [...new Set((sm?.rules ?? []).map((r) => r.table))].sort();
  const qcols = useMemo(() => columnsFromKeys<QuarantineRow & R>(Q_COLS as string[], { open: 1, high: 1, low: 1, close: 1, volume: 1, bid: 1, ask: 1, source_seq: 1 } as never), []);
  const rp = dataOf(rows);
  return (
    <AppFrame
      app="quarantine"
      search={s}
      placeholder="Search quarantined rows"
      views={[
        { key: "rows", label: "rows" },
        { key: "cells", label: "by source × reason" },
        { key: "rules", label: "rules" },
      ]}
      view={view}
      onView={(v) => (set("view", v === "rows" ? "" : v), setSel(null))}
      count={
        view === "rows" && rp
          ? `${countText(s.shown, s.total)}${rp.total > rp.items.length ? ` of ${fmtInt(rp.total)} (server page)` : ""} · ${sm ? `${fmtCompact(sm.rows)} quarantined · ${fmtCompact(sm.rows_salvaged)} salvaged` : ""}`
          : undefined
      }
      tools={
        view === "rows" ? (
          <>
            {(
              [
                ["source", source, srcs],
                ["reason", reason, reasons],
                ["table", table, tables],
              ] as const
            ).map(([k, v, opts]) => (
              <select key={k} className="ctl max-w-[140px]" value={v} onChange={(e) => set(k, e.target.value)} aria-label={`filter ${k}`}>
                <option value="">all {k}s</option>
                {opts.map((o) => (
                  <option key={o}>{o}</option>
                ))}
              </select>
            ))}
          </>
        ) : null
      }
      detail={sel ? { title: "quarantined row", body: <RecordKv r={sel} /> } : null}
      onClose={() => setSel(null)}
    >
      {view === "rows" && (
        <ResultView result={rows} onRetry={reloadRows} what="quarantine rows" empty="No quarantined rows match these filters." fill>
          {(p) => <DataTable label="quarantine rows" data={p.items as (QuarantineRow & R)[]} columns={qcols} {...s.table} onOpen={(r) => setSel(r)} />}
        </ResultView>
      )}
      {view === "cells" && (
        <ResultView result={sum} onRetry={reloadSum} what="quarantine summary" fill>
          {(x) => (
            <DataTable
              label="by source and reason"
              data={x.by_source}
              {...s.table}
              initialSort={[{ id: "rows", desc: true }]}
              onOpen={(r) =>
                setParams((p) => {
                  p.set("source", r.source);
                  p.set("reason", r.reason);
                  p.delete("view");
                  return p;
                })
              }
              columns={[
                { header: "source", accessorKey: "source", meta: { mono: true } },
                { header: "reason", accessorKey: "reason" },
                { header: "rows", accessorKey: "rows", cell: (c) => fmtInt(c.getValue() as number), meta: right },
              ]}
            />
          )}
        </ResultView>
      )}
      {view === "rules" && (
        <ResultView result={sum} onRetry={reloadSum} what="quarantine rules" fill>
          {(x) => <DataTable label="rules" data={x.rules} {...s.table} onOpen={(r) => setSel(r as unknown as R)} columns={[{ header: "table", accessorKey: "table", meta: { mono: true } }, { header: "reason", accessorKey: "reason" }, { header: "rule text", accessorKey: "text" }]} />}
        </ResultView>
      )}
    </AppFrame>
  );
}

// ---------------------------------------------------------------- Gaps

export function Gaps() {
  const [params, setParams] = useSearchParams();
  const instrument = params.get("instrument") ?? "";
  const kind = params.get("kind") ?? "";
  const s = useAppSearch();
  const [res, reload] = useApi(() => api.gaps({ instrument, kind, limit: 5000 }), [instrument, kind]);
  const [sel, setSel] = useState<ExplainedGap | null>(null);
  const set = (k: string, v: string) =>
    setParams((p) => {
      if (v) p.set(k, v);
      else p.delete(k);
      return p;
    });
  const p = dataOf(res);
  const cols: ColumnDef<ExplainedGap, unknown>[] = [
    { header: "instrument", accessorKey: "instrument", meta: { mono: true } },
    { header: "date", accessorKey: "date", meta: { mono: true } },
    { header: "kind", accessorKey: "kind" },
    { header: "reason", accessorKey: "reason" },
    { header: "source", accessorKey: "source", meta: { mono: true } },
    { header: "booked to", accessorKey: "booked_to_trade_date", cell: (c) => (c.getValue() as string) ?? "—" },
    { header: "notes", accessorKey: "notes" },
  ];
  return (
    <AppFrame
      app="gaps"
      search={s}
      placeholder="Search gaps"
      count={p ? `${countText(s.shown, s.total, "gaps")}${p.total > p.items.length ? ` of ${fmtInt(p.total)} — filter by instrument / kind` : ""}` : undefined}
      tools={
        <>
          <input className="ctl w-36 font-mono" placeholder="instrument (exact)" value={instrument} onChange={(e) => set("instrument", e.target.value)} aria-label="instrument" />
          <select className="ctl" value={kind} onChange={(e) => set("kind", e.target.value)} aria-label="kind">
            <option value="">all kinds</option>
            {["holiday_partial", "vendor_outage", "early_close", "halt", "dst_shift"].map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
        </>
      }
      detail={sel ? { title: `${sel.instrument} · ${sel.date}`, body: <RecordKv r={sel as unknown as R} /> } : null}
      onClose={() => setSel(null)}
    >
      <ResultView result={res} onRetry={reload} what="gaps" empty="No explained gaps match." fill>
        {(p) => <DataTable label="gaps" data={p.items} columns={cols} {...s.table} onOpen={setSel} initialSort={[{ id: "date", desc: true }]} />}
      </ResultView>
    </AppFrame>
  );
}

// ---------------------------------------------------------------- Recon

export function Recon() {
  const [res, reload] = useApi(api.recon, []);
  const s = useAppSearch();
  const [view, setView] = useState("breaks");
  const [sel, setSel] = useState<R | null>(null);
  const r = dataOf(res);
  const pairs = (r?.pairs ?? []) as ReconPair[];
  const breaks = useMemo(() => (r?.breaks ?? []) as ReconBreak[], [r]);
  const unexplained = (r?.unexplained ?? []) as ReconBreak[];
  const info = Object.entries((r?.informational ?? {}) as Record<string, Record<string, unknown>>);
  const breakCols: ColumnDef<ReconBreak, unknown>[] = [
    { header: "instrument", accessorKey: "instrument", meta: { mono: true } },
    { header: "day", accessorKey: "day", meta: { mono: true } },
    { header: "field", accessorKey: "field" },
    { header: "values", columns: [{ header: "primary", accessorKey: "primary", cell: (c) => cellText(c.getValue()), meta: right }, { header: "secondary", accessorKey: "secondary", cell: (c) => cellText(c.getValue()), meta: right }, { header: "diff", accessorKey: "diff", cell: (c) => cellText(c.getValue()), meta: { ...right, signed: true } }] },
    { header: "explained", accessorKey: "explained", cell: (c) => (c.getValue() ? "yes" : "UNEXPLAINED") },
    { header: "reason", accessorKey: "reason", cell: (c) => String(c.getValue() ?? "—") },
  ];
  const byMonth = useMemo(
    () =>
      Object.values(
        breaks.reduce<Record<string, { month: string; breaks: number; explained: number; max_abs_diff: number }>>((acc, b) => {
          const m = String(b.day ?? "").slice(0, 7);
          const row = (acc[m] ??= { month: m, breaks: 0, explained: 0, max_abs_diff: 0 });
          row.breaks += 1;
          row.explained += b.explained ? 1 : 0;
          row.max_abs_diff = Math.max(row.max_abs_diff, Math.abs(Number(b.diff) || 0));
          return acc;
        }, {}),
      ),
    [breaks],
  );
  const facts = r ? `${pairs.length} pairs · ${fmtCompact(pairs.reduce((a, p) => a + (p.n_compared ?? 0), 0))} compared · ${breaks.length} breaks · ${unexplained.length} unexplained · ${fmtInt(r.silently_accepted)} silently accepted` : "…";
  return (
    <AppFrame
      app="recon"
      search={s}
      placeholder="Search recon"
      views={[
        { key: "breaks", label: `breaks (${breaks.length})` },
        { key: "unexplained", label: `unexplained (${unexplained.length})` },
        { key: "pairs", label: `pairs (${pairs.length})` },
        { key: "month", label: "by month" },
        { key: "info", label: "informational" },
      ]}
      view={view}
      onView={(v) => (setView(v), setSel(null))}
      count={`${countText(s.shown, s.total)} · ${facts}`}
      detail={sel ? { title: "recon record", body: <RecordKv r={sel} /> } : null}
      onClose={() => setSel(null)}
    >
      <ResultView result={res} onRetry={reload} what="recon report" fill>
        {() => (
          <>
            {view === "breaks" && <DataTable<ReconBreak> label="recon breaks" data={breaks} columns={breakCols} {...s.table} onOpen={(b) => setSel(b as unknown as R)} />}
            {view === "unexplained" && <DataTable<ReconBreak> label="unexplained breaks" data={unexplained} columns={breakCols} {...s.table} onOpen={(b) => setSel(b as unknown as R)} />}
            {view === "pairs" && (
              <DataTable<ReconPair>
                label="recon pairs"
                data={pairs}
                {...s.table}
                onOpen={(p) => setSel(p as unknown as R)}
                columns={[
                  { header: "instrument", accessorKey: "instrument", meta: { mono: true } },
                  { header: "field", accessorKey: "field" },
                  { header: "sources", columns: [{ header: "primary", accessorKey: "primary", meta: { mono: true } }, { header: "secondary", accessorKey: "secondary", meta: { mono: true } }] },
                  { header: "window", id: "window", accessorFn: (p) => (p.window ? `${p.window[0]} → ${p.window[1]}` : "—"), meta: { mono: true } },
                  { header: "counts", columns: [{ header: "days", accessorKey: "n_days", cell: (c) => fmtInt(c.getValue() as number), meta: right }, { header: "compared", accessorKey: "n_compared", cell: (c) => fmtInt(c.getValue() as number), meta: right }, { header: "> thr", accessorKey: "n_exceed_threshold", cell: (c) => fmtInt(c.getValue() as number), meta: right }] },
                  { header: "threshold", accessorKey: "threshold", cell: (c) => cellText(c.getValue()), meta: right },
                ]}
              />
            )}
            {view === "month" && (
              <DataTable
                label="breaks by month"
                data={byMonth}
                {...s.table}
                getRowId={(x) => x.month}
                initialSort={[{ id: "month", desc: true }]}
                columns={[
                  { header: "month", accessorKey: "month", meta: { mono: true } },
                  { header: "breaks", accessorKey: "breaks", meta: right },
                  { header: "explained", accessorKey: "explained", meta: right },
                  { header: "max |diff|", accessorKey: "max_abs_diff", cell: (c) => fmtNum(c.getValue() as number), meta: right },
                ]}
              />
            )}
            {view === "info" && (
              <DataTable
                label="informational"
                data={info.map(([k, v]) => ({ key: k, what: cellText(v.rule ?? v.why_not_a_gate ?? `${cellText(v.primary)} vs ${cellText(v.secondary)}`), raw: v }))}
                {...s.table}
                getRowId={(x) => x.key}
                onOpen={(x) => setSel({ check: x.key, ...x.raw })}
                columns={[
                  { header: "check", accessorKey: "key", meta: { mono: true } },
                  { header: "rule / why not a gate", accessorKey: "what" },
                ]}
              />
            )}
          </>
        )}
      </ResultView>
    </AppFrame>
  );
}

// ---------------------------------------------------------------- Builds

export function Builds() {
  const [res, reload] = useApi(api.builds, []);
  const s = useAppSearch();
  const [sel, setSel] = useState<BuildRecord | null>(null);
  return (
    <AppFrame app="builds" search={s} placeholder="Search builds" detail={sel ? { title: `build ${fmtTs(sel.ts)}`, body: <RecordKv r={sel as unknown as R} /> } : null} onClose={() => setSel(null)}>
      <ResultView result={res} onRetry={reload} what="builds" empty="No builds recorded." fill>
        {(bs) => (
          <DataTable
            label="builds"
            data={bs}
            {...s.table}
            onOpen={setSel}
            initialSort={[{ id: "ts", desc: true }]}
            columns={[
              { header: "ts", accessorKey: "ts", cell: (c) => fmtTs(c.getValue() as string) },
              { header: "snapshot", accessorKey: "snapshot_id", meta: { mono: true } },
              { header: "trigger", accessorKey: "trigger" },
              { header: "cost", columns: [{ header: "wall", accessorKey: "wall_s", cell: (c) => fmtDuration(c.getValue() as number), meta: right }, { header: "peak RSS GB", accessorKey: "peak_rss_gb", meta: right }] },
              { header: "from", accessorKey: "source" },
              { header: "ref", accessorKey: "ref", meta: { mono: true } },
            ]}
          />
        )}
      </ResultView>
    </AppFrame>
  );
}
