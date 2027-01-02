# 最佳叠加规则规格（可精确移植）｜overlay-lab

> 口径：4h、20 个 USDT 永续、1x 逐仓、每侧 0.06% 手续费、含 funding；初始资金 10000。
> 评估：`strategies/research/engine.py`（lead 引擎，事件驱动；EP004 已实现日频 Sharpe 为 loss 口径，另报逐 bar 盯市权益 `eqSh/AR/MDD`）。
> 信号因果：bar t 收盘算 rank[t] → 信号 t → open[t+1] 成交；BTC regime 只用已收盘日线（严格定义见 §2）。
> 本文所有 engine 数字的复现脚本：`run_engine_core.py / run_engine_grid.py / run_f2_robust.py / run_final_robust.py`；信号与汇总在 `engine_overlay.py`。

## 0. 推荐组合（先看结论）

| 版本 | 结构 | target_gross | 关键参数 | EP004 train/valid | loss | eqSh train/valid | AR train/valid | MDD train/valid | TO/yr | n_train/n_valid |
|---|---|---|---:|---|---:|---:|---|---:|---:|---:|
| **A（主推，稳健）** | 单相位每 bar hyst + regime(a) | 0.50 | N=3,M=5; MA150,C3; f=0.2 | **1.15 / 1.70** | -1.70 | 1.34 / 2.62 | 31.5% / 66.1% | -16.4% / -6.3% | 56.3 | 1583 / 534 |
| A'（同 A，f=0.3） | 单相位每 bar hyst + regime(a) | 0.50 | f=0.3 | 1.14 / 1.67 | -1.67 | 1.34 / 2.57 | 31.5% / 64.7% | -17.3% / -6.3% | 59.4 | 1583 / 534 |
| **B（保留两相位周期架构）** | 两相位 12h hyst + regime(a) | 0.90 | reb=12h; f=0.2 | 1.04 / 1.89 | -1.89 | 1.34 / 2.84 | 56.2% / 135.8% | -36.2% / -9.9% | 77.0 | 1209 / 386 |
| B'（同 B，低杠杆/无现金缺口） | 两相位 12h hyst + regime(a) | 0.50 | reb=12h; f=0.2 | 1.09 / 1.78 | -1.78 | 1.26 / 2.69 | 30.2% / 72.9% | -22.4% / -6.8% | 42.3 | 1209 / 386 |
| C（EP004 valid 最大） | 两相位 24h hyst + regime(a) | 0.90 | reb=24h; f=0.2 | 0.78 / 2.06 | -2.06 | 1.14 / 2.86 | 44.4% / 129.1% | -30.0% / -8.5% | 62.3 | 997 / 319 |
| （c）清仓+按系数重建 | 单相位每 bar hyst + regime(c) | 0.50 | reset; f=0.2 | 1.11 / 1.59 | -1.59 | 1.30 / 2.47 | 30.3% / 61.5% | -17.6% / -6.5% | 59.0 | 1671 / 577 |

推荐：**A（f=0.2 或 0.3，g0.5）**为默认；若必须沿用当前"先平后开"两相位周期框架，选 **B（g0.5 更干净，g0.9 收益更高但 train MDD -36%）**；只有在明确以 EP004 valid 为目标时才选 C（2023 EP004 仅 0.03，train 0.78，稳健性弱于 A/B）。
主推 A 的逐年 EP004 Sharpe：2021 **1.78** / 2022 **1.52** / 2023 **0.76** / 2024H1 **0.78** / 2024H2 **2.22** / 2025H1 **0.88**（全部为正；对应 eqSh 2.07/1.23/1.07/0.79/3.67/0.78）。

## 1. 信号（基线不变）

- 每根 4h bar 收盘计算 20 币分数：`score_t = (close_t / close_{t-84} - 1) / rolling_std(close.pct_change(), 120)_t`（L=84 bars=14d；vol=120 bars=20d；skip=0）。
- 每 bar 横截面百分位排名：`rank_t = score_t.rank(axis=1, pct=True)`，1=最强。前 120 根 bar 无有效分数（首根有效 rank 在 index 120，2021-01-21 00:00）。
- 排名并列：pandas 平均百分位；边界用严格不等（见 §3），实盘/FT 可在同分时按 20 币白名单顺序或原始 score 破平。

## 2. BTC regime（risk-off）精确定义（对齐 `E.btc_regime("4h", ma=150, confirm=3)`）

- 用 **1d BTC/USDT:USDT 收盘**（`load_panel("1d","close")["BTC"]`）计算 `MA150_d = rolling_mean(close_d, 150)`。
- `raw_d = 1[close_d < MA150_d]`；`conf_d = 1[raw_d + raw_{d-1} + raw_{d-2} == 3]`（连续 3 个交易日收盘低于各自 MA150）。
- 对 4h bar 时间戳 t：令 `D = t.floor("D")`，则 `risk_off[t] = conf_{D-1}`。即 day D 的所有 4h bar 统一使用截至 D-1 的日线状态；D-1 收盘在 D 00:00 已可知，严格因果。
  - 注：D 日 20:00 bar 的收盘是 D+1 00:00，此时 D 日线也已收盘；本规格仍保守使用 D-1，与 lead 的 `E.btc_regime` 完全一致。若要用 D 日线，必须仅在 20:00 bar 生效，属另一个变体。
- 首次有效 conf：MA150 需 150 个日线，即 2021-05-30 后；此前 risk_off=False（不降仓）。
- 本规则在 4h 全样本上 risk-off 占比约 38%（2021 540 bars、2022 2112、2023 372、2024H1 24、2024H2 432、2025H1 288）。

### 2.1 Regime 动作（推荐 (a)：只缩新开仓；不改旧仓、不改退出）

- 基础目标总敞口 `target_gross`（A 用 0.50；B 用 0.90）。每笔新仓 stake = `target_gross_eff * equity_now / 6`；`max_slots=6`（3 多 + 3 空）；`target_gross_eff = target_gross * (off_factor if risk_off[signal_bar] else 1)`。
- **off_factor = 0.2（默认）或 0.3**；只在 risk-off 期间的**新开仓**生效；旧仓保持原 stake 直到按 hyst 规则退出；退出/补位数量不受 regime 影响。
- 对应 FT：`custom_stake_amount` 在 risk-off 状态（取当前已收盘日线判定）把目标 stake × off_factor；`target_gross` 由 config 固定。无需 position_adjustment、无需强平。
- 等价 engine 写法：`gross_series[open u] = target_gross * (off_factor if risk_off[u-1] else 1)`；`E.simulate_ft(..., gross_series=gross_series)`。
- 备选 (c) 清仓+按系数重建：在 risk-off 切换 bar 发全部 exit 并跳过当 bar 开仓；下一 bar 起按 `off_factor` 重建（`E.make_hyst_signals(..., regime_off=off, regime_reset=True)` + `gross_series`）。实测 A 的 (c) 1.11/1.59，略低于 (a) 1.15/1.70。
- 备选 (d) 减槽：risk-off 时每侧只保留 1 个槽（`off_slots_long=off_slots_short=1`），总敞口≈2/6×target_gross；A 的 (d) 1.11/1.61。
- 备选 (b) 只平不开：risk-off 只禁新开仓，旧仓按 hyst 自然退出；A 的 (b) 1.04/1.62、eqSh 1.26/2.56；train 低于 (a)。
- 不推荐：risk-off 期间把 20:00 bar 当日线 D 状态用于所有 bar（前视风险）；单相位 target_gross=0.9（见 §5）。

## 3. 持仓状态机（hyst）与调仓时点

### 3.1 单相位（每 bar 决策 → open[t+1] 成交；主推 A）

每根 bar t 收盘（持有集合 `H_L,H_S` 为 bar t 期间实际仓位）：

```
r = rank[t];  H_L, H_S = 当前多头/空头（由之前信号在 open[t] 已成交）
keep_L = {j in H_L : r[j] > 1 - M/20}          # M=5 → r > 0.75；M=N 时退化为 top3
keep_S = {j in H_S : r[j] <= M/20}             # M=5 → r <= 0.25
# 槽位上限（每侧 N=3，硬上限，禁止累积）
if len(keep_L) > N: 只保留 r 最高的 N 个；其余退出
if len(keep_S) > N: 只保留 r 最低的 N 个；其余退出
occupied = H_L ∪ H_S                            # 含本 bar 将退出者，避免同 bar 反手
slots_L = N - len(keep_L); slots_S = N - len(keep_S)
cand_L = {j not in occupied : r[j] > 1 - N/20}  # r > 0.85；按 r 降序
cand_S = {j not in occupied : r[j] <= N/20}     # r <= 0.15；按 r 升序
new_L = cand_L[:slots_L]; new_S = cand_S[:slots_S]
emit exit_long  at t for H_L \ keep_L；emit exit_short at t for H_S \ keep_S
emit enter_long at t for new_L；emit enter_short at t for new_S
H_L = keep_L ∪ new_L；H_S = keep_S ∪ new_S（用于下一 bar）
```

- 执行：open[t+1] 先平后开（FT/engine 逐对先平后开；同 bar 反手同一对时先平再开）。**同一 bar 退出的币不在当 bar 重新进入**（下一 bar 若仍在 top3 可入）。
- 无 min_hold、无 max_hold、无止损/ROI（1x 下仅 -99% 强平封顶；保留 `stoploss=-0.99` 与 `minimal_roi={"0":100}`）。
- 权重：单笔 stake = `target_gross_eff*equity_now/6`；持仓期间不调平；不做空头额外杠杆；总名义 ≤ target_gross（A≤0.5）。
- 参数：N=3（入场 top3/空 bottom3）；M=5（多头 rank≤0.75 才退出、空头 rank>0.25 才退出）；P（持有窗口）=M；min_hold=0；决策间隔 k=1（每 bar）。
- 状态机等价描述：**入场 top3，已持有则一直拿到跌出 top5 / 升出 bottom5；空出的槽只用当前 top3/bottom3 补；每侧最多 3 个。**

### 3.2 两相位周期版（保留当前架构；B/C）

- 调仓 bar 掩码：`reb[t] = ((t - 2021-01-01 00:00 UTC) 的分钟数 % interval == 0)`；B 用 interval=720min（12h：00:00 与 12:00 两根 4h bar）；C 用 1440min（24h：00:00）。决策 bar r 收盘用 rank[r]。
- **退出先执行**：在 bar r 对 `H \ keep` 发 exit 信号 → open[r+1] 平仓。
- **入场后执行**：在 bar r+1 对 `new` 发 enter 信号（使用 rank[r] 与"退出后空出的槽位"）→ open[r+2] 开仓。bar r+1 期间只持有 keep；bar r+2 起持有 keep∪new。
- 槽位、候选、occupied 规则同 §3.1；新仓首根持有 bar 为 r+2。两相位不用于 k=1。
- 两相位天然先平后开、现金更安全；B 在 g0.9 仍有 64/1595 笔入场因"逐对先开后平"略低于目标 stake（avgGross 0.59），g0.5 时缺口为 0。
- 单相位周期版（同一 reb、exit+enter 都发在 r）结果略低：12h trend g0.5 EP004 1.00/1.83；对应两相位 1.04/1.89。
- 当前 `E.make_hyst_signals` 是单相位；两相位 hyst 用 `engine_overlay.hyst_signals(..., two_phase=True, k=3/6, phase=0, start=120)`（已验证无 regime/单相位时与 `E.make_hyst_signals` 逐格一致，仅 M=5 时 2 个格子差异）。

## 4. 参数默认值与平台（engine 口径，除注明外 g0.5、单相位每 bar、po=True）

| 参数 | 默认 | 平台/邻域（EP004 train/valid） | 不推荐 |
|---|---:|---|---|
| 入场 N（每侧） | 3 | N=3,M=5 最佳；N=3,M=4 0.83/1.25→趋势 0.91/1.47；N=4,M=5 0.75/1.39→趋势 0.80/1.68；N=2 明显弱 | N=2（0.60-1.08/0.45-0.90）；N=4 的 train 偏低 |
| 退出 M（每侧） | 5 | M=4 次优；M=5 峰值；M=6/7 明显差；趋势后同样 M=5 最佳 | M=6/7 |
| off_factor | 0.2（0.3 等价） | 0.2: 1.15/1.70; 0.3: 1.14/1.67; 0.5: 1.12/1.60 | 0（等同只平不开，1.04/1.62）；仅 g0.9 下 0.2-0.5 差异小 |
| MA | 150 | MA100 C3 1.12/1.59；MA150 C3 1.14/1.67；MA200 C3 0.92/1.60 | MA200（train 明显低） |
| confirm | 3 | C1 1.03/1.65；C2 1.07/1.66；C3 1.14/1.67（train 单调改善） | C=1 可接受但 train 较低 |
| target_gross（单相位 A） | 0.5 | 0.5 干净；0.9 在 po=True 有现金缺口（0.93/1.42，below95 245 笔）；po=False 时 1.10/1.71（理想化） | 单相位 g0.9；若用 g0.9 必须两相位或先平后开 |
| target_gross（两相位 B/C） | B:0.5/0.9; C:0.9 | B g0.5 1.09/1.78（缺口0），g0.9 1.04/1.89（缺口64）；C g0.9 0.78/2.06（缺口46） | 无 |
| 1d 版本 | L=14，top3/hold5，MA150 C3，g0.5 | 1d base 0.88/1.18；hyst 1.09/1.27；hyst+trend 1.15/1.48；L20 hyst+trend 0.69/1.17 | L=20（train 弱）；1d 整体弱于 4h |

## 5. 现金/成交口径（重要）

- `ft_pair_order=True` 时，FT/engine 逐交易对"先平后开"；单相位每 bar 在 g0.9 下，若先遍历到的币要进场、而后面的币才退出，现金不足会使新仓 stake 被截断（甚至 <$10 无法开仓）。A 用 g0.5：below95=0、avgGross 0.49；g0.9 单相位：below95=245、avgGross 0.60、EP004 0.93/1.42（po=False 时 1.10/1.71）。**结论：单相位 g0.9 不可直接上 FT，除非改成两相位/先平后开；g0.5 的 Sharpe 下降主要来自现金约束消失+复利，不是策略变差。**
- target_gross 0.5→0.9 在无现金约束时（po=False，A f0.3）：EP004 1.10/1.71 vs 1.15/1.70、eqSh 1.41/2.70 vs 1.34/2.62、AR 59.1%/129.2% vs 31.5%/66.1%、MDD -28.5%/-9.5% vs -16.4%/-6.3%：Sharpe 基本不变，AR/MDD 约 ×1.8。
- 换手：engine `to_yr` = 区间开+平成交名义 / 平均权益 / 年数（约等于 common 的日均 Σ|Δw|×365；两者都不是 roundtrip×2）。A 56/yr，B 77/yr，C 62/yr；base g0.5 259/yr。
- funding：engine 含 `funding_bar/funding_exact`；fee=0 时含/不含 funding 的 EP004 差异 ≤0.02（A 1.31/1.81→1.29/1.81；C 0.88/2.14 不变）；fee=0 vs 6bps：A 1.31/1.81→1.15/1.70；C 0.88/2.14→0.79/2.03；base 1.45/2.00→0.76/1.37。
- 费用敏感度（EP004 train/valid，po=True）：A f0.2 g0.5：0bps 1.31/1.83 → 6bps 1.15/1.70 → 12bps 1.00/1.56 → 20bps 0.80/1.38；单相位 12h f0.3 g0.5（费用测试用 f0.3）：1.13/1.93→1.00/1.83→0.88/1.74→0.72/1.61；C(两相位 24h, f0.3, g0.9)：0.88/2.14→0.79/2.03→0.69/1.92→0.57/1.77；base g0.5：1.45/2.00→0.76/1.37→0.20/0.75→-0.34/-0.06。低换手是 12/20bps 下仍存活的关键。

## 6. 空头腿条件规则（不推荐）

- 结构：long leg 贡献绝大部分；A f0.3：train long +16843 / short -861，valid long +15706 / short +1194；C：train long +29543 / short -3661，valid long +38451 / short +8272（2022/2023/2024H1/2025H1 空头分别 +4171/-12539/+4650/+11776）。
- 测试规则（短腿只在以下开，force_exit/只禁新开）：BTC<MA150（弱市）；或 BTC20d 波动>0.75；或 bottom3 过去 3d funding 均值 >0.001/0.002（资金费极端）；及 OR 组合。
- 结果：在 hyst 上，`weak|vol`、`weak|fund` 等 best 仅 train 提升（如 trend+hyst 的 weak_keepOld: 1.36/1.49 vs base 1.10/1.67），valid 均下降；2025H1 空头对冲被削弱（short PnL 由 +2898 变为 -221 ~ -642），beta 由 0.04 升至 0.12-0.20；`fund2_forceExit` 2022/2025H1 空头为 0，失去对冲。**没有稳定提升，明确不推荐**；保留对称空头腿 + trend 降仓更稳。

## 7. 移植检查清单

1. 排名在 bar t 收盘计算（含当根 close），信号 t → 下一根开盘成交；不得把 `xs_rank` 再 shift 一根（会变 2-bar lag，不是本规格）。
2. 槽位硬上限 3+3：仅当旧仓跌出 top5/bottom5 才腾位；不能用"入场 top3 + 退出 top5"但无槽位上限的写法（会累积多仓、gross>1）。
3. `exit_long` 阈值 rank<=0.75（M=5）；`enter_long` rank>0.85（N=3）；空头对称：exit rank>0.25，enter rank<=0.15；均用严格的 `>`/`<=`，边界并列按 §1 破平。
4. 两相位：exit 在 r，enter 在 r+1，成交分别在 open[r+1]/open[r+2]；新仓不是 r+1 开盘成交。
5. regime 用 D-1 日线状态；risk-off 仅缩放新仓 stake；不要用当日未收盘日线，也不要在 regime 切换时无条件强平（除非选 (c)）。
6. 单相位目标 gross 用 0.5（避免 FT 逐对现金缺口）；两相位可用 0.9（B/C）或 0.5（更干净）。
7. 回测必须用含 funding、fee=6bps、1x、逐仓、max_open_trades=20、初始 10000 的配置；最终以真实 FT 回测核对。
