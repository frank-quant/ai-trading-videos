# EP013 设计说明｜XSMultifactorLS 横截面多因子多空策略

> 交卷策略类名：`XSMultifactorLS`（文件：`strategies/XSMultifactorLS.py`）
> 运行周期：**4h**；交易范围：config.json 固定的 20 个 USDT 本位永续；杠杆固定 **1.0**；
> 单边手续费 **0.06%**（`fee=0.0006`）；回测计入真实 **资金费率** 与资金费用。
> 随机种子 **42**；Hyperopt 目标固定为随题 `EP004ValidLoss`，未修改目标函数。

---

## 1. 策略家族与总体思路

本策略属于 **横截面多因子选股（cross-sectional multi-factor）+ 非对称多空组合**，
构建在随题提供的 `CrossSectionalBase` 脚手架之上：

1. `factor_score()` 对每个币逐根 K 线计算一个**因果复合看多分数**（只用当根及以前数据）；
2. 脚手架 `_build_panel()` 把 20 个币的分数按时间对齐，做横截面百分位排名 `xs_rank`，
   并统一 `shift(1)`：第 `t` 根的决策只使用 `t-1` 收盘可知的横截面（考试锁定的防未来函数保护，未改动）；
3. 本策略覆盖 `populate_entry_trend()`：多头选 `xs_rank` 最高的 `n_long` 个；
   空头选 `xs_rank` 最低的 `n_short` 个，**且必须通过因果“弱势闸门”**；
4. 退出沿用脚手架的排名滞后带（`exit_buffer`）+ 本策略的最短持仓 `min_hold`，
   并额外提供仅作用于空单的 `custom_exit` 逼空灾难兜底 `short_cat`；
5. `leverage()` 沿用脚手架，恒返回 `1.0`；`can_short=True`，实际回测多空两侧均有成交
   （最终结果见 `metrics.json` 与 `run.md`，各段 `_n_long/_n_short` 成交数可核验）。

### 为什么是“宽多头 + 带闸门的小空头”，而不是对称市场中性

开发数据上的分桶/分腿诊断（脚本见 `logs/research_factors*.py`、`logs/diagnose_buckets.py`、
`logs/design_harness.py`，均为只读研究脚本）给出一致结论：

- 复合因子的横截面 Spearman Rank IC 在 TRAIN（2021-01～2024-06）与 VALID
  （2024-07～2025-06）两段都为正且稳定（4h、4～7 天预测期：复合分 IC 约
  TRAIN 0.041～0.054、VALID 0.048～0.101，t 值显著）；
- 但 **Rank IC 为正不等于“最极端 top/bottom 等权多空组合”赚钱**：做空最极端的
  高波动、高资金费率币，在 2021 牛市/逼空、2023、2024 反弹段平均远期收益强烈为正
  （即空头腿亏损，2021 年典型为每 4 天 −4.6%）；该右偏来自加密小盘/高 beta 币的
  逼空与彩票型暴涨；
- **多头腿在两段都稳健为正**（复合分 top5 多头：4 日非重叠调仓年化夏普约
  TRAIN 0.64 / VALID 1.07；趋势因子多头 VALID 约 1.30）；
- 空头腿仅在 2022 熊市、2025H1 等下行段明显有效。

因此最终结构让多头宽度更大、承担主要 alpha；空头宽度更小，并加一个**只允许做空弱势币**
的趋势闸门，主动规避逼空右尾，同时保留熊市的空头保护与“实际有空头成交”的硬要求。

---

## 2. 因子与信号（全部为因果计算）

周期选择 **4h**：因子有效预测期集中在 1～7 天，4h 既能表达这些窗口（6～252 根），
又比 30m/1h 显著降低换手与手续费磨损，比 1d 有更细的退出与风控粒度。研究中 1h/1d
复现了同一组有效因子（低波、负 funding、短反转、长趋势），说明因子族对周期稳健。

`factor_score()` 的四个分量（均用当根及之前数据，经 `tanh` 有界变换到可比尺度）：

| 因子 | 代码口径（4h） | 经济含义与证据 |
|---|---|---|
| 低波动 `s_vol` | `1 - tanh(std(ret, 84)/0.015)`，窗口≈14 天 | 已实现波动越低分越高；全样本最强最稳因子，TRAIN IC≈0.08–0.09、VALID≈0.075–0.079（24–42 根预测期） |
| 负资金费率 `s_fund` | `tanh(-mean(funding,18)/1e-4)`，funding 为 8h 结算、按 backward asof 对齐到 4h，窗口≈3 天 | 近期平均 funding 越低（多头不拥挤/为负）分越高；与其余因子横截面相关性≈0～0.16，是主要分散源；VALID IC≈0.06–0.074 |
| 短期反转 `s_rev` | `tanh(-pct_change(close,24)/0.08)`，窗口≈4 天 | 过去 4 天超跌的币分高；1～7 天维度上加密市场反转主导（对应窗口动量 IC 为负） |
| 长周期趋势位置 `s_trend` | `tanh((close/max(close,252)-0.82)/0.12)`，窗口≈42 天 | 越贴近中期高点分越高；与短反转时间尺度互补，其多头腿在 VALID 表现最好 |

合成权重固定为 `W_VOL=0.40, W_FUND=0.30, W_REV=0.15, W_TREND=0.15`。
权重依据 IC 强度、因子相关性（低波两窗口相关 0.90、funding 两窗口 0.87 均只取一个代表；
反转与趋势相关 −0.4～−0.64，故权重克制以避免互相对冲）以及少量组合层 A/B 回测确定，
**不进入 Hyperopt 搜索**，以压缩搜索维度、降低对 VALID 的二次过拟合。

尺度常数（`VOL_SCALE/FUND_SCALE/REV_SCALE/TREND_*`）仅用 **TRAIN 段**横截面分布标定后
硬编码在策略中（例如 TRAIN 段 4h 波动率中位数 0.0177、funding 典型量级约 1e-4），
策略运行时不读取全样本统计量，因此不存在“全样本标准化”类未来函数。

### 资金费率数据的正确使用

- 资金费率**因子**与回测的**资金费用成本**是两回事：本策略两者都用到。
- 因子侧：直接只读加载考场 `*-1h-funding_rate.feather`（实际 8h 一条，费率在 `open` 列），
  在 `factor_score()` 内先截断到该切片末端 `fund.index <= dts.max()`，再 `merge_asof`
  向后对齐到 4h，截断数据测试证明其因果（`logs/causality_fullpath.py` 与官方检查均 PASS）。
- 成本侧：Freqtrade 2026.6 在 futures 回测中自动加载 funding/mark 并对持仓计提资金费用
  （`optimize/backtesting.py` 的 `_run_funding_fees`）。导出成交中 `funding_fees` 字段非零，
  因此 `metrics.json` 中 `funding_included=true`（据实填写，非照抄默认）。

---

## 3. 入场、出场与风险管理

### 3.1 入场（覆盖 `populate_entry_trend`）

- 多头：`xs_rank >= 1 - n_long/20`；
- 空头：`xs_rank <= n_short/20` **且** 通过弱势闸门 `_short_gate()`；
- 多空阈值因 `n_long+n_short ≤ 16 < 20` 而互不重叠；`n_short` 搜索下界为 1，
  最终参数下实际回测必有空单（已在 train/valid/combined 成交统计中核验）。

**弱势闸门（因果，再 `shift(1)` 与脚手架对齐）**：

```text
gate = (close < MA120)  OR  (close / MAX(close,252) < 0.85)
```

即只对“低于 20 天均线”或“距 42 天高点回撤超过约 15%”的弱势币开空，
规避处于强趋势/逼空结构中的高 beta 币。闸门只限制**开仓**，不影响已有仓位按排名退出。

### 3.2 出场

- **排名滞后带**（脚手架 `populate_exit_trend`）：多头在
  `xs_rank < (1-n_long/20) - exit_buffer`、空头在
  `xs_rank > n_short/20 + exit_buffer` 时发出 `exit_signal`，
  避免在阈值附近反复横跳；`exit_buffer` 越大换手越低。
- **最短持仓 `min_hold`**：通过覆盖的 `confirm_trade_exit()`，仅对普通 `exit_signal`
  要求开仓后持有至少 `min_hold` 根 4h K 线；对止损、强平、`custom_exit` 等保护性退出一律放行。
- **空头逼空灾难兜底 `custom_exit` → `short_squeeze_cap`**：仅当 `trade.is_short`
  且 `current_profit <= -short_cat`（搜索区间 0.25～0.60，默认 0.35）时强制离场。
  诊断显示真正的灾难尾部全部是空头逼空（旧版 5 笔 −95%～−99%：2021-04 XRP/DOGE、
  2023-12 NEAR、2024-11 DOGE/XRP），而全局价格止损会误杀大量多头
  （−0.40 全局止损曾触发 72 笔、合计 −14850 USDT，多为 2021-05 高波动底部砍仓），
  故把保险做成**只作用于空头**的阈值。
- **全局硬止损 `stoploss=-0.99`（实质关闭）**：对比实验表明 −0.15 紧止损在 4h 噪音中
  触发 1036 笔、合计 −50189 USDT，把因子退出的 +45124 USDT 全部抵消；−0.40 同样有害。
  最终依靠“弱势闸门不主动做空强趋势币 + 小空头宽度 + 空头专属灾难兜底 + 最多 20 仓分散 +
  1x 杠杆”管理尾部，而不是对所有仓位使用过紧的价格止损。
- `minimal_roi={"0":100}` 关闭 ROI 退出；不使用移动止盈。

### 3.3 仓位与杠杆

- `stake_amount="unlimited"`、`max_open_trades=20`、`tradable_balance_ratio=0.99`、
  初始钱包 10000 USDT：每个仓位保证金约为权益的 1/20（约 5%），1x 杠杆下名义≈保证金；
  多空两侧合计总暴露通常显著小于 20 倍名义，单币极端事件对组合的冲击被分散。
- `leverage()` 恒为 `1.0`，未修改统一资金/币种/费用约束。

### 3.4 换手控制（交易成本是核心约束）

- 4h 周期而非更高频；
- `exit_buffer` 滞后带（搜索 0.05～0.40）；
- `min_hold` 最短持仓（搜索 6～60 根，即 1～10 天）；
- 较宽的多头宽度与小空头宽度降低极端桶的高频轮动；
- 最终成交的平均持仓时长、年换手（双边成交额/平均权益）与费用估算见 `metrics.json`
  与 `run.md`（自报口径，定义见 `run.md` 第 6 节）。

---

## 4. Hyperopt 搜索空间、预算与选择规则

- 命令统一为 `python .\run_freqtrade.py hyperopt --strategy XSMultifactorLS --epochs 500`
  （封装固定附加 `--hyperopt-loss EP004ValidLoss --spaces buy -j 20 --random-state 42
  --timerange 20210101-20250630`）。
- **累计 Hyperopt 预算：500 epochs（单次搜索，未更换策略重复获取预算）**，
  远低于 2000 上限；提前结束不适用（一次跑完 500）。选择 500 的理由：仅 5 个低维参数、
  TPE/NSGA-III 类采样在数百次试验后足以收敛，同时主动控制 DSR 对多次搜索的惩罚与
  对 VALID 的自适应过拟合。所有开发期的普通 `backtest` 次数不计入 hyperopt epochs，
  但在 `run.md` 中完整披露其用途与次数。

全部待优化参数均声明在 **buy** 空间：

| 参数 | 类型 | 区间/步长 | 默认 | 含义 |
|---|---|---|---|---|
| `n_long` | Int | 3～10 | 6 | 多头横截面宽度 |
| `n_short` | Int | 1～6 | 3 | 空头横截面宽度（另需通过弱势闸门） |
| `exit_buffer` | Decimal | 0.05～0.40，步长 0.01 | 0.20 | 排名退出滞后带 |
| `min_hold` | Int | 6～60（根 4h K 线） | 24 | 因子信号最短持仓（1～10 天） |
| `short_cat` | Decimal | 0.25～0.60，步长 0.01 | 0.35 | 空头灾难兜底浮亏阈值 |

因子窗口、权重、尺度常数、弱势闸门规则、4h 周期、风控框架均**不参与搜索**（先验固定），
以减少搜索维度与多次检验偏差。

**选择规则**：以随题 `EP004ValidLoss` 的最小 loss 为准
（`loss = -(valid_sharpe - 0.5*max(0, train_sharpe-valid_sharpe))`，
按平仓日归集 `profit_abs`、以初始钱包 10000 为分母的日收益、无交易日补 0、sqrt(365) 年化）。
最终参数取 Hyperopt 最佳（loss 最小）试验，并检查其 train/valid 夏普没有“训练远好于验证”
的惩罚落差、成交笔数满足 `MIN_TRADES=30 / MIN_VALID_TRADES=50`，且参数不是搜索区间边界上的
孤立刀尖值；同时用普通 `backtesting` 加载同一参数复跑 train/valid/combined 核验可复现。

> 最终入选 epoch、参数与对应 train/valid 夏普：**见 `run.md` 第 4～5 节与根目录
> `hyperopt_results.json`、`config.json` 的 `_ep013_final` 字段、
> `strategies/XSMultifactorLS.json`（Freqtrade 自动导出的参数 sidecar，普通回测自动加载）**。

---

## 5. 因果性与合规自查（设计层面）

- 因子只用滚动/滞后计算；`factor_score` 通过官方 `factor_causality_check.py`：
  200 个对比点 `max|full-truncated|=0`，`VERDICT: PASS`；
- 额外自写 `logs/causality_fullpath.py`，用 stub DataProvider 驱动**真实**
  `populate_entry_trend/populate_exit_trend`（含面板 shift、非对称阈值、弱势闸门、滞后带），
  8 币 × 8 时点 = 64 个截断对比，`max|full-trunc|=0`，全路径 `PASS`；
- 横截面 `shift(1)` 的脚手架防未来函数逻辑未改动；弱势闸门额外 `shift(1)`；
  funding 因子在切片内按时间截断；
- 未使用负 shift、居中窗口、全样本标准化或未来横截面；
- 固定 20 币、初始 10000、max_open_trades=20、stake unlimited、0.06%/侧、1x 杠杆；
  最终回测多空均有实际成交；
- 只读取考场 `data_dev` 开发数据（2021-01-01～2025-06-29 23:30 最后一根，
  命令边界 `20250630` 不含该日 00:00 之后），未读取其他考场/历史答卷/成绩/测试数据，
  未下载额外行情（容器仅访问交易所公开市场元数据以完成启动校验，题目明确允许）。

---

## 6. 已知局限（详见 `self_assessment.md`）

- 因子/权重/闸门基于同一份开发数据研究，VALID 同时被 Hyperopt 用于打分，存在对 VALID 的
  自适应过拟合与多重检验问题，需以 DSR/披露的 500 epochs 审慎看待；
- 空头右偏/逼空风险只能被闸门与 `short_cat` 缓解，不能消除；极端行情下 `custom_exit`
  按 K 线成交价模拟，实盘可能有滑点与无法及时成交；
- 回测未模拟盘口滑点与市场冲击（`slippage_bps=0`），0.06% 仅为统一手续费口径；
- 日收益夏普以初始钱包为分母（EP004 口径），与按实时权益/逐笔夏普不同，跨报告比较需注意口径。
