/**
 * Integration (DASH-UX-004): the app against the msw mock API in node (same handlers as `npm run dev:mock`).
 * One app = one job = one table: every app renders a strip + ONE primary region (+ at most ONE detail pane);
 * sum-type rendering, the one devbar line, the keyboard layer (g + letter, Enter / Esc / Tab, ? / F1), the palette.
 */
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { MemoryRouter } from "react-router-dom";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";
import { handlers } from "../mock/handlers";
import { App } from "./App";
import { APPS } from "./apps/registry";
import { clearApiCache } from "./api/client";
import { ThemeProvider } from "./theme/theme";

const server = setupServer(...handlers.map((h) => h));
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => {
  server.resetHandlers();
  clearApiCache();
});
afterAll(() => server.close());

let realFetch: typeof fetch;
beforeAll(() => {
  realFetch = globalThis.fetch;
  globalThis.fetch = ((input: RequestInfo | URL, init?: RequestInit) =>
    realFetch(typeof input === "string" && input.startsWith("/") ? `${window.location.origin}${input}` : input, init)) as typeof fetch;
});
afterAll(() => {
  globalThis.fetch = realFetch;
});

function renderAt(path: string) {
  return render(
    <ThemeProvider initial="light">
      <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <App />
      </MemoryRouter>
    </ThemeProvider>,
  );
}

const regions = () => [...document.querySelectorAll<HTMLElement>("[data-region]")].map((r) => r.dataset.region);
const appLabel = () => document.querySelector("[data-app-label]")?.textContent;
const key = (k: string, o: Partial<KeyboardEventInit> = {}) => act(() => void fireEvent.keyDown(window, { key: k, ...o }));

/** The primary view finished loading: a table with a row count, or the app's empty / error state. */
function settled(): boolean {
  const p = document.querySelector('[data-region="primary"]');
  if (!p) return false;
  if (p.querySelector('[data-state="empty"], [role="alert"]')) return true;
  const count = document.querySelector("[data-rowcount]")?.textContent?.trim() ?? "…";
  return (p.querySelector("table.prt") !== null || p.querySelector("svg [data-cell]") !== null) && !count.startsWith("…") && p.querySelector('[data-state="loading"]') === null;
}

/** Assert the DASH-UX-004 invariant on the current screen: ≤ 2 regions (primary [+ detail]), no pane grid, no tiles. */
function assertRegions(where: string) {
  const r = regions();
  expect(r.length, `${where}: regions ${r.join(",")}`).toBeGreaterThanOrEqual(1);
  expect(r.length, `${where}: regions ${r.join(",")}`).toBeLessThanOrEqual(2);
  expect(r[0], where).toBe("primary");
  if (r.length === 2) expect(r[1], where).toBe("detail");
  expect(document.querySelectorAll(".k-app, [data-pane], [data-tile], .k-pane-box").length, `${where}: pane grid / tiles`).toBe(0);
  expect(document.querySelectorAll("[data-strip]").length, `${where}: one strip`).toBe(1);
}

describe("primary + detail invariant", () => {
  it(
    "no app renders more than two regions — on load, and after j + Enter opens the detail pane",
    async () => {
      const opened: string[] = [];
      for (const a of APPS) {
        const { unmount } = renderAt(a.path);
        await waitFor(() => expect(appLabel()).toBe(a.label), { timeout: 3000 });
        // wait for the first primary table (or the app's empty / error state)
        await waitFor(() => expect(settled(), a.id).toBe(true), { timeout: 5000 });
        assertRegions(`${a.id} on load`);
        key("j");
        key("Enter");
        await new Promise((r) => setTimeout(r, 30));
        assertRegions(`${a.id} after Enter`);
        if (regions().length === 2) opened.push(a.id);
        // Esc closes the detail pane again
        key("Escape");
        await waitFor(() => expect(regions().length).toBe(1));
        unmount();
        clearApiCache();
      }
      // Enter really opens a detail pane in the table apps
      for (const id of ["tables", "sources", "snapshots", "hypotheses", "ranking", "features", "runs", "gates", "configs", "ledger", "jobs", "lifecycle"]) expect(opened, id).toContain(id);
    },
    120_000,
  );

  it("deep links open the detail pane of their app (still ≤ 2 regions)", async () => {
    for (const [path, label, detail] of [
      ["/research/F3-000012", "Hypotheses", /F3-000012/],
      ["/backtest/runs/run-0001-toy_fixed", "Runs", /run-0001-toy_fixed/],
      ["/data/tables/bars_1m", "Tables", /bars_1m/],
      ["/jobs/job-0003", "Jobs", /job-0003/],
      ["/ledger?seq=5", "Ledger", /seq 5/],
    ] as const) {
      const { unmount } = renderAt(path);
      await waitFor(() => expect(appLabel()).toBe(label));
      await waitFor(() => expect(regions()).toEqual(["primary", "detail"]));
      expect(document.querySelector('[data-region="detail"] .k-detail-title')?.textContent).toMatch(detail);
      assertRegions(path);
      unmount();
    }
  });

  it("old tab URLs land on the app (/etl?tab=recon → Recon, /execution?tab=lifecycle → Lifecycle, /backtest → Runs)", async () => {
    for (const [path, label] of [
      ["/etl?tab=recon", "Recon"],
      ["/execution?tab=lifecycle", "Lifecycle"],
      ["/backtest", "Runs"],
    ] as const) {
      const { unmount } = renderAt(path);
      await waitFor(() => expect(appLabel()).toBe(label));
      unmount();
    }
  });
});

describe("apps (mock API)", () => {
  it("Overview: ONE status table (≈ 20 rows); Enter on a row jumps to its app", async () => {
    renderAt("/");
    expect(screen.getAllByRole("status").some((e) => e.dataset.state === "loading")).toBe(true);
    const t = await screen.findByRole("table", { name: "status" });
    expect(t).toBeInTheDocument();
    await waitFor(() => expect(document.querySelector("[data-rowcount]")!.textContent).toMatch(/^(1[8-9]|2[0-4]) rows$/));
    expect(document.querySelectorAll('[data-region="primary"] table.prt').length).toBe(1);
    // two-level column groups
    expect(t.querySelectorAll("thead tr").length).toBe(2);
    expect(screen.getByText("go to (Enter)")).toBeInTheDocument();
    key("j"); // first row = snapshot → Snapshots
    key("Enter");
    await waitFor(() => expect(appLabel()).toBe("Snapshots"));
  });

  it("Overview says 'hub unreachable' when the proxy reports the hub down", async () => {
    server.use(http.get("*/api/overview/agents", () => HttpResponse.json({ available: false, error: "ConnectionRefusedError: refused", source: "x", fetched_at: "2026-11-16T00:00:00+00:00", agents: [] })));
    renderAt("/");
    await screen.findByRole("table", { name: "status" });
    const rowcount = () => document.querySelector("[data-rowcount]")!.textContent ?? "";
    await waitFor(() => expect(rowcount()).toMatch(/rows/));
    // jsdom paints no virtual rows: search narrows the row model, the count proves the row exists
    fireEvent.change(screen.getByLabelText("Search Overview"), { target: { value: "hub unreachable" } });
    await waitFor(() => expect(rowcount()).toMatch(/^1 \/ \d+ rows$/));
  });

  it("Sim orders: a session is reused or created, `n` opens the ticket in the detail pane (the only second region)", async () => {
    renderAt("/execution/orders");
    await waitFor(() => expect(appLabel()).toBe("Sim orders"));
    await screen.findByRole("table", { name: "session orders" });
    await waitFor(() => expect((screen.getByRole("combobox", { name: "session" }) as HTMLSelectElement).value).not.toBe(""));
    key("n");
    expect(await screen.findByRole("button", { name: /Submit BUY/ })).toBeInTheDocument();
    assertRegions("ticket");
    key("Escape");
    await waitFor(() => expect(regions()).toEqual(["primary"]));
  });

  it("Risk: gateway checks are the table; `v` switches the same table to the limits", async () => {
    renderAt("/execution/risk");
    await screen.findByRole("table", { name: "risk checks" });
    key("v");
    await screen.findByRole("table", { name: "limits" });
    expect(screen.queryByRole("table", { name: "risk checks" })).toBeNull();
  });

  it("Vol agent: EXPLORATION fact on the devbar; the grid is a table with payoff column groups; i opens the statistics", async () => {
    renderAt("/research/volagent");
    await screen.findByRole("table", { name: "vol-agent grid" }, { timeout: 5000 });
    await waitFor(() => expect(document.querySelector(".bb-honesty")!.getAttribute("aria-label")).toContain("EXPLORATION"));
    expect(screen.getAllByRole("columnheader").some((h) => h.textContent === "P1")).toBe(true);
    key("i");
    expect(await screen.findByText("PBO (all variants)")).toBeInTheDocument();
    expect(screen.getByText("DSR best cell (N=16)")).toBeInTheDocument();
  });

  it("Vol agent: round 2 (exit/rehedge rule) is the second block, with its cost decomposition and verdict", async () => {
    renderAt("/research/volagent");
    await screen.findByRole("table", { name: "vol-agent grid" }, { timeout: 5000 });
    fireEvent.click(screen.getByRole("tab", { name: /Round 2/ }));
    const grid = await screen.findByRole("table", { name: "vol-agent round 2" });
    await waitFor(() => expect(grid.getAttribute("aria-rowcount")).toBe("6"));
    expect(screen.getAllByRole("columnheader").some((h) => h.textContent === "group 1 SR 1x" || h.textContent?.startsWith("g1"))).toBe(true);
    expect(screen.getByRole("table", { name: "round 2 cost decomposition" }).getAttribute("aria-rowcount")).toBe("6");
    expect(screen.getByText(/nothing qualifies/)).toBeInTheDocument();
    key("i");
    expect(await screen.findByText("G1 reproduces P1")).toBeInTheDocument();
  });

  it("Heat map: the chart app, its table view one `v` away", async () => {
    renderAt("/research/heatmap");
    await waitFor(() => expect(document.querySelector('[data-cell="F3-000012|whole"], [data-cell]')).not.toBeNull(), { timeout: 5000 });
    key("v");
    await screen.findByRole("table", { name: "heat map table" });
  });

  it("an API error renders the error state with the contract's code and message", async () => {
    server.use(http.get("*/api/research/ranking", () => HttpResponse.json({ error: { code: "catalog_missing", message: "dashboard/catalog/models.yaml not found" } }, { status: 503 })));
    renderAt("/research/ranking");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("catalog_missing");
    expect(alert).toHaveTextContent("models.yaml not found");
    assertRegions("error");
  });

  it("an empty list renders the empty state", async () => {
    server.use(http.get("*/api/research/features", () => HttpResponse.json([])));
    renderAt("/research/features");
    expect(await screen.findByText("The feature registry is empty.")).toBeInTheDocument();
  });
});

describe("keyboard, command line, help, theme", () => {
  it("g + letter switches apps (g t Tables, g M ML candidates); j + Enter opens the detail; Tab moves primary ↔ detail; Esc closes", async () => {
    renderAt("/");
    await screen.findByRole("table", { name: "status" });
    key("g");
    key("t");
    await waitFor(() => expect(appLabel()).toBe("Tables"));
    await screen.findByText("13 rows");
    key("j");
    key("Enter");
    await waitFor(() => expect(regions()).toEqual(["primary", "detail"]));
    const primary = document.querySelector('[data-region="primary"] .prt-scroll') as HTMLElement;
    primary.focus();
    key("Tab");
    expect(document.activeElement?.closest('[data-region="detail"]')).not.toBeNull();
    act(() => void fireEvent.keyDown(document.activeElement!, { key: "Tab" }));
    expect(document.activeElement?.closest('[data-region="primary"]')).not.toBeNull();
    key("Escape");
    await waitFor(() => expect(regions()).toEqual(["primary"]));
    key("g");
    key("M", { shiftKey: true });
    await waitFor(() => expect(appLabel()).toBe("ML candidates"));
  });

  it("help overlay: ? and F1 open it with the CURRENT app's shortcuts first; Esc closes", async () => {
    renderAt("/execution/orders");
    await waitFor(() => expect(appLabel()).toBe("Sim orders"));
    key("?");
    const dlg = screen.getByRole("dialog", { name: "keyboard shortcuts" });
    expect(within(dlg).getByRole("table", { name: "Sim orders (this app)" })).toHaveTextContent("order ticket");
    for (const k of ["j", "h", "/", "Enter", "Esc", "y", "o", "Space", ":", "Tab", "F2", "F10", "HYPO [id]", "LDGR [seq]"]) expect(within(dlg).getAllByText(k, { selector: "kbd" }).length, k).toBeGreaterThan(0);
    expect(within(dlg).getByRole("table", { name: "Mnemonics (also g then a letter; case matters)" }).querySelectorAll("tr").length).toBe(APPS.length + 1);
    expect(within(dlg).getByRole("table", { name: "Command line (top line; Enter = <GO>)" })).toHaveTextContent("901)");
    key("Escape");
    expect(screen.queryByRole("dialog", { name: "keyboard shortcuts" })).toBeNull();
    key("F1");
    expect(screen.getByRole("dialog", { name: "keyboard shortcuts" })).toBeInTheDocument();
    key("F1");
    expect(screen.queryByRole("dialog", { name: "keyboard shortcuts" })).toBeNull();
    key("/", { ctrlKey: true });
    expect(screen.getByRole("dialog", { name: "keyboard shortcuts" })).toBeInTheDocument();
  });

  it("command line: ':' focuses it, a mnemonic + Enter (<GO>) runs the function, args open the detail; Ctrl-K focuses it", async () => {
    renderAt("/");
    await screen.findByRole("table", { name: "status" });
    const cmd = screen.getByRole("combobox", { name: "command" });
    key(":");
    expect(document.activeElement).toBe(cmd);
    fireEvent.change(cmd, { target: { value: "ORD" } });
    expect(within(screen.getByRole("listbox", { name: "results" })).getAllByRole("option")[0]).toHaveTextContent("ORD");
    fireEvent.keyDown(cmd, { key: "Enter" });
    await waitFor(() => expect(appLabel()).toBe("Sim orders"));
    key("k", { ctrlKey: true });
    expect(document.activeElement).toBe(cmd);
    fireEvent.change(cmd, { target: { value: "HYPO F3-000012" } });
    fireEvent.keyDown(cmd, { key: "Enter" });
    await waitFor(() => expect(appLabel()).toBe("Hypotheses"));
    await waitFor(() => expect(document.querySelector('[data-region="detail"] .k-detail-title')).toHaveTextContent("F3-000012"));
    fireEvent.change(cmd, { target: { value: "LDGR 5" } });
    fireEvent.keyDown(cmd, { key: "Enter" });
    await waitFor(() => expect(document.querySelector('[data-region="detail"] .k-detail-title')).toHaveTextContent("seq 5"));
    fireEvent.change(cmd, { target: { value: "help" } });
    fireEvent.keyDown(cmd, { key: "Enter" });
    expect(screen.getByRole("dialog", { name: "keyboard shortcuts" })).toBeInTheDocument();
  });

  it("command line autocomplete finds tables from the API and opens the table's detail pane", async () => {
    renderAt("/");
    const cmd = screen.getByRole("combobox", { name: "command" });
    key(":");
    fireEvent.change(cmd, { target: { value: "bars_1m" } });
    await waitFor(() => expect(within(screen.getByRole("listbox", { name: "results" })).getAllByRole("option")[0]).toHaveTextContent("bars_1m"));
    fireEvent.keyDown(cmd, { key: "Enter" });
    await waitFor(() => expect(document.querySelector('[data-region="detail"] .k-detail-title')).toHaveTextContent("bars_1m"));
  });

  it("numbers: a digit starts a number on the command line; N + <GO> runs action N), tab 1N) or focuses row N)", async () => {
    renderAt("/execution/risk");
    await screen.findByRole("table", { name: "risk checks" });
    const fn = screen.getByRole("toolbar", { name: "Risk functions" });
    expect(fn).toHaveTextContent("1) Detail");
    expect(fn).toHaveTextContent("2) Export CSV");
    expect(fn).toHaveTextContent("3) Next view");
    expect(screen.getByRole("tab", { name: "12) limits" })).toBeInTheDocument();
    const cmd = screen.getByRole("combobox", { name: "command" }) as HTMLInputElement;
    key("1"); // later digits are typed into the focused field itself
    expect(document.activeElement).toBe(cmd);
    expect(cmd.value).toBe("1");
    fireEvent.change(cmd, { target: { value: "12" } });
    fireEvent.keyDown(cmd, { key: "Enter" });
    await screen.findByRole("table", { name: "limits" });
    fireEvent.change(cmd, { target: { value: "11" } });
    fireEvent.keyDown(cmd, { key: "Enter" });
    await screen.findByRole("table", { name: "risk checks" });
    fireEvent.change(cmd, { target: { value: "23" } });
    fireEvent.keyDown(cmd, { key: "Enter" });
    await waitFor(() => expect(screen.getByRole("status", { name: "status line" })).toHaveTextContent("23) row 3 of"));
    fireEvent.change(cmd, { target: { value: "2" } });
    fireEvent.keyDown(cmd, { key: "Enter" });
    await waitFor(() => expect(screen.getByRole("status", { name: "status line" })).toHaveTextContent(/exported \d+ rows to CSV/));
  });

  it("F-keys: F2 Overview · F3 Data · F4 Research · F5 Backtest · F6 Execution · F7 PnL · F8 Ledger · F9 Jobs · F10 Agents; Esc goes back", async () => {
    renderAt("/");
    await screen.findByRole("table", { name: "status" });
    for (const [k, label] of [
      ["F3", "Tables"],
      ["F4", "Hypotheses"],
      ["F5", "Runs"],
      ["F6", "Sim orders"],
      ["F7", "PnL compare"],
      ["F8", "Ledger"],
      ["F9", "Jobs"],
      ["F10", "Agents"],
      ["F2", "Overview"],
    ] as const) {
      key(k);
      await waitFor(() => expect(appLabel()).toBe(label));
    }
    key("Escape");
    await waitFor(() => expect(appLabel()).toBe("Agents"));
  });

  it("rail: 40 px, one mnemonic per app with the label + chord as tooltip", async () => {
    renderAt("/");
    const rail = screen.getByRole("navigation", { name: "apps" });
    expect(rail).toHaveStyle({ width: "40px" });
    const links = within(rail).getAllByRole("link");
    expect(links.length).toBe(APPS.length);
    expect(links[0]).toHaveTextContent("OVRV");
    expect(links[0].getAttribute("title")).toMatch(/^OVRV — Overview: .*\(g o\)$/);
  });

  it("honesty: ONE amber line under the red function bar (UNVALIDATED · N = 0 · SIMULATION); api status on the top line", async () => {
    renderAt("/");
    await screen.findByRole("table", { name: "status" });
    expect(document.querySelectorAll(".devbar").length).toBe(0);
    const lines = document.querySelectorAll(".bb-honesty");
    expect(lines.length).toBe(1);
    const line = lines[0] as HTMLElement;
    expect(line.previousElementSibling?.classList.contains("bb-fnbar")).toBe(true);
    expect(line.getAttribute("aria-label")).toBe("UNVALIDATED · N = 0 · SIMULATION");
    await waitFor(() => expect(document.querySelector('.bb-top [data-api="up"]')).not.toBeNull());
    expect(await within(line).findByText(/hypotheses closed, 0 scored trials/)).toBeInTheDocument();
  });

  it("one theme: pure black, `t` does nothing", async () => {
    renderAt("/");
    await screen.findByRole("table", { name: "status" });
    expect(document.documentElement.dataset.theme).toBe("dark");
    key("t");
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("/ focuses the strip search; typing there does not trigger shortcuts; Enter returns to the rows", async () => {
    renderAt("/ledger");
    await screen.findByRole("table", { name: "ledger" });
    key("/");
    const f = screen.getByLabelText("Search Ledger");
    expect(document.activeElement).toBe(f);
    act(() => {
      fireEvent.keyDown(f, { key: "g" });
      fireEvent.keyDown(f, { key: "t" });
    });
    expect(appLabel()).toBe("Ledger");
    fireEvent.change(f, { target: { value: "genesis" } });
    await waitFor(() => expect(document.querySelector("[data-rowcount]")!.textContent).toMatch(/^\d+ \/ \d+ records/));
    fireEvent.keyDown(f, { key: "Enter" });
    expect(document.activeElement?.classList.contains("prt-scroll")).toBe(true);
  });
});
