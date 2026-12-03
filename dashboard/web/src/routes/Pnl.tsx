/**
 * PnL compare app (DASH-UX-004): one chart (cumulative net PnL of the plotted runs, one axis) with its own table of
 * runs beneath — the run picker (Space plots / unplots). Enter opens the run's daily / drawdown / monthly / costs in
 * the detail pane. Everything here is UNVALIDATED.
 */
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, dataOf } from "../api/client";
import { useApi } from "../api/useApi";
import { LineChart } from "../charts/LineChart";
import { MAX_SERIES, SERIES_VAR } from "../charts/common";
import { AppFrame, DetailSection, useAppSearch } from "../components/AppFrame";
import { DataTable, columnsFromKeys, type ColumnDef } from "../components/DataTable";
import { ResultView } from "../components/ResultView";
import { FillBox, KvGrid } from "../components/ui";
import { fmtNum, fmtPct, fmtUsd } from "../lib/format";

export function Pnl() {
  const [params, setParams] = useSearchParams();
  const s = useAppSearch();
  const [runs, reloadRuns] = useApi(() => api.runs({ limit: 500 }), []);
  const succeeded = useMemo(() => (runs.state === "loaded" ? runs.data.items.filter((r) => r.state === "succeeded") : []), [runs]);
  const allIds = useMemo(() => succeeded.map((r) => r.run_id).sort(), [succeeded]);
  const picked = (params.get("runs") ?? "").split(",").filter(Boolean);
  const ids = picked.length ? picked : allIds.slice(-MAX_SERIES);
  const [focus, setFocus] = useState<string | null>(null);
  const [judge, setJudge] = useState(false);
  const [res] = useApi(ids.length ? () => api.pnlRuns(ids) : null, [ids.join(",")], { isEmpty: (d) => d.runs.length === 0 });
  const slotOf = (id: string) => Math.max(0, allIds.indexOf(id)) % MAX_SERIES;
  const toggle = (id: string) => {
    const next = ids.includes(id) ? ids.filter((x) => x !== id) : ids.length >= MAX_SERIES ? ids : [...ids, id];
    setParams((p) => (p.set("runs", next.join(",")), p));
  };
  const d = dataOf(res);
  const byId = new Map((d?.runs ?? []).map((r) => [r.run_id, r]));
  const rows = succeeded.map((r) => {
    const p = byId.get(r.run_id);
    return {
      run_id: r.run_id,
      strategy: r.strategy,
      net: r.stats?.net_pnl ?? null,
      gross: r.stats?.gross_pnl ?? null,
      half_spread: p?.costs.half_spread ?? null,
      impact: p?.costs.impact ?? null,
      fees: r.stats?.fees ?? null,
      turnover: r.stats?.turnover ?? null,
      max_dd: r.stats?.max_drawdown ?? null,
      sharpe: r.stats?.sharpe_annual ?? null,
      fills: r.stats?.n_fills ?? null,
    };
  });
  type Row = (typeof rows)[number];
  const usd = (k: keyof Row, h: string, signed = false): ColumnDef<Row, unknown> => ({ header: h, accessorKey: k, cell: (c) => fmtUsd(c.getValue() as number | null), meta: { align: "right", signed } });
  const cols: ColumnDef<Row, unknown>[] = [
    {
      id: "on",
      header: "plot",
      enableSorting: false,
      cell: (c) => {
        const id = c.row.original.run_id;
        return (
          <span className="inline-flex items-center gap-1">
            <input type="checkbox" checked={ids.includes(id)} onChange={() => toggle(id)} disabled={!ids.includes(id) && ids.length >= MAX_SERIES} aria-label={`plot ${id}`} />
            <svg width="16" height="8" aria-hidden>
              <line x1="1" x2="15" y1="4" y2="4" stroke={SERIES_VAR(slotOf(id))} strokeWidth="2" strokeLinecap="round" />
            </svg>
          </span>
        );
      },
      meta: { width: 56 },
    },
    { header: "run", accessorKey: "run_id", meta: { mono: true } },
    { header: "strategy", accessorKey: "strategy" },
    { header: "PnL (USD)", columns: [usd("net", "net", true), usd("gross", "gross", true), usd("max_dd", "max DD", true)] },
    { header: "costs (USD)", columns: [usd("half_spread", "half spread"), usd("impact", "impact"), usd("fees", "fees")] },
    { header: "activity", columns: [{ header: "Sharpe", accessorKey: "sharpe", cell: (c) => fmtNum(c.getValue() as number | null), meta: { align: "right", signed: true } }, usd("turnover", "turnover"), { header: "fills", accessorKey: "fills", meta: { align: "right" } }] },
  ];
  const f = d?.runs.find((r) => r.run_id === focus) ?? null;
  return (
    <AppFrame
      app="pnl"
      search={s}
      placeholder="Search runs"
      fact={{ label: "UNVALIDATED PnL", text: d?.banner ?? "PnL here is player-side and UNVALIDATED" }}
      count={`${ids.length} plotted (≤ ${MAX_SERIES}) · ${s.shown ?? "…"} runs`}
      actions={[{ label: "Judge D", run: () => (setJudge((x) => !x), setFocus(null)) }]}
      keys={{ i: () => (setJudge((x) => !x), setFocus(null)) }}
      detail={f ? { title: `run ${shortRun(f.run_id)}`, body: <RunPnlDetail r={f} /> } : judge ? { title: "Judge D metrics (from a gate file)", body: <JudgeD /> } : null}
      onClose={() => (setFocus(null), setJudge(false))}
    >
      <div className="k-chart" style={{ height: 250 }} data-chart="cumulative">
        <FillBox className="px-2">
          {(_w, h) => (d ? <LineChart ariaLabel="cumulative PnL by run" unit="$" height={h - 24} valueFmt={(v) => fmtUsd(v)} series={d.runs.map((r) => ({ key: r.run_id, label: shortRun(r.run_id), slot: slotOf(r.run_id), dates: r.dates, values: r.cum }))} /> : <span className="text-muted">{ids.length ? "…" : "no run plotted"}</span>)}
        </FillBox>
      </div>
      <ResultView result={runs} onRetry={reloadRuns} what="runs" empty="No runs in the registry." fill>
        {() => <DataTable label="pnl runs" data={rows} columns={cols} {...s.table} getRowId={(r) => r.run_id} onOpen={(r) => (setJudge(false), setFocus(r.run_id), ids.includes(r.run_id) ? null : toggle(r.run_id))} onToggle={(r) => toggle(r.run_id)} selected={(r) => ids.includes(r.run_id)} initialSort={[{ id: "run_id", desc: true }]} live />}
      </ResultView>
    </AppFrame>
  );
}

function RunPnlDetail({ r }: { r: { run_id: string; dates: string[]; daily: number[]; cum: number[]; by_instrument: Record<string, number>; costs: { half_spread: number; impact: number; fees: number }; gross: number | null } }) {
  const dd = drawdown(r.cum);
  const c = r.costs.half_spread + r.costs.impact + r.costs.fees;
  const daily = r.dates.map((dt, i) => ({ date: dt, daily: r.daily[i], cum: r.cum[i], drawdown: dd[i] }));
  const months = new Map<string, number>();
  r.dates.forEach((dt, i) => months.set(dt.slice(0, 7), (months.get(dt.slice(0, 7)) ?? 0) + (r.daily[i] ?? 0)));
  return (
    <>
      <KvGrid
        cols={2}
        label="run pnl"
        items={[
          ["gross", fmtUsd(r.gross)],
          ["costs", fmtUsd(c)],
          ["net", fmtUsd(r.gross == null ? null : r.gross - c)],
          ["max drawdown", fmtUsd(Math.min(0, ...dd))],
          ["half spread", fmtUsd(r.costs.half_spread)],
          ["impact", fmtUsd(r.costs.impact)],
          ["fees", fmtUsd(r.costs.fees)],
          ["days", r.dates.length],
        ]}
      />
      <DetailSection title="Net PnL by instrument (USD)">
        <DataTable label="pnl by instrument" data={Object.entries(r.by_instrument).map(([k, v]) => ({ instrument: k, net: v }))} bare height={Math.max(1, Math.min(6, Object.keys(r.by_instrument).length)) * 28} columns={columnsFromKeys(["instrument", "net"], { instrument: "", net: 1 })} />
      </DetailSection>
      <DetailSection title="Monthly net PnL (USD)">
        <DataTable label="monthly pnl" data={[...months.entries()].map(([month, net]) => ({ month, net }))} bare height={Math.min(8, months.size) * 28} initialSort={[{ id: "month", desc: true }]} columns={columnsFromKeys(["month", "net"], { month: "", net: 1 })} />
      </DetailSection>
      <DetailSection title="Daily: PnL, cumulative, drawdown (USD)">
        <DataTable label="daily pnl" data={daily} bare height={12 * 28} initialSort={[{ id: "date", desc: true }]} columns={columnsFromKeys(["date", "daily", "cum", "drawdown"], { daily: 1, cum: 1, drawdown: 1 })} />
      </DetailSection>
    </>
  );
}

function JudgeD() {
  const [gates] = useApi(api.gates, []);
  const [file, setFile] = useState<string>("");
  const files = useMemo(() => [...(dataOf(gates) ?? [])].sort((x, y) => y.ts.localeCompare(x.ts)), [gates]);
  const chosen = file || (files.find((g) => g.components.D)?.file ?? files[0]?.file ?? "");
  const [res, reload] = useApi(chosen ? () => api.pnlJudge(chosen) : null, [chosen]);
  return (
    <>
      <div className="px-2 py-1">
        <select className="ctl font-mono max-w-full" value={chosen} onChange={(e) => setFile(e.target.value)} aria-label="gate file">
          {files.map((g) => (
            <option key={g.file}>{g.file}</option>
          ))}
        </select>
      </div>
      <ResultView result={res} onRetry={reload} what="judge D metrics" compact>
        {(j) => (
          <KvGrid
            label="judge D"
            items={[
              ["D2 CPCV median net Sharpe", j.D2 ? fmtNum(j.D2.cpcv_median_sharpe, 3) : "—", j.D2 ? `${j.D2.paths.length} paths: ${j.D2.paths.map((p) => fmtNum(p)).join(", ")}` : "not present"],
              ["D6 t (HLZ needs ≥ 3.0)", j.D6 ? fmtNum(j.D6.t) : "—"],
              ["D9 max drawdown", j.D9 ? fmtPct(j.D9.max_dd) : "—"],
              ["D9 ES 97.5%", j.D9 ? fmtPct(j.D9.es975, 2) : "—"],
              ["D10 top-5 share", j.D10 ? fmtPct(j.D10.top5_frac) : "—"],
              ["D10 positive years", j.D10 ? fmtPct(j.D10.positive_years_frac, 0) : "—"],
            ]}
          />
        )}
      </ResultView>
    </>
  );
}

/** Drawdown from the running peak of a cumulative series. */
export function drawdown(cum: number[]): number[] {
  let peak = -Infinity;
  return cum.map((v) => {
    peak = Math.max(peak, v);
    return v - peak;
  });
}

/** Bar labels: the run id without its timestamp prefix. */
function shortRun(id: string): string {
  return id.replace(/^\d{8}T\d{6}-/, "");
}
