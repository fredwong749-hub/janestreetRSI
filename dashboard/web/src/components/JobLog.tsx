import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { JobState } from "../api/types";
import { useApi, useStream } from "../api/useApi";
import { fmtTs } from "../lib/format";
import { ResultView } from "./ResultView";
import { JobStateBadge, LiveDot } from "./ui";

/** Job detail + live log over SSE (`log` / `state` events), auto-scrolling unless the user scrolled up. */
export function JobLog({ jobId, height = 280, onState }: { jobId: string; height?: number | "fill"; onState?: (s: JobState) => void }) {
  const [res, reload] = useApi(() => api.job(jobId), [jobId]);
  const [lines, setLines] = useState<string[]>([]);
  const [state, setState] = useState<JobState | null>(null);
  const box = useRef<HTMLPreElement>(null);
  const stick = useRef(true);

  useEffect(() => {
    if (res.state === "loaded") {
      setLines(res.data.log_tail);
      setState(res.data.state);
    }
  }, [res]);

  const live = res.state === "loaded" && (res.data.state === "running" || res.data.state === "queued");
  const status = useStream(live ? api.jobStreamUrl(jobId) : null, (m) => {
    try {
      const d = JSON.parse(m.data);
      if (m.event === "log") setLines((l) => [...l, d.line as string].slice(-2000));
      if (m.event === "state") {
        setState(d.state);
        onState?.(d.state);
      }
    } catch {
      /* ignore malformed event */
    }
  });

  useEffect(() => {
    const el = box.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  }, [lines]);

  return (
    <ResultView result={res} onRetry={reload} what={`job ${jobId}`} fill={height === "fill"}>
      {(j) => (
        <div className={height === "fill" ? "flex flex-col flex-1 min-h-0" : ""}>
          <div className="flex items-center gap-3 mb-0.5 text-[12px]">
            <span className="font-mono">{j.job_id}</span>
            <span className="text-ink-2">{j.kind}</span>
            <JobStateBadge state={state ?? j.state} />
            <span className="text-muted">started {fmtTs(j.started_at)}</span>
            <span className="text-muted font-mono">{j.ref}</span>
            <span className="ml-auto">{live ? <LiveDot status={status} /> : <span className="text-muted text-[11px]">log closed</span>}</span>
          </div>
          <pre
            ref={box}
            onScroll={(e) => {
              const el = e.currentTarget;
              stick.current = el.scrollTop + el.clientHeight >= el.scrollHeight - 8;
            }}
            className={`font-mono text-[11px] bg-plane border border-line p-1 m-0 overflow-auto whitespace-pre-wrap ${height === "fill" ? "flex-1 min-h-0" : ""}`}
            style={height === "fill" ? undefined : { height }}
            aria-live="polite"
            data-testid="job-log"
          >
            {lines.length ? lines.join("\n") : "(no output yet)"}
          </pre>
        </div>
      )}
    </ResultView>
  );
}
