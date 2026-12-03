/** Agents app (DASH-UX-004): Orca hub agents via GET /api/overview/agents (3 s poll); Enter opens the record. */
import { useState } from "react";
import { api, dataOf } from "../api/client";
import type { HubAgent } from "../api/types";
import { useApi } from "../api/useApi";
import { AppFrame, countText, useAppSearch } from "../components/AppFrame";
import { DataTable, type ColumnDef } from "../components/DataTable";
import { ResultView } from "../components/ResultView";
import { IntentChip, KvGrid } from "../components/ui";
import { cellText, fmtDuration } from "../lib/format";

export function Agents() {
  const s = useAppSearch();
  const [res, reload] = useApi(api.overviewAgents, [], { pollMs: 3000 });
  const [sel, setSel] = useState<string | null>(null);
  const d = dataOf(res);
  const shown = d?.agents.find((a) => a.name === sel) ?? null;
  const cols: ColumnDef<HubAgent, unknown>[] = [
    { header: "agent", accessorKey: "name", meta: { mono: true } },
    {
      header: "status",
      accessorKey: "status",
      cell: (c) => {
        const v = c.getValue() as string;
        return (
          <IntentChip intent={v === "working" ? "info" : v === "waiting" ? "warning" : "none"} icon={v === "working" ? "●" : "○"}>
            {v}
          </IntentChip>
        );
      },
      meta: { width: 100 },
    },
    { header: "age", accessorKey: "age_s", cell: (c) => fmtDuration(c.getValue() as number | null), meta: { align: "right" } },
    { header: "activity", columns: [{ header: "last tool", id: "tool", accessorFn: (a) => [a.last_tool, a.last_tool_arg].filter(Boolean).join(" · ") || "—" }, { header: "last text", accessorKey: "last_text", cell: (c) => cellText(c.getValue()) }] },
    { header: "task", accessorKey: "task", cell: (c) => cellText(c.getValue()) },
  ];
  return (
    <AppFrame
      app="agents"
      search={s}
      placeholder="Search agents"
      count={d ? (d.available ? `${countText(s.shown, s.total, "live")} · ${d.agents.filter((a) => a.status === "working").length} working` : "hub down") : undefined}
      detail={shown ? { title: shown.name, body: <KvGrid label="agent" items={Object.entries(shown).map(([k, v]) => [k, cellText(v), cellText(v)])} /> } : null}
      onClose={() => setSel(null)}
    >
      <ResultView result={res} onRetry={reload} what="hub agents" fill>
        {(d) =>
          d.available ? (
            <DataTable label="hub agents" data={d.agents} columns={cols} {...s.table} live getRowId={(a) => a.name} onOpen={(a) => setSel(a.name)} selected={(a) => a.name === sel} />
          ) : (
            <div className="p-2" data-state="error">
              <IntentChip intent="error">hub down</IntentChip> <span className="text-ink-2">{d.error ?? "unavailable"}</span>
            </div>
          )
        }
      </ResultView>
    </AppFrame>
  );
}
