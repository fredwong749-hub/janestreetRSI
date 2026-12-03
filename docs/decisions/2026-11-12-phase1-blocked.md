# Phase 1 状态与人决定（2026-11-12 17:00 PST，协调/裁判会话 #3）

## 事实
- 19 个假设在免费数据 + OPRA SPX 期权日线上按预承诺 KILL 规则关闭，0 试验，N = 0（账本 seq 0–114 链完整）。
- 期权日线（options_daily，53,794 个 SPX 根合约，2020-01..2025-06，无 SPXW）今天入库并打通引擎与裁判（INFRA-A-000011、INFRA-B-000007、JUDGE-OPTIONS），四场期权辩论全部 KILL：
  - F3-000005 平值跨式：无机制（σ²_ATM − RV t −0.39）；溢价在翼部（VIX² − RV t 4.0 剔除 2020-03）。
  - F1-000003 delta 对冲跨式：成本主导 / 单时代（1x/2x/3x SR 0.46/0.13/−0.20）。
  - F3-000006 1/K² 翼部阶梯：可交易带（0.80–1.10F）内溢价 t 1.35；约 41% 溢价在 0.80F 以下，日线无成交打印。
  - F3-000007 KNS 静态偏度：溢价确认（t −4.44）但 delta 对冲后毛利≈0。
- 两个历史近失书的重放（harness-eval-dev docs/decisions/2026-11-12-nearmiss-replay.md）：**任何 D10/D9 修订都救不回它们**。F2-000003 G2 在 gaussian_null ×1.5 下仍差 0.49 pp 且 D6（t 2.93）失败；F3-000003 G2 在 D9 在场日（ES 3.35 sd）、D10（25% 地板）与 D6（t 2.39）上失败。rubric v2.2 对这两张卡是空问题。

## 三个选项（互斥，由人选）
| 选项 | 内容 | 成本 | 重开什么 | 裁判意见 |
|---|---|---|---|---|
| A 数据 | Databento OPRA `cbbo-1m` 或 `tcbbo`（SPX 深度 OTM 看跌与 ITM 腿的报价；补 F3-000006 的 0.80F 以下 41% 溢价与 F1-000003 的无打印腿） | 需报价（量大，估计数百美元；先用 metadata 报价，不花钱） | F3-000006 全阶梯版、F1-000003 | 唯一有机制证据支撑的方向（翼部溢价 t 4.0、HAR4 增量 t 2.29） |
| A′ 数据 | 日内 VX（Databento XCBF.PITCH 1 分钟，$309） | $309 | F3 日内 VX 分支（F3-000001/2 的 reopen 条件之一） | 机制证据弱于 A：日线 VX 书已在 D9/D10/D6 上死，日内只改成本与执行 |
| B 规则 | 签 rubric v2.2（D10 gaussian_null / D9 零假设） | 0 | 重放显示：对现有近失书无效 | 不建议单独做 |
| C 结束 | Phase 1 记为有记录的负结果：harness（A/B/C 满分、D 表接口、账本、lockbox 构建流程）为交付物 | 0 | — | 诚实选项；研究结论本身有价值（溢价在翼部且不可在日线上交易） |

## 与选项无关、现在就需要人做的
1. `sudo -u judge ~/quant/harness-eval/scripts/freeze.sh`（冻结版 MANIFEST 失配，所有正式门检停摆；下次 judge_sync 必须带 dev fc8fbad 及之后）。
2. `sudo bash ~/quant/harness-eval-dev/scripts/human_sudo_steps_2026-11-12.sh`（incoming → lockbox：含 OPRA DBN；账本 chattr +a；暂存清理）。
3. `/mnt/c/Users/fredw/.claude/settings.json` 的 16 条 hook 命令被 Orca 改回 Windows 路径；非阻塞，但建议恢复 WSL 中继脚本。

## 选项 A 的实际报价（Databento metadata，2026-11-12 17:20 PST，未下单）
| 数据 | 范围 | 报价 | 解决什么 |
|---|---|---|---|
| OPRA.PILLAR `cbbo-1m`（每分钟合并最优买卖价） | 65 个月度周期的入场日 + 到期日 ≈ 130 个交易日（按日报价 $0.41–0.44） | **≈ $55** | 入场/到期的成交按报价定价（F3-000006 的 0.80F 以下阶梯、F1-000003 的 ITM 腿）；持仓日标记仍用日线收盘（K0-c 警告保留） |
| `cbbo-1m` | 2022-07..2025-06 每个交易日 | ≈ $300（按全程比例估） | 溢价显著时代（t 2.13）全程报价标记；D7 MinTRL 在 3 年样本上可能绑死 |
| `cbbo-1m` | 2020-01..2025-06 每个交易日 | **$548.37** | 彻底消除 K0-b/K0-c |
| `tcbbo`（逐笔成交附带 BBO） | 单日 $0.34；2020 起全程不可用（schema 起始晚于 2020） | — | 同上，范围受限 |
| `cmbp-1`（逐笔盘口） | 单日 $3.65–5.49 | 全程数千美元 | 不需要 |
| `ohlcv-1h` | 全程 $201.57 | — | 不解决无打印行权价，不建议 |
最小方案 ≈ $55，需核对 Databento 门户余额（OPRA 购买后余额约 $0–5，可能需充值）。

## 若选 A：协调者下一步（不花钱部分可自动做）
- 用 Databento metadata 报价 OPRA.PILLAR `cbbo-1m` / `tcbbo` / `cmbp-1`，SPX.OPT parent，仅月度到期周的入场日与到期日（按需裁剪到几十个交易日），给出精确美元数再等批准。
- 报价落地后：INFRA-A-000012 `options_quotes` 入库 → F3-PANEL-006 重开 F3-000006 全阶梯 + F1-000003。
