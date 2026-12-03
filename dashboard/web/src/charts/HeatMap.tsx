/**
 * Hypotheses × samples heat map. Cell = the pre-registered K1 statistic (t). Polarity is the job →
 * diverging blue ↔ red with a neutral gray midpoint at 0 (|t| < 1 is "nothing"), equal steps per arm.
 * The verdict glyph (✓ / ✕ / ·) sits in each cell in white or near-black by the fill's luminance; the
 * pre-registered threshold is a marked line on the scale legend. Rows grouped by family; sortable by id or
 * by any column. Tooltip on hover and keyboard focus; the table view is the accessible twin.
 */
import { useMemo, useState } from "react";
import type { Heatmap, HeatmapCell } from "../api/types";
import { fmtSigned } from "../lib/format";
import { DIVERGING, T_BREAKS, divergingFill, inkOn, type Mode } from "../theme/palette";
import { VERDICT_GLYPH } from "../components/ui";
import { Tooltip, useSize } from "./common";

export function parseThreshold(legend: string, fallback = 2): number {
  const m = legend.match(/(?:t|threshold)\s*(?:≥|>=|>)\s*([0-9]+(?:\.[0-9]+)?)/i);
  return m ? parseFloat(m[1]) : fallback;
}

export type HeatSort = { by: "id" } | { by: "col"; col: string; dir: "desc" | "asc" };

export function orderRows(hm: Heatmap, sort: HeatSort): Heatmap["rows"] {
  const val = new Map(hm.cells.map((c) => [`${c.row}|${c.col}`, c.value]));
  const fams = [...new Set(hm.rows.map((r) => r.family))].sort();
  return fams.flatMap((f) => {
    const rows = hm.rows.filter((r) => r.family === f);
    if (sort.by === "id") return [...rows].sort((a, b) => a.id.localeCompare(b.id));
    return [...rows].sort((a, b) => {
      const va = val.get(`${a.id}|${sort.col}`);
      const vb = val.get(`${b.id}|${sort.col}`);
      if (va == null && vb == null) return a.id.localeCompare(b.id);
      if (va == null) return 1; // nulls last in either direction
      if (vb == null) return -1;
      return sort.dir === "desc" ? vb - va : va - vb;
    });
  });
}

/** Optional value scale for non-t statistics (e.g. Sharpe ratios): class breaks, unit label, digits, threshold. */
export type HeatScale = { breaks: readonly [number, number, number]; unit: string; digits: number; threshold?: number; rowLabel?: string };

export function HeatMapChart({ data, mode, onOpenRow, scale, rowH, selected }: { data: Heatmap; mode: Mode; onOpenRow?: (id: string) => void; scale?: HeatScale; rowH?: number; selected?: string | null }) {
  const [ref, width] = useSize<HTMLDivElement>(900);
  const [sort, setSort] = useState<HeatSort>({ by: "id" });
  const [hover, setHover] = useState<{ cell: HeatmapCell | null; row: string; col: string; x: number; y: number } | null>(null);
  const threshold = scale?.threshold ?? parseThreshold(data.legend);
  const breaks = scale?.breaks ?? T_BREAKS;
  const unit = scale?.unit ?? "t";
  const digits = scale?.digits ?? 1;

  const rows = useMemo(() => orderRows(data, sort), [data, sort]);
  const cellMap = useMemo(() => new Map(data.cells.map((c) => [`${c.row}|${c.col}`, c])), [data]);
  const cols = data.columns.map((c) => c.sample);

  // Kado density: 15-px rows, 1-px gaps, one-line column header, 3-px family bands
  const labelW = 248;
  const famW = 22;
  const cellH = Math.max(13, Math.min(22, Math.floor(rowH ?? 15)));
  const headH = 18;
  const gap = 1;
  const cellW = Math.max(40, Math.min(72, Math.floor((width - labelW - famW) / Math.max(1, cols.length))));
  // family separators: a 3 px band between groups
  const famBreak = new Set(rows.map((r, i) => (i > 0 && rows[i - 1].family !== r.family ? i : -1)).filter((i) => i > 0));
  const yOf = (i: number) => headH + i * cellH + [...famBreak].filter((b) => b <= i).length * 3;
  const height = yOf(rows.length) + 4;
  const titleById = new Map(data.rows.map((r) => [r.id, r.title]));

  const sortBy = (col: string) =>
    setSort((s) => (s.by === "col" && s.col === col ? (s.dir === "desc" ? { by: "col", col, dir: "asc" } : { by: "id" }) : { by: "col", col, dir: "desc" }));

  return (
    <div ref={ref} className="relative">
      <HeatLegend mode={mode} threshold={threshold} legend={data.legend} scale={scale} />
      <div className="overflow-x-auto">
        <svg className="block" width={Math.max(width, labelW + famW + cols.length * cellW)} height={height} role="img" aria-label="hypotheses by sample heat map of the K1 t-statistic">
          {cols.map((c, j) => {
            const x = labelW + famW + j * cellW;
            const active = sort.by === "col" && sort.col === c;
            return (
              <g key={c} className="cursor-pointer" onClick={() => sortBy(c)}>
                <title>{`sort by ${c}`}</title>
                <rect x={x} y={0} width={cellW - gap} height={headH - 3} fill="var(--kado-header-bg)" />
                <text x={x + cellW / 2} y={headH - 7} textAnchor="middle" fontSize={10} fill="var(--kado-header-fg)" fontWeight={700}>
                  {c.length > 11 ? c.slice(0, 10) + "…" : c}
                  {active ? (sort.dir === "desc" ? " ▼" : " ▲") : ""}
                </text>
              </g>
            );
          })}
          <rect x={0} y={0} width={labelW + famW - 2} height={headH - 3} fill="var(--kado-header-bg)" />
          <text
            x={6}
            y={headH - 7}
            fontSize={10}
            fill="var(--kado-header-fg)"
            className="cursor-pointer"
            fontWeight={700}
            onClick={() => setSort({ by: "id" })}
          >
            {scale?.rowLabel ?? "hypothesis"} {sort.by === "id" ? "▲ id" : "(click: sort by id)"} · column header: sort by sample
          </text>
          {rows.map((r, i) => {
            const y = yOf(i);
            const firstOfFam = i === 0 || rows[i - 1].family !== r.family;
            return (
              <g key={r.id}>
                {selected === r.id && <rect x={0} y={y} width={labelW + famW - 2} height={cellH} fill="var(--focus-row)" />}
                {firstOfFam && (
                  <text x={labelW + 3} y={y + cellH / 2} dy="0.32em" fontSize={10} fontWeight={700} fill="var(--ink-2)">
                    {r.family}
                  </text>
                )}
                <g className={onOpenRow ? "cursor-pointer" : ""} onClick={() => onOpenRow?.(r.id)}>
                  <text x={6} y={y + cellH / 2} dy="0.32em" fontSize={10.5} fill="var(--ink)" className="tnum">
                    <tspan fontFamily="ui-monospace, Menlo, Consolas, monospace" fontSize={10}>
                      {r.id}
                    </tspan>
                    <tspan fill="var(--ink-2)" dx={6}>
                      {r.title.length > 30 ? r.title.slice(0, 29) + "…" : r.title}
                    </tspan>
                  </text>
                </g>
                {cols.map((c, j) => {
                  const cell = cellMap.get(`${r.id}|${c}`) ?? null;
                  const x = labelW + famW + j * cellW;
                  const fill = divergingFill(cell?.value ?? null, mode, breaks);
                  const glyph = cell ? VERDICT_GLYPH[cell.verdict] : "";
                  const show = (e: { clientX: number; clientY: number } | null) => {
                    const b = ref.current?.getBoundingClientRect();
                    setHover({ cell, row: r.id, col: c, x: e && b ? e.clientX - b.left : x + cellW, y: e && b ? e.clientY - b.top : y + 40 });
                  };
                  return (
                    <g
                      key={c}
                      tabIndex={0}
                      role="gridcell"
                      aria-label={`${r.id} ${c}: ${cell?.value == null ? "no value" : `${unit} ${cell.value.toFixed(2)}`}, ${cell?.verdict ?? "NA"}`}
                      onPointerMove={(e) => show(e)}
                      onPointerLeave={() => setHover(null)}
                      onFocus={() => show(null)}
                      onBlur={() => setHover(null)}
                      data-cell={`${r.id}|${c}`}
                    >
                      {fill ? (
                        <rect x={x + gap / 2} y={y + gap / 2} width={cellW - gap} height={cellH - gap} rx={1} fill={fill} data-fill={fill} />
                      ) : (
                        <rect
                          x={x + gap / 2 + 0.5}
                          y={y + gap / 2 + 0.5}
                          width={cellW - gap - 1}
                          height={cellH - gap - 1}
                          rx={2}
                          fill="none"
                          stroke="var(--grid)"
                        />
                      )}
                      {hover?.row === r.id && hover.col === c && (
                        <rect x={x + gap / 2} y={y + gap / 2} width={cellW - gap} height={cellH - gap} rx={2} fill="none" stroke="var(--ink)" strokeWidth={1.5} />
                      )}
                      {cell && (
                        <text
                          x={x + cellW / 2}
                          y={y + cellH / 2}
                          dy="0.32em"
                          textAnchor="middle"
                          fontSize={9.5}
                          fill={fill ? inkOn(fill) : "var(--muted)"}
                          className="tnum"
                          pointerEvents="none"
                        >
                          {cell.value == null ? glyph : `${glyph} ${cell.value.toFixed(digits)}`}
                        </text>
                      )}
                    </g>
                  );
                })}
              </g>
            );
          })}
        </svg>
      </div>
      {hover && (
        <Tooltip x={hover.x} y={hover.y} width={width}>
          <div className="font-semibold tnum">{hover.cell?.value == null ? "no value" : `${unit} = ${fmtSigned(hover.cell.value)}`}</div>
          <div className="text-ink-2">
            <span className="font-mono">{hover.row}</span> · {hover.col}
          </div>
          <div className="text-ink-2">{titleById.get(hover.row)}</div>
          {hover.cell && (
            <>
              <div>
                verdict <b>{hover.cell.verdict}</b> · line <span className="font-mono">{hover.cell.line_id}</span>
              </div>
              <div className="text-ink-2 whitespace-normal">{hover.cell.text}</div>
            </>
          )}
        </Tooltip>
      )}
    </div>
  );
}

/** Scale legend: the seven diverging classes with the pre-registered threshold marked as a line. */
export function HeatLegend({ mode, threshold, legend, scale }: { mode: Mode; threshold: number; legend: string; scale?: HeatScale }) {
  const [b1, b2, b3] = scale?.breaks ?? T_BREAKS;
  const unit = scale?.unit ?? "t";
  const f = (x: number) => String(x);
  const classes = [-(b3 + b2) / 2 - (b3 - b2), -(b3 + b2) / 2, -(b2 + b1) / 2, 0, (b2 + b1) / 2, (b3 + b2) / 2, (b3 + b2) / 2 + (b3 - b2)];
  const labels = scale
    ? [`≤ −${f(b3)}`, `−${f(b3)}…−${f(b2)}`, `−${f(b2)}…−${f(b1)}`, `|${unit}| < ${f(b1)}`, `${f(b1)}…${f(b2)}`, `${f(b2)}…${f(b3)}`, `≥ ${f(b3)}`]
    : ["≤ −3", "−3…−2", "−2…−1", "|t| < 1", "1…2", "2…3", "≥ 3"];
  const w = 40;
  const x0 = 4;
  // position of a value on the legend strip (piecewise linear over class edges -∞,-b3,-b2,-b1,b1,b2,b3,∞)
  const edges = [-(b3 + (b3 - b2)), -b3, -b2, -b1, b1, b2, b3, b3 + (b3 - b2)];
  const pos = (t: number) => {
    const c = Math.max(edges[0], Math.min(edges[7], t));
    for (let i = 0; i < edges.length - 1; i++) if (c <= edges[i + 1]) return x0 + i * w + ((c - edges[i]) / (edges[i + 1] - edges[i])) * w;
    return x0 + 7 * w;
  };
  const brk = scale?.breaks ?? T_BREAKS;
  return (
    <div className="mb-0.5 text-[10.5px] text-ink-2" aria-label="heat map scale" title={legend}>
      <div className="flex items-center gap-2">
      <svg width={x0 * 2 + 7 * w} height={28} aria-hidden className="flex-none">
        {classes.map((t, i) => (
          <rect key={i} x={x0 + i * w + 1} y={4} width={w - 2} height={10} rx={2} fill={divergingFill(t, mode, brk) ?? DIVERGING[mode].neutral} />
        ))}
        {classes.map((_, i) => (
          <text key={i} x={x0 + i * w + w / 2} y={26} textAnchor="middle" fontSize={9} fill="var(--muted)">
            {labels[i]}
          </text>
        ))}
        <line x1={pos(threshold)} x2={pos(threshold)} y1={0} y2={18} stroke="var(--ink)" strokeWidth={2} />
      </svg>
      <span className="whitespace-nowrap">
        {scale ? scale.unit : "t-stat"} · neutral |{unit}| &lt; {b1} · <b className="text-ink">│ threshold {unit} ≥ {threshold}</b> · ✓ PASS ✕ FAIL · NA · outline = no value
      </span>
      </div>
    </div>
  );
}
