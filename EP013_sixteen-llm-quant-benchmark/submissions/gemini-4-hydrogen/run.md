# 复现与运行记录（`run.md`）

## 1. 环境与选定策略

- **策略文件**：`strategies/XSMultiFactorDaily.py`
- **选定策略类名**：`XSMultiFactorDaily`
- **配置文件**：`config.json`（含最终参数 `params.buy` 及 `strategy: "XSMultiFactorDaily"`）
- **参数文件**：`strategies/XSMultiFactorDaily.json`
- **目标函数**：`EP004ValidLoss`（原卷未修改）
- **随机种子**：`42`（并行进程 `20`）
- **容器镜像**：`sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a`（`freqtrade 2026.6`）

## 2. 探索与迭代过程

1. **环境与数据检查**：
   - 运行 `python .\run_freqtrade.py version`、`list-data --offline`、`list-strategies --offline`，确认 20 个币对的 `30m/1h/4h/1d` 期货行情及 `1h` `funding_rate`、`mark` 数据齐全（开发边界至 `2025-06-29`）。
2. **基准测试（`ExampleXSMomentum`，30m）**：
   - 验证集回测成交 10,122 笔，总收益 `-35.86%`，EP004 夏普 `-2.219`，确认高频换手在 0.12% 往返手续费下不可行。
3. **策略原型对比（未调参默认参数）**：
   - `ProtoXSFactor4h`（4h 横截面）：训练集 `+57.19%`（EP004 夏普 `0.566`），验证集 `+1.69%`（EP004 夏普 `0.077`）。
   - `ProtoTrendCTA4h`（4h 趋势突破 + ATR 止损）：验证集 `-27.86%`（EP004 夏普 `-1.945`），紧止损在双向波动中频繁止损。
   - `ProtoHybridXSTrend4h`（4h 混合趋势过滤 + ATR 止损）：验证集 `-22.45%`（EP004 夏普 `-1.315`）。
   - `ProtoXSFactor1d`（1d 横截面）：训练集 `+44.08%`（EP004 夏普 `0.652`），验证集 `+23.56%`（EP004 夏普 `1.034`）。
   - `ProtoXSMultiAlpha4h`（4h 多因子 + 反波动率仓位）：训练集 `+39.19%`（EP004 夏普 `0.523`），验证集 `+1.58%`（EP004 夏普 `0.064`）。
   - `XSMultiFactorDaily` 初版（加入通道位置、成交量流与反波动率仓位）：训练集 `+27.79%`（EP004 夏普 `0.482`），验证集 `+5.39%`（EP004 夏普 `0.272`），证实额外特征与反波动率权重反而稀释了 1d 横截面核心 alpha，遂精简回归 `r_fast + r_slow + er + r_rev` 核心结构。
4. **Hyperopt 搜索（400 epochs，2026-12-01 03:47–03:58 UTC）**：
   - 原始记录：`hyperopt_results/strategy_XSMultiFactorDaily_2026-12-01_03-47-03.fthypt` 与 `hyperopt_trials.jsonl`。
   - 导出汇总：`hyperopt_results.json`（400/400 试验完整匹配）。
   - 从高分稳定平台区选定 **`ep=283`**（`train_sharpe=0.604, valid_sharpe=2.796`）作为最终参数，并同步至 `XSMultiFactorDaily.py`、`XSMultiFactorDaily.json` 和 `config.json`。

## 3. 可复现准确命令

在考场根目录 `d:\freqtrade_demo\EP013_env\runs\google\gemini_4_hydrogen` 的 PowerShell 中执行：

```powershell
# 1. 环境与策略检查
python .\run_freqtrade.py version
python .\run_freqtrade.py list-data --offline
python .\run_freqtrade.py list-strategies --offline

# 2. 因果性检查（应输出 PASS）
python .\run_freqtrade.py causality --strategy XSMultiFactorDaily --offline

# 3. Hyperopt 优化（400 epochs，固定种子 42，20 并发）
python .\run_freqtrade.py hyperopt --strategy XSMultiFactorDaily --epochs 400
python .\run_freqtrade.py export --model "Gemini 4 Hydrogen" --offline

# 4. 最终参数独立回测（训练集、验证集、联合区间，均使用 --cache none）
python .\run_freqtrade.py backtest --strategy XSMultiFactorDaily --period train
python .\run_freqtrade.py backtest --strategy XSMultiFactorDaily --period valid
python .\run_freqtrade.py backtest --strategy XSMultiFactorDaily --period combined
```

## 4. 最终回测结果文件与日志

- **训练集回测**（`2021-01-01 -> 2024-07-01`）：
  - 结果文件：`backtest_results/backtest-result-2026-12-01_04-03-09.zip`
  - 日志：`logs/20261201T040258525806Z_backtest.log`
  - 摘要：1,543 笔（多 929 / 空 614），收益 `+44.93%`（多 `+$3,413.13` / 空 `+$1,079.57`），最大回撤 `31.84%`，EP004 夏普 `0.5952`（Freqtrade 钱包夏普 `0.73`）。
- **验证集回测**（`2024-07-01 -> 2025-06-30`）：
  - 结果文件：`backtest_results/backtest-result-2026-12-01_04-03-18.zip`
  - 日志：`logs/20261201T040310668018Z_backtest.log`
  - 摘要：493 笔（多 282 / 空 211），收益 `+76.08%`（多 `+$5,771.17` / 空 `+$1,836.42`），最大回撤 `6.69%`，EP004 夏普 `2.4369`（Freqtrade 钱包夏普 `2.92`）。
- **联合区间回测**（`2021-01-01 -> 2025-06-30`）：
  - 结果文件：`backtest_results/backtest-result-2026-12-01_04-03-35.zip`
  - 日志：`logs/20261201T040319601365Z_backtest.log`
  - 摘要：2,032 笔（多 1,207 / 空 825），收益 `+188.20%`（多 `+$13,962.30` / 空 `+$4,857.82`），最大回撤 `31.84%`，EP004 夏普 `1.3599`。

> 注：`EP004ValidLoss` 在联合回测中按 `close_date` 拆分计算时，由于验证期初承接了训练期末的跨期持仓且资金已复利增长，因此 Hyperopt 记录的 `valid_sharpe=2.796` 与独立验证集从 `10,000 USDT` 零仓位起步的 `2.4369` 略有差异，属正常现象。
