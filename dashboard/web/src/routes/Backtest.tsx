/**
 * Backtest apps (DASH-UX-004): Runs (registry; the run detail pane holds the one cumulative line), Gates (items of
 * one frozen gate file), Configs (files; YAML in the detail pane).
 */
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, dataOf } from "../api/client";
import type { GateItem, RunArtifact, RunDetail, RunSummary, Status, StrategyInfo } from "../api/types";
import { useAction, useApi } from "../api/useApi";
import { LineChart } from "../charts/LineChart";
import { AppFrame, DetailSection, useAppSearch, useSel } from "../components/AppFrame";
import { DataTable, columnsFromKeys, type ColumnDef } from "../components/DataTable";
import { JobLog } from "../components/JobLog";
import { ErrorBox, ResultView } from "../components/ResultView";
import { FormRow, FormTable, Hash, JobStateBadge, KvGrid, StatusBadge } from "../components/ui";
import { DETAIL_TAB_BASE } from "../lib/command";
import { cellText, fmtDuration, fmtInt, fmtNum, fmtTs, fmtUsd } from "../lib/format";

const right = { align: "right" as const };
const TOY_FACT = { label: "TOY", text: "toy strategies are the only engine runs; their PnL says nothing about any hypothesis" };

// ---------------------------------------------------------------- Runs

export function Runs() {
  const { id } = useParams();
  const nav = useNavigate();
  const loc = useLocation();
  const [params, setParams] = useSearchParams();
  const launch = params.get("launch") === "1";
  const s = useAppSearch();
  const [engine] = useApi(api.engine, []);
  const [strategy, setStrategy] = useState("");
  const [runs, reloadRuns] = useApi(() => api.runs({ strategy, limit: 500 }), [strategy], { pollMs: 5000 });
  const e = dataOf(engine);
  const openLaunch = () =>
    nav({
      pathname: "/backtest/runs",
      search: (() => {
        const p = new URLSearchParams(params);
        p.set("launch", "1");
        return p.toString();
      })(),
    });
  const close = () => {
    if (id) nav(`/backtest/runs${loc.search}`);
    else
      setParams((p) => {
        p.delete("launch");
        return p;
      });
  };
  const runCols: ColumnDef<RunSummary, unknown>[] = [
    { header: "run", accessorKey: "run_id", meta: { mono: true } },
    { header: "strategy", accessorKey: "strategy" },
    { header: "state", accessorKey: "state", cell: (c) => <JobStateBadge state={c.getValue() as string} />, meta: { width: 100 } },
    { header: "seed", accessorKey: "seed", meta: right },
    {
      header: "result (UNVALIDATED)",
      columns: [
        { header: "net PnL", id: "net", accessorFn: (r) => r.stats?.net_pnl ?? null, cell: (c) => fmtUsd(c.getValue() as number | null), meta: { align: "right" as const, signed: true } },
        { header: "Sharpe", id: "sh", accessorFn: (r) => r.stats?.sharpe_annual ?? null, cell: (c) => fmtNum(c.getValue() as number | null), meta: { align: "right" as const, signed: true } },
        { header: "fills", id: "fills", accessorFn: (r) => r.stats?.n_fills ?? null, cell: (c) => fmtInt(c.getValue() as number | null), meta: right },
      ],
    },
    {
      header: "provenance",
      columns: [
        { header: "config", accessorKey: "config_path", meta: { mono: true } },
        { header: "cfg hash", accessorKey: "config_hash", cell: (c) => <Hash h={c.getValue() as string} n={8} /> },
        { header: "engine", accessorKey: "engine_version" },
      ],
    },
    { header: "started", accessorKey: "started_at", cell: (c) => fmtTs(c.getValue() as string) },
    { header: "origin", accessorKey: "origin" },
  ];
  return (
    <AppFrame
      app="runs"
      search={s}
      placeholder="Search runs"
      fact={TOY_FACT}
      tools={
        <>
          <select className="ctl" value={strategy} onChange={(ev) => setStrategy(ev.target.value)} aria-label="strategy filter">
            <option value="">all strategies</option>
            {e?.strategies.map((x) => (
              <option key={x.name}>{x.name}</option>
            ))}
          </select>
          {e && (
            <span className="text-muted whitespace-nowrap" title={`costs sha256 ${e.costs.sha256} · risk sha256 ${e.risk.sha256}`}>
              engine {e.engine_version} · costs {e.costs.version}
            </span>
          )}
        </>
      }
      keys={{ n: openLaunch }}
      actions={[{ label: "Launch run", run: openLaunch }]}
      detail={
        id
          ? { title: `run ${id}`, body: <RunDetailBody key={id} id={id} /> }
          : launch && e
            ? { title: "launch a run → job", body: <LaunchRun strategies={e.strategies} configs={e.configs.map((c) => c.path)} onLaunched={reloadRuns} /> }
            : null
      }
      onClose={close}
    >
      <ResultView result={runs} onRetry={reloadRuns} what="runs" empty="No runs yet — press n to launch one." fill>
        {(p) => <DataTable label="runs" data={p.items} columns={runCols} {...s.table} live getRowId={(r) => r.run_id} onOpen={(r) => nav(`/backtest/runs/${r.run_id}${loc.search.replace(/[?&]launch=1/, "")}`)} selected={(r) => r.run_id === id} initialSort={[{ id: "started_at", desc: true }]} />}
      </ResultView>
    </AppFrame>
  );
}

/** Kept for older imports. */
export const BacktestHome = Runs;
export const RunPage = Runs;

function LaunchRun({ strategies, configs, onLaunched }: { strategies: StrategyInfo[]; configs: string[]; onLaunched: () => void }) {
  const nav = useNavigate();
  const defaultConfig = (name: string) => strategies.find((x) => x.name === name)?.default_config ?? configs.find((c) => c.includes("backtest")) ?? configs[0] ?? "";
  const [strategy, setStrategy] = useState(strategies[0]?.name ?? "");
  const [config, setConfig] = useState(defaultConfig(strategies[0]?.name ?? ""));
  const [seed, setSeed] = useState(1);
  const act = useAction(api.launchRun);
  const first = useRef<HTMLSelectElement>(null);
  useEffect(() => first.current?.focus(), []);
  const seedErr = !Number.isInteger(seed) || seed < 0 ? "a non-negative integer" : undefined;
  return (
    <div className="px-2 py-1">
      <form
        onSubmit={async (ev) => {
          ev.preventDefault();
          if (seedErr) return;
          const r = await act.run({ strategy, config_path: config, seed });
          if (r) onLaunched();
        }}
      >
        <FormTable className="w-full">
          <FormRow label="strategy" htmlFor="lr-s" tip={strategies.find((x) => x.name === strategy)?.doc ?? undefined}>
            <select
              ref={first}
              id="lr-s"
              className="ctl"
              value={strategy}
              onChange={(ev) => {
                setStrategy(ev.target.value);
                setConfig(defaultConfig(ev.target.value));
              }}
              aria-label="strategy"
            >
              {strategies.map((x) => (
                <option key={x.name}>{x.name}</option>
              ))}
            </select>
          </FormRow>
          <FormRow label="config" htmlFor="lr-c" tip="the strategy's default run config is preselected">
            <select id="lr-c" className="ctl font-mono max-w-[240px]" value={config} onChange={(ev) => setConfig(ev.target.value)} aria-label="config">
              {configs.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </FormRow>
          <FormRow label="seed" htmlFor="lr-seed" error={seedErr} tip="integer; the run is deterministic given (strategy, config, seed, snapshot)">
            <input id="lr-seed" className="ctl w-20 tnum text-right" type="number" step={1} value={Number.isFinite(seed) ? seed : ""} onChange={(ev) => setSeed(Math.trunc(Number(ev.target.value)))} aria-label="seed" aria-invalid={!!seedErr} />
          </FormRow>
          <tr>
            <td />
            <td>
              <button className="btn btn-primary" type="submit" disabled={act.state?.state === "loading" || !strategy || !config || !!seedErr}>
                Launch
              </button>
            </td>
          </tr>
        </FormTable>
      </form>
      {act.state?.state === "error" && <ErrorBox code={act.state.error.code} message={act.state.error.message} what="launch" />}
      {act.state?.state === "loaded" && (
        <div className="mt-1">
          run{" "}
          <a href={`/backtest/runs/${act.state.data.run_id}`} className="font-mono" onClick={(ev) => (ev.preventDefault(), act.state?.state === "loaded" && nav(`/backtest/runs/${act.state.data.run_id}`))}>
            {act.state.data.run_id}
          </a>{" "}
          · job <span className="font-mono">{act.state.data.job_id}</span>
          <JobLog jobId={act.state.data.job_id} height={160} onState={() => onLaunched()} />
        </div>
      )}
      <DetailSection title="Strategies">
        <DataTable<StrategyInfo>
          label="strategies"
          data={strategies}
          bare
          height={Math.min(8, strategies.length) * 28}
          getRowId={(x) => x.name}
          columns={[
            { header: "strategy", accessorKey: "name", meta: { mono: true } },
            { header: "grid", accessorKey: "grid_size", meta: right },
            { header: "default config", accessorKey: "default_config", meta: { mono: true } },
          ]}
        />
      </DetailSection>
    </div>
  );
}

/** Run detail: stats key/value, the cumulative-PnL line (the only chart here), costs by instrument, artifacts. */
function RunDetailBody({ id }: { id: string }) {
  const [run, reload] = useApi(() => api.run(id), [id]);
  const [pnl] = useApi(() => api.runPnl(id), [id], { isEmpty: (d) => d.dates.length === 0 });
  const [split] = useApi(() => api.pnlRuns([id]), [id], { isEmpty: (d) => d.runs.length === 0 });
  const p = dataOf(pnl);
  const c = dataOf(split)?.runs[0]?.costs;
  return (
    <ResultView result={run} onRetry={reload} what={`run ${id}`}>
      {(r) => (
        <>
          <RunKv r={r} split={c} />
          <DetailSection title="Cumulative net PnL (USD, UNVALIDATED)">
            <div className="px-1">{p ? <LineChart ariaLabel="cumulative PnL" unit="$" height={170} series={[{ key: "cum", label: "cumulative", slot: 0, dates: p.dates, values: p.cum }]} valueFmt={(v) => fmtUsd(v)} /> : <span className="text-muted">{pnl.state === "empty" ? "No PnL rows." : "…"}</span>}</div>
          </DetailSection>
          <CostsTable r={r} />
          <Artifacts runId={id} />
        </>
      )}
    </ResultView>
  );
}

function RunKv({ r, split }: { r: RunDetail; split?: { half_spread: number; impact: number; fees: number } }) {
  const st = r.stats;
  const items: [string, ReactNode, string?][] = [
    ["Net PnL", fmtUsd(st?.net_pnl ?? null), "UNVALIDATED"],
    ["Gross PnL", fmtUsd(st?.gross_pnl ?? null)],
    ["Costs paid", fmtUsd(st?.costs_paid ?? null)],
    ["fees", fmtUsd(st?.fees ?? null)],
    ["half spread", split ? fmtUsd(split.half_spread) : "—"],
    ["impact", split ? fmtUsd(split.impact) : "—"],
    ["Sharpe (annual)", fmtNum(st?.sharpe_annual ?? null)],
    ["Max drawdown", fmtUsd(st?.max_drawdown ?? null)],
    ["Turnover", fmtUsd(st?.turnover ?? null)],
    ["fills / orders", `${fmtInt(st?.n_fills ?? null)} / ${fmtInt(st?.n_orders ?? null)}`, `${fmtInt(st?.n_rejected ?? null)} rejected · ${fmtInt(st?.n_bars ?? null)} bars`],
    ["strategy", r.strategy],
    ["seed", r.seed],
    ["state", <JobStateBadge key="s" state={r.state} />],
    ["engine", r.engine_version ?? "—"],
    ["config", r.config_path, r.config_path],
    ["cfg hash", <Hash key="h" h={r.config_hash} n={10} />],
    ["started", fmtTs(r.started_at)],
    ["finished", fmtTs(r.finished_at)],
    ...Object.entries(r.timing ?? {}).map(([k, v]): [string, ReactNode] => [`timing ${k}`, typeof v === "number" ? fmtDuration(v) : cellText(v)]),
  ];
  return <KvGrid cols={2} label="run stats" items={items} />;
}

function CostsTable({ r }: { r: RunDetail }) {
  const insts = [...new Set([...Object.keys(r.pnl_by_instrument ?? {}), ...Object.keys(r.costs_by_instrument ?? {}), ...Object.keys(r.final_positions ?? {})])];
  const rows = insts.map((i) => ({ instrument: i, net_pnl: r.pnl_by_instrument?.[i] ?? null, costs: r.costs_by_instrument?.[i] ?? null, final_pos: r.final_positions?.[i] ?? 0 }));
  return (
    <DetailSection title="PnL and costs by instrument (USD)">
      <DataTable
        label="costs by instrument"
        data={rows}
        bare
        height={Math.max(1, Math.min(6, rows.length)) * 28}
        getRowId={(x) => x.instrument}
        columns={[
          { header: "instrument", accessorKey: "instrument", meta: { mono: true } },
          { header: "net PnL", accessorKey: "net_pnl", cell: (c) => fmtUsd(c.getValue() as number | null), meta: right },
          { header: "costs", accessorKey: "costs", cell: (c) => fmtUsd(c.getValue() as number | null), meta: right },
          { header: "final pos", accessorKey: "final_pos", cell: (c) => fmtInt(c.getValue() as number), meta: right },
        ]}
      />
    </DetailSection>
  );
}

function Artifacts({ runId }: { runId: string }) {
  const [kind, setKind] = useState<RunArtifact>("fills");
  const [res, reload] = useApi(() => api.runArtifact(runId, kind, { limit: 5000 }), [runId, kind]);
  return (
    <DetailSection
      title="Engine artifacts"
      right={
        <span className="flex gap-2">
          {(["fills", "orders", "positions", "settlements"] as const).map((k, i) => (
            <button key={k} className="k-view" aria-selected={k === kind} onClick={() => setKind(k)} data-jump={DETAIL_TAB_BASE + i}>
              {DETAIL_TAB_BASE + i}) {k}
            </button>
          ))}
        </span>
      }
    >
      <ResultView result={res} onRetry={reload} what={kind} empty={`No ${kind} rows.`}>
        {(p) => {
          const keys = p.columns.length ? p.columns.map((c) => c.name) : Object.keys(p.items[0] ?? {});
          return <DataTable label={kind} data={p.items} columns={columnsFromKeys(keys, p.items[0])} bare height={10 * 28} footer={p.total > p.items.length ? `showing ${fmtInt(p.items.length)} of ${fmtInt(p.total)}` : `${fmtInt(p.total)} rows`} />;
        }}
      </ResultView>
    </DetailSection>
  );
}

// ---------------------------------------------------------------- Gates

type ItemRow = GateItem & { comp: string };

export function GatesPage() {
  const [params, setParams] = useSearchParams();
  const [list, reloadList] = useApi(api.gates, []);
  const s = useAppSearch();
  const files = useMemo(() => [...(dataOf(list) ?? [])].sort((x, y) => y.ts.localeCompare(x.ts)), [list]);
  const file = params.get("file") ?? files[0]?.file ?? null;
  const [gate, reloadGate] = useApi(file ? () => api.gate(file) : null, [file]);
  const g = dataOf(gate);
  const items: ItemRow[] = useMemo(() => (g ? Object.entries(g.components).flatMap(([comp, c]) => c.items.map((it) => ({ ...it, comp }))) : []), [g]);
  const sel = params.get("item");
  const shown = items.find((i) => i.id === sel) ?? null;
  const setItem = (id: string | null) =>
    setParams(
      (p) => {
        if (id) p.set("item", id);
        else p.delete("item");
        return p;
      },
      { replace: true },
    );
  const comps = g ? Object.entries(g.components).map(([k, c]) => `${k} ${c.pass ?? c.items.filter((i) => i.status === "PASS").length}/${c.total ?? c.items.length}`).join(" · ") : "";
  const cols: ColumnDef<ItemRow, unknown>[] = [
    { header: "rubric", accessorKey: "comp", meta: { width: 64 } },
    { header: "item", accessorKey: "id", meta: { mono: true, width: 64 } },
    { header: "status", accessorKey: "status", cell: (c) => <StatusBadge status={c.getValue() as Status} />, meta: { width: 110 } },
    { header: "title", accessorKey: "title", cell: (c) => cellText(c.getValue()) },
    { header: "cost", columns: [{ header: "elapsed", accessorKey: "elapsed_s", cell: (c) => fmtDuration(c.getValue() as number | null), meta: right }, { header: "peak RSS MB", accessorKey: "peak_rss_mb", cell: (c) => fmtNum(c.getValue() as number | null, 0), meta: right }] },
    { header: "detail", accessorKey: "detail", cell: (c) => cellText(c.getValue()) },
  ];
  return (
    <AppFrame
      app="gates"
      search={s}
      placeholder="Search judge items"
      count={g ? `${s.shown ?? "…"} items · ${comps}` : undefined}
      tools={
        <select
          className="ctl font-mono max-w-[300px]"
          value={file ?? ""}
          onChange={(e) =>
            setParams((p) => {
              p.set("file", e.target.value);
              p.delete("item");
              return p;
            })
          }
          aria-label="gate file"
        >
          {files.map((f) => (
            <option key={f.file} value={f.file}>
              {f.file} · {fmtTs(f.ts)}
            </option>
          ))}
        </select>
      }
      detail={shown ? { title: `${shown.id} · ${shown.title ?? ""}`, body: <ItemDetail it={shown} /> } : null}
      onClose={() => setItem(null)}
    >
      <ResultView result={list} onRetry={reloadList} what="gate files" empty="No gate files." fill>
        {() => (
          <ResultView result={gate} onRetry={reloadGate} what={file ?? "gate"} fill>
            {() => <DataTable label="gate items" data={items} columns={cols} {...s.table} getRowId={(i) => i.id} onOpen={(i) => setItem(i.id)} selected={(i) => i.id === sel} />}
          </ResultView>
        )}
      </ResultView>
    </AppFrame>
  );
}

function ItemDetail({ it }: { it: GateItem }) {
  const [res, reload] = useApi(() => api.gateItemTrend(it.id, 50), [it.id], { isEmpty: (d) => d.points.length === 0 });
  return (
    <>
      <KvGrid
        label="gate item"
        items={[
          ["status", <StatusBadge key="s" status={it.status} />],
          ["threshold", it.threshold ?? "—", it.threshold],
          ["elapsed", fmtDuration(it.elapsed_s)],
          ["peak RSS", it.peak_rss_mb != null ? `${fmtNum(it.peak_rss_mb, 0)} MB` : "—"],
          ["scored", it.scored === false ? "no" : "yes"],
          ["detail", it.detail ?? "—", it.detail],
          ...Object.entries(it.metrics ?? {}).map(([k, v]): [string, ReactNode, string] => [`metric ${k}`, cellText(v), cellText(v)]),
        ]}
      />
      <DetailSection title={`${it.id} across gate files`}>
        <ResultView result={res} onRetry={reload} what={`${it.id} trend`} empty={`No history for ${it.id}.`}>
          {(t) => (
            <DataTable
              label="item trend"
              data={t.points}
              bare
              height={Math.min(12, t.points.length) * 28}
              initialSort={[{ id: "ts", desc: true }]}
              columns={[
                { header: "ts", accessorKey: "ts", cell: (c) => fmtTs(c.getValue() as string) },
                { header: "status", accessorKey: "status", cell: (c) => <StatusBadge status={c.getValue() as Status} />, meta: { width: 100 } },
                { header: "elapsed", accessorKey: "elapsed_s", cell: (c) => fmtDuration(c.getValue() as number), meta: right },
                { header: "file", accessorKey: "file", meta: { mono: true } },
              ]}
            />
          )}
        </ResultView>
      </DetailSection>
    </>
  );
}

// ---------------------------------------------------------------- Configs

export function ConfigsPage() {
  const [engine, reload] = useApi(api.engine, []);
  const s = useAppSearch();
  const [sel, open, close] = useSel();
  const e = dataOf(engine);
  const rows = useMemo(() => {
    if (!e) return [];
    const paths = [e.costs.path, e.risk.path, ...e.configs.map((c) => c.path)].filter((p, i, a) => a.indexOf(p) === i);
    return paths.map((p) => ({ path: p, role: p === e.costs.path ? `costs ${e.costs.version}` : p === e.risk.path ? `risk ${e.risk.version}` : "run config", sha256: p === e.costs.path ? e.costs.sha256 : p === e.risk.path ? e.risk.sha256 : "" }));
  }, [e]);
  const [file, reloadFile] = useApi(sel ? () => api.config(sel) : null, [sel]);
  return (
    <AppFrame
      app="configs"
      search={s}
      placeholder="Search configs"
      count={e ? `${s.shown ?? "…"} files · costs history ${(e.costs.history ?? []).join(" → ") || "—"}` : undefined}
      detail={
        sel
          ? {
              title: sel,
              right: file.state === "loaded" ? <span className="font-mono">sha256 {file.data.sha256.slice(0, 16)}</span> : null,
              body: <ResultView result={file} onRetry={reloadFile} what={sel}>{(c) => <pre className="font-mono text-[12px] m-0 px-2 py-1 whitespace-pre">{c.yaml}</pre>}</ResultView>,
            }
          : null
      }
      onClose={close}
    >
      <ResultView result={engine} onRetry={reload} what="engine" fill>
        {() => <DataTable label="configs" data={rows} {...s.table} getRowId={(r) => r.path} onOpen={(r) => open(r.path)} selected={(r) => r.path === sel} columns={[{ header: "path", accessorKey: "path", meta: { mono: true } }, { header: "role", accessorKey: "role" }, { header: "sha256", accessorKey: "sha256", cell: (c) => <Hash h={c.getValue() as string} n={16} /> }]} />}
      </ResultView>
    </AppFrame>
  );
}
