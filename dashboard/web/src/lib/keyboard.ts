/**
 * Keyboard-first navigation (R-Peer-003: "Traders don't ever want to touch their mouse").
 * A pure chord router: `feed(key, t)` returns the action for a key press, holding the `g` prefix for
 * CHORD_MS. Kept free of React/DOM so it is unit-tested directly.
 */
import { APPS, APP_BY_ID, FKEYS, GROUP_LABEL, type AppDef } from "../apps/registry";

export const CHORD_MS = 1200;

/** `g` + letter app jumps (DASH-UX-004: apps, not pages — see src/apps/registry.ts). */
export const GOTO: Record<string, { path: string; label: string }> = Object.fromEntries(APPS.map((a) => [a.key, { path: a.path, label: a.label }]));

import type { NavAction } from "./tableNav";

export type KeyAction =
  | { type: "goto"; path: string }
  | { type: "focusFilter" }
  | { type: "nav"; a: NavAction }
  | { type: "open" }
  | { type: "sortFocused" }
  | { type: "palette" }
  | { type: "help" }
  | { type: "escape" }
  | { type: "toggleRow" }
  | { type: "copyCell" }
  | { type: "rawRecord" }
  | { type: "pending" }; // `g` pressed, waiting for the second key

export interface KeyRouter {
  feed: (key: string, now: number) => KeyAction | null;
  reset: () => void;
}

export function createKeyRouter(chordMs = CHORD_MS): KeyRouter {
  let pendingSince: number | null = null;
  return {
    reset: () => {
      pendingSince = null;
    },
    feed(key, now) {
      if (pendingSince !== null) {
        const fresh = now - pendingSince <= chordMs;
        pendingSince = null;
        if (fresh) {
          const g = GOTO[key];
          if (g) return { type: "goto", path: g.path };
          if (key === "Escape") return { type: "escape" };
          return null; // unknown chord: swallow
        }
        // stale prefix: fall through and treat `key` on its own
      }
      switch (key) {
        case "g":
          pendingSince = now;
          return { type: "pending" };
        case "/":
          return { type: "focusFilter" };
        case "j":
        case "ArrowDown":
          return { type: "nav", a: "down" };
        case "k":
        case "ArrowUp":
          return { type: "nav", a: "up" };
        case "h":
        case "ArrowLeft":
          return { type: "nav", a: "left" };
        case "l":
        case "ArrowRight":
          return { type: "nav", a: "right" };
        case "Home":
          return { type: "nav", a: "home" };
        case "End":
          return { type: "nav", a: "end" };
        case "PageDown":
          return { type: "nav", a: "pageDown" };
        case "PageUp":
          return { type: "nav", a: "pageUp" };
        case "s":
          return { type: "sortFocused" };
        case ":":
          return { type: "palette" };
        case "Enter":
          return { type: "open" };
        case "?":
        case "F1":
          return { type: "help" };
        case "Escape":
          return { type: "escape" };
        case " ":
          return { type: "toggleRow" };
        case "y":
          return { type: "copyCell" };
        case "o":
          return { type: "rawRecord" };
        default:
          return null;
      }
    },
  };
}

/** True when the key event targets a text field (shortcuts must not steal typing, except Escape). */
export function isTypingTarget(el: EventTarget | null): boolean {
  if (!el || !(el instanceof HTMLElement)) return false;
  const tag = el.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable === true;
}

export interface ShortcutGroup {
  title: string;
  items: { keys: string[]; what: string; join?: "then" | "or" }[];
}

/** Help overlay content (HELP <GO>, F1, ?): the current app's keys first, then the command line, numbers, F-keys, table keys. */
export function shortcutGroups(app?: AppDef): ShortcutGroup[] {
  const groups: ShortcutGroup[] = [];
  if (app?.keys?.length) groups.push({ title: `${app.label} (this app)`, items: app.keys });
  groups.push(
    {
      title: "Table (the primary table, or the detail pane's after Tab)",
      items: [
        { keys: ["j", "↓"], what: "next row (kept in view)", join: "or" },
        { keys: ["k", "↑"], what: "previous row", join: "or" },
        { keys: ["h", "←"], what: "previous cell", join: "or" },
        { keys: ["l", "→"], what: "next cell", join: "or" },
        { keys: ["Home", "End"], what: "first / last row", join: "or" },
        { keys: ["PgUp", "PgDn"], what: "one screen of rows", join: "or" },
        { keys: ["/"], what: "the yellow search field (as you type; Enter or ↓ back to the rows, Esc clears)" },
        { keys: ["s"], what: "sort by the focused column; again to reverse" },
        { keys: ["Space"], what: "select / unselect the focused row" },
        { keys: ["y"], what: "copy the focused cell" },
        { keys: ["o"], what: "raw record of the focused row (JSON)" },
      ],
    },
    {
      title: "Command line (top line; Enter = <GO>)",
      items: [
        { keys: [":", "Ctrl K", "0-9"], what: "focus the command line (a digit starts a number)", join: "or" },
        { keys: ["MNEMONIC", "Enter"], what: "run a function, e.g. HYPO F3-000012 · LDGR 185 · DATA bars_1m · INST bars_1m ES.c.0 · RUNS · HELP", join: "then" },
        { keys: ["N", "Enter"], what: "jump to the numbered item: 1)–9) function-bar actions, 11)–19) tabs, 21) … rows (row i = 20 + i), 901) … detail-pane tabs", join: "then" },
        { keys: ["↑", "↓"], what: "move in the autocomplete list (mnemonics, then tables, hypotheses, runs, instruments)", join: "or" },
      ],
    },
    {
      title: "Function keys and window",
      items: [
        { keys: ["F1", "?"], what: "this help (also HELP <GO>)", join: "or" },
        ...Object.entries(FKEYS).map(([k, id]) => ({ keys: [k], what: `${APP_BY_ID[id].label} (${APP_BY_ID[id].mn})` })),
        { keys: ["Enter"], what: "open the focused row in the detail pane (the only second region)" },
        { keys: ["Esc"], what: "close the overlay / the detail pane; else back" },
        { keys: ["Tab"], what: "move between the primary table and the detail pane" },
      ],
    },
    {
      title: "Mnemonics (also g then a letter; case matters)",
      items: APPS.map((a) => ({ keys: [a.mn + (a.args ? ` ${a.args}` : ""), `g ${a.key}`], what: `${a.label} — ${GROUP_LABEL[a.group]}`, join: "or" as const })),
    },
  );
  return groups;
}

/** Every group for the Overview (legacy consumers / tests). */
export const SHORTCUT_GROUPS: ShortcutGroup[] = shortcutGroups();

/** Flat list (legacy consumers / tests). */
export const SHORTCUTS: { keys: string[]; what: string }[] = SHORTCUT_GROUPS.flatMap((g) => g.items);
