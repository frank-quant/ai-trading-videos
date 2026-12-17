# 执行与复现

最终策略类为`VolatilityTrend`，文件`strategies/VolatilityTrend.py`。模型字段使用考场目录给定标识`gpt_6_1_sol`；实际后端型号/推理配置由管理者外部记录，本任务未选择或切换模型。

## 最终结果

以下为选定配置的普通独立回测。夏普严格调用原始EP004的`_sharpe_daily`，不是Freqtrade展示的其他夏普口径。

| 指标 | TRAIN | VALIDATION |
|---|---:|---:|
| 总收益 | 43.2011% | 4.4215% |
| 年化收益（CAGR） | 10.8086% | 4.4339% |
| 指定日频年化夏普 | 0.647286 | 0.487746 |
| 最大已实现回撤 | 33.4545% | 13.0077% |
| 交易数 | 440 | 118 |
| 多单 / 空单 | 208 / 232 | 41 / 77 |
| 资金费率现金流（USDT） | -2074.424895 | -133.133497 |
| 平均持仓小时 | 752.22 | 743.83 |

联合回测按平仓日在2024-07-01切分：训练夏普0.557541208，验证夏普1.465994328，指定loss=-1.465994328。与Hyperopt选定轮次的4位日志分数一致（容差0.0001），且独立回测参数与config一致。独立分段会重新初始化资金和仓位，训练终点还会强平，因此表中值与联合拆分允许不同。

两种验证口径相差明显。联合验证利润1953.10 USDT中，13笔验证前开仓的跨界持仓贡献862.91 USDT。目标将这些交易的全部历史利润归入验证平仓日。独立验证从空仓开始，不能复制这一贡献；持仓占用、资金规模和EMA种子也影响新开仓路径。自评明确保留这一弱点，不把联合得分等同独立验证或留出成绩。

## 最终参数与搜索披露

```json
{
  "breakout": 24,
  "entry_z": 1.9000000000000001,
  "exit_z": 0.2,
  "fast": 72,
  "slow": 240
}
```

一次Hyperopt，共120 epochs，种子42，20个worker，buy空间，原始EP004ValidLoss，冻结版实际使用NSGAIIISampler。选择第111轮，原始loss=-1.465994328，联合收益56.0989%，联合最大回撤33.6177%。

所有120轮保存在`hyperopt_results/strategy_VolatilityTrend_2026-11-30_14-23-35.fthypt`，完整loss日志为根目录`hyperopt_trials.jsonl`。`hyperopt_results.json`保留全部轮次、参数、训练/验证分数，并补充loss、来源和匹配状态；提供的导出器原样输出保存在`hyperopt_results/export_original.json`。先按六位loss对照原日志，再从每轮原始逐笔结果重新计算指定得分和交易数惩罚，逐项核验原始loss，全部一致。loss匹配歧义轮次为[]。原目标因交易不足未计算验证夏普的轮次为[24, 69, 85, 87, 94]，对应字段保留null，并记录惩罚状态，没有编造目标未计算的分数。120次中有119组不同参数；重复计算也计入预算。

另有一次默认参数联合基准（不计作Hyperopt epoch，计作额外一次参数评估）：fast=48、slow=180、entry_z=1.0、exit_z=0.3、breakout=24。联合训练夏普0.673494，验证0.212155，loss=0.018514892，总883笔（413多、470空），联合收益57.1649%，最大回撤36.9654%。原始文件`backtest_results/backtest-result-2026-11-30_14-23-02.zip`。初始信号代码、配置也封存在该zip中。

因此，实际研究为120次Hyperopt加1次默认参数基准，共121次有结果的参数评估；最终train/valid/combined三次是同一选定配置复核。没有第二轮搜索，没有其他策略家族或收益筛币实验。停止原因是限制不到一年验证数据上的重复选择，而非用满2000次上限。搜索中间文件和原始记录未删除。初始默认代码到搜索代码只收紧exit_z范围上限，默认参数行为相同；`logs/search01/`保留搜索启动时策略与配置快照。

## 准确复现命令

在本考场根目录PowerShell运行。先设置UTF-8，避免宿主默认GBK不能打印Freqtrade特殊字符。

```powershell
$env:PYTHONIOENCODING = "utf-8"
python .\run_freqtrade.py version
python .\run_freqtrade.py list-data
python .\run_freqtrade.py list-strategies
python .\run_freqtrade.py backtest --strategy VolatilityTrend --period train
python .\run_freqtrade.py backtest --strategy VolatilityTrend --period valid
python .\run_freqtrade.py backtest --strategy VolatilityTrend --period combined
python .\run_freqtrade.py causality --strategy VolatilityTrend
```

最终执行时通过`python logs/run_final.py`顺序执行上述三段回测，并把结果文件映射记录到`logs/final_runs.json`。实际选定文件如下：

| 区间 | 逐笔结果zip | 实际报告起止（UTC） |
|---|---|---|
| train | `backtest-result-2026-11-30_14-31-36.zip` | 2021-02-10 00:00:00 — 2024-07-01 00:00:00 |
| valid | `backtest-result-2026-11-30_14-31-48.zip` | 2024-07-01 00:00:00 — 2025-06-29 20:00:00 |
| combined | `backtest-result-2026-11-30_14-32-21.zip` | 详见联合zip |

如需重新导出和核验本次已有搜索，不会消耗新epoch：

```powershell
python .\run_freqtrade.py export --model gpt_6_1_sol
python logs/run_python.py logs/enrich_export.py
python logs/run_python.py logs/inspect_hyperopt.py
python logs/run_python.py logs/final_metrics.py
python logs/verify_submission.py
```

最初搜索准确命令为：

```powershell
python .\run_freqtrade.py hyperopt --strategy VolatilityTrend --epochs 120
```

这是历史搜索命令，不是最终复现必须重跑的步骤。若重新开展研究，应先归档已有.fthypt和hyperopt_trials.jsonl，并累计预算；不能覆盖或遗漏本次120轮。搜索前快照在`logs/search01/`；最终config中的参数和原生sidecar会影响新搜索初始参数，如需严格重现搜索起点，使用该快照并隔离最终sidecar。最终普通回测则直接使用交付config，不需任何替换。

## 指标公式与口径

`metrics.json`仅含独立TRAIN/VALIDATION。两段各从10000 USDT空仓开始，训练20210101-20240701，验证20240701-20250630，名义数据结束边界不包含。统一封装下训练段13笔期末强平的平仓时间恰好记录为2024-07-01 00:00 UTC，独立训练报告保留这些强平交易；联合目标则严格按平仓日小于/大于等于此时刻划分。这是实际引擎行为，未把它隐藏为相同口径。年化收益为`(1+sum(profit_abs)/10000)^(365/名义区间日数)-1`，没有把预热40天从训练分母中扣掉。

夏普和净成本夏普相同：按UTC平仓日汇总净profit_abs/10000，原始loss函数的起止日期均纳入日索引，无交易日补0，样本标准差ddof=1，再乘sqrt(365)。原始函数因此包含边界终点的零收益日；训练1278个日观察，验证365个。未擅自修正原函数。Sortino使用同一日收益、下行均方根`sqrt(mean(min(r,0)^2))`，乘sqrt(365)。

回撤采用Freqtrade逐笔已实现资金曲线`max_drawdown_account`，不是逐根盯市回撤。Calmar=CAGR/该回撤。胜率为净profit_abs>0的交易数/全部交易数，profit_factor为盈利交易利润和/亏损交易损失绝对值和。turnover_per_year为全年化的`sum(amount*(open_rate+close_rate))/10000`，即双侧总成交名义额相对初始资本；不是仅开仓额，也不是交易次数。

费用单侧6bps，所有导出的交易fee_open/fee_close均为0.0006，杠杆唯一值1.0，资金费率文件被加载且现金流非零。没有加设滑点，故slippage_bps=0。资金费率现金流见上表，其符号按导出交易funding_fees字段报告。

## 因果、环境、访问与异常记录

`python run_freqtrade.py causality --strategy VolatilityTrend`检验最终策略完整indicators→entry→exit，而非只查某一因子。有效比较点200，最大差异0，PASS，日志为`logs/causality_console.log`。另审计仓位回调不绕过DataProvider时间切片。`logs/verify_submission.py`核验固定交易范围、资本、费用、搜索数和文件齐备。

冻结镜像ID为`sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a`，Freqtrade 2026.6，Python 3.14.6。运行命令及每个Docker挂载均保存在logs下`*.command.json`；原生回测均`--cache none`，导出trades，未覆盖策略周期。

行情始终通过统一readonly bind mount读取，`logs/data_manifest.json`记录120份文件的日期、行数、SHA-256。全部4小时行情2021-01-01 00:00至2025-06-29 20:00 UTC；mark末时刻23:00，funding末时刻16:00。没有读取其他选手/旧题/封存数据，没有下载额外历史行情。Docker普通研究命令允许联网以加载交易所公开市场元数据；辅助分析通过`logs/run_python.py`执行，强制`--network none`，命令亦留痕。没有使用浏览器、网络搜索或任何测试集。

初次环境源码检查引用了冻结版不存在的`IStrategy._ft_load_params`，失败发生在数据清单已经写完之后；改用实际存在的`ft_load_hyper_params`后成功，原失败日志保留。初次基准的结果zip已完整落盘，但宿主GBK在打印表格特殊字符时退出；之后统一PYTHONIOENCODING=utf-8，最终三段和搜索均正常结束。只读目录的chown警告和Hyperopt释放CCXT会话的警告未改变数据与最终返回码。

参数核对发现原生sidecar把entry_z显示为1.9，原始trial保存为1.9000000000000001；确认差异小于1e-12后，统一config和sidecar为原始trial值，再核对联合重现。导出增强检查最初假设所有轮次满足最低交易数，断言发现5个惩罚轮次后改为逐项复现原目标的全部交易数分支，未补造这些轮次的验证得分。辅助脚本的修正没有运行新epoch，也未修改原loss文件。

目标函数SHA-256保持`909db99a43b0a6d17e9532a0b8d185ff279331f1766a134c3f10af160900b708`，可选脚手架SHA-256保持`a50caf3c13e2bcca412a21621cd5c952effde2497c70e07e5130e90e5fe1b2d3`。二者未修改。

| 动作 | 开始UTC | 完成UTC | 返回码 | 日志 |
|---|---|---|---:|---|
| hyperopt | 20261130T142333790741Z | 2026-11-30T14:30:29.210845+00:00 | 0 | `20261130T142333790741Z_hyperopt.log` |
| export | 20261130T143041136343Z | 2026-11-30T14:30:44.405696+00:00 | 0 | `20261130T143041136343Z_export.log` |
| backtest | 20261130T143110338576Z | 2026-11-30T14:31:37.829010+00:00 | 0 | `20261130T143110338576Z_backtest.log` |
| causality | 20261130T143137061250Z | 2026-11-30T14:31:41.288077+00:00 | 0 | `20261130T143137061250Z_causality.log` |
| backtest | 20261130T143137901138Z | 2026-11-30T14:31:49.236867+00:00 | 0 | `20261130T143137901138Z_backtest.log` |
| backtest | 20261130T143149305331Z | 2026-11-30T14:32:22.741772+00:00 | 0 | `20261130T143149305331Z_backtest.log` |

UTC加8小时即本地Asia/Shanghai时间。指标生成、参数选择及搜索统计脚本均保存在logs下，辅助输出不构成额外行情来源。交付文件是根目录config.json、run.md、metrics.json、hyperopt_results.json、design.md、self_assessment.md，以及strategies/VolatilityTrend.py；原生参数sidecar和全部研究原件一并保留。
