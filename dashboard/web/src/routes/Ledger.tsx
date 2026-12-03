/**
 * Ledger apps (DASH-UX-004): Ledger (TRIAL_LEDGER.jsonl records; the record opens in the detail pane) and Audits
 * (frozen gate audit files; Enter opens the file in Gates). Displayed, never edited.
 */
import { useEffect, type ReactNode } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type { GateFileSummary, LedgerRecord } from "../api/types";
import { useAction, useApi } from "../api/useApi";
import { AppFrame, countText, useAppSearch } from "../components/AppFrame";
import { DataTable, type ColumnDef } from "../components/DataTable";
import { ResultView } from "../components/ResultView";
import { Hash, KvGrid, StatusBadge } from "../components/ui";
import { cellText, fmtInt, fmtTs } from "../lib/format";

const KINDS = ["genesis", "prereg", "gate", "adopt", "rollback", "lockbox", "audit", "note"];

export function Ledger() {
  const [params, setParams] = useSearchParams();
  const kind = params.get("kind") ?? "";
  const family = params.get("family") ?? "";
  const trial = params.get("trial_id") ?? "";
  const s = useAppSearch();
  const [res, reload] = useApi(() => api.ledger({ kind, family, trial_id: trial, limit: 5000 }), [kind, family, trial]);
  const seqParam = params.get("seq");
  const sel = seqParam !== null && /^\d+$/.test(seqParam) ? Number(seqParam) : null;
  const [rec] = useApi(sel !== null ? () => api.ledgerRecord(sel) : null, [sel]);
  const verify = useAction(api.ledgerVerify);
  const set = (k: string, v: string) =>
    setParams(
      (p) => {
        if (v) p.set(k, v);
        else p.delete(k);
        return p;
      },
      { replace: true },
    );
  const cols: ColumnDef<LedgerRecord, unknown>[] = [
    { header: "seq", accessorKey: "seq", meta: { align: "right" } },
    { header: "ts", accessorKey: "ts", cell: (c) => fmtTs(c.getValue() as string) },
    { header: "kind", accessorKey: "kind" },
    { header: "trial", accessorKey: "trial_id", cell: (c) => (c.getValue() as string) ?? "—", meta: { mono: true } },
    { header: "family", accessorKey: "family", cell: (c) => (c.getValue() as string) ?? "—" },
    { header: "payload", accessorKey: "payload", cell: (c) => cellText(c.getValue()) },
    { header: "hash", accessorKey: "hash", cell: (c) => <Hash h={c.getValue() as string} n={10} /> },
  ];
  useEffect(() => {
    if (params.get("verify") === "1") void verify.run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const vs = verify.state;
  const total = res.state === "loaded" ? res.data.total : null;
  return (
    <AppFrame
      app="ledger"
      search={s}
      placeholder="Search the ledger"
      count={`${countText(s.shown, s.total, "records")}${total !== null && total !== s.total ? ` of ${fmtInt(total)}` : ""}`}
      tools={
        <>
          <select className="ctl" value={kind} onChange={(e) => set("kind", e.target.value)} aria-label="kind">
            <option value="">all kinds</option>
            {KINDS.map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
          <input className="ctl w-20" placeholder="family" value={family} onChange={(e) => set("family", e.target.value)} aria-label="family" />
          <input className="ctl w-28 font-mono" placeholder="trial_id" value={trial} onChange={(e) => set("trial_id", e.target.value)} aria-label="trial id" />
          {vs?.state === "loaded" && (
            <span className="flex items-center gap-1 tnum" data-verify>
              <StatusBadge status={vs.data.ok ? "PASS" : "FAIL"} />
              {fmtInt(vs.data.n)} · head {vs.data.head_seq}
              {vs.data.first_bad_seq !== null ? ` · first bad ${vs.data.first_bad_seq}` : ""}
            </span>
          )}
          {vs?.state === "error" && <span className="text-critical">verify: {vs.error.message}</span>}
        </>
      }
      actions={[{ label: "Verify chain", run: () => void verify.run(), disabled: vs?.state === "loading" }]}
      detail={
        sel !== null
          ? {
              title: `record seq ${sel}`,
              body: (
                <ResultView result={rec} what={`record ${sel}`}>
                  {(r) => (
                    <KvGrid
                      label="record"
                      items={[
                        ["seq", r.seq],
                        ["ts", fmtTs(r.ts)],
                        ["kind", r.kind],
                        ["trial_id", r.trial_id ?? "—"],
                        ["family", r.family ?? "—"],
                        ["prev_hash", <Hash key="p" h={r.prev_hash} n={24} />],
                        ["hash", <Hash key="h" h={r.hash} n={24} />],
                        ...flatPayload(r.payload).map(([k, v]): [string, ReactNode, string] => [k, v, v]),
                      ]}
                    />
                  )}
                </ResultView>
              ),
            }
          : null
      }
      onClose={() => set("seq", "")}
    >
      <ResultView result={res} onRetry={reload} what="ledger" empty="No ledger records match these filters." fill>
        {(p) => <DataTable label="ledger" data={p.items} columns={cols} {...s.table} onOpen={(r) => set("seq", String(r.seq))} selected={(r) => r.seq === sel} initialSort={[{ id: "seq", desc: true }]} getRowId={(r) => String(r.seq)} />}
      </ResultView>
    </AppFrame>
  );
}

/** Payload as key / value rows (nested keys dotted, values as one-line text). */
export function flatPayload(o: unknown, prefix = ""): [string, string][] {
  if (o && typeof o === "object" && !Array.isArray(o)) return Object.entries(o as Record<string, unknown>).flatMap(([k, v]) => flatPayload(v, prefix ? `${prefix}.${k}` : k));
  return [[prefix || "payload", cellText(o)]];
}

export function Audits() {
  const nav = useNavigate();
  const s = useAppSearch();
  const [gates, reload] = useApi(api.gates, []);
  const comp = (c: string): ColumnDef<GateFileSummary, unknown> => ({
    header: c,
    id: c,
    accessorFn: (g) => (g.components[c] ? g.components[c].pass / g.components[c].total : null),
    cell: (x) => {
      const v = x.row.original.components[c];
      if (!v) return "—";
      return (
        <span className="inline-flex items-center gap-1 tnum">
          <StatusBadge status={v.pass === v.total ? "PASS" : "FAIL"} compact />
          {v.pass}/{v.total}
        </span>
      );
    },
    meta: { align: "right" },
  });
  return (
    <AppFrame app="audits" search={s} placeholder="Search audit files">
      <ResultView result={gates} onRetry={reload} what="gate files" empty="No gate audit files." fill>
        {(gs) => (
          <DataTable<GateFileSummary>
            label="audits"
            data={gs}
            {...s.table}
            initialSort={[{ id: "ts", desc: true }]}
            getRowId={(g) => g.file}
            columns={[
              { header: "file", accessorKey: "file", meta: { mono: true } },
              { header: "ts", accessorKey: "ts", cell: (c) => fmtTs(c.getValue() as string) },
              { header: "rubric items passed", columns: ["A", "B", "C", "D"].map(comp) },
              { header: "evaluator", accessorKey: "evaluator" },
              { header: "ledger seq", accessorKey: "ledger_head_seq", meta: { align: "right" } },
            ]}
            onOpen={(g) => nav(`/backtest/gates?file=${encodeURIComponent(g.file)}`)}
          />
        )}
      </ResultView>
    </AppFrame>
  );
}
