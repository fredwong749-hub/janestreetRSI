import { describe, expect, it } from "vitest";
import { ACCENT, DARK_BG, KADO_DARK, KADO_LIGHT, LIGHT_BG, kadoStylesheet, kadoVars } from "./kado";

/** Every hex of R-Peer-004's constants table (kado.ml / top_level_styles.ml), by mode. */
const DARK_HEXES = ["#1a1d21", "#d1d2d3", "#14181c", "#e2e3e4", "#313943", "#0b0e11", "#21242a", "#4b3038", "#774856", "#1ba1f2", "#57c961", "#ffbe01", "#f2581b", "#f54646"];
const LIGHT_HEXES = ["#e5e2de", "#101c28", "#f0eeec", "#313943", "#312516", "#f7dec5", "#775a34", "#d9d0c4", "#070e16", "#7d648a", "#1ba1f2", "#57c961", "#ffbe01", "#f2581b", "#f54646"];

const values = (m: "dark" | "light") => Object.values(kadoVars(m)).map((v) => v.toLowerCase());

describe("Kado tokens", () => {
  it("dark: every Kado hex is exposed as a CSS variable", () => {
    for (const h of DARK_HEXES) expect(values("dark"), h).toContain(h);
  });
  it("light: every Kado hex is exposed as a CSS variable", () => {
    for (const h of LIGHT_HEXES) expect(values("light"), h).toContain(h);
  });
  it("constants are verbatim (spot checks against kado.ml)", () => {
    expect(DARK_BG).toBe("#1a1d21");
    expect(LIGHT_BG).toBe("#e5e2de");
    expect(ACCENT).toBe("#1ba1f2");
    expect(KADO_DARK.extreme).toEqual({ fg: "#e2e3e4", bg: "#14181c" });
    expect(KADO_DARK.table.bodyRowFocused.bg).toBe("#4b3038");
    expect(KADO_DARK.table.bodyRowFocusedBorder).toBe("#774856");
    expect(KADO_LIGHT.table.headerRow).toEqual({ fg: "#f7dec5", bg: "#312516" });
    expect(KADO_LIGHT.table.headerHeaderBorder).toBe("#775a34");
    expect(KADO_LIGHT.table.bodyRowFocused.bg).toBe("#7D648A");
    expect(KADO_DARK.intent.error).toEqual({ fg: "white", bg: "#f2581b" });
    expect(KADO_DARK.form.errorToggleText).toBe("#f54646");
    expect(KADO_DARK.form.tooltipMessage).toEqual({ fg: "black", bg: "azure" });
    expect(KADO_LIGHT.intent).toEqual(KADO_DARK.intent);
  });
  it("the stylesheet is layered and keyed on :root[data-theme], dark being the default", () => {
    const css = kadoStylesheet();
    expect(css.startsWith("@layer kado-tokens {")).toBe(true);
    expect(css).toMatch(/:root, :root\[data-theme="dark"\] \{\s+color-scheme: dark;/);
    expect(css).toMatch(/:root\[data-theme="light"\] \{\s+color-scheme: light;/);
    for (const h of DARK_HEXES) expect(css.toLowerCase()).toContain(h);
    for (const h of LIGHT_HEXES) expect(css.toLowerCase()).toContain(h);
  });
  it("surfaces come from Kado: chart surface = extreme bg, page = primary bg, status = intents", () => {
    const d = kadoVars("dark");
    expect(d["--surface"]).toBe("#14181c");
    expect(d["--plane"]).toBe("#1a1d21");
    expect(d["--status-good"]).toBe("#57c961");
    expect(d["--status-critical"]).toBe("#f2581b");
    expect(kadoVars("light")["--surface"]).toBe("#f0eeec");
  });
});
