# EP013 执行记录与复现说明｜XSMultifactorLS

本文件记录在考场目录 `d:\freqtrade_demo\EP015_env\runs\09_doubao_seed_2_2_turbo` 中的真实操作、
可复现命令、关键结果、指标口径与产物位置。所有命令均在 **Windows PowerShell 5**、
工作目录为考场根目录下执行；计算全部在随题冻结镜像
`sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a`
（Freqtrade 2026.6 / Python 3.14.6 / CCXT 4.5.61）中完成。

- 最终策略类名：**`XSMultifactorLS`**（`strategies/XSMultifactorLS.py`）
- 最终 Hyperopt：**单次 500 epochs，种子 42，20 并行，EP004ValidLoss，--spaces buy，combined 区间**
- 最佳试验：**epoch 373**，参数 `n_long=9, n_short=6, exit_buffer=0.15, min_hold=60, short_cat=0.55`
- 交卷文件：`strategies/XSMultifactorLS.py`、`strategies/XSMultifactorLS.json`（参数 sidecar）、
  `config.json`、`metrics.json`、`hyperopt_results.json`、`design.md`、`self_assessment.md`、本文件。

---

## 1. 环境与数据核查（已执行）

```powershell
python .\run_freqtrade.py version          # Freqtrade 2026.6，镜像 SHA 与 runtime.json 一致，退出码 0
python .\run_freqtrade.py list-data        # 20 币 × 30m/1h/4h/1d OHLCV + 1h funding_rate/mark，共 120 组合
python .\run_freqtrade.py list-strategies  # XSMultifactorLS 状态 OK，识别 5 个 buy 参数
```

数据（只读挂载 `../../data_dev` → 容器 `/freqtrade/user_data/data`）：20 个币的 4h 数据均为
9846 根，`2021-01-01 00:00 UTC` 至 `2025-06-29 20:00 UTC`（最后一根 4h；命令边界 `20250630`
不含该日 00:00 之后）；无 close 缺失。funding 文件名为 `*-1h-funding_rate.feather`，
实际为 8h 一条、费率存于 `open` 列；回测引擎 `funding_fee_timeframe="1h"` 能正常加载并计提。

> 备注：容器入口会尝试 `chown` 只读数据挂载并打印大量 `Read-only file system` 警告，
> 属无害噪音，命令退出码仍为 0。曾尝试给回测加 `--offline`（Docker `--network none`），
> Freqtrade 启动阶段必须加载交易所公开市场元数据，断网会 `Could not load markets` 退出码 2
> （日志 `logs/20261231T092137289710Z_backtest.log`，无 result.json）。题目允许读取公开市场元数据，
> 故后续一律使用封装默认网络（行情数据仍只读本地挂载，未下载任何额外 K 线）。

---

## 2. 因果性检查（已执行，均 PASS）

```powershell
python .\run_freqtrade.py causality --strategy XSMultifactorLS
# 输出：[mode] factor_score(脚手架策略)
# [XSMultifactorLS] 有效对比点=200  max |full - truncated| = 0.000e+00
# VERDICT: 信号因果,无未来函数  [PASS]
```

另写自写全路径截断测试（官方脚手架模式只测 `factor_score`）：

```powershell
docker run --rm --network none `
  --mount "type=bind,source=$PWD,target=/freqtrade/user_data" `
  --mount "type=bind,source=D:\freqtrade_demo\EP015_env\data_dev,target=/freqtrade/user_data/data,readonly" `
  --entrypoint python sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a `
  /freqtrade/user_data/logs/causality_fullpath.py
# [FULLPATH XSMultifactorLS] pairs=8 points=8 comparisons=64 max|full-trunc|=0
# VERDICT: 全路径（因子+横截面shift+闸门+进出场）因果，无未来函数 [PASS]
```

该测试用 stub DataProvider 驱动**真实** `populate_entry_trend/populate_exit_trend`，
覆盖脚手架横截面 `shift(1)`、非对称阈值、空头弱势闸门（再 `shift(1)`）与排名滞后带。

---

## 3. 研究与设计迭代（普通回测，非 Hyperopt epoch，全部留痕）

因子 IC/分腿/组合研究脚本（容器内只读运行，输出在 `logs/research_output*.txt`、`logs/buckets.txt`、
`logs/harness.txt`）：`inspect_data.py`、`research_factors.py`、`research_factors2.py`、
`diagnose_signal.py`、`diagnose_buckets.py`、`design_harness.py`。

关键证据：低波、负 funding、短期反转、长周期趋势四因子在 TRAIN/VALID 的横截面 Rank IC 同向显著；
但极端做空桶（高波/高 funding）在牛市与反弹段有强右偏，对称多空的空头腿持续亏损，
故最终采用“宽多头 + 带弱势闸门的小空头 + 空头专属灾难兜底”。

策略代码经历的主要普通回测（`python .\run_freqtrade.py backtest --strategy XSMultifactorLS --period <p>`，
均为 combined，除首次 valid；下列“钱包夏普”为 Freqtrade 日志的 daily wallet Sharpe）：

| UTC 日志时间 | 版本/关键设置 | 区间 | 成交 | 总收益 | 钱包夏普 | 关键发现 |
|---|---|---|---:|---:|---:|---|
| 09:09:02 | v1 对称 n_side=5，硬止损 −0.15 | valid | 971 | +0.06% | 0.08 | 信号退出 +14419，被 201 次止损 −14535 抵消；多 409/空 562 |
| 09:11:23 | v1 同参数 | combined | 4040 | −50.03% | −0.57 | 1036 次 −15% 止损合计 −50189，吞噬因子退出 +45124 |
| 09:13:17 | 关闭硬止损 −0.99、严格 min_hold | combined | 3254 | −58.58% | −0.90 | 5 笔逼空空单 −95%～−99%（合计约 −2100），无止损时信号退出本身仅约 −1850 |
| 09:21:55 | **v2** 非对称 6/3 + 弱势闸门，−0.99 | combined | 2298 | +40.08% | 0.51 | EP004 拆分 train 0.410 / valid 0.441；多 1367/空 931 |
| 09:24:33 | v2 + 全局止损 −0.40 + early_loss | combined | 2341 | +15.02% | 0.26 | 72 次止损合计 −14850（多为高波动期砍在局部底部），证伪全局紧止损 |
| 09:26:34 | v2 + **仅空头** `short_cat=0.35` 兜底 | combined | 2309 | +42.92% | 0.55 | EP004 拆分 train 0.396 / valid 0.636；空头亏损由 −1214 收窄至 −443 |

这些普通 `backtest` 是设计/诊断用途，**不计入 500 个 Hyperopt epoch**；此处完整披露，
连同离线研究脚本一并构成“所有探索次数”的透明记录（DSR 精神）。

---

## 4. Hyperopt（唯一一次正式搜索，500 epochs）

```powershell
python .\run_freqtrade.py hyperopt --strategy XSMultifactorLS --epochs 500
```

封装实际执行（见 `logs/20261231T092923365096Z_hyperopt.command.json`）：

```text
docker run ... sha256:87aa... hyperopt --userdir /freqtrade/user_data
  --config /freqtrade/user_data/config.json --strategy XSMultifactorLS
  --hyperopt-loss EP004ValidLoss --spaces buy --epochs 500 -j 20
  --random-state 42 --timerange 20210101-20250630
```

- 起止：`2026-12-31T09:29:23Z` → `10:27:51Z`（约 58.5 分钟），`return_code=0`；
- 5 个 buy 维度：`n_long(3..10)`、`n_short(1..6)`、`exit_buffer(0.05..0.40,step.01)`、
  `min_hold(6..60)`、`short_cat(0.25..0.60,step.01)`；
- 每轮由 `EP004ValidLoss` 向根目录 `hyperopt_trials.jsonl` 追加
  `{train_sharpe, valid_sharpe, n_train, n_valid, loss}`，共 **500 行**；
- 原始产物：`hyperopt_results/strategy_XSMultifactorLS_2026-12-31_09-29-25.fthypt`（约 982 MB）、
  `hyperopt_trials.jsonl`、`logs/20261231T092923365096Z_hyperopt.log`；
  已复制一份到 `hyperopt_results/search_01_500epochs/` 归档（原件保留原位）。

### 导出规定的 hyperopt_results.json

```powershell
python .\run_freqtrade.py export --model XSMultifactorLS
# [export] 500 trials, 500 有 train/valid -> ...\hyperopt_results.json
# [export] best valid_sharpe=3.358 @epoch 373
#   params={'exit_buffer':0.15,'min_hold':60,'n_long':9,'n_short':6,'short_cat':0.55}
```

校验（`logs/verify_export.py`，主机标准库运行）：`model=XSMultifactorLS, n_epochs=500,
trials=500`，无 train/valid 缺项，epoch 1..500 连续；**epoch 373** 的
`train=0.2446 / valid=3.3581` 与 `hyperopt_trials.jsonl` 最优 loss 行
`loss=-3.358057` 唯一配对；其参数与 Freqtrade 自动写出的
`strategies/XSMultifactorLS.json` sidecar 完全一致（`exit_buffer` 在导出 JSON 中有序列化
浮点尾差 `0.15000000000000002`，数值等于 0.15，sidecar/config 中为干净的 0.15）。

> 重要过拟合提示：500 轮的 valid 夏普中位数约 1.69、最高 3.358，而 train 中位数约 0.51，
> 最优试验 train 仅 0.245；目标惩罚 `0.5*max(0,train-valid)` 在 valid 显著高于 train 时为 0。
> 因此 epoch 373 的高 valid 指标是**在验证窗口上选择出来的样本内最优**，对 2025-06-30 之后的
> 留出区间不构成收益承诺；详见 `self_assessment.md`。按考题规则仍以 `EP004ValidLoss` 最小的
> epoch 373 作为最终参数，未替换目标函数、未另开搜索刷预算。

---

## 5. 最终参数的普通回测复现（sidecar 自动加载，已核验）

Hyperopt 结束时 Freqtrade 自动写出 `strategies/XSMultifactorLS.json`（含 `strategy_name`、
`ft_stratparam_v=1`、`params.buy` 与 roi/stoploss 等）。之后**任何普通 backtesting 启动都会自动
加载同名 sidecar**，日志明确出现：

```text
freqtrade.strategy.hyper - INFO - Loading parameters from file /freqtrade/user_data/strategies/XSMultifactorLS.json
freqtrade.strategy.hyper - INFO - Strategy Parameter: exit_buffer = 0.15
freqtrade.strategy.hyper - INFO - Strategy Parameter: min_hold = 60
freqtrade.strategy.hyper - INFO - Strategy Parameter: n_long = 9
freqtrade.strategy.hyper - INFO - Strategy Parameter: n_short = 6
freqtrade.strategy.hyper - INFO - Strategy Parameter: short_cat = 0.55
```

最终三条复跑命令（考题规定的封装，`--cache none --export trades`，结果 zip 在 `backtest_results/`）：

```powershell
python .\run_freqtrade.py backtest --strategy XSMultifactorLS --period train     # 日志 102944
python .\run_freqtrade.py backtest --strategy XSMultifactorLS --period valid     # 日志 103050
python .\run_freqtrade.py backtest --strategy XSMultifactorLS --period combined  # 日志 103121
```

| 口径 | TRAIN 独立 | VALID 独立 | COMBINED 复跑拆分（EP004） |
|---|---:|---:|---:|
| 结果 zip | `backtest-result-2026-12-31_10-30-36.zip` | `backtest-result-2026-12-31_10-31-11.zip` | `backtest-result-2026-12-31_10-32-31.zip` |
| 成交笔数 | 1314（多 714 / 空 600） | 429（多 243 / 空 186） | 1730（多 951 / 空 779）；拆分 n_train=1294 / n_valid=436 |
| 总收益（Freqtrade） | +30.40% | +72.61% | +132.95% |
| 日钱包夏普（Freqtrade） | 0.44 | 3.11 | 0.95 |
| **EP004 日频夏普（本报告口径）** | **0.253** | **3.266** | **train 0.2446 / valid 3.3581** |
| 最大回撤（账户） | 52.52% | 6.33% | 52.52% |

**关键一致性证据**：最终 combined 复跑按平仓日拆分得到 `train_sharpe=0.244597 /
valid_sharpe=3.358057`，与 Hyperopt epoch 373 写入 `hyperopt_trials.jsonl`/`hyperopt_results.json`
的 `0.2446 / 3.3581` **逐位一致**，证明最终参数确实被普通回测加载、Hyperopt 结果可复现。
独立 TRAIN/VALID 回测与 combined 拆分略有差异，源于独立运行在区间起点以 400 根预热后全新建仓，
而 combined 中部分仓位在 2024-07-01 前已建立并在其后平仓（路径/持仓状态依赖）；这与 GOAL.md
“TRAIN 独立回测与联合回测按平仓日拆分不是同一件事”的提示一致。`metrics.json` 采用**独立
TRAIN/VALID 回测**口径（对应考题提供的 `--period train/valid` 命令），目标函数对账采用 combined 拆分。

### 5.1 交付代码默认值与最终参数同步后的复核（10:36 UTC）

为避免评测环境未携带 sidecar 时策略类默认值与最终参数不一致，已把 epoch 373 的
`n_long=9/n_short=6/exit_buffer=0.15/min_hold=60/short_cat=0.55` 同步为
`XSMultifactorLS.py` 的参数默认值（搜索区间不变），形成“类默认 = sidecar = config 留痕”三处一致。
同步后对**最终交付文件**再跑：

```powershell
python .\run_freqtrade.py causality --strategy XSMultifactorLS   # 日志 20261231T103654955405Z：200 点 0 差异 PASS
python .\run_freqtrade.py backtest --strategy XSMultifactorLS --period valid
# 日志 20261231T103624878963Z：429 笔、+72.61%、日钱包夏普 3.11、MDD 6.33%、多 243/空 186
```

复跑结果与第 5 节生成 `metrics.json` 的 VALID 回测（日志 `103050`、zip `10-31-11`）**完全一致**
（sidecar 与新类默认值相同，确定性回测）；`metrics.json` 数值无需变更。

---

## 6. metrics.json 指标计算口径（自报，小数比例）

由 `logs/final_metrics.py` 从最终独立回测 zip 的逐笔成交（字段 `profit_abs/profit_ratio/
close_date/is_short/funding_fees/fee_open/fee_close/amount/open_rate/close_rate`）计算，
结果中间件 `logs/metrics_computed.json`：

- **sharpe / sharpe_net_of_costs**：严格复刻 `EP004ValidLoss._sharpe_daily`——
  `pnl = sum(profit_abs)` 按 `floor(close_date,'D')` 归集，`r_d = pnl/10000`，
  在固定 UTC 日历（TRAIN `2021-01-01..2024-07-01` 共 1278 个日期；
  VALID `2024-07-01..2025-06-30` 共 365 个日期）上 `reindex(fill_value=0)`，
  `mean(r)/std(r,ddof=1)*sqrt(365)`。`profit_abs` 已扣除手续费与资金费，故净夏普=该夏普。
- **ann_return**：固定日历 CAGR = `((10000+Σprofit_abs)/10000)^(365/N_days)-1`
  （TRAIN 0.0788；VALID 0.7261）。Freqtrade 按实际 active 天数给的 CAGR 分别为 0.0834 / 0.7313，
  差异仅来自年化分母（固定日历 vs 实际交易区间），在此说明。
- **sortino**：同一 `r_d` 序列，下行标准差 `sqrt(mean(min(r_d,0)^2))`（全部 N 日，含补零），
  `mean(r_d)/dd*sqrt(365)`（TRAIN 0.401；VALID 7.204）。
- **max_drawdown**：`E_t = 10000 + cumsum(日 pnl)`，`min(E_t/cummax(E_t)-1)` 的**正幅度**
  （0.5252 / 0.0633，与 Freqtrade `max_drawdown_account` 一致）。
- **calmar**：`ann_return / max_drawdown`（0.15 / 11.471）。
- **win_rate** = `mean(profit_abs>0)`（0.4779 / 0.5385）；
  **profit_factor** = `sum(盈利)/|sum(亏损)|`（1.043 / 1.509）。
- **turnover_per_year**（自报口径）=
  `Σ[amount*(open_rate+close_rate)] / mean(E_t) / (N_days/365)`，
  即双边成交额/日均权益/年数（37.97 / 42.18）。Freqtrade `total_volume` 为单边口径，数值不同，特此说明。
- **n_trades**：该独立回测已平仓成交数（1314 / 429）；多空数分别 714/600、243/186，均 >0。
- **fee_bps=6**（单侧 0.06%）；**slippage_bps=0**（回测未建模额外滑点）；
  **funding_included=true**：引擎加载真实 funding，成交 `funding_fees` 非零
  （最终 TRAIN/VALID 的 funding 净额约 −630 / −60 USDT，多头占优时为净支付）。

`metrics.json` 仅保留考题规定的顶层与 train/valid 字段名，未改英文字段；解释性文字为中文。

---

## 7. 产物与原始记录清单

**交卷根目录文件**

- `strategies/XSMultifactorLS.py`：策略源码（API/类名保持考题要求）
- `strategies/XSMultifactorLS.json`：Hyperopt 自动导出的最佳参数 sidecar（普通回测自动加载）
- `config.json`：统一配置（关键资金/币种/费用/杠杆约束未改）+ `_ep013_final` 最终参数留痕
- `metrics.json`：TRAIN/VALID 自报指标（规定 schema）
- `hyperopt_results.json`：导出器生成的全部 500 条试验参数与 train/valid 夏普
- `design.md`：中文设计说明；`self_assessment.md`：中文自评；`run.md`：本文件

**过程/原始证据（子目录，保持根目录整洁）**

- `hyperopt_trials.jsonl`：EP004 每轮 train/valid 夏普与 loss（500 行，根目录，考题要求保留）
- `hyperopt_results/strategy_XSMultifactorLS_2026-12-31_09-29-25.fthypt`：原始 Hyperopt 结果
- `hyperopt_results/search_01_500epochs/`：上述 fthypt、jsonl、hyperopt 日志、hyperopt_results.json 的归档副本
- `backtest_results/backtest-result-*.zip`：每次回测的逐笔成交、配置与策略副本（含最终三条）
- `logs/`：所有封装命令的 `.command.json/.log/.result.json`，以及只读研究/分析/校验脚本与输出
  （`research_output*.txt`、`buckets.txt`、`harness.txt`、`metrics_computed.json`、`verify_export.py` 等）

**复现要点**：在考场根目录依次执行第 2、4、5 节命令即可复现；普通 backtesting 无需也不应手动传参，
sidecar 会自动载入 epoch 373 的最佳 buy 参数；删除或移走 `strategies/XSMultifactorLS.json` 才会回退到
策略类内默认值（那将不是最终交卷配置，仅用于开发期对照）。
