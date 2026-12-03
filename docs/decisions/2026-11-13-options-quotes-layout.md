# 决定：期权分钟报价表的分区与缺失一侧编码（2026-11-13，INFRA-A-000012，Infra Agent）

## 1. `options_quotes_1m` 按合约分区（`instrument=<合约>/year=`），不按 series/date

- 背景：任务建议 `series=<root>.<到期年月>/date=<日期>`。`Store.as_of(T, 合约)` 返回合约到 T 为止的**全部历史**；series-day 文件
  为保持 A7（文件内 event_time 单调）只能按分钟排序，一个合约的行分散在其生命期内每个 series-day 文件里。
- 实测（10 天样本复制）：series/date 每次合约读取 92–99 ms（每个 ≤ T 的 series-day 解码约 25 万行、约 45 MB），长寿命系列
  约 100 天时会是秒级且需要 GB 级缓存；按合约分区冷读 11–20 ms、热读约 1 ms、缓存 0.8 MB。全量（132 天）：冷读 144–152 ms、
  热读 3.5–5 ms、缓存 1 项 7.3 MB；`instruments()` 140 ms / 118 MB。
- 代价：87,632 个文件；1 分钟表上读整条到期链（904 合约）冷读 8.2 s。横截面读用 `options_quotes_marks`（28 ms）。
- 时间戳列和 `source_seq` 用 DELTA_BINARY_PACKED（每行 24.5 → 2.65 字节，全表 2.3 GB）。

## 2. 2025 年缺失一侧的 NaN 编码（协调者裁定，2026-11-13）

- 2025-02-21 起厂商把缺失的一侧写成 NaN（之前写 0）。NaN 买价且卖价 > 0 → 存为 bid = 0、bid_size 0，保留（504,710 行，
  manifest 每日 `no_bid_from_nan`）；NaN 卖价 → 隔离（`null_ask` 13,479 行，`empty_book` 127,386 行），与 2025 年前
  ask ≤ 0 的处理一致。"bid 0 = 无买价、卖单不可成交"对全部 132 天成立。

## 3. marks 与 1m 共用 source 字符串

- 两张表都写 `databento.opra.spx_cbbo_1m`，marks 行与其复制的 1m 行 `source_seq` 相同（可追溯）；`Store.append` 按非空
  `sample` 列把行路由到 `options_quotes_marks`（`ingest.SOURCE_ALT_TABLES`）。

详见 `docs/infra/store.md` INFRA-A-000012。
