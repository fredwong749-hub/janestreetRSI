/**
 * The one palette file. Every hex comes from ~/quant/refs/dataviz-skill/references/palette.md (the documented
 * reference instance); nothing is eyeballed. Light and dark are SELECTED steps, not a flip.
 * Validator reports for the categorical sets are pasted in dashboard/web/README.md.
 */
import { interpolateLab } from "d3-interpolate";

export type Mode = "light" | "dark";

/** Categorical, fixed order (palette.md "Categorical palette"); assigned in sequence, never cycled. */
export const CATEGORICAL: Record<Mode, readonly string[]> = {
  light: ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"],
  dark: ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#0ca30c", "#9085e9", "#e66767"],
};
export const CATEGORICAL_NAMES = ["blue", "orange", "aqua", "yellow", "magenta", "green", "violet", "red"] as const;
/** Label inside a categorical fill: white, except near-black on the light-mode yellow (slot 4). */
export const ON_CATEGORICAL = (slot: number, mode: Mode): string => (slot === 3 && mode === "light" ? "#0b0b0b" : "#ffffff");

/** Sequential blue ramp 100→700 (palette.md "Sequential hue"). */
export const SEQUENTIAL_BLUE: Record<number, string> = {
  100: "#cde2fb", 150: "#b7d3f6", 200: "#9ec5f4", 250: "#86b6ef", 300: "#6da7ec", 350: "#5598e7",
  400: "#3987e5", 450: "#2a78d6", 500: "#256abf", 550: "#1c5cab", 600: "#184f95", 650: "#104281", 700: "#0d366b",
};

/** Diverging pair blue ↔ red with a neutral gray midpoint (palette.md "Diverging pair"). */
export const DIVERGING: Record<Mode, { negative: string; neutral: string; positive: string }> = {
  light: { negative: "#e34948", neutral: "#f0efec", positive: "#2a78d6" },
  dark: { negative: "#e66767", neutral: "#383835", positive: "#3987e5" },
};

/** Status — fixed, never themed, always with icon + label. */
export const STATUS = {
  good: "#0ca30c",
  warning: "#fab219",
  serious: "#ec835a",
  critical: "#d03b3b",
} as const;
export type StatusRole = keyof typeof STATUS;
/** Label inside a status fill: white, except near-black on warning. */
export const ON_STATUS = (r: StatusRole): string => (r === "warning" ? "#0b0b0b" : "#ffffff");

/** Chart chrome & ink (palette.md "Chart chrome & ink"). */
export const CHROME: Record<Mode, Record<string, string>> = {
  light: {
    surface: "#fcfcfb", plane: "#f9f9f7", ink: "#0b0b0b", ink2: "#52514e", muted: "#898781",
    grid: "#e1e0d9", axis: "#c3c2b7", up: "#006300", border: "rgba(11,11,11,0.10)",
  },
  dark: {
    surface: "#1a1a19", plane: "#0d0d0d", ink: "#f0efec", ink2: "#c3c2b7", muted: "#898781",
    grid: "#2c2c2a", axis: "#383835", up: "#0ca30c", border: "rgba(255,255,255,0.10)",
  },
};

/** De-emphasis gray for "context" series (emphasis form) — the muted ink. */
export const DEEMPHASIS = "#898781";

// ---------------------------------------------------------------- heat map colour (t-stat, diverging)

/**
 * Diverging class breaks on |t|. |t| < 1 is the neutral midpoint ("nothing"); then three equal steps per arm.
 * Positive t → blue arm, negative t → red arm; the arms have equal step counts (palette.md).
 */
export const T_BREAKS = [1, 2, 3] as const;
const ARM_FRACTIONS = [0, 0.4, 0.7, 1] as const;

export function tClass(t: number): number {
  return classOf(t, T_BREAKS);
}

/** Class -3..3 of ``t`` against three increasing ``breaks`` (tClass uses the t-stat breaks 1 / 2 / 3). */
export function classOf(t: number, breaks: readonly number[]): number {
  const a = Math.abs(t);
  let k = 0;
  for (const b of breaks) if (a >= b) k++;
  return k === 0 ? 0 : Math.sign(t) * k; // -3..3 (never -0)
}

/** Fill for a t-stat cell; null (no value) gets no fill — the cell is drawn as an empty outline. */
export function divergingFill(t: number | null, mode: Mode, breaks: readonly number[] = T_BREAKS): string | null {
  if (t === null || !Number.isFinite(t)) return null;
  const d = DIVERGING[mode];
  const k = classOf(t, breaks);
  if (k === 0) return d.neutral;
  const pole = k > 0 ? d.positive : d.negative;
  return interpolateLab(d.neutral, pole)(ARM_FRACTIONS[Math.abs(k)])
    .replace(/^rgb\((\d+), (\d+), (\d+)\)$/, (_m, r, g, b) => toHex(+r, +g, +b));
}

function toHex(r: number, g: number, b: number): string {
  return "#" + [r, g, b].map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
}

function relLum(hex: string): number {
  const n = hex.replace("#", "");
  const c = [0, 2, 4].map((i) => parseInt(n.slice(i, i + 2), 16) / 255).map((v) =>
    v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4,
  );
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}

export function contrastRatio(a: string, b: string): number {
  const [x, y] = [relLum(a), relLum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

/**
 * Text inside a fill: white or near-black, the same two in both modes, by the fill's luminance.
 * palette.md picks these by APCA (white on every categorical and status fill except yellow and warning);
 * a white-contrast cut at 2.4:1 reproduces exactly those documented choices (tested), so white is used
 * unless the fill is light enough to drop below it.
 */
export const WHITE_INK_MIN_CONTRAST = 2.4;
export function inkOn(fill: string): string {
  return contrastRatio(fill, "#ffffff") >= WHITE_INK_MIN_CONTRAST ? "#ffffff" : "#0b0b0b";
}

export function seriesColor(slot: number, mode: Mode): string {
  const p = CATEGORICAL[mode];
  if (slot < 0 || slot >= p.length) throw new Error(`series slot ${slot} out of range: fold into "Other" (max 8)`);
  return p[slot];
}
