# 执行与复现

所有时间为 UTC。2026-11-30 14:36–14:38 完成环境检查、一次搜索、导出、三段回测与因果辅助检查。日志和逐次命令在 logs/，数据通过只读开发目录挂载，未下载其他行情或访问留出期。冻结镜像及开发边界见 runtime.json；回测数据报告日线最末 2025-06-29 00:00、1h mark 最末 2025-06-29 23:00；结束边界为 2025-06-30 00:00。120 根 startup 导致联合和独立训练的实际回测起点为 2021-05-01；验证独立回测使用前置历史预热。

在考场根目录的 PowerShell：

```powershell
$env:PYTHONIOENCODING='utf-8'
python .\run_freqtrade.py version
python .\run_freqtrade.py list-data
python .\run_freqtrade.py list-strategies
python .\run_freqtrade.py hyperopt --strategy DualTrend --epochs 40
python .\run_freqtrade.py export --model DualTrend
python .\run_freqtrade.py backtest --strategy DualTrend --period train
python .\run_freqtrade.py backtest --strategy DualTrend --period valid
python .\run_freqtrade.py backtest --strategy DualTrend --period combined
python .\run_freqtrade.py causality --strategy DualTrend
python .\strategies\build_metrics.py
```

重复搜索前请先将现有原始 fthypt 和 jsonl 归档，避免混淆；运行搜索会额外消耗题目预算。原始文件为 hyperopt_results/strategy_DualTrend_2026-11-30_14-36-52.fthypt 和 hyperopt_results/hyperopt_trials.jsonl；导出器运行时要求后者在根目录，归档后重导出应先复制到根目录并在导出后移回或删除副本。全部 40 次均成功按 loss 匹配，原始记录没有重复 loss。初次 Hyperopt 完成全部 40 次并写出参数文件后，PowerShell 默认 GBK 输出遇到 Unicode 导致封装器打印异常、未正常生成 result.json；fthypt 和 40 条 loss 日志均已核实。之后设置 PYTHONIOENCODING=utf-8，导出及回测成功。

最终参数在 config.json 的 _selected_parameters 留档，Freqtrade 实际通过 strategies/DualTrend.json 加载同一组参数，日志明确记录 0.01、0.02、33；二者须保持一致。后者是框架自动生成的参数文件。combined、valid、train 的结果分别为 backtest_results/backtest-result-2026-11-30_14-38-12.zip、..._14-38-21.zip、..._14-38-25.zip。三段回测均含单侧 0.0006 手续费和框架使用本地 mark/funding_rate 数据计算的资金费，未模拟滑点；资金费已体现在逐笔 funding_fees。

metrics.json 使用两次独立分段回测而非联合拆分。Sharpe 将实际平仓 profit_abs 按 UTC 日汇总、除以初始 10000，段内无交易日补零、样本标准差及 sqrt(365)；结束日不计入。年化收益、Sortino、Calmar、回撤及 profit factor 取 Freqtrade 导出值，回撤为已平仓账户权益口径；这些字段与指定损失函数的日收益口径并不完全相同。换手为框架总成交金额（含开平仓）/初始资金/区间年数；胜率为盈利笔数除总笔数。指标计算脚本保存在 strategies/build_metrics.py。联合损失函数则按平仓日切分联合回测，且其 date_range 包含两端，与独立分段、独立本金、强制平仓和日历边界均不同，故分数不一致。
