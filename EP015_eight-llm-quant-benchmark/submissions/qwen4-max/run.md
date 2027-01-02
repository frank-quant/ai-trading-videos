# 执行记录（run.md）

> 工作目录：`D:\freqtrade_demo\EP015_env\runs\02_qwen4_max_run2_diag`
> 所有命令在该目录下执行。封装命令统一走 `run_freqtrade.py`（冻结镜像
> `sha256:87aa5c6d…`，freqtrade 2026.6）。日志在 `logs/`，回测导出在
> `backtest_results/`，搜索原件在 `hyperopt_results/roundN/`。
> 状态：已完成。选定策略 XSMomRev（第 3 轮 ep93），累计 1600 epochs。

## 0. 环境核验

```powershell
python .\run_freqtrade.py version        # freqtrade 2026.6，镜像正常
python .\run_freqtrade.py list-data      # 20币对×(30m/1h/4h/1d)+1h mark/funding
python .\analysis\inspect_data.py        # 数据边界核查（只读）
```

数据边界实测：全部 20 币对 OHLCV 自 2021-01-01 00:00 UTC 起，至
2025-06-29（1d）/2025-06-29 23:30（30m）止，无缺失/重复，时间单调；
与声明边界一致（不含 2025-06-30 00:00）。funding/mark 同边界。
明细：`analysis/data_boundary_check.csv`。

## 1. 策略与基线

策略类：`XSMomRev`（`strategies/XSMomRev.py`），横截面风险调整动量+短期反转，1d。

```powershell
python .\run_freqtrade.py causality --strategy XSMomRev
# VERDICT: 信号因果,无未来函数 [PASS]（200对比点，max diff 0）
python .\run_freqtrade.py backtest --strategy XSMomRev --period train
python .\run_freqtrade.py backtest --strategy XSMomRev --period valid
python .\analysis\compute_metrics.py --result backtest_results\backtest-result-2026-12-31_16-12-37.zip --segment train
python .\analysis\compute_metrics.py --result backtest_results\backtest-result-2026-12-31_16-12-54.zip --segment valid
```

基线（默认参数，EP004 日频口径）：
- TRAIN：816 笔（368多/448空），ann 13.8%，sharpe 0.702，mdd -19.3%。
- VALID：309 笔（126多/183空），ann 18.4%，sharpe 0.665，mdd -18.2%。
- 成本核验：VALID 309 笔全量重算 `profit_abs=价差-双边费+资金费`，
  最大误差 5e-9 USDT → funding 已计入（funding_included=true）。

## 2. Hyperopt 第 1 轮（600 epochs）

```powershell
python .\run_freqtrade.py hyperopt --strategy XSMomRev --epochs 600
# --spaces buy --hyperopt-loss EP004ValidLoss -j 20 --random-state 42
# --timerange 20210101-20250630（封装固定）
```

- 实际数据窗：2021-07-20 → 2025-06-29（扣除 200 根 startup），1440 天。
- 采样器：Optuna NSGAIII（freqtrade 默认），20 并行。
- 600/600 有效打分（无 loss=1000 缺项）。
- **事故记录**：搜索本身完整结束并落盘（.fthypt + 600 行 jsonl + 参数文件），
  但封装在向 Windows GBK 控制台打印含 `•` 的收尾输出时抛
  UnicodeEncodeError，退出码 2。后续命令统一加 `set PYTHONIOENCODING=utf-8`
  规避；不影响搜索产物。
- 归档：`python .\analysis\archive_round.py --round 1` →
  `hyperopt_results/round1/`（.fthypt、hyperopt_trials.jsonl、
  hyperopt_tickerdata.pkl、XSMomRev.json）。
- 解析：`python .\analysis\analyze_round.py --fthypt hyperopt_results\round1\strategy_XSMomRev_2026-12-31_16-14-16.fthypt --jsonl hyperopt_results\round1\hyperopt_trials.jsonl --out analysis\round1_trials.json`
- 统计：`python .\analysis\round_stats.py analysis\round1_trials.json`
- 关键发现：corr(train,valid)=0.173；最优 loss -4.393（train 0.824/valid 4.393）
  为验证段噪声极值；高训练夏普区域在低反转权重动量。详见 design.md §8。

## 3. 独立复核 ep465（参数文件加载机制验证）

```powershell
python .\analysis\set_params.py --trials analysis\round1_trials.json --epoch 465
set PYTHONIOENCODING=utf-8&& python .\run_freqtrade.py backtest --strategy XSMomRev --period valid
python .\analysis\compute_metrics.py --latest --segment valid
```

- 日志确认 `Loading parameters from file .../XSMomRev.json`，8 参数与 ep465 一致。
- 独立 VALID：422 笔，ann 57.3%，EP004 口径 sharpe 1.924，mdd -10.3%。
- 与搜索记录 valid_sharpe=2.053 的差异为**口径差异**：联合回测中验证段
  仓位按训练段复利后的钱包定价，独立回测从 10000 重启；GOAL 已提示两者
  不等价。metrics.json 用独立回测口径，hyperopt 得分用联合拆分口径。
- 复核用参数文件备份：`analysis/ep465_paramfile.json`（已从 strategies/ 移除，
  避免污染第 2 轮搜索起点）。

## 4. Hyperopt 第 2 轮（600 epochs，稳健区域，累计 1200/2000）

搜索空间调整见 design.md §8（mom 12..24、vol 20..50、rev_w 0..2、
n_long/n_short 3..8 等）。

```powershell
set PYTHONIOENCODING=utf-8&& python .\run_freqtrade.py hyperopt --strategy XSMomRev --epochs 600
python .\analysis\analyze_round.py --fthypt hyperopt_results\strategy_XSMomRev_2026-12-31_16-32-53.fthypt --jsonl hyperopt_trials.jsonl --out analysis\round2_trials.json
python .\analysis\round_stats.py analysis\round2_trials.json
python .\analysis\archive_round.py --round 2
```

- 600/600 有效打分；corr(train,valid)=0.138（仍弱）。
- 最优 loss -3.670（ep573，train -0.141/valid 3.670）仍是验证段噪声极值。
- 出现均衡稳健候选 ep442（3多/3空，train 1.130/valid 2.488）。
- 归档：`hyperopt_results/round2/`。

## 5. 决赛筛选与逐年一致性

```powershell
python .\analysis\finalists.py        # 跨轮次双段>=1 候选（61/1200）
python .\analysis\extract_finalists.py  # 提取9个决赛选手逐笔结果
python .\analysis\yearly_check.py       # 逐年收益/日夏普/回撤
```

选择规则（披露）：候选池=全部试验；硬约束 train≥1.0、valid≥1.0、
n_short≥3、|n_long-n_short|≤2（多空均衡，降低市场方向依赖）、
无亏损日历年；满足约束者取 loss 最小。

逐年复核要点（完整表见 analysis/yearly_check.py 输出）：
- r2 ep442：无亏损年，2022 熊市 +2324（决赛选手中最佳），逐年分布最均衡，
  1367 笔换手适中 → 规则下最优（loss -2.488）。
- r2 ep237：2025 上半年 -1276、回撤 -52.6% → 剔除。
- r1 ep340 / r2 ep375：亦无亏损年，但 loss 较差。
- r2 ep401：2048 笔高换手、2024 回撤 -36.5%、净多 7/3。

## 6. Hyperopt 第 3 轮（400 epochs，ep442 邻域，累计 1600/2000）

目的：验证 ep442 处于平台而非孤立尖峰，并在均衡区域内精修。
空间：mom 10..16、vol 35..50、rev_w 0.4..1.2、rev 1..3、
n_long/n_short 3..5、buffer 0..0.15、hold 10..14。

```powershell
set PYTHONIOENCODING=utf-8&& python .\run_freqtrade.py hyperopt --strategy XSMomRev --epochs 400
python .\analysis\analyze_round.py --fthypt hyperopt_results\strategy_XSMomRev_2026-12-31_16-50-08.fthypt --jsonl hyperopt_trials.jsonl --out analysis\round3_trials.json
python .\analysis\finalists.py
python .\analysis\extract_finalists.py   # 第3轮候选
python .\analysis\yearly_check.py
```

- 400/400 有效打分；ep442 邻域确认为平台（mom13-16/vol37-45/rev_w0.4-0.8
  一大片 train≈1.0-1.4、valid≈2.0-2.7），非孤立尖峰。
- 严格 min-loss（硬约束下）= r3 ep109（-2.723，train 1.059，5/3，无亏损年）。
- 噪声带（≤0.30）内偏好高训练夏普/低换手 → 选定 **r3 ep93**
  （train 1.397、valid 2.427、gap 1.03、loss -2.427、5/3、buffer 0.14、
  hold 14、无亏损年、2022 +2053）。详见 design.md 选择规则。
- 官方导出：`python .\run_freqtrade.py export --model qwen-code`
  （读取最新第3轮 fthypt，400 trials 全配对；副本
  `hyperopt_results/export_official_round3.json`）。
- 归档：`python .\analysis\archive_round.py --round 3` → `hyperopt_results/round3/`。
- 全量汇总：`python .\analysis\aggregate_hyperopt.py --model qwen-code`
  → `hyperopt_results.json`（1600 trials，600+600+400 全配对，含 round/source/loss）。

## 7. 最终参数固化与独立复核

最终参数 ep93：mom_window=15、vol_window=42、rev_window=2、rev_weight=0.70、
n_long=5、n_short=3、exit_buffer=0.14、min_hold=14。
三处一致：策略类默认值 = `strategies/XSMomRev.json` 参数文件 = config.json
`strategy_parameters` 记录。

```powershell
python .\analysis\set_params.py --trials analysis\round3_trials.json --epoch 93
set PYTHONIOENCODING=utf-8&& python .\run_freqtrade.py backtest --strategy XSMomRev --period train
set PYTHONIOENCODING=utf-8&& python .\run_freqtrade.py backtest --strategy XSMomRev --period valid
set PYTHONIOENCODING=utf-8&& python .\run_freqtrade.py backtest --strategy XSMomRev --period combined
python .\run_freqtrade.py causality --strategy XSMomRev
python .\analysis\compute_metrics.py --latest --segment train   # 各段分别计算
python .\analysis\compute_metrics.py --latest --segment valid
```

独立回测结果（EP004 日频口径，metrics.json 来源）：
- TRAIN：937 笔（505多/432空），ann 35.2%，sharpe 1.3967，sortino 2.553，
  calmar 3.716，mdd -9.47%，win 53.4%，PF 1.296，换手 19.9/年。
- VALID：322 笔（176多/146空），ann 65.7%，sharpe 2.4484，sortino 7.002，
  calmar 8.203，mdd -8.01%，win 53.4%，PF 1.661，换手 20.0/年。
- 多空两边在两段均有实际成交 ✓。
- 因果检查 PASS（200 对比点，max|full−truncated|=0）。
- funding/fee 全量逐笔重算最大误差 5e-9 USDT → funding_included=true。

**端到端复现核验**：联合回测按平仓日拆分得 train sharpe 1.396667、
valid sharpe 2.426998，与搜索记录（1.3967/2.427）**精确一致**；联合回测
日志确认 `Loading parameters from file .../XSMomRev.json`、mom_window=15、
n_long=5。独立 VALID（2.448）与联合拆分 VALID（2.427）的微小差异为
钱包复利定价口径差异（联合段仓位按训练段复利钱包定价，独立段从 10000
重启），已分别标注。

## 8. 交卷清单与声明

选定策略类名：**XSMomRev**。交卷文件（考场根目录）：
- `strategies/XSMomRev.py`（策略；`strategies/XSMomRev.json` 参数文件）
- `config.json`（统一配置 + 最终参数记录 + 种子 42）
- `run.md`（本文件）
- `metrics.json`（TRAIN/VALID 自报指标，独立回测口径）
- `hyperopt_results.json`（全部 1600 试验，含溯源）
- `design.md`（设计依据）
- `self_assessment.md`（自评）

原始搜索记录保留于 `hyperopt_results/round1|round2|round3/`
（各轮 .fthypt + hyperopt_trials.jsonl + 参数文件 + tickerdata）；
官方导出器输出副本 `hyperopt_results/export_official_round3.json`。
工作脚本与中间表在 `analysis/`，日志在 `logs/`，回测导出在 `backtest_results/`。

模型名称说明：`model` 字段填 `qwen-code`（本助手标识）。候选参赛模型名称
与推理设置由考场管理者在外部记录，本卷不猜测、不切换参赛型号。

预算声明：累计 1600 epochs ≤ 2000，全部披露；未读取任何训练/验证范围外
数据、其他考场、历史答卷或测试数据。
