# 11 — RSI v4 落地方案：把《RSI 指南》（docs 10）落到本项目

2026-11-16 04:30 PST。人的决定：**从现在起用 docs/10（`10-RSI指南-信息指标优先与两层循环.md`）作为本项目 RSI 的标准。** 本文件是映射与建设计划；docs/10 的原则一字不改。修订记录在 `rsi/HARNESS_REVISIONS.md`（本文件对应 **H1**）。

## 0. 一句话

内层循环的单位从"策略试验（PnL，Rubric D）"改为"**预测版本（信息指标，QLIKE）**"；PnL 只在 gate 之后作为变现层再问一次（走现有 Rubric D + lockbox）。尺子、切分、接受规则、skill 都放在裁判仓（`~/quant/harness-eval-dev`，冻结靠人跑 judge_sync），agent 只能写 `rsi/versions/<id>/`。

## 1. 现状对照（哪些已有，哪些缺）

| docs/10 要求 | 已有 | 缺 / 要改 |
|---|---|---|
| 数据接口绑定截止时刻，无日期参数；扰动测试 | `Store.as_of(T)`（A3/A4 探针已冻结）；A13 延迟表 | `ctx.data`：把 `as_of` 的 T 绑死在样本截止时刻的只读视图；对它做"截止后写垃圾、返回不变"的测试 |
| 信息层主指标（QLIKE，对 HAR-RV / IV² 配对） | 无（现有尺子是 Rubric D 的净 Sharpe / DSR / PBO） | `eval/rsi/ruler.py` |
| 四个区按整周交错 + 留出标的 | 只有 lockbox（2025-07 起）和 CPCV | `eval/rsi/splits.py` + 冻结的样本列表；单指数宇宙没有留出标的（见 §2.3） |
| 版本 = 目录 + stage 链；lint；stage 缓存 | 策略模块合约（F4 合约有 MODEL_SPEC 等） | `rsi/versions/<id>/`、`eval/rsi/lint.py`、`eval/rsi/runner.py` |
| 基准 / bar / 水平参照 / 重型参考 | HAR 特征（`src/features/har.py`）、vol agent 热力图（重型参考，只读） | `eval/rsi/benchmarks.py`：HAR-RV、IV²、HAR×c、bar |
| A/A 噪声底线 | 无 | runner 的 `aa` 子命令 |
| 接受规则 identical / early / decide / rerun / gate | Rubric D 门（保留给变现层） | `eval/rsi/accept.py` |
| journal、每 8 轮审计、外层修订号 | TRIAL_LEDGER（保留；版本接受也记一条 note）、docs/knowledge 失败库 | `rsi/journal.jsonl`、`rsi/HARNESS_REVISIONS.md`、AUDIT-RSI-* 任务 |
| agent 没有 shell / 网络 | Orca worker 有 shell | H1 过渡：worker 只许写 `rsi/versions/<id>/`，runner 由协调者跑；lint 拒绝文件/进程/网络/环境变量调用 |
| 成本：同一时间一轮 | 已是（46 GB 机器，一次一个 gate） | 保持 |

## 2. 问题写死（H1）

### 2.1 时刻、标的、目标

- **截止时刻**：每个 NYSE 交易日 D 的 **20:00 ET**。此时 D 的 SPX/ES 1 分钟 bar、Cboe 指数收盘（16:30 ET）、`options_eod` 的 16:00 快照（available_ts = 次 UTC 日 00:00 = 19:00/20:00 ET）都已"已知"。
- **标的**：SPX（人的决定：宇宙 = SPX/VIX）。
- **目标 1（主）**：`rv_rth(D+1)` = D+1 常规时段 09:30–16:00 ET SPX 5 分钟对数收益平方和（1 分钟 close 重采样到 5 分钟，78 个收益），单位：日方差。
- **目标 2（副）**：`gap2(D+1)` = [ln(SPX D+1 09:30 首个 1 分钟 bar open / SPX D 16:00 收盘)]²，隔夜单独预测。
- **版本只输出** `{"h_rth": >0, "h_gap": >0}`（预测方差）。仓位、变现都不在版本里。

### 2.2 研究期与区

- **研究期**：2010-06-01 .. 2023-12-29（`options_eod` 覆盖期，IV² 基准可算）。
- **test 尾段**：2024-01-02 .. 2025-06-30，**按时间**放在最后，一次性手动跑（IV² 在这段用 VIX1D²）；跑完写 `RAN.json` 永久关闭。lockbox（2025-07-01 起）仍是人触发的最终验收，不变。
- **explore / decide / gate**：研究期的整 ISO 周按种子置换交错分配，比例 35 / 30 / 35（约 250 / 210 / 250 周）。分层：周内含 FOMC/CPI/NFP 的周、D 日 VIX 收盘高于其滚动 252 日 80 分位的周、安静周；各区内样本列表按固定比例有序排列（前缀包含），列表文件写了就不改。
- **样本 = 交易日**（版本是代码，不是 LLM 调用，所以每个区全量用，不抽样；列表仍有序以便前缀跑）。

### 2.3 记忆探测与"留出标的"

- 版本在 H1 **不得在推理时调用 LLM**（`ctx.llm` 不提供）。因此 docs/10 的"有记忆只能按时间切"不触发：预测由代码产生，模型记不住逐日结果。agent 的设计期记忆由 lint 管（代码与提示词中不得出现 2010–2025 的年份字面量；先验只引用研究期前的文献或运行时 point-in-time 统计）。
- 记忆探测仍然做并记录（`rsi/memory_probe.md`，任务 MEMORY-PROBE-001：不给工具问 claude-opus-5-5 若干周的实际 VIX/实现波动率）。任何未来允许 `ctx.llm` 的修订版必须改成按时间切（新 H 号，数据不再可比）。
**记忆探测结果（MEMORY-PROBE-001，2026-11-16 05:00，`rsi/memory_probe.md`）**：claude-opus-5-5 在无工具条件下对 16 个压力周的 VIX 收盘全部命中 ±0.05（MAE 0.03）、16/16 实现波动率方向正确、2022 FOMC 与 2023-H1 CPI 日期 14/14 全对，而它自报的置信度只有约 50——即这个模型对 2010-06..2023-12 和 2024-01..2025-06 都有近乎逐字的记忆，且它自己的"我在猜"标签不能用来发现泄漏。H1 结论不变（版本推理不调用 LLM），但追加两条规则：(i) lint 对 agent 写出的任何数字常数和日期一律要求来源注释（registry 特征、explore 上拟合的参数、或研究期前文献），否则拒；(ii) 任何允许 LLM 进入推理的修订版，只有模型训练截止之后的数据才算干净的留出样本。
- 单指数宇宙没有可留出的标的；用更大的 gate 区（35 %）和按时间的 test 尾段补偿。这是 H1 的已知弱点，写进审计问题。

## 3. 基准与参照（harness 算，版本碰不到）

| 名字 | 定义 | 作用 |
|---|---|---|
| `v001` baseline | HAR-RV：ln RV(D+1) 对 ln RV 日/周(5)/月(22) 的 OLS，扩展窗滚动拟合，仅用截止前数据，每周重估；输出 exp(·)×Bias 修正（explore 上的均值修正）| 第一个 champion；写成版本目录 |
| `IV²` | D 日 16:00 快照最近两个到期日的 ATM 隐含方差按 D+1 交易时段插值（SPX/SPXW，`options_eod`），年化→日化（/252）；2022-05 后与 VIX1D² 对照 | 市场的预测；gate 要求赢它 |
| `r-level` | HAR-RV × 常数 c，c 在 explore 上拟合 | 量"只调水平"能赢多少（偏差参照） |
| `r-bar` | w·HAR + (1−w)·IV²，w 在 explore 上拟合；D+1 为 FOMC/CPI/NFP 日乘固定 k（explore 上取整数倍） | 候选必须赢它；它赢了也不当 champion |
| 重型参考 | `research/2026-11-15-vol-agent/`（≤16 配置 XGBoost 热力图） | 不跑，只给 agent 读 |

## 4. 尺子（`eval/rsi/ruler.py`，冻结）

- `qlike(h, rv) = rv/h − ln(rv/h) − 1`；副指标：方差 MSE、Mincer–Zarnowitz（截距、斜率）、分层 QLIKE、覆盖率（有效输出比例）。
- **配对差** `d_i = QLIKE_champion,i − QLIKE_candidate,i`（> 0 为好）；标准误：Newey–West(5)（日度 RV 误差自相关；每个样本就是一天，所以"按交易日聚类"= HAC）；另给按周 block bootstrap 95 % 区间、逐周留一的 min/max、改了多少样本和方向。
- **A/A**：同一版本关缓存重跑（确定性版本差为 0；带种子的 ML 版本不为 0），每个样本量下的 se 写进 `rsi/noise.json`，每次比较打印 `差值 / A/A se`。
- **活跃度**：目标层里 ≥ 5 % 样本输出变化（identical 规则）；≥ 90 % 样本有有效输出（正、有限），否则直接失败。
- **偏差拦截**：r-level 作为参照，候选对 r-level 的差也必须 > 0 才能进 gate。

## 5. 接受规则（`eval/rsi/accept.py`，冻结）

| 规则 | 样本 | 对手 | 条件 |
|---|---|---|---|
| identical | smoke + explore | parent | 目标层 ≥ 5 % 输出变化 |
| early_elimination | explore 前 60 | parent | d/se ≥ −1.5 |
| explore | explore 全部 | parent | 有动作即可；差值不决定任何事 |
| decide | 先 200，领先再跑完 | champion | d/se ≥ 1.0 且对 r-bar、r-level 的差 > 0 |
| rerun | decide 里改了的样本 + 等量没改的，≤ 100，关缓存 | champion | 保留 ≥ 60 % 差值，≥ 60 % 样本同侧；没改部分漂移 < 2 se |
| gate | 独立 evaluator 进程（judge 用户），先 150，领先再跑完 | champion | d/se ≥ 1.0；对 baseline、r-bar、IV² 的差都 > 0 |

没有"不劣于"规则；explore 上没有门槛。

## 6. 一轮（协调者跑 runner；agent 只写版本）

1. parent = champion。2. agent（Opus worker，worktree 只许改 `rsi/versions/<id>/`）读 skill、journal 最近 8 条、parent 的 explore 分层结果、噪声底线，写 `version.json`（hypothesis、changes[{what, problem, expected_effect, how_to_check}]、expected_change{strata, share, direction}，share < 5 % 直接拒）+ `pipeline.py`。3. `python -m eval.rsi lint` / `smoke`。4. 分析检查：结构规则（连续两个纯代码版本拒）；可见性检查由一个看不到结果的 reader worker 回答"每条改动在 smoke 的中间输出里看得出来吗"。5–8. early → explore → decide → rerun（runner）。9. gate（judge 用户，独立进程，最多排 3 个）。10. journal 一条（过没过都记），TRIAL_LEDGER 记一条 `note`（版本 id、状态、规则修订号；不占 N）。每 8 轮一次 AUDIT-RSI-*（独立会话只读 journal/版本/explore+decide 逐样本/transcript，gate 只看一行；回答五个问题；只提建议）。

## 7. 代码落点

**裁判仓 `~/quant/harness-eval-dev`（agent 不可写，人 judge_sync 冻结）**
```
eval/rsi/problem.py      常量：截止 20:00 ET、目标定义、研究期、test 尾段、分层规则、split_id
eval/rsi/labels.py       rv_rth / gap2 标签（Store.as_of，5 分钟重采样）；cache 到 eval 的 scratch
eval/rsi/benchmarks.py   HAR-RV、IV²（options_eod ATM 插值 + VIX1D 对照）、r-level、r-bar
eval/rsi/splits.py       整周交错 + 分层 + 种子；zones/<split_id>/{explore,decide,gate}.json；test 尾段定义；封印
eval/rsi/ruler.py        qlike/mse/MZ、配对差 + NW(5) se、周 block bootstrap、留一、A/A
eval/rsi/accept.py       §5 的规则，纯函数，带单元测试（空改动 100 次过 ≤ 5 次的测试）
eval/rsi/api.py          ctx：data（绑定截止的 Store 视图，无日期参数）、features（registry 离线=在线）、sample、cache
eval/rsi/lint.py         AST：只许 stdlib + numpy/pandas/scipy/statsmodels/sklearn/xgboost + harness.api；禁文件/进程/网络/环境变量；禁研究期年份字面量
eval/rsi/runner.py       stage 缓存、smoke、early/explore/decide/rerun、A/A、journal 写入；只开 explore+decide
eval/rsi/gate.py         独立进程，只在 judge 用户下开 gate 区；输出一行
eval/rsi/test_zone.py    一次性：完整声明、非封印进程、RAN.json
eval/rsi/skills/         00-task 10-diagnosis 20-domain 25-lessons 30-experiments 40-harness critic
tests/test_rsi_*.py
```
**选手仓 `~/quant/quant-vol-rsi`**
```
rsi/README.md            版本写法（指向裁判仓 skills）
rsi/versions/v001/       baseline（HAR-RV）
rsi/versions/r-level/ r-bar/   参照版本（不当 champion）
rsi/journal.jsonl        runner 写
rsi/noise.json           A/A
rsi/memory_probe.md
rsi/HARNESS_REVISIONS.md H1 …
rsi/runs/                结果（大文件 gitignore）
```

## 8. 与旧循环的关系

- Rubric A/B/C 与 store/ETL/特征注册（docs/09 V1–V10）不变，继续是 infra 验收线。
- Rubric D / lockbox / TRIAL_LEDGER 的 N 核算保留给**变现层**：一个版本过 gate 后，才用它的 h 与 IV² 的差做 delta-hedged straddle（`options_eod` + costs-1.4.0）或 VX/ES 的 vol timing 试验，走原来的预注册与门。
- F2-000012（基差择时）等 PnL 优先的 panel **暂停**；它们的特征（INFRA-A-000019）照常合并，作为版本可用的 registry 特征。
  - **2026-11-21 H2（人已采纳，`rsi/HARNESS_REVISIONS.md` §H2）：本条暂停解除，H1.1 规则 8 删除；内层循环单位改为按成本后净收益打分的策略候选（Rubric D 为准），过渡规则见 §H2。本节其余文字保留为 H1 历史记录。**
- 预算：版本是代码，每轮成本 = 一个 Opus worker 会话 + runner CPU；同一时间一轮；gate 排队 ≤ 3。

## 9. 建设顺序（docs/10 §搭建顺序）与任务

| 步 | 任务 | 仓 | 交付 |
|---|---|---|---|
| 1 | JUDGE-RSI-001 | 裁判 | problem/labels/benchmarks/splits/ruler + 扰动测试 + 基准和 bar 在各区的 QLIKE 表 + A/A 协议 |
| 1 | JUDGE-RSI-002 | 裁判 | api/lint/runner/accept/gate/test_zone/journal/skills + CLI + 测试 |
| 2 | MEMORY-PROBE-001 | 选手 docs | 记忆探测记录 |
| 3 | PLAYER-RSI-001 | 选手 | rsi/ 目录、v001、r-level、r-bar（版本格式）、README、HARNESS_REVISIONS H1 |
| 3 | 协调者 | — | 合并、人 judge_sync、跑 baseline/bar/A/A，噪声底线 ≥ 预期改进则先加样本/换指标 |
| 5 | RSI-ROUND-001 … | 选手 | 一条迭代线，每轮一个版本 |
| 6 | AUDIT-RSI-001 | — | 第 8 轮后 |
