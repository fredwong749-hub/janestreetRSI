import { describe, expect, it } from "vitest";
import { renderMarkdown } from "./markdown";

const DEBATE = `# Debate 2026-11-15 — F2-000011

### Rule table

| line | value | threshold | verdict |
|---|---:|---:|---|
| K1a | 2.24 | >= 2 | PASS |
| K1c | 1.9 | >= 2 | FAIL |

**Decision:** KILL (beta, D10).
`;

describe("markdown rendering", () => {
  it("preserves GFM pipe tables (the K-rule / debate tables)", () => {
    const html = renderMarkdown(DEBATE);
    const doc = new DOMParser().parseFromString(html, "text/html");
    const table = doc.querySelector("table")!;
    expect(table).not.toBeNull();
    const head = [...table.querySelectorAll("thead th")].map((th) => th.textContent);
    expect(head).toEqual(["line", "value", "threshold", "verdict"]);
    const rows = [...table.querySelectorAll("tbody tr")].map((tr) => [...tr.querySelectorAll("td")].map((td) => td.textContent));
    expect(rows).toEqual([
      ["K1a", "2.24", ">= 2", "PASS"],
      ["K1c", "1.9", ">= 2", "FAIL"],
    ]);
    // alignment survives sanitizing
    expect(table.querySelector("tbody td:nth-child(2)")!.getAttribute("align")).toBe("right");
  });

  it("renders headings and emphasis", () => {
    const html = renderMarkdown(DEBATE);
    expect(html).toContain("<h1>");
    expect(html).toContain("<strong>Decision:</strong>");
  });

  it("strips scripts, event handlers and javascript: links", () => {
    const html = renderMarkdown('<script>alert(1)</script>\n\n<img src=x onerror="alert(1)">\n\n[x](javascript:alert(1))');
    expect(html).not.toContain("<script");
    expect(html).not.toContain("onerror");
    expect(html).not.toContain("javascript:");
  });

  it("empty input renders nothing", () => {
    expect(renderMarkdown(null)).toBe("");
    expect(renderMarkdown("")).toBe("");
  });
});
