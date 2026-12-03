import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { ApiError, cacheGet, initialResult, resultReducer, urlOf, type Result, type ResultEvent } from "./client";
import { openStream, type SseMessage, type StreamStatus } from "./stream";

function toApiError(e: unknown): ApiError {
  return e instanceof ApiError ? e : new ApiError("client", e instanceof Error ? e.message : String(e), 0);
}

/**
 * Fetch `fn()` whenever `deps` change; returns the Result sum type and a `reload`.
 * `pollMs` refetches on an interval (live tiles); a refetch keeps the previous data in `prev`.
 * `fn === null` means "nothing to fetch yet" (stays loading without a request).
 * The first render starts from the last cached body of the same URL (stale-while-revalidate): `loading` with
 * `prev`, which ResultView shows at full opacity with an "updating…" dot, then swaps when the response lands.
 */
export function useApi<D>(
  fn: (() => Promise<D>) | null,
  deps: unknown[],
  opts: { pollMs?: number; isEmpty?: (d: D) => boolean } = {},
): [Result<D>, () => void] {
  const [state, dispatch] = useReducer(
    (s: Result<D>, e: ResultEvent<D>) => resultReducer(s, e),
    undefined,
    () => {
      const u = fn ? urlOf(fn) : null;
      const hit = u ? cacheGet<D>(u) : undefined;
      return hit !== undefined ? ({ state: "loading", prev: hit } as Result<D>) : initialResult<D>();
    },
  );
  const [tick, setTick] = useState(0);
  // poll refreshes are silent: the view keeps showing loaded data (no dimming every interval)
  const silent = useRef(false);
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const isEmptyRef = useRef(opts.isEmpty);
  isEmptyRef.current = opts.isEmpty;

  useEffect(() => {
    const f = fnRef.current;
    if (!f) return;
    let live = true;
    if (!silent.current) {
      const u = urlOf(f);
      const hit = u ? cacheGet<D>(u) : undefined;
      dispatch(hit !== undefined ? { type: "cached", data: hit } : { type: "start" });
    }
    silent.current = false;
    f().then(
      (data) => live && dispatch({ type: "success", data, isEmpty: isEmptyRef.current }),
      (e) => live && dispatch({ type: "failure", error: toApiError(e) }),
    );
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick, fn === null]);

  useEffect(() => {
    if (!opts.pollMs) return;
    const h = setInterval(() => {
      silent.current = true;
      setTick((t) => t + 1);
    }, opts.pollMs);
    return () => clearInterval(h);
  }, [opts.pollMs]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return [state, reload];
}

/** Imperative action (POST) with its own Result; `run` resolves to the data or undefined on error. */
export function useAction<A extends unknown[], D>(fn: (...a: A) => Promise<D>) {
  const [state, setState] = useState<Result<D> | null>(null);
  const run = useCallback(
    async (...a: A): Promise<D | undefined> => {
      setState({ state: "loading" });
      try {
        const d = await fn(...a);
        setState({ state: "loaded", data: d });
        return d;
      } catch (e) {
        setState({ state: "error", error: toApiError(e) });
        return undefined;
      }
    },
    [fn],
  );
  return { state, run, reset: () => setState(null) };
}

/** Subscribe to an SSE URL while mounted (url null = not subscribed). */
export function useStream(url: string | null, onMessage: (m: SseMessage) => void): StreamStatus {
  const [status, setStatus] = useState<StreamStatus>("closed");
  const cb = useRef(onMessage);
  cb.current = onMessage;
  useEffect(() => {
    if (!url) return;
    const h = openStream(url, (m) => cb.current(m), (s) => setStatus(s));
    return () => h.close();
  }, [url]);
  return url ? status : "closed";
}
