# run.md —— 可复现命令、过程与结果文件

- 模型：anthropic/claude-opus-5-5
- 选定策略类：**`ResidualMomentumLS`**（`strategies/ResidualMomentumLS.py`，依赖随题 `strategies/cross_sectional_base.py`）
- 冻结镜像：`sha256:87aa5c6d…a6a`（freqtrade 2026.6），数据目录 `../../../data_dev`（runtime.json）
- 随机种子：42（Hyperopt `--random-state 42`，config.json `_seed=42`）
- 全部时间为 2026-12-07 UTC

## 0. 环境准备（PowerShell）

Windows 默认 GBK 控制台下，随题封装打印 Freqtrade 的 Unicode 表格会报 `'gbk' codec can't encode`，导致封装提前返回（第一次 combined 回测就遇到过）。运行前设置：

```powershell
$env:PYTHONIOENCODING = "utf-8"
```

## 1. 复现最终结果（核心命令）

最终参数写在 `config.json` → `strategy_parameters.ResidualMomentumLS.buy`，由策略在普通回测时加载。日志会打印「ResidualMomentumLS: 已从 config.json 加载最终参数 {...}」。

```powershell
python .\run_freqtrade.py backtest --strategy ResidualMomentumLS --period train
```

```powershell
python .\run_freqtrade.py backtest --strategy ResidualMomentumLS --period valid
```

```powershell
python .\run_freqtrade.py backtest --strategy ResidualMomentumLS --period combined
```

```powershell
python .\run_freqtrade.py causality --strategy ResidualMomentumLS
```

计算指标（EP004 口径，宿主机 Python + pandas）：

```powershell
python -X utf8 -I .\logs\research\analyze.py .\backtest_results\backtest-result-2026-12-07_14-11-19.zip train
```

```powershell
python -X utf8 -I .\logs\research\analyze.py .\backtest_results\backtest-result-2026-12-07_14-11-38.zip valid
```

```powershell
python -X utf8 -I .\logs\research\analyze.py .\backtest_results\backtest-result-2026-12-07_14-12-34.zip combined
```

最终参数：`mom_days=17, beta_days=86, risk_adj=true, n_long=6, n_short=4, exit_buffer=0.02, min_hold=42`（4h 根数）；`stoploss=-0.50`，ROI 关闭。

## 2. Hyperopt（全部探索，仅 1 轮，共 300 epochs）

```powershell
python .\run_freqtrade.py hyperopt --strategy ResidualMomentumLS --epochs 300
```

实际 Docker 参数：`hyperopt --hyperopt-loss EP004ValidLoss --spaces buy --epochs 300 -j 20 --random-state 42 --timerange 20210101-20250630`

- 运行时间：13:46:43 → 14:08:36（约 22 分钟），日志 `logs/20261207T134643447175Z_hyperopt.log`，控制台副本 `hyperopt_results/run1/console.txt`
- 原始记录已归档（未删除）：
  - `hyperopt_results/run1/strategy_ResidualMomentumLS_2026-12-07_13-46-45.fthypt`（300 epochs）
  - `hyperopt_results/run1/hyperopt_trials.jsonl`（300 行，EP004ValidLoss 写出）
  - `hyperopt_results/run1/ResidualMomentumLS.auto_best_epoch297.json`（Freqtrade 自动写出的 loss 最优参数，未采用，已移出 strategies/）
- 导出：
  - 先把 run1 的原件临时复制回默认位置，运行随题导出器：

    ```powershell
    python .\run_freqtrade.py export --model anthropic/claude-opus-5-5
    ```

    输出保存为 `hyperopt_results/run1/official_export_hyperopt_results.json`（300 trials，300 条都配对到 train/valid）。之后删除了临时副本。
  - 根目录 `hyperopt_results.json` 由汇总脚本生成。它支持多轮，本次只有 run1；在原有字段之外记录了来源文件、全局 epoch、轮内 epoch、loss，以及用 .fthypt 逐笔交易独立重算的夏普：

    ```powershell
    python -X utf8 -I .\logs\research\merge_hyperopt.py . anthropic/claude-opus-5-5 run1
    ```

  - 核对结果：300/300 个 trial 的 params、train_sharpe、valid_sharpe 与官方导出完全一致；独立重算值与 jsonl 的最大差为 0。
- 累计 Hyperopt 用量：**300 / 2000 epochs**。没有其他策略或其他搜索进程。

### 参数选择

| 候选 | 全局 epoch | loss | train_sharpe | valid_sharpe | 说明 |
|---|---|---|---|---|---|
| loss 最优 | 297 | −2.657 | 0.266 | 2.657 | 未采用：训练弱，两个参数顶边 |
| **选定** | **158** | **−2.130** | **0.501** | **2.131** | loss 前 10 名中训练夏普最高 |

理由见 design.md 第 6 节。

## 3. 最终回测结果

| 运行 | 结果 zip | 日志 | 交易数（多/空） | 夏普（EP004 口径） |
|---|---|---|---|---|
| train 独立 | `backtest_results/backtest-result-2026-12-07_14-11-19.zip` | `logs/20261207T141037089380Z_backtest.log` | 1924（1043/881） | 0.5009 |
| valid 独立 | `backtest_results/backtest-result-2026-12-07_14-11-38.zip` | `logs/20261207T141120768579Z_backtest.log` | 632（339/293） | 2.1565 |
| combined | `backtest_results/backtest-result-2026-12-07_14-12-34.zip` | `logs/20261207T141140316326Z_backtest.log` | 2566（train 1924 / valid 642） | 按平仓日拆分：train 0.5009 / valid 2.1305，loss −2.1305，与 Hyperopt epoch 158 完全一致 |

- metrics.json 用 train、valid **独立回测**。valid 独立回测从空仓开始，和 combined 中验证段（含 6 月底延续下来的持仓）略有不同：632 对 642 笔，夏普 2.157 对 2.131。
- 多空两边在两段都有大量成交。valid 段多头盈亏 +5664 USDT、空头 +1482 USDT；train 段多头 +934、空头 +2682。
- 资金费已计入（逐笔 `funding_fees`）：train −313 USDT，valid −120 USDT。
- 用 combined 的逐 K 线钱包净值（含未实现）估计 beta（`logs/research/beta_check.py`）：对等权市场 train 0.047 / valid −0.026，对 BTC 0.034 / −0.012。

## 4. 完整尝试时间线（含非 Hyperopt 探索）

| 时间（UTC） | 动作 | 结果 / 文件 |
|---|---|---|
| 13:38 | `version`：确认镜像和 Docker | freqtrade 2026.6，`logs/20261207T133850994907Z_version.log` |
| 13:39–13:41 | 宿主机读取开发数据：时间范围、资金费格式（`logs/research/data_ranges.py`、`r1.py`） | 数据 2021-01-01 至 2025-06-29 23:xx；资金费每 8h |
| 13:39–13:41 | 宿主机向量化因子研究 `r2.py`–`r6.py`（日频，按 0.06% 计费，同时打印训练与验证；约 375 个因子/参数组合） | 中期残差动量（约 20 天）在训练、验证都稳定为正，因此入选 |
| 13:41 | 因果检查（默认参数） | PASS，`logs/20261207T134142312908Z_causality.log` |
| 13:42 | combined 回测（默认参数，止损 −30%）：控制台 GBK 编码报错，封装提前返回，但容器已生成结果 | `backtest_results/backtest-result-2026-12-07_13-43-02.zip` |
| 13:43 | 同配置重跑（设置 UTF-8） | `…13-43-53.zip`，train 0.381 / valid 1.145；84 次止损合计 −12.7k |
| 13:45 | combined 回测（止损 −0.99，即无止损）对照 | `…13-45-55.zip`，train 0.496 / valid 1.145，随后把止损定为 −50% |
| 13:46–14:08 | Hyperopt run1，300 epochs | 见第 2 节 |
| 14:10–14:12 | 最终参数 train / valid / combined 回测 | 见第 3 节 |
| 14:13 | 因果检查（最终版本代码） | PASS，`logs/20261207T141325341291Z_causality.log` |
| 14:14 | 随题导出器导出 run1 | `logs/20261207T141421585688Z_export.log` |

说明：

- Hyperopt 前的 3 次 Freqtrade 手动回测只比较了止损设置，没有调 buy 参数。
- 研究脚本读取的数据全部在开发数据目录内（2021-01-01 至 2025-06-29），没有联网下载数据，也没有读取其他考场或历史答卷。

## 5. 交卷文件

- 策略：`strategies/ResidualMomentumLS.py`（类名 `ResidualMomentumLS`），依赖 `strategies/cross_sectional_base.py`（未修改）
- 根目录：`config.json`、`run.md`、`metrics.json`、`hyperopt_results.json`、`design.md`、`self_assessment.md`
- 原始搜索记录：`hyperopt_results/run1/`
- 回测原件：`backtest_results/`；命令与日志：`logs/`；研究与分析脚本：`logs/research/`
- 随题文件（GOAL.md、README_FOR_MODEL.md、run_freqtrade.py、runtime.json、export_hyperopt.py、factor_causality_check.py、hyperopts/EP004ValidLoss.py、strategies/ExampleXSMomentum.py、strategies/cross_sectional_base.py）均未修改。
- 根目录下的 `data/`（Docker 挂载点）、`freqaimodels/`、`notebooks/`、`plot/` 是容器启动时 Freqtrade 自动创建的 user_data 空目录，不是交卷内容。已清理空目录，再次运行命令时会重新出现。
