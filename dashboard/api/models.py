"""Pydantic response / request models: the typed contract of research/2026-11-15-dashboard/DESIGN.md §4.

The generated OpenAPI schema (``dashboard/api/openapi.json``) is the shared contract with the web worker. Field
names follow DESIGN §4 exactly; additions are optional fields and are listed in dashboard/README.md.
"""
from __future__ import annotations

from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")

Status = Literal["PASS", "FAIL", "NOT_IMPLEMENTED", "ERROR", "SKIPPED"]
JobState = Literal["queued", "running", "succeeded", "failed", "cancelled"]
HypStatus = Literal["killed", "alive", "held", "blocked", "closed"]
CauseClass = Literal["no-mechanism", "cost", "forecast-fails", "D9", "D10", "D2", "beta", "other"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Paged(Model, Generic[T]):
    items: list[T]
    total: int
    offset: int
    limit: int


class ErrorBody(Model):
    code: str
    message: str


class ErrorResponse(Model):
    error: ErrorBody


class Column(Model):
    name: str
    dtype: str


class PagedRows(Model):
    """``Paged<row>`` with ``columns``: rows are objects keyed by column name (JSON-safe values)."""
    items: list[dict[str, Any]]
    total: int
    offset: int
    limit: int
    columns: list[Column]


# --------------------------------------------------------------------------------------------- overview
class PassTotal(Model):
    pass_: int = Field(alias="pass")
    total: int
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class SourcesKind(Model):
    real: int
    assumed: int


class HypothesisCounts(Model):
    closed: int
    alive: int
    held: int
    blocked: int
    N: int
    total: int | None = None
    killed: int | None = None


class LedgerHead(Model):
    head_seq: int
    head_hash: str
    chain_ok: bool


class LatestAudit(Model):
    file: str
    ts: str
    components: dict[str, PassTotal]


class Overview(Model):
    snapshot_id: str | None
    snapshot_created_at: str | None
    code_sha: str | None
    tables: int
    rows_total: int
    quarantine_rows: int
    sources: SourcesKind
    hypotheses: HypothesisCounts
    ledger: LedgerHead
    latest_audit: LatestAudit | None
    jobs_running: int
    banners: list[str]
    manifest_ready: bool | None = None


class HubAgent(Model):
    """One live agent on the Orca hub (http://127.0.0.1:8901/api/activity), trimmed to what the Overview shows."""
    name: str
    status: str
    kind: str | None = None
    task: str | None = None
    last_tool: str | None = None
    last_tool_arg: str | None = None
    last_text: str | None = None
    age_s: float | None = None
    cpu: float | None = None
    rss_mb: float | None = None


class HubAgents(Model):
    available: bool
    error: str | None = None
    source: str
    fetched_at: str
    agents: list[HubAgent]


# --------------------------------------------------------------------------------------------- warehouse
class ValueColumn(Model):
    name: str
    dtype: str
    nullable: bool


class TableSummary(Model):
    name: str
    description: str
    rows: int
    instruments: int
    files: int
    partitioning: Literal["instrument", "series"]
    series: list[str] | None = None
    value_columns: list[ValueColumn]
    contract_columns: list[Column]
    sources: list[str]


class DelaySeconds(Model):
    min: float | None = None
    p50: float | None = None
    p90: float | None = None
    p99: float | None = None
    max: float | None = None


class TableDelay(Model):
    source: str
    kind: Literal["REAL", "ASSUMED"]
    seconds: DelaySeconds | None
    assumed_delay_seconds: float | None


class TableDetail(TableSummary):
    pit_rule: str
    delay: list[TableDelay]


class InstrumentRows(Model):
    instrument_id: str
    rows: int


class YearRows(Model):
    year: int
    rows: int | None
    files: int | None = None


class Coverage(Model):
    instrument_id: str
    years: list[YearRows]
    rows_source: str | None = None


class AsOfRequest(Model):
    as_of: str
    instruments: list[str] = Field(min_length=1, max_length=20)
    fields: list[str] | None = None
    limit: int | None = Field(default=1000, ge=1, le=5000)
    start: str | None = None
    end: str | None = None


class AsOfResponse(Model):
    columns: list[Column]
    rows: list[list[Any]]
    truncated: bool
    elapsed_ms: float
    total_rows: int | None = None


class SourceInfo(Model):
    name: str
    kind: str
    table: str
    tables: list[str] | None = None
    rows: int
    raw_files: str
    note: str
    delay_seconds: DelaySeconds | None
    assumed_delay_seconds: float | None


class SnapshotSummary(Model):
    snapshot_id: str
    created_at: str | None
    code_sha: str | None
    git_head: str | None
    build_mode: str | None
    cutoff_used: str | None
    rows_by_table: dict[str, int]
    files: int
    size_bytes: int


class QuarantineBrief(Model):
    rows: int
    by_source: dict[str, dict[str, int]]


class SnapshotDetail(SnapshotSummary):
    quarantine: QuarantineBrief
    explained_gaps: int
    sources: list[str]


class TableDiff(Model):
    name: str
    rows_a: int | None
    rows_b: int | None
    instruments_added: int
    instruments_removed: int


class SnapshotDiff(Model):
    tables: list[TableDiff]
    files_changed: int


class RawSource(Model):
    path: str
    sha256_full: str | None = None
    rows_kept: int | None = None
    rows_dropped: int | None = None
    public_file: str | None = None
    added: str | None = None


class RawInfo(Model):
    cutoff_utc: str | None
    generated_at: str | None
    sources: list[RawSource]
    sha256sums_lines: int
    notes: list[str]


# --------------------------------------------------------------------------------------------- etl
class Stage(Model):
    id: str
    name: str
    module: str
    function: str
    description: str
    inputs: list[str]
    outputs: list[str]


class Edge(Model):
    from_: str = Field(alias="from")
    to: str
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class PipelineSource(Model):
    name: str
    reader: str
    table: str
    rows: int


class Pipeline(Model):
    stages: list[Stage]
    edges: list[Edge]
    sources: list[PipelineSource]


class QuarantineCount(Model):
    source: str
    reason: str
    rows: int


class QuarantineRule(Model):
    table: str
    reason: str
    text: str


class QuarantineSummary(Model):
    rows: int
    rows_salvaged: int
    by_source: list[QuarantineCount]
    rules: list[QuarantineRule]


class Gap(Model):
    instrument: str
    date: str
    kind: str
    reason: str
    source: str
    booked_to_trade_date: str | None
    notes: str | None


class Recon(Model):
    model_config = ConfigDict(extra="allow")
    snapshot_id: str | None = None
    pairs: list[dict[str, Any]]
    breaks: list[dict[str, Any]]
    unexplained: list[Any]
    silently_accepted: int
    informational: dict[str, Any]


class Build(Model):
    ts: str
    snapshot_id: str | None
    trigger: str
    wall_s: float | None
    peak_rss_gb: float | None
    source: Literal["ledger", "gate-log"]
    ref: str


# --------------------------------------------------------------------------------------------- research
class HypFiles(Model):
    card: str | None = None
    debate: str | None = None
    killed: str | None = None
    outputs: list[str] = []
    debates: list[str] = []


class HypothesisSummary(Model):
    id: str
    family: str
    title: str
    status: HypStatus
    killed_on: str | None = None
    killed_by: str | None = None
    cause_class: list[CauseClass] | None = None
    trials_spent: int
    nearest_alive: str | None = None
    files: HypFiles


class HypFields(Model):
    hypothesis_id: str | None = None
    mechanism: str | None = None
    exact_change: str | None = None
    expected_rubric_move: str | None = None
    falsification: str | None = None
    cost_version: str | None = None
    budget: str | None = None
    prior_art: str | None = None


class KLine(Model):
    id: str
    name: str
    sample: str
    statistic: Literal["t", "share", "ratio", "bp", "pct", "other"]
    value: float | None
    threshold: float | None
    direction: Literal[">=", "<="]
    verdict: Literal["PASS", "FAIL", "NA"]
    text: str
    source: str | None = None


class HypMarkdown(Model):
    card: str | None
    debate: str | None
    killed: str | None


class HypothesisDetail(HypothesisSummary):
    fields: HypFields
    kill_record: dict[str, str]
    lines: list[KLine]
    markdown: HypMarkdown
    catalog: dict[str, Any] | None = None


class HeatRow(Model):
    id: str
    family: str
    title: str
    status: str


class HeatColumn(Model):
    sample: str
    label: str | None = None


class HeatCell(Model):
    row: str
    col: str
    value: float | None
    verdict: Literal["PASS", "FAIL", "NA"]
    line_id: str | None
    text: str
    source: str | None = None


class Heatmap(Model):
    rows: list[HeatRow]
    columns: list[HeatColumn]
    cells: list[HeatCell]
    legend: str
    thresholds: dict[str, float | None] | None = None


class RankItem(Model):
    id: str
    title: str
    family: str
    k1_t: float | None
    k2_m0: float | None
    verdict: str
    gate0: str


class Ranking(Model):
    items: list[RankItem]
    banner: str


class FeatureEntry(Model):
    model_config = ConfigDict(extra="allow")
    name: str
    module: str | None = None
    function: str | None = None
    module_exists: bool


class MinBTL(Model):
    sample_years: float | None = None
    sr05: float | None = None
    sr08: float | None = None


class MLCandidate(Model):
    id: str
    model: str | None = None
    target: str | None = None
    features: list[str] | str | None = None
    minbtl: MinBTL
    status: str
    base_card: str | None = None


class MLInfo(Model):
    candidates: list[MLCandidate]
    note: str | None = None


class VolAgentBaseline(Model):
    payoff: str
    descr: str
    hold_sessions: int
    base_edge: bool
    gross_0x_best_side: str
    n_trades: int
    lines: dict[str, dict[str, float | None]]
    eras: dict[str, dict[str, float | None]] = Field(default_factory=dict)


class VolAgentRun(Model):
    status: str | None = None
    run_id: str | None = None
    code: dict[str, Any] | None = None
    versions: dict[str, Any] | None = None
    snapshot_id: str | None = None
    wall_s: dict[str, Any] | None = None
    rss: dict[str, Any] | None = None
    executor: dict[str, Any] | None = None
    configs: list[dict[str, Any]] = Field(default_factory=list)
    feature_matrix: dict[str, Any] | None = None


class VolAgentRound(Model):
    """A later vol-agent round (round 2+: fixed rule, one variable per round), e.g. VOL-ML-002 exit / rehedge."""
    id: str
    title: str
    available: bool
    label: str
    source: str
    study: str | None = None
    n_configs: int | None = None
    n_cumulative: int | None = None
    window: list[str] = Field(default_factory=list)
    cost_version: str | None = None
    impact_note: str | None = None
    blocks: dict[str, int] = Field(default_factory=dict)
    heatmap: Heatmap | None = None
    decomposition: list[dict[str, Any]] = Field(default_factory=list)
    qualify: dict[str, Any] = Field(default_factory=dict)
    rules: list[str] = Field(default_factory=list)
    g1_reproduction: dict[str, Any] | None = None
    pbo: dict[str, Any] = Field(default_factory=dict)
    minbtl: dict[str, Any] = Field(default_factory=dict)
    verdict: str | None = None
    run: dict[str, Any] | None = None


class VolAgent(Model):
    """GET /api/research/volagent: the VOL-ML-001 EXPLORATION heat map (research/2026-11-15-vol-agent/); later rounds
    (VOL-ML-002 ...) in ``rounds``."""
    available: bool
    label: str
    source: str
    n_configs_fitted: int | None = None
    n_strategy_variants: int | None = None
    window: list[str] = Field(default_factory=list)
    cost_version: str | None = None
    impact_note: str | None = None
    rules: dict[str, str | None] = Field(default_factory=dict)
    heatmap: Heatmap | None = None
    path_heatmap: Heatmap | None = None
    baselines: list[VolAgentBaseline] = Field(default_factory=list)
    pbo: dict[str, dict[str, Any]] = Field(default_factory=dict)
    dsr: dict[str, Any] = Field(default_factory=dict)
    minbtl: dict[str, Any] = Field(default_factory=dict)
    best_1x: dict[str, Any] | None = None
    worst_1x: dict[str, Any] | None = None
    qualify: dict[str, Any] = Field(default_factory=dict)
    prediction_quality: list[dict[str, Any]] = Field(default_factory=list)
    run: VolAgentRun | None = None
    rounds: list[VolAgentRound] = Field(default_factory=list)


class SweepNote(Model):
    note_id: str
    file: str
    grade: str | None
    claim: str | None
    relevance: str | None


class Sweep(Model):
    dir: str
    date: str | None
    notes: list[SweepNote]
    pool_readme: str | None


class MarkdownDoc(Model):
    path: str
    markdown: str


# --------------------------------------------------------------------------------------------- backtest
class VersionedFile(Model):
    version: str | None
    path: str
    sha256: str
    history: list[str] | None = None


class ConfigRef(Model):
    name: str
    path: str


class StrategyInfo(Model):
    name: str
    dir: str
    has_candidate: bool
    has_grid: bool
    grid_size: int
    candidate: dict[str, Any] | None
    doc: str | None = None
    default_config: str | None = None


class EngineInfo(Model):
    engine_version: str
    costs: VersionedFile
    risk: VersionedFile
    configs: list[ConfigRef]
    strategies: list[StrategyInfo]


class ConfigFile(Model):
    path: str
    yaml: str
    sha256: str


class RunStats(Model):
    model_config = ConfigDict(extra="allow")
    net_pnl: float | None = None
    gross_pnl: float | None = None
    costs_paid: float | None = None
    fees: float | None = None
    turnover: float | None = None
    n_fills: int | None = None
    n_orders: int | None = None
    n_rejected: int | None = None
    n_bars: int | None = None
    sharpe_annual: float | None = None
    max_drawdown: float | None = None


class RunSummary(Model):
    run_id: str
    strategy: str
    config_path: str
    config_hash: str | None
    snapshot_id: str | None
    seed: int
    engine_version: str | None
    state: JobState
    started_at: str | None
    finished_at: str | None
    out_dir: str
    stats: RunStats | None
    origin: Literal["ui", "seed", "import"]
    job_id: str | None = None
    wall_s: float | None = None
    error: str | None = None
    label: str = "UNVALIDATED"


class RunCreate(Model):
    strategy: str
    config_path: str
    seed: int = 1
    snapshot_id: str | None = None


class RunCreated(Model):
    run_id: str
    job_id: str


class RunDetail(RunSummary):
    summary: dict[str, Any] | None
    timing: dict[str, Any] | None
    pnl_by_instrument: dict[str, float] | None
    costs_by_instrument: dict[str, float] | None
    final_positions: dict[str, int] | None


class RunPnl(Model):
    dates: list[str]
    pnl: list[float]
    cum: list[float]
    drawdown: list[float]
    label: str = "UNVALIDATED"


class GateComponentBrief(Model):
    pass_: int = Field(alias="pass")
    total: int
    version: str | None
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class GateFile(Model):
    file: str
    ts: str
    workspace: str | None
    evaluator: str | None
    components: dict[str, GateComponentBrief]
    ledger_head_seq: int | None


class GatePoint(Model):
    ts: str
    file: str
    status: str
    elapsed_s: float | None
    peak_rss_mb: float | None
    metrics: dict[str, Any] | None


class GateItemSeries(Model):
    item: str
    points: list[GatePoint]


# --------------------------------------------------------------------------------------------- oms
class Transition(Model):
    from_: str = Field(alias="from")
    event: str
    to: str
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class RiskCheckInfo(Model):
    name: str
    description: str


class OmsModel(Model):
    states: list[str]
    transitions: list[Transition]
    terminal: list[str]
    fix_tags: dict[str, int]
    risk_checks: list[RiskCheckInfo]
    limits: dict[str, Any]
    exec_algos: list[str]
    state_names: dict[str, str] | None = None
    event_names: dict[str, str] | None = None


class ContractField(Model):
    field: str
    type: str
    description: str


class FieldList(Model):
    fields: list[str]


class OmsCandidate(Model):
    contract: list[ContractField]
    example_yaml: str
    live: dict[str, Any] | None
    deploy_gate: FieldList
    enable_ticket: FieldList
    prereg_fields: list[ContractField] | None = None


class SessionCreate(Model):
    seed: int | None = None
    venue: Literal["sim"] = "sim"
    ref_prices: dict[str, float] | None = None


class SessionCreated(Model):
    session_id: str


class PositionRow(Model):
    instrument: str
    qty: int
    avg_px: float | None


class KillState(Model):
    armed: bool
    triggered: bool


class AuditHead(Model):
    seq: int
    hash: str


class SessionInfo(Model):
    session_id: str
    created_at: str
    state: str
    n_orders: int
    n_fills: int
    positions: list[PositionRow]
    cash: float
    kill_switch: KillState
    audit_head: AuditHead
    ref_prices: dict[str, float] | None = None


class OrderCreate(Model):
    instrument: str
    side: Literal["BUY", "SELL"]
    qty: int = Field(gt=0)
    type: Literal["limit", "market"]
    limit_price: float | None = None
    tag: str | None = None


class CheckOut(Model):
    name: str
    ok: bool
    observed: Any = None
    limit: Any = None
    detail: str = ""


class RiskDecisionOut(Model):
    ok: bool
    checks: list[CheckOut]


class OrderCreated(Model):
    order_id: str
    risk_decision: RiskDecisionOut
    status: str | None = None


class CancelResult(Model):
    ok: bool
    status: str


class OkResult(Model):
    ok: bool


class AuditVerify(Model):
    ok: bool
    n: int
    head_hash: str
    first_bad_seq: int | None
    reason: str | None = None


# --------------------------------------------------------------------------------------------- pnl
class CostSplit(Model):
    half_spread: float
    impact: float
    fees: float


class RunPnlSeries(Model):
    run_id: str
    strategy: str
    dates: list[str]
    cum: list[float]
    daily: list[float]
    by_instrument: dict[str, float]
    gross: float | None
    costs: CostSplit
    turnover: float | None
    drawdown_max: float | None
    sharpe_annual: float | None


class PnlRuns(Model):
    runs: list[RunPnlSeries]
    banner: str


class JudgeD2(Model):
    cpcv_median_sharpe: float | None
    paths: list[float]


class JudgeD6(Model):
    t: float | None


class JudgeD9(Model):
    max_dd: float | None
    es975: float | None


class JudgeD10(Model):
    top5_frac: float | None
    positive_years_frac: float | None


class PnlJudge(Model):
    file: str | None = None
    D2: JudgeD2 | None = None
    D6: JudgeD6 | None = None
    D9: JudgeD9 | None = None
    D10: JudgeD10 | None = None
    raw_metrics: dict[str, Any]


# --------------------------------------------------------------------------------------------- ledger
class LedgerRecord(Model):
    seq: int
    ts: str
    kind: str
    trial_id: str
    family: str
    payload: dict[str, Any]
    prev_hash: str
    hash: str


class LedgerVerify(Model):
    ok: bool
    n: int
    head_seq: int
    head_hash: str
    first_bad_seq: int | None
    error: str | None = None
    n_trials: int | None = None
    n_scored: int | None = None


# --------------------------------------------------------------------------------------------- jobs / meta
class JobInfo(Model):
    job_id: str
    kind: Literal["backtest", "oms-sim", "etl-check"]
    state: JobState
    started_at: str | None
    finished_at: str | None
    ref: str | None
    returncode: int | None = None


class JobDetail(JobInfo):
    log_tail: list[str]
    argv: list[str] | None = None


class Health(Model):
    ok: bool
    snapshot_id: str | None
    store_root: str
    uptime_s: float
    manifest_ready: bool | None = None
