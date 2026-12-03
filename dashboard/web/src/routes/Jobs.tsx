/** Jobs app (DASH-UX-004): jobs (3 s poll); Enter opens the job's live log in the detail pane. */
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { api, dataOf } from "../api/client";
import type { Job } from "../api/types";
import { useAction, useApi } from "../api/useApi";
import { AppFrame, useAppSearch } from "../components/AppFrame";
import { DataTable, type ColumnDef } from "../components/DataTable";
import { JobLog } from "../components/JobLog";
import { ResultView } from "../components/ResultView";
import { JobStateBadge } from "../components/ui";
import { fmtTs } from "../lib/format";

export function Jobs() {
  const { id } = useParams();
  const nav = useNavigate();
  const loc = useLocation();
  const s = useAppSearch();
  const [jobs, reload] = useApi(api.jobs, [], { pollMs: 3000 });
  const cancel = useAction(api.cancelJob);
  const selJob = dataOf(jobs)?.find((j) => j.job_id === id);
  const cols: ColumnDef<Job, unknown>[] = [
    { header: "job", accessorKey: "job_id", meta: { mono: true } },
    { header: "kind", accessorKey: "kind" },
    { header: "state", accessorKey: "state", cell: (c) => <JobStateBadge state={c.getValue() as string} />, meta: { width: 110 } },
    { header: "time", columns: [{ header: "started", accessorKey: "started_at", cell: (c) => fmtTs(c.getValue() as string) }, { header: "finished", accessorKey: "finished_at", cell: (c) => fmtTs(c.getValue() as string | null) }] },
    { header: "ref", accessorKey: "ref", meta: { mono: true } },
  ];
  return (
    <AppFrame
      app="jobs"
      search={s}
      placeholder="Search jobs"
      detail={
        id
          ? {
              title: `log ${id}`,
              right:
                selJob && (selJob.state === "running" || selJob.state === "queued") ? (
                  <button
                    className="btn"
                    onClick={async () => {
                      await cancel.run(selJob.job_id);
                      reload();
                    }}
                  >
                    cancel job
                  </button>
                ) : null,
              body: (
                <div className="flex flex-col h-full min-h-0 px-1">
                  <JobLog key={id} jobId={id} height="fill" onState={() => reload()} />
                </div>
              ),
            }
          : null
      }
      onClose={() => nav(`/jobs${loc.search}`)}
    >
      <ResultView result={jobs} onRetry={reload} what="jobs" empty="No jobs yet. Launch a run from Runs (g r, then n)." fill>
        {(js) => <DataTable label="jobs" data={js} columns={cols} {...s.table} onOpen={(j) => nav(`/jobs/${j.job_id}`)} selected={(j) => j.job_id === id} initialSort={[{ id: "started_at", desc: true }]} live getRowId={(j) => j.job_id} />}
      </ResultView>
    </AppFrame>
  );
}
