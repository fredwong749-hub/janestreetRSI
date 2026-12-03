/**
 * Bar forms.
 *  - HBars: ranked horizontal bars, one hue (nominal categories wear slot 1); signed values grow from one
 *    zero baseline, and when `signed` the two directions take the diverging poles (above/below a baseline).
 *  - Columns: daily bars over time, signed → diverging poles.
 *  - StackedHBars: parts of a whole per row (categorical slots in order), 2 px surface gaps between segments.
 * Bars ≤ 24 px thick, 4 px rounded data end, square at the baseline; value at the tip.
 */
import { max, min } from "d3-array";
import { scaleBand, scaleLinear } from "d3-scale";
import { utcFormat } from "d3-time-format";
import { useState } from "react";
import { AxisLeft, Legend, SERIES_VAR, TipRow, Tooltip, hBarPath, useSize, vBarPath, yTickFormatter } from "./common";

const POS = "var(--series-1)"; // diverging positive pole (blue)
const NEG = "var(--series-8)"; // diverging negative pole (red)

export function HBars({
  items,
  fmt,
  signed = false,
  ariaLabel,
  labelWidth = 120,
  domain,
}: {
  items: { label: string; value: number }[];
  fmt: (v: number) => string;
  signed?: boolean;
  ariaLabel: string;
  labelWidth?: number;
  /** Shared [min, max] for small multiples — every panel on one scale. */
  domain?: [number, number];
}) {
  const [ref, width] = useSize<HTMLDivElement>();
  const [hover, setHover] = useState<{ i: number; x: number; y: number } | null>(null);
  const rowH = 22;
  const barH = 14;
  const valueW = 74;
  const height = items.length * rowH + 4;
  const lo = Math.min(0, domain?.[0] ?? min(items, (d) => d.value) ?? 0);
  const hi = Math.max(0, domain?.[1] ?? max(items, (d) => d.value) ?? 0);
  const negRoom = lo < 0 ? valueW : 0;
  const xs = scaleLinear()
    .domain([lo, hi === lo ? lo + 1 : hi])
    .range([labelWidth + negRoom, Math.max(labelWidth + negRoom + 40, width - valueW)]);
  return (
    <div ref={ref} className="relative">
      <svg className="block" width={width} height={height} role="img" aria-label={ariaLabel}>
        <line x1={xs(0)} x2={xs(0)} y1={0} y2={height} stroke="var(--axis)" strokeWidth={1} shapeRendering="crispEdges" />
        {items.map((d, i) => {
          const y = i * rowH + (rowH - barH) / 2;
          const x0 = xs(0);
          const x1 = xs(d.value);
          const neg = d.value < 0;
          return (
            <g
              key={d.label}
              onPointerMove={(e) => {
                const r = (e.currentTarget.ownerSVGElement as SVGSVGElement).getBoundingClientRect();
                setHover({ i, x: e.clientX - r.left, y: e.clientY - r.top });
              }}
              onPointerLeave={() => setHover(null)}
              tabIndex={0}
              onFocus={() => setHover({ i, x: x1, y })}
              onBlur={() => setHover(null)}
              aria-label={`${d.label}: ${fmt(d.value)}`}
            >
              <rect x={0} y={i * rowH} width={width} height={rowH} fill={hover?.i === i ? "var(--focus-row)" : "transparent"} />
              <text x={labelWidth - 6} y={y + barH / 2} dy="0.32em" textAnchor="end" fontSize={11} fill="var(--ink-2)">
                {d.label.length > (labelWidth - 8) / 6 ? d.label.slice(0, Math.floor((labelWidth - 8) / 6) - 1) + "…" : d.label}
              </text>
              <path d={hBarPath(x0, x1, y, barH)} fill={signed ? (neg ? NEG : POS) : POS} />
              <text
                x={neg ? x1 - 4 : x1 + 4}
                y={y + barH / 2}
                dy="0.32em"
                textAnchor={neg ? "end" : "start"}
                fontSize={10}
                fill="var(--ink)"
                className="tnum"
              >
                {fmt(d.value)}
              </text>
            </g>
          );
        })}
      </svg>
      {hover && items[hover.i] && (
        <Tooltip x={hover.x} y={hover.y} width={width}>
          <TipRow value={fmt(items[hover.i].value)} label={items[hover.i].label} />
        </Tooltip>
      )}
    </div>
  );
}

export function Columns({
  dates,
  values,
  fmt,
  height = 180,
  ariaLabel,
  unit = "",
}: {
  dates: string[];
  values: number[];
  fmt: (v: number) => string;
  height?: number;
  ariaLabel: string;
  unit?: "" | "$";
}) {
  const [ref, width] = useSize<HTMLDivElement>();
  const [hover, setHover] = useState<{ i: number; x: number; y: number } | null>(null);
  const m = { l: 56, r: 8, t: 8, b: 22 };
  const iw = Math.max(40, width - m.l - m.r);
  const ih = height - m.t - m.b;
  const xs = scaleBand<number>().domain(values.map((_, i) => i)).range([0, iw]).paddingInner(0);
  const bw = xs.bandwidth();
  const gap = bw >= 6 ? 2 : bw >= 3 ? 1 : 0; // 2 px surface gap where the band allows
  const w = Math.min(24, Math.max(0.5, bw - gap));
  const lo = Math.min(0, min(values) ?? 0);
  const hi = Math.max(0, max(values) ?? 0);
  const ys = scaleLinear().domain([lo, hi === lo ? 1 : hi]).nice(4).range([ih, 0]);
  const yfmt = yTickFormatter(Math.max(Math.abs(lo), Math.abs(hi)), unit);
  const nTicks = Math.max(2, Math.floor(iw / 110));
  const step = Math.max(1, Math.ceil(dates.length / nTicks));
  return (
    <div ref={ref} className="relative">
      <svg className="block" width={width} height={height} role="img" aria-label={ariaLabel}>
        <g transform={`translate(${m.l},${m.t})`}>
          <AxisLeft ticks={ys.ticks(4).map((v) => ({ v, y: ys(v) }))} x={0} fmt={yfmt} width={iw} />
          {values.map((v, i) => {
            const x = (xs(i) ?? 0) + (bw - w) / 2;
            return <path key={i} d={vBarPath(x, w, ys(0), ys(v), Math.min(4, w / 2))} fill={v < 0 ? NEG : POS} />;
          })}
          <line x1={0} x2={iw} y1={ys(0)} y2={ys(0)} stroke="var(--axis)" strokeWidth={1} shapeRendering="crispEdges" />
          {dates.map((d, i) =>
            i % step === 0 ? (
              <text key={d} x={(xs(i) ?? 0) + bw / 2} y={ih + 12} textAnchor={i === 0 ? "start" : "middle"} fontSize={10} fill="var(--muted)" className="tnum">
                {utcFormat("%Y-%m")(new Date(d))}
              </text>
            ) : null,
          )}
          {hover && <rect x={xs(hover.i)} y={0} width={Math.max(1, bw)} height={ih} fill="var(--focus-row)" pointerEvents="none" />}
          <rect
            width={iw}
            height={ih}
            fill="transparent"
            onPointerMove={(e) => {
              const r = e.currentTarget.getBoundingClientRect();
              const i = Math.max(0, Math.min(values.length - 1, Math.floor(((e.clientX - r.left) / iw) * values.length)));
              setHover({ i, x: e.clientX - r.left + m.l, y: e.clientY - r.top + m.t });
            }}
            onPointerLeave={() => setHover(null)}
          />
        </g>
      </svg>
      {hover && (
        <Tooltip x={hover.x} y={hover.y} width={width}>
          <div className="text-ink-2">{dates[hover.i]}</div>
          <TipRow value={fmt(values[hover.i])} label="daily" mark="rect" color={values[hover.i] < 0 ? NEG : POS} />
        </Tooltip>
      )}
    </div>
  );
}

export function StackedHBars({
  rows,
  parts,
  fmt,
  ariaLabel,
  labelWidth = 130,
  note,
}: {
  rows: { label: string; values: number[]; suffix?: string }[];
  parts: string[];
  fmt: (v: number) => string;
  ariaLabel: string;
  labelWidth?: number;
  note?: (row: { label: string; values: number[] }) => string;
}) {
  const [ref, width] = useSize<HTMLDivElement>();
  const [hover, setHover] = useState<{ r: number; p: number; x: number; y: number } | null>(null);
  const rowH = 26;
  const barH = 16;
  const noteW = 220;
  const height = rows.length * rowH + 4;
  const total = max(rows, (r) => r.values.reduce((a, b) => a + Math.max(0, b), 0)) ?? 1;
  const xs = scaleLinear().domain([0, total || 1]).range([labelWidth, Math.max(labelWidth + 60, width - noteW)]);
  return (
    <div ref={ref} className="relative">
      <div className="mb-1">
        <Legend mark="rect" items={parts.map((p, i) => ({ label: p, color: SERIES_VAR(i) }))} />
      </div>
      <svg className="block" width={width} height={height} role="img" aria-label={ariaLabel}>
        <line x1={xs(0)} x2={xs(0)} y1={0} y2={height} stroke="var(--axis)" strokeWidth={1} />
        {rows.map((r, ri) => {
          const y = ri * rowH + (rowH - barH) / 2;
          let acc = 0;
          const segs = r.values.map((v, pi) => {
            const x0 = xs(acc);
            acc += Math.max(0, v);
            const x1 = xs(acc);
            return { pi, x0, x1, v };
          });
          const last = segs.filter((s) => s.x1 - s.x0 >= 0.5).at(-1)?.pi;
          return (
            <g key={r.label}>
              <text x={labelWidth - 6} y={y + barH / 2} dy="0.32em" textAnchor="end" fontSize={11} fill="var(--ink-2)">
                {r.label.length > 20 ? r.label.slice(0, 19) + "…" : r.label}
              </text>
              {segs.map((s) => {
                const w = s.x1 - s.x0;
                if (w < 0.5) return null;
                const gapped = s.pi === last ? w : Math.max(0.5, w - 2); // 2 px surface gap between segments
                return s.pi === last ? (
                  <path
                    key={s.pi}
                    d={hBarPath(s.x0, s.x0 + gapped, y, barH)}
                    fill={SERIES_VAR(s.pi)}
                    onPointerMove={(e) => {
                      const b = (e.currentTarget.ownerSVGElement as SVGSVGElement).getBoundingClientRect();
                      setHover({ r: ri, p: s.pi, x: e.clientX - b.left, y: e.clientY - b.top });
                    }}
                    onPointerLeave={() => setHover(null)}
                  />
                ) : (
                  <rect
                    key={s.pi}
                    x={s.x0}
                    y={y}
                    width={gapped}
                    height={barH}
                    fill={SERIES_VAR(s.pi)}
                    onPointerMove={(e) => {
                      const b = (e.currentTarget.ownerSVGElement as SVGSVGElement).getBoundingClientRect();
                      setHover({ r: ri, p: s.pi, x: e.clientX - b.left, y: e.clientY - b.top });
                    }}
                    onPointerLeave={() => setHover(null)}
                  />
                );
              })}
              <text x={xs(acc) + 6} y={y + barH / 2} dy="0.32em" fontSize={10} fill="var(--ink)" className="tnum">
                {note ? note(r) : fmt(acc)}
              </text>
            </g>
          );
        })}
      </svg>
      {hover && (
        <Tooltip x={hover.x} y={hover.y} width={width}>
          <div className="text-ink-2">{rows[hover.r].label}</div>
          <TipRow mark="rect" color={SERIES_VAR(hover.p)} value={fmt(rows[hover.r].values[hover.p])} label={parts[hover.p]} />
        </Tooltip>
      )}
    </div>
  );
}

/** Thin bars of rows by year (coverage), one hue. */
export function YearBars({ years, ariaLabel }: { years: { year: number; rows: number }[]; ariaLabel: string }) {
  return <HBars items={years.map((y) => ({ label: String(y.year), value: y.rows }))} fmt={(v) => v.toLocaleString("en-US")} ariaLabel={ariaLabel} labelWidth={44} />;
}

export { yTickFormatter };
