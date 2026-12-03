/**
 * Data apps (DASH-UX-004): Tables, Instruments + as-of, Sources, Snapshots, Raw store — each ONE primary table with
 * a search box; Enter opens the row's detail pane, Esc closes it.
 */
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, dataOf } from "../api/client";
import type { AsOfResponse, SnapshotSummary, SourceInfo, TableDetail, TableSummary } from "../api/types";
import { useAction, useApi } from "../api/useApi";
import { AppFrame, DetailSection, countText, useAppSearch, useSel } from "../components/AppFrame";
import { DataTable, rowsToObjects, type ColumnDef } from "../components/DataTable";
import { ErrorBox, ResultView } from "../components/ResultView";
import { DelayBadge, FormRow, FormTable, Hash, KvGrid } from "../components/ui";
import { cellText, fmtBytes, fmtCompact, fmtDuration, fmtInt, fmtTs } from "../lib/format";
import { seriesSpan } from "./Overview";

const right = { align: "right" as const };

// ---------------------------------------------------------------- Tables

export function DataTables() {
  const { name } = useParams();
  const nav = useNavigate();
  const s = useAppSearch();
  const [res, reload] = useApi(api.tables, []);
  const cols: ColumnDef<TableSummary, unknown>[] = [
    { header: "table", accessorKey: "name", meta: { mono: true } },
    {
      header: "size",
      columns: [
        { header: "rows", accessorKey: "rows", cell: (c) => fmtCompact(c.getValue() as number), meta: right },
        { header: "instruments", accessorKey: "instruments", cell: (c) => fmtCompact(c.getValue() as number), meta: right },
        { header: "files", accessorKey: "files", cell: (c) => fmtInt(c.getValue() as number), meta: right },
      ],
    },
    {
      header: "coverage (series tables)",
      columns: [
        { header: "first", id: "first", accessorFn: (t) => seriesSpan(t.series)[0] ?? "per instrument", meta: { mono: true } },
        { header: "last", id: "last", accessorFn: (t) => seriesSpan(t.series)[1] ?? "per instrument", meta: { mono: true } },
      ],
    },
    { header: "partitioning", accessorKey: "partitioning" },
    { header: "sources", id: "sources", accessorFn: (t) => t.sources.join(", ") },
  ];
  return (
    <AppFrame
      app="tables"
      search={s}
      placeholder="Search tables"
      detail={name ? { title: `table ${name}`, right: <a href={`/data/instruments?table=${encodeURIComponent(name)}`} onClick={(e) => (e.preventDefault(), nav(`/data/instruments?table=${encodeURIComponent(name)}`))}>instruments + as-of (g i)</a>, body: <TableDetailBody key={name} name={name} /> } : null}
      onClose={() => nav("/data")}
    >
      <ResultView result={res} onRetry={reload} what="tables" empty="No canonical tables in this snapshot." fill>
        {(ts) => <DataTable label="tables" data={ts} columns={cols} {...s.table} getRowId={(t) => t.name} selected={(t) => t.name === name} onOpen={(t) => nav(`/data/tables/${t.name}`)} />}
      </ResultView>
    </AppFrame>
  );
}

/** Kept for older imports: the detail route is the Tables app with its detail pane open. */
export const TableDetailPage = DataTables;

function TableDetailBody({ name }: { name: string }) {
  const [res, reload] = useApi(() => api.table(name), [name]);
  return (
    <ResultView result={res} onRetry={reload} what={`table ${name}`}>
      {(t) => {
        const [first, last] = seriesSpan(t.series);
        const schema = [...t.contract_columns.map((c) => ({ group: "contract", name: c.name, dtype: c.dtype, nullable: false })), ...t.value_columns.map((c) => ({ group: "value", ...c }))];
        return (
          <>
            <KvGrid
              cols={2}
              label="table"
              items={[
                ["rows", fmtInt(t.rows)],
                ["instruments", fmtInt(t.instruments)],
                ["files", fmtInt(t.files)],
                ["partitioning", t.partitioning],
                ["series", t.series?.length ? fmtInt(t.series.length) : "—"],
                ["span", first ? `${first} → ${last}` : "per instrument"],
                ["sources", t.sources.length, t.sources.join(", ")],
                ["PIT rule", "as_of(T) closed-open", t.pit_rule],
              ]}
            />
            <DetailSection title="Schema — contract columns first">
              <DataTable label="schema" data={schema} bare height={Math.min(10, schema.length) * 28} getRowId={(r) => r.name} columns={[{ header: "group", accessorKey: "group" }, { header: "column", accessorKey: "name", meta: { mono: true } }, { header: "dtype", accessorKey: "dtype", meta: { mono: true } }, { header: "null", accessorKey: "nullable", cell: (c) => (c.getValue() ? "yes" : "no") }]} />
            </DetailSection>
            <DetailSection title="Sources and delay (available_ts − event_time)">
              <DataTable
                label="delays"
                data={t.delay}
                bare
                height={Math.max(1, Math.min(6, t.delay.length)) * 28}
                getRowId={(d) => d.source}
                columns={[
                  { header: "source", accessorKey: "source", meta: { mono: true } },
                  { header: "kind", accessorKey: "kind", cell: (c) => <DelayBadge kind={c.getValue() as "REAL" | "ASSUMED"} />, meta: { width: 90 } },
                  { header: "p50", id: "p50", accessorFn: (d) => d.seconds?.p50 ?? null, cell: (c) => fmtDuration(c.getValue() as number | null), meta: right },
                  { header: "p99", id: "p99", accessorFn: (d) => d.seconds?.p99 ?? null, cell: (c) => fmtDuration(c.getValue() as number | null), meta: right },
                  { header: "assumed", accessorKey: "assumed_delay_seconds", cell: (c) => fmtDuration(c.getValue() as number | null), meta: right },
                ]}
              />
            </DetailSection>
            {t.series && t.series.length > 0 && <SeriesSummary series={t.series} />}
          </>
        );
      }}
    </ResultView>
  );
}

/** Series partitions (`<root>.<YYYY-MM>`) grouped by root: first → last month and count. */
function SeriesSummary({ series }: { series: string[] }) {
  const groups = useMemo(() => {
    const m = new Map<string, string[]>();
    for (const x of series) {
      const i = x.indexOf(".");
      const root = i > 0 ? x.slice(0, i) : x;
      m.set(root, [...(m.get(root) ?? []), i > 0 ? x.slice(i + 1) : ""]);
    }
    return [...m.entries()].map(([root, ms]) => {
      const sorted = [...ms].sort();
      return { root, first: sorted[0], last: sorted[sorted.length - 1], n: sorted.length };
    });
  }, [series]);
  return (
    <DetailSection title={`Series partitions — ${fmtInt(series.length)} by root`}>
      <DataTable label="series roots" data={groups} bare height={Math.min(8, groups.length) * 28} getRowId={(g) => g.root} columns={[{ header: "root", accessorKey: "root", meta: { mono: true } }, { header: "first", accessorKey: "first", meta: { mono: true } }, { header: "last", accessorKey: "last", meta: { mono: true } }, { header: "series", accessorKey: "n", meta: right }]} />
    </DetailSection>
  );
}

// ---------------------------------------------------------------- Instruments + as-of

export function Instruments() {
  const [params, setParams] = useSearchParams();
  const [tables] = useApi(api.tables, []);
  const ts = dataOf(tables) ?? [];
  const table = params.get("table") ?? ts.find((t) => t.name === "bars_1m")?.name ?? ts[0]?.name ?? null;
  // the search box is a SERVER search (one request per pause)
  const [q, setQ] = useState("");
  const [dq, setDq] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setDq(q.trim()), 250);
    return () => clearTimeout(t);
  }, [q]);
  const [res, reload] = useApi(table ? () => api.tableInstruments(table, { q: dq, limit: 5000 }) : null, [table, dq]);
  const [sel, open, close] = useSel();
  const p = dataOf(res);
  return (
    <AppFrame
      app="instruments"
      search={{ q, setQ }}
      placeholder="Search instruments (server)"
      count={p ? (p.total > p.items.length ? `${fmtInt(p.items.length)} of ${fmtInt(p.total)} — refine the search` : countText(p.total, p.total, "instruments")) : "…"}
      tools={
        <select
          className="ctl font-mono"
          value={table ?? ""}
          onChange={(e) =>
            setParams((pp) => {
              pp.set("table", e.target.value);
              pp.delete("sel");
              return pp;
            })
          }
          aria-label="table"
        >
          {ts.map((t) => (
            <option key={t.name}>{t.name}</option>
          ))}
        </select>
      }
      detail={sel && table ? { title: `${sel} · ${table}`, body: <InstrumentDetail key={`${table}|${sel}`} table={table} instrument={sel} /> } : null}
      onClose={close}
    >
      {!table ? (
        <div className="text-muted p-2">No tables.</div>
      ) : (
        <ResultView result={res} onRetry={reload} what="instruments" empty="No instruments match." fill>
          {(p) => (
            <DataTable
              label="instruments"
              data={p.items}
              height="fill"
              query=""
              getRowId={(r) => r.instrument_id}
              selected={(r) => r.instrument_id === sel}
              onOpen={(r) => open(r.instrument_id)}
              columns={[
                { header: "instrument_id", accessorKey: "instrument_id", meta: { mono: true, width: 360 } },
                { header: "rows", accessorKey: "rows", cell: (c) => fmtInt(c.getValue() as number), meta: { ...right, width: 140 } },
              ]}
            />
          )}
        </ResultView>
      )}
    </AppFrame>
  );
}

function InstrumentDetail({ table, instrument }: { table: string; instrument: string }) {
  const [cov, reloadCov] = useApi(() => api.tableCoverage(table, instrument), [table, instrument]);
  const [t] = useApi(() => api.table(table), [table]);
  const td = dataOf(t);
  return (
    <>
      {td && <AsOfForm t={td} instrument={instrument} />}
      <DetailSection title="Coverage — rows by year (Store.as_of)">
        <ResultView result={cov} onRetry={reloadCov} what="coverage">
          {(c) => (
            <DataTable
              label="coverage years"
              data={[...c.years].reverse()}
              bare
              height={Math.min(10, c.years.length) * 28}
              getRowId={(y) => String(y.year)}
              columns={[
                { header: "year", accessorKey: "year" },
                { header: "rows", accessorKey: "rows", cell: (x) => fmtInt(x.getValue() as number | null), meta: right },
                { header: "files", accessorKey: "files", cell: (x) => fmtInt(x.getValue() as number | null), meta: right },
              ]}
            />
          )}
        </ResultView>
      </DetailSection>
    </>
  );
}

function AsOfForm({ t, instrument }: { t: TableDetail; instrument: string }) {
  const [asOf, setAsOf] = useState("2024-03-08T21:00:00Z");
  const [insts, setInsts] = useState(instrument);
  const [fields, setFields] = useState<string[]>([]);
  const [limit, setLimit] = useState(1000);
  const [clientMs, setClientMs] = useState<number | null>(null);
  const action = useAction((name: string, body: Parameters<typeof api.asOf>[1]) => api.asOf(name, body));
  const instruments = insts.split(/[,\s]+/).filter(Boolean);
  const errs = asOfErrors(asOf, instruments, limit);
  const valid = !errs.asOf && !errs.instruments && !errs.limit;
  const run = async () => {
    const t0 = performance.now();
    await action.run(t.name, { as_of: new Date(asOf).toISOString(), instruments, fields: fields.length ? fields : undefined, limit });
    setClientMs(Math.round(performance.now() - t0));
  };
  return (
    <DetailSection title="As-of query — Store.as_of(T, instruments, fields)">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (valid) void run();
        }}
      >
        <FormTable className="w-full">
          <FormRow label="T (UTC)" htmlFor="aq-t" error={errs.asOf} tip="ISO-8601 instant. Point in time: nothing published after T is returned.">
            <input id="aq-t" className="ctl w-52 font-mono" value={asOf} onChange={(e) => setAsOf(e.target.value)} aria-label="as of" aria-invalid={!!errs.asOf} />
          </FormRow>
          <FormRow label="instruments" htmlFor="aq-i" error={errs.instruments} tip="≤ 20, comma or space separated">
            <input id="aq-i" className="ctl w-56 font-mono" value={insts} onChange={(e) => setInsts(e.target.value)} aria-label="instruments" aria-invalid={!!errs.instruments} />
          </FormRow>
          <FormRow label="limit" htmlFor="aq-l" error={errs.limit} tip="1 … 5000 rows (the latest rows are kept when truncated)">
            <input id="aq-l" className="ctl w-20 tnum text-right" type="number" min={1} max={5000} value={limit} onChange={(e) => setLimit(Number(e.target.value))} aria-label="limit" aria-invalid={!!errs.limit} />
          </FormRow>
          <FormRow label="fields" tip="none checked = all value columns">
            <fieldset className="flex flex-wrap gap-x-2 gap-y-0 items-center max-h-[84px] overflow-auto m-0 p-0 border-0">
              {t.value_columns.map((c) => (
                <label key={c.name} className="flex items-center gap-1 font-mono text-[12px]">
                  <input type="checkbox" checked={fields.includes(c.name)} onChange={(e) => setFields((f) => (e.target.checked ? [...f, c.name] : f.filter((x) => x !== c.name)))} />
                  {c.name}
                </label>
              ))}
            </fieldset>
          </FormRow>
          <tr>
            <td />
            <td>
              <button className="btn btn-primary" type="submit" disabled={!valid || action.state?.state === "loading"}>
                Run as_of
              </button>
            </td>
          </tr>
        </FormTable>
      </form>
      {action.state?.state === "error" && <ErrorBox code={action.state.error.code} message={action.state.error.message} what="as_of" />}
      {action.state?.state === "loading" && <div className="text-muted px-1">querying…</div>}
      {action.state?.state === "loaded" && <AsOfResult r={action.state.data} clientMs={clientMs} />}
    </DetailSection>
  );
}

/** As-of form validation (Kado error toggles). */
export function asOfErrors(asOf: string, instruments: string[], limit: number): { asOf?: string; instruments?: string; limit?: string } {
  const e: { asOf?: string; instruments?: string; limit?: string } = {};
  if (Number.isNaN(Date.parse(asOf))) e.asOf = "not an ISO-8601 time";
  if (!instruments.length) e.instruments = "pick an instrument (table above) or type one";
  else if (instruments.length > 20) e.instruments = `${instruments.length} instruments: at most 20`;
  if (!Number.isInteger(limit) || limit < 1 || limit > 5000) e.limit = "between 1 and 5000";
  return e;
}

function AsOfResult({ r, clientMs }: { r: AsOfResponse; clientMs: number | null }) {
  const names = r.columns.map((c) => c.name);
  const data = useMemo(() => rowsToObjects(names, r.rows), [r]); // eslint-disable-line react-hooks/exhaustive-deps
  const isNum = (d: string) => d === "double" || d.startsWith("float") || d.startsWith("int");
  const isTs = (d: string) => d.startsWith("timestamp") || d.startsWith("datetime64");
  const cols: ColumnDef<Record<string, unknown>, unknown>[] = r.columns.map((c) => ({
    id: c.name,
    header: c.name,
    accessorFn: (x) => x[c.name],
    cell: (x) => cellText(x.getValue()),
    meta: { align: isNum(c.dtype) ? "right" : undefined, mono: isTs(c.dtype) || c.name === "instrument_id" },
  }));
  return (
    <>
      <div className="px-1 text-ink-2 tnum leading-[24px]">
        <b className="text-ink">{fmtInt(r.rows.length)}</b> rows{r.total_rows != null ? ` of ${fmtInt(r.total_rows)} visible at T` : ""}
        {r.truncated ? " (truncated: latest rows)" : ""} · server {r.elapsed_ms} ms{clientMs !== null ? ` · round trip ${clientMs} ms` : ""}
      </div>
      <DataTable label="as-of result" data={data} columns={cols} bare height={12 * 28} />
    </>
  );
}

// ---------------------------------------------------------------- Sources

export function DataSources() {
  const [res, reload] = useApi(api.sources, []);
  const s = useAppSearch();
  const [sel, open, close] = useSel();
  const all = dataOf(res) ?? [];
  const shown = all.find((x) => x.name === sel) ?? null;
  const cols: ColumnDef<SourceInfo, unknown>[] = [
    { header: "source", accessorKey: "name", meta: { mono: true } },
    { header: "delay", accessorKey: "kind", cell: (c) => <DelayBadge kind={c.getValue() === "REAL" ? "REAL" : "ASSUMED"} />, meta: { width: 96 } },
    { header: "table", id: "table", accessorFn: (x) => (x.tables?.length ? x.tables.join(", ") : x.table), meta: { mono: true } },
    {
      header: "delay available_ts − event_time",
      columns: [
        { header: "p50", id: "p50", accessorFn: (x) => x.delay_seconds?.p50 ?? null, cell: (c) => fmtDuration(c.getValue() as number | null), meta: right },
        { header: "p99", id: "p99", accessorFn: (x) => x.delay_seconds?.p99 ?? null, cell: (c) => fmtDuration(c.getValue() as number | null), meta: right },
        { header: "max", id: "max", accessorFn: (x) => x.delay_seconds?.max ?? null, cell: (c) => fmtDuration(c.getValue() as number | null), meta: right },
        { header: "assumed", accessorKey: "assumed_delay_seconds", cell: (c) => fmtDuration(c.getValue() as number | null), meta: right },
      ],
    },
    { header: "rows", accessorKey: "rows", cell: (c) => fmtInt(c.getValue() as number), meta: right },
    { header: "note", accessorKey: "note" },
  ];
  return (
    <AppFrame
      app="sources"
      search={s}
      placeholder="Search sources"
      count={all.length ? `${countText(s.shown, s.total, "sources")} · ${all.filter((x) => x.kind === "REAL").length} REAL` : undefined}
      detail={
        shown
          ? {
              title: `source ${shown.name}`,
              body: (
                <KvGrid
                  label="source"
                  items={[
                    ["name", shown.name],
                    ["delay kind", <DelayBadge key="k" kind={shown.kind === "REAL" ? "REAL" : "ASSUMED"} />, shown.kind === "REAL" ? "vendor receive time (ts_recv)" : "documented publication rule"],
                    ["table(s)", shown.tables?.length ? shown.tables.join(", ") : shown.table],
                    ["rows", fmtInt(shown.rows)],
                    ["delay min", fmtDuration(shown.delay_seconds?.min ?? null)],
                    ["delay p50", fmtDuration(shown.delay_seconds?.p50 ?? null)],
                    ["delay p90", fmtDuration(shown.delay_seconds?.p90 ?? null)],
                    ["delay p99", fmtDuration(shown.delay_seconds?.p99 ?? null)],
                    ["delay max", fmtDuration(shown.delay_seconds?.max ?? null)],
                    ["assumed", fmtDuration(shown.assumed_delay_seconds ?? null)],
                    ["raw files", shown.raw_files ?? "—", shown.raw_files ?? undefined],
                    ["note", shown.note ?? "—", shown.note ?? undefined],
                  ]}
                />
              ),
            }
          : null
      }
      onClose={close}
    >
      <ResultView result={res} onRetry={reload} what="sources" fill>
        {(xs) => <DataTable label="sources" data={xs} columns={cols} {...s.table} getRowId={(x) => x.name} onOpen={(x) => open(x.name)} selected={(x) => x.name === sel} />}
      </ResultView>
    </AppFrame>
  );
}

// ---------------------------------------------------------------- Snapshots

export function DataSnapshots() {
  const [res, reload] = useApi(api.snapshots, []);
  const s = useAppSearch();
  const [sel, open, close] = useSel();
  const byNew = useMemo(() => [...(dataOf(res) ?? [])].sort((x, y) => (y.created_at ?? "").localeCompare(x.created_at ?? "")), [res]);
  const cols: ColumnDef<SnapshotSummary, unknown>[] = [
    { header: "snapshot", accessorKey: "snapshot_id", meta: { mono: true } },
    { header: "created", accessorKey: "created_at", cell: (c) => fmtTs(c.getValue() as string) },
    { header: "code", accessorKey: "code_sha", cell: (c) => <Hash h={c.getValue() as string} n={10} /> },
    { header: "mode", accessorKey: "build_mode" },
    {
      header: "content",
      columns: [
        { header: "rows", id: "rows", accessorFn: (x) => Object.values(x.rows_by_table).reduce((a, b) => a + b, 0), cell: (c) => fmtCompact(c.getValue() as number), meta: right },
        { header: "files", accessorKey: "files", cell: (c) => fmtInt(c.getValue() as number), meta: right },
        { header: "size", accessorKey: "size_bytes", cell: (c) => fmtBytes(c.getValue() as number), meta: right },
      ],
    },
    { header: "cutoff", accessorKey: "cutoff_used", cell: (c) => fmtTs(c.getValue() as string) },
  ];
  const prev = sel ? byNew[byNew.findIndex((x) => x.snapshot_id === sel) + 1]?.snapshot_id ?? null : null;
  return (
    <AppFrame app="snapshots" search={s} placeholder="Search snapshots" detail={sel ? { title: `snapshot ${sel.slice(0, 16)}`, body: <SnapshotDetail key={sel} id={sel} prev={prev} /> } : null} onClose={close}>
      <ResultView result={res} onRetry={reload} what="snapshots" empty="No snapshots." fill>
        {(ss) => <DataTable label="snapshots" data={ss} columns={cols} {...s.table} getRowId={(x) => x.snapshot_id} initialSort={[{ id: "created_at", desc: true }]} onOpen={(x) => open(x.snapshot_id)} selected={(x) => x.snapshot_id === sel} />}
      </ResultView>
    </AppFrame>
  );
}

function SnapshotDetail({ id, prev }: { id: string; prev: string | null }) {
  const [detail] = useApi(() => api.snapshot(id), [id]);
  const [diff, reloadDiff] = useApi(prev ? () => api.snapshotDiff(prev, id) : null, [prev, id]);
  const d = dataOf(detail);
  return (
    <>
      {d && (
        <KvGrid
          label="snapshot"
          items={[
            ["git head", <Hash key="g" h={d.git_head} />],
            ["quarantine rows", fmtInt(d.quarantine.rows)],
            ["quarantine by source", Object.entries(d.quarantine.by_source).map(([k, v]) => `${k} ${fmtInt(Object.values(v).reduce((n, x) => n + x, 0))}`).join(" · "), Object.keys(d.quarantine.by_source).join(", ")],
            ["explained gaps", fmtInt(d.explained_gaps)],
            ["sources", d.sources.length, d.sources.join(", ")],
            ["files / size", `${fmtInt(d.files)} · ${fmtBytes(d.size_bytes)}`],
          ]}
        />
      )}
      <DetailSection title={prev ? `Diff against the previous snapshot ${prev.slice(0, 12)}` : "Diff — no previous snapshot"}>
        {prev && (
          <ResultView result={diff} onRetry={reloadDiff} what="diff">
            {(df) => (
              <DataTable
                label="snapshot diff"
                data={df.tables}
                bare
                height={Math.min(14, df.tables.length) * 28}
                getRowId={(r) => r.name}
                columns={[
                  { header: "table", accessorKey: "name", meta: { mono: true } },
                  { header: "rows a", accessorKey: "rows_a", cell: (c) => fmtInt(c.getValue() as number), meta: right },
                  { header: "rows b", accessorKey: "rows_b", cell: (c) => fmtInt(c.getValue() as number), meta: right },
                  {
                    header: "Δ rows",
                    id: "d",
                    accessorFn: (r) => (r.rows_a == null || r.rows_b == null ? null : r.rows_b - r.rows_a),
                    cell: (c) => {
                      const v = c.getValue() as number | null;
                      return v == null ? "—" : v === 0 ? "0" : `${v > 0 ? "+" : "−"}${fmtInt(Math.abs(v))}`;
                    },
                    meta: { ...right, signed: true },
                  },
                ]}
              />
            )}
          </ResultView>
        )}
      </DetailSection>
    </>
  );
}

// ---------------------------------------------------------------- Raw store

export function DataRaw() {
  const [res, reload] = useApi(api.raw, []);
  const s = useAppSearch();
  const [sel, open, close] = useSel();
  const r = dataOf(res);
  const shown = r?.sources.find((x) => x.path === sel) ?? null;
  return (
    <AppFrame
      app="raw"
      search={s}
      placeholder="Search raw files"
      count={r ? `${countText(s.shown, s.total, "sources")} · cutoff ${fmtTs(r.cutoff_utc)} · ${fmtInt(r.sha256sums_lines)} sums` : undefined}
      detail={
        shown && r
          ? {
              title: shown.path,
              body: (
                <>
                  <KvGrid label="raw source" items={Object.entries(shown).map(([k, v]) => [k, cellText(v), cellText(v)])} />
                  <DetailSection title="CUTOFF.json notes">
                    <ol className="k-notes-list">
                      {r.notes.map((n, i) => (
                        <li key={i}>{n}</li>
                      ))}
                    </ol>
                  </DetailSection>
                </>
              ),
            }
          : null
      }
      onClose={close}
    >
      <ResultView result={res} onRetry={reload} what="raw store" fill>
        {(r) => (
          <DataTable
            label="raw sources"
            data={r.sources}
            {...s.table}
            getRowId={(x) => x.path}
            onOpen={(x) => open(x.path)}
            selected={(x) => x.path === sel}
            columns={[
              { header: "path", accessorKey: "path", meta: { mono: true } },
              { header: "sha256", accessorKey: "sha256_full", cell: (c) => <Hash h={c.getValue() as string} n={16} /> },
              { header: "rows", columns: [{ header: "kept", accessorKey: "rows_kept", cell: (c) => fmtInt(c.getValue() as number), meta: right }, { header: "dropped", accessorKey: "rows_dropped", cell: (c) => fmtInt(c.getValue() as number), meta: right }] },
              { header: "public", accessorKey: "public_file", cell: (c) => (c.getValue() ? "yes" : "no") },
              { header: "added", accessorKey: "added", cell: (c) => (c.getValue() as string) ?? "—" },
            ]}
          />
        )}
      </ResultView>
    </AppFrame>
  );
}
