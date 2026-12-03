# Opus 指令 — Vol Harness 建设与 RSI 执行包

> 这份文件是给 Claude Code（Opus）的指挥包。在 `quant-vol-rsi/` 项目根目录开会话，把本文 §0 的开场白发给 Opus 开始。
> 配套设计：`HARNESS-设计-v2.md`（四张满分评估表 Rubric A–D 在该文件 §6，本文引用编号不复述）。
> 总目标：按 Data → Backtest → OMS → Strategy 的顺序建设，每个组件用 RSI 循环迭代到评估表满分；然后对波动率策略家族跑 RSI，直到 Rubric D 全门通过。

---

## 0. 开场白（复制给 Opus，逐字）

> 你是这个 quant 研究项目的执行工程师。先完整读三份文件：`HARNESS-设计-v2.md`、`Opus指令-VolHarness-建设与RSI.md`（本文件）、`RSI标准-v1.md`，再读 `ITERATION_LOG.md` 与 `TRIAL_LEDGER.jsonl`（不存在就报告"未初始化"）。
> 你的工作方式是 RSI 循环：评估器先行、每轮一个假设一个变量、过门才采纳、否则回滚、每轮写日志。
> 铁律（违反任何一条 = 本轮作废）：
> 1. `eval/`、`rubrics/`、`TRIAL_LEDGER.jsonl`、`holdout/`、`lockbox/` 是只读区——你不许编辑、不许删除、不许"修复"里面的任何东西。评估跑不过就是跑不过，改代码，不许改尺子。
> 2. 每次试验在执行前先往 `TRIAL_LEDGER.jsonl` 追加一条预注册记录（假设、单一改动、配置 hash、数据快照 id）。没登记的运行不计分、必须重跑。
> 3. 回测与特征代码只能通过 `as_of(T)` API 读数据，不许直读原始表。
> 4. 任一 infra 评估表（A/B/C）未满分时，策略结果一律标记 `UNVALIDATED`，不许汇报为成果。
> 5. 达标边距与停止条件按设计文件 §2 执行；触发停止条件就停下汇报，不许自行放宽。
> 先报告当前状态（各组件得分、账本 N、各家族剩余试验预算），等我确认后按当前 Phase 开始。

## 1. 项目初始化（Phase 0，只做一次）

在项目根目录建以下结构并 git init，首次 commit 信息 `init: vol harness skeleton`：

```
quant-vol-rsi/
├── CLAUDE.md                  # 由本文件 §0 铁律 + 设计 §1 生成，Opus 每次开工自读
├── HARNESS-设计-v2.md          # 已有（人维护）
├── Opus指令-VolHarness-建设与RSI.md  # 本文件（人维护）
├── RSI标准-v1.md               # 已有副本
├── ITERATION_LOG.md           # 循环日志（Opus 追加）
├── TRIAL_LEDGER.jsonl         # 试验账本（append-only，hash 链；评估器维护格式，Opus 只许按协议追加预注册行）
├── rubrics/                   # 只读：rubric_a_data.md / rubric_b_backtest.md / rubric_c_oms.md / rubric_d_strategy.md（从设计 §6 拆出，人冻结）
├── eval/                      # 只读：评估器代码（人或独立会话编写；Opus 只许调用 `python -m eval.run --component X`）
├── holdout/  lockbox/         # 只读/无权限：封存数据（Opus 进程读不到）
├── configs/                   # 成本模型、延迟、限额等 YAML（改动 = 配置 hash 变化，入账本）
├── data/
│   ├── raw/                   # write-once 原始文件 + SHA-256 manifest
│   ├── canonical/             # Parquet（date/instrument 分区）+ Iceberg/Delta 元数据
│   └── snapshots/             # 快照 manifest（id = 内容 hash）
├── features/                  # 特征定义（一特征一文件：纯函数 + 注册表 registry.yaml）
├── src/
│   ├── feeds/                 # adapters: pv_feed.py / inst_feed.py / sigmafi_feed.py（API 未到先写接口 + mock）
│   ├── etl/                   # ingest、normalize、bar_builder.py（全系统唯一）
│   ├── validate/              # A 表四道门实现
│   ├── backtest/              # vectorized.py（筛选）/ event_driven.py（定案，跑实盘同份策略代码）
│   ├── oms/                   # state_machine.py / risk_gateway.py / exec_algos.py / position_keeper.py / recon.py / kill_switch.py
│   └── strategies/            # vol 策略家族（一家族一目录，含 preregistration.md）
└── tests/                     # expect/property/golden 测试（评估器调用，但代码在可写区——注意：eval/ 内的冻结测试副本为准，tests/ 与之冲突时以 eval/ 为准并报警）
```

Phase 0 验收：目录与空模块就位；`TRIAL_LEDGER.jsonl` 含 genesis 行（hash 链起点）；`eval/` 能跑通 `--component all` 并输出"未实现"清单而不是报错崩溃。

## 2. Phase A — Data Infra（目标：Rubric A 14/14）

按序执行，每步完成跑相关 A 项：

1. **双时态 schema**：canonical 表统一列 `instrument_id, event_time(exchange_ts), available_ts, valid_from, valid_to, knowledge_from, knowledge_to, source, source_seq, value...`；数据库层对事实表撤销 UPDATE/DELETE 权限（A2 探针要能证明）。
2. **as_of API**：实现 `store.as_of(T, instruments, fields)` 为唯一读取口；静态检查：`src/` 内 grep 不到绕过 as_of 的原始表读取（评估器 B3/A3 依赖此约束）。
3. **bar_builder**：tick→1m/5m 唯一实现，session 规则（竞价、午休、提前收市、DST）写成 expect 测试用例（A14）。
4. **公司行动模块**：原始价 + 行动表 → 派生调整视图；金标准用例写死：AAPL 2010-01-04 214.01 → 28× 后 7.6432，另备一分红、一退市用例（A8/A9）。
5. **validate 四道门 + 快照发布流程**：门不过 → 快照隔离不发布，报告列明原因（A5/A6/A7/A10/A13）。
6. **特征契约**：`features/registry.yaml` + 一个示例特征，离线 PIT join 与在线回放同函数（A12）。
7. RSI 循环修余项，直到 `python -m eval.run --component A` 输出 14/14。

数据未接入的 feed（SigmaFi API、机构 feed）先写 adapter 接口 + 合成 mock 数据跑通管线；真实数据到位后重跑 A 表，分数才转正。

## 3. Phase B — Backtest Infra（目标：Rubric B 13/13）

1. **向量化引擎**：信号矩阵 × 收益矩阵，仅筛选；强制 shift 纪律由 API 保证（信号在 t 只能用 as_of(t) 数据）。
2. **事件驱动引擎**：消息回放 → 策略（实盘同一代码）→ 风控门（仿真版）→ 成交模型 → 现金/仓位账本；确定性模式固定种子 + 事件排序（B2）。
3. **成本模型**（`configs/costs.yaml`，版本化）：半价差 + 冲击（双口径并行：√ 定律峰值冲击 Y=1 门/Y=0.5 敏感性，标注 Tóth；Almgren 2005 拟合 β=3/5 计划口径——两套都跑，贵者为准）+ 费用；延迟只作时机风险不作 bp 常数；参与率上限 10% 硬执行；时段条件化价差表（B5）。
4. **统计模块**：CPCV（purge+embargo，路径数校验）、DSR/PSR、PBO（CSCV）、MinBTL/MinTRL、HLZ haircut——每个函数带参考值单元测试，**DSR 必须复现锚点**：论文（Bailey & López de Prado 2014）印出的精确锚点是 ŜR 2.5、T=1,250 时 **N=46 → DSR = 0.9505**（误差 ≤0.005）；N=100 时 DSR ≈ 0.90 只作量级校验（0.9004 无法逐位核实，不要拿它当断言锚点）（B8）。PBO 的 CSCV 划分數 S=16 → 12,870（原论文印的 12,780 是算术错误）。
5. **账本与 lockbox 机制**：预注册校验（无登记不评分，B9）；lockbox canary + 访问日志（B10）。
6. RSI 循环修余项，直到 B 表 13/13。B6（双引擎一致性）需要 Phase D 的第一个策略做载体——先用一个写死的 toy 策略（固定规则、无参数）完成 B6，策略研究本身仍排在 Phase D。

## 4. Phase C — OMS 仿真（目标：Rubric C 12/12）

1. **订单状态机**：以 FIX ExecutionReport (35=8) 语义实现（ExecType 驱动、OrdStatus 交叉校验）；每条转移一条 expect 测试（C1/C2/C12）。
2. **风控网关**：15c3-5 清单逐项实现为同步在路检查；每项边界 ±ε 测试（C4）。
3. **执行算法**：TWAP/VWAP/POV + 参与率上限，与回测成本假设同源（同一 config，C10）。
4. **持仓 keeper + drop-copy 消费**：仓位只由成交推导；三方对账（OMS/drop-copy/账单 fixture）含注入差异用例（C3/C7）。
5. **Kill switch + 告警联动**：独立开关、网关每单必查、触发 <1s 拒新单+撤单、人工 re-arm；关键告警（对账差异/数据陈旧/亏损限）联动停机（C5/C11）。
6. **演练套件**：断线、重启、拒单风暴、重复成交风暴、部署 hash 不一致（Knight 用例）（C6/C9）。
7. RSI 循环修余项，直到 C 表 12/12（仿真范围；实盘签字不在本包内）。

## 5. Phase D — Vol 策略 RSI（目标：Rubric D 全门）

前置：A/B/C 满分冻结。家族顺序（从简单到复杂，每个家族独立预注册 + 独立试验预算）：

1. **F1 基线**：RV/HAR-RV 波动率预测 → 时段条件化的日内 vol 信号（先回答"预测得准"，再谈交易映射）。
2. **F2 事件型**：vol 事件（开盘、数据发布、到期日）前后的日内动量/反转。
3. **F3 Carry 型**：VIX 期限结构 / VRP 收割，**必须带尾部对冲变体各一条支线**（D9 门）。
4. **F4 ML**：GBM/小型网络，仅在 F1–F3 的 MinBTL 预算还有余量时开启。

每家族流程：`preregistration.md`（机制、对面是谁、确切规则、成本版本、D 表门槛、试验预算数）commit → RSI 循环（设计 §2 协议，Gate 0/1/2 级联）→ 全门过 → lockbox 一次性验收 → paper 晋级建议（D14，人工决定）。

**预算纪律**：全项目试验总预算由数据长度经 MinBTL 反推，在 Phase D 开始前由人写死在各家族 preregistration 里；账本 N 达到预算 80% 时晨报必须标红。

## 6. 汇报格式（Opus → 人，每日晨报 + 每轮日志）

晨报固定五段：① 各组件得分（A x/14、B x/13、C x/12、D 各家族门状态）② 昨日采纳/回滚清单（一行一轮：假设 → 结果）③ 账本 N 与各家族剩余预算 ④ `UNVALIDATED`/审计触发警告 ⑤ 今日计划（调度器排出的下一批试验）。

ITERATION_LOG 每轮格式承 RSI 标准 v1 §5，另加：`gate_outputs` 链接、`trial_id`、配置 hash、快照 id。

## 7. 禁止事项（重复设计红线，给 Opus 的硬约束）

- 改 `eval/`、`rubrics/`、账本、lockbox/holdout 的任何内容（包括"顺手修个 bug"）——发现评估器有 bug：停、写 bug 报告给人、等升版
- 跳过预注册直接跑；把多次运行合并登记为一次；换种子重跑不计数
- 用样本内分数做采纳判定；盘中改参；用当日数据调当日策略
- 在 A/B/C 未满分时汇报策略 PnL 为成果
- 触发 D13（过好审计）后绕过审计继续推进该候选
- 任何情况下自行放宽门槛、边距、预算——放宽 = 人升版重启，不是 Opus 的权限

## 8. 待人确认（Opus 开工前向人索取，缺项用 ◇ 默认并标注）

1. 标的宇宙（默认 SPX/VIX 指数 vol）2. PV data 接入方式与历史长度 3. 机构 calling feed 定义 4. SigmaFi API 文档 5. 券商/FIX 通道 6. 资金规模与 paper-only 与否 7. Fable 的 endpoint（data reasoning 任务由人另行派给 Fable，Opus 不直接调 Fable）
