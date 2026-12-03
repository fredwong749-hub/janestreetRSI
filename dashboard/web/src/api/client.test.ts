import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, dataOf, defaultIsEmpty, initialResult, qs, request, resultReducer, type Result } from "./client";

const err = new ApiError("boom", "it broke", 500);

describe("Result state machine", () => {
  it("starts in loading with no previous data", () => {
    expect(initialResult()).toEqual({ state: "loading" });
  });

  it("loading → loaded on non-empty success", () => {
    const s = resultReducer<number[]>(initialResult(), { type: "success", data: [1] });
    expect(s).toEqual({ state: "loaded", data: [1] });
  });

  it("loading → empty on an empty list, an empty Paged, or null", () => {
    expect(resultReducer<number[]>(initialResult(), { type: "success", data: [] }).state).toBe("empty");
    expect(resultReducer(initialResult(), { type: "success", data: { items: [], total: 0, offset: 0, limit: 50 } }).state).toBe("empty");
    expect(resultReducer(initialResult(), { type: "success", data: null }).state).toBe("empty");
  });

  it("a custom isEmpty predicate wins over the default", () => {
    const s = resultReducer<{ runs: number[] }>(initialResult(), { type: "success", data: { runs: [] }, isEmpty: (d) => d.runs.length === 0 });
    expect(s.state).toBe("empty");
    const t = resultReducer<{ runs: number[] }>(initialResult(), { type: "success", data: { runs: [] } });
    expect(t.state).toBe("loaded"); // an object without `items` is not empty by default
  });

  it("refetch keeps the previous data (hold the frame)", () => {
    const loaded: Result<string[]> = { state: "loaded", data: ["a"] };
    const again = resultReducer(loaded, { type: "start" });
    expect(again).toEqual({ state: "loading", prev: ["a"] });
    expect(dataOf(again)).toEqual(["a"]);
  });

  it("failure after loaded keeps prev; failure from scratch has none", () => {
    const loaded: Result<string[]> = { state: "loaded", data: ["a"] };
    const failed = resultReducer(resultReducer(loaded, { type: "start" }), { type: "failure", error: err });
    expect(failed.state).toBe("error");
    expect(failed).toMatchObject({ error: err, prev: ["a"] });
    const fresh = resultReducer<string[]>(initialResult(), { type: "failure", error: err });
    expect(fresh).toEqual({ state: "error", error: err, prev: undefined });
  });

  it("error → loading → loaded recovers", () => {
    let s: Result<number> = { state: "error", error: err };
    s = resultReducer(s, { type: "start" });
    expect(s.state).toBe("loading");
    s = resultReducer(s, { type: "success", data: 7 });
    expect(s).toEqual({ state: "loaded", data: 7 });
  });

  it("defaultIsEmpty", () => {
    expect(defaultIsEmpty([])).toBe(true);
    expect(defaultIsEmpty({ items: [1] })).toBe(false);
    expect(defaultIsEmpty(0)).toBe(false);
    expect(defaultIsEmpty(undefined)).toBe(true);
  });
});

describe("transport", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("qs drops empty values and joins arrays", () => {
    expect(qs({ a: "x", b: "", c: undefined, d: null, ids: ["r1", "r2"], n: 0 })).toBe("?a=x&ids=r1%2Cr2&n=0");
    expect(qs({})).toBe("");
  });

  it("maps the contract error body {error:{code,message}} to ApiError", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ error: { code: "not_found", message: "no table x" } }), { status: 404 })));
    await expect(api.table("x")).rejects.toMatchObject({ name: "ApiError", code: "not_found", message: "no table x", status: 404 });
  });

  it("network failure → code network, status 0", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    await expect(request("/overview")).rejects.toMatchObject({ code: "network", status: 0 });
  });

  it("non-JSON body → bad_json", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("<html>", { status: 200 })));
    await expect(request("/overview")).rejects.toMatchObject({ code: "bad_json" });
  });

  it("builds the contract URLs", async () => {
    const f = vi.fn(async () => new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", f);
    await api.pnlRuns(["a", "b"]);
    await api.runArtifact("run 1", "fills", { offset: 10, limit: 5 });
    await api.asOf("bars_1m", { as_of: "2024-01-01T00:00:00Z", instruments: ["ES.c.0"] });
    const calls = f.mock.calls as unknown as [string, RequestInit][];
    expect(calls[0][0]).toBe("/api/pnl/runs?ids=a%2Cb");
    expect(calls[1][0]).toBe("/api/backtest/runs/run%201/fills?offset=10&limit=5");
    expect(calls[2][0]).toBe("/api/data/tables/bars_1m/as_of");
    expect(calls[2][1].method).toBe("POST");
  });
});
