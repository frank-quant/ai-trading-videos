#!/usr/bin/env python3
"""S09 经典对照策略：假跌破反转（False Breakdown Reversal）。

规则（全部只用当日及之前的数据，信号按当日收盘计算、次日开盘成交）：
1. 支撑位 S_t = 前 N 根 K 线（不含当日）的最低价最小值，N=20。
2. 入场（target=1）：当日最低价跌破 S_t，但收盘价重新收回 S_t 上方，
   且当日为阳线（close > open），视为“假跌破后当日收回止跌”。
3. 持有与退出：
   - 收盘价跌破信号日最低价（假跌破前低）→ 止损；
   - 持有满 10 个交易日 → 时间退出。
4. 2026-11-27、2026-11-30 强制清仓写 0。
5. 前 120 根仅用于指标预热，从第 121 根起输出信号；样本不足保持空仓。

用法：
    python 01_策略/S09_假跌破反转.py <行情CSV> <信号CSV>
"""

import csv
import sys

SUPPORT_WINDOW = 20
MAX_HOLD_DAYS = 10
WARMUP_BARS = 120
FORCE_FLAT_DATES = {"2026-11-27", "2026-11-30"}


def load_bars(path):
    """读取日线行情，返回按输入顺序排列的 K 线列表。"""
    bars = []
    with open(path, "r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            bars.append(
                {
                    "date": row["date"].strip(),
                    "open": float(row["open"]),
                    "high": float(row["high"]),
                    "low": float(row["low"]),
                    "close": float(row["close"]),
                }
            )
    return bars


def generate_signals(bars):
    """按收盘生成逐日 target（0/1），不手工 shift（由回测处理次日成交）。"""
    n = len(bars)

    # support[i] = min(low of the 20 bars strictly before bar i)
    support = [None] * n
    for i in range(SUPPORT_WINDOW, n):
        support[i] = min(bars[j]["low"] for j in range(i - SUPPORT_WINDOW, i))

    out = []
    in_pos = False
    trigger_low = None
    entry_idx = None

    for i in range(WARMUP_BARS, n):
        date = bars[i]["date"]
        target = 0

        if date in FORCE_FLAT_DATES:
            # 指定日期强制清仓
            in_pos = False
            trigger_low = None
            entry_idx = None
            target = 0
        elif in_pos:
            held_days = i - entry_idx
            stop_loss = bars[i]["close"] < trigger_low
            time_exit = held_days >= MAX_HOLD_DAYS
            if stop_loss or time_exit:
                in_pos = False
                trigger_low = None
                entry_idx = None
                target = 0
            else:
                target = 1
        else:
            broke_support = bars[i]["low"] < support[i]
            reclaimed = bars[i]["close"] > support[i]
            bullish = bars[i]["close"] > bars[i]["open"]
            if broke_support and reclaimed and bullish:
                in_pos = True
                trigger_low = bars[i]["low"]
                entry_idx = i
                target = 1

        out.append((date, target))

    return out


def main(argv):
    if len(argv) != 3:
        sys.stderr.write(
            "Usage: python 01_策略/S09_假跌破反转.py <quotes_csv> <signals_csv>\n"
        )
        return 2
    in_path, out_path = argv[1], argv[2]
    bars = load_bars(in_path)
    signals = generate_signals(bars)

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["date", "target"])
        for date, target in signals:
            writer.writerow([date, target])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
