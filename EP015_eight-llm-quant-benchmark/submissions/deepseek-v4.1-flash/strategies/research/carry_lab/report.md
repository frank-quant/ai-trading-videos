# carry-lab 研究报告：资金费率 / 基差 / 市场状态（EP013）

**范围**：仅用 `data_dev/binance/futures` 的 20 币开发数据（2021-01-01~2025-06-29），1d/4h OHLCV、1h mark、8h funding；未联网、未读取其他目录、未运行 docker/freqtrade。全部信号只用到 bar t 收盘及之前；t 收盘出信号、t+1 开盘调仓（open-to-open）；费用单侧 0.06%。
**口径**：`train=[2021-01-01,2024-07-01)`，`valid=[2024-07-01,2025-06-30)`；除注明外，Sharpe/年化收益/MDD/换手均来自 `common.evaluate`（日频、√365、含 funding）。主口径 funding=`common.funding_at_bars`（F：事件 `(t-step,t]`）；另报 H（持仓期实际：事件 `(t,t+step]`）、无 funding（noFund）、费用前（prefee=零交易费但含 funding）。年化换手 TO=年 `Σ|Δw|`（倍资金/年），6bp 费用拖累≈TO×0.06%/年。

## 一、结论摘要（给 lead）

1. **资金费率因子有效且正交**：做多低费率、做空高费率（`-rank(FUND)`）的横截面 IC 在所有期限与子区间为正（IC1≈0.027~0.037，t≈4.3~6.0；IC14≈0.05~0.06，t≈8~9），与动量 rank 相关约 -0.08~0.02。但**单独用 carry 不稳**：收益集中在 2021（F13 年度 Sharpe 3.64，2022/2024H1 为负），且 train 期约 22% 来自 funding、78% 来自低费率币的价格溢价。**结论：carry 应作袖子/打分项，不做单策略。**
2. **carry×momentum 是最大增量**：两类因子正交、IC 均为正；单分数 tilt `rank(MOM) - λ·rank(FUND)` 与双袖组合（carry 袖 + 动量袖）均显著优于纯动量/纯 carry。单相位最优 F4/F5/F7 valid Sharpe 3.72~3.85、train 1.66~1.98，但含相位运气（见第 6 节）。
3. **调仓相位风险必须处理**：同一单相位配置换一个星期几，结果大幅变化。纯动量 m14 默认相位 train/valid 1.25/2.85，7 个相位平均仅 0.63/1.13（train 范围 -0.04~1.42、valid 0.07~1.79）；blend 相位平均 1.17~1.62/1.51~1.93。**相位平滑**（每日目标权重取过去 N 日尾随均值，等价 N 个错相位虚拟子组合）可消除相位依赖，并显著降低回撤/换手：S1 train/valid=1.64/2.40、S3=1.53/2.87、S4=1.61/2.81，六个子区间全正。
4. **市场状态过滤**：`g=min(1[BTC>MA200]取1否则0.3, clip(0.6/σ_BTC20,0.5,1))` 是稳健防守（提升动量/blend 的 train，降 MDD 与换手，valid 基本不降）；对纯 carry 会伤 valid。**不推荐**：全市场 funding>80% 年化时降仓（train 平均 -0.50，明显过拟合）、下跌时只砍空头（valid +0.47 但 train -0.15 且 MDD 变差）、基差/ mark 因子（见第 5 节）。
5. **推荐落地**：简单全仓选 **T20**（tilt L20v/k7/λ1.5/n5，3 日尾随平滑，无 regime；原权重 gross≈0.98，train/valid 1.82/2.42）；要更高 valid Sharpe 且能做每日目标权重微调选 **S3**（tilt L14v/k5/λ0.75/R7，7 日平滑+g）；要最低换手/双因子分散选 **S1**（carry 3d n8 与 mom14 n4 各半，14 日平滑+g）。若只能每 R 日调仓一次、不能平滑：**F10**（每 3 日调仓，三相位 train 1.44~2.09 / valid 1.96~2.74，最不依赖相位）。

## 二、因子与规则定义（全部 t 收盘可知）

- 宇宙 U=固定 20 币；`rank(·)`=当行横截面百分位（0..1，高=好）；`r1d=close.pct_change()`。
- `MOM_L = close_t/close_{t-L}-1`（L=14/20 天）；`MOM_L^v = MOM_L / std_{20d}(r1d)`（波动调整）。
- `FUND_k = 过去 k 天已发生 8h funding 的均值`（k=1/3/5/7；按事件时刻对齐，日线特征=过去 k 日事件和/k；实际实现可保守用 F 面板，见第 6 节）。rank 化后极值（如 SOL 2022-11 的 1h/2h/4h 负费率）只占一档。
- **TILT(L,k,λ,n,R)**：`score=rank(MOM_L^v)-λ·rank(FUND_k)`；做多最高 n 个、做空最低 n 个，等权 ±0.5/n（单边 0.5、总 gross 1.0）。
- **CARRY(k,n,R)**：`score=-rank(FUND_k)`；多空各 n 个，±0.5/n。
- **MOM(L,n,R)**：`score=rank(MOM_L)`；±0.5/n。**BLEND(α)**：`w=α·w_CARRY(3,n_c; R7)+(1-α)·w_MOM(14,4; R14)`。
- **regime g_t**（只作用在目标权重上，多空同乘；`MA200` 预热期取 1）：
  `g_trend=1 if BTC_close_t>MA200_t else 0.3`；`g_vol=clip(0.6/(std_{20d}(r_BTC)·√365), 0.5, 1.0)`；`g_t=min(g_trend,g_vol)`。表中 `g` 即此式；`g3` 额外加 `BTC 距 180 日高点回撤≤-30% → 0.3`（F7）。
- **相位平滑**（表中 "平滑N"）：每日算原始目标 `w_raw[t]`（含 g_t 缩放），实际目标 `w[t]=(1/N)Σ_{j=0}^{N-1}w_raw[t-j]`，逐日调仓到 w[t]（次日开盘）。等价于把资金均分给 N 个相位错开的虚拟子组合。**已验证**：对 tilt/纯因子与“逐日原始目标 N 日滚动均值”完全一致（误差≤1e-16；blend 仅前 4 个预热日有边界差）；S1 用 carry 平滑 7 日、mom 平滑 14 日再按 α 合成。
- **单相位**（F*）：每 R 日在 bar 序号 `R-1 mod R` 调仓一次（carry R=7、mom R=14；blend 两袖各自调仓取并集），信号持有到下一调仓日。单相位数值含“默认相位”运气，供对照。
- 仓位从次日开盘起算、权重为资金占比；权重为 0 的预热期不计收益。表列 `gross` 为全期平均 `Σ|w|`；**AR/MDD/TO 随 gross 缩放，Sharpe 基本不变**（归一化到 gross=1 的 S1/S3/T20g：valid 2.65/2.75/2.37，AR 69%/67%/55%，MDD -10%/-6%/-6%，TO 56/59/74；见 `gross_normalized_check.csv`）。

## 三、主推配置（10 组，train/valid 及全部分年均为 common.evaluate、含 funding）

| ID | 规则（周期均为 1d；详见第二节） | gross | tr Sh | va Sh | tr AR | va AR | MDD tr/va | TO/yr | prefee tr/va | 年正/6 |
|---|---|---|---|---|---|---|---|---|---|---|
| **T20** | TILT(20,7,1.5,5,R3)+平滑3，无 regime | 0.98 | **1.82** | **2.42** | 51% | 56% | -19%/-6% | 71.4 | 2.00/2.65 | 6/6 |
| **S3** | TILT(14,5,0.75,5,R7)+平滑7，g | 0.66 | 1.53 | **2.87** | 28% | 59% | -14%/-6% | 37.8 | 1.66/3.03 | 6/6 |
| **S4** | TILT(14,5,1.5,5,R10)+平滑10，g | 0.64 | 1.61 | 2.81 | 27% | 46% | -11%/-6% | 27.6 | 1.71/2.95 | 6/6 |
| **S1** | BLEND(α=.5; CARRY 3d n8 + MOM 14d n4)+平滑14，g | 0.42 | 1.64 | 2.40 | 20% | 29% | -10%/-6% | **22.9** | 1.76/2.54 | 6/6 |
| T20g | T20 同式 + 平滑3，g | 0.68 | 1.93 | 2.22 | 38% | 44% | -18%/-5% | 53.5 | 2.10/2.44 | 6/6 |
| T14 | TILT(14,5,1.0,5,R3)+平滑3，无 regime | 0.98 | 1.72 | 2.27 | 48% | 54% | -19%/-9% | 86.3 | 1.93/2.55 | 6/6 |
| F4 | BLEND(α=.5; CARRY 3d n6 + MOM 14d n4)，单相位，g | 0.55 | **1.98** | **3.72** | 37% | 63% | -17%/-5% | 26.9 | 2.07/3.87 | 6/6 |
| F8 | TILT(14,5,1.5,5,R10)，单相位，无 regime | 0.98 | 1.73 | 3.33 | 46% | 92% | -17%/-8% | 37.3 | 1.82/3.45 | 6/6 |
| F10 | TILT(20,7,1.5,5,R3)，单相位，无 regime | 0.99 | 2.09 | 2.10 | 64% | 52% | -16%/-9% | 71.5 | 2.26/2.32 | 6/6 |
| F13 | CARRY(3,6,R7)，单相位，无 regime（分散/对照） | 0.98 | 1.55 | 1.71 | 44% | 35% | -19%/-7% | 45.9 | 1.66/1.88 | 4/6 |

参考（未进主表）：**F2** BLEND(c3n6,m14)单相位 1.86/3.61；**F5** BLEND(α=.6;c3n8,m14)+g 1.66/3.76；**F7** BLEND(c3n8,m14)+g3 1.70/**3.85**（valid 最高但含 g3/相位/多重检验，属上界）；**S2** 1.75/2.26；**S5** TILT(14,5,1.5,5,R10)+平滑10 1.44/2.81（无 regime）；**S8** BLEND(c3n8,m14)平滑无 regime 1.30/2.39；**F12** 纯 MOM(14,4,R14) 单相位 1.25/2.85；**F14** 纯 CARRY(1,10,R7) 0.76/2.47。完整表见 `report_main_configs.csv`。

## 四、分年度 Sharpe（train: 2021~2024H1；valid: 2024H2~2025H1；2022-24H1 为合并中段）

| ID | 2021 | 2022 | 2023 | 2024H1 | 2024H2 | 2025H1 | 2022-24H1 |
|---|---|---|---|---|---|---|---|
| T20 | 3.36 | 0.54 | 0.90 | 1.06 | 3.32 | 1.22 | 0.77 |
| S3 | 2.80 | **1.20** | 0.46 | 0.75 | 3.42 | 2.18 | 0.64 |
| S4 | 3.10 | 0.74 | 0.52 | 0.57 | 3.19 | 2.37 | 0.54 |
| S1 | 3.15 | 0.47 | 0.72 | 0.65 | 2.62 | 2.15 | 0.60 |
| T20g | 3.71 | 0.54 | 0.69 | 1.01 | 3.03 | 1.17 | 0.69 |
| T14 | 3.02 | 1.28 | 0.29 | 1.07 | 3.31 | 0.83 | 0.85 |
| F4 | 3.88 | 0.43 | 0.95 | 0.10 | 3.96 | 3.47 | 0.56 |
| F8 | 3.16 | 0.66 | 0.77 | 1.00 | 3.62 | 3.06 | 0.77 |
| F10 | 3.47 | 1.00 | 1.27 | 1.53 | 3.03 | 0.77 | **1.21** |
| F13 | 3.64 | -0.35 | 0.42 | -0.29 | 1.64 | 1.90 | -0.06 |

要点：T20/F10 的中段（2022-2024H1）全市场最均衡；S3 的 2022 好但 2023 弱；S1/S4 中段一般、依赖 2024H2-2025H1；F13 纯 carry 2022/2024H1 为负，仅作袖子。**2021 对所有策略都最好**（费率/动量离散度大），2022-2024H1 是压力测试；独立评测若落在类似中段，T20/S3/T14 更稳。

## 五、负结果与不采用的方向（基差 / mark / carry 变体）

- mark 与 close 对齐后 `corr(mark_ret, close_ret)=1.0000、β=0.9995`；`mark_mom14` 等价于 close 动量（1.27/2.83），**mark 自身动量无独立信息**。
- 日线 `basis=mark_close/close-1`（均值 0.14bp、std 3.8bp）横截面反转 IC 很弱（1 日 t≈1.3）；最优 1d basis 配置 `basis1,s+1,R7,n5` train **-0.63**/valid 2.75（仅 2024H2-2025H1 有效，过拟合）；4h basis 反转 IC t≈6.2 但每 4h 调仓 TO≈2744、train/valid Sharpe **-9.78/-10.93**。
- carry 的变化率（fchange）、极值（fmax/fmin）、波动（fstd）与剔极值（trim）变体均未跑赢水平因子：`carry_var` 最优按 train/valid 平均仅 1.09（fmin_7：1.44/0.73，2025H1=-1.13），`carry_trim` 最优 1.23（1.54/0.91）；只有水平 `-rank(FUND_k)` 稳定（`carry_pure_1d.csv`）。因此“动量为负+极端负费率挤空”仅通过 tilt 的多头端（λ 使极低费率入选）实现，未单列条件规则。
- **结论：基差/ mark 不建议纳入最终策略**（数据见 `basis_1d.csv`、`basis_4h.csv`）。

## 六、稳健性 / 过拟合评估

**1) 调仓相位（最大风险）**：单相位每 R 日调仓的星期几是隐藏超参。`robust_rebal_phase.csv`：BL_c3n6 7 相位 train 0.68~1.86 / valid 0.27~3.61（均值 1.32/1.78）；BL_c3n8 train 0.50~1.60 / valid 0.48~3.79（均值 1.17/1.93）；F8(R10) train 0.48~1.73 / valid 0.50~3.33（均值 1.20/2.16）；F9(R7) 均值 1.18/2.27；纯 MOM(14,R14) 均值 0.63/1.13。相位平滑版本无此问题；若不平滑，**R=3 最稳**：T20 的 3 个相位 train 2.09/1.44/1.61、valid 2.10/2.74/1.96（均值 1.71/2.27），F10 年度全正。
**2) 参数邻域**：blend α∈[0.4,0.6] 全程平滑（c3n6 1.77~1.90/3.50~3.61；c3n8 1.42~1.47/3.63~3.79；c2n6 1.91~2.11/3.03~3.24）；carry k=1/2/3/5/7/10 全部正 IC；tilt 在 R=7 附近 λ0.5~2.0、tilt 在 R=10 附近 λ1.0~1.5 稳定；状态过滤器 96 组邻域的中位 train/valid（BL_c3n6 trend_vol 1.99/3.61、BL_c3n8 1.65/3.77、F8 1.73/3.34）与最优点接近；MA∈[150,250]、g∈[0.2,0.4]、tv∈[0.5,0.7] 无悬崖（`robust_overlay_summary.csv`）。
**3) 费用敏感（valid Sharpe）**：10bp/15bp/25bp 每侧：S1 2.30/2.18/1.93；S3 2.77/2.63/2.36；T20 2.27/2.08/1.70；F4 3.63/3.50/3.26；F8 3.24/3.14/2.94；F10 1.96/1.78/1.43；F13 1.60/1.45/1.17。低换手 S1/S4/F4 对成本最不敏感，T20/T14 在 25bp 仍可接受。
**4) funding 口径与增益**：F vs H 的 Sharpe 差 ≤0.04（S1 1.63/2.39、S3 1.52/2.87、F13 1.51/1.69）；**noFund** Sharpe：S3 1.31/2.75、T20 1.44/2.19、S1 1.41/2.28、F4 1.79/3.60、F13 1.19/1.48、F12 1.24/2.83 → funding 贡献对 carry/tilt 明显、对纯动量可忽略。**信号再用更保守的 T-1 funding 面板**：S3 1.54/2.67、S1 1.48/2.40、T20 1.64/2.49、T20g 1.73/2.14、S4 1.50/2.61 → 结论不变。
**5) 收益归因 / 多空 / beta**（累计、F 口径、按 gross=原权重）：T20 train 多头价 +2.01、空头价 -0.64、funding +0.33、费用 -0.15；valid +0.43/+0.03/+0.04/-0.04。S3 train +1.51/-0.64/fund +0.14/cost -0.08；valid +0.29/+0.19/+0.02/-0.03。F13 train +1.79/-0.62/fund +0.33/cost -0.09。纯动量 F12 funding 仅 +0.01。→ **价格 alpha 主要来自多头低费率/强动量腿；空头腿在 train 略亏、valid 转正；funding 净收入主要来自空头高费率腿（F13 short_fund +0.355 vs long_fund -0.026），约占 T20 train 毛收益 19%、valid 8%**。所有主配置对 EW/BTC 的 beta 为 -0.03~+0.01、R²≈0，**不是市场方向收益**；预热后多空每日均有持仓（S1 平均多/空 gross 0.21/0.21，S3 0.33/0.33，T20 0.49/0.49，F8 0.49/0.49）。
**6) 抽样不确定性 / 探索次数**：valid 仅 364 天，Sharpe 标准误≈1.0；14 天 block bootstrap 95% CI：S1 full [0.85,2.69]、valid [0.56,4.07]；S3 full [0.89,2.67]、valid [1.11,4.55]；T20 train [0.73,2.72]、valid [0.45,3.89]；F4 valid [2.08,5.29]；F10 valid [0.23,3.63]；F13 valid [0.40,3.18]。本研究共约 **1.1 万条向量化评估**（动量 1296、carry 570、组合 6248、基差 928、状态 594、状态邻域 1110、相位/细节 ~250；见 `report_exploration_counts.csv`），**非 hyperopt 预算**；lead 做 DSR/自查时应把该探索计入多重检验。单相位 3.7~3.85 的 valid Sharpe 应视为上界；稳健可复现预期取相位平滑的 2.2~2.9，且真实 holdout 大概率更低。
**7) 不推荐 / 过拟合陷阱**：① `fund_mean>80%` 降仓：跨 9 基线 train 平均 -0.50、valid +0.11 → 牺牲 train 换 valid，2021 被砍，过拟合；② `BTC<MA200 时只砍空头`（g_low=0.3/0.5）：valid 平均 +0.47/+0.46，但 train 平均 -0.15/-0.06、train MDD 多例变差，且机制上在真熊市会砍掉对冲/盈利腿；③ `trend_vol` 用于纯 carry（B7 1.71→1.55、B9 1.67→1.07）→ 只对含动量的组合用；④ EP004 loss 只在 train>valid 时罚落差，**train≪valid 不罚**，会偏向 2024H2-2025H1 的极端配置（如 mom60 R10 train -0.35/valid 1.95）；推荐以 train 一致性、分年、相位稳健为先。
**8) 数据异常**：SOL 在 2022-11-09~18 有 1h/2h/4h funding（含 -2%/次），`load_funding` 有 NaN 行；我们按非 NaN 事件加总、特征用滚动和/rank，rank 限制极值影响；真实 funding 成本按实际事件计入。建议 Freqtrade 回测时核对 SOL 该段资金费是否与本地一致。

## 七、推荐与移植（给 lead）

- **首选 T20**：`score=rank(MOM20v)-1.5·rank(FUND7)`；每日收盘算原始目标（多前5/空后5，±10%），做 **3 日尾随平均** 得目标权重，次日开盘按目标调仓（每日微调）；无 regime。全仓（avg gross 0.98）、TO 71、6bp 下费用拖累 4.3%/年；如担心换手，用 T20g（加 g，TO 53.5、valid 2.22、MDD 更低）。
- **首选（可接受目标权重日频调仓）S3**：`score=rank(MOM14v)-0.75·rank(FUND5)`；多5/空5，±10%；原始目标乘 g_t 后做 7 日尾随平均。平均 gross 0.66（未满仓）；可按日归一化到 gross=1（valid 2.75、AR 67%、MDD -6.4%、TO 59）。
- **最稳/最低换手 S1**：两袖 `w=0.5·CARRY(3d,n8;R7)+0.5·MOM(14d,n4;R14)`；每袖原始目标×g_t，carry 7 日、mom 14 日尾随平均后合成；gross≈0.42（更保守）；归一化后 valid 2.65、TO 56。
- **最简单（不做平滑/不做每日微调）**：F10/F4/F8 单相位；其中 **F10（每3日调仓）** 相位最稳；F4/F8 的 3.7+ valid 需打相位与多重检验折扣。**纯 carry（F13）只建议做小权重袖子**（附加于动量组合，资金费贡献+分散），不建议单独交卷。
- Freqtrade 实现注意：① 周期 1d（1h/4h 只用于收盘对齐；4h 按日调仓结果与 1d 一致，每 4h 调仓被费用杀死）；② 每日收盘出信号、次日开盘成交（`entry_lag=1`）；③ 1x、`fee=0.0006`、20 币固定、gross≤1；④ 多空必须都成交：T20/S1/S3 权重每日多空各半，满足；⑤ 尾部/仓位按目标权重管理（`custom_stake_amount`/`adjust_trade_position` 或等价实现）；若只能开平仓不能调仓，改单相位 F10/F4/F8；⑥ 资金费特征用“截至当前收盘已发生事件”的滚动和（保守可用 T-1 面板）；实际 funding 由 Freqtrade 期货回测自动计入，务必用其回测核对本地数字（本地仅做因子上筛，stake 分配与再平衡实现会改变 AR/TO/MDD，Sharpe 排序更可信）。
- 可复现：核心脚本 `carry_lib.py`、`00_inspect.py`、`01_baseline.py`、`02_carry.py`、`03_attrib.py`、`03b_ic_beta.py`、`04_combo.py`、`05_basis.py`、`06_regime.py`、`07_finalists.py`、`08_robust.py`、`09_stagger.py`、`10_stagger_detail.py`、`11_phase_extra.py`、`12_short_r3.py`、`13_short_detail.py`、`14_feature_lag.py`、`15_report_tables.py`、`16_export_weights.py`、`17_gross_normalized.py`（均在本目录，按编号运行可复现）。
- 关键结果 CSV：`report_main_configs.csv`、`report_yearly_sharpe.csv`、`report_fee_sensitivity.csv`、`report_exploration_counts.csv`、`feature_lag_sensitivity.csv`、`factor_ic_multi_1d.csv`、`factor_rank_corr_1d.csv`、`carry_pure_1d.csv`、`combo_blend_1d.csv`、`combo_tilt_1d.csv`、`basis_1d.csv`/`basis_4h.csv`、`regime_1d.csv`/`regime_filter_summary.csv`、`robust_overlay_summary.csv`、`robust_overlay_grid.csv`、`robust_rebal_phase.csv`、`phase_extra_1d.csv`、`short_r3_1d.csv`、`finalists_1d.csv`、`stagger_detail_1d.csv`、`short_detail_1d.csv`、`gross_normalized_check.csv`、`strategy_beta_1d.csv`。目标权重（正=多、负=空，资金占比，行=日期）：`weights_T20_smooth3_none.csv`、`weights_T20_smooth3_trend_vol.csv`、`weights_S3_tilt_k5_l0.75_r7_trendvol.csv`、`weights_S1_blend_c3n8_a0.5_trendvol.csv`、`weights_S4_tilt_k5_l1.5_r10_trendvol.csv`、`weights_S1_blend_c3n8_a0.5_trendvol_gross1.csv`、`weights_S3_tilt_k5_l0.75_r7_trendvol_gross1.csv`、`weights_S4_tilt_k5_l1.5_r10_trendvol_gross1.csv`、`weights_F4_blend_m14_c3n6_a0.5_trendvol.csv`、`weights_F8_tilt_L14v_k5_l1.5_r10n5.csv`、`weights_F10_tilt_L20v_k7_l1.5_r3n5.csv`、`weights_F13_carry_k3r7n6.csv`。
