/**
 * Node-link diagrams drawn as SVG: a layered DAG (ETL stages, system map) and the OMS state graph.
 * Nodes are neutral (surface + hairline ring); colour is not used for identity here — labels carry it.
 */
import { useMemo, useState, type ReactNode } from "react";
import { fmtCompact } from "../lib/format";
import { Tooltip, useSize } from "./common";

export interface GNode {
  id: string;
  label: string;
  sub?: string;
  kind?: "source" | "stage" | "table" | "state" | "terminal" | "system";
  /** Optional fixed layer (column). */
  layer?: number;
}
export interface GEdge {
  from: string;
  to: string;
  label?: string;
  detail?: string;
}

const clip = (s: string, n: number) => (s.length > n ? s.slice(0, Math.max(1, n - 1)) + "…" : s);

/** Longest-path layering from roots; cycles are broken by ignoring back edges found in DFS. */
export function layerNodes(nodes: GNode[], edges: GEdge[]): Map<string, number> {
  const out = new Map<string, string[]>();
  nodes.forEach((n) => out.set(n.id, []));
  edges.forEach((e) => e.from !== e.to && out.get(e.from)?.push(e.to));
  // DFS to drop back edges
  const state = new Map<string, 0 | 1 | 2>();
  const fwd: [string, string][] = [];
  const visit = (u: string) => {
    state.set(u, 1);
    for (const v of out.get(u) ?? []) {
      if (state.get(v) === 1) continue; // back edge
      fwd.push([u, v]);
      if (!state.get(v)) visit(v);
    }
    state.set(u, 2);
  };
  nodes.forEach((n) => !state.get(n.id) && visit(n.id));
  const layer = new Map<string, number>(nodes.map((n) => [n.id, n.layer ?? 0]));
  for (let it = 0; it < nodes.length; it++) {
    let changed = false;
    for (const [u, v] of fwd) {
      const lu = layer.get(u) ?? 0;
      const fixed = nodes.find((n) => n.id === v)?.layer;
      if (fixed === undefined && (layer.get(v) ?? 0) < lu + 1) {
        layer.set(v, lu + 1);
        changed = true;
      }
    }
    if (!changed) break;
  }
  return layer;
}

export function LayeredGraph({
  nodes,
  edges,
  ariaLabel,
  nodeW = 128,
  nodeH = 34,
  rowGap = 12,
  renderTip,
  onNode,
  selected,
  edgeLabels = true,
}: {
  nodes: GNode[];
  edges: GEdge[];
  ariaLabel: string;
  nodeW?: number;
  nodeH?: number;
  rowGap?: number;
  renderTip?: (n: GNode) => ReactNode;
  onNode?: (n: GNode) => void;
  selected?: string | null;
  edgeLabels?: boolean;
}) {
  const [ref, width] = useSize<HTMLDivElement>(900);
  const [hover, setHover] = useState<{ node?: GNode; edge?: GEdge; x: number; y: number } | null>(null);
  const layers = useMemo(() => layerNodes(nodes, edges), [nodes, edges]);
  const nLayers = Math.max(1, ...[...layers.values()].map((l) => l + 1));
  const byLayer: GNode[][] = Array.from({ length: nLayers }, () => []);
  nodes.forEach((n) => byLayer[layers.get(n.id) ?? 0].push(n));
  const maxRows = Math.max(1, ...byLayer.map((l) => l.length));
  const colW = Math.max(nodeW + 22, Math.floor((width - 16) / nLayers));
  const svgW = Math.max(width, colW * nLayers);
  const height = maxRows * (nodeH + rowGap) + 16;
  const pos = new Map<string, { x: number; y: number }>();
  byLayer.forEach((col, li) => {
    const offset = (height - col.length * (nodeH + rowGap)) / 2;
    col.forEach((n, i) => pos.set(n.id, { x: 8 + li * colW + (colW - nodeW) / 2, y: offset + i * (nodeH + rowGap) + rowGap / 2 }));
  });
  const showSub = nodeH >= 30; // a subtitle needs two text lines; otherwise it lives in the tooltip
  const selfLoops = new Map<string, GEdge[]>();
  edges.filter((e) => e.from === e.to).forEach((e) => selfLoops.set(e.from, [...(selfLoops.get(e.from) ?? []), e]));

  const local = (e: React.PointerEvent) => {
    const b = ref.current!.getBoundingClientRect();
    return { x: e.clientX - b.left, y: e.clientY - b.top };
  };

  return (
    <div ref={ref} className="relative overflow-x-auto">
      <svg width={svgW} height={height} role="img" aria-label={ariaLabel}>
        <defs>
          <marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0L8,4L0,8Z" fill="var(--axis)" />
          </marker>
          <marker id="arrow-hi" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0L8,4L0,8Z" fill="var(--ink)" />
          </marker>
        </defs>
        {edges
          .filter((e) => e.from !== e.to)
          .map((e, i) => {
            const a = pos.get(e.from);
            const b = pos.get(e.to);
            if (!a || !b) return null;
            const back = (layers.get(e.to) ?? 0) <= (layers.get(e.from) ?? 0);
            const x1 = a.x + nodeW;
            const y1 = a.y + nodeH / 2;
            const x2 = b.x;
            const y2 = b.y + nodeH / 2;
            const hi = hover?.edge === e || (hover?.node && (hover.node.id === e.from || hover.node.id === e.to));
            const d = back
              ? `M${a.x + nodeW / 2},${a.y + nodeH}C${a.x + nodeW / 2},${a.y + nodeH + 40} ${b.x + nodeW / 2},${b.y + nodeH + 40} ${b.x + nodeW / 2},${b.y + nodeH}`
              : `M${x1},${y1}C${(x1 + x2) / 2},${y1} ${(x1 + x2) / 2},${y2} ${x2 - 2},${y2}`;
            return (
              <g key={i} onPointerMove={(ev) => setHover({ edge: e, ...local(ev) })} onPointerLeave={() => setHover(null)}>
                <path d={d} fill="none" stroke="transparent" strokeWidth={10} />
                <path
                  d={d}
                  fill="none"
                  stroke={hi ? "var(--ink)" : "var(--axis)"}
                  strokeWidth={hi ? 2 : 1.25}
                  markerEnd={hi ? "url(#arrow-hi)" : "url(#arrow)"}
                  strokeDasharray={back ? "0" : undefined}
                />
                {edgeLabels && e.label && !back && (
                  <text x={(x1 + x2) / 2} y={(y1 + y2) / 2 - 4} textAnchor="middle" fontSize={9} fill="var(--ink-2)" className="tnum" paintOrder="stroke" stroke="var(--surface)" strokeWidth={3}>
                    {e.label}
                  </text>
                )}
              </g>
            );
          })}
        {nodes.map((n) => {
          const p = pos.get(n.id)!;
          const loops = selfLoops.get(n.id);
          const isSel = selected === n.id;
          return (
            <g
              key={n.id}
              transform={`translate(${p.x},${p.y})`}
              tabIndex={0}
              role="button"
              aria-label={`${n.label}${n.sub ? `, ${n.sub}` : ""}`}
              className={onNode ? "cursor-pointer" : ""}
              onClick={() => onNode?.(n)}
              onKeyDown={(e) => e.key === "Enter" && onNode?.(n)}
              onPointerMove={(ev) => setHover({ node: n, ...local(ev) })}
              onPointerLeave={() => setHover(null)}
              onFocus={() => setHover({ node: n, x: p.x + nodeW, y: p.y })}
              onBlur={() => setHover(null)}
              data-node={n.id}
            >
              <rect
                width={nodeW}
                height={nodeH}
                rx={n.kind === "source" ? nodeH / 2 : 2}
                fill={n.kind === "source" || n.kind === "table" ? "var(--raised)" : "var(--surface)"}
                stroke={isSel || hover?.node === n ? "var(--ink)" : "var(--axis)"}
                strokeWidth={isSel ? 2 : 1}
              />
              {n.kind === "terminal" && <rect x={3} y={3} width={nodeW - 6} height={nodeH - 6} rx={3} fill="none" stroke="var(--axis)" />}
              <text x={nodeW / 2} y={showSub && n.sub ? nodeH / 2 - 6 : nodeH / 2} dy="0.32em" textAnchor="middle" fontSize={10.5} fontWeight={600} fill="var(--ink)">
                {clip(n.label, Math.floor((nodeW - 10) / 6.2))}
              </text>
              {showSub && n.sub && (
                <text x={nodeW / 2} y={nodeH / 2 + 8} dy="0.32em" textAnchor="middle" fontSize={9.5} fill="var(--ink-2)" className="tnum">
                  {clip(n.sub, Math.floor((nodeW - 10) / 5.4))}
                </text>
              )}
              {loops && (
                <text x={nodeW - 3} y={-3} textAnchor="end" fontSize={9} fill="var(--ink-2)">
                  ↻ {loops.length}
                </text>
              )}
            </g>
          );
        })}
      </svg>
      {hover && (
        <Tooltip x={hover.x} y={hover.y} width={width}>
          {hover.node ? (
            renderTip ? (
              renderTip(hover.node)
            ) : (
              <>
                <div className="font-semibold">{hover.node.label}</div>
                {hover.node.sub && <div className="text-ink-2">{hover.node.sub}</div>}
                {selfLoops.get(hover.node.id) && (
                  <div className="text-ink-2">self: {selfLoops.get(hover.node.id)!.map((e) => e.label).join(", ")}</div>
                )}
              </>
            )
          ) : hover.edge ? (
            <>
              <div className="font-semibold">
                {hover.edge.from} → {hover.edge.to}
              </div>
              {hover.edge.label && <div className="tnum">{hover.edge.label}</div>}
              {hover.edge.detail && <div className="text-ink-2 whitespace-normal">{hover.edge.detail}</div>}
            </>
          ) : null}
        </Tooltip>
      )}
    </div>
  );
}

/** Collapse (from, event, to) triples into one edge per (from, to) with the events listed. */
export function collapseTransitions(t: { from: string; event: string; to: string }[]): GEdge[] {
  const m = new Map<string, string[]>();
  t.forEach((x) => {
    const k = `${x.from}→${x.to}`;
    m.set(k, [...(m.get(k) ?? []), x.event]);
  });
  return [...m.entries()].map(([k, evs]) => {
    const [from, to] = k.split("→");
    return { from, to, label: evs.length > 1 ? `${evs.length} events` : evs[0], detail: evs.join(", ") };
  });
}

/** Sequential (one-hue, light→dark) count grid, e.g. quarantine rows by source × reason (log scale). */
export function CountGrid({
  rows,
  cols,
  value,
  ariaLabel,
  onCell,
  active,
}: {
  rows: string[];
  cols: string[];
  value: (r: string, c: string) => number;
  ariaLabel: string;
  onCell?: (r: string, c: string) => void;
  active?: { r: string; c: string } | null;
}) {
  const [hover, setHover] = useState<{ r: string; c: string } | null>(null);
  const maxV = Math.max(1, ...rows.flatMap((r) => cols.map((c) => value(r, c))));
  const steps = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]; // SEQUENTIAL_BLUE 100…700
  const color = (v: number) => (v <= 0 ? null : steps[Math.min(steps.length - 1, Math.floor((Math.log10(v) / Math.log10(maxV + 1)) * steps.length))]);
  return (
    <div className="overflow-x-auto">
      <table className="border-separate tnum text-[11px]" style={{ borderSpacing: 2 }} aria-label={ariaLabel}>
        <thead>
          <tr>
            <th className="text-left text-ink-2 font-semibold pr-2">source \ reason</th>
            {cols.map((c) => (
              <th key={c} className="text-ink-2 font-normal px-1 align-bottom" style={{ maxWidth: 90 }}>
                <div className="truncate" title={c} style={{ maxWidth: 90 }}>
                  {c}
                </div>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r}>
              <th className="text-left font-normal pr-2 whitespace-nowrap">{r}</th>
              {cols.map((c) => {
                const v = value(r, c);
                const f = color(v);
                const on = (hover?.r === r && hover.c === c) || (active?.r === r && active.c === c);
                return (
                  <td
                    key={c}
                    tabIndex={v > 0 ? 0 : -1}
                    title={`${r} · ${c}: ${v.toLocaleString()} rows`}
                    onPointerEnter={() => setHover({ r, c })}
                    onPointerLeave={() => setHover(null)}
                    onClick={() => v > 0 && onCell?.(r, c)}
                    onKeyDown={(e) => e.key === "Enter" && v > 0 && onCell?.(r, c)}
                    className={`text-center rounded-sm ${v > 0 ? "cursor-pointer" : ""}`}
                    style={{
                      background: f ?? "transparent",
                      color: f ? (steps.indexOf(f) >= 3 ? "#ffffff" : "#0b0b0b") : "var(--muted)",
                      outline: on ? "1.5px solid var(--ink)" : f ? undefined : "1px solid var(--grid)",
                      minWidth: 52,
                      height: 20,
                    }}
                  >
                    {v > 0 ? fmtCompact(v) : "·"}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
