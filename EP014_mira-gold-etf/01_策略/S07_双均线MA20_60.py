#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S07 经典对照：双均线趋势跟随（20/60 日简单均线，纯多头/空仓）。

用法：
    python 01_策略/S07_双均线MA20_60.py <行情CSV> <信号CSV>

规则：
    - 每个交易日收盘后计算 20 日与 60 日收盘价简单移动平均（SMA）。
    - MA20 > MA60（均线多头排列，金叉后的持有状态）时 target = 1；
      否则 target = 0（死叉离场/空仓）。相等时按空仓处理。
    - 只用当日及之前的收盘价，信号不做任何手动 shift，次日成交由回测处理。
    - 输入行情前 120 根仅用于预热；从第 121 根起逐日输出。
    - 2026-11-27、2026-11-30 强制输出 0。
    - 支持截断行情：输入有多少根，就动态输出第 121 根之后的全部日期。
"""
import csv
import os
import sys

# 固定参数，来自经典双均线趋势跟随设定，不做事后参数搜索。
FAST_WINDOW = 20   # 约一个月交易日
SLOW_WINDOW = 60   # 约一个季度交易日
WARMUP_BARS = 120  # 前 120 根只用于预热，不输出信号
FORCED_FLAT_DATES = {"2026-11-27", "2026-11-30"}


def read_closes(csv_path):
    """读取行情 CSV，返回 [(date, close), ...]，保持文件原顺序。"""
    rows = []
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("行情 CSV 缺少表头")
        fields = {name.strip() for name in reader.fieldnames if name is not None}
        missing = {"date", "close"} - fields
        if missing:
            raise ValueError("行情 CSV 缺少列: " + ", ".join(sorted(missing)))
        for raw in reader:
            date = (raw.get("date") or "").strip()
            close_text = (raw.get("close") or "").strip()
            if not date or not close_text:
                raise ValueError("行情 CSV 存在空日期或空收盘价")
            rows.append((date, float(close_text)))
    return rows


def simple_moving_average(closes, end_index, window):
    """计算 closes[end_index-window+1 .. end_index] 的简单移动平均。

    仅使用 end_index 及其之前的数据，不接触未来数据。
    """
    start_index = end_index - window + 1
    if start_index < 0:
        raise ValueError("样本不足，无法计算移动平均")
    total = 0.0
    for index in range(start_index, end_index + 1):
        total += closes[index]
    return total / window


def build_targets(rows):
    """按收盘价生成逐日目标仓位；返回 [(date, target), ...]。"""
    closes = [close for _, close in rows]
    targets = []
    # 第 121 根（下标 120）起输出；前 120 根只预热。
    for index in range(WARMUP_BARS, len(rows)):
        date = rows[index][0]
        if date in FORCED_FLAT_DATES:
            targets.append((date, 0))
            continue
        # 样本不足时保持空仓；本策略窗口 60 < 120，正常情况下不会触发。
        if index + 1 < SLOW_WINDOW:
            targets.append((date, 0))
            continue
        fast_ma = simple_moving_average(closes, index, FAST_WINDOW)
        slow_ma = simple_moving_average(closes, index, SLOW_WINDOW)
        targets.append((date, 1 if fast_ma > slow_ma else 0))
    return targets


def write_signals(csv_path, targets):
    """写出 date,target 信号文件。"""
    parent = os.path.dirname(os.path.abspath(csv_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(csv_path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["date", "target"])
        for date, target in targets:
            writer.writerow([date, target])


def main(argv):
    if len(argv) != 3:
        sys.stderr.write("用法: python 01_策略/S07_双均线MA20_60.py <行情CSV> <信号CSV>\n")
        return 2
    rows = read_closes(argv[1])
    targets = build_targets(rows)
    write_signals(argv[2], targets)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
