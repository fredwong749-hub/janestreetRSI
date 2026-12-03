/** Types of the RSI tracker endpoints (dashboard/api/routers/rsi.py; docs/dashboard/RSI-TRACKER.md). Hand-written:
 * the router returns plain dicts, so the generated openapi.d.ts carries no schema for them. */

export type StepState = "pass" | "fail" | "running" | "pending" | "skipped" | "unknown";
export type Role = "proposer" | "critic" | "runner" | "evaluator" | "coordinator";
export type ZoneId = "explore" | "decide" | "gate" | "test" | "live";

export interface RsiStep {
  id: string;
  label: string;
  role: Role;
  zone: ZoneId | null;
  state: StepState;
  ts: string | null;
  line: string | null;
  source: string | null;
  elapsed_s?: number | null;
  pid?: number;
  who?: string | null;
}

export interface RsiScore {
  d: number;
  zone: "decide" | "explore";
  vs: string | null;
  t: number | null;
  baseline?: boolean;
}

export type VersionStatus = "champion" | "accepted" | "rejected" | "reference" | "undecided";

export interface RsiVersion {
  id: string;
  parent: string | null;
  title: string | null;
  hypothesis: string | null;
  changes: { what?: string; problem?: string; expected_effect?: string; how_to_check?: string }[];
  expected_change: { strata?: string[]; share?: number; direction?: string } | null;
  created: string | null;
  author: string | null;
  rules_revision: string;
  reference: boolean;
  status: VersionStatus;
  status_source: string;
  journal_status: string | null;
  score: RsiScore | null;
  steps: RsiStep[];
  current_step: string | null;
  lesson: string | null;
  what_happened: string | null;
}

export interface RsiOuterNode {
  id: "auditor" | "proposal" | "decision" | "engineer" | "harness";
  label: string;
  state: string;
  lines: string[];
  revision?: string;
}

export interface RsiInnerStep {
  id: string;
  label: string;
  role: Role;
  zone: ZoneId | null;
  role_label: string;
  who: string;
  model: string;
  count: number;
  current: { version: string; state: StepState }[];
}

export interface RsiZone {
  id: ZoneId;
  label: string;
  sub: string;
  n: number | null;
  strata: Record<string, number> | null;
  source: string | null;
  sealed: boolean;
}

export interface RsiEvent {
  version: string;
  step: string;
  zone: ZoneId;
  state: StepState;
  ts: string | null;
}

export interface RsiChainNode {
  kind: "version" | "proposer" | "critic" | "runner" | "gate" | "record";
  label: string;
  who: string;
  step: string | null;
  state: StepState;
  line: string | null;
  ts: string | null;
  elapsed_s: number | null;
}

export interface RsiArchitecture {
  generated_at: string;
  source: string;
  split: string;
  champion: { id: string; score: RsiScore | null; title: string | null };
  outer: RsiOuterNode[];
  inner: RsiInnerStep[];
  in_flight: { id: string; current_step: string | null; parent: string | null }[];
  zones: RsiZone[];
  events: RsiEvent[];
  chain: { version: string | null; nodes: RsiChainNode[] };
  not_shown: string[];
}

export interface RsiEvolution {
  generated_at: string;
  champion: string;
  revisions: { id: string; title: string | null; date: string | null; status: string | null; versions: string[] }[];
  nodes: RsiVersion[];
  edges: { from: string; to: string; accepted: boolean }[];
  noise: Record<string, unknown> | null;
  score_note: string;
}

export interface RsiProc {
  pid: number;
  pids?: number[];
  command: string;
  version: string | null;
  champion: string | null;
  elapsed_s: number | null;
  argv: string;
}

export interface RsiAgent {
  name: string;
  role: string;
  status: string;
  model: string | null;
  task: string | null;
  last_tool: string | null;
  last_text: string | null;
  age_s: number | null;
  last_message: { ts: string | null; type: string | null; text: string | null } | null;
}

export interface RsiMessage {
  id: number;
  ts: string | null;
  from: string | null;
  to: string | null;
  type: string | null;
  subject: string | null;
  reply_to: number | null;
}

export interface RsiJournalRecord {
  seq: number;
  ts: string;
  version: string;
  parent: string | null;
  champion: string | null;
  status: string;
  hypothesis: string;
  what_happened: string;
  lesson: string;
  rules_revision?: string;
}

export interface RsiLive {
  generated_at: string;
  champion: string;
  round: {
    version: string;
    parent: string | null;
    title: string | null;
    author: string | null;
    rules_revision: string;
    current_step: string | null;
    steps: RsiStep[];
    score: RsiScore | null;
  } | null;
  others_in_flight: string[];
  processes: RsiProc[];
  hub: { available: boolean; error: string | null; source: string };
  agents: RsiAgent[];
  messages: RsiMessage[];
  tasks: string[];
  ledger: { seq: number; ts: string; kind: string; trial_id: string; text: string }[];
  journal_tail: RsiJournalRecord[];
}

export interface RsiJournal {
  generated_at: string;
  verify: { ok: boolean; reason: string; n: number; path: string };
  records: RsiJournalRecord[];
}
