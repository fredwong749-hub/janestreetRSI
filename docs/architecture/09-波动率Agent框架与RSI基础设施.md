# 09 — 波动率 Agent 框架与 RSI 基础设施（2026-11-15，协调者起草）

> 用户指令（2026-11-15）："记得这个 RSI 除了做 PnL 赚钱外，这一套 harness 波动率系统也是需要你去建立一个 framework 和 infra 进行 RSI 的。"
> 本文件承接 03（RSI 循环协议 v2）、04（Phase D：Vol 策略 RSI）、07/08（多智能体与 Orca 落地）。它把"波动率 agent"定成**可递归改进的框架**：每一轮不只产出一个模型的 PnL，还产出能被下一轮复用的构件（特征、目标、payoff、评估、知识库条目、裁判检查）。PnL 是这个框架的输出之一，不是唯一交付物。

## 1. 两个交付物，一条循环

| 交付物 | 内容 | 验收 |
|---|---|---|
| **PnL（Phase D 目标）** | 一个通过 Rubric D 全门、lockbox 验收的波动率策略 | 账本 adopt + 冻结裁判 D 14/14 |
| **框架与 infra（本文件）** | 波动率 agent 的分层基础设施：特征库 → 目标 → payoff → 模型注册 → 评估协议 → 账本记账 → 知识库 → 仪表盘，每层有接口、测试、裁判检查 | §5 的"框架满分"清单逐项 PASS，且每轮 RSI 都能在**不改框架代码**的情况下新增一个模型/特征/payoff |

RSI 循环（03 §2）在这里的形态：**评估器先行**（F4 合约 + A12 特征检查已在裁判侧）→ 每轮一个变量（一个新特征族 / 一个新 payoff / 一个新模型规格）→ 过门才采纳（探索层：CPCV OOS + PBO/DSR 线；正式层：Rubric D）→ 否则进失败库 → 每轮写账本与目录。

## 2. 分层（自下而上）

```
L0 数据      ~/quant/data/raw（只读，PROVENANCE/SHA256SUMS/CUTOFF）→ ETL → data/canonical（Store.as_of 唯一入口）
L1 特征库    src/volagent/features.py（纯函数，按 available_ts 可见）→ features/registry.yaml（A12 注册，PIT 可探测）
L2 目标      src/volagent/targets.py（RV 前瞻 vs IV、方差溢价、|r| 分桶…）每个目标声明它对应的 payoff 与已死卡条款
L3 Payoff    src/volagent/payoffs.py（期权 payoff，EOD 报价两边成交，costs-1.4.0；无 sqrt 冲击则声明）
L4 模型注册  src/volagent/configs.yaml（manifest 优先；每个配置 = F4 合约的 MODEL_SPEC：kind/library==ver/hyperparams/target/seed）
L5 评估协议  CPCV（src/backtest/stats/cpcv.py，6 组 k=2 禁区 5 日）→ OOS 净 Sharpe 0×/1×/2× → PBO（CSCV）→ DSR → MinBTL
L6 记账      探索层：research/<date>-vol-agent/manifest.json + heatmap.json（n_configs_fitted 精确）；正式层：账本 prereg（F4 四字段）→ gate → adopt/rollback
L7 知识库    research/2026-11-15-vol-models/CATALOG.md + MODEL-MAP.md（模型目录，含可计算性与条款映射）；docs/knowledge/F4/（卡片、辩论、失败库）
L8 展示      dashboard /research → Vol agent 标签（热力图、基线、PBO/DSR/MinBTL、EXPLORATION 横幅）
L9 裁判      eval/checks/f4_ml.py（静态/确定性/PIT 拟合/再播种/冻结模型探针）、A12（特征离线=在线）、B3（无直读）；rubrics 不动
```

硬规则（继承 03 §0.3 / 07 §0.3）：L9 只读；L0 只读；L1–L8 由 worker 在 worktree 内改，协调者合并；每个 L4 配置的拟合都计入 N（F4 合约 §3）。

## 3. Agent 编制（Orca worker，07 §2 的子集）

| 角色 | 任务族 | 输入 | 输出 | 现状（2026-11-15） |
|---|---|---|---|---|
| Vol Researcher | VOL-RESEARCH-* | 文献、store 表清单、失败库 | CATALOG / MODEL-MAP / R-笔记、推荐特征与目标 | VOL-RESEARCH-001 运行中 |
| Vol Modeler | VOL-ML-* | MODEL-MAP、configs.yaml（≤16） | src/volagent、manifest、heatmap、summary | VOL-ML-001 运行中 |
| Vol Critic（panel R2） | RSI-PANEL-* | 热力图、候选规格 | 预注册前的杀线、PBO/DSR 复核、重复提案判定 | 由 F4 面板承担 |
| Vol Infra | INFRA-A/INFRA-B | 特征注册、VIXO 工具类、成本类别 | registry 条目、引擎合约、costs 版本 | 排队：特征注册；VIXO（见 F3-000012） |
| 协调者 | 本会话 | 以上全部 | 合并、账本、派发下一轮、晨报 | — |

## 4. 一轮 RSI 的标准流程（波动率 agent 版）

1. **目录刷新**（Researcher，免费）：新模型/新文献进 CATALOG；MODEL-MAP 标注"可计算/需数据/已死条款"。
2. **预算核算**（协调者）：读账本 N 与 MinBTL（14 年 EOD 窗口 SR 0.5 ≈ 18；5.5 年期权窗口 ≈ 4）；本轮允许的拟合配置数 = min(16, 剩余预算)。
3. **探索层**（Modeler）：configs.yaml 先提交（manifest 优先），再拟合；CPCV OOS、PBO、DSR；热力图入仪表盘；每个 payoff 先报无模型的 0× 毛线（F1-000003 条款）。
4. **面板裁决**（Critic/Lead）：热力图不是裁决；按预注册杀线决定是否把**一个**规格送审；重复提案记账。
5. **正式层**：INFRA-A 注册特征 → CANDIDATE.yaml（family F4_ml，fits_in_sample true）→ 账本 prereg（model_spec、n_configs_fitted、seeds、features）→ 冻结裁判 D → adopt / rollback。
6. **回写**：失败库条目（do_not_retry_unless）、CATALOG 的"已试过"标记、MODEL-MAP 更新、仪表盘热力图加裁决列；晨报。

每轮只改一个变量：新特征族 **或** 新 payoff **或** 新模型规格，不许同时换三样（03 §2）。

## 5. "框架满分"清单（infra 的验收线，与 PnL 无关）

| # | 检查 | 实现位置 | 状态 |
|---|---|---|---|
| V1 | 特征库每个函数：纯函数、available_at_rule、单元测试、离线=在线（A12 探针） | src/features/{realised,har,implied}.py（src/volagent 从此导入）+ features/registry.yaml | INFRA-A-000017：catalog.yaml 的 12 个 L1 特征 + rv_1010_1d/5d/22d 全部注册（18 个条目），A12 门见 docs/audits/gates/2026-11-16_INFRA-A-000017_A_frozen-a1d9757.*；INFRA-A-000019：F2-BASIS-FULL / F4 的 4 个特征 es_basis_full_bpw、es_calspread_minus_r_bpw、es_basis_full_bpw_chg4（src/features/basis.py）与 xasset_iv_gap（src/features/xasset.py），owner f2-basis，共 22 个条目；K0 事实见 docs/infra/features.md，A12 门见 docs/audits/gates/2026-11-16_INFRA-A-000019_A_frozen-a1d9757.*；INFRA-A-000020：T1 的信号特征 vx_fwdvar_dev_front / vx_fwdvar_dev_second（src/features/fwdvar.py：VX 结算价 − 100·√(SPX 期权隐含 [T_n, T_n+30d] 远期方差)，owner f5-relative-value，共 24 个条目；对账：strip 复现 VIX 收盘 median 0.4 % / p90 1.9 %；裁定与 K0 事实见 docs/infra/features.md，dev 裁判 A 门见 docs/audits/gates/2026-11-21_INFRA-A-000020_A_dev-*.*） |
| V2 | 目标/ payoff 声明对应的已死卡条款，且 payoff 的 0× 毛线先于模型报告 | targets.py / payoffs.py / summary.md | VOL-ML-001 |
| V3 | 配置清单先于拟合提交；运行器拒绝 > 16 个配置；manifest 记录每次拟合（库版本、种子、快照、code sha） | grid.py + configs.yaml + 测试 | VOL-ML-001 |
| V4 | 两次运行字节级一致（种子、线程数固定） | 测试 | VOL-ML-001 |
| V5 | 评估只用 CPCV OOS；PBO/DSR/MinBTL 随热力图一起输出 | grid.py | VOL-ML-001 |
| V6 | 热力图与清单进仪表盘，带 EXPLORATION 横幅与 N 计数 | dashboard /research Vol agent 标签 | VOL-ML-001 |
| V7 | 目录（CATALOG/MODEL-MAP）覆盖全部模型家族并映射到 store 与失败库 | research/2026-11-15-vol-models/ | VOL-RESEARCH-001 |
| V8 | 正式规格满足 F4 合约（MODEL_SPEC/FEATURES/FIT/MODEL_BYTES/STRATEGY、无加载器、PIT 拟合探针） | src/strategies/f4_scaffold/（脚手架，toy 经济学）→ 真 F4 卡照抄 | INFRA-D-000002：dev 裁判 D 上 F4 五项探针（static / determinism / PIT 5 折 / re-seed / frozen）全过（docs/infra/f4_scaffold.md）；真卡的 prereg 必须一开始就带四个 F4 字段 |
| V9 | 账本：探索不占槽但有 note；预注册四字段齐全；N 核算与 MinBTL 一致 | eval.ledger（只读）/ 协调者 | 持续 |
| V10 | 每轮回写失败库与目录（RSI 的"记忆"） | docs/knowledge/F4/、CATALOG | 从第一轮起 |

全部 PASS 即"框架 1.0"；之后每轮 RSI 只允许通过 L1–L4 的**新增条目**扩展，不改框架代码（改框架代码 = INFRA 任务，走 B 表/测试门）。

## 6. 与现有家族的关系

- F1（HAR 预测已验证、映射已死）：其预测器作为 L1 特征进入框架，不再作为独立策略。
- F3（方差溢价、事件、周末等 15 张死卡）：它们的 payoff 构造与条款是 L3 的起点和边界；框架不得重开已死条款。
- F4：框架的正式输出口；家族预算 15 个计分试验（08 §4），每个预注册按 max(n_configs, n_configs_fitted) 计。

## 7. 近期 infra 排期（协调者维护，TASKS.md 为准）

1. VOL-RESEARCH-001 / VOL-ML-001 交付 → 合并 → 仪表盘重建。
2. INFRA-A：把 volagent 特征注册进 features/registry.yaml（A12 探针通过）；DATA-SCOUT-001 的 INGEST-PLAN 按来源派 INFRA-A（利率优先）。
3. INFRA-A/B：VIXO 可交易工具类（VRO 结算、报价成交；成本类别已在 costs-1.4.0）。
4. 第一张 F4 卡（若热力图有候选）：RSI-PANEL → prereg → 冻结 D 门检（需 rubrics v2.2 冻结完成）。
5. 框架 1.0 验收（§5 全 PASS）→ 账本 note + 晨报。
