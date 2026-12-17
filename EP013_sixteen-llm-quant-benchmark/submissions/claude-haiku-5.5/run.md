# 运行记录（run.md）

工作目录：`D:\freqtrade_demo\EP013_env\runs\anthropic\claude_haiku_5_5`
模型：anthropic/claude-haiku-5-5
策略类：`XSVolAdjMomLS`（`strategies/XSVolAdjMomLS.py`），参数文件 `strategies/XSVolAdjMomLS.json`
所有命令均在该目录下、PowerShell中通过 `run_freqtrade.py` 执行（Windows控制台编码问题时加了 `PYTHONIOENCODING=utf-8`，见第5节）。

## 1. 环境检查

```powershell
python .\run_freqtrade.py version
python .\run_freqtrade.py list-data
python .\run_freqtrade.py list-strategies
```

结果：Freqtrade 2026.6，冻结镜像 `sha256:87aa5c6d…78a6a`，20个币对的 30m/1h/4h/1d 合约数据可用。日志见 `logs/`。

## 2. 策略开发与回测（默认参数）

```powershell
python .\run_freqtrade.py causality --strategy XSVolAdjMomLS
python .\run_freqtrade.py backtest --strategy XSVolAdjMomLS --period train
python .\run_freqtrade.py backtest --strategy XSVolAdjMomLS --period valid
```

- causality：`PASS`（截断数据与完整数据的信号一致，差异0）。日志 `logs/20261207T091220926848Z_causality.log`。
- 默认参数（lookback=60, n_long=5, n_short=5, exit_buffer=0.15, min_hold=4）：train 总收益 41.09%；valid 总收益 14.93%。

说明：我在看到 valid 默认结果之后才进入 Hyperopt，属于对验证段的一次窥视。

## 3. Hyperopt 搜索（仅1轮）

```powershell
python .\run_freqtrade.py hyperopt --strategy XSVolAdjMomLS --epochs 200
python .\run_freqtrade.py export --model anthropic/claude-haiku-5-5
```

- 搜索：200 epochs，`--hyperopt-loss EP004ValidLoss --spaces buy --random-state 42 -j 20`，timerange 2021-01-01 至 2025-06-30（combined）。耗时约3分16秒。
- 搜索空间：`lookback` 20–120，`n_long` 1–10，`n_short` 1–10，`exit_buffer` 0.00–0.40，`min_hold` 0–48。
- 原始记录归档于 `hyperopt_results/search01_200ep/`：
  - `strategy_XSVolAdjMomLS_2026-12-07_09-12-16.fthypt`（原始 .fthypt）
  - `hyperopt_trials.jsonl`（EP004ValidLoss 每轮写入的 train/valid Sharpe）
  - `.last_result.json`
- 控制台日志：`logs/search01_200ep_console.txt`；wrapper 日志：`logs/20261207T091214318776Z_hyperopt.log`。
- 导出：`hyperopt_results.json`（由 `export_hyperopt.py` 生成，model=anthropic/claude-haiku-5-5，n_epochs=200）。
  - 200条试验中，第143轮 valid_sharpe 为空（验证段交易不足50笔，按原始 loss 公式取退化分支），其余 199 条均有 train/valid。
- 最优（epoch 190）：`exit_buffer=0.01, lookback=115, min_hold=18, n_long=7, n_short=2`；EP004 train_sharpe=0.4419，valid_sharpe=2.5694，loss=-2.5694。

**探索次数披露**：累计 Hyperopt 1 次搜索，共 200 epochs，占 2000 上限的 10%。未进行第二轮搜索。

## 4. 最终参数写入与普通回测验证

- 参数写入两处：`strategies/XSVolAdjMomLS.json`（普通 backtesting 自动加载的参数文件）与 `config.json` 中的 `_final_strategy_params`（记录用）。
- 验证：普通回测日志中显示 `Strategy Parameter: exit_buffer=0.01 / lookback=115 / min_hold=18 / n_long=7 / n_short=2`，确认参数真正生效。

```powershell
python .\run_freqtrade.py backtest --strategy XSVolAdjMomLS --period train
python .\run_freqtrade.py backtest --strategy XSVolAdjMomLS --period valid
python .\run_freqtrade.py backtest --strategy XSVolAdjMomLS --period combined
```

最终结果（普通回测，每侧0.06%费用，1倍杠杆，逐仓，20币）：

| 区间 | 总收益 | Sharpe(日钱包) | 最大回撤(钱包) | 交易数 | 多/空 |
|---|---|---|---|---|---|
| TRAIN (2021-07-20 ~ 2024-07-01) | 67.80% | 0.56 | 26.19% | 381 | 239/142 |
| VALID (2024-07-01 ~ 2025-06-29) | 51.17% | 2.10 | 6.08% | 121 | 72/49 |
| COMBINED (2021-07-20 ~ 2025-06-29) | 136.18% | 1.19 | 26.19% | 497 | 309/188 |

COMBINED 的总收益 136.18% 与 Hyperopt 最优 epoch 的 Total profit 一致，说明搜索与回测口径相同。

注意：`metrics.json` 中的 `sharpe` 字段采用 EP004ValidLoss 的口径（按平仓日归集、以初始资金为分母、sqrt(365)年化），即 0.4419 / 2.5694；而 `sharpe_net_of_costs` 与 `sortino`、`calmar` 取自普通回测的日钱包口径，两者不完全相同，此处如实列出。

## 5. 运行问题记录

1. 第一次 `backtest --period train`（默认参数）在 Windows 控制台因 GBK 编码无法打印 `•` 字符而中断，wrapper 返回 2。该次运行无 `.result.json`，相关文件为 `logs/20261207T091118429934Z_backtest.*`。之后所有命令统一加了 `PYTHONIOENCODING=utf-8`，重跑后正常。
2. `hyperopt_results/` 下生成的 `hyperopt_tickerdata.pkl` 为 Freqtrade 的 Hyperopt 缓存，未删除。
3. 根目录自动生成的空目录 `freqaimodels/`、`notebooks/`、`plot/` 已删除；`data/` 为 Docker 挂载点，保留。

## 6. 文件清单

- `strategies/XSVolAdjMomLS.py`：策略
- `strategies/XSVolAdjMomLS.json`：最终参数
- `config.json`：统一配置 + 最终参数记录
- `metrics.json`：TRAIN / VALID 自报指标
- `hyperopt_results.json`：200 epochs 试验记录
- `hyperopt_results/search01_200ep/`：原始搜索记录（fthypt、trials.jsonl）
- `design.md`：设计说明
- `self_assessment.md`：自评
- `logs/`：全部命令日志与 result.json
- `backtest_results/`：回测导出（trades、stats）
