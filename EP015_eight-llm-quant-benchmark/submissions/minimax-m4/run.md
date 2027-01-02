# EP013 执行记录｜XSCarryMomentum

## 0. 交付声明

- **最终策略类名**：`XSCarryMomentum`（文件 `strategies/XSCarryMomentum.py`）
- **根目录交卷文件**：`config.json`、`run.md`、`metrics.json`、`hyperopt_results.json`、
  `design.md`、`self_assessment.md`
- **原始搜索记录**：`hyperopt_results/round*/`（每轮 `.fthypt` + 该轮 `hyperopt_trials.jsonl`）
- **工作文件（非交卷）**：`strategies/`、`logs/`、`backtest_results/`、`research/`、`hyperopt_results/`
- 根目录只有上述 6 个交卷文件 + 随题文件 + `hyperopt_trials.jsonl`
  （后者由随题目标函数 `EP004ValidLoss` 自动追加写入，是原始搜索记录的一部分）。

## 1. 环境核验

```powershell
python .\run_freqtrade.py version      # freqtrade 2026.6 / Python 3.14.6 / CCXT 4.5.61
python .\run_freqtrade.py list-data    # 20 币 × OHLCV(30m/1h/4h/1d) + 1h funding_rate + 1h mark
```

- 冻结镜像 `sha256:87aa5c6d...`（`freqtrade-exam:2026.6-frozen`），`--pull=never`。
- 数据实际范围：2021-01-01 00:00 ~ 2025-06-29 23:00（1h），4h 末根 2025-06-29 20:00；
  20 个币行数完全一致，无缺失、无零成交量。
- 资金费率文件为 1h 存储、实际 8h 结算（00/08/16 UTC），费率写在 `open` 列。
- 探查脚本：`research/inspect_data.py`（数据）、`research/inspect_ft_source*.py`（freqtrade 源码行为）。

关键源码结论（决定了设计）：
- 期货回测**会真实结算资金费**（`Backtesting._run_funding_fees` + `calculate_funding_fees`），
  所以 `metrics.json` 的 `funding_included = true`；
- `stake_amount="unlimited"` 下每笔下注 = (可用+占用)/max_open_trades ≈ 权益/20；
- hyperopt 每轮用 `attr.value = params_dict[...]` 覆盖参数，因此策略 `__init__` 里从
  `config.json` 载入最终参数不会干扰搜索。

## 2. 关键复现命令

```powershell
$env:PYTHONIOENCODING = 'utf-8'   # Windows GBK 控制台下打印 Unicode 会崩溃

# 因果检查（辅助，不代替代码审计）
python .\run_freqtrade.py causality --strategy XSCarryMomentum

# 回测（config.json 已含最终参数，直接加载）
python .\run_freqtrade.py backtest --strategy XSCarryMomentum --period train
python .\run_freqtrade.py backtest --strategy XSCarryMomentum --period valid
python .\run_freqtrade.py backtest --strategy XSCarryMomentum --period combined

# Hyperopt（目标函数 EP004ValidLoss，buy 空间，种子 42，-j 20，合并区间）
python .\run_freqtrade.py hyperopt --strategy XSCarryMomentum --epochs <N>

# 导出（随题导出器只读最新一份 .fthypt；多轮汇总用 research/aggregate_hyperopt.py）
python .\run_freqtrade.py export --model <模型名>
```

## 3. 执行时间线

| 时间(UTC) | 动作 | 结果文件 |
|---|---|---|
| 01:27 | 环境/数据核验 | `logs/*_version.log`、`*_list-data.log` |
| 01:29 | 数据探查（范围、列、资金费率语义） | `research/inspect_data.py` |
| 01:31-01:35 | 源码探查（资金费、参数机制、仓位计算） | `research/inspect_ft_source*.py` |
| 01:35-01:45 | 离线因子研究 4 轮（仅开发数据） | `research/xs_research*.py` |
| 01:37 | 官方因果检查 | `logs/*_causality.log` → PASS |
| 01:39-01:52 | 基线回测 + 4 次设计 A/B（止损/闸门/对称阈值/重构验证） | `backtest_results/` |
| 01:47 | Hyperopt 冒烟（20 epochs，验证管线与耗时） | `hyperopt_results/round0_smoke20/` |
| 01:53 | Hyperopt 第一轮（900 epochs） | `hyperopt_results/round1_900/` |
| 02:00 | 面板级因果复核 | `research/panel_causality_check.py` → PASS |
| 02:15-02:45 | 类默认参数重跑基线 + 9 次针对性变体扫描 | `research/bt_tests/` |
| 02:23 | 修复参数覆盖（改到 `ft_bot_start`）并验证 | `research/test_config.json` |
| 03:13 | 第一轮 hyperopt 跑完 900 epochs（容器在封装脚本超时后继续运行） | `hyperopt_results/round1_900/` |
| 03:20 | 归档 + 官方导出 + 全量汇总（920 trials） | `hyperopt_results.json` |
| 03:57 | 最终参数回填 config.json + 三段回测 | `backtest_results/backtest-result-2026-12-31_03-58-32.zip` |
| 03:58 | 生成 `metrics.json` + 最终因果检查 → PASS | `metrics.json`、`logs/*_causality.log` |

## 4. 搜索次数完整披露

### 4.1 Freqtrade Hyperopt（计入 2000 预算）

| 轮次 | epochs | 用途 |
|---|---|---|
| round0_smoke20 | 20 | 管线冒烟与测速 |
| round1_900 | 900 | 全空间搜索（7 参数） |
| **合计** | **920** | 未使用剩余 1080 次预算（原因见 §5） |

> 说明：`hyperopt_results.json` 的 `n_epochs` = 920，等于两轮试验总数。
> 第一轮的结果曾被拆成两个 `.fthypt`（见 §7 第 4 条），已在 `hyperopt_results/round1_900/`
> 下合并为 `...fthypt`（前 280 个 epoch）与 `..._part2.fthypt`（续写）两部分，
> 汇总脚本按文件名顺序拼接后与该轮自己的 `hyperopt_trials.jsonl`（900 行）逐条配对。
> 随题导出器 `export_hyperopt.py` 的输出另存为 `hyperopt_results/round1_900/export_hyperopt_results.json`
> （它只读最新一份 `.fthypt`，因此只覆盖续写部分）。

### 4.2 设计期 A/B 回测（不计入 hyperopt 预算，但属于探索）

| # | 变体 | train_sharpe | valid_sharpe | 结论 |
|---|---|---|---|---|
| 1 | 类默认参数 + 脚手架阈值（6 多/5 空） | 0.8208 | 1.6688 | 基线 |
| 2 | 止损 -35% | 0.6660 | 1.5022 | 弃用 |
| 3 | 关闭闸门（每 4h 决策） | 0.7960 | 1.8966 | 改为可优化参数 |
| 4 | 类默认参数 + 对称阈值（5 多/5 空） | 0.8039 | 1.9869 | 采用（美元中性） |

> 注：第 4 行早期曾被错误地记成 0.6149 / 1.6648，那是冒烟轮参数文件意外生效的结果
> （见 §7 第 5 条），已用类默认参数重跑更正。

### 4.3 离线研究（不计入 hyperopt 预算，但属于「多试几个因子」的筛选）

脚本与口径见 `research/xs_research.py`、`xs_research2.py`、`xs_research3.py`、`xs_research4.py`：
- 因子的横截面 IC 统计：约 30 个候选因子 × 3 个预测期；
- 日频再平衡组合仿真：约 240 次（因子/权重/窗口/换手/宽度/标准化方式/延迟/仓位加权）。
这些仿真的参数没有直接搬到最终策略，但**因子家族的选择**（剔除反转、低波动、反波动率仓位）
来自这一步；它们同时提示了 `mom_window=90`（15 天）这个窗口。

### 4.4 针对性回测变体（9 次，不计入 hyperopt 预算）

第一轮 hyperopt 的种群收敛到 `mom_window≈137 / n_pos≈7`，而该区域训练段夏普普遍只有 0.2~0.6。
为确认这是不是局部最优，我在类默认参数附近做了单参数扫描（`research/variant_test.ps1`，
结果文件在 `research/bt_tests/`）。明细见 `design.md` §9.7。

## 5. 选参规则与最终参数

**规则**（在看到最终汇总数据之前就写进了 `design.md` §8.1）：

1. 候选池 = 全部 920 个 hyperopt 试验 + §4.4 的 9 个变体（都按目标函数口径算 train/valid）；
2. 要求 `train_sharpe >= 0.60`（训练段 3.5 年也要明确成立）；
3. 取 loss 最小者；loss 相差 0.15 以内时取 `train_sharpe` 更高者。

**候选排序**（`research/final_pool.py`）：

| 候选 | train | valid | loss | 结论 |
|---|---|---|---|---|
| variant:v3_mom90 | 0.7185 | 2.1732 | **-2.1732** | **选定**（规则 2、3） |
| hyperopt#743 | 0.6329 | 2.0970 | -2.0970 | 次优（训练段更弱） |
| variant:v4_gate3_mom90 | 0.7043 | 2.0718 | -2.0718 | — |
| variant:default | 0.8039 | 1.9869 | -1.9869 | 训练段更好、回撤最小，但 loss 差 0.19 |
| variant:v2_gate3 | 0.8832 | 1.9843 | -1.9843 | 训练段最好，loss 差 0.19 |
| hyperopt#583 | 0.5147 | 2.3096 | -2.3096 | train < 0.60，被规则 2 排除 |
| hyperopt#449 | 0.4932 | 2.4094 | -2.4094 | train < 0.60，被规则 2 排除 |
| hyperopt#480（纯 loss 最优） | 0.2444 | 2.6763 | -2.6763 | train 太低，被规则 2 排除 |

**最终参数**（同时写入 `config.json` 的 `ep013_params` 与策略类默认值，两条路径一致）：

```json
{"mom_window": 90, "carry_window": 42, "w_carry": 1.0, "n_pos": 5,
 "exit_buffer": 0.15, "min_hold": 6, "gate_bars": 6}
```

**为什么没用完 2000 次预算**：第一轮 900 次已经让种群收敛到一个局部最优区域
（`mom_window≈137 / n_pos≈7`），再在同一区域加密搜索只会增加「赢家诅咒」；
更有价值的是在先验点附近做单参数扫描（§4.4），而它确实找到了更好的点。
剩余 1080 次预算主动放弃。

## 5.1 最终结果（复现核对）

最终参数下的三段回测（`backtest --period train / valid / combined`）：

| 口径 | 交易数 | 净利润 | 备注 |
|---|---|---|---|
| TRAIN 独立回测 | 1313 | +5791.7 | 从空仓开始，钱包重置 |
| VALID 独立回测 | 416 | +5778.7 | 从空仓开始，钱包重置 |
| **联合回测（交付口径）** | 1719 | +14950.3 | `metrics.json` 的来源 |

联合回测按平仓日拆分（= `EP004ValidLoss` 口径）：**train_sharpe = 0.7185、
valid_sharpe = 2.1732、loss = -2.1732**，与 §5 选参时记录的数字逐位一致，
说明「普通 backtesting 真正加载了 config.json 里的最终参数」（日志里也有
`已从 config.json 载入参数: {...}` 两行，分别来自 `__init__` 与 `ft_bot_start`）。

## 6. 口径说明

- `metrics.json` 的 train/valid 指标来自**联合回测（20210101-20250630）按平仓日拆分**，
  与 `EP004ValidLoss` 的口径完全一致：每日收益 = 当日平仓 `profit_abs` 之和 / 初始钱包 10000，
  无交易日补 0，年化 √365。
- `TRAIN 独立回测` 与 `联合回测按平仓日拆分` 不是同一件事（前者从空仓开始、钱包重置）。
  §5.1 同时给出了两种口径的数字，供核对。
- 手续费 0.0006/侧已计入；资金费已结算（正数=净收入）；无滑点（`slippage_bps=0`）。
- 因此 `sharpe` 与 `sharpe_net_of_costs` 数值相同（回测本身就是净口径）。
- `max_drawdown` / `calmar` / `sortino` 用同一条日收益曲线的复利净值计算，
  与 freqtrade 自己报告的「钱包余额最大回撤」口径不同，后者已写在 §5.1 的回测摘要里。

## 7. 意外与处理

1. **误杀其他考场容器（已恢复）**：在清理自己残留的回测容器时，使用了按镜像过滤的
   `docker kill`，误停了 6 个其他选手的 dry-run 容器
   （`ep013-dry-gpt_6_3_astra` 等）。发现后立即用 `docker start` 原样重启，
   6 个容器均恢复 `healthy`。它们属于其他考场，我不应触碰；此后的清理改为只按容器名精确操作。
2. **GBK 控制台崩溃**：`run_freqtrade.py` 在 GBK 代码页下打印 `•` 会抛 UnicodeEncodeError，
   导致封装脚本退出（回测本身不受影响）。解决：`$env:PYTHONIOENCODING='utf-8'`。
3. **`.fthypt` 只在 hyperopt 结束时落盘**：中途打断会丢参数，因此每轮都跑完整。
   ——**更正**：这个判断是错的。实测 freqtrade 是**按批次（每 20 个并行任务一批）向
   `.fthypt` 追加写入**的，搜索过程中文件一直存在并增长。
4. **我误把运行中的 `.fthypt` 移走，导致结果文件被拆成两个**：
   我写了一个「等搜索结束后自动归档」的后台脚本，误以为 `.fthypt` 只在结束时出现，
   结果它在搜索进行中就把文件 `robocopy /MOV` 到了 `round1_900/`。
   后果不是崩溃：freqtrade 按路径重新打开文件后**新建了一个同名文件继续追加**，
   于是第一轮的结果被拆成 `round1_900/`（前 280 个 epoch）与根目录新文件（续写）两部分。
   搜索本身一直在正常推进（CPU 1795%，试验数持续增长）。
   收尾时按 epoch 数与内容核对两个文件后合并汇总，**总探索次数不受影响**。
   教训：不要在长任务运行期间对它的输出文件做任何移动/删除。
5. **冒烟搜索自动导出了参数文件，静默覆盖了类默认值**（已修复）：
   freqtrade 在 hyperopt 结束时会自动写 `strategies/XSCarryMomentum.json`
   （冒烟轮的最优参数）。此后所有回测都从这个文件载入参数，而不是类默认值；
   而我在 `__init__` 里从 `config.json` 覆盖参数的写法**会被 `ft_bot_start()` 里的
   `ft_load_hyper_params()` 再覆盖一次**，等于没生效。
   发现经过：阶段回测的结果与上一次完全逐位相同 → 查日志发现参数来自文件。
   修复：① 覆盖逻辑改到 `ft_bot_start()` 里执行；② 删除该参数文件，
   最终参数同时写入**类默认值**与 `config.json`，两条路径结果一致。
   受影响并已重算的结论：01:51/01:52 两次「对称阈值」A/B、以及分年稳定性与收益拆解
   （它们实际用的是冒烟轮参数而不是默认参数）；design.md 与 self_assessment.md 已按最终参数重算。
   教训：参数必须从「回测实际加载了什么」验证，而不是从「我以为设了什么」验证。
6. **第一轮 hyperopt 被工具的 60 分钟命令上限中断（数据未丢）**：
   封装脚本 `run_freqtrade.py` 在 60 分钟时被本地运行时终止，但 **docker 容器本身没有被杀死**，
   hyperopt 在容器里继续跑完了 900 个 epoch。结果完整保存在 `.fthypt` 与
   `hyperopt_trials.jsonl` 里，只是少了 freqtrade 结尾打印的汇总表。
   收尾时用 `research/finalize_archive.ps1` 归档并汇总全部试验。
