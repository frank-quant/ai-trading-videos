"""把回测终点往前挪，看 10 个策略和买入持有谁领先（事后切片，只读引擎结果）。

用法：python -X utf8 04_复现工具/compare_dates.py
"""
import csv
import argparse
from collections import defaultdict
from pathlib import Path

CASH = 200_000
CUTS = [("2024-12-31", "停在2024年底"), ("2025-12-31", "停在2025年底"),
        ("2026-01-29", "停在金价最高日"), ("2026-11-30", "完整区间")]

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("equity", nargs="?", type=Path,
                    default=Path(__file__).resolve().parents[1] / "03_执行结果/04_终测/equity.csv")
curves = defaultdict(dict)
with parser.parse_args().equity.open(encoding="utf-8-sig", newline="") as f:
    for row in csv.DictReader(f):
        curves[row["group"]][row["date"]] = float(row["equity"])


dates = sorted(curves["Hold"])
if len(dates) != 3123 or len(curves) != 11 or "S07" not in curves or any(
        sorted(series) != dates for series in curves.values()):
    parser.error("请使用 EP014 完整的 equity.csv（11 组，每组 3,123 个交易日）。")


def pnl(group, day):
    return curves[group][day] - CASH


for day, label in CUTS:
    hold = pnl("Hold", day)
    ranked = sorted((g for g in curves if g != "Hold"), key=lambda g: -pnl(g, day))
    winners = [g for g in ranked if pnl(g, day) > hold]
    print(f"\n{label}（{day}）  买入持有 {hold:,.2f} 元  跑赢基准 {len(winners)} 个")
    print("策略     累计损益（元）    相对买入持有（元）")
    for g in ranked:
        print(f"{g}  {pnl(g, day):>15,.2f}  {pnl(g, day) - hold:>+17,.2f}")

print("\n2026 年 S07 与买入持有的领先关系变化（按每日权益）")
for prev, day in zip(dates, dates[1:]):
    delta = pnl("S07", day) - pnl("Hold", day)
    if day.startswith("2026-") and (delta > 0) != (pnl("S07", prev) > pnl("Hold", prev)):
        print(f"{day}  S07 相对买入持有 {delta:+,.2f} 元")
