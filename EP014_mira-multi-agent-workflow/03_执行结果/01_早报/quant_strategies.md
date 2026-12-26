# 国内外 10 大高可编码量化策略信源清单（Q01–Q10）

- **生成时间**：2026-12-25T07:08:00+08:00
- **筛选标准**：从国内外公开讨论与开源社区（微信、知乎、B站、X、Reddit、Medium、GitHub）的近期真实抓取信源中，按规则清晰度、信号去噪能力、日线OHLCV可编码落地性及策略家族多样性，精选10个最高价值策略信源（国内5个+海外5个）。
- **适配目标**：可直接改写为 Python 日线 OHLCV（如华安黄金 ETF `518880.SH`，纯多头/空仓，收盘算信号、次日开盘成交）的严谨量化策略。

## 总览对比表

| 编号 | 策略名称 | 区域 | 平台 | 策略类型 | 可编码度 | 原文链接 |
|---|---|---|---|---|---:|---|
| **Q01** | RSRS（阻力支撑相对强度）标准化得分 + 252日动量二级闸门择时 | 国内 | 微信公众号 | 量价回归择时 | 10/10 | [原文](http://mp.weixin.qq.com/s?__biz=MzI1NDUzODM4Ng==&mid=2247485473&idx=1&sn=b2b217839d255fee1693c30cf5824a88&chksm=e86c7cfa1cd32e71886f911f47e5012bfd72359fd3a8204340819c5bbd7274db42984b8945bf#rd) |
| **Q02** | 吊灯止损（Chandelier Exit）ATR 动态追踪趋势离场策略 | 国内 | 知乎 | 波动率择时 / 趋势跟踪 | 10/10 | [原文](https://zhuanlan.zhihu.com/p/2073880015423419074) |
| **Q03** | 唐奇安通道突破 + CHOP 震荡指数过滤 + CCI/ATR 风控策略 | 国内 | 知乎 | 动量突破 | 9/10 | [原文](https://zhuanlan.zhihu.com/p/2118344525265555594) |
| **Q04** | 乖离率动量（MA90 偏离变化率）+ RSRS 与单日防追高多维择时 | 国内 | 微信公众号 | 多因子择时 | 9/10 | [原文](http://mp.weixin.qq.com/s?__biz=MzY5NjM5OTU1OA==&mid=2247485320&idx=1&sn=61f6f5158afa10c88fedc150968236b9&chksm=f58e80b5569908fe83af9494501663b0582f38881e67a63be3d15a3ab0c98e5463f90719a839#rd) |
| **Q05** | 三重滤网（3Screen）+ ADX 趋势强度过滤 CTA 策略 | 国内 | B站 | 趋势跟随 / 多周期滤网 | 9/10 | [原文](https://www.bilibili.com/video/BV1CtmozTEVf) |
| **Q06** | ADX + ATR + 200EMA 三状态市场体制切换策略（Trend / Range / Panic） | 海外 | X (Twitter) | 波动率择时 / 体制切换 | 10/10 | [原文](https://x.com/i/web/status/2116226213287186930) |
| **Q07** | Supertrend（ATR 10, Factor 3）趋势闸门 + 3个月动量过滤策略 | 海外 | Reddit | 动量突破 / 趋势跟随 | 10/10 | [原文](https://www.reddit.com/r/IndiaAlgoTrading/comments/1wanhig/backtested_supertrend_with_momentum/) |
| **Q08** | 上升趋势逢低买入（Uptrend Dip-Buying）与次日开盘成交防过拟合框架 | 海外 | Reddit | 均值回归 / 趋势回调 | 9/10 | [原文](https://www.reddit.com/r/algotrading/comments/1x2owmo/i_backtested_100_retail_trading_strategies_700/) |
| **Q09** | 黄金专属双动量空仓过滤器（Gold Dual-Momentum Filter） | 海外 | Medium (via Google Search) | 绝对动量 / 趋势择时 | 9/10 | [原文](https://medium.com/@Kryptera/gold-doesnt-always-go-up-so-we-built-a-filter-that-knows-when-to-sit-out-83e92e3d9304) |
| **Q10** | Dual Thrust 动态区间突破与 Parabolic SAR 商品策略开源库 | 海外 | GitHub | 区间突破 / 趋势追踪 | 10/10 | [原文](https://github.com/je-suis-tm/quant-trading) |

## 逐条策略拆解与代码落地指南

### Q01｜RSRS（阻力支撑相对强度）标准化得分 + 252日动量二级闸门择时
- **原标题**：RSRS阻力支撑：高低点择时压回撤
- **来源**：国内 · 微信公众号 · AI量化带你飞（2026-10-02）
- **原文链接**：[http://mp.weixin.qq.com/s?__biz=MzI1NDUzODM4Ng==&mid=2247485473&idx=1&sn=b2b217839d255fee1693c30cf5824a88&chksm=e86c7cfa1cd32e71886f911f47e5012bfd72359fd3a8204340819c5bbd7274db42984b8945bf#rd](http://mp.weixin.qq.com/s?__biz=MzI1NDUzODM4Ng==&mid=2247485473&idx=1&sn=b2b217839d255fee1693c30cf5824a88&chksm=e86c7cfa1cd32e71886f911f47e5012bfd72359fd3a8204340819c5bbd7274db42984b8945bf#rd)
- **策略类型**：量价回归择时 ｜ **可编码度**：**10/10**
- **日线 OHLCV 适配性**：高 — 仅需日线 High/Low/Close；对 518880 黄金 ETF 可直接构建单标的 RSRS 修正标准分并叠加长周期动量>0闸门，过滤弱势反抽。
- **核心亮点**：脱胎于光大证券经典研报并在国内ETF实战社区持续演进的核心择时模型。通过每日对过去N日最高价(High)与最低价(Low)做线性回归得到斜率beta，再滚动标准化为Z-score（可乘以R^2做右偏修正），并引入252日动量>0作为二级闸门，避免在长周期空头中因短线RSRS冲高而误买。
- **交易规则拆解**：
  - **开仓条件**：滚动18日OLS回归 High ~ alpha + beta * Low，计算过去M日(如600日，前期不足可用扩展窗口或缩短至120日)的右偏修正标准分 rsrs_mod = zscore(beta) * R^2；当 rsrs_mod > S（如 0.7）且中长期动量（如120日或252日收益率）> 0 时，收盘发出买入/持有信号（target=1）。
  - **平仓条件**：当 rsrs_mod < -S（如 -0.7）或跌破空仓阈值时，收盘发出清仓信号（target=0）。
  - **核心指标**：18日 High 对 Low 的 OLS 回归斜率 beta 与拟合优度 R^2；滚动窗口 Z-Score 标准化与右偏修正分 (zscore * R^2)；长周期动量闸门 (Close / Close.shift(L) - 1 > 0)
  - **执行周期**：日线（收盘算信号，次日开盘成交）
  - **风控机制**：采用对称双阈值缓冲带 [-S, +S] 减少震荡频繁换手；动量二级闸门防止下跌通道中接飞刀。
- **Python 代码实现切入点**：`利用 NumPy 滚动滑窗计算 cov(L,H)/var(L) 与 corr(L,H)^2：beta[t] = cov(low[t-17:t+1], high[t-17:t+1]) / var(low[t-17:t+1])；rsrs_score[t] = ((beta[t] - mean_M(beta)) / std_M(beta)) * r2[t]；再结合状态机：若 rsrs_score > 0.7 且 mom > 0 置 1，若 rsrs_score < -0.7 置 0，否则维持前日仓位。`
- **局限与回测注意事项**：需注意公众号同行实测指出的 RSRS 拥挤度与样本外衰减风险；标准化窗口 M 若过长（如600日）在518880初期120日预热期内样本不足，需按规则保持空仓或合理选用120日/250日滚动窗口并严禁使用全样本均值导致未来函数。

### Q02｜吊灯止损（Chandelier Exit）ATR 动态追踪趋势离场策略
- **原标题**：读者让我试试吊灯止损，我拿四只ETF回测了十年
- **来源**：国内 · 知乎 · 启四（2026-08-20）
- **原文链接**：[https://zhuanlan.zhihu.com/p/2073880015423419074](https://zhuanlan.zhihu.com/p/2073880015423419074)
- **策略类型**：波动率择时 / 趋势跟踪 ｜ **可编码度**：**10/10**
- **日线 OHLCV 适配性**：高 — 纯日线 High/Low/Close 即可精确计算 True Range、ATR 与 N 日最高价；非常契合黄金 ETF 强趋势长尾且回撤突发剧烈的波动结构。
- **核心亮点**：聚焦趋势交易最核心的‘何时退出’难题，用 Chuck LeBeau 提出的吊灯止损线（Chandelier Exit）对4只国内ETF做十年实测。以持仓期或近N日最高价向下悬挂 k 倍 ATR 作为动态止损线，趋势上行时止损线只升不降，既避免小波动震出车，又能在2026年式急跌初期果断锁利离场。
- **交易规则拆解**：
  - **开仓条件**：收盘价上穿中期趋势线（如 20日/50日均线或前期20日收盘新高）且位于吊灯止损线上方时开仓（target=1），记录入场后的滚动最高价 HH。
  - **平仓条件**：计算吊灯止损线 CE = rolling_max(High, 22) - k * ATR(22)（常用 k=2.5~3.0，持仓期间可取 max(CE_prev, CE_curr) 使其棘轮上移）；一旦 Close < CE 立即收盘平仓（target=0）。
  - **核心指标**：ATR(22)（平均真实波幅）；22日滚动最高价 HH(22)；棘轮式吊灯止损线 Chandelier Exit = HH - k * ATR
  - **执行周期**：日线（收盘确认，次日开盘执行）
  - **风控机制**：内置波动率自适应追踪止损：波动率放大时自动放宽容错空间，暴跌触发ATR倍数线时强制截断尾部回撤。
- **Python 代码实现切入点**：`TR = max(H-L, |H-prev_C|, |L-prev_C|); ATR = TR.rolling(22).mean(); raw_ce = H.rolling(22).max() - 3.0 * ATR; 持仓状态机中维护 trailing_stop = max(trailing_stop, raw_ce[t])，若 close[t] < trailing_stop 则退出至 0。`
- **局限与回测注意事项**：单边震荡市若入场阈值过松易触发‘反复入场-打止损’磨损；需配合温和的入场趋势过滤器（如MA60斜率或新高突破），且止损判断必须严格用当日收盘价而非盘中偷看未来高低点。

### Q03｜唐奇安通道突破 + CHOP 震荡指数过滤 + CCI/ATR 风控策略
- **原标题**：如何利用DeepSeek从零开发MT5自动交易EA？唐奇安通道、CHOP与ATR突破策略实战解析
- **来源**：国内 · 知乎 · 诺德财经研究院（2026-12-22）
- **原文链接**：[https://zhuanlan.zhihu.com/p/2118344525265555594](https://zhuanlan.zhihu.com/p/2118344525265555594)
- **策略类型**：动量突破 ｜ **可编码度**：**9/10**
- **日线 OHLCV 适配性**：高 — 全部指标（Donchian、CHOP、CCI、ATR）仅依赖日线 OHLC，直接解决传统海龟策略在黄金长期横盘期频繁假突破的痛点。
- **核心亮点**：2026年12月最新实战拆解：针对经典唐奇安通道（海龟）在震荡市反复止损的致命伤，引入 Choppiness Index (CHOP) 量化市场处于趋势态还是混沌震荡态，叠加 CCI 确认多头动能并用 ATR 倍数动态止损，同时明确强调以已收盘K线确认信号以杜绝未来函数。
- **交易规则拆解**：
  - **开仓条件**：当日收盘价突破过去20日（不含当日，shift(1)）最高价上轨，同时 CHOP(14) < 50（或低于震荡阈值61.8且处于下行/趋势区）且 CCI(20) > 100 确认动能有效，次日做多（target=1）。
  - **平仓条件**：满足以下任一条件即离场（target=0）：收盘跌破过去10日最低价下轨，或收盘较入场后最高价回撤超过 2.0 * ATR(14)。
  - **核心指标**：Donchian Channel (20日上轨 / 10日下轨，严格前移1日)；Choppiness Index CHOP(14) = 100 * log10(sum(TR,14) / (HH14 - LL14)) / log10(14)；CCI(20) 顺势动能指标；ATR(14) 动态止损基准
  - **执行周期**：日线（严格采用当日已收盘K线计算）
  - **风控机制**：CHOP 震荡闸门大幅降低横盘期假突破次数；10日下轨 + 2x ATR 构成双重退出保护。
- **Python 代码实现切入点**：`donchian_hi = high.shift(1).rolling(20).max(); donchian_lo = low.shift(1).rolling(10).min(); chop = 100 * np.log10(tr.rolling(14).sum() / (high.rolling(14).max() - low.rolling(14).min())) / np.log10(14); tp = (high+low+close)/3; cci = (tp - tp.rolling(20).mean()) / (0.015 * tp.rolling(20).apply(mad)); 入场: close > donchian_hi & chop < 50 & cci > 100。`
- **局限与回测注意事项**：条件叠加过多（Donchian + CHOP + CCI）可能导致12年样本内开仓笔数偏少，应检查成交笔数充分性，避免过度过滤错失早期主升浪；注意 CHOP 分母 HH14 - LL14 需加极小值防除零。

### Q04｜乖离率动量（MA90 偏离变化率）+ RSRS 与单日防追高多维择时
- **原标题**：策略研究 · 多维动量择时：看趋势强弱 · 10-29
- **来源**：国内 · 微信公众号 · 谦挂Quant（2026-10-29）
- **原文链接**：[http://mp.weixin.qq.com/s?__biz=MzY5NjM5OTU1OA==&mid=2247485320&idx=1&sn=61f6f5158afa10c88fedc150968236b9&chksm=f58e80b5569908fe83af9494501663b0582f38881e67a63be3d15a3ab0c98e5463f90719a839#rd](http://mp.weixin.qq.com/s?__biz=MzY5NjM5OTU1OA==&mid=2247485320&idx=1&sn=61f6f5158afa10c88fedc150968236b9&chksm=f58e80b5569908fe83af9494501663b0582f38881e67a63be3d15a3ab0c98e5463f90719a839#rd)
- **策略类型**：多因子择时 ｜ **可编码度**：**9/10**
- **日线 OHLCV 适配性**：高 — 虽原策略含ETF池筛选，但核心择时因子（90日均线乖离率动量、RSRS<-0.43、MA20趋势破位、单日涨幅防追高）均可无缝收敛为 518880 单标的日线择时规则。
- **核心亮点**：来自国内活跃量化研究号‘谦挂Quant’的清晰多维规则拆解。用‘偏离90日均线的乖离率变化速度’替代简单价格动量，衡量趋势加速斜率；同时给出极其明确的四重风控离场/禁买条件，包括 RSRS 跌破 -0.43、跌破 20 日均线以及单日涨幅超阈值防追高过热。
- **交易规则拆解**：
  - **开仓条件**：计算 BIAS90 = (Close - MA90) / MA90 及其 N日（如10日）变化斜率/动量 bias_mom；当 bias_mom > 0、Close > MA20、RSRS_score > -0.43 且当日涨幅 pct_chg <= 过热阈值（如黄金ETF适配2.5%~3.0%，原文A股ETF为4.8%）时买入持有（target=1）。
  - **平仓条件**：触发以下任一风控规则即平仓空仓（target=0）：RSRS_score < -0.43，或 Close < MA20，或单日暴涨触发过热止盈/防追高阈值。
  - **核心指标**：90日均线乖离率 BIAS90 与其10日变化率（乖离率动量）；20日简单移动平均线 MA20；18日 RSRS 标准化评分（阈值 -0.43）；单日涨跌幅过热过滤器
  - **执行周期**：日线（收盘计算，次日开盘调仓）
  - **风控机制**：把‘防追高过热退出’显式写入规则，特别适合防范黄金急涨后的单日冲高回落与见顶踩踏（如2026年1月式加速见顶）。
- **Python 代码实现切入点**：`bias90 = close / close.rolling(90).mean() - 1; bias_mom = bias90 - bias90.shift(10); pct = close.pct_change(); 每日检查离场条件 (rsrs < -0.43) | (close < ma20) | (pct > overhot_cap)，未触发且 bias_mom > 0 时持仓 1。`
- **局限与回测注意事项**：原文4.8%单日涨幅阈值针对高波动权益ETF，落地到黄金ETF（日波幅通常较小）时需按黄金波动率合理缩放或仅用于禁止新开仓，避免在大牛市启动阳线被误洗出局。

### Q05｜三重滤网（3Screen）+ ADX 趋势强度过滤 CTA 策略
- **原标题**：CTA第十五讲 | 用 Codex 辅助做策略开发，拥挤度策略回测
- **来源**：国内 · B站 · 高频交易dragon（2026-12-18）
- **原文链接**：[https://www.bilibili.com/video/BV1CtmozTEVf](https://www.bilibili.com/video/BV1CtmozTEVf)
- **策略类型**：趋势跟随 / 多周期滤网 ｜ **可编码度**：**9/10**
- **日线 OHLCV 适配性**：高 — 在日线 OHLCV 上通过周线/长期EMA（第一重）、日线震荡回踩指标（第二重）与突破/ADX强度确认（第三重）可完整复现，无需分钟数据。
- **核心亮点**：B站近期热门AI+CTA公开课核心框架，系统拆解 3Screen（三重滤网）、ADX（平均趋向指数）趋势强度过滤与高波动动量捕捉三大模块。通过‘大周期定方向 + 小周期找回踩 + 趋势强度确认’三层解耦，避免单周期指标在趋势与震荡切换时失灵。
- **交易规则拆解**：
  - **开仓条件**：第一重滤网（大周期趋势）：周线等效EMA（如65日EMA斜率为正或MACD柱向上）确认多头潮汐；第二重滤网（日线回踩）：短周期震荡指标（如 Force Index(2) < 0 或 RSI(5) < 45）捕捉顺势回调；第三重滤网（触发与强度）：当日收阳突破前日高点且 ADX(14) > 20（+DI > -DI）时入场（target=1）。
  - **平仓条件**：大周期第一重滤网翻空（65日EMA拐头向下），或 -DI 上穿 +DI 伴随收盘跌破10日低点/2x ATR 追踪止损时离场（target=0）。
  - **核心指标**：65日 EMA / MACD 柱斜率（大周期趋势滤网）；Elder Force Index = (Close - prev_Close) * Volume 的2日EMA（量价回踩滤网）；ADX(14) 与 +DI / -DI（趋势强度与方向确认）
  - **执行周期**：日线模拟周+日双周期（仅用历史日线OHLCV）
  - **风控机制**：强力利用成交量（Force Index）与趋势强度（ADX）做三重确认，严格遵循‘顺大势、逆小势’入场原则，显著降低追高回撤。
- **Python 代码实现切入点**：`ema65 = close.ewm(span=65).mean(); trend_up = ema65 > ema65.shift(5); fi2 = ((close - close.shift(1)) * volume).ewm(span=2).mean(); adx, pdi, mdi = calc_adx(high, low, close, 14); 若 trend_up & (fi2.shift(1) < 0) & (close > high.shift(1)) & (adx > 20) & (pdi > mdi) 则开仓 1。`
- **局限与回测注意事项**：三重滤网叠加成交量指标（Force Index）在黄金ETF放量滞涨或缩量阴涨阶段可能错过部分无回踩单边行情；需注意不要使用未来周线收盘数据，必须用滚动日线等效指标计算第一重滤网。

### Q06｜ADX + ATR + 200EMA 三状态市场体制切换策略（Trend / Range / Panic）
- **原标题**：Regime trading bot using ADX, ATR & 200 EMA (TREND / RANGE / PANIC modes)
- **来源**：海外 · X (Twitter) · @RohOnChain（2026-10-30）
- **原文链接**：[https://x.com/i/web/status/2116226213287186930](https://x.com/i/web/status/2116226213287186930)
- **策略类型**：波动率择时 / 体制切换 ｜ **可编码度**：**10/10**
- **日线 OHLCV 适配性**：极高 — 原文已给出全部精确参数（ADX 25/20 迟滞带、20日高低突破、200EMA、2x ATR 追踪止损、布林下轨+RSI<30、ATR 90日90分位恐慌熔断），可直接逐行翻译为 518880 日线 Python 状态机。
- **核心亮点**：X平台高互动量化实战推文（314收藏/2.1万浏览），直击‘单一策略在趋势与震荡市交替出血’的行业痛点。提出带迟滞缓冲带（ADX 20-25维持原态）的三状态体制切换模型：强趋势走突破、弱震荡做超跌回归、极端高波进入恐慌模式停止开新仓。
- **交易规则拆解**：
  - **开仓条件**：先判状态：(1) PANIC：ATR(14) 处于近90日滚动90%分位以上 -> 禁止新开仓并清仓/降险；(2) TREND（ADX>25）：若 Close > EMA(200) 且突破20日最高价则做多（target=1）；(3) RANGE（ADX<20）：若 Close < 布林下轨(20,2) 且 RSI(14) < 30 则抄底做多（target=1）；(4) ADX 位于 [20, 25] 维持前一日体制防止来回切换。
  - **平仓条件**：TREND 模式下采用 2x ATR(14) 追踪止损或跌破 EMA(200) 离场；RANGE 模式下反弹触及布林中轨(MA20)止盈或跌破 2x ATR 止损；进入 PANIC 模式立即离场空仓（或按单标的0/1规则清仓避险）。
  - **核心指标**：ADX(14) 体制判别器（>25趋势 / <20震荡 / 20-25迟滞保持）；ATR(14) 及其90日滚动90%分位（恐慌熔断 + 2x追踪止损）；EMA(200) 长期方向滤网 + 20日高点突破；Bollinger Bands(20,2) + RSI(14)
  - **执行周期**：日线（原推用于高频/加密，日线OHLCV参数结构完全适用；注意200EMA需在预热期不足时写0）
  - **风控机制**：三大硬核风控：ADX 20-25迟滞防抖动、ATR Top 10% 恐慌熔断（避开崩盘极端波动）、单模式连亏3笔冷静期暂停。
- **Python 代码实现切入点**：`状态机遍历每日：atr_q90 = atr.rolling(90).quantile(0.90); 若 atr[t] >= atr_q90[t]: mode='PANIC', target=0; elif adx[t] > 25: mode='TREND'; elif adx[t] < 20: mode='RANGE'; (否则沿用 prev_mode)。TREND 执行 20日突破+2xATR止损，RANGE 执行下轨+RSI<30买、中轨卖。`
- **局限与回测注意事项**：EMA(200) 长于 RULES.md 的120日基础预热期，前200日样本不足时需按规则保持空仓写0（或用EMA120做日线化等价替代并说明）；多模式合并虽逻辑完备，需通过消融实验确认 RANGE 模式在黄金长熊期是否会逆势接飞刀。

### Q07｜Supertrend（ATR 10, Factor 3）趋势闸门 + 3个月动量过滤策略
- **原标题**：Backtested Supertrend with momentum
- **来源**：海外 · Reddit · u/ComprehensiveKey6924 (r/IndiaAlgoTrading)（2026-09-08）
- **原文链接**：[https://www.reddit.com/r/IndiaAlgoTrading/comments/1wanhig/backtested_supertrend_with_momentum/](https://www.reddit.com/r/IndiaAlgoTrading/comments/1wanhig/backtested_supertrend_with_momentum/)
- **策略类型**：动量突破 / 趋势跟随 ｜ **可编码度**：**10/10**
- **日线 OHLCV 适配性**：极高 — Supertrend(10, 3) 与 63日（3个月）收益率纯基于日线 High/Low/Close，将原文截面排序自然退化为黄金 ETF 单标的‘趋势闸门 + 正动量持仓’规则，极其干净。
- **核心亮点**：Reddit 量化社区高赞实证贴（含6年扣费滑点回测及4周样本外模拟实盘跟踪）。直指纯动量策略最大缺陷——资产已见顶翻转下跌时，过去3个月累计涨幅依然看似很高；通过引入 Supertrend(ATR=10, Factor=3) 作为趋势闸门，一旦趋势翻空立即将动量分归零清仓，及时锁定利润。
- **交易规则拆解**：
  - **开仓条件**：同时满足两个条件时收盘做多（target=1）：(1) 3个月（63个交易日）动量 Return_63d = Close / Close.shift(63) - 1 > 0；(2) Supertrend(ATR=10, multiplier=3.0) 处于多头上升态（Close > Supertrend 支撑线）。
  - **平仓条件**：一旦 Supertrend 翻转为下降态（动量分立即归零）或 Return_63d <= 0，收盘立即平仓转空仓（target=0）。
  - **核心指标**：63日（约3个月）价格动量 Return_63d；Supertrend(ATR=10, Factor=3.0) 动态波动率趋势线
  - **执行周期**：日线（原组合月频调仓，单标的ETF可直接日频跟踪 Supertrend 闸门，大幅降低见顶滞后）
  - **风控机制**：Supertrend 基于 ATR 自适应带宽，趋势完好时抗震荡不轻易下车，趋势破坏时第一时间一票否决动量得分。
- **Python 代码实现切入点**：`hl2 = (high + low) / 2; upper = hl2 + 3.0 * atr10; lower = hl2 - 3.0 * atr10; 迭代维护 final_upper / final_lower 与 st_dir (+1/-1)；信号 target = 1 if (st_dir == 1 and close / close.shift(63) - 1 > 0) else 0。`
- **局限与回测注意事项**：作者坦承该思路在高收益伴随较大阶段回撤（组合回测最大回撤37.2%），在黄金窄幅震荡年（如2017-2018、2021-2022）可能因 Supertrend 上下反复翻转而产生多次小额止损磨损。

### Q08｜上升趋势逢低买入（Uptrend Dip-Buying）与次日开盘成交防过拟合框架
- **原标题**：I backtested 100+ retail trading strategies (~700 versions) with real costs and dead companies included. Here is what survived
- **来源**：海外 · Reddit · u/tanweer919 (r/algotrading)（2026-10-10）
- **原文链接**：[https://www.reddit.com/r/algotrading/comments/1x2owmo/i_backtested_100_retail_trading_strategies_700/](https://www.reddit.com/r/algotrading/comments/1x2owmo/i_backtested_100_retail_trading_strategies_700/)
- **策略类型**：均值回归 / 趋势回调 ｜ **可编码度**：**9/10**
- **日线 OHLCV 适配性**：极高 — 原文回测协议就是‘收盘算信号、次日开盘成交、纯多头现金账户、扣真实手续费’，与本项目 RULES.md 100% 同构！
- **核心亮点**：r/algotrading 年度现象级高赞长文（324赞/103评）：作者用 Python 严苛回测了100余种零售量化思路（约700个版本），加入退市标的、双倍交易成本与随机入场基准对比后，绝大部分形态/SMC/消息面策略全部阵亡，最终在日线ETF纯多头中存活下来的核心机制之一是‘上升趋势中的短期逢低买入（并赚取隔夜收益）’。
- **交易规则拆解**：
  - **开仓条件**：大趋势过滤器确认处于上升趋势（如 Close > MA100 或 MA120），且短线出现明确回调/超卖（如连续2-3日收跌、或3日累计跌幅达阈值、或 RSI(3) < 25），当日收盘发出逢低买入信号（target=1），次日开盘成交捕捉修复与隔夜溢价。
  - **平仓条件**：短线反弹修复即离场（如收盘站上5日均线、或 RSI(3) > 65、或达到固定最长持有天数如5-10个交易日），若趋势破坏（收盘显著跌破长均线）强制退出（target=0）。
  - **核心指标**：长期趋势过滤线 MA100 / MA120；短周期回调触发器（RSI(3) 或 2-3日连跌 / 短期回撤幅）；短期均值回归退出线 MA5 + 时间止损
  - **执行周期**：日线（严格收盘出信号、次日开盘成交，保留隔夜持仓收益）
  - **风控机制**：绝大多数时间空仓持现金，只在上升趋势的恐慌短回调中短暂出击；避免在下跌主趋势中抄底，并规避频繁高换手被手续费吞噬。
- **Python 代码实现切入点**：`uptrend = close > close.rolling(120).mean(); dip = (rsi(close, 3) < 25) | ((close < close.shift(1)) & (close.shift(1) < close.shift(2))); 入场: uptrend & dip -> target=1; 退出: (close > close.rolling(5).mean()) | (~uptrend) | (hold_days >= 10) -> target=0。`
- **局限与回测注意事项**：作者特别警示：高胜率（~70%）本身不等于高年化（因大部分时间空仓，单策略年化常低于满仓牛市买入持有），且单日跳空风险无法被常规止损完全拦截；需与买入持有对比风险调整后收益与回撤控制。

### Q09｜黄金专属双动量空仓过滤器（Gold Dual-Momentum Filter）
- **原标题**：Gold Doesn't Always Go Up — So We Built a Filter That Knows When to Sit Out
- **来源**：海外 · Medium (via Google Search) · @Kryptera（2026-01-01）
- **原文链接**：[https://medium.com/@Kryptera/gold-doesnt-always-go-up-so-we-built-a-filter-that-knows-when-to-sit-out-83e92e3d9304](https://medium.com/@Kryptera/gold-doesnt-always-go-up-so-we-built-a-filter-that-knows-when-to-sit-out-83e92e3d9304)
- **策略类型**：绝对动量 / 趋势择时 ｜ **可编码度**：**9/10**
- **日线 OHLCV 适配性**：极高 — 专门为黄金 ETF（GLD）设计的 Python 规则化日线过滤模型，直接针对‘黄金并非永远上涨、如何识别熊市与阴跌期空仓观望’这一核心痛点。
- **核心亮点**：直面2026年黄金大回撤与历史上长达数年的黄金熊市，构建专为黄金设计的双动量空仓过滤器（Dual-Momentum Filter）。通过将长周期绝对动量（如12个月/252日或6个月/120日收益）与中短期趋势动量叠加，在黄金处于主升浪时持续持有，一旦双动量转负则果断空仓离场。
- **交易规则拆解**：
  - **开仓条件**：长周期动量（如 120日或252日收益率）> 0 且中短期动量（如 20日或60日收益率）> 0（或双窗口动量加权得分 > 阈值）时，确认黄金处于正向动量周期，持有仓位（target=1）。
  - **平仓条件**：当长短任一动量条件转负（或双动量综合得分跌破0，可配合月末/周频再平衡以大幅降低换手）时，果断离场空仓观望（target=0）。
  - **核心指标**：长周期绝对动量 ROC(120) / ROC(252)；中期确认动量 ROC(60) 或 ROC(20)；可选低频检查节奏（周末/月末调仓降低摩擦）
  - **执行周期**：日线（收盘计算，支持日频或低频再平衡）
  - **风控机制**：低换手、无复杂参数，核心价值在于躲避黄金长达数年的熊市深水区（如2013-2015及2026年暴跌段），严控账户最大回撤。
- **Python 代码实现切入点**：`mom_long = close / close.shift(120) - 1; mom_mid = close / close.shift(40) - 1; score = 0.5 * mom_long + 0.5 * mom_mid; target = 1 if (mom_long > 0 and mom_mid > 0) else 0（若用252日动量，前252日样本不足按规则写0）。`
- **局限与回测注意事项**：绝对动量属于典型的右侧滞后指标，在V型急跌见顶初期（如2026年1月底急挫）会回吐部分顶部利润，且在无方向宽幅震荡期可能出现两头挨打；需在灵敏度与换手率间保持克制，切忌扫参数过拟合。

### Q10｜Dual Thrust 动态区间突破与 Parabolic SAR 商品策略开源库
- **原标题**：je-suis-tm/quant-trading (Dual Thrust / Parabolic SAR / Heikin-Ashi Python Strategies)
- **来源**：海外 · GitHub · je-suis-tm (11,512 Stars)（2026-06-20）
- **原文链接**：[https://github.com/je-suis-tm/quant-trading](https://github.com/je-suis-tm/quant-trading)
- **策略类型**：区间突破 / 趋势追踪 ｜ **可编码度**：**10/10**
- **日线 OHLCV 适配性**：极高 — 1.15万星开源 Python 策略库，内置 Dual Thrust、Parabolic SAR、Heikin-Ashi 等经典商品/CTA策略完整代码，全部仅需日线 OHLC 即可改写为次日开盘执行的黄金 ETF 策略。
- **核心亮点**：GitHub 标杆级 Python 量化交易开源项目（11,512 Stars，2026年持续活跃更新），涵盖 Dual Thrust、Parabolic SAR、Heikin-Ashi、London Breakout 等十余种经典策略源码。其中 Dual Thrust 是商品期货与黄金趋势突破的王牌框架，通过前 N 日高低收盘价构造非对称波动区间，识别有效动能突破。
- **交易规则拆解**：
  - **开仓条件**：计算过去 N 日（如 4~10日，不含当日）四个极值：HH=max(High), HC=max(Close), LC=min(Close), LL=min(Low)，定义波动区间 Range = max(HH - LC, HC - LL)；日线收盘化改造：上轨 BuyLine = Open + K1 * Range（K1常用0.5~0.7），当当日收盘 Close > BuyLine（可叠加 Parabolic SAR 多头方向或 Heikin-Ashi 阳线确认）时发出做多信号（target=1）。
  - **平仓条件**：下轨 SellLine = Open - K2 * Range（K2常用0.5~0.7），当当日收盘 Close < SellLine，或 Parabolic SAR 翻转为上方空头点位时离场空仓（target=0）。
  - **核心指标**：Dual Thrust Range = max(HH - LC, HC - LL)；非对称上下轨 BuyLine = Open + K1*Range, SellLine = Open - K2*Range；可选趋势平滑/止损：Parabolic SAR 或 Heikin-Ashi 连续阴线退出
  - **执行周期**：日线（使用当日收盘相对开盘的波动突破确认，次日开盘成交）
  - **风控机制**：非对称系数（如多头趋势中 K1 < K2）可实现‘易进难出’顺大势持仓，有效减少黄金震荡回踩被洗出局。
- **Python 代码实现切入点**：`hh = high.shift(1).rolling(N).max(); hc = close.shift(1).rolling(N).max(); lc = close.shift(1).rolling(N).min(); ll = low.shift(1).rolling(N).min(); rng = np.maximum(hh - lc, hc - ll); buy_trig = open_ + k1 * rng; sell_trig = open_ - k2 * rng; 状态机：close > buy_trig -> 1；close < sell_trig -> 0；否则保持前日仓位。`
- **局限与回测注意事项**：传统 Dual Thrust 多用于日内即时突破，改为日线收盘信号+次日开盘成交时会损失触发日当天的部分涨幅并承担隔夜跳空风险，因此建议适当拉长 N（如 5~10 日）或结合 Parabolic SAR 作为持仓保护以提升盈亏比。
