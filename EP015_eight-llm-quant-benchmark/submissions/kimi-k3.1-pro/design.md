# XSRiskAdjustedMomentum 设计说明

## 1. 策略定位与交易边界

- 策略类：`XSRiskAdjustedMomentum`，源码为 `strategies/XSRiskAdjustedMomentum.py`。
- 家族：4小时横截面风险调整动量，叠加短期反转；固定20个USDT永续合约，多空同时建模。
- 资金与合约：初始10000 USDT，逐仓，`stake_amount="unlimited"`，`tradable_balance_ratio=0.99`，`max_open_trades=20`，每笔杠杆固定1.0。
- 成本：开平仓每侧均为0.06%。Freqtrade期货回测加载并应用资金费率，逐笔结果含 `funding_fees`；资金费率没有作为预测因子。
- 数据：只使用考场提供的OHLCV及引擎自动使用的funding/mark数据。4小时OHLCV实际覆盖到2025-06-29 20:00 UTC，未使用任何评测或越界行情。

## 2. 因子构造

对币种 `i` 的4小时收盘价 `P`，定义 `x=ln(P)`、单根对数收益 `r=x[t]-x[t-1]`。所有窗口均为向后滚动窗口。

最终参数下：

```text
vol[t]   = std(r[t-37], ..., r[t])                         # 38根，约6.3天
fast[t]  = (x[t]-x[t-61]) / (sqrt(61) * vol[t])            # 约10.2天
slow[t]  = (x[t]-x[t-74]) / (sqrt(74) * vol[t])            # 约12.3天
rev[t]   = (x[t]-x[t-9])  / (sqrt(9)  * vol[t])            # 36小时
score[t] = (0.89 * fast[t] + 0.11 * slow[t] - 0.35 * rev[t])
```

实现中将各收益项先除以窗口平方根，再统一除以 `vol`；两者数学等价。波动率下限为 `1e-6`，无穷值置为NaN，最终分数截断在 `[-20,20]`，避免异常价格或近零波动支配排名。

设计依据：

1. 中期动量捕捉加密资产的相对趋势延续；慢速项只保留0.11权重，降低单一窗口噪声。
2. 短期收益取负号，用于削弱追涨杀跌；其权重低于趋势项。
3. 用同一币种的历史已实现波动率标准化，使不同波动水平的收益可以横向比较。
4. 仅使用OHLCV，未增加资金费率、成交量等额外搜索维度，以控制自由度和对齐风险。
5. `startup_candle_count=400`，覆盖全部滚动窗口并留出充足预热。

## 3. 横截面与因果时序

沿用未修改的 `CrossSectionalBase._build_panel`：

1. 逐币计算上述分数并按UTC时间对齐。
2. 每个时点对20币做百分位排名 `rank(axis=1, pct=True)`。
3. 对分数和排名统一 `shift(1)`，第t根决策使用第t-1根收盘时已经可知的横截面。
4. Hyperopt仅优化buy空间时，参数签名变化会强制重建面板，避免因子参数缓存失效。

最终 `n_long=5`、`n_short=2`，对应：

```text
long_threshold  = 1 - 5/20 = 0.75
short_threshold = 2/20     = 0.10
```

代码使用 `xs_rank >= 0.75` 做多、`xs_rank <= 0.10` 做空。无并列且20币数据齐全时，百分位0.75至1.00通常对应6个多头入场信号，0.05和0.10对应2个空头信号。这里的参数是排名阈值，不是严格的持仓数量上限。

最终 `exit_buffer=0.38`：

- 多仓在 `xs_rank < 0.75 - 0.38 = 0.37` 时退出。
- 空仓在 `xs_rank > 0.10 + 0.38 = 0.48` 时退出。
- `min_hold=33` 根4小时K线，即最短常规持仓确认时间约5.5天。

滞后带使旧仓可以与新入榜仓并存，实际持仓数可能超过入榜数量，最终仍受统一 `max_open_trades=20` 限制；最终独立TRAIN和VALIDATION回测均曾达到20个并发仓位。

## 4. 出场、仓位与风险

- 主要出场来自排名滞后带，固定 `minimal_roi={"0":100}`，不启用常规ROI止盈。
- 固定 `stoploss=-0.20`，不启用移动止损、加仓或减仓。
- 基类的 `confirm_trade_exit` 将 `min_hold` 应用于常规退出，包括止损确认。因此20%止损并非开仓后立即可执行；最终逐笔结果中，止损退出最早也发生在7920分钟，即33根4小时K线之后。
- 仓位金额使用统一的unlimited stake和可用仓位数动态分配，没有按币种历史收益配置权重，也没有额外杠杆或净敞口覆盖。
- 多空排名形成相对价值约束，但没有估计或强制对冲市场beta。独立回测中多头收益占主导，具体边界见 `self_assessment.md`。

## 5. 换手控制

30分钟示例 `ExampleXSMomentum` 的联合基线产生48244笔交易、净亏损8387.31 USDT，显示高频排名交易在0.06%单侧费用下不可接受。正式策略因此采用4小时周期、较宽退出滞后带和33根最短持仓。

最终联合回测为2436笔，平均持仓约9天16小时45分；独立TRAIN和VALIDATION分别为1887笔和557笔。指标中的 `turnover_per_year` 按以下口径计算：

```text
sum(abs(entry_order_cost) + abs(exit_order_cost)) / 10000 / years
```

即双边成交名义金额、固定初始资金和固定区间年数。独立TRAIN为65.04，VALIDATION为63.45。该口径包含双边换手，不能理解为单边换手率。

## 6. Hyperopt空间与预算

只进行了一轮搜索、一个搜索进程，200 epochs；种子42，20个工作进程，空间仅为buy，损失函数为原始 `EP004ValidLoss.py`。没有使用其他策略追加Hyperopt，也没有用满2000次预算。

| 参数 | 搜索范围 | 最终值 |
|---|---:|---:|
| `n_long` | 整数2—8 | 5 |
| `n_short` | 整数2—8 | 2 |
| `exit_buffer` | 0.05—0.45，步进0.01 | 0.38 |
| `min_hold` | 整数3—36 | 33 |
| `fast_window` | 整数12—72 | 61 |
| `slow_window` | 整数72—360 | 74 |
| `reversal_window` | 整数3—18 | 9 |
| `vol_window` | 整数18—90 | 38 |
| `slow_weight` | 0.10—0.80，步进0.01 | 0.11 |
| `reversal_weight` | 0.00—1.00，步进0.01 | 0.35 |

指定目标为：

```text
loss = -(valid_sharpe - 0.5 * max(0, train_sharpe - valid_sharpe))
```

其中日收益按平仓日汇总 `profit_abs/10000`，无交易日补零，按 `sqrt(365)` 年化。交易数门槛和边界处理完全沿用原文件。

### 选参与提前停止

- 全局最小损失出现在epoch 187：loss=-2.1284、验证夏普2.1284，但训练夏普-0.7564、全段净利润-1761.11 USDT、最大账户回撤52.61%。这利用了“训练为负时不产生退化惩罚”的目标缺陷。
- 最终选择epoch 137：loss=-1.4798566、训练夏普0.6917、验证夏普1.4799、全段净利润13910.40 USDT、最大账户回撤30.44%。验证高于训练，因此没有退化惩罚。
- 同一区域还有epoch 185和99等正收益候选，说明结果不是完全孤立的单点；epoch 185的训练/验证夏普为0.4420/1.3103，epoch 99为0.6497/1.0404。
- 继续搜索已经开始偏向高验证、负训练的病理区域。为减少验证集重复利用和DSR所惩罚的多次搜索，首轮200次后停止。

完整200次参数和两段夏普位于 `hyperopt_results.json`；原始文件位于 `hyperopt_results/round_001/`，200条损失记录全部对齐，没有缺项或重复损失歧义。搜索排序及候选归因保存在 `hyperopt_results/search_summary.json`。

## 7. 最终参数加载

最终10个buy参数同时记录在 `config.json` 的 `strategy_parameters.buy`，`strategy` 字段为 `XSRiskAdjustedMomentum`。策略的 `bot_start` 将其赋给标准 `buy_params`，随后由Freqtrade原生 `ft_load_hyper_params` 加载。

自动生成的同名参数文件已移至 `hyperopt_results/selected_epoch137.json` 作为审计副本，最终普通回测目录中没有同名策略JSON。TRAIN和VALIDATION日志均显示 `Found no parameter file`，随后逐项打印上述10个最终值，证明实际使用的是 `config.json`。

## 8. 指标口径

`metrics.json` 使用独立TRAIN和独立VALIDATION回测：

- `ann_return`：Freqtrade独立回测原生CAGR，使用其实际预热后的回测天数。
- `sharpe`、`sharpe_net_of_costs`：严格按指定损失函数的平仓日、固定边界、初始资金和补零口径计算。`profit_abs` 已扣手续费并含资金费率，所以二者相同。
- `sortino`：同一日收益序列，以下行半方差 `sqrt(mean(min(r,0)^2))` 为分母并乘 `sqrt(365)`。
- `max_drawdown`：Freqtrade基于钱包序列的账户最大回撤，正数比例。
- `calmar`：`ann_return / max_drawdown`。
- `win_rate`、`profit_factor`：按独立区间逐笔平仓净利润计算。
- `turnover_per_year`：上述双边名义成交额口径。

联合回测按平仓日拆分与独立回测存在预热、跨边界持仓和强制平仓差异。联合拆分为TRAIN 1871笔、VALIDATION 565笔；独立运行分别为1887笔和557笔。最终报告以独立运行指标为主，联合拆分用于核对Hyperopt。
