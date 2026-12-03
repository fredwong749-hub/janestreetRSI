/**
 * Bloomberg Terminal grammar (DASH-UX-004 amendment, research/2026-11-15-dashboard/R-Peer-006): pure black, amber
 * labels and headers, white data, a RED function bar, yellow input fields with dark text, a blue selected row, cyan
 * links, green / red ONLY for signed changes and PASS / FAIL, one bundled monospace. Dark only — there is no light
 * theme. The Kado constants (./kado.ts) remain only as the source of the chart-series palette and the verbatim token
 * set the tests pin.
 */
export const BB = {
  bg: "#000000",
  data: "#e6e6e6",
  dim: "#9a9a9a",
  amber: "#ff9f1c",
  header: "#f5a623",
  red: "#b00020",
  redFg: "#ffffff",
  input: "#ffd21f",
  inputFg: "#111111",
  up: "#00e676",
  down: "#ff5252",
  select: "#1a4fa3",
  selectFg: "#ffffff",
  cyan: "#3ec6ff",
  rule: "#262626",
  ruleStrong: "#3a3a3a",
  zebra: "#0b0b0b",
} as const;

/** Bundled monospace (IBM Plex Mono via @fontsource, OFL; no runtime network). */
export const BB_FONT = "'IBM Plex Mono', ui-monospace, Menlo, Consolas, monospace";
export const BB_FONT_PX = 12;
/** Row height (px): 21 — Bloomberg density, 20-40 rows per screen. */
export const BB_ROW_PX = 21;

/**
 * CSS variables that override the Kado token layer: the app aliases (`--tbl-*`, `--surface`, `--ink`, …) are pointed
 * at the Bloomberg colours, so every component and chart picks them up.
 */
export function bloombergVars(): Record<string, string> {
  return {
    "--bb-amber": BB.amber,
    "--bb-header": BB.header,
    "--bb-red": BB.red,
    "--bb-input": BB.input,
    "--bb-input-fg": BB.inputFg,
    "--bb-up": BB.up,
    "--bb-down": BB.down,
    "--bb-select": BB.select,
    "--bb-cyan": BB.cyan,
    "--bb-rule": BB.rule,
    "--kado-bg": BB.bg,
    "--kado-fg": BB.data,
    "--kado-extreme-bg": BB.bg,
    "--kado-extreme-fg": BB.data,
    "--kado-border": BB.ruleStrong,
    "--kado-accent": BB.cyan,
    "--surface": BB.bg,
    "--plane": BB.bg,
    "--raised": BB.zebra,
    "--ink": BB.data,
    "--ink-2": "#c8c8c8",
    "--muted": BB.dim,
    "--grid": BB.rule,
    "--axis": "#777777",
    "--border": BB.ruleStrong,
    "--flash": BB.cyan,
    "--tbl-bg": BB.bg,
    "--tbl-odd": BB.bg,
    "--tbl-even": BB.zebra,
    "--tbl-fg": BB.data,
    "--tbl-head-bg": BB.bg,
    "--tbl-head-fg": BB.header,
    "--tbl-head-border": BB.ruleStrong,
    "--tbl-border": BB.rule,
    "--tbl-focus-row": BB.select,
    "--tbl-focus-fg": BB.selectFg,
    "--tbl-focus-cell": "#2a66c8",
    "--tbl-focus-border": BB.cyan,
    "--strip-bg": BB.bg,
    "--intent-success-bg": BB.up,
    "--intent-error-bg": BB.down,
    "--intent-warning-bg": BB.amber,
    "--intent-info-bg": BB.cyan,
    "--status-good": BB.up,
    "--status-warning": BB.amber,
    "--status-serious": BB.down,
    "--status-critical": BB.down,
    "--up": BB.up,
  };
}

/** Injected after the Kado tokens: `:root:root` wins over `:root[data-theme]` without !important. */
export function bloombergStylesheet(): string {
  const body = Object.entries(bloombergVars())
    .map(([k, v]) => `    ${k}: ${v};`)
    .join("\n");
  return `@layer kado-tokens {\n  :root:root {\n    color-scheme: dark;\n${body}\n  }\n}`;
}

export function installBloombergTokens(doc: Document = document): void {
  if (doc.getElementById("bb-tokens")) return;
  const s = doc.createElement("style");
  s.id = "bb-tokens";
  s.textContent = bloombergStylesheet();
  doc.head.appendChild(s);
  doc.documentElement.dataset.theme = "dark";
}
