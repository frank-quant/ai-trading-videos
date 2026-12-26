# 本地复现

以下命令都在 **EP014_mira-multi-agent-workflow 根目录** 执行。查看 [实际执行结果](../03_执行结果/) 无需安装依赖。

## 用存档核对视频中的数字

只需 Python 标准库。脚本读取每日权益，列出四个截止日各策略与基准的差额，以及 2026 年 S07 与基准领先关系改变的日期。

```bash
python -X utf8 04_复现工具/compare_dates.py
```

## 用模拟数据试跑

建议在 Python 3.10 及以上版本的虚拟环境中运行。本期用 Python 3.14 和 Backtrader 1.9.78.123 复核。模拟数据由脚本生成，无需行情账号。

```bash
python -m pip install -r 04_复现工具/requirements.txt
python -X utf8 04_复现工具/reproduce.py smoke
```

## 复算初测与终测

1. 准备行情。使用 Tushare Pro 时，需要 `fund_daily` 和 `trade_cal` 权限。把自己的凭证设为本机环境变量 `TUSHARE_TOKEN`，不要将其写入代码或提交到仓库。运行下方第一条命令下载并核对交易日历。
2. 已有同口径行情时，可将日线放到 `04_复现工具/data/518880_daily.csv`，直接执行第二条命令。表头为 `date,open,high,low,close,volume`，成交量单位为手。518880.SH 从 2013-07-29 到 2026-11-30 共 3,243 行，升序，前 120 行用于预热。详见 [数据规范](../02_提示词/RULES.md)。

```bash
python -X utf8 04_复现工具/download_etf.py
python -X utf8 04_复现工具/reproduce.py verify
```

脚本依次运行 10 份终版和 3 份初版代码。逐日信号一致后，用对应的存档信号和 [统一回测脚本](run_bt.py) 跑两轮 Backtrader，对比结果表、分组与运行参数。可用 [录制时的哈希](../03_执行结果/04_终测/run.json) 检查数据源修订。终版总结含当时补写的分析，自动生成的文字会有所不同。

## 单独检查是否用到了未来数据

准备好同一份日线后运行。程序多次截短行情并重新计算信号，耗时比回测长。

```bash
python -X utf8 04_复现工具/reproduce.py audit
```

所有复跑结果都写入 `04_复现工具/reruns/`。模拟、初测、终测和截断检查分别在 `smoke/`、`initial/`、`final/` 和 `audit/`。再次跑回测前，先移走对应的已有输出。存档保持不变。

代码与自写文档沿用仓库 [MIT 许可证](../../LICENSE)，第三方内容与数据遵循各自来源的使用条件。
