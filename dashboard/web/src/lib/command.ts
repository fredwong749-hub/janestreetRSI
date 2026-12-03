/**
 * The command line (Bloomberg `<GO>` grammar, R-Peer-006): a typed mnemonic + Enter runs a function
 * (`HYPO F3-000012`, `LDGR 185`, `DATA bars_1m`, `INST bars_1m ES.c.0`); a typed NUMBER + Enter jumps to the numbered
 * action (1–9), tab (11–19) or row (21 …) of the current app; `HELP` opens the help. Pure, unit-tested.
 */
import { APPS, APP_BY_MN, type AppDef } from "../apps/registry";

export type Command = { type: "go"; path: string; app: AppDef } | { type: "number"; n: number } | { type: "help" } | { type: "unknown"; text: string };

const enc = encodeURIComponent;

export function parseCommand(input: string): Command {
  const text = input.trim();
  if (!text) return { type: "unknown", text };
  if (/^\d{1,6}$/.test(text)) return { type: "number", n: Number(text) };
  const [head, ...rest] = text.split(/\s+/);
  const mn = head.toUpperCase().replace(/<GO>$/, "");
  if (mn === "HELP" || mn === "?") return { type: "help" };
  const app = APP_BY_MN[mn];
  if (!app) return { type: "unknown", text };
  const [a1, a2] = rest;
  let path = app.path;
  switch (app.id) {
    case "tables":
      if (a1) path = `/data/tables/${enc(a1)}`;
      break;
    case "instruments":
      if (a1) path = `/data/instruments?table=${enc(a1)}${a2 ? `&sel=${enc(a2)}` : ""}`;
      break;
    case "hypotheses":
      if (a1) path = `/research/${enc(a1.toUpperCase())}`;
      break;
    case "runs":
      if (a1) path = `/backtest/runs/${enc(a1)}`;
      break;
    case "gates":
      if (a1) path = `/backtest/gates?file=${enc(a1)}`;
      break;
    case "ledger":
      if (a1 && /^\d+$/.test(a1)) path = `/ledger?seq=${a1}`;
      break;
    case "jobs":
      if (a1) path = `/jobs/${enc(a1)}`;
      break;
    case "rsi": {
      // RSI LIVE | EVO | ARCH (prefixes accepted)
      const v = (a1 ?? "").toLowerCase();
      if (v && "evolution".startsWith(v)) path = "/rsi/evolution";
      else if (v && "architecture".startsWith(v)) path = "/rsi/architecture";
      else if (v && "live".startsWith(v)) path = "/rsi/live";
      break;
    }
  }
  return { type: "go", path, app };
}

/** Mnemonics matching what is typed so far (prefix of the first token), for the autocomplete dropdown. */
export function mnemonicMatches(input: string): AppDef[] {
  const head = input.trim().split(/\s+/)[0]?.toUpperCase() ?? "";
  if (!head) return APPS;
  return APPS.filter((a) => a.mn.startsWith(head));
}

/** Numbering ranges of every screen: actions 1–9, table-view tabs 11–19, rows from 21 (row i → 20 + i), detail tabs 901+. */
export const ACTION_BASE = 1;
export const TAB_BASE = 11;
export const ROW_BASE = 21;
/** Sub-tabs inside the detail pane (engine artifacts, hypothesis documents): 901) 902) … (`data-jump`). */
export const DETAIL_TAB_BASE = 901;
