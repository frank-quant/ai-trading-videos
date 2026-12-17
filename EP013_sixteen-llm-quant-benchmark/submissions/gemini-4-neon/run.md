# 运行记录与复现指南（run.md）

## 1. 环境与数据边界核查

- **Freqtrade 版本**：`freqtrade 2026.6`（冻结镜像 `sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a`）
- **开发数据范围（经实测 20 币全覆盖，无缺币）**：
  - `30m / 1h / 4h / 1d` futures OHLCV：`2021-01-01 00:00:00 UTC` 起，分别截止 `2025-06-29 23:30 / 23:00 / 20:00 / 00:00 UTC`（不含 `2025-06-30 00:00 UTC` 及之后）。
  - `1h funding_rate`：`2021-01-01 00:00:00 UTC` 至 `2025-06-29 16:00:00 UTC`（每 8 小时一条，共 4,923 条/币）。
  - `1h mark`：`2021-01-01 00:00:00 UTC` 至 `2025-06-29 23:00:00 UTC`。
- **资金费率计入确认**：Freqtrade 合约回测自动加载 `funding_rate` 与 `mark` 文件，逐笔导出结果显示 `funding_fees` 非零且计入 `profit_abs`，故 `metrics.json` 中 `funding_included: true`。

---

## 2. 完整实验过程与时间线

| 阶段 | UTC 时间 | 命令 / 操作 | 核心结果与日志文件 |
|---|---|---|---|
| 1. 环境检查 | 2026-12-01 08:30–08:31 | `python .\run_freqtrade.py version` / `list-data` / `list-strategies` | 确认 `freqtrade 2026.6`、20 币 120 组数据完整 |
| 2. 训练期因子探索 | 2026-12-01 08:32–08:34 | 容器内运行 `notebooks/eda_train.py` 与 `notebooks/eda_factors_train.py`（严格仅用 `< 2024-07-01` 数据） | 确认 4h 下动量/突破与资金费率套息低相关（0.09–0.14），组合净夏普 ~2.0+ 且 Beta ~0.05 |
| 3. 候选架构对比（默认参数） | 2026-12-01 08:35–08:41 | 分别对 `XSMomCarry4h`、`XSMomCarryVol4h`、`XSMomCarry1d` 运行 `causality` 与 `backtest --period combined` | 三者因果误差均为 `0.000e+00`；联合回测 `EP004ValidLoss`：`XSMomCarry4h` (-1.4545, tr=1.1975/va=1.4545) 显著优于 `XSMomCarryVol4h` (-1.0010) 与 `XSMomCarry1d` (-1.3524, tr=0.3873) |
| 4. Hyperopt 优化 | 2026-12-01 08:42–08:59 | `python .\run_freqtrade.py hyperopt --strategy XSMomCarry4h --epochs 200` | 耗时 16 分 26 秒，200/200 完成；原件：`hyperopt_results/strategy_XSMomCarry4h_2026-12-01_08-42-35.fthypt` 与 `hyperopt_trials.jsonl` |
| 5. 导出与高原选参 | 2026-12-01 08:59–09:01 | `python .\run_freqtrade.py export --model gemini_4_neon` + `python .\notebooks\analyze_hyperopt.py` | 200/200 匹配导出 `hyperopt_results.json`；避开训练偏弱的 Epoch 184（tr=0.552/va=2.492），选定稳健高原中心 **Epoch 121**（tr=1.055/va=2.233） |
| 6. 最终因果与三段复现回测 | 2026-12-01 09:02–09:07 | 将 Epoch 121 写入 `config.json`、`strategies/XSMomCarry4h.py`、`strategies/XSMomCarry4h.json`，依次运行 `causality` 与 `combined / train / valid` 回测 | 因果检查 `0.000e+00 [PASS]`；完全复现 Epoch 121 指标 |

---

## 3. 可复现的准确命令（PowerShell，工作目录为当前考场根目录）

```powershell
# 1. 环境与数据检查
python .\run_freqtrade.py version
python .\run_freqtrade.py list-data
python .\run_freqtrade.py list-strategies

# 2. 因果性检查（最终策略）
python .\run_freqtrade.py causality --strategy XSMomCarry4h

# 3. Hyperopt 优化（单轮 200 epochs，固定种子 42，20 进程，EP004ValidLoss）
python .\run_freqtrade.py hyperopt --strategy XSMomCarry4h --epochs 200
python .\run_freqtrade.py export --model gemini_4_neon

# 4. 最终参数三段独立与联合回测（固定 --cache none 与逐笔导出）
python .\run_freqtrade.py backtest --strategy XSMomCarry4h --period combined
python .\run_freqtrade.py backtest --strategy XSMomCarry4h --period train
python .\run_freqtrade.py backtest --strategy XSMomCarry4h --period valid

# 5. 指标核算（按 EP004ValidLoss 日频 PnL 口径）
python .\notebooks\eval_backtest.py --mode combined --strategy XSMomCarry4h --zip backtest_results\backtest-result-2026-12-01_09-04-11.zip
python .\notebooks\eval_backtest.py --mode train --strategy XSMomCarry4h --zip backtest_results\backtest-result-2026-12-01_09-05-47.zip
python .\notebooks\eval_backtest.py --mode valid --strategy XSMomCarry4h --zip backtest_results\backtest-result-2026-12-01_09-07-07.zip
```

---

## 4. 最终回测结果核对（独立回测 vs 联合回测拆分）

> **口径说明**：所有夏普均严格采用 `EP004ValidLoss.py` 定义——按平仓日归集 `profit_abs`、除以初始本金 `10000` 得到日收益率序列、无交易日补 0，并乘以 $\sqrt{365}$ 年化。`metrics.json` 填报**独立回测**（各段均从 10,000 USDT 起步，避免 TRAIN 复利放大 VALID 的绝对收益与换手），下表同时完整列出联合回测按 `2024-07-01 UTC` 平仓日拆分的结果以便与 `hyperopt_results.json` 直接核对。

| 指标 | TRAIN 独立 (`20210101-20240701`) | VALID 独立 (`20240701-20250630`) | 联合回测 TRAIN 拆分 | 联合回测 VALID 拆分 |
|---|---|---|---|---|
| 结果文件 | `backtest-result-2026-12-01_09-05-47.zip` | `backtest-result-2026-12-01_09-07-07.zip` | `backtest-result-2026-12-01_09-04-11.zip` | `backtest-result-2026-12-01_09-04-11.zip` |
| 日志文件 | `logs/20261201T090500537478Z_backtest.log` | `logs/20261201T090649904047Z_backtest.log` | `logs/20261201T090312370340Z_backtest.log` | `logs/20261201T090312370340Z_backtest.log` |
| 年化收益 (`ann_return`) | `0.2671` (+26.71%) | `0.5655` (+56.55%) | `0.2572` | `1.3669`（含复利基数放大） |
| 日频夏普 (`sharpe`) | **`1.1029`** | **`2.0802`** | **`1.0552`** | **`2.2333`** |
| 索提诺 (`sortino`) | `1.3894` | `2.6134` | `1.3230` | `2.8997` |
| 卡玛 (`calmar`) | `0.8913` | `8.4684` | `0.8585` | `12.8196` |
| 最大回撤 (`max_drawdown`) | `0.2996` (29.96%) | `0.0668` (6.68%) | `0.2996` | `0.1066` |
| 胜率 (`win_rate`) | `0.4431` | `0.4485` | `0.4416` | `0.4483` |
| 盈亏比 (`profit_factor`) | `1.1336` | `1.2402` | `1.1274` | `1.2537` |
| 年化换手 (`turnover_per_year`) | `142.99` | `134.02` | `141.92` | `309.27` |
| 总交易笔数 (`n_trades`) | `3473` | `1106` | `3456` | `1113` |
| 多单笔数 / 盈亏 (USDT) | `1774` / `+12967.01` | `566` / `+4284.14` | `1765` / `+12392.85` | `569` / `+10579.16` |
| 空单笔数 / 盈亏 (USDT) | `1699` / `-75.68` | `540` / `+1351.84` | `1691` / `-117.81` | `544` / `+3033.64` |
| 净资金费率收支 (USDT) | `+414.60` | `+26.46` | `+409.29` | `+67.83` |

- 联合回测 `EP004ValidLoss = -2.2333`（`train_sharpe=1.0552`, `valid_sharpe=2.2333`, `gap=0.0000`），与 `hyperopt_results.json` 中 Epoch 121 记录（`1.055 / 2.233`）完全一致。
- 最终因果检查日志：`logs/20261201T090246155691Z_causality.log`（`有效对比点=200`, `max |full - truncated| = 0.000e+00`, `[PASS]`）。
