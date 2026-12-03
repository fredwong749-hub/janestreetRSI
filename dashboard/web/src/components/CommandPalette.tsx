/**
 * Command palette (`:` or Ctrl-K): a Bonsai-style query box with typeahead over pages, tables, instruments
 * (server search on each table's existing instruments endpoint), hypotheses, runs and ledger seqs.
 * ↑/↓ (or Ctrl-N / Ctrl-P) move, Enter navigates, Esc closes.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useTheme } from "../theme/theme";
import { ACTIONS, APP_COMMANDS, ledgerSeqCommand, rankCommands, type CommandItem } from "../lib/commands";

/** Session cache of the static-ish sources (tables, hypotheses, runs), loaded on first open. */
let cache: Promise<CommandItem[]> | null = null;

export function loadSources(): Promise<CommandItem[]> {
  if (cache) return cache;
  const safe = <T,>(p: Promise<T>, f: (t: T) => CommandItem[]) => p.then(f, () => [] as CommandItem[]);
  cache = Promise.all([
    safe(api.tables(), (ts) => ts.map((t) => ({ kind: "table" as const, label: t.name, sub: `${t.rows.toLocaleString()} rows · ${t.instruments.toLocaleString()} instruments`, path: `/data/tables/${encodeURIComponent(t.name)}` }))),
    safe(api.hypotheses(), (hs) => hs.map((h) => ({ kind: "hypothesis" as const, label: h.id, sub: `${h.family} · ${h.status} · ${h.title}`, path: `/research/${encodeURIComponent(h.id)}` }))),
    safe(api.runs({ limit: 500 }), (p) => p.items.map((r) => ({ kind: "run" as const, label: r.run_id, sub: `${r.label} · ${r.state} · seed ${r.seed}`, path: `/backtest/runs/${encodeURIComponent(r.run_id)}` }))),
  ]).then((xs) => xs.flat());
  // retry on next open if everything failed (API down)
  void cache.then((xs) => {
    if (!xs.length) cache = null;
  });
  return cache;
}

/** Test hook: forget the cached sources. */
export function resetPaletteCache() {
  cache = null;
}

export function CommandPalette({ onClose }: { onClose: () => void }) {
  const nav = useNavigate();
  const { toggle } = useTheme();
  const [q, setQ] = useState("");
  const [sources, setSources] = useState<CommandItem[]>([]);
  const [instruments, setInstruments] = useState<CommandItem[]>([]);
  const [sel, setSel] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLUListElement>(null);

  useEffect(() => {
    let live = true;
    void loadSources().then((xs) => live && setSources(xs));
    return () => {
      live = false;
    };
  }, []);

  // instruments: server search over every table's instruments endpoint, debounced, ≥ 2 characters
  useEffect(() => {
    const term = q.trim();
    if (term.length < 2 || /\s/.test(term)) {
      setInstruments([]);
      return;
    }
    let live = true;
    const t = setTimeout(() => {
      const tables = sources.filter((s) => s.kind === "table").map((s) => s.label);
      void Promise.all(
        tables.map((name) =>
          api.tableInstruments(name, { q: term, limit: 5 }).then(
            (p) => p.items.map((r) => ({ kind: "instrument" as const, label: r.instrument_id, sub: `${name} · ${r.rows.toLocaleString()} rows`, path: `/data/instruments?table=${encodeURIComponent(name)}&sel=${encodeURIComponent(r.instrument_id)}` })),
            () => [] as CommandItem[],
          ),
        ),
      ).then((xs) => live && setInstruments(xs.flat()));
    }, 180);
    return () => {
      live = false;
      clearTimeout(t);
    };
  }, [q, sources]);

  const results = useMemo(() => {
    const seq = ledgerSeqCommand(q);
    const ranked = rankCommands(q, [...APP_COMMANDS, ...ACTIONS, ...sources, ...instruments], 60);
    return seq ? [seq, ...ranked] : ranked;
  }, [q, sources, instruments]);

  useEffect(() => setSel(0), [q]);
  useEffect(() => {
    list.current?.querySelector<HTMLElement>(`[data-i="${sel}"]`)?.scrollIntoView?.({ block: "nearest" });
  }, [sel]);

  const go = (it: CommandItem | undefined) => {
    if (!it) return;
    onClose();
    if (it.path === "?theme=toggle") toggle();
    else nav(it.path);
  };

  return (
    <div className="k-overlay" onMouseDown={onClose} role="dialog" aria-modal="true" aria-label="command palette">
      <div className="k-dialog w-[640px] max-w-[95vw]" onMouseDown={(e) => e.stopPropagation()}>
        <div className="k-detail-head">
          <span className="k-detail-title">switch app — apps · actions · tables · instruments · hypotheses · runs · ledger seq</span>
          <span className="k-detail-right">
            <kbd>↑↓</kbd> <kbd>Enter</kbd> <kbd>Esc</kbd>
          </span>
        </div>
        <input
          ref={input}
          autoFocus
          className="k-search !w-full !max-w-none !h-[34px] !text-[16px] !border-0 !border-b"
          placeholder="type an app or a thing…  e.g. orders, heat, F3-0, VX, toy, 120"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          aria-label="command"
          aria-controls="palette-list"
          aria-activedescendant={results[sel] ? `palette-${sel}` : undefined}
          onKeyDown={(e) => {
            const down = e.key === "ArrowDown" || (e.ctrlKey && e.key === "n");
            const up = e.key === "ArrowUp" || (e.ctrlKey && e.key === "p");
            if (down || up) {
              e.preventDefault();
              setSel((s) => Math.max(0, Math.min(results.length - 1, s + (down ? 1 : -1))));
            } else if (e.key === "Enter") {
              e.preventDefault();
              go(results[sel]);
            } else if (e.key === "Escape") {
              e.preventDefault();
              e.stopPropagation();
              onClose();
            }
          }}
        />
        <ul id="palette-list" ref={list} role="listbox" className="max-h-[420px] overflow-auto m-0 p-0 list-none" aria-label="results">
          {results.length === 0 && <li className="px-2 py-1 text-muted">No match.</li>}
          {results.map((it, i) => (
            <li
              key={`${it.kind}:${it.path}`}
              id={`palette-${i}`}
              data-i={i}
              role="option"
              aria-selected={i === sel}
              className="flex items-center gap-2 px-2 h-[28px] cursor-pointer border-b border-line whitespace-nowrap"
              style={i === sel ? { background: "var(--tbl-focus-row)", color: "var(--tbl-focus-fg)" } : i % 2 ? { background: "var(--tbl-even)" } : undefined}
              onMouseEnter={() => setSel(i)}
              onClick={() => go(it)}
            >
              <span className="text-[10px] uppercase font-bold text-muted w-[72px] flex-none">{it.kind}</span>
              <span className="font-semibold">{it.label}</span>
              {it.sub && <span className="text-muted truncate min-w-0">{it.sub}</span>}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
