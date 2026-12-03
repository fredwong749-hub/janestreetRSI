/**
 * One app = one job = one table (DASH-UX-004, after Jane Street's ts_gui picture, R-Peer-005).
 *
 *   ┌ strip (28 px): app name · views · [ wide search box ] · tools · row count · ? help  Enter detail  Esc close ┐
 *   │ PRIMARY region: one table (or one chart with its table)          │ DETAIL region (Enter; ≤ 40 %; Esc)     │
 *   └──────────────────────────────────────────────────────────────────┴─────────────────────────────────────────┘
 *
 * The detail pane is the ONLY second region; there are no pane grids. Regions carry `data-region` so a test asserts
 * that no route renders more than two of them.
 */
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { APP_BY_ID } from "../apps/registry";
import { useRowFocusRegistry } from "../lib/rowFocus";
import { ACTION_BASE, DETAIL_TAB_BASE, ROW_BASE, TAB_BASE } from "../lib/command";
import { useMeta } from "../lib/meta";
import { useAppKeys, useEscape, useShell, type Fact } from "../lib/shell";
import { SplitPane } from "./SplitPane";

export interface AppSearch {
  q: string;
  setQ: (q: string) => void;
  shown: number | null;
  total: number | null;
  /** Spread into the primary DataTable: external query + count report + fill. */
  table: { query: string; onCount: (shown: number, total: number) => void; height: "fill" };
}

/** Search-box state of an app and the row count its primary table reports. */
export function useAppSearch(initial = ""): AppSearch {
  const [q, setQ] = useState(initial);
  const [count, setCount] = useState<[number, number] | null>(null);
  const onCount = useCallback((s: number, t: number) => setCount((c) => (c && c[0] === s && c[1] === t ? c : [s, t])), []);
  return useMemo(() => ({ q, setQ, shown: count?.[0] ?? null, total: count?.[1] ?? null, table: { query: q, onCount, height: "fill" as const } }), [q, count, onCount]);
}

export function countText(shown: number | null, total: number | null, noun = "rows"): string {
  if (total === null || shown === null) return "…";
  return shown === total ? `${total.toLocaleString()} ${noun}` : `${shown.toLocaleString()} / ${total.toLocaleString()} ${noun}`;
}

export interface Detail {
  title: ReactNode;
  right?: ReactNode;
  body: ReactNode;
}

export interface AppAction {
  label: string;
  run: () => void;
  disabled?: boolean;
}

export interface AppFrameProps {
  /** App id (src/apps/registry.ts). */
  app: string;
  search: AppSearch | { q: string; setQ: (q: string) => void };
  placeholder?: string;
  /** Row count text; default from the primary table's report. */
  count?: ReactNode;
  /** Table views of the ONE primary table: numbered tabs 11) 12) … (never side by side). `v` cycles them. */
  views?: { key: string; label: string }[];
  view?: string;
  onView?: (k: string) => void;
  /** Small controls in the strip (yellow selects). */
  tools?: ReactNode;
  /** The app's own numbered actions on the red function bar, after 1) Detail 2) Export CSV [3) Table/Chart]. */
  actions?: AppAction[];
  detail?: Detail | null;
  onClose?: () => void;
  /** App keys beyond `v` (e.g. `n` new order, `i` info). */
  keys?: Record<string, () => void>;
  fact?: Fact | null;
  children: ReactNode;
}

/** The ONE amber honesty line under the function bar: the standing facts + this app's own. */
function HonestyLine({ fact }: { fact: Fact | null }) {
  const { overviewData: o } = useMeta();
  const h = o?.hypotheses;
  const facts: Fact[] = [
    { label: "UNVALIDATED", text: "all PnL (Rubric D not passed)" },
    { label: "N = 0", text: h ? `${h.closed} hypotheses closed, 0 scored trials, no model past Gate 0` : "0 scored trials, no model past Gate 0" },
    { label: "SIMULATION", text: "paper OMS only (SimVenue), no live path" },
    ...(fact ? [fact] : []),
  ];
  return (
    <div className="bb-honesty" role="note" aria-label={facts.map((f) => f.label).join(" · ")} data-banner>
      {facts.map((f) => (
        <span key={f.label}>
          <b>{f.label}</b> {f.text}
        </span>
      ))}
    </div>
  );
}

function downloadCsv(name: string, text: string) {
  try {
    const url = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `${name}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch {
    /* jsdom / no Blob URL: the toast still reports the rows */
  }
}

export function AppFrame({ app, search, placeholder, count, views, view, onView, tools, actions, detail, onClose, keys, fact, children }: AppFrameProps) {
  const def = APP_BY_ID[app];
  const label = def?.label ?? app;
  const primaryRef = useRef<HTMLElement>(null);
  const rows = useRowFocusRegistry();
  const shell = useShell();
  useEscape(onClose, !!detail);
  const cycle = useCallback(() => {
    if (!views?.length || !onView) return;
    const i = views.findIndex((v) => v.key === view);
    onView(views[(i + 1) % views.length].key);
  }, [views, view, onView]);
  useAppKeys({ ...(views?.length ? { v: cycle } : {}), ...(keys ?? {}) });

  /** The primary table's controller (the one whose element sits in the primary region). */
  const primaryTable = useCallback(() => rows?.list().find((c) => { const el = c.el(); return !!el && !!primaryRef.current?.contains(el); }) ?? null, [rows]);
  const toRows = () => {
    const sc = primaryRef.current?.querySelector<HTMLElement>(".prt-scroll");
    if (!sc) return;
    sc.focus({ preventScroll: true });
    rows?.active()?.nav("down");
  };
  const all: AppAction[] = [
    { label: "Detail", run: () => primaryTable()?.open() },
    {
      label: "Export CSV",
      run: () => {
        const t = primaryTable();
        if (!t?.csv) return;
        const text = t.csv();
        downloadCsv(`${def?.mn ?? app}-${new Date().toISOString().slice(0, 10)}`, text);
        shell.setToast(`exported ${Math.max(0, text.split("\n").length - 1)} rows to CSV`);
      },
    },
    ...(views && views.length > 1 ? [{ label: views.some((v) => v.key === "chart") ? "Table/Chart" : "Next view", run: cycle }] : []),
    ...(actions ?? []),
  ];
  const ref = useRef({ all, views, onView, primaryTable });
  ref.current = { all, views, onView, primaryTable };
  const { setJump } = shell;
  useEffect(() => {
    setJump((n) => {
      const r = ref.current;
      if (n >= ACTION_BASE && n < TAB_BASE) {
        const a = r.all[n - ACTION_BASE];
        if (!a || a.disabled) return false;
        a.run();
        return true;
      }
      if (n >= TAB_BASE && n < ROW_BASE) {
        const v = r.views?.[n - TAB_BASE];
        if (!v || !r.onView) return false;
        r.onView(v.key);
        return true;
      }
      const tagged = document.querySelector<HTMLElement>(`[data-jump="${n}"]`);
      if (n >= DETAIL_TAB_BASE && tagged) {
        tagged.click();
        return true;
      }
      const t = r.primaryTable();
      const st = t?.status?.();
      if (!t?.focusIndex || !st || n - ROW_BASE >= st.rows) return false;
      t.focusIndex(n - ROW_BASE);
      const sc = primaryRef.current?.querySelector<HTMLElement>(".prt-scroll");
      sc?.focus({ preventScroll: true });
      return true;
    });
    return () => setJump(null);
  }, [setJump]);
  const shownCount = count ?? ("table" in search ? countText(search.shown, search.total) : null);

  const fnbar = (
    <div className="bb-fnbar" role="toolbar" aria-label={`${label} functions`}>
      <span className="bb-fn-mn">{def?.mn ?? app}</span>
      {all.map((a, i) => (
        <button key={a.label} className="bb-fn" onClick={a.run} disabled={a.disabled} data-action={ACTION_BASE + i}>
          {ACTION_BASE + i}) {a.label}
        </button>
      ))}
      <h1 className="bb-fn-title" data-app-label>
        {label}
      </h1>
    </div>
  );

  const strip = (
    <div className="k-strip" data-strip role="toolbar" aria-label={`${label} strip`}>
      <label className="bb-label" htmlFor={`search-${app}`}>
        Search
      </label>
      <input
        id={`search-${app}`}
        data-filter
        className="k-search"
        type="search"
        placeholder={placeholder ?? "Search"}
        value={search.q}
        onChange={(e) => search.setQ(e.target.value)}
        aria-label={`Search ${label}`}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            e.preventDefault();
            if (search.q) search.setQ("");
            else (e.target as HTMLInputElement).blur();
          } else if (e.key === "ArrowDown" || e.key === "Enter") {
            e.preventDefault();
            (e.target as HTMLInputElement).blur();
            toRows();
          }
        }}
      />
      {views && views.length > 1 && (
        <div className="k-views" role="tablist" aria-label="table view">
          {views.map((v, i) => (
            <button key={v.key} role="tab" aria-selected={v.key === view} className="k-view" onClick={() => onView?.(v.key)}>
              {TAB_BASE + i}) {v.label}
            </button>
          ))}
        </div>
      )}
      {tools && <div className="k-strip-tools">{tools}</div>}
      <span className="k-strip-count tnum" data-rowcount title={typeof shownCount === "string" ? shownCount : undefined}>
        {shownCount}
      </span>
    </div>
  );

  const primary = (
    <section ref={primaryRef} className="k-region" data-region="primary" aria-label={`${label}`}>
      {children}
    </section>
  );

  return (
    <div className="k-appframe" data-app={app}>
      {fnbar}
      <HonestyLine fact={fact ?? null} />
      {strip}
      {detail ? (
        <SplitPane id={`detail.${app}`} dir="row" initial={0.64} min={0.6} max={0.85} label="resize primary / detail">
          {primary}
          <aside className="k-region k-detail" data-region="detail" tabIndex={-1} aria-label="detail">
            <div className="k-detail-head">
              <span className="k-detail-title">{detail.title}</span>
              {detail.right && <span className="k-detail-right">{detail.right}</span>}
              <button className="k-detail-close" onClick={onClose} aria-label="close detail" title="close (Esc)">
                Esc
              </button>
            </div>
            <div className="k-detail-body">{detail.body}</div>
          </aside>
        </SplitPane>
      ) : (
        primary
      )}
    </div>
  );
}

/** A labelled block inside the detail pane (one column that scrolls as a whole). */
export function DetailSection({ title, right, children }: { title: string; right?: ReactNode; children: ReactNode }) {
  return (
    <section className="k-dsec" aria-label={title}>
      <h2 className="k-dsec-title">
        <span>{title}</span>
        {right && <span className="k-dsec-right">{right}</span>}
      </h2>
      {children}
    </section>
  );
}

/**
 * Detail selection kept in the URL (`?sel=` by default) so deep links and Back work: [selected id, open, close].
 */
export function useSel(key = "sel"): [string | null, (id: string) => void, () => void] {
  const [params, setParams] = useSearchParams();
  const sel = params.get(key);
  const open = useCallback(
    (id: string) =>
      setParams(
        (p) => {
          p.set(key, id);
          return p;
        },
        { replace: true },
      ),
    [key, setParams],
  );
  const close = useCallback(
    () =>
      setParams(
        (p) => {
          p.delete(key);
          return p;
        },
        { replace: true },
      ),
    [key, setParams],
  );
  return [sel, open, close];
}
