# 08 — v3 多智能体 RSI 落地方案（裁判/选手与 Orca 的映射）

> 承接 `07-多智能体辩论与在线深研RSI架构-Orca版.md`（下称 07）。07 是组织方式；本文件把它对到 2026-11-10 已经建好的东西上，并记录 07 需要按 v2.1 修正的几处数字。07 的门槛、评估器、账本规则一字不改，改的只是落地细节。

## 1. 07 需要修正的地方（以本文件为准）

| 07 原文 | 现状 | 原因 |
|---|---|---|
| D2 晋级线 CPCV 中位 ≥0.8 | **≥0.5**（rubrics v2.1，2026-11-10 签字） | PLAN v1 §4 |
| MinBTL ≈ 2·ln N / SR²，5 年约 45 配置 | 评估器用精确式 (E[max_N]/SR)²；18 年 SPX 数据下：声称 SR 0.5 容 33 个独立试验，SR 0.8 容 1,645 | PLAN v1 §2 |
| 仓库放 C: 或 OneDrive | 仓库与数据在 **WSL ext4 `~/quant/`**；OneDrive 只放文档镜像 | 只读锁需要 Linux 权限；OneDrive 会同步 git 对象 |
| 前置：comms hub（`orca-comms-hub` :8901） | 本机不存在该 hub。改用 **Orca 自带的 orchestration 通道**（worker-start / send / ask / reply / worker_done） | 不另起炉灶 |
| Orchestrator 唯一写账本 | 账本写入 = `python -m eval.ledger --path <ws>/TRIAL_LEDGER.jsonl append`，**只有 Orchestrator 调用**；裁判每次评估后镜像链头，回退/改写即 TAMPERED | 已实现 |
| 预算示例 100 个 scored trial | 见 §4 正式预算 | |

## 2. 角色映射

| 07 角色 | 落地 | 说明 |
|---|---|---|
| 评估器 | `~/quant/harness-eval`（judge 用户持有，MANIFEST 锁，tag `rubrics-v2.1`） | 选手调用：`sudo -u judge ~/quant/harness-eval/scripts/eval.sh --component X` |
| 裁判（写评估器的人） | Claude 本会话，在 `~/quant/harness-eval-dev` 改，人跑 `judge_sync.sh` 冻结 | 07 没有这个角色，因为 07 假设评估器已经写完。现实是 53 项检查里 50 项还是 NOT_IMPLEMENTED，**裁判必须与选手同步推进**：选手每交付一个接口，裁判实现对应检查并冻结 |
| Orchestrator | Claude 本会话兼任（Orca coordinator）：发 slot、写账本、merge、晨报 | 与裁判同会话不构成篡改风险：评估器改动必须经人 `judge_sync`，本会话写不进裁判仓 |
| Infra Agent / OMS Agent / Implementer / Proposer / Critic / Researcher / Red Team / Curator | **Orca worker**（`orca-ide orchestration worker-start`），每个 worker 独立 worktree，角色卡 + 本家族 rubric + 任务输入 | 07 §2 编制不变 |
| Knowledge Forest / STATE.md / TASKS.md / debates/ research/ audits/ | `~/quant/quant-vol-rsi/` 内目录，Orchestrator 维护 | 07 §7.3 |

## 3. 分阶段启动（07 §10 对到现状）

**Phase 0（前置）**：✅ WSL Claude 登录 ✅ 仓库在 ext4 + genesis 账本 ✅ 评估器冻结 + rubrics v2.1 + lockbox ✅ 评估器 `--component all` 出未实现清单 ⬜ 通信：改用 Orca orchestration ⬜ 第一份晨报。

**Phase 0.5（07 没有，现实需要）：infra 轮次。** 策略试验的前提是 A/B/C 满分。infra 迭代不是回测、不消耗统计预算：账本家族用 `INFRA-A/B/C`，记录但不计入 N（评估器已实现）。编制：Infra Agent ×2（A 与 B 并行）、Red Team ×1、Orchestrator。验收：Rubric A 14/14 → B 13/13（toy 策略承载 B6）→ C 12/12，每一项都是裁判实现检查 + 选手实现接口 + 冻结后 PASS。

**Phase 1（证明循环）**：F1 家族 4 个 agent 走完一次完整 v3 循环（辩论 → slot → worktree → Gate 0/1/2 → 采纳/回滚 → 账本 → 晨报）。

**Phase 2 / 3 / 4**：按 07 §10。

## 4. 试验预算（Phase 0 冻结，只许人升版）

- 数据：SPX 1 分钟 2008-01 → 2025-06（公开集 17.5 年）；VX 日线 2013 →；VX 日内 2018-11 →（仅 Databento 日线/statistics 已拉，1 分钟未买）。Lockbox：2025-07-01 起。
- 全项目 **scored-trial 原始总预算 100**（Gate 2 跑过即计；Gate 0/1 没过不计 scored 但计提案账）。家族默认：F1 30、F2 25、F3 30、F4 15。
- D7 用相关性调整后的有效 N；声称 SR 在 0.5 附近的候选，有效 N 必须 ≤33（17.5 年口径）才过 D7。这意味着：**100 个原始试验里，同家族高度相关的改动才不会把有效 N 吹爆**；跨家族的独立机制每个都是昂贵的。
- N 达 80% 晨报标红，100% 停发 slot。

## 5. 循环协议 v3 在本机的具体命令

```
PRE-REGISTER（Orchestrator）：
  python -m eval.ledger --path ~/quant/quant-vol-rsi/TRIAL_LEDGER.jsonl append \
    --kind prereg --trial-id F1-000001 --family F1 \
    --payload '{"hypothesis":..., "single_change":..., "mechanism":..., "expected_gates":[...],
                "config_hash":..., "snapshot_id":..., "code_sha":...}'
  （跑在 harness-eval 的 venv 里：uv run --project ~/quant/harness-eval ...；账本文件归 fredw，Orchestrator 可写）
IMPLEMENT（worker，独立 worktree）：单一改动；diff 不得触及 eval/ rubrics/ TRIAL_LEDGER.jsonl holdout/ lockbox/
GATE（评估器，干净 checkout）：sudo -u judge ~/quant/harness-eval/scripts/eval.sh --component <A|B|C|D> --json <out>
  —— 评估器读 ~/quant/quant-vol-rsi 主 checkout；merge 前由 Orchestrator 把 worktree 内容合到一个临时分支并 checkout 后跑
ADOPT / ROLLBACK（Orchestrator）：全过且严格优于 incumbent → merge；否则丢弃 worktree；两种结果都 append 一条 gate/adopt/rollback 记录
```

评估器的工作区可用 `--workspace <path>` 指到临时 checkout，这样不必动主分支就能给候选打分。

## 6. 裁判侧的并行任务（随 Phase 0.5 推进）

| 选手交付的接口 | 裁判实现的检查 |
|---|---|
| `src/data/store.py` Store.as_of / snapshots | A1 schema、A2 append-only 探针、A3 PIT 探针、A4 未来扰动、A7、A11 |
| `src/etl/bar_builder.py` + session 规则 | A5 完整性、A6 OHLC、A14 expect 用例 |
| VX 合约日历 / 连续合约拼接 | A8、A9 金标准（裁判自备手算 fixture） |
| 双源对账报告 | A10 |
| `features/registry.yaml` + 示例特征 | A12 |
| 延迟记录 | A13 |
| `src/backtest/event_driven.py` + toy 策略 | B1、B2、B3、B4、B6、B11、B12、B13 |
| `configs/costs.yaml` | B5 |
| `src/backtest/cpcv.py` / stats | B7（与裁判参考实现对拍） |

裁判每实现一组检查：dev 克隆提交 → 人 `judge_sync.sh` → 评估器版本升一个 patch（rubrics 不变，只有检查实现变）。

## 7. 07 的开场白修订（给 Orchestrator 与 Family Lead 时替换）

- 文件清单：`03`、`04`、`07`、`05-PLAN-v1`、`06-RUBRICS-签字版-v2.1`、本文件；`RSI标准-v1.md` 不存在，删去。
- 评估器调用方式：`sudo -u judge ~/quant/harness-eval/scripts/eval.sh`。
- 数据：`~/quant/data/raw`（公开集，截止 2025-06-30，`CUTOFF.json` 列明每个源的截断情况）；Databento 源为 parquet，Cboe/HF 为 CSV/TXT；全部只读。
- 账本：只有 Orchestrator 调 `eval.ledger append`；worker 申请 slot 用 Orca `ask`。
