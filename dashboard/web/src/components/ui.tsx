/**
 * Kado building blocks for the one-table apps (DASH-UX-004): the devbar line, key/value tables for the detail pane,
 * status as glyph + text (no filled badges), form tables (view/form.ml). No panes, tiles, cards or tabs: an app is
 * a strip + one primary table + an optional detail pane (components/AppFrame.tsx).
 */
import { Fragment, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import type { DelayKind, Status, Verdict } from "../api/types";
import { Flash } from "../lib/flash";
import { renderMarkdown } from "../lib/markdown";
import { INTENT_ICON, type Intent } from "../theme/kado";

/**
 * Honesty banner = Kado devbar, ONE 16-px strip under the top bar: the lead chip, the sentence(s) once, and the short
 * token repeated only at the far right over the devbar stripes. Several banners on a page are passed together
 * (`also`) so a page never stacks two strips.
 */
export function Banner({
  children,
  label = "UNVALIDATED",
  intent = "warning",
  also,
}: {
  children: ReactNode;
  label?: string;
  intent?: Intent;
  /** Extra banner(s) folded into the same strip: their sentence follows, their label joins the right-hand tokens. */
  also?: { label: string; text: ReactNode }[];
}) {
  return <Devbar label={label} intent={intent} text={children} also={also} />;
}

export function Devbar({ label, text, intent = "warning", also = [], meta }: { label: string; text?: ReactNode; intent?: Intent; also?: { label: string; text: ReactNode }[]; meta?: ReactNode }) {
  const sentences = [text, ...also.map((a) => a.text)].filter((x) => x != null);
  const tokens = [label, ...also.map((a) => a.label)];
  const plain = sentences.every((x) => typeof x === "string") ? (sentences as string[]).join("  ") : undefined;
  return (
    <div role="note" className="devbar" data-intent={intent} data-banner aria-label={tokens.join(" · ")}>
      <span className="devbar-lead">
        {INTENT_ICON[intent]} {label}
      </span>
      <span className="devbar-text" title={plain}>
        {sentences.map((x, i) => (
          <span key={i} className="devbar-sentence">
            {x}
          </span>
        ))}
      </span>
      {meta && <span className="devbar-meta">{meta}</span>}
      <span className="devbar-tokens" aria-hidden>
        <span className="bg" />
        {tokens.map((t) => <span key={t}>{t}</span>)}
      </span>
    </div>
  );
}

/**
 * Compact key-value table replacing hero tiles: `label | value` pairs, 22-px rows, `cols` pairs per row. The value
 * flashes on change.
 */
export function KvGrid({ items, cols = 1, label }: { items: [string, ReactNode, string?][]; cols?: number; label?: string }) {
  const rows: [string, ReactNode, string?][][] = [];
  for (let i = 0; i < items.length; i += cols) rows.push(items.slice(i, i + cols));
  return (
    <table className="k-table k-kv w-full" aria-label={label}>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i}>
            {r.map(([k, v, tip]) => {
              const flashOn = typeof v === "string" || typeof v === "number" ? v : null;
              return (
                <Fragment key={k}>
                  <th scope="row" title={tip} data-kv={k}>
                    {k}
                  </th>
                  <td title={tip}>{flashOn !== null ? <Flash value={flashOn}>{v}</Flash> : v}</td>
                </Fragment>
              );
            })}
            {r.length < cols && <td colSpan={(cols - r.length) * 2} />}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Key | value rows as a Kado table (zebra, 1-px borders). */
export function Kv({ rows, mono }: { rows: [string, ReactNode][]; mono?: boolean }) {
  return (
    <table className="k-table w-full text-[12px]">
      <tbody>
        {rows.map(([k, v]) => (
          <tr key={k}>
            <th scope="row" className="w-[1%]">
              {k}
            </th>
            <td className={`${mono ? "font-mono text-[12px]" : ""} [overflow-wrap:anywhere]`}>{v}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// ---------------------------------------------------------------- status (reserved Kado intents + icon + label)

export const STATUS_STYLE: Record<Status, { icon: string; intent: Intent | "none"; color: string; label: string }> = {
  PASS: { icon: "✓", intent: "success", color: "var(--intent-success-bg)", label: "PASS" },
  FAIL: { icon: "✕", intent: "error", color: "var(--intent-error-bg)", label: "FAIL" },
  ERROR: { icon: "!", intent: "error", color: "var(--intent-error-bg)", label: "ERROR" },
  NOT_IMPLEMENTED: { icon: "◌", intent: "warning", color: "var(--intent-warning-bg)", label: "NOT IMPL" },
  SKIPPED: { icon: "–", intent: "none", color: "var(--muted)", label: "SKIPPED" },
};

/** Intent chip: icon + label in the intent colours. `none` = outlined neutral. */
export function IntentChip({ intent, icon, children, title }: { intent: Intent | "none"; icon?: string; children?: ReactNode; title?: string }) {
  return (
    <span className="k-intent" data-intent={intent} title={title}>
      <span aria-hidden>{icon ?? (intent === "none" ? "–" : INTENT_ICON[intent])}</span>
      {children}
    </span>
  );
}

export function StatusBadge({ status, compact }: { status: Status; compact?: boolean }) {
  const s = STATUS_STYLE[status] ?? STATUS_STYLE.SKIPPED;
  return (
    <span data-status={status} className="inline-flex">
      <IntentChip intent={s.intent} icon={s.icon} title={s.label}>
        {compact ? <span className="sr-only">{s.label}</span> : s.label}
      </IntentChip>
    </span>
  );
}

export const VERDICT_GLYPH: Record<Verdict, string> = { PASS: "✓", FAIL: "✕", NA: "·" };

export function VerdictBadge({ verdict }: { verdict: Verdict }) {
  return <StatusBadge status={verdict === "PASS" ? "PASS" : verdict === "FAIL" ? "FAIL" : "SKIPPED"} />;
}

/** REAL / ASSUMED delay badge — a shape + label, no hue (a provenance tag, not a state). */
export function DelayBadge({ kind }: { kind: DelayKind }) {
  return (
    <span
      className={`inline-flex items-center gap-1 font-semibold ${kind === "REAL" ? "text-ink" : "text-ink-2"}`}
      title={kind === "REAL" ? "delay measured from available_ts − event_time" : "no available_ts in the source: delay is an assumption"}
    >
      <span aria-hidden>{kind === "REAL" ? "●" : "◌"}</span>
      {kind}
    </span>
  );
}

export const JOB_INTENT: Record<string, { intent: Intent | "none"; icon: string }> = {
  running: { intent: "info", icon: "●" },
  queued: { intent: "none", icon: "○" },
  succeeded: { intent: "success", icon: "✓" },
  failed: { intent: "error", icon: "✕" },
  cancelled: { intent: "none", icon: "–" },
};

export function JobStateBadge({ state }: { state: string }) {
  const s = JOB_INTENT[state] ?? { intent: "none" as const, icon: "?" };
  return (
    <span data-job-state={state} className="inline-flex">
      <IntentChip intent={s.intent} icon={s.icon}>
        {state}
      </IntentChip>
    </span>
  );
}

export function LiveDot({ status }: { status: "connecting" | "open" | "closed" | "error" }) {
  const intent: Intent | "none" = status === "open" ? "success" : status === "error" ? "error" : "none";
  return (
    <span data-stream={status} className="inline-flex">
      <IntentChip intent={intent} icon="●">
        {status === "open" ? "live" : status}
      </IntentChip>
    </span>
  );
}

// ---------------------------------------------------------------- forms (view/form.ml form tables)

/** Label | input rows. Each row: label, control, optional tooltip (azure) and error toggle (#f54646). */
export function FormTable({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <table className={`k-form ${className}`}>
      <tbody>{children}</tbody>
    </table>
  );
}

export function FormRow({ label, children, tip, error, htmlFor }: { label: string; children: ReactNode; tip?: string; error?: string | null; htmlFor?: string }) {
  const [showErr, setShowErr] = useState(true);
  const [showTip, setShowTip] = useState(false);
  const id = useId();
  return (
    <>
      <tr data-form-row={label}>
        <td className="lbl">
          <label htmlFor={htmlFor}>{label}</label>
        </td>
        <td>
          <div className="flex items-center gap-1">
            {children}
            {tip && (
              <span
                className="k-tip-toggle"
                tabIndex={0}
                aria-describedby={showTip ? id + "tip" : undefined}
                onMouseEnter={() => setShowTip(true)}
                onMouseLeave={() => setShowTip(false)}
                onFocus={() => setShowTip(true)}
                onBlur={() => setShowTip(false)}
                aria-label={`help: ${label}`}
              >
                ?
              </span>
            )}
            {error && (
              <button type="button" className="k-err-toggle" onClick={() => setShowErr((s) => !s)} aria-expanded={showErr} aria-label={`error: ${label}`}>
                ⚠
              </button>
            )}
          </div>
          {tip && showTip && (
            <div id={id + "tip"} role="tooltip" className="k-tip mt-0.5">
              {tip}
            </div>
          )}
          {error && showErr && (
            <div role="alert" className="k-err-msg mt-0.5" data-form-error>
              {error}
            </div>
          )}
        </td>
      </tr>
    </>
  );
}

// ---------------------------------------------------------------- content

export function CodeBlock({ text, maxH = 360 }: { text: string; maxH?: number }) {
  return (
    <pre className="font-mono text-[12px] bg-plane border border-line p-1 overflow-auto whitespace-pre m-0" style={{ maxHeight: maxH }}>
      {text}
    </pre>
  );
}

export function Markdown({ md }: { md: string | null | undefined }) {
  if (!md) return <div className="text-muted">No document.</div>;
  return <div className="md" dangerouslySetInnerHTML={{ __html: renderMarkdown(md) }} />;
}

export function JsonView({ value, maxH = 360 }: { value: unknown; maxH?: number }) {
  return <CodeBlock text={JSON.stringify(value, null, 2)} maxH={maxH} />;
}

/** Measures its box (width × height) and renders children for it: charts that fill a pane. */
export function FillBox({ children, className = "", minH = 60 }: { children: (w: number, h: number) => ReactNode; className?: string; minH?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState<[number, number]>([640, 240]);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const set = () => {
      const w = Math.floor(el.clientWidth || 640);
      const h = Math.floor(el.clientHeight || 240);
      setBox((b) => (b[0] === w && b[1] === h ? b : [w, h]));
    };
    set();
    // re-measure after the grid settles (a pane can mount at 0 px before its data arrives)
    const t1 = setTimeout(set, 60);
    const t2 = setTimeout(set, 400);
    if (typeof ResizeObserver === "undefined")
      return () => {
        clearTimeout(t1);
        clearTimeout(t2);
      };
    const ro = new ResizeObserver(set);
    ro.observe(el);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
      ro.disconnect();
    };
  }, []);
  return (
    <div ref={ref} className={`flex-1 min-h-0 min-w-0 overflow-hidden ${className}`}>
      {children(box[0], Math.max(minH, box[1]))}
    </div>
  );
}

export function Hash({ h, n = 12 }: { h: string | null | undefined; n?: number }) {
  if (!h) return <span className="text-muted">—</span>;
  return (
    <code className="font-mono text-[12px]" title={h}>
      {h.slice(0, n)}
    </code>
  );
}
