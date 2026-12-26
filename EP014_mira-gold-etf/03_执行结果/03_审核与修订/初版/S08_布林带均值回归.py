#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
S08 布林带均值回归（经典对照）

规则（仅使用当日及之前的数据）：
  * 布林带：20 日收盘价简单均线为中轨，20 日收盘价总体标准差（ddof=0）
    的 2 倍为带宽，下轨 = 中轨 - 2 * 标准差。
  * 开仓：空仓时，当日最低价触及/跌破下轨，但收盘价重新收回下轨上方，
    且前一日收盘价也在下轨上方（首次触及后收回，避免下跌途中连续接飞刀）。
    当日收盘形成 target=1，次日开盘成交。
  * 平仓：持有时，收盘价回到中轨或上方（均值修复），或收盘价跌破下轨
    （企稳失败，止损）。当日收盘形成 target=0，次日开盘成交。
  * 2026-11-27、2026-11-30 强制空仓；窗口不足 20 日时也保持空仓。
  * 从输入行情第 121 根（下标 120）开始逐日输出，不写死行数。
"""

from __future__ import annotations

import csv
import sys
from typing import List, Optional, Tuple

WINDOW = 20
STD_MULTIPLIER = 2.0
WARMUP = 120
FORCED_FLAT_DATES = {"2026-11-27", "2026-11-30"}


def read_bars(path: str) -> List[Tuple[str, float, float, float]]:
    """读取行情 CSV，返回 (date, high, low, close)。只依赖本地文件。"""
    bars: List[Tuple[str, float, float, float]] = []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"date", "high", "low", "close"}
        if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
            raise ValueError("行情 CSV 至少需要 date,high,low,close 四列")
        for row in reader:
            bars.append(
                (
                    row["date"].strip(),
                    float(row["high"]),
                    float(row["low"]),
                    float(row["close"]),
                )
            )
    return bars


def bollinger_bands(
    closes: List[float], window: int
) -> Tuple[List[Optional[float]], List[Optional[float]]]:
    """逐日计算中轨与下轨。第 t 行只使用 closes[t-window+1 : t+1]。"""
    n = len(closes)
    middle: List[Optional[float]] = [None] * n
    lower: List[Optional[float]] = [None] * n
    for t in range(window - 1, n):
        sample = closes[t - window + 1 : t + 1]
        mean = sum(sample) / window
        # 总体标准差（除以 N），与经典布林带口径一致。
        variance = sum((x - mean) ** 2 for x in sample) / window
        std = variance ** 0.5
        middle[t] = mean
        lower[t] = mean - STD_MULTIPLIER * std
    return middle, lower


def generate_signals(
    bars: List[Tuple[str, float, float, float]]
) -> List[Tuple[str, int]]:
    """按状态机生成每个交易日的目标仓位（0/1），不手动平移。"""
    closes = [bar[3] for bar in bars]
    middle, lower = bollinger_bands(closes, WINDOW)

    signals: List[Tuple[str, int]] = []
    holding = False

    for t, (date, _high, low, close) in enumerate(bars):
        if t < WARMUP:
            # 前 120 根仅用于指标预热，不输出、不持仓。
            continue

        if date in FORCED_FLAT_DATES:
            holding = False
            signals.append((date, 0))
            continue

        mid_now = middle[t]
        lower_now = lower[t]
        if mid_now is None or lower_now is None:
            signals.append((date, 0))
            continue

        if holding:
            # 回中轨止盈；收盘跌破下轨视为企稳失败止损。
            if close >= mid_now or close < lower_now:
                holding = False
                target = 0
            else:
                target = 1
        else:
            lower_prev = lower[t - 1]
            prev_close = closes[t - 1]
            first_touch_reclaim = (
                lower_prev is not None
                and prev_close >= lower_prev
                and low <= lower_now
                and close > lower_now
            )
            if first_touch_reclaim:
                holding = True
                target = 1
            else:
                target = 0

        signals.append((date, target))

    return signals


def main(argv: List[str]) -> int:
    if len(argv) != 3:
        print(
            "用法: python 03_执行结果/03_审核与修订/初版/S08_布林带均值回归.py <行情CSV> <信号CSV>",
            file=sys.stderr,
        )
        return 2

    bars = read_bars(argv[1])
    signals = generate_signals(bars)

    with open(argv[2], "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["date", "target"])
        writer.writerows(signals)

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
