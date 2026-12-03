/**
 * Server-Sent Events over fetch + ReadableStream (not EventSource): the same code reads the FastAPI
 * sse-starlette stream, an msw mock stream, and a test fixture; and it can be aborted cleanly.
 */
export interface SseMessage {
  event: string;
  data: string;
  id?: string;
}

/** Incremental SSE parser: feed text chunks, get complete messages (spec: blank line ends a message). */
export class SseParser {
  private buf = "";
  private event = "";
  private data: string[] = [];
  private id: string | undefined;

  feed(chunk: string): SseMessage[] {
    this.buf += chunk;
    const out: SseMessage[] = [];
    let nl: number;
    while ((nl = this.buf.search(/\r\n|\n|\r/)) >= 0) {
      const line = this.buf.slice(0, nl);
      const sepLen = this.buf.startsWith("\r\n", nl) ? 2 : 1;
      this.buf = this.buf.slice(nl + sepLen);
      if (line === "") {
        if (this.data.length) out.push({ event: this.event || "message", data: this.data.join("\n"), id: this.id });
        this.event = "";
        this.data = [];
        continue;
      }
      if (line.startsWith(":")) continue; // comment / keep-alive
      const c = line.indexOf(":");
      const field = c < 0 ? line : line.slice(0, c);
      let value = c < 0 ? "" : line.slice(c + 1);
      if (value.startsWith(" ")) value = value.slice(1);
      if (field === "event") this.event = value;
      else if (field === "data") this.data.push(value);
      else if (field === "id") this.id = value;
    }
    return out;
  }
}

export interface StreamHandle {
  close: () => void;
  done: Promise<void>;
}

export type StreamStatus = "connecting" | "open" | "closed" | "error";

/** Open an SSE stream; `onMessage` per event; `onStatus` for the live indicator. */
export function openStream(
  url: string,
  onMessage: (m: SseMessage) => void,
  onStatus?: (s: StreamStatus, detail?: string) => void,
): StreamHandle {
  const ctrl = new AbortController();
  onStatus?.("connecting");
  const done = (async () => {
    try {
      const res = await fetch(url, { headers: { Accept: "text/event-stream" }, signal: ctrl.signal });
      if (!res.ok || !res.body) {
        onStatus?.("error", `HTTP ${res.status}`);
        return;
      }
      onStatus?.("open");
      const reader = res.body.getReader();
      const dec = new TextDecoder();
      const parser = new SseParser();
      for (;;) {
        const { value, done: end } = await reader.read();
        if (end) break;
        for (const m of parser.feed(dec.decode(value, { stream: true }))) onMessage(m);
      }
      onStatus?.("closed");
    } catch (e) {
      if (ctrl.signal.aborted) onStatus?.("closed");
      else onStatus?.("error", e instanceof Error ? e.message : String(e));
    }
  })();
  return { close: () => ctrl.abort(), done };
}
