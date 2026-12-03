/**
 * Execution apps (DASH-UX-004, SIMULATION only): Sim orders, Sim fills, Sim positions, Risk, Audit chain over the one
 * shared SimVenue session (lib/sim.tsx), plus Lifecycle and Exec model. Each is ONE table; the order ticket, an
 * order's record and the example CANDIDATE.yaml open in the detail pane.
 */
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { api, dataOf } from "../api/client";
import type { OmsModel, OrderRequest } from "../api/types";
import { useAction, useApi } from "../api/useApi";
import { AppFrame, DetailSection, countText, useAppSearch } from "../components/AppFrame";
import { DataTable, columnsFromKeys, type ColumnDef } from "../components/DataTable";
import { ErrorBox, ResultView } from "../components/ResultView";
import { FormRow, FormTable, Hash, KvGrid, LiveDot, StatusBadge } from "../components/ui";
import { cellText, fmtTs, fmtUsd } from "../lib/format";
import { fillKey, useSim, type Row } from "../lib/sim";

const right = { align: "right" as const };
const SIM_FACT = { label: "PAPER", text: "SimVenue session: no live trading path, no deploy ticket" };

function RecordKv({ r }: { r: Row }) {
  return <KvGrid label="record" items={Object.entries(r).map(([k, v]) => [k, cellText(v), cellText(v)])} />;
}

/** Session picker + live dot + new-session button: the strip tools of every session app. */
function SessionTools({ extra }: { extra?: ReactNode }) {
  const sim = useSim();
  return (
    <>
      <select className="ctl font-mono w-[230px]" value={sim.sid ?? ""} onChange={(e) => sim.setSid(e.target.value)} aria-label="session">
        {sim.sessions.map((x) => (
          <option key={x.session_id} value={x.session_id}>
            {x.session_id} · {x.state}
          </option>
        ))}
      </select>
      {sim.sid && !sim.archived && <LiveDot status={sim.status} />}
      {extra}
    </>
  );
}

function useNewSessionParam() {
  const [params, setParams] = useSearchParams();
  const sim = useSim();
  const done = useRef(false);
  useEffect(() => {
    if (done.current || params.get("new") !== "1") return;
    done.current = true;
    void sim.newSession();
    setParams(
      (p) => {
        p.delete("new");
        return p;
      },
      { replace: true },
    );
  }, [params, setParams, sim]);
}

// ---------------------------------------------------------------- Sim orders

const ORDER_KEYS = ["order_id", "submitted_at", "instrument", "side", "type", "tag"];

export function SimOrders() {
  const sim = useSim();
  useNewSessionParam();
  const [params, setParams] = useSearchParams();
  const s = useAppSearch();
  const ticket = params.get("ticket") === "1";
  const [sel, setSel] = useState<string | null>(null);
  const [cancelErr, setCancelErr] = useState<string | null>(null);
  const setTicket = (on: boolean) =>
    setParams(
      (p) => {
        if (on) p.set("ticket", "1");
        else p.delete("ticket");
        return p;
      },
      { replace: true },
    );
  const orderCols: ColumnDef<Row, unknown>[] = [
    ...columnsFromKeys<Row>(ORDER_KEYS),
    { header: "order", columns: columnsFromKeys<Row>(["qty", "limit_price"], { qty: 1, limit_price: 1 }) },
    { header: "execution", columns: [...columnsFromKeys<Row>(["status"]), ...columnsFromKeys<Row>(["filled_qty", "avg_px"], { filled_qty: 1, avg_px: 1 })] },
  ];
  const order = sim.orders.find((o) => o.order_id === sel) ?? null;
  const m = dataOf(sim.model);
  const killed = sim.info?.kill_switch.triggered ?? false;
  const detail = ticket
    ? {
        title: "order ticket",
        body:
          sim.sid && !sim.archived && m ? (
            <OrderTicket m={m} refPrices={sim.info?.ref_prices ?? null} disabled={killed} />
          ) : (
            <div className="text-muted px-2">{sim.archived ? "Archived session: start a new session to trade." : "Creating a sim session…"}</div>
          ),
      }
    : order
      ? {
          title: `order ${String(order.order_id)}`,
          right: ["NEW", "PARTIALLY_FILLED", "PENDING_NEW"].includes(String(order.status)) ? (
            <button className="btn" onClick={async () => setCancelErr(await sim.cancel(String(order.order_id)))}>
              cancel order
            </button>
          ) : null,
          body: (
            <>
              {cancelErr && <ErrorBox code="cancel" message={cancelErr} what="cancel" />}
              <RecordKv r={order} />
              {sim.decision?.order_id === order.order_id && <RiskTable title="Risk decision for this order" />}
            </>
          ),
        }
      : null;
  return (
    <AppFrame
      app="orders"
      search={s}
      placeholder="Search orders"
      fact={SIM_FACT}
      tools={<SessionTools />}
      actions={[
        { label: "New order", run: () => setTicket(true), disabled: !sim.sid || sim.archived },
        { label: "New session", run: () => void sim.newSession() },
      ]}
      keys={{ n: () => setTicket(true) }}
      count={`${countText(s.shown, s.total, "orders")}${sim.info ? ` · cash ${fmtUsd(sim.info.cash)}` : ""}${killed ? " · KILL SWITCH" : ""}`}
      detail={detail}
      onClose={() => (ticket ? setTicket(false) : setSel(null))}
    >
      {sim.createError && <ErrorBox code="create" message={sim.createError} what="session" />}
      {sim.loadErr && <ErrorBox code="load" message={sim.loadErr} what="session rows" />}
      <DataTable label="session orders" data={sim.orders} columns={orderCols} {...s.table} live getRowId={(r) => String(r.order_id)} initialSort={[{ id: "submitted_at", desc: true }]} onOpen={(r) => (setTicket(false), setSel(String(r.order_id)))} selected={(r) => r.order_id === sel} />
    </AppFrame>
  );
}

/** Ticket validation (Kado form errors): returns field → message. */
export function ticketErrors(o: OrderRequest, instruments: string[]): Partial<Record<"instrument" | "qty" | "limit_price", string>> {
  const e: Partial<Record<"instrument" | "qty" | "limit_price", string>> = {};
  if (!o.instrument.trim()) e.instrument = "required";
  else if (instruments.length && !instruments.includes(o.instrument)) e.instrument = `no reference price for ${o.instrument}: risk will reject it (known: ${instruments.join(", ")})`;
  if (!Number.isInteger(o.qty) || o.qty < 1) e.qty = "a positive whole number of contracts";
  if (o.type === "limit" && (o.limit_price == null || !Number.isFinite(o.limit_price) || o.limit_price <= 0)) e.limit_price = "a limit order needs a positive limit price";
  return e;
}

function OrderTicket({ m, refPrices, disabled }: { m: OmsModel; refPrices: Record<string, number> | null; disabled: boolean }) {
  const sim = useSim();
  const instruments = Object.keys(refPrices ?? (m.limits as { instruments?: Record<string, unknown> }).instruments ?? { ES: 1, VX: 1 });
  const [o, setO] = useState<OrderRequest>({ instrument: instruments[0] ?? "ES", side: "BUY", qty: 1, type: "market", tag: "dash" });
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ order_id: string; ok: boolean } | { error: string } | null>(null);
  const set = <K extends keyof OrderRequest>(k: K, v: OrderRequest[K]) => setO((x) => ({ ...x, [k]: v }));
  const errs = ticketErrors(o, instruments);
  const blocking = errs.qty || errs.limit_price || (!o.instrument.trim() ? errs.instrument : undefined);
  const first = useRef<HTMLInputElement>(null);
  useEffect(() => first.current?.focus(), []);
  return (
    <div className="px-2 py-1">
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (blocking) return;
          setBusy(true);
          const r = await sim.submit({ ...o, limit_price: o.type === "limit" ? o.limit_price : undefined });
          setBusy(false);
          setResult("error" in r ? r : { order_id: r.order_id, ok: r.risk_decision.ok });
        }}
      >
        <FormTable className="w-full">
          <FormRow label="instrument" htmlFor="t-ins" error={errs.instrument} tip={`sim reference prices: ${instruments.map((i) => `${i} ${refPrices?.[i] ?? "?"}`).join(", ")}`}>
            <input ref={first} id="t-ins" className="ctl font-mono w-28" value={o.instrument} onChange={(e) => set("instrument", e.target.value)} list="t-ins-list" aria-invalid={!!errs.instrument} />
            <datalist id="t-ins-list">
              {instruments.map((i) => (
                <option key={i} value={i}>
                  {refPrices?.[i] != null ? `ref ${refPrices[i]}` : ""}
                </option>
              ))}
            </datalist>
          </FormRow>
          <FormRow label="side">
            <div className="flex gap-1" role="radiogroup" aria-label="side">
              {(["BUY", "SELL"] as const).map((sd) => (
                <button type="button" key={sd} role="radio" aria-checked={o.side === sd} className={`btn ${o.side === sd ? "btn-primary" : ""}`} onClick={() => set("side", sd)}>
                  {sd}
                </button>
              ))}
            </div>
          </FormRow>
          <FormRow label="qty" htmlFor="t-qty" error={errs.qty} tip="contracts; checked against max_order_qty, max_notional and position_limit by the risk gateway">
            <input id="t-qty" className="ctl tnum w-20 text-right" type="number" min={1} step={1} value={Number.isFinite(o.qty) ? o.qty : ""} onChange={(e) => set("qty", Math.trunc(Number(e.target.value)))} aria-invalid={!!errs.qty} />
          </FormRow>
          <FormRow label="type" htmlFor="t-type">
            <select id="t-type" className="ctl w-24" value={o.type} onChange={(e) => set("type", e.target.value as OrderRequest["type"])}>
              <option>market</option>
              <option>limit</option>
            </select>
          </FormRow>
          <FormRow label="limit price" htmlFor="t-px" error={errs.limit_price} tip="limit orders only; price_collar rejects prices too far from the reference">
            <input id="t-px" className="ctl tnum w-24 text-right" type="number" step="any" disabled={o.type !== "limit"} value={o.limit_price ?? ""} onChange={(e) => set("limit_price", e.target.value === "" ? undefined : Number(e.target.value))} aria-invalid={!!errs.limit_price} />
          </FormRow>
          <FormRow label="tag" htmlFor="t-tag">
            <input id="t-tag" className="ctl w-28" value={o.tag ?? ""} onChange={(e) => set("tag", e.target.value)} />
          </FormRow>
          <tr>
            <td />
            <td>
              <button className={`btn ${o.side === "SELL" ? "btn-danger" : "btn-primary"} w-28`} type="submit" disabled={disabled || !!blocking || busy}>
                Submit {o.side}
              </button>
            </td>
          </tr>
        </FormTable>
      </form>
      {disabled && <div className="text-ink-2 mt-1">Kill switch triggered — new orders are rejected.</div>}
      {result && "error" in result && <ErrorBox code="order" message={result.error} what="order" />}
      {result && "order_id" in result && (
        <div className="mt-1 flex items-center gap-1">
          order <span className="font-mono">{result.order_id}</span> → <StatusBadge status={result.ok ? "PASS" : "FAIL"} /> {result.ok ? "accepted" : "rejected by risk"}
        </div>
      )}
      {sim.decision && <RiskTable title={`Risk decision · ${sim.decision.order_id ?? ""}`} />}
    </div>
  );
}

function RiskTable({ title }: { title: string }) {
  const sim = useSim();
  const d = sim.decision;
  if (!d) return null;
  return (
    <DetailSection title={title} right={<b>{d.ok ? "ACCEPTED" : "REJECTED"}</b>}>
      <DataTable
        label="risk checks"
        data={d.checks}
        bare
        height={d.checks.length * 28}
        getRowId={(c) => c.name}
        columns={[
          { header: "check", accessorKey: "name", meta: { mono: true } },
          { header: "result", accessorKey: "ok", cell: (c) => <StatusBadge status={c.getValue() ? "PASS" : "FAIL"} /> },
          { header: "observed", accessorKey: "observed", cell: (c) => cellText(c.getValue()), meta: right },
          { header: "limit", accessorKey: "limit", cell: (c) => cellText(c.getValue()), meta: right },
        ]}
      />
    </DetailSection>
  );
}

// ---------------------------------------------------------------- Sim fills / positions

export function SimFills() {
  const sim = useSim();
  const s = useAppSearch();
  const [sel, setSel] = useState<Row | null>(null);
  return (
    <AppFrame app="fills" search={s} placeholder="Search fills" fact={SIM_FACT} tools={<SessionTools />} actions={[{ label: "New session", run: () => void sim.newSession() }]} detail={sel ? { title: `fill · ${String(sel.order_id)}`, body: <RecordKv r={sel} /> } : null} onClose={() => setSel(null)}>
      <DataTable label="session fills" data={sim.fills} columns={columnsFromKeys<Row>(["ts", "order_id", "instrument", "side", "qty", "price"], { qty: 1, price: 1 })} {...s.table} live getRowId={(r) => fillKey(r)} initialSort={[{ id: "ts", desc: true }]} onOpen={setSel} />
    </AppFrame>
  );
}

export function SimPositions() {
  const sim = useSim();
  const s = useAppSearch();
  return (
    <AppFrame app="positions" search={s} placeholder="Search positions" fact={SIM_FACT} tools={<SessionTools />} actions={[{ label: "New session", run: () => void sim.newSession() }]} count={`${countText(s.shown, s.total, "positions")}${sim.info ? ` · cash ${fmtUsd(sim.info.cash)}` : ""}`}>
      <DataTable label="session positions" data={sim.positions as unknown as Row[]} columns={columnsFromKeys<Row>(["instrument", "qty", "avg_px"], { qty: 1, avg_px: 1 })} {...s.table} live getRowId={(r) => String(r.instrument)} />
    </AppFrame>
  );
}

// ---------------------------------------------------------------- Risk

function flatten(o: unknown, prefix = ""): [string, string][] {
  if (o && typeof o === "object" && !Array.isArray(o)) return Object.entries(o).flatMap(([k, v]) => flatten(v, prefix ? `${prefix}.${k}` : k));
  return [[prefix, Array.isArray(o) ? (o.length ? o.join(", ") : "[]") : cellText(o)]];
}

export function SimRisk() {
  const sim = useSim();
  const s = useAppSearch();
  const [view, setView] = useState("checks");
  const [confirm, setConfirm] = useState(false);
  const m = dataOf(sim.model);
  const killed = sim.info?.kill_switch.triggered ?? false;
  const d = sim.decision;
  // before the first order: every gateway check with empty observed / limit cells
  type CheckRow = { name: string; ok: boolean | null; observed: unknown; limit: unknown; description: string };
  const rows: CheckRow[] = d
    ? d.checks.map((c) => ({ name: c.name, ok: c.ok, observed: c.observed, limit: c.limit, description: m?.risk_checks.find((x) => x.name === c.name)?.description ?? "" }))
    : (m?.risk_checks ?? []).map((c) => ({ name: c.name, ok: null, observed: null, limit: null, description: c.description ?? "" }));
  const limits = useMemo(() => (m ? flatten(m.limits).map(([key, value]) => ({ key, value })) : []), [m]);
  return (
    <AppFrame
      app="risk"
      search={s}
      placeholder="Search checks / limits"
      fact={{ label: "ASSUMED LIMITS", text: "configs/risk.yaml: every number ASSUMED, paper only" }}
      views={[
        { key: "checks", label: "gateway checks" },
        { key: "limits", label: "limits" },
      ]}
      view={view}
      onView={setView}
      count={view === "checks" ? (d ? `last decision ${d.order_id ?? ""}: ${d.ok ? "ACCEPTED" : "REJECTED"}` : "no order yet in this session") : undefined}
      tools={
        <SessionTools
          extra={
            killed ? (
              <b className="text-critical">kill switch engaged</b>
            ) : confirm ? (
              <>
                <button
                  className="btn btn-danger"
                  autoFocus
                  onClick={async () => {
                    await sim.kill();
                    setConfirm(false);
                  }}
                >
                  confirm kill
                </button>
                <button className="btn" onClick={() => setConfirm(false)}>
                  cancel
                </button>
              </>
            ) : (
              <button className="btn btn-danger" onClick={() => setConfirm(true)} disabled={!sim.sid || sim.archived} title="reject new orders + cancel all open orders">
                KILL SWITCH
              </button>
            )
          }
        />
      }
    >
      <ResultView result={sim.model} what="OMS model" fill>
        {() =>
          view === "checks" ? (
            <DataTable
              label="risk checks"
              data={rows}
              {...s.table}
              getRowId={(c) => c.name}
              columns={[
                { header: "check", accessorKey: "name", meta: { mono: true } },
                { header: "result", accessorKey: "ok", cell: (c) => (c.getValue() === null ? <span className="text-muted">—</span> : <StatusBadge status={c.getValue() ? "PASS" : "FAIL"} />), meta: { width: 100 } },
                { header: "last decision", columns: [{ header: "observed", accessorKey: "observed", cell: (c) => cellText(c.getValue()), meta: right }, { header: "limit", accessorKey: "limit", cell: (c) => cellText(c.getValue()), meta: right }] },
                { header: "description", accessorKey: "description" },
              ]}
            />
          ) : (
            <DataTable label="limits" data={limits} {...s.table} getRowId={(r) => r.key} columns={[{ header: "limit", accessorKey: "key", meta: { mono: true } }, { header: "value", accessorKey: "value", meta: right }]} />
          )
        }
      </ResultView>
    </AppFrame>
  );
}

// ---------------------------------------------------------------- Audit chain

export function AuditChain() {
  const sim = useSim();
  const s = useAppSearch();
  const [sel, setSel] = useState<Row | null>(null);
  const verify = useAction(() => (sim.sid ? api.verifyAudit(sim.sid) : Promise.reject(new Error("no session"))));
  const v = verify.state;
  return (
    <AppFrame
      app="auditchain"
      search={s}
      placeholder="Search audit records"
      fact={SIM_FACT}
      tools={
        <SessionTools
          extra={
            <>
              {v?.state === "loaded" && (
                <span className="flex items-center gap-1 tnum">
                  <StatusBadge status={v.data.ok ? "PASS" : "FAIL"} /> {v.data.n} records{v.data.first_bad_seq !== null ? ` · first bad ${v.data.first_bad_seq}` : ""}
                </span>
              )}
              {v?.state === "error" && <span className="text-critical">verify: {v.error.message}</span>}
            </>
          }
        />
      }
      actions={[{ label: "Verify chain", run: () => void verify.run() }]}
      detail={sel ? { title: `audit seq ${String(sel.seq)}`, body: <RecordKv r={sel} /> } : null}
      onClose={() => setSel(null)}
    >
      <DataTable
        label="audit"
        data={sim.audit}
        {...s.table}
        initialSort={[{ id: "seq", desc: true }]}
        live
        getRowId={(r) => String(r.seq)}
        onOpen={setSel}
        columns={[
          { header: "seq", accessorKey: "seq", meta: right },
          { header: "ts", id: "ts", accessorFn: (r) => (typeof r.ts_ns === "number" ? new Date(r.ts_ns / 1e6).toISOString() : (r.ts as string | undefined)), cell: (c) => fmtTs(c.getValue() as string) },
          { header: "kind", accessorKey: "kind" },
          { header: "payload", accessorKey: "payload", cell: (c) => cellText(c.getValue()) },
          {
            header: "chain",
            columns: [
              { header: "prev", accessorKey: "prev_hash", cell: (c) => <Hash h={c.getValue() as string} n={10} /> },
              { header: "hash", accessorKey: "hash", cell: (c) => <Hash h={c.getValue() as string} n={10} /> },
            ],
          },
        ]}
      />
    </AppFrame>
  );
}

// ---------------------------------------------------------------- Lifecycle

export function Lifecycle() {
  const [model, reload] = useApi(api.omsModel, []);
  const s = useAppSearch();
  const [sel, setSel] = useState<{ from: string; event: string; to: string } | null>(null);
  const m = dataOf(model);
  return (
    <AppFrame
      app="lifecycle"
      search={s}
      placeholder="Search transitions (state, ExecType)"
      count={m ? `${countText(s.shown, s.total, "transitions")} · ${m.states.length} OrdStatus states · terminal ${m.terminal.join(", ")}` : undefined}
      detail={
        sel && m
          ? {
              title: `${sel.from} —${sel.event}→ ${sel.to}`,
              body: (
                <>
                  <KvGrid
                    label="transition"
                    items={[
                      ["from", sel.from],
                      ["event (ExecType)", sel.event],
                      ["to", sel.to],
                      ["to is terminal", m.terminal.includes(sel.to) ? "yes" : "no"],
                      ["other ways out of " + sel.from, m.transitions.filter((t) => t.from === sel.from).length],
                    ]}
                  />
                  <DetailSection title="FIX tags">
                    <KvGrid label="FIX tags" items={Object.entries(m.fix_tags).map(([k, v]) => [k, cellText(v)])} />
                  </DetailSection>
                </>
              ),
            }
          : null
      }
      onClose={() => setSel(null)}
    >
      <ResultView result={model} onRetry={reload} what="OMS model" fill>
        {(m) => (
          <DataTable
            label="transitions"
            data={m.transitions}
            {...s.table}
            onOpen={setSel}
            columns={[
              { header: "from", accessorKey: "from", meta: { mono: true } },
              { header: "event (ExecType)", accessorKey: "event", meta: { mono: true } },
              { header: "to", accessorKey: "to", meta: { mono: true } },
              { header: "terminal", id: "term", accessorFn: (t) => (m.terminal.includes(t.to) ? "◎ terminal" : "") },
            ]}
          />
        )}
      </ResultView>
    </AppFrame>
  );
}

// ---------------------------------------------------------------- Exec model

const ALGO_DESC: Record<string, string> = {
  twap: "equal child orders per interval over the horizon",
  vwap: "child sizes follow the historical intraday volume profile",
  pov: "child size = participation × observed volume, capped by the costs.yaml participation cap (same cap the backtest assumes, C10)",
};

export function ExecModel() {
  const [res, reload] = useApi(api.omsCandidate, []);
  const [model] = useApi(api.omsModel, []);
  const s = useAppSearch();
  const [view, setView] = useState("contract");
  const [yaml, setYaml] = useState(false);
  const c = dataOf(res);
  const m = dataOf(model);
  return (
    <AppFrame
      app="execmodel"
      search={s}
      placeholder="Search the contract"
      fact={{ label: "NO DEPLOY", text: c?.live ? "a live candidate exists" : "no live candidate: N = 0, nothing is eligible for deployment; trading disabled (no ticket)" }}
      views={[
        { key: "contract", label: "candidate contract" },
        { key: "fields", label: "deploy gate + ticket" },
        { key: "algos", label: "exec algos" },
      ]}
      view={view}
      onView={setView}
      actions={[{ label: "Example YAML", run: () => setYaml((x) => !x) }]}
      keys={{ i: () => setYaml((x) => !x) }}
      detail={yaml && c ? { title: "example CANDIDATE.yaml", body: <pre className="font-mono text-[12px] m-0 px-2 py-1 whitespace-pre">{c.example_yaml}</pre> } : null}
      onClose={() => setYaml(false)}
    >
      <ResultView result={res} onRetry={reload} what="candidate contract" fill>
        {(c) =>
          view === "contract" ? (
            <DataTable label="candidate contract" data={c.contract} {...s.table} getRowId={(r) => r.field} columns={[{ header: "field", accessorKey: "field", meta: { mono: true } }, { header: "type", accessorKey: "type", meta: { mono: true } }, { header: "description", accessorKey: "description" }]} />
          ) : view === "fields" ? (
            <DataTable
              label="ticket fields"
              {...s.table}
              data={[...c.deploy_gate.fields.map((f, i) => ({ step: "deploy gate", n: i + 1, field: f })), ...c.enable_ticket.fields.map((f, i) => ({ step: "enable ticket", n: i + 1, field: f }))]}
              columns={[{ header: "step", accessorKey: "step" }, { header: "#", accessorKey: "n", meta: right }, { header: "field", accessorKey: "field", meta: { mono: true } }]}
            />
          ) : (
            <DataTable label="exec algos" {...s.table} data={(m?.exec_algos ?? []).map((a) => ({ algo: a, schedule: ALGO_DESC[a] ?? "—" }))} getRowId={(r) => r.algo} columns={[{ header: "algo", accessorKey: "algo", meta: { mono: true } }, { header: "schedule", accessorKey: "schedule" }]} />
          )
        }
      </ResultView>
    </AppFrame>
  );
}

