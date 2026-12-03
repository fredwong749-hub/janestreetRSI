/**
 * PRT behaviours of DataTable in jsdom. jsdom has no layout, so the scroll element's size is stubbed to let the
 * virtualizer paint rows.
 */
import { act, fireEvent, render, screen } from "@testing-library/react";
import { useEffect } from "react";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { RowFocusProvider, useRowFocusRegistry } from "../lib/rowFocus";
import { DataTable, type ColumnDef } from "./DataTable";

const saved: Record<string, PropertyDescriptor | undefined> = {};
beforeAll(() => {
  for (const [k, v] of [["offsetHeight", 600], ["offsetWidth", 800], ["clientHeight", 600]] as const) {
    saved[k] = Object.getOwnPropertyDescriptor(HTMLElement.prototype, k);
    Object.defineProperty(HTMLElement.prototype, k, { configurable: true, get: () => v });
  }
});
afterAll(() => {
  for (const [k, d] of Object.entries(saved)) if (d) Object.defineProperty(HTMLElement.prototype, k, d);
});

interface Row {
  id: string;
  sym: string;
  qty: number;
  px: number;
}
const DATA: Row[] = [
  { id: "a", sym: "ES", qty: 3, px: 5100.25 },
  { id: "b", sym: "VX", qty: -2, px: 17.5 },
  { id: "c", sym: "SPX", qty: 10, px: 5101 },
];
const cols: ColumnDef<Row, unknown>[] = [
  { header: "sym", accessorKey: "sym" },
  { header: "position", columns: [{ header: "qty", accessorKey: "qty" }, { header: "px", accessorKey: "px" }] },
];

let registry: ReturnType<typeof useRowFocusRegistry> = null;
function Grab() {
  const r = useRowFocusRegistry();
  useEffect(() => {
    registry = r;
  }, [r]);
  return null;
}

function renderTable(data = DATA, extra: Partial<Parameters<typeof DataTable<Row>>[0]> = {}) {
  return render(
    <RowFocusProvider>
      <Grab />
      <DataTable<Row> label="pos" data={data} columns={cols} height={300} getRowId={(r) => r.id} {...extra} />
    </RowFocusProvider>,
  );
}
const bodyRows = () => Array.from(document.querySelectorAll<HTMLTableRowElement>("tbody tr.r"));
const symOrder = () => bodyRows().map((r) => r.cells[1].textContent);

describe("DataTable (partial-render table)", () => {
  it("two-level header from column groups; numbers right-aligned", () => {
    renderTable();
    const head = document.querySelectorAll("thead tr");
    expect(head).toHaveLength(2);
    const group = screen.getByText("position").closest("th")!;
    expect(group).toHaveAttribute("colspan", "2");
    expect(group.className).toContain("group");
    expect(bodyRows()).toHaveLength(3);
    expect(bodyRows()[0].cells[2].className).toContain("text-right");
    expect(bodyRows()[0].cells[1].className).not.toContain("text-right");
  });

  it("single-column sort: click sorts ascending, a second click reverses, another column replaces it", () => {
    renderTable();
    const qty = document.querySelector('th[data-col="qty"]')!;
    fireEvent.click(qty);
    expect(qty).toHaveAttribute("aria-sort", "ascending");
    expect(symOrder()).toEqual(["VX", "ES", "SPX"]);
    fireEvent.click(qty);
    expect(qty).toHaveAttribute("aria-sort", "descending");
    expect(symOrder()).toEqual(["SPX", "ES", "VX"]);
    fireEvent.click(document.querySelector('th[data-col="sym"]')!);
    expect(qty).toHaveAttribute("aria-sort", "none");
    expect(symOrder()).toEqual(["ES", "SPX", "VX"]);
  });

  it("as-you-type filter narrows the rows and reports the count; Esc clears it", () => {
    renderTable();
    const f = screen.getByLabelText("Filter pos");
    fireEvent.change(f, { target: { value: "s" } });
    expect(symOrder()).toEqual(["ES", "SPX"]);
    expect(screen.getByText(/^2 \/ 3 rows/)).toBeInTheDocument();
    fireEvent.keyDown(f, { key: "Escape" });
    expect(symOrder()).toHaveLength(3);
  });

  it("row + cell focus: click focuses a cell; j/l/k/End move it (registry = the global key layer)", () => {
    renderTable();
    fireEvent.click(bodyRows()[0].cells[1]);
    expect(bodyRows()[0]).toHaveAttribute("data-focused", "true");
    expect(bodyRows()[0].cells[1]).toHaveAttribute("data-focused", "true");
    act(() => registry!.active()!.nav("down"));
    act(() => registry!.active()!.nav("right"));
    expect(bodyRows()[1]).toHaveAttribute("data-focused", "true");
    expect(bodyRows()[1].cells[2]).toHaveAttribute("data-focused", "true");
    expect(bodyRows()[0]).not.toHaveAttribute("data-focused");
    act(() => registry!.explicit()!.nav("end"));
    expect(bodyRows()[2]).toHaveAttribute("data-focused", "true");
    act(() => registry!.active()!.nav("up"));
    expect(bodyRows()[1]).toHaveAttribute("data-focused", "true");
    expect(screen.getByText(/row 2/)).toBeInTheDocument();
  });

  it("s sorts by the focused column; Enter opens the focused row", () => {
    let opened: Row | null = null;
    renderTable(DATA, { onOpen: (r) => (opened = r) });
    fireEvent.click(bodyRows()[0].cells[3]); // px column
    act(() => registry!.active()!.sortFocused());
    expect(symOrder()).toEqual(["VX", "ES", "SPX"]);
    act(() => registry!.active()!.open());
    expect(opened).not.toBeNull();
  });

  it("live: a changed cell flashes; unchanged cells do not", () => {
    const { rerender } = renderTable(DATA, { live: true });
    expect(document.querySelectorAll("td.flash")).toHaveLength(0);
    const next = DATA.map((r) => (r.id === "b" ? { ...r, qty: -1 } : r));
    rerender(
      <RowFocusProvider>
        <Grab />
        <DataTable<Row> label="pos" data={next} columns={cols} height={300} getRowId={(r) => r.id} live />
      </RowFocusProvider>,
    );
    const flashed = Array.from(document.querySelectorAll<HTMLTableCellElement>("td.flash"));
    expect(flashed).toHaveLength(1);
    expect(flashed[0].textContent).toBe("-1");
  });

  it("Bloomberg numbering: every row has an N) first column from 21; number + GO focuses row i; CSV export; signed cells", () => {
    const signedCols: ColumnDef<Row, unknown>[] = [{ header: "sym", accessorKey: "sym" }, { header: "qty", accessorKey: "qty", meta: { signed: true } }];
    render(
      <RowFocusProvider>
        <Grab />
        <DataTable<Row> label="pos" data={DATA} columns={signedCols} height={300} getRowId={(r) => r.id} />
      </RowFocusProvider>,
    );
    expect(bodyRows().map((r) => r.cells[0].textContent)).toEqual(["21)", "22)", "23)"]);
    expect(document.querySelector("thead th.num")).toHaveTextContent("#");
    expect(bodyRows()[0].cells[2]).toHaveAttribute("data-sign", "up");
    expect(bodyRows()[1].cells[2]).toHaveAttribute("data-sign", "down");
    act(() => registry!.list()[0].focusIndex!(2));
    expect(bodyRows()[2]).toHaveAttribute("data-focused", "true");
    expect(registry!.list()[0].csv!()).toBe("sym,qty\nES,3\nVX,-2\nSPX,10");
  });

  it("columns resize from a header-edge handle (one per leaf column)", () => {
    renderTable();
    expect(screen.getAllByRole("separator").map((s) => s.getAttribute("aria-label"))).toEqual(["resize sym", "resize qty", "resize px"]);
  });
});
