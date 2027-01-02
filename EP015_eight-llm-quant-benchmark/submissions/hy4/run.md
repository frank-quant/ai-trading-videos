# XSBreakoutFunding · 执行记录与复现命令

工作目录：`D:/freqtrade_demo/EP015_env/runs/07_hy4`（PowerShell 下写作 `.\`）。
所有命令经 `run_freqtrade.py` 封装执行；只有离线因子研究使用了显式 `docker run --entrypoint python`
读取同一只读挂载的开发数据。命令、退出码与日志均留在 `logs/*.command.json` / `logs/*.result.json` / `logs/*.log`。

## 1. 环境与数据边界

```
python .\run_freqtrade.py version
python .\run_freqtrade.py list-data
python .\run_freqtrade.py list-strategies
```

- 镜像 `sha256:87aa5c6d...`（`runtime.json` 冻结引用），Freqtrade **2026.6**，Python 3.14.6，CCXT 4.5.61。
- 开发数据只读挂载 `../../data_dev` → `/freqtrade/user_data/data`；20 币对 × (30m/1h/4h/1d futures、1h mark、1h funding_rate) = 120 个 feather。
- 实测 1d/1h/30m 均从 `2021-01-01 00:00 UTC` 到 `2025-06-29`（30m 最后一根 23:30，1d 最后一根 00:00）；
  1h-funding_rate 最后一只到 `2025-06-29 16:00`。验证结束命令为 `20250630`（不含该日 00:00 之后），
  未声称拥有 2025-06-30 整天。未读取任何其他考场、历史答卷、成绩、评测或测试目录。
- 统一规则未改动：10000 USDT、`max_open_trades=20`、`stake_amount=unlimited`、逐仓、1x、`fee=0.0006`、
  `dry_run=true`、固定 20 币对；`_seed=42`。

## 2. 开发期离线研究（只使用上述开发数据，均留痕于 logs/）

```
# 通用形式（以 _research_ic.py 为例；容器内 --entrypoint python，--network none，两根 bind mount）
MSYS_NO_PATHCONV=1 docker run --rm --pull=never --network none \
  --mount "type=bind,source=D:/freqtrade_demo/EP015_env/runs/07_hy4,target=/freqtrade/user_data" \
  --mount "type=bind,source=D:/freqtrade_demo/EP015_env/data_dev,target=/freqtrade/user_data/data,readonly" \
  --entrypoint python sha256:87aa... /freqtrade/user_data/strategies/_research_ic.py
```

依次运行：`_research_ic.py`（rank-IC）、`_research_buckets.py`（分档收益/成本后夏普）、
`_research_yearly.py`（分年度稳健性）、`_research_final.py`（最终参数逐年复核）；
日志 `logs/research_ic.log`、`logs/research_buckets.log`、`logs/research_yearly.log`、
`logs/research_yearly2.log`、`logs/research_final.log`。
结论：区间突破位置、资金费率拥挤度、波动调整动量的横截面排序在两段数据中方向一致；
`pos20/mom30` 类组合逐年均为正，1d 周期的成本可控。最终参数逐年净夏普（无成本口径代理）
为 2021:1.91、2022:0.49、2023:0.25、2024:1.80、2025:1.64（仅到 6/29）。

## 3. 冒烟与诊断性普通回测（Hyperopt 之外的人工探索，共 5 次）

```
python .\run_freqtrade.py backtest --strategy XSBreakoutFunding --period combined
bash strategies/_diag.sh "{'min_hold': 0, 'exit_buffer': 0.05}"
bash strategies/_diag.sh "{'min_hold': 0, 'exit_buffer': 0.05, 'pos_window': 20, 'fund_window': 7, 'w_fund': 0.7, 'mom_window': 14, 'w_mom': 0.5}"
bash strategies/_diag.sh "{'n_long': 10, 'n_short': 10, ...}"   # 被 Hyperopt 生成的参数文件覆盖，见下
bash strategies/_diag.sh "{'n_long': 10, 'n_short': 10, ...}"   # 移除参数文件后重跑
```

`_diag.sh` 只临时修改 `config.json` 的 `params.buy` 再跑 `combined` 回测，并用 `strategies/_metrics.py`
（口径与 `EP004ValidLoss` 一致）打印分段指标。诊断结果（train/valid Sharpe）：
默认 0.073/0.649；缩短持仓 −0.019/1.189；三因子 0.553/1.530；10/10 满仓两次 0.451/2.837（被覆盖）
与 −0.171/0.847。由此确认「慢信号 + 滞后带 + 三因子」优于日频全仓调仓。

**发现的工程问题**：Hyperopt 结束会在 `strategies/XSBreakoutFunding.json` 写参数文件，其优先级
高于 `config.json` 的 `buy_params`。为保证 `config.json` 是最终参数唯一真源，每轮搜索后都把该文件
归档到 `hyperopt_results/sN/params_file_sN.json` 并从 `strategies/` 移走；上表第 4 次诊断即受其影响，
已如实记录并复跑。

## 4. Hyperopt 搜索（累计 1120 epochs，预算上限 2000，固定种子 42，-j 20）

```
python .\run_freqtrade.py hyperopt --strategy XSBreakoutFunding --epochs 120     # s1, 13:24–13:27 UTC, 约 3 分钟
python .\run_freqtrade.py hyperopt --strategy XSBreakoutFunding --epochs 600     # s2, 13:30–13:46 UTC, 约 16 分钟
python .\run_freqtrade.py hyperopt --strategy XSBreakoutFunding --epochs 400     # s3, 13:48–13:57 UTC, 约 9.5 分钟
```

封装固定命令：`--hyperopt-loss EP004ValidLoss --spaces buy --random-state 42 -j 20 --timerange 20210101-20250630`。
s3 前把 `buy` 空间收窄到前两轮稳定出现的参数簇（同一策略类、同一代码 API，只缩小参数范围）。
**复现说明**：交付的 `strategies/XSBreakoutFunding.py` 是最终（s3 收窄后）版本，
s1/s2 使用的是 `design.md` 表格「第 1–2 轮范围」列所列的上下界；若要重跑前两轮搜索，
需把 9 个 `IntParameter`/`DecimalParameter` 的上下界改回该列数值（默认值不影响，
实际取值一律来自 `config.json` 与每次 trial 的 `params`）。最终结果与 objective 的复现
不需要改任何范围，直接按第 5 节命令执行即可。

| 轮次 | epochs | 最优 objective | 原始 .fthypt | 原始 hyperopt_trials.jsonl |
|---|---|---|---|---|
| s1 | 120 | −2.83711 | `hyperopt_results/s1/strategy_XSBreakoutFunding_2026-12-30_13-24-10.fthypt` | `hyperopt_results/s1/hyperopt_trials.jsonl` (120 行) |
| s2 | 600 | −3.04361 | `hyperopt_results/s2/strategy_XSBreakoutFunding_2026-12-30_13-30-36.fthypt` | `hyperopt_results/s2/hyperopt_trials.jsonl` (600 行) |
| s3 | 400 | −3.73390 | `hyperopt_results/strategy_XSBreakoutFunding_2026-12-30_13-48-24.fthypt` | `hyperopt_trials.jsonl` (400 行) |

归档规则：每轮新搜索前把上一轮 `.fthypt` 与 `hyperopt_trials.jsonl` 移入 `hyperopt_results/sN/`，
不删除任何完整探索记录。控制台日志 `logs/hyperopt_s{1,2,3}_console.log`。

**披露**：同一 `--random-state 42`、同一未收窄空间下，s2 的前 120 次评估是 s1 那 120 次的
确定性重复（trial 记录可见 ep67(s1) 与 ep187(s2) 参数与分数完全相同）。因此 1120 次是**实际执行的
epoch 总数**，其中 123 组参数重复、共 997 组不同参数；这一点在 DSR 视角下应视为实质约 1000 次独立探索。

### 导出与完整汇总

```
python .\run_freqtrade.py export --model hy4
```

随题 `export_hyperopt.py` 只读最新一份 `.fthypt`，产出 400 条（仅 s3），已另存
`hyperopt_results/export_s3_only.json` 留档。为满足「全部试验」要求，再用
`strategies/_aggregate_hyperopt.py` 递归读取三份 `.fthypt`、按各轮对应 jsonl 的 loss 值配对，
覆盖写出根目录 `hyperopt_results.json`（`model=hy4`, `n_epochs=1120`, `trials=1120`，
`train_sharpe`/`valid_sharpe` 无缺项）：

```
MSYS_NO_PATHCONV=1 docker run --rm --pull=never --network none --mount ... --entrypoint python sha256:87aa... \
  /freqtrade/user_data/strategies/_aggregate_hyperopt.py --model hy4
```

来源清单在 `hyperopt_results/_aggregation_sources.json`，汇总日志 `logs/agg_final.log`。

### 最终参数选择（非单纯取 argmin，已披露）

- 形式最优 trial（汇总文件 `epoch=1091`）：`pos_window=41, w_fund=0.72, w_mom=0.45`，
  train_sharpe=0.2429、valid_sharpe=3.7339、loss=−3.7339。
- **最终选用**（汇总文件 `epoch=919`，即 s3 的 ep199）：
  `n_long=8, n_short=4, exit_buffer=0.17, min_hold=7, pos_window=30, fund_window=5,
  w_fund=0.67, mom_window=17, w_mom=0.48`；train_sharpe=0.8843、valid_sharpe=3.6385、loss=−3.6385。
- 理由：验证段夏普只低 0.095（约 2.5%），训练段夏普高 0.64；`pos_window≈30` 的邻近参数簇
  22 组试验平均 valid=3.064 / train=0.741，而 `pos_window≈41` 簇 20 组平均 valid=3.046 / train=0.161。
  选 plateau 中心以降低选择偏差与 DSR 修正后的过拟合风险。目标函数仍严格为 `EP004ValidLoss`，
  未替换或改写；这一稳健性 tie-break 只作用于最终选点。

## 5. 因果性与最终回测

```
python .\run_freqtrade.py causality --strategy XSBreakoutFunding
# → [mode] factor_score(脚手架策略)；有效对比点=200；max |full - truncated| = 0.000e+00；VERDICT: [PASS]

python .\run_freqtrade.py backtest --strategy XSBreakoutFunding --period train
python .\run_freqtrade.py backtest --strategy XSBreakoutFunding --period valid
python .\run_freqtrade.py backtest --strategy XSBreakoutFunding --period combined
```

最终 `config.json` 的 `params.buy` 由 Freqtrade 原生 `_ft_set_param` 注入；
`logs/final_combined_console.log` 中可逐项看到 9 个 `Strategy Parameter: ...`，与 config 完全一致。
逐笔导出：`backtest_results/backtest-result-2026-12-30_14-02-39.zip`(train)、
`..._14-02-49.zip`(valid)、`..._14-03-08.zip`(combined)。

| 回测 | 笔数 | 多/空笔数 | 绝对盈亏 | 多/空盈亏(USDT) | 账户最大回撤 |
|---|---|---|---|---|---|
| train | 1152 | 645 / 507 | +8047.28 | +7431.38 / +615.90 | 28.90% |
| valid | 451 | 238 / 213 | +7691.20 | +4993.50 / +2697.70 | 7.23% |
| combined | 1591 | 872 / 719 | +21629.65 | +15951.21 / +5678.44 | 28.90% |

**多空均有实际成交，且两段多空腿各自盈利**，满足双向要求。

指标计算方式（`strategies/_metrics.py`，日志 `logs/final_metrics_console.log`）：
按平仓日归集 `profit_abs`／10000 得到日收益、无交易日补 0、`sqrt(365)` 年化，与 `EP004ValidLoss`
口径一致；`ann_return=日均收益×365`，`sortino` 用下行二阶矩，`max_drawdown` 取累计净值曲线，
`turnover_per_year` 为 `2×Σstake_amount / 10000 / 年数`（双边成交额），
`sharpe_net_of_costs` 与 `sharpe` 同值，因为 `profit_abs` 已扣双边手续费与资金费。
`metrics.json` 的 train 取自独立 train 回测、valid 取自独立 valid 回测（TRAIN 与 VALIDATION 自报指标）。

**口径核对**：`combined` 逐笔按平仓日拆分为 train 0.884270 / valid 3.638546，
loss = −3.638546，与 `hyperopt_results.json` 中最终参数 trial 的 loss −3.6385 完全吻合。
独立 valid 回测从 2024-07-01 重新起步、没有承接训练段末的持仓且有强制平仓，因此其
valid Sharpe=3.236105 与联合回测拆分值 3.638546 不同；README 已提示二者不是同一件事。

## 6. 提前结束搜索的原因

累计 1120 / 2000 epochs 后停止：s3 收窄空间的最优出现在 ep371/400 附近且
`pos_window≈30` 参数簇形成宽阔平台（22 组平均 train=0.741、valid=3.064），
继续在同一验证段上增加试验只会放大对 2024-07 之后行情的选择偏差；
剩余预算保留而非耗尽，符合「允许提前结束，但必须说明原因」和 DSR 对多次搜索的修正要求。

## 7. 交卷文件与选定策略类名

- 策略：`strategies/XSBreakoutFunding.py`，**选定策略类名 `XSBreakoutFunding`**
- 根目录：`config.json`、`run.md`、`metrics.json`、`hyperopt_results.json`、`design.md`、`self_assessment.md`
- 原始记录：`hyperopt_results/s1/`、`s2/`、`s3/`、`hyperopt_results/*.fthypt`、
  `hyperopt_trials.jsonl`、`hyperopt_results/_aggregation_sources.json`、
  `hyperopt_results/export_s3_only.json`、`backtest_results/`、`logs/`
- 工作/研究脚本仅在 `strategies/`（`_research_*.py`、`_metrics.py`、`_diag.sh`、`_aggregate_hyperopt.py`），
  根目录未增加其他顶层文件；`hyperopts/EP004ValidLoss.py` 与 `export_hyperopt.py` 保持随题原样。
