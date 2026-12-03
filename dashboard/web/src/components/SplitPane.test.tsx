import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SplitPane, clampFrac, splitKey } from "./SplitPane";

describe("SplitPane", () => {
  it("keyboard steps: arrows 2 %, Shift 10 %, Home / End to the limits, clamped", () => {
    expect(splitKey(0.5, "ArrowRight", false)).toBeCloseTo(0.52);
    expect(splitKey(0.5, "ArrowLeft", true)).toBeCloseTo(0.4);
    expect(splitKey(0.5, "Home", false, 0.2, 0.8)).toBe(0.2);
    expect(splitKey(0.5, "End", false, 0.2, 0.8)).toBe(0.8);
    expect(splitKey(0.89, "ArrowRight", true)).toBe(0.9);
    expect(splitKey(0.5, "x", false)).toBeNull();
    expect(clampFrac(Number.NaN)).toBe(0.5);
  });
  it("the divider is a focusable separator that resizes from the keyboard", () => {
    render(
      <SplitPane initial={0.5} label="split">
        <div>left</div>
        <div>right</div>
      </SplitPane>,
    );
    const d = screen.getByRole("separator", { name: "split" });
    expect(d).toHaveAttribute("tabindex", "0");
    expect(d).toHaveAttribute("aria-valuenow", "50");
    fireEvent.keyDown(d, { key: "ArrowRight" });
    expect(d).toHaveAttribute("aria-valuenow", "52");
    fireEvent.keyDown(d, { key: "ArrowLeft", shiftKey: true });
    expect(d).toHaveAttribute("aria-valuenow", "42");
  });
});
