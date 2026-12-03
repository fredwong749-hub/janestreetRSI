/**
 * Partial-render table after Bonsai's `partial_render_table` (R-Peer-004): only the rows in view are in the DOM,
 * column groups (two-level header), one sortable column at a time (click a header; a second click reverses it),
 * an as-you-type filter box on every table, row + cell focus in the Kado focus colours (j/k/h/l, arrows,
 * Home/End, PageUp/PageDown; the focused row is kept in view), sticky header, column resize by dragging a header
 * edge, right-aligned tabular numbers, and flash-on-change for live tables.
 */
import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type ColumnSizingState,
  type SortingState,
} from "@tanstack/react-table";
import { useVirtualizer } from "@tanstack/react-virtual";
import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { ChangeTracker } from "../lib/flash";
import { cellText } from "../lib/format";
import { useRegisterRows } from "../lib/rowFocus";
import { clampFocus, estimateWidth, moveFocus, nextSort, NO_FOCUS, rowMatches, rowsPerPage, type CellFocus, type NavAction } from "../lib/tableNav";
import { HEAD_PX, ROW_PX } from "../theme/kado";

export type { ColumnDef };

export interface ColMeta {
  align?: "right";
  /** Signed number: green when > 0, red when < 0 (the only use of green / red besides PASS / FAIL). */
  signed?: boolean;
  mono?: boolean;
  /** Initial width (px) for columns whose rendered cell is wider than its text (badges). */
  width?: number;
}

export interface DataTableProps<R> {
  data: R[];
  columns: ColumnDef<R, unknown>[];
  /** Max body height in px (the table grows up to it, then scrolls), or "fill" to fill a flex parent. */
  height?: number | "fill";
  rowHeight?: number;
  onOpen?: (row: R) => void;
  /** Row the parent considers selected (accent bar on the left). */
  selected?: (row: R) => boolean;
  /** Kept for compatibility: the filter box is attached to every table (PRT); `false` only shrinks it. */
  filter?: boolean;
  filterPlaceholder?: string;
  /** Text under the table (e.g. "showing 5,000 of 1,220,331 rows"). */
  footer?: ReactNode;
  toolbar?: ReactNode;
  label: string;
  initialSort?: SortingState;
  /** Fires when the focused row changes (keys, click). */
  onFocusRow?: (row: R) => void;
  /** Live data: cells whose value changes flash (needs a stable `getRowId`). */
  live?: boolean;
  getRowId?: (row: R, index: number) => string;
  /**
   * External search (DASH-UX-004): the app's top-strip search box drives the filter; the table then draws no filter
   * bar of its own. `onCount` reports (shown, total) for the strip's row count.
   */
  query?: string;
  onCount?: (shown: number, total: number) => void;
  /** No filter bar (small tables inside the detail pane). */
  bare?: boolean;
  /** Space on the focused row: app action instead of the table's own row selection (PnL: plot / unplot). */
  onToggle?: (row: R) => void;
  /** Number of the first row ("21)" — Bloomberg numbering; number + <GO> jumps to it). */
  numberBase?: number;
}

function headerText(def: ColumnDef<unknown, unknown>): string {
  return typeof def.header === "string" ? def.header : (def.id ?? "");
}

export function DataTable<R>({
  data,
  columns,
  height = 420,
  rowHeight = ROW_PX,
  onOpen,
  selected,
  filter = true,
  filterPlaceholder,
  footer,
  toolbar,
  label,
  initialSort,
  onFocusRow,
  live,
  getRowId,
  query,
  onCount,
  bare,
  onToggle,
  numberBase = 21,
}: DataTableProps<R>) {
  const [sorting, setSorting] = useState<SortingState>(initialSort ?? []);
  const [ownFilter, setGlobalFilter] = useState("");
  const external = query !== undefined;
  const globalFilter = external ? query : ownFilter;
  const [focus, setFocus] = useState<CellFocus>(NO_FOCUS);
  const [sizing, setSizing] = useState<ColumnSizingState>({});
  const [picked, setPicked] = useState<Set<string>>(() => new Set());
  const scrollRef = useRef<HTMLDivElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const filterRef = useRef<HTMLInputElement>(null);
  const tracker = useRef<ChangeTracker | null>(null);
  if (live && !tracker.current) tracker.current = new ChangeTracker();
  const id = useId();
  const fill = height === "fill";

  const table = useReactTable({
    data,
    columns,
    state: { sorting, globalFilter, columnSizing: sizing },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    onColumnSizingChange: setSizing,
    enableMultiSort: false,
    enableSortingRemoval: false,
    enableColumnResizing: true,
    columnResizeMode: "onChange",
    getRowId,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    globalFilterFn: (row, _col, value: string) => rowMatches(row.getAllCells().map((c) => cellText(c.getValue())), String(value)),
  });
  const rows = table.getRowModel().rows;
  const leaves = table.getVisibleLeafColumns();

  // Column widths measured from the header and a sample of the data, until the user drags an edge.
  const estimated = useMemo(() => {
    const sample = data.slice(0, 200);
    const width: Record<string, number> = {};
    const numeric: Record<string, boolean> = {};
    for (const c of leaves) {
      const acc = c.accessorFn;
      const vals = acc ? sample.map((r, i) => acc(r, i)) : [];
      width[c.id] = (c.columnDef.meta as ColMeta | undefined)?.width ?? estimateWidth(headerText(c.columnDef as ColumnDef<unknown, unknown>), vals.map(cellText));
      const present = vals.filter((v) => v !== null && v !== undefined);
      numeric[c.id] = present.length > 0 && present.every((v) => typeof v === "number");
    }
    return { width, numeric };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, columns]);
  const widthOf = (colId: string) => sizing[colId] ?? estimated.width[colId] ?? 120;
  /** Numbers right-aligned unless a column says otherwise. */
  const alignOf = (colId: string, meta: ColMeta | undefined) => meta?.align ?? (estimated.numeric[colId] ? "right" : undefined);
  const numW = Math.max(36, 8 * String(numberBase + data.length).length + 18);
  const totalW = numW + leaves.reduce((a, c) => a + widthOf(c.id), 0);

  const virt = useVirtualizer({
    count: rows.length,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => rowHeight,
    overscan: 10,
    scrollPaddingStart: HEAD_PX * columns.reduce((d, c) => Math.max(d, "columns" in c && c.columns ? 2 : 1), 1),
    initialRect: { width: 800, height: fill ? 600 : height }, // jsdom / first paint
  });

  const f = clampFocus(focus, rows.length, leaves.length);
  const page = rowsPerPage((scrollRef.current?.clientHeight ?? (fill ? 600 : (height as number))) - HEAD_PX * table.getHeaderGroups().length, rowHeight);

  const ctl = useMemo(
    () => ({
      id,
      el: () => rootRef.current,
      nav: (a: NavAction) => {
        const next = moveFocus(f, a, rows.length, leaves.length, page);
        if (next.row < 0) return;
        setFocus(next);
        virt.scrollToIndex(next.row, { align: "auto" });
        if (next.row !== f.row) onFocusRow?.(rows[next.row].original);
        // keep the focused cell horizontally in view
        const sc = scrollRef.current;
        const td = sc?.querySelector<HTMLElement>(`tr[data-index="${next.row}"] td:nth-child(${next.col + 2})`);
        td?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
      },
      open: () => {
        if (f.row >= 0 && rows[f.row]) onOpen?.(rows[f.row].original);
      },
      sortFocused: () => {
        const c = leaves[f.col];
        if (c?.getCanSort()) setSorting((s) => nextSort(s, c.id));
      },
      toggle: () => {
        const r = rows[f.row];
        if (!r) return;
        if (onToggle) return onToggle(r.original);
        setPicked((p) => {
          const n = new Set(p);
          if (n.has(r.id)) n.delete(r.id);
          else n.add(r.id);
          return n;
        });
      },
      cellText: () => {
        const r = rows[f.row];
        const c = r ? leaves[Math.max(0, f.col)] : undefined;
        return r && c ? cellText(r.getValue(c.id)) : null;
      },
      raw: () => rows[f.row]?.original,
      focusIndex: (i: number) => {
        if (i < 0 || i >= rows.length) return;
        setFocus({ row: i, col: Math.max(0, f.col) });
        virt.scrollToIndex(i, { align: "auto" });
        onFocusRow?.(rows[i].original);
      },
      csv: () => {
        const q = (x: string) => (/[",\n]/.test(x) ? `"${x.replace(/"/g, '""')}"` : x);
        const head = leaves.map((c) => q(headerText(c.columnDef as ColumnDef<unknown, unknown>)));
        const raw = (v: unknown) => (typeof v === "number" ? String(v) : cellText(v));
        const body = rows.map((r) => leaves.map((c) => q(raw(r.getValue(c.id)))).join(","));
        return [head.join(","), ...body].join("\n");
      },
      status: () => ({
        label,
        row: f.row,
        rows: rows.length,
        total: data.length,
        col: f.row >= 0 && leaves[f.col] ? headerText(leaves[f.col].columnDef as ColumnDef<unknown, unknown>) : null,
        picked: picked.size,
      }),
    }),
    [id, rows, leaves, f, page, virt, onOpen, onFocusRow, onToggle, label, data.length, picked],
  );
  const reg = useRegisterRows(ctl);

  useEffect(() => {
    setFocus(NO_FOCUS);
  }, [globalFilter, data.length]);
  useEffect(() => {
    onCount?.(rows.length, data.length);
  }, [onCount, rows.length, data.length]);

  const items = virt.getVirtualItems();
  const totalH = virt.getTotalSize();
  const headerGroups = table.getHeaderGroups();
  const headH = headerGroups.length * HEAD_PX;
  const padTop = items.length ? items[0].start : 0;
  const padBottom = items.length ? totalH - items[items.length - 1].end : 0;
  const sortCol = sorting[0] ? leaves.find((c) => c.id === sorting[0].id) : undefined;

  return (
    <div
      ref={rootRef}
      className={`min-w-0 ${fill ? "flex flex-col flex-1 min-h-0" : ""}`}
      onPointerDown={() => reg?.activate(id)}
      onFocusCapture={() => reg?.activate(id)}
      data-table={label}
    >
      {!external && !bare && <div className="prt-filter">
        <input
          ref={filterRef}
          data-filter
          className={`ctl ${filter ? "w-52" : "w-28"}`}
          placeholder={filterPlaceholder ?? `filter ${label}  /`}
          value={globalFilter}
          onChange={(e) => setGlobalFilter(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              e.preventDefault();
              if (globalFilter) setGlobalFilter("");
              else (e.target as HTMLInputElement).blur();
            }
            if (e.key === "ArrowDown" || e.key === "Enter") {
              e.preventDefault();
              (e.target as HTMLInputElement).blur();
              scrollRef.current?.focus({ preventScroll: true });
              ctl.nav("down");
            }
          }}
          aria-label={`Filter ${label}`}
        />
        {toolbar}
        <span className="text-muted ml-auto tnum whitespace-nowrap" data-rowcount>
          {rows.length === data.length ? `${rows.length.toLocaleString()} rows` : `${rows.length.toLocaleString()} / ${data.length.toLocaleString()} rows`}
          {sortCol ? ` · by ${headerText(sortCol.columnDef as ColumnDef<unknown, unknown>)} ${sorting[0].desc ? "▼" : "▲"}` : ""}
          {f.row >= 0 ? ` · row ${(f.row + 1).toLocaleString()}` : ""}
          {picked.size ? ` · ${picked.size} picked` : ""}
        </span>
      </div>}
      <div
        ref={scrollRef}
        className={`prt-scroll overflow-auto bg-surface outline-none ${fill ? "flex-1 min-h-0" : ""}`}
        style={{ ...(fill ? {} : { maxHeight: (height as number) + headH + 1 }), ["--hh" as string]: `${headH}px`, ["--rh" as string]: `${rowHeight}px` }}
        tabIndex={0}
        aria-label={`${label} table, ${rows.length} rows`}
      >
        <table className="prt" aria-label={label} aria-rowcount={rows.length} style={{ width: totalW, minWidth: "100%" }}>
          <colgroup>
            <col style={{ width: numW }} />
            {leaves.map((c) => (
              <col key={c.id} style={{ width: widthOf(c.id) }} />
            ))}
          </colgroup>
          <thead className="sticky top-0 z-10">
            {headerGroups.map((hg, level) => (
              <tr key={hg.id}>
                <th scope="col" className="num" style={{ height: HEAD_PX }} aria-label="row number">
                  {level === headerGroups.length - 1 ? "#" : ""}
                </th>
                {hg.headers.map((h) => {
                  const isGroup = h.subHeaders.length > 0 && !h.isPlaceholder;
                  const sorted = h.column.getIsSorted();
                  const meta = h.column.columnDef.meta as ColMeta | undefined;
                  const leaf = !isGroup && !h.isPlaceholder;
                  const canSort = leaf && h.column.getCanSort();
                  const lastLevel = level === headerGroups.length - 1;
                  return (
                    <th
                      key={h.id}
                      colSpan={h.colSpan}
                      scope="col"
                      style={{ height: HEAD_PX, ...(!lastLevel && h.isPlaceholder ? { borderBottomColor: "transparent" } : {}) }}
                      className={`${isGroup ? "group" : ""} ${leaf && alignOf(h.column.id, meta) === "right" ? "text-right" : ""} ${canSort ? "cursor-pointer" : ""}`}
                      onClick={canSort ? () => setSorting((s) => nextSort(s, h.column.id)) : undefined}
                      aria-sort={leaf ? (sorted === "asc" ? "ascending" : sorted === "desc" ? "descending" : "none") : undefined}
                      data-col={leaf ? h.column.id : undefined}
                    >
                      {h.isPlaceholder ? null : flexRender(h.column.columnDef.header, h.getContext())}
                      {sorted && leaf ? <span aria-hidden>{sorted === "asc" ? " ▲" : " ▼"}</span> : null}
                      {leaf && lastLevel && (
                        <span
                          className="resizer"
                          role="separator"
                          aria-label={`resize ${h.column.id}`}
                          data-active={h.column.getIsResizing()}
                          onClick={(e) => e.stopPropagation()}
                          onDoubleClick={(e) => {
                            e.stopPropagation();
                            setSizing((s) => {
                              const n = { ...s };
                              delete n[h.column.id];
                              return n;
                            });
                          }}
                          onMouseDown={(e) => {
                            // seed the column size with the measured width before tanstack starts the drag
                            if (sizing[h.column.id] === undefined) setSizing((s) => ({ ...s, [h.column.id]: widthOf(h.column.id) }));
                            h.getResizeHandler()(e);
                          }}
                          onTouchStart={h.getResizeHandler()}
                        />
                      )}
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          <tbody>
            {padTop > 0 && (
              <tr aria-hidden>
                <td colSpan={leaves.length + 1} style={{ height: padTop, padding: 0, border: 0 }} />
              </tr>
            )}
            {items.map((vi) => {
              const row = rows[vi.index];
              const isFocus = vi.index === f.row;
              const isSel = selected?.(row.original) ?? false;
              const isPicked = picked.has(row.id);
              return (
                <tr
                  key={row.id}
                  data-index={vi.index}
                  className={`r ${onOpen ? "cursor-pointer" : ""}`}
                  aria-selected={isFocus || isSel}
                  data-focused={isFocus || undefined}
                  data-selected={isSel || undefined}
                  data-picked={isPicked || undefined}
                  style={{ height: rowHeight }}
                  onDoubleClick={() => onOpen?.(row.original)}
                >
                  <td className="num" data-num>{numberBase + vi.index})</td>
                  {row.getVisibleCells().map((c, ci) => {
                    const meta = c.column.columnDef.meta as ColMeta | undefined;
                    const n = live && tracker.current ? tracker.current.observe(`${row.id}\u0000${c.column.id}`, c.getValue()) : 0;
                    const cellFocus = isFocus && ci === f.col;
                    const v = meta?.signed ? c.getValue() : null;
                    const sign = typeof v === "number" && v !== 0 ? (v > 0 ? "up" : "down") : undefined;
                    return (
                      <td
                        key={`${c.id}:${n}`}
                        className={`${alignOf(c.column.id, meta) === "right" ? "text-right" : ""} ${meta?.mono ? "font-mono text-[12px]" : ""} ${n > 0 ? "flash" : ""}`}
                        data-focused={cellFocus || undefined}
                        data-sign={sign}
                        data-flash={n > 0 ? n : undefined}
                        onClick={() => {
                          reg?.activate(id);
                          setFocus({ row: vi.index, col: ci });
                          if (vi.index !== f.row) onFocusRow?.(row.original);
                        }}
                      >
                        {c.column.columnDef.cell ? flexRender(c.column.columnDef.cell, c.getContext()) : cellText(c.getValue())}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
            {padBottom > 0 && (
              <tr aria-hidden>
                <td colSpan={leaves.length + 1} style={{ height: padBottom, padding: 0, border: 0 }} />
              </tr>
            )}
            {rows.length === 0 && (
              <tr>
                <td colSpan={leaves.length + 1} className="px-2 py-1 text-muted" data-state="empty">
                  {globalFilter ? "No rows match the filter." : "No rows."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {footer && <div className="text-muted px-1 leading-[16px] border-t border-line bg-surface">{footer}</div>}
    </div>
  );
}

/** Columns for generic row objects (artifacts, OMS rows): one column per key, numbers right-aligned. */
export function columnsFromKeys<R extends Record<string, unknown>>(keys: string[], sample?: R): ColumnDef<R, unknown>[] {
  return keys.map((k) => ({
    id: k,
    header: k,
    accessorFn: (r: R) => r[k],
    cell: (c) => cellText(c.getValue()),
    meta: { align: typeof sample?.[k] === "number" ? "right" : undefined },
  }));
}

/** Rows given as arrays + a column list (as_of results) → objects for DataTable. */
export function rowsToObjects(columns: string[], rows: unknown[][]): Record<string, unknown>[] {
  return rows.map((r) => Object.fromEntries(columns.map((c, i) => [c, r[i]])));
}
