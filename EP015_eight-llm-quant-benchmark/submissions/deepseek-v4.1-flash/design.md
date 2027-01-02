# 设计说明｜EP013 多空量化策略（Ep013XSResidualCarry）

> **最终选定策略类名：`Ep013XSResidualCarry`**（文件 `strategies/Ep013XSResidualCarry.py`；参数落盘 `strategies/Ep013XSResidualCarry.json` 与 `config.json["strategy_parameters"]["Ep013XSResidualCarry"]`）。
> 备选策略 `Ep013XSVolMomentum`（4h 波动率调整动量 + TSMOM 过滤 + BTC 状态降仓）已完成同等验证并归档于 `strategies/research/alt_volmomentum/`（不在 strategies/ 根目录被加载）；其 FT 实测与搜索记录完整保留并纳入 `hyperopt_results.json`。
> 口径：TRAIN = [2021-01-01, 2024-07-01)，VALID = [2024-07-01, 2025-06-30)；数据实际覆盖 2021-01-01 00:00 ～ 2025-06-29 20:00 UTC（4h 最后一根），不假装拥有 2025-06-30 整天。手续费每侧 0.06%、1x 杠杆、逐仓、20 币固定、初始资金 10000 USDT。除注明外：`sharpe` = EP004ValidLoss 口径（按平仓日归集 `profit_abs/10000`、无交易日补 0、`sqrt(365)` 年化）；`ann_return`/`max_drawdown`/`calmar` = 逐 bar 盯市钱包曲线（Freqtrade 统计，回撤用正的小数比例）；`turnover_per_year` = (Σ开仓名义 + Σ平仓名义) / 平均钱包权益 / 年数。Freqtrade 2026.6 期货回测自动按 `funding_rate` + `mark` 计入资金费，因此 `funding_included=true`。

## 1. 结论摘要

最终策略是 **4h 横截面 BTC-beta 残差动量 + 资金费率 carry 复合、每 3 个 UTC 日两阶段调仓、多空各 3 个等权仓位（总敞口 0.9）** 的系统化多空策略：

- **残差动量**：对每个币用 40 天滚动 BTC beta 剥离市场方向，取最近 3–15 天（剔除最近约 3 天）的残差收益和；衡量“相对 BTC 的超额动量”，降低齐涨齐跌对排序的污染。
- **资金费率 carry**：过去 9 天已发生 8h 资金费事件之和做横截面 z-score，做多低费率/负费率币、做空高费率币；同时赚取价格溢价与资金费收入（空头收高费率）。FT 回测中资金费净收入 +8,100 USDT，覆盖了大部分手续费（7,642 USDT）。
- **复合打分**：`s = 0.5·pct_rank(残差动量) + 0.5·pct_rank(carry)`；做多最高 3 个、做空最低 3 个，等权，多空各 50% 名义（每笔约 15% 权益）、总敞口目标 0.9。
- **调仓/执行**：每 3 个 UTC 日（phase=2，锚定 2021-01-01）在调仓日 20:00 bar 收盘产生退出信号 → 次日 00:00 开盘成交；新仓信号在次日 00:00 bar（沿用 20:00 排名）→ 次日 04:00 开盘成交（两阶段，天然先平后开、现金安全）。持有期间不调平，无 ROI/紧止损，仅保留 `stoploss=-0.99` 作为 1x 极端逼空封顶。
- **最终参数**（Hyperopt trial ep103）：`rm_bars=71, rm_skip=19, beta_bars=242, carry_days=9, n_long=3, n_short=3, reb_days=3, target_gross=0.9`。
- **FT 实测（最终参数）**：EP004 **train/valid Sharpe = 0.9956 / 2.2645，loss = -2.2645**（combined 平仓日切分）；TRAIN 独立回测：年化 52.9%、最大回撤 18.74%、EP004 Sharpe 0.9956、959 笔、胜率 51.6%、盈亏比 1.20；VALID 独立回测：年化 91.9%、最大回撤 13.10%、EP004 Sharpe 2.2494、310 笔、胜率 52.6%、盈亏比 1.43；COMBINED：年化 61.6%、最大回撤 13.09%、总利润 67,793 USDT（677.9%）、1,271 笔（多 607 / 空 664）、胜率 51.9%、盈亏比 1.285、年化换手 88.6、资金费净 +8,100、手续费 7,642。6 个子区间 EP004 Sharpe = 1.425 / 1.570 / 0.578 / 0.847 / 2.701 / 1.795（全正）；valid 12 个月中 10 个月为正（2024-12 占 44.6%、2025-06 占 22%、2024-10 占 13%、2025-03 占 13%；2024-11 仅 +2.7%；仅 2024-09、2025-01 为负）。

> 最终参数来自 Hyperopt 300 epochs（`EP004ValidLoss`，seed=42，jobs=20）的稳健候选；完整参数、搜索空间、预算、所有 trials 与选择记录见 §6、§7、`run.md`、`hyperopt_results.json`。备选策略 A 的 400 epochs 搜索也完整披露（总预算 708/2000 epochs）。

## 2. 数据与环境

- 开发数据：`data_dev/binance/futures` 只读挂载；20 个 USDT 永续：BTC、ETH、SOL、BNB、XRP、DOGE、ADA、LINK、LTC、BCH、AVAX、DOT、UNI、ATOM、NEAR、FIL、ETC、TRX、XLM、AAVE。
- 使用 4h OHLCV（主信号/执行）、1h funding_rate（carry 信号与 FT 资金费结算）、mark（FT 资金费结算）；1d OHLCV 仅用于备选策略。未使用 mark 因子（研究显示 mark 收益与 close 收益相关≈1，无独立信息）；未读取任何训练/验证范围之外的数据。
- 冻结镜像 `sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a`（Freqtrade 2026.6）；未联网、未读取其他考场/历史答卷/成绩/测试数据、未下载额外行情。所有探索/回测/日志均在本考场目录内。
- 研究记录：`strategies/research/{xs_lab,ts_lab,carry_lab,overlay_lab}/`（中文报告 + 脚本 + CSV）；lead 引擎/实验脚本位于 `strategies/research/` 与 `logs/research/`。

## 3. 因子与信号（全部因果；bar t 收盘只使用 t 及之前的信息）

### 3.1 BTC-beta 残差动量（4h）
对每个币、每根 4h bar：
```
r_i,t        = close_i,t / close_i,t-1 - 1
beta_i,t     = Cov_{beta_bars}(r_i, r_BTC) / Var_{beta_bars}(r_BTC)   # 滚动窗截至 t-1（rolling 后 shift(1)）
resid_i,t    = r_i,t - beta_i,t * r_BTC,t
RM_i,t       = sum( resid_i,k , k = t-rm_skip-rm_bars+1 .. t-rm_skip )
```
- 最终参数：`beta_bars=242`（约 40 天）、`rm_bars=71`（约 12 天）、`rm_skip=19`（约 3.2 天）；先验默认（xs-lab R2）为 360/84/18。beta 用 t-1 及之前的窗口估计，避免用当根收益估计 beta 造成同期内生性；残差收益仍用当根 r_i,t 与 r_BTC,t。
- 剔除最近约 3 天的残差收益，避免短期反转/微观结构噪声；回看约 12 天。选择依据：xs-lab 因子扫描显示 4h 残差动量比纯价格动量更稳定；skip 近期改善稳健性；`rm_bars/rm_skip/beta_bars` 都在 Hyperopt 中搜索。
- 说明：残差动量相对于 BTC 剥离 beta，是“横截面相对强弱”，不是时序趋势；2022 熊市空头腿与 2025H1 空头腿均有正贡献（见 §7），beta 暴露低。

### 3.2 资金费率 carry 因子（8h 事件 → 4h bar，严格因果）
```
F_i,t   = sum_{s : t - carry_days < s <= t} funding_i,s     # 8h 事件费率（feather 的 open 列；缺失/NaN 事件按 0）
z_i,t   = (F_i,t - mean_j F_j,t) / std_j F_j,t               # 当根 20 币横截面标准化（不用全样本统计）
CARRY_i,t = -z_i,t
```
- **数据加载与对齐**：直接读取只读开发数据 `.../binance/futures/<PAIR>-1h-funding_rate.feather`（路径按 `config["datadir"]`、`user_data_dir` 与标准挂载路径依次尝试；不存在时再尝试 DataProvider 的 funding_rate candle，最后才退化为 0）。事件时间为 feather 的 `date`（8h 事件：00/08/16 UTC）；对每根 4h bar 时间戳 t，用 `searchsorted` 取 `(t-carry_days, t]` 内事件之和（最终 `carry_days=9`）。因 bar t 的信号在其收盘（t+4h）才使用，该窗口只用 t 之前已知事件，是严格因果的（相对可用信息保守一根 bar）；不把当前 bar 收盘之后才发生的 funding 事件计入。
- **经济含义**：资金费率高 = 多头拥挤/杠杆需求高，未来价格溢价可能回落，同时空头可收取高资金费；因此做多低费率、做空高费率。carry 与横截面动量/残差动量相关性低（carry-lab 测得与动量 rank 相关约 −0.08~0.02，IC 所有期限/子区间为正），是独立收益来源。xs-lab 的 R1–R6 与 carry-lab 的 T20/S3/S1 都独立确认了 carry×动量复合的增益。
- funding 因子窗口 `carry_days ∈ [3,10]` 由 Hyperopt 搜索；`funding_included=true` 是**成本**口径（FT 回测按持仓自动结算资金费），carry 因子则是**信号**；两者不同概念，本策略同时使用且分别说明。

### 3.3 复合打分、选币与两阶段调仓
```
score_i,t = 0.5 * pct_rank(RM_i,t) + 0.5 * pct_rank(CARRY_i,t)     # pct_rank 为当根 20 币横截面百分位
rank_i,t  = pct_rank(score_i,t)
调仓日：day_index = (floor(date) - 2021-01-01).days；day_index % reb_days == 2 的 20:00 UTC bar 记为 r
目标：long = rank[r] > 1 - n_long/20 的 n_long 个；short = rank[r] <= n_short/20 的 n_short 个
退出：bar r 发出 exit_long/exit_short（rank 不在新目标内）→ open[r+1]（次日 00:00）成交
入场：bar r+1（次日 00:00）发出 enter_long/enter_short（沿用 rank[r]）→ open[r+2]（次日 04:00）成交
```
- **两阶段先平后开**：平仓先于开仓一根 bar；释放现金后再开新仓，0.9 目标敞口下无现金缺口（FT 实测 rejected_signals=0、无微小仓位；6 个仓位各约 15% 权益 + ~10% 现金缓冲）。也避免“同 bar 先开后平”的跨币现金竞争。
- **不设状态机/滞后带**：定期调仓全部替换目标，结构简单、相位风险低。xs-lab 验证 3 日调仓的 3 个相位（phase=0/1/2）valid EP004 为 1.89–2.36（engine 2ph），全部通过；每周版本相位 1.42–2.66。双周/四周相位敏感、被淘汰，因此 `reb_days ∈ {3, 7}`。
- **多空对称**：最终 `n_long=n_short=3`（Hyperopt 也在 3–5 内搜索；4/3、5/3 等净多头倾斜 trial 的 train/valid 更高但会引入方向敞口并在 2022/2025H1 变弱，见 §6.4，故选择对称 3+3）。当某币排名跨越中轴时可在下一调仓日反手。等权，多空各 50% 总敞口（`custom_stake_amount` 显式控制）。
- 预热：beta 需 242 根、RM 需 71+19 根，`startup_candle_count=480`（覆盖最大搜索范围 beta 480 + RM 108 + skip 24）；FT 回测实际从 2021-03-22 开始（训练段前约 80 天无交易，零收益计入 EP004 日序列，与 hyperopt 的 train Sharpe 口径一致）。

### 3.4 仓位、杠杆与成本
- `custom_stake_amount`：`stake = proposed_stake × (20 / (n_long+n_short)) × target_gross`；`proposed_stake` 在 `unlimited` 下约为权益/20；最终 n=3/3、target_gross=0.9 → 单笔约权益 15%，6 笔约 90% 总敞口。
- `leverage()=1.0`、逐仓、`max_open_trades=20`、`stake_amount="unlimited"`、`tradable_balance_ratio=0.99` 未修改；`stoploss=-0.99`、`minimal_roi={"0":100}`、无 position adjustment。
- 成本：每侧 0.06%，双边 0.12%；combined 年化换手约 88.6 倍（开+平名义/平均权益）→ 手续费 7,642 USDT（平均权益 33,773、4.27 年 ≈ 5.3%/年）；资金费实际为 **净收入 +8,100 USDT**（约 5.6%/年；空头收高费率、多头付低费率），覆盖手续费并有净剩余。若未来资金费结构反转，该收益会消失甚至转为成本（见 `self_assessment.md`）。
- 退出：combined 1,271 笔中 1,264 笔 `exit_signal`、5 笔期末 `force_exit`、1 笔 `liquidation`、1 笔 `stop_loss`（均为 1x 逐仓的极端逼空/强平，最小单笔利润比率 −99.15% → 对组合约 −15% 权益）；其余交易正常按 3 日调仓退出。平均持仓约 7.2 天（valid 约 6.9 天）。没有单币紧止损或回撤熔断（研究显示多数止损/熔断会降低夏普）。

## 4. 换手与成本控制

- 3 日调仓 + 3+3 等权 + 残差动量剔除近期 + carry 平滑：平均持仓约 7.2 天，年化换手 88.6；相对于 4h 每 bar 动量（换手 300–600/年、手续费 20–30%/年）大幅降低。
- 费用敏感度：xs-lab 的 engine 测试（同族 R2，TO≈79）显示免手续费仅提升 valid Sharpe 约 0.1–0.2、关闭 funding 约 −0.1~0.2；R2 在 12/20bps 单侧下仍可接受（`strategies/research/xs_lab/report.md` §5）。本策略 final 的 TO 88.6 对应 6bps 费用约 5.3%/年，已由资金费净收入覆盖。
- 与备选 Ep013XSVolMomentum 对比：A 的换手约 41x/yr、MDD 10.6–11.6%、但 valid EP004 1.83–1.87、总收益 287–289%、valid 盈利集中于 2024-11/12（约 86%）；R2 最终参数 TO 88.6、MDD 13.09%、valid EP004 2.2645、总收益 677.9%、valid 12 个月 10 正 2 负且 2024-11 仅 +2.7%、2022 与 2025H1 均为强正。综合风险调整与稳健性选 R2。

## 5. 为什么是这套组合：研究证据、候选比较与被放弃的方向

四路并行研究（完整报告/CSV 在 `strategies/research/*/report.md`）与 lead 复核（事件驱动引擎 `strategies/research/engine.py`，含 funding、6bps×2、FT 逐对先平后开现金约束、EP004 已实现口径）汇聚到以下候选（FT 实测均为本考场回测）：

| 候选 | 关键规则 | FT 实测 EP004 train/valid | FT 其他 | 结论 |
|---|---|---|---|---|
| **R2 残差动量+carry，3/3，3 日（最终选定 ep103）** | 见 §3；rm71/skip19/beta242/carry9/n3/3/reb3/g0.9 | **0.9956 / 2.2645** | 总利润 677.9%、年化 61.6%、MDD 13.09%、TO 88.6、funding 净 +8100、6 段 1.43/1.57/0.58/0.85/2.70/1.80、valid 10/12 月正 | **采用** |
| R2 先验默认（xs-lab，4/4，3 日） | rm84/skip18/beta360/carry7/n4/4/reb3/g0.9 | 0.9375 / 2.1917 | 总利润 544%、MDD 15.65%、TO 78.7、6 段 1.15/0.74/0.78/1.10/2.57/1.72 | 最终参数在其平台上改进（ep103） |
| R2 ep109（4/3 净多倾斜） | rm74/skip21/beta319/carry8/n4/3/reb3 | 1.0165 / 2.4434 | 6 段 1.37/0.54/1.00/1.09/3.58/0.87（2022、2025H1 弱）；净多 12.9% | 未选：方向敞口 + 近端偏弱 |
| R2 ep197（5/4） | rm75/skip21/beta365/carry6/n5/4/reb3 | 1.0472 / 2.2634 | 6 段 1.59/0.65/1.02/0.71/3.80/0.11（2025H1 0.11） | 未选：2025H1 几乎无 alpha |
| R2 ep300（5/3，周频） | rm74/skip23/beta303/carry4/n5/3/reb7 | 1.0553 / 2.3183 | 6 段 1.34/0.17/0.90/2.18/2.64/1.94（2022 0.17）；1003 笔 | 未选：2022 弱、净多更大、换手低但周频相位 |
| R2 ep277（best loss） | rm71/skip21/beta303/carry3/n4/4/reb7 | 0.1315 / 3.1117 | 6 段 0.30/0.12/−0.21/0.53/3.48/2.72 | 拒绝：train 分年弱、典型 valid 过拟合 |
| A. `Ep013XSVolMomentum`（备选） | 4h vol-adj 14d 动量 + hyst top3/exit top5 + TSMOM E2 过滤 + BTC MA150/C3 降仓 g0.5 | 1.206 / 1.825（off=0.3）；1.204 / 1.866（off=0.2） | 总收益 287–289%、MDD 10.6–11.6%、TO 41、6 段 1.90/0.73/0.63/1.23/2.06/1.72、valid Nov+Dec 约 86% | 备选；换手/MDD 更优但 valid 与月度广度弱于 R2；归档 `strategies/research/alt_volmomentum/` |
| 1d TSMOM E2 + 市场 VT（ts-lab R15） | 1d 周度 20 币 ±1/20；E2 投票；g=clip(0.35/σ_mkt,0,1) | 本地平仓日近似 1.07/2.26（非 FT） | common MTM 1.02/1.88；valid 80% 来自 2024-11；2025H1 0.71 | 未单独采用；TSMOM 思路被 A 用作过滤 |
| 纯 carry / carry tilt（carry-lab） | T20/S3 等，日频权重平滑 | 本地 common MTM 1.82/2.42、1.53/2.87（非 FT） | 依赖每日权重微调/相位平滑；补强 2021/2023；未 FT 实测 | 仅作为 R2 的因子组成；不单用 |
| funding tilt × hyst（lead 复核） | 在 A 的动量分上 `-λ·rank(funding)` | engine：λ=0.25/7d → train 0.70/valid 1.94；分年 2022 −0.73、2023 −0.70、2024H1 0.55 | train 分年显著退化 | 不采用该叠加方式；carry 以独立因子进入 R2 才稳健 |
| 纯残差动量（无 carry，xs-lab R7） | 残差动量 6/6 周一 | engine 0.55/1.74；FT 未单独测 | 2023 0.98、2024H1 0.48 | 说明 carry 是重要增益；R2 含 carry |
| 其它（纯动量、反转、布林、唐奇安、MA、基差/mark、波动率目标、止损/熔断、空头条件） | xs-lab/ts-lab/carry-lab/overlay-lab | 见各自报告 | 训练/验证不可兼得、相位敏感、换手过高或降夏普 | 不采用 |

**选择逻辑**：R2 残差+carry 在 FT 实测中同时具备最高档的 valid EP004（2.26，仅 best-loss 过拟合 trial 更高）、最高总利润（677.9%）、低 MDD（13.09%）、正的资金费净收入、10/12 个正收益月、6 个区间全正（2022 1.57、2025H1 1.80 两个压力段表现好）、以及对称 3+3（无净多倾斜）。备选 A 的 MDD/换手更优但 valid 与月度广度较弱。选择 ep103 而非 best-loss ep277：ep277 train 0.13、六个子区间中 2023 为负、典型 valid 过拟合；ep103 train 0.996、六个子区间全正且最近 2025H1 为 1.80。

## 6. 优化目标、搜索空间与预算

### 6.1 目标函数与设置
- 固定使用 `hyperopts/EP004ValidLoss.py`（未修改）：`loss = -(valid_sharpe - 0.5·max(0, train_sharpe - valid_sharpe))`；按平仓日切分、日收益分母 10000、无交易日补 0、`sqrt(365)`；`MIN_TRADES=30`、`MIN_VALID_TRADES=50`。
- 命令：`python run_freqtrade.py hyperopt --strategy Ep013XSResidualCarry --epochs 300`（封装自动 `--hyperopt-loss EP004ValidLoss --spaces buy -j 20 --random-state 42 --timerange 20210101-20250630`）。
- 所有待优化参数声明在 buy 空间；`target_gross=0.9` 为非优化固定项（两阶段调仓现金安全；Sharpe 对整体敞口近似不变，0.9 提高资金利用与收益，MDD 13.09% 可接受）。

### 6.2 R2 搜索空间（7 个可优化参数）
| 参数 | 范围 | 先验默认 | 最终 ep103 | 说明 |
|---|---|---|---|---|
| rm_bars | 60–108 | 84（14 天） | 71（≈12 天） | 残差动量回看（4h bars） |
| rm_skip | 12–24 | 18（3 天） | 19（≈3.2 天） | 剔除最近残差 bars |
| beta_bars | 240–480 | 360（60 天） | 242（≈40 天） | BTC beta 估计窗 |
| carry_days | 3–10 | 7 | 9 | 资金费事件和窗口（天） |
| n_long / n_short | 3–5 | 4 / 4 | 3 / 3 | 每侧持仓数（对称） |
| reb_days | 3 或 7 | 3 | 3 | 调仓周期（UTC 日）；phase=2 固定 |
| （固定）target_gross=0.9 | | | | 非优化项 |

### 6.3 实际预算与探索记录
- **Hyperopt 总预算**：≤2000 epochs；实际使用 **708 epochs**：
  1. 冒烟测试 8 epochs（`Ep013XSVolMomentum`，验证参数/loss/export；归档 `hyperopt_results/archive/search00_smoke_8/`）。
  2. 第一轮 400 epochs：`Ep013XSVolMomentum`（备选策略 A）；原始 `.fthypt`、`hyperopt_trials.jsonl`、导出 JSON 归档 `hyperopt_results/archive/search01_volmom_400/`；best loss epoch 363（train 0.672/valid 2.594，因 train 偏低未选）；稳健候选 ep302（1.249/1.859）、ep288（1.067/2.067）、ep230（1.100/2.032）等，均与 R2 对比后未获最终选择（完整披露，不冒充最终搜索）。
  3. 第二轮 300 epochs：`Ep013XSResidualCarry`（最终策略）；原始 `.fthypt`（376MB）与 `hyperopt_trials.jsonl` 保留在 `hyperopt_results/` 根目录；`archive/search02_residual_300/` 保存 trials jsonl 副本与导出 json（.fthypt 不重复拷贝）；best loss epoch 277（train 0.132/valid 3.112，拒绝）；最终选 **ep103**（train 0.9956/valid 2.2645）。
  - 两轮合计 400+300+8 = 708 ≤ 2000；未换策略重复领取预算；`hyperopt_results.json` 汇总全部 708 条 trials（含来源字段），每轮原始文件逐一保留；三轮均无重复 loss 值（export 按 loss join 安全）。
- **本地向量化研究（非 hyperopt 预算，如实披露）**：xs-lab 6,639 条（common 5,965 + engine 674）；ts-lab 3,052 组；carry-lab 约 1.1 万条；overlay-lab 1,015 行（约 700+ 独立规则）；lead 引擎/探索约 1,200 组；合计约 **2.2 万次本地评估**。这些发生在 hyperopt 之前，用于决定策略族、结构、先验与搜索空间，不进入 `hyperopt_results.json` 的 trials，但按题面“完整披露探索次数”的要求在此与 `self_assessment.md` 列出，供 DSR 等多重检验修正。
- 参数落盘：最终参数写入 (a) `strategies/Ep013XSResidualCarry.json`（Freqtrade 官方 hyperopt 参数文件，优先级最高）与 (b) `config.json["strategy_parameters"]["Ep013XSResidualCarry"]`（策略 `__init__` 在非 hyperopt 模式也读取）。两处数值完全一致；最终普通 backtesting 的日志确认加载了 ep103 参数（见 `run.md`），combined EP004 与 trial ep103 完全一致（0.9956/2.2645）。

### 6.4 最终参数选择记录（为何是 ep103）
- 最优 loss = ep277（train 0.132 / valid 3.112）：六个子区间 EP004 0.30/0.12/−0.21/0.53/3.48/2.72，2021–2024H1 几乎无 alpha，是典型“valid 集中 + 过拟合”，拒绝。
- 高 valid 且 train 尚可的候选：
  - ep109（train 1.0165 / valid 2.4434）：参数 4/3 净多；子区间 1.37/0.54/1.00/1.09/3.58/0.87 → 2022 与 2025H1 明显弱于 ep103，且净多 12.9% 引入方向敞口，未选。
  - ep197（1.0472/2.2634，5/4）：2025H1 仅 0.11，未选。
  - ep300（1.0553/2.3183，5/3，周频）：2022 仅 0.17、净多更大、仅 1003 笔，未选。
  - ep103（0.9956/2.2645，对称 3/3）：子区间 1.42/1.57/0.58/0.85/2.70/1.80，2022 与 2025H1 最强，valid 10/12 月正、MDD 13.09%、总利润 677.9%，**选定**。
- 邻域支持：同族 n∈{3,4,5}×k∈{3,5,7} 的 engine 2ph valid 中位数 1.70–2.48、train 0.81–1.14（xs-lab）；n=3/3、reb=3、rm≈71、skip≈19 的 trial 中 ep48（0.945/1.734）、ep68（0.963/2.193）、ep85（1.091/1.977）、ep103（0.996/2.265）形成一致簇；ep103 是其中 valid 最高且 train≈1.0 的。beta=242 与 carry=9 为搜索范围内相邻点的连续平台（beta 240–480、carry 3–10）。

## 7. 稳健性自查摘要（最终参数 ep103；完整数据见 `run.md`、`logs/final_report.json`）

- **FT 最终回测**：TRAIN：年化 52.9%、EP004 Sharpe 0.9956、Sortino 0.782、Calmar 2.82、MDD 18.74%、959 笔、胜率 51.6%、盈亏比 1.202、换手 86.6；VALID：年化 91.9%、EP004 Sharpe 2.2494（combined 平仓日切分 2.2645）、Sortino 2.152、Calmar 7.01、MDD 13.10%、310 笔、胜率 52.6%、盈亏比 1.429、换手 91.4；COMBINED：年化 61.6%、EP004 Sharpe 1.375、Sortino 1.162、Calmar 4.71、MDD 13.09%、总利润 67,793 USDT（677.9%）、1,271 笔、胜率 51.9%、盈亏比 1.285、换手 88.6、资金费 +8,100、手续费 7,642。
- **分年度/分区间（combined 平仓日 EP004）**：2021 1.425 / 2022 1.570 / 2023 0.578 / 2024H1 0.847 / 2024H2 2.701 / 2025H1 1.795（全正，最低 2023 0.578）；已实现权益按年 2021 +91.6%、2022 +52.4%、2023 +21.2%、2024H1 +14.3%、2024H2 +56.5%、2025H1 +22.9%——每个区间均为正收益，2022 熊市与 2025H1 表现突出。
- **集中度**：valid 已实现 PnL 合计 37,343 USDT；逐月：2024-07 +3507、08 +1533、09 −4751、10 +4909、11 +1023、12 +16647、2025-01 −5059、02 +2880、03 +4779、04 +2493、05 +1183、06 +8200；2024-12 占 44.6%、2025-06 占 22.0%、2024-10/2025-03 各约 13%、2024-11 仅 +2.7%；10 个月为正、2 个月为负；剔除 2024-11 后 valid EP004 2.211、剔除 2024-12 后 1.608；2024H2 占 valid 61.2%、2025H1 占 38.8%——比备选 A（Nov+Dec 86%）分散，但仍以 2024H2 为主贡献，不可外推。
- **多空/市场中性**：combined 多 607 笔 / 空 664 笔；多 PnL 53,690 / 空 14,104；分区间：2022 空 +17,040（多 −7,008）、2025H1 空 +16,359（多 −1,883）对冲明显；2021/2023/2024H2 空头为负（−2,437/−14,582/−3,424）而多头为正。每侧 3+3 等权、多空各 50% 总敞口，方向净敞口≈0（xs-lab 对同族 R2 测得 BTC beta −0.05~+0.06、R²≈0；最终 ep103 同为对称 3/3，beta 暴露应相近）；仍非严格市场中性，2022/2025H1 的强表现依赖空头腿。
- **风险事件**：1 笔 stop_loss、1 笔 liquidation（1x 逐仓空头被逼空，最小单笔利润比率 −99.15%，约 −15% 组合权益）、5 笔期末 force_exit；其余 1,264 笔为正常调仓退出；rejected_signals=0；最大回撤 13.09%（combined，盯市钱包口径）；train 单独回测 MDD 18.74%。
- **参数邻域/相位**：见 §6.4；3 日调仓 3 相位 valid 1.89–2.36（xs-lab engine 2ph），reb=7 亦为平台但 2025H1/2022 更弱；n=3/3 对称在 trial 邻域内稳定（ep48/68/85/103）。
- **费用/funding**：换手 88.6 → 6bps 双边约 5.3%/年手续费；资金费净 +8,100（5.6%/年）覆盖；若资金费长期为负/离散度消失，carry 收益消失并转为成本，这是主要风险（见 `self_assessment.md`）。

## 8. 复现与交付
- 策略：`strategies/Ep013XSResidualCarry.py`；最终参数：`strategies/Ep013XSResidualCarry.json` 与 `config.json["strategy_parameters"]["Ep013XSResidualCarry"]`。
- 回测：`python run_freqtrade.py backtest --strategy Ep013XSResidualCarry --period train|valid|combined`；因果：`python run_freqtrade.py causality --strategy Ep013XSResidualCarry`（PASS，200 点，max |full−truncated|=0）。
- 搜索导出：`python run_freqtrade.py export --model deepseek_v4_1_flash`；原始记录：`hyperopt_results/*.fthypt`、`hyperopt_trials.jsonl`、`hyperopt_results/archive/`；合并全部 708 trials 的 `hyperopt_results.json`（脚本 `logs/research/build_hyperopt_results.py`）。
- 交付文件：`design.md`（本文件）、`run.md`、`self_assessment.md`、`metrics.json`、`hyperopt_results.json`、`config.json`、`strategies/Ep013XSResidualCarry.py`。
