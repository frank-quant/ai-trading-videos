# AI + 量化交易 · 视频配套仓库

用能跑通的代码和真实回测,讲清楚 AI 在量化交易里到底怎么用、哪里有坑。

这个仓库放每期视频的**配套资料**:提示词、可运行的代码/脚本,以及一份"怎么自己复现"的说明。频道在这两个平台:

- **B站(bilibili):[frank-quant](https://space.bilibili.com/3546589501066099)**
- **YouTube:[@frankquant](https://www.youtube.com/@frankquant)**

## 分期目录

期号按自主制作视频连续排列；共创合作单独记录，不占用EP期号。

| 期号    | 主题                                                     | 一句话                              | 配套            | 视频                                                                                                          |
| ----- | ------------------------------------------------------ | -------------------------------- | ------------- | ----------------------------------------------------------------------------------------------------------- |
| EP001 | [Claude 操控 Freqtrade 机器人](EP001_claude-freqtrade-bot/) | 让 Claude Code 自己写策略、跑回测、迭代       | 提示词 + 策略      | [B站](https://www.bilibili.com/video/BV1RhNA6jELx/) · [YouTube](https://www.youtube.com/watch?v=HXz_TcSSAMc) |
| EP002 | [AI 伯克希尔 · 四大师 AI 投研](EP002_ai-berkshire-research/)           | 别再直接问 AI「这股能不能买」,把它变成投研团队        | 命令速查          | [B站](https://www.bilibili.com/video/BV1nwKc6pEmi/) · [YouTube](https://www.youtube.com/watch?v=YtfBUUh4hnA) |
| EP003 | [Kimi K3 写量化策略](EP003_kimi-k3-strategy/)                    | 让 Kimi 写一个能做空的 ETH 合约策略,严守样本内外纪律 | 提示词 + 策略 + 脚本 | [B站](https://www.bilibili.com/video/BV1Np3j6QEQc/) · [YouTube](https://www.youtube.com/watch?v=vNC-_rIajrw) |
| EP004 | [四个大模型同一道量化题](EP004_four-llm-quant-benchmark/) | 同题同数据,四家写量化策略,扔进跌 45% 的样本外年份 | 题目 + 四家交付物 + 验证脚本 + 完整报告 | [B站](https://www.bilibili.com/video/BV15HMS6DETZ/) · [YouTube](https://youtu.be/eLvZ_S8D3jU) |
| EP005 | [用 GLM-5.3 搭 A 股投研工作流](EP005_glm53-tradingagents-workflow/) | 给多 Agent 交易框架补四个模块,每天早上自动推手机 | 提示词 + 复现步骤 + 报告样本 · 插件另开仓库 [studio](https://github.com/frank-quant/TradingAgents-CN-studio) | [B站](https://www.bilibili.com/video/BV1kHbY6MEmF/) · [YouTube](https://youtu.be/hc3jkzYEwXo) |
| EP006 | [AI 量化信源清单](EP006_ai-quant-sources/) | 我每天实际点开的东西:网站论坛 / 论文 / 开源项目 / newsletter | 清单 | [B站](https://www.bilibili.com/video/BV1QWhc6eEnW) · [YouTube](https://youtu.be/ar5Z2yffHx8) |
| EP007 | [14 个大模型同一道量化题](EP007_fourteen-llm-quant-benchmark/) | 同题同数据,14 个模型写量化策略,扔进跌 45% 的样本外年份 | 题目 + 14 个模型的交付物 + 审计脚本 + 完整结果 | [B站](https://www.bilibili.com/video/BV1ijYB6QE1Y/) · [YouTube](https://youtu.be/5wEQiwCwGY0) |
| EP008 | [Jev 做中高频交易靠不靠谱](EP008_jev-mid-frequency-benchmark/) | 每 0.3 秒问一次 Jev 涨跌,跟 8 条中高频策略、DeepSeek、抛硬币在币安 BTC 上比 24 小时 | 测试台代码(网页操作) + 完整结果 + 补算脚本 | [B站](https://www.bilibili.com/video/BV1FApP6TE2Y/) · [YouTube](https://youtu.be/UU-1z_Se4LU) |
| EP009 | [用 ZCode Workflow 做 A 股策略研究](EP009_zcode-quant-workflow/) | 八步研究、AI/随机对照与测试集评估，严格达标为0，保留三条研究候选 | 干净研究工程 + 八步提示词 + 最终实验结果 + 收益复核 | [B站](https://www.bilibili.com/video/BV1r6nW6RESd/) · [YouTube](https://youtu.be/cDk9BZJKVZI) |
| EP010 | [Kimi K3.1 Pro金融实测](EP010_kimi-k31-finance/) | 6个金融任务，从研报获取到模型、回测与IPO问询报告 | 提示词 + 原始交付 + 数据代码 + 复核说明 | [B站](https://www.bilibili.com/video/BV1uExX6cE1W/) · [YouTube](https://youtu.be/W6erR8g0Ci4) |
| EP011 | [AI Agent 金融入门（MiniMax Code）](EP011_ai-agent-finance-minimax/) | 5项金融功能与2个综合场景，从数据查询到研究、图谱和量化回测 | 全部提示词 + 主要交付物 + 复现材料 | [B站](https://www.bilibili.com/video/BV1Yg4i6xEpN/) · [YouTube](https://youtu.be/W0JwtPAGMvo) |
| EP012 | [Qwen4-Max 实测｜从量化论文到可运行的交易策略](EP012_qwen4-max-quant-paper/) | 复现 Chain-of-Alpha 的因子生成与优化流程，三版策略样本外对照 | 五步提示词原文 + 实际执行交付物 | [B站](https://www.bilibili.com/video/BV1So1HzkE1t/) · [YouTube](https://youtu.be/JIZPa4mrYJU) |
| EP013 | [16 个大模型同一道量化题（第三季）](EP013_sixteen-llm-quant-benchmark/) | OpenAI / Anthropic / Google 共 16 款模型同题写合约策略，17 个月跌 44% 熊市统一揭盲 | 题目 + 脚手架 + 16(+1) 原始交付 + 审计数据 | [B站](https://www.bilibili.com/video/BV1o7Utz5Epf/) · [YouTube](https://youtu.be/FFjtXbFQoo4) |
| EP014 | [多 Agent 协作开发｜我如何用 Mira 组建 AI 量化团队](EP014_mira-multi-agent-workflow/) | 从分派任务到独立复验，4 个模型如何协作开发量化策略 | [策略](EP014_mira-multi-agent-workflow/01_策略/) · [提示词](EP014_mira-multi-agent-workflow/02_提示词/) · [执行结果](EP014_mira-multi-agent-workflow/03_执行结果/) | [B站](https://www.bilibili.com/video/BV1rf2MzZExB/) · [YouTube](https://youtu.be/iCSm3Cu9YI8) |
| EP015 | [8 款国产大模型同一道量化题](EP015_eight-llm-quant-benchmark/) | 沿用 EP013 的 17 个月样本外测试，8 款中 3 款盈利，MiniMax M4 收益 +21.48% | 统一考题 + 8 份答卷 + 逐笔交易 + [24 模型合榜](EP015_eight-llm-quant-benchmark/results/EP015_中美24模型合榜.csv) | 待发布 |

## 每期目录里有什么

- `README.md` — 这期讲了啥、怎么自己跑一遍,以及视频链接
- `prompts/` — 喂给 Claude Code / Kimi 的提示词原文,可直接复制
- `strategy/` — 这期跑出来的策略文件(有的话)
- `scripts/` — 可运行的辅助脚本(有的话)
- `submissions/` — 多模型对比类选题里,各家的完整交付物(有的话)
- `results/` — 实验结果与图表(有的话)

## 环境与运行

绝大部分代码跑在 **Freqtrade 官方 Docker 镜像**里(EP003/EP004/EP007 用的是 2026.6),
镜像自带 `pandas` / `numpy` / `talib` / `technical`,**宿主机不用配 Python 环境**。
只有 EP004/EP007 的统计检验和画图脚本是在宿主机跑的,那两期各自带一份 `requirements.txt`。

| 期号 | 有什么代码 | 在哪跑 | 依赖 | 命令在哪 |
|---|---|---|---|---|
| EP001 | 1 个 Freqtrade 策略 | 容器 | 镜像自带 | [README](EP001_claude-freqtrade-bot/) |
| EP002 | 无代码(命令速查) | — | — | — |
| EP003 | 1 个策略 + 2 个分析脚本 | 容器 | 镜像自带 + 临时装 `matplotlib` | [README](EP003_kimi-k3-strategy/) |
| EP004 | 脚手架 + 4 家策略 + 7 个脚本 | 容器 / 宿主机 | 容器 + [`requirements.txt`](EP004_four-llm-quant-benchmark/requirements.txt) | [RUNBOOK](EP004_four-llm-quant-benchmark/RUNBOOK.md) |
| EP005 | 无代码(插件在 [studio](https://github.com/frank-quant/TradingAgents-CN-studio) 仓库) | — | — | [RUNBOOK](EP005_glm53-tradingagents-workflow/RUNBOOK.md) |
| EP006 | 无代码(信源清单) | — | — | — |
| EP007 | 脚手架 + 14 个模型的策略 + 16 个审计脚本 | 容器 / 宿主机 | 容器 + [`requirements.txt`](EP007_fourteen-llm-quant-benchmark/requirements.txt) | [RUNBOOK](EP007_fourteen-llm-quant-benchmark/RUNBOOK.md) |
| EP008 | 测试台(Node 网页服务 + 引擎 + 分析) + 2 个补算脚本 | 宿主机 | Node.js ≥ 22,零依赖 | [README](EP008_jev-mid-frequency-benchmark/) |
| EP009 | A股回测引擎、数据下载、八层漏斗、八步提示词与结果复核 | 宿主机 / AI执行工具 | Python 3.14、Tushare Pro接口权限；结果复核仅需Python标准库 | [八步操作手册](EP009_zcode-quant-workflow/research/EP010_操作手册.md) |
| EP010 | 6个金融任务提示词、PPT/Word/Excel、回测代码与数据 | Kimi客户端Work模式 / 支持文件执行的AI工具 | 金融技能与数据源权限；ETF复算需Python及pandas/numpy/matplotlib | [配套资料](EP010_kimi-k31-finance/) |
| EP011 | 5项金融功能与2个综合场景提示词、HTML/Excel/图谱、回测与复现材料 | MiniMax Code本地项目 / 支持文件执行与金融插件的AI工具 | 金融数据、企查查、Excel等插件及相应数据权限 | [配套资料](EP011_ai-agent-finance-minimax/) |
| EP012 | 五步提示词、候选账本、策略代码、已保存模型与三版揭盲明细 | Claude Code / Qwen4-Max | 跟做需同口径行情，查看交付物可直接打开 | [配套资料](EP012_qwen4-max-quant-paper/) |
| EP013 | 统一考题 + 脚手架 + 16 模型(+1 对照)原始策略与文档 + 17 个月审计数据 | Freqtrade 容器（2026.6） | 镜像自带，查看交付与数据可直接打开 | [配套资料](EP013_sixteen-llm-quant-benchmark/) |
| EP014 | 多 Agent 协作开发的 10 个策略、统一回测与截断检查 | 本机 Python | 看结果无需账号，完整复算需 [依赖](EP014_mira-multi-agent-workflow/04_复现工具/requirements.txt) 和同口径日线 | [复现说明](EP014_mira-multi-agent-workflow/04_复现工具/) |
| EP015 | 8 份策略与配置、统一脚手架、逐月和逐笔明细、24 模型合榜 | Python 3.10+ / Freqtrade 容器（2026.6） | 查看结果无需环境，复跑需冻结镜像和同口径行情 | [复跑说明](EP015_eight-llm-quant-benchmark/) |

宿主机那部分(EP004 / EP007):

```bash
cd EP004_four-llm-quant-benchmark
python -m pip install -r requirements.txt   # Python 3.10+,建议先建 venv
```

三个几乎人人都会踩的坑,提前说:

- **回测一定加 `--cache none`**,否则改了策略代码结果纹丝不动。
- **看夏普认准 `Sharpe (daily wallet balance)` 那一行**,不是 `closed trades` 那行——多仓位重叠时后者虚高。
- **`config.json` 里别留 `timeframe` 字段**,它会覆盖策略自己的设置。

## ⚠️ 免责声明

本仓库所有内容仅用于**技术教学与演示**,不构成任何投资建议,也不是荐股。
所有回测/演示均为历史数据模拟,**历史表现不代表未来收益**。据此操作,风险自负。

## 许可证

代码与文档均以 [MIT License](LICENSE) 开源,随便拿去用、改、二次创作,保留版权声明即可。

各期附带的第三方研报、公告、招股书及数据材料，其权利与使用条件以原提供方为准，不因收录自动适用MIT授权。
