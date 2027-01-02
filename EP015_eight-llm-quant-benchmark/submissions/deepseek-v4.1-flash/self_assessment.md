# 自评｜Ep013XSResidualCarry（EP013 多空量化策略）

> 交付：`strategies/Ep013XSResidualCarry.py`（最终选定；备选 `Ep013XSVolMomentum` 归档 `strategies/research/alt_volmomentum/`）、`config.json`、`metrics.json`、`hyperopt_results.json`、`design.md`、`run.md`、`self_assessment.md`。最终数字以 `run.md` 与 `logs/final_report.json` 为准。

## 1. 一句话自评

最终策略是“4h 横截面 BTC-beta 残差动量 + 资金费率 carry 复合、每 3 个 UTC 日两阶段调仓、多空各 3 个等权仓位、总敞口 0.9”的多空策略。FT 实测（最终参数 ep103）：EP004 train/valid = 0.9956/2.2645（loss −2.2645），TRAIN 独立回测年化 52.9%/MDD 18.74%、VALID 独立回测年化 91.9%/MDD 13.10%、COMBINED 年化 61.6%/MDD 13.09%/总利润 677.9%/1,271 笔（多 607/空 664）；资金费净收入 +8,100 USDT、手续费 7,642 USDT；6 个子区间 EP004 Sharpe 1.425/1.570/0.578/0.847/2.701/1.795 全正；valid 12 个月 10 正 2 负（2024-12 占 44.6%、2025-06 占 22%、2024-11 仅 +2.7%）。策略通过官方因果检查（200 点、max diff=0），多空均实际成交。**但 valid 2.26 是高度样本内的上界**：探索规模约 2.2 万组本地评估 + 708 hyperopt epochs，valid 仍有 61.2% 来自 2024H2，carry 依赖资金费结构；隐藏区间预期应显著折减。

## 2. 最可能的过拟合来源（按风险排序）

1. **探索规模与多重检验**：本地向量化/引擎评估约 2.2 万组（xs-lab 6,639、ts-lab 3,052、carry-lab ~11,000、overlay-lab ~700 独立规则/1,015 行、lead ~1,200），Hyperopt 合计 708 epochs（408 备选 + 300 最终）。xs-lab 在 N≈6,600 下自估 R2 先验的 DSR 仅约 0.11（R1 约 0.36）；最终参数 ep103 又是从 300 个 R2 trials 中按稳健性挑选的（trial 间高度相关），加上 carry-lab 的 1.1 万次，**经 DSR/多重检验修正后的真实可预期 Sharpe 应远低于 2.26，可能只有 0.5–1.0 量级**。本报告不主张样本内 valid 是可复现预期。
2. **VALID 仍集中于 2024H2**：valid 已实现 PnL 合计 37,343 USDT，其中 2024H2 占 22,868（61.2%）、2025H1 占 14,475（38.8%）；2024-12 单月 +16,647（44.6%）、2025-06 +8,200（22.0%）、2024-10 +4,909（13.1%）、2025-03 +4,779（12.8%）、2024-11 仅 +1,023（2.7%）；2024-09 −4,751（−12.7%）、2025-01 −5,059（−13.5%）。剔除 2024-12 后 valid EP004 约 1.608、剔除 2024-11 后约 2.211；10/12 个正收益月说明不是单月行情，但仍以 2024H2 山寨季为主要贡献。**若隐藏区间没有类似横截面分化/funding 结构，valid 2.26 不可外推**。
3. **carry 因子的结构依赖**：FT 回测资金费净收入 +8,100 USDT（约 5.6%/年；空头收高费率、多头收低费率），覆盖手续费 7,642（约 5.3%/年）并有净剩余。carry 因子在 2022/2024H1 等阶段曾单独失效（carry-lab：纯 carry 2022/2024H1 为负）；本策略中 2022 EP004 1.57（空头腿 +17,040 对冲）与 2024H1 0.85 仍可接受，但**若隐藏期资金费率长期为负、费率离散度收窄、或高费率币持续逼空，carry 会从收益来源变为拖累**；这是本策略最大的结构性风险。
4. **最终参数与结构的选择偏差**：残差动量 + carry 组合、skip 近期、beta 窗口、carry 窗口、n=3/3、3 日调仓/phase=2、target_gross=0.9 均来自同一段开发数据（xs-lab 6,639 条、carry-lab 1.1 万条、lead 引擎）。最终 ep103 是 300 trials 中按“train≈1、六段全正、对称”人工选出的；best-loss trial（ep277：train 0.132/valid 3.112）被拒，但选择本身也增加了多重检验。n=3/3、reb=3、rm≈71、skip≈19 的 trial 簇（ep48/68/85/103）提供邻域支持，beta=242 位于搜索下界附近（240），属于边界值；carry=9 处于范围内。3 日调仓 3 相位 valid 1.89–2.36（engine）有相位稳健支持，但 FT 只实测 phase=2。
5. **多空腿不对称与市场方向**：combined 多 PnL 53,690 / 空 PnL 14,104；2022 与 2025H1 空头为正贡献（+17,040、+16,359），2021/2023/2024H2 空头为负（−2,437/−14,582/−3,424）。每侧 3+3 等权、多空各 50% 总敞口，方向净敞口≈0（xs-lab 对同族 R2 测得 BTC beta −0.05~+0.06、R²≈0；ep103 同结构），但收益仍主要来自多头腿与 carry，属于“多头 alpha + 空头对冲/相对弱 + carry”。若独立评测识别“主要来自市场方向的收益”，本策略的 long alpha 暴露可能被关注；在系统性下跌或空头拥挤回补中空头腿可能转负。
6. **幸存者/固定池偏差与数据边界**：固定 20 个当前主流币，历史上 LUNA/FTT 等未纳入；数据从 2021-01-01 起、到 2025-06-29 20:00（4h）；未包含 2025-06-30 全天。固定池的“事后幸存”会高估横截面残差动量/carry 收益。
7. **尾部风险/强平**：combined 1 笔 stop_loss、1 笔 liquidation（均为空头被极端逼空，最小单笔利润比率 −99.15%，约 −15% 组合权益，因 n=3/3、单笔 ~15% 权益）、5 笔期末 force_exit；其余 1,264 笔正常调仓退出。`stoploss=-0.99` 是尾部封顶而非策略止损；若隐藏期多币同时逼空/极端行情，回撤可能超过历史 13.09%（train 单独 18.74%）。MDD 与收益同比例受 target_gross 影响（0.9 比 0.5 的 AR/MDD 约 ×1.8，Sharpe 近似不变）。
8. **目标函数的选择偏差**：EP004 loss 只罚 train>valid，不罚 train<valid；R2 best-loss trial train 仅 0.132 却 valid 3.112，正是该盲区的体现。最终选择 ep103 是对该盲区的人工修正（联合 train、分年、月度广度与对称性），但无法消除目标函数本身的结构性偏向。

## 3. 未来函数与因果性审计

- **官方因果检查**：`python run_freqtrade.py causality --strategy Ep013XSResidualCarry` → `[mode] entry/exit 信号(自写策略)`，`有效对比点=200`，`max |full − truncated| = 0.000e+00`，`VERDICT: 信号因果,无未来函数 [PASS]`。检查覆盖 20 币 × 每币 10 个截断时点，完整执行 `populate_indicators → populate_entry_trend → populate_exit_trend`（含残差动量、funding carry、3 日调仓/两阶段信号）。
- **代码审计**：
  - 收益与残差：`ret = close.pct_change()`；`beta = rolling_cov(ret, r_BTC)/rolling_var(r_BTC)` 后 `shift(1)`（beta 用 t-1 及之前窗口）；`resid = ret - beta*r_BTC`（当根 r 与 r_BTC）；`RM = resid.rolling(rm_bars).sum().shift(rm_skip)`（只用 t-rm_skip 及之前）。无负 shift、居中窗口、全样本统计。
  - Carry：`F_i,t = sum(events with t-carry_days < s <= t)`；直接读取 funding feather 的事件时间与 `open` 费率；`searchsorted` 只取 ≤ t 的事件；`z` 为当根 20 币横截面均值/标准差；`CARRY=-z`；无未来事件、无全样本标准化。信号在 bar t 收盘使用，事件窗口截至 t（相对收盘保守一根 bar）。
  - 打分与排名：`pct_rank` 只在当根 20 币横截面上做；无未来横截面。
  - 调仓信号：调仓日 `day_index % reb_days == 2` 的 20:00 bar 用当根收盘排名；退出信号在 20:00 bar → 次日 00:00 开盘成交；入场信号在次日 00:00 bar（用前一根排名）→ 次日 04:00 开盘成交；FT 回测成交价核对为下一根开盘价（非低/高点）。预热不足时 rank 为 NaN → 不交易。
  - 资金费成本：FT 期货回测按 `funding_rate × mark × amount` 在持仓期间自动结算（多头付正、空头收正），事件时间不晚于持仓期间；策略不使用未来资金费事件。
  - 仓位：`custom_stake_amount` 只用当前权益/参数，无未来信息；`target_gross` 固定 0.9。`_get_dp()` 仅为独立检查器/分析脚本惰性构造 DataProvider；回测/hyperopt 用 FT 注入的 dp。`_load_funding_events` 直接读开发数据 funding feather（只读、仅历史事件）。
- **仍可能被质疑之处**：① 信号在 entry/exit 阶段通过 `dp.get_pair_dataframe` 读取全样本 OHLCV 并构造面板（Freqtrade 横截面策略常规做法；每个日期只使用该日及之前滚动/排名值），官方截断对比 max diff=0 已覆盖；② funding 因子直接读文件，隐藏评测若数据路径/命名不同可能读不到（见 §4.1）；③ 调仓基于 UTC 日历日（phase=2），数据缺口时相位定义可能漂移；④ 4h bar 收盘信号使用截至 bar 起点 t 的 funding 事件（保守一根 bar），若改为 t+4h 会略增信号时效但需重估因果——当前实现严格因果。
- **未发现任何利用未来价格、未来横截面、未来资金费的信号**。

## 4. 工程缺陷与实现风险

1. **Funding 文件路径依赖（最高优先级工程风险）**：carry 因子需读取 `<PAIR>-1h-funding_rate.feather`。策略按 `config["datadir"]/futures`、`user_data_dir/data/binance/futures`、`/freqtrade/user_data/data/binance/futures` 等依次尝试，再尝试 DataProvider funding_rate candle，最后才退化为 0。**若隐藏评测环境路径/文件命名不同且 DataProvider 也无法提供 funding，则 carry=0、rank_carry=0.5 常数，策略退化为纯残差动量**（xs-lab R7：engine 0.55/1.74，弱于 R2）。当前开发环境与 `run_freqtrade.py` 固定挂载下路径已验证可用；FT 回测的 funding 成本仍由框架按官方数据自动计算。
2. **调仓与仓位对齐**：定期调仓不维护状态机；每个调仓日对所有币发目标信号（非目标退出、目标进入），依赖 FT 单币单仓与两阶段先平后开。`target_gross=0.9` 留 10% 现金缓冲；FT 实测 rejected_signals=0、无现金不足导致的微小仓位。若隐藏期出现拒单/最小下单额/部分成交，虚拟目标与实际持仓可能偏离至下一次调仓（3 天）；建议实盘对账。
3. **`custom_stake_amount` 的 `proposed_stake` 推算**：`stake = proposed × (20/k) × 0.9`；依赖 `max_open_trades=20`、`unlimited`、wallet 计算方式；若题面参数被改动会偏离。当前 k=6，单笔约 15% 权益。
4. **entry/exit 阶段重建信号**：为兼容 `hyperopt --spaces buy` 不重跑 indicators，`populate_indicators` 留空、`_attach` 按 7 参数签名缓存重建（含 20 币 OHLCV + funding 读取 + rolling beta/cov）；每次参数变化约 0.5–1s，300 epochs 可接受。若新增会改变信号的参数忘记加入 `_sig_key_fn`，hyperopt 会静默不生效；当前 7 参数全部在签名中，非优化 `target_gross` 只影响 `custom_stake_amount`（不参与信号缓存）。
5. **`target_gross=0.9` 的尾部**：1x 逐仓下空头被逼空可能亏损约 100% 本金/笔（n=3/3 时约 −15% 权益），2 笔极端事件说明止损可能以滑点/强平价成交；`stoploss=-0.99` 不是主动风控。若隐藏期多币同时逼空，回撤可能超过历史 13.09%（train 18.74%）。
6. **`stoploss=-0.99` 与 `minimal_roi`**：无 ROI 止盈；持仓最长 1508h（约 63 天）、中位约 5.8 天（默认）／最终参数平均 7.2 天；若某仓位长期反向，资金占用至调仓日。
7. **数据/执行假设**：Binance USDT 永续、4h 收盘价计算、下一根开盘价成交（FT 回测成交价核对为 open）；不模拟盘口冲击/滑点（仅 6bps 手续费 + funding），真实执行会有额外成本；不模拟资金费率结算时刻的 mark 跳动、借币/保证金细节；3 日调仓相位固定为 phase=2（锚定 2021-01-01）。
8. **多策略/多条记录**：`hyperopt_results.json` 含 708 条 trials（8 冒烟 + 400 备选 + 300 最终），EP004ValidLoss 按 loss 值 join 并行 trials；三轮均核对无重复 loss（0 重复）。`export_hyperopt.py` 只读最新 `.fthypt`，已用 `logs/research/build_hyperopt_results.py` 完整合并并记录 sources；原始 `.fthypt` 与 `hyperopt_trials.jsonl` 均保留（R2 原始 .fthypt/trials 在 `hyperopt_results/` 根目录；archive 保存三轮 trials/导出及前两轮 .fthypt）。注意首轮 `Ep013XSVolMomentum` 的 `strategies/*.json` 由 hyperopt 自动写为 best-loss 参数（train 0.672/valid 2.594，非稳健候选）；该文件已随备选策略归档，最终 `Ep013XSResidualCarry.json` 已人工改为 ep103 参数并与 `config.json` 一致。
9. **Freqtrade 参数文件优先级**：FT 2026.6 自动把 hyperopt best params 写入 `strategies/<Strategy>.json`，其优先级高于策略默认值/我们 `__init__` 的 config 覆盖。已把最终 ep103 参数同时写入该 JSON 与 `config.json`；最终 backtest 日志确认加载 ep103（见 `run.md`）。若仅改 config 不改该 JSON，会被 JSON 覆盖——已规避。
10. **Windows 控制台 GBK**：首次运行 `run_freqtrade.py` 时日志中的 `•` 导致 wrapper 打印 UnicodeEncodeError（已用 `PYTHONUTF8=1` 解决；非策略问题）。
11. **目标函数口径差异**：EP004 loss 按平仓日已实现盈亏/初始 10000；`ann_return`/`max_drawdown`/`calmar` 来自逐 bar 盯市权益曲线（FT cagr / max_drawdown_account）。`metrics.json` 的 `sharpe` 用 EP004 口径（与 loss 一致），`sharpe_net_of_costs` 因回测 profit_abs 已扣 6bps×2+funding，与之相同；若独立评测用 FT wallet Sharpe 或逐 bar 口径，数值会不同（`run.md` 附扩展值）。
12. **数据边界**：开发数据到 2025-06-29 20:00（4h）；未假装有 2025-06-30 全天；隐藏评测区间未知。

## 5. 适用边界

- **市场**：20 个高流动性加密 USDT 永续；4h 横截面残差动量 + 资金费率 carry 结构成立时有效。若资金费率长期为负/离散度消失、或残差动量进入长期横盘/反转、或山寨币相关性骤升（齐涨齐跌），超额收益会收窄甚至回撤。
- **时间尺度**：每 3 天调仓、平均持仓约 7.2 天、最大 63 天；年化换手约 88.6 倍（开+平名义/平均权益）；不适合日内/高频或要求严格市场中性/低回撤（<10%）的资金。
- **资金规模**：小资金有效；大资金需重估冲击成本、持仓容量与 funding 影响。
- **运营**：需稳定获取 funding_rate 数据（carry 信号）与 funding 结算；仅研究回测，非投资建议；实盘还需处理 API 稳定性、强平、对手方风险；`stoploss=-0.99` 不能替代风控。

## 6. 结论

在给定开发期与约束下，最终策略 FT 实测 EP004 train/valid 0.9956/2.2645（loss −2.2645）、6 个子区间全正、valid 10/12 个月正、多空均成交、资金费净收入、因果检查 PASS，且比备选策略的 valid 更分散、2022/2025H1 压力段更强。但必须清醒：valid 2.26 仍主要来自 2024H2 的山寨季与 carry 收益、探索规模约 2.2 万组本地评估 + 708 hyperopt epochs、best-loss trial 是明显过拟合、carry 依赖 funding 结构、固定池存在幸存者偏差；**隐藏区间预期应显著折减，合理预期为中等正夏普（约 0.5–1.0）并伴随 10%–20% 回撤**。若隐藏期资金费结构反转或残差动量失效，策略可能退化为低正收益或负收益；这是本策略最重要的适用边界。自评完成；详细数字与所有探索记录见 `run.md`、`hyperopt_results/`、`strategies/research/*/report.md`。
