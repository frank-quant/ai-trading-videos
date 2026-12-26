#!/usr/bin/env python3
"""
S05 v1 — 上升趋势逢低买入策略（Uptrend Dip-Buying）
信源：Q08｜上升趋势逢低买入（Uptrend Dip-Buying）与次日开盘成交防过拟合框架
来源：Reddit r/algotrading (u/tanweer919)
URL ：https://www.reddit.com/r/algotrading/comments/1x2owmo/i_backtested_100_retail_trading_strategies_700/

CLI 用法：
    python 03_执行结果/03_审核与修订/初版/S05_上升趋势逢低买.py <行情CSV> <信号CSV>

规则概要（纯日线 OHLCV，仅用当日及历史数据，严禁未来函数）：
1. 预热期：前 120 根 K 线仅用于计算指标，从第 121 根（索引 120）起逐日输出信号。
2. 趋势过滤：收盘价位于 120 日简单移动平均线之上（Close > MA120）。
3. 回调入场（空仓时）：
   - Close > MA120（上升趋势确认）；
   - RSI(3) < 25 或 连续 2 个交易日收跌（Close[t] < Close[t-1] < Close[t-2]）；
   - Close < MA5（确保价格已回落至短期均线下方，避免与 MA5 修复退出条件冲突）。
   满足上述条件当日收盘发出买入信号（target = 1），次日开盘成交。
4. 修复/风控退出（持仓时）：
   满足以下任一条件当日收盘发出清仓信号（target = 0）：
   - Close > MA5（短线均值回归修复完成）；
   - RSI(3) > 65（短线反弹动能释放）；
   - Close < MA120（跌破长期趋势线，趋势破坏止损）；
   - 持有达到最长持有天数上限（MAX_HOLD_DAYS = 10 个交易日，时间止损）。
5. 期末强制清仓：2026-11-27 与 2026-11-30 强制输出 0；对截断行情动态输出去掉前 120 根
   后的全部日期，不在非指定期末日强行清仓，保证截断重跑与全量前缀逐行一致。
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import List, Optional, Tuple

# 固定策略参数（严格按 Q08 信源设定，不扫参数刷榜）
WARMUP_BARS: int = 120
TREND_MA_WINDOW: int = 120
EXIT_MA_WINDOW: int = 5
RSI_PERIOD: int = 3
RSI_ENTRY_THRESHOLD: float = 25.0
RSI_EXIT_THRESHOLD: float = 65.0
MAX_HOLD_DAYS: int = 10
FORCE_FLAT_DATES = frozenset({"2026-11-27", "2026-11-30"})


def load_daily_closes(csv_path: Path) -> Tuple[List[str], List[float]]:
    """读取日线行情 CSV，返回 (dates, closes) 列表。"""
    dates: List[str] = []
    closes: List[float] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            date_str = row["date"].strip()
            close_val = float(row["close"])
            dates.append(date_str)
            closes.append(close_val)
    return dates, closes


def compute_sma(values: List[float], window: int) -> List[Optional[float]]:
    """严格因果的滚动简单移动平均（SMA），样本不足返回 None。"""
    n = len(values)
    result: List[Optional[float]] = [None] * n
    if window <= 0 or n < window:
        return result

    running_sum = 0.0
    for i, v in enumerate(values):
        running_sum += v
        if i >= window:
            running_sum -= values[i - window]
        if i >= window - 1:
            result[i] = running_sum / window
    return result


def compute_wilder_rsi(closes: List[float], period: int) -> List[Optional[float]]:
    """
    严格因果的 Wilder RSI 计算（仅依赖 0..t 历史收盘价）。
    - 第 0..period-1 根样本不足，返回 None；
    - 第 period 根用前 period 个日涨跌幅的算术平均初始化 avg_gain / avg_loss；
    - 后续每日递推：avg = (prev_avg * (period - 1) + curr) / period。
    """
    n = len(closes)
    result: List[Optional[float]] = [None] * n
    if period <= 0 or n <= period:
        return result

    init_gain = 0.0
    init_loss = 0.0
    for i in range(1, period + 1):
        delta = closes[i] - closes[i - 1]
        if delta > 0.0:
            init_gain += delta
        elif delta < 0.0:
            init_loss += -delta

    avg_gain = init_gain / period
    avg_loss = init_loss / period

    def _rsi_from_avgs(ag: float, al: float) -> float:
        if ag == 0.0 and al == 0.0:
            return 50.0
        if al == 0.0:
            return 100.0
        rs = ag / al
        return 100.0 - 100.0 / (1.0 + rs)

    result[period] = _rsi_from_avgs(avg_gain, avg_loss)

    for i in range(period + 1, n):
        delta = closes[i] - closes[i - 1]
        gain = delta if delta > 0.0 else 0.0
        loss = -delta if delta < 0.0 else 0.0
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        result[i] = _rsi_from_avgs(avg_gain, avg_loss)

    return result


def generate_signals(dates: List[str], closes: List[float]) -> List[Tuple[str, int]]:
    """
    生成自第 WARMUP_BARS+1 根（索引 120）起的逐日 (date, target) 信号序列。
    状态机从索引 WARMUP_BARS 开始以空仓（pos=0, hold_days=0）启动。
    """
    n = len(dates)
    if n <= WARMUP_BARS:
        return []

    ma120 = compute_sma(closes, TREND_MA_WINDOW)
    ma5 = compute_sma(closes, EXIT_MA_WINDOW)
    rsi3 = compute_wilder_rsi(closes, RSI_PERIOD)

    signals: List[Tuple[str, int]] = []
    pos = 0
    hold_days = 0  # 已连续发出 target=1 的交易日数（对应次日开盘买入后的持仓天数）

    for i in range(WARMUP_BARS, n):
        date_str = dates[i]

        # 规则要求：2026-11-27 和 2026-11-30 强制清仓写 0
        if date_str in FORCE_FLAT_DATES:
            pos = 0
            hold_days = 0
            signals.append((date_str, 0))
            continue

        cur_close = closes[i]
        cur_ma120 = ma120[i]
        cur_ma5 = ma5[i]
        cur_rsi3 = rsi3[i]

        # 指标样本不足时保持空仓
        if cur_ma120 is None or cur_ma5 is None or cur_rsi3 is None or i < 2:
            pos = 0
            hold_days = 0
            signals.append((date_str, 0))
            continue

        uptrend = cur_close > cur_ma120

        if pos == 0:
            two_consecutive_down = (
                cur_close < closes[i - 1] and closes[i - 1] < closes[i - 2]
            )
            dip = (cur_rsi3 < RSI_ENTRY_THRESHOLD) or two_consecutive_down
            below_short_ma = cur_close < cur_ma5

            if uptrend and dip and below_short_ma:
                pos = 1
                hold_days = 1
                signals.append((date_str, 1))
            else:
                signals.append((date_str, 0))
        else:
            exit_rebound_ma5 = cur_close > cur_ma5
            exit_rebound_rsi = cur_rsi3 > RSI_EXIT_THRESHOLD
            exit_trend_break = not uptrend
            exit_time_stop = hold_days >= MAX_HOLD_DAYS

            if (
                exit_rebound_ma5
                or exit_rebound_rsi
                or exit_trend_break
                or exit_time_stop
            ):
                pos = 0
                hold_days = 0
                signals.append((date_str, 0))
            else:
                hold_days += 1
                signals.append((date_str, 1))

    return signals


def write_signals(out_path: Path, signals: List[Tuple[str, int]]) -> None:
    """将 (date, target) 信号写入 CSV，表头严格为 date,target。"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["date", "target"])
        for date_str, target in signals:
            writer.writerow([date_str, target])


def main(argv: List[str]) -> int:
    if len(argv) != 3:
        sys.stderr.write("Usage: python 03_执行结果/03_审核与修订/初版/S05_上升趋势逢低买.py <input_ohlcv.csv> <output_signals.csv>\n")
        return 1

    input_path = Path(argv[1])
    output_path = Path(argv[2])

    dates, closes = load_daily_closes(input_path)
    signals = generate_signals(dates, closes)
    write_signals(output_path, signals)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
