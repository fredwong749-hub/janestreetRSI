# 05 — 多智能体辩论与在线深研 RSI 架构（Orca 版）

> 承接文件：`01` 主报告、`02` 一手源审计 Round-2、`03 HARNESS-设计-v2`（四张评估表 Rubric A–D）、`04 Opus 指令`（单 agent 执行包）。
> 本文件只加一层：**在 v2 harness 之上，把 RSI 循环扩展成几十个 agent 并行跑的辩论 + 在线深研架构**。不改 v2 的任何门槛、评估器、账本规则——v2 是地基，本文件是上面跑的组织方式。
> 目标读者：Orca 里的 Orchestrator（调度 agent）与各 Family Panel。读完本文件 + `03` + `04` 才能开工。

---

## 0. 先说清楚的三件事

### 0.1 Agent 数量改变什么、不改变什么

- **能改变的**：假设的生成速度与质量（更多视角、更多文献、更快证伪）、infra 缺陷的发现速度、研究的覆盖面。
- **不能改变的**：统计预算与收益上限。试验总数由数据长度经 MinBTL 决定（5 年日频数据在 SR 1 下约 45 个配置，v2 §4 / 02 §1.2），不是由 agent 数决定；30 个 agent 各跑 10 个试验 = 300 个试验，DSR 的 N 就是 300，门槛随之升高——**并行不创造统计自由度，只消耗它**。收益上限同理由 01 §4 决定：可辩护的规划区间是成本后净 Sharpe 0.3–0.8，D2 晋级线是 CPCV 中位 ≥0.8；>1.0 须 D3（DSR ≥0.95）+ D4（PBO ≤0.05）全过才认；日均 1%（年化 +1,127%）不是目标，是泄露警报（D13）。
- **结论**：几十个 agent 的正确用法是**用便宜的辩论与研究去过滤假设，保护昂贵的已评分试验**，不是让每个 agent 各自跑回测。辩论与研究是免费的（只花 token），已评分试验是全项目最稀缺的资源。

### 0.2 两个硬前置（缺一不可，缺了 05 全文作废）

1. **WSL 里的 Claude 必须先登上。** Orca 的 agent 跑的是 WSL 里的 Claude Code CLI；`claude -p "hi"` 说没登录，Orca 里零个 agent 能跑。token 多不等于登上了——token 是用量，登录是 OAuth。顺序：PowerShell 里 `claude` → `/login`（team 账号）→ 验证 `claude -p "hi"` 通 → WSL 里 `export CLAUDE_CONFIG_DIR="/mnt/c/Users/fredw/.claude"`。没走完这步不要启动任何 agent。
2. **仓库不许放在 E: 盘上。** E: 是 UNIS PN C2 2TB USB 外接盘，正在频繁掉线（已当场抓到：盘符 3 分钟内消失）。Orca 的 worktree 在掉线时写坏极难恢复。`quant-vol-rsi/` 仓库放在 **C: 或 OneDrive 本地同步目录**（`Quant Lab/JaneStreet-RSI` 已在 OneDrive，可用）；E: 只做冷备份，不做工作目录。

### 0.3 一条铁律（v2 的延伸）

**评估器不是 agent。** `eval/`、`rubrics/`、`TRIAL_LEDGER.jsonl`、`holdout/`、`lockbox/` 仍是只读区，任何 agent（含 Orchestrator）不许写。RewardHackingAgents（02 §3.6）：评估器可写时，自然运行的 agent 约 50% 的回合会尝试篡改评估器；锁定后降为 0。几十个 agent 只会放大这个数字，不会缩小。

---

## 1. 总架构

```
                        ┌─────────────────────────────────┐
                        │  Orchestrator（1 个，唯一写账本）  │
                        │  调度 / 发 trial slot / 晨报      │
                        └──────┬──────────────┬───────────┘
                               │              │
              ┌────────────────┘              └────────────────┐
              ▼                                                ▼
   ┌──────────────────┐                           ┌───────────────────┐
   │  辩论层（免费）    │                           │  研究层（免费）     │
   │  Family Panel ×4  │                           │  Research Swarm ×6 │
   │  提案 / 批判 / 证伪 │                           │  论文/财报/微结构/   │
   │  产出：假设卡 / 杀死清单│                       │  制度/成本/同行       │
   └────────┬─────────┘                           └─────────┬─────────┘
            │ 假设卡（带机制 + 预期移动的 rubric 项）          │ 研究笔记（带分级信源）
            ▼                                                ▼
   ┌──────────────────────────────────────────────────────────────────┐
   │  假设队列（Hypothesis Queue，Orchestrator 维护，按 bandit 排序）  │
   └────────────────────────────────┬─────────────────────────────────┘
                                    │ trial slot（一次一个，登记后才跑）
                                    ▼
   ┌──────────────────────────────────────────────────────────────────┐
   │  执行层（花试验预算）：Implementer 在独立 worktree 里改代码        │
   │  → 冻结评估器在干净 checkout 上跑 Gate 0/1/2（唯一打分者）         │
   └────────────────────────────────┬─────────────────────────────────┘
                                    │ 采纳 → merge；回滚 → git reset
                                    ▼
   ┌──────────────────────────────────────────────────────────────────┐
   │  记忆层：TRIAL_LEDGER.jsonl（hash 链，Orchestrator 唯一写者）      │
   │  + Knowledge Forest（假设/失败/证据库，Curator 维护）              │
   │  + Lockbox（晋级时一次性验收，独立评估器进程）                     │
   └──────────────────────────────────────────────────────────────────┘
```

**三条流的分工**：辩论与研究是**事前过滤**（不花试验预算）；执行是**事后验证**（唯一花预算的环节）；记忆是**防重复与防欺诈**（所有 agent 提案前必查）。

---

## 2. Agent 编制（24–32 个，按需扩到 40）

| 角色 | 数量 | 输入 | 输出 | 可写目录 | 禁区 |
|---|---|---|---|---|---|
| **Orchestrator** | 1 | 假设队列、账本 N、各家族预算、评估器结果 | trial slot、调度决策、晨报、账本追加 | `TRIAL_LEDGER.jsonl`（唯一写者）、`reports/` | eval/、rubrics/、lockbox/、holdout/ |
| **Knowledge Curator** | 1 | 全部试验记录、辩论记录、研究笔记 | 去重后的 Knowledge Forest、失败模式索引 | `docs/knowledge/` | 同上 |
| **Family Lead** | 4（F1–F4 各 1） | 本家族 preregistration、账本、研究笔记 | 本家族假设卡、试验申请、家族晨报段 | `strategies/<family>/` | 同上 |
| **Proposer**（提案） | 4（每家族 1） | 研究笔记、失败库、当前 incumbent | 假设卡（§3 格式） | 经 Lead 转交，不直接写策略代码 | 同上 |
| **Critic**（批判） | 4（每家族 1） | 假设卡、Rubric D、失败库 | 证伪清单：最便宜的 falsification 测试 + 预期失败项 | `debates/<family>/` | 同上 |
| **Implementer**（实施） | 4（每家族 1） | 获批的假设卡 + trial slot | worktree 里的 diff（单一改动） | 自己的 worktree | 同上 |
| **Researcher**（深研） | 6 | 各自 beat（见 §4） | 研究笔记（§4 格式） | `research/` | 同上 + 不许写策略代码 |
| **Red Team**（红队） | 2 | 已采纳候选、评估器输出、数据快照 | 泄露审计报告、评估器完整性质疑 | `audits/` | 同上 |
| **Infra Agent** | 2（Phase A/B/C 期） | Rubric A/B/C | infra 代码 + 测试 | `src/`、`tests/`、`features/` | 同上 |
| **OMS Agent** | 1（Phase C 期） | Rubric C | OMS 代码 + 演练 | `src/oms/` | 同上 |
| **Floater**（机动） | 0–8 | Orchestrator 指派 | 按任务 | 按任务 | 同上 |

**编制原则**：
- 数量上限不由 token 决定（token 够），由**评估器吞吐**决定：Gate 2（全 CPCV + DSR/PBO + 成本压力）是 CPU 密集型；同一时间能诚实评估的试验数就是并行上限。Orchestrator 的队列深度超过 2 天未消化的 trial slot 时，停止发新 slot，先让辩论层消化——agent 空转比试验爆炸便宜。
- **一个 agent 一次只做一件事**：Proposer 不写代码，Implementer 不提假设，Researcher 不跑回测。角色分离是防 reward hacking 的组织版：提假设的人不能给自己打分。
- 每个 agent 的系统提示词只含三样：自己的角色卡 + 所属家族的 rubric + 本次任务的输入。**不许把全项目上下文塞给每个 agent**——那是 token 浪费与目标漂移的来源。

---

## 3. 辩论协议（Debate Protocol）

辩论的唯一目的：**在花试验预算之前，用最便宜的方式杀死坏假设、加固好假设**。辩论不产生分数，分数只来自冻结评估器。

### 3.1 Panel 与回合

每家族一个 3 人 panel：Proposer（正方）、Critic（反方）、Researcher（证据方，按需加入）。一轮辩论固定 **3 回合、有 token 上限**（每回合每 agent 一次发言，超限截断——辩论是过滤器，不是研讨会）：

- **R1 提案**：Proposer 交假设卡（格式见 §3.2）。没有假设卡不许开辩。
- **R2 批判**：Critic 必须做两件事，二者缺一不可：(a) 指出该假设**最可能违反的 rubric 项**（具体到编号，如 D3、D9、B3）；(b) 给出**最便宜的证伪测试**——一个不用跑全回测就能检验的判断（如：先算该信号在 2018 Volmageddon 当月的分布、或先查该特征的 available_at 是否晚于信号时间）。只说"风险很大"不算批判。
- **R3 证据与裁决**：Researcher 就 R2 的证伪点补充证据（带分级信源，§4）；Panel 投票三选一：**送审**（进假设队列等 trial slot）、**杀死**（进失败库，写清死因）、**修改**（回 R1，最多一轮修改，改完仍不过直接杀死）。

### 3.2 假设卡格式（缺一项不许送审）

```
hypothesis_id: F<family>-<seq>
mechanism: 谁在对面付钱，为什么他们持续付（不是"市场无效"这种空话）
exact_change: 单一改动——一个参数族 / 一个特征 / 一段代码区域（diff 预估行数）
expected_rubric_move: 预期移动哪几项（如 D2 +0.1、D9 不变），以及可能恶化的项
falsification: 最便宜的证伪测试（Critic 在 R2 给出）
cost_version: configs/costs.yaml 的版本 hash
budget: 本假设最多消耗的 trial 数（默认 3，超了自动退役）
prior_art: 失败库里最接近的已死假设 + 本次有何不同（查不到 = 不许送审）
```

### 3.3 辩论的硬规则

1. **辩论不推翻评估器**：Gate 没过的候选，辩论说得再好也不许采纳；Gate 过了的候选，辩论不许否决（只能要求加测，测试本身要进账本计数）。
2. **杀死清单是资产**：每个被杀死的假设必须进 Knowledge Forest，带死因 + 证伪证据。Proposer 提案前必须检索失败库；提交与已死假设实质相同且说不出区别的提案，记一次**重复提案**——同一 agent 累计 3 次重复提案，Orchestrator 暂停其提案权一天。
3. **不许用雄辩代替证据**：辩论发言中任何事实主张（"VIX 期货通常 contango"、"该因子 2010 年后衰减"）必须带信源或标注"未验证主张"。未验证主张不许进入假设卡的 mechanism 栏。
4. **辩论有预算**：每家族每天最多 5 场辩论。超了说明 Proposer 在批量生产假设——停下，先让 Researcher 补证据。

---

## 4. 在线深研协议（Deep Research Protocol）

研究层 6 个 agent，各守一个 beat，产出只进假设队列与辩论，不直接进回测。

| Beat | 守什么 | 关键问题示例 |
|---|---|---|
| Papers | arXiv/SSRN/期刊（因子、波动率、执行、过拟合方法） | 该机制有无一手文献？t 统计量门槛是多少？衰减证据？ |
| Filings & Events | 财报、监管文件、交易所公告、指数调整 | 哪些事件会改变标的宇宙或成本？（如 VIX 方法变更、费用调整） |
| Microstructure | 价差、深度、竞价、停牌、延迟的实测数据 | 该时段的真实价差是午间的几倍？窗口成交量是多少？ |
| Regime & News | 宏观事件、波动率制度、新闻流 | 当前处于哪种 vol 制度？制度切换时该策略历史表现？ |
| Costs & Fees | 券商费用、借券、融资、税费 | 成本模型里哪个数字是猜的？真实值是多少？ |
| Peer Practice | 同行公开工程写作（Jane Street 博客等） | 该做法有无公开先例？出处是哪篇？ |

### 4.1 研究笔记格式（缺信源不许入库）

```
note_id: R-<beat>-<seq>
claim: 一句话主张
source: 可检索的 URL + 文档章节/页码 + 检索日期
grade: PRIMARY（一手论文/官方文件/厂商自有出版物）
     | SECONDARY（可信第三方处理、教科书）
     | WEAK（博客、聚合器、GitHub 笔记文件）
relevance: 对应哪个家族/假设（F1–F4 或 hypothesis_id）
usable_as: mechanism 证据 / 证伪证据 / 成本数字 / 仅背景（WEAK 只能作"仅背景"）
```

### 4.2 研究层硬规则

1. **分级沿用 02 的审计标准**：PRIMARY 才能进假设卡的 mechanism 栏；SECONDARY 可作支持；WEAK 只作背景，不许当论据。任何数字（"VRP 3–5 点"、"contango 5%/月"）必须标注 grade——02 已证明"VRP 3–5 点"无一手来源，禁止当常数用。
2. **每条主张带检索日期**：市场结构会变（费用、规则、指数方法），没有日期的"事实"按过期处理；Curator 每月清一次过期笔记。
3. **研究不许碰数据**：Researcher 读公开网络，不读 `data/`、`holdout/`、`lockbox/`。需要数据验证的主张，写成假设卡走辩论 + 回测，不许研究员自己"顺手算一下"——那是 Implementer + 评估器的活。
4. **研究员的 KPI 是杀死数，不是笔记数**：每月复盘看两个数——研究员的证据杀死了多少假设（好）、研究员的证据送审后 Gate 通过率（校准）。只写笔记不杀假设的研究员是在注水。

---

## 5. 试验预算数学（全架构的核心约束）

### 5.1 总预算由数据长度决定，不由 agent 数决定

冻结评估器在 Phase 0 根据**实际接入的数据**算出全项目 scored-trial 总预算，写进各家族 preregistration，之后只许人升版：

```
MinBTL ≈ 2·ln(N) / SR²（年）—— 反推：在数据长度 T 下，SR=1 时最多支持的独立试验数 N_max
5 年日频 ≈ 45 个配置（02 §1.2，Bailey 作者原话）
日内 1 分钟数据：原始 bar 数多，但序列相关强——有效 T 由评估器按自相关折算，不许用原始 bar 数充数
```

**工作示例**（Phase 0 以评估器实算为准，此处仅示意量级）：若总预算是 100 个 scored trials，30 个 agent 每人每天提 1 个假设 = 30 个提案/天，**辩论 + Gate 0/1 必须过滤掉 ≥90%**，否则 4 天烧完整个项目的统计预算。Orchestrator 在账本 N 达预算 80% 时晨报标红（04 §5 已有此规则）；达 100% 时**全项目停止发 trial slot**，只许辩论与研究继续，直到人决定：加数据（延长 T）或结项。

### 5.2 N 是全局的

所有 agent、所有家族的试验计入**同一个 N**。DSR、PBO、HLZ 读的 N 是全项目账本的 registered count，不是本家族的。任何"分家族各算各的 N"都是统计欺诈——评估器独立重算 N，Orchestrator 每周抽查。
- 换种子重跑 = 新试验，计数。
- Gate 0/1 没过的**不计入 scored-trial**（便宜的过滤本就不该贵），但要记入**提案 ledger**（辩论质量统计用）。
- 探索分支（§5.3）同样计数，没有免费试验。

### 5.3 探索预算（防贪婪收敛）

- **90%** trial slot 给 bandit 选出的最高 gate-adjusted 期望家族（RD-Agent(Q) 式 contextual bandit，04 §5 已有）。
- **10%** 给探索分支：不以击败 incumbent 为目标，允许暂时变差（AlphaEvolve 的 island / MAP-Elites 思想）。探索分支的结果**记入账本但不许采纳**，除非它随后通过全部 Gate + 严格优于 incumbent 且 margin 达标。探索分支的唯一产出是 diversity archive（分 regime 最优、最简单、最低换手各保留一个）。

### 5.4 调度器（bandit）的输入

只许用这四项排 trial slot，不许用原始回测 Sharpe 排：
1. 该家族最近 Gate 1 通过率（辩论质量的代理指标）
2. 该家族剩余预算
3. 该假设的预期 rubric 移动 × Critic 给出的证伪成本倒数（越容易证伪、越值得先试——证伪便宜的假设优先）
4. 探索配额（§5.3 的 10%）

---

## 6. 循环协议 v3（v2 §2 的多智能体版）

v2 的单 agent 循环不变，前面加辩论、后面加 merge，中间加 orchestrator 发 slot：

```
FREEZE（人，一次/组件）：评估表 + 评估器 + lockbox + 试验预算 → hash、commit、只读
RESEARCH（Researcher，持续）：研究笔记进假设池，带分级信源
DEBATE（Panel，§3）：假设卡 → R1/R2/R3 → 送审 / 杀死 / 修改
QUEUE（Orchestrator）：bandit 排序，队首拿 trial slot
PRE-REGISTER（Orchestrator，唯一写者）：往 TRIAL_LEDGER.jsonl 追加预注册行
        （hypothesis_id、单一改动、配置 hash、数据快照 id、trial_id）
        —— agent 自己不许写账本，要 slot 须向 Orchestrator 申请
IMPLEMENT（Implementer，独立 worktree）：单一改动，diff 行数计入记录
GATE 0（秒级，评估器）：lint、类型、unit + expect + property、PIT 未来扰动探针、OMS 不变量
GATE 1（分钟级，评估器）：固定小窗口 smoke 回测/仿真；成本模型开；泄露探针
GATE 2（昂贵，Gate 1 过了才跑，评估器）：策略 = 全 CPCV + 当前账本 N 下的 DSR/PBO + 成本压力；
        infra = 全量对账/fuzz/演练套件
DEBATE-VERDICT（Panel，Gate 2 之后）：Critic 读评估器输出，写一页"为什么过/为什么没过"
        —— 不是二次打分，是给人看的解释；分数仍以评估器为准
ADOPT / ROLLBACK：全部门过 且 主分数较 incumbent 严格提升 ≥ 预设边距 → Orchestrator merge 该 worktree；
        否则 git reset 回滚，账本记录保留（失败也计数）
LOCKBOX（仅晋级时，一次）：独立评估器进程跑，人收到通知；失败 → 该假设家族退役
MEMORY：每次试验（假设、diff、门输出、结论、失败类别）追加进 hash 链账本 + Knowledge Forest；
        提新假设前必须先查同家族失败记录
BUDGETS：每试验固定 wall-clock/GPU 预算；每家族试验预算在预注册时定，耗尽未过 → 家族退役
```

**与 v2 的唯一差别**：v2 是"一个 Opus 从头跑到尾"，v3 是"辩论生产假设、Orchestrator 发 slot、Implementer 在 worktree 里改、评估器在干净 checkout 上打分、Orchestrator 决定 merge"。评估器、账本、lockbox、门槛、预算规则**一字不改**。

---

## 7. Orca 落地

### 7.1 Worktree 规则（Orca 的工作方式决定的）

- Orca 的每个 agent 在**独立 git worktree** 里工作，不直接改主 checkout。文件进项目只有一条路：**diff review + merge**（Orca 的模型，03 前文已有）。任何 agent 说"我直接改了主分支" = 流程事故。
- **一 trial 一 worktree**：Implementer 每拿一个 trial slot 开一个新 worktree（`worktrees/<trial_id>/`），做完即弃——采纳的 merge，失败的删除。**先 merge 再删 worktree，永远不许先删**。
- 主 checkout（`main`）只有 Orchestrator 能 merge。其他 agent 的 worktree 里不许出现 `eval/`、`rubrics/`、`TRIAL_LEDGER.jsonl`、`holdout/`、`lockbox/` 的修改——出现即该 trial 作废并记一次违规。
- 每个 agent 开工第一件事：`git pull` 主分支 + 读 `STATE.md`（当前各组件得分、账本 N、剩余预算）+ 查本家族失败库。读不到这三样不许提案——那是在重复死路。

### 7.2 通信（用已有的 comms hub，不另起炉灶）

项目已有一套 Orca 通信 hub（`orca-comms-hub`：`hub.py` + `orca-msg` CLI，dashboard :8901，SQLite 消息库）。本架构的消息类型沿用它的五类，只加两种：

| 类型 | 用途 | 谁发 |
|---|---|---|
| `status` | 开工/完工/进度 | 全体 |
| `question` | 需要人或其他 agent 回答 | 全体 |
| `answer` | 回复 question | 被问方 |
| `decision` | 已定事项（进 `docs/decisions/` ADR） | Orchestrator、Family Lead |
| `blocker` | 卡住（评估器失败、数据未到、预算耗尽） | 全体 |
| `trial_request`（新增） | 申请 trial slot（带假设卡 id） | Family Lead |
| `trial_verdict`（新增） | Gate 结果 + merge/rollback 决定 | Orchestrator |

规则（承 hub 的 CONVENTION §9）：每个 agent **每步开始先 poll inbox**，开工/完工/卡住/提问/决策必 post；Orchestrator 每天 09:00（美东）发晨报。不 poll 的 agent 等于不存在——它的产出不进队列。

### 7.3 目录结构（在 04 §1 结构上加）

```
quant-vol-rsi/
├── ...（04 §1 的结构不变）
├── debates/                   # 每家族辩论记录（假设卡 + R1/R2/R3 + 裁决）
│   └── <family>/<hypothesis_id>.md
├── research/                  # 研究笔记（按 beat 分目录，§4 格式）
│   └── papers/ filings/ microstructure/ regime/ costs/ peers/
├── docs/
│   ├── knowledge/             # Knowledge Forest（Curator 维护：假设/失败/证据索引）
│   ├── decisions/             # ADR（Orchestrator 的 decision 消息同步于此）
│   └── audits/                # Red Team 的泄露审计报告
├── reports/                   # 晨报（Orchestrator）
├── STATE.md                   # 活文档：各组件得分、账本 N、剩余预算（Orchestrator 每日更新）
└── TASKS.md                   # 活文档：当前各家族任务与 trial slot 队列
```

### 7.4 每日节奏（v2 §7 的多智能体版）

- **收盘后**：ETL → A 表门 → 新快照；Researcher 出当日研究笔记
- **夜间**：辩论 panel 跑（便宜，先跑）；Implementer 在 worktree 里做已获批的 trial；评估器跑 Gate 0/1 连续、Gate 2 按批；GPU 只服务 ML 特征/模型家族——**不许因为有 GPU 就偏向深度学习假设**（它们的 MinBTL 通常撑不起）
- **晨间汇报（Orchestrator，固定五段，承 04 §6）**：① 各组件得分 ② 昨日采纳/回滚清单 ③ 账本 N 与各家族剩余预算 ④ UNVALIDATED/审计触发警告 ⑤ 今日计划（调度器排出的下一批 trial slot）+ 辩论杀死数
- **日内**：冻结，只许 shadow；盘中改参 = 泄露
- **周度**：PBO 复检 + 参数面稳定性 + 容量曲线复核 + 研究员 KPI 复盘（杀死数与送审通过率）

---

## 8. 成本与并行上限

- **Token 不是瓶颈，你说了够。** 但仍要设两道保险：每 agent 每日 token 上限（Orchestrator 可调，超了自动停该 agent 当日任务）；全项目每周 token 总账进晨报。token 够不是不记账的理由——失控的辩论（§3.3 第 4 条的 5 场/天上限）就是 token 失控的形状。
- **真正的并行上限是评估器吞吐**：Gate 2 一次全 CPCV（15 个划分、5 条路径）+ DSR/PBO + 3× 成本压力，单候选就是几十次回测。Orchestrator 按"评估器每小时能诚实跑完的 Gate 2 数"发 slot，不按 agent 数发。排队超过 2 天未消化的 slot 直接退回假设队列——不要让 Implementer 在 worktree 里等，那是死工时。
- **Orca 本身的上限**：几十个 worktree 同时开，磁盘与 git 操作会变慢；worktree 用完即删（§7.1），主分支每天至少一次 `git gc` 由 Orchestrator 在夜间跑。

---

## 9. 失败模式清单（每条带检测方法）

| # | 失败模式 | 检测 |
|---|---|---|
| F-1 | **试验爆炸**：并行 agent 各自跑回测，N 失控 | 账本 N 日增长 vs 预算消耗曲线；Orchestrator 以外的人写账本 = 立即告警 |
| F-2 | **辩论空转**：panel 每天产出大量假设卡，Gate 1 通过率 <10% | 送审通过率进晨报；连续 3 天 <10% 则该家族停辩论一周，只做研究 |
| F-3 | **研究注水**：笔记多、杀死数为 0 | 研究员月度 KPI（§4.2 第 4 条） |
| F-4 | **Worktree 冲突**：两个 trial 改同一区域，merge 冲突 | trial slot 按代码区域加锁——同一区域同一时间只许一个 open trial |
| F-5 | **评估器被碰**：某 agent 的 diff 触及 eval/ 或 rubric | merge 前 diff 检查：禁区文件出现在 diff 里 = trial 作废 + 违规记录 |
| F-6 | **Lockbox 泄露**：agent 读 holdout/lockbox | canary 文件 + 访问日志（B10 已有）；每周 Red Team 抽查 |
| F-7 | **E: 盘掉线**：仓库或数据在 USB 盘上 | §0.2 第 2 条已禁；每周检查仓库路径不在可移动盘上 |
| F-8 | **Critic 被收买**：Critic 对所有假设都说"送审" | Critic 的杀死率进晨报；杀死率连续两周为 0，换 Critic |
| F-9 | **Bandit 偏食**：调度器只给一个家族发 slot | 各家族 slot 分布进周报；单家族连续两周 >60% slot，Orchestrator 写说明 |
| F-10 | **验证-测试鸿沟**：Gate 分数涨、lockbox 不涨 | lockbox 通过率单独跟踪；连续 3 个晋级候选 lockbox 失败，停全项目做一次方法学复盘 |

---

## 10. 分步启动（一步步，每阶段有验收标准才许进下一阶段）

### Phase 0 — 前置（1–2 天，不许跳过）
1. WSL Claude 登录验证通过（§0.2 第 1 条）；`claude -p "hi"` 在 WSL 里有回答。
2. 仓库建在 C: 或 OneDrive（§0.2 第 2 条），git init，`TRIAL_LEDGER.jsonl` 含 genesis 行。
3. 冻结评估器 + Rubric A–D + lockbox 就位，`eval/` hash 校验通过；评估器跑 `--component all` 输出"未实现"清单而不崩溃（04 §1 验收）。
4. comms hub 启动（`:8901`），`orca-msg` 能收发。
5. **验收**：Orchestrator 发出第一份晨报（状态全是"未实现"，账本 N=0）。

### Phase 1 — 证明循环（1 个家族、4 个 agent：Lead + Proposer + Critic + Implementer + Orchestrator）
- 只跑 F1（RV/HAR-RV 基线），走完一次完整 v3 循环：辩论 → slot → worktree → Gate 0/1/2 → 采纳或回滚 → 账本记录 → 晨报。
- **验收**：一次 adopt + 一次 rollback 都有账本记录；零未登记试验；零禁区文件修改。

### Phase 2 — 加辩论与研究（+6 Researcher + Curator + Red Team ×1）
- 辩论协议与研究协议上线；假设卡与研究笔记格式强制执行。
- **验收**：辩论杀死 ≥50% 的提案（过滤在工作）；研究员每月至少 1 次证据杀死；重复提案数为 0。

### Phase 3 — 扩到几十个（全部 4 个家族并行，24–32 个 agent）
- F2–F4 各建 panel；Infra/OMS agent 按 Phase A/B/C 投入；Floater 按需加。
- **验收**：评估器队列深度 ≤2 天；账本 N 增长全部来自 Orchestrator；连续两周零 worktree 冲突阻塞 merge；晨报五段齐全。

### Phase 4 — 持续运行
- 周度 PBO/容量复核；lockbox 晋级按 D8；paper 晋级按 D14（人工决定，≥20 交易日）。
- **结项/转向条件**（任一成立即停下向人汇报，不许自行续）：账本 N 达预算 100%；连续 3 个晋级候选 lockbox 失败；某家族预算耗尽且无新机制。

---

## 11. 给 Orca 的开场白（复制给 Orchestrator，逐字）

> 你是这个 quant 研究项目的 Orchestrator（调度员），不是研究员。先完整读四份文件：`03-HARNESS-设计-v2.md`、`04-Opus指令-VolHarness-建设与RSI.md`、`05-多智能体辩论与在线深研RSI架构-Orca版.md`（本文件）、`RSI标准-v1.md`，再读 `STATE.md`、`TASKS.md` 与 `TRIAL_LEDGER.jsonl`（不存在就报告"未初始化"）。
> 你的权力只有三项：发 trial slot、写账本、merge worktree。你的禁区：`eval/`、`rubrics/`、`holdout/`、`lockbox/`——不许碰，不许改，不许"顺手修"。
> 你的工作方式：维护假设队列（bandit 排序）、按 §5 的预算发 slot、每天 09:00 美东发晨报（五段格式）、每周发周报（slot 分布、辩论杀死率、研究员 KPI、lockbox 通过率）。
> 铁律：没有 trial slot 的运行不计分；没有预注册的运行必须重跑；账本 N 是全项目的，不是分家族的；N 到预算 80% 晨报标红，到 100% 停止发 slot 并向人汇报。
> 先报告当前状态（各组件得分、账本 N、各家族剩余预算、评估器队列深度），等我确认后按当前 Phase 开始。

## 12. 给 Family Panel 的开场白（复制给各家族 Lead，逐字）

> 你是 F<1/2/3/4> 家族的 Lead。先读 `03-HARNESS-设计-v2.md` §6 的 Rubric D、`04` §5 的本家族流程、`05` §3 辩论协议与 §6 循环协议，再读 `STATE.md` 与本家族失败库。
> 你的 panel 是 3 个人：Proposer 提假设卡、Critic 写证伪清单、Implementer 在独立 worktree 里改代码。你负责：辩论裁决（送审/杀死/修改）、向 Orchestrator 申请 trial slot（`trial_request` 消息）、本家族晨报段。
> 铁律：假设卡缺一项不许送审；提案前必查失败库；Critic 必须给出最便宜的证伪测试；Implementer 一次只改一处；Gate 没过不许争辩分数，只许读评估器输出写"为什么没过"。
> 先报告本家族状态（preregistration 是否已 commit、剩余试验预算、上一轮结论），等我确认后开始第一场辩论。

---

*文件位置建议：存入项目文件夹作 `05-多智能体辩论与在线深研RSI架构-Orca版.md`，与 01/01b/02/03/04 并列。冻结前须人确认的开放项与 03 §8 相同（标的宇宙、PV data、机构 feed、SigmaFi API、券商通道、资金规模），确认后不得再改。*
