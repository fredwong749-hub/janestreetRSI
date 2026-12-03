/**
 * Pure table logic for the partial-render table (Bonsai PRT behaviours): keyboard focus moves (row + cell),
 * single-column sort that reverses on a second click, as-you-type filter matching, column width estimates.
 * Kept free of React/DOM so it is unit-tested directly.
 */
import type { SortingState } from "@tanstack/react-table";

export interface CellFocus {
  /** Focused row index in the current (filtered, sorted) row order; -1 = nothing focused. */
  row: number;
  /** Focused leaf column index. */
  col: number;
}

export type NavAction = "down" | "up" | "left" | "right" | "home" | "end" | "pageDown" | "pageUp";

export const NO_FOCUS: CellFocus = { row: -1, col: 0 };

/** Next focus for a key action over an n-row × m-column table; `page` = rows per screen (PageUp / PageDown). */
export function moveFocus(f: CellFocus, a: NavAction, n: number, m: number, page = 20): CellFocus {
  if (n <= 0) return NO_FOCUS;
  const col = Math.max(0, Math.min(Math.max(0, m - 1), f.col));
  const clampRow = (r: number) => Math.max(0, Math.min(n - 1, r));
  if (f.row < 0) {
    // first key press lands on the first row (or the last for up / end)
    if (a === "up" || a === "end" || a === "pageUp") return { row: n - 1, col };
    return { row: 0, col };
  }
  const row = clampRow(f.row);
  switch (a) {
    case "down":
      return { row: clampRow(row + 1), col };
    case "up":
      return { row: clampRow(row - 1), col };
    case "left":
      return { row, col: Math.max(0, col - 1) };
    case "right":
      return { row, col: Math.min(Math.max(0, m - 1), col + 1) };
    case "home":
      return { row: 0, col };
    case "end":
      return { row: n - 1, col };
    case "pageDown":
      return { row: clampRow(row + Math.max(1, page)), col };
    case "pageUp":
      return { row: clampRow(row - Math.max(1, page)), col };
  }
}

/** Keep a focus inside the table after the rows shrink (filtering) or columns change. */
export function clampFocus(f: CellFocus, n: number, m: number): CellFocus {
  if (f.row < 0 || n <= 0) return NO_FOCUS;
  return { row: Math.min(n - 1, f.row), col: Math.max(0, Math.min(Math.max(0, m - 1), f.col)) };
}

/**
 * Single-column sort: clicking a new column sorts it ascending; clicking the sorted column reverses it.
 * Sorting is never removed (one sortable column at a time, as in PRT).
 */
export function nextSort(current: SortingState, colId: string): SortingState {
  const cur = current[0];
  if (cur && cur.id === colId) return [{ id: colId, desc: !cur.desc }];
  return [{ id: colId, desc: false }];
}

/** As-you-type filter: every whitespace-separated token must occur (case-insensitive) in some cell. */
export function rowMatches(cells: string[], query: string): boolean {
  const toks = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!toks.length) return true;
  const lc = cells.map((c) => c.toLowerCase());
  return toks.every((t) => lc.some((c) => c.includes(t)));
}

/** Column width (px) from the header and a sample of cell texts ("widths measured from the header"). */
export function estimateWidth(header: string, samples: string[], charPx = 7.4, pad = 18, min = 44, max = 420): number {
  let chars = header.length + 2; // + sort arrow
  for (const s of samples) if (s.length > chars) chars = s.length;
  return Math.round(Math.max(min, Math.min(max, chars * charPx + pad)));
}

/** Rows that fit a scroll area of `px` height with `rowPx` rows (≥ 1). */
export function rowsPerPage(px: number, rowPx: number): number {
  return Math.max(1, Math.floor(px / rowPx));
}
