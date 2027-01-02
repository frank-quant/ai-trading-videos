# 执行记录（run.md）—— XsTrendCarry

所有命令在考场根目录 `D:\freqtrade_demo\EP015_env\runs\03_glm_5_4` 下用 Git Bash 执行（封装脚本内部调用 Docker 冻结镜像 `sha256:87aa5c6d…`，Freqtrade 2026.6）。时间为 UTC（本机时间 +8）。每次封装命令都会在 `logs/` 留下 `<时间戳>_<动作>.command.json / .log / .result.json` 三个文件，下表的时间戳与之对应。

## 1. 复现最终结果的准确命令

```powershell
python .\run_freqtrade.py backtest --strategy XsTrendCarry --period combined   # metrics.json 的数据来源（联合回测按平仓日拆分）
python .\run_freqtrade.py backtest --strategy XsTrendCarry --period train      # 独立训练段回测
python .\run_freqtrade.py backtest --strategy XsTrendCarry --period valid      # 独立验证段回测
python .\run_freqtrade.py causality --strategy XsTrendCarry                    # 因果检查
python .\run_freqtrade.py hyperopt --strategy XsTrendCarry --epochs 300        # 第 1 轮（参数空间见 hyperopt_results/round1/strategy_param_space_round1.md）
python .\run_freqtrade.py hyperopt --strategy XsTrendCarry --epochs 200        # 第 2 轮（收窄后的空间，即最终策略文件中的范围）
python .\run_freqtrade.py export --model glm-5.4                               # 官方导出器：只读最新一份 .fthypt
```

Hyperopt 内部实际执行的 Docker 命令（两轮相同，仅 `--epochs` 不同）：
`docker run --rm --pull=never --mount … --workdir /freqtrade <image> hyperopt --userdir /freqtrade/user_data --config /freqtrade/user_data/config.json --strategy XsTrendCarry --hyperopt-loss EP004ValidLoss --spaces buy --epochs 300 -j 20 --random-state 42 --timerange 20210101-20250630`

复现 hyperopt 时注意：第 1 轮的参数范围比最终策略文件更宽（见上述快照文件）；两轮均使用随机种子 42。重新回测只需最终策略文件与 config.json。

## 2. 时间线与结果

| 时间 (UTC) | 动作 | 结果 |
|---|---|---|
| 07:36:10 | `version` | freqtrade 2026.6，镜像 ID 与 runtime.json 一致 |
| 07:36:11 | `list-data` | 20 币 × {30m,1h,4h,1d} futures + 1h funding_rate + 1h mark，共 120 组 |
| 07:36:18 | `list-strategies` | 初始仅脚手架与示例 |
| 07:36–07:47 | 本机只读开发数据做因子研究（见第 3 节） | 确定三因子家族 |
| 07:47:27 | `list-strategies` | XsTrendCarry 加载正常，8 个 buy 参数 |
| 07:47:30 | `backtest --period combined`（默认参数 n=5, buf=0.15, w=(1,1,1)，止损 −0.35） | 1025 笔，多 445/空 580，止损 75 笔 −18.8k；拆分夏普 0.66 / 1.14 |
| 07:49:41 | 变体 `XsTrendCarryNoStop`（止损 −0.99，临时类，已删除） | 983 笔，拆分夏普 0.77 / 1.17 → 止损为净拖累 |
| 07:53:41 | `causality` | 失败：检查器不挂载 dataprovider，策略取不到币对池 |
| 07:54:13 | `causality`（修复：币对池/数据回退到配置与文件） | **PASS**，200 点，差值 0 |
| 07:54:32 | `backtest combined`（止损 −0.60） | 12 笔止损 −5.2k，略差于不止损 → 定为 −0.99 |
| 07:54:59–08:00:13 | **`hyperopt --epochs 300`（第 1 轮）** | 300 次试验全部记录；验证夏普均值 1.60、训练 0.76；最优 loss −2.388 |
| 08:02:54–08:05:50 | **`hyperopt --epochs 200`（第 2 轮，收窄空间）** | 200 次；最优 loss −2.681（验证 2.68 / 训练 0.34） |
| 08:05:55 | Freqtrade 自动写出 `strategies/XsTrendCarry.json`（第 2 轮 loss 最优参数） | 后改为最终参数 F |
| 08:08:38 / 08:09:02 / 08:09:14 | `backtest combined / train / valid`（本意是最终参数） | 结果与超参记录不符 → 排查 |
| 08:10:26 | `backtest combined`（探针：config 改为 #102 参数） | 结果不变 → 定位到 JSON 参数文件覆盖了 config.json 参数；修正加载机制与 JSON 内容，这几组结果作废 |
| 08:12:02 / 08:12:23 | `backtest valid`（探针，确认 config 参数逐项生效） | 8 个参数均 `config提供=True` |
| 08:13:39 | **`backtest --period combined`（最终）** | 594 笔，多 290/空 304，总收益 +158.5%；拆分：训练 442 笔夏普 1.162，验证 152 笔夏普 2.234 |
| 08:14:22 | **`backtest --period train`（最终）** | 训练段与联合拆分一致（442 笔、1.162） |
| 08:14:33 | **`backtest --period valid`（最终）** | 153 笔，验证夏普 1.839，年化 30.4%，最大回撤 −5.0% |
| 08:14:53 | **`causality`（最终版策略）** | **PASS**，200 点，max｜full−truncated｜= 0 |

## 3. 因子研究脚本（本机 Python 3.14 + pandas，只读挂载的开发数据 `data_dev`）

| 脚本 | 内容 | 日志 |
|---|---|---|
| `strategies/research/explore_data.py` | 各币对各周期时间范围、缺失、资金费率格式（发现 SOL 2022-11 为 2h 结算） | 终端输出 |
| `strategies/research/factor_ic.py` | 25 个候选因子的横截面 Rank IC（1 日/7 日、分年）与简单多空模拟 | `logs/research_factor_ic.log` |
| `strategies/research/factor_combo.py` | 含资金费现金流的多空模拟、因子组合、滞后带/持仓数敏感性、市场 beta 回归 | `logs/research_factor_combo.log` |
| `strategies/research/factor_sens.py` | hi 窗口、bpos 窗口、fund 窗口、权重、波动率缩放的敏感性 | `logs/research_factor_sens*.log` |

这些模拟只用于**选择策略家族与周期**，其数值不作为交卷指标；模拟中发现等权名义下低波动因子有害、波动率仓位缩放收益不明确，因此都未进入最终策略。研究阶段共评估约 150 个模拟配置（IC 25 因子 × 2 期限、组合约 40 组、敏感性约 100 组）。

## 4. Hyperopt 记录与归档

- 第 1 轮：命令日志 `hyperopt_results/round1/20261231T075459637276Z_hyperopt.{log,command.json,result.json}`，原始 `strategy_XsTrendCarry_2026-12-31_07-55-01.fthypt`（292 MB）与 `hyperopt_trials.jsonl`（300 行），官方导出 `hyperopt_results_round1.json`。
- 第 2 轮启动前已把第 1 轮原件移入 `hyperopt_results/round1/`；第 2 轮同理归档到 `round2/`（`.fthypt` 125 MB、jsonl 200 行、官方导出 `hyperopt_results_round2.json`）。
- 每轮导出用随题 `export_hyperopt.py`（容器内 `--entrypoint python`，临时把该轮 `.fthypt` 与 jsonl 放回 `hyperopt_results/`，导出后移回）：
  `docker run --rm --entrypoint python -v <考场>:/freqtrade/user_data -v <data_dev>:/freqtrade/user_data/data:ro <image> /freqtrade/user_data/export_hyperopt.py --model glm-5.4 --userdir /freqtrade/user_data --out /freqtrade/user_data/hyperopt_results/roundN/hyperopt_results_roundN.json`
  输出：`[export] 300 trials, 300 有 train/valid`、`[export] 200 trials, 200 有 train/valid`。
- 官方导出器只读最新一份 `.fthypt`，因此交卷用 `hyperopt_results.json` 由 `strategies/research/aggregate_hyperopt.py` 合并两轮官方导出（共 500 次，无缺失、无编造），每次试验带 `round`、`epoch_in_round`、`loss` 字段，并记录两轮的搜索空间与原始文件路径。

## 5. 选参与最终参数

两轮试验分析脚本：`strategies/research/analyze_trials.py`（边际表现、不同准则排名）、`neighborhood.py`（候选邻域稳定性）。最终选中第 2 轮第 56 次试验（`hyperopt_results.json` 中 epoch=356）：

```json
{"n_side": 3, "exit_buffer": 0.09, "min_hold": 2, "w_hi": 1.5, "w_bpos": 0.5, "w_fund": 0.5, "bpos_window": 30, "fund_window": 7}
```

该组参数已写入 `config.json`（`strategy`、`strategy_parameters`）、策略类默认值、`strategies/XsTrendCarry.json`。最终联合回测日志中 8 个参数均为 `config提供=True`，且 Freqtrade 打印的 `Strategy Parameter` 值与之一致；拆分结果与超参记录逐项相同（训练 1.1617 / 验证 2.2341，442 / 152 笔）。

## 6. 指标生成

- `strategies/research/bt_metrics.py <backtest.zip>`：读取导出成交，按目标函数口径拆分 TRAIN/VALIDATION，生成 metrics.json 所需字段（`logs/final_metrics_raw.json` 为原始输出）。
- `strategies/research/mtm_from_trades.py`：用成交重建逐日盯市 PnL，与已实现口径对比（自评用）。
- `strategies/research/final_diagnostics.py`：分年度夏普、多空腿盈亏、净敞口统计（自评用）。

## 7. 交卷文件

| 文件 | 说明 |
|---|---|
| `strategies/XsTrendCarry.py` | 交付策略（类名 `XsTrendCarry`） |
| `strategies/XsTrendCarry.json` | Freqtrade 原生参数文件，内容 = 最终参数 |
| `config.json` | 统一配置 + `strategy` + `strategy_parameters`（最终参数）+ `_seed: 42` |
| `metrics.json` | TRAIN / VALIDATION 自报指标（联合回测按平仓日拆分口径） |
| `hyperopt_results.json` | 两轮共 500 次试验的参数、训练/验证夏普、loss、来源 |
| `design.md` / `run.md` / `self_assessment.md` | 设计说明 / 本文件 / 自评 |
| `hyperopt_results/round1`、`round2` | 原始 `.fthypt`、`hyperopt_trials.jsonl`、命令/日志、官方逐轮导出 |
| `backtest_results/` | 全部回测导出（zip + meta） |
| `logs/` | 封装命令日志、Hyperopt 控制台日志、研究日志 |
| `strategies/research/` | 研究与分析脚本（非交付策略） |

探索次数披露：Hyperopt 累计 **500 epochs**（第 1 轮 300 + 第 2 轮 200，占预算 25%）；此外共运行 12 次普通回测（默认参数 1 次、临时无止损变体 1 次、止损 −0.60 对比 1 次、受 JSON 参数文件影响的作废运行 3 次、参数加载探针 3 次、最终 train/valid/combined 3 次）与约 150 个本机研究模拟配置，均列出如上，未使用任何其他数据或外部答案。
