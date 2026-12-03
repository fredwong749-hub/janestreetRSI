/**
 * Research apps (DASH-UX-004): Hypotheses (pool), Heat map (the one chart app here, with its table view), Ranking,
 * Features, ML candidates, Sweeps, Vol agent. The hypothesis card opens in the detail pane from any of them.
 */
import { useMemo, useState, type ReactNode } from "react";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, dataOf } from "../api/client";
import type { FeatureEntry, Heatmap, HypothesisDetail, HypothesisSummary, KLine, MlCandidate, RankingItem, SweepNote, Verdict, VolAgentBaseline, VolAgentRound } from "../api/types";
import { useApi } from "../api/useApi";
import { HeatMapChart, orderRows, parseThreshold, type HeatScale } from "../charts/HeatMap";
import { AppFrame, DetailSection, useAppSearch, useSel } from "../components/AppFrame";
import { DataTable, type ColumnDef } from "../components/DataTable";
import { ResultView } from "../components/ResultView";
import { FillBox, IntentChip, KvGrid, Markdown, StatusBadge, VerdictBadge } from "../components/ui";
import { DETAIL_TAB_BASE } from "../lib/command";
import { fmtNum, fmtSigned } from "../lib/format";
import { useTheme } from "../theme/theme";

const right = { align: "right" as const };

function HypStatus({ s }: { s: HypothesisSummary["status"] }) {
  const icon = { killed: "✕", closed: "■", alive: "●", held: "◐", blocked: "⊘" }[s];
  const intent = s === "alive" ? "success" : s === "killed" ? "error" : "none";
  return (
    <IntentChip intent={intent} icon={icon}>
      {s}
    </IntentChip>
  );
}

const RESEARCH_FACT = { label: "EVIDENCE", text: "research evidence, not a validated result" };

// ---------------------------------------------------------------- Hypotheses

export function Hypotheses() {
  const { id } = useParams();
  const nav = useNavigate();
  const loc = useLocation();
  const [params, setParams] = useSearchParams();
  const family = params.get("family") ?? "";
  const status = params.get("status") ?? "";
  const s = useAppSearch();
  const [pool, reloadPool] = useApi(() => api.hypotheses({ family, status }), [family, status]);
  const set = (k: string, v: string) =>
    setParams((p) => {
      if (v) p.set(k, v);
      else p.delete(k);
      return p;
    });
  const cols: ColumnDef<HypothesisSummary, unknown>[] = [
    { header: "family", accessorKey: "family", meta: { width: 64 } },
    { header: "id", accessorKey: "id", meta: { mono: true } },
    { header: "status", accessorKey: "status", cell: (c) => <HypStatus s={c.getValue() as HypothesisSummary["status"]} />, meta: { width: 86 } },
    { header: "title", accessorKey: "title" },
    {
      header: "kill record",
      columns: [
        { header: "killed on", accessorKey: "killed_on", cell: (c) => (c.getValue() as string) ?? "—" },
        { header: "by", accessorKey: "killed_by", cell: (c) => (c.getValue() as string) ?? "—" },
        { header: "cause", id: "cause", accessorFn: (h) => (h.cause_class ?? []).join(", ") || "—" },
        { header: "trials", accessorKey: "trials_spent", meta: right },
      ],
    },
    { header: "nearest alive", accessorKey: "nearest_alive", cell: (c) => (c.getValue() as string) ?? "—" },
  ];
  return (
    <AppFrame
      app="hypotheses"
      search={s}
      placeholder="Search hypotheses"
      fact={RESEARCH_FACT}
      tools={
        <>
          <select className="ctl" value={family} onChange={(e) => set("family", e.target.value)} aria-label="family">
            <option value="">all families</option>
            {["F1", "F2", "F3", "F4"].map((f) => (
              <option key={f}>{f}</option>
            ))}
          </select>
          <select className="ctl" value={status} onChange={(e) => set("status", e.target.value)} aria-label="status">
            <option value="">all statuses</option>
            {["killed", "alive", "held", "blocked", "closed"].map((f) => (
              <option key={f}>{f}</option>
            ))}
          </select>
        </>
      }
      detail={id ? { title: <CardTitle id={id} />, body: <HypothesisDetailBody key={id} id={id} /> } : null}
      onClose={() => nav(`/research${loc.search}`)}
    >
      <ResultView result={pool} onRetry={reloadPool} what="hypotheses" empty="No hypotheses match these filters." fill>
        {(hs) => <DataTable label="hypotheses" data={hs} columns={cols} {...s.table} onOpen={(h) => nav(`/research/${h.id}${loc.search}`)} selected={(h) => h.id === id} getRowId={(h) => h.id} />}
      </ResultView>
    </AppFrame>
  );
}

function CardTitle({ id }: { id: string }) {
  const [res] = useApi(() => api.hypothesis(id), [id]);
  const h = dataOf(res);
  return (
    <span title={h?.title}>
      {id} · {h?.title ?? "…"}
    </span>
  );
}

/** The hypothesis card in the detail pane: status + 8 fields + kill record (KV), K-lines, then the documents. */
export function HypothesisDetailBody({ id }: { id: string }) {
  const [res, reload] = useApi(() => api.hypothesis(id), [id]);
  const lineCols: ColumnDef<KLine, unknown>[] = [
    { header: "line", accessorKey: "id", meta: { mono: true } },
    { header: "sample", accessorKey: "sample" },
    { header: "value", accessorKey: "value", cell: (c) => fmtNum(c.getValue() as number | null), meta: right },
    { header: "thr", id: "thr", accessorFn: (l) => (l.threshold == null ? "—" : `${l.direction} ${l.threshold}`), meta: right },
    { header: "verdict", accessorKey: "verdict", cell: (c) => <VerdictBadge verdict={c.getValue() as KLine["verdict"]} />, meta: { width: 80 } },
    { header: "name", accessorKey: "name" },
  ];
  return (
    <ResultView result={res} onRetry={reload} what={`hypothesis ${id}`}>
      {(h) => (
        <>
          <CardKv h={h} />
          <DetailSection title="K-lines (pre-registered rule table)">
            <DataTable label="k-lines" data={h.lines} columns={lineCols} bare height={Math.max(1, Math.min(10, h.lines.length)) * 28} getRowId={(l, i) => `${l.id}|${l.sample}|${i}`} />
          </DetailSection>
          <Docs h={h} />
        </>
      )}
    </ResultView>
  );
}

function CardKv({ h }: { h: HypothesisDetail }) {
  const f = h.fields;
  const kr = h.kill_record;
  const verdict = kr.cause ?? kr.title ?? (h.cause_class ?? []).join(", ");
  const items: [string, ReactNode, string?][] = [
    ["status", <HypStatus key="s" s={h.status} />],
    ["family", h.family],
    ["verdict", verdict || "—", verdict],
    ["killed", `${h.killed_on ?? "—"} · ${h.killed_by ?? ""}`],
    ["trials spent", h.trials_spent],
    ["cause", (h.cause_class ?? []).join(", ") || "—"],
    ["mechanism", f.mechanism ?? "—", f.mechanism ?? undefined],
    ["exact change", f.exact_change ?? "—", f.exact_change ?? undefined],
    ["expected move", f.expected_rubric_move ?? "—", f.expected_rubric_move ?? undefined],
    ["falsification", f.falsification ?? "—", f.falsification ?? undefined],
    ["cost version", f.cost_version ?? "—"],
    ["budget", f.budget ?? "—", f.budget ?? undefined],
    ["prior art", f.prior_art ?? "—", f.prior_art ?? undefined],
    ["nearest alive", h.nearest_alive ?? "—"],
    ["evidence", kr.evidence ?? "—", kr.evidence],
    ["do not retry unless", kr.do_not_retry_unless ?? "—", kr.do_not_retry_unless],
  ];
  return <KvGrid items={items} label="hypothesis card" />;
}

function Docs({ h }: { h: HypothesisDetail }) {
  const [tab, setTab] = useState<"card" | "debate" | "killed" | null>(null);
  const [doc, setDoc] = useState<string | null>(null);
  const [md] = useApi(doc ? () => api.md(doc) : null, [doc]);
  return (
    <DetailSection
      title="Documents"
      right={
        <span className="flex gap-2 items-center">
          {(["card", "debate", "killed"] as const).map((k, i) => (
            <button key={k} className="k-view" aria-selected={tab === k && !doc} onClick={() => (setTab(tab === k ? null : k), setDoc(null))} data-jump={DETAIL_TAB_BASE + i}>
              {DETAIL_TAB_BASE + i}) {k}
            </button>
          ))}
          {h.files.outputs.length > 0 && (
            <select className="ctl font-mono max-w-[160px]" value={doc ?? ""} onChange={(e) => (setDoc(e.target.value || null), setTab(null))} aria-label="script output">
              <option value="">outputs ({h.files.outputs.length})</option>
              {h.files.outputs.map((o) => (
                <option key={o} value={o}>
                  {o.split("/").pop()}
                </option>
              ))}
            </select>
          )}
        </span>
      }
    >
      <div className="px-2">{doc ? <ResultView result={md} what={doc}>{(d) => <Markdown md={d.markdown} />}</ResultView> : tab ? <Markdown md={h.markdown[tab]} /> : null}</div>
    </DetailSection>
  );
}

// ---------------------------------------------------------------- Heat map (chart + its table)

export function HeatMapApp() {
  const { mode } = useTheme();
  const [hm, reload] = useApi(api.heatmap, []);
  const s = useAppSearch();
  const [view, setView] = useState("chart");
  const [sel, open, close] = useSel();
  const h = dataOf(hm);
  return (
    <AppFrame
      app="heatmap"
      search={s}
      placeholder={view === "chart" ? "Search (table view)" : "Search hypotheses"}
      fact={RESEARCH_FACT}
      views={[
        { key: "chart", label: "chart" },
        { key: "table", label: "table" },
      ]}
      view={view}
      onView={setView}
      count={h ? (view === "chart" ? `${h.rows.length} hypotheses × ${h.columns.length} samples · t ≥ ${parseThreshold(h.legend)}` : undefined) : undefined}
      detail={sel ? { title: <CardTitle id={sel} />, body: <HypothesisDetailBody key={sel} id={sel} /> } : null}
      onClose={close}
    >
      <ResultView result={hm} onRetry={reload} what="heat map" fill>
        {(h) => (view === "chart" ? <FillBox className="px-2 pt-1 overflow-auto">{(_w, ht) => <HeatMapChart data={h} mode={mode} onOpenRow={open} selected={sel} rowH={heatRowH(ht, h.rows.length, new Set(h.rows.map((r) => r.family)).size)} />}</FillBox> : <HeatTable h={h} s={s} onOpen={open} sel={sel} />)}
      </ResultView>
    </AppFrame>
  );
}

/** Heat-map row height that fills `h` px (legend 30 + header 18 + family bands). */
function heatRowH(h: number, rows: number, families: number): number {
  return (h - 30 - 18 - 3 * Math.max(0, families - 1) - 8) / Math.max(1, rows);
}

function HeatTable({ h, s, onOpen, sel }: { h: Heatmap; s: ReturnType<typeof useAppSearch>; onOpen: (id: string) => void; sel: string | null }) {
  const rows = useMemo(() => orderRows(h, { by: "id" }).map((r) => ({ id: r.id, family: r.family, title: h.rows.find((x) => x.id === r.id)?.title ?? "", ...Object.fromEntries(h.columns.map((c) => [c.sample, h.cells.find((x) => x.row === r.id && x.col === c.sample) ?? null])) })), [h]);
  type Row = (typeof rows)[number] & Record<string, unknown>;
  const cols: ColumnDef<Row, unknown>[] = [
    { header: "family", accessorKey: "family" },
    { header: "id", accessorKey: "id", meta: { mono: true } },
    { header: "pre-registered K1 t by sample", columns: h.columns.map((c): ColumnDef<Row, unknown> => ({ id: c.sample, header: c.sample, accessorFn: (r) => (r[c.sample] as { value: number | null } | null)?.value ?? null, cell: (x) => { const cell = x.row.original[c.sample] as { value: number | null; verdict: Verdict } | null; return cell ? `${cell.value == null ? "—" : fmtSigned(cell.value)} ${cell.verdict === "PASS" ? "✓" : cell.verdict === "FAIL" ? "✕" : ""}` : ""; }, meta: right })) },
    { header: "title", accessorKey: "title" },
  ];
  return <DataTable label="heat map table" data={rows as Row[]} columns={cols} {...s.table} getRowId={(r) => r.id} onOpen={(r) => onOpen(r.id)} selected={(r) => r.id === sel} />;
}

// ---------------------------------------------------------------- Ranking

export function Ranking() {
  const [rank, reload] = useApi(api.ranking, []);
  const s = useAppSearch();
  const [sel, open, close] = useSel();
  const cols: ColumnDef<RankingItem, unknown>[] = [
    { header: "#", id: "rank", accessorFn: (_r, i) => i + 1, meta: right },
    { header: "id", accessorKey: "id", meta: { mono: true } },
    { header: "family", accessorKey: "family" },
    {
      header: "pre-registered lines",
      columns: [
        { header: "K1 t", accessorKey: "k1_t", cell: (c) => fmtSigned(c.getValue() as number | null), meta: { ...right, signed: true } },
        { header: "K2 m0", accessorKey: "k2_m0", cell: (c) => fmtNum(c.getValue() as number | null), meta: right },
      ],
    },
    { header: "Gate 0", accessorKey: "gate0" },
    { header: "verdict", accessorKey: "verdict", cell: (c) => <RankVerdict text={c.getValue() as RankingItem["verdict"]} /> },
    { header: "title", accessorKey: "title" },
  ];
  const r = dataOf(rank);
  return (
    <AppFrame app="ranking" search={s} placeholder="Search the ranking" fact={{ label: "NOT VALIDATED", text: r?.banner ?? "best by the pre-registered line, not a validated model" }} detail={sel ? { title: <CardTitle id={sel} />, body: <HypothesisDetailBody key={sel} id={sel} /> } : null} onClose={close}>
      <ResultView result={rank} onRetry={reload} what="ranking" fill>
        {(r) => <DataTable label="ranking" data={r.items} columns={cols} {...s.table} onOpen={(x) => open(x.id)} selected={(x) => x.id === sel} getRowId={(x) => x.id} />}
      </ResultView>
    </AppFrame>
  );
}

/** Ranking verdicts are the cards' free text ("KILL (cost-dominated …)"); glyph by the leading word. */
function RankVerdict({ text }: { text: string }) {
  const head = text.split(/[\s(]/, 1)[0].toUpperCase();
  const v: Verdict = head === "PASS" || head === "ALIVE" ? "PASS" : head === "KILL" || head === "FAIL" || head === "KILLED" ? "FAIL" : "NA";
  return (
    <span className="inline-flex items-center gap-1" title={text}>
      <VerdictBadge verdict={v} />
      <span className="text-ink-2 truncate">{text.replace(/^\S+\s*/, "")}</span>
    </span>
  );
}

// ---------------------------------------------------------------- Features

/** features/registry.yaml `inputs`: list of {table, instrument, fields} (or plain strings). */
function featureInputs(inputs: unknown): string {
  if (!Array.isArray(inputs)) return inputs == null ? "—" : String(inputs);
  return inputs
    .map((x) => {
      if (typeof x === "string") return x;
      const o = x as { table?: string; instrument?: string; fields?: string[] };
      return `${o.table ?? "?"}:${o.instrument ?? "*"}${o.fields?.length ? `[${o.fields.join(",")}]` : ""}`;
    })
    .join(", ");
}

export function Features() {
  const [res, reload] = useApi(api.features, []);
  const s = useAppSearch();
  const [sel, open, close] = useSel();
  const shown = dataOf(res)?.find((f) => f.name === sel) ?? null;
  const cols: ColumnDef<FeatureEntry, unknown>[] = [
    { header: "feature", accessorKey: "name", meta: { mono: true } },
    { header: "module", id: "m", accessorFn: (f) => `${f.module}${f.function ? `.${f.function}` : ""}`, meta: { mono: true } },
    { header: "module exists", accessorKey: "module_exists", cell: (c) => <StatusBadge status={c.getValue() ? "PASS" : "FAIL"} />, meta: { width: 110 } },
    { header: "inputs", id: "in", accessorFn: (f) => featureInputs(f.inputs) },
    { header: "version", accessorKey: "version" },
    { header: "description", accessorKey: "description" },
  ];
  return (
    <AppFrame
      app="features"
      search={s}
      placeholder="Search features"
      detail={
        shown
          ? {
              title: `feature ${shown.name}`,
              body: (
                <KvGrid
                  label="feature"
                  items={[
                    ["name", shown.name],
                    ["module", `${shown.module}${shown.function ? `.${shown.function}` : ""}`],
                    ["module exists", <StatusBadge key="m" status={shown.module_exists ? "PASS" : "FAIL"} />],
                    ["version", String(shown.version ?? "—")],
                    ["inputs", featureInputs(shown.inputs), featureInputs(shown.inputs)],
                    ["description", String(shown.description ?? "—"), String(shown.description ?? "")],
                    ...Object.entries(shown)
                      .filter(([k]) => !["name", "module", "function", "module_exists", "version", "inputs", "description"].includes(k))
                      .map(([k, v]): [string, ReactNode, string] => [k, typeof v === "object" ? JSON.stringify(v) : String(v), typeof v === "object" ? JSON.stringify(v) : String(v)]),
                  ]}
                />
              ),
            }
          : null
      }
      onClose={close}
    >
      <ResultView result={res} onRetry={reload} what="features" empty="The feature registry is empty." fill>
        {(fs) => <DataTable label="features" data={fs} columns={cols} {...s.table} onOpen={(f) => open(f.name)} selected={(f) => f.name === sel} getRowId={(f) => f.name} />}
      </ResultView>
    </AppFrame>
  );
}

// ---------------------------------------------------------------- ML candidates

export function MlPage() {
  const [res, reload] = useApi(api.ml, [], { isEmpty: (d) => d.candidates.length === 0 });
  const s = useAppSearch();
  const cols: ColumnDef<MlCandidate, unknown>[] = [
    { header: "id", accessorKey: "id", meta: { mono: true } },
    { header: "model", accessorKey: "model" },
    { header: "target", accessorKey: "target" },
    { header: "features", id: "f", accessorFn: (m) => (Array.isArray(m.features) ? m.features.join(", ") : (m.features ?? "—")) },
    {
      header: "MinBTL (years needed before a Sharpe claim)",
      columns: [
        { header: "sample yrs", id: "y", accessorFn: (m) => m.minbtl.sample_years, meta: right },
        { header: "@SR .5", id: "s5", accessorFn: (m) => m.minbtl.sr05, cell: (c) => `${fmtNum(c.getValue() as number, 1)} y`, meta: right },
        { header: "@SR .8", id: "s8", accessorFn: (m) => m.minbtl.sr08, cell: (c) => `${fmtNum(c.getValue() as number, 1)} y`, meta: right },
      ],
    },
    { header: "status", accessorKey: "status" },
    { header: "base card", accessorKey: "base_card", meta: { mono: true } },
  ];
  return (
    <AppFrame app="ml" search={s} placeholder="Search ML candidates" fact={{ label: "GATE 0", text: "no model has passed Gate 0" }}>
      <ResultView result={res} onRetry={reload} what="ML candidates" empty={(d) => `No ML candidates. ${d.note ?? ""}`} fill>
        {(d) => <DataTable label="ml candidates" data={d.candidates} columns={cols} {...s.table} getRowId={(m) => m.id} />}
      </ResultView>
    </AppFrame>
  );
}

// ---------------------------------------------------------------- Sweeps

export function Sweeps() {
  const [res, reload] = useApi(api.sweeps, []);
  const s = useAppSearch();
  const [sel, open, close] = useSel();
  const [md, reloadMd] = useApi(sel ? () => api.md(sel) : null, [sel]);
  const cols: ColumnDef<SweepNote & { sweep: string }, unknown>[] = [
    { header: "sweep", accessorKey: "sweep", meta: { mono: true } },
    { header: "note", accessorKey: "note_id", meta: { mono: true } },
    { header: "grade", accessorKey: "grade" },
    { header: "claim", accessorKey: "claim" },
    { header: "relevance", accessorKey: "relevance" },
    { header: "file", accessorKey: "file", meta: { mono: true } },
  ];
  return (
    <AppFrame
      app="sweeps"
      search={s}
      placeholder="Search sweep notes"
      detail={sel ? { title: sel, body: <div className="px-2"><ResultView result={md} onRetry={reloadMd} what={sel}>{(d) => <Markdown md={d.markdown} />}</ResultView></div> } : null}
      onClose={close}
    >
      <ResultView result={res} onRetry={reload} what="sweeps" empty="No sweeps." fill>
        {(sw) => <DataTable label="sweep notes" data={sw.flatMap((x) => x.notes.map((n) => ({ ...n, sweep: x.dir.split("/").pop() ?? x.dir })))} columns={cols} {...s.table} onOpen={(n) => open(n.file)} selected={(n) => n.file === sel} getRowId={(n) => n.file} />}
      </ResultView>
    </AppFrame>
  );
}

// ---------------------------------------------------------------- Vol agent

/** Sharpe scale of the vol-agent grid: neutral |SR| < 0.25, threshold 0.5 at 1x (the verdict glyph rule). */
export const SR_SCALE: HeatScale = { breaks: [0.25, 0.5, 1.0], unit: "SR", digits: 2, threshold: 0.5, rowLabel: "config" };

function num(x: unknown, d = 2): string {
  return typeof x === "number" && Number.isFinite(x) ? fmtNum(x, d) : "—";
}

/** A heat map's samples as a table: rows = configs, column groups = the sample prefix (`P1@1x` → P1 / 1x). */
function gridColumns(hm: Heatmap): ColumnDef<Record<string, unknown>, unknown>[] {
  const split = (s: string) => {
    const i = Math.max(s.lastIndexOf("#"), s.indexOf("@"));
    return i > 0 ? [s.slice(0, i), s.slice(i + 1)] : [s, s];
  };
  const groups: string[] = [];
  for (const c of hm.columns) {
    const g = split(c.sample)[0];
    if (!groups.includes(g)) groups.push(g);
  }
  return groups.map((g) => ({
    header: g,
    columns: hm.columns
      .filter((c) => split(c.sample)[0] === g)
      .map((c): ColumnDef<Record<string, unknown>, unknown> => ({
        id: c.sample,
        header: split(c.sample)[1],
        accessorFn: (r) => (r[c.sample] as number | null | undefined) ?? null,
        cell: (x) => {
          const v = x.getValue() as number | null;
          return v == null ? "—" : `${fmtSigned(v)}${Math.abs(v) >= (SR_SCALE.threshold ?? 0.5) ? (v > 0 ? " ▲" : " ▼") : ""}`;
        },
        meta: { ...right, signed: true },
      })),
  }));
}

type R2Row = Record<string, unknown>;
const r2num = (k: string, d = 1): ColumnDef<R2Row, unknown> => ({ header: k, id: k, accessorFn: (r) => r[k] as number | null, cell: (c) => num(c.getValue(), d), meta: right });
const round2DecompCols: ColumnDef<R2Row, unknown>[] = [
  { header: "config", accessorKey: "config", meta: { mono: true } },
  { header: "H", accessorKey: "H" },
  { header: "R", accessorKey: "R" },
  { header: "trades", accessorKey: "n_trades", meta: right },
  { header: "USD / trade (whole window)", columns: ["gross", "pnl_option_leg", "pnl_hedge_leg", "cost", "cost_opt_entry", "cost_opt_exit", "cost_fees", "cost_es"].map((k) => r2num(k)) },
  r2num("es_contracts", 2),
  r2num("m0", 2),
  r2num("dd10_1x", 3),
  r2num("dsr_n6_1x", 3),
  r2num("dsr_n70_1x", 3),
  { header: "qualifies", id: "passes", accessorFn: (r) => (r.passes ? "YES" : "no") },
  { header: "fails", id: "fails", accessorFn: (r) => ((r.fails as string[] | undefined) ?? []).join(", ") },
];

function round2Items(r: VolAgentRound): [string, ReactNode, string?][] {
  const g = (r.g1_reproduction ?? {}) as { reproduced?: boolean; got?: Record<string, number> };
  const pbo = (r.pbo ?? {}) as Record<string, { pbo?: number }>;
  const mb = (r.minbtl ?? {}) as Record<string, number | string | null>;
  return [
    ["N this round", r.n_configs ?? "—", `cumulative family N = ${r.n_cumulative ?? "—"}`],
    ["G1 reproduces P1", g.reproduced ? "yes" : "NO", g.got ? `gross ${num(g.got.gross_mean_usd, 2)} · cost ${num(g.got.cost_mean_usd, 2)} · SR ${num(g.got.sr_0x)} / ${num(g.got.sr_1x)}` : undefined],
    ["blocks", Object.entries(r.blocks ?? {}).map(([k, v]) => `${k} ${v}`).join(" · ")],
    ["PBO over the 6", num(pbo["1x"]?.pbo, 3), Object.entries(pbo).map(([k, v]) => `${k} ${num(v.pbo, 2)}`).join(" · ")],
    ["MinBTL best 1x", `${num(mb.minbtl_years_best_n70 as number, 1)} y`, `${mb.best_1x ?? ""} SR ${num(mb.best_1x_sr as number)} at N=70 · ${num(mb.years_available as number, 1)} y available`],
    ["Verdict", ((r.qualify as { passing?: string[] }).passing ?? []).length ? "candidate" : "none", r.verdict ?? undefined],
    ["costs", r.cost_version ?? "—", r.impact_note ?? undefined],
    ...(r.rules ?? []).map((x, i): [string, ReactNode, string?] => [`rule ${i + 1}`, x.slice(0, 48), x]),
    ["window", (r.window ?? []).join(" .. ")],
  ];
}

export function VolAgentPage() {
  const [res, reload] = useApi(api.volagent, [], { isEmpty: (d) => !d.available });
  const s = useAppSearch();
  const [view, setView] = useState("main");
  const [info, setInfo] = useState(false);
  const raw = dataOf(res);
  const baseCols: ColumnDef<VolAgentBaseline, unknown>[] = [
    { header: "payoff", accessorKey: "payoff", meta: { mono: true } },
    { header: "description", accessorKey: "descr" },
    { header: "trades", accessorKey: "n_trades", meta: right },
    {
      header: "short",
      columns: [
        { header: "SR 0x", id: "s0", accessorFn: (b) => b.lines.short_0x?.sr, cell: (c) => num(c.getValue()), meta: right },
        { header: "t 0x", id: "t0", accessorFn: (b) => b.lines.short_0x?.nw_t, cell: (c) => num(c.getValue()), meta: right },
        { header: "SR 1x", id: "s1", accessorFn: (b) => b.lines.short_1x?.sr, cell: (c) => num(c.getValue()), meta: right },
      ],
    },
    {
      header: "long",
      columns: [
        { header: "SR 0x", id: "l0", accessorFn: (b) => b.lines.long_0x?.sr, cell: (c) => num(c.getValue()), meta: right },
        { header: "SR 1x", id: "l1", accessorFn: (b) => b.lines.long_1x?.sr, cell: (c) => num(c.getValue()), meta: right },
      ],
    },
    {
      header: "eras",
      columns: [
        { header: "post-2016 t 0x", id: "p16", accessorFn: (b) => (b.eras ?? {})["post-2016"]?.short_0x_nw_t, cell: (c) => num(c.getValue()), meta: right },
        { header: "2022 SR 1x", id: "e22", accessorFn: (b) => (b.eras ?? {})["2022"]?.short_1x_sr, cell: (c) => num(c.getValue()), meta: right },
      ],
    },
    { header: "base edge", accessorKey: "base_edge", cell: (c) => ((c.getValue() as boolean) ? "YES" : "no base edge") },
  ];
  const r2 = raw?.rounds?.find((r) => r.id === "round2");
  const hm = raw ? (view === "main" ? raw.heatmap : view === "paths" ? raw.path_heatmap : view === "round2" ? (r2?.heatmap ?? null) : null) : null;
  const gridRows = useMemo(() => (hm ? hm.rows.map((r) => ({ config: r.id, group: r.family, title: r.title, ...Object.fromEntries(hm.cells.filter((c) => c.row === r.id).map((c) => [c.col, c.value])) })) : []), [hm]);
  const d = raw ? { ...raw, pbo: raw.pbo ?? {}, dsr: raw.dsr ?? {}, minbtl: raw.minbtl ?? {}, qualify: raw.qualify ?? {}, rules: raw.rules ?? {}, window: raw.window ?? [] } : null;
  return (
    <AppFrame
      app="volagent"
      search={s}
      placeholder="Search configs"
      fact={{ label: "EXPLORATION", text: raw ? `${raw.label} N = ${raw.n_configs_fitted} fitted configs (${raw.n_strategy_variants} variants)` : "VOL-ML-001 grid: exploration, not a scored trial" }}
      views={[
        { key: "main", label: "OOS net SR: payoff × cost" },
        { key: "paths", label: "per CPCV path (1x)" },
        { key: "baselines", label: "baselines" },
        { key: "round2", label: r2?.title ?? "Round 2 — exit/rehedge rule" },
      ]}
      view={view}
      onView={setView}
      actions={[{ label: "Stats", run: () => setInfo((x) => !x) }]}
      keys={{ i: () => setInfo((x) => !x) }}
      detail={
        info && view === "round2" && r2?.available
          ? {
              title: "round 2 · pre-committed rule",
              body: (
                <div data-volagent-tiles>
                  <KvGrid label="round 2 statistics" items={round2Items(r2)} />
                </div>
              ),
            }
          : info && d
          ? {
              title: "selection statistics · pre-committed rules",
              body: (
                <div data-volagent-tiles>
                  <KvGrid
                    label="selection statistics"
                    items={[
                      ["N fitted configs", d.n_configs_fitted ?? "—", `${d.n_strategy_variants} variants`],
                      ["PBO (all variants)", num(d.pbo.all?.pbo, 3), Object.entries(d.pbo).filter(([k]) => k !== "all").map(([k, v]) => `${k} ${num(v.pbo, 2)}`).join(" · ")],
                      ["DSR best cell (N=16)", num((d.dsr.n16 as { dsr?: number } | undefined)?.dsr, 3), `${d.dsr.cell ?? ""} · N=all ${num((d.dsr.n_all as { dsr?: number } | undefined)?.dsr, 3)}`],
                      ["MinBTL", `${num(d.minbtl.minbtl_years_best_n16, 0)} y`, `needed at best SR, N=16 · ${num(d.minbtl.years_available, 1)} y available`],
                      ["Best cell at 1x", num(d.best_1x?.sr_mean), `${d.best_1x?.row ?? ""} ${d.best_1x?.col ?? ""} · hit ${num(d.best_1x?.hit)}`],
                      ["Verdict", (d.qualify.passing as string[] | undefined)?.length ? "candidate" : "none", String(d.qualify.verdict ?? "")],
                      ["costs", d.cost_version ?? "—", d.impact_note ?? undefined],
                      ["mapping", d.rules.mapping ?? "—", d.rules.mapping ?? undefined],
                      ["base edge rule", d.rules.base_edge_rule ?? "—", d.rules.base_edge_rule ?? undefined],
                      ["qualify rule", d.rules.qualify_rule ?? "—", d.rules.qualify_rule ?? undefined],
                      ["window", d.window.join(" .. ")],
                    ]}
                  />
                </div>
              ),
            }
          : null
      }
      onClose={() => setInfo(false)}
    >
      <ResultView result={res} onRetry={reload} what="vol-agent grid" empty={(x) => `No vol-agent run yet (${x.source}).`} fill>
        {(raw) =>
          view === "baselines" ? (
            <DataTable label="vol-agent baselines" data={raw.baselines ?? []} columns={baseCols} {...s.table} getRowId={(b) => b.payoff} />
          ) : view === "round2" ? (
            r2?.available && hm ? (
              <div className="flex h-full min-h-0 flex-col gap-2" data-volagent-round="round2">
                <div className="text-muted px-2 text-xs">
                  {r2.label} Verdict: <strong>{r2.verdict ?? "—"}</strong>
                </div>
                <DataTable
                  label="vol-agent round 2"
                  data={gridRows}
                  columns={[{ header: "config", accessorKey: "config", meta: { mono: true } }, { header: "rule", accessorKey: "title" }, ...gridColumns(hm)]}
                  {...s.table}
                  height={260}
                  getRowId={(r) => String(r.config)}
                />
                <DataTable label="round 2 cost decomposition" data={r2.decomposition ?? []} columns={round2DecompCols} height={260} getRowId={(r) => String(r.config)} />
              </div>
            ) : (
              <div className="text-muted p-2">No round-2 run yet ({r2?.source ?? "research/2026-11-16-vol-round2/run"}).</div>
            )
          ) : hm ? (
            <DataTable
              label={view === "main" ? "vol-agent grid" : "vol-agent paths"}
              data={gridRows}
              columns={[{ header: "config", accessorKey: "config", meta: { mono: true } }, { header: "group", accessorKey: "group" }, ...gridColumns(hm)]}
              {...s.table}
              getRowId={(r) => String(r.config)}
            />
          ) : (
            <div className="text-muted p-2">No grid in this run.</div>
          )
        }
      </ResultView>
    </AppFrame>
  );
}
