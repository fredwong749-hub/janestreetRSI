import { describe, expect, it } from "vitest";
import { CHORD_MS, GOTO, SHORTCUTS, createKeyRouter, isTypingTarget } from "./keyboard";

describe("keyboard router", () => {
  it("g + letter jumps to apps (case-sensitive: g x Sim orders, g X Sim fills)", () => {
    const want: Record<string, string> = { o: "/", t: "/data", h: "/research", r: "/backtest/runs", x: "/execution/orders", X: "/execution/fills", p: "/pnl", l: "/ledger", j: "/jobs", M: "/research/ml", b: "/agents" };
    for (const [k, path] of Object.entries(want)) {
      const r = createKeyRouter();
      expect(r.feed("g", 0)).toEqual({ type: "pending" });
      expect(r.feed(k, 100)).toEqual({ type: "goto", path });
    }
  });

  it("the second key of a chord is not also a row move (g j is Jobs, not next row)", () => {
    const r = createKeyRouter();
    r.feed("g", 0);
    expect(r.feed("j", 10)).toEqual({ type: "goto", path: "/jobs" });
    expect(r.feed("j", 20)).toEqual({ type: "nav", a: "down" });
  });

  it("a stale g prefix expires; the next key acts on its own", () => {
    const r = createKeyRouter();
    r.feed("g", 0);
    expect(r.feed("j", CHORD_MS + 1)).toEqual({ type: "nav", a: "down" });
  });

  it("an unknown chord is swallowed and resets", () => {
    const r = createKeyRouter();
    r.feed("g", 0);
    expect(r.feed("Z", 5)).toBeNull();
    expect(r.feed("k", 10)).toEqual({ type: "nav", a: "up" });
  });

  it("single keys", () => {
    const r = createKeyRouter();
    expect(r.feed("/", 0)).toEqual({ type: "focusFilter" });
    expect(r.feed("j", 0)).toEqual({ type: "nav", a: "down" });
    expect(r.feed("ArrowDown", 0)).toEqual({ type: "nav", a: "down" });
    expect(r.feed("k", 0)).toEqual({ type: "nav", a: "up" });
    expect(r.feed("Enter", 0)).toEqual({ type: "open" });
    expect(r.feed("?", 0)).toEqual({ type: "help" });
    expect(r.feed("Escape", 0)).toEqual({ type: "escape" });
    expect(r.feed("h", 0)).toEqual({ type: "nav", a: "left" });
    expect(r.feed("l", 0)).toEqual({ type: "nav", a: "right" });
    expect(r.feed("ArrowRight", 0)).toEqual({ type: "nav", a: "right" });
    expect(r.feed("Home", 0)).toEqual({ type: "nav", a: "home" });
    expect(r.feed("End", 0)).toEqual({ type: "nav", a: "end" });
    expect(r.feed("PageDown", 0)).toEqual({ type: "nav", a: "pageDown" });
    expect(r.feed("PageUp", 0)).toEqual({ type: "nav", a: "pageUp" });
    expect(r.feed("s", 0)).toEqual({ type: "sortFocused" });
    expect(r.feed(":", 0)).toEqual({ type: "palette" });
    expect(r.feed("q", 0)).toBeNull();
  });

  it("g g is the Gaps app; F1 is help", () => {
    const r = createKeyRouter();
    r.feed("g", 0);
    expect(r.feed("g", 10)).toEqual({ type: "goto", path: "/etl/gaps" });
    expect(r.feed("F1", 20)).toEqual({ type: "help" });
  });

  it("text fields are typing targets; buttons are not", () => {
    const i = document.createElement("input");
    const t = document.createElement("textarea");
    const b = document.createElement("button");
    expect(isTypingTarget(i)).toBe(true);
    expect(isTypingTarget(t)).toBe(true);
    expect(isTypingTarget(b)).toBe(false);
    expect(isTypingTarget(null)).toBe(false);
  });

  it("the shortcut sheet lists every g chord", () => {
    for (const k of Object.keys(GOTO)) expect(SHORTCUTS.some((s) => s.keys.includes(`g ${k}`))).toBe(true);
  });
});
