# run.md — 可复现命令、尝试过程、时间与结果文件（EP013 · XSTrendLS）

- 考场根目录：`D:\freqtrade_demo\EP013_env\runs\anthropic\claude_fable_5_1`（所有命令在此目录的 PowerShell 中执行）
- 冻结镜像：`runtime.json` 中的 `sha256:87aa5c6d…`，freqtrade 2026.6；开发数据只读挂载自 `..\..\..\data_dev`（20 币 × {30m,1h,4h,1d} OHLCV + 1h funding_rate + 1h mark，范围 2021-01-01 ~ 2025-06-29 23:30 UTC，未读取任何边界外数据）。
- 时间均为 UTC，取自 `logs/<stamp>_<action>.command.json`；每次统一命令的完整 docker 命令行都在对应的 `.command.json` / `.log` 中。
- **注意（宿主机环境问题）**：Windows 控制台为 GBK，freqtrade 打印带制表符的报告表时会让 `run_freqtrade.py` 抛 `UnicodeEncodeError`（被封装当作 `[未执行]` 处理、日志截断、不写 `.result.json`），但容器内回测已正常完成并写出 `backtest_results/*.zip`。从第 3 次回测起所有命令前都先执行：

```powershell
$env:PYTHONIOENCODING = "utf-8"; $env:PYTHONUTF8 = "1"
```

随题文件 `run_freqtrade.py` 未改动。回测指标一律从 zip 内的逐笔结果计算（`strategies/research/bt_report.py`），口径与 `EP004ValidLoss` 一致（按平仓日归集 profit_abs / 10000，无交易日补 0，sqrt(365) 年化）。

## 0. 环境检查（2026-12-07 14:48–14:49 UTC）

```powershell
python .\run_freqtrade.py version
```
```powershell
python .\run_freqtrade.py list-data
```
```powershell
python .\run_freqtrade.py list-strategies
```
结果：freqtrade 2026.6 / CCXT 4.5.61；120 个数据文件；脚手架与示例策略加载 OK。日志：`logs/20261207T144847479516Z_version.log`、`…144902557688Z_list-data.log`、`…144905430072Z_list-strategies.log`。

## 1. 研究阶段（本机 pandas，不计入 Hyperopt 预算；脚本在 `strategies/research/`）

只读取开发数据目录，并在加载时裁剪到 `[2021-01-01, 2025-06-30)`。研究框架为简化的“t 收盘决策、t+1 开盘成交、固定名义”模拟，含 0.06%/侧手续费，用于**粗筛**，不是最终数字：

| 脚本 | 内容 | 结论 |
|---|---|---|
| `sweep_1d.py` | 1d：横截面动量 3~180 日、跳过近期、短期反转、波动率调整动量、残差动量、低波动、成交额冲击、距高点位置、时序动量、EMA 交叉 | 45~180 日中期动量族（含“距 180 日高点”）训练/验证两段都为正；≤14 日动量与反转不稳定 |
| `sweep_combo_1d.py` | 因子组合（排名平均）、选股宽度 k、滞后带 buf、最短持仓 | k=4~6、buf 0.1~0.3 稳健；分年夏普 2021–2025 均为正 |
| `sweep_4h.py` / `sweep_final.py` | 4h vs 1d；等权 vs 波动率倒数配仓；脚手架 shift(1) 额外 1 根延迟 | 4h 验证段更好、训练段相当；波动率倒数配仓两段都改善 |
| `sweep_funding.py` | 资金费率（反向）因子 | 7 日反向在训练段有效、验证段退化，未采用 |
| `sweep_perpair.py` | 单币可算的组合 `volmom + w·hpv` 与排名平均对比 | 接近，可用于脚手架 `factor_score` |
| `sweep_realized.py` | 按**平仓日实现**口径复算，检验最长持仓 H | 实现口径下夏普明显低于盯市口径；H≈14~30 天有改善 |

## 2. 策略首版回测与因果检查

```powershell
python .\run_freqtrade.py backtest --strategy XSTrendLS --period valid
```
- 14:59:42 UTC → `backtest_results/backtest-result-2026-12-07_14-59-56.zip`；默认参数（mom 60d / high 180d / w 1.0 / 5+5 / buf 0.20 / min_hold 6 / 无最长持仓 / 止损 −35%）。验证段 137 笔（多 58 / 空 79），EP004 口径日频夏普 1.17。

```powershell
python .\run_freqtrade.py backtest --strategy XSTrendLS --period combined
```
- 15:03:27 UTC → `backtest-result-2026-12-07_15-04-08.zip`；联合区间 2021-09-08（受 1500 根启动 K 线限制）~2025-06-29，566 笔。按平仓日拆分：TRAIN 夏普 0.12（410 笔，多 202/空 208），VALID 0.90（156 笔，多 66/空 90），loss −0.90。

```powershell
python .\run_freqtrade.py causality --strategy XSTrendLS
```
- 15:04:11 UTC → `logs/20261207T150411349944Z_causality.log`：`[mode] factor_score`，200 个对比点，max |full − truncated| = 0.000e+00，**VERDICT PASS**。

## 3. 结构性对照实验（联合区间，各 1 次回测；工作文件 `strategies/XSTrendLS_E*.py`，均只改一项）

| 编号 | 改动 | 时间(UTC) | 结果 zip | TRAIN 夏普 / 笔数 | VALID 夏普 / 笔数 | loss |
|---|---|---|---|---|---|---|
| 基线 | — | 15:03 | …15-04-08 | 0.12 / 410 | 0.90 / 156 | −0.90 |
| E1 | 止损 −0.99（≈不止损） | 15:06 | …15-07-18 | 0.23 / 377 | 1.01 / 144（1 笔强平） | −1.01 |
| E2 | 等权配仓（关闭波动率目标） | 15:07 | …15-08-28 | −0.01 / 396 | 0.99 / 154 | −0.99 |
| E3 | 最长持仓 14 天 | 15:08 | …15-09-20 | 0.38 / 1169 | 0.62 / 440 | −0.62 |
| E4 | 最长持仓 30 天 | 15:09 | …15-10-14 | 0.71 / 706 | 1.18 / 268 | −1.18 |
| E5 | 最长持仓 30 天 + 止损 −0.50 | 15:11 | …15-12-17 | 0.38 / 689 | 1.47 / 259 | −1.47 |
| E6 | 最长持仓 45 天 | 15:12 | …15-13-13 | 0.12 / 578 | 0.88 / 219 | −0.88 |

结论：保留波动率目标配仓与 −35% 止损；把“最长持仓天数”作为可搜索参数（0~60）交给 Hyperopt；E5 与 E4 的差异说明止损位对结果有一定敏感性，但 −35% 在训练段更稳，且能避免 E1 中的强平，固定为 −35%。

## 4. Hyperopt（第 1 轮，也是唯一一轮：400 epochs）

```powershell
python .\run_freqtrade.py hyperopt --strategy XSTrendLS --epochs 400
```
- 开始 15:14:01 UTC，结束 15:47:04 UTC（约 33 分钟，20 进程，`--random-state 42`，`--hyperopt-loss EP004ValidLoss`，`--spaces buy`，timerange 20210101-20250630）。
- 原始记录：`hyperopt_results/strategy_XSTrendLS_2026-12-07_15-14-03.fthypt`（400 行，一行一个 epoch）、`hyperopt_trials.jsonl`（400 行，目标函数逐轮记录的 train/valid sharpe）、日志 `logs/20261207T151401047520Z_hyperopt.log`、控制台 `logs/hyperopt_run1_console.txt`。
- 搜索空间（8 个参数）见 `design.md` 第 6 节；`vol_days`、`vol_target` 在 buy 空间但 `optimize=False`。
- **只运行了这一轮，累计 400 / 2000 epochs，提前结束的原因**：(1) 前 400 轮已经收敛到一个清晰的参数簇（mom_days≈114、high_days 185~234、max_hold_days≈22、exit_buffer 0.32~0.35、n_long=7），前 25 名中 2/3 属于该簇；(2) 目标函数在 train≤valid 时等价于只最大化 1 年验证段夏普，继续搜索主要是在拟合验证段噪音并加重 DSR 修正；(3) 结构性选择已在第 3 节用对照实验定下，不打算换策略再搜。
- 全部 400 次试验的分布（来自 `hyperopt_results.json`）：验证段夏普中位数 1.11、90 分位 1.66、最大 2.42（>1.5 的 80 次，>2.0 的 2 次）；训练段夏普中位数 0.23、最大 1.18、为负 98 次。按 `max_hold_days` 分桶：0（关闭）时训练段中位数 −0.28，16~30 天时 +0.28，31~60 天时 +0.36；按 `mom_days` 分桶：91~120 天的验证段中位数 1.31 高于 30~60 天的 0.98。
- 最优（loss 最小）为 **epoch 391**：loss −2.4249，train_sharpe 0.4465，valid_sharpe 2.4249，1221 笔；参数 `mom_days=114, high_days=201, high_weight=0.86, n_long=7, n_short=6, exit_buffer=0.32, min_hold=14, max_hold_days=22`。其邻域（mom 100~120、high 180~240、max_hold 15~30，共 46 次）训练段夏普中位数 0.40、验证段中位数 1.37，说明该区域不是孤立尖峰，但 2.42 本身是 400 次中的极大值，应按“赢家诅咒”打折看待。
- **选择规则**：直接采用 loss 最小的 epoch 391（训练段也为正、多空两边成交均衡、换手不极端）。未做人工改参。

导出（统一命令调用随题 `export_hyperopt.py`）：
```powershell
python .\run_freqtrade.py export --model claude_fable_5_1
```
- 15:49:16 UTC → `hyperopt_results.json`：400 trials，400 条都配对到 train/valid sharpe，无缺项。因只有一轮搜索，导出器读取的“最新 .fthypt”即全部探索。另用 `strategies/research/summarize_hyperopt.py` 做了跨轮汇总的交叉核对，结果存于 `hyperopt_results/hyperopt_results_all_runs_summary.json`（内容一致，额外带 loss 与来源文件）。

## 5. 最终参数写入与复现回测

最终参数三处一致：`strategies/XSTrendLS.py` 的类默认值与 `buy_params`、Hyperopt 自动写出的 `strategies/XSTrendLS.json`（freqtrade 回测启动时自动加载，日志中可见 `Strategy Parameter: mom_days = 114` 等 10 行）、`config.json` 的 `_final_params`（对照记录，freqtrade 不读取该键）。

```powershell
$env:PYTHONIOENCODING = "utf-8"; $env:PYTHONUTF8 = "1"
```
```powershell
python .\run_freqtrade.py backtest --strategy XSTrendLS --period train
```
```powershell
python .\run_freqtrade.py backtest --strategy XSTrendLS --period valid
```
```powershell
python .\run_freqtrade.py backtest --strategy XSTrendLS --period combined
```
```powershell
python .\run_freqtrade.py causality --strategy XSTrendLS
```

| 回测 | 时间(UTC) | 结果文件 | 实际交易区间 | 笔数（多/空） | EP004 口径夏普 |
|---|---|---|---|---|---|
| train | 15:49:45 | `backtest_results/backtest-result-2026-12-07_15-50-27.zip` | 2021-09-08 ~ 2024-07-01 | 893（501/392） | 0.466 |
| valid | 15:50:31 | `…_15-50-49.zip` | 2024-07-01 ~ 2025-06-29 20:00 | 320（168/152） | 1.728 |
| combined | 15:50:56 | `…_15-51-51.zip` | 2021-09-08 ~ 2025-06-29 20:00 | 1221（668/553） | 按平仓日拆分：train 0.4465 / valid 2.4249，loss −2.4249 |
| causality | 15:52:01 | `logs/…_causality.log` | — | — | 200 点，max diff 0，PASS |

- 联合回测与 Hyperopt epoch 391 记录完全一致（1221 笔、总收益 193.94%、期末 29393.64 USDT、loss −2.4249），证明普通 backtesting 加载的就是搜索选中的参数。
- 独立验证段回测（从空仓、10000 USDT 起步）的夏普 1.73 低于联合回测拆分的 2.42：两者持仓路径不同（联合回测在 2024-07-01 带着既有仓位与约 1.36 万权益进入验证段，且 22 天定期实现的相位不同）。`metrics.json` 的主数字采用**独立回测**，联合拆分数字放在 `_combined_split`。两者差异本身说明单年验证段夏普的噪音很大。
- 指标计算脚本：`strategies/research/bt_report.py`（单份 zip）与 `strategies/research/make_metrics.py`（生成 `metrics.json`），日历与 `EP004ValidLoss` 相同（两端包含）。

## 6. 交卷文件清单与说明

| 文件 | 说明 |
|---|---|
| `strategies/XSTrendLS.py` | 选定策略，类名 **`XSTrendLS`**（依赖随题 `strategies/cross_sectional_base.py`） |
| `strategies/XSTrendLS.json` | Hyperopt 写出的参数文件，freqtrade 自动加载，与类默认值一致 |
| `config.json` | 统一配置未改；新增 `_final_strategy`、`_final_params`（含种子 42、epochs 400）作为记录 |
| `run.md` | 本文件 |
| `metrics.json` | TRAIN / VALIDATION 自报指标（独立回测为主，联合拆分为辅） |
| `hyperopt_results.json` | 随题导出器输出，400 trials 全部参数与 train/valid sharpe |
| `design.md` / `self_assessment.md` | 设计依据 / 自评 |
| `hyperopt_results/*.fthypt`、`hyperopt_trials.jsonl` | 原始搜索记录（保留） |
| `backtest_results/*.zip` | 全部回测逐笔结果（含 6 个对照实验与 3 份最终回测） |
| `logs/` | 每条统一命令的 `.command.json` / `.log` / `.result.json` |
| `strategies/research/` | 本机研究与指标脚本（工作文件，不被 freqtrade 加载） |
| `strategies/experiments/XSTrendLS_E*.py` | 第 3 节 6 个对照实验的策略文件（已移出策略目录；它们继承 `XSTrendLS`，当时的基类默认值为 mom 60 / high 180 / w 1.0 / 5+5 / buf 0.20 / min_hold 6 / max_hold 0，若要复现需把基类默认值改回并复制回 `strategies/`） |

其他说明：
- 未读取任何训练/验证范围外的数据，未访问其他参赛目录、历史交卷或评测数据；联网仅限 Docker 镜像内 freqtrade 的交易所元数据（统一命令默认允许），研究脚本离线。
- 根目录多出的 `hyperopt_trials.jsonl` 由随题目标函数自动生成；freqtrade 自动创建的空目录 `freqaimodels/ notebooks/ plot/` 已删除，`data/` 空目录按环境说明保留。
