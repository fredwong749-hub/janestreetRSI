#!/usr/bin/env node
/**
 * Deterministic fixture generator for the mock API (msw). Shapes follow DESIGN.md §4 exactly; the values are
 * MOCK (seeded RNG) except a few structural facts copied from the repo's code/docs (table names, the nine
 * contract columns, OMS states/transitions, risk check names, gate item ids, hypothesis ids/titles).
 * Run: node mock/gen-fixtures.mjs   (writes mock/fixtures/*.json)
 */
import { createHash } from "node:crypto";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const OUT = join(dirname(fileURLToPath(import.meta.url)), "fixtures");
mkdirSync(OUT, { recursive: true });

// ---------------------------------------------------------------- rng
let s = 0x9e3779b9;
const rnd = () => {
  s |= 0;
  s = (s + 0x6d2b79f5) | 0;
  let t = Math.imul(s ^ (s >>> 15), 1 | s);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const ri = (a, b) => Math.floor(a + rnd() * (b - a + 1));
const pick = (xs) => xs[Math.floor(rnd() * xs.length)];
const gauss = () => Math.sqrt(-2 * Math.log(rnd() + 1e-12)) * Math.cos(2 * Math.PI * rnd());
const sha = (x) => createHash("sha256").update(x).digest("hex");
const round = (x, d = 2) => Math.round(x * 10 ** d) / 10 ** d;
const write = (name, obj) => {
  const pretty = JSON.stringify(obj, null, 1);
  writeFileSync(join(OUT, `${name}.json`), (pretty.length > 60_000 ? JSON.stringify(obj) : pretty) + "\n");
};

const SNAP = "snap-20163b17e003";
const SNAP_PREV = "snap-1f0a92c4b7d1";
const SNAP_OLD = "snap-0c8e5d21aa40";
const CODE_SHA = "993c9cd";

// ---------------------------------------------------------------- warehouse
const CONTRACT = [
  ["instrument_id", "string"], ["event_time", "timestamp[us, tz=UTC]"], ["available_ts", "timestamp[us, tz=UTC]"],
  ["valid_from", "timestamp[us, tz=UTC]"], ["valid_to", "timestamp[us, tz=UTC]"], ["knowledge_from", "timestamp[us, tz=UTC]"],
  ["knowledge_to", "timestamp[us, tz=UTC]"], ["source", "string"], ["source_seq", "int64"],
].map(([name, dtype]) => ({ name, dtype }));

const f64 = (n, nullable = true) => ({ name: n, dtype: "double", nullable });
const TABLE_DEFS = [
  ["bars_1m", "1-minute OHLCV bars, futures and indices (RTH + ETH session phases)", "instrument", ["ES", "VX", "SPX", "VIX"], [f64("open"), f64("high"), f64("low"), f64("close"), f64("volume"), { name: "session_phase", dtype: "string", nullable: false }], ["cboe_vx_1m", "es_1m_vendor", "spx_1m"], 120, 412_000_000],
  ["futures_daily", "Daily futures OHLC + settlement per contract", "instrument", null, [f64("open"), f64("high"), f64("low"), f64("close"), f64("settle"), f64("volume"), f64("open_interest")], ["cboe_vx_daily", "cme_es_daily"], 258, 1_840_000],
  ["futures_stats", "Futures open interest / volume statistics", "instrument", null, [f64("volume"), f64("open_interest"), f64("block_volume")], ["cboe_vx_stats"], 170, 620_000],
  ["index_daily", "Daily index levels (SPX, VIX, VVIX, VIX9D, VIX3M, SKEW)", "instrument", null, [f64("open"), f64("high"), f64("low"), f64("close")], ["cboe_index_daily", "fred_vix"], 9, 61_000],
  ["macro_events", "Scheduled macro events (FOMC, CPI, NFP) with release times", "series", ["FOMC", "CPI", "NFP"], [{ name: "event", dtype: "string", nullable: false }, { name: "scheduled", dtype: "bool", nullable: false }], ["fed_calendar", "bls_calendar"], 3, 4_200],
  ["macro_surprises", "Macro surprise series (MPS, NFP surprise, rate futures)", "series", ["mps", "nfp_surp"], [f64("value")], ["mps_dataset", "nfp_surprises"], 20, 96_000],
  ["options_daily", "Daily SPX/SPXW option summaries", "series", null, [f64("iv"), f64("delta"), f64("volume"), f64("open_interest")], ["cboe_spx_eod"], 2400, 98_000_000],
  ["options_eod", "End-of-day option quotes (bid/ask/greeks), SPX roots and VIX options", "series", null, [f64("bid"), f64("ask"), f64("iv"), f64("delta"), f64("gamma"), f64("vega"), f64("theta")], ["cboe_spx_eod", "cboe_vixo_eod"], 2100, 211_000_000],
  ["options_quotes_1m", "1-minute option NBBO snapshots (SPXW 0DTE sample)", "series", null, [f64("bid"), f64("ask"), f64("bid_size"), f64("ask_size")], ["spxw_1m_quotes"], 640, 155_000_000],
  ["options_quotes_marks", "Option marks at fixed clock times (10:00 / 15:45 ET)", "series", null, [f64("mark"), f64("bid"), f64("ask")], ["spxw_marks"], 520, 22_000_000],
  ["positioning_weekly", "CFTC Traders in Financial Futures, weekly positioning", "series", ["TFF"], [f64("dealer_long"), f64("dealer_short"), f64("asset_mgr_long"), f64("lev_long")], ["cftc_tff"], 6, 9_400],
  ["rates_daily", "Daily rates (T-bills, SOFR, EFFR)", "series", ["UST", "SOFR"], [f64("rate")], ["fred_rates"], 8, 52_000],
  ["secondary_bars", "Second-source bars used only for reconciliation", "instrument", null, [f64("open"), f64("high"), f64("low"), f64("close"), f64("volume")], ["es_1m_secondary", "vx_daily_secondary"], 30, 8_900_000],
];

const SOURCES = [
  ["cboe_vx_1m", "vendor-csv", "bars_1m", "REAL"], ["es_1m_vendor", "vendor-csv", "bars_1m", "ASSUMED"], ["spx_1m", "vendor-csv", "bars_1m", "ASSUMED"],
  ["cboe_vx_daily", "public-csv", "futures_daily", "REAL"], ["cme_es_daily", "vendor-csv", "futures_daily", "ASSUMED"], ["cboe_vx_stats", "public-csv", "futures_stats", "REAL"],
  ["cboe_index_daily", "public-csv", "index_daily", "REAL"], ["fred_vix", "fred-api-dump", "index_daily", "REAL"], ["fed_calendar", "curated-yaml", "macro_events", "ASSUMED"],
  ["bls_calendar", "curated-yaml", "macro_events", "ASSUMED"], ["mps_dataset", "academic-csv", "macro_surprises", "ASSUMED"], ["nfp_surprises", "academic-csv", "macro_surprises", "ASSUMED"],
  ["cboe_spx_eod", "vendor-zip", "options_eod", "REAL"], ["cboe_vixo_eod", "vendor-zip", "options_eod", "REAL"], ["spxw_1m_quotes", "vendor-parquet", "options_quotes_1m", "REAL"],
  ["spxw_marks", "vendor-parquet", "options_quotes_marks", "ASSUMED"], ["cftc_tff", "public-csv", "positioning_weekly", "REAL"], ["fred_rates", "fred-api-dump", "rates_daily", "REAL"],
  ["es_1m_secondary", "vendor-csv", "secondary_bars", "ASSUMED"], ["vx_daily_secondary", "public-csv", "secondary_bars", "ASSUMED"], ["odx_events", "curated-yaml", "macro_events", "ASSUMED"],
];
const sourceKind = Object.fromEntries(SOURCES.map((x) => [x[0], x[3]]));

const VX_MONTHS = "FGHJKMNQUVXZ";
function instrumentsFor(tname, n) {
  const out = [];
  if (tname === "bars_1m") return ["ES.c.0", "ES.c.1", "VX.c.0", "VX.c.1", "VX.c.2", "SPX", "VIX", ...Array.from({ length: n - 7 }, (_, i) => `VX.${VX_MONTHS[i % 12]}${String(14 + Math.floor(i / 12)).padStart(2, "0")}`)];
  if (tname === "index_daily") return ["SPX", "VIX", "VVIX", "VIX9D", "VIX3M", "SKEW", "VIX1D", "SPXEW", "RVX"].slice(0, n);
  if (tname.startsWith("options")) {
    for (let i = 0; out.length < n; i++) {
      const y = 2014 + (i % 11), mo = 1 + (Math.floor(i / 11) % 12), k = 1500 + 25 * (i % 180);
      out.push(`SPXO.SPXW.${y}-${String(mo).padStart(2, "0")}-${String(1 + (i % 28)).padStart(2, "0")}.${i % 2 ? "C" : "P"}.${k}`);
    }
    return out;
  }
  if (tname === "futures_daily" || tname === "futures_stats" || tname === "secondary_bars")
    return Array.from({ length: n }, (_, i) => (i < 159 ? `VX.${VX_MONTHS[i % 12]}${String(13 + Math.floor(i / 12)).padStart(2, "0")}` : `ES.${"HMUZ"[i % 4]}${String(10 + Math.floor((i - 159) / 4)).padStart(2, "0")}`));
  return Array.from({ length: n }, (_, i) => `${tname.split("_")[0].toUpperCase()}.${i}`);
}

const tables = [];
const instruments = {};
for (const [name, description, partitioning, series, value_columns, srcs, nInst, rows] of TABLE_DEFS) {
  const insts = instrumentsFor(name, nInst);
  const weights = insts.map(() => 0.2 + rnd());
  const wsum = weights.reduce((a, b) => a + b, 0);
  instruments[name] = insts.map((id, i) => ({ instrument_id: id, rows: Math.max(1, Math.round((rows * weights[i]) / wsum)) }));
  tables.push({
    name, description, rows, instruments: insts.length, files: Math.max(1, Math.round(insts.length * (partitioning === "series" ? 0.4 : 11))),
    partitioning, ...(series ? { series } : {}), value_columns, contract_columns: CONTRACT, sources: srcs,
    pit_rule: `A row is visible at T iff available_ts <= T and knowledge_from <= T < knowledge_to; the value is the one valid at T (valid_from <= T < valid_to). ${name === "options_eod" ? "EOD quotes become available at 16:15 ET + the source delay." : "Corrections append a new row with a later knowledge_from; nothing is updated in place."}`,
    delay: srcs.map((src) => sourceKind[src] === "REAL"
      ? { source: src, kind: "REAL", seconds: { min: ri(0, 2), p50: ri(3, 60), p90: ri(60, 600), p99: ri(600, 3600), max: ri(3600, 90000) }, assumed_delay_seconds: null }
      : { source: src, kind: "ASSUMED", seconds: null, assumed_delay_seconds: pick([60, 300, 900, 3600, 86400]) }),
  });
}
write("tables", tables);
write("instruments", instruments);

write("sources", SOURCES.map(([name, kind, table, k]) => {
  const t = tables.find((x) => x.name === table);
  return {
    name, kind, table, ...(name === "cboe_spx_eod" ? { tables: ["options_eod", "options_daily"] } : {}),
    rows: Math.round(t.rows / t.sources.length), raw_files: `${name.split("_")[0]}/*.csv`,
    note: k === "REAL" ? "available_ts taken from the vendor's publish timestamp" : "no publish time in the source; delay is a documented assumption",
    delay_seconds: k === "REAL" ? (() => { const p50 = ri(5, 900); return { min: 0, p50, p90: p50 * 3, p99: p50 * 8, max: p50 * 40 }; })() : null, assumed_delay_seconds: k === "ASSUMED" ? pick([60, 300, 900, 3600, 86400]) : null,
  };
}));

const rowsByTable = Object.fromEntries(tables.map((t) => [t.name, t.rows]));
const snaps = [
  { snapshot_id: SNAP, created_at: "2026-11-15T09:12:44Z", code_sha: CODE_SHA, git_head: "993c9cd4f1e2", build_mode: "full", cutoff_used: "2025-06-30T23:59:59Z", rows_by_table: rowsByTable, files: 90161, size_bytes: 41_200_000_000 },
  { snapshot_id: SNAP_PREV, created_at: "2026-11-12T21:40:03Z", code_sha: "0c335a1", git_head: "0c335a1b8e07", build_mode: "full", cutoff_used: "2025-06-30T23:59:59Z", rows_by_table: Object.fromEntries(tables.map((t) => [t.name, t.name === "options_quotes_marks" ? 0 : Math.round(t.rows * (t.name === "options_eod" ? 0.93 : 1))])), files: 88702, size_bytes: 39_800_000_000 },
  { snapshot_id: SNAP_OLD, created_at: "2026-11-09T14:02:19Z", code_sha: "7ab21f0", git_head: "7ab21f03c9d2", build_mode: "incremental", cutoff_used: "2025-06-30T23:59:59Z", rows_by_table: Object.fromEntries(tables.map((t) => [t.name, t.name.startsWith("options_quotes") ? 0 : Math.round(t.rows * 0.9)])), files: 71004, size_bytes: 30_100_000_000 },
].map((x, i) => ({ ...x, quarantine: { rows: [1_220_331, 1_198_004, 1_002_311][i], by_source: { cboe_spx_eod: { crossed_quote: 811_204 - i * 9000 }, spxw_1m_quotes: { empty_book: 301_220 }, es_1m_vendor: { partial_null_ohlc: 66_102 }, cboe_vx_daily: { low_above_open_close: 2_331 }, cboe_vixo_eod: { null_ohlc_with_volume: 39_474 - i * 1000 } } }, explained_gaps: [412, 398, 377][i], sources: SOURCES.map((x) => x[0]).slice(0, 21 - i * 2) }));
write("snapshots", snaps);

write("raw", {
  cutoff_utc: "2025-06-30T23:59:59Z", generated_at: "2026-11-09T11:20:00Z", sha256sums_lines: 14_532,
  sources: SOURCES.map(([name], i) => ({ path: `data/raw/${name}/`, sha256_full: sha(name + "raw"), rows_kept: ri(1000, 9_000_000), rows_dropped: ri(0, 20_000), public_file: i % 3 === 0, ...(i > 17 ? { added: "2026-11-12" } : {}) })),
  notes: ["Everything after 2025-06-30 is cut at ingest (lockbox_guard).", "CUTOFF.json is judge-checked; SHA256SUMS lists every raw file."],
});

// ---------------------------------------------------------------- ETL
const STAGES = [
  ["verify_raw", "Verify raw", "verify_raw", "Check SHA256SUMS and CUTOFF.json before any read", ["data/raw"], ["verified raw"]],
  ["readers", "Readers", "read_source", "Per-source reader (SourceSpec registry) → frames with the nine contract columns", ["verified raw"], ["frames"]],
  ["split_quarantine", "Split quarantine", "split_quarantine", "Apply quarantine rules; salvageable rows keep a nulled OHLC", ["frames"], ["clean", "quarantined"]],
  ["stamp_session_phase", "Stamp session phase", "stamp_session_phase", "Exchange-calendar session phase (RTH/ETH/closed) on bar rows", ["clean"], ["stamped"]],
  ["write_partitions", "Write partitions", "write_partitions", "Parquet by instrument / series, UTC timestamps", ["stamped"], ["data/canonical"]],
  ["write_quarantine", "Write quarantine", "write_quarantine", "data/quarantine/quarantine.parquet", ["quarantined"], ["quarantine.parquet"]],
  ["build_manifest", "Build manifest", "build_manifest", "Snapshot manifest: files, hashes, row counts, delays, recon", ["data/canonical", "quarantine.parquet"], ["snapshot manifest"]],
  ["lockbox_guard", "Lockbox guard", "lockbox_guard", "Refuse any row after the cutoff", ["snapshot manifest"], ["snapshot"]],
];
write("pipeline", {
  stages: STAGES.map(([id, name, fn, description, inputs, outputs]) => ({ id, name, module: "src.etl.ingest", function: fn, description, inputs, outputs })),
  edges: STAGES.slice(1).map((st, i) => ({ from: STAGES[i][0], to: st[0] })).filter((e) => !(e.from === "write_partitions" && e.to === "write_quarantine")).concat([{ from: "split_quarantine", to: "write_quarantine" }, { from: "write_quarantine", to: "build_manifest" }]),
  sources: SOURCES.map(([name, kind, table]) => ({ name, reader: `read_${kind.replace(/-/g, "_")}`, table, rows: Math.round(rowsByTable[table] / tables.find((t) => t.name === table).sources.length) })),
});

const REASONS = {
  options_eod: ["crossed_quote", "null_ask", "nonpositive_ask", "empty_book", "iv_out_of_range"],
  options_quotes_1m: ["empty_book", "null_ask", "crossed_quote"],
  bars_1m: ["ohlc_violation", "zero_volume_trade_bar", "outside_session"],
  futures_daily: ["settle_missing", "ohlc_violation"],
};
const qSrc = [["cboe_spx_eod", "options_eod"], ["cboe_vixo_eod", "options_eod"], ["spxw_1m_quotes", "options_quotes_1m"], ["es_1m_vendor", "bars_1m"], ["cboe_vx_1m", "bars_1m"], ["cboe_vx_daily", "futures_daily"]];
const bySR = [];
for (const [src, tbl] of qSrc) for (const reason of REASONS[tbl]) if (rnd() > 0.15) bySR.push({ source: src, reason, rows: Math.round(10 ** (1 + rnd() * 5)) });
write("quarantine_summary", {
  rows: bySR.reduce((a, b) => a + b.rows, 0), rows_salvaged: 66_102,
  by_source: bySR,
  rules: Object.entries(REASONS).flatMap(([table, rs]) => rs.map((reason) => ({ table, reason, text: {
    crossed_quote: "bid > ask on the same quote", null_ask: "ask missing", nonpositive_ask: "ask <= 0", empty_book: "both sides missing",
    iv_out_of_range: "implied vol outside (0, 5]", ohlc_violation: "low > min(open, close) or high < max(open, close) → OHLC nulled (salvaged=true)",
    zero_volume_trade_bar: "trade bar with zero volume from a source that only prints on trades", outside_session: "timestamp outside the declared session",
    settle_missing: "no settlement on a settlement day",
  }[reason] }))),
});
const qrows = [];
for (let i = 0; i < 2500; i++) {
  const sr = pick(bySR);
  const tbl = qSrc.find((x) => x[0] === sr.source)[1];
  const t = new Date(Date.UTC(2014 + ri(0, 10), ri(0, 11), ri(1, 28), ri(13, 20), ri(0, 59))).toISOString();
  const px = round(10 + rnd() * 4000);
  const isQuote = tbl.startsWith("options");
  qrows.push({
    instrument_id: pick(instruments[tbl]).instrument_id, event_time: t, available_ts: t, valid_from: t, valid_to: "2200-01-01T00:00:00Z",
    knowledge_from: t, knowledge_to: "2200-01-01T00:00:00Z", source: sr.source, source_seq: ri(1, 9_999_999), table: tbl,
    open: isQuote ? null : px, high: isQuote ? null : round(px * 0.999), low: isQuote ? null : round(px * 1.001), close: isQuote ? null : px, settle: null,
    volume: isQuote ? null : ri(0, 900), reason: sr.reason, salvaged: sr.reason === "ohlc_violation", raw_row_ref: `${sr.source}/${2014 + ri(0, 10)}/part-${ri(0, 400)}.csv:${ri(2, 99999)}`,
    bid: isQuote ? (sr.reason === "empty_book" ? null : round(px * 0.01)) : null, ask: isQuote ? (sr.reason === "null_ask" || sr.reason === "empty_book" ? null : sr.reason === "nonpositive_ask" ? 0 : round(px * 0.009)) : null,
  });
}
write("quarantine_rows", qrows);

const GAP_KINDS = ["holiday_partial", "vendor_outage", "early_close", "halt", "dst_shift"];
write("gaps", Array.from({ length: 412 }, () => {
  const d = new Date(Date.UTC(2013 + ri(0, 11), ri(0, 11), ri(1, 28))).toISOString().slice(0, 10);
  const kind = pick(GAP_KINDS);
  return { instrument: pick(["ES.c.0", "VX.c.0", "VX.c.1", "SPX", "VIX"]), date: d, kind, reason: { holiday_partial: "exchange holiday schedule (partial session)", vendor_outage: "vendor file missing minutes; second source confirms no trades lost", early_close: "13:00 ET early close", halt: "LULD / market-wide halt", dst_shift: "DST week where CME and Cboe schedules differ" }[kind], source: pick(["cboe_vx_1m", "es_1m_vendor", "spx_1m"]), booked_to_trade_date: rnd() > 0.7 ? d : null, notes: rnd() > 0.6 ? "listed in docs/audits/explained_gaps.yaml" : "" };
}));

const pairs = [
  { primary: "es_1m_vendor", secondary: "es_1m_secondary", instrument: "ES.c.0", field: "close", n_days: 907, n_compared: 454, window: ["2020-11-17", "2024-07-19"], n_exceed_threshold: 21, threshold: 0.25 },
  { primary: "cboe_vx_daily", secondary: "vx_daily_secondary", instrument: "VX.F.*", field: "settle", n_days: 14_983, n_compared: 14_983, n_exceed_threshold: 9, threshold: 0.0001 },
  { primary: "es_1m_vendor", secondary: "es_fut_1m", instrument: "ES.c.0", field: "close", n_days: 4_673, n_compared: 5_209_544, window: ["2010-06-07", "2025-06-30"], n_exceed_threshold: 2, threshold: 0.25 },
];
const breaks = Array.from({ length: 32 }, (_, i) => {
  const p = pairs[i < 21 ? 0 : i < 30 ? 1 : 2];
  const l = round(1000 + rnd() * 3000);
  const r = round(l + (rnd() - 0.5) * 2);
  return { instrument: p.instrument === "VX.F.*" ? `VX.${pick([...VX_MONTHS])}${ri(14, 24)}` : p.instrument, day: new Date(Date.UTC(2014 + ri(0, 10), ri(0, 11), ri(1, 28))).toISOString().slice(0, 10), field: p.field, primary: l, secondary: r, diff: round(r - l, 3), explained: true, reason: pick(["vendor late print correction", "settlement restated by exchange", "roll-day contract mapping", "DST hour misalignment in secondary"]), source: p.primary };
});
write("recon", {
  snapshot_id: SNAP, pairs, breaks, unexplained: [], silently_accepted: 0,
  informational: { options_daily_vs_options_eod: { primary: "spx_ohlcv_1d", secondary: "options_eod", gate: false, rule: "close compared where both traded (MOCK)", close_exact_rate: 0.97 } },
  threshold: { "ES.c.0/close": { abs: 0.25, rule: "1 tick (0.25 pt)", justification: "MOCK: closes of the same contract differ by whole ticks" }, "VX/settle": { abs: 0.0001, rule: "1e-4", justification: "MOCK: 4-decimal rounding" } },
});

write("builds", Array.from({ length: 14 }, (_, i) => ({
  ts: new Date(Date.UTC(2026, 10, 1 + i, 9 + (i % 5), 10)).toISOString(), snapshot_id: i === 13 ? SNAP : i === 11 ? SNAP_PREV : `snap-${sha("b" + i).slice(0, 12)}`,
  trigger: pick(["INFRA-A rebuild", "judge A11 reproduce", "new source", "quarantine rule change"]), wall_s: round(1400 + rnd() * 2600, 1), peak_rss_gb: round(6 + rnd() * 14, 1),
  source: i % 3 === 0 ? "ledger" : "gate-log", ref: i % 3 === 0 ? `ledger seq ${60 + i * 7}` : `docs/audits/gates/2026-11-${String(1 + i).padStart(2, "0")}_INFRA-A_A_dev.log`,
})));

// ---------------------------------------------------------------- research
const HYP = [
  ["F1-000001", "HAR4 forecast of SPX 10:00→10:00 variance (opening-window regressor)", "2026-11-11", "debate (R3 falsification)", ["forecast-fails"]],
  ["F1-000002", "F1 mapping closure: no trading mapping of the validated HAR forecast", "2026-11-11", "debate 2, R2 counterexample", ["no-mechanism"]],
  ["F1-000003", "Delta-hedged ATM SPX straddle held to the SET, sign and size from the HAR forecast", "2026-11-12", "judge ruling (ledger)", ["cost", "D2"]],
  ["F2-000001", "ES last-half-hour timing on the sign of the SPX rest-of-day return", "2026-11-12", "debate (R3 falsification)", ["cost"]],
  ["F2-000002", "ES month-end liquidity cycle (Etula et al. 2020)", "2026-11-12", "debate 2, R3 falsification", ["D10"]],
  ["F2-000003", "Pre-FOMC announcement drift (Lucca & Moench 2015): long 1 ES", "2026-11-12", "debate 3, R3 falsification", ["forecast-fails"]],
  ["F2-000004", "Pre-NFP overnight heightened-uncertainty premium", "2026-11-12", "debate 4, R3 falsification", ["D9"]],
  ["F2-000005", "Daily-active overnight-drift windows on ES", "2026-11-12", "debate 5, R1 cost line", ["cost"]],
  ["F2-000006", "ES third-Friday SOQ price spike", "2026-11-12", "debate 6, R3 falsification", ["no-mechanism"]],
  ["F2-000007", "FOMC-cycle even weeks", "2026-11-12", "debate 7, R3 falsification", ["forecast-fails"]],
  ["F2-000008", "Post-FOMC monetary momentum", "2026-11-12", "debate 8, R3 falsification", ["forecast-fails"]],
  ["F2-000009", "Weekly ES timing on CFTC dealer net-positioning extremes", "2026-11-12", "debate 9, R3 falsification", ["beta"]],
  ["F2-000010", "Weekly ES timing on the option-implied futures basis", "2026-11-15", "debate 10, R3 falsification", ["forecast-fails"]],
  ["F2-000011", "SPXW event-IV gap gated pre-FOMC drift", "2026-11-15", "debate (RSI-PANEL-008)", ["beta", "D10"]],
  ["F3-000001", "Weekly short of the nearest VX contract (≥ 10 trading days to expiry)", "2026-11-11", "debate (R3 falsification)", ["D9"]],
  ["F3-000002", "F3 carry closure: no fixed-size short-VX book with a VX/ES-only hedge", "2026-11-11", "debate 2, R2 counterexample", ["D9", "D2"]],
  ["F3-000003", "VIX premium state (Cheng 2019)", "2026-11-11", "debate 3, R3 falsification", ["forecast-fails"]],
  ["F3-000004", "Non-univariate VIX-at-expiry forecast", "2026-11-12", "debate 4, Stage 1", ["forecast-fails"]],
  ["F3-000005", "Front-month SPX-root variance risk premium held to the SET", "2026-11-12", "F3 debate 5", ["D9", "cost"]],
  ["F3-000006", "Model-free variance premium on the wing", "2026-11-13", "human ruling 2026-11-13", ["cost"]],
  ["F3-000007", "Static skew premium (KNS 2013 §4.4)", "2026-11-12", "F3 debate 7", ["D9"]],
  ["F3-000008", "SET-weekend variance premium", "2026-11-13", "F3 debate 9", ["cost"]],
  ["F3-000009", "SET-eve premium to the SOQ", "2026-11-13", "F3 debate 10", ["no-mechanism"]],
  ["F3-000010", "Scheduled-release (FOMC + CPI) variance premium on the front", "2026-11-13", "F3 debate 11", ["D10"]],
  ["F3-000011", "Event-spanning SPXW variance (Londono-Samadi)", "2026-11-15", "F3 debate 12", ["forecast-fails"]],
  ["F3-000012", "Vol-of-vol premium (HSST 2019 Table 6B)", "2026-11-15", "F3 debate 13", ["cost"]],
  ["F3-000013", "Last-day SPXW put premium", "2026-11-15", "F3 debate 14 (RSI-PANEL-006)", ["no-mechanism"]],
  ["F3-000014", "VVIX (vol-of-vol) state → next-week same-contract VX return, Stage 1", "2026-11-15", "F3 debate 15 (RSI-PANEL-007)", ["no-mechanism"]],
  ["F4-000001", "Gradient-boosted next-day VX return on the feature registry (ML candidate)", null, null, null],
];
const SAMPLES = ["whole", "post-2016", "post-2017", "ex-2020", "ex-2022", "clause reading"];
const KNOWN_T = {
  "F2-000011": { whole: 2.24, "post-2016": 3.33, "ex-2020": 1.9, "ex-2022": 2.05, "clause reading": 1.82 },
  "F3-000013": { whole: 0.47, "post-2017": 0.31, "ex-2020": 0.52 },
  "F3-000014": { whole: -0.02, "post-2016": -0.17, "post-2017": -0.41 },
  "F2-000010": { whole: -1.12, "post-2016": -0.4, "ex-2020": -1.31 },
};
const THRESH = 2.0;
const hyps = HYP.map(([id, title, killed_on, killed_by, cause], idx) => {
  const family = id.slice(0, 2);
  const status = id === "F4-000001" ? "held" : id.endsWith("002") && family !== "F2" ? "closed" : "killed";
  const tvals = KNOWN_T[id] ?? Object.fromEntries(SAMPLES.filter(() => rnd() > 0.3).map((sm) => [sm, round(gauss() * 1.4 + (family === "F3" ? -0.3 : 0.2), 2)]));
  if (id === "F4-000001") for (const k of Object.keys(tvals)) tvals[k] = null;
  const lines = Object.entries(tvals).map(([sample, v], j) => ({
    id: `K1${String.fromCharCode(97 + j)}`, name: `K1 primary t (${sample})`, sample, statistic: "t", value: v, threshold: THRESH, direction: ">=",
    verdict: v == null ? "NA" : v >= THRESH ? "PASS" : "FAIL",
    text: v == null ? `K1 (${sample}): not run — no pre-registered trial` : `K1 (${sample}): t = ${v.toFixed(2)} vs pre-registered t ≥ ${THRESH} → ${v >= THRESH ? "PASS" : "FAIL"}`,
  }));
  const m0 = id === "F3-000013" ? 0.89 : round(0.4 + rnd() * 0.7, 2);
  lines.push({ id: "K2", name: "K2 cost-adjusted mean / m0", sample: "whole", statistic: "ratio", value: status === "held" ? null : m0, threshold: 1.0, direction: ">=", verdict: status === "held" ? "NA" : m0 >= 1 ? "PASS" : "FAIL", text: `K2: m0 = ${m0} vs ≥ 1.0` });
  lines.push({ id: "K3", name: "K3 DD at 10% vol", sample: "whole", statistic: "pct", value: status === "held" ? null : round(8 + rnd() * 22, 1), threshold: 15, direction: "<=", verdict: "NA", text: "K3: drawdown at 10% vol target, reported" });
  const fam = { F1: "docs/knowledge/F1", F2: "docs/knowledge/F2", F3: "docs/knowledge/F3", F4: "docs/knowledge/F4" }[family];
  const kill_record = status === "held" ? {} : {
    id, title, killed_on, killed_by, cause: `${(cause ?? []).join(", ")}: pre-registered K1 not met on the whole sample or not robust to the clause readings.`,
    evidence: `${fam}/scripts/${id}_out.md`, trials_spent: "0", nearest_alive: idx > 0 ? HYP[idx - 1][0] : "none",
    do_not_retry_unless: "new data (options intraday / 2024-25) or a mechanism that names the counterparty", votes: "Proposer KILL, Critic KILL, Red Team KILL",
    bound_on_successors: "any successor must beat this K1 on the same samples", reusable_evidence: "sample definitions, cost lines",
  };
  const card = `# Hypothesis ${id}\n\n**hypothesis_id:** ${id}\n\n**mechanism:** ${title}. Who is on the other side: liquidity demanders around the event.\n\n**exact_change:** add \`src/strategies/${id.toLowerCase().replace("-", "_")}/\` (not created — killed before a trial)\n\n**expected_rubric_move:** D2 net Sharpe ≥ 0.5 on CPCV\n\n**falsification:** K-rule table below; any FAIL on K1 kills.\n\n**cost_version:** costs-1.3.0\n\n**budget:** 1 trial\n\n**prior_art:** see sweep notes\n\n## K-rule table\n\n| line | sample | statistic | threshold | direction |\n|---|---|---|---|---|\n${lines.map((l) => `| ${l.id} | ${l.sample} | ${l.statistic} | ${l.threshold} | ${l.direction} |`).join("\n")}\n`;
  const debate = status === "held" ? null : `# Debate ${killed_on} — ${id}\n\n## R1 (Proposer)\n\nThe premium should exist because ${title.toLowerCase()}.\n\n## R2 (Critic)\n\nCounter-example: the effect disappears ex-2020.\n\n## R3 (Red Team, falsification)\n\nRule table run on the frozen snapshot.\n\n### Rule table\n\n| line | value | threshold | verdict |\n|---|---:|---:|---|\n${lines.map((l) => `| ${l.id} | ${l.value ?? "—"} | ${l.direction} ${l.threshold} | ${l.verdict} |`).join("\n")}\n\n**Decision:** KILL (${(cause ?? []).join(", ")}).\n`;
  const killed = status === "held" ? null : Object.entries(kill_record).map(([k, v]) => `${k}: ${v}`).join("\n");
  return {
    id, family, title, status, ...(killed_on ? { killed_on, killed_by, cause_class: cause } : {}), trials_spent: 0, ...(idx > 0 && status !== "held" ? { nearest_alive: "none (all closed)" } : {}),
    files: { card: `${fam}/hypothesis_${id}.md`, ...(debate ? { debate: `${fam}/debate_${killed_on}_${id}.md` } : {}), ...(killed ? { killed: `${fam}/killed/${id}.md` } : {}), outputs: status === "held" ? [] : [`${fam}/scripts/${id}_out.md`] },
    fields: { hypothesis_id: id, mechanism: title, exact_change: "strategy module + CANDIDATE.yaml (not created)", expected_rubric_move: "D2 ≥ 0.5, D6 t ≥ 3", falsification: "K-rule table (K1 primary t ≥ 2.0 on every sample)", cost_version: "costs-1.3.0", budget: "1 trial", prior_art: "see sweep notes" },
    kill_record, lines, markdown: { card, debate, killed },
  };
});
write("hypotheses", hyps);

write("heatmap", {
  rows: hyps.map(({ id, family, title, status }) => ({ id, family, title, status })),
  columns: SAMPLES.map((sample) => ({ sample })),
  cells: hyps.flatMap((h) => h.lines.filter((l) => l.statistic === "t").map((l) => ({ row: h.id, col: l.sample, value: l.value, verdict: l.verdict, line_id: l.id, text: l.text }))),
  legend: "K1 pre-registered primary statistic (t); threshold t ≥ 2.0; samples per card (MOCK fixture)",
});
const rank = hyps.map((h) => ({ id: h.id, title: h.title, family: h.family, k1_t: h.lines.find((l) => l.sample === "whole" && l.statistic === "t")?.value ?? null, k2_m0: h.lines.find((l) => l.id === "K2")?.value ?? null, verdict: h.status === "held" ? "HELD (no reading)" : `KILL (${(h.cause_class ?? ["other"]).join(", ")})`, gate0: "not reached" }));
rank.sort((a, b) => (b.k1_t ?? -99) - (a.k1_t ?? -99));
write("ranking", { items: rank, banner: "29 hypotheses closed, 0 scored trials, N = 0; no model has passed Gate 0. Ranked by the pre-registered K1 line only." });

write("features", [
  ["rv_har4", "features.rv_har", "har4_daily", ["bars_1m"], "HAR(1,5,22,open) realized variance forecast"],
  ["vix_term_slope", "features.term", "vix_term_slope", ["index_daily"], "VIX3M / VIX − 1"],
  ["vx_carry", "features.carry", "vx_roll_yield", ["futures_daily", "index_daily"], "front VX vs VIX, annualized"],
  ["event_iv_gap", "features.event_iv", "event_iv_gap", ["options_eod", "macro_events"], "SPXW IV gap across a scheduled event"],
  ["dealer_netpos_z", "features.positioning", "dealer_net_z", ["positioning_weekly"], "TFF dealer net position z-score (52w)"],
  ["overnight_ret", "features.returns", "overnight_return", ["bars_1m"], "ES 16:00→09:30 ET return"],
  ["vvix_state", "features.vov", "vvix_state", ["index_daily"], "VVIX percentile state (sketch)"],
].map(([name, module, fn, inputs, description], i) => ({ name, module, function: fn, inputs: inputs.map((table) => ({ table, instrument: "*", fields: ["close"] })), description, version: `1.${i % 3}.0`, module_exists: i !== 6 })));

write("ml", { candidates: [
  { id: "F4-000001", model: "LightGBM (depth ≤ 4, 300 trees)", target: "next-day VX.c.0 return", features: ["vix_term_slope", "vx_carry", "rv_har4", "dealer_netpos_z"], minbtl: { sample_years: 11.5, sr05: 7.9, sr08: 3.1 }, status: "held — needs N > 0 and options intraday data", base_card: "docs/knowledge/F4/hypothesis_F4-000001.md" },
  { id: "F4-000002", model: "Ridge on the feature registry", target: "next-week VX roll return", features: ["vx_carry", "vix_term_slope"], minbtl: { sample_years: 11.5, sr05: 6.2, sr08: 2.4 }, status: "sketch", base_card: "docs/knowledge/F4/hypothesis_F4-000002.md" },
] });

write("sweeps", [
  { dir: "research/2026-11-12-sweep-2", date: "2026-11-12", pool_readme: "research/2026-11-12-sweep-2/README.md", notes: Array.from({ length: 7 }, (_, i) => ({ note_id: `R-F2-00${i + 1}`, file: `research/2026-11-12-sweep-2/R-F2-00${i + 1}.md`, grade: pick(["PRIMARY", "SECONDARY", "WEAK"]), claim: pick(["pre-FOMC drift survives costs on ES", "month-end liquidity premium in ES", "overnight drift concentrated in event days", "dealer positioning predicts weekly returns"]), relevance: pick(["F2 hypothesis source", "cost line", "falsification evidence"]) })) },
  { dir: "research/2026-11-13-sweep-3", date: "2026-11-13", pool_readme: "research/2026-11-13-sweep-3/README.md", notes: Array.from({ length: 6 }, (_, i) => ({ note_id: `R-F3-01${i}`, file: `research/2026-11-13-sweep-3/R-F3-01${i}.md`, grade: pick(["PRIMARY", "SECONDARY"]), claim: pick(["variance premium on SPX wings", "vol-of-vol premium in VIX options", "weekend variance decay", "event variance premium"]), relevance: "F3 hypothesis source" })) },
  { dir: "research/2026-11-15-dashboard", date: "2026-11-15", pool_readme: "research/2026-11-15-dashboard/DESIGN.md", notes: [{ note_id: "R-Peer-003", file: "research/2026-11-15-dashboard/R-Peer-003-jane-street-internal-tools.md", grade: "PRIMARY", claim: "Jane Street internal data/trading tooling practices", relevance: "DASHBOARD" }] },
]);

// ---------------------------------------------------------------- backtest
const COSTS_YAML = `# configs/costs.yaml (MOCK excerpt)\nversion: "costs-1.3.0"\ncurrency: USD\nparticipation_cap: 0.1\ninstruments:\n  ES:\n    multiplier: 50\n    tick: 0.25\n    fee_per_contract: 1.42\n    half_spread_ticks: {rth: 0.5, eth: 1.0}\n    impact: {model: sqrt, k_bp: 21.2}\n  VX:\n    multiplier: 1000\n    tick: 0.05\n    fee_per_contract: 1.84\n    half_spread_ticks: {rth: 0.5, eth: 1.5}\n    impact: {model: sqrt, k_bp: 34.0}\n`;
const RISK_YAML = `# configs/risk.yaml (MOCK excerpt)\nversion: "risk-1.0.0"\ncurrency: USD\ninstruments:\n  ES: {max_order_qty: 50, max_position: 200}\n  VX: {max_order_qty: 100, max_position: 400}\nmax_order_notional_usd: 15000000\nprice_collar_frac: 0.05\nrate_limit: {max_orders: 20, window_seconds: 1.0}\nrestricted: []\nmax_capital_usd: 60000000\ndaily_loss_limit_usd: 250000\nkill_switch: {max_seconds: 1.0}\n`;
const configs = {
  "configs/costs.yaml": { path: "configs/costs.yaml", yaml: COSTS_YAML, sha256: sha(COSTS_YAML) },
  "configs/risk.yaml": { path: "configs/risk.yaml", yaml: RISK_YAML, sha256: sha(RISK_YAML) },
  "configs/backtest_toy.yaml": { path: "configs/backtest_toy.yaml", yaml: "start: 2024-01-02\nend: 2024-12-31\ninstruments: [ES.c.0]\nsession: rth\nlatency_ms: 0\n", sha256: "" },
  "configs/backtest_d_toy.yaml": { path: "configs/backtest_d_toy.yaml", yaml: "start: 2023-01-03\nend: 2024-12-31\ninstruments: [ES.c.0, VX.c.0]\nsession: rth\nlatency_ms: 250\n", sha256: "" },
};
for (const c of Object.values(configs)) if (!c.sha256) c.sha256 = sha(c.yaml);
write("configs", configs);
write("engine", {
  engine_version: "1.3.0",
  costs: { version: "costs-1.3.0", path: "configs/costs.yaml", sha256: configs["configs/costs.yaml"].sha256, history: ["costs-1.0.0", "costs-1.1.0", "costs-1.2.0", "costs-1.3.0", "costs-1.4.0 (in progress, INFRA-B-000010)"] },
  risk: { version: "risk-1.0.0", path: "configs/risk.yaml", sha256: configs["configs/risk.yaml"].sha256 },
  configs: Object.keys(configs).map((p) => ({ name: p.split("/").pop().replace(".yaml", ""), path: p })),
  strategies: [
    { name: "toy_fixed", dir: "src/strategies/toy_fixed", has_candidate: false, has_grid: false, grid_size: 0, candidate: null },
    { name: "toy_mixed", dir: "src/strategies/toy_mixed", has_candidate: false, has_grid: true, grid_size: 4, candidate: null },
    { name: "infra_d_toy", dir: "src/strategies/infra_d_toy", has_candidate: true, has_grid: true, grid_size: 16, candidate: { trial_id: null, instrument: "ES", intended_size: 1, note: "infrastructure fixture for Rubric D; not a hypothesis" } },
  ],
});

function tradingDays(y0, y1) {
  const out = [];
  for (let d = new Date(Date.UTC(y0, 0, 2)); d.getUTCFullYear() <= y1; d = new Date(d.getTime() + 86400000)) if (d.getUTCDay() % 6 !== 0) out.push(d.toISOString().slice(0, 10));
  return out;
}
function mkRun(run_id, strategy, config_path, seed, days, target, vol, instrumentsList, started) {
  const raw = days.map(() => gauss() * vol);
  const adj = (target - raw.reduce((a, b) => a + b, 0)) / days.length;
  const pnl = raw.map((x) => round(x + adj));
  let c = 0, peak = 0;
  const cum = pnl.map((x) => round((c += x)));
  const drawdown = cum.map((x) => { peak = Math.max(peak, x); return round(x - peak); });
  const net = cum[cum.length - 1];
  const costs = Math.abs(net) * 0.9 + 20000 + rnd() * 10000;
  const fees = round(costs * 0.21), half = round(costs * 0.52), impact = round(costs - fees - half);
  const gross = round(net + costs);
  const mean = pnl.reduce((a, b) => a + b, 0) / pnl.length;
  const sd = Math.sqrt(pnl.reduce((a, b) => a + (b - mean) ** 2, 0) / pnl.length);
  const sharpe = round((mean / sd) * Math.sqrt(252), 3);
  const nF = days.length * instrumentsList.length * 2 + ri(0, 50);
  const split = instrumentsList.map(() => rnd());
  const ssum = split.reduce((a, b) => a + b, 0);
  const pnl_by_instrument = Object.fromEntries(instrumentsList.map((ins, i) => [ins, round((net * split[i]) / ssum)]));
  // the API reports one total cost per instrument (the run-level split comes from /api/pnl/runs)
  const costs_by_instrument = Object.fromEntries(instrumentsList.map((ins, i) => [ins, round(((half + impact + fees) * split[i]) / ssum)]));
  const fills = [], orders = [], positions = [], settlements = [];
  let pos = Object.fromEntries(instrumentsList.map((i) => [i, 0]));
  for (let k = 0; k < Math.min(nF, 900); k++) {
    const day = days[Math.floor((k / Math.min(nF, 900)) * days.length)];
    const ins = pick(instrumentsList);
    const side = pos[ins] > 0 ? "sell" : rnd() > 0.5 ? "buy" : "sell";
    const qty = ri(1, 3);
    const px = ins.startsWith("ES") ? round(4700 + gauss() * 120, 2) : round(15 + gauss() * 2, 2);
    const oid = `${run_id}-o${k}`;
    orders.push({ order_id: oid, ts: `${day}T14:${String(30 + (k % 29)).padStart(2, "0")}:00Z`, instrument: ins, side, qty, type: "market", status: "FILLED", signal_bar: `${day}T14:${String(29 + (k % 29)).padStart(2, "0")}:00Z` });
    fills.push({ fill_id: `${run_id}-f${k}`, order_id: oid, ts: `${day}T14:${String(31 + (k % 28)).padStart(2, "0")}:00Z`, instrument: ins, side, qty, price: px, half_spread: round(rnd() * 13, 2), impact: round(rnd() * 9, 2), fees: round(qty * (ins.startsWith("ES") ? 1.42 : 1.84), 2) });
    pos[ins] += side === "buy" ? qty : -qty;
    if (k % 3 === 0) positions.push({ date: day, instrument: ins, qty: pos[ins], mark: px, unrealized: round(gauss() * 800) });
  }
  for (const ins of instrumentsList) if (ins.startsWith("VX")) for (let m = 0; m < 12; m++) settlements.push({ date: `${days[0].slice(0, 4)}-${String(m + 1).padStart(2, "0")}-18`, instrument: ins, kind: "SOQ final settlement", qty: ri(-2, 2), price: round(14 + rnd() * 6, 2), cash: round(gauss() * 2000) });
  const stats = { net_pnl: net, gross_pnl: gross, costs_paid: round(costs), fees, turnover: round(nF * 4700 * 50 * 0.6), n_fills: nF, n_orders: nF + ri(0, 9), n_rejected: ri(0, 9), n_bars: days.length * 390, sharpe_annual: sharpe, max_drawdown: Math.min(...drawdown) };
  return {
    summary: { run_id, strategy, config_path, config_hash: sha(configs[config_path].yaml).slice(0, 16), snapshot_id: SNAP, seed, engine_version: "1.3.0", state: "succeeded", started_at: started, finished_at: new Date(Date.parse(started) + ri(20, 120) * 1000).toISOString(), out_dir: `dashboard/var/runs/${run_id}`, stats, origin: "seed" },
    detail: { summary: { digest: sha(run_id).slice(0, 16), engine_version: "1.3.0", costs_version: "costs-1.3.0", days: days.length }, timing: { wall_seconds: round(25 + rnd() * 40) }, pnl_by_instrument, costs_by_instrument, final_positions: pos },
    pnl: { dates: days, pnl, cum, drawdown },
    costs: { half_spread: half, impact, fees },
    artifacts: {
      fills: { columns: Object.keys(fills[0]), items: fills },
      orders: { columns: Object.keys(orders[0]), items: orders },
      positions: { columns: Object.keys(positions[0]), items: positions },
      settlements: { columns: ["date", "instrument", "kind", "qty", "price", "cash"], items: settlements },
    },
  };
}
const d2024 = tradingDays(2024, 2024);
const d2324 = tradingDays(2023, 2024);
const runs = [
  ["run-0001-toy_fixed", "toy_fixed", "configs/backtest_toy.yaml", 0, d2024, -24329.37, 900, ["ES.c.0"], "2026-11-14T08:02:11Z"],
  ["run-0002-toy_mixed", "toy_mixed", "configs/backtest_toy.yaml", 7, d2024, -8120.5, 650, ["ES.c.0", "VX.c.0"], "2026-11-14T09:40:51Z"],
  ["run-0003-infra_d_toy", "infra_d_toy", "configs/backtest_d_toy.yaml", 42, d2324, 3110.0, 700, ["ES.c.0", "VX.c.0"], "2026-11-15T07:15:30Z"],
].map((a) => mkRun(...a));
write("runs", runs);

// gates
const ITEMS = {
  A: ["schema contract", "bitemporal + append-only probe", "PIT random probes", "future perturbation", "completeness vs calendar", "OHLC invariants", "dedup + monotone event_time", "futures gold standard", "contract universe PIT", "two-source recon", "snapshot reproducible", "feature online/offline", "delay distribution", "data coverage + bar builder"],
  B: ["known-answer tests", "determinism", "structural look-ahead guard", "fill realism fault injection", "cost model", "vectorised vs event-driven", "CPCV implementation", "DSR/PBO reference", "trial ledger integrity", "lockbox isolation", "scenario tests", "performance budget", "engine coverage + conservation"],
  C: ["state machine property", "CumQty + LeavesQty = OrderQty", "idempotent replay", "risk gateway boundaries", "kill switch drill", "disconnect recovery", "three-way recon", "audit chain", "deploy consistency", "exec algo consistency", "alert-linked halt", "OMS core coverage"],
  D: ["pre-registration", "net Sharpe", "DSR", "PBO", "CPCV distribution", "HLZ haircut", "MinBTL/MinTRL", "lockbox acceptance", "tail (short vol aware)", "PnL concentration + regime", "capacity curve", "PnL decomposition recon", "too-good audit", "paper promotion (human)"],
};
const TITLES = { A: "Data Infra", B: "Backtest Infra", C: "OMS (simulation)", D: "Vol Strategy Research" };
const baseElapsed = {};
const gateFiles = [];
const gateDates = ["2026-11-05T19:20:00Z", "2026-11-08T11:02:00Z", "2026-11-10T22:41:00Z", "2026-11-12T16:05:00Z", "2026-11-13T21:44:00Z", "2026-11-15T10:34:55Z"];
gateDates.forEach((ts, gi) => {
  const comps = {};
  for (const [c, names] of Object.entries(ITEMS)) {
    const items = names.map((title, i) => {
      const id = `${c}${i + 1}`;
      baseElapsed[id] ??= c === "D" ? round(rnd() * 3, 2) : round(0.1 + rnd() * rnd() * 600, 2);
      let status = "PASS";
      if (c === "D") status = id === "D12" || id === "D13" ? "PASS" : id === "D14" ? "NOT_IMPLEMENTED" : "FAIL";
      else if (gi < 2 && rnd() < 0.18) status = pick(["FAIL", "NOT_IMPLEMENTED"]);
      else if (gi === 4 && id === "A14") status = "ERROR";
      if (c === "D" && gi === 0 && i > 9) status = "NOT_IMPLEMENTED";
      const elapsed = status === "ERROR" ? 900.0 : round(baseElapsed[id] * (0.8 + rnd() * 0.5), 2);
      return {
        id, title, threshold: c === "D" ? "see rubric" : "0 violations", status,
        detail: status === "PASS" ? `${title}: ok (MOCK)` : status === "ERROR" ? "timeout: whole-suite cap 900 s exceeded" : status === "NOT_IMPLEMENTED" ? "player interface not delivered (MOCK)" : `${title}: below threshold (MOCK)`,
        metrics: c === "D" && id === "D2" ? { cpcv_median_sharpe: -1.529, paths: [-1.61, -1.48, -1.55, -1.39, -1.62], cost2x_median: -3.534 } : c === "D" && id === "D6" ? { t: -1.52 } : c === "D" && id === "D9" ? { max_dd: 0.198, es975: -0.031 } : c === "D" && id === "D10" ? { top5_frac: 0.581, positive_years_frac: 0 } : { n: ri(1, 10000) },
        scored: id !== "D14", elapsed_s: elapsed, peak_rss_mb: round(200 + rnd() * 2400, 1),
      };
    });
    const pass = items.filter((x) => x.status === "PASS").length;
    comps[c] = { title: TITLES[c], version: gi < 3 ? "2.0" : gi < 5 ? "2.1" : "2.2", pass, total: items.length, items };
  }
  const file = `${ts.slice(0, 10)}_${gi === 5 ? "master-993c9cd" : `INFRA-${"ABCAB"[gi]}-0000${gi + 8}`}_all_frozen-0c335a1.json`;
  gateFiles.push({ file, ts, workspace: "/home/fredw/quant/quant-vol-rsi", evaluator: "VERIFIED", components: comps, ledger: { ok: true, head_seq: 100 + gi * 10 } });
});
write("gates", gateFiles);

// ---------------------------------------------------------------- OMS
const STATES = ["PENDING_NEW", "NEW", "PARTIALLY_FILLED", "FILLED", "PENDING_CANCEL", "PENDING_REPLACE", "CANCELED", "EXPIRED", "REJECTED"];
const T = [["PENDING_NEW","PENDING_NEW","PENDING_NEW"],["PENDING_NEW","NEW","NEW"],["PENDING_NEW","REJECTED","REJECTED"],["PENDING_NEW","ORDER_STATUS","PENDING_NEW"],["PENDING_NEW","CANCEL_REJECT","PENDING_NEW"],["NEW","TRADE","PARTIALLY_FILLED"],["NEW","TRADE","FILLED"],["NEW","PENDING_CANCEL","PENDING_CANCEL"],["NEW","PENDING_REPLACE","PENDING_REPLACE"],["NEW","CANCELED","CANCELED"],["NEW","REPLACED","NEW"],["NEW","EXPIRED","EXPIRED"],["NEW","RESTATED","NEW"],["NEW","ORDER_STATUS","NEW"],["NEW","CANCEL_REJECT","NEW"],["PARTIALLY_FILLED","TRADE","PARTIALLY_FILLED"],["PARTIALLY_FILLED","TRADE","FILLED"],["PARTIALLY_FILLED","PENDING_CANCEL","PENDING_CANCEL"],["PARTIALLY_FILLED","PENDING_REPLACE","PENDING_REPLACE"],["PARTIALLY_FILLED","CANCELED","CANCELED"],["PARTIALLY_FILLED","REPLACED","PARTIALLY_FILLED"],["PARTIALLY_FILLED","REPLACED","FILLED"],["PARTIALLY_FILLED","EXPIRED","EXPIRED"],["PARTIALLY_FILLED","RESTATED","PARTIALLY_FILLED"],["PARTIALLY_FILLED","TRADE_CORRECT","PARTIALLY_FILLED"],["PARTIALLY_FILLED","TRADE_CORRECT","FILLED"],["PARTIALLY_FILLED","TRADE_CANCEL","NEW"],["PARTIALLY_FILLED","TRADE_CANCEL","PARTIALLY_FILLED"],["PARTIALLY_FILLED","ORDER_STATUS","PARTIALLY_FILLED"],["PARTIALLY_FILLED","CANCEL_REJECT","PARTIALLY_FILLED"],["FILLED","TRADE_CORRECT","PARTIALLY_FILLED"],["FILLED","TRADE_CORRECT","FILLED"],["FILLED","TRADE_CANCEL","NEW"],["FILLED","TRADE_CANCEL","PARTIALLY_FILLED"],["FILLED","ORDER_STATUS","FILLED"],["FILLED","CANCEL_REJECT","FILLED"],["PENDING_CANCEL","TRADE","FILLED"],["PENDING_CANCEL","TRADE","PENDING_CANCEL"],["PENDING_CANCEL","CANCELED","CANCELED"],["PENDING_CANCEL","EXPIRED","EXPIRED"],["PENDING_CANCEL","TRADE_CORRECT","FILLED"],["PENDING_CANCEL","TRADE_CORRECT","PENDING_CANCEL"],["PENDING_CANCEL","TRADE_CANCEL","PENDING_CANCEL"],["PENDING_CANCEL","ORDER_STATUS","PENDING_CANCEL"],["PENDING_CANCEL","CANCEL_REJECT","NEW"],["PENDING_CANCEL","CANCEL_REJECT","PARTIALLY_FILLED"],["PENDING_REPLACE","TRADE","FILLED"],["PENDING_REPLACE","TRADE","PENDING_REPLACE"],["PENDING_REPLACE","REPLACED","NEW"],["PENDING_REPLACE","REPLACED","PARTIALLY_FILLED"],["PENDING_REPLACE","REPLACED","FILLED"],["PENDING_REPLACE","CANCELED","CANCELED"],["PENDING_REPLACE","EXPIRED","EXPIRED"],["PENDING_REPLACE","TRADE_CORRECT","FILLED"],["PENDING_REPLACE","TRADE_CORRECT","PENDING_REPLACE"],["PENDING_REPLACE","TRADE_CANCEL","PENDING_REPLACE"],["PENDING_REPLACE","ORDER_STATUS","PENDING_REPLACE"],["PENDING_REPLACE","CANCEL_REJECT","NEW"],["PENDING_REPLACE","CANCEL_REJECT","PARTIALLY_FILLED"],["CANCELED","TRADE_CORRECT","CANCELED"],["CANCELED","TRADE_CANCEL","CANCELED"],["CANCELED","ORDER_STATUS","CANCELED"],["CANCELED","CANCEL_REJECT","CANCELED"],["EXPIRED","TRADE_CORRECT","EXPIRED"],["EXPIRED","TRADE_CANCEL","EXPIRED"],["EXPIRED","ORDER_STATUS","EXPIRED"],["EXPIRED","CANCEL_REJECT","EXPIRED"],["REJECTED","ORDER_STATUS","REJECTED"],["REJECTED","CANCEL_REJECT","REJECTED"]];
write("oms_model", {
  states: STATES, transitions: T.map(([from, event, to]) => ({ from, event, to })), terminal: ["FILLED", "CANCELED", "EXPIRED", "REJECTED"],
  fix_tags: { OrdStatus: 39, ExecType: 150, CumQty: 14, LeavesQty: 151, AvgPx: 6, ClOrdID: 11, OrigClOrdID: 41, ExecID: 17 },
  risk_checks: [
    ["restricted", "instrument not on the restricted list"], ["max_order_qty", "order qty ≤ per-instrument max"], ["max_position", "|position + open same-side + order| ≤ max"],
    ["max_order_notional", "qty × price × multiplier ≤ max_order_notional_usd"], ["price_collar", "|limit − reference| ≤ collar × reference"], ["rate_limit", "accepted orders in the sliding window ≤ max"],
    ["max_capital", "gross notional incl. open orders ≤ max_capital_usd"], ["daily_loss", "realized + unrealized loss today < daily_loss_limit_usd"], ["kill_switch", "kill switch not engaged"], ["stale_reference", "reference price age ≤ stale_market_data_seconds"],
  ].map(([name, description]) => ({ name, description })),
  limits: { version: "risk-1.0.0", instruments: { ES: { max_order_qty: 50, max_position: 200 }, VX: { max_order_qty: 100, max_position: 400 } }, max_order_notional_usd: 15000000, price_collar_frac: 0.05, rate_limit: { max_orders: 20, window_seconds: 1 }, restricted: [], max_capital_usd: 60000000, daily_loss_limit_usd: 250000, kill_switch: { max_seconds: 1 } },
  exec_algos: ["twap", "vwap", "pov"],
});
write("oms_candidate", {
  contract: [
    ["trial_id", "string", "ledger trial id from a prereg record (required before any scored run)"], ["strategy", "string", "module under src/strategies/"], ["instrument", "string", "costs.yaml key (ES / VX)"],
    ["intended_size", "int", "contracts at 10% vol target"], ["cost_version", "string", "costs.yaml version the claim was made with"], ["max_drawdown_limit", "float", "kill level as a fraction of capital"],
    ["exec_algo", "twap|vwap|pov", "execution schedule"], ["participation_cap", "float", "≤ costs.yaml participation_cap"],
  ].map(([field, type, description]) => ({ field, type, description })),
  example_yaml: "trial_id: null           # no trial: N = 0\nstrategy: infra_d_toy\ninstrument: ES\nintended_size: 1\ncost_version: costs-1.3.0\nmax_drawdown_limit: 0.15\nexec_algo: twap\nparticipation_cap: 0.1\n",
  live: null,
  deploy_gate: { fields: ["build_id", "code_sha", "config_hashes", "candidate_sha", "judge_gate_file", "human_signoff"] },
  enable_ticket: { fields: ["ticket_id", "build_id", "issued_at", "expires_at", "signature", "single_use"] },
});

// ---------------------------------------------------------------- ledger
const ledger = [];
let prev = "0".repeat(64);
for (let seq = 0; seq < 162; seq++) {
  const kind = seq === 0 ? "genesis" : seq % 11 === 0 ? "gate" : seq % 7 === 0 ? "adopt" : seq % 13 === 0 ? "audit" : seq % 29 === 0 ? "rollback" : seq === 50 ? "lockbox" : seq % 17 === 0 ? "prereg" : "note";
  const family = kind === "note" || kind === "prereg" ? pick(["F1", "F2", "F3", "INFRA-A", "INFRA-B", "INFRA-C"]) : kind === "gate" || kind === "adopt" ? pick(["INFRA-A", "INFRA-B", "INFRA-C"]) : null;
  const ts = new Date(Date.UTC(2026, 10, 2) + seq * 3600_000 * 1.9).toISOString();
  const payload = kind === "genesis" ? { project: "quant-vol-rsi", cutoff: "2025-06-30" }
    : kind === "gate" ? { component: pick(["A", "B", "C"]), file: pick(gateFiles).file, pass: ri(10, 14), total: 14 }
    : kind === "adopt" ? { task: `${family}-0000${ri(1, 14)}`, commit: sha(String(seq)).slice(0, 7), rebuild_wall_s: round(1400 + rnd() * 2000, 1), peak_rss_gb: round(6 + rnd() * 10, 1) }
    : kind === "note" ? { text: pick(["hypothesis closed on free evidence (0 trials)", "sweep round closed", "judge dev upgrade recorded", "decision: no spending"]), ref: `docs/knowledge/${family}/` }
    : kind === "prereg" ? { hypothesis: `${family}-0000${ri(1, 9)}`, status: "withdrawn before run", trials: 0 }
    : { detail: `${kind} record (MOCK)` };
  const trial_id = kind === "prereg" ? `T-${String(seq).padStart(4, "0")}` : null;
  const body = JSON.stringify({ seq, ts, kind, trial_id, family, payload, prev_hash: prev });
  const hash = sha(body);
  ledger.push({ seq, ts, kind, trial_id, family, payload, prev_hash: prev, hash });
  prev = hash;
}
write("ledger", ledger);

// ---------------------------------------------------------------- jobs / overview
write("jobs", [
  { job_id: "job-0003", kind: "backtest", state: "succeeded", started_at: "2026-11-15T07:15:30Z", finished_at: "2026-11-15T07:16:41Z", ref: "run-0003-infra_d_toy", log_tail: ["loading snapshot " + SNAP, "strategy infra_d_toy seed=42", "502 days, 2011 fills", "wrote summary.json", "done in 71.2 s"] },
  { job_id: "job-0002", kind: "backtest", state: "succeeded", started_at: "2026-11-14T09:40:51Z", finished_at: "2026-11-14T09:41:40Z", ref: "run-0002-toy_mixed", log_tail: ["strategy toy_mixed seed=7", "done in 49.0 s"] },
  { job_id: "job-0001", kind: "etl-check", state: "failed", started_at: "2026-11-13T21:44:00Z", finished_at: "2026-11-13T21:59:00Z", ref: "A14 local check", log_tail: ["pytest tests/data -q", "TIMEOUT after 900 s (whole-suite cap)"] },
  { job_id: "job-0004", kind: "oms-sim", state: "running", started_at: "2026-11-15T14:02:00Z", finished_at: null, ref: "sess-demo", log_tail: ["session sess-demo created (SimVenue seed=1)", "risk-1.0.0 loaded", "audit chain at seq 3"] },
]);

const hc = hyps.filter((h) => h.status !== "held").length;
write("overview", {
  snapshot_id: SNAP, snapshot_created_at: snaps[0].created_at, code_sha: CODE_SHA, tables: tables.length, rows_total: tables.reduce((a, t) => a + t.rows, 0),
  quarantine_rows: snaps[0].quarantine.rows, sources: { real: SOURCES.filter((x) => x[3] === "REAL").length, assumed: SOURCES.filter((x) => x[3] === "ASSUMED").length },
  hypotheses: { closed: hc, alive: 0, held: 1, blocked: 0, N: 0 }, ledger: { head_seq: ledger.at(-1).seq, head_hash: ledger.at(-1).hash, chain_ok: true },
  latest_audit: { file: gateFiles.at(-1).file, ts: gateFiles.at(-1).ts, components: Object.fromEntries(Object.entries(gateFiles.at(-1).components).map(([c, v]) => [c, { pass: v.pass, total: v.total }])) },
  jobs_running: 1,
  banners: ["All PnL is UNVALIDATED (player side).", `${hc} hypotheses closed, 0 scored trials, N = 0.`, "No model has passed Gate 0.", "Toy strategies are the only engine runs."],
});

console.log("fixtures written to", OUT);
