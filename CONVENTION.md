# 文档标准约定（Orca 多 Agent 版）

目标：任何一个 agent 产出的文档，5 分钟内能被找到、被理解、被追踪；任何一次状态变化，都能在 `STATE.md` 里看到。

## 1. 目录结构

```
<repo>/
  STATE.md            # 现在什么状态（唯一事实来源）
  TASKS.md            # 进行中的任务清单
  docs/
    INDEX.md          # 文档地图：所有文档的入口
    plans/            # 方案、计划
    decisions/        # 决策记录 ADR（0001-xxx.md）
    reviews/          # 代码审查报告
    reports/          # 运行证据、验收报告
    specs/            # 规格、接口文档
  hub.py              # 实时通信 hub（看板 + 消息总线）
  orca-msg            # agent 用的命令行工具
  .orca-hub/          # hub 的数据库（不要提交进 git）
```

## 2. 命名

- 小写字母 + 短横线，不用空格、不用中文文件名。
- 方案 / 报告：`2026-11-08-xxx.md`（日期开头）。
- 决策记录：`0001-xxx.md`（编号开头，顺序递增）。

## 3. 每个文档的开头（frontmatter）

每个 `.md` 文件开头必须带这一段：

```yaml
---
title: 文档标题
date: 2026-11-08
status: draft | active | done | superseded
owner: 哪个 agent / 人
relates: [[相关文档A]], [[相关文档B]]
---
```

`status` 只能用这四个词：`draft`（草稿）、`active`（现行）、`done`（已完成）、`superseded`（已被取代）。

## 4. 文档之间怎么链接

- 文档之间用 `[[wikilink]]` 互相引用，不要写裸文件路径。
- Obsidian 的关系图就是靠这些链接画出来的，链接越全，图越有用。
- 引用代码位置要写到文件 + 行号，例如 `ns2/api.py:331`。

## 5. 更新规则（写完文档 = 更新索引）

- 新建一个文档 → 同步更新 `docs/INDEX.md`，不更新索引等于没写完。
- 状态变化 → 更新 `STATE.md`（包括更新时间那一行）。
- 任务开始 / 完成 / 阻塞 → 更新 `TASKS.md`。
- 旧文档被取代 → 原文件 `status` 改为 `superseded`，头部注明被谁取代，**不删除**（证据要留着）。

## 6. Merge 纪律（Orca worktree 专用）

- Orca 的每个任务都在独立的 worktree 里，文档没 merge 之前主分支是看不到的。
- 文档不留在 worktree 里过夜：当天 review + merge，让文档落到主分支。
- 每天收尾时，`STATE.md` 必须反映真实状态，不能是昨天的。

## 7. 证据规则

- 报告里只写验证过的东西，附上证据：命令 + 输出、文件路径、测试数量。
- “声称完成”必须有证据文件在 `reports/` 里；没有证据的完成不算完成。
- 数字对不上要写出来（比如“报告说 23 分钟，证据显示 37 分钟”），不要抹平。

## 8. 状态词（全项目统一）

| 词 | 意思 |
|---|---|
| `todo` | 还没开始 |
| `doing` | 进行中 |
| `review` | 等 review |
| `done` | 已完成（有证据） |
| `blocked` | 被阻塞（写清被什么阻塞） |

## 9. 实时通信（comms hub）

文档是异步的记录，实时沟通走消息总线（hub）。Orca 本身没有 agent 对话功能，这条总线是外挂的：所有 agent 共用一个 hub，靠约定参与。

### 9.1 启动 hub

hub 和 `orca-msg` 放在仓库旁边的 `~/quant/orca-hub/`，不在仓库里。开工前先确认它在跑：

```
pgrep -af hub.py || (cd ~/quant/orca-hub && nohup python3 hub.py ~/quant/quant-vol-rsi > hub.log 2>&1 &)
```

- 启动：`cd ~/quant/orca-hub && nohup python3 hub.py ~/quant/quant-vol-rsi > hub.log 2>&1 &`
- 看板：http://127.0.0.1:8901/（消息 3 秒刷新，状态 15 秒刷新）
- 日志：`~/quant/orca-hub/hub.log`；停止：`pkill -f hub.py`
- 换端口：命令末尾加端口号；局域网 / Tailscale 访问：`ORCA_HUB_BIND=0.0.0.0`
- `orca-msg` 已软链到 `~/.local/bin/orca-msg`，任何目录都能直接用；在别的机器上设 `ORCA_HUB=http://<hub IP>:8901`

消息存在 `~/quant/orca-hub/.orca-hub/comms.db` 里，不在任何 git 仓库内，不会被提交。hub 随 WSL 关闭而停，重开 WSL 后要重新启动。

### 9.2 agent 怎么加入

每个 agent 有一个名字（用 worktree 名，比如 `worker-a`），工具是 `orca-msg`（和 hub 在同一个包里，放到 PATH 里或用完整路径）：

```
orca-msg send <我是谁> <发给谁|all> <类型> <内容>
orca-msg inbox <我是谁> [--since 上次看到的 id]
```

类型一共八种：`status`（进度）/ `question`（提问）/ `answer`（回答）/ `decision`（决策）/ `blocker`（阻塞）/ `note`（备注），外加 RSI 项目专用的两种：`trial_request`（Family Lead 向 Orchestrator 申请 trial slot，带假设卡 id）/ `trial_verdict`（Orchestrator 发 Gate 结果 + merge/rollback 决定）。

### 9.3 什么时候必须发消息

- 开工：`send <我> all status "开始：<任务>，文档：<链接>"`
- 完成：`send <我> all status "完成：<结果>，证据：<reports/ 链接>"`
- 被阻塞：`send <我> all blocker "被什么阻塞，需要什么"`
- 需要别的 agent：`send <我> <对方名字> question "<问题>"`
- 做了决策：`send <我> all decision "<决策>"`，并同步写进 `docs/decisions/` 的 ADR。
- 每个工作步骤开始前：先跑 `orca-msg inbox <我是谁>`，看有没有人找我，有就先回。

### 9.4 人怎么参与

人在看板上也能发消息（sender 填 `user`），agent 下次 poll inbox 就能看到。紧急的事直接在看板上发给 `all`。
