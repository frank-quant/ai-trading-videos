# 策略设计说明书（`XSMultiFactorDaily`）

## 1. 策略家族与核心思路

本策略 `XSMultiFactorDaily` 继承自脚手架 `CrossSectionalBase`（位于 `strategies/cross_sectional_base.py`），属于**横截面多因子多空策略（Cross-Sectional Multi-Factor Long-Short）**。

在固定 20 个高流动性加密货币 USDT 本位永续合约池中，每个交易周期（`1d`）对全池币种计算因果看多综合得分 `factor_score`，经横截面百分位排名并严格 `shift(1)` 滞后一期后：
- 做多横截面排名靠前的 `n_long` 个强势标的；
- 做空横截面排名靠后的 `n_short` 个弱势标的；
- 借助滞后带（`exit_buffer`）与最短持仓周期（`min_hold`）抑制换手与手续费损耗。

## 2. 周期选择：`1d` vs `30m` / `4h`

在 0.06% 单边手续费（往返 0.12%）及资金费率成本约束下，频率与换手率是决定净收益的核心权衡：
- **`30m` 基准**（`ExampleXSMomentum`）：验证集 1 年内成交 10,122 笔，总收益 `-35.86%`，高频调仓导致手续费严重侵蚀收益。
- **`4h` 原型**（`ProtoXSFactor4h`、`ProtoTrendCTA4h`、`ProtoHybridXSTrend4h`）：在 `4h` 周期上，即使加入持仓限制与滞后带，验证集仍产生 720–1,541 笔交易，且日内插针容易触发 ATR 止损或排名抖动。
- **`1d` 日线周期**（最终选择）：1 根 K 线对应 1 天，显著过滤日内微观噪音；配合 `min_hold=11` 天和 `exit_buffer=0.08`，单笔平均持仓约 12–13 天，验证集全年仅 493 笔成交，往返交易成本大幅降低，同时在训练集和验证集均能保持充足成交笔数（训练集 1,543 笔，验证集 493 笔，远超 `EP004ValidLoss` 的 `MIN_VALID_TRADES=50` 要求）。

## 3. 信号与因子设计

在 `factor_score(df, pair)` 中，所有因子均只使用当前及历史 K 线数据计算，并由 `CrossSectionalBase._build_panel()` 统一执行 `shift(1)` 横截面对齐：

1. **快期风险调整动量（`r_fast`，权重 0.40）**：
   $$\text{r\_fast}_t = \frac{\text{close}_t / \text{close}_{t - m_f} - 1}{\sigma_{21, t} \cdot \sqrt{m_f}}$$
   其中 $m_f = \text{mom\_fast} = 14$ 天，$\sigma_{21, t}$ 为 21 日日收益率滚动标准差。用波动率标准化可避免高波动小市值币种因单日脉冲主导排名。
2. **慢期风险调整动量（`r_slow`，权重 0.40）**：
   $$\text{r\_slow}_t = \frac{\text{close}_t / \text{close}_{t - m_s} - 1}{\sigma_{21, t} \cdot \sqrt{m_s}}$$
   其中 $m_s = \text{mom\_slow} = 59$ 天，捕捉约两个月的中期趋势持续性。
3. **带符号趋势效率比（`er`，权重 `w_er = 0.58`）**：
   $$\text{er}_t = \frac{\text{close}_t - \text{close}_{t - m_f}}{\sum_{i=0}^{m_f-1} |\text{close}_{t-i} - \text{close}_{t-i-1}|}$$
   衡量趋势路径的平滑程度（Efficiency Ratio），奖励路径清晰的单边趋势、惩罚高波动无序震荡。
4. **短期反转（`r_rev`，权重 `w_rev = 0.79`）**：
   $$\text{r\_rev}_t = -\frac{\text{close}_t / \text{close}_{t - r_v} - 1}{\sigma_{21, t} \cdot \sqrt{r_v}}$$
   其中 $r_v = \text{rev\_window} = 2$ 天。在加密货币横截面中，中期动量叠加短期回调反转（买入中期强但近 2 日回调的标的、做空中期弱但近 2 日反弹的标的）可显著改善入场时机并降低追高回撤。

最终得分截断至 `[-5.0, 5.0]` 以抑制极端异常值对横截面排序边界的扰动。

## 4. 入场、出场、换手控制与仓位管理

- **入场规则**：
  - `enter_long`：`xs_rank >= 1 - n_long / 20`（当 `n_long=8` 时，即百分位 $\ge 0.60$，排名前 8）。
  - `enter_short`：`xs_rank <= n_short / 20`（当 `n_short=3` 时，即百分位 $\le 0.15$，排名后 3）。
- **出场与换手控制**：
  - **滞后带（`exit_buffer = 0.08`）**：多单在 `xs_rank < 0.60 - 0.08 = 0.52` 时触发平仓信号，空单在 `xs_rank > 0.15 + 0.08 = 0.23` 时触发平仓信号，避免排名在阈值附近小幅波动时反复换手。
  - **最短持仓（`min_hold = 11`）**：通过 `confirm_trade_exit` 强制开仓后至少持有 11 根日线 K 线（11 天）才允许信号平仓，大幅削减无效摩擦成本。
- **仓位与风险管理**：
  - 严格遵守 `max_open_trades = 20`、`stake_amount = "unlimited"`、`tradable_balance_ratio = 0.99`、逐仓模式与 `leverage() = 1.0`。
  - 每次开仓名义本金约为可用资金的 $1/20$（约 5%）；在 `n_long=8, n_short=3` 满仓时，多头名义敞口约 40%，空头名义敞口约 15%，总仓位利用率约 55%，保留约 45% 现金缓冲以应对极端行情。
  - 故意不使用紧幅 ATR 止损或 `minimal_roi`：原型对比表明，紧幅止损在日线/4h 加密资产的双向插针中极易被扫出，反而破坏横截面均值-动量收敛收益；风险控制主要通过分散持仓（最多 11 个独立头寸）、1 倍杠杆和 5% 单笔限额实现。

## 5. 搜索空间与优化预算依据

- **优化空间**（全部声明在 `buy` 空间，共 9 个参数）：
  - 持仓宽度：`n_long` `[2, 9]`、`n_short` `[2, 9]`
  - 换手控制：`exit_buffer` `[0.05, 0.35]`、`min_hold` `[1, 14]`
  - 因子参数：`mom_fast` `[3, 14]`、`mom_slow` `[14, 60]`、`rev_window` `[1, 5]`、`w_er` `[0.0, 0.6]`、`w_rev` `[-0.4, 0.8]`
- **实际优化次数与提前停止理由**：
  - 累计执行 **400 epochs**（预算上限 2000 epochs，使用 `EP004ValidLoss`、种子 42、20 并行进程）。
  - 在 400 epochs 中已有 **97 个试验**同时满足 `train_sharpe >= 0.4` 且 `valid_sharpe >= 1.9`，参数明显收敛至稳定平台区（`mom_fast=14`, `rev_window=2`, `min_hold=8..11`, `w_er=0.26..0.58`, `w_rev=0.44..0.79`）。
  - 为控制多重检验偏差与 Deflated Sharpe Ratio（DSR）惩罚，未盲目耗尽 2000 次预算，而是在收敛后提前结束搜索。
  - 最终未直接采用 `valid_sharpe` 最高但 `train_sharpe` 偏低的 `ep=350`（`train_sh=0.153, valid_sh=3.010`），而是选择兼顾训练集稳定性与验证集表现的平台中心代表解 **`ep=283`**（`train_sh=0.604, valid_sh=2.796`）。

## 6. 对 `EP004ValidLoss` 目标函数的评价与建议

`EP004ValidLoss` 按日汇总盈亏并除以初始资金计算年化夏普，同时惩罚 `train_sharpe - valid_sharpe` 的正向落差，有效避免了纯按笔数计算夏普导致的并发虚高和部分训练过拟合问题。但仍存在两点局限：
1. **单向落差惩罚**：只惩罚 `train_sharpe > valid_sharpe`，不惩罚 `valid_sharpe >> train_sharpe`（例如 `ep=350` 在训练集夏普仅 0.153 却取得最高验证集得分）。建议可引入双向稳定性约束或最小训练集夏普门槛（如要求 `train_sharpe >= 0.4`）。
2. **以初始资金为分母**：在 4.5 年联合回测中，复利增长后后期名义盈亏按初始资金 `10000` 归一会放大验证期日收益波动与均值比例。使用每日账户净值百分比收益率计算夏普（如 Freqtrade 的 `Sharpe (daily wallet balance)`）在跨多年度样本上更具时间一致性。
