import { useEffect, useMemo, useRef, useState } from "react";
import { NavLink, Navigate, Route, Routes, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { APPS, APP_BY_ID, FKEYS, GROUP_LABEL, appForPath } from "./apps/registry";
import { CommandLine } from "./components/CommandLine";
import { ShortcutSheet } from "./components/ShortcutSheet";
import { createKeyRouter, isTypingTarget } from "./lib/keyboard";
import { IS_MOCK, MetaProvider, useMeta } from "./lib/meta";
import { RowFocusProvider, useRowFocusRegistry } from "./lib/rowFocus";
import { ShellProvider, useShell } from "./lib/shell";
import { SimProvider } from "./lib/sim";
import { api, dataOf, prefetch } from "./api/client";
import { useApi } from "./api/useApi";
import { fmtTs } from "./lib/format";
import { Overview } from "./routes/Overview";
import { DataRaw, DataSnapshots, DataSources, DataTables, Instruments } from "./routes/Data";
import { Builds, Gaps, PipelineApp, Quarantine, Recon } from "./routes/Etl";
import { Features, HeatMapApp, Hypotheses, MlPage, Ranking, Sweeps, VolAgentPage } from "./routes/Research";
import { ConfigsPage, GatesPage, Runs } from "./routes/Backtest";
import { AuditChain, ExecModel, Lifecycle, SimFills, SimOrders, SimPositions, SimRisk } from "./routes/Execution";
import { Pnl } from "./routes/Pnl";
import { Audits, Ledger } from "./routes/Ledger";
import { Jobs } from "./routes/Jobs";
import { Agents } from "./routes/Agents";
import { Rsi } from "./routes/Rsi";

/** Regions an app may show: the primary view and the detail pane. Tab moves between them. */
function focusRegion(which: "primary" | "detail"): boolean {
  const r = document.querySelector<HTMLElement>(`[data-region="${which}"]`);
  if (!r) return false;
  const t = r.querySelector<HTMLElement>(".prt-scroll") ?? r;
  t.focus({ preventScroll: true });
  return true;
}

function KeyboardLayer({
  onHelp,
  helpOpen,
  closeOverlays,
  onPalette,
  overlayOpen,
  onRaw,
}: {
  onHelp: () => void;
  helpOpen: boolean;
  closeOverlays: () => void;
  onPalette: () => void;
  overlayOpen: boolean;
  onRaw: (v: { label: string; value: unknown }) => void;
}) {
  const nav = useNavigate();
  const rows = useRowFocusRegistry();
  const shell = useShell();
  const router = useMemo(() => createKeyRouter(), []);
  const [pending, setPending] = useState(false);
  const pendingRef = useRef(false);
  const st = useRef({ helpOpen, closeOverlays, onHelp, onPalette, overlayOpen, onRaw, shell });
  st.current = { helpOpen, closeOverlays, onHelp, onPalette, overlayOpen, onRaw, shell };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const s = st.current;
      if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        s.onPalette();
        return;
      }
      // F1 help (also ? and Ctrl+?); F2…F10 jump to the main functions (Bloomberg's colour-coded function keys)
      if (e.key === "F1" || (e.ctrlKey && (e.key === "?" || e.key === "/"))) {
        e.preventDefault();
        if (s.helpOpen) s.closeOverlays();
        else s.onHelp();
        return;
      }
      if (FKEYS[e.key]) {
        e.preventDefault();
        s.closeOverlays();
        nav(APP_BY_ID[FKEYS[e.key]].path);
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (isTypingTarget(e.target)) {
        if (e.key === "Escape") (e.target as HTMLElement).blur();
        return;
      }
      const tgt = e.target;
      // Tab: primary ↔ detail (the only two regions); without a detail pane, Tab from nowhere lands on the table
      if (e.key === "Tab" && !s.overlayOpen) {
        const inDetail = tgt instanceof Element && tgt.closest('[data-region="detail"]') !== null;
        const inPrimary = tgt instanceof Element && tgt.closest('[data-region="primary"]') !== null;
        if (document.querySelector('[data-region="detail"]')) {
          e.preventDefault();
          focusRegion(inDetail ? "primary" : "detail");
        } else if (!inPrimary && (tgt === document.body || tgt === document.documentElement)) {
          if (focusRegion("primary")) e.preventDefault();
        }
        return;
      }
      if (e.key === "Enter" && tgt instanceof Element && (tgt.tagName === "BUTTON" || tgt.tagName === "A" || tgt.getAttribute("role") === "button" || tgt.getAttribute("role") === "tab")) return;
      if (tgt instanceof Element && tgt.getAttribute("role") === "separator") return;
      if (s.overlayOpen && e.key !== "Escape" && e.key !== "?") return;
      // a digit starts a number on the command line (number + <GO> jumps to the numbered item)
      if (/^[0-9]$/.test(e.key) && !pendingRef.current) {
        e.preventDefault();
        // an app that owns digit keys (RSI: 1 / 2 / 3 switch the sub-view) gets them first
        if (s.shell.appKey(e.key)) return;
        s.shell.focusCommand(e.key);
        return;
      }
      const a = router.feed(e.key, performance.now());
      pendingRef.current = a?.type === "pending";
      setPending(a?.type === "pending");
      if (!a) {
        if (e.key.length === 1 && s.shell.appKey(e.key)) e.preventDefault();
        return;
      }
      switch (a.type) {
        case "pending":
          e.preventDefault();
          return;
        case "goto":
          e.preventDefault();
          s.closeOverlays();
          nav(a.path);
          return;
        case "palette":
          e.preventDefault();
          s.onPalette();
          return;
        case "focusFilter": {
          e.preventDefault();
          const active = rows?.active()?.el();
          const own = active?.querySelector<HTMLInputElement>("[data-filter]");
          const f = own ?? document.querySelector<HTMLInputElement>(".k-strip [data-filter]") ?? document.querySelector<HTMLInputElement>("[data-filter]");
          f?.focus();
          f?.select?.();
          return;
        }
        case "nav": {
          const c = rows?.active();
          if (c) {
            e.preventDefault();
            c.nav(a.a);
          }
          return;
        }
        case "sortFocused":
          rows?.active()?.sortFocused();
          return;
        case "open":
          rows?.active()?.open();
          return;
        case "help":
          e.preventDefault();
          if (s.helpOpen) s.closeOverlays();
          else s.onHelp();
          return;
        case "escape": {
          // Esc: close the overlay, else the detail pane, else back
          if (s.overlayOpen) s.closeOverlays();
          else if (!s.shell.popEscape()) nav(-1);
          // focus returns to the primary table
          requestAnimationFrame(() => {
            if (!document.activeElement || document.activeElement === document.body) focusRegion("primary");
          });
          return;
        }
        case "toggleRow": {
          const c = rows?.active();
          if (c?.toggle) {
            e.preventDefault();
            c.toggle();
          }
          return;
        }
        case "copyCell": {
          const t = rows?.active()?.cellText?.();
          if (t != null) {
            void navigator.clipboard?.writeText(t).catch(() => undefined);
            s.shell.setToast(`copied: ${t.length > 40 ? t.slice(0, 39) + "…" : t}`);
          }
          return;
        }
        case "rawRecord": {
          const c = rows?.active();
          const v = c?.raw?.();
          if (c && v !== undefined) s.onRaw({ label: c.status?.().label ?? "record", value: v });
          return;
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [router, nav, rows]);

  return pending ? (
    <div className="k-chord" role="status">
      <kbd>g</kbd> then {APPS.map((a) => `${a.key} ${a.mn}`).join(" · ")}
    </div>
  ) : null;
}

/** App rail: 40 px, one mnemonic per app (tooltip = label + chord), grouped by a 1-px rule. */
function Rail() {
  const loc = useLocation();
  const current = appForPath(loc.pathname)?.id;
  let last = "";
  return (
    <nav className="k-rail" aria-label="apps" style={{ width: 40 }}>
      {APPS.map((a) => {
        const sep = last !== "" && last !== a.group;
        last = a.group;
        return (
          <NavLink
            key={a.id}
            to={a.path}
            end
            title={`${a.mn} — ${a.label}: ${a.sub}  (g ${a.key})`}
            aria-label={a.label}
            data-sep={sep || undefined}
            className={a.id === current ? "active" : ""}
            aria-current={a.id === current ? "page" : undefined}
          >
            {a.mn}
          </NavLink>
        );
      })}
    </nav>
  );
}

/** Top line: the command line (yellow field, Enter = <GO>) and the context at the right (snapshot · as-of · api · jobs). */
function TopLine({ onHelp }: { onHelp: () => void }) {
  const { overviewData: o, overview, asOf } = useMeta();
  const down = overview.state === "error";
  return (
    <header className="bb-top" role="banner">
      <CommandLine onHelp={onHelp} />
      <span className="bb-ctx">
        {IS_MOCK && <b className="bb-amber">MOCK DATA</b>}
        <span title={o?.snapshot_id ?? undefined}>
          <span className="bb-amber">SNAP</span> {o?.snapshot_id ? o.snapshot_id.slice(0, 12) : "…"}
        </span>
        <span>
          <span className="bb-amber">AS OF</span> {asOf ? fmtTs(asOf.toISOString()) : "…"}
        </span>
        <span data-api={down ? "down" : "up"}>
          <span className="bb-amber">API</span> <span className={down ? "bb-down" : "bb-up"}>{down ? "DOWN" : o ? "UP" : "…"}</span>
        </span>
        <span>
          <span className="bb-amber">JOBS</span> {o?.jobs_running ?? "…"}
        </span>
      </span>
    </header>
  );
}

/** Bottom amber status line: focused item, counts, last update age, key hints. */
function StatusLine() {
  const rows = useRowFocusRegistry();
  const { asOf, overview } = useMeta();
  const { toast } = useShell();
  const [, setTick] = useState(0);
  useEffect(() => {
    const bump = () => requestAnimationFrame(() => setTick((t) => t + 1));
    const h = setInterval(() => setTick((t) => t + 1), 1000);
    window.addEventListener("keyup", bump);
    window.addEventListener("pointerup", bump);
    return () => {
      clearInterval(h);
      window.removeEventListener("keyup", bump);
      window.removeEventListener("pointerup", bump);
    };
  }, []);
  const st = rows?.active()?.status?.();
  const age = asOf ? Math.max(0, Math.round((Date.now() - asOf.getTime()) / 1000)) : null;
  return (
    <footer className="bb-status" role="status" aria-label="status line">
      {st ? (
        <span data-status-focus>
          {st.label.toUpperCase()} · {st.row >= 0 ? `${20 + st.row + 1}) row ${(st.row + 1).toLocaleString()} of ${st.rows.toLocaleString()}` : `${st.rows.toLocaleString()} rows`}
          {st.rows !== st.total ? ` (of ${st.total.toLocaleString()})` : ""}
          {st.col ? ` · ${st.col}` : ""}
          {st.picked ? ` · ${st.picked} selected` : ""}
        </span>
      ) : (
        <span>no table focused</span>
      )}
      {toast && <span className="bb-white">{toast}</span>}
      <span className="ml-auto" data-status-age>
        {overview.state === "error" ? "API DOWN · " : ""}updated {age === null ? "…" : age < 60 ? `${age}s` : `${Math.floor(age / 60)}m`} ago
      </span>
      <span>F1 help · type a function + Enter &lt;GO&gt; · N Enter jumps · j/k rows · Enter detail · Esc back</span>
    </footer>
  );
}

/** One-line scrolling event ticker of the Orca hub agents (shown only while the hub is up). */
function Ticker() {
  const [res] = useApi(api.overviewAgents, [], { pollMs: 3000 });
  const d = dataOf(res);
  if (!d?.available || d.agents.length === 0) return null;
  const items = d.agents.map((a) => `${a.name} ${a.status.toUpperCase()}${a.last_tool ? ` · ${a.last_tool}${a.last_tool_arg ? ` ${a.last_tool_arg.slice(0, 40)}` : ""}` : ""}`);
  return (
    <div className="bb-ticker" aria-label="hub ticker" role="marquee">
      <div className="bb-ticker-run">
        {[...items, ...items].map((t, i) => (
          <span key={i}>{t}</span>
        ))}
      </div>
    </div>
  );
}

/** Old tab URLs (`/etl?tab=recon`, `/execution?tab=lifecycle`) → the app. */
function TabRedirect({ base, map, fallback }: { base: string; map: Record<string, string>; fallback: React.ReactNode }) {
  const [params] = useSearchParams();
  const tab = params.get("tab");
  if (tab && map[tab]) {
    const rest = new URLSearchParams(params);
    rest.delete("tab");
    const q = rest.toString();
    return <Navigate to={`${base}/${map[tab]}${q ? `?${q}` : ""}`} replace />;
  }
  return <>{fallback}</>;
}

export function App() {
  const [help, setHelp] = useState(false);
  const [, setPalette] = useState(false);
  const [raw, setRaw] = useState<{ label: string; value: unknown } | null>(null);
  useEffect(() => {
    prefetch();
  }, []);
  const loc = useLocation();
  const app = appForPath(loc.pathname);
  const closeOverlays = () => {
    setHelp(false);
    setPalette(false);
    setRaw(null);
  };
  return (
    <MetaProvider>
      <ShellProvider>
        <RowFocusProvider>
          <SimProvider>
            <div className="flex flex-col h-full overflow-hidden" data-shell>
              <TopLine
                onHelp={() => {
                  setPalette(false);
                  setHelp(true);
                }}
              />
              <div className="flex flex-1 min-h-0">
                <Rail />
                <main className="flex-1 min-w-0 min-h-0 flex flex-col overflow-hidden" aria-label={app ? `${app.label} — ${GROUP_LABEL[app.group]}` : "app"}>
                  <Routes>
                    <Route path="/" element={<Overview />} />
                    <Route path="/data" element={<DataTables />} />
                    <Route path="/data/tables/:name" element={<DataTables />} />
                    <Route path="/data/instruments" element={<Instruments />} />
                    <Route path="/data/sources" element={<DataSources />} />
                    <Route path="/data/snapshots" element={<DataSnapshots />} />
                    <Route path="/data/raw" element={<DataRaw />} />
                    <Route path="/etl" element={<TabRedirect base="/etl" map={{ quarantine: "quarantine", gaps: "gaps", recon: "recon", builds: "builds" }} fallback={<PipelineApp />} />} />
                    <Route path="/etl/quarantine" element={<Quarantine />} />
                    <Route path="/etl/gaps" element={<Gaps />} />
                    <Route path="/etl/recon" element={<Recon />} />
                    <Route path="/etl/builds" element={<Builds />} />
                    <Route path="/research" element={<Hypotheses />} />
                    <Route path="/research/heatmap" element={<HeatMapApp />} />
                    <Route path="/research/ranking" element={<Ranking />} />
                    <Route path="/research/features" element={<Features />} />
                    <Route path="/research/ml" element={<MlPage />} />
                    <Route path="/research/volagent" element={<VolAgentPage />} />
                    <Route path="/research/sweeps" element={<Sweeps />} />
                    <Route path="/research/:id" element={<Hypotheses />} />
                    <Route path="/backtest" element={<Navigate to="/backtest/runs" replace />} />
                    <Route path="/backtest/runs" element={<Runs />} />
                    <Route path="/backtest/runs/:id" element={<Runs />} />
                    <Route path="/backtest/gates" element={<GatesPage />} />
                    <Route path="/backtest/configs" element={<ConfigsPage />} />
                    <Route path="/execution" element={<TabRedirect base="/execution" map={{ lifecycle: "lifecycle", model: "model", algos: "model", risk: "risk", sim: "orders" }} fallback={<Navigate to="/execution/orders" replace />} />} />
                    <Route path="/execution/orders" element={<SimOrders />} />
                    <Route path="/execution/fills" element={<SimFills />} />
                    <Route path="/execution/positions" element={<SimPositions />} />
                    <Route path="/execution/risk" element={<SimRisk />} />
                    <Route path="/execution/audit" element={<AuditChain />} />
                    <Route path="/execution/lifecycle" element={<Lifecycle />} />
                    <Route path="/execution/model" element={<ExecModel />} />
                    <Route path="/pnl" element={<Pnl />} />
                    <Route path="/ledger" element={<Ledger />} />
                    <Route path="/ledger/audits" element={<Audits />} />
                    <Route path="/jobs" element={<Jobs />} />
                    <Route path="/jobs/:id" element={<Jobs />} />
                    <Route path="/agents" element={<Agents />} />
                    <Route path="/rsi" element={<Rsi />} />
                    <Route path="/rsi/:view" element={<Rsi />} />
                    <Route path="*" element={<div className="p-2">No such app. Press <kbd>:</kbd> to search or <kbd>?</kbd> for help.</div>} />
                  </Routes>
                </main>
              </div>
              <StatusLine />
              <Ticker />
            </div>
            <KeyboardLayer
              onHelp={() => {
                setPalette(false);
                setHelp(true);
              }}
              helpOpen={help}
              closeOverlays={closeOverlays}
              onPalette={() => {
                setHelp(false);
                document.getElementById("cmdline")?.focus();
              }}
              overlayOpen={help || raw !== null}
              onRaw={setRaw}
            />
            {raw && (
              <div className="k-overlay" onClick={() => setRaw(null)}>
                <div role="dialog" aria-label="raw record" className="k-dialog w-[760px] max-h-[80vh]" onClick={(e) => e.stopPropagation()}>
                  <div className="k-detail-head">
                    <span className="k-detail-title">raw record · {raw.label}</span>
                    <span className="k-detail-right">Esc closes</span>
                  </div>
                  <pre className="k-detail-body font-mono text-[12px] m-0 p-2 whitespace-pre">{JSON.stringify(raw.value, null, 2)}</pre>
                </div>
              </div>
            )}
            {help && <ShortcutSheet app={app} onClose={() => setHelp(false)} />}
          </SimProvider>
        </RowFocusProvider>
      </ShellProvider>
    </MetaProvider>
  );
}
