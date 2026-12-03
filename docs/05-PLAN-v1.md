# 执行计划 v1（2026-11-10 冻结）

本文件是 `03-HARNESS-设计-v2.md` 与 `04-Opus指令-VolHarness-建设与RSI.md` 的执行层补充：记录已拍板的决策、环境布局、数据方案、裁判侧里程碑，以及对设计 v2 的三处修订。与设计 v2 冲突处以本文件为准；修改本文件 = 升版。

## 0. 已拍板决策（2026-11-10，FongFong 确认）

| # | 事项 | 决定 |
|---|---|---|
| 1 | 角色 | **裁判 = Claude（本会话）**：写 `eval/`、rubrics、账本协议、lockbox、数据采集；**选手 = 另开的 Opus 会话**：写 infra 与策略。两者永不同一会话。 |
| 2 | 标的宇宙 | **SPX/VIX 指数波动率**。可交易集合：**VX 期货 + ES 期货**；SPX 期权后置到 F3 家族预注册时再决定。 |
| 3 | 数据 | 从零起步，免费源优先（已验证清单见 §2）；Databento 用 $125 免费额度拉 VX 日内；期权数据不买。 |
| 4 | 范围 | **只到 paper（D14）**。OMS 做仿真版满分；FIX 适配层与真实券商（候选 IBKR）后置。 |
| 5 | 顺序 | A → B（B6 用写死的 toy 策略）→ C → D。先打通 A+B 的垂直切片，再做 OMS。 |
| 6 | D2 门槛 | CPCV 中位路径净 Sharpe **≥0.5**（原 0.8）；2× 成本 ≥0.3；3× 成本 >0。见 §4 修订说明。 |
| 7 | Rubric A8/A9 | 股票口径（拆股/退市）换成期货口径（到期日历、SOQ 结算、连续合约拼接）。见 §4。 |
| 8 | Lockbox | **2025-07-01 起至今**封存；只有裁判进程可读。 |
| 9 | 环境 | 代码与数据在 WSL ext4 `~/quant/`；OneDrive 只放文档镜像；E: USB 盘不用于任何活跃数据（控制器错误，已排除）。 |

## 1. 环境与布局

```
~/quant/
├── JaneStreet-RSI/            文档与原始数据暂存（本仓库）
│   ├── docs/                  01–05 设计文档
│   └── data/raw/incoming/     已下载原始文件 + SHA256SUMS
├── harness-eval/              裁判仓库（冻结后 judge 用户持有，选手只读）
│   ├── eval/                  评估器：run.py、checks/、ledger.py、integrity.py、stats/
│   ├── rubrics/               机器可读评估表 rubric_{a,b,c,d}.yaml
│   ├── tests/                 评估器自身的参考值测试（DSR 锚点、CSCV 划分数、纯噪声 PBO 等）
│   ├── scripts/               lock_setup.sh（需 sudo，一次）、freeze.sh（冻结=重算 MANIFEST + 只读）
│   ├── lockbox/  holdout/     封存数据（judge 用户 0700）
│   └── MANIFEST.sha256        冻结时的内容 hash，每次运行前校验
└── quant-vol-rsi/             选手工作区（结构按 04 §1；eval/ rubrics/ 为指向 harness-eval 的只读挂载或符号链接）
    └── TRIAL_LEDGER.jsonl     hash 链账本：选手只许追加预注册行；裁判在 harness-eval/ledger_head.json 镜像链头
```

2026-11-10 补充（锁已生效后的工作流）：
- 原始数据统一放 `~/quant/data/raw/<source>/`（cboe、databento、huggingface），每个目录 `SHA256SUMS`，文件 0444；采集脚本在 `~/quant/JaneStreet-RSI/data_acq/`。
- 裁判仓归 `judge` 后，裁判（Claude 会话）在 `~/quant/harness-eval-dev`（git clone）里改代码、跑测试、提交；人用 `sudo bash ~/quant/harness-eval/scripts/judge_sync.sh [tag]` 把改动 fast-forward 进裁判仓并重新冻结。这一步就是协议里的 FREEZE，人跑之前看 diff。
- 选手调评估器：`sudo -u judge ~/quant/harness-eval/scripts/eval.sh --component X`（sudoers 只放行这一个命令，不需要密码）。

锁定机制分两层，缺一不可：
1. **所有权**：`scripts/lock_setup.sh`（需要 FongFong 用 sudo 跑一次）创建 Linux 用户 `judge`，`chown -R judge:judge harness-eval`，目录 755 / 文件 644，lockbox 与 holdout 0700。选手会话以 `fredw` 运行，物理上写不进去。
2. **内容 hash**：`eval/integrity.py` 在每次运行前重算 `eval/`+`rubrics/` 的 SHA-256 并与 `MANIFEST.sha256` 比对，不一致则拒绝评分并报警。冻结动作 = `scripts/freeze.sh` 重算 manifest + git tag。

账本协议：每行 JSON 含 `seq, ts, kind(prereg|gate|adopt|rollback|lockbox), trial_id, family, hypothesis, single_change, config_hash, snapshot_id, prev_hash, hash`，`hash = sha256(prev_hash ‖ 本行除 hash 外的规范化 JSON)`。裁判每次运行后把链头 `(seq, hash)` 写入 judge 目录的 `ledger_head.json`；下次运行若账本链头回退或链断 → 账本标记 `TAMPERED`，当日所有评分作废。N（DSR/PBO/HLZ 用）只从账本按家族统计，相关性调整按 DSR 论文附录方法。

工具链：Python 由 `uv` 管理（`~/.local/bin/uv`，aarch64 Linux）；评估器锁定 Python 3.12 与 `uv.lock`。机器：20 核、14GB 内存、Blackwell GPU 98GB。内存偏小，CPCV 与 PBO 的矩阵运算要分块。

## 2. 数据方案

| 数据 | 来源 | 范围 | 状态 |
|---|---|---|---|
| SPX 1 分钟 OHLC | HuggingFace `thillsss/SPX-MES-VIX-data` | 2008-01-02 → 2026-10-30，4,738 日，RTH 08:30–15:15 CT | 已下载，187 万行，OHLC 不变量 0 违反 |
| VIX 日线 | Cboe `VIX_History.csv` | 1990 → 今 | 官方，脚本直拉 |
| VX 期货每合约日线（OHLC/结算/量/OI） | Cboe `historical_data/VX/VX_<到期日>.csv` | 2013 → 今 | 官方，按到期日历枚举下载；2013 前不存在 |
| VX 期货 1 分钟 | Databento `XCBF.PITCH` ohlcv-1m | 2018-11 → 今 | 等 API key，用免费额度 |
| SPX/VIX 指数逐跳 | Databento `DBIX.CORE` | 起点待查 | 可选，补 A13 延迟分布 |
| ES 1 分钟 | HuggingFace `Khanhpham1992/es-futures-1m` | 128 万行，范围待读 | 已下载 |
| MES/MNQ 1 分钟 | 同 thillsss 仓库 | 2019-05 → 今 | 备用 |
| SPX CFD tick 买卖价 | HuggingFace `CarlosSilva1/us500-ticks` | 2021-05 → 2026-05 | 备用，价差校准 |

规则：
- HuggingFace 上的 SPX 文件命名与 FirstRate 一致、无 license，**只作研究用，禁止再分发**；若日后需要可审计来源，以 FirstRate 正版替换（一次性费用），hash 入 manifest。
- 规范层以交易所时间戳源为准（Databento），厂商 bar 作为 A10 双源对账的第二来源。无 `available_ts` 的源，延迟按文档化假设填入并在 A13 标注 `ASSUMED`。
- 缺口：VIX 指数 1 分钟（无免费源）、VX 2013 前日线、SPX 期权。影响：F1/F2 中以 VIX 日内为信号的变体暂缓；HAR-RV 基线用 SPX 实现波动率不受影响；F3 carry 用 VX 日线 + Databento 日内开工。

试验预算（MinBTL 精确式 `MinBTL = (E[max_N] / SR)²`，`E[max_N] = (1−γ)Φ⁻¹(1−1/N) + γΦ⁻¹(1−1/(N·e))`，已复现 Bailey 锚点 MinBTL(45,1)=4.998 年、MinBTL(7,1)=1.923 年、E[max](10)=1.5746）。给定回测长度 T，**候选声称的 Sharpe 越低，能容忍的独立试验数越少**：

| T | 声称 SR 0.5 | 声称 SR 0.8 | 声称 SR 1.0 |
|---|---|---|---|
| 18 年（SPX 2008 起） | 33 | 1,645 | 51,134 |
| 7 年（仅 Databento VX 日内） | 6 | 33 | 139 |

含义：D2 门槛降到 0.5 后，一个刚过门（SR≈0.5）的候选只有在整个家族的独立试验数 ≤33 时才通得过 D7；要用更多试验，就得拿出更高的 SR。独立试验数按 DSR 论文附录 A.3 的平均相关法从账本原始试验数折算（原始数可以更大）。家族预算在预注册时写死，裁判只认账本计数。

## 3. 裁判侧里程碑

| 里程碑 | 内容 | 验收 |
|---|---|---|
| M0 环境 | 布局落位、uv 工程、两仓 git init、lock_setup.sh 与 freeze.sh | `uv run python -m eval.run --component all` 输出四张表全项 `NOT_IMPLEMENTED` 清单而不崩溃 |
| M1 账本与完整性 | ledger.py（genesis/append/verify/N 统计）、integrity.py、ledger_head 镜像 | 评估器自身测试：篡改任一历史行 → 链校验失败；删行 → 链头回退被检出 |
| M2 统计模块 | DSR/PSR、PBO(CSCV)、CPCV 划分器、MinBTL/MinTRL、HLZ haircut | 参考值测试：DSR 论文例子复现（N=46 → 0.9505，误差 ≤0.005）；C(16,8)=12,870；纯噪声 PBO ∈ [0.4,0.6]；CPCV 路径数 = C(N,k)·k/N |
| M3 数据采集 | 免费源下载脚本 + SHA-256 manifest；Databento 拉取脚本（key 到位后） | `data/raw/` 每个文件在 manifest 中；重跑脚本不改变已有文件 hash |
| M4 Rubric 冻结 | 四张 YAML 按 §4 修订定稿；每项绑定检查模块、阈值、所需 fixture | FongFong 签字 → freeze.sh → git tag `rubrics-v2.1` |
| M5 Lockbox | 2025-07-01 起数据切出，0700 权限；canary 文件与访问日志 | B10 测试：选手用户读取返回 EACCES，访问尝试被记录 |

M0–M2 不依赖外部输入，裁判立即开工；M3 的 Databento 部分等 key；M4 等本计划确认后即可冻结；M5 在 M3 之后。

## 4. 对设计 v2 的修订

1. **D2 从 0.8 降到 0.5，D8 lockbox 定为 0.5。** 理由：设计 v2 自己的可辩护规划区间是 0.3–0.8，把门槛设在区间顶端等于预设大多数家族失败。Lockbox 窗口只有约 16 个月，Sharpe 的标准误约 0.9，在这个窗口上要求 0.8 没有统计意义；D8 改为 **净 Sharpe ≥0.5 且 PnL >0，并报告该窗口 Sharpe 的标准误**。0.8 这个数字保留给 D14：paper 阶段 20 个交易日后若要谈实盘资金，以 0.8 为晋级讨论的起点（人工门，不计分）。
2. **A8/A9 换成期货口径。** A8 金标准：VX 到期日历（次月第三个周五减 30 天，遇假日前移）与 Cboe SOQ 文件逐一对照；连续合约拼接（unadjusted / absolute / ratio 三种）与手算对照 1e-6；ES 季度 roll 日历。A9 幸存者测试改为：as-of-T 的合约宇宙必须包含 T 时仍挂牌、之后到期的所有合约，且已到期合约带终局结算记录。
3. **A13 允许 `ASSUMED` 标记。** 没有 `available_ts` 的厂商 bar 源按文档化延迟假设进入，评估器要求 100% 来源有记录（真实或 ASSUMED），不允许无标注。

## 5. 未决与待办

- Databento API key（FongFong）→ 解锁 M3 的 VX 日内。
- `lock_setup.sh` 需要 FongFong 用 sudo 跑一次 → 解锁所有权层锁定。
- 本会话的工作目录仍指向 OneDrive 空目录；下次在 `~/quant/JaneStreet-RSI` 启动。
- 设计 v2 引用的 `RSI标准-v1.md` 不存在；04 §0 开场白里对它的引用在给选手前要删掉或补上。
