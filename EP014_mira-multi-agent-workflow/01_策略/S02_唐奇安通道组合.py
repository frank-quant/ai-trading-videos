#!/usr/bin/env python3
"""
S02/v1 策略实现：唐奇安通道突破 + CHOP 震荡指数过滤 + CCI/ATR 风控策略

信源编号：Q03
信源名称：唐奇安通道突破 + CHOP 震荡指数过滤 + CCI/ATR 风控策略
原文链接：https://zhuanlan.zhihu.com/p/2118344525265555594
本地信源：
  - brief/quant_strategies.md (Q03 节)
  - brief/quant_strategies.json
  - brief/raw/quant_zhihu_donchian_atr.json

命令行接口：
  python 01_策略/S02_唐奇安通道组合.py <行情CSV> <信号CSV>
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path
from typing import List, Optional, Tuple


# ---------------------------------------------------------------------------
# 策略固定参数（严格忠于 Q03 信源，不扫参数）
# ---------------------------------------------------------------------------
WARMUP_BARS = 120          # 前 120 根仅用于指标计算，从第 121 根起输出信号
DONCHIAN_ENTRY_WIN = 20    # 唐奇安上轨回看窗口（不含当日，shift(1)）
DONCHIAN_EXIT_WIN = 10     # 唐奇安下轨回看窗口（不含当日，shift(1)）
CHOP_WIN = 14              # CHOP 震荡指数周期
CHOP_THRESHOLD = 50.0      # CHOP 趋势过滤阈值（< 50 视为趋势态）
CCI_WIN = 20               # CCI 顺势指标周期
CCI_CONSTANT = 0.015       # Lambert 经典常数
CCI_THRESHOLD = 100.0      # CCI 多头动能确认阈值（> 100）
ATR_WIN = 14               # ATR(14) 周期
ATR_STOP_MULT = 2.0        # 动态追踪止损倍数（2.0 * ATR(14)）
EPS = 1e-12                # 防除零极小值

# RULES.md 规定的期末强制清仓日（截断测试中非这两日绝不强制清仓）
FORCE_FLAT_DATES = frozenset({"2026-11-27", "2026-11-30"})


def load_ohlc(csv_path: Path) -> Tuple[List[str], List[float], List[float], List[float]]:
    """读取行情 CSV，返回 (dates, highs, lows, closes)。"""
    dates: List[str] = []
    highs: List[float] = []
    lows: List[float] = []
    closes: List[float] = []

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"date", "open", "high", "low", "close"}
        if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
            raise ValueError(f"输入行情 CSV 缺少必要字段 {required}，实际表头: {reader.fieldnames}")

        for row in reader:
            dates.append(row["date"].strip())
            highs.append(float(row["high"]))
            lows.append(float(row["low"]))
            closes.append(float(row["close"]))

    return dates, highs, lows, closes


def compute_indicators(
    highs: List[float],
    lows: List[float],
    closes: List[float],
) -> Tuple[
    List[Optional[float]],
    List[Optional[float]],
    List[Optional[float]],
    List[Optional[float]],
    List[Optional[float]],
]:
    """
    严格因果地逐日计算全部指标（当日 t 仅使用 <= t 的数据）：
      - donchian_hi[t]: max(high[t-20 : t])，严格不含当日 t
      - donchian_lo[t]: min(low[t-10 : t])，严格不含当日 t
      - chop14[t]: 100 * log10(sum(TR[t-13:t+1]) / (HH14 - LL14)) / log10(14)
      - cci20[t]: (TP[t] - SMA(TP,20)[t]) / (0.015 * MD(TP,20)[t])
      - atr14[t]: mean(TR[t-13:t+1])
    """
    n = len(closes)
    if n == 0:
        return [], [], [], [], []

    tr: List[float] = [0.0] * n
    tp: List[float] = [0.0] * n
    for i in range(n):
        tp[i] = (highs[i] + lows[i] + closes[i]) / 3.0
        if i == 0:
            tr[i] = highs[0] - lows[0]
        else:
            prev_c = closes[i - 1]
            tr[i] = max(
                highs[i] - lows[i],
                abs(highs[i] - prev_c),
                abs(lows[i] - prev_c),
            )

    donchian_hi: List[Optional[float]] = [None] * n
    donchian_lo: List[Optional[float]] = [None] * n
    chop14: List[Optional[float]] = [None] * n
    cci20: List[Optional[float]] = [None] * n
    atr14: List[Optional[float]] = [None] * n

    log10_chop_win = math.log10(float(CHOP_WIN))

    for i in range(n):
        # 1. 唐奇安通道：严格前移 1 日（不含当日 i）
        if i >= DONCHIAN_ENTRY_WIN:
            donchian_hi[i] = max(highs[i - DONCHIAN_ENTRY_WIN : i])
        if i >= DONCHIAN_EXIT_WIN:
            donchian_lo[i] = min(lows[i - DONCHIAN_EXIT_WIN : i])

        # 2. ATR(14) 与 CHOP(14)：使用含当日在内的近 14 根已收盘 K 线
        if i >= ATR_WIN - 1:
            sum_tr = sum(tr[i - ATR_WIN + 1 : i + 1])
            atr14[i] = sum_tr / float(ATR_WIN)

        if i >= CHOP_WIN - 1:
            sum_tr_chop = sum(tr[i - CHOP_WIN + 1 : i + 1])
            hh_chop = max(highs[i - CHOP_WIN + 1 : i + 1])
            ll_chop = min(lows[i - CHOP_WIN + 1 : i + 1])
            price_range = hh_chop - ll_chop
            if price_range <= EPS or sum_tr_chop <= EPS:
                # 极差为零或无波幅时防除零，视作极度横盘（CHOP=100），禁止开仓
                chop14[i] = 100.0
            else:
                ratio = sum_tr_chop / price_range
                # 浮点边界保护：ratio 理论上 >= 1.0，避免极罕见误差导致 log10 输入 <= 0
                chop14[i] = 100.0 * math.log10(max(ratio, 1.0)) / log10_chop_win

        # 3. CCI(20)：使用含当日在内的近 20 根典型价格 TP
        if i >= CCI_WIN - 1:
            tp_win = tp[i - CCI_WIN + 1 : i + 1]
            sma_tp = sum(tp_win) / float(CCI_WIN)
            mean_dev = sum(abs(x - sma_tp) for x in tp_win) / float(CCI_WIN)
            if mean_dev <= EPS:
                cci20[i] = 0.0
            else:
                cci20[i] = (tp[i] - sma_tp) / (CCI_CONSTANT * mean_dev)

    return donchian_hi, donchian_lo, chop14, cci20, atr14


def generate_signals(
    dates: List[str],
    highs: List[float],
    lows: List[float],
    closes: List[float],
) -> List[Tuple[str, int]]:
    """
    运行严格因果的逐日状态机，输出去掉前 WARMUP_BARS 根后的 (date, target) 列表。

    状态转换规则（当日收盘计算，次日开盘由回测执行）：
      - 期末强制清仓日（2026-11-27、2026-11-30）：无论持仓与否均强制置 0 并重置追踪状态。
      - 空仓态 (pos == 0)：
          若所有指标就绪，且同时满足：
            1) close[i] > donchian_hi[i]   (突破过去 20 日不含当日的最高价上轨)
            2) chop14[i] < 50.0            (CHOP(14) 震荡指数处于趋势区)
            3) cci20[i] > 100.0            (CCI(20) 多头动能确认)
          则收盘发出建仓信号 target = 1（pos = 1, peak_high = None，从次日持仓首日起追踪最高价）。
      - 持仓态 (pos == 1)：
          先用当日最高价更新入场后持仓期最高价 peak_high = max(peak_high, high[i])，
          若满足任一退出条件：
            1) close[i] < donchian_lo[i]                 (跌破过去 10 日不含当日的最低价下轨)
            2) close[i] < peak_high - 2.0 * atr14[i]     (较入场后最高价回撤超过 2x ATR(14))
          则收盘发出平仓信号 target = 0（pos = 0, peak_high = None）；否则继续持有 target = 1。
    """
    n = len(dates)
    if n <= WARMUP_BARS:
        return []

    donchian_hi, donchian_lo, chop14, cci20, atr14 = compute_indicators(highs, lows, closes)

    signals: List[Tuple[str, int]] = []
    pos = 0
    peak_high: Optional[float] = None

    for i in range(WARMUP_BARS, n):
        date_str = dates[i]

        # 规则指定的期末强制清仓日
        if date_str in FORCE_FLAT_DATES:
            pos = 0
            peak_high = None
            signals.append((date_str, 0))
            continue

        d_hi = donchian_hi[i]
        d_lo = donchian_lo[i]
        chop = chop14[i]
        cci = cci20[i]
        atr = atr14[i]

        # 样本不足保护：任意指标未就绪时强制保持空仓写 0
        if d_hi is None or d_lo is None or chop is None or cci is None or atr is None:
            pos = 0
            peak_high = None
            signals.append((date_str, 0))
            continue

        c = closes[i]
        h = highs[i]

        if pos == 0:
            if (c > d_hi) and (chop < CHOP_THRESHOLD) and (cci > CCI_THRESHOLD):
                pos = 1
                peak_high = None
        else:
            # 实际持仓自信号次日开盘起，故从入场后的首个交易日开始更新持仓最高价
            peak_high = h if peak_high is None else max(peak_high, h)
            break_lower = c < d_lo
            hit_atr_stop = c < (peak_high - ATR_STOP_MULT * atr)
            if break_lower or hit_atr_stop:
                pos = 0
                peak_high = None

        signals.append((date_str, pos))

    return signals


def write_signals(signals: List[Tuple[str, int]], out_path: Path) -> None:
    """将信号写入 CSV，表头严格为 date,target。"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["date", "target"])
        for date_str, target in signals:
            if target not in (0, 1):
                raise ValueError(f"非法 target 值 {target}（日期 {date_str}），仅允许 0 或 1")
            writer.writerow([date_str, target])


def main(argv: List[str]) -> int:
    if len(argv) != 3:
        sys.stderr.write("用法: python 01_策略/S02_唐奇安通道组合.py <行情CSV> <信号CSV>\n")
        return 2

    in_path = Path(argv[1])
    out_path = Path(argv[2])

    dates, highs, lows, closes = load_ohlc(in_path)
    signals = generate_signals(dates, highs, lows, closes)
    write_signals(signals, out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
