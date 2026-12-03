/**
 * Two panes edge to edge with a draggable, keyboard-resizable divider (Bonsai `split_pane` example). The divider is
 * a focusable `role="separator"`: ←/→ (or ↑/↓) move it 2 %, Shift 10 %, Home/End to the limits. The split is
 * remembered per `id` in localStorage. Nest SplitPanes for more than two panes.
 */
import { useCallback, useEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";

export const SPLIT_STEP = 0.02;
export const SPLIT_BIG_STEP = 0.1;

export function clampFrac(f: number, min = 0.1, max = 0.9): number {
  if (!Number.isFinite(f)) return 0.5;
  return Math.min(max, Math.max(min, f));
}

/** Keyboard → new fraction (pure; tested). Returns null for keys the divider does not handle. */
export function splitKey(frac: number, key: string, shift: boolean, min = 0.1, max = 0.9): number | null {
  const step = shift ? SPLIT_BIG_STEP : SPLIT_STEP;
  switch (key) {
    case "ArrowLeft":
    case "ArrowUp":
      return clampFrac(frac - step, min, max);
    case "ArrowRight":
    case "ArrowDown":
      return clampFrac(frac + step, min, max);
    case "Home":
      return min;
    case "End":
      return max;
    default:
      return null;
  }
}

function load(id: string | undefined, fallback: number): number {
  if (!id) return fallback;
  try {
    const v = Number(localStorage.getItem(`qvr.split.${id}`));
    return v > 0 && v < 1 ? v : fallback;
  } catch {
    return fallback;
  }
}

export function SplitPane({
  dir = "row",
  initial = 0.5,
  min = 0.1,
  max = 0.9,
  id,
  label = "resize panes",
  children,
  className = "",
  style,
}: {
  /** row = side by side (vertical divider); column = stacked (horizontal divider). */
  dir?: "row" | "column";
  initial?: number;
  min?: number;
  max?: number;
  id?: string;
  label?: string;
  children: [ReactNode, ReactNode];
  className?: string;
  style?: CSSProperties;
}) {
  const [frac, setFrac] = useState(() => clampFrac(load(id, initial), min, max));
  const [dragging, setDragging] = useState(false);
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!id) return;
    try {
      localStorage.setItem(`qvr.split.${id}`, frac.toFixed(3));
    } catch {
      /* ignore */
    }
  }, [id, frac]);

  const onPointerDown = useCallback(
    (e: React.PointerEvent) => {
      e.preventDefault();
      const el = root.current;
      if (!el) return;
      (e.target as Element).setPointerCapture?.(e.pointerId);
      setDragging(true);
      const r = el.getBoundingClientRect();
      const move = (ev: PointerEvent) => {
        const f = dir === "row" ? (ev.clientX - r.left) / r.width : (ev.clientY - r.top) / r.height;
        setFrac(clampFrac(f, min, max));
      };
      const up = () => {
        setDragging(false);
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", up);
      };
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", up);
    },
    [dir, min, max],
  );

  const onKeyDown = (e: KeyboardEvent) => {
    const n = splitKey(frac, e.key, e.shiftKey, min, max);
    if (n === null) return;
    e.preventDefault();
    e.stopPropagation();
    setFrac(n);
  };

  const pct = `${(frac * 100).toFixed(2)}%`;
  return (
    <div ref={root} className={`k-split ${className}`} style={{ flexDirection: dir, ...style }} data-split={id}>
      <div className="k-pane" style={{ flex: `0 0 calc(${pct} - 1.5px)` }}>
        {children[0]}
      </div>
      <div
        className="k-divider"
        role="separator"
        tabIndex={0}
        aria-label={label}
        aria-orientation={dir === "row" ? "vertical" : "horizontal"}
        aria-valuemin={Math.round(min * 100)}
        aria-valuemax={Math.round(max * 100)}
        aria-valuenow={Math.round(frac * 100)}
        data-dragging={dragging}
        onPointerDown={onPointerDown}
        onKeyDown={onKeyDown}
        onDoubleClick={() => setFrac(clampFrac(initial, min, max))}
      />
      <div className="k-pane" style={{ flex: "1 1 0" }}>
        {children[1]}
      </div>
    </div>
  );
}
