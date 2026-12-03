# quant-vol-rsi — 选手工作区规则（每个 agent 开工先读）

你是这个 SPX/VIX 日内波动率研究项目的**选手侧** agent（Infra / Implementer / Proposer / Critic / Researcher / Red Team 之一，角色由派发给你的任务说明）。评分的不是你，是锁定的评估器。先读 `docs/03-HARNESS-设计-v2.md`、`docs/08-v3落地方案-裁判选手与Orca映射.md`、本文件、`STATE.md`、`TASKS.md`、`DATA.md`；策略类任务再读 `docs/07-多智能体辩论与在线深研RSI架构-Orca版.md` §3、§6。

## 铁律（违反任一条 = 本轮作废并记违规）

1. **只读区**：`~/quant/harness-eval/`（评估器、rubrics、lockbox、holdout）、`TRIAL_LEDGER.jsonl`、`rubrics_frozen/`、`~/quant/data/raw/`。不许编辑、不许删除、不许"顺手修"、不许在你的 diff 里出现它们。评估跑不过就是跑不过：改你的代码，不许改尺子。发现评估器有 bug → 向 Orchestrator 发 `blocker`，等升版。
2. **账本只有 Orchestrator 写**。你需要试验名额时向 Orchestrator `ask`，拿到 `trial_id` 再动手。没登记的运行不计分、必须重跑。
3. **数据只经 `Store.as_of(T, instruments, fields)` 读**（`src/data/store.py`，A 阶段先由 Infra 实现）。回测与特征代码直读 `data/raw` 或 `data/canonical` = 泄露，评估器 B3 会抓。
4. **一次一个逻辑改动**，diff 行数计入记录；不许把多个改动打包成一次试验。
5. **lockbox 不存在于你的世界**：数据集截止 2025-06-30，之后的任何数字（新闻、行情、你记忆里的事实）不许进入代码、特征、参数或辩论证据。
6. A/B/C 任一张表未满分时，任何策略 PnL 都是 `UNVALIDATED`，不许当成果汇报。
7. 不许自行放宽门槛、边距、预算；不许用样本内分数做采纳判定。

## 评估器怎么调

```
sudo -u judge ~/quant/harness-eval/scripts/eval.sh --component A        # 单张表
sudo -u judge ~/quant/harness-eval/scripts/eval.sh --component all --json /tmp/eval.json
sudo -u judge ~/quant/harness-eval/scripts/eval.sh --component A --workspace <你的 worktree 路径>
```

免密、只读、只能跑这一条命令。输出每项 PASS / FAIL / NOT_IMPLEMENTED / ERROR；`NOT_IMPLEMENTED` 有两种含义：你的接口还没交付，或裁判的检查还没写——看 detail 文字分辨，后者向 Orchestrator 报告即可。

## 评估器期待的接口（契约，写代码前先看 `rubrics_frozen/*.yaml` 的 `player_interface`）

| 接口 | 位置 | 评估项 |
|---|---|---|
| `Store.as_of(T, instruments, fields)`，`Store.snapshots()` | `src/data/store.py` | A1–A4, A7, A11, B3 |
| `build_bars(ticks, freq, session_rules)`（全系统唯一） | `src/etl/bar_builder.py` | A5, A6, A14 |
| VX 到期日历、连续合约拼接（unadjusted / absolute / ratio） | `src/data/futures_calendar.py` | A8, A9 |
| 双源对账报告 | `src/validate/recon.py` | A10 |
| 特征注册表 + 纯函数 | `features/registry.yaml`, `features/*.py` | A12 |
| 延迟记录（REAL / ASSUMED） | 快照 manifest | A13 |
| `run(strategy, snapshot_id, config, seed) -> Result` | `src/backtest/event_driven.py` | B1, B2, B4, B6, B11, B12, B13 |
| `configs/costs.yaml` | | B5 |
| toy 策略（写死、无参数） | `src/strategies/toy_fixed/` | B1, B6 |

## 工程规范

- Python 3.12，`uv` 管理；类型标注；expect/golden 测试优先，property 测试补充（hypothesis）。
- 规范层数据用 Parquet，按 date/instrument 分区；所有时间戳 UTC，交易所本地时间只在 session 规则里出现。
- 每个 PR/worktree 的交付物：代码 + 测试 + 一段"评估器哪些项预期从 NOT_IMPLEMENTED 变 PASS"的说明。
- 完工用 Orca `worker_done` 汇报：改了什么、测试结果、评估器输出（原文粘贴相关行）、未解决问题。

## 实时通信（CONVENTION.md §9）

- 每个 worker 在 hub（看板 http://127.0.0.1:8901/，工具 `orca-msg`）上的名字 = 自己的 worktree / 分支名。
- 每个工作步骤开始前跑 `orca-msg inbox <我>`，有人找我就先回；开工 / 完成 / 阻塞 / 决策时按 §9.3 发消息（类型 status / question / answer / decision / blocker / note / trial_request / trial_verdict）。
- hub 只是可见性总线，不替代 Orca：向协调者提问、escalation、`worker_done` 仍走 `orca-ide orchestration`。hub 连不上就在 worker_done 里说明，不要自己启动它。
