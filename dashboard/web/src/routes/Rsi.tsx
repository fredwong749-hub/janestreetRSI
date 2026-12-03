/**
 * RSI tracker (DASH-RSI-001): the two-layer RSI loop of docs/architecture/10 + 11 as one full-canvas app inside the
 * Bloomberg shell, three sub-views modelled on the Analyst Desk RSI tab:
 *
 *   Live          the in-flight round as a vertical step timeline, the running eval.rsi process, agent cards, the hub
 *                 communication log
 *   Evolution     versions per harness revision (H1, H2 …) as a parent tree; ★ champion ✓ accepted ✗ rejected
 *                 ◇ reference · undecided; score = paired QLIKE difference on the deepest zone reached
 *   Architecture  outer loop (auditor → proposal → decision → engineer → harness Hn, dashed), inner loop (chained step
 *                 cards, current step glowing), zone rows with the per-version events, the round's agent chain
 *
 * Keys: 1 / 2 / 3 switch the sub-view, j / k move between steps or versions, Enter opens the detail pane, Esc closes.
 * Pure SVG / CSS. Read-only; polls every 5-10 s. Decide / gate per-sample results and the test zone are never shown.
 */
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, dataOf } from "../api/client";
import type { RsiArchitecture, RsiEvent, RsiEvolution, RsiLive, RsiMessage, RsiStep, RsiVersion, StepState, ZoneId } from "../api/rsi";
import { useApi } from "../api/useApi";
import { AppFrame, type Detail } from "../components/AppFrame";
import { DataTable, type ColumnDef } from "../components/DataTable";
import { ResultView } from "../components/ResultView";
import { useRegisterRows } from "../lib/rowFocus";
import type { NavAction } from "../lib/tableNav";
import "./rsi.css";

type View = "live" | "evolution" | "architecture";
const VIEWS: { key: View; label: string; key1: string }[] = [
  { key: "live", label: "Live", key1: "1" },
  { key: "evolution", label: "Evolution", key1: "2" },
  { key: "architecture", label: "Architecture", key1: "3" },
];

/** What each inner-loop step does (docs/10 §一轮, docs/11 §5-6; eval/rsi/accept.py thresholds). */
export const STEP_TEXT: Record<string, string> = {
  parent: "Pick the parent: the champion or an accepted version. The proposer reads the parent's explore results.",
  diagnose: "Diagnose on explore only: where does the parent lose QLIKE (strata, tails of ln IV²/HAR)? Never decide or gate.",
  propose: "One hypothesis, the strata it targets, one new version directory rsi/versions/<id>/ (code + version.json).",
  lint: "Static lint: allowed imports only, no file / process / network / env, no research-period year literals; a model stage changes; expected_change ≥ 5 %.",
  smoke: "Agent-chosen explore dates + the first 10 of the target strata: every output valid, ≥ 1 target output differs from the parent.",
  visibility: "Blinded A/B critic on the smoke stage outputs (no labels): is every declared change visible where it should be?",
  early: "Early elimination: first 60 explore samples vs the parent; out if d/se < −1.5.",
  explore: "All explore samples vs the parent: 'has an effect', decides nothing. Per-sample results with labels go back to the agent.",
  decide: "First 200 decide samples vs the champion, the full list only if ahead: d/se ≥ 1 and d > 0 vs r-bar and r-level. The agent gets ONE line.",
  rerun: "Decide's changed samples + as many unchanged (≤ 100), cache off: keeps ≥ 60 % of d, ≥ 60 % same side, unchanged drift < 2 se.",
  gate: "Independent evaluator (judge user, sealed child processes, cache off): first 150 gate samples, full if ahead; d/se ≥ 1, beats HAR, r-bar and IV². One line out.",
  record: "One journal line per round, pass or fail (rsi/journal.jsonl, hash-chained) + a TRIAL_LEDGER note; accepted → new champion.",
};
const OUTER_TEXT: Record<string, string> = {
  auditor: "Every 8 rounds an audit (AUDIT-RSI-*) reads the journal, the rejected versions and the zones' use, and lists concerns.",
  proposal: "Agents and audits propose harness changes; only proposals, nothing applied.",
  decision: "The human decides; nothing changes the harness without that decision.",
  engineer: "Judge-side and player-side build tasks apply the decided revision; the human freezes it (judge_sync).",
  harness: "The revision in force (rsi/HARNESS_REVISIONS.md). Every journal line and version.json carries it; versions across revisions are not comparable.",
};

const ZONE_COLOR: Record<ZoneId, string> = { explore: "var(--rsi-cyan)", decide: "var(--rsi-amber)", gate: "var(--rsi-green)", test: "var(--rsi-red)", live: "var(--rsi-blue)" };
const STATE_GLYPH: Record<StepState, string> = { pass: "✓", fail: "✗", running: "▶", pending: "·", skipped: "–", unknown: "?" };
const STATUS_GLYPH: Record<RsiVersion["status"], string> = { champion: "★", accepted: "✓", rejected: "✗", reference: "◇", undecided: "·" };

// ------------------------------------------------------------------------------------------------ helpers
export function fmtD(d: number | null | undefined): string {
  if (d === null || d === undefined || !Number.isFinite(d)) return "—";
  return (d >= 0 ? "" : "−") + Math.abs(d).toFixed(4);
}

export function fmtElapsed(s: number | null | undefined): string {
  if (s === null || s === undefined || !Number.isFinite(s)) return "";
  const x = Math.max(0, Math.round(s));
  if (x < 60) return `${x}s`;
  if (x < 3600) return `${Math.floor(x / 60)}m ${String(x % 60).padStart(2, "0")}s`;
  return `${Math.floor(x / 3600)}h ${String(Math.floor((x % 3600) / 60)).padStart(2, "0")}m`;
}

/** UTC ISO → "11-17 06:04Z" (compact, unambiguous). */
export function fmtWhen(ts: string | null | undefined): string {
  if (!ts) return "";
  const t = new Date(ts);
  if (Number.isNaN(t.getTime())) return ts;
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(t.getUTCMonth() + 1)}-${p(t.getUTCDate())} ${p(t.getUTCHours())}:${p(t.getUTCMinutes())}Z`;
}

function matches(q: string, ...xs: (string | null | undefined)[]): boolean {
  if (!q.trim()) return true;
  const n = q.trim().toLowerCase();
  return xs.some((x) => (x ?? "").toLowerCase().includes(n));
}

/** j/k/Home/End + Enter over a list of ids, registered with the shell's row-focus registry (status line too). */
function useListNav(id: string, label: string, ids: string[], focus: string | null, setFocus: (x: string) => void, open: (x: string) => void) {
  const el = useRef<HTMLDivElement>(null);
  const st = useRef({ ids, focus, setFocus, open });
  st.current = { ids, focus, setFocus, open };
  useRegisterRows({
    id,
    el: () => el.current,
    nav: (a: NavAction) => {
      const { ids: L, focus: f, setFocus: sf } = st.current;
      if (!L.length) return;
      const i = f ? L.indexOf(f) : -1;
      const j = a === "down" || a === "right" ? Math.min(L.length - 1, i + 1) : a === "up" || a === "left" ? Math.max(0, i < 0 ? 0 : i - 1) : a === "home" || a === "pageUp" ? 0 : L.length - 1;
      sf(L[j]);
      document.querySelector<HTMLElement>(`[data-rsi-item="${CSS.escape(L[j])}"]`)?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
    },
    open: () => {
      const { ids: L, focus: f, open: o } = st.current;
      const x = f ?? L[0];
      if (x) o(x);
    },
    sortFocused: () => {},
    status: () => {
      const { ids: L, focus: f } = st.current;
      return { label, row: f ? L.indexOf(f) : -1, rows: L.length, total: L.length, col: null, picked: 0 };
    },
    focusIndex: (i: number) => {
      const L = st.current.ids;
      if (L[i]) st.current.setFocus(L[i]);
    },
  });
  return el;
}

function StateDot({ state, title }: { state: StepState; title?: string }) {
  return (
    <span className={`rsi-sdot is-${state}`} title={title ?? state} aria-label={state}>
      {STATE_GLYPH[state]}
    </span>
  );
}

function StepTable({ steps }: { steps: RsiStep[] }) {
  return (
    <table className="rsi-steps-table">
      <tbody>
        {steps.map((s) => (
          <tr key={s.id} className={`is-${s.state}`}>
            <td>
              <StateDot state={s.state} />
            </td>
            <td className="rsi-mono">{s.id}</td>
            <td className="rsi-dim rsi-mono">{s.state === "running" ? fmtElapsed(s.elapsed_s) : fmtWhen(s.ts)}</td>
            <td>{s.line ?? (s.state === "pending" ? "" : s.state)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function versionDetail(v: RsiVersion): Detail {
  return {
    title: (
      <>
        {v.id} {STATUS_GLYPH[v.status]} {v.status}
      </>
    ),
    right: <span className="rsi-dim">{v.rules_revision}</span>,
    body: (
      <div className="rsi-detail">
        <div className="rsi-kv">
          <span>title</span>
          <b>{v.title ?? "—"}</b>
          <span>parent</span>
          <span className="rsi-mono">{v.parent ?? "—"}</span>
          <span>status</span>
          <span>
            {v.status} <span className="rsi-dim">({v.status_source})</span>
          </span>
          <span>score</span>
          <span className="rsi-mono">
            {v.score ? `d = ${fmtD(v.score.d)} on ${v.score.zone}${v.score.vs ? ` vs ${v.score.vs}` : " (alone)"}${v.score.t !== null && v.score.t !== undefined ? ` · d/se ${v.score.t.toFixed(2)}` : ""}` : "—"}
          </span>
          <span>author</span>
          <span>{v.author ?? "—"}</span>
          <span>created</span>
          <span className="rsi-mono">{v.created ?? "—"}</span>
          {v.journal_status && (
            <>
              <span>journal</span>
              <span className="rsi-mono">{v.journal_status}</span>
            </>
          )}
        </div>
        {v.hypothesis && (
          <section>
            <h3>Hypothesis</h3>
            <p>{v.hypothesis}</p>
          </section>
        )}
        {v.changes.length > 0 && (
          <section>
            <h3>Changes</h3>
            {v.changes.map((c, i) => (
              <div key={i} className="rsi-change">
                {c.what && <p><b>what</b> {c.what}</p>}
                {c.problem && <p><b>problem</b> {c.problem}</p>}
                {c.expected_effect && <p><b>expected</b> {c.expected_effect}</p>}
                {c.how_to_check && <p><b>check</b> {c.how_to_check}</p>}
              </div>
            ))}
          </section>
        )}
        {v.expected_change && (
          <section>
            <h3>Expected change</h3>
            <p className="rsi-mono">
              strata {(v.expected_change.strata ?? []).join(", ") || "—"} · share {v.expected_change.share ?? "—"}
            </p>
            {v.expected_change.direction && <p>{v.expected_change.direction}</p>}
          </section>
        )}
        {(v.what_happened || v.lesson) && (
          <section>
            <h3>Journal</h3>
            {v.what_happened && <p><b>what happened</b> {v.what_happened}</p>}
            {v.lesson && <p><b>lesson</b> {v.lesson}</p>}
          </section>
        )}
        <section>
          <h3>Steps</h3>
          <StepTable steps={v.steps} />
          <p className="rsi-dim rsi-small">Decide / rerun / gate per-sample results are judge-private and never shown; decide gives one line.</p>
        </section>
      </div>
    ),
  };
}

function stepDetail(id: string, extra: { label: string; who?: string; model?: string; zone?: string | null; count?: number; current?: string[]; step?: RsiStep; events?: RsiEvent[] }): Detail {
  return {
    title: extra.label,
    right: extra.zone ? <span style={{ color: ZONE_COLOR[extra.zone as ZoneId] }}>{extra.zone}</span> : undefined,
    body: (
      <div className="rsi-detail">
        <p>{STEP_TEXT[id] ?? OUTER_TEXT[id] ?? ""}</p>
        <div className="rsi-kv">
          {extra.who && (
            <>
              <span>who</span>
              <span>{extra.who}</span>
            </>
          )}
          {extra.model && (
            <>
              <span>model</span>
              <span className="rsi-mono">{extra.model}</span>
            </>
          )}
          {extra.count !== undefined && (
            <>
              <span>versions through</span>
              <span className="rsi-mono">×{extra.count}</span>
            </>
          )}
          {extra.current && extra.current.length > 0 && (
            <>
              <span>here now</span>
              <span className="rsi-mono">{extra.current.join(", ")}</span>
            </>
          )}
          {extra.step && (
            <>
              <span>state</span>
              <span>
                <StateDot state={extra.step.state} /> {extra.step.state} {extra.step.state === "running" ? fmtElapsed(extra.step.elapsed_s) : fmtWhen(extra.step.ts)}
              </span>
              <span>result</span>
              <span>{extra.step.line ?? "—"}</span>
              <span>source</span>
              <span className="rsi-mono">{extra.step.source ?? "—"}</span>
              {extra.step.who && (
                <>
                  <span>by</span>
                  <span>{extra.step.who}</span>
                </>
              )}
            </>
          )}
        </div>
        {extra.events && extra.events.length > 0 && (
          <section>
            <h3>Events</h3>
            <table className="rsi-steps-table">
              <tbody>
                {extra.events.map((e, i) => (
                  <tr key={i}>
                    <td>
                      <StateDot state={e.state} />
                    </td>
                    <td className="rsi-mono">{e.version}</td>
                    <td className="rsi-mono rsi-dim">{fmtWhen(e.ts)}</td>
                    <td style={{ color: ZONE_COLOR[e.zone] }}>{e.zone}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}
      </div>
    ),
  };
}

// ------------------------------------------------------------------------------------------------ the app
export function Rsi() {
  const params = useParams();
  const nav = useNavigate();
  const view: View = params.view === "evolution" ? "evolution" : params.view === "architecture" ? "architecture" : "live";
  const setView = (v: View) => nav(`/rsi/${v}`);
  const [q, setQ] = useState("");
  const [detail, setDetail] = useState<Detail | null>(null);
  const [count, setCount] = useState<string>("…");
  const [closeTick, setCloseTick] = useState(0);
  useEffect(() => {
    setDetail(null);
    setCount("…");
  }, [view]);
  const keys = { "1": () => setView("live"), "2": () => setView("evolution"), "3": () => setView("architecture") };
  return (
    <AppFrame
      app="rsi"
      search={{ q, setQ }}
      placeholder={view === "live" ? "Filter agents and messages" : view === "evolution" ? "Filter versions (id, title, hypothesis)" : "Filter versions"}
      count={count}
      detail={detail}
      onClose={() => {
        setDetail(null);
        setCloseTick((t) => t + 1);
      }}
      keys={keys}
      fact={{ label: "RSI", text: "information layer only (QLIKE); decide / gate per-sample results and the test zone are never shown" }}
    >
      <div className="rsi-canvas" data-view={view}>
        <div className="rsi-subtabs" role="tablist" aria-label="RSI views">
          {VIEWS.map((v) => (
            <button key={v.key} role="tab" aria-selected={v.key === view} className="rsi-subtab" onClick={() => setView(v.key)} title={`${v.label} (${v.key1})`}>
              {v.label}
              <kbd>{v.key1}</kbd>
            </button>
          ))}
        </div>
        {view === "live" && <LiveView q={q} onDetail={setDetail} onCount={setCount} closeTick={closeTick} />}
        {view === "evolution" && <EvolutionView q={q} onDetail={setDetail} onCount={setCount} closeTick={closeTick} />}
        {view === "architecture" && <ArchitectureView q={q} onDetail={setDetail} onCount={setCount} closeTick={closeTick} />}
      </div>
    </AppFrame>
  );
}

interface ViewProps {
  q: string;
  onDetail: (d: Detail | null) => void;
  onCount: (c: string) => void;
  closeTick: number;
}

/** Keeps the detail pane in step with polled data while it is open for `sel`. */
function useLiveDetail<T>(sel: string | null, data: T | undefined, make: (sel: string, data: T) => Detail | null, onDetail: (d: Detail | null) => void) {
  const mk = useRef(make);
  mk.current = make;
  useEffect(() => {
    if (sel && data) onDetail(mk.current(sel, data));
  }, [sel, data, onDetail]);
}

// ------------------------------------------------------------------------------------------------ Live
function LiveView({ q, onDetail, onCount, closeTick }: ViewProps) {
  const [res, reload] = useApi(api.rsiLive, [], { pollMs: 5000 });
  const d = dataOf(res);
  const [focus, setFocus] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => setOpen(null), [closeTick]);
  const steps = d?.round?.steps ?? [];
  const ids = steps.map((s) => s.id);
  useEffect(() => {
    if (!focus && d?.round?.current_step) setFocus(d.round.current_step);
  }, [d?.round?.current_step, focus]);
  const ref = useListNav("rsi-live", "RSI live round", ids, focus, setFocus, setOpen);
  useLiveDetail(open, d, (sel, data) => {
    const s = data.round?.steps.find((x) => x.id === sel);
    return s ? stepDetail(sel, { label: `${data.round!.version} · ${s.label}`, step: s, zone: s.zone, who: s.who ?? undefined }) : null;
  }, onDetail);
  const agents = (d?.agents ?? []).filter((a) => matches(q, a.name, a.role, a.task, a.last_text));
  const msgs = (d?.messages ?? []).filter((m) => matches(q, m.from, m.to, m.type, m.subject));
  useEffect(() => {
    if (d) onCount(d.round ? `${d.round.version} · ${d.round.current_step ?? "done"} · ${msgs.length} messages` : `no round in flight · ${msgs.length} messages`);
  }, [d, msgs.length, onCount]);
  const cols: ColumnDef<RsiMessage, unknown>[] = [
    { header: "time", accessorKey: "ts", meta: { mono: true, width: 156 } },
    { header: "from", accessorKey: "from", meta: { mono: true, width: 130 } },
    { header: "to", accessorKey: "to", meta: { mono: true, width: 110 } },
    { header: "type", accessorKey: "type", meta: { width: 80 } },
    { header: "subject", accessorKey: "subject" },
  ];
  return (
    <ResultView result={res} onRetry={reload} what="RSI live round" fill>
      {(data: RsiLive) => (
        <div className="rsi-live">
          <div className="rsi-live-left" ref={ref}>
            <div className="rsi-card rsi-round-head">
              {data.round ? (
                <>
                  <div className="rsi-round-id">
                    <span className="rsi-label-cyan">Round</span> <b>{data.round.version}</b>
                    <span className="rsi-dim"> ← {data.round.parent ?? "—"} · champion {data.champion} · {data.round.rules_revision}</span>
                  </div>
                  <div className="rsi-round-title">{data.round.title}</div>
                  <div className="rsi-dim rsi-small">
                    {data.round.author} {data.round.score ? `· d = ${fmtD(data.round.score.d)} on ${data.round.score.zone}` : ""}
                    {data.others_in_flight.length ? ` · also in flight: ${data.others_in_flight.join(", ")}` : ""}
                  </div>
                </>
              ) : (
                <div className="rsi-dim">No round in flight. Champion {data.champion}.</div>
              )}
            </div>
            {data.round && (
              <ol className="rsi-timeline" aria-label="round steps">
                {data.round.steps.map((s) => (
                  <li
                    key={s.id}
                    data-rsi-item={s.id}
                    className={`rsi-tl-step is-${s.state} ${focus === s.id ? "is-focus" : ""}`}
                    onMouseEnter={() => setFocus(s.id)}
                    onClick={() => {
                      setFocus(s.id);
                      setOpen(s.id);
                    }}
                  >
                    <span className="rsi-tl-dot">{STATE_GLYPH[s.state]}</span>
                    <div className="rsi-tl-body">
                      <div className="rsi-tl-head">
                        <b>{s.label}</b>
                        <span className={`rsi-role is-${s.role}`}>{s.role}</span>
                        {s.zone && <span className="rsi-zone-tag" style={{ color: ZONE_COLOR[s.zone] }}>{s.zone}</span>}
                        <span className="rsi-tl-when">{s.state === "running" ? `running ${fmtElapsed(s.elapsed_s)}` : fmtWhen(s.ts)}</span>
                      </div>
                      {s.line && <div className="rsi-tl-line">{s.line}</div>}
                    </div>
                  </li>
                ))}
              </ol>
            )}
            <div className="rsi-card">
              <div className="rsi-sec-title">Processes</div>
              {data.processes.length === 0 ? (
                <div className="rsi-dim rsi-small">no eval.rsi process running</div>
              ) : (
                data.processes.map((p) => (
                  <div key={p.pid} className="rsi-proc" title={p.argv}>
                    <span className="rsi-pulse" /> <b className="rsi-mono">python -m eval.rsi {p.command}</b> <span className="rsi-mono">{p.version}</span>
                    <span className="rsi-dim"> · pid {(p.pids ?? [p.pid]).join(", ")} · {fmtElapsed(p.elapsed_s)}</span>
                  </div>
                ))
              )}
            </div>
            <div className="rsi-card">
              <div className="rsi-sec-title">Coordinator log (TASKS.md)</div>
              {data.tasks.slice(0, 4).map((t, i) => (
                <div key={i} className="rsi-task">
                  {t.replace(/\*\*/g, "")}
                </div>
              ))}
              {data.journal_tail.length === 0 && <div className="rsi-dim rsi-small">journal: no round recorded yet</div>}
              {data.journal_tail.map((j) => (
                <div key={j.seq} className="rsi-task">
                  <b className="rsi-mono">#{j.seq} {j.version}</b> {j.status} — {j.lesson}
                </div>
              ))}
            </div>
          </div>
          <div className="rsi-live-right">
            <div className="rsi-sec-title">
              Agents <span className="rsi-dim">{data.hub.available ? `hub ${data.hub.source}` : `hub down: ${data.hub.error ?? ""}`}</span>
            </div>
            <div className="rsi-agents">
              {agents.slice(0, 12).map((a) => (
                <div key={a.name} className={`rsi-agent is-${a.status} role-${a.role.replace(/\s+/g, "-")}`} title={a.last_text ?? ""}>
                  <div className="rsi-agent-head">
                    <span className={`rsi-agent-dot is-${a.status}`} />
                    <b className="rsi-mono">{a.name}</b>
                    <span className="rsi-agent-role">{a.role}</span>
                  </div>
                  <div className="rsi-dim rsi-small rsi-mono">
                    {a.model ?? "—"} · {a.status}
                    {a.age_s !== null ? ` · ${fmtElapsed(a.age_s)} ago` : ""}
                  </div>
                  <div className="rsi-agent-text">{a.last_message?.text ?? a.last_text ?? a.task ?? ""}</div>
                </div>
              ))}
            </div>
            <div className="rsi-sec-title">Communication log <span className="rsi-dim">last {msgs.length} hub messages</span></div>
            <div className="rsi-log">
              <DataTable label="communication log" data={msgs} columns={cols} getRowId={(m) => String(m.id)} height="fill" live />
            </div>
          </div>
        </div>
      )}
    </ResultView>
  );
}

// ------------------------------------------------------------------------------------------------ Evolution
const NODE_W = 124;
const NODE_H = 52;
const COL_GAP = 148;
const ROW_GAP = 62;

interface Placed {
  v: RsiVersion;
  x: number;
  y: number;
}

/** Tidy tree per revision: depth → x, leaves in DFS order → y, a parent centred on its children. */
export function layoutRevision(nodes: RsiVersion[]): { placed: Placed[]; width: number; height: number } {
  const ids = new Set(nodes.map((n) => n.id));
  const kids = new Map<string, RsiVersion[]>();
  const roots: RsiVersion[] = [];
  for (const n of nodes) {
    if (n.parent && ids.has(n.parent) && n.parent !== n.id) {
      if (!kids.has(n.parent)) kids.set(n.parent, []);
      kids.get(n.parent)!.push(n);
    } else roots.push(n);
  }
  const rank = (v: RsiVersion) => (v.status === "champion" ? 0 : v.status === "accepted" ? 1 : v.status === "undecided" ? 2 : v.status === "rejected" ? 3 : 4);
  const sortKids = (a: RsiVersion, b: RsiVersion) => rank(a) - rank(b) || a.id.localeCompare(b.id);
  roots.sort((a, b) => (a.reference === b.reference ? a.id.localeCompare(b.id) : a.reference ? 1 : -1));
  const placed: Placed[] = [];
  let row = 0;
  let maxDepth = 0;
  const seen = new Set<string>();
  const visit = (v: RsiVersion, depth: number): number => {
    if (seen.has(v.id)) return row;
    seen.add(v.id);
    maxDepth = Math.max(maxDepth, depth);
    const ch = (kids.get(v.id) ?? []).slice().sort(sortKids);
    let y: number;
    if (ch.length === 0) y = row++;
    else {
      const ys = ch.map((c) => visit(c, depth + 1));
      y = (ys[0] + ys[ys.length - 1]) / 2;
    }
    placed.push({ v, x: depth * COL_GAP, y: y * ROW_GAP });
    return y;
  };
  for (const r of roots) {
    visit(r, 0);
    row += 0.4;
  }
  return { placed, width: (maxDepth + 1) * COL_GAP - (COL_GAP - NODE_W) + 8, height: Math.max(1, row) * ROW_GAP + 8 };
}

function ScoreBar({ d, scale }: { d: number | null; scale: number }) {
  const w = 84;
  const x = d === null ? null : w / 2 + Math.max(-1, Math.min(1, d / scale)) * (w / 2 - 4);
  return (
    <svg className="rsi-scorebar" width={w} height={8} aria-hidden>
      <line x1={2} x2={w - 2} y1={4} y2={4} className="rsi-sb-axis" />
      <line x1={w / 2} x2={w / 2} y1={1} y2={7} className="rsi-sb-zero" />
      {x !== null && <line x1={w / 2} x2={x} y1={4} y2={4} className="rsi-sb-fill" />}
      {x !== null && <circle cx={x} cy={4} r={2.6} className="rsi-sb-dot" />}
    </svg>
  );
}

function EvolutionView({ q, onDetail, onCount, closeTick }: ViewProps) {
  const [res, reload] = useApi(api.rsiEvolution, [], { pollMs: 10000 });
  const d = dataOf(res);
  const [focus, setFocus] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => setOpen(null), [closeTick]);
  const layouts = useMemo(() => {
    if (!d) return [];
    const byId = new Map(d.nodes.map((n) => [n.id, n]));
    return d.revisions.map((r) => ({ rev: r, ...layoutRevision(r.versions.map((id) => byId.get(id)!).filter(Boolean)) }));
  }, [d]);
  const order = useMemo(() => layouts.flatMap((l) => [...l.placed].sort((a, b) => a.x - b.x || a.y - b.y).map((p) => p.v.id)), [layouts]);
  useEffect(() => {
    if (!focus && d) setFocus(d.champion);
  }, [d, focus]);
  const ref = useListNav("rsi-evolution", "RSI versions", order, focus, setFocus, setOpen);
  useLiveDetail(open, d, (sel, data) => {
    const v = data.nodes.find((n) => n.id === sel);
    return v ? versionDetail(v) : null;
  }, onDetail);
  useEffect(() => {
    if (!d) return;
    const by = (s: string) => d.nodes.filter((n) => n.status === s).length;
    onCount(`${d.nodes.length} versions · ★ ${d.champion} · ✓ ${by("accepted")} · ✗ ${by("rejected")} · · ${by("undecided")} · ◇ ${by("reference")}`);
  }, [d, onCount]);
  const scale = useMemo(() => Math.max(0.01, ...(d?.nodes ?? []).map((n) => Math.abs(n.score?.d ?? 0))), [d]);
  return (
    <ResultView result={res} onRetry={reload} what="RSI versions" fill>
      {(data: RsiEvolution) => (
        <div className="rsi-evo-wrap" ref={ref}>
          <div className="rsi-evo">
            {layouts.map(({ rev, placed, width, height }, ci) => {
              const pos = new Map(placed.map((p) => [p.v.id, p]));
              return (
                <div key={rev.id} className="rsi-evo-col">
                  <div className="rsi-evo-head">
                    {ci > 0 && <span className="rsi-neq" title="a harness revision: versions are not comparable across it">≠</span>}
                    <span className="rsi-evo-h">{rev.id}</span>
                    <span className="rsi-dim rsi-mono">{rev.title ? rev.title.slice(0, 40) : ""}</span>
                  </div>
                  <div className="rsi-evo-sub rsi-dim rsi-small">{rev.date ?? ""} {rev.status ? `· ${rev.status.length > 90 ? rev.status.slice(0, 89) + "…" : rev.status}` : ""}</div>
                  <div className="rsi-evo-body" style={{ width, height }}>
                    <svg className="rsi-evo-edges" width={width} height={height} aria-hidden>
                      {placed.map((p) => {
                        const par = p.v.parent ? pos.get(p.v.parent) : undefined;
                        if (!par) return null;
                        const x1 = par.x + NODE_W;
                        const y1 = par.y + NODE_H / 2;
                        const x2 = p.x;
                        const y2 = p.y + NODE_H / 2;
                        const mx = (x1 + x2) / 2;
                        const kind = p.v.status === "champion" || p.v.status === "accepted" ? "lineage" : p.v.status === "rejected" ? "rejected" : p.v.status === "undecided" ? "undecided" : "reference";
                        return <path key={p.v.id} d={`M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`} className={`rsi-edge is-${kind}`} />;
                      })}
                    </svg>
                    {placed.map((p) => {
                      const v = p.v;
                      const dim = !matches(q, v.id, v.title, v.hypothesis, v.status);
                      const label = v.score ? fmtD(v.score.d) : v.status === "reference" ? "reference" : v.status === "undecided" ? "undecided" : v.id === "v001" ? "baseline" : "—";
                      return (
                        <button
                          key={v.id}
                          data-rsi-item={v.id}
                          className={`rsi-vnode is-${v.status} ${v.current_step ? "is-inflight" : ""} ${focus === v.id ? "is-focus" : ""} ${dim ? "is-dim" : ""}`}
                          style={{ left: p.x, top: p.y, width: NODE_W, height: NODE_H }}
                          onMouseEnter={() => {
                            setFocus(v.id);
                            if (open) setOpen(v.id);
                          }}
                          onClick={() => {
                            setFocus(v.id);
                            setOpen(v.id);
                          }}
                          title={`${v.id} — ${v.title ?? ""}\n${v.status} (${v.status_source})${v.score ? `\nd = ${fmtD(v.score.d)} on ${v.score.zone}${v.score.vs ? ` vs ${v.score.vs}` : ""}` : ""}${v.current_step ? `\nnow: ${v.current_step}` : ""}`}
                        >
                          <span className="rsi-vnode-top">
                            <b>{v.id}</b>
                            <span className={`rsi-vicon is-${v.status}`}>{STATUS_GLYPH[v.status]}</span>
                          </span>
                          <span className="rsi-vnode-score">
                            {label}
                            {v.score && <span className="rsi-vzone">{v.score.zone === "decide" ? "D" : "E"}</span>}
                            {v.current_step && <span className="rsi-vnow">▶ {v.current_step}</span>}
                          </span>
                          <ScoreBar d={v.score?.d ?? null} scale={scale} />
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
          <div className="rsi-legend rsi-small">
            <span><b className="rsi-vicon is-champion">★</b> champion</span>
            <span><b className="rsi-vicon is-accepted">✓</b> accepted</span>
            <span><b className="rsi-vicon is-rejected">✗</b> rejected</span>
            <span><b className="rsi-vicon is-reference">◇</b> reference</span>
            <span><b className="rsi-vicon is-undecided">·</b> undecided</span>
            <span className="rsi-dim">score: {data.score_note} · D = decide, E = explore</span>
          </div>
        </div>
      )}
    </ResultView>
  );
}

// ------------------------------------------------------------------------------------------------ Architecture
const ROLE_HEAD: Record<string, { label: string; cls: string }> = {
  proposer: { label: "RSI proposer", cls: "proposer" },
  critic: { label: "Visibility critic", cls: "critic" },
  runner: { label: "Loop", cls: "runner" },
  evaluator: { label: "Evaluator", cls: "evaluator" },
  coordinator: { label: "Loop", cls: "runner" },
};

/** Bins for the right-hand mini timeline: days when the events span ≤ 21 days, else months. */
export function timeBins(events: RsiEvent[]): { key: string; label: string; start: number; end: number }[] {
  const ts = events.map((e) => (e.ts ? Date.parse(e.ts) : NaN)).filter((t) => Number.isFinite(t));
  if (!ts.length) return [];
  const lo = Math.min(...ts);
  const hi = Math.max(...ts);
  const DAY = 86400000;
  const out: { key: string; label: string; start: number; end: number }[] = [];
  const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  if (hi - lo <= 21 * DAY) {
    const start = Date.UTC(new Date(lo).getUTCFullYear(), new Date(lo).getUTCMonth(), new Date(lo).getUTCDate());
    for (let t = start; t <= hi; t += DAY) {
      const d = new Date(t);
      out.push({ key: d.toISOString().slice(0, 10), label: `${MON[d.getUTCMonth()]} ${d.getUTCDate()}`, start: t, end: t + DAY });
    }
  } else {
    const d0 = new Date(lo);
    let y = d0.getUTCFullYear();
    let m = d0.getUTCMonth();
    while (Date.UTC(y, m, 1) <= hi) {
      out.push({ key: `${y}-${m + 1}`, label: MON[m], start: Date.UTC(y, m, 1), end: Date.UTC(y, m + 1, 1) });
      m += 1;
      if (m === 12) {
        m = 0;
        y += 1;
      }
    }
  }
  return out;
}

function ArchitectureView({ q, onDetail, onCount, closeTick }: ViewProps) {
  const [res, reload] = useApi(api.rsiArchitecture, [], { pollMs: 7000 });
  const d = dataOf(res);
  const [focus, setFocus] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => setOpen(null), [closeTick]);
  const ids = useMemo(() => [...(d?.outer ?? []).map((o) => o.id), ...(d?.inner ?? []).map((s) => s.id)], [d]);
  const current = d?.in_flight.at(-1)?.current_step ?? null;
  useEffect(() => {
    if (!focus && d) setFocus(current ?? "propose");
  }, [d, focus, current]);
  const ref = useListNav("rsi-architecture", "RSI loops", ids, focus, setFocus, setOpen);
  useLiveDetail(open, d, (sel, data) => {
    const o = data.outer.find((x) => x.id === sel);
    if (o) return stepDetail(sel, { label: `Outer loop · ${o.label}`, who: o.lines.join(" · ") });
    const s = data.inner.find((x) => x.id === sel);
    if (!s) return null;
    return stepDetail(sel, {
      label: `Inner loop · ${s.label}`, who: `${s.role_label} — ${s.who}`, model: s.model, zone: s.zone, count: s.count,
      current: s.current.map((c) => `${c.version} (${c.state})`), events: data.events.filter((e) => e.step === sel),
    });
  }, onDetail);
  useEffect(() => {
    if (d) onCount(`champion ${d.champion.id} · ${d.in_flight.length ? `in flight ${d.in_flight.map((f) => `${f.id}@${f.current_step ?? "—"}`).join(", ")}` : "nothing in flight"} · ${d.events.length} zone events`);
  }, [d, onCount]);
  const open1 = (id: string) => {
    setFocus(id);
    setOpen(id);
  };
  return (
    <ResultView result={res} onRetry={reload} what="RSI architecture" fill>
      {(data: RsiArchitecture) => {
        const inner = data.inner;
        // role header groups: consecutive steps of the same role share one header card
        const groups: { role: string; from: number; span: number; model: string; who: string }[] = [];
        inner.forEach((s, i) => {
          const role = s.role === "coordinator" ? "runner" : s.role;
          const g = groups.at(-1);
          if (g && g.role === role) g.span += 1;
          else groups.push({ role, from: i, span: 1, model: s.model, who: s.who });
        });
        const bins = timeBins(data.events);
        const focusStep = inner.find((s) => s.id === focus) ?? inner.find((s) => s.id === current) ?? null;
        const focusOuter = data.outer.find((o) => o.id === focus) ?? null;
        const evs = data.events.filter((e) => matches(q, e.version));
        const nCols = inner.length;
        const gridCols = `150px repeat(${nCols}, minmax(74px, 1fr)) 230px`;
        return (
          <div className="rsi-arch" ref={ref}>
            {/* ---------------------------------------------------- outer loop */}
            <div className="rsi-loop rsi-outer">
              <span className="rsi-loop-pill is-outer">Outer loop</span>
              <div className="rsi-outer-row">
                {data.outer.map((o, i) => (
                  <div key={o.id} className="rsi-outer-cell">
                    {i > 0 && <span className="rsi-dash-arrow" aria-hidden />}
                    <button
                      data-rsi-item={o.id}
                      className={`rsi-card rsi-onode is-${o.id} st-${o.state} ${focus === o.id ? "is-focus" : ""}`}
                      onMouseEnter={() => setFocus(o.id)}
                      onClick={() => open1(o.id)}
                    >
                      <b>{o.label}</b>
                      {o.lines.map((l, j) => (
                        <span key={j} className="rsi-mono rsi-dim">
                          {l}
                        </span>
                      ))}
                    </button>
                  </div>
                ))}
              </div>
              <div className="rsi-outer-links">
                <span className="rsi-up-link">every 8 rounds</span>
                <span className="rsi-down-link">{data.outer.at(-1)?.revision ?? ""}</span>
              </div>
            </div>

            {/* ---------------------------------------------------- inner loop */}
            <div className="rsi-loop rsi-inner">
              <span className="rsi-loop-pill is-inner">Inner loop</span>
              <div className="rsi-inner-grid" style={{ gridTemplateColumns: gridCols }}>
                <div className="rsi-card rsi-champ" style={{ gridColumn: "1", gridRow: "1 / span 2" }}>
                  <span className="rsi-label-cyan">Champion</span>
                  <span className="rsi-champ-id">{data.champion.id}</span>
                  <span className="rsi-mono rsi-dim rsi-small">{data.champion.score ? `${fmtD(data.champion.score.d)} on ${data.champion.score.zone}` : "baseline (HAR-RV)"}</span>
                </div>
                {groups.map((g) => (
                  <div key={g.from} className={`rsi-rolehead is-${ROLE_HEAD[g.role]?.cls ?? "runner"}`} style={{ gridColumn: `${g.from + 2} / span ${g.span}`, gridRow: "1" }}>
                    <b>{ROLE_HEAD[g.role]?.label ?? g.role}</b>
                    <span className="rsi-mono rsi-dim">{g.model}</span>
                  </div>
                ))}
                {inner.map((s, i) => (
                  <button
                    key={s.id}
                    data-rsi-item={s.id}
                    className={`rsi-card rsi-step ${s.current.length ? "is-current" : ""} ${s.current.some((c) => c.state === "running") ? "is-running" : ""} ${focus === s.id ? "is-focus" : ""}`}
                    style={{ gridColumn: String(i + 2), gridRow: "2" }}
                    onMouseEnter={() => setFocus(s.id)}
                    onClick={() => open1(s.id)}
                    title={STEP_TEXT[s.id]}
                  >
                    {i > 0 && <span className="rsi-chev" aria-hidden>›</span>}
                    <span className="rsi-step-label">{s.label}</span>
                    <span className="rsi-mono rsi-dim">×{s.count}</span>
                    {s.current.map((c) => (
                      <span key={c.version} className="rsi-step-here rsi-mono">
                        {c.state === "running" ? "▶" : "•"} {c.version}
                      </span>
                    ))}
                  </button>
                ))}
                <div className="rsi-desc rsi-card" style={{ gridColumn: String(nCols + 2), gridRow: "1 / span 3" }}>
                  {focusOuter ? (
                    <>
                      <span className="rsi-label-purple">{focusOuter.label}</span>
                      <p>{OUTER_TEXT[focusOuter.id]}</p>
                    </>
                  ) : focusStep ? (
                    <>
                      <span className="rsi-label-cyan">{focusStep.label}</span>
                      <p>{STEP_TEXT[focusStep.id]}</p>
                      <span className="rsi-dim rsi-small">
                        {focusStep.role_label} · {focusStep.who}
                      </span>
                    </>
                  ) : null}
                  <span className="rsi-dim rsi-small">Enter: details</span>
                </div>
                <div className="rsi-return" style={{ gridColumn: `1 / span ${nCols + 1}`, gridRow: "3" }} aria-hidden>
                  <span className="rsi-return-line" />
                </div>

                {/* zone rows + mini timeline header */}
                <div style={{ gridColumn: String(nCols + 2), gridRow: "4" }} className="rsi-tl-head-row">
                  {bins
                    .filter((_, i) => bins.length <= 6 || i % Math.ceil(bins.length / 6) === 0)
                    .map((b) => (
                      <span key={b.key}>{b.label}</span>
                    ))}
                </div>
                {data.zones.map((z, zi) => {
                  const row = zi + 5;
                  return (
                    <ZoneRow key={z.id} row={row} z={z} inner={inner} evs={evs.filter((e) => e.zone === z.id)} bins={bins} nCols={nCols} currentStep={current} />
                  );
                })}
              </div>
            </div>

            {/* ---------------------------------------------------- analysis strip */}
            <div className="rsi-loop rsi-analysis">
              <span className="rsi-loop-pill is-analysis">Analysis {data.chain.version ? `· round ${data.chain.version}` : ""}</span>
              {data.chain.nodes.length === 0 ? (
                <div className="rsi-dim">No round yet.</div>
              ) : (
                <div className="rsi-chain">
                  {data.chain.nodes.map((n, i) => (
                    <div key={i} className="rsi-chain-cell">
                      {i > 0 && <span className="rsi-arrow" aria-hidden>→</span>}
                      <div className={`rsi-card rsi-cnode is-${n.kind} st-${n.state}`} title={n.line ?? ""}>
                        <b className="rsi-mono">{n.label}</b>
                        <span className="rsi-dim rsi-small">{n.who}</span>
                        <span className="rsi-small">
                          <StateDot state={n.state} /> {n.state === "running" ? fmtElapsed(n.elapsed_s) : fmtWhen(n.ts)}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
              <div className="rsi-dim rsi-small rsi-notshown">Not shown: {data.not_shown.join(" · ")}.</div>
            </div>
          </div>
        );
      }}
    </ResultView>
  );
}

function ZoneRow({ row, z, inner, evs, bins, nCols, currentStep }: { row: number; z: RsiArchitecture["zones"][number]; inner: RsiArchitecture["inner"]; evs: RsiEvent[]; bins: ReturnType<typeof timeBins>; nCols: number; currentStep: string | null }): ReactNode {
  const color = ZONE_COLOR[z.id];
  return (
    <>
      <div className="rsi-zone-label" style={{ gridColumn: "1", gridRow: String(row) }}>
        <span className="rsi-zone-name" style={{ color }}>
          {z.label}
        </span>
        <span className="rsi-zone-n rsi-mono">{z.n ?? ""}</span>
        <span className="rsi-dim rsi-small">{z.sub}</span>
      </div>
      {inner.map((s, i) => {
        const here = evs.filter((e) => e.step === s.id);
        return (
          <div key={s.id} className={`rsi-zone-cell ${s.id === currentStep ? "is-current" : ""}`} style={{ gridColumn: String(i + 2), gridRow: String(row) }}>
            {here.slice(-4).map((e, k) => (
              <span key={k} className="rsi-zev" title={`${e.version} ${e.step} ${e.state} ${fmtWhen(e.ts)}`}>
                <span className={`rsi-zdot is-${e.state}`} style={{ background: color }} data-cell />
                <span className="rsi-zdot-v">{e.version}</span>
              </span>
            ))}
          </div>
        );
      })}
      <div className="rsi-zone-tl" style={{ gridColumn: String(nCols + 2), gridRow: String(row) }}>
        {bins.map((b) => {
          const n = evs.filter((e) => e.ts && Date.parse(e.ts) >= b.start && Date.parse(e.ts) < b.end).length;
          return <span key={b.key} className={`rsi-zsq ${n ? "is-on" : ""}`} style={n ? { background: color } : undefined} title={`${b.label}: ${n} event${n === 1 ? "" : "s"}`} />;
        })}
        {z.sealed && <span className="rsi-dim rsi-small">sealed</span>}
      </div>
    </>
  );
}
