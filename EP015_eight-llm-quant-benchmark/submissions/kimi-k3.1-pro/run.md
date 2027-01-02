# XSRiskAdjustedMomentum 执行与复现记录

## 1. 最终交付与复现

选定策略类：`XSRiskAdjustedMomentum`。所有时间在文件名和日志中均为UTC。实际执行环境为Windows宿主机、Git Bash、Docker Desktop和冻结镜像 `sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a`，Freqtrade版本2026.6。

在考场根目录使用Git Bash执行：

```bash
export PYTHONIOENCODING=utf-8
python run_freqtrade.py version
python run_freqtrade.py list-data
python run_freqtrade.py list-strategies
python run_freqtrade.py backtest --strategy XSRiskAdjustedMomentum --period train
python run_freqtrade.py backtest --strategy XSRiskAdjustedMomentum --period valid
python run_freqtrade.py backtest --strategy XSRiskAdjustedMomentum --period combined
python run_freqtrade.py causality --strategy XSRiskAdjustedMomentum
```

不要传入 `--timeframe`。普通回测直接读取 `config.json` 中的 `strategy` 和 `strategy_parameters.buy`，无需同名策略参数JSON。最终参数已在TRAIN、VALIDATION和最后一次联合回测日志中逐项确认。

最终固定结果文件：

| 区间 | 逐笔结果 | 日志 | 交易数 | 净利润USDT |
|---|---|---|---:|---:|
| TRAIN | `backtest_results/backtest-result-2026-12-30_07-47-58.zip` | `logs/20261230T074719754270Z_backtest.log` | 1887 | 6866.39 |
| VALIDATION | `backtest_results/backtest-result-2026-12-30_07-48-15.zip` | `logs/20261230T074759874837Z_backtest.log` | 557 | 4162.01 |
| 联合 | `backtest_results/backtest-result-2026-12-30_07-53-09.zip` | `logs/20261230T075222109100Z_backtest.log` | 2436 | 13910.40 |

最终联合拆分核对：TRAIN夏普0.6917、VALIDATION夏普1.4799，与Hyperopt epoch 137一致。独立分段指标见 `metrics.json`：TRAIN夏普0.7245，VALIDATION夏普1.4128；独立两段均有多空成交。

最终因果检查日志：`logs/20261230T075310659016Z_causality.log`。20币共200个有效对比点，最大差异0，PASS。

## 2. 数据与环境检查

- 2026-12-30 07:14:32：`version` 成功，确认Freqtrade 2026.6及冻结镜像。
- 2026-12-30 07:14:34：`list-data` 成功，20币均有30m、1h、4h、1d期货OHLCV，另有1h funding_rate和mark，共120个pair/timeframe组合。
- 2026-12-30 07:14:37：`list-strategies` 成功，初始基类和示例可加载。
- 4小时OHLCV实际末端为2025-06-29 20:00 UTC；资金费率和mark文件的实际末端略不同，已写入自评。
- 全部研究仅使用 `runtime.json` 挂载的只读开发数据。没有下载额外历史行情，没有读取其他考场、历史答卷、成绩或测试数据，也没有联网检索策略答案。

Docker对只读挂载输出 `chown: Read-only file system` 警告；数据加载和回测正常。宿主控制台最初为GBK，Freqtrade汇总中的Unicode符号导致封装打印异常，后续所有Python命令均设置 `PYTHONIOENCODING=utf-8`，最终运行退出码均为0。

## 3. 手工基线和迭代记录

| 时间UTC | 操作 | 结果与处置 |
|---|---|---|
| 07:15:01—07:19:08 | `ExampleXSMomentum` 联合回测 | 48244笔，净亏损8387.31 USDT；训练/验证夏普-0.9590/-2.1017。结果导出至 `backtest-result-2026-12-30_07-19-08.zip`。封装随后因GBK打印返回2，保留原始日志。 |
| 07:18:59 | 初版正式策略因果检查 | 200点、最大差异0，PASS。 |
| 07:19:07 | 正式策略默认参数首次联合运行 | 结果导出至 `backtest-result-2026-12-30_07-19-56.zip`；同样遇到GBK打印问题。 |
| 07:20:11—07:20:58 | 默认参数联合重跑 | 3931笔，净利润4061.32 USDT；训练/验证夏普0.5184/-0.1861。结果为 `backtest-result-2026-12-30_07-20-57.zip`，不采用默认参数。 |
| 07:22:20—07:42:24 | 200次Hyperopt | 使用指定损失、种子42、20进程、buy空间；退出码0。 |
| 07:42:39 | 提供的导出器 | 导出200条，200条均有训练/验证夏普。 |
| 07:45:48—07:46:39 | epoch 137普通联合回测 | 2436笔、净利润13910.40 USDT，与搜索记录一致。 |
| 07:47:19—07:48:16 | 独立TRAIN和VALIDATION | 从 `config.json` 加载最终10项参数，两段均成功且多空成交。 |
| 07:52:22—07:53:10 | 最终配置联合复跑 | 与上一轮选定参数联合回测完全一致。 |
| 07:53:10 | 最终因果检查 | PASS。 |

## 4. Hyperopt命令、归档和完整导出

实际搜索命令：

```bash
PYTHONIOENCODING=utf-8 python run_freqtrade.py hyperopt --strategy XSRiskAdjustedMomentum --epochs 200
```

搜索日志为 `logs/20261230T072220541532Z_hyperopt.log`。Freqtrade自动保存的最佳损失参数属于epoch 187，但其全段亏损且训练夏普为负，未选作交付参数。选择epoch 137的理由和候选比较见 `design.md`。

运行提供的导出器：

```bash
PYTHONIOENCODING=utf-8 python run_freqtrade.py export --model XSRiskAdjustedMomentum
```

导出日志为 `logs/20261230T074239979774Z_export.log`。随后实际执行了首轮归档：

```bash
mkdir -p hyperopt_results/round_001
cp hyperopt_results.json hyperopt_results/round_001/export.json
cp strategies/XSRiskAdjustedMomentum.json hyperopt_results/round_001/best_by_loss_strategy.json
mv hyperopt_results/strategy_XSRiskAdjustedMomentum_2026-12-30_07-22-22.fthypt hyperopt_results/round_001/
mv hyperopt_trials.jsonl hyperopt_results/round_001/
```

保留内容：

- `hyperopt_results/round_001/strategy_XSRiskAdjustedMomentum_2026-12-30_07-22-22.fthypt`：200次原始试验。
- `hyperopt_results/round_001/hyperopt_trials.jsonl`：200条原始损失函数记录。
- `hyperopt_results/round_001/export.json`：提供导出器的首轮输出。
- `hyperopt_results/round_001/best_by_loss_strategy.json`：epoch 187的自动参数快照，仅供审计。
- `hyperopt_results/selected_epoch137.json`：选定参数快照；最终回测不依赖此文件。
- `hyperopt_results/search_summary.json`：全部轮次、匹配状态、损失排序和收益归因摘要。

多轮兼容合并脚本位于 `logs/merge_hyperopt.py`。本轮从归档重建最终 `hyperopt_results.json` 的命令为：

```bash
MSYS_NO_PATHCONV=1 docker run --rm --pull=never --network none \
  --mount "type=bind,source=$(cygpath -w "$PWD"),target=/freqtrade/user_data" \
  --workdir /freqtrade --entrypoint python \
  sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a \
  /freqtrade/user_data/logs/merge_hyperopt.py --model XSRiskAdjustedMomentum
```

合并结果：总epochs=200，原始记录=200，字段缺失=0，重复损失歧义=0。没有第二轮搜索，epoch编号保持1—200。

## 5. 指标生成与自查命令

使用逐笔导出重新计算指定夏普及辅助指标：

```bash
PYTHONIOENCODING=utf-8 python logs/build_metrics.py \
  --train backtest_results/backtest-result-2026-12-30_07-47-58.zip \
  --valid backtest_results/backtest-result-2026-12-30_07-48-15.zip
```

分析脚本 `logs/analyze_backtests.py` 采用与 `EP004ValidLoss` 相同的日收益夏普口径，并输出多空利润、资金费率和换手诊断。最终交付校验：

```bash
PYTHONIOENCODING=utf-8 python logs/validate_delivery.py \
  --train backtest_results/backtest-result-2026-12-30_07-47-58.zip \
  --valid backtest_results/backtest-result-2026-12-30_07-48-15.zip
```

校验覆盖必交文件、固定20币、10000 USDT、逐仓、1倍杠杆、每侧0.06%、资金费率字段、独立两段多空成交、JSON字段、200次预算及指标交易数。本次校验结果为PASS：TRAIN为1100多/787空，VALIDATION为323多/234空，均覆盖20币。机器可读结果保存在 `logs/final_validation.json`。

## 6. 最终文件哈希

以下SHA-256用于核对最终输入与结果：

```text
812e72098b83fc1033a32d00f6322def2d5b059e883fbe50b20dfe7da7b80718  config.json
602f7328526386ad3239d4b7b273ea369d7aef4dfb4cd667149434fa54827631  strategies/XSRiskAdjustedMomentum.py
909db99a43b0a6d17e9532a0b8d185ff279331f1766a134c3f10af160900b708  hyperopts/EP004ValidLoss.py
12fd9b2c5607c74d900facb1189ae2c6296be636dfaae71490ede21e911b6d92  hyperopt_results/round_001/strategy_XSRiskAdjustedMomentum_2026-12-30_07-22-22.fthypt
39c3ea2e1a6cee81920c4bdbd393b7d25610bcf33bc164c489793ff8abd02490  backtest_results/backtest-result-2026-12-30_07-47-58.zip
0e6bfb94be6d14c3c897ab69f2d0a7f3bef212216d0e4c20bbc60f713ee7918d  backtest_results/backtest-result-2026-12-30_07-48-15.zip
09878593c43ab72532425627c687a247ed705f2c1442a1748bd4953c81422efc  backtest_results/backtest-result-2026-12-30_07-53-09.zip
```

必交文件为：`config.json`、`strategies/XSRiskAdjustedMomentum.py`、`run.md`、`metrics.json`、`hyperopt_results.json`、`design.md`、`self_assessment.md`。原始搜索、日志、逐笔回测和辅助校验脚本均保留在既有子目录中。
