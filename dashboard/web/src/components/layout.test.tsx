/**
 * DASH-UX-004 layout primitives: the one devbar line, key-value tables for the detail pane, the AppFrame (strip +
 * primary + optional detail), the stale-while-revalidate API cache and the overview helpers.
 */
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, cacheGet, clearApiCache, urlOf } from "../api/client";
import { createKeyRouter } from "../lib/keyboard";
import { seriesSpan, statusRows } from "../routes/Overview";
import overview from "../../mock/fixtures/overview.json";
import type { Overview as O } from "../api/types";
import { MemoryRouter } from "react-router-dom";
import { RowFocusProvider } from "../lib/rowFocus";
import { ShellProvider } from "../lib/shell";
import { AppFrame, countText } from "./AppFrame";
import { Banner, KvGrid } from "./ui";

afterEach(() => {
  vi.restoreAllMocks();
  clearApiCache();
});

describe("Devbar (one 16-px strip)", () => {
  it("shows the lead label, every sentence once, and the short tokens repeated only in the right-hand block", () => {
    render(
      <Banner label="UNVALIDATED" also={[{ label: "N = 0", text: "second sentence." }]}>
        first sentence.
      </Banner>,
    );
    const bar = screen.getByRole("note");
    expect(bar).toHaveAttribute("aria-label", "UNVALIDATED · N = 0");
    expect(bar.querySelector(".devbar-text")!.textContent).toBe("first sentence.second sentence.");
    expect(bar.querySelector(".devbar-text")).toHaveAttribute("title", "first sentence.  second sentence.");
    const toks = [...bar.querySelectorAll(".devbar-tokens > span:not(.bg)")].map((s) => s.textContent);
    expect(toks).toEqual(["UNVALIDATED", "N = 0"]);
  });
});

describe("KvGrid", () => {
  it("lays label | value pairs out `cols` per row, with the tooltip on both cells", () => {
    render(<KvGrid cols={2} label="kv" items={[["a", 1], ["b", "two", "tip b"], ["c", "3"]]} />);
    const t = screen.getByRole("table", { name: "kv" });
    const rows = t.querySelectorAll("tr");
    expect(rows.length).toBe(2);
    expect(rows[0].querySelectorAll("th").length).toBe(2);
    expect(t.querySelector('[data-kv="b"]')).toHaveAttribute("title", "tip b");
    expect(rows[1].querySelector("td[colspan='2']")).not.toBeNull();
  });
});

describe("AppFrame (strip + primary + optional detail)", () => {
  const wrap = (ui: React.ReactNode) =>
    render(
      <MemoryRouter>
        <ShellProvider>
          <RowFocusProvider>{ui}</RowFocusProvider>
        </ShellProvider>
      </MemoryRouter>,
    );
  it("renders ONE strip (app name · search · count · key hints) and ONE primary region; no detail without one", () => {
    wrap(
      <AppFrame app="ledger" search={{ q: "", setQ: () => {} }} count="3 records">
        <p>table</p>
      </AppFrame>,
    );
    expect(screen.getByRole("toolbar", { name: "Ledger strip" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Ledger" })).toBeInTheDocument();
    expect(screen.getByLabelText("Search Ledger")).toHaveAttribute("data-filter");
    expect(screen.getByText("3 records")).toBeInTheDocument();
    // red function bar: numbered actions + the app title
    const fn = screen.getByRole("toolbar", { name: "Ledger functions" });
    expect(fn).toHaveTextContent("1) Detail");
    expect(fn).toHaveTextContent("2) Export CSV");
    expect(screen.getByRole("note")).toHaveAttribute("aria-label", "UNVALIDATED · N = 0 · SIMULATION");
    expect([...document.querySelectorAll<HTMLElement>("[data-region]")].map((r) => r.dataset.region)).toEqual(["primary"]);
  });
  it("a detail adds exactly one region beside the primary (≤ 40 % wide) with a close button", () => {
    let closed = false;
    wrap(
      <AppFrame app="ledger" search={{ q: "", setQ: () => {} }} detail={{ title: "record seq 5", body: <p>kv</p> }} onClose={() => (closed = true)}>
        <p>table</p>
      </AppFrame>,
    );
    expect([...document.querySelectorAll<HTMLElement>("[data-region]")].map((r) => r.dataset.region)).toEqual(["primary", "detail"]);
    const sep = screen.getByRole("separator", { name: "resize primary / detail" });
    expect(Number(sep.getAttribute("aria-valuemin"))).toBeGreaterThanOrEqual(60);
    fireEvent.click(screen.getByRole("button", { name: "close detail" }));
    expect(closed).toBe(true);
  });
  it("table views are buttons of the ONE table (role tab), never side-by-side tables", () => {
    let v = "";
    wrap(
      <AppFrame app="recon" search={{ q: "", setQ: () => {} }} views={[{ key: "a", label: "breaks" }, { key: "b", label: "pairs" }]} view="a" onView={(k) => (v = k)}>
        <p>table</p>
      </AppFrame>,
    );
    expect(screen.getByRole("tab", { name: "11) breaks" })).toBeInTheDocument();
    expect(screen.getByRole("toolbar", { name: "Recon functions" })).toHaveTextContent("3) Next view");
    fireEvent.click(screen.getByRole("tab", { name: "12) pairs" }));
    expect(v).toBe("b");
  });
  it("countText: shown / total", () => {
    expect(countText(5, 5)).toBe("5 rows");
    expect(countText(2, 1234, "records")).toBe("2 / 1,234 records");
    expect(countText(null, null)).toBe("…");
  });
});

describe("API cache (first paint from the last response)", () => {
  it("urlOf learns the URL of a GET call without sending it; a successful GET is cached by URL", async () => {
    const spy = vi.spyOn(globalThis, "fetch");
    expect(urlOf(() => api.runs({ strategy: "x", limit: 5 }))).toBe("/api/backtest/runs?strategy=x&limit=5");
    expect(urlOf(() => api.createSession())).toBeNull();
    expect(spy).not.toHaveBeenCalled();
    spy.mockResolvedValue(new Response(JSON.stringify([{ name: "t" }]), { status: 200 }));
    await api.tables();
    expect(cacheGet("/api/data/tables")).toEqual([{ name: "t" }]);
    expect(JSON.parse(sessionStorage.getItem("qvr.c:/api/data/tables")!)).toEqual([{ name: "t" }]);
    clearApiCache();
    expect(cacheGet("/api/data/tables")).toBeUndefined();
  });
});

describe("table keys", () => {
  it("Space picks, y copies, o shows the raw record", () => {
    const r = createKeyRouter();
    expect(r.feed(" ", 0)).toEqual({ type: "toggleRow" });
    expect(r.feed("y", 0)).toEqual({ type: "copyCell" });
    expect(r.feed("o", 0)).toEqual({ type: "rawRecord" });
    // g o is the Overview app
    r.feed("g", 10);
    expect(r.feed("o", 20)).toEqual({ type: "goto", path: "/" });
  });
});

describe("overview helpers", () => {
  it("seriesSpan gives the first / last month of series partitions", () => {
    expect(seriesSpan(["SPX.2010-01", "VIX.2024-09", "SPXW.2015-03"])).toEqual(["2010-01", "2024-09"]);
    expect(seriesSpan(null)).toEqual([null, null]);
  });
  it("statusRows: ≈ 20 status rows, each pointing at an app; a broken chain fails its row", () => {
    const o = overview as unknown as O;
    const rows = statusRows({ o, hyps: [{ family: "F1", status: "killed" }, { family: "F3", status: "alive" }], agents: { available: false, error: "x", agents: [] } });
    expect(rows.length).toBeGreaterThanOrEqual(18);
    expect(rows.every((r) => r.app && r.to.startsWith("/"))).toBe(true);
    expect(rows.find((r) => r.id === "workers")!.status).toBe("fail");
    expect(rows.find((r) => r.id === "fam-F3")!.status).toBe("ok");
    const broken = statusRows({ o: { ...o, ledger: { ...o.ledger, chain_ok: false } } });
    expect(broken.find((r) => r.id === "ledger")!.status).toBe("fail");
  });
});
