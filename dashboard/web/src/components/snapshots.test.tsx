/**
 * Snapshot tests of three components against the mock fixtures (R-Peer-003: "snapshot tests whose diffs are
 * reviewed"). A diff in these snapshots is a visible UI change: review it, then `npx vitest -u`.
 */
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import heatmap from "../../mock/fixtures/heatmap.json";
import omsModel from "../../mock/fixtures/oms_model.json";
import sources from "../../mock/fixtures/sources.json";
import type { Heatmap, SourceInfo } from "../api/types";
import { LayeredGraph, collapseTransitions } from "../charts/Diagrams";
import { HeatMapChart, orderRows, parseThreshold } from "../charts/HeatMap";
import { RowFocusProvider } from "../lib/rowFocus";
import { divergingFill } from "../theme/palette";
import { DataTable } from "./DataTable";
import { DelayBadge } from "./ui";

const hm = heatmap as Heatmap;

describe("HeatMapChart (mock heatmap fixture)", () => {
  it("matches the snapshot", () => {
    const { container } = render(<HeatMapChart data={hm} mode="light" />);
    expect(container.innerHTML).toMatchSnapshot();
  });

  it("colours each cell by its t-stat through the diverging scale and shows the verdict glyph", () => {
    const { container } = render(<HeatMapChart data={hm} mode="light" />);
    const cell = hm.cells.find((c) => c.value !== null && c.value >= 2)!;
    const g = container.querySelector(`[data-cell="${cell.row}|${cell.col}"]`)!;
    expect(g.querySelector("rect")!.getAttribute("data-fill")).toBe(divergingFill(cell.value, "light"));
    expect(g.textContent).toContain("✓");
  });

  it("groups rows by family and sorts within a family by a column", () => {
    const rows = orderRows(hm, { by: "col", col: "whole", dir: "desc" });
    const fams = rows.map((r) => r.family);
    expect(fams).toEqual([...fams].sort());
    const val = (id: string) => hm.cells.find((c) => c.row === id && c.col === "whole")?.value ?? null;
    const f2 = rows.filter((r) => r.family === "F2").map((r) => val(r.id)).filter((v): v is number => v !== null);
    expect(f2).toEqual([...f2].sort((a, b) => b - a));
  });

  it("reads the pre-registered threshold from the legend", () => {
    expect(parseThreshold(hm.legend)).toBe(2);
    expect(parseThreshold("K1 t >= 3.0")).toBe(3);
    expect(parseThreshold("no threshold here")).toBe(2);
  });
});

describe("OMS lifecycle graph (mock oms_model fixture)", () => {
  it("matches the snapshot", () => {
    const edges = collapseTransitions(omsModel.transitions);
    const nodes = omsModel.states.map((s) => ({ id: s, label: s, kind: omsModel.terminal.includes(s) ? ("terminal" as const) : ("state" as const) }));
    const { container } = render(<LayeredGraph nodes={nodes} edges={edges} ariaLabel="lifecycle" nodeW={132} nodeH={30} edgeLabels={false} />);
    expect(container.innerHTML).toMatchSnapshot();
    expect(container.querySelectorAll("[data-node]")).toHaveLength(omsModel.states.length);
  });

  it("collapses 69 triples into one edge per (from, to)", () => {
    const edges = collapseTransitions(omsModel.transitions);
    const keys = new Set(edges.map((e) => `${e.from}>${e.to}`));
    expect(keys.size).toBe(edges.length);
    expect(edges.reduce((a, e) => a + (e.detail?.split(", ").length ?? 0), 0)).toBe(omsModel.transitions.length);
  });
});

describe("DataTable of sources (mock sources fixture)", () => {
  const cols = [
    { header: "source", accessorKey: "name" },
    { header: "table", accessorKey: "table" },
    {
      header: "delay",
      id: "dk",
      accessorFn: (s: SourceInfo) => (s.delay_seconds != null ? "REAL" : "ASSUMED"),
      cell: (c: { getValue: () => unknown }) => <DelayBadge kind={c.getValue() as "REAL" | "ASSUMED"} />,
    },
  ];

  it("matches the snapshot", () => {
    const { container } = render(
      <RowFocusProvider>
        <DataTable<SourceInfo> label="sources" data={sources as unknown as SourceInfo[]} columns={cols} height={200} />
      </RowFocusProvider>,
    );
    expect(container.innerHTML).toMatchSnapshot();
  });

  it("filters with the / filter box", () => {
    render(
      <RowFocusProvider>
        <DataTable<SourceInfo> label="sources" data={sources as unknown as SourceInfo[]} columns={cols} height={200} />
      </RowFocusProvider>,
    );
    fireEvent.change(screen.getByLabelText("Filter sources"), { target: { value: "fred" } });
    expect(screen.getByText(/^2 \/ 21 rows/)).toBeInTheDocument();
  });
});
