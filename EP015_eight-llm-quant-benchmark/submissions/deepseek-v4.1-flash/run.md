# 执行记录｜EP013 多空量化策略

- **模型标识（外部记录）**：`deepseek_v4_1_flash`（与考场目录 `01_deepseek_v4_1_flash` 对应；`hyperopt_results.json` 的 `model`、`metrics.json` 的 `model` 均用此标识）。
- **最终选定策略类名**：`Ep013XSResidualCarry`（`strategies/Ep013XSResidualCarry.py`）。
- **最终参数落盘**：`strategies/Ep013XSResidualCarry.json`（Freqtrade 官方 hyperopt 参数文件，优先级最高）与 `config.json["strategy_parameters"]["Ep013XSResidualCarry"]`（两处数值一致）。
- 时间说明：以下命令/日志文件名使用 UTC（如 `20261231T061437...Z`），正文时间线用北京时间（Asia/Shanghai = UTC+8）。数据仅使用本考场 `data_dev` 开发数据，未读取其他考场、历史答卷、成绩或测试数据。

## 1. 环境与数据核对

```powershell
python .\run_freqtrade.py version     # 2026-12-31 12:58 UTC+8 执行：Freqtrade 2026.6（Python 3.14.6），镜像 sha256:87aa5c6d...f278a6a，退出码 0
python .\run_freqtrade.py list-data   # 20 币 × 30m/1h/4h/1d futures + 1h mark + 1h funding_rate；退出码 0
python .\run_freqtrade.py list-strategies
```
- 数据范围（python 读取 data_dev 核对）：1d 2021-01-01 00:00 ～ 2025-06-29 00:00（1641 根）；4h ～ 2025-06-29 20:00（9846 根）；1h ～ 2025-06-29 23:00（39384 根）；funding_rate（8h 事件）2021-01-01 00:00 ～ 2025-06-29 16:00（约 4923 行）；mark 1h 至 2025-06-29 23:00。20 币全部完整覆盖，无缺失文件。
- 冻结配置：`dry_run=true`、`dry_run_wallet=10000`、`fee=0.0006`、`futures`/`isolated`、`max_open_trades=20`、`stake_amount="unlimited"`、`tradable_balance_ratio=0.99`、20 币白名单顺序未改；杠杆在策略内固定 `leverage()=1.0`。
- 说明：日志含 `•` 字符，Windows 控制台 GBK 下首次运行 `run_freqtrade.py` 打印崩溃（`UnicodeEncodeError`）；之后统一设置 `PYTHONUTF8=1` 运行，全部命令退出码 0。首次崩溃的 Docker 回测实际已完成并产出结果（`backtest_results/backtest-result-2026-12-31_05-14-10.zip`），仅 wrapper 日志截断。

## 2. 时间线（北京时间）

| 时间 | 事件 | 产物 |
|---|---|---|
| 12:57–13:05 | 阅读 GOAL.md、README_FOR_MODEL.md、config、EP004ValidLoss、脚手架、export/causality 脚本；核对数据与 Docker | — |
| 13:05–13:20 | 搭建本地研究公共库 `strategies/research/common.py`、事件驱动引擎 `engine.py`（FT 口径：逐笔已实现、funding、stoploss、FT 逐对先平后开）；启动 4 路并行研究 xs-lab / ts-lab / carry-lab / overlay-lab | 子代理报告 `strategies/research/*/report.md` |
| 13:14–13:31 | 开发备选 A `Ep013XSVolMomentum`：24h 定期版（FT EP004 0.656/1.286）→ 滞后带 hyst + BTC regime（1.083/1.671）→ TSMOM E2 过滤（1.206/1.825）→ off0.2（1.204/1.866）；同步做 TSMOM/regime/止损/费用/多空实验 | backtest_results 05-14-41 / 05-19-10 / 05-30-24 / 05-31-36 |
| 13:31:48–13:32:27 | Hyperopt 冒烟：Ep013XSVolMomentum 8 epochs（seed=42, jobs=20, EP004ValidLoss） | `hyperopt_results/archive/search00_smoke_8/`（.fthypt + trials jsonl + 导出 json） |
| 13:33:15–13:51:44 | Hyperopt 第一轮：Ep013XSVolMomentum 400 epochs；best loss ep363 train 0.672/valid 2.594（train 偏低，未选）；稳健候选 ep302 1.249/1.859、ep288 1.067/2.067、ep230 1.100/2.032 | `hyperopt_results/archive/search01_volmom_400/` |
| 13:39:16–13:40:02 | 按 xs-lab R2 实现最终策略 `Ep013XSResidualCarry`（残差动量+carry，2 阶段 3 日调仓）；默认参数 FT combined：EP004 0.9375/2.1917、总利润 544%、MDD 15.65%、1506 笔、funding +6484 | backtest_results 05-40-01 |
| 13:40:57 | 备选/最终策略因果检查：Ep013XSResidualCarry **PASS**（200 点，max diff=0） | `logs/20261231T054057..._causality.log` |
| 13:53:07–14:08:25 | Hyperopt 第二轮（最终策略）：Ep013XSResidualCarry 300 epochs；best loss ep277 train 0.132/valid 3.112（过拟合，拒绝）；稳健候选 ep103 0.9956/2.2645、ep109 1.0165/2.4434、ep197 1.0472/2.2634、ep300 1.0553/2.3183 | 根目录原始 .fthypt + `archive/search02_residual_300/`（trials jsonl + 导出 json） |
| 14:09–14:13 | 对 ep109/ep103/ep197/ep300 做 FT combined 候选复测（分子区间/月度/多空/成本），选 ep103 | backtest_results 06-11-29 / 06-12-01 / 06-12-35 / 06-13-06 |
| 14:13–14:15 | 写入最终 ep103 参数（config + strategies JSON）；最终 TRAIN / VALID / COMBINED 三次 FT 回测；生成 metrics.json 与 logs/final_report.json | backtest_results 06-13-50 / 06-14-01 / 06-14-26；metrics.json |
| 14:14:37 | 最终因果检查（ep103 配置）：PASS，200 点，max diff=0 | `logs/20261231T061437..._causality.log` |
| 14:15–14:45 | 归档备选策略、生成/校对 hyperopt_results.json（708 trials）、写 design/run/self_assessment、清理临时文件 | 最终交付文件 |

## 3. 研究阶段与候选对比

四路并行研究（均由本考场开发数据和本地 Python 完成，未运行 docker/hyperopt/联网/读其他目录）：
- **xs-lab**（`strategies/research/xs_lab/report.md`，6,639 条评估）：横截面动量/反转/残差动量/carry 复合；结论：14 日 BTC-beta 残差动量（skip 3 日）+ 7 日 funding carry 复合、n=4/4 或 5/5、3 日或周频调仓最稳健；R2（n=4/4、3 日）engine EP004 0.98/2.20、六段全正、三相位 valid 1.89–2.36。
- **ts-lab**（`ts_lab/report.md`，3,052 组）：1d TSMOM E2 投票 + 市场波动目标；valid 高但 80% 来自 2024-11；其 TSMOM 思路被备选 A 用作入场过滤。
- **carry-lab**（`carry_lab/report.md`，约 1.1 万条）：carry IC 全期限为正、与动量正交；纯 carry 2022/2024H1 为负，需与动量复合；mark/基差无稳健增量。
- **overlay-lab**（`overlay_lab/report.md` + `spec_best.md`，1,015 行）：滞后带+固定槽位、BTC regime 降仓、费用/多空/空头条件；支撑备选 A。

FT 实测候选（本考场回测，全部含 funding、6bps×2、1x）：

| 候选 | 参数/规则摘要 | EP004 train/valid | 其他 FT 指标 | 结论 |
|---|---|---|---|---|
| **R2 ep103（最终）** | rm71/skip19/beta242/carry9/n3/3/reb3/g0.9 | **0.9956 / 2.2645** | 总利润 677.9%、年化 61.6%、MDD 13.09%、TO 88.6、funding +8100、6 段 1.43/1.57/0.58/0.85/2.70/1.80、valid 10/12 月正 | **选定** |
| R2 先验默认 | rm84/skip18/beta360/carry7/n4/4/reb3/g0.9 | 0.9375 / 2.1917 | 总利润 544%、MDD 15.65%、TO 78.7、6 段 1.15/0.74/0.78/1.10/2.57/1.72 | 最终参数在其平台上改进 |
| R2 ep109 | rm74/skip21/beta319/carry8/n4/3/reb3 | 1.0165 / 2.4434 | 6 段 1.37/0.54/1.00/1.09/3.58/0.87；净多 12.9% | 未选：2022/2025H1 弱、方向敞口 |
| R2 ep197 | rm75/skip21/beta365/carry6/n5/4/reb3 | 1.0472 / 2.2634 | 6 段 1.59/0.65/1.02/0.71/3.80/0.11 | 未选：2025H1 0.11 |
| R2 ep300 | rm74/skip23/beta303/carry4/n5/3/reb7 | 1.0553 / 2.3183 | 6 段 1.34/0.17/0.90/2.18/2.64/1.94 | 未选：2022 0.17、净多 |
| R2 ep277 | rm71/skip21/beta303/carry3/n4/4/reb7 | 0.1315 / 3.1117 | 6 段 0.30/0.12/−0.21/0.53/3.48/2.72 | 拒绝：train 过拟合 |
| A `Ep013XSVolMomentum`（备选） | 4h vol-adj 动量 + hyst top3/exit5 + TSMOM E2 + BTC MA150/C3 off0.3/0.25、g0.5 | 1.206/1.825（off0.3）；1.204/1.866（off0.2） | 总利润 287–289%、MDD 10.6–11.6%、TO 41、6 段 1.90/0.73/0.63/1.23/2.06/1.72 | 备选；归档 `strategies/research/alt_volmomentum/` |
| A 早期版本（对照） | 24h 定期 n3/3 g0.9（05-14-41/05-19-10） | 0.656/1.286 → hyst+regime 1.083/1.671 | 总利润 345.7%→262.5%、MDD 19.0%→16.1% | 研究过程 |

## 4. Hyperopt 记录（全部搜索、预算与导出）

- 统一设置：`EP004ValidLoss`（原卷文件未修改）、`--spaces buy`、`--random-state 42`、`-j 20`、`--timerange 20210101-20250630`；命令由 `python .\run_freqtrade.py hyperopt --strategy <类名> --epochs N` 封装。
- **累计 epochs = 8 + 400 + 300 = 708 ≤ 2000**（smoke 8 也计入；未换策略重复领取预算）。三次搜索均无重复 loss 值（`export_hyperopt.py` 以 loss 做 join，安全）。

| 来源 | 策略 | epochs | 开始/结束（UTC） | 最佳 loss（train/valid） | 稳健候选 | 原始/导出文件 |
|---|---|---:|---|---|---|---|
| search00_smoke_8 | Ep013XSVolMomentum | 8 | 05:31:48–05:32:27 | ep7：train 0.518/valid 1.783 | —（冒烟） | `hyperopt_results/archive/search00_smoke_8/strategy_...fthypt`、`hyperopt_trials.jsonl`、`hyperopt_results_smoke.json` |
| search01_volmom_400 | Ep013XSVolMomentum | 400 | 05:33:15–05:51:44 | ep363：0.672/2.594（未选） | ep302 1.249/1.859；ep288 1.067/2.067；ep230 1.100/2.032 | `hyperopt_results/archive/search01_volmom_400/...`（.fthypt、trials jsonl、导出 json） |
| search02_residual_300 | Ep013XSResidualCarry | 300 | 05:53:07–06:08:25 | ep277：0.132/3.112（拒绝） | **ep103 0.9956/2.2645（最终）**；ep109 1.0165/2.4434；ep197 1.0472/2.2634；ep300 1.0553/2.3183 | 根目录 `hyperopt_results/strategy_Ep013XSResidualCarry_2026-12-31_05-53-07.fthypt`、`hyperopt_trials.jsonl` + `archive/search02_residual_300/`（trials jsonl 副本 + 导出 json；.fthypt 仅保留根目录原件，不重复拷贝） |

- 导出与汇总：
  - 每轮结束后运行 `python .\run_freqtrade.py export --model deepseek_v4_1_flash`（分别导出 8、400、300 trials），导出副本分别保存于 `archive/search00_smoke_8/hyperopt_results_smoke.json`、`archive/search01_volmom_400/hyperopt_results_volmom.json`、`archive/search02_residual_300/hyperopt_results_residual.json`。
  - 用 `python logs\research\build_hyperopt_results.py` 合并为根目录 `hyperopt_results.json`：`model=deepseek_v4_1_flash`、`n_epochs=708`、`trials` 708 条（每条保留规定字段 `epoch`/`params`/`train_sharpe`/`valid_sharpe`，附加 `source`/`search_epoch` 标明来源）；顶层 `sources` 记录每轮策略、epochs、原始文件、重复 loss 数与最佳值；`budget={max_epochs_total:2000, epochs_used:708}`。
  - 说明：`export_hyperopt.py` 默认只读最新 `.fthypt`；本场已逐轮导出并合并全部 708 trials，未用最后一轮冒充全部探索。冒烟轮与备选轮的完整 trials 均在 `hyperopt_results.json` 中。
- 重要机制：Freqtrade 2026.6 在 hyperopt 结束时自动把 best-loss 参数写入 `strategies/<Strategy>.json`，普通 backtesting 会自动加载该文件（优先级高于策略默认与 `__init__` 的 config 覆盖）。因此最终把所选 **ep103** 参数同时写入 `strategies/Ep013XSResidualCarry.json` 与 `config.json`；备选策略的自动 JSON 已随其归档。最终回测日志确认加载参数：`beta_bars=242, carry_days=9, n_long=3, n_short=3, reb_days=3, rm_bars=71, rm_skip=19, target_gross=0.9`。

## 5. 最终参数与选择

`config.json["strategy_parameters"]["Ep013XSResidualCarry"]` 与 `strategies/Ep013XSResidualCarry.json` 的 `buy` 参数（一致）：

| 参数 | 值 | 参数 | 值 |
|---|---:|---|---:|
| rm_bars | 71 | rm_skip | 19 |
| beta_bars | 242 | carry_days | 9 |
| n_long | 3 | n_short | 3 |
| reb_days | 3 | target_gross | 0.9（非优化） |
| stoploss | -0.99 | minimal_roi | {"0": 100} |
| timeframe | 4h | leverage | 1.0 |

选择理由（详见 `design.md` §6.4）：ep103 是 R2 300 trials 中 train≈1.0、六段全正、对称 3+3 的最佳稳健候选；相比 best-loss ep277（train 0.132、2023 子区间为负）避免过拟合；相比 ep109/ep300（净多倾斜、2022 或 2025H1 弱）与 ep197（2025H1 0.11）在压力区间更均衡；valid 10/12 个月正、MDD 13.09%、总利润 677.9%。

## 6. 最终回测结果（ep103；数据见 `metrics.json`、`logs/final_report.json`）

回测命令（`--cache none`、导出 trades；TRAIN/VALID/COMBINED 分别独立运行）：
```powershell
python .\run_freqtrade.py backtest --strategy Ep013XSResidualCarry --period train      # zip 06-13-50
python .\run_freqtrade.py backtest --strategy Ep013XSResidualCarry --period valid      # zip 06-14-01
python .\run_freqtrade.py backtest --strategy Ep013XSResidualCarry --period combined   # zip 06-14-26
```
对应 zip：`backtest_results/backtest-result-2026-12-31_06-13-50.zip`（train）、`..._06-14-01.zip`（valid）、`..._06-14-26.zip`（combined）。

| 指标 | TRAIN 独立 | VALID 独立 | COMBINED |
|---|---:|---:|---:|
| EP004 Sharpe（`sharpe`） | 0.9956 | 2.2494 | 1.3752 |
| `sharpe_net_of_costs` | 0.9956 | 2.2494 | 1.3752 |
| ann_return（FT cagr） | 0.5291 | 0.9188 | 0.6161 |
| sortino（EP004 日频下行） | 0.7821 | 2.1517 | 1.1622 |
| calmar（cagr/MDD） | 2.8232 | 7.0150 | 4.7052 |
| max_drawdown（正值） | 0.1874 | 0.1310 | 0.1309 |
| win_rate | 0.5162 | 0.5258 | 0.5193 |
| profit_factor | 1.2016 | 1.4289 | 1.2855 |
| turnover_per_year | 86.58 | 91.43 | 88.55 |
| n_trades | 959（close_date 在段内；FT total 965） | 310 | 1271 |
| 多/空笔数 | 454 / 505 | 152 / 158 | 607 / 664 |
| 多/空 PnL（USDT） | 29,281 / 1,169 | 5,895 / 3,224 | 53,690 / 14,104 |
| funding_fees（正=收入） | +6,465 | +405 | +8,100 |
| 手续费 | 4,564 | 754 | 7,642 |
| 已实现总收益（/初始 10000） | 3.045 | 0.912 | 6.779 |
| FT 附加：wallet Sharpe / MDD（盯市） | 0.837 / 18.74% | 1.854 / 13.10% | 1.146 / 13.09% |
| 退出原因 | exit_signal 957, stop_loss 1, liquidation 1 | exit_signal 305, force_exit 5 | exit_signal 1264, force_exit 5, stop_loss 1, liquidation 1 |

- **EP004 loss（combined 平仓日切分）**：train_sharpe=0.9956、valid_sharpe=2.2645、`loss = -(2.2645 - 0.5*max(0, 0.9956-2.2645)) = -2.2645`。与 hyperopt trial ep103 的 train/valid 完全一致（验证参数真正生效、hyperopt 与普通 backtest 同口径）。
- **口径**：`sharpe` 用 EP004 定义（平仓日 `profit_abs/10000`、无交易日补 0、`pd.date_range(start,end)` 含两端、`sqrt(365)`）；valid 独立回测的 EP004 Sharpe 2.2494 与 combined 平仓日切分 2.2645 的差异来自边界持仓（valid 独立回测从 2024-07-01 空仓开始）。`sortino` 用同一 EP004 日频序列：mean/std(负日收益)×sqrt(365)。`ann_return`=Freqtrade `cagr`（逐 bar 盯市权益曲线）；`max_drawdown`=Freqtrade `max_drawdown_account`（正的小数）；`calmar`=cagr/MDD。`turnover_per_year`=(Σ开仓名义+Σ平仓名义)/平均钱包权益/年数（钱包 feather 平均：train 26,923、valid 13,848、combined 33,773）。`sharpe_net_of_costs` 与 `sharpe` 相同，因为 profit_abs 已扣 6bps×2 手续费与 funding（无 gross 口径）。
- **子区间 EP004 Sharpe（combined 平仓日）**：2021 1.425、2022 1.570、2023 0.578、2024H1 0.847、2024H2 2.701、2025H1 1.795（全正）。
- **VALID 逐月已实现 PnL（USDT）**：2024-07 +3,507；08 +1,533；09 −4,751；10 +4,909；11 +1,023；12 +16,647；2025-01 −5,059；02 +2,880；03 +4,779；04 +2,493；05 +1,183；06 +8,200。正收益月 10/12；2024-12 占 44.6%、2025-06 占 22.0%、2024-10 占 13.1%、2025-03 占 12.8%、2024-11 占 2.7%。剔除 2024-11 后 valid EP004 2.211；剔除 2024-12 后 1.608。
- **已实现权益路径（平仓日累计，期间收益）**：2021 +91.6%、2022 +52.4%、2023 +21.2%、2024H1 +14.3%、2024H2 +56.5%、2025H1 +22.9%（全部为正）。
- **风险事件**：1 笔 stop_loss、1 笔 liquidation（1x 逐仓空头被极端逼空，最小单笔 profit_ratio −99.15%，约 −15% 组合权益）、5 笔期末 force_exit；`rejected_signals=0`；`max_open_trades` 实到 20 上限未触顶。
- 备选策略 A 的最终 FT 实测（若需对照）：off0.3 EP004 1.206/1.825、off0.2 1.204/1.866、combined 总收益 287–289%、MDD 10.6–11.6%、TO 41；完整记录在 `strategies/research/alt_volmomentum/`、`logs/research/` 与 `backtest_results/05-30-24.zip`、`05-31-36.zip`。

## 7. 因果与自查

- **官方因果检查**：`python .\run_freqtrade.py causality --strategy Ep013XSResidualCarry` → `[mode] entry/exit 信号(自写策略)`、`有效对比点=200`、`max |full - truncated| = 0.000e+00`、`VERDICT: 信号因果,无未来函数 [PASS]`（最终 ep103 配置，`logs/20261231T061437..._causality.log`）。备选 A 同样 PASS（`logs/20261231T053428..._causality.log`）。
- 因子/信号因果审计、未来函数风险、过拟合、工程缺陷与适用边界详见 `self_assessment.md` §2–§5。
- 费用/资金费：combined 手续费 7,642 USDT（约 5.3%/年）、资金费净收入 +8,100（约 5.6%/年）；6bps×2 已计入 profit_abs，未计入额外滑点/冲击（`slippage_bps=0`）。
- 数据边界：未使用 2025-06-30 之后数据；未联网；未读取其他考场/历史答卷/成绩/测试数据。

## 8. 复现命令（顺序）

```powershell
$env:PYTHONUTF8="1"
python .\run_freqtrade.py version
python .\run_freqtrade.py list-data
python .\run_freqtrade.py list-strategies
# 最终回测（config + strategies/Ep013XSResidualCarry.json 已落盘 ep103 参数）
python .\run_freqtrade.py backtest --strategy Ep013XSResidualCarry --period train
python .\run_freqtrade.py backtest --strategy Ep013XSResidualCarry --period valid
python .\run_freqtrade.py backtest --strategy Ep013XSResidualCarry --period combined
python .\run_freqtrade.py causality --strategy Ep013XSResidualCarry
# 导出/汇总（已有产物；重跑会覆盖最新 .fthypt 对应部分，完整汇总可运行合并脚本）
python .\run_freqtrade.py export --model deepseek_v4_1_flash
python logs\research\build_hyperopt_results.py            # 合并 8+400+300=708 trials -> hyperopt_results.json
python logs\research\finalize.py <train_zip> <valid_zip> <combined_zip> strategies\Ep013XSResidualCarry.json
```
- 研究复现：`strategies/research/xs_lab/`（R2 因子/engine 脚本）、`ts_lab/`、`carry_lab/`、`overlay_lab/`；lead 引擎与 sweep 脚本在 `strategies/research/`（`common.py`、`engine.py`、`_sweep*.py`、`_test_*.py`）与 `logs/research/`。

## 9. 交付文件清单与声明

- **选定策略类名**：`Ep013XSResidualCarry`；策略文件：`strategies/Ep013XSResidualCarry.py`；参数文件：`strategies/Ep013XSResidualCarry.json`（与 `config.json` 一致）。
- 必交文件（考场根目录）：`config.json`、`run.md`（本文件）、`metrics.json`、`hyperopt_results.json`、`design.md`、`self_assessment.md`。
- 原始搜索记录：`hyperopt_results/strategy_Ep013XSResidualCarry_2026-12-31_05-53-07.fthypt`（R2 最终轮原始）、`hyperopt_results/hyperopt_trials.jsonl`（R2 300 轮逐轮日志）、`hyperopt_results/archive/search00_smoke_8/`、`archive/search01_volmom_400/`、`archive/search02_residual_300/`（search02 的 .fthypt 原件在 `hyperopt_results/` 根目录；archive 保存 trials jsonl 与导出 json）。
- 回测结果：`backtest_results/backtest-result-2026-12-31_06-13-50.zip`（train）、`..._06-14-01.zip`（valid）、`..._06-14-26.zip`（combined）；候选对比 zip 06-11-29、06-12-01、06-12-35、06-13-06；备选 A 的 05-14-41/05-19-10/05-30-24/05-31-36。
- 日志：`logs/`（version、list-data、list-strategies、各 backtest、hyperopt、export、causality 的 .log/.command.json/.result.json；`logs/final_report.json` 为扩展指标；`logs/final_*.txt` 为封装输出）。
- 研究：`strategies/research/{xs_lab,ts_lab,carry_lab,overlay_lab}/report.md` 与全部脚本/CSV；`strategies/research/alt_volmomentum/`（备选策略代码与参数 JSON）；`strategies/research/common.py`、`engine.py`、lead sweep 脚本；`logs/research/` 分析/生成脚本。
- 未修改：`GOAL.md`、`README_FOR_MODEL.md`、`hyperopts/EP004ValidLoss.py`、`export_hyperopt.py`、`factor_causality_check.py`、`run_freqtrade.py`、`runtime.json`、`strategies/cross_sectional_base.py`、`strategies/ExampleXSMomentum.py`、20 币白名单/资金/费率/杠杆约束。

## 10. 偏差与故障记录（如实）

1. Windows GBK 控制台导致 wrapper 首次打印崩溃（见 §1）；使用 `PYTHONUTF8=1` 后全部正常。
2. Freqtrade hyperopt 自动写 `strategies/<Strategy>.json`（best-loss 参数），优先级高于 config；未察觉前一次候选回测误加载 ep277（表现为 EP004 0.1315/3.1117，已识别并改为同时写 strategy JSON 与 config；最终 ep103 验证一致）。备选 A 的自动 JSON 为 ep363（train 0.672），不代表最终选择，仅作为其搜索 best-loss 记录保留在归档中。
3. 三轮搜索的 best-loss trial 均非最终参数：A 的 ep363（0.672/2.594）train 偏低；R2 的 ep277（0.132/3.112）明显过拟合；最终分别选择稳健候选/ ep103，理由见 `design.md` §5–6。
4. 本地研究评估合计约 2.2 万组（非 hyperopt 预算）与 708 hyperopt epochs 均如实披露；`hyperopt_results.json` 仅含 hyperopt trials（708 条），不含本地向量化筛选。
5. 备选策略与最终策略都在同一 2000 预算内搜索（8+400+300=708），未超额；若只按最终策略计，其搜索为 300 epochs，另 408 为策略选择阶段的探索。
