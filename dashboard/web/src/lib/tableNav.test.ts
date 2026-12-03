import { describe, expect, it } from "vitest";
import { clampFocus, estimateWidth, moveFocus, nextSort, NO_FOCUS, rowMatches, rowsPerPage } from "./tableNav";

describe("table focus (row + cell)", () => {
  it("first key lands on the first row (last for up / end)", () => {
    expect(moveFocus(NO_FOCUS, "down", 10, 4)).toEqual({ row: 0, col: 0 });
    expect(moveFocus(NO_FOCUS, "up", 10, 4)).toEqual({ row: 9, col: 0 });
    expect(moveFocus(NO_FOCUS, "end", 10, 4)).toEqual({ row: 9, col: 0 });
  });
  it("j / k / h / l move and clamp at the edges", () => {
    let f = { row: 0, col: 0 };
    f = moveFocus(f, "up", 10, 4);
    expect(f).toEqual({ row: 0, col: 0 });
    f = moveFocus(f, "left", 10, 4);
    expect(f).toEqual({ row: 0, col: 0 });
    f = moveFocus(moveFocus(moveFocus(moveFocus(f, "right", 10, 4), "right", 10, 4), "right", 10, 4), "right", 10, 4);
    expect(f).toEqual({ row: 0, col: 3 });
    f = moveFocus(f, "down", 10, 4);
    expect(f).toEqual({ row: 1, col: 3 });
  });
  it("Home / End / PageUp / PageDown", () => {
    expect(moveFocus({ row: 5, col: 2 }, "home", 100, 4)).toEqual({ row: 0, col: 2 });
    expect(moveFocus({ row: 5, col: 2 }, "end", 100, 4)).toEqual({ row: 99, col: 2 });
    expect(moveFocus({ row: 5, col: 2 }, "pageDown", 100, 4, 40)).toEqual({ row: 45, col: 2 });
    expect(moveFocus({ row: 90, col: 2 }, "pageDown", 100, 4, 40)).toEqual({ row: 99, col: 2 });
    expect(moveFocus({ row: 30, col: 2 }, "pageUp", 100, 4, 40)).toEqual({ row: 0, col: 2 });
  });
  it("empty table has no focus; filtering clamps it", () => {
    expect(moveFocus({ row: 3, col: 1 }, "down", 0, 4)).toEqual(NO_FOCUS);
    expect(clampFocus({ row: 30, col: 9 }, 5, 3)).toEqual({ row: 4, col: 2 });
    expect(clampFocus({ row: 3, col: 1 }, 0, 3)).toEqual(NO_FOCUS);
  });
  it("rows per page", () => {
    expect(rowsPerPage(990, 22)).toBe(45);
    expect(rowsPerPage(5, 22)).toBe(1);
  });
});

describe("single-column sort", () => {
  it("new column → ascending; same column → reversed; never removed; one column only", () => {
    let s = nextSort([], "seq");
    expect(s).toEqual([{ id: "seq", desc: false }]);
    s = nextSort(s, "seq");
    expect(s).toEqual([{ id: "seq", desc: true }]);
    s = nextSort(s, "seq");
    expect(s).toEqual([{ id: "seq", desc: false }]);
    s = nextSort(s, "kind");
    expect(s).toEqual([{ id: "kind", desc: false }]);
  });
});

describe("as-you-type filter", () => {
  it("case-insensitive; every token must match some cell", () => {
    const cells = ["F3-000012", "vix term", "killed"];
    expect(rowMatches(cells, "")).toBe(true);
    expect(rowMatches(cells, "f3")).toBe(true);
    expect(rowMatches(cells, "F3 KILL")).toBe(true);
    expect(rowMatches(cells, "f3 alive")).toBe(false);
  });
});

describe("column widths from the header and data", () => {
  it("grows with the longest text, clamped", () => {
    expect(estimateWidth("id", [])).toBe(48); // "id" + sort arrow: 4 × 7.4 + 18
    expect(estimateWidth("instrument_id", ["ES.c.0"])).toBeGreaterThan(estimateWidth("id", ["ES.c.0"]));
    expect(estimateWidth("x", ["a".repeat(500)])).toBe(420);
  });
});
