import { describe, expect, it } from "vitest";
import { CATEGORICAL, DIVERGING, ON_CATEGORICAL, ON_STATUS, STATUS, contrastRatio, divergingFill, inkOn, seriesColor, tClass } from "./palette";

/** OKLab-free proxy: relative luminance via the contrast ratio against black. */
const lum = (hex: string) => contrastRatio(hex, "#000000");

describe("heat map cell colour (t-stat, diverging)", () => {
  it("bins |t| into the neutral class and three steps per arm", () => {
    expect([0, 0.99, -0.99].map(tClass)).toEqual([0, 0, 0]);
    expect([1, 1.99, 2, 2.99, 3, 9].map(tClass)).toEqual([1, 1, 2, 2, 3, 3]);
    expect([-1, -2.5, -3.2].map(tClass)).toEqual([-1, -2, -3]);
  });

  it("the midpoint (|t| < 1) is exactly the neutral gray, in both modes", () => {
    expect(divergingFill(0, "light")).toBe(DIVERGING.light.neutral);
    expect(divergingFill(-0.4, "dark")).toBe(DIVERGING.dark.neutral);
  });

  it("the extreme classes are exactly the documented poles (blue positive, red negative)", () => {
    expect(divergingFill(5, "light")).toBe(DIVERGING.light.positive);
    expect(divergingFill(-5, "light")).toBe(DIVERGING.light.negative);
    expect(divergingFill(3, "dark")).toBe(DIVERGING.dark.positive);
    expect(divergingFill(-3, "dark")).toBe(DIVERGING.dark.negative);
  });

  it("positive t is on the blue arm and negative on the red arm", () => {
    const pos = divergingFill(2.5, "light")!;
    const neg = divergingFill(-2.5, "light")!;
    const ch = (h: string) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
    const [pr, , pb] = ch(pos);
    const [nr, , nb] = ch(neg);
    expect(pb).toBeGreaterThan(pr);
    expect(nr).toBeGreaterThan(nb);
  });

  it("each arm moves monotonically away from the neutral in lightness (light mode: darker with |t|)", () => {
    for (const sign of [1, -1]) {
      const steps = [0, 1.5, 2.5, 3.5].map((t) => lum(divergingFill(sign * t, "light")!));
      for (let i = 1; i < steps.length; i++) expect(steps[i]).toBeLessThan(steps[i - 1]);
    }
  });

  it("dark mode is selected, not flipped: the neutral is the dark gray, arms get lighter with |t|", () => {
    const steps = [0, 1.5, 2.5, 3.5].map((t) => lum(divergingFill(t, "dark")!));
    for (let i = 1; i < steps.length; i++) expect(steps[i]).toBeGreaterThan(steps[i - 1]);
  });

  it("symmetric: equal |t| on both arms is the same class", () => {
    for (const t of [0.5, 1.2, 2.2, 4]) expect(Math.abs(tClass(t))).toBe(Math.abs(tClass(-t)));
  });

  it("no value → no fill (drawn as an outline)", () => {
    expect(divergingFill(null, "light")).toBeNull();
    expect(divergingFill(Number.NaN, "dark")).toBeNull();
  });

  it("ink inside a fill reproduces palette.md's documented choices (white except light yellow and warning)", () => {
    for (const mode of ["light", "dark"] as const)
      CATEGORICAL[mode].forEach((hex, i) => expect([mode, i, inkOn(hex)]).toEqual([mode, i, ON_CATEGORICAL(i, mode)]));
    for (const r of Object.keys(STATUS) as (keyof typeof STATUS)[]) expect([r, inkOn(STATUS[r])]).toEqual([r, ON_STATUS(r)]);
  });

  it("glyph ink inside a fill is white or near-black by luminance", () => {
    expect(inkOn(DIVERGING.light.neutral)).toBe("#0b0b0b");
    expect(inkOn(DIVERGING.dark.neutral)).toBe("#ffffff");
    expect(inkOn(DIVERGING.light.positive)).toBe("#ffffff");
  });
});

describe("categorical palette", () => {
  it("has the documented 8 slots per mode, fixed order", () => {
    expect(CATEGORICAL.light).toHaveLength(8);
    expect(CATEGORICAL.dark).toHaveLength(8);
    expect(CATEGORICAL.light[0]).toBe("#2a78d6");
    expect(CATEGORICAL.dark[0]).toBe("#3987e5");
  });

  it("never generates a 9th hue", () => {
    expect(() => seriesColor(8, "light")).toThrow(/Other/);
  });
});
