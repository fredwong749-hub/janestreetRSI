/**
 * Command palette data + ranking (Bonsai `query_box` typeahead): pages, tables, instruments, hypotheses, runs,
 * ledger seqs. Pure (no React / fetch) so the ranking is unit-tested.
 */

import { APPS, GROUP_LABEL } from "../apps/registry";

export type CommandKind = "app" | "action" | "table" | "instrument" | "hypothesis" | "run" | "ledger";

export interface CommandItem {
  kind: CommandKind;
  label: string;
  sub?: string;
  path: string;
}

export const KIND_ORDER: CommandKind[] = ["app", "action", "table", "hypothesis", "run", "instrument", "ledger"];

/** The palette lists APPS (DASH-UX-004), not pages: one entry per app of the registry. */
export const APP_COMMANDS: CommandItem[] = APPS.map((a) => ({ kind: "app", label: a.label, sub: `${GROUP_LABEL[a.group]} · ${a.sub} · g ${a.key}`, path: a.path }));
/** Kept for older imports. */
export const PAGES = APP_COMMANDS;

/** Actions: an app route + query flag the app acts on (open the launcher, create a session, verify the chain). */
export const ACTIONS: CommandItem[] = [
  { kind: "action", label: "launch run", sub: "Runs · launch form in the detail pane", path: "/backtest/runs?launch=1" },
  { kind: "action", label: "new sim session", sub: "Sim orders · create a SimVenue session", path: "/execution/orders?new=1" },
  { kind: "action", label: "new order", sub: "Sim orders · order ticket in the detail pane", path: "/execution/orders?ticket=1" },
  { kind: "action", label: "verify ledger chain", sub: "Ledger · hash-chain verification", path: "/ledger?verify=1" },
  { kind: "action", label: "toggle theme", sub: "Kado dark / light (t)", path: "?theme=toggle" },
];

const BOUNDARY = /[\s._\-/:·()]/;

/** Score one query token against a text (0 = no match). Exact > prefix > word prefix > substring > subsequence. */
export function scoreToken(tok: string, text: string): number {
  const t = text.toLowerCase();
  const q = tok.toLowerCase();
  if (!q) return 1;
  if (t === q) return 1000;
  if (t.startsWith(q)) return 800 - Math.min(200, t.length);
  const at = t.indexOf(q);
  if (at > 0 && BOUNDARY.test(t[at - 1])) return 600 - Math.min(200, at);
  if (at >= 0) return 400 - Math.min(200, at);
  // subsequence (typeahead abbreviations: "f3k" → "F3-000012 … K1")
  let i = 0;
  let gaps = 0;
  let last = -1;
  for (const ch of q) {
    const j = t.indexOf(ch, last + 1);
    if (j < 0) return 0;
    if (last >= 0) gaps += j - last - 1;
    last = j;
    i++;
  }
  return i === q.length ? Math.max(1, 100 - gaps) : 0;
}

/** Rank items for a query: every token must match label, sub or kind; label matches weigh double. */
export function rankCommands(query: string, items: CommandItem[], limit = 40): CommandItem[] {
  const toks = query.trim().split(/\s+/).filter(Boolean);
  if (!toks.length) return items.slice(0, limit);
  const scored: { it: CommandItem; s: number; i: number }[] = [];
  items.forEach((it, i) => {
    let s = 0;
    for (const tok of toks) {
      const best = Math.max(2 * scoreToken(tok, it.label), scoreToken(tok, it.sub ?? ""), tok.length > 1 ? scoreToken(tok, it.kind) : 0);
      if (best <= 0) return;
      s += best;
    }
    scored.push({ it, s, i });
  });
  scored.sort((a, b) => b.s - a.s || KIND_ORDER.indexOf(a.it.kind) - KIND_ORDER.indexOf(b.it.kind) || a.i - b.i);
  return scored.slice(0, limit).map((x) => x.it);
}

/** "123", "seq 123", "#123" → a ledger-seq command. */
export function ledgerSeqCommand(query: string): CommandItem | null {
  const m = query.trim().match(/^(?:seq\s*|#)?(\d{1,7})$/i);
  if (!m) return null;
  const n = Number(m[1]);
  return { kind: "ledger", label: `ledger seq ${n}`, sub: "open the record in Ledger", path: `/ledger?seq=${n}` };
}
