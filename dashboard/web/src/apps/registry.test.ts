import { describe, expect, it } from "vitest";
import { APP_COMMANDS, rankCommands } from "../lib/commands";
import { GOTO, shortcutGroups } from "../lib/keyboard";
import { parseCommand } from "../lib/command";
import { APPS, APP_BY_ID, APP_BY_MN, FKEYS, GOTO_APPS, appForPath } from "./registry";

/** The apps the DASH-UX-004 brief lists (each a single primary view). */
const BRIEF = ["Overview", "Tables", "Instruments + as-of", "Sources", "Snapshots", "Raw store", "Quarantine", "Gaps", "Recon", "Builds", "Hypotheses", "Heat map", "Ranking", "Features", "ML candidates", "Sweeps", "Vol agent", "Runs", "Gates", "Configs", "Sim orders", "Sim fills", "Sim positions", "Risk", "Audit chain", "Lifecycle", "PnL compare", "Ledger", "Audits", "Jobs", "Agents"];

describe("app registry", () => {
  it("has every app of the brief (+ Pipeline, Exec model), ids / paths / chord keys / rail marks unique", () => {
    const labels = APPS.map((a) => a.label);
    for (const b of BRIEF) expect(labels, b).toContain(b);
    expect(APPS.length).toBe(BRIEF.length + 3); // + Pipeline, Exec model, RSI tracker (DASH-RSI-001)
    for (const k of ["id", "path", "key", "initials"] as const) expect(new Set(APPS.map((a) => a[k])).size, k).toBe(APPS.length);
    for (const a of APPS) {
      expect(a.initials, a.id).toMatch(/^[A-Z][A-Za-z]$/);
      expect(a.key, a.id).toMatch(/^[a-zA-Z]$/);
      expect(APP_BY_ID[a.id]).toBe(a);
      expect(GOTO_APPS[a.key]).toBe(a);
      expect(GOTO[a.key]).toEqual({ path: a.path, label: a.label });
    }
  });

  it("every app has a unique Bloomberg mnemonic (the brief's set); F2–F10 map onto the main functions", () => {
    for (const mn of ["OVRV", "DATA", "INST", "SRC", "SNAP", "RAW", "QUAR", "GAPS", "RECN", "BLD", "HYPO", "HEAT", "RANK", "FEAT", "ML", "SWP", "VOL", "RUNS", "GATE", "CFG", "ORD", "FILL", "POS", "RISK", "AUD", "LIFE", "PNL", "LDGR", "AUDT", "JOBS", "AGNT", "RSI"]) expect(APP_BY_MN[mn], mn).toBeDefined();
    expect(new Set(APPS.map((a) => a.mn)).size).toBe(APPS.length);
    expect(Object.keys(FKEYS)).toEqual(["F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10"]);
    expect(FKEYS.F2).toBe("overview");
    expect(FKEYS.F10).toBe("agents");
  });

  it("command line: mnemonic [args] <GO>, numbers, HELP", () => {
    const go = (t: string) => {
      const c = parseCommand(t);
      return c.type === "go" ? c.path : c.type;
    };
    expect(go("hypo")).toBe("/research");
    expect(go("HYPO f3-000012")).toBe("/research/F3-000012");
    expect(go("LDGR 185")).toBe("/ledger?seq=185");
    expect(go("DATA bars_1m")).toBe("/data/tables/bars_1m");
    expect(go("INST bars_1m ES.c.0")).toBe("/data/instruments?table=bars_1m&sel=ES.c.0");
    expect(go("RUNS run-1")).toBe("/backtest/runs/run-1");
    expect(go("GATE x.json")).toBe("/backtest/gates?file=x.json");
    expect(go("ORD")).toBe("/execution/orders");
    expect(go("AUDT")).toBe("/ledger/audits");
    expect(go("RSI")).toBe("/rsi");
    expect(go("rsi evo")).toBe("/rsi/evolution");
    expect(go("RSI arch")).toBe("/rsi/architecture");
    expect(parseCommand("23")).toEqual({ type: "number", n: 23 });
    expect(parseCommand("help").type).toBe("help");
    expect(parseCommand("zzzz").type).toBe("unknown");
  });

  it("only Heat map and PnL compare are chart apps; every other app is one table", () => {
    expect(APPS.filter((a) => a.kind === "chart+table").map((a) => a.id).sort()).toEqual(["heatmap", "pnl"]);
  });

  it("deep routes map onto their app (detail pane routes)", () => {
    expect(appForPath("/")?.id).toBe("overview");
    expect(appForPath("/research/F3-000012")?.id).toBe("hypotheses");
    expect(appForPath("/research/heatmap")?.id).toBe("heatmap");
    expect(appForPath("/backtest/runs/abc")?.id).toBe("runs");
    expect(appForPath("/backtest")?.id).toBe("runs");
    expect(appForPath("/data/tables/bars_1m")?.id).toBe("tables");
    expect(appForPath("/data/instruments")?.id).toBe("instruments");
    expect(appForPath("/execution")?.id).toBe("orders");
    expect(appForPath("/ledger/audits")?.id).toBe("audits");
    expect(appForPath("/jobs/job-1")?.id).toBe("jobs");
  });

  it("the palette lists apps, fuzzy: 'orders' → Sim orders, 'qu' → Quarantine, 'hm' → Heat map", () => {
    expect(APP_COMMANDS.length).toBe(APPS.length);
    expect(APP_COMMANDS.every((c) => c.kind === "app")).toBe(true);
    expect(rankCommands("orders", APP_COMMANDS)[0].label).toBe("Sim orders");
    expect(rankCommands("qu", APP_COMMANDS)[0].label).toBe("Quarantine");
    expect(rankCommands("heat", APP_COMMANDS)[0].label).toBe("Heat map");
    expect(rankCommands("hm", APP_COMMANDS).map((c) => c.label)).toContain("Heat map");
  });

  it("help groups: the current app's keys first, then table, window and the g chords of every app", () => {
    const g = shortcutGroups(APP_BY_ID.orders);
    expect(g[0].title).toBe("Sim orders (this app)");
    expect(g[0].items.some((i) => i.keys.includes("n"))).toBe(true);
    const all = g.flatMap((x) => x.items.flatMap((i) => i.keys));
    for (const k of ["j", "k", "h", "l", "/", "Enter", "Esc", "y", "o", "Space", ":", "Tab", "?", "F1", "F2", "F10", "MNEMONIC"]) expect(all, k).toContain(k);
    expect(all).not.toContain("t"); // no theme toggle: one black theme
    expect(g.at(-1)!.items.length).toBe(APPS.length);
    expect(shortcutGroups()[0].title).toMatch(/^Table/);
  });
});
