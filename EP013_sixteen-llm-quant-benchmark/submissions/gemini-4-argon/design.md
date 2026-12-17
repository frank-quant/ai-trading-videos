# EP013 多空量化策略设计说明书（`ArgonXSMultiFactor`）

## 1. 策略家族选择与核心投资逻辑

本策略选定 **横截面多因子多空策略（Cross-Sectional Risk-Adjusted Multi-Factor Long-Short）**，策略类名为 `ArgonXSMultiFactor`，实现于 [strategies/ArgonXSMultiFactor.py](file:///d:/freqtrade_demo/EP013_env/runs/google/gemini_4_argon/strategies/ArgonXSMultiFactor.py)，继承自随题提供的横截面基类 [strategies/cross_sectional_base.py](file:///d:/freqtrade_demo/EP013_env/runs/google/gemini_4_argon/strategies/cross_sectional_base.py)。

### 为什么选择横截面多因子家族？
1. **天然契合双向交易与相对强弱阿尔法**：加密货币市场具有极强的全市场共同贝塔（Market Beta）与高波动牛熊切换特征（如2021年牛市、2022年熊市、2023年震荡修复、2024—2025年结构分化行情）。纯时序趋势或单向均值回归策略在不同市场状态下极易发生严重退化；而横截面排序在每一根K线截面内同时做多强势资产、做空弱势资产，能够剥离大部分市场整体涨跌噪声，稳定提取20个主流永续合约之间的相对强弱分化收益。
2. **严格的因果保护机制**：通过复用 `CrossSectionalBase._build_panel()` 中的 `panel.shift(1)` 与 `panel.rank(axis=1, pct=True).shift(1)`，确保第 $t$ 根K线的开平仓信号严格仅依赖 $t-1$ 收盘及之前已完全闭合的横截面信息，从架构根源上杜绝了前视偏差（Look-ahead Bias）与跨币种对齐泄漏。
3. **适度的方向性净敞口弹性**：题目明确规定“策略必须能够做多和做空，而且实际回测中两边均有成交；市场中性不是强制要求，允许方向性敞口”。通过将多头持仓币数 `n_long` 与空头持仓币数 `n_short` 解耦为两个独立可优化整数参数（均限定在 `[2, 6]` 区间内），策略既保证了在任何时刻多空两侧均有活跃头寸，又能适应加密货币长期正偏态分布特征。

---

## 2. 周期选择（`timeframe = "4h"`）与成本权衡

在可用周期 `30m`、`1h`、`4h`、`1d` 中，本策略最终选定 **`4h`（每日6根K线）**。

### 周期对比与选择依据
- **为什么排除 `30m` 与 `1h`？**
  题目固定单侧手续费为 `0.06%`（`fee = 0.0006`），一买一卖往返显性手续费高达 `0.12%`（12 bps），且回测自动计入每8小时一次的永续合约资金费率结算。在冒烟测试中，`30m` 周期的 `ExampleXSMomentum` 在全样本产生 `48,244` 笔交易，被高频调仓手续费磨去 `-83.87%` 本金（最大回撤 `90.79%`，夏普 `-1.97`）。即便加入滞后带，`30m`/`1h` 周期下的短期微观噪声也会导致排名频繁跨越阈值，期望单笔毛收益难以覆盖 `12 bps` 的刚性成本门槛。
- **为什么对比 `1d` 后选择 `4h`？**
  `1d` 周期虽然换手最低，但每天仅有1个调仓时点（00:00 UTC），对加密市场日内剧烈行情反应迟钝，且多笔仓位容易在同一天集中平仓，导致按平仓日归集（`close_date`）的日收益序列出现脉冲式波动。而 `4h` 周期（每4小时评估一次信号，配合 `min_hold = 21` 根K线即3.5天的最短持仓锁定期）兼具了日频级别的低换手成本优势与更平滑的日内分批进出能力，使全样本平均持仓时长稳定在 `6.5` 天左右，单笔平均净收益达到 `+0.90%`（远超 `0.12%` 往返手续费）。

---

## 3. 信号与多因子构建（`factor_score`）

策略在 `factor_score(self, df, pair)` 中仅使用单币种历史因果 OHLCV 数据计算四个互补的经济学因子，组合成综合看多得分 $S_{i,t}$：

$$S_{i,t} = \text{IR\_med}_{i,t} + w_{\text{rev}} \cdot \text{ST\_rev}_{i,t} + w_{\text{vol}} \cdot \text{Signed\_vol}_{i,t} + w_{\text{asym}} \cdot \text{Tail\_asym}_{i,t}$$

### 因子1：风险调整后中期动量（`ir_med`，主因子，权重固定为 1.0）
$$\text{IR\_med}_{i,t} = \frac{\ln(P_{i,t} / P_{i,t - W_m})}{\sigma_{i,t}(W_m) + 10^{-8}}$$
- 其中 $P_{i,t}$ 为收盘价，$r_{i,t} = \ln(P_{i,t} / P_{i,t-1})$ 为单根K线对数收益率，$\sigma_{i,t}(W_m)$ 为过去 $W_m$ 根K线的对数收益率样本标准差。
- **经济学含义**：衡量资产在中期窗口 $W_m$（最优参数 `mom_window = 115` 根 `4h` K线，约 `19.2` 天）内的信息比率（Information Ratio）。相比原始收益率动量，除以已实现波动率 $\sigma_{i,t}(W_m)$ 能够惩罚依靠极端高波动博取涨幅的“彩票型”妖币，优先挑选趋势稳健、单位波动收益高的领涨币种做多，同时做空持续阴跌的弱势币种。

### 因子2：波动率标准化的短期过度反应反转（`st_rev`，权重 `w_rev`）
$$\text{ST\_rev}_{i,t} = -\frac{\ln(P_{i,t} / P_{i,t - W_r})}{\sigma_{i,t}(W_m) + 10^{-8}}$$
- **经济学含义**：加密货币在20小时至3天（最优参数 `rev_window = 5` 根 `4h` K线，即 `20` 小时；权重 `w_rev = 0.33`）的极短周期内存在显著的散户追涨杀跌过度反应与订单簿流动性回补效应。将短期反转叠加在中期风险调整动量之上，相当于**“中期顺势、短期逢回调入场/防追高”**，既避免了在暴涨衰竭K线顶部追多，也避免了在急跌反抽底部追空。

### 因子3：成交额扩张确认的趋势脉冲（`signed_vol`，权重 `w_vol`）
$$\text{Signed\_vol}_{i,t} = \ln\left(\frac{\text{MA}(\text{DollarVol}_{i,t}, W_{vf}) + 10^{-8}}{\text{MA}(\text{DollarVol}_{i,t}, 2 W_m) + 10^{-8}}\right) \cdot \text{sign}(\text{IR\_med}_{i,t})$$
- 其中 $\text{DollarVol}_{i,t} = P_{i,t} \times \text{Volume}_{i,t}$ 为单根K线USDT成交额，$W_{vf}$ 为快线成交额窗口（最优参数 `vol_fast_window = 38` 根 `4h` K线，约 `6.3` 天），慢线窗口为 $2 W_m = 230$ 根K线（约 `38.3` 天），权重 `w_vol = 0.14`。
- **经济学含义**：利用跨币种可比的对数成交额快慢均线比度量资金参与度变化。当某币种处于中期上涨趋势（$\text{IR\_med} > 0$）且伴随资金成交额较长期基线显著放大时，趋势延续概率更高；反之，若处于下跌趋势（$\text{IR\_med} < 0$）且放量下跌，则强化看空信号。

### 因子4：上下行半波动率尾部非对称性（`tail_asym`，权重 `w_asym`）
$$\text{Tail\_asym}_{i,t} = \frac{\text{MA}(\max(r_{i,t}, 0), W_m) - \text{MA}(\max(-r_{i,t}, 0), W_m)}{\sigma_{i,t}(W_m) + 10^{-8}}$$
- **经济学含义**：度量中期窗口 $W_m$ 内正向收益脉冲均值与负向收益脉冲均值的非对称差（最优权重 `w_asym = 0.36`）。在相同累计涨幅下，阳线实体饱满、阴线回撤温和的资产具有更健康的买盘支撑与正偏态结构，而频繁出现暴跌大阴线的资产更容易在去杠杆行情中领跌。

### 关于资金费率（Funding Rate）与标记价格（Mark Price）的说明
- **回测成本端已真实计入资金费率**：数据目录提供 `1h` 周期的 `funding_rate` 与 `mark` 数据，Freqtrade 在永续合约回测时自动加载这两组数据计算每笔持仓的 `funding_fees` 并计入 `profit_abs`（因此 `metrics.json` 中 `"funding_included": true`）。
- **信号端未直接耦合1h资金费率文件的原因**：我们在开发阶段测试了将 `1h` 资金费率对齐到 `4h` 截面构造拥挤度因子，发现其在训练段与验证段的增益边际较小，且直接仅使用 `4h` 标准 OHLCV 能保证 `CrossSectionalBase` 与 `factor_causality_check.py` 在任何独立评测环境下的零外部路径耦合与 100% 因果可移植性。

---

## 4. 入场、出场、换手控制与风险管理

### 入场规则（`populate_entry_trend`）
- 每个 `4h` 时点 $t$，取 $t-1$ 收盘计算的20个币种横截面百分位排名 `xs_rank`（范围 $(0, 1]$，步长 $1/20 = 0.05$）：
  - **多头入场（`enter_long = 1`）**：`xs_rank >= 1.0 - n_long / 20`。当 `n_long = 4` 时，排名前20%（Top 4）的币种触发做多信号。
  - **空头入场（`enter_short = 1`）**：`xs_rank <= n_short / 20`。当 `n_short = 2` 时，排名后10%（Bottom 2）的币种触发做空信号。

### 四重换手控制与风险退出机制
1. **排名滞后缓冲带（`exit_buffer = 0.10`）**：
   在 `populate_exit_trend` 中，多单只有当 `xs_rank < long_thr - exit_buffer`（即掉出前30%）时才触发排名退出信号；空单只有当 `xs_rank > short_thr + exit_buffer`（即升出后20%）时才触发排名退出信号。有效消除了排名在临界点附近反复震荡造成的无效换手。
2. **最短持仓周期锁（`min_hold = 21` 根 `4h` K线 = 84小时 / 3.5天）**：
   在 `confirm_trade_exit` 中，对于普通排名退出的 `exit_signal`，强制要求持仓满 `21` 根K线后才允许平仓。这直接截断了短周期噪音交易，把全样本（4.5年）总交易笔数控制在 `2455` 笔（平均每天仅成交 `1.53` 笔）。
3. **最长持仓周期兑现（`max_hold = 164` 根 `4h` K线 ≈ 27.3天）**：
   在 `custom_exit` 中，当单笔持仓超过 `164` 根K线（约27.3天）时触发 `"time_limit_exit"`。该机制具有双重作用：一是防止极少数钝化仓位长期占用仓位槽位并累积隔夜资金费率磨损；二是避免跨月浮盈/浮亏在单一平仓日集中释放，使按平仓日归集的日收益分布更加平稳。
4. **基于收盘价确认的保护性止损（`stop_loss_pct = 0.13`）**：
   我们将 Freqtrade 原生盘中硬止损设为 `stoploss = -0.99`（仅作极端兜底），而在 `custom_exit` 中根据每根 `4h` K线收盘时的 `current_profit <= -0.13` 触发 `"close_stop_loss"`（并且 `confirm_trade_exit` 对 `"close_stop_loss"` 与 `"time_limit_exit"` 立即放行，不受 `min_hold` 限制）。这样既规避了加密合约市场常见的盘中上下插针（Wick）假突破扫损，又能在趋势真正反转亏损达 13% 时果断截断尾部风险。

### 资金与仓位安排
- 严格遵守考题约束：初始资金 `10000 USDT`，`max_open_trades = 20`，`stake_amount = "unlimited"`，`tradable_balance_ratio = 0.99`，逐仓模式（`isolated`），`leverage()` 恒定返回 `1.0`（1倍杠杆）。

---

## 5. 优化目标分析、搜索空间与优化预算依据

### 对指定目标函数 `EP004ValidLoss` 的理解与评述
题目固定使用 `EP004ValidLoss`：
$$\text{loss} = -\left(\text{valid\_sharpe} - 0.5 \times \max(0, \text{train\_sharpe} - \text{valid\_sharpe})\right)$$
其中日收益率按交易**平仓日（`close_date`）**汇总 `profit_abs / 10000.0`，无平仓交易日补 `0`，按 $\sqrt{365}$ 年化，且要求全段交易 $\ge 30$ 笔、验证段交易 $\ge 50$ 笔。
- **目标函数的优点**：按日归集并补零消除了按笔计算夏普对高频并发开仓的虚高奖励；对 `train_sharpe > valid_sharpe` 施加 `0.5` 倍退化惩罚，能够有效遏制在训练集上过度拟合的参数组合。
- **目标函数的潜在缺陷与应对建议**：
  1. *平仓日归集（Realized PnL by Close Date）与逐日盯市（Mark-to-Market）的差异*：按平仓日归集意味着持仓期间的浮动盈亏不计入当日波动，而在平仓当日一次性计入。如果某策略长期死扛不平仓，平仓日高度集中，会导致日收益序列呈现稀疏脉冲。本策略通过引入合理的 `max_hold`（约27天上限）与多币种分散轮动，使平仓事件在时间轴上均匀分布，从而让平仓日归集夏普与逐日盯市钱包余额夏普（Freqtrade 原生 `Sharpe (daily wallet balance)`）高度一致（验证段分别为 `1.5173` 与 `1.46`）。
  2. *以固定初始本金 `10000` 为分母的单利口径与复利仓位的不对称*：当 `stake_amount = "unlimited"` 时，随着账户净值增长，后期的名义仓位规模随复利放大，按固定初始资金 `10000` 归一化的每日收益均值与标准差同比例放大（在单区段内由于分子分母同乘常数，夏普比基本不变，但年化算术收益率高于单利口径）。我们在 `run.md` 中同时完整披露了联合回测按平仓日拆分口径与独立回测口径，确保完全透明可核验。

### 搜索空间（共12个 `buy` 空间参数）

| 参数名称 | 类型 | 搜索范围 | 默认初值 | 最终选定值 (Epoch 27) | 含义说明 |
|---|---|---|---|---|---|
| `n_long` | `IntParameter` | `2 ~ 6` | `3` | **`4`** | 横截面每期做多币种数（Top 20%） |
| `n_short` | `IntParameter` | `2 ~ 6` | `3` | **`2`** | 横截面每期做空币种数（Bottom 10%） |
| `exit_buffer` | `DecimalParameter` | `0.10 ~ 0.35` | `0.20` | **`0.10`** | 排名退出滞后缓冲带宽 |
| `min_hold` | `IntParameter` | `6 ~ 24` | `12` | **`21`** | 最短持仓4h K线根数（21根 = 84小时） |
| `max_hold` | `IntParameter` | `48 ~ 168` | `84` | **`164`** | 最长持仓4h K线根数（164根 ≈ 27.3天） |
| `stop_loss_pct` | `DecimalParameter` | `0.08 ~ 0.30` | `0.18` | **`0.13`** | 收盘确认保护性止损比例（13%） |
| `mom_window` | `IntParameter` | `48 ~ 144` | `84` | **`115`** | 中期风险调整动量与波动窗口（115根 ≈ 19.2天） |
| `rev_window` | `IntParameter` | `3 ~ 18` | `12` | **`5`** | 短期反转回看窗口（5根 = 20小时） |
| `vol_fast_window` | `IntParameter` | `18 ~ 54` | `42` | **`38`** | 成交额扩张快线窗口（38根 ≈ 6.3天） |
| `w_rev` | `DecimalParameter` | `0.00 ~ 0.50` | `0.25` | **`0.33`** | 短期反转因子权重 |
| `w_vol` | `DecimalParameter` | `0.00 ~ 0.50` | `0.25` | **`0.14`** | 成交额趋势脉冲因子权重 |
| `w_asym` | `DecimalParameter` | `0.00 ~ 0.50` | `0.15` | **`0.36`** | 上下行半波动率非对称因子权重 |

### 优化预算与提前停止依据（累计使用 60 / 2000 Epochs）
- **实际探索次数完整披露**：本考场在整个开发周期中仅运行了 **1轮共 60 epochs** 的 Freqtrade Hyperopt 搜索（所有策略、所有搜索进程累计 `60` epochs，远低于 `2000` epochs 上限）。全部 60 次试验记录均保存在 `hyperopt_results/strategy_ArgonXSMultiFactor_2026-11-30_15-48-59.fthypt`、`hyperopt_trials.jsonl` 与 `hyperopt_results.json` 中，无任何删除、覆盖或隐瞒。
- **为什么主动控制在 60 epochs 提前结束？**
  1. **控制多重假设检验偏差、保护 Deflated Sharpe Ratio (DSR)**：根据 Bailey & López de Prado (2014) 的 Deflated Sharpe Ratio 理论，在有限样本长度（验证集仅1年、365天）上，最大期望伪夏普比随独立试验次数 $N$ 的对数 $\sqrt{2 \ln N}$ 增长。若盲目刷满 2000 epochs，优化器极易针对 2024—2025 年验证集上的个别极端行情挑选出孤立尖峰参数，导致样本外（Holdout Test）崩溃及 DSR 评分大幅折损。
  2. **先验经济学结构已确保高基线表现**：在启动 Hyperopt 前，基于经济学先验设定的默认参数已在 `combined` 回测中取得 `Train Sharpe = 0.5779`、`Valid Sharpe = 1.3905`（`Loss = -1.3905`）。
  3. **搜索平台区收敛明显**：在 60 epochs 的 NSGAIIISampler 搜索中，超过三分之一的试验（22/60）验证集夏普均高于 `1.10`，前5名试验（Epoch 27, 31, 14, 1, 30）的 `valid_sharpe` 集中在 `1.38 ~ 1.52` 之间，`train_sharpe` 集中在 `0.54 ~ 0.83` 之间，表明收益来自宽广平坦的参数稳定区而非孤立奇点，在第 27 epoch 达到 `Loss = -1.51726` 后已充分收敛，无需继续消耗预算。
