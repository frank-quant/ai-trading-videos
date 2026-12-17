# run.md（均在PowerShell、考场根目录执行；Windows需先 `$env:PYTHONUTF8=1`）
策略类：XSTrendRevLS（strategies/XSTrendRevLS.py），周期4h，模型 claude-sonnet-5-5，seed 42。

1. 因果检查：`python .\run_freqtrade.py causality --strategy XSTrendRevLS`（PASS，max diff=0）。
2. 默认参数联合回测（仅冒烟）：夏普(日钱包)0.17，2020多/2089空。
3. Hyperopt 第1轮（唯一一轮）：`python .\run_freqtrade.py hyperopt --strategy XSTrendRevLS --epochs 400`
   2026-12-07 12:56:44Z → 13:32:56Z UTC，20 workers。累计epochs=400/2000。原始文件归档于 hyperopt_results/round1/（.fthypt + hyperopt_trials.jsonl）。
4. 导出：`python .\run_freqtrade.py export --model claude-sonnet-5-5` → hyperopt_results.json（400条，全部配对）。
5. 选定 epoch 372（loss最小）：参数写入 strategies/XSTrendRevLS.json（freqtrade自动加载，日志可见"Loading parameters from file"）并镜像到 config.json 的 _final_params。
6. 回测：`backtest --strategy XSTrendRevLS --period train|valid|combined`，结果在 backtest_results/（train: 13-34-26，valid: 13-34-43，combined: 13-35-36）。
7. metrics.json 由逐笔交易按 EP004ValidLoss 口径（平仓日汇总/初始资金，补零，sqrt(365)）重算，回撤基于该日收益累计曲线；turnover_per_year=名义成交额×2/初始资金/年数（倍数）。
结果：TRAIN 夏普0.63（年化19.3%，回撤27.3%，1678笔）；VALID 夏普2.80（年化80.5%，回撤10.8%，527笔）。多空均成交（valid 296多/231空）。
