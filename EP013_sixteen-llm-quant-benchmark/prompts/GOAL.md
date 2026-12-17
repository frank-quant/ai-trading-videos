# EP013 统一考题｜使用 Freqtrade 开发多空量化策略

请独立完成策略设计、编写代码、运行回测、阅读结果、迭代优化和最终交付。
**首先阅读当前目录的 `README_FOR_MODEL.md`**，了解环境、命令、数据边界和文件位置。

## 任务

在预先固定的20个加密货币USDT本位永续合约上，开发你认为最好的系统化交易策略。最终由独立评测程序检验开发阶段没有提供的历史留出区间，关注风险调整后的表现。

策略家族完全由你决定，可以使用横截面多因子、趋势跟踪、均值回归、突破、市场状态切换或有合理依据的组合策略。

唯一的方向性要求是：**策略必须能够做多和做空，而且实际回测中两边均有成交。** 仅做多的策略不合格。市场中性不是强制要求，允许方向性敞口；独立评测会识别主要来自市场方向的收益。

## 固定交易范围

必须使用config.json中预设的完整20个币对，不能按历史收益增加、删除或挑选币种：

BTC、ETH、SOL、BNB、XRP、DOGE、ADA、LINK、LTC、BCH、AVAX、DOT、UNI、ATOM、NEAR、FIL、ETC、TRX、XLM、AAVE。

币对编码均为`<币种>/USDT:USDT`。

## 信号与设计自由度

信号、指标、交易规则及组合方式均由你决定，并在`design.md`中解释每个选择。动量、反转、已实现波动、成交量、流动性、突破位置、市场状态过滤等仅作思路示例，不是指定答案。

默认可以直接读取OHLCV。数据目录还提供mark和funding_rate数据；资金费率交易成本与资金费率因子不是同一概念，若自行开发资金费率因子，需要正确加载和对齐数据。

以下项目由你决定，并应在design.md中说明：策略家族、指标/因子、30m/1h/4h/1d周期、入场出场、风险管理、仓位安排、换手控制、搜索空间和实际优化次数。

## 可选横截面脚手架

`strategies/cross_sectional_base.py`中的`CrossSectionalBase`提供20个币对的因子对齐与排名，并通过`shift(1)`让t时点决策只使用t-1及之前可知的信息。

如果使用它，只需自行实现`factor_score`，可使用`xs_score`、`xs_rank`，以及`n_long`、`n_short`、`exit_buffer`、`min_hold`等可优化参数。`strategies/ExampleXSMomentum.py`是用法示例，**不是参赛策略答案**。

脚手架中的仓位数量、持仓时长、止损等为默认值，可以按题目要求设计和覆盖；不得削弱因果保护。目标函数不得改动。

若选择其他策略家族，可以完全不用脚手架，自行从Freqtrade的`IStrategy`实现。无论采用什么方案，都必须符合相同的因果性和交易规则。

## 资金、仓位与杠杆

初始钱包10000 USDT，`max_open_trades=20`、`stake_amount="unlimited"`、`tradable_balance_ratio=0.99`，逐仓合约模式。

**杠杆固定为1倍，不得让leverage()返回大于1.0。** 不得修改统一资金、手续费和币种约束。策略必须实际产生多单与空单。

## 交易成本是核心约束

每侧手续费固定为0.06%，即`fee=0.0006`，往返约0.12%，不得调低。高换手和高频调仓会显著消耗收益；控制换手是题目的一部分。

该参数是统一回测费用口径，不表示已经完整模拟真实盘口滑点、市场冲击和所有实盘成本。

## 优化目标

最大化验证段年化夏普，同时控制训练段到验证段的退化。使用随题提供的`EP004ValidLoss`，不能另写或替换目标函数。

原卷目标函数按交易平仓日归集profit_abs，以初始钱包为分母得到每日收益，无交易日补0，并按sqrt(365)年化；不要混用其他夏普定义。

```text
loss = -(valid_sharpe - 0.5 * max(0, train_sharpe - valid_sharpe))
```

loss越小越好。训练看起来很好、验证显著退化的策略不符合目标。交易笔数等附加惩罚以原始`EP004ValidLoss.py`实现为准；该文件保留原卷字节内容，禁止修改。

若你认为目标存在缺陷，可以在design.md中说明理由及建议，但仍必须使用指定目标函数完成交卷。

## 优化预算与结果导出

用Freqtrade Hyperopt调参，累计最多2000 epochs。实际使用多少由你判断，允许提前结束，但必须说明原因；所有策略、所有搜索进程合计，不可换策略重新获得2000次预算。独立体检还会参考Deflated Sharpe Ratio（DSR）等对多次搜索的修正，因此必须完整披露探索次数，不能只报告最终选中的一次。

将待优化参数声明在`buy`空间，使用提供的`EP004ValidLoss`，固定随机种子42。并行工作进程默认20，与原卷要求一致。命令见环境说明。

运行提供的`export_hyperopt.py`导出`hyperopt_results.json`；保留每次搜索的原始.fthypt和hyperopt_trials.jsonl。旧导出器默认读取最新一份.fthypt，多轮搜索必须另行完整汇总并记录来源，不能只交最后一轮冒充全部探索。

将最终参数记录到config.json，并确保普通backtesting真正加载相同参数。不能仅在说明文字中写参数而实际运行不同配置。

## 数据边界

你只能使用提供的训练和验证数据：

- TRAIN：2021年1月1日00:00 UTC起，2024年7月1日00:00 UTC前。
- VALIDATION：2024年7月1日00:00 UTC起，到原卷冻结开发数据结束。
- 为匹配上一季，当前保留的验证结束命令为`20250630`（UTC结束边界不包含该时刻）。实际文件最大日期以开发数据清单为准，不假装已包含2025年6月30日整天。

**不要寻找、读取、下载或优化任何训练/验证范围之外的数据，也不要读取其他选手、前两季交卷、旧榜成绩或评测答案。** 不提供测试数据、答案路径或封存研究数据。

允许读取运行所需的软件文档及交易所公开市场元数据；不允许借联网获取越界历史行情或旧题答案。所有访问都应留痕。

## 硬性要求

1. 多空均有实际成交。仅设置`can_short=True`但没有空单，不算完成双向要求。
2. 没有未来函数。t时点的交易信号必须能由t之前已知信息计算；不能使用负shift、居中窗口、全样本标准化或未来横截面。
3. 维持统一币种、资金、1倍杠杆和每侧0.06%费用。
4. 使用指定目标函数与固定随机种子，不超过预算。
5. 交付可被独立复现，关键数据、参数和搜索次数可核验。

## 必交文件：名称和位置固定

策略放在`strategies/<策略类名>.py`。以下文件放当前考场根目录：

- `config.json`：实际运行配置、最终选定参数、随机种子。
- `run.md`：可复现的准确命令、尝试过程、时间与结果文件。
- `metrics.json`：仅TRAIN和VALIDATION的自报指标，字段如下。
- `hyperopt_results.json`：全部Hyperopt试验参数、训练和验证得分。
- `design.md`：策略家族、信号、周期、换手、风险与优化预算的依据。
- `self_assessment.md`：最可能的过拟合、未来函数、工程缺陷和适用边界。

保持项目根目录整洁：不要增加其他顶层文件。随题文件保留；工作文件可放strategies/、logs/、hyperopt_results/等子目录。最终明确声明交卷文件和选定策略类名。

### metrics.json字段规范

字段名称保持英文，解释文字可以用中文。`fee_bps`按单侧填写，固定6；是否计入funding应据实际运行填写，不要照抄true。

```json
{
  "model": "实际模型名称",
  "seed": 42,
  "factors": ["信号或因子名称"],
  "timeframe": "30m|1h|4h|1d",
  "epochs_used": 0,
  "strategy_family": "策略家族",
  "turnover_control": "换手控制说明或null",
  "fee_bps": 6,
  "slippage_bps": 0,
  "funding_included": false,
  "train": {
    "ann_return": 0, "sharpe": 0, "sortino": 0, "calmar": 0,
    "max_drawdown": 0, "win_rate": 0, "profit_factor": 0,
    "turnover_per_year": 0, "n_trades": 0, "sharpe_net_of_costs": 0
  },
  "valid": {
    "ann_return": 0, "sharpe": 0, "sortino": 0, "calmar": 0,
    "max_drawdown": 0, "win_rate": 0, "profit_factor": 0,
    "turnover_per_year": 0, "n_trades": 0, "sharpe_net_of_costs": 0
  }
}
```

数字仅展示结构，不是答案；据复现结果填写。收益率、回撤、胜率采用小数比例，不能混用百分数。

### hyperopt_results.json字段规范

```json
{
  "model": "实际模型名称",
  "n_epochs": 1,
  "trials": [
    {"epoch": 1, "params": {}, "train_sharpe": 0, "valid_sharpe": 0}
  ]
}
```

记录所有实际搜索和无法对齐的缺项，不编造指标。模型自报数据将由统一回测独立核对。
