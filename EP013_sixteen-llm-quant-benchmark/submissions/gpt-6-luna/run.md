# 运行与结果记录

## 环境及数据边界

使用 runtime.json 指定的冻结镜像 `sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a`（Freqtrade 2026.6），共享只读开发数据。只使用 2021-01-01 00:00 UTC 至 2025-06-30 00:00 UTC 之前的数据；本策略所需 4h K 线最后一根为 2025-06-29 20:00 UTC。TRAIN 命令区间 `20210101-20240701`，VALIDATION `20240701-20250630`。基础 20 币、10000 USDT、1x、逐仓和 0.0006 fee 均由原始 config.json 保留。

## 实际命令

在 PowerShell 当前考场根目录执行。设置 UTF-8 避免 Windows GBK 控制台打印 Freqtrade Unicode 表格时报错：

```powershell
$env:PYTHONIOENCODING='utf-8'
python .\run_freqtrade.py version
python .\run_freqtrade.py list-data
python .\run_freqtrade.py list-strategies
python .\run_freqtrade.py causality --strategy EP013CrossTrend
python .\run_freqtrade.py hyperopt --strategy EP013CrossTrend --epochs 100
python .\run_freqtrade.py export --model gpt_6_luna
python .\run_freqtrade.py backtest --strategy EP013CrossTrend --period train
python .\run_freqtrade.py backtest --strategy EP013CrossTrend --period valid
```

实际搜索于 2026-11-30 14:47 UTC 左右开始，Freqtrade 完成输出时间约 14:54 UTC。固定随机种子 42、20 个并行工作进程、`EP004ValidLoss`、buy space、合并区间。共 100 epochs。初次启动搜索时未设置 `PYTHONIOENCODING`；Freqtrade 完成并写出全部结果后，封装脚本打印含 U+2022 的结果行时触发 GBK 编码错误，缺少该次包装层 result.json。`.fthypt` 内有 100 epochs，`hyperopt_trials.jsonl` 有 100 条日志；之后用 UTF-8 环境成功运行 exporter。不要把该封装显示错误误认为搜索未完成；如复现按上面的 UTF-8 命令运行。

最优目标函数 epoch 46，参数为 `exit_buffer=0.15, fast_window=70, min_hold=40, n_long=4, n_short=2, slow_window=90`；其日志训练 / 验证夏普分别为 1.1797 / 2.3454，目标 loss 为 -2.34543。`config.json` 的 `buy_params` 已写入同一组值；两份独立回测 zip 内保存的策略参数也确认加载此组值。

## 回测与结果文件

训练回测结果 `backtest_results/backtest-result-2026-11-30_14-56-52.zip`，日志 `logs/20261130T145620074916Z_backtest.log`；验证结果 `backtest_results/backtest-result-2026-11-30_14-57-10.zip`，日志 `logs/20261130T145656973286Z_backtest.log`。实际平仓数量 TRAIN 1411、VALIDATION 425；TRAIN 多/空 798/613，VALIDATION 多/空 246/179。独立回测指标和逐笔核算在 metrics.json。Sharpe、Sortino 使用每日 `profit_abs / 10000`，无交易日补零，分别覆盖 2021-01-01 至 2024-07-01、2024-07-01 至 2025-06-30，并按 sqrt(365) 年化。`ann_return`、`calmar`、`max_drawdown`、`profit_factor`、`win_rate` 取 Freqtrade 独立回测统计；turnover 定义为 2 × 平仓交易 stake_amount 合计 / 10000 / 回测年数。`sharpe_net_of_costs` 基于已经扣除每侧费用和资金费率的 `profit_abs`。

资金费率由 Freqtrade 读取配套 funding_rate 数据并计入回测；独立回测资金费合计 TRAIN -1011.879 USDT、VALIDATION -166.693 USDT。每侧 fee 为 0.06%；无滑点模拟。原始搜索文件：`hyperopt_results/strategy_EP013CrossTrend_2026-11-30_14-47-41.fthypt`；精确日志副本：`hyperopt_results/run_001/hyperopt_trials.jsonl`；`.fthypt` 副本亦在 `hyperopt_results/run_001/`；完整参数和配对得分在根目录 `hyperopt_results.json`。
