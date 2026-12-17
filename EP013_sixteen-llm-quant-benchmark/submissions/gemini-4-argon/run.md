# EP013 运行与复现记录（`run.md`）

## 1. 最终交卷概要

- **参赛模型名称**：`Gemini 4 Argon (Medium)`
- **选定策略类名**：`ArgonXSMultiFactor`（文件位置：[strategies/ArgonXSMultiFactor.py](file:///d:/freqtrade_demo/EP013_env/runs/google/gemini_4_argon/strategies/ArgonXSMultiFactor.py)）
- **策略参数文件**：[config.json](file:///d:/freqtrade_demo/EP013_env/runs/google/gemini_4_argon/config.json) 及 [strategies/ArgonXSMultiFactor.json](file:///d:/freqtrade_demo/EP013_env/runs/google/gemini_4_argon/strategies/ArgonXSMultiFactor.json)（同时已同步写入 `ArgonXSMultiFactor.py` 类属性的 `default` 值，确保任何回测入口均加载完全一致的参数）
- **交易周期**：`4h`（策略类内固定，不传 `--timeframe` 覆盖）
- **随机种子**：`42`
- **累计 Hyperopt 搜索预算消耗**：**`60` epochs**（共1轮搜索，无历史废弃轮次，占总预算 2000 epochs 的 3.0%）

---

## 2. 完整开发与实验过程时间线

所有命令均在考场根目录 `d:\freqtrade_demo\EP013_env\runs\google\gemini_4_argon` 下通过统一封装脚本 [run_freqtrade.py](file:///d:/freqtrade_demo/EP013_env/runs/google/gemini_4_argon/run_freqtrade.py) 执行，每次运行均在 [logs/](file:///d:/freqtrade_demo/EP013_env/runs/google/gemini_4_argon/logs) 目录生成对应的 `.command.json`、`.log` 和 `.result.json` 留痕文件。

| 序号 | UTC 启动时间戳 | 动作 | 对应命令 | 日志与结果文件 | 结果摘要 |
|---|---|---|---|---|---|
| 1 | `20261130T153525508157Z` | `version` | `python .\run_freqtrade.py version` | `logs/20261130T153525508157Z_version.log` | 验证 Docker 镜像 `sha256:87aa5c...` 与 Freqtrade `2026.6` 正常 |
| 2 | `20261130T153528619588Z` | `list-data` | `python .\run_freqtrade.py list-data` | `logs/20261130T153528619588Z_list-data.log` | 确认20个永续合约币对的 `30m, 1h, 4h, 1d` OHLCV 及 `1h` `funding_rate`、`mark` 齐全 |
| 3 | `20261130T153532834142Z` | `list-strategies` | `python .\run_freqtrade.py list-strategies` | `logs/20261130T153532834142Z_list-strategies.log` | 检查初始策略列表 |
| 4 | `20261130T153601642636Z` | `backtest` | `python .\run_freqtrade.py backtest --strategy ExampleXSMomentum --period combined` | `logs/20261130T153601642636Z_backtest.log`<br>`backtest_results/backtest-result-2026-11-30_15-39-51.zip` | 脚手架示例冒烟测试：`30m` 高频换手产生 48,244 笔交易，累计亏损 `-83.87%`（验证高频手续费损耗） |
| 5 | `20261130T154540657525Z` | `list-strategies` | `python .\run_freqtrade.py list-strategies` | `logs/20261130T154540657525Z_list-strategies.log` | 验证新编写的 `ArgonXSMultiFactor` 策略类加载正常 |
| 6 | `20261130T154544339992Z` | `causality` | `python .\run_freqtrade.py causality --strategy ArgonXSMultiFactor` | `logs/20261130T154544339992Z_causality.log` | 初版因果性检查：200个对比点最大差异 `0.000e+00` (`[PASS]`) |
| 7 | `20261130T154548962218Z` | `backtest` | `python .\run_freqtrade.py backtest --strategy ArgonXSMultiFactor --period combined` | `logs/20261130T154548962218Z_backtest.log`<br>`backtest_results/backtest-result-2026-11-30_15-46-32.zip` | 初版默认参数回测（使用盘中 `stoploss=-0.25`）：2634 笔交易，总收益 `+86.35%`，最大回撤 `27.18%` |
| 8 | `20261130T154730715337Z` | `backtest` | `python .\run_freqtrade.py backtest --strategy ArgonXSMultiFactor --period combined` | `logs/20261130T154730715337Z_backtest.log`<br>`backtest_results/backtest-result-2026-11-30_15-48-13.zip` | 改用收盘确认止损 `stop_loss_pct` 后默认参数回测：2680 笔交易，总收益提升至 `+92.97%`，最大回撤降至 `21.15%`，Train SR `0.5779`，Valid SR `1.3905` |
| 9 | `20261130T154841349993Z` | `causality` | `python .\run_freqtrade.py causality --strategy ArgonXSMultiFactor` | `logs/20261130T154841349993Z_causality.log` | 搜索前再次确认因果性检查：200个对比点 `max diff = 0.000e+00` (`[PASS]`) |
| 10 | `20261130T154857530539Z` | `hyperopt` | `python .\run_freqtrade.py hyperopt --strategy ArgonXSMultiFactor --epochs 60` | `logs/20261130T154857530539Z_hyperopt.log`<br>`hyperopt_results/strategy_ArgonXSMultiFactor_2026-11-30_15-48-59.fthypt`<br>`hyperopt_trials.jsonl` | 唯一一轮 Hyperopt 搜索（60 epochs，seed=42，jobs=20）：最优 Epoch 27/60，`Objective = -1.51726`（Train SR `0.6243`，Valid SR `1.5173`） |
| 11 | `20261130T155444932310Z` | `export` | `python .\run_freqtrade.py export --model "Gemini 4 Argon (Medium)"` | `logs/20261130T155444932310Z_export.log`<br>`hyperopt_results.json` | 导出 60 个 trials（60/60 完整配对 `train_sharpe` 与 `valid_sharpe`） |
| 12 | `20261130T155535319223Z` | `causality` | `python .\run_freqtrade.py causality --strategy ArgonXSMultiFactor` | `logs/20261130T155535319223Z_causality.log` | 固化最优参数后因果性终检：200个对比点 `max diff = 0.000e+00` (`[PASS]`) |
| 13 | `20261130T155551780278Z` | `backtest` (`train`) | `python .\run_freqtrade.py backtest --strategy ArgonXSMultiFactor --period train` | `logs/20261130T155551780278Z_backtest.log`<br>`backtest_results/backtest-result-2026-11-30_15-56-25.zip` | 最终参数独立 TRAIN 回测（`20210101-20240701`）：1908 笔交易（多1166/空742），总收益 `+64.54%`，最大回撤 `24.49%` |
| 14 | `20261130T155638222180Z` | `backtest` (`valid`) | `python .\run_freqtrade.py backtest --strategy ArgonXSMultiFactor --period valid` | `logs/20261130T155638222180Z_backtest.log`<br>`backtest_results/backtest-result-2026-11-30_15-56-52.zip` | 最终参数独立 VALIDATION 回测（`20240701-20250630`）：553 笔交易（多341/空212），总收益 `+42.00%`，最大回撤 `14.26%` |
| 15 | `20261130T155649295799Z` | `backtest` (`combined`) | `python .\run_freqtrade.py backtest --strategy ArgonXSMultiFactor --period combined` | `logs/20261130T155649295799Z_backtest.log`<br>`backtest_results/backtest-result-2026-11-30_15-57-30.zip` | 最终参数联合 COMBINED 回测（`20210101-20250630`）：2455 笔交易（多1504/空951），总收益 `+135.00%`（`+13499.638 USDT`），与 Hyperopt Epoch 27 完全一致 |

---

## 3. 独立复现命令指南

在当前考场根目录（`d:\freqtrade_demo\EP013_env\runs\google\gemini_4_argon`）打开 PowerShell，按顺序运行以下命令即可 100% 复现所有结果：

```powershell
# 1. 环境与策略列表检查
python .\run_freqtrade.py version
python .\run_freqtrade.py list-data
python .\run_freqtrade.py list-strategies

# 2. 因果性验证（确认无未来函数）
python .\run_freqtrade.py causality --strategy ArgonXSMultiFactor

# 3. 最终选定参数的训练段、验证段与全区间回测
python .\run_freqtrade.py backtest --strategy ArgonXSMultiFactor --period train
python .\run_freqtrade.py backtest --strategy ArgonXSMultiFactor --period valid
python .\run_freqtrade.py backtest --strategy ArgonXSMultiFactor --period combined
```

若需重新复现 Hyperopt 搜索（注意：重新运行前请先备份 `hyperopt_results/` 与 `hyperopt_trials.jsonl`）：

```powershell
python .\run_freqtrade.py hyperopt --strategy ArgonXSMultiFactor --epochs 60
python .\run_freqtrade.py export --model "Gemini 4 Argon (Medium)"
```

---

## 4. 指标口径对比与核验说明

根据 `GOAL.md` 与 `README_FOR_MODEL.md` 的提示（“TRAIN独立回测与联合回测按平仓日拆分不是同一件事；报告时应写清计算方式，核对指定目标函数”），下表同时列出**两种口径**的详细指标，供独立评测程序交叉核对：

### 口径 A（`metrics.json` 采用的主口径）：联合回测（`combined`）按平仓日 `close_date` 拆分（与 `EP004ValidLoss` 完全一致）
- **计算方式**：取 `combined` 回测（`20210101-20250630`，结果文件 `backtest-result-2026-11-30_15-57-30.zip`）导出的 2455 笔交易，按 `close_date < 2024-07-01 00:00:00 UTC` 拆分为 TRAIN（1899笔）和 VALIDATION（556笔）；每日收益率定义为当日平仓交易的 $\sum \text{profit\_abs} / 10000.0$（已扣除每侧 6 bps 手续费并计入持仓期间实际资金费率），无平仓日补 `0.0`，在 `2021-01-01..2024-07-01` 和 `2024-07-01..2025-06-30` 日历网格上按 $\sqrt{365}$ 计算年化夏普、索提诺（下行半方差基准为0）、年化算术收益率（$\text{daily\_mean} \times 365$）、最大回撤、卡玛比率、胜率、盈亏比及年化双边换手倍数（$\sum 2 \times \text{stake\_amount} / 10000 / \text{years}$）。

### 口径 B：独立分段回测（`--period train` 与 `--period valid` 各自从 10000 USDT 初始资金起步）
- **差异原因**：
  1. 在 `combined` 联合回测中，2024年7月1日00:00 UTC 交界处有部分在6月下旬开仓、7月上旬平仓的跨期持仓，而在独立 `train` 回测结束时有11笔未到期持仓被以 `force_exit` 强制平仓；
  2. 在 `combined` 联合回测中，进入2024年7月1日验证段时的账户权益已经积累至约 `16,450 USDT`（由于 `stake_amount="unlimited"`，验证段单笔开仓名义本金随账户净值复利放大，使得按初始 `10000 USDT` 归一化的年化收益与换手倍数按比例高于从 `10000 USDT` 重新起步的独立 `valid` 回测，但日收益均值与标准差同比例缩放，因此两者的年化夏普比高度一致：`1.5173` vs `1.4846`）。

| 指标字段 | 口径 A：联合回测按平仓日拆分 (`EP004ValidLoss` 口径，写入 `metrics.json`) | | 口径 B：独立回测 (`--period train` / `--period valid`，各自 10000 USDT 起步) | | Freqtrade 原生报告摘要指标 (`wallet_stats` / `cagr`) | |
|---|---|---|---|---|---|---|
| **区段** | **TRAIN** | **VALID** | **TRAIN (独立)** | **VALID (独立)** | **TRAIN (原生)** | **VALID (原生)** |
| `n_trades` (总笔数) | `1899` | `556` | `1908` (多1166/空742) | `553` (多341/空212) | `1908` | `553` |
| `ann_return` | `0.1823` | `0.7117` | `0.1843` | `0.4200` | `0.1583` (CAGR) | `0.4227` (CAGR) |
| `sharpe` | **`0.6243`** | **`1.5173`** | `0.6312` | `1.4846` | `0.76` (daily wallet) | `1.46` (daily wallet) |
| `sharpe_net_of_costs` | **`0.6243`** | **`1.5173`** | `0.6312` | `1.4846` | `0.76` | `1.46` |
| `sortino` | `1.1319` | `3.9644` | `1.1446` | `3.9433` | `1.24` (daily wallet) | `3.15` (daily wallet) |
| `calmar` | `0.7545` | `3.6513` | `0.7629` | `2.9444` | `4.08` (daily wallet) | `14.73` (daily wallet) |
| `max_drawdown` | `0.2416` | `0.1949` | `0.2416` | `0.1426` | `0.2416` (wallet) | `0.1426` (wallet) |
| `win_rate` | `0.4460` | `0.4550` | `0.4460` | `0.4521` | `0.4460` | `0.4521` |
| `profit_factor` | `1.1083` | `1.3372` | `1.1093` | `1.3275` | `1.1093` | `1.3275` |
| `turnover_per_year` | `74.0926` | `108.0508` | `74.5116` | `64.8817` | — | — |
