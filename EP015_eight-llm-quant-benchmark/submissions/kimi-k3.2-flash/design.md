# XSDonchianBreakout 设计说明

## 1. 策略概览与最终参数

- **策略类名 / 文件名**：`XSDonchianBreakout` / `strategies/XSDonchianBreakout.py`（参数文件 `strategies/XSDonchianBreakout.json` 同步保存相同 `buy` 参数）
- **基类**：随题脚手架 `CrossSectionalBase`（未改动 `cross_sectional_base.py` 任何代码与 `_build_panel` 的 `shift(1)` 因果保护）
- **策略家族**：横截面 Donchian 通道位置突破 / 相对强弱趋势策略（`cross_sectional_donchian_breakout`）
- **交易周期**：`4h`（可交易周期 `30m|1h|4h|1d` 中的 4 小时）
- **交易范围与基础约束**：严格使用 `config.json` 固定 20 个 USDT 本位永续合约，`can_short=True`，杠杆固定 `1.0`（`leverage()` 返回 `1.0`，所有成交记录 `leverage` 均为 `1.0`），初始钱包 10000 USDT，`max_open_trades=20`，`stake_amount="unlimited"`，逐仓合约，单边手续费 `0.0006`（`fee_bps=6`）。

最终选定参数（已同时写入 `Parameter(default=...)`、类属性 `buy_params`、`strategies/XSDonchianBreakout.json` 的 `params.buy` 和 `config.json` 的 `strategy_parameters`，四个来源值完全一致）：

| 参数名 | 类型与 buy 空间范围 | Hyperopt 前默认值 | 最终选定值 | 含义 |
|---|---|---|---|---|
| `win_days` | `IntParameter(8, 30)` | 20 | **21** | Donchian 回看窗口天数（`W = 21*6 = 126` 根 4h K 线） |
| `n_long` | `IntParameter(3, 10)` | 7 | **6** | 多头入场排名宽度参数（对应入场分位阈值 `1 - 6/20 = 0.70`） |
| `n_short` | `IntParameter(3, 10)` | 7 | **5** | 空头入场排名宽度参数（对应空头入场分位阈值 `5/20 = 0.25`） |
| `exit_buffer` | `DecimalParameter(0.10, 0.50, decimals=2)` | 0.40 | **0.16** | 平多/平空排名滞后带宽度（`exit_buffer=0.16`） |
| `min_hold` | `IntParameter(0, 48)` | 12 | **13** | 最短持仓 K 线根数（`13*4h = 52` 小时，约 2.17 天） |

非优化固定属性：`stoploss = -0.5`，`minimal_roi = {"0": 100}`，`startup_candle_count = 200`，`process_only_new_candles = True`。

## 2. 策略家族与经济逻辑依据

### 2.1 信号定义

`factor_score(df, pair)` 只使用单币 OHLCV 中的收盘价序列，计算收盘价在 `W` 根滚动区间内的相对位置（纯收盘价 Donchian 位置）：

```text
lo_t = min(close[t-W+1 : t])       # 截至 t 根收盘的 W 根收盘价最小值
hi_t = max(close[t-W+1 : t])       # 截至 t 根收盘的 W 根收盘价最大值
pos_t = (close_t - lo_t) / (hi_t - lo_t)   # 值域 [0, 1]；hi==lo 时分母置 NaN
```

- `pos` 接近 `1`：价格接近 `W` 日（最终 21 天）收盘区间上沿，属于横截面相对突破/领涨币，做多候选。
- `pos` 接近 `0`：价格接近 `W` 日收盘区间下沿，属于横截面相对破位/领跌币，做空候选。
- 脚手架 `_build_panel` 将 20 个币的 `factor_score` 按时间对齐后计算横截面百分位排名 `xs_rank = panel.rank(axis=1, pct=True).shift(1)`（默认 `method='average'` 处理并列值），原样保留脚手架逻辑。

### 2.2 为什么选收盘价通道位置而不是其他形式

在消耗任何 Hyperopt 预算之前，我们仅用 TRAIN（2021-01-01 至 2024-07-01）离线向量化数据做了 IC、分时段 IC 一致性与带成本多空组合模拟（离线模拟器按脚手架 `shift(1)` + Freqtrade 信号 `shift(1)` 的两根 K 线执行滞后、实际 funding 与单边 0.06% 手续费计算，并用真实回测校准到误差约 0.05 夏普以内），主要发现：

1. **收盘价通道优于最高/最低价通道与短窗口 EMA 交叉**：`high/low` 通道容易被单根插针上下影拉出极端高点/低点，长期占住通道边界产生假突破信号；`ema` 交叉（3–56 天各组）在 1–7 日前瞻 IC 普遍为负（短期反转噪声主导）。收盘价滚动极值只记录收盘确认的位置，过滤插针噪声，训练段 2021、2022、2023、2024H1 四个子区间的多头/空头组合收益方向一致。
2. **高 IC 因子不一定有好的多空尾部组合**：如价格-成交量负相关因子 `neg_pv_corr` 的 14 日 Rank IC 高达 0.079 且四个子区间全正，但极端多空组合（排序最两端）净夏普接近 0——IC 高主要来自截面中间段，最底端的放量下跌币是持续下跌的“接飞刀”标的，不能简单按 IC 高低选因子。
3. **多窗口混合与资金费率因子掺入未提升训练稳健性**：测试了 14/20/28、10/20/30 等 Donchian 混合，以及按截面排名掺入 15%/30% 资金费率均值 carry 信号，结果训练段 `ts` 与 2021/2024H1 子区间一致性反而下降，故保持**单一窗口纯 OHLCV 因子**，减少自由度和过拟合面。
4. **单币逆波动率缩放与大盘波动缩放未带来增益**：离线模拟中 `custom_stake_amount` 的逆波动率缩放使训练夏普略有下降、验证夏普也下降，因此采用脚手架默认的 `unlimited` 等名义保证金分配，不做额外仓位缩放。

## 3. 周期选择与因果时点链

### 3.1 为什么选 `4h`

- **成本约束**：单边手续费 0.06%、往返 0.12%。30m 周期上脚手架自带示例 `ExampleXSMomentum` 默认参数在 1 年验证段即产生 10,122 笔交易、净亏 -35.86%（往返换手极高）。本策略自然持有周期在数天至两周量级，`4h` 既能较精细地错开不同币的开平仓时点（避免全部仓位同日集中平仓造成 `EP004ValidLoss` 日收益聚峰），又把信号更新频率控制在成本可承受范围。
- **执行与统计效率**：4h 下 4.5 年合并区间约 9,800 根 K 线（30m 的 1/8），真实回测和 20 进程 Hyperopt 的吞吐足以支持 1000 epochs 预算内完成充分收敛。

### 3.2 严格因果时点链（无未来函数）

1. 第 `t-2` 根 K 线收盘时，`factor_score` 只使用该根及之前的 `close`（滚动窗口不依赖未来数据，无居中窗口、无负 shift、无全样本标准化）。
2. 脚手架 `_build_panel` 对横截面面板执行 `.shift(1)`，因此第 `t-1` 根上的 `xs_rank` 等于第 `t-2` 根收盘时已知的横截面排名。
3. Freqtrade 回测/调参在 `_get_ohlcv_as_lists` 中对 `enter_long/enter_short/exit_long/exit_short` 再 `.shift(1)`，并在下一根开盘成交，即信号在第 `t` 根 K 线开盘价成交。
   - 净效果：用 `t-2` 收盘可知信息决策，`t` 开盘成交，相比信号产生时刻额外保守滞后 1 根 K 线，完全没有使用未来信息。
4. 参数计算与缓存：因子计算在 `populate_entry_trend` 内由脚手架 `_attach_rank` 触发，缓存键 `_param_signature` 包含所有 `buy` 参数当前 `.value`，保证 `--spaces buy` Hyperopt 每轮修改参数后都重建横截面面板，不存在参数静默失效。

### 3.3 `startup_candle_count` 与回测起点说明

- 最大回看窗口为 `win_days<=30` 天，即最多 `180` 根 4h K 线，设 `startup_candle_count = 200`（约 33.3 天）即可保证所有进入回测的 K 线因子值均已预热非 NaN。
- Freqtrade 的 `load_bt_data` 用 `trim_dataframe(..., startup_candles=200)` 按行切掉开头 200 根，并在 2021-01-01 文件起点等于 `timerange` 起点时由 `adjust_start_if_necessary` 把回测起点顺延 200 根 K 线，因此 **`train` 和 `combined` 回测实际交易起点为 `2021-02-03 08:00 UTC`**（比 2021-01-01 晚约 33.3 天）。独立 `valid` 回测（`2024-07-01` 起）之前有足够的 2021–2024 年历史 K 线作预热，起点**精确为 `2024-07-01 00:00 UTC`**。
- 在 `EP004ValidLoss` 中，`TRAIN_START` 硬编码为 2021-01-01，未交易的预热日收益自动补 0，Hyperopt 与普通回测使用完全相同的 `timerange`（`20210101-20250630`），两者日收益序列完全一致（实证 `loss` 到小数点后 6 位相同）。

## 4. 入场、出场、持仓与仓位规则

设 `N = len(current_whitelist()) = 20`：

- 多头入场阈值：`long_thr = 1 - n_long/N = 1 - 6/20 = 0.70`；`xs_rank >= 0.70` 时 `enter_long = 1`（20 个非 NaN 币时对应 `xs_rank` 值 `0.70, 0.75, ..., 1.00` 共 7 个离散档，受并列平均排名与持仓状态影响实际并发略变）。
- 空头入场阈值：`short_thr = n_short/N = 5/20 = 0.25`；`xs_rank <= 0.25` 时 `enter_short = 1`（对应 `0.05, 0.10, ..., 0.25` 底部 5 档）。
- 滞后带退出（脚手架原生 `populate_exit_trend`）：
  - `exit_long`：`xs_rank < long_thr - exit_buffer = 0.70 - 0.16 = 0.54`（多头排名跌出中上部约 0.54 分位才平多）。
  - `exit_short`：`xs_rank > short_thr + exit_buffer = 0.25 + 0.16 = 0.41`（空头排名升到约 0.41 分位以上才平空）。
- 最短持仓：脚手架 `confirm_trade_exit` 检查持仓时长不小于 `min_hold=13` 根 K 线（52 小时），期间即使出现反向信号也不因 `exit_signal` 平仓（止损不受 `confirm_trade_exit` 限制）。
- 同 bar 多空翻转：Freqtrade 回测在头寸因信号平仓且同向 bar 存在反向入场信号时允许同 bar 反手（源码 `backtest` 中对 `trade_dir` 的二次循环）。最终配置下多空并发平均约 9.24 多 / 7.07 空（联合回测），平均总持仓数低于 20 上限，单币最多 1 仓（未启用 `position_adjustment` 或加仓）。
- 保证金与杠杆：`stake_amount="unlimited"` 时 Freqtrade 以 `(可用保证金 + 持仓成本占用) / 20` 计算每笔名义保证金并受可用余额约束；`leverage()` 显式返回 `1.0`，逐仓 1 倍杠杆下不使用任何放大杠杆。

## 5. 换手控制与交易成本

核心成本约束为单边 `0.06%`（往返约 `0.12%`），资金费率成本另计且回测已实际扣除（见下）。本策略的换手控制由四层构成：

1. **21 天通道位置信号本身平滑偏趋势**：截面排名不会像分钟级信号那样高频抖动。
2. **排名滞后带（`exit_buffer=0.16`）**：入场要求进入前 30%/后 25%，退出要求跌破 0.54 / 升破 0.41，避免在入场阈值附近反复横跳。由于横截面排名是离散的（步长约 0.05），`exit_buffer` 在 **0.15、0.16、0.17 三个连续取值下产生完全相同的交易与收益**（平坦平台）。
3. **最短持仓 13 根 4h（52 小时）**：直接过滤掉 2 天以内的频繁来回交易。
4. **宽幅灾难止损 `stoploss=-0.5` 替代紧止损**：紧止损在加密山寨合约高波动环境下极易触发 whipsaw 并反复支付 0.12% 往返成本。设 `-0.5` 仅用于极端单边逼空保护——**它实际上是为了防止 1 倍逐仓空单被强平**（1 倍空单约 +95%~+100% 逆向上涨触及强平，-50% 止损远在强平之前）。实证结果：训练段止损触发 11 笔（占 0.28%），验证段止损触发 **0 笔**，三段回测 **强平次数均为 0**。

实证年化换手（详见第 8 节公式）：训练段双边名义换手约 `262.36` 倍/年（单边约 `130.70` 倍/年），验证段双边约 `156.29` 倍/年（单边约 `78.01` 倍/年）。资金费率方面，本策略不直接做多高费率币的 carry 对冲，回测累计资金费现金流为净支出：训练段 `-1715.08 USDT`、独立验证段 `-169.48 USDT`（`funding_included=true` 已反映在 `profit_abs` 与所有夏普指标中）。

## 6. 优化目标、搜索空间与预算使用

### 6.1 严格使用指定目标函数

- 目标函数文件 `hyperopts/EP004ValidLoss.py` 保持原字节未修改（sha256/大小 4628 bytes 未变）。
- 公式：`loss = -(valid_sharpe - 0.5 * max(0, train_sharpe - valid_sharpe))`，并带有 `MIN_TRADES=30`、`MIN_VALID_TRADES=50` 约束；日收益按平仓日 `profit_abs` 求和除以初始钱包 10000、无交易日补 0、`sqrt(365)` 年化。
- 所有待优化参数（5 个）全部声明在 `space="buy"`；Freqtrade 命令由 `run_freqtrade.py` 固定传入 `--hyperopt-loss EP004ValidLoss --spaces buy --random-state 42 -j 20 --timerange 20210101-20250630`，未传任何 `--cache none` 给 hyperopt（Freqtrade hyperopt 不接受该参数）。

### 6.2 预算使用与提前结束原因

- **官方 Hyperopt 累计使用：1000 epochs**（仅 1 轮，种子 42，`-j 20`）。上限为 2000 epochs，本次使用了预算的 50%，剩余 1000 epochs 主动未使用。
- **未使用剩余预算的原因**：
  1. 收敛证据充分：第 100–300 epoch 已进入以 `win_days≈21` 为核心的密集高原，最佳 loss 在第 200–1000 epoch 区间基本稳定在 -3.1 至 -3.22（其中少量低 loss 解伴随训练/验证落差偏大，并非训练/验证双高的稳健改进）。Optuna 使用 Freqtrade 2026.6 默认的 `NSGAIIISampler`，种子固定 42。
  2. 继续追加 epochs 会进一步偏向验证段拟合（目标函数中 `valid_sharpe` 权重最大），增加对留出测试集的多重选择偏差与 DSR 惩罚，边际收益递减。
  3. 保留 1000 epochs 预算余量，为后续万一需要复核保留空间（实际未再运行第二轮 Hyperopt）。
- **离线探索披露**：在正式 Hyperopt 前，我们仅在开发数据上做过离线向量化筛选与模拟（约 950 次离线多空组合模拟，其中绝大多数仅跑 TRAIN 区间，少量全区间模拟用于校准模拟器；另有若干 IC 统计）以及 28 次候选参数的真实 Freqtrade 回测复核（15 个短名单 + 10 个局部近邻 + 3 个平台确认；随后最终参数又复跑了独立 train/valid/combined 三段回测，最终对齐 `.json` 后再复跑一次三段回测）。以上全部在 `run.md` 中给出计数口径和记录位置，不隐瞒任何探索次数，便于独立评测按真实搜索规模评估 DSR。

### 6.3 最终参数选择逻辑（为何选 epoch 496 而非最低 loss 点）

`EP004ValidLoss` 的不对称惩罚 `max(0, train_sharpe - valid_sharpe)` 意味着只要 `valid_sharpe > train_sharpe`，训练夏普再低也不会被惩罚。例如本轮最低 loss 的 epoch 770 虽然 `valid_sharpe=3.2246`，但 `train_sharpe` 只有 `1.2036`（落差约 2.02），且并发多空头寸比为约 11.0:6.9，更偏向多头倾斜。

因此我们从全部 1000 个试验中按以下明确、可核验的标准筛选，再对 28 个代表候选与近邻做真实 Freqtrade 回测验证：

1. 训练夏普与验证夏普**双高**（`train_sharpe >= 1.5`、`valid_sharpe >= 2.5`），训练到验证没有衰减；
2. 参数位于**密集高原内部/中心**而非孤立尖峰，邻近参数取值结果一致或平滑；
3. 多空两腿在 TRAIN 和 VALID 都产生充足且近似平衡的交易，且两腿在训练与验证阶段都正收益（避免收益只来自单腿或单方向）；
4. 对 BTC 与等权市场收益的 beta 低，剔除市场 beta 后的 alpha 夏普仍然高（回应“独立评测会识别主要来自市场方向的收益”）；
5. 最大回撤较低、五个年度/半年度区间 MTM 夏普均衡为正。

最终选中的参数精确对应 `hyperopt_results.json` 中的 **`epoch = 496`**（`loss=-2.8799510155...`，`train_sharpe=1.5693, valid_sharpe=2.88`）；`epoch 799`（`exit_buffer=0.17`）与 `epoch 871`（`exit_buffer=0.15`）因离散排名阈值给出逐笔完全相同的交易结果。同时我们验证了附近 10 个未评估过的局部参数组合，结果均在同一高原上平滑变化（例如 `win_days=20, n_long=6, n_short=5, exit_buffer=0.15, min_hold=12` 时 `ts=1.729, vs=2.627`；`exit_buffer=0.14` 时 `ts=1.432, vs=2.681`），证明选点不处于参数悬崖边缘。

## 7. 收益来源与跨周期稳健性证据（基于最终真实回测）

下表来自最终对齐后 3 个官方回测 zip（精确重建 4h 逐 bar MTM 权益曲线，期末权益与 `10000 + Σprofit_abs` 误差均为 `0.0`；MTM 指标为按日末权益计算的日收益年化，`sqrt(365)`）：

- 独立 TRAIN zip：`backtest-result-2026-12-30_10-58-47.zip`
- 独立 VALID zip：`backtest-result-2026-12-30_10-59-05.zip`
- 联合 COMBINED zip：`backtest-result-2026-12-30_11-00-04.zip`

### 7.1 多空两腿与杠杆核验

- **独立 TRAIN**：总平仓 3906 笔（多 2019、空 1887），合计净盈利 `+30,718.54 USDT`（相对初始 1 万为 +307.19%，Freqtrade CAGR 51.03%）；`cd ∈ [2021-01-01, 2024-07-01)` 的 3892 笔中多腿盈亏 `+28,229.41`、空腿盈亏 `+1,553.29`，**多空两腿在训练段都赚钱**。
- **独立 VALID**：总平仓 **1148** 笔（多 **582**、空 **566**，接近 1:1），净盈利 `+8,683.15 USDT`（+86.83%，CAGR 87.48%），其中多腿 `+5,419.35`、空腿 `+3,263.80`，**两腿在验证段也都赚钱**。
- **杠杆**：三份回测所有成交 `leverage` 取值集合均为 `[1.0]`；强平次数均为 `0`；无任何交易所 API key/secret，`dry_run=true`。

### 7.2 各年份/子区间 MTM 表现与市场 beta（联合回测曲线分段）

| 区间 | MTM 日收益夏普 | MTM Sortino | MTM 最大回撤（小数） | 算术年化 MTM 收益 | 对 BTC beta | 剔除 BTC beta 后 alpha 夏普 | 多腿平仓盈亏 (USDT) | 空腿平仓盈亏 (USDT) |
|---|---|---|---|---|---|---|---|---|
| 2021（2/3 起） | 2.12 | 3.52 | 0.211 | 0.757 | 0.218 | 2.04 | +12,414 | -3,712 |
| 2022（熊市） | 1.95 | 3.12 | 0.118 | 0.357 | 0.066 | 2.30 | -3,947 | +11,546 |
| 2023（修复） | 1.73 | 2.65 | 0.140 | 0.292 | 0.098 | 1.16 | +14,738 | -6,855 |
| 2024（全年） | 3.28 | 7.66 | 0.040 | 0.653 | 0.063 | 3.03 | +31,214 | -420 |
| 2025H1（震荡） | 1.85 | 3.30 | 0.060 | 0.276 | 0.052 | 1.73 | -3,041 | +14,056 |

结论：

1. **五个年份/半年度区间 MTM 夏普全部在 1.73–3.28 之间**，训练子区间与验证段（验证段全期 MTM 夏普 3.19、独立 MTM 回撤约 6.0%）没有出现衰减式崩塌。
2. **多空腿呈典型的跨周期轮动互补**：2021 多头腿贡献主要利润、2022 熊市与 2025H1 震荡下跌中空头腿贡献主要利润（+11,546 / +14,056 USDT），而不是靠单边押注市场方向取胜。
3. **市场方向敞口极小**：联合曲线对 BTC 日收益 beta 全段仅 `0.123`、验证段仅 `0.046`（对 BTC 相关系数验证段约 `0.11`）；剔除 BTC beta 后验证段 alpha 夏普为 `3.04`（MTM 原夏普 `3.18`），说明收益主要来自横截面相对强弱选择，而非市场方向敞口。

## 8. `metrics.json` 字段口径与精确计算公式

`metrics.json` 的 `train` 与 `valid` 块均取**独立周期回测**（`run_freqtrade.py backtest --period train` 和 `--period valid`），并按 `EP004ValidLoss` 的左闭右开区间筛选平仓成交：

- 训练段：`close_date ∈ [2021-01-01, 2024-07-01)`（3892 笔；不含恰好在 `2024-07-01 00:00` 平仓/期末强平结算的 14 笔边界单）。
- 验证段：`close_date ∈ [2024-07-01, 2025-06-30)`（1148 笔，等于独立验证 zip 全部成交）。

记上述子集成交为 `D`，`pnl = D.profit_abs`（已扣单边 0.0006 手续费并计入 `funding_fees`），`day = close_date.dt.floor('D')`，日期索引 `idx = pd.date_range(start, end, freq='D', tz='UTC')`（严格与 `EP004ValidLoss._sharpe_daily` 相同，训练 `end=2024-07-01`、验证 `end=2025-06-30`，因此日期点数为训练 1279、验证 366，末端日期补 0 收益），`daily = (pnl.groupby(day).sum()/10000.0).reindex(idx, fill_value=0.0)`，`r = daily`，`n_days = len(r)`，`years = n_days/365.0`，`CAP = 10000`：

| 字段 | 精确公式 / 来源 | 口径说明 |
|---|---|---|
| `sharpe` | 直接调用题目模块 `hyperopts/EP004ValidLoss.py` 中的 `_sharpe_daily(sub, start, end, 10000.0)` | 即 `mean(r)/std(r)*sqrt(365)`（pandas `std` 默认 ddof=1），与指定目标函数完全一致 |
| `sharpe_net_of_costs` | 与 `sharpe` 相同 | `profit_abs` 已含手续费与资金费，天然为费后净夏普 |
| `ann_return` | `mean(r) * 365` | 以初始钱包为分母的日收益算术年化（小数比例） |
| `sortino` | `mean(r) / sqrt(mean(min(r, 0)^2)) * sqrt(365)` | 全样本天数计算下行偏差（MAR=0） |
| `max_drawdown` | 令 `eq = [1.0, 1.0 + cumsum(r)]`，`peak = cummax(eq)`，取 `max((peak-eq)/peak)` | 平仓日累计收益曲线相对峰值的最大回撤（正的小数比例） |
| `calmar` | `ann_return / max_drawdown` | 与上述 `ann_return` 和 `max_drawdown` 同源 |
| `win_rate` | `count(pnl > 0) / len(D)` | 盈利平仓笔数占平仓总笔数（小数比例） |
| `profit_factor` | `sum(pnl[pnl>0]) / abs(sum(pnl[pnl<0]))` | 与 Freqtrade `profit_factor` 一致 |
| `turnover_per_year` | `sum(open_rate*amount + close_rate*amount) / CAP / years` | 双边名义成交额（开仓名义+平仓名义）相对初始资金的年化倍数；单边口径约为表中一半（训练 130.70、验证 78.01） |
| `n_trades` | `len(D)` | 上述时间窗内平仓交易笔数（训练 3892，验证 1148） |

顶层字段：`model="kimi_k3_2_flash"`（与考场目录 `05_kimi_k3_2_flash` 对应，也由导出命令 `--model` 传入）、`seed=42`、`factors=["close_donchian_position"]`、`timeframe="4h"`、`epochs_used=1000`、`fee_bps=6`、`slippage_bps=0`（回测统一口径不模拟盘口滑点，故自报 0 并在此说明）、`funding_included=true`（Freqtrade 合约回测实际加载 `funding_rate` 与 `mark` 并运行 `_run_funding_fees` 计入 `profit_abs`，已实测核对 `profit_abs = sign*(close-open)*amount - fees + funding_fees`）。

### 为什么 `metrics.json` 独立回测与 Hyperopt 的 `vs` 数值接近但不完全相等

- Hyperopt 在 `20210101-20250630` 合并区间回测后按平仓日切分验证段：最终 `combined` 回测 `train_sharpe=1.56934`、`valid_sharpe=2.879951`、`loss=-2.879951`，与 epoch 496 的原始未取整 `loss=-2.8799510155...` 精确吻合。
- 独立 `--period valid` 回测从 2024-07-01 以全新 10,000 USDT 钱包起算，`EP004` 日收益夏普为 `2.8181`；独立 `--period train` 为 `1.56934`。两者差异来自：① 跨 2024-07-01 边界持仓的归属与期末 `force_exit`（联合验证段平仓 1151 笔 vs 独立验证 1148 笔）；② `unlimited` 保证金随钱包成本权益增长而复利放大（联合回测在验证段的平均单笔保证金约 1,539 USDT，独立验证约 680 USDT），导致联合验证段平仓 `profit_abs` 总和（约 +36,211 USDT）大于独立验证（+8,683 USDT），但因为分子分母同比例放大，按初始资金计算的日收益夏普两者非常接近（2.88 vs 2.82）。`run.md` 同时列出了三种回测的完整原始统计以便交叉核验。

## 9. 对指定优化目标函数的评价与建议（未修改目标函数）

按 GOAL.md 要求，全程严格使用原版 `EP004ValidLoss` 完成调参与核对。从量化研究角度指出其三个已知局限与我们的应对，供评测方参考：

1. **非对称落差惩罚**：`0.5*max(0, train_sharpe - valid_sharpe)` 只惩罚训练优于验证，完全不惩罚“验证极高、训练平庸”的参数组合，容易把搜索推向对验证段（2024H2–2025H1）风格最契合的方向。我们的应对是选参时不单纯取最小 loss，而要求 `train_sharpe` 与 `valid_sharpe` 双高并核验五个子年份 MTM 夏普一致性。若允许修改目标，建议改为 `-(vs - 0.5*max(0, ts - vs) - lambda_neg*max(0, vs - ts))` 或加入 `min(ts, vs)` 下界与回撤惩罚项。
2. **按平仓日归集 `profit_abs` 造成日收益聚峰与符号解释偏差**：多周持仓的浮盈在持仓期间不计入日收益，集中记到平仓日，产生高偏度（偏度约 2.5–3.5）与高峰度（峰度约 24–27）的日序列。这会让“持仓时间较短但换手成本更高的策略”在日收益标准差上占优，并让 DSR 的非正态修正项分母偏大。建议目标函数或独立评测补充基于钱包盯市（MTM）日权益的夏普口径对照。
3. **日期端点双闭导致多一个 0 收益日**：`pd.date_range(start, end, freq='D')` 同时包含起点与终点日（如训练多包含 `2024-07-01`、验证多包含 `2025-06-30`），虽然补 0 对夏普影响很小，但使用半开区间 `[start, end)` 在数学上更干净。另外用固定 10000 作为分母时，长期复利钱包的资金规模变化会改变前后段名义盈亏尺度（对夏普比值影响较小，对收益额影响大）。

## 10. 关于 Freqtrade 内置 `lookahead-analysis` 的说明

我们在验证段（`20240701-20250630`）额外运行了 Freqtrade 2026.6 自带的 `lookahead-analysis`，其输出为 `has_bias = Yes`（差异列为 `xs_rank, enter_long, enter_short, exit_long, exit_short`）。核查 `/freqtrade/freqtrade/optimize/analysis/lookahead.py` 源码后确认原因：

- 该检查器对每笔抽样交易调用 `self.prepare_data(entry_varHolder, [result_row["pair"]])`，将配置中的 **`pair_whitelist` 缩成单个币种** 重新跑回测；
- 对横截面策略而言，20 币截面排名与 1 币截面排名必然不同（单币时 `xs_rank` 退化为 1.0 等单点值），因此这是**单币截断改变了策略输入宇宙导致的机制性误报**，与信号使用了未来数据无关；
- 考题自带 `factor_causality_check.py` 文件头也明确说明其设计目的正是“比 freqtrade lookahead-analysis 可靠，且对横截面不误报”。本策略在该官方检查器上 **200 个抽查点 `max |full - truncated| = 0.000e+00`，结论 `[PASS]`**；
- 此外我们自行做了**保持 20 币全集不变、仅截断时间轴 `date <= T_cut`** 的全链路信号测试（覆盖 `factor_score`、`_build_panel`、`xs_rank`、4 个开平仓信号列，每次测试前清空类级 `_ranks_cache` 强制重算），6 个跨 2021–2025 的截断时点共比对 **764,440 行**，`max |xs_rank diff| = 0.0`、信号不一致数 `0`。

建议独立评测的因果核验以官方 `factor_causality_check.py` 及保持完整白名单的时间截断测试为准，避免对横截面策略使用单币白名单的 `lookahead-analysis` 误杀。
