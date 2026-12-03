import { describe, expect, it } from "vitest";
import { SseParser } from "./stream";

describe("SSE parser", () => {
  it("parses events split across chunks, with comments and multi-line data", () => {
    const p = new SseParser();
    expect(p.feed(": connected\n\nevent: log\ndata: {\"line\":")).toEqual([]);
    expect(p.feed("\"a\"}\n\nevent: state\ndata: x\ndata: y\r\n\r\n")).toEqual([
      { event: "log", data: '{"line":"a"}', id: undefined },
      { event: "state", data: "x\ny", id: undefined },
    ]);
  });

  it("defaults the event name to message and keeps the id", () => {
    const p = new SseParser();
    expect(p.feed("id: 7\ndata: hi\n\n")).toEqual([{ event: "message", data: "hi", id: "7" }]);
  });
});
