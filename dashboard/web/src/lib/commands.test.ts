import { describe, expect, it } from "vitest";
import { PAGES, ledgerSeqCommand, rankCommands, scoreToken, type CommandItem } from "./commands";

const items: CommandItem[] = [
  ...PAGES,
  { kind: "table", label: "bars_1m", sub: "1 rows", path: "/data/tables/bars_1m" },
  { kind: "table", label: "vix_term", sub: "rows", path: "/data/tables/vix_term" },
  { kind: "hypothesis", label: "F3-000012", sub: "F3 · killed · VIX term carry", path: "/research/F3-000012" },
  { kind: "hypothesis", label: "F1-000003", sub: "F1 · killed · ES overnight", path: "/research/F1-000003" },
  { kind: "run", label: "run-toy_fixed-7", sub: "toy_fixed · succeeded", path: "/backtest/runs/run-toy_fixed-7" },
  { kind: "instrument", label: "VX.c.0", sub: "vx_futures", path: "/data/tables/vx_futures?instrument=VX.c.0" },
];

describe("command palette ranking", () => {
  it("token scores: exact > prefix > word prefix > substring > subsequence > none", () => {
    const s = (q: string) => scoreToken(q, "Research · heat map");
    expect(scoreToken("research · heat map", "Research · heat map")).toBe(1000);
    expect(s("res")).toBeGreaterThan(s("heat"));
    expect(s("heat")).toBeGreaterThan(s("eat"));
    expect(s("eat")).toBeGreaterThan(s("rhm"));
    expect(s("rhm")).toBeGreaterThan(0);
    expect(s("zzz")).toBe(0);
  });
  it("empty query lists apps first", () => {
    expect(rankCommands("", items)[0].path).toBe("/");
  });
  it("finds hypotheses, tables, runs and instruments by id fragments", () => {
    expect(rankCommands("F3-0", items)[0].label).toBe("F3-000012");
    expect(rankCommands("vix", items).map((i) => i.label)).toContain("vix_term");
    expect(rankCommands("toy", items)[0].kind).toBe("run");
    expect(rankCommands("VX.c", items)[0].label).toBe("VX.c.0");
  });
  it("multiple tokens must all match (AND); kind names count", () => {
    const r = rankCommands("killed F1", items);
    expect(r[0].label).toBe("F1-000003");
    expect(r.every((i) => i.kind === "hypothesis")).toBe(true);
    expect(rankCommands("table vix", items)[0].label).toBe("vix_term");
  });
  it("apps are reachable by name", () => {
    expect(rankCommands("ledger", items)[0].path).toBe("/ledger");
    expect(rankCommands("gates", items)[0].path).toBe("/backtest/gates");
    expect(rankCommands("sim fills", items)[0].path).toBe("/execution/fills");
    expect(rankCommands("heat", items)[0].path).toBe("/research/heatmap");
  });
  it("ledger seqs: '120', 'seq 120', '#120'", () => {
    expect(ledgerSeqCommand("120")?.path).toBe("/ledger?seq=120");
    expect(ledgerSeqCommand("seq 7")?.path).toBe("/ledger?seq=7");
    expect(ledgerSeqCommand("#7")?.path).toBe("/ledger?seq=7");
    expect(ledgerSeqCommand("F3")).toBeNull();
  });
});
