/** RSI tracker (DASH-RSI-001) against the msw mock API: sub-views, 1/2/3 keys, j/k + Enter → detail pane, pure helpers. */
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { setupServer } from "msw/node";
import { MemoryRouter } from "react-router-dom";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";
import { handlers } from "../../mock/handlers";
import { App } from "../App";
import { clearApiCache } from "../api/client";
import type { RsiVersion } from "../api/rsi";
import { ThemeProvider } from "../theme/theme";
import { fmtD, fmtElapsed, layoutRevision, timeBins } from "./Rsi";

const server = setupServer(...handlers);
let realFetch: typeof fetch;
beforeAll(() => {
  server.listen({ onUnhandledRequest: "error" });
  realFetch = globalThis.fetch;
  globalThis.fetch = ((input: RequestInfo | URL, init?: RequestInit) =>
    realFetch(typeof input === "string" && input.startsWith("/") ? `${window.location.origin}${input}` : input, init)) as typeof fetch;
});
afterEach(() => {
  server.resetHandlers();
  clearApiCache();
});
afterAll(() => {
  server.close();
  globalThis.fetch = realFetch;
});

const renderAt = (path: string) =>
  render(
    <ThemeProvider initial="light">
      <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <App />
      </MemoryRouter>
    </ThemeProvider>,
  );
const key = (k: string) => act(() => void fireEvent.keyDown(window, { key: k }));
const view = () => document.querySelector<HTMLElement>(".rsi-canvas")?.dataset.view;
const detailTitle = () => document.querySelector('[data-region="detail"] .k-detail-title')?.textContent ?? null;

describe("RSI tracker", () => {
  it("Live: the round's step timeline (rerun running), processes, agents, the communication log; Enter opens the step", async () => {
    renderAt("/rsi");
    await screen.findByRole("list", { name: "round steps" });
    expect(view()).toBe("live");
    expect(document.querySelectorAll(".rsi-tl-step")).toHaveLength(12);
    expect(document.querySelector(".rsi-tl-step.is-running")?.textContent).toMatch(/Re-run/);
    expect(screen.getByText(/python -m eval.rsi rerun/)).toBeInTheDocument();
    expect(await screen.findByRole("table", { name: "communication log" })).toBeInTheDocument();
    key("Enter");
    await waitFor(() => expect(detailTitle()).toMatch(/v002 · Re-run/));
    key("Escape");
    await waitFor(() => expect(detailTitle()).toBeNull());
  });

  it("1 / 2 / 3 switch the sub-view; Evolution draws the version tree, Enter opens the champion", async () => {
    renderAt("/rsi");
    await screen.findByRole("list", { name: "round steps" });
    key("2");
    await waitFor(() => expect(view()).toBe("evolution"));
    await waitFor(() => expect(document.querySelectorAll(".rsi-vnode").length).toBeGreaterThanOrEqual(4));
    expect(document.querySelector(".rsi-vnode.is-champion")?.textContent).toMatch(/v001/);
    expect(document.querySelector(".rsi-vnode.is-reference")).not.toBeNull();
    expect(document.querySelector(".rsi-vnode.is-inflight")?.textContent).toMatch(/v002.*rerun/);
    key("Enter");
    await waitFor(() => expect(detailTitle()).toMatch(/v001/));
    key("Escape");
    key("j");
    key("Enter");
    await waitFor(() => expect(detailTitle()).not.toMatch(/v001/));
    key("3");
    await waitFor(() => expect(view()).toBe("architecture"));
    await waitFor(() => expect(document.querySelectorAll(".rsi-step")).toHaveLength(12));
    expect(document.querySelector(".rsi-step.is-current")?.textContent).toMatch(/Re-run.*v002/);
    expect(document.querySelectorAll(".rsi-onode")).toHaveLength(5);
    expect(document.querySelector(".rsi-onode.is-harness")?.textContent).toMatch(/Harness H1/);
    expect(document.querySelectorAll(".rsi-zone-label")).toHaveLength(5);
    expect(document.querySelectorAll(".rsi-zdot").length).toBeGreaterThan(3);
    key("1");
    await waitFor(() => expect(view()).toBe("live"));
  });

  it("the command line: RSI arch <GO> opens Architecture", async () => {
    renderAt("/");
    const cmd = document.getElementById("cmdline") as HTMLInputElement;
    fireEvent.change(cmd, { target: { value: "RSI arch" } });
    fireEvent.keyDown(cmd, { key: "Enter" });
    await waitFor(() => expect(view()).toBe("architecture"));
  });
});

describe("RSI helpers", () => {
  const v = (id: string, parent: string | null, status: RsiVersion["status"]): RsiVersion => ({
    id, parent, status, title: null, hypothesis: null, changes: [], expected_change: null, created: null, author: null,
    rules_revision: "H1", reference: status === "reference", status_source: "", journal_status: null, score: null, steps: [],
    current_step: null, lesson: null, what_happened: null,
  });

  it("layoutRevision: depth → x, a parent centred on its children, champion lineage first", () => {
    const { placed } = layoutRevision([v("v001", null, "accepted"), v("v002", "v001", "rejected"), v("v003", "v001", "champion"), v("v004", "v003", "undecided")]);
    const at = Object.fromEntries(placed.map((p) => [p.v.id, p]));
    expect(at.v001.x).toBe(0);
    expect(at.v003.x).toBeGreaterThan(0);
    expect(at.v004.x).toBeGreaterThan(at.v003.x);
    expect(at.v003.y).toBeLessThan(at.v002.y); // champion branch above the rejected one
    expect(at.v001.y).toBe((at.v003.y + at.v002.y) / 2);
  });

  it("timeBins: days for a short span, months for a long one", () => {
    const e = (ts: string) => ({ version: "v", step: "s", zone: "explore" as const, state: "pass" as const, ts });
    expect(timeBins([e("2026-11-16T17:00:00Z"), e("2026-11-17T06:00:00Z")]).map((b) => b.label)).toEqual(["Nov 16", "Nov 17"]);
    expect(timeBins([e("2026-09-02T00:00:00Z"), e("2026-11-17T06:00:00Z")]).map((b) => b.label)).toEqual(["Sep", "Oct", "Nov"]);
    expect(timeBins([])).toEqual([]);
  });

  it("formatters", () => {
    expect(fmtD(0.05084)).toBe("0.0508");
    expect(fmtD(-0.0043)).toBe("−0.0043");
    expect(fmtD(null)).toBe("—");
    expect(fmtElapsed(42)).toBe("42s");
    expect(fmtElapsed(3725)).toBe("1h 02m");
  });
});
