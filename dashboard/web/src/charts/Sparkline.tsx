/**
 * Sparkline for a gate item's history: elapsed_s as a de-emphasis line, the latest point in the accent,
 * and a status tick per run (reserved status colour + the status letter in the tooltip / table).
 */
import { scaleLinear } from "d3-scale";
import { line } from "d3-shape";
import type { Status } from "../api/types";
import { STATUS_STYLE } from "../components/ui";

export function Sparkline({
  points,
  width = 120,
  height = 28,
  ariaLabel,
}: {
  points: { v: number; status?: Status; label?: string }[];
  width?: number;
  height?: number;
  ariaLabel: string;
}) {
  if (!points.length) return <span className="text-muted">—</span>;
  const tickH = 4;
  const xs = scaleLinear().domain([0, Math.max(1, points.length - 1)]).range([4, width - 4]);
  const hi = Math.max(...points.map((p) => p.v), 1e-9);
  const ys = scaleLinear().domain([0, hi]).range([height - tickH - 4, 3]);
  const d = line<{ v: number }>()
    .x((_, i) => xs(i))
    .y((p) => ys(p.v))(points);
  const last = points[points.length - 1];
  return (
    <svg className="block" width={width} height={height} role="img" aria-label={ariaLabel}>
      <path d={d ?? ""} fill="none" stroke="var(--muted)" strokeWidth={1.5} strokeLinejoin="round" />
      <circle cx={xs(points.length - 1)} cy={ys(last.v)} r={3} fill="var(--series-1)" stroke="var(--surface)" strokeWidth={1.5} />
      {points.map((p, i) =>
        p.status ? (
          <rect key={i} x={xs(i) - 1.5} y={height - tickH} width={3} height={tickH} rx={1} fill={STATUS_STYLE[p.status].color}>
            <title>{`${p.label ?? ""} ${p.status} · ${p.v.toFixed(2)} s`}</title>
          </rect>
        ) : null,
      )}
    </svg>
  );
}
