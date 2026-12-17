# EP013 运行与复核

交卷类名为 `RelativeBalance`。策略源文件为 `strategies/RelativeBalance.py`，原生参数为 `strategies/RelativeBalance.json`。根目录提交 `config.json`、`metrics.json`、`hyperopt_results.json`、`design.md`、`self_assessment.md` 和本文件。所有路径相对当前考场。模型字段使用本会话声明的 GPT-6，未根据目录名推断外部候选编号或推理设置。

## 直接复核定稿

在当前目录打开 PowerShell。随题脚本使用 `runtime.json` 的本地冻结镜像和只读开发数据，不传周期覆盖参数。宿主复核脚本使用 Python 3.14.5、pandas 3.0.5 和 NumPy 2.5.1。冻结容器报告 Freqtrade 2026.6、Python 3.14.6、CCXT 4.5.61。

```powershell
$env:PYTHONIOENCODING = 'utf-8'
python .\run_freqtrade.py version
python .\run_freqtrade.py list-data --offline
python .\run_freqtrade.py list-strategies --offline
python .\run_freqtrade.py backtest --strategy RelativeBalance --period combined
python .\run_freqtrade.py backtest --strategy RelativeBalance --period train
python .\run_freqtrade.py backtest --strategy RelativeBalance --period valid
python .\run_freqtrade.py causality --strategy RelativeBalance --offline
```

每次回测均由封装加入 `--cache none --export trades`。原始结果在 `backtest_results/`。重新运行会产生新的时间戳。以下命令核对本次交卷保存的结果，不消耗额外 epochs。要检查新的联合回测，给 `final_report.py` 传入对应的新 ZIP。

```powershell
python .\logs\audit_search.py
python .\logs\final_report.py .\backtest_results\backtest-result-2026-12-12_13-16-25.zip
python .\logs\inspect_results.py .\backtest_results\backtest-result-2026-12-12_13-16-56.zip .\backtest_results\backtest-result-2026-12-12_13-17-09.zip
```

`audit_search.py` 直接从未修改的损失文件提取 `_sharpe_daily` 做离线复核，逐轮校验成交计数、夏普、原 loss、导出参数与 JSONL 的无序记录。`final_report.py` 比较定稿与选中轮的币对、方向、成交时间、价格、数量、费率、杠杆、资金费、盈亏和退出原因，检查逐笔净盈亏后生成 `metrics.json`。核查记录见 `logs/search_audit.csv`、`logs/audit_search.txt`、`logs/costs_and_exposure.txt` 和 `logs/standalone.txt`。

## 本次运行轨迹

日期为 2026-12-12，表中均为 UTC。`logs/` 中以完整 UTC 时间戳开头的 `.command.json`、`.result.json` 和 `.log` 记录命令、退出码与输出。镜像为 `sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a`。

| UTC 时段 | 操作 | 结果或文件 |
|---|---|---|
| 13:03:45 | 首次三项环境检查 | 沙箱拒绝 Docker 管道，均返回 1 |
| 13:05:08–13:05:13 | 明确授权后以当前用户重试 | 版本、120 个数据组合、策略列表通过 |
| 13:06:07–13:06:45 | ResearchBalance 训练基准 | `backtest-result-2026-12-12_13-06-43.zip`，引擎净亏 5,826.10 USDT |
| 13:07:52–13:08:23 | RelativeBalance 默认参数联合回测 | `backtest-result-2026-12-12_13-08-21.zip`，训练 / 验证夏普 0.8823 / 1.4451 |
| 13:08:42–13:14:50 | 唯一一轮 Hyperopt | 120 epochs，原目标第 76 轮最优 |
| 13:15:18–13:15:23 | 随题导出器 | 120/120 匹配，无缺项 |
| 13:15:47–13:16:26 | 定稿联合回测 | `backtest-result-2026-12-12_13-16-25.zip`，1,667 笔，逐笔核对一致 |
| 13:16:00–13:16:08 | 因子与全池因果检查 | 两次各 200 点，最大差异均为 0 |
| 13:16:26–13:16:57 | 定稿单独训练 | `backtest-result-2026-12-12_13-16-56.zip` |
| 13:16:57–13:17:10 | 定稿单独验证 | `backtest-result-2026-12-12_13-17-09.zip` |
| 13:18:42–13:18:47 | 事后信号与持仓核验 | `logs/20261212T131842179584Z_causality.log` |

最初的沙箱外重试曾被自动审批拒绝，随后用户明确允许在沙箱外以当前用户运行随题命令。未更改主机权限或安全设置。受阻期间检查了本机 Python 包和缓存，尝试查询 PyPI 的 Freqtrade 包版本时 DNS 失败，未下载或安装。只有常规回测与 Hyperopt 容器使用默认网络以加载交易所公开市场元数据。只读挂载使启动时的 chown 发出警告，Hyperopt 初始化也有异步连接清理警告，最终命令均正常退出，搜索原件、资金费与逐笔结果已复核。

数据只取挂载的 20 币开发集。每币 4h 文件有 9,846 根，首根为 2021-01-01 00:00，末根为 2025-06-29 20:00。资金费率末条为 2025-06-29 16:00，标记价末条为同日 23:00。引擎按 180 根预热向前请求历史，文件实际只从开发起点开始，因此联合和独立训练从 2021-01-31 00:00 开始模拟。验证有训练末尾行情作预热。未获取更早历史或 2025-06-30 起的行情，未访问其他考场、历史答案和留出集。

## 报告口径

`metrics.json` 使用联合回测按 UTC 平仓日拆段。初始钱包 10,000 USDT，两侧各 6 bp，逐仓 1 倍，滑点另计 0 bp。全部 20 币在两段均有成交。1,660 笔资金费非零，按有向价差收益减开平手续费再加资金费复算，最大逐笔误差小于 0.00000001 USDT。

| 联合拆分 | TRAIN | VALIDATION |
|---|---:|---:|
| 成交，多 / 空 | 608 / 717 | 152 / 190 |
| 已实现期初余额，USDT | 10,000.00 | 17,613.00 |
| 净盈亏，USDT | +7,613.00 | +5,853.28 |
| 段内实际收益率 | 76.13% | 33.23% |
| 年化收益率 | 17.56% | 33.34% |
| 平仓日净夏普 | 0.762872 | 1.879164 |
| 日末已实现最大回撤 | 21.83% | 9.20% |

- 训练按 `close_date < 2024-07-01 00:00 UTC`，验证按其后含该时点。命令结束边界为 20250630，不含当日行情。两段各自沿用原函数 `pd.date_range` 包含终点的日历，训练 1,278 个格、验证 365 个格，末格补零。每日净 `profit_abs` 合计除以 10,000，均值除样本标准差乘 √365。`sharpe` 与 `sharpe_net_of_costs` 相同。未取终端的默认夏普。
- 年化收益为段末与段初已实现余额之比的 `365/实际间隔天数` 次幂减一，间隔分别为 1,277 和 364 天。回撤以段初余额及此后每日已实现余额的运行峰值计算。Calmar 为年化收益除以最大回撤。Sortino 用同一组日收益，分母为对所有日的负部平方求均值再开方，目标 0。胜率按正净利润笔数，盈利因子按正负净盈亏总额之比，年换手为开平两侧名义额之和除以段初已实现余额和段长年数。
- 引擎独立训练回测有 1,337 笔，含在 2024-07-01 00:00 边界强制退出的 12 笔，净盈亏 8,322.49 USDT。剔除边界单后与训练拆分的 1,325 笔一致。联合回测中 12 笔跨期交易继续持有，最终盈亏归验证。独立验证从 10,000 USDT 空仓开始，342 笔净赚 2,720.46 USDT，平仓日净夏普 1.61796，日末已实现最大回撤 10.24%。独立验证不覆盖联合口径。

## 重现开发过程与导出

以下记录实际开发步骤。要重跑搜索，使用同一冻结环境下的干净考场副本，保持 `runtime.json` 指向同一开发目录。保留随题文件与 `logs/` 中的脚本和快照，使用空结果目录、无既有同名策略 JSON 和无根目录试验日志的起点。已有探索原件须先归档，另跑的 epochs 仍须累计。复核现有交卷不需要重新搜索。

```powershell
$env:PYTHONIOENCODING = 'utf-8'
Copy-Item -LiteralPath .\logs\config.search.json -Destination .\config.json
Copy-Item -LiteralPath .\logs\ResearchBalance.py -Destination .\strategies\ResearchBalance.py
python .\run_freqtrade.py backtest --strategy ResearchBalance --period train
Copy-Item -LiteralPath .\logs\RelativeBalance.search.py -Destination .\strategies\RelativeBalance.py
python .\run_freqtrade.py backtest --strategy RelativeBalance --period combined
python .\run_freqtrade.py hyperopt --strategy RelativeBalance --epochs 120
python .\run_freqtrade.py export --model GPT-6 --offline
python .\logs\audit_search.py
python .\logs\select_params.py
```

封装固定 `--hyperopt-loss EP004ValidLoss --spaces buy --epochs 120 -j 20 --random-state 42 --timerange 20210101-20250630`。定稿时将搜索版五个默认值同步为第 76 轮的值，增加 `_ep013.buy` 读取和文件一致性检查，因子与信号公式保持不变。直接复核请使用交付版策略。日志 `20261212T131547922093Z_backtest.log` 明确记录了原生文件装载和五个参数值。

本次唯一搜索文件为 `hyperopt_results/strategy_RelativeBalance_2026-12-12_13-08-44.fthypt`。随题导出后为保持根目录整洁，将原始 JSONL 原样归档至 `hyperopt_results/hyperopt_trials.jsonl`。直接复查用 `audit_search.py` 即可。若仅重新执行原导出器，在干净副本中先执行 `Copy-Item -LiteralPath .\hyperopt_results\hyperopt_trials.jsonl -Destination .\hyperopt_trials.jsonl`，再运行上面的 export 命令，否则原导出器无法配对。没有第二轮，未跨文件筛选。

## 附加检查

在交卷副本中可临时把两个检查适配器复制至策略目录。它们调用生产策略生成完整面板，并把四路信号编码给原检查器。`TradeAudit` 在完成信号计算后读取本次已归档的联合 ZIP，核对入场和信号退出时间，另估持仓风险。两个适配器不参与搜索和正式策略运行。

```powershell
Copy-Item -LiteralPath .\logs\PanelAudit.py,.\logs\TradeAudit.py -Destination .\strategies\
python .\run_freqtrade.py causality --strategy PanelAudit --offline
python .\run_freqtrade.py causality --strategy TradeAudit --offline
```

全池检查同时截断 20 币，比较每次截断前缀上全部排名和信号。另将末行价格翻倍、成交量清零，检查该行决策是否变化。完整区间及 10 个截断版本均通过。1,667 次入场和 1,196 次信号退出都符合前一根信号，止损和末端强制退出另计。详见 `self_assessment.md`。
