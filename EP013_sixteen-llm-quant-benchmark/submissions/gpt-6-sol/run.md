# 复现记录

环境：冻结镜像 `sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a`，Freqtrade 2026.6；开发文件 4h K 线首根 2021-01-01 00:00 UTC、末根 2025-06-29 20:00 UTC。所有命令在当前考场根目录 PowerShell 执行。容器仅从 `runtime.json` 指向的开发数据挂载读取行情；未另行下载或联网获取历史行情。回测日志保存在 `logs/`。

```powershell
$env:PYTHONIOENCODING='utf-8'
python .\run_freqtrade.py version
python .\run_freqtrade.py list-data
python .\run_freqtrade.py list-strategies
python .\run_freqtrade.py backtest --strategy EP013RelativeTrend --period combined
python .\run_freqtrade.py hyperopt --strategy EP013RelativeTrend --epochs 40
python .\run_freqtrade.py export --model gpt-6-sol
python .\run_freqtrade.py backtest --strategy EP013RelativeTrend --period train
python .\run_freqtrade.py backtest --strategy EP013RelativeTrend --period valid
python .\run_freqtrade.py causality --strategy EP013RelativeTrend
python .\run_freqtrade.py backtest --strategy EP013RelativeTrend --period combined
python .\logs\calc_metrics.py
```

首次联合回测为默认参数基线：3664 笔、净利润 -2785.117 USDT，不计入 40 次 Hyperopt 预算。该次容器已写出完整回测 ZIP，但宿主 PowerShell 输出阶段因 GBK 无法编码报告字符而返回 1；随后设置 `PYTHONIOENCODING=utf-8`，其余命令正常结束。唯一的搜索运行是 2026-11-30 15:07:37–15:11:04 UTC 的 40 epochs，固定 `--random-state 42 -j 20 --spaces buy --hyperopt-loss EP004ValidLoss`，原件为 `hyperopt_results/strategy_EP013RelativeTrend_2026-11-30_15-07-39.fthypt`，目标函数逐轮日志为根目录 `hyperopt_trials.jsonl`。原始导出器生成 `hyperopt_results.json`，40/40 轮成功配对；没有其他搜索轮次需要合并。最优第 24 轮目标值 -2.07560。选择参数同时记录于 `config.json` 的 `selected_buy_params` 和 Freqtrade 实际加载的 `strategies/EP013RelativeTrend.json`。最终回测日志明确显示这六个值从策略参数文件加载。

独立 TRAIN 回测结果文件：`backtest_results/backtest-result-2026-11-30_15-12-21.zip`，2754 笔、净收益 -22.908%。独立 VALIDATION 回测：`backtest_results/backtest-result-2026-11-30_15-12-42.zip`，814 笔、净收益 +83.357%。最终联合回测：`backtest_results/backtest-result-2026-11-30_15-13-56.zip`，3559 笔、净利润 4054.299 USDT（+40.543%）；其中多单 2002、空单 1557，最大实际杠杆 1.0，交易记录中的开仓费率均为 0.0006，资金费率非零记录 3540 笔。因果辅助检查 200 个有效点误差为 0，通过。

`metrics.json` 用最终**联合回测**逐笔交易按平仓日分为 TRAIN 与 VALIDATION，和指定目标函数一致；因此训练 2737 笔、验证 822 笔。按初始资金 10000 USDT 归一化、空日补 0，训练夏普 -0.3170、验证夏普 2.0756。与两段各自从 10000 USDT 重新启动的独立回测相比，交易数和收益不同，因为跨段持仓、资金路径与预热不同。`ann_return` 是各段已平仓净利润相对 10000 的复利年化；`max_drawdown` 为按平仓顺序构造的已实现资金曲线回撤；`turnover_per_year` 为逐笔双侧 `stake_amount` 之和除以 10000 再按日数年化。`sharpe_net_of_costs` 与 `sharpe` 相同，因为 `profit_abs` 已扣手续费和资金费。`slippage_bps=0` 表示回测未另加滑点，不是实盘零滑点假设。
