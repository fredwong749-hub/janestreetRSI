import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ChangeTracker, Flash, flashKey } from "./flash";

describe("flash on change", () => {
  it("tracker: first sight never flashes; each change increments; same value keeps the count", () => {
    const t = new ChangeTracker();
    expect(t.observe("a", 1)).toBe(0);
    expect(t.observe("a", 1)).toBe(0);
    expect(t.observe("a", 2)).toBe(1);
    expect(t.observe("a", 2)).toBe(1);
    expect(t.observe("a", 3)).toBe(2);
    expect(t.observe("b", 3)).toBe(0);
    // loading placeholder → first value: no flash; then changes flash
    expect(t.observe("c", null)).toBe(0);
    expect(t.observe("c", 5)).toBe(0);
    expect(t.observe("c", 6)).toBe(1);
  });
  it("keys distinguish types and nulls", () => {
    expect(flashKey(1)).not.toBe(flashKey("1"));
    expect(flashKey(null)).toBe(flashKey(undefined));
    expect(flashKey({ a: 1 })).toBe(flashKey({ a: 1 }));
  });
  it("<Flash>: no class on mount, .flash after a change, restarted (re-keyed) on the next change", () => {
    const { container, rerender } = render(<Flash value={10} />);
    const span = () => container.querySelector("span")!;
    expect(span().className).not.toContain("flash");
    rerender(<Flash value={10} />);
    expect(span().className).not.toContain("flash");
    rerender(<Flash value={11} />);
    expect(span().className).toContain("flash");
    expect(span().dataset.flash).toBe("1");
    rerender(<Flash value={12} />);
    expect(span().dataset.flash).toBe("2");
  });
});
