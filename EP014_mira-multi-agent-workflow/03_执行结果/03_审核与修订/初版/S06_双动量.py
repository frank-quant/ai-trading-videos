#!/usr/bin/env python3
"""S06 v1: Gold Dual-Momentum Filter (Source Q09).

Reference:
  Q09 - "Gold Doesn't Always Go Up — So We Built a Filter That Knows When to Sit Out"
  https://medium.com/@Kryptera/gold-doesnt-always-go-up-so-we-built-a-filter-that-knows-when-to-sit-out-83e92e3d9304

Rule (pure daily OHLCV, strictly causal, zero external dependencies):
  - Long-term absolute momentum:  mom_long(t) = Close(t) / Close(t - 252) - 1  (~12 months)
  - Mid-term confirmation momentum: mom_mid(t) = Close(t) / Close(t - 60) - 1   (~3 months)
  - Signal on close of day t (executed at open of day t+1 by backtest engine):
      target(t) = 1  if mom_long(t) > 0 and mom_mid(t) > 0
      target(t) = 0  otherwise (including insufficient lookback t < 252)
  - Warmup output start: from the 121st bar onward (index >= 120).
  - End-of-sample forced flat dates per RULES.md: 2026-11-27 and 2026-11-30 -> target = 0.

Usage:
  python 03_执行结果/03_审核与修订/初版/S06_双动量.py <input_ohlcv_csv> <output_signals_csv>
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

WARMUP_BARS = 120
LONG_WINDOW = 252
MID_WINDOW = 60
FORCED_FLAT_DATES = frozenset({"2026-11-27", "2026-11-30"})


def load_daily_close(input_path: Path) -> tuple[list[str], list[float]]:
    """Read date and close columns from the daily OHLCV CSV."""
    dates: list[str] = []
    closes: list[float] = []
    with input_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or "date" not in reader.fieldnames or "close" not in reader.fieldnames:
            raise ValueError(f"Input CSV must contain 'date' and 'close' columns: {input_path}")
        for row in reader:
            date_str = row["date"].strip()
            close_val = float(row["close"])
            dates.append(date_str)
            closes.append(close_val)
    return dates, closes


def generate_signals(dates: list[str], closes: list[float]) -> list[tuple[str, int]]:
    """Compute daily 0/1 target signals from index WARMUP_BARS onward."""
    n = len(dates)
    if n <= WARMUP_BARS:
        return []

    signals: list[tuple[str, int]] = []
    min_required = max(LONG_WINDOW, MID_WINDOW)

    for i in range(WARMUP_BARS, n):
        date_str = dates[i]
        if date_str in FORCED_FLAT_DATES:
            target = 0
        elif i < min_required:
            target = 0
        else:
            prev_long = closes[i - LONG_WINDOW]
            prev_mid = closes[i - MID_WINDOW]
            if prev_long > 0.0 and prev_mid > 0.0:
                mom_long = closes[i] / prev_long - 1.0
                mom_mid = closes[i] / prev_mid - 1.0
                target = 1 if (mom_long > 0.0 and mom_mid > 0.0) else 0
            else:
                target = 0
        signals.append((date_str, target))

    return signals


def write_signals(output_path: Path, signals: list[tuple[str, int]]) -> None:
    """Write signals CSV with header 'date,target'."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["date", "target"])
        for date_str, target in signals:
            writer.writerow([date_str, target])


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        sys.stderr.write("Usage: python 03_执行结果/03_审核与修订/初版/S06_双动量.py <input_ohlcv_csv> <output_signals_csv>\n")
        return 1

    input_path = Path(argv[1])
    output_path = Path(argv[2])

    dates, closes = load_daily_close(input_path)
    signals = generate_signals(dates, closes)
    write_signals(output_path, signals)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
