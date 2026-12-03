import type { ReactNode } from "react";
import type { Result } from "../api/client";

/**
 * Renders the Result sum type exhaustively. A refetch (loading with `prev`) keeps the previous render at
 * reduced opacity — no skeleton flash, no layout jump (dataviz interaction rule).
 */
export function ResultView<D>({
  result,
  children,
  empty,
  onRetry,
  what,
  compact,
  fill,
}: {
  result: Result<D>;
  children: (data: D) => ReactNode;
  empty?: ReactNode | ((data: D) => ReactNode);
  onRetry?: () => void;
  what?: string;
  compact?: boolean;
  /** Fill a flex parent (split-pane layouts): the content wrapper becomes a full-height flex column. */
  fill?: boolean;
}) {
  // Same element structure (error slot + content wrapper) whenever data is shown, so a refetch or a
  // transient error never remounts the subtree (forms keep their state).
  const shown = result.state === "loaded" ? result.data : result.state === "empty" ? undefined : result.prev;
  if (result.state === "empty")
    return (
      <div className="text-muted px-2 py-3 text-[12px]" role="status" data-state="empty">
        {typeof empty === "function" ? empty(result.data) : (empty ?? `No ${what ?? "data"}.`)}
      </div>
    );
  if (shown === undefined) {
    if (result.state === "error") return <ErrorBox code={result.error.code} message={result.error.message} onRetry={onRetry} what={what} />;
    return <Loading what={what} compact={compact} />;
  }
  // stale-while-revalidate: cached / previous data stays at full opacity; a dot says it is being refreshed
  const updating = result.state === "loading";
  return (
    <>
      {result.state === "error" ? <ErrorBox code={result.error.code} message={result.error.message} onRetry={onRetry} what={what} /> : null}
      <div className={`relative ${fill ? "flex-1 min-h-0 flex flex-col" : ""}`} aria-busy={updating} data-state={result.state}>
        {updating && (
          <span className="k-updating" role="status" data-state="updating">
            ● updating…
          </span>
        )}
        {children(shown)}
      </div>
    </>
  );
}

export function Loading({ what, compact }: { what?: string; compact?: boolean }) {
  return (
    <div className={`text-muted ${compact ? "px-1 py-0.5" : "px-1.5 py-1"} text-[12px]`} role="status" data-state="loading">
      <span className="inline-block animate-pulse">●</span> Loading {what ?? ""}…
    </div>
  );
}

export function ErrorBox({ code, message, onRetry, what }: { code: string; message: string; onRetry?: () => void; what?: string }) {
  return (
    <div
      role="alert"
      data-state="error"
      className="flex items-start gap-2 border border-[var(--kado-form-error-border)] px-1.5 py-0.5 bg-surface text-[12px]"
    >
      <span className="k-intent" data-intent="error" aria-hidden>
        ✕ ERROR
      </span>
      <div className="flex-1">
        {what ? <span className="text-ink-2"> loading {what}</span> : null}
        <span className="text-ink-2"> · </span>
        <code className="font-mono text-[11px]">{code}</code>
        <div className="text-ink-2">{message}</div>
      </div>
      {onRetry && (
        <button className="btn" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}
