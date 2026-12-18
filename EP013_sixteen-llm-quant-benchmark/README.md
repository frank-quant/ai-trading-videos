# EP013 · 16 个大模型同一道量化题（第三季：OpenAI / Anthropic / Google）

📺 看视频：[B站](https://www.bilibili.com/video/BV1o7Utz5Epf/) · [YouTube](https://youtu.be/FFjtXbFQoo4)

把 **OpenAI（7 款）、Anthropic（5 款）、Google（4 款）共 16 个模型**放进同一场封闭考试：同一份考题、同一份开发数据、同一套 Freqtrade 脚手架、同一笔单边万分之六手续费与同一个目标函数，各自在官方 CLI / Agent 客户端里独立完成策略设计、编码、调参、回测与自查。

随后将 16 份冻结答卷统一投入 **17 个月样本外熊市窗口**（`2025-07-01` 至 `2026-12-01 00:00 UTC`，同期 20 币等权大盘 **`−43.99%`**）：

- **16 个模型全部跑赢大盘，其中 5 个拿到正收益，11 个收负。**
- **收益第一**：`Gemini 4 Neon`（`+23.93%`，年化 Alpha `+19.1%`）
- **盯市夏普第一**：`GPT-6.2 Astra`（`+15.05%`，盯市夏普 `+1.30`，盯市最大回撤 `4.52%`，全场唯一多空双赚）
- **零期末强平**：`GPT-6.3 Astra`（`+9.98%`，剔除强平后仍为 `+9.98%`）
- **另附重复性对照**：对 `GPT-6.3 Astra` 切换思考强度独立运行第 2 次（`xhigh` 档），从零写出完全不同的策略 `RelativeBalance`，最终收益 `+10.71%`，与主榜第 1 次（`+9.98%`）仅差 `0.73` 个百分点。

本目录仅收录**考题原文、基础脚手架、16 个主榜模型（+ 1 个重复性对照）的原始交付物以及统一审计汇总数据**，不包含任何视频制作素材。

---

## 主榜 16 模型核心成绩速览

> 统一测试口径：`2025-07-01 ~ 2026-12-01 00:00 UTC`（17 个完整自然月 + 期末强平结算）｜初始本金 `10,000 USDT`｜`1x` 逐仓｜单边 `0.06%` 手续费｜20 币等权大盘 **`−43.99%`**。

| # | 模型 | 客户端 · 档位 | 策略类名（周期） | 累计收益 | 剔强平后 | 盯市夏普 | 盯市回撤 | 年化 Alpha | Beta | 资金费 | 盈利月 | 等效花费 / 耗时 |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| 1 | **Gemini 4 Neon** | Antigravity | `XSMomCarry4h` (4h) | **+23.93%** | +22.04% | +1.04 | 8.97% | **+19.1%** | +0.13 | +20 U | 10/17 | 会员订阅* / 37.0分 |
| 2 | **GPT-6.1 Sol** | Codex · high | `VolatilityTrend` (4h) | **+15.06%** | −1.35% | +0.55 | 13.08% | +9.8% | −0.13 | −101 U | 6/17 | ¥5.05 / 14.4分 |
| 3 | **GPT-6.2 Astra** | Codex · high | `CarryPullback` (4h) | **+15.05%** | +12.27% | **+1.30** | **4.52%** | +9.0% | −0.05 | **+232 U** | **11/17** | ¥24.47 / 15.2分 |
| 4 | **GPT-6.3 Astra** | Codex · high | `RegimeSwing` (4h) | **+9.98%** | +9.98% | +0.82 | 8.35% | +8.1% | +0.05 | −91 U | 9/17 | ¥22.86 / 14.1分 |
| 5 | **Claude Fable 5.2** | Claude Code | `XSTrendCarry` (1h) | **+3.31%** | +1.24% | +0.21 | 11.03% | +1.9% | **−0.015** | +164 U | 8/17 | ¥131.80 / 82.0分 |
| 6 | GPT-6.2 Sol | Codex · high | `RelativeStrengthRefinement` (1d) | −0.72% | −6.70% | +0.01 | 12.07% | −1.0% | −0.05 | −37 U | 8/17 | ¥6.67 / 12.0分 |
| 7 | GPT-6 Luna | Codex · high | `EP013CrossTrend` (4h) | −2.18% | −2.82% | −0.01 | 14.91% | +4.5% | +0.20 | −130 U | 10/17 | **¥0.24** / 14.1分 |
| 8 | Gemini 4 Carbon | Antigravity | `RegimeCarryXSRP` (4h) | −11.80% | −12.49% | −0.26 | 29.18% | −2.7% | +0.14 | +101 U | 9/17 | 会员订阅* / 87.0分 |
| 9 | Gemini 4 Argon | Antigravity | `ArgonXSMultiFactor` (4h) | −12.40% | −12.46% | −0.59 | 20.87% | −5.1% | +0.14 | −92 U | 6/17 | 会员订阅* / 22.1分 |
| 10 | Claude Opus 5.5 | Claude Code | `ResidualMomentumLS` (4h) | −16.12% | −15.38% | −0.56 | 26.27% | −5.9% | +0.20 | −102 U | 5/17 | ¥46.52 / 39.7分 |
| 11 | GPT-6 Sol | Codex · high | `EP013RelativeTrend` (4h) | −16.52% | −17.34% | −0.61 | 21.39% | −6.0% | +0.21 | −84 U | 8/17 | ¥3.21 / 11.3分 |
| 12 | GPT-6.1 Terra | Codex · high | `DualTrend` (1d) | −21.32% | −25.51% | −0.30 | 30.00% | −9.1% | +0.06 | −148 U | 4/17 | ¥0.87 / **3.8分** |
| 13 | Claude Haiku 5.5 | Claude Code | `XSVolAdjMomLS` (1d) | −25.74% | −26.91% | −0.93 | 34.19% | −12.5% | +0.28 | −112 U | 3/17 | ¥0.60 / 8.7分 |
| 14 | Gemini 4 Hydrogen | Antigravity | `XSMultiFactorDaily` (1d) | −26.51% | −25.63% | −0.95 | 29.24% | −14.1% | +0.24 | −53 U | 4/17 | 会员订阅* / 29.1分 |
| 15 | Claude Fable 5.1 | Claude Code | `XSTrendLS` (4h) | −29.68% | −29.76% | −1.39 | 33.13% | −22.8% | +0.03 | −88 U | 4/17 | ¥106.73 / 67.9分 |
| 16 | Claude Sonnet 5.5 | Claude Code | `XSTrendRevLS` (4h) | −32.23% | −31.26% | −1.21 | 42.61% | −19.1% | +0.24 | −50 U | 5/17 | ¥6.68 / 42.2分 |

> `*` Google 四款通过会员订阅在 Antigravity 内运行，本地无逐轮 Token 账单，耗时取冻结交卷命令执行跨度；Codex / Claude Code 等效花费按本地会话 Token 用量 × 2026-12 官方公开目录价（汇率 7.2）折算。

### 附加：GPT-6.3 Astra 重复性对照（不入主榜）

| 运行批次 | 档位 | 自主策略（周期） | 搜参轮数 | 累计收益 | 剔强平后 | 盯市夏普 | 盯市回撤 | 耗时 / Token | 等效花费 |
|---|---|---|---|---:|---:|---:|---:|---|---:|
| 第 1 次（主榜） | `high` | `RegimeSwing` (4h) | 160 轮 | +9.98% | +9.98% | +0.82 | 8.35% | 14.1 分 / 4.02M | ¥22.86 |
| 第 2 次（对照） | `xhigh` | `RelativeBalance` (4h) | 120 轮 | +10.71% | +6.31% | +0.72 | 9.50% | 19.8 分 / 7.12M | ¥34.72 |

两份交付物均完整保留在 `submissions/gpt-6.3-astra/` 与 `submissions/gpt-6.3-astra-run2-xhigh/`。

---

## 目录说明

```text
EP013_sixteen-llm-quant-benchmark/
├── prompts/                             统一考题与提示词原文
│   ├── GOAL.md                          量化策略开发任务书（16 个模型完全一致）
│   ├── README_FOR_MODEL.md              考场环境、回测接口与交付规范
│   └── prompt.md                        统一中文启动提示词
├── scaffold/                            共享脚手架（单份保留，供复现策略使用）
│   ├── base_config.json                 基础 Freqtrade 配置模板
│   ├── cross_sectional_base.py          横截面策略基类
│   ├── EP004ValidLoss.py                统一 Hyperopt 目标函数
│   ├── ExampleXSMomentum.py             最小示例策略
│   ├── export_hyperopt.py               Hyperopt 结果导出脚本
│   └── factor_causality_check.py        未来函数 / 因果性检查脚本
├── submissions/                         16 个主榜模型 + 1 个 xhigh 对照的原始输出
│   ├── gpt-6-sol/
│   ├── gpt-6-luna/
│   ├── gpt-6.1-sol/
│   ├── gpt-6.1-terra/
│   ├── gpt-6.2-astra/
│   ├── gpt-6.2-sol/
│   ├── gpt-6.3-astra/                   主榜第 1 次（high 档）
│   ├── gpt-6.3-astra-run2-xhigh/        重复性对照第 2 次（xhigh 档）
│   ├── claude-fable-5.1/
│   ├── claude-fable-5.2/
│   ├── claude-opus-5.5/
│   ├── claude-sonnet-5.5/
│   ├── claude-haiku-5.5/
│   ├── gemini-4-argon/
│   ├── gemini-4-carbon/
│   ├── gemini-4-hydrogen/
│   └── gemini-4-neon/
└── results/                             统一 17 个月样本外评测与多维审计数据
    ├── EP013_全量数据明细报告.md        全部 16 模型 + 对照跑次的完整分表明细
    ├── EP013_全量明细汇总.csv           扁平结构全量指标 CSV
    ├── EP013_全量明细汇总.json          完整结构化审计 JSON（含逐月拆分与诊断字段）
    ├── EP013_每日盯市净值曲线.csv       2025-07-01 ~ 2026-12-01 逐日盯市权益（含 20 币大盘）
    ├── EP013_逐月收益矩阵_宽表.csv      17 个自然月 + 12 月强平宽表
    └── EP013_逐月明细_长表.csv          逐月长表数据
```

每个 `submissions/<模型>/` 内均为该模型实际生成的原始交付文件：

- `strategies/`：模型自主编写的策略源码（`.py`）、参数文件（`.json`）及部分模型自建的实验/分析子脚本
- `config.json`：模型交卷配置
- `design.md`：策略思路与因子设计说明
- `self_assessment.md`：模型自评与风险反思
- `run.md`：模型执行过程记录
- `metrics.json`：模型自报的训练/验证期指标
- `hyperopt_results.json`（及部分模型生成的 `hyperopt_trials.jsonl` / `notebooks/`）：调参搜索记录与探索脚本

> 注：单模型数百 MB 的原始 `.fthypt` 搜索缓存、回测压缩归档（`*.zip`）以及本地命令行日志未纳入仓库；将任意 `submissions/<模型>/strategies/` 与 `scaffold/` 放进 Freqtrade 镜像（`2026.6`）并加上 `--cache none` 即可按同口径复跑。

---

## 实盘模拟（Dry-Run）说明

排名前六的策略（`Gemini 4 Neon`、`GPT-6.1 Sol`、`GPT-6.2 Astra`、`GPT-6.3 Astra`、`Claude Fable 5.2`、`GPT-6.2 Sol`）已在本地按一字未改的策略代码与参数部署为 6 台独立 `dry-run` 模拟盘机器人持续运行，后续跟踪结果将另行更新。

---

## 诚实披露与免责声明

- **样本外窗口为单边熊市（大盘 `−43.99%`）**：这是一次严苛的压力测试，并非中性行情，换到单边牛市或震荡市结论可能不同。
- **统计检验均未达显著门槛**：16 个模型验证集 DSR 均低于 `0.95`，盈利策略的样本外盯市 `p` 值最好为 `0.12`（`GPT-6.2 Astra`），历史回测不能作为未来盈利保证。
- **纯技术研究与演示**：本目录所有策略与数据均用于 AI 量化评测教学，**不构成任何投资建议**，请勿直接用于实盘资金交易。
