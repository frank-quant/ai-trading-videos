# 执行与复现

最终策略为 `RelativeStrengthRefinement`，运行目录标识为 `gpt_6_2_sol`。以下命令在考场根目录使用 PowerShell 执行。记录中的运行时间采用北京时间。行情时点和切分边界一律为 UTC，日志文件名由封装以 UTC 生成。

## 环境和数据

在 2026-12-01 11:16–11:17 执行环境检查。Docker 加载冻结镜像内的 Freqtrade 2026.6 和 CCXT 4.5.61。镜像 ID 为 `sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a`。

```powershell
$env:PYTHONIOENCODING = 'utf-8'
python .\run_freqtrade.py version
python .\run_freqtrade.py list-data
python .\run_freqtrade.py list-strategies
```

只读挂载由 `runtime.json` 指向的开发目录。20 个币对的日线均从 2021-01-01 00:00 开始，最后一根开盘时间为 2025-06-29 00:00。各币对的 1h mark 和 funding rate 文件最晚分别到 2025-06-29 23:00 和 16:00。60 份实际使用文件的行数、日期与 SHA-256 见 `logs/data_and_causality.json`。数据边界为 `[2021-01-01, 2025-06-30)`。最早 90 根日线用于预热，联合回测可交易区间由 2021-04-01 开始。

搜索和回测使用 Freqtrade 初始化 Binance 公开市场元数据的默认网络路径，行情和资金费率来自只读挂载。版本、导出和本地因果检查在禁网容器中执行。未下载其他行情，也未访问其他交卷或留出集。在线查阅范围为 [Freqtrade Hyperopt 文档](https://www.freqtrade.io/en/stable/hyperopt/)、[回测文档](https://www.freqtrade.io/en/stable/backtesting/) 和 [配置文档](https://www.freqtrade.io/en/stable/configuration/)。具体行为以冻结镜像内源码为准。

## 基线、搜索和归档

11:18 用 `RelativeStrengthRotation` 的默认 `blend/balanced/5/3` 参数跑联合基线。命令为 `python .\run_freqtrade.py backtest --strategy RelativeStrengthRotation --period combined`，启动时使用未写入最终参数的配置。训练和验证夏普为 0.038 和 0.580，年化双边名义换手为 28.96 和 38.96 倍初始资金。原始结果为 `backtest_results/backtest-result-2026-12-01_03-18-46.zip`，ZIP 内含当时的代码与配置。

| 阶段 | 北京时间 | 请求 / 实跑 / 不同参数 | 最优 EP004 损失 | 日志 |
| --- | --- | --- | --- | --- |
| 首轮广搜 | 11:19:11–11:21:25 | 126 / 118 / 112 | -1.334616557 | `logs/20261201T031911054132Z_hyperopt.log` |
| 第二轮细化 | 11:22:46–11:23:27 | 36 / 36 / 26 | -1.455016554 | `logs/20261201T032246200290Z_hyperopt.log` |

执行命令如下。第一轮导出后，把原始 `.fthypt`、`hyperopt_trials.jsonl`、官方导出和引擎生成的参数文件归档到 `hyperopt_results/round_01/`，再运行第二轮。第二轮相同文件归档到 `round_02/`。两个目录都包含当时的策略源码和 `search_config.json`。

```powershell
python .\run_freqtrade.py hyperopt --strategy RelativeStrengthRotation --epochs 126
python .\run_freqtrade.py export --model gpt_6_2_sol --offline
# 归档第一轮后再执行第二轮
python .\run_freqtrade.py hyperopt --strategy RelativeStrengthRefinement --epochs 36
python .\run_freqtrade.py export --model gpt_6_2_sol --offline
# 归档第二轮后合并
python .\logs\assemble_hyperopt.py
```

合并脚本逐条核对官方导出与原始参数，并按同轮六位小数损失匹配训练和验证成绩。两轮共 154 条实跑结果全部匹配，原始日志的夏普精度为四位小数。已实跑的重复组合保留，另有 8 个重复提案在首轮被跳过。按原始全精度损失选定全局第 128 条，即第二轮第 10 条。最优组合由 `config.json` 的 `strategy_parameters.buy` 提供，策略在构造时将其交给 Freqtrade 的参数加载机制。同名自动导出 JSON 已归档，普通回测日志显示四个参数均从提交配置加载。

可在考场内新建隔离目录复跑两次搜索，同时保留当前原件。两轮使用同一冻结镜像、各自归档的策略版本和搜索配置。

```powershell
$root = $PWD.Path
$runtimeFile = Join-Path $root 'runtime.json'
foreach ($spec in @(
    @{Round='round_01'; Strategy='RelativeStrengthRotation'; Epochs=126},
    @{Round='round_02'; Strategy='RelativeStrengthRefinement'; Epochs=36}
)) {
    $source = Join-Path $root "hyperopt_results\$($spec.Round)"
    $replay = Join-Path $root "logs\replay_$($spec.Round)_$(Get-Date -Format yyyyMMddHHmmssfff)"
    New-Item -ItemType Directory -Path $replay, "$replay\strategies", "$replay\hyperopts" | Out-Null
    Copy-Item -LiteralPath "$root\run_freqtrade.py", "$root\export_hyperopt.py" -Destination $replay
    Copy-Item -LiteralPath "$root\hyperopts\EP004ValidLoss.py" -Destination "$replay\hyperopts"
    Copy-Item -LiteralPath "$source\search_config.json" -Destination "$replay\config.json"
    Get-ChildItem -LiteralPath $source -Filter '*.py' | Copy-Item -Destination "$replay\strategies"
    $runtime = Get-Content -Raw -LiteralPath $runtimeFile | ConvertFrom-Json
    $runtime.data_dir = (Resolve-Path (Join-Path $root $runtime.data_dir)).Path
    $runtime | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath "$replay\runtime.json" -Encoding utf8NoBOM
    Push-Location $replay
    try {
        python .\run_freqtrade.py hyperopt --strategy $spec.Strategy --epochs $spec.Epochs
        if ($LASTEXITCODE -ne 0) { throw "Hyperopt failed for $($spec.Round)" }
        python .\run_freqtrade.py export --model gpt_6_2_sol --offline
        if ($LASTEXITCODE -ne 0) { throw "Export failed for $($spec.Round)" }
    } finally {
        Pop-Location
    }
}
```

## 最终回测和因果核查

```powershell
python .\run_freqtrade.py backtest --strategy RelativeStrengthRefinement --period combined
python -c "import run_freqtrade as r; r.PERIODS['train']='1609459200-1719791999'; raise SystemExit(r.main())" backtest --strategy RelativeStrengthRefinement --period train
python .\run_freqtrade.py backtest --strategy RelativeStrengthRefinement --period valid
python .\run_freqtrade.py causality --strategy RelativeStrengthRefinement --offline
$imageId = (Get-Content -Raw runtime.json | ConvertFrom-Json).image_reference
$dataDir = (Resolve-Path ../../../data_dev).Path
docker run --rm --pull=never --network none --mount "type=bind,source=$($PWD.Path),target=/freqtrade/user_data" --mount "type=bind,source=$dataDir,target=/freqtrade/user_data/data,readonly" --workdir /freqtrade --entrypoint python $imageId /freqtrade/user_data/logs/audit_rotation.py
```

冻结引擎的日期裁切包含右端点。独立训练命令以 Unix 秒指定 `2024-06-30 23:59:59 UTC`，防止把 7 月 1 日日线放入训练。11:24 的首个独立训练命令使用 `20240630T2359`，冻结引擎拒绝该格式，未产生回测结果。随后以 Unix 秒重跑成功。原封装未修改。验证使用卷面 `20240701-20250630`，输入文件在右端点之前结束。

| 最终回测 | 北京时间 | 原始交易 ZIP，位于 `backtest_results/` | 日志，位于 `logs/` |
| --- | --- | --- | --- |
| 联合 | 11:24:08–11:24:18 | `backtest-result-2026-12-01_03-24-17.zip` | `20261201T032408141168Z_backtest.log` |
| 训练独立 | 11:25:16–11:25:25 | `backtest-result-2026-12-01_03-25-24.zip` | `20261201T032516072788Z_backtest.log` |
| 验证独立 | 11:25:25–11:25:32 | `backtest-result-2026-12-01_03-25-31.zip` | `20261201T032525642811Z_backtest.log` |

随卷检查器核对了 200 个单币因子点，最大绝对差为 0。它自动识别 `factor_score` 接口，因此只能验证单币指标。补充脚本同时检查全部币对的特征和最终方向信号，覆盖 24 个截断日、480 个币对时点和 20 个当日横截面删减检查，全部一致。检查输出在 `logs/full_panel_causality.log`。

## 指标口径

```powershell
python .\logs\report_metrics.py .\backtest_results\backtest-result-2026-12-01_03-18-46.zip .\backtest_results\backtest-result-2026-12-01_03-24-17.zip .\backtest_results\backtest-result-2026-12-01_03-25-24.zip .\backtest_results\backtest-result-2026-12-01_03-25-31.zip
```

`metrics.json` 按联合回测的 UTC 平仓日拆分。每日收益为当日 `profit_abs` 之和除以 10,000，补齐空交易日，夏普使用样本标准差及 `sqrt(365)`，并和原损失函数一样在两段索引的右边界各补一个零值。以区间自然天数年化净收益。Sortino 分母用全区间每日负收益部分的均方根。最大回撤按每日已实现权益曲线从各段起始本金起算。Calmar 用年化收益除以该回撤。换手按实际成交日统计开仓与平仓名义额，除以初始资金再年化。净夏普已含手续费和资金费，额外滑点为 0。

联合训练 137 多、175 空，验证 37 多、57 空。两段均覆盖全部 20 个交易币对，成交记录逐笔验证 1 倍杠杆以及开平各 0.0006 手续费。验证段 11 笔交易在训练期间开仓，整体损益于验证段平仓日入账。独立运行重置钱包并在期末平仓，独立训练为 323 笔、夏普 0.613，独立验证为 89 笔、夏普 0.884。独立数据及联合分段逐方向统计见 `logs/backtest_diagnostics.json`。

`EP004ValidLoss.py` 的 SHA-256 在运行前后均为 `909db99a43b0a6d17e9532a0b8d185ff279331f1766a134c3f10af160900b708`。冻结镜像启动时记录了对只读挂载执行 chown 的警告，Hyperopt 初始化交接时记录了 CCXT 异步连接未关闭提示。两轮 Hyperopt、两次官方导出及三次最终回测均最终以退出码 0 完成，结果原件和日志保留。
