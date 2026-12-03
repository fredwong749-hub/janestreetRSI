/**
 * The command line at the very top of every screen (Bloomberg `<GO>` grammar, R-Peer-006): a yellow field where a
 * typed mnemonic + Enter runs a function (`HYPO F3-000012`, `LDGR 185`, `DATA bars_1m`), a typed NUMBER + Enter jumps
 * to the numbered action / tab / row of the current app, `HELP` opens the help. The old command palette is its
 * autocomplete dropdown: mnemonics first, then actions, tables, hypotheses, runs, instruments (server search).
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { APPS, GROUP_LABEL } from "../apps/registry";
import { parseCommand } from "../lib/command";
import { ACTIONS, ledgerSeqCommand, rankCommands, type CommandItem } from "../lib/commands";
import { useShell } from "../lib/shell";
import { loadSources } from "./CommandPalette";

/** One autocomplete entry per app: the mnemonic is the label (typed prefixes rank it first). */
export const MNEMONIC_ITEMS: CommandItem[] = APPS.map((a) => ({ kind: "app", label: a.mn, sub: `${a.label}${a.args ? ` ${a.args}` : ""} · ${GROUP_LABEL[a.group]} · ${a.sub}`, path: a.path }));

export function CommandLine({ onHelp }: { onHelp: () => void }) {
  const nav = useNavigate();
  const shell = useShell();
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [sel, setSel] = useState(-1);
  const [msg, setMsg] = useState<string | null>(null);
  const [sources, setSources] = useState<CommandItem[]>([]);
  const [instruments, setInstruments] = useState<CommandItem[]>([]);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    shell.setCommandFocus((initial) => {
      if (initial !== undefined) setQ(initial);
      setOpen(true);
      input.current?.focus();
    });
    return () => shell.setCommandFocus(null);
  }, [shell]);

  useEffect(() => {
    if (!open) return;
    let live = true;
    void loadSources().then((xs) => live && setSources(xs));
    return () => {
      live = false;
    };
  }, [open]);

  // instruments: server search on each table's instruments endpoint (≥ 2 characters, one token, not a mnemonic)
  useEffect(() => {
    const term = q.trim();
    if (term.length < 2 || /\s/.test(term) || /^\d+$/.test(term)) {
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
    const t = q.trim();
    if (/^\d+$/.test(t)) {
      const seq = ledgerSeqCommand(t);
      return seq ? [{ ...seq, label: `LDGR ${t}`, sub: `ledger seq ${t} (Enter alone jumps to item ${t}) of this screen)` }] : [];
    }
    return rankCommands(t, [...MNEMONIC_ITEMS, ...ACTIONS, ...sources, ...instruments], 40);
  }, [q, sources, instruments]);

  useEffect(() => setSel(-1), [q]);

  const close = () => {
    setOpen(false);
    setQ("");
    setSel(-1);
    input.current?.blur();
  };
  const goItem = (it: CommandItem) => {
    close();
    if (it.path !== "?theme=toggle") nav(it.path);
  };
  const run = () => {
    if (sel >= 0 && results[sel]) return goItem(results[sel]);
    const c = parseCommand(q);
    if (c.type === "go") {
      close();
      nav(c.path);
    } else if (c.type === "help") {
      close();
      onHelp();
    } else if (c.type === "number") {
      const ok = shell.jump(c.n);
      close();
      setMsg(ok ? null : `no item ${c.n}) on this screen`);
    } else if (results[0]) goItem(results[0]);
    else setMsg(`unknown function: ${q.trim()}`);
  };
  useEffect(() => {
    if (!msg) return;
    const t = setTimeout(() => setMsg(null), 2500);
    return () => clearTimeout(t);
  }, [msg]);

  return (
    <div className="bb-cmd" role="search">
      <input
        ref={input}
        id="cmdline"
        className="bb-cmd-input"
        value={q}
        placeholder="type a function, e.g. HYPO · RUNS · LDGR 185 · DATA bars_1m · HELP — Enter = <GO>"
        aria-label="command"
        role="combobox"
        aria-expanded={open}
        aria-controls="cmd-list"
        aria-activedescendant={sel >= 0 ? `cmd-${sel}` : undefined}
        autoComplete="off"
        spellCheck={false}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 120)}
        onChange={(e) => (setQ(e.target.value), setOpen(true))}
        onKeyDown={(e) => {
          const down = e.key === "ArrowDown" || (e.ctrlKey && e.key === "n");
          const up = e.key === "ArrowUp" || (e.ctrlKey && e.key === "p");
          if (down || up) {
            e.preventDefault();
            setSel((s) => Math.max(-1, Math.min(results.length - 1, s + (down ? 1 : -1))));
          } else if (e.key === "Enter") {
            e.preventDefault();
            run();
          } else if (e.key === "Escape") {
            e.preventDefault();
            e.stopPropagation();
            close();
          }
        }}
      />
      <span className="bb-go">&lt;GO&gt;</span>
      {msg && (
        <span className="bb-cmd-msg" role="alert">
          {msg}
        </span>
      )}
      {open && results.length > 0 && (
        <ul id="cmd-list" role="listbox" aria-label="results" className="bb-cmd-list">
          {results.map((it, i) => (
            <li
              key={`${it.kind}:${it.path}:${it.label}`}
              id={`cmd-${i}`}
              role="option"
              aria-selected={i === sel}
              onMouseDown={(e) => e.preventDefault()}
              onMouseEnter={() => setSel(i)}
              onClick={() => goItem(it)}
            >
              <span className="bb-cmd-kind">{it.kind}</span>
              <span className="bb-cmd-label">{it.label}</span>
              {it.sub && <span className="bb-cmd-sub">{it.sub}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
