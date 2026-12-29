# EP014 · 多 Agent 协作开发｜我如何用 Mira 组建 AI 量化团队

📺 看视频：[B站](https://www.bilibili.com/video/BV1rf2MzZExB/) · [YouTube](https://youtu.be/iCSm3Cu9YI8)

这期我用 [Mira（专属邀请链接）](https://mira.pro/r/frank-quant) 搭了一套**多 Agent 工作流**，把 Gemini、DeepSeek、Codex 和 Claude 组织成一支 AI 量化团队。拿华安黄金 ETF（`518880.SH`）做例子，完整演示我怎么派活、让多个 Agent 同时开工，以及发现问题后怎么交回原作者修改、复验。

我在 Mira Bot 里建了一个「量化交易助手」。从找研究思路到拿到最终报告，我分六次给它发指令。它负责在同一个工作区里创建会话、分派任务，我负责定规则、验收每一步的交付物，决定什么时候进入下一步。

**[直接复制六步提示词](02_提示词/README.md) · [查看团队共用的 RULES.md](02_提示词/RULES.md) · [按步骤看实际交付物](03_执行结果/README.md)**

## 一图看懂多 Agent 工作流

```mermaid
flowchart TB
    owner["我 · 写好 RULES.md，定分工和验收标准"] --> bot["Mira Bot · 量化交易助手<br/>拆解任务，创建会话，分派工作"]
    bot --> research["Gemini 检索信源<br/>Claude 制作早报看板"]
    bot --> data["DeepSeek 下载行情<br/>Gemini 核对交易日历"]
    research --> ready["我确认研究素材和统一行情"]
    data --> ready

    subgraph team["并行开发 · 12 个会话"]
        ideas["Gemini × 6<br/>把早报灵感写成策略"]
        classic["DeepSeek × 4<br/>写经典对照策略"]
        build["Gemini × 1<br/>搭建并测试回测流程"]
        monitor["Codex × 1<br/>检查交付，提醒作者修改"]
    end
    ready --> ideas
    ready --> classic
    ready --> build
    ready --> monitor
    ideas --> test["Gemini 工程会话<br/>用 Backtrader 统一初测"]
    classic --> test
    build --> test
    monitor -.->|核对交付进度| test

    test --> review["Claude 新会话 · 独立审核<br/>审代码，截短行情重跑"]
    review -->|发现问题| fix["原作者保留 v1<br/>另交修订版 v2"]
    fix -->|提交复验| review
    review -->|审核通过| confirm["我按审核表确认终测版本"]
    confirm --> final["助手另开工程会话重跑<br/>交付终版报告、成交明细和每日权益"]

    classDef human fill:#fff3d6,stroke:#b7791f,color:#623b09
    classDef agent fill:#e8f1ff,stroke:#4977b7,color:#173966
    classDef check fill:#f2ecff,stroke:#8760bb,color:#482677
    classDef result fill:#dcf7eb,stroke:#238466,color:#114a3a
    class owner,ready,confirm human
    class bot,research,data,ideas,classic,build,test agent
    class monitor,review,fix check
    class final result
```

## 这支 AI 量化团队怎么分工？

我先在 `RULES.md` 里写清楚每个角色能改哪些文件、要交什么、谁来验收。到了开发阶段，助手同时拉起 **12 个会话**，其中 10 个写策略，1 个搭回测流程，1 个盯进度和代码质量。初测完成后，再单独开一个 Claude 会话做独立审核。

| 工作 | 谁来做 | 怎么交给下一位 |
|---|---|---|
| 找思路、整理早报 | Gemini 检索，Claude 做看板 | 用 Mira Live Data 收集公开讨论，整理成[早报看板](03_执行结果/01_早报/黄金与量化策略看板.html)和 [10 条候选信源](03_执行结果/01_早报/quant_strategies.md) |
| 准备数据 | DeepSeek 取数，Gemini 复核 | 从 Tushare 下载日线，对照交易日历，所有策略使用同一份行情 |
| 并行写策略 | Gemini 写 6 个早报灵感策略，DeepSeek 独立写 4 个经典对照 | 每个会话交[策略代码和说明](01_策略/)，再按统一格式交[逐日信号](03_执行结果/04_终测/每日信号/) |
| 跟进交付 | Codex | 检查缺件、代码和信源，发现问题就[发消息给原作者](03_执行结果/03_审核与修订/催改记录.md) |
| 搭回测、跑初测 | Gemini 工程会话 | 先用模拟数据测试，再用 Backtrader 统一跑各组初稿，把[初测报告](03_执行结果/02_初测/report.html)交给审核会话 |
| 独立审核 | 新开的 Claude 会话 | 不读 Codex 的监督记录，独立检查代码、截短行情重跑，把通过的版本写进[审核表](03_执行结果/03_审核与修订/独立审核.md) |
| 终测与汇报 | 我确认版本，助手另开工程会话 | 只重跑审核通过的版本，交回[终版报告](03_执行结果/04_终测/report.html)和[逐笔交易](03_执行结果/04_终测/trades.csv) |

## 一次真实的跨会话返工

审核时，Claude 发现 S05 的注释写着“收盘价小于 120 日均线”，代码却把“等于”也算了进去。我在审核会话里 `@S05`，把问题交回写策略的 Agent。它核对后确认是注释漏了等号，保留 [v1](03_执行结果/03_审核与修订/初版/S05_上升趋势逢低买.py)，另交 [v2](01_策略/S05_上升趋势逢低买.py)，再通知 Claude 复验。

Claude [重新检查了 369 个截断点](03_执行结果/03_审核与修订/截断检查/recheck_s05_v2.json)，确认交易信号没有变化，才把审核表里的版本更新为 v2。这样我能从审核表一路查回原稿、修改内容和复验结果。

如果你平时只开两个会话，也可以先从这里试起。一个负责写策略，另一个按同一份规则独立检查。发现问题就带着文件名、行号和复现方法交回原作者，改完再由审核会话复验。

## 本期配套资料

| 我想看 | 从这里打开 |
|---|---|
| **[01 · 我的策略](01_策略/)** | 10 份终版 Python 代码 · [规则和参数](01_策略/策略说明/) · [逐日信号](03_执行结果/04_终测/每日信号/) |
| **[02 · 我的提示词](02_提示词/)** | [六步提示词](02_提示词/README.md) · [我预先写好的 RULES.md](02_提示词/RULES.md) |
| **[03 · 实际执行结果](03_执行结果/)** | [早报看板](03_执行结果/01_早报/黄金与量化策略看板.html) · [独立审核](03_执行结果/03_审核与修订/独立审核.md) · [终测总结](03_执行结果/04_终测/summary.md) · [网页报告](03_执行结果/04_终测/report.html) |
| [04 · 本地复现](04_复现工具/) | [回测脚本](04_复现工具/run_bt.py) · [安装依赖和运行命令](04_复现工具/README.md) |

看报告无需注册。Markdown 和 CSV 可直接在 GitHub 阅读，HTML 下载后用浏览器打开。

本期使用全历史数据演示研究流程，未留样本外区间。内容仅供技术教学，不构成投资建议。

## 使用 Mira 的新人额度

> 本机桌面工作台免费，可直连自有账号/API Key；平台按量额度与 Live Data 为适用地区/个人 Plus 及以上功能。

通过 [我的 Mira 邀请链接](https://mira.pro/r/frank-quant) 注册，无需填码。先在邀请页注册，再用同一账号登录桌面端。**注册后 30 天内**完成以下两项任务，合计最多可得 **15 额度（credits）**。

| 任务 | 奖励 | 到账后有效期 |
|---|---:|---:|
| 完成「开始使用」（Get started），设置智能体并选择额度来源 | 5 额度 | 7 天 |
| 用自己的智能体账号或 API Key 完成 2 轮对话，每收到一次完整回复算 1 轮 | 再得 10 额度 | 30 天 |

用 Mira 额度支付的对话不计入第二项。奖励自动到账，无需手动领取。以上按 2026-12-26 的官方邀请页整理，活动变化以注册时页面为准。查看本期交付物和离线复核都无需注册。
