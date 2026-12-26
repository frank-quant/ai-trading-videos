#!/usr/bin/env python3
"""S10 日历与时段效应：月初/月末（Turn-of-the-Month）经典日历效应。

用法:
    python 01_策略/S10_日历效应.py <行情CSV> <信号CSV>

规则（纯交易日历维度，不使用任何价格或成交量技术指标）:
    - 当日为自然月的 25 日及以后，或为次月 5 日及以前（day >= 25 或 day <= 5）
      时，当日收盘持有（target=1）；其余日期空仓（target=0）。
    - 强制清仓日: 2026-11-27、2026-11-30 写 0。
    - 丢弃输入行情的前 120 根（warmup），从第 121 根起逐日输出。
    - 每一行的信号只依赖该行日期自身的年/月/日字段，不读取任何未来行，
      也没有 date.shift(-1) 之类的“下一交易日是否跨月”判断。

防未来函数说明:
    “月末”没有用“下一交易日是否跨月”来判定（那需要 shift(-1)，属于偷看未来），
    而是用交易日当天已知的日号 day >= 25 作为月末窗口的因果代理；
    月初窗口同理直接使用 day <= 5。因此把行情截断到任意一天重跑，
    已输出日期的信号逐行完全一致。
"""

import csv
import sys
from datetime import date

WARMUP = 120  # 与 RULES.md 一致：前 120 根只做暖机，从第 121 根开始出信号
FORCE_FLAT = {"2026-11-27", "2026-11-30"}  # RULES.md 规定的期末清仓日


def in_turn_of_month_window(d: date) -> bool:
    """月初/月末窗口：自然月 25 日及以后，或 5 日及以前。只用到当天日期自身。"""
    return d.day >= 25 or d.day <= 5


def generate_signals(dates):
    """dates 为按时间升序的日期字符串列表；返回 (date, target) 列表。"""
    out = []
    for ds in dates[WARMUP:]:
        d = date.fromisoformat(ds)
        target = 1 if in_turn_of_month_window(d) else 0
        if ds in FORCE_FLAT:
            target = 0
        out.append((ds, target))
    return out


def read_dates(path):
    dates = []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or "date" not in reader.fieldnames:
            raise SystemExit("行情 CSV 缺少 date 列: %s" % path)
        for row in reader:
            ds = (row.get("date") or "").strip()
            if ds:
                dates.append(ds)
    if dates != sorted(dates):
        raise SystemExit("行情 CSV 的 date 列必须从早到晚升序")
    return dates


def main(argv):
    if len(argv) != 3:
        print("usage: python 01_策略/S10_日历效应.py <market_csv> <signals_csv>", file=sys.stderr)
        return 2
    in_path, out_path = argv[1], argv[2]
    dates = read_dates(in_path)
    signals = generate_signals(dates)
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "target"])
        w.writerows(signals)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
