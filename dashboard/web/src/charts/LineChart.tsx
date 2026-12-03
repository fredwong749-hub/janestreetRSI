/**
 * Multi-series line chart on ONE axis (≤ 8 series): 2 px lines, crosshair snapping to the nearest date with
 * one tooltip listing every series, legend for ≥ 2 series, direct end labels for ≤ 4 series unless they
 * collide (then the legend + tooltip carry identity). Optional area wash (~10 % of the series hue) and a
 * zero baseline.
 */
import { bisector, extent, min, max } from "d3-array";
import { scaleLinear, scaleUtc } from "d3-scale";
import { area as d3area, line as d3line } from "d3-shape";
import { utcFormat } from "d3-time-format";
import { useMemo, useState } from "react";
import { AxisBottom, AxisLeft, Legend, MAX_SERIES, SERIES_VAR, TipRow, Tooltip, useSize, yTickFormatter } from "./common";

export interface LineSeries {
  key: string;
  label: string;
  /** Categorical slot (0-based) — follows the entity, never its rank. */
  slot: number;
  dates: string[];
  values: number[];
}

const fmtDate = utcFormat("%Y-%m-%d");

export function LineChart({
  series,
  height = 240,
  area = false,
  unit = "",
  valueFmt,
  ariaLabel,
}: {
  series: LineSeries[];
  height?: number;
  area?: boolean;
  unit?: "" | "$";
  valueFmt?: (v: number) => string;
  ariaLabel: string;
}) {
  if (series.length > MAX_SERIES) throw new Error("LineChart: more than 8 series — fold into Other or facet");
  const [ref, width] = useSize<HTMLDivElement>();
  const [hover, setHover] = useState<{ i: number; x: number; y: number } | null>(null);

  const parsed = useMemo(
    () => series.map((s) => ({ ...s, pts: s.dates.map((d, i) => ({ d: new Date(d), v: s.values[i] })) })),
    [series],
  );
  const allDates = useMemo(() => {
    const longest = parsed.reduce((a, b) => (b.pts.length > a.pts.length ? b : a), parsed[0]);
    return longest ? longest.pts.map((p) => p.d) : [];
  }, [parsed]);

  const labelW = series.length <= 4 && series.length > 1 ? Math.min(170, 14 + Math.max(...series.map((s) => s.label.length)) * 6) : 8;
  const m = { l: 56, r: labelW, t: 8, b: 20 };
  const iw = Math.max(40, width - m.l - m.r);
  const ih = height - m.t - m.b;

  // tick format follows the span: months for long runs, days for weeks, hours inside a few days
  const [d0, d1] = (extent(parsed.flatMap((s) => s.pts.map((p) => p.d))) as [Date | undefined, Date | undefined]) ?? [];
  const spanDays = d0 && d1 ? (d1.getTime() - d0.getTime()) / 86400e3 : 0;
  const tickFmt = spanDays > 120 ? (iw < 400 ? "%y-%m" : "%Y-%m") : spanDays > 3 ? "%m-%d" : "%m-%d %H:%M";
  const sparse = parsed.every((s) => s.pts.length <= 30);
  const xs = scaleUtc()
    .domain((extent(parsed.flatMap((s) => s.pts.map((p) => p.d))) as [Date, Date]) ?? [new Date(), new Date()])
    .range([0, iw]);
  const lo = min(parsed, (s) => min(s.pts, (p) => p.v)) ?? 0;
  const hi = max(parsed, (s) => max(s.pts, (p) => p.v)) ?? 1;
  const ys = scaleLinear()
    .domain([Math.min(0, lo), Math.max(0, hi)])
    .nice(5)
    .range([ih, 0]);
  const yfmt = yTickFormatter(Math.max(Math.abs(lo), Math.abs(hi)), unit);
  const vfmt = valueFmt ?? yfmt;
  const line = d3line<{ d: Date; v: number }>()
    .x((p) => xs(p.d))
    .y((p) => ys(p.v));
  const areaGen = d3area<{ d: Date; v: number }>()
    .x((p) => xs(p.d))
    .y0(ys(0))
    .y1((p) => ys(p.v));

  // direct end labels (≤ 4 series), dropped if any two would collide (no stacking/nudging)
  const ends = parsed.map((s) => ({ s, y: ys(s.pts[s.pts.length - 1]?.v ?? 0) })).sort((a, b) => a.y - b.y);
  const collide = ends.some((e, i) => i > 0 && e.y - ends[i - 1].y < 12);
  const showEndLabels = series.length > 1 && series.length <= 4 && !collide;

  const bis = bisector((d: Date) => d).center;
  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    const r = (e.currentTarget as SVGRectElement).getBoundingClientRect();
    const px = e.clientX - r.left;
    const d = xs.invert(px);
    const i = bis(allDates, d);
    setHover({ i, x: xs(allDates[i]) + m.l, y: e.clientY - r.top + m.t });
  };

  const hoverDate = hover ? allDates[hover.i] : null;

  return (
    <div className="relative" ref={ref}>
      {series.length >= 2 && (
        <div className="mb-1">
          <Legend items={series.map((s) => ({ label: s.label, color: SERIES_VAR(s.slot) }))} />
        </div>
      )}
      <svg className="block" width={width} height={height} role="img" aria-label={ariaLabel}>
        <g transform={`translate(${m.l},${m.t})`}>
          <AxisLeft ticks={ys.ticks(5).map((v) => ({ v, y: ys(v) }))} x={0} fmt={yfmt} width={iw} />
          <line x1={0} x2={iw} y1={ys(0)} y2={ys(0)} stroke="var(--axis)" strokeWidth={1} shapeRendering="crispEdges" />
          <AxisBottom ticks={xs.ticks(Math.max(2, Math.floor(iw / 110))).map((v) => ({ v, x: xs(v) }))} y={ih} fmt={(v) => utcFormat(tickFmt)(v as Date)} />
          {area &&
            parsed.map((s) => <path key={`a-${s.key}`} d={areaGen(s.pts) ?? ""} fill={SERIES_VAR(s.slot)} fillOpacity={0.1} />)}
          {parsed.map((s) => (
            <path
              key={s.key}
              d={line(s.pts) ?? ""}
              fill="none"
              stroke={SERIES_VAR(s.slot)}
              strokeWidth={2}
              strokeLinejoin="round"
              strokeLinecap="round"
            />
          ))}
          {sparse &&
            parsed.flatMap((s) => s.pts.map((p, i) => <circle key={`m-${s.key}-${i}`} cx={xs(p.d)} cy={ys(p.v)} r={4} fill={SERIES_VAR(s.slot)} stroke="var(--surface)" strokeWidth={2} />))}
          {showEndLabels &&
            ends.map(({ s, y }) => {
              const last = s.pts[s.pts.length - 1];
              return (
                <g key={`l-${s.key}`}>
                  <circle cx={xs(last.d)} cy={y} r={4} fill={SERIES_VAR(s.slot)} stroke="var(--surface)" strokeWidth={2} />
                  <text x={iw + 8} y={y} dy="0.32em" fontSize={10} fill="var(--ink-2)">
                    {s.label.length > (labelW - 14) / 6 ? s.label.slice(0, Math.floor((labelW - 14) / 6) - 1) + "…" : s.label}
                  </text>
                </g>
              );
            })}
          {hoverDate && (
            <g aria-hidden>
              <line x1={xs(hoverDate)} x2={xs(hoverDate)} y1={0} y2={ih} stroke="var(--axis)" strokeWidth={1} />
              {parsed.map((s) => {
                const p = s.pts[hover!.i];
                return p ? <circle key={s.key} cx={xs(p.d)} cy={ys(p.v)} r={4} fill={SERIES_VAR(s.slot)} stroke="var(--surface)" strokeWidth={2} /> : null;
              })}
            </g>
          )}
          <rect
            width={iw}
            height={ih}
            fill="transparent"
            onPointerMove={onMove}
            onPointerLeave={() => setHover(null)}
            data-testid="crosshair-layer"
          />
        </g>
      </svg>
      {hover && hoverDate && (
        <Tooltip x={hover.x} y={hover.y} width={width}>
          <div className="text-ink-2 mb-0.5">{fmtDate(hoverDate)}</div>
          {parsed.map((s) => {
            const p = s.pts[hover.i];
            return <TipRow key={s.key} color={SERIES_VAR(s.slot)} value={p ? vfmt(p.v) : "—"} label={s.label} />;
          })}
        </Tooltip>
      )}
    </div>
  );
}
