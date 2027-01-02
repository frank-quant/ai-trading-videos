# EP015 · 8 款国产大模型同一道量化题

[查看完整报告](results/EP015_全量数据明细报告.md) · [下载 8 模型成绩表](results/EP015_全量明细汇总.csv) · [查看 24 模型合榜](results/EP015_中美24模型合榜.csv) · [查看统一考题](prompts/GOAL.md)

沿用 [EP013](../EP013_sixteen-llm-quant-benchmark/) 的考题、行情和 Freqtrade 环境，8 款国产模型各自设计、编写、调参并提交一份多空策略。交卷后统一在 **2025-07-01 至 2026-12-01 00:00 UTC** 的样本外窗口回测，覆盖 17 个完整自然月和期末结算。

同期 20 币等权大盘下跌 **43.99%**。8 份策略全部跑赢大盘，其中 3 份盈利。**MiniMax M4** 累计收益 **+21.48%**，盯市夏普 **1.23**，盯市最大回撤 **5.94%**。它在 24 模型合榜的收益和夏普均排第二，收益回撤比 **3.61** 排第一。

## 8 份答卷

点击模型名查看交卷目录，点击策略类名查看最终源码。每份策略独立使用 10,000 USDT，固定 20 币、逐仓 1 倍、单边手续费 0.06%，计入资金费。

| 排名 | 模型 | 策略与周期 | 累计收益 | 剔除 force_exit 后 | 盯市夏普 | 盯市回撤 | 盈利月 | 实付或折算 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | [MiniMax M4](submissions/minimax-m4/) | [`XSCarryMomentum`](submissions/minimax-m4/strategies/XSCarryMomentum.py) · 4h | +21.48% | +20.14% | +1.23 | 5.94% | 10/17 | ¥38.80 |
| 2 | [Kimi K3.2 Flash](submissions/kimi-k3.2-flash/) | [`XSDonchianBreakout`](submissions/kimi-k3.2-flash/strategies/XSDonchianBreakout.py) · 4h | +9.83% | +7.77% | +0.50 | 13.54% | 8/17 | ¥7.31 |
| 3 | [DeepSeek-V4.1-Flash](submissions/deepseek-v4.1-flash/) | [`Ep013XSResidualCarry`](submissions/deepseek-v4.1-flash/strategies/Ep013XSResidualCarry.py) · 4h | +9.65% | +8.63% | +0.39 | 14.44% | 8/17 | ¥10.08 |
| 4 | [Kimi K3.1 Pro](submissions/kimi-k3.1-pro/) | [`XSRiskAdjustedMomentum`](submissions/kimi-k3.1-pro/strategies/XSRiskAdjustedMomentum.py) · 4h | -2.49% | -2.99% | +0.02 | 19.73% | 7/17 | ¥26.80 |
| 5 | [GLM-5.4](submissions/glm-5.4/) | [`XsTrendCarry`](submissions/glm-5.4/strategies/XsTrendCarry.py) · 1d | -6.48% | -5.24% | -0.49 | 8.04% | 7/17 | ¥48.66 |
| 6 | [Hy4](submissions/hy4/) | [`XSBreakoutFunding`](submissions/hy4/strategies/XSBreakoutFunding.py) · 1d | -8.17% | -5.58% | -0.26 | 25.93% | 7/17 | ¥3.53 |
| 7 | [Qwen4-Max](submissions/qwen4-max/) | [`XSMomRev`](submissions/qwen4-max/strategies/XSMomRev.py) · 1d | -9.83% | -10.62% | -0.45 | 18.26% | 8/17 | ¥22.94 |
| 8 | [Doubao-Seed-2.2-Turbo](submissions/doubao-seed-2.2-turbo/) | [`XSMultifactorLS`](submissions/doubao-seed-2.2-turbo/strategies/XSMultifactorLS.py) · 4h | -22.02% | -21.93% | -0.76 | 34.47% | 6/17 | ¥9.23 |

**读表说明**　剔除列扣除退出原因为 `force_exit` 的交易损益。计费依据包括实付账单、积分折算和用量估算，详见[报告](results/EP015_全量数据明细报告.md)。Qwen4-Max 采用最终审计指定的第二次交卷 `02_qwen4_max_run2_diag`，首轮未计入。24 模型合榜只纳入两期主榜。

## 从哪里看起

| 想做什么 | 对应文件 |
|---|---|
| 用同一份题目测试模型 | [启动提示词](prompts/prompt.md) · [任务书](prompts/GOAL.md) · [考场说明](prompts/README_FOR_MODEL.md) |
| 研究选参和策略思路 | [各模型交卷目录](submissions/)中的 `design.md`、`run.md`、`self_assessment.md`、`metrics.json`、`hyperopt_results.json` |
| 核对样本外成绩 | [汇总 CSV](results/EP015_全量明细汇总.csv) · [完整 JSON](results/EP015_全量明细汇总.json) · [5,329 笔交易](results/EP015_样本外逐笔交易.csv) |
| 查看净值和每月表现 | [每日盯市净值](results/EP015_每日盯市净值曲线.csv) · [逐月宽表](results/EP015_逐月收益矩阵_宽表.csv) · [逐月长表](results/EP015_逐月明细_长表.csv) |
| 对照 EP013 的 16 款模型 | [合榜 CSV](results/EP015_中美24模型合榜.csv) · [合榜 JSON](results/EP015_中美24模型合榜.json) · [24 模型每日净值](results/EP015_中美24模型每日盯市曲线.csv) |

**原件说明**　考题、脚手架与部分模型输出保留原卷的 `EP013` 标识。每份答卷保留策略、交卷配置、已提交的同名参数文件及文档，另收录部分探索脚本和搜索记录。`metrics.json` 是模型自报的开发期成绩，样本外结果以 `results/` 为准。探索脚本可能引用原考场路径或中间文件。仓库不含行情、运行缓存、原始账单、会话日志或视频素材。

## 复跑一份答卷

查看报告和数据无需安装软件。复跑需要 Python 3.10+、Docker、本机已存在的 Freqtrade 2026.6 冻结镜像和对应行情。镜像 ID 见 [runtime.json](scaffold/runtime.json)，行情文件名与 SHA-256 见[校验清单](scaffold/data_sha256.json)。每套行情包含 20 币的 30m、1h、4h、1d 合约 K 线，以及 1h 标记价格和资金费率文件。

在本期目录下运行以下命令，将示例路径替换成包含 `binance/futures/` 的行情根目录。默认只校验文件、创建独立临时目录并打印 Docker 命令。加上 `--run` 才会执行回测。

```powershell
# 验证期，使用开发行情
python scaffold/replay.py XSCarryMomentum --period valid --data "D:/data_dev"

# 样本外，使用含预热历史的完整评测行情
python scaffold/replay.py XSCarryMomentum --period holdout --data "D:/data_eval" --run
```

将 `XSCarryMomentum` 换成表中任一策略类名即可切换答卷。[复跑脚本](scaffold/replay.py) 会复制对应的 `config.json`、策略源码、同名参数文件和[共享脚手架](scaffold/)，回测归档写入所打印目录的 `backtest_results/`。原卷的 `base_config.json` 只供从零答题使用。

| 阶段 | Freqtrade 时间参数 | 行情清单 |
|---|---|---|
| `train` | `20210101-20240701` | data_dev |
| `valid` | `20240701-20250630` | data_dev |
| `combined` | `20210101-20250630` | data_dev |
| `holdout` | `20250701-20261201` | data_eval |

脚本固定使用 `--cache none`。可用回测归档中的逐笔损益核对累计收益。报告中的盯市夏普和回撤按每日盯市净值另算，详见[计算口径](results/EP015_全量数据明细报告.md)。

## 适用范围

8 份策略在这个下跌窗口内均为多头亏损、空头盈利。验证集 DSR 均低于 0.95，样本外盯市收益的双侧 p 值均高于 0.05。结果仅用于技术研究和教学，历史回测不代表未来表现，也不构成投资建议。
