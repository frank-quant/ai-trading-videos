# 复现与审计

工作目录为本考场根目录，以下均为 PowerShell。model 使用考场目录标识 gpt_6_3_astra，不自行推定外部参赛型号或推理设置。冻结环境为 runtime.json 指定的本地镜像，Freqtrade 2026.6、容器 Python 3.14.6、CCXT 4.5.61。宿主机 Python 3.14.5，复算使用 pandas 3.0.5、NumPy 2.5.1 以及 pyarrow。时间均为 UTC。所有 Docker 操作只走随题 run_freqtrade.py。未下载行情，未使用其他目录的策略或评测数据。封装默认允许引擎请求公开交易所元数据。

## 直接验证交卷

无需重跑搜索。在当前文件状态执行下列命令。普通回测使用策略同名参数文件，config.json 的 _selected_params 是可核对的副本，类默认值也同步。每次复测会产生新时间戳的压缩包。

~~~powershell
python -X utf8 .\run_freqtrade.py version
python -X utf8 .\run_freqtrade.py list-data
python -X utf8 .\run_freqtrade.py list-strategies
python -X utf8 .\run_freqtrade.py causality --strategy RegimeSwing
python -X utf8 -B .\logs\check_signals.py
python -X utf8 .\run_freqtrade.py backtest --strategy RegimeSwing --period combined
python -X utf8 .\run_freqtrade.py backtest --strategy RegimeSwing --period train
python -X utf8 .\run_freqtrade.py backtest --strategy RegimeSwing --period valid
~~~

## 原始执行轨迹

2026-12-12 12:43:22 首次 version 遭沙箱 Docker 管道拒绝，日志 20261212T124322750374Z_version.log。自动审批因考场禁止自行提权拒绝了首次沙箱外版本检查。用户随后明确授权仅以当前用户权限通过封装执行，未修改主机安全设置。12:45:38 版本通过，12:45:49–50 数据及策略枚举通过。初次检查和基线命令使用 python，后续用 python -X utf8 避免终端编码问题。挂载数据只读，镜像启动时出现只读 chown 提示。Hyperopt 初始化有 asyncio 连接清理告警，执行结果、逐轮成交和导出均单独核对。

12:46:00 逆势基线以 logs/base_config.json 和 logs/baseline.py 为准，策略类当时为 RelativeSwing。执行 python .\run_freqtrade.py backtest --strategy RelativeSwing --period combined。引擎写出 backtest_results/backtest-result-2026-12-12_12-46-26.zip 后，封装向 GBK 终端打印项目符号失败，故该条无完成 JSON。已读取其中 4,569 笔交易，仅用于诊断，未当作正式成绩。

每个封装调用的原始 Docker argv、日志、起止时间和返回码见 logs 下同前缀的 command.json、log 和 result.json。只用冻结开发数据。引擎会为 200 根预热向前请求窗口，日志确认 4h 文件实际从 2021-01-01 00:00 开始，到 2025-06-29 20:00 结束。联合回测可交易区间从 2021-02-03 08:00 开始。验证独立运行可使用训练末尾预热。20250630 表示开区间上界。

## 搜索复现和归档

以下为执行过的搜索命令，合计 160 次。仅在重新获得独立预算、使用同布局的干净考场副本时重放。现有交卷可直接用归档复算，无须增加试验次数。初始配置是 logs/base_config.json，第一轮使用 strategies/RelativeSwing.py，第二轮使用 hyperopt_results/round2/RegimeSwing.py 的搜索期版本放至 strategies 下。每轮开始时策略旁没有同名参数 JSON。每轮导出完成后，将生成的 .fthypt、.last_result.json、根目录 hyperopt_trials.jsonl、hyperopt_results.json 及同名策略参数 JSON 一并归入对应 round 子目录，再开始下一轮。随题导出器只读取最新一份，交卷后直接运行 export 不能替代汇总。

~~~powershell
python -X utf8 .\run_freqtrade.py hyperopt --strategy RelativeSwing --epochs 60
python -X utf8 .\run_freqtrade.py export --model gpt_6_3_astra
# 完成第一轮归档后
python -X utf8 .\run_freqtrade.py hyperopt --strategy RegimeSwing --epochs 100
python -X utf8 .\run_freqtrade.py export --model gpt_6_3_astra
~~~

| 搜索 | 时间 UTC | 原件所在目录 | 原始结果 |
|---|---|---|---|
| 1–60 | 12:47:01–12:49:35，12:49:43 导出 | hyperopt_results/round1 | strategy_RelativeSwing_2026-12-12_12-47-03.fthypt |
| 61–160 | 12:50:01–12:53:09，12:53:16 导出 | hyperopt_results/round2 | strategy_RegimeSwing_2026-12-12_12-50-03.fthypt |

两轮均为 --spaces buy、--random-state 42、-j 20、--hyperopt-loss EP004ValidLoss、--timerange 20210101-20250630。两轮分别有 60 和 100 个不同的六位小数 loss，随题导出器匹配 160/160。logs/merge.py 顺序核对参数、交易门槛、双向成交及两段夏普，并保留原始 loss、轮次、局部 epoch 与策略类。文件哈希见 hyperopt_results/sources.json。原目标 SHA256 为 909db99a43b0a6d17e9532a0b8d185ff279331f1766a134c3f10af160900b708，未改动。第一轮训练分组诊断可运行 python -X utf8 -B logs/regime.py。两轮摘要可分别用 python -X utf8 -B logs/search_summary.py 1 和末尾改为 2 查看。

## 交卷结果复算

下列命令按原有归档路径从头合并、同步最优参数并重算交卷指标。若仅检查现有文件，可直接用最后一条。若使用新回测结果，给 report.py 依次传入新的联合、训练、验证压缩包。verify.py 中的日志时间戳对应本次原始执行。

~~~powershell
python -X utf8 -B logs/merge.py
python -X utf8 -B logs/select_best.py
python -X utf8 -B logs/report.py backtest_results/backtest-result-2026-12-12_12-53-57.zip backtest_results/backtest-result-2026-12-12_12-54-14.zip backtest_results/backtest-result-2026-12-12_12-54-33.zip
python -X utf8 -B logs/risk.py
python -X utf8 -B logs/verify.py
~~~

12:53:43–12:53:59 联合回测，12:54:02–12:54:15 训练独立回测，12:54:26–12:54:34 验证独立回测。12:53:47–12:53:50 随题因果检查通过 200 个因子对比点，最大差 0。logs/check_signals.py 另用固定种子生成合成 OHLCV，调用真实的面板及进出场方法，检查四个截断点、当根大幅扰动、断量和信号冲突。宿主机无 Freqtrade 时仅模拟参数声明和数据提供接口，不模拟交易。

| 口径 | 多 / 空 | 净收益 USDT | 年化收益 | 日夏普 | 日最大回撤 |
|---|---:|---:|---:|---:|---:|
| 联合按平仓日切训练 | 1,222 / 542 | 2,113.40 | 5.63% | 0.5697 | 17.11% |
| 联合按平仓日切验证 | 327 / 232 | 2,490.90 | 20.63% | 1.7541 | 5.97% |
| 独立训练 | 1,222 / 542 | 2,113.40 | 5.63% | 0.5697 | 17.11% |
| 独立验证 | 327 / 232 | 2,074.37 | 20.81% | 1.7696 | 5.89% |

metrics.json 仅填联合拆分。以 2024-07-01 00:00 UTC 分割，左段严格小于，右段大于等于。本次无跨段持仓，独立回测开平时刻、方向和退出类型与对应分段一致。独立验证钱包重置到 10,000，而联合验证承接 12,113.40，数量取整等会产生差异。两段都有全部 20 币成交。详见 logs/audit.json 与 logs/risk.json。

- 夏普直接复用原文件的 _sharpe_daily 函数体，按 UTC 平仓日汇总净 profit_abs 除以 10,000。原函数日索引含首尾，末日额外补零，样本标准差并乘 √365。两列夏普均已扣费并计入资金费。Sortino 用同一日序列和零目标，下行偏差取所有日负部平方均值的平方根。
- 年化收益按各段期初已实现权益和实际日历跨度计算复合年化，包含训练预热期。最大回撤按含期初值的逐日已实现权益与运行峰值计算，Calmar 为上述年化收益除以回撤。利润因子为盈利额除以亏损绝对额，胜率按净盈利成交笔数计。
- 年换手为开仓加平仓名义成交额总和除以段初权益再除以年数，单位为倍。逐笔 funding_fees 非零，训练与验证合计分别为 −832.34 和 −90.71 USDT，已包含在净盈亏中，不重复扣减。额外滑点敏感性仅作选后静态诊断。
