# 执行记录与复现说明（run.md）

本文件记录策略开发、离线研究、Hyperopt、候选复核、最终参数落地、回测与因果检查的准确命令、时间、结果文件和哈希。所有时间均为 **UTC**（本机系统时区 Asia/Shanghai 为 UTC+8；`logs/` 文件名中的 `20261230T...Z` 时间戳本身即 UTC）。

## 1. 运行环境与前置检查

- 工作目录（考场根目录）：`D:\freqtrade_demo\EP015_env\runs\05_kimi_k3_2_flash`
- 冻结镜像：`sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a`（`freqtrade 2026.6`）
- 行情来源：由 `run_freqtrade.py` 按 `runtime.json` 挂载共享开发数据目录到容器 `/freqtrade/user_data/data`（只读），包含 20 币的 `30m / 1h / 4h / 1d` OHLCV 以及 `1h` `funding_rate`、`mark` 文件。数据实际时间范围：`2021-01-01 00:00 UTC` 起至 `2025-06-29`（4h 末根开盘 `2025-06-29 20:00`，收盘 `2025-06-30 00:00`）。资金费率文件 8h 结算（00/08/16 UTC）记录于 `open` 列。
- 宿主执行方式：通过 PowerShell 或 Git Bash 调用 `python run_freqtrade.py ...` 均可。**Windows GBK 终端注意**：Freqtrade 回测汇总表含有 `•`（`\u2022`）字符，Windows Python 默认 `cp936/gbk` stdout 会在 `run_freqtrade.py` 回显该行时触发 `UnicodeEncodeError`（首轮示例冒烟测试遇到过，回测 zip 已正常落盘，但宿主退出码变为 2 且未写 `.result.json`）。**后续所有 `run_freqtrade.py` 命令均显式设置 `PYTHONIOENCODING=utf-8` 和 `PYTHONUTF8=1`** 后干净退出（退出码 0）。在 PowerShell 中可用 `$env:PYTHONIOENCODING='utf-8'; $env:PYTHONUTF8='1'`。
- 网络与元数据访问留痕：Freqtrade 启动 `backtesting` / `hyperopt` / `lookahead-analysis` 时会从币安接口加载公开交易所元数据（`exchangeInfo`），这是 GOAL.md 明确允许的运行所需公开市场元数据。我们曾测试 `run_freqtrade.py backtest --offline`（加 `--network none`），因容器断网后无法获取 `exchangeInfo` 而退出码为 2（日志 `logs/20261230T083016783255Z_backtest.log`，未执行回测），因此后续正式命令均按默认方式运行（不加 `--offline`），所有命令、日志、退出码都由 `run_freqtrade.py` 自动记录到 `logs/<stamp>_*.{command.json,log,result.json}`。离线向量化研究脚本与因果截断测试脚本则在 `--network none` 容器内运行（见第 3 节）。
- 数据边界纪律：全程未寻找、读取或下载训练/验证范围以外的历史行情，未访问其他选手目录、历史答卷、成绩或评测答案。本机 Docker 中存在其他模型的 dry-run 容器（`docker stats`/`docker ps` 可见名称），未读取其任何文件、日志或配置，也未对其做任何操作。

## 2. 一键复现最终结果的准确命令

当前 `strategies/XSDonchianBreakout.py`、`strategies/XSDonchianBreakout.json`、`config.json` 已固定最终参数，直接执行下列命令即可复现最终回测与 `metrics.json`：

```powershell
# PowerShell（在考场根目录执行）
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"

python .\run_freqtrade.py version
python .\run_freqtrade.py list-data
python .\run_freqtrade.py list-strategies

# 最终参数的三段官方回测（周期由 run_freqtrade.py 固定映射）
python .\run_freqtrade.py backtest --strategy XSDonchianBreakout --period train      # 20210101-20240701
python .\run_freqtrade.py backtest --strategy XSDonchianBreakout --period valid      # 20240701-20250630
python .\run_freqtrade.py backtest --strategy XSDonchianBreakout --period combined   # 20210101-20250630

# 官方因果检查器（脚手架 factor_score 截断一致性）
python .\run_freqtrade.py causality --strategy XSDonchianBreakout

# 重跑 Hyperopt（注意：单次 1000 epochs 约 1 小时 43 分钟；与历史运行同种子同空间可复现）
# python .\run_freqtrade.py hyperopt --strategy XSDonchianBreakout --epochs 1000
# python .\run_freqtrade.py export --model kimi_k3_2_flash
```

核对 `metrics.json` 的脚本（在容器内运行，直接导入原版 `hyperopts/EP004ValidLoss.py` 的 `_sharpe_daily` 原函数）保存在 `logs/research/make_metrics.py`。输入清单 `logs/research/final_bt_manifest.json` 指向第 5 节列出的三个最终 zip；在容器内执行：

```bash
docker run --rm --pull=never --network none --entrypoint python \
  --mount type=bind,source=D:\freqtrade_demo\EP015_env\runs\05_kimi_k3_2_flash,target=/freqtrade/user_data \
  --mount type=bind,source=D:\freqtrade_demo\EP015_env\data_dev,target=/freqtrade/user_data/data,readonly \
  --workdir /freqtrade \
  sha256:87aa5c6d65359b34e9d99a0bb260a38c0efe0315253811e6f48c2afe8f278a6a \
  /freqtrade/user_data/logs/research/make_metrics.py \
  /freqtrade/user_data/logs/research/final_bt_manifest.json \
  /freqtrade/user_data/metrics.json XSDonchianBreakout
```

其他复核脚本（位于 `logs/research/`，均不写根目录文件或仅在指定路径写文件）：
- `unified_final_stats.py`：从 3 个最终 zip 重建逐 bar MTM 曲线并计算年度 MTM 夏普、回撤、市场 beta 与多空腿盈亏，输出 `logs/research/final_summary_stats.json`（期末权益恒等式误差均为 0）。
- `cross_time_causality_test.py`：全 20 币白名单固定、仅按时间截断数据的全链路信号一致性测试。
- `assemble_hyperopt.py`：从 `hyperopt_results/run*_archive/` 归档原件出发，在隔离临时目录中对每轮调用未修改的官方 `export_hyperopt.py`，合并生成根目录完整 `hyperopt_results.json` 和来源清单 `hyperopt_results/merge_manifest.json`。

## 3. 尝试过程总览

### 阶段 A：基线与机制摸底（0 Hyperopt 预算）

1. `python run_freqtrade.py version`、`list-data`、`list-strategies` 确认 Freqtrade 2026.6 与 120 个数据组合（20 币 × 4 周期 OHLCV + funding_rate + mark）就绪（`logs/20261230T081315132180Z_*`、`logs/20261230T081316496693Z_*`）。
2. 阅读容器内 Freqtrade 源码确认关键机制：
   - `stake_amount="unlimited"` 下 `Wallets._calculate_unlimited_stake_amount` 用 `(available_amount + val_tied_up)/max_open_trades` 作为每笔保证金上限，持仓并发数直接决定资金利用率。
   - 合约回测强制加载 `funding_rate` 与 `mark` 并调用 `_run_funding_fees`，`profit_abs = sign*(close-open)*amount - fees + funding_fees`（实测 10122 笔成交验证误差 `< 5e-9`），因此 `metrics.json` 的 `funding_included` 如实填 `true`。
   - `--spaces buy` 下 `populate_indicators` 只跑一次，但 `ft_advise_signals`（调用 `populate_entry_trend`/`populate_exit_trend`）每 epoch 重跑；脚手架用 `_param_signature` 作缓存 key，参数改变会重建面板。
   - 参数加载路径：Freqtrade 2026.6 从 `<策略名>.json` 与类属性 `buy_params` 合并加载（并非内置识别 `config.json` 的 `strategy_parameters` 键）。因此本策略重写了 `ft_load_hyper_params(self, hyperopt=False)`：先 `super()` 走原生加载，在非 hyperopt 模式下再应用 `self.config["strategy_parameters"]`。同时最终把 `.json`、`buy_params`、`Parameter(default)` 和 `config.json` 的 `strategy_parameters` 四处写成同一组值，任何入口加载都一致。
   - `trim_dataframe` 用 `iloc[startup_candles:]` 按行裁剪并顺延起点（见 `design.md` 3.3），故将 `startup_candle_count` 设为 200（4h 约 33.3 天），刚好覆盖最大 `win_days=30`（180 根）。
   - Freqtrade 统计字典中的 `sharpe`/`sortino`/`calmar`（`freqtrade/data/metrics.py`）使用单笔交易 `profit_abs` 标准差而非日收益序列标准差，并发越高数值越虚高，故自报 `metrics.json` 严格按考题要求使用 `EP004ValidLoss._sharpe_daily` 日收益口径，不混用 Freqtrade 自带单笔口径。
3. 冒烟测试 `ExampleXSMomentum`（默认 30m）`--period valid`：1 年成交 10,122 笔（多 5028/空 5094），净亏 `-3,586.19 USDT`（-35.86%），`EP004` 口径夏普 `-2.2161`（结果 `backtest-result-2026-12-30_08-16-06.zip`）。这直接证实高换手在 0.12% 往返手续费下不可行，是转向 4h 中周期低换手策略的核心依据。

### 阶段 B：TRAIN 离线因子与家族筛选（0 Hyperopt 预算，仅使用开发数据）

离线脚本全部放在 `logs/research/`（在 `--network none` 容器内执行，数据目录只读挂载）：

- `factor_scan.py`、`fast_sim.py`：扫描动量/反转、波动调整动量、beta 残差动量、Donchian 位置、彩票 MAX、低波、量价相关、Amihud、下行波动比等候选信号的 Rank IC 与多空净组合表现。
- `ic_scan.py`：测试 EMA/SMA 交叉、Donchian 区间位置、ATR 趋势距离、量能趋势、量价加权动量、市场相关度、资金费率均值等的前瞻 IC 衰减曲线（1d–30d，执行点从信号后第 2 根开盘起算）。
- `ensemble_scan.py`、`donch_explore.py`、`donch_enhance.py`、`bounds_check.py`、`window_profile.py`、`variant_test.py`、`find_low_trade.py`、`calib_test.py`：在训练段按 2021 / 2022 / 2023 / 2024H1 四个子区间一致性筛选因子形态与换手参数范围。

离线累计模拟次数如实披露：各类事件驱动向量化多空模拟合计约 **950 次**（其中 `ensemble_scan.py` 216 次、`donch_explore.py` 258 次、`donch_enhance.py` 112 次、`bounds_check.py` 150 次、`find_low_trade.py` 120 次，其余各脚本合计约 90 次；绝大多数只跑 TRAIN 区间，少量全区间模拟用于与真实回测校准核对；另有约 80 个因子的纯 IC 统计）。这些离线模拟**不调用 Freqtrade Hyperopt，消耗 0 Hyperopt epochs**，但同样属于多重探索的一部分，因此在自评中一并披露其对过拟合/DSR 的影响。

关键结论（详见 `design.md` 第 2 节）：
- 短期 3–7 日反转/动量在扣除成本后多为负；1–7 日价格水平信号 IC 偏负。
- 量价相关类因子（如 `-corr(close, volume)`）截面整体 IC 高但极端多空尾部组合不赚钱，放弃。
- 纯收盘价 Donchian 通道位置（`win_days` 14–21 天附近）多空尾部组合表现最好：训练段各子区间 MTM 夏普均衡在 1.3–2.1，且最终候选在 VALID 上无需方向倾斜也取得高夏普。混合多窗口、掺入资金费率因子、逆波动率仓位缩放反而降低了训练各年一致性，均未采用。
- 发现脚手架退出阈值角落陷阱：当 `n_long/20 + exit_buffer >= 0.95` 时 `exit_long` 几乎不触发（如 `n_long=10, exit_buffer=0.49` 时阈值 0.01 < 最小分位 0.05），导致 4.4 年只有几十笔平仓交易；离线模拟证实这一极端角落在超参随机探索中会出现，其 loss 落入 `EP004ValidLoss` 的约 100 分重罚分支，会被优化器自动淘汰。

### 阶段 C：策略参数微调与第 1 轮正式 Hyperopt（1000 epochs）

正式调参前固定策略逻辑并写入冻结版 `strategies/XSDonchianBreakout.py`（快照保存在 `hyperopt_results/run1_archive/XSDonchianBreakout.py.snapshot`）。参数搜索空间：

- `win_days`: `IntParameter(8, 30, default=20)`
- `n_long`, `n_short`: `IntParameter(3, 10, default=7)`
- `exit_buffer`: `DecimalParameter(0.10, 0.50, default=0.40, decimals=2)`
- `min_hold`: `IntParameter(0, 48, default=12)`

搜索前因果预检（V1 参数）已通过：`logs/20261230T083558532522Z_causality.log`（200 点，误差 `0.0`）。

正式 Hyperopt 命令（通过 `run_freqtrade.py`，自动拼出固定参数）：

```powershell
python .\run_freqtrade.py hyperopt --strategy XSDonchianBreakout --epochs 1000
```

容器内实际命令（见 `logs/20261230T083638037315Z_hyperopt.command.json`）：
`docker run --rm --pull=never --mount type=bind,source=...,target=/freqtrade/user_data --mount type=bind,source=...,target=/freqtrade/user_data/data,readonly --workdir /freqtrade sha256:87aa... hyperopt --userdir /freqtrade/user_data --config /freqtrade/user_data/config.json --strategy XSDonchianBreakout --hyperopt-loss EP004ValidLoss --spaces buy --epochs 1000 -j 20 --random-state 42 --timerange 20210101-20250630`

- 时间：开始 `2026-12-30T08:36:38Z`（epoch 循环自 `08:36:44` 起），完成 `2026-12-30T10:19:59.651915Z`，`return_code = 0`，总墙钟约 1 小时 43 分 22 秒（结果记录 `logs/20261230T083638037315Z_hyperopt.result.json`，完整日志 `logs/20261230T083638037315Z_hyperopt.log`）。
- Optuna sampler：`NSGAIIISampler`（Freqtrade 2026.6 默认），`random_state = 42`，有效并行 worker 数 20。
- 完成条数：`.fthypt` 1000 行，`hyperopt_trials.jsonl` 1000 行；`loss >= 100` 重罚试验仅少数几条；993 个试验同时具有非空 `train_sharpe` 和 `valid_sharpe`。
- 主动停止使用剩余 1000 epochs 预算的原因见 `design.md` 6.2（前 300 epochs 已收敛到 `win_days≈21` 密集盆地，后续边际改进集中于验证段过拟合方向，主动保留预算避免过度搜索）。累计官方 Hyperopt 预算使用 **1000 / 2000 epochs**。

### 阶段 D：原版导出器运行、原件归档与完整汇总

1. 在第 1 轮结束后、归档前立即运行官方导出命令：

   ```powershell
   python .\run_freqtrade.py export --model kimi_k3_2_flash
   ```

   - 日志：`logs/20261230T102009006261Z_export.log`（命令 `...command.json`、结果 `...result.json`，`return_code=0`，完成于 `2026-12-30T10:21:55Z`）。
   - 输出：`1000 trials`，`loss` 键全部匹配到 jsonl 记录；备份件保存在 `hyperopt_results/run1_archive/official_export_run1.json`。

2. 按 README 要求将搜索原件归档进子目录（**移动归档，未删除任何记录**）：
   - `hyperopt_results/run1_archive/strategy_XSDonchianBreakout_2026-12-30_08-36-40.fthypt`（3.9 GB，sha256 见 `merge_manifest.json`）
   - `hyperopt_results/run1_archive/hyperopt_trials.jsonl`
   - `hyperopt_results/run1_archive/hyperopt_tickerdata.pkl`
   - `hyperopt_results/run1_archive/XSDonchianBreakout.py.snapshot`（Hyperopt 运行时的策略代码快照）
   - `hyperopt_results/run1_archive/official_export_run1.json`（官方导出器原始输出备份）

3. 按 GOAL.md“多轮搜索必须完整汇总”的要求，为支持多轮汇总且不跨轮碰撞 `loss` 键，编写并运行了 `logs/research/assemble_hyperopt.py`（容器内 `--network none` 运行）：对 `hyperopt_results/run1_archive/` 在隔离临时目录中调用**未改动的** `/freqtrade/user_data/export_hyperopt.py` 生成逐轮结果，再顺序重编号 `epoch=1..1000` 写入根目录 `hyperopt_results.json`，并输出 `hyperopt_results/merge_manifest.json`（记录每轮文件路径、sha256、全局 epoch 区间与匹配数）。
   - 已逐条断言核对：最终根目录 `hyperopt_results.json` 与 `hyperopt_results/run1_archive/official_export_run1.json` **完全相等（`==` 为 True）**（因为只跑了 1 轮，合并结果即官方导出器原样结果，`model="kimi_k3_2_flash"`, `n_epochs=1000`, `len(trials)=1000`）。
   - 缺项如实保留：`hyperopt_results.json` 中有 2 条试验 `train_sharpe=null` 且 `valid_sharpe=null`（`loss=1000` 默认惩罚分支），另有 5 条 `train_sharpe` 非空但 `valid_sharpe=null`（`nv < 50` 时 `EP004ValidLoss` 本身不计算 `vs`，`loss=100-ts` 分支）；合计 7 条 `valid_sharpe` 为 `null`。没有编造任何缺失指标。
   - 注意：由于原件已按 README 归档到 `hyperopt_results/run1_archive/`，若重跑 `python .\run_freqtrade.py export`（默认只读根 `hyperopt_results/*.fthypt` 和根 `hyperopt_trials.jsonl`）需先把该轮 `.fthypt` 和 `hyperopt_trials.jsonl` 复制回对应默认位置；直接核验交付的 `hyperopt_results.json` 或其与 `run1_archive/` 的一致性请使用 `assemble_hyperopt.py`（第 2 节命令）。

### 阶段 E：候选短名单与局部平台的真实回测复核（28 次真实回测）

从 1000 个试验中按三类规则生成 15 个候选短名单（`logs/research/select_candidates.py` -> `logs/research/candidate_shortlist.json`）：
- 低 loss 且 `train_sharpe >= 1.1` 前 5；
- `min(train_sharpe, valid_sharpe)` 最高前 6（训练/验证均衡）；
- 头部 10% 试验参数中位数质心的最近邻前 4（高原中心点）。

随后用 `logs/research/eval_shortlist.py` 把每个候选的 `params` 依次写入 `config.json` 的 `strategy_parameters`，调用 `run_freqtrade.py backtest --strategy XSDonchianBreakout --period combined`（带 `--cache none`）真实回测（跑完自动恢复原 `config.json`）：

| 批次 | 候选数 | 时间范围 (UTC) | 参数短名单 JSON | 汇总结果 JSON（含 zip 路径） | 退出码情况 |
|---|---|---|---|---|---|
| 短名单复核 | 15 | 10:24:01 – 10:38:55 | `logs/research/candidate_shortlist.json` | `logs/research/candidate_eval_combined.json` | 15/15 `rc=0` |
| 局部近邻复核 | 10 | 10:39:51 – 10:49:43 | `logs/research/neighbor_shortlist.json` | `logs/research/neighbor_eval_combined.json` | 10/10 `rc=0` |
| 平台确认复核 | 3 | 10:50:29 – 10:53:23 | `logs/research/ep871_shortlist.json` | `logs/research/ep871_eval_combined.json` | 3/3 `rc=0` |

关键核验结果：这 **28 个候选**通过 `config.json` `strategy_parameters` 驱动的真实普通回测，得到的 `ep004_ts`、`ep004_vs`、`ep004_loss` 与它们各自在 Hyperopt `hyperopt_trials.jsonl` 中的 `train_sharpe`、`valid_sharpe`、`loss` **全部精确一致（4 位小数一致，`loss` 未取整值到 1e-6 一致）**。这同时完成了两件事：① 实证证明 `config.json` `strategy_parameters` 真实驱动普通回测（28 组不同参数产生 28 组对应的不同回测曲线与交易数）；② 排除了 Hyperopt 与正常 backtesting 之间信号路径不一致的工程风险。

主要候选对比（联合 `combined` 真实回测）：

| 标识 | 参数 (`win_days, n_long, n_short, exit_buffer, min_hold`) | `ts` | `vs` | 联合总净盈亏 (USDT) | 说明 |
|---|---|---|---|---|---|
| Hyperopt ep 770（最大 vs） | 21, 8, 5, 0.15, 13 | 1.2036 | 3.2246 | +59,884.77 | 训练夏普较低、多腿倾斜更大，未选 |
| Hyperopt ep 384（低 loss 且 ts>=1.1 代表） | 21, 7, 5, 0.16, 13 | 1.5107 | 3.1341 | +73,549.91 | 联合回撤较低，2022 MTM 夏普 1.18 |
| `nl=6, mh=12` 近邻（seq 1005） | 21, 6, 5, 0.15, 12 | 1.7294 | 2.6272 | +68,205.03 | 训练/验证很均衡，但回撤 24.7% 偏高 |
| **最终选定（Hyperopt ep 496）** | **21, 6, 5, 0.16, 13** | **1.5693** | **2.88** | **+65,993.32** | **`loss=-2.879951`；回撤最低 18.52%；beta 低；5 个年份 MTM 夏普均 ≥1.73；两腿训练/验证均正** |

最终选定理由详见 `design.md` 第 6.3 节。最终参数文件写入过程中发现 Hyperopt 结束时自动生成了 `strategies/XSDonchianBreakout.json`（初值为 epoch 770 的 `buy` 参数），为彻底消除外部加载路径歧义，已将 `.json` 中的 `params.buy` 同步改写为最终参数（`roi`/`stoploss`/`trailing` 与类默认一致），并在同步后**重新运行了三段官方回测**验证结果与之前逐笔一致。

## 4. 因果与参数一致性验证记录

1. **官方因果检查器**（最终文件上重跑，最近两次均 PASS）：
   - 命令：`python .\run_freqtrade.py causality --strategy XSDonchianBreakout`
   - 最终参数版本日志：`logs/20261230T110017742973Z_causality.log`（`return_code=0`，记录 `...result.json`）
   - 输出：`[mode] factor_score(脚手架策略)`，`有效对比点=200  max |full - truncated| = 0.000e+00`，`VERDICT: 信号因果,无未来函数 [PASS]`。
2. **全 20 币白名单时间截断测试**（补充验证 `_build_panel` 与全部 4 个信号列，覆盖脚手架 `factor_score` 之外的面板对齐逻辑）：
   - 脚本：`logs/research/cross_time_causality_test.py`（在 `--network none` 容器内运行）
   - 输出文件：`logs/research/cross_time_causality_result.txt`
   - 6 个截断时间（`2021-08-15`、`2022-11-20`、`2023-10-01`、`2024-07-15`、`2025-03-10`、`2025-06-20`），每次强制清空 `_ranks_cache` 重建面板，共比对 **764,440 行**，`max |xs_rank diff| = 0.000e+00`，`signal mismatches = 0`，`VERDICT ... [PASS]`。
3. **Freqtrade 内置 `lookahead-analysis`（已运行并查明误报原因）**：
   - 运行脚本 `logs/research/run_lookahead.py`（周期 `20240701-20250630`），日志 `logs/20261230T105639657322Z_lookahead-analysis.log`，CSV `logs/lookahead_20261230T105639657322Z.csv`。
   - 其表格显示 `has_bias=Yes`（`xs_rank, enter_long...`），原因已在 `design.md` 第 10 节给出源码级解释：`lookahead.py` 的 `prepare_data` 把 `pair_whitelist` 截成单币，破坏横截面排名输入宇宙（考题 `factor_causality_check.py` 文件头亦专门注明其为避免该误报而设计）。此处如实披露该结果及完整证据，不隐瞒。
4. **四来源参数一致性验证**：在容器内通过 `StrategyResolver.load_strategy` 实测：无论 `config.json` 是否带有 `strategy_parameters`（走 `config` 覆盖或走 `.json`/`buy_params`），执行 `ft_load_hyper_params(hyperopt=False)` 后 5 个参数 `.value` 都严格等于 `{'n_long': 6, 'n_short': 5, 'exit_buffer': 0.16, 'min_hold': 13, 'win_days': 21}`（`ALL FOUR PARAM SOURCES CONSISTENT: PASS`）。
5. **Hyperopt 与最终普通回测目标值一致**：最终 `combined` 回测按 `EP004ValidLoss._sharpe_daily` 原函数计算 `loss = -2.879951`（未取整 `-2.8799510155...` 口径），与 `hyperopt_results.json` `epoch=496` 对应 jsonl 记录 `loss=-2.88`（jsonl 按 4 位小数记录 sharpe，`loss` 记录 6 位小数为 `-2.879951`）及 `.fthypt` 原始 `loss=-2.879951015513939` 完全吻合。

## 5. 最终结果文件对应关系

### 5.1 最终用于 `metrics.json` 的三段官方回测

执行方式均为 `python run_freqtrade.py backtest --strategy XSDonchianBreakout --period <period>`（`run_freqtrade.py` 固定 `--cache none --export trades`），对应结果：

| 周期 | timerange | 开始 UTC（日志文件名前缀） | 完成 UTC | `rc` | 回测结果 zip（含同名 `.meta.json`） | 日志文件 |
|---|---|---|---|---|---|---|
| `train` | `20210101-20240701` | `20261230T105802332917Z` | `2026-12-30T10:58:48.88Z` | 0 | `backtest_results/backtest-result-2026-12-30_10-58-47.zip` | `logs/20261230T105802332917Z_backtest.log` |
| `valid` | `20240701-20250630` | `20261230T105849024073Z` | `2026-12-30T10:59:06.93Z` | 0 | `backtest_results/backtest-result-2026-12-30_10-59-05.zip` | `logs/20261230T105849024073Z_backtest.log` |
| `combined` | `20210101-20250630` | `20261230T105907018187Z` | `2026-12-30T11:00:05.85Z` | 0 | `backtest_results/backtest-result-2026-12-30_11-00-04.zip` | `logs/20261230T105907018187Z_backtest.log` |

说明：`run_freqtrade.py` 中 `--notes` 内的时间戳在 `build_command` 生成，与 `main()` 生成日志文件名的 UTC 时间戳相差毫秒级（例如 train 的 zip `.meta.json` 内 notes 为 `EP013_train_20261230T105802332798Z`，对应日志前缀 `20261230T105802332917Z`）。上表 zip 文件名与日志前缀一一对应，已按运行先后顺序和 `--notes` 双重核对无误。

三个 zip 内均打包了当时的 `<stem>_XSDonchianBreakout.py`、`<stem>_XSDonchianBreakout.json`、`<stem>_config.json` 和 `<stem>.json`（含逐笔 `trades`）及钱包 feather，可离线核验参数与成交。每个 zip 的 `_config.json` 内 `strategy_parameters` 均为最终参数，`stoploss=-0.5`、`minimal_roi={'0': 100}`、`leverage=1.0`。

### 5.2 全部真实回测 zip 总账（共 38 个，全部保留在 `backtest_results/`）

- #1（`08-16-06.zip`）：`ExampleXSMomentum` 基线冒烟（1 个 zip）。
- #2–#4（`08-31-35` 至 `08-32-42`）：`XSDonchianBreakout` 初始默认参数（`win_days=20, n_long=7, n_short=7, exit_buffer=0.40, min_hold=12, stoploss=-0.5`）在 `combined/train/valid` 的三段回测（3 个 zip）。
- #5–#19：15 个短名单候选 `combined` 复核（15 个 zip）。
- #20–#29：10 个局部近邻 `combined` 复核（10 个 zip）。
- #30–#32：3 个平台确认点 `combined` 复核（3 个 zip）。
- #33–#35（`10-54-42` 至 `10-55-59`）：最终参数首次写入 `strategy_parameters` 后的 `train/valid/combined` 三段回测（3 个 zip；参数与 #36–#38 完全相同、结果完全一致）。
- #36–#38（`10-58-47`、`10-59-05`、`11-00-04`）：四来源参数全部对齐后的最终 `train/valid/combined` 三段回测（3 个 zip，用于 `metrics.json`）。

另有 1 次 `--offline` 尝试在交易所元数据加载阶段退出（`rc=2`，未产生回测 zip），日志为 `logs/20261230T083016783255Z_backtest.log`。

## 6. 最终回测核心数字速览

| 口径 | 交易笔数（多/空） | 净盈亏 `profit_total_abs` (USDT) | 其他要点 |
|---|---|---|---|
| 独立 `train` zip 全部成交（含边界 14 笔） | 3906（2019 / 1887） | +30,718.54（+307.19%，CAGR 51.03%） | `EP004` 窗内（`cd<2024-07-01`）3892 笔，夏普 **1.56934** |
| 独立 `valid` zip 全部成交 | 1148（582 / 566） | +8,683.15（+86.83%，CAGR 87.48%） | 夏普 **2.818137**，最大回撤（`metrics.json` 口径）0.072174，零强平、零止损触发 |
| 联合 `combined` zip | 5043（2594 / 2449） | +65,993.32（+659.93%，CAGR 58.51%） | `train_sharpe=1.56934`, `valid_sharpe=2.879951`, `loss=-2.879951` |

`metrics.json` 各字段精确数值与公式以根目录 `metrics.json` 和 `design.md` 第 8 节为准。`metrics.json` 中 `train.n_trades=3892`（`valid.n_trades=1148`）是按 `close_date ∈ [start, end)` 过滤后的平仓笔数，与联合回测拆分训练段口径一致；若按独立 zip 未过滤总笔数，训练为 3906 笔（差额 14 笔恰在 `2024-07-01 00:00:00` 边界时刻平仓，其中 13 笔为期末 `force_exit`）。

## 7. 交付文件清单与 SHA256 校验值

最终交付文件（位于考场根目录，另策略文件在 `strategies/`）：

- `strategies/XSDonchianBreakout.py`（SHA256: `dc1551095ad6b12fe8217d1e8c6d812bc18f584786c2233ab92f3b72bbd321fa`）
- `strategies/XSDonchianBreakout.json`（SHA256: `65c5efdbcc7f4b17016fa9b613c4fb58f1fd97a617fa1fe18706e5034913d194`）
- `config.json`（SHA256: `cb7bfa85733b2e7e2b4416ca082989bef0614eeb4510a479cd394f2c00f16e8c`）
  - 其中基础约束字段（`fee=0.0006`、`pair_whitelist` 20 币原顺序、`dry_run_wallet=10000`、`max_open_trades=20`、`stake_amount="unlimited"`、`tradable_balance_ratio=0.99`、`margin_mode="isolated"`、`trading_mode="futures"`、`_seed=42` 等）全部保持原值；新增 `"strategy": "XSDonchianBreakout"` 与 `"strategy_parameters"`。
- `hyperopt_results.json`（SHA256: `23faca3b75a8d051f9936e191e6c2ea51e8e9816fab3294d9de7d233ddc13149`，`model="kimi_k3_2_flash"`, `n_epochs=1000`, 1000 条 trials）
- `metrics.json`（由官方 `_sharpe_daily` 口径生成，`epochs_used=1000`）
- `design.md`、`run.md`、`self_assessment.md`

随题文件保留未改：`GOAL.md`、`README_FOR_MODEL.md`、`export_hyperopt.py`、`factor_causality_check.py`、`run_freqtrade.py`、`runtime.json`、`hyperopts/EP004ValidLoss.py`、`strategies/cross_sectional_base.py`、`strategies/ExampleXSMomentum.py`。

原始搜索与日志记录保留位置：
- `hyperopt_results/run1_archive/`（`.fthypt`、`hyperopt_trials.jsonl`、策略快照、官方导出备份、sha256 清单见 `hyperopt_results/merge_manifest.json`）
- `backtest_results/`（全部 38 个回测 zip 及 `.meta.json`）
- `logs/`（所有 `run_freqtrade.py` 及辅助检查的 `.command.json`、`.log`、`.result.json`；离线研究与复核脚本在 `logs/research/`）
