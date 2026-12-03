# 评估表签字版 v2.1（待冻结）

生成自 `harness-eval/rubrics/*.yaml`（裁判仓 HEAD b3b47dd 之后的 dev 版本）。签字后：YAML 的 `version: 2.1-draft` 改为 `2.1`，`judge_sync.sh rubrics-v2.1` 冻结并打 tag。此后任何改动 = 升版 + 该组件 RSI 循环重启。

图例：◇ 按 SPX/VIX、小资金、paper-only 假设设的默认阈值，签字即确认；◆ 有出处（论文公式或行业文档）；【改】相对设计 v2 §6 有改动。


## Rubric A — Data Infra（14 项，全过 = 满分）

选手必须提供的接口：

- `store`：src/data/store.py: Store.as_of(T, instruments, fields) -> table; Store.snapshots() -> [snapshot_id]
- `bar_builder`：src/etl/bar_builder.py: build_bars(ticks, freq, session_rules) -> bars（全系统唯一）
- `features`：features/registry.yaml + 每特征纯函数 f(events_as_of_T)

| # | 检查 | 门槛 | 参数 | 备注 |
|---|---|---|---|---|
| A1 | schema 契约（列/类型/时区/日历） | 0 不符 | required_columns=['instrument_id', 'event_time', 'available_ts', 'valid_from', 'valid_to', 'knowledge_from', 'knowledge_to', 'source', 'source_seq'], tz=UTC |  |
| A2 | 双时态结构 + append-only 探针（UPDATE/DELETE 事实被拒） | 0 例外 |  |  |
| A3 | PIT 随机探针 as-of join | ≥10,000 个 (标的, T) 探针中 knowledge_time > T 的行 = 0 | n_probes=10000, seed=20261110 |  |
| A4 | 未来扰动测试：篡改 T 之后全部数据，as-of-T 数据集逐字节一致 | 逐字节一致 |  |  |
| A5 | 完整性：bar 数 vs 交易所日历期望 | 缺失 ≤0.1%；流动性宇宙 0 无解释缺日 | max_missing_frac=0.001 |  |
| A6 | OHLC 不变量（low≤min(o,c)≤max(o,c)≤high、价>0、量≥0、ask≥bid） | 规范表 0 违反 |  |  |
| A7 | 去重 + 每分区 event_time 单调 | 0 重复 0 乱序 |  |  |
| A8 | 期货金标准：VX 到期日历与 Cboe SOQ 对照；连续合约拼接（unadjusted/absolute/ratio）手算对照；ES 季度 roll 日历 | 全部精确到 1e-6；到期日 100% 匹配 |  | 【改】股票拆股金标准 → 期货到期/SOQ/连续合约金标准 |
| A9 | 合约宇宙 PIT 测试：as-of-T 宇宙含 T 时挂牌、之后到期的全部合约；已到期合约带终局结算记录 | 冻结样本 100% 在册 |  | 【改】退市幸存者 → 合约宇宙 PIT |
| A10 | 双源对账（收盘/成交量 vs 第二来源） | 超差 100% 列单，0 静默接受，未解释差异阻断快照发布 | sources={'primary': 'databento', 'secondary': 'hf_firstrate_style'} |  |
| A11 | 快照可复现：从 raw + 代码重建，manifest hash 一致；被引用快照打 retention pin | manifest hash 一致 |  |  |
| A12 | 特征线上线下一致性（同一定义回放） | ≥10,000 采样精确相等 | n_samples=10000, seed=20261110 |  |
| A13 | 每个快照带 available−event 延迟分布；无 available_ts 的源标 ASSUMED 并文档化 | 100% 来源有记录（REAL 或 ASSUMED），回测读该延迟 |  | 【改】允许 ASSUMED 延迟标注 |
| A14 | 数据模块覆盖率 + bar 构建器 expect 测试（session 边界/DST/提前收市/VX 结算日） | 覆盖 ≥90%；命名用例全过 | min_coverage=0.9 | 【改】增加 VX 结算日用例 |

## Rubric B — Backtest Infra（13 项，全过 = 满分）

选手必须提供的接口：

- `vectorized`：src/backtest/vectorized.py: screen(signals, returns, costs) -> stats（仅筛选）
- `event_driven`：src/backtest/event_driven.py: run(strategy, snapshot_id, config, seed) -> Result（定案；实盘同份策略代码）
- `costs`：configs/costs.yaml 版本化；公式冻结：半价差 + 冲击(√定律 Y∈{1,0.5} 标注 Tóth ‖ Almgren 2005 β=3/5) + 费用；延迟=时机风险非 bp
- `toy_strategy`：src/strategies/toy_fixed/：写死规则、无参数，供 B1/B6 用

| # | 检查 | 门槛 | 参数 | 备注 |
|---|---|---|---|---|
| B1 | 已知答案测试（买入持有复现、手算 PnL toy 序列、零信号=只有成本） | 确定性模式精确到 1e-8 | atol=1e-08 |  |
| B2 | 确定性：同 run_id 跑两次 + 重启后回放 | 成交/PnL bit 级一致 |  |  |
| B3 | 结构性防前视：策略 API 只给 as-of 数据；T 后扰动不改 ≤T 的订单 | 0 订单变化；src/ 内 grep 不到绕过 as_of 的原始表读取 |  |  |
| B4 | 成交真实性故障注入（信号 bar 成交、零延迟、期权 mid 价） | 引擎从不产生此类成交 |  |  |
| B5 | 成本模型：分解齐全 + 参与率上限执行 + 时段条件化 | 成本=0 仅限显式 FRICTIONLESS 标记；>10% ADV 成交 100% 被拒/拆；双口径（√定律 Y=1 与 Almgren β=3/5）都出 | participation_cap=0.1, impact_models=['sqrt_toth_Y1', 'sqrt_toth_Y05', 'almgren2005'] |  |
| B6 | 向量化 vs 事件驱动一致性（晋级策略双跑；Phase B 用 toy 策略） | 偏差 PnL ≤5%、Sharpe ≤0.1 ◇ | pnl_rel_tol=0.05, sharpe_abs_tol=0.1 |  |
| B7 | CPCV 实现测试（对抗性重叠标签 fixture） | 0 泄露样本；路径数 = C(N,k)·k/N（N=6,k=2 → 15 划分、5 路径） | n_groups=6, k=2 |  |
| B8 | DSR/PBO 参考值测试 | DSR 锚点 N=46 → 0.9505（误差 ≤0.005）、N=100 ≈ 0.90；S=16 → 12,870 划分；纯噪声 PBO ∈ [0.4, 0.6] | dsr_atol=0.005, cscv_blocks=16, cscv_combinations=12870, noise_pbo_range=[0.4, 0.6] |  |
| B9 | 试验账本完整性（hash 链、评估器独立重算 N、无预注册不评分） | 0 缺口；链头镜像一致 |  |  |
| B10 | Lockbox 隔离（judge 专属权限、canary、每候选最多评估 1 次） | 选手用户 0 次成功读取；访问尝试有记录 |  |  |
| B11 | 场景测试（VX roll/到期结算 SOQ、ES 季度 roll、竞价、停牌、提前收市） | 全部与手算结果一致 |  | 【改】场景集改为 VX/ES 期货 |
| B12 | 性能预算：1 年 1 分钟数据单标的事件驱动回测 | ≤10 分钟（参考机）◇ | max_seconds=600 |  |
| B13 | 引擎覆盖率 + 账目守恒 property 测试（Σ成交=Δ仓位、PnL=现金Δ−费用） | 覆盖 ≥90%；随机运行 100% 守恒 | min_coverage=0.9 |  |

## Rubric C — OMS (simulation)（12 项，全过 = 满分）

选手必须提供的接口：

- `state_machine`：src/oms/state_machine.py: FIX ExecutionReport(35=8) 语义，ExecType(150) 驱动、OrdStatus(39) 交叉校验
- `risk_gateway`：src/oms/risk_gateway.py: 同步在路，15c3-5 清单（单笔量/名义额、价格带、成交后仓位、速率、限制名单、资本占用、日亏损限）
- `exec_algos`：src/oms/exec_algos.py: TWAP/VWAP/POV，参与率上限与 configs/costs.yaml 同源
- `position_keeper`：src/oms/position_keeper.py: 仓位只由成交推导
- `recon`：src/oms/recon.py: OMS vs drop-copy vs 账单 fixture 三方对账
- `kill_switch`：src/oms/kill_switch.py: 独立进程，人工 re-arm

| # | 检查 | 门槛 | 参数 | 备注 |
|---|---|---|---|---|
| C1 | 状态机 property 测试（随机合法/非法 ExecReport 序列） | 不变量 100% 成立，0 非法转移被应用 |  |  |
| C2 | CumQty+LeavesQty=OrderQty、CumQty 单调（G/H 更正除外）、AvgPx 加权一致 | 全部 fuzz 运行 0 违反 |  |  |
| C3 | 幂等回放（重复 ExecID、重发、全日志回放、drop-copy 重建） | 终局仓位/现金完全一致，0 双重成交 |  |  |
| C4 | 风控网关边界测试（15c3-5 各项在边界 ±ε） | 内侧过、外侧拒 100%；架构测试 0 绕过路径 |  |  |
| C5 | Kill switch 演练（计时、留痕） | 拒新单+撤单 <1 秒（仿真）◇；自动 re-arm 必须失败 | max_seconds=1.0 |  |
| C6 | 断线恢复演练（连接中断、OMS 重启、拒单风暴、重复成交风暴） | 未知订单先查状态再处理 100%；0 丢单/双单 |  |  |
| C7 | 三方对账测试（注入 bust/更正/差异） | 注入差异 100% 被列单并阻断日终签字；0 未检出 |  |  |
| C8 | 审计链（命令/回报/风控决定含限额值/kill 动作，hash 链） | 任一订单可全还原；链校验 100% |  |  |
| C9 | 部署一致性（Knight 测试：注入节点 hash 不一致/死代码路径） | 不一致则交易无法 enable，100% 注入例 |  |  |
| C10 | 执行算法一致性（TWAP/VWAP/POV vs fixture；参与率上限 = 回测假设） | 偏差在容差内；上限从不突破 |  |  |
| C11 | 告警联动停机（对账差异/数据陈旧/亏损限触发） | 注入关键告警 100% 停新单 |  |  |
| C12 | OMS 核心覆盖率 + 每条 OrdStatus 转移 expect 测试 | 状态机+网关分支覆盖 ≥95% | min_coverage=0.95 |  |

## Rubric D — Vol Strategy Research（14 项，全过 = 满分）

家族顺序：F1_har_rv_baseline, F2_event, F3_carry_vx, F4_ml

| # | 检查 | 门槛 | 参数 | 备注 |
|---|---|---|---|---|
| D1 | 预注册在首次运行前 commit（机制、对面是谁、确切规则、成本版本、门槛、试验预算） | 预注册时间戳 < 该家族首条账本记录；账本 prereg 必填项齐全 |  |  |
| D2 | 净 Sharpe（事件驱动、全成本、时段条件化、贵口径成本） | CPCV 中位路径 ≥0.5 ◇（PLAN v1 由 0.8 下调）；2× 成本 ≥0.3；3× 成本 >0 | median_min=0.5, cost2x_min=0.3, cost3x_min=0.0 | 【改】0.8 → 0.5 |
| D3 | DSR（真实账本 N，相关性调整） | ≥0.95 ◆ | min_dsr=0.95 |  |
| D4 | PBO（CSCV, S=16） | ≤0.05 过（作者惯例）；0.05–0.10 需 DSR≥0.97 + lockbox 过；>0.10 毙 | pass_max=0.05, conditional_max=0.1, conditional_min_dsr=0.97 |  |
| D5 | CPCV 分布 | ≥80% 路径净 Sharpe >0 ◇；最差路径 > −0.5 ◇；报完整分布 | min_positive_frac=0.8, worst_path_min=-0.5 |  |
| D6 | HLZ 削减 | t ≥3.0 ◆；haircut 后 Sharpe >0 并报告削减比例（削 >60% 标记 research-only） | min_t=3.0, research_only_haircut=0.6 |  |
| D7 | MinBTL/MinTRL | 回测长度 ≥ MinBTL(N, SR) 且 ≥ MinTRL ◆（N = 账本相关性调整后独立试验数） |  |  |
| D8 | Lockbox 一次性验收（2025-07-01 起封存） | 净 Sharpe ≥0.5 ◇ 且 PnL >0，并报告该窗口 Sharpe 标准误；看后不许改参；失败家族退役 | min_sharpe=0.5, lockbox_start=2025-07-01 | 【改】0.7 → 0.5，并报告标准误 |
| D9 | 尾部（卖 vol 感知） | 10% 波动目标下最大回撤 ≤15% ◇；1 日 ES97.5 受控或明示对冲；偏度必报，裸卖 vol 偏度 <−2 必须有尾部对冲 | vol_target=0.1, max_drawdown=0.15, skew_hedge_trigger=-2.0 |  |
| D10 | PnL 集中度与 regime | 前 5 天 PnL ≤ 总 PnL 的 25% ◇；≥60% 年份为正 ◇；分 regime 表必备 | top5_max_frac=0.25, min_positive_years_frac=0.6 |  |
| D11 | 容量曲线 | 0.25×–4× 曲线必备；拟用规模 ≤ Sharpe 减半规模；参与率在上限内 |  |  |
| D12 | PnL 分解对账（vol 交易） | 隐含支付 − 实现收割 − 对冲成本 − 价差/费用 = 净 PnL，残差 ≤ 毛 PnL 的 1% ◇ | max_residual_frac=0.01 |  |
| D13 | 过好审计触发（日均 ≥0.4% 或 Sharpe ≥3） | 泄露审计（A3/A4/B3/B4 重跑 + 人工读代码）filed 且通过，否则 UNVALIDATED | daily_mean_trigger=0.004, sharpe_trigger=3.0 |  |
| D14 | 纸面晋级（人工门，不计分） | 生产 OMS 路径 paper ≥20 交易日，实际成本/滑点在模型 2× 内 |  | 人工门，不计分 |

## 签字前请逐项确认的 ◇ 阈值

| 项 | 默认值 | 影响 |
|---|---|---|
| B6 | PnL 偏差 ≤5%、Sharpe ≤0.1 | 向量化与事件驱动不一致的容忍度 |
| B12 | 1 年 1 分钟单标的回测 ≤10 分钟 | 回测引擎性能底线；本机 20 核 ARM |
| C5 | kill switch <1 秒 | 仿真计时 |
| D2 | CPCV 中位净 Sharpe ≥0.5；2× 成本 ≥0.3；3× 成本 >0 | 策略主门；同时决定 D7 的试验预算（声称 0.5 → 18 年只容 33 个独立试验） |
| D5 | ≥80% 路径 >0；最差路径 >−0.5 | CPCV 分布门 |
| D8 | lockbox 净 Sharpe ≥0.5 且 PnL>0 | 一次性验收；窗口 2025-07-01 起 |
| D9 | 10% 波动目标下最大回撤 ≤15%；偏度 <−2 必须对冲 | 尾部门 |
| D10 | 前 5 天 PnL ≤25%；≥60% 年份为正 | 集中度门 |
| D12 | 分解残差 ≤毛 PnL 1% | vol PnL 归因 |

## 签字

- [x] FongFong 确认上述 ◇ 默认值与【改】项（日期：2026-11-10，对话中回复「签字」）
- [ ] 裁判执行：YAML version → 2.1，`sudo bash ~/quant/harness-eval-dev/scripts/judge_sync.sh rubrics-v2.1`
