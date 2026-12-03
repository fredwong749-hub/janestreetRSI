/**
 * Kado — Jane Street's web theme, constants copied verbatim from the open-source Bonsai repository
 * (janestreet/bonsai v0.17.0, MIT): `web_ui/kado/src/kado.ml` (dark_mode_constants / light_mode_constants),
 * `top_level_styles.ml` (page backgrounds, ::selection, accent-color, Inter features), `devbar_style.css`.
 * See research/2026-11-15-dashboard/R-Peer-004-kado-jane-street-ui-design-system.md.
 *
 * Every surface / text / border / intent colour of the dashboard comes from here. Chart SERIES colours do not:
 * they stay in ./palette.ts (dataviz method, validated against the Kado surfaces — README "Design system").
 */
import type { Mode } from "./palette";

export interface FgBg {
  fg: string;
  bg: string;
}

export interface KadoConstants {
  name: string;
  isDark: boolean;
  primary: FgBg;
  extreme: FgBg;
  extremePrimaryBorder: string;
  intent: { info: FgBg; success: FgBg; warning: FgBg; error: FgBg };
  table: {
    bodyRowEven: FgBg;
    bodyRowOdd: FgBg;
    bodyRowFocused: FgBg;
    bodyCellFocused: FgBg;
    headerRow: FgBg;
    headerHeaderBorder: string;
    headerBodyBorder: string;
    bodyBodyBorder: string;
    bodyRowFocusedBorder: string;
  };
  form: {
    errorMessage: FgBg;
    errorToggleText: string;
    errorBorder: string;
    tooltipMessage: FgBg;
    tooltipBorder: string;
    tooltipToggleText: string;
  };
  smallFontSizeEm: number;
  largeFontSizeEm: number;
}

/** top_level_styles.ml */
export const DARK_BG = "#1a1d21";
export const LIGHT_BG = "#e5e2de";
export const ACCENT = "#1ba1f2"; // ::selection background, accent-color (selection text: white)

const INTENT = {
  info: { fg: "black", bg: "#1BA1F2" },
  success: { fg: "black", bg: "#57c961" },
  warning: { fg: "black", bg: "#ffbe01" },
  error: { fg: "white", bg: "#f2581b" },
} as const;

const FORM = {
  errorMessage: { fg: "black", bg: "pink" },
  errorToggleText: "#f54646",
  errorBorder: "red",
  tooltipMessage: { fg: "black", bg: "azure" },
  tooltipBorder: "darkblue",
  tooltipToggleText: "blue",
} as const;

/** kado.ml `dark_mode_constants` (theme name "kado"). */
export const KADO_DARK: KadoConstants = {
  name: "kado",
  isDark: true,
  primary: { fg: "#d1d2d3", bg: DARK_BG },
  extreme: { fg: "#e2e3e4", bg: "#14181c" },
  extremePrimaryBorder: "#313943",
  intent: INTENT,
  table: {
    bodyRowEven: { fg: "#d1d2d3", bg: "#21242a" },
    bodyRowOdd: { fg: "#d1d2d3", bg: DARK_BG },
    bodyRowFocused: { fg: "#d1d2d3", bg: "#4b3038" },
    bodyCellFocused: { fg: "#d1d2d3", bg: "#4b3038" },
    headerRow: { fg: "#d1d2d3", bg: "#0b0e11" },
    headerHeaderBorder: "#313943",
    headerBodyBorder: "#313943",
    bodyBodyBorder: "#313943",
    bodyRowFocusedBorder: "#774856",
  },
  form: FORM,
  smallFontSizeEm: 0.8,
  largeFontSizeEm: 1.2,
};

/** kado.ml `light_mode_constants` (theme name "kado (light)"). */
export const KADO_LIGHT: KadoConstants = {
  name: "kado (light)",
  isDark: false,
  primary: { fg: "#101c28", bg: LIGHT_BG },
  extreme: { fg: "#101c28", bg: "#f0eeec" },
  extremePrimaryBorder: "#313943",
  intent: INTENT,
  table: {
    bodyRowEven: { fg: "#070e16", bg: "#d9d0c4" },
    bodyRowOdd: { fg: "#101c28", bg: LIGHT_BG },
    bodyRowFocused: { fg: "#101c28", bg: "#7D648A" },
    bodyCellFocused: { fg: "#101c28", bg: "#7D648A" },
    headerRow: { fg: "#f7dec5", bg: "#312516" },
    headerHeaderBorder: "#775a34",
    headerBodyBorder: "#775a34",
    bodyBodyBorder: "#313943",
    bodyRowFocusedBorder: "#313943",
  },
  form: FORM,
  smallFontSizeEm: 0.8,
  largeFontSizeEm: 1.2,
};

export const KADO: Record<Mode, KadoConstants> = { dark: KADO_DARK, light: KADO_LIGHT };

/** devbar_style.css: first colour of the stripe (the second is the intent). */
export const DEVBAR_C1 = "#343434";

/** Inter OpenType features named in top_level_styles.ml: tabular numbers, slashed zero, ss02, cv09. */
export const FONT_FEATURES = '"tnum", "zero", "ss02", "cv09"';
export const FONT_FAMILY = "'Inter', 'InterVariable', system-ui, sans-serif";
/** Base font size (px). Kado sets no root size; DASH-UX-004 uses 13-px Inter (tnum), the ts_gui reading size. */
export const BASE_FONT_PX = 13;
/**
 * Table row height (px). DASH-UX-004: 28 px — generous rows as in Jane Street's ts_gui picture (≈ 43 px at 1202 px
 * width there); density comes from one table filling the window, not from cramming panes (R-Peer-005).
 */
export const ROW_PX = 21; // DASH-UX-004 amendment: Bloomberg density (theme/bloomberg.ts BB_ROW_PX)
/** Header row height (px) of every table level (two-level column groups = 2 × HEAD_PX). */
export const HEAD_PX = 21;

/**
 * Table colours of the light theme taken from the ts_gui picture (R-Peer-005), not from Kado light: grey page
 * (#e5e2de = Kado light page), white cells, light 1-px borders, a blue focused row and a green focused cell, purple
 * flash on change. Kado light's verbatim constants stay exposed as `--kado-*` variables.
 */
export const TS_GUI_LIGHT = {
  cell: "#ffffff",
  cellAlt: "#f6f6f5",
  header: "#ffffff",
  headerFg: "#333333",
  border: "#dddbd8",
  focusRow: "#87cefa",
  focusCell: "#00d000",
  focusFg: "#101c28",
  flash: "#b07cd3",
} as const;

export type Intent = "info" | "success" | "warning" | "error";

/** Mix used for secondary / muted text and recessive chart grid (Kado defines none; derived from its own fg/bg). */
const mix = (a: string, b: string, pct: number) => `color-mix(in srgb, ${a} ${pct}%, ${b})`;

/** The CSS custom properties for one mode. `--kado-*` are the verbatim constants; the rest are app aliases. */
export function kadoVars(mode: Mode): Record<string, string> {
  const k = KADO[mode];
  const v: Record<string, string> = {
    "--kado-bg": k.primary.bg,
    "--kado-fg": k.primary.fg,
    "--kado-extreme-bg": k.extreme.bg,
    "--kado-extreme-fg": k.extreme.fg,
    "--kado-border": k.extremePrimaryBorder,
    "--kado-header-bg": k.table.headerRow.bg,
    "--kado-header-fg": k.table.headerRow.fg,
    "--kado-header-border": k.table.headerHeaderBorder,
    "--kado-header-body-border": k.table.headerBodyBorder,
    "--kado-body-border": k.table.bodyBodyBorder,
    "--kado-row-even-bg": k.table.bodyRowEven.bg,
    "--kado-row-even-fg": k.table.bodyRowEven.fg,
    "--kado-row-odd-bg": k.table.bodyRowOdd.bg,
    "--kado-row-odd-fg": k.table.bodyRowOdd.fg,
    "--kado-focus-row-bg": k.table.bodyRowFocused.bg,
    "--kado-focus-row-fg": k.table.bodyRowFocused.fg,
    "--kado-focus-cell-bg": k.table.bodyCellFocused.bg,
    "--kado-focus-border": k.table.bodyRowFocusedBorder,
    "--kado-form-error-text": k.form.errorToggleText,
    "--kado-form-error-msg-bg": k.form.errorMessage.bg,
    "--kado-form-error-msg-fg": k.form.errorMessage.fg,
    "--kado-form-error-border": k.form.errorBorder,
    "--kado-tooltip-bg": k.form.tooltipMessage.bg,
    "--kado-tooltip-fg": k.form.tooltipMessage.fg,
    "--kado-tooltip-border": k.form.tooltipBorder,
    "--kado-tooltip-toggle": k.form.tooltipToggleText,
    "--kado-accent": ACCENT,
    "--kado-devbar-c1": DEVBAR_C1,
    "--kado-small": `${k.smallFontSizeEm}em`,
    "--kado-large": `${k.largeFontSizeEm}em`,
    // app aliases (the names the pages and charts already use)
    "--surface": k.extreme.bg,
    "--plane": k.primary.bg,
    "--raised": k.table.bodyRowEven.bg,
    "--ink": k.primary.fg,
    "--ink-2": mix(k.primary.fg, k.primary.bg, 74),
    "--muted": mix(k.primary.fg, k.primary.bg, 55),
    "--grid": mode === "dark" ? k.extremePrimaryBorder : mix(k.extremePrimaryBorder, k.extreme.bg, 22),
    "--axis": mode === "dark" ? mix(k.primary.fg, k.extremePrimaryBorder, 30) : mix(k.extremePrimaryBorder, k.extreme.bg, 55),
    "--border": k.extremePrimaryBorder,
    "--focus-row": k.table.bodyRowFocused.bg,
    "--flash": mode === "dark" ? ACCENT : TS_GUI_LIGHT.flash,
    // table colours used by every table (`--tbl-*`): Kado dark verbatim; light = the ts_gui picture
    ...(mode === "dark"
      ? {
          "--tbl-bg": k.extreme.bg,
          "--tbl-odd": k.table.bodyRowOdd.bg,
          "--tbl-even": k.table.bodyRowEven.bg,
          "--tbl-fg": k.table.bodyRowOdd.fg,
          "--tbl-head-bg": k.table.headerRow.bg,
          "--tbl-head-fg": k.table.headerRow.fg,
          "--tbl-head-border": k.table.headerHeaderBorder,
          "--tbl-border": k.table.bodyBodyBorder,
          "--tbl-focus-row": k.table.bodyRowFocused.bg,
          "--tbl-focus-fg": k.table.bodyRowFocused.fg,
          "--tbl-focus-cell": k.table.bodyCellFocused.bg,
          "--tbl-focus-border": k.table.bodyRowFocusedBorder,
          "--strip-bg": k.extreme.bg,
        }
      : {
          "--tbl-bg": TS_GUI_LIGHT.cell,
          "--tbl-odd": TS_GUI_LIGHT.cell,
          "--tbl-even": TS_GUI_LIGHT.cellAlt,
          "--tbl-fg": k.primary.fg,
          "--tbl-head-bg": TS_GUI_LIGHT.header,
          "--tbl-head-fg": TS_GUI_LIGHT.headerFg,
          "--tbl-head-border": TS_GUI_LIGHT.border,
          "--tbl-border": TS_GUI_LIGHT.border,
          "--tbl-focus-row": TS_GUI_LIGHT.focusRow,
          "--tbl-focus-fg": TS_GUI_LIGHT.focusFg,
          "--tbl-focus-cell": TS_GUI_LIGHT.focusCell,
          "--tbl-focus-border": TS_GUI_LIGHT.focusRow,
          "--strip-bg": k.primary.bg,
        }),
  };
  for (const [name, c] of Object.entries(k.intent)) {
    v[`--intent-${name}-bg`] = c.bg;
    v[`--intent-${name}-fg`] = c.fg;
  }
  // status roles used across the app map onto Kado intents (reserved: never series)
  v["--status-good"] = k.intent.success.bg;
  v["--status-warning"] = k.intent.warning.bg;
  v["--status-serious"] = k.intent.error.bg;
  v["--status-critical"] = k.intent.error.bg;
  v["--up"] = k.intent.success.bg;
  return v;
}

/** The token stylesheet (`@layer kado-tokens`) for both modes; injected once at boot (main.tsx). */
export function kadoStylesheet(): string {
  const block = (mode: Mode) =>
    Object.entries(kadoVars(mode))
      .map(([k, v]) => `    ${k}: ${v};`)
      .join("\n");
  return [
    "@layer kado-tokens {",
    `  :root, :root[data-theme="dark"] {\n    color-scheme: dark;\n${block("dark")}\n  }`,
    `  :root[data-theme="light"] {\n    color-scheme: light;\n${block("light")}\n  }`,
    "}",
  ].join("\n");
}

export function installKadoTokens(doc: Document = document): void {
  if (doc.getElementById("kado-tokens")) return;
  const s = doc.createElement("style");
  s.id = "kado-tokens";
  s.textContent = kadoStylesheet();
  doc.head.prepend(s);
}

/** Reserved intent per status (state only; never a chart series). */
export const INTENT_ICON: Record<Intent, string> = { info: "i", success: "✓", warning: "▲", error: "✕" };
