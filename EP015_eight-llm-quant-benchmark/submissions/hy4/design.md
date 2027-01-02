# XSBreakoutFunding · 设计说明

## 1. 策略家族与总体思路

采用**横截面多因子、双向选币（long-short）**策略，基于随题提供的 `CrossSectionalBase` 脚手架，
策略类 `XSBreakoutFunding`，策略周期 **1d**。同一时点把 20 个固定币对的「看多分数」横向对齐成面板，
取横截面百分位排名 `xs_rank`：排名最高的若干币做多，最低的若干币做空，掉出滞后带后平仓。

选择这个家族的理由：

- 题目要求多空都有实际成交，横截面天然同时给出多头腿与空头腿，不依赖对市场方向的预测；
- 开发期离线研究（`strategies/_research_ic.py`、`_research_buckets.py`、`_research_yearly.py`，日志在 `logs/`）
  显示，在这 20 个币上「区间突破位置」与「资金费率拥挤度」的横截面排序在 TRAIN 与 VALIDATION
  两段、以及 2021–2025 的逐年切片上都有同向的选币能力；单币时间序列择时则受牛熊状态影响更大；
- 1d 周期把每侧 6bp、往返约 12bp 的固定成本摊到较长的信号生命周期上。30m/1h/4h 会用
  更多次调仓换取同类信号，在离线分档测算中成本上升快于毛利。

## 2. 因子与信号构造

`factor_score(df, pair)` 返回每根 K 线一个看多分数，三个分量都先归一化到可比的量级，再线性合成：

| 分量 | 定义 | 方向 | 依据 |
|---|---|---|---|
| `pos` | `(close − min(low, W)) / (max(high, W) − min(low, W))`，居中到 `[-1,1]` | 越高越看多 | 突破/趋势延续；分 5 档后首尾档收益差在 TRAIN 与 VALIDATION 同号 |
| `fund` | 资金费率 `K` 日均值的**当期 20 币横截面百分位**，`(0.5 − rank) × 2` | 费率越高越看空 | 高正费率=多头拥挤，后续价格与资金费成本都不利；rank-IC 两段均为正 |
| `mom` | `(close/close.shift(M) − 1) / (vol30 × √M)`，裁剪 `[-3,3]` 后除 3 | 越高越看多 | 波动调整后的中期动量，补足 pos 的中段信息，改善 2022/2023 的稳健性 |

合成式：`score = pos + w_fund × fund + w_mom × mom`，由脚手架 `_build_panel` 做**横截面 `rank(axis=1, pct=True)`
再 `shift(1)`**，因此最终用于交易的是合成分数的横截面排名，各分量的绝对量纲不会互相压过。

**资金费率数据的加载与对齐**：`1h-funding_rate.feather` 的 `open` 列是 8h 结算点费率。
按币读成时间序列并去重排序，拼成 20 列面板，再用
`panel.reindex(策略K线的 date, method="ffill", tolerance=3d)` 只向**过去**取值，
即 t 时点只能拿到时间戳 ≤ t 的最近一次费率；随后做 K 日均值与当期横截面排名。
`tolerance=3d` 用于把长期缺费率的行置为 NaN，避免把很久以前的值当作当期信息。
这与「资金费率交易成本」是两件事：成本由 Freqtrade 回测引擎用 `mark` + `funding_rate`  candles 计费，
本策略的费率因子只用价格与费率的历史值，不改动计费口径。

## 3. 因果性

- `factor_score` 只用当根及之前的 OHLCV（滚动窗口、无负 shift、无居中窗口、无全样本标准化）；
- 资金费率面板用 `reindex(..., method="ffill")` 单向对齐，且只按 `df["date"]` 取值；
- 脚手架 `_build_panel` 对全池因子/排名统一 `shift(1)`：第 t 根的决策只用 t−1 收盘时可知的横截面；
- Freqtrade 在该信号行的**开盘价**成交，不存在「用当根收盘价开仓」；
- `factor_score` 在 `populate_entry_trend` 阶段通过 `_attach_rank` 计算，且面板缓存以
  `_param_signature()` 为键，参数变化会强制重建，避免 hyperopt `--spaces buy` 时因子静默失效；
- 辅助检查：`python .\run_freqtrade.py causality --strategy XSBreakoutFunding`（结论见 `run.md`）。

## 4. 入场、出场与换手控制

- 入场：`xs_rank >= 1 − n_long/20` 做多；`xs_rank <= n_short/20` 做空。
- 出场：`xs_rank < 1 − n_long/20 − exit_buffer` 平多；`xs_rank > n_short/20 + exit_buffer` 平空。
  `exit_buffer` 是滞后带，避免排名在阈值附近来回穿越造成的高频换手。
- `min_hold`：开仓后至少持有 N 根日线才允许**信号驱动**的调仓平仓；
  重写 `confirm_trade_exit` 使止损/强平/强制退出不受该限制阻挡（保护性退出优先）。
- 三层换手控制：1d 周期 + 滞后带 + 最短持仓。`minimal_roi` 关闭、`stoploss=-0.99`，
  退出完全由横截面排名决定，避免在震荡中被单币止损反复洗出再立即重入。
- 仓位：`stake_amount="unlimited"`、`max_open_trades=20`，Freqtrade 每个仓位约分配总资金的 1/20；
  `leverage()` 固定返回 1.0，逐仓，未改动统一资金/手续费/币对。
- 允许 `n_long ≠ n_short`，因此是「有方向敞口的市场中性偏向」而非严格美元中性；
  该敞口是搜索出来的，不是硬编码，相关风险在 `self_assessment.md` 中说明。

## 5. 优化目标、搜索空间与预算

目标函数严格使用随题冻结的 `EP004ValidLoss`（不改动）：
`loss = −(valid_sharpe − 0.5 × max(0, train_sharpe − valid_sharpe))`，
其中夏普按平仓日归集 `profit_abs`、以 10000 初始钱包为分母、无交易日补 0、`sqrt(365)` 年化。
所有可优化参数声明在 `buy` 空间，固定 `--random-state 42`、`-j 20`、`--spaces buy`。

| 参数 | 第 1–2 轮范围 | 第 3 轮收窄后 | 含义 |
|---|---|---|---|
| `n_long`, `n_short` | 3–10 | 7–10 / 3–6 | 多空腿宽度 |
| `exit_buffer` | 0.00–0.30 | 0.10–0.27 | 退出滞后带 |
| `min_hold` | 0–8 | 5–8 | 最短持仓（日线根数） |
| `pos_window` | 10–60 | 30–55 | 突破区间回看 |
| `fund_window` | 1–14 | 4–8 | 费率均值天数 |
| `w_fund` | 0.00–1.50 | 0.40–0.80 | 费率分量权重 |
| `mom_window` | 7–45 | 16–26 | 动量回看 |
| `w_mom` | 0.00–1.20 | 0.30–1.20 | 动量分量权重 |

实际搜索轮次、epoch 数、归档位置与全部试验记录见 `run.md` 与 `hyperopt_results.json`。
第 3 轮把 `buy` 空间收窄到前两轮稳定出现的参数簇，是同一策略、同一代码 API 的迭代细化，
不是更换策略重领预算。累计 epoch 数不超过 2000，提前结束的原因见 `run.md`。

**对目标函数的看法（按要求仍使用它交卷）**：它只惩罚「训练好、验证差」，不惩罚「训练差、验证好」，
因此会偏好只在 VALIDATION 段（2024-07 之后）成立的参数，配合多次搜索容易产生选择偏差；
且以「平仓日已实现盈亏」而非逐日盯市收益计算夏普，会奖励平仓节奏平滑、惩罚持仓期长的策略，
这是一种会计口径效应而非真实的波动改善。建议后续引入 Deflated Sharpe Ratio 修正、
对 `|train_sharpe − valid_sharpe|` 双向惩罚、并加入多空腿对称性/净敞口约束。

## 6. 最终参数、结果与落地

最终参数（`config.json` → `params.buy`，即 `hyperopt_results.json` 的 `epoch=919` / s3 ep199）：

| 参数 | 值 | 参数 | 值 |
|---|---|---|---|
| `n_long` | 8 | `n_short` | 4 |
| `exit_buffer` | 0.17 | `min_hold` | 7 根日线 |
| `pos_window` | 30 | `fund_window` | 5 |
| `w_fund` | 0.67 | `mom_window` | 17 |
| `w_mom` | 0.48 | `timeframe` | 1d |

共执行 120 + 600 + 400 = **1120 epochs**（997 组不同参数，含 123 组确定性重复），
在 2000 预算内提前结束：收窄空间后 `pos_window≈30` 已形成宽阔平台，
继续在同一验证段搜索只会加大选择偏差。选点不是纯 argmin：形式最优 trial 的
valid=3.7339 / train=0.2429 / loss=−3.7339；选用 trial 为
valid=3.6385 / train=0.8843 / loss=−3.6385，验证段只少 2.5% 夏普、训练段显著更稳，
且位于 22 组邻近试验构成的平台中心。完整披露与理由见 `run.md`。

联合回测按平仓日拆分复核：train Sharpe=0.884270、valid Sharpe=3.638546、loss=−3.638546，
与搜索记录一致；多空两边在 TRAIN 和 VALIDATION 段都有成交且各自盈利。
最终参数的离线逐年净夏普代理（2021–2025/6）全为正：1.91 / 0.49 / 0.25 / 1.80 / 1.64。

最终参数写入 `config.json` 的 `params.buy`；策略通过 `buy_params` 属性读取它，
由 Freqtrade 原生 `_ft_set_param` 注入，因此普通 `backtesting`、`hyperopt`、`causality`
加载的都是同一组参数（最终回测日志逐项打印 9 个 `Strategy Parameter`，与 config 一致）。
Hyperopt 结束时自动生成的 `strategies/XSBreakoutFunding.json` 优先级高于 `config.json`，
所以每轮结束后都把它归档到 `hyperopt_results/sN/` 并从 `strategies/` 移走，
交卷时 `config.json` 是唯一真源。准确的复现命令见 `run.md`。
