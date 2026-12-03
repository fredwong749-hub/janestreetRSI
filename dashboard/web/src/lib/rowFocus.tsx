/**
 * Which table answers j / k / Enter. Tables register a controller; the active one is the table the user
 * last clicked or focused, else the first registered table in document order.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, type ReactNode } from "react";
import type { NavAction } from "./tableNav";

export interface RowController {
  id: string;
  el: () => HTMLElement | null;
  /** Row / cell focus move (j k h l, arrows, Home End, PageUp PageDown). */
  nav: (a: NavAction) => void;
  open: () => void;
  /** Sort by the focused column (reversed on a second press). */
  sortFocused: () => void;
  /** Space: toggle the focused row in the table's row selection. */
  toggle?: () => void;
  /** y: text of the focused cell (copied by the keyboard layer). */
  cellText?: () => string | null;
  /** o: the focused row's raw record. */
  raw?: () => unknown;
  /** Status line: label, focused row / column, row counts, picked rows. */
  status?: () => TableStatus;
  /** Number + <GO>: focus row index i (0-based, in the current order) and keep it in view. */
  focusIndex?: (i: number) => void;
  /** Function-bar "Export CSV": the filtered, sorted rows as CSV. */
  csv?: () => string;
}

export interface TableStatus {
  label: string;
  row: number;
  rows: number;
  total: number;
  col: string | null;
  picked: number;
}

interface Registry {
  register: (c: RowController) => () => void;
  activate: (id: string) => void;
  active: () => RowController | null;
  /** The table the user explicitly clicked / focused (null if none): page-scroll keys only go to it. */
  explicit: () => RowController | null;
  /** Live controllers (document order not guaranteed). */
  list: () => RowController[];
}

const Ctx = createContext<Registry | null>(null);

export function RowFocusProvider({ children }: { children: ReactNode }) {
  const list = useRef<RowController[]>([]);
  const activeId = useRef<string | null>(null);

  const register = useCallback((c: RowController) => {
    list.current = [...list.current.filter((x) => x.id !== c.id), c];
    return () => {
      list.current = list.current.filter((x) => x.id !== c.id);
      if (activeId.current === c.id) activeId.current = null;
    };
  }, []);

  const activate = useCallback((id: string) => {
    activeId.current = id;
  }, []);

  const active = useCallback((): RowController | null => {
    const live = list.current.filter((c) => c.el()?.isConnected);
    const a = live.find((c) => c.id === activeId.current);
    if (a) return a;
    const sorted = [...live].sort((x, y) => {
      const ex = x.el();
      const ey = y.el();
      if (!ex || !ey) return 0;
      return ex.compareDocumentPosition(ey) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1;
    });
    return sorted[0] ?? null;
  }, []);

  const explicit = useCallback((): RowController | null => {
    const c = list.current.find((x) => x.id === activeId.current);
    return c && c.el()?.isConnected ? c : null;
  }, []);

  const list_ = useCallback(() => list.current.filter((c) => c.el()?.isConnected), []);
  const value = useMemo(() => ({ register, activate, active, explicit, list: list_ }), [register, activate, active, explicit, list_]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useRowFocusRegistry(): Registry | null {
  return useContext(Ctx);
}

/** Register a table's controller while mounted. */
export function useRegisterRows(c: RowController | null) {
  const reg = useContext(Ctx);
  const ref = useRef(c);
  ref.current = c;
  const id = c?.id;
  useEffect(() => {
    if (!reg || !id) return;
    return reg.register({
      id,
      el: () => ref.current?.el() ?? null,
      nav: (a) => ref.current?.nav(a),
      open: () => ref.current?.open(),
      sortFocused: () => ref.current?.sortFocused(),
      toggle: () => ref.current?.toggle?.(),
      cellText: () => ref.current?.cellText?.() ?? null,
      raw: () => ref.current?.raw?.(),
      status: () => ref.current?.status?.() ?? { label: id, row: -1, rows: 0, total: 0, col: null, picked: 0 },
      focusIndex: (i) => ref.current?.focusIndex?.(i),
      csv: () => ref.current?.csv?.() ?? "",
    });
  }, [reg, id]);
  return reg;
}
