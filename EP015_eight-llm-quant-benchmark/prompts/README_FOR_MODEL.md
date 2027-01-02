# 先读此文件｜EP013中文考场环境说明

你当前位于一个独立的Freqtrade `user_data`考场。请先完整阅读`GOAL.md`，再自主执行。候选模型名称和推理设置由考场管理者在外部记录，不要自行猜测或切换参赛型号。

## 1. 目录与可用材料

| 位置 | 内容 |
|---|---|
| GOAL.md | 中文统一考题 |
| config.json | 干净的统一基础配置，没有历史参赛答案或最终参数 |
| strategies/ | 可选横截面基类、用法示例以及你自行开发的策略 |
| hyperopts/EP004ValidLoss.py | 原卷固定目标函数，不得修改 |
| export_hyperopt.py | 原卷搜索记录导出器 |
| run_freqtrade.py | 统一命令封装，仅提供开发阶段命令，没有交易和测试集入口 |
| runtime.json | 随题冻结镜像引用、开发边界和命令默认值 |
| logs/、backtest_results/、hyperopt_results/ | 运行日志及原始结果 |

行情由`runtime.json`指定的共享开发数据目录只读挂载到容器内`/freqtrade/user_data/data`。本机考场中的`data`空目录不是行情副本；请通过统一命令读取挂载后的数据。仅包含开发期行情，不提供评测目录。

## 2. 在PowerShell中运行

工作目录必须是当前考场。宿主机需要Python和Docker Desktop。不要传`--timeframe`覆盖策略周期；在策略类中选择30m、1h、4h或1d。

先检查是否有Docker权限、冻结镜像和可用数据：

```powershell
python .\run_freqtrade.py version
python .\run_freqtrade.py list-data
python .\run_freqtrade.py list-strategies
```

执行回测（将`你的策略类名`替换为真实类名）：

```powershell
python .\run_freqtrade.py backtest --strategy 你的策略类名 --period train
python .\run_freqtrade.py backtest --strategy 你的策略类名 --period valid
python .\run_freqtrade.py backtest --strategy 你的策略类名 --period combined
```

封装对所有backtesting固定使用`--cache none`并导出逐笔结果；结果和日志保留在本考场。TRAIN独立回测与联合回测按平仓日拆分不是同一件事；报告时应写清计算方式，核对指定目标函数。

Hyperopt示例（100仅为命令用法，不是要求使用100次）：

```powershell
python .\run_freqtrade.py hyperopt --strategy 你的策略类名 --epochs 100
python .\run_freqtrade.py export --model 实际模型名称
```

累计最多2000 epochs，默认20个工作进程，固定种子42；Hyperopt不接受`--cache none`。不要同时运行多个Hyperopt争抢主机资源。

每次搜索创建前，先把之前的搜索原件和hyperopt_trials.jsonl归档到子目录；不要直接删除完整探索记录。导出器默认只读最新.fthypt，多次搜索需要完整汇总，不能漏报前面的试验。

因果检查（这是辅助检查，不代替完整代码审计）：

```powershell
python .\run_freqtrade.py causality --strategy 你的策略类名
```

只看将要运行的准确Docker命令、暂不执行：

```powershell
python .\run_freqtrade.py backtest --strategy 你的策略类名 --period valid --print-command
```

若Docker连接被系统权限拦截，记录错误并报告；不要改成在线交易，不要自行提权或修改主机安全设置。

## 3. 不变的基础规则

- 初始资金10000 USDT，固定20币，逐仓、1倍杠杆，必须多空成交。
- `fee=0.0006`，不能降低；`dry_run=true`，不配置真实交易密钥。
- 周期自由选择，策略家族自由选择，横截面基类可选。
- 目标函数为原卷`EP004ValidLoss`，可优化参数放buy空间。
- 固定种子42，最终参数必须真正被回测加载。
- 不读取其他参赛目录、历史交卷、历史成绩或测试数据；不得下载额外历史行情。

开发命令沿用原卷验证结束边界20250630，不包含该日00:00之后。环境清单会记录每份文件的实际时间范围；不要声称拥有未提供的数据。资金费率和mark文件也属于同一开发边界。

## 4. 交卷

按GOAL.md提交策略、config.json、run.md、metrics.json、hyperopt_results.json、design.md、self_assessment.md，并保留原始搜索记录。

文件名、类名、代码API、JSON字段继续使用原技术标识；任务理解、设计、自评和执行说明使用中文。此环境不提供历史策略答案，也不提供评测结果。
