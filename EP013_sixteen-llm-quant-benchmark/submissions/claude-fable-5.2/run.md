# run.md｜复现命令、过程与结果文件

- 选定策略类：`XSTrendCarry`（`strategies/XSTrendCarry.py`）
- 模型：claude-fable-5.2；随机种子：42
- 环境：冻结镜像 `sha256:87aa5c6d…278a6a`，Freqtrade 2026.6，Python 3.14.6，CCXT 4.5.61
- 运行日期：2026-12-07（UTC），全部通过 `run_freqtrade.py` 或同一镜像的只读挂载容器执行
- 最终参数（记录在 `config.json` → `strategy_params.XSTrendCarry.buy`，与策略类默认值一致）：
  `n_side=4, exit_buffer=4, rebal_hours=8, win_scale=1.1, w_fund=1.3, w_range=0.8`

## 1. 复现最终结果

在考场根目录的 PowerShell 中执行。先设置 UTF-8 输出：中文 Windows 控制台默认 GBK，Freqtrade 的表格字符会让封装脚本在重定向输出时报编码错误。

```powershell
$env:PYTHONUTF8 = "1"
```

```powershell
python .\run_freqtrade.py backtest --strategy XSTrendCarry --period train
```

```powershell
python .\run_freqtrade.py backtest --strategy XSTrendCarry --period valid
```

```powershell
python .\run_freqtrade.py backtest --strategy XSTrendCarry --period combined
```

```powershell
python .\run_freqtrade.py causality --strategy XSTrendCarry
```

回测必须一个一个顺序跑。导出文件名只精确到秒，并行启动会撞名并写坏 zip（我在第 3 步踩过一次）。

回测日志里应出现以下几行，证明参数确实从 `config.json` 加载：

```text
[XSTrendCarry] 从 config.json 加载 buy 参数: {'n_side': 4, 'exit_buffer': 4, 'rebal_hours': 8, 'win_scale': 1.1, 'w_fund': 1.3, 'w_range': 0.8}
Found no parameter file.
Strategy Parameter: exit_buffer = 4
Strategy Parameter: n_side = 4
Strategy Parameter: rebal_hours = 8
Strategy Parameter: w_fund = 1.3
Strategy Parameter: w_range = 0.8
Strategy Parameter: win_scale = 1.1
```

`strategies/` 下不能有 `XSTrendCarry.json`。Freqtrade 会优先读这个文件并覆盖 config 里的参数；Hyperopt 结束时自动生成的那份（内容是第 77 轮）已移到 `hyperopt_results/round1_20261207/XSTrendCarry.autoexport_best_epoch77.json`。

预期结果：

| 回测 | 结果文件（`backtest_results/`） | 交易数 | 夏普（EP004ValidLoss 口径） |
|---|---|---|---|
| TRAIN 独立 20210101–20240701 | `backtest-result-2026-12-07_17-16-47.zip` | 1185 | 0.878 |
| VALID 独立 20240701–20250630 | `backtest-result-2026-12-07_17-17-21.zip` | 395 | 1.948 |
| 联合 20210101–20250630，按平仓日拆分 | `backtest-result-2026-12-07_17-19-22.zip` | 1174 / 398 | 训练 0.8415 / 验证 2.1405，loss −2.1405 |

联合回测拆分出的数字与 Hyperopt 第 83 轮的记录完全一致。独立 VALID 回测从 10000 USDT 和空仓起步，联合回测的验证段继承训练段的钱包和持仓，所以两者不同。`metrics.json` 的 train/valid 两块用独立回测，联合拆分结果放在 `objective_combined_split`。

重新生成 `metrics.json`（研究脚本在同一镜像里运行，数据只读挂载，容器禁用网络）：

```powershell
bash logs/research/dk.sh make_metrics.py backtest-result-2026-12-07_17-16-47.zip backtest-result-2026-12-07_17-17-21.zip backtest-result-2026-12-07_17-19-22.zip
```

## 2. 重新导出 Hyperopt 记录

`hyperopt_trials.jsonl` 已归档，随题导出器需要它在根目录：

```powershell
Copy-Item hyperopt_results\round1_20261207\hyperopt_trials.jsonl .\hyperopt_trials.jsonl
```

```powershell
python .\run_freqtrade.py export --model claude-fable-5.2
```

导出器的原始输出保存在 `hyperopt_results/round1_20261207/hyperopt_results.exporter_raw.json`（150 轮，150 轮都配上了 train/valid）。根目录的 `hyperopt_results.json` 在它的基础上把参数浮点误差舍入到 0.1（如 `1.2000000000000002` → `1.2`）、补了每轮 loss，并增加了来源、选参和非 Hyperopt 探索的披露字段；`model / n_epochs / trials` 三个规定字段不变。

## 3. 实际执行过程（UTC，2026-12-07）

每条 `run_freqtrade.py` 命令在 `logs/` 下都有 `.command.json / .log / .result.json` 三件套。

| 时间 | 动作 | 说明 / 结果 |
|---|---|---|
| 16:05 | `version`、`list-data` | 环境可用；20 币 × 4 周期 + 1h mark + funding_rate，2021-01-01 至 2025-06-29 |
| 约 16:06–16:14 | 研究脚本 r01–r04 | 1h 面板上的向量化模拟，共 307 个配置，输出含 train/valid/分年夏普 |
| 16:14 | 首次 TRAIN 回测 | 容器内回测完成（`…16-16-34.zip`），封装脚本打印时因 GBK 编码报错；设 `PYTHONUTF8=1` 后重跑 |
| 16:16 | TRAIN 回测，初始默认参数，止损 −0.5 | 夏普 1.166，2531 笔，止损触发 12 次 |
| 16:20–16:23 | 6 个变体并行回测 | 输出文件撞名损坏，移入 `backtest_results/_corrupt_parallel/` |
| 16:24 | `causality` | PASS（200 点，差异 0） |
| 16:24–16:34 | 6 个变体顺序重跑（仅 TRAIN） | 无止损 1.266；+50% 止盈 1.207；+30% 止盈 1.178；最长 7 天 1.242；两者叠加 1.180；最长 3 天 1.240 → 决定不设止损/ROI |
| 16:36 | 联合回测，初始默认参数，无止损 | 训练 1.266 / 验证 1.561（`…16-38-27.zip`）。这是 Hyperopt 之前唯一一次接触验证段的 Freqtrade 回测 |
| 16:39–17:12 | Hyperopt，150 轮，`-j 20`，`--random-state 42` | 33 分钟；最优第 77 轮 loss −2.4578 |
| 17:12 | `export` | 150 轮全部配对 |
| 17:13–17:14 | r07、r08 分析；归档 | 选定第 83 轮；jsonl 和自动导出的参数文件移入 `hyperopt_results/round1_20261207/` |
| 17:15–17:19 | 最终 TRAIN / VALID / 联合回测 | 见第 1 节 |
| 17:22 | `causality`、流水线因果测试、`list-strategies` | 均通过 |

Hyperopt 的准确命令（由封装脚本生成）：

```text
docker run --rm --pull=never --mount type=bind,source=<考场>,target=/freqtrade/user_data --mount type=bind,source=<data_dev>,target=/freqtrade/user_data/data,readonly --workdir /freqtrade sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a hyperopt --userdir /freqtrade/user_data --config /freqtrade/user_data/config.json --strategy XSTrendCarry --hyperopt-loss EP004ValidLoss --spaces buy --epochs 150 -j 20 --random-state 42 --timerange 20210101-20250630
```

即 `python .\run_freqtrade.py hyperopt --strategy XSTrendCarry --epochs 150`。

要原样重跑这次搜索，需要先把策略里 6 个参数的 `default=` 改回搜索时的初始值（`n_side=5, exit_buffer=3, rebal_hours=4, win_scale=1.0, w_fund=1.0, w_range=1.0`）。现在的默认值已改成最终参数。默认值是否影响采样器的起点我没有验证，所以不保证改不改都能逐轮复现。

## 4. 探索次数（完整披露）

| 类别 | 次数 | 是否看到验证段 | 记录 |
|---|---|---|---|
| Hyperopt | 150 轮，1 次搜索（预算 2000） | 是 | `hyperopt_results/strategy_XSTrendCarry_2026-12-07_16-39-31.fthypt`、`round1_20261207/hyperopt_trials.jsonl` |
| 研究模拟器配置 | 307（r01：52，r02：133，r03：55，r04：67） | 是，输出里打印了 valid 夏普 | `logs/research/r0*.py` 和对应 `.out` |
| Freqtrade 联合回测（搜索前） | 1 | 是 | `backtest-result-2026-12-07_16-38-27.zip` |
| Freqtrade 仅 TRAIN 回测 | 8 次有效（另 6 次损坏的重复） | 否 | `backtest_results/` |
| 最终复现回测 | 3 | 是，但不再改参数 | 见第 1 节 |

计算 DSR 时应按 150 + 307 + 1 = 458 次计。研究脚本的 `.out` 是交卷前用同样的脚本重跑保存的（最初运行时只打印到终端），结果是确定性的。

没有换过策略家族，没有第二轮 Hyperopt，没有读取考场和 `data_dev` 之外的任何目录，没有联网下载行情（研究容器 `--network none`）。

## 5. 文件清单

交卷文件（根目录）：`config.json`、`run.md`、`metrics.json`、`hyperopt_results.json`、`design.md`、`self_assessment.md`；策略 `strategies/XSTrendCarry.py`。

工作文件：

- `hyperopt_results/`：原始 `.fthypt`（405 MB）、`hyperopt_tickerdata.pkl`、`round1_20261207/`（jsonl、导出器原始输出、控制台日志、自动导出的第 77 轮参数文件）。
- `backtest_results/`：全部回测导出；`_corrupt_parallel/` 是撞名损坏的 6 组文件。
- `logs/`：封装脚本的命令/日志/结果记录。
- `logs/research/`：研究与核对脚本。`dk.sh` 是容器入口；`common.py` 公共函数；`r01`–`r04` 因子研究；`r05_causality.py` 流水线因果测试；`r06_reconcile.py` 成交与模拟器对账（持仓格子一致率 99.88%）；`r07`、`r08` Hyperopt 分布与簇分析；`r09_final_diag.py` beta、盯市夏普、敞口；`bt_metrics.py`、`make_metrics.py` 指标计算；`research_variants.py.txt` 是止损/ROI 变体类的存档（已移出 `strategies/`）。

随题文件（`GOAL.md`、`README_FOR_MODEL.md`、`run_freqtrade.py`、`runtime.json`、`export_hyperopt.py`、`factor_causality_check.py`、`hyperopts/EP004ValidLoss.py`、`strategies/cross_sectional_base.py`、`strategies/ExampleXSMomentum.py`）均未修改。`config.json` 只新增了 `strategy` 和 `strategy_params` 两个键，资金、手续费、币种、仓位数等统一约束未动。
