/**
 * The SimVenue session shared by the execution apps (Sim orders, Sim fills, Sim positions, Risk, Audit chain).
 * DASH-UX-004 splits the old 9-pane execution grid into one app per table; the session, its SSE stream and its rows
 * live here so switching apps keeps them. Nothing happens until an execution app mounts (`useSim()` activates it):
 * the Overview never creates a session.
 */
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, dataOf, type Result } from "../api/client";
import type { OmsModel, OmsSession, OrderRequest, RiskDecision } from "../api/types";
import { useApi, useStream } from "../api/useApi";

export type Row = Record<string, unknown>;
export type Decision = RiskDecision & { order_id?: string };

interface Sim {
  active: boolean;
  activate: () => void;
  model: Result<OmsModel>;
  sessions: OmsSession[];
  sid: string | null;
  setSid: (s: string) => void;
  newSession: () => Promise<void>;
  createError: string | null;
  info: OmsSession | undefined;
  archived: boolean;
  orders: Row[];
  fills: Row[];
  audit: Row[];
  positions: OmsSession["positions"];
  decision: Decision | null;
  status: "connecting" | "open" | "closed" | "error";
  submit: (o: OrderRequest) => Promise<{ order_id: string; risk_decision: RiskDecision } | { error: string }>;
  cancel: (oid: string) => Promise<string | null>;
  kill: () => Promise<void>;
  reloadInfo: () => void;
  loadErr: string | null;
}

const Ctx = createContext<Sim | null>(null);

function upsert(rows: Row[], key: string, r: Row): Row[] {
  const i = rows.findIndex((x) => x[key] === r[key]);
  if (i < 0) return [...rows, r];
  const next = rows.slice();
  next[i] = { ...rows[i], ...r };
  return next;
}

/** Session fills carry no fill id: identify one by order, time, qty and price. */
export function fillKey(f: Row): string {
  return `${String(f.order_id)}|${String(f.ts)}|${String(f.qty)}|${String(f.price)}`;
}

export function SimProvider({ children, wantNew }: { children: ReactNode; wantNew?: boolean }) {
  const [active, setActive] = useState(false);
  const activate = useCallback(() => setActive(true), []);
  const [model] = useApi(active ? api.omsModel : null, [active]);
  const [sessionsRes, reloadSessions] = useApi(active ? api.sessions : null, [active], { pollMs: 5000 });
  const [sid, setSid] = useState<string | null>(null);
  const [createError, setCreateError] = useState<string | null>(null);
  const list = dataOf(sessionsRes) ?? [];
  const liveSession = list.find((x) => x.state !== "archived");

  const newSession = useCallback(async () => {
    try {
      const r = await api.createSession({ venue: "sim", seed: Math.floor(Math.random() * 1000) });
      setSid(r.session_id);
      setCreateError(null);
      reloadSessions();
    } catch (e) {
      setCreateError(String((e as Error)?.message ?? e));
    }
  }, [reloadSessions]);

  // on activation: reuse the newest live session, else create one (once)
  const created = useRef(false);
  useEffect(() => {
    if (!active || created.current || sessionsRes.state === "loading" || sessionsRes.state === "error") return;
    if (liveSession && !wantNew) return;
    created.current = true;
    void newSession();
  }, [active, sessionsRes.state, liveSession, wantNew, newSession]);

  const current = sid ?? liveSession?.session_id ?? list[0]?.session_id ?? null;
  const archived = list.find((x) => x.session_id === current)?.state === "archived";

  const [info, reloadInfo] = useApi(current ? () => api.session(current) : null, [current], { pollMs: 4000 });
  const [orders, setOrders] = useState<Row[]>([]);
  const [fills, setFills] = useState<Row[]>([]);
  const [audit, setAudit] = useState<Row[]>([]);
  const [positions, setPositions] = useState<OmsSession["positions"]>([]);
  const [decision, setDecision] = useState<Decision | null>(null);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [auditTick, setAuditTick] = useState(0);

  useEffect(() => {
    if (auditTick === 0 || !current) return;
    const t = setTimeout(() => {
      api.sessionRows(current, "audit", { limit: 5000 }).then((a) => setAudit(a.items), () => undefined);
    }, 250);
    return () => clearTimeout(t);
  }, [current, auditTick]);

  useEffect(() => {
    if (!current) return;
    let live = true;
    setOrders([]);
    setFills([]);
    setAudit([]);
    setDecision(null);
    const none = Promise.resolve({ items: [] as Row[] });
    Promise.all([
      archived ? none : api.sessionRows(current, "orders", { limit: 5000 }),
      archived ? none : api.sessionRows(current, "fills", { limit: 5000 }),
      api.sessionRows(current, "audit", { limit: 5000 }),
    ]).then(
      ([o, f, a]) => {
        if (!live) return;
        setOrders(o.items);
        setFills(f.items);
        setAudit(a.items);
      },
      (e) => live && setLoadErr(String(e?.message ?? e)),
    );
    return () => {
      live = false;
    };
  }, [current, archived]);

  useEffect(() => {
    if (info.state === "loaded") setPositions(info.data.positions);
  }, [info]);

  const onEvent = useCallback((ev: { event: string; data: string }) => {
    let d: Row;
    try {
      d = JSON.parse(ev.data);
    } catch {
      return;
    }
    if (ev.event === "order") setOrders((r) => upsert(r, "order_id", d));
    else if (ev.event === "fill") setFills((r) => (r.some((x) => fillKey(x) === fillKey(d)) ? r : [...r, d]));
    else if (ev.event === "audit") {
      setAudit((r) => (r.some((x) => x.seq === d.seq) ? r : [...r, d]));
      setAuditTick((n) => n + 1);
    } else if (ev.event === "risk") {
      if (Array.isArray(d.checks)) setDecision(d as unknown as Decision);
    } else if (ev.event === "position") {
      if (Array.isArray(d.positions)) setPositions(d.positions as OmsSession["positions"]);
      else if (d.instrument) setPositions((ps) => upsert(ps as unknown as Row[], "instrument", d) as unknown as OmsSession["positions"]);
    }
  }, []);
  const status = useStream(archived || !current ? null : api.sessionStreamUrl(current), onEvent);

  const submit = useCallback(
    async (o: OrderRequest) => {
      if (!current) return { error: "no session" };
      try {
        const r = await api.submitOrder(current, o);
        setDecision({ ...r.risk_decision, order_id: r.order_id });
        return r;
      } catch (e) {
        return { error: String((e as Error)?.message ?? e) };
      }
    },
    [current],
  );
  const cancel = useCallback(
    async (oid: string) => {
      if (!current) return "no session";
      try {
        await api.cancelOrder(current, oid);
        return null;
      } catch (e) {
        return String((e as Error)?.message ?? e);
      }
    },
    [current],
  );
  const kill = useCallback(async () => {
    if (!current) return;
    try {
      await api.kill(current);
    } finally {
      reloadInfo();
    }
  }, [current, reloadInfo]);

  const value: Sim = {
    active,
    activate,
    model,
    sessions: list,
    sid: current,
    setSid,
    newSession,
    createError,
    info: dataOf(info),
    archived,
    orders,
    fills,
    audit,
    positions,
    decision,
    status,
    submit,
    cancel,
    kill,
    reloadInfo,
    loadErr,
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/** The shared session; mounting an execution app activates it. */
export function useSim(): Sim {
  const s = useContext(Ctx);
  if (!s) throw new Error("useSim outside SimProvider");
  const { activate } = s;
  useEffect(() => activate(), [activate]);
  return s;
}
