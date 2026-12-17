# EP013 运行记录与独立复现指南｜RegimeCarryXSRP

## 1. 环境与数据边界核验摘要

- **工作目录**：当前考场根目录（`user_data`）
- **冻结容器镜像**：`sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a`（`freqtrade 2026.6`，`Python 3.14.6`，`CCXT 4.5.61`）
- **固定交易范围**：`config.json` 中预设的全部 20 个 USDT 永续合约（逐仓模式，固定杠杆 `1.0x`，初始资金 `10000 USDT`，每侧手续费 `fee = 0.0006`）
- **开发数据实际边界（据容器挂载日志实测）**：
  - `4h` 永续 OHLCV：`2021-01-01 00:00:00 UTC` 至 `2025-06-29 20:00:00 UTC`（覆盖至 `2025-06-30 00:00:00 UTC` 独占边界前最后一根完整 `4h` K 线）
  - `1h` 资金费率（`funding_rate`）：`2021-01-01 00:00:00 UTC` 至 `2025-06-29 16:00:00 UTC`（每 8 小时结算一次，Freqtrade 回测引擎自动结合 `1h-mark` 计入每笔交易的 `funding_fees` 与 `profit_abs`）
- **最终选定策略类名**：`RegimeCarryXSRP`（位于 `strategies/RegimeCarryXSRP.py`，配套参数文件 `strategies/RegimeCarryXSRP.json` 与 `config.json` 完全同步）

---

## 2. 一键独立复现命令（PowerShell）

在当前考场根目录下直接按顺序执行以下命令，即可精确复现环境检查、因果验证及全部训练/验证/联合回测结果：

```powershell
# 1. 环境、数据清单与策略加载检查
python .\run_freqtrade.py version
python .\run_freqtrade.py list-data
python .\run_freqtrade.py list-strategies

# 2. 因果性（无未来函数）自动截断检验
python .\run_freqtrade.py causality --strategy RegimeCarryXSRP

# 3. 最终选定参数独立回测（TRAIN / VALIDATION / COMBINED）
python .\run_freqtrade.py backtest --strategy RegimeCarryXSRP --period train
python .\run_freqtrade.py backtest --strategy RegimeCarryXSRP --period valid
python .\run_freqtrade.py backtest --strategy RegimeCarryXSRP --period combined
```

若需重现 300 轮 Hyperopt 搜索与导出（注意：重跑前请先备份现有的 `.fthypt` 与 `hyperopt_trials.jsonl`）：

```powershell
python .\run_freqtrade.py hyperopt --strategy RegimeCarryXSRP --epochs 300
python .\run_freqtrade.py export --model gemini_4_carbon
```

---

## 3. 完整研发、验证与搜索时间线日志清单

所有命令均通过官方封装 `run_freqtrade.py` 执行，完整原始日志与退出码保存在 `logs/`，回测逐笔压缩包保存在 `backtest_results/`，探索期淘汰的对照策略归档于 `logs/exploratory_strategies/`：

| 阶段 | UTC 时间戳标识 | 执行动作与说明 | 关键结果摘要 | 对应日志 / 结果文件 |
|---|---|---|---|---|
| 环境检查 | `20261201T015907505504Z` | `version` 检查冻结镜像（首次沙箱拦截记录于 `015838`） | `freqtrade 2026.6` 正常响应 | `logs/20261201T015907505504Z_version.log` |
| 数据核查 | `20261201T015935561653Z` | `list-data` 核验 20 币周期与附加数据 | 120 组文件（30m/1h/4h/1d + 1h mark & funding_rate） | `logs/20261201T015935561653Z_list-data.log` |
| 策略枚举 | `20261201T015951858868Z` | `list-strategies` 检查初始脚手架 | `CrossSectionalBase`, `ExampleXSMomentum` | `logs/20261201T015951858868Z_list-strategies.log` |
| 冒烟基准 | `20261201T020033933053Z` | `ExampleXSMomentum` 验证期冒烟回测，核实费用与资金费率字段 | 10,122 笔，总收益 `-35.86%`，确认 `profit_abs` 已含 `funding_fees` | `backtest-result-2026-12-01_02-01-30.zip` |
| 初版验证 | `20261201T021303295661Z` / `021350` | `RegimeCarryXSRP` v1 因果检查 + 训练期回测（含 `-0.16` 窄止损） | 因果 `PASS`（误差 `0.000e+00`）；训练集 `+57.61%` | `backtest-result-2026-12-01_02-14-22.zip` |
| 止损消融 | `20261201T021715630577Z` | `RegimeCarryXSRP` v2 训练期回测（移除破对冲窄止损） | 训练集净收益升至 `+81.87%`，钱包夏普 `0.76` | `backtest-result-2026-12-01_02-17-47.zip` |
| 家族对照 1 | `20261201T021915913334Z` / `021938` | `XSRevCarry4h`（3日残差反转）因果检查 + 训练期回测 | 因果 `PASS`；5,369 笔，训练集 `-55.63%`，淘汰反转路线 | `backtest-result-2026-12-01_02-20-19.zip` |
| 家族对照 2 | `20261201T022151025905Z` / `022211` | `DualEngineTrendCarry4h`（个币时序硬门控）因果检查 + 训练期回测 | 因果 `PASS`；训练集 `+29.27%`，不及全池广度倾斜方案 | `backtest-result-2026-12-01_02-22-39.zip` |
| 广度升级 | `20261201T022657998448Z` / `022726` | `RegimeCarryXSRP` v3（加入全池广度倾斜与无条件周期重置）训练期回测 | 2022 熊市转正 `+17.7%`，回撤期缩短一半，钱包夏普升至 `0.84` | `backtest-result-2026-12-01_02-28-08.zip` |
| 机制定型 | `20261201T023144436189Z` / `023214` | `RegimeCarryXSRP` v4（自标准化费率 + 条件滞留轮换）因果与训练期回测 | 因果 `PASS`；**未调参训练集 `+98.82%`**，钱包夏普 `0.96`，EP004 夏普 `0.77` | `backtest-result-2026-12-01_02-32-57.zip` |
| 周期对照 | `20261201T023425021761Z` | `RegimeCarryXSRP1d`（1d 等比例缩放）训练期回测 | 训练集 `+69.14%`，回撤 `41.81%`，确认 `4h` 优于 `1d` | `backtest-result-2026-12-01_02-34-39.zip` |
| 调参前基线 | `20261201T023710775314Z` | 定型后首次运行验证集默认参数基线记录 | **未调参验证集 `+54.34%`**，EP004 夏普 `1.2230`，多空均盈利 | `backtest-result-2026-12-01_02-37-26.zip` |
| 参数搜索 | `20261201T023946994827Z` | `hyperopt --strategy RegimeCarryXSRP --epochs 300`（`seed=42`, `-j 20`） | 全部 **300 epochs** 完成（累计总使用 300/2000），298/300 训练夏普 > 0 | `hyperopt_results/strategy_RegimeCarryXSRP_2026-12-01_02-39-49.fthypt` |
| 结果导出 | `20261201T031132469642Z` | `export --model gemini_4_carbon` 导出全部试验记录 | 300/300 轮完整匹配 `train_sharpe` 与 `valid_sharpe` | `hyperopt_results.json` & `hyperopt_trials.jsonl` |
| 候选核验 | `20261201T031413` – `031733` | 独立回测对比第 182 轮（单看验证集极值）与第 117 轮（训练+验证帕累托最优） | 第 117 轮训练收益 `+199.97%`（回撤 `27.74%` vs 第182轮 `45.60%`），验证收益 `+80.27%` | `backtest-result-2026-12-01_03-17-46.zip` / `03-17-50.zip` |
| **最终固化与复现** | `20261201T032241` – `032447` | 固化第 117 轮参数至 `config.json`、`RegimeCarryXSRP.json` 及策略类默认值，重跑因果与三段标准回测 | **因果 `PASS`（200点误差 `0`）；三段回测 100% 精确复现** | 见下表最终交付结果文件 |

---

## 4. 最终交付回测结果文件与多口径指标对照表

> **口径说明**：
> 1. `metrics.json` 严格遵循题目要求，填写独立回测（`--period train` 与 `--period valid`，各自以初始资金 `10000 USDT` 独立启动）的指标，其中 `sharpe` 与 `sharpe_net_of_costs` 严格按原卷 `EP004ValidLoss._sharpe_daily` 定义计算（按交易 `close_date` 归集已扣除双边 `0.06%` 手续费及实盘资金费率后的净 `profit_abs`，除以 `10000`，补齐无交易日 `0.0`，乘以 $\sqrt{365}$ 年化）。
> 2. 同时在下方列出联合回测（`--period combined`）按平仓日切分口径及 Freqtrade 原生每日盯市钱包余额（`wallet_stats`）口径，供评测程序交叉核验：

| 指标项 | TRAIN 独立回测 (`20210101-20240701`) | VALID 独立回测 (`20240701-20250630`) | COMBINED 联合回测 (`20210101-20250630`) |
|---|---|---|---|
| **结果压缩包文件** | `backtest_results/backtest-result-2026-12-01_03-24-05.zip` | `backtest_results/backtest-result-2026-12-01_03-24-07.zip` | `backtest_results/backtest-result-2026-12-01_03-25-39.zip` |
| **运行日志文件** | `logs/20261201T032323761544Z_backtest.log` | `logs/20261201T032351611484Z_backtest.log` | `logs/20261201T032447096385Z_backtest.log` |
| **初始 / 期末资金 (USDT)** | `10,000.00` → `29,996.53` | `10,000.00` → `18,027.21` | `10,000.00` → `53,094.89` |
| **累计净收益率 / 年化复合收益率 (CAGR)** | `+199.97%` / `0.3817` (`38.17%`) | `+80.27%` / `0.8086` (`80.86%`) | `+430.95%` / `0.4621` (`46.21%`) |
| **成交总笔数（多单 / 空单）** | `1,441`（多 `812` / 空 `629`） | `418`（多 `221` / 空 `197`） | `1,855`（多 `1,031` / 空 `824`） |
| **多单净盈亏 / 空单净盈亏 (USDT)** | **`+19,551.16` / `+445.37`** | **`+5,826.23` / `+2,200.98`** | **`+36,532.61` / `+6,562.28`** |
| **EP004 平仓日口径年化夏普** | **`1.2738`**（联合切分：`1.2909`） | **`2.2208`**（联合切分：`2.1503`） | `1.4999` |
| **Freqtrade 每日盯市钱包夏普 / Sortino** | `1.3508` / `2.7203` | `1.6054` / `5.6668` | `1.3913` / `3.2002` |
| **最大相对回撤（钱包净值口径）** | `0.2774` (`27.74%`) | `0.1285` (`12.85%`) | `0.2025`（全段峰值回撤 `20.25%`，前段局部 `27.74%`） |
| **胜率 / 盈亏比 (Profit Factor)** | `0.4539` / `1.2661` | `0.4976` / `1.5927` | `0.4609` / `1.3737` |
| **年化双边换手倍数（对期初 / 期均权益）** | `98.76x` / `49.39x` | `73.16x` / `52.21x` | `124.09x` / `39.33x` |
| **已计入净资金费率收支 (USDT)** | `-965.35`（多 `-2934.22` / 空 `+1968.87`） | **`+9.53`**（多 `-172.86` / 空 `+182.39`） | `-942.91`（多 `-3454.95` / 空 `+2512.03`） |
