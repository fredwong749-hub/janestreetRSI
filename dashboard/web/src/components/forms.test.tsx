import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { asOfErrors } from "../routes/Data";
import { ticketErrors } from "../routes/Execution";
import { FormRow, FormTable } from "./ui";

describe("Kado form tables", () => {
  it("label | input rows; an error renders a #f54646 toggle and a message that the toggle hides / shows", () => {
    render(
      <FormTable>
        <FormRow label="qty" htmlFor="q" error="a positive whole number" tip="contracts">
          <input id="q" />
        </FormRow>
      </FormTable>,
    );
    expect(screen.getByLabelText("qty")).toBeInTheDocument();
    const msg = screen.getByRole("alert");
    expect(msg).toHaveTextContent("a positive whole number");
    expect(msg.className).toContain("k-err-msg");
    const toggle = screen.getByRole("button", { name: "error: qty" });
    expect(toggle.className).toContain("k-err-toggle");
    fireEvent.click(toggle);
    expect(screen.queryByRole("alert")).toBeNull();
    fireEvent.click(toggle);
    expect(screen.getByRole("alert")).toBeInTheDocument();
    // azure tooltip on hover / focus
    fireEvent.focus(screen.getByLabelText("help: qty"));
    expect(screen.getByRole("tooltip")).toHaveTextContent("contracts");
    expect(screen.getByRole("tooltip").className).toContain("k-tip");
  });

  it("order ticket validation", () => {
    const base = { instrument: "ES", side: "BUY" as const, qty: 1, type: "market" as const, tag: "x" };
    expect(ticketErrors(base, ["ES", "VX"])).toEqual({});
    expect(ticketErrors({ ...base, qty: 0 }, ["ES"]).qty).toBeTruthy();
    expect(ticketErrors({ ...base, qty: 1.5 }, ["ES"]).qty).toBeTruthy();
    expect(ticketErrors({ ...base, type: "limit" }, ["ES"]).limit_price).toBeTruthy();
    expect(ticketErrors({ ...base, type: "limit", limit_price: 3900 }, ["ES"]).limit_price).toBeUndefined();
    expect(ticketErrors({ ...base, instrument: "ZZ" }, ["ES", "VX"]).instrument).toMatch(/no reference price/);
  });

  it("as-of query validation", () => {
    expect(asOfErrors("2024-03-08T21:00:00Z", ["VX.c.0"], 1000)).toEqual({});
    expect(asOfErrors("yesterday", ["VX.c.0"], 1000).asOf).toBeTruthy();
    expect(asOfErrors("2024-03-08T21:00:00Z", [], 1000).instruments).toBeTruthy();
    expect(asOfErrors("2024-03-08T21:00:00Z", Array.from({ length: 21 }, (_, i) => `I${i}`), 1000).instruments).toMatch(/at most 20/);
    expect(asOfErrors("2024-03-08T21:00:00Z", ["X"], 0).limit).toBeTruthy();
    expect(asOfErrors("2024-03-08T21:00:00Z", ["X"], 5001).limit).toBeTruthy();
  });
});
