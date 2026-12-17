# CarryPullback 复现记录

交卷策略类为 `CarryPullback`。交付的 `strategies/CarryPullback.py` 与第三轮源码一致。Freqtrade 从同目录的 `CarryPullback.json` 加载 buy 参数；`config.json` 的 `_ep013_selected_buy` 保存相同的四个值。三次最终回测的日志均打印了 buffer=6、carry_weight=0.9、countertrend_floor=0.5 和 width=4。

## 复现最终结果

在本考场根目录用 PowerShell 执行下列命令。联合、训练和验证回测均由原封装指定 `--cache none`、逐笔导出和相应时间范围。指标脚本用宿主 Python、pandas、NumPy，本次为 3.14.5、3.0.5、2.5.1。其他计算使用 runtime.json 固定的镜像。

```powershell
$env:PYTHONUTF8 = '1'
python .\run_freqtrade.py version
python .\run_freqtrade.py list-data
python .\run_freqtrade.py list-strategies
python .\logs\finalize_search.py
python .\run_freqtrade.py backtest --strategy CarryPullback --period train
python .\run_freqtrade.py backtest --strategy CarryPullback --period valid
python .\run_freqtrade.py backtest --strategy CarryPullback --period combined
python .\run_freqtrade.py causality --strategy CarryPullback --offline
python .\logs\run_panel_check.py
python .\logs\report_metrics.py
```

合并脚本读取三轮已归档的官方导出，逐行检查原始参数、epoch、原始 loss 和 JSONL 的分数。遇到相同的六位小数 loss，要求该组候选给出的两个夏普相同。随后按全精度 loss 恢复优胜版本、参数文件及配置。指标脚本按回测元数据中的 period 查找各段最新结果，检查嵌入源码、20 币、逐笔杠杆、两侧费率、非零资金费，以及普通联合回测能否在四位精度内重现搜索得分。

## 实际运行与原件

以下为 2026-11-30 的 UTC 时间。统一封装将每次调用的完整 Docker 参数保存在 `logs/*command.json`，正常退出另有 `*result.json`。镜像为 Freqtrade 2026.6、CCXT 4.5.61。固定目标文件 EP004ValidLoss.py 的 SHA-256 为 `909db99a43b0a6d17e9532a0b8d185ff279331f1766a134c3f10af160900b708`。

| 步骤 | UTC 时间 | 结果文件或目录 | 结果 |
|---|---|---|---|
| 环境检查 | 15:18:25 起 | logs 中 version、list-data、list-strategies 日志 | 冻结镜像与数据可用 |
| 第一轮默认参数基线、价格因子因果检查 | 15:19:37 起 | backtest_results/backtest-result-2026-11-30_15-20-15.zip | 4,321 笔；训练、验证夏普 0.0175、1.1620 |
| 搜索 1 | 15:20:36–15:22:48 | hyperopt_results/round1/ | 27 次、20 组不同参数；最低 loss −1.252602 |
| 搜索 2 | 15:23:31–15:25:07 | hyperopt_results/round2/ | 27 次、20 组不同参数；最低 loss −1.089592 |
| 搜索 3 | 15:26:03–15:27:56 | hyperopt_results/round3/ | 24 次、20 组不同参数；最低 loss −1.375280 |
| 最终独立 VALID | 15:28:55–15:29:10 左右 | backtest_results/backtest-result-2026-11-30_15-29-10.zip | 415 笔；夏普 1.2123 |
| 最终独立 TRAIN | 15:28:55–15:29:29 左右 | backtest_results/backtest-result-2026-11-30_15-29-29.zip | 1,262 笔；夏普 0.8304 |
| 最终联合回测 | 15:28:55–15:29:38 左右 | backtest_results/backtest-result-2026-11-30_15-29-38.zip | 1,666 笔；与全局第 63 次试验对齐 |
| 最终因果检查 | 15:28:55 起；补充检查 15:29:27–15:29:36 | logs 中 causality 日志及 panel_check.log | 价格因子 200 点；完整面板 25 个时点 × 20 币，均通过 |

基线容器写出 ZIP 后，宿主封装输出 Unicode 符号时遇到 GBK 编码异常，宿主返回 2。基线数据来自该 ZIP。此后统一设置 PYTHONUTF8=1，最终三个回测和三轮搜索均正常退出。补充检查启动脚本初次因 Python 输出重定向参数冲突而在启动容器前退出，纠正后通过。

三轮共 78 次，其中分轮统计共有 60 组不同的“版本＋参数”组合，18 次重复采样全部计入。另做了 1 次默认参数基线和 3 次最终复核回测。各轮在下一轮启动前分别运行原卷 export，保留源码、原生参数文件、.fthypt、hyperopt_trials.jsonl 和当轮 hyperopt_results.json。根目录合并文件中的 source、source_epoch、round 可定位每一次试验；78 条都有训练和验证得分。

## 从头复跑搜索

下面的命令在本交卷目录下创建一个新的空白复现目录，读取归档的三个源码版本，沿用统一封装和同一个只读开发数据位置。复现产物保存在新目录。每轮从无同名参数文件的状态开始，与实际搜索一致。第一轮默认参数基线可在对应 Hyperopt 前执行一次 combined 回测。

```powershell
$env:PYTHONUTF8 = '1'
$submission = (Get-Location).Path
$replay = New-Item -ItemType Directory -Path (Join-Path $submission ("logs/replay-" + (Get-Date -Format yyyyMMddHHmmssfff)))
$runtime = Get-Content -Raw -Encoding utf8 runtime.json | ConvertFrom-Json
$runtime.data_dir = (Resolve-Path -LiteralPath $runtime.data_dir).Path
$runtime | ConvertTo-Json -Depth 10 | Set-Content -Encoding utf8NoBOM (Join-Path $replay.FullName 'runtime.json')
Copy-Item -LiteralPath config.json,run_freqtrade.py,export_hyperopt.py -Destination $replay.FullName
Push-Location $replay.FullName
try {
    New-Item -ItemType Directory -Path strategies,hyperopts,hyperopt_results,logs | Out-Null
    Copy-Item -LiteralPath "$submission/hyperopts/EP004ValidLoss.py" -Destination hyperopts
    foreach ($i in 1..3) {
        $round = "round$i"
        Copy-Item -LiteralPath "$submission/hyperopt_results/$round/CarryPullback.py" -Destination strategies/CarryPullback.py
        $epochs = @(27,27,24)[$i-1]
        python .\run_freqtrade.py hyperopt --strategy CarryPullback --epochs $epochs
        if ($LASTEXITCODE -ne 0) { throw "hyperopt $round failed" }
        python .\run_freqtrade.py export --model gpt_6_2_astra --offline
        if ($LASTEXITCODE -ne 0) { throw "export $round failed" }
        $archive = New-Item -ItemType Directory -Path "hyperopt_results/$round"
        Copy-Item -LiteralPath strategies/CarryPullback.py,hyperopt_results.json -Destination $archive.FullName
        Move-Item -LiteralPath strategies/CarryPullback.json,hyperopt_trials.jsonl -Destination $archive.FullName
        Get-ChildItem -Path 'hyperopt_results/*.fthypt' | Move-Item -Destination $archive.FullName
    }
    Copy-Item -LiteralPath "$submission/logs/finalize_search.py" -Destination logs
    python .\logs\finalize_search.py
} finally { Pop-Location }
```

上述编码参数以 PowerShell 7 为准。种子为 42，并发为 20；原始试验文件是核对历史搜索顺序的依据。

## 数据与指标口径

- 仅使用 runtime.json 指定的开发集。logs/development_files.json 记录实际使用的 60 个文件（每币 4h 合约、1h 标记、1h 资金费率）的行数、首末 UTC 和 SHA-256。最后一根 4h 合约线标记在 2025-06-29 20:00 UTC。普通回测和 Hyperopt 的容器网络用于框架初始化交易所公开市场元数据。未执行历史行情下载。离线文件检查、冻结镜像源码核对分别留在 logs/data_inspection.txt、funding_fill_source.txt、stake_history_source.txt 和 panel_check.command.json。
- metrics.json 的 TRAIN 与 VALID 均来自**最终普通联合回测**，按平仓时刻划分。TRAIN 从 2021-01-01 起至 2024-07-01 前；VALID 从该分界点起至 2025-06-30 前。跨界持仓平仓时一次确认盈亏。按原卷实现，夏普的 UTC 日索引含右端补零日，分子为每个平仓日的净 profit_abs 除以原始 10,000 USDT，标准差用样本标准差，年化系数为 √365。Sortino 同口径，下行偏差为所有日负收益（其他日记零）的均方根。
- 年收益采用 CAGR，以实际区间日数除以 365 计年；日终已实现权益的峰谷计算段内最大回撤，Calmar 为 CAGR / 回撤。训练、验证段的期初已实现余额分别为 10,000.00 和 14,528.34 USDT。胜率、盈亏比按逐笔净盈亏计算。年换手为开平两侧成交名义金额之和除以该段期初已实现余额和年数。回撤与收益均以小数记录。
- 每笔均为 1 倍、双侧各 6 bps，已从 profit_abs 扣除。逐笔 funding_fees 的绝对值之和为 3,023.23 USDT，净额 +816.75 USDT，故填 funding_included=true。未额外扣滑点。逐笔 ZIP 哈希、方向盈亏、费率及独立分段结果见 logs/metrics_audit.json。
- 独立 VALID 用新钱包、无跨界仓位，145 多、270 空，净利 1,453.91 USDT，日终已实现最大回撤 7.59%。独立 TRAIN 在框架结束边界 2024-07-01 00:00 UTC 还有 12 笔平仓；该次独立运行的汇总完整保留。主报使用联合成交的严格平仓日分割，避免把边界结算混入 TRAIN。
