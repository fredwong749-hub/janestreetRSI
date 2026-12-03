/**
 * Shared chart parts. Mark specs (dataviz marks-and-anatomy.md): 2 px lines, ≥ 8 px markers with a 2 px
 * surface ring, bars ≤ 24 px with a 4 px rounded data end square at the baseline, 2 px surface gaps,
 * hairline solid recessive grid, text in text tokens only.
 */
import { useLayoutEffect, useRef, useState, type ReactNode } from "react";

export function useSize<T extends HTMLElement>(fallback = 640): [React.RefObject<T>, number] {
  const ref = useRef<T>(null);
  const [w, setW] = useState(fallback);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const set = () => setW(Math.max(160, Math.floor(el.clientWidth || fallback)));
    set();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(set);
    ro.observe(el);
    return () => ro.disconnect();
  }, [fallback]);
  return [ref, w];
}

export const SERIES_VAR = (slot: number) => `var(--series-${slot + 1})`;
export const MAX_SERIES = 8;

/**
 * Path for a bar with a 4 px rounded data end and a square end at the baseline.
 * Horizontal: x0 = baseline x, x1 = data end x (may be < x0 for negative values).
 */
export function hBarPath(x0: number, x1: number, y: number, h: number, r = 4): string {
  const w = Math.abs(x1 - x0);
  const rr = Math.min(r, w, h / 2);
  if (w < 0.5) return "";
  if (x1 >= x0) {
    return `M${x0},${y}H${x1 - rr}Q${x1},${y} ${x1},${y + rr}V${y + h - rr}Q${x1},${y + h} ${x1 - rr},${y + h}H${x0}Z`;
  }
  return `M${x0},${y}H${x1 + rr}Q${x1},${y} ${x1},${y + rr}V${y + h - rr}Q${x1},${y + h} ${x1 + rr},${y + h}H${x0}Z`;
}

/** Vertical: y0 = baseline y, y1 = data end y (y1 < y0 for positive values). */
export function vBarPath(x: number, w: number, y0: number, y1: number, r = 4): string {
  const h = Math.abs(y1 - y0);
  const rr = Math.min(r, h, w / 2);
  if (h < 0.5) return "";
  if (y1 <= y0) {
    return `M${x},${y0}V${y1 + rr}Q${x},${y1} ${x + rr},${y1}H${x + w - rr}Q${x + w},${y1} ${x + w},${y1 + rr}V${y0}Z`;
  }
  return `M${x},${y0}V${y1 - rr}Q${x},${y1} ${x + rr},${y1}H${x + w - rr}Q${x + w},${y1} ${x + w},${y1 - rr}V${y0}Z`;
}

/** Tooltip box positioned inside a relative container; content is React text (never innerHTML). */
export function Tooltip({ x, y, width, children }: { x: number; y: number; width: number; children: ReactNode }) {
  const left = x > width - 220 ? Math.max(0, x - 216) : x + 12;
  return (
    <div
      role="tooltip"
      className="absolute pointer-events-none z-30 border px-1.5 py-0.5 text-[11px] min-w-[120px] max-w-[320px]"
      style={{ left, top: Math.max(0, y - 8), background: "var(--kado-extreme-bg)", color: "var(--kado-extreme-fg)", borderColor: "var(--kado-accent)" }}
    >
      {children}
    </div>
  );
}

/** Tooltip row: value leads (strong), label follows (secondary), keyed by a short line of the series colour. */
export function TipRow({ color, value, label, mark = "line" }: { color?: string; value: ReactNode; label: ReactNode; mark?: "line" | "rect" }) {
  return (
    <div className="flex items-center gap-1.5 whitespace-nowrap">
      {color && (
        <svg width="12" height="8" aria-hidden>
          {mark === "line" ? <line x1="0" x2="12" y1="4" y2="4" stroke={color} strokeWidth="2" strokeLinecap="round" /> : <rect width="10" height="8" rx="2" fill={color} />}
        </svg>
      )}
      <span className="font-semibold tnum">{value}</span>
      <span className="text-ink-2">{label}</span>
    </div>
  );
}

/** Legend: swatch mirrors the mark (line for lines, rect for bars/areas); names in text tokens. */
export function Legend({ items, mark = "line" }: { items: { label: string; color: string }[]; mark?: "line" | "rect" }) {
  return (
    <ul className="flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-ink-2" aria-label="legend">
      {items.map((it) => (
        <li key={it.label} className="flex items-center gap-1">
          <svg width="14" height="10" aria-hidden>
            {mark === "line" ? (
              <line x1="1" x2="13" y1="5" y2="5" stroke={it.color} strokeWidth="2" strokeLinecap="round" />
            ) : (
              <rect x="1" y="1" width="12" height="8" rx="2" fill={it.color} />
            )}
          </svg>
          {it.label}
        </li>
      ))}
    </ul>
  );
}

export function AxisLeft({ ticks, x, fmt, width }: { ticks: { v: number; y: number }[]; x: number; fmt: (v: number) => string; width: number }) {
  return (
    <g aria-hidden>
      {ticks.map((t) => (
        <g key={t.v}>
          <line x1={x} x2={width} y1={t.y} y2={t.y} stroke="var(--grid)" strokeWidth={1} shapeRendering="crispEdges" />
          <text x={x - 4} y={t.y} dy="0.32em" textAnchor="end" fontSize={10} fill="var(--muted)" className="tnum">
            {fmt(t.v)}
          </text>
        </g>
      ))}
    </g>
  );
}

export function AxisBottom({ ticks, y, fmt }: { ticks: { v: Date | number | string; x: number }[]; y: number; fmt: (v: Date | number | string) => string }) {
  return (
    <g aria-hidden>
      {ticks.map((t, i) => (
        <text key={i} x={t.x} y={y + 12} textAnchor="middle" fontSize={10} fill="var(--muted)" className="tnum">
          {fmt(t.v)}
        </text>
      ))}
    </g>
  );
}

/** Y tick formatter: full under 10,000, compact on an axis that reaches it (one style per axis). */
export function yTickFormatter(maxAbs: number, unit: "" | "$" = ""): (v: number) => string {
  const compact = maxAbs >= 10_000;
  return (v: number) => {
    const sign = v < 0 ? "−" : "";
    const a = Math.abs(v);
    let s: string;
    if (compact) {
      if (a >= 1e9) s = `${+(a / 1e9).toFixed(1)}B`;
      else if (a >= 1e6) s = `${+(a / 1e6).toFixed(1)}M`;
      else if (a >= 1e3) s = `${+(a / 1e3).toFixed(1)}K`;
      else s = `${+a.toFixed(0)}`;
    } else s = a.toLocaleString("en-US", { maximumFractionDigits: a < 10 ? 2 : 0 });
    return `${sign}${unit}${s}`;
  };
}
