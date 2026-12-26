#!/usr/bin/env python3
"""S03 v1 — Q06: ADX + ATR + 200EMA 三状态市场体制切换策略（Trend / Range / Panic）

信源：Q06（@RohOnChain, https://x.com/i/web/status/2116226213287186930）
本地信源：brief/quant_strategies.md（Q06 节）、brief/quant_strategies.json、brief/raw/quant_x_search.json

命令行用法：
    python 01_策略/S03_三状态切换.py <行情CSV> <信号CSV>

核心规则（日线 OHLC 纯多头/空仓，严格因果计算，无未来函数）：
1. 体制识别（带 ADX 20-25 迟滞缓冲带）：
   - PANIC：ATR(14) >= ATR(14) 过去 90 日滚动 90% 分位 -> 恐慌熔断，禁止开新仓并清仓（target=0）；
   - TREND：非 PANIC 且 ADX(14) > 25；
   - RANGE：非 PANIC 且 ADX(14) < 20；
   - 迟滞缓冲带：非 PANIC 且 20 <= ADX(14) <= 25 时，维持前一日非 PANIC 体制。
2. 交易逻辑（按当日收盘计算信号，次日开盘成交由回测引擎执行）：
   - TREND 开仓：Close > EMA(200) 且 Close > 前 20 日最高价（严格 shift(1)）；
   - TREND 离场：触发 2x ATR(14) 追踪止损，或 Close < EMA(200)，或进入 PANIC；
   - RANGE 开仓：Close < 布林下轨(20, 2) 且 RSI(14) < 30；
   - RANGE 离场：Close >= 布林中轨(MA20) 止盈，或触发 2x ATR(14) 止损，或进入 PANIC。
3. 预热与期末规则：
   - 输出从输入行情第 121 根（索引 120）开始逐日输出；
   - EMA(200) 前 200 根样本不足时（索引 0..198）严格保持空仓写 0；
   - 2026-11-27 与 2026-11-30 强制清仓写 0（不对其他截断末日强行清仓）。
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

WARMUP_OUTPUT_BARS = 120
FORCED_FLAT_DATES = frozenset({"2026-11-27", "2026-11-30"})

# 固定策略参数（严格按 Q06 原文设定，不做参数寻优）
ATR_PERIOD = 14
ATR_Q_WINDOW = 90
ATR_Q_LEVEL = 0.90
ADX_PERIOD = 14
ADX_TREND_TH = 25.0
ADX_RANGE_TH = 20.0
EMA_PERIOD = 200
BREAKOUT_WINDOW = 20
BB_WINDOW = 20
BB_NUM_STD = 2.0
RSI_PERIOD = 14
RSI_OVERSOLD = 30.0
ATR_STOP_MULT = 2.0


def load_ohlc_csv(path: Path) -> Tuple[List[str], List[float], List[float], List[float]]:
    """读取行情 CSV，返回 dates, highs, lows, closes。"""
    dates: List[str] = []
    highs: List[float] = []
    lows: List[float] = []
    closes: List[float] = []

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            dates.append(row["date"].strip())
            highs.append(float(row["high"]))
            lows.append(float(row["low"]))
            closes.append(float(row["close"]))

    return dates, highs, lows, closes


def linear_quantile(values: List[float], q: float) -> float:
    """线性插值分位数（与 pandas/numpy 默认 linear 方法一致）。"""
    s = sorted(values)
    n = len(s)
    if n == 1:
        return s[0]
    pos = q * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return s[lo]
    return s[lo] + (pos - lo) * (s[hi] - s[lo])


def compute_indicators(
    highs: List[float],
    lows: List[float],
    closes: List[float],
) -> Dict[str, List[Optional[float]]]:
    """严格因果地计算策略所需全部日线技术指标。"""
    n = len(closes)

    # 1. True Range
    tr: List[float] = [0.0] * n
    if n > 0:
        tr[0] = highs[0] - lows[0]
    for t in range(1, n):
        hl = highs[t] - lows[t]
        hc = abs(highs[t] - closes[t - 1])
        lc = abs(lows[t] - closes[t - 1])
        tr[t] = max(hl, hc, lc)

    # 2. Wilder ATR(14)
    atr: List[Optional[float]] = [None] * n
    if n >= ATR_PERIOD:
        atr[ATR_PERIOD - 1] = sum(tr[:ATR_PERIOD]) / ATR_PERIOD
        for t in range(ATR_PERIOD, n):
            prev_atr = atr[t - 1]
            assert prev_atr is not None
            atr[t] = (prev_atr * (ATR_PERIOD - 1) + tr[t]) / ATR_PERIOD

    # 3. ATR(14) 90日滚动 90% 分位
    atr_q90: List[Optional[float]] = [None] * n
    first_q_idx = (ATR_PERIOD - 1) + (ATR_Q_WINDOW - 1)
    for t in range(first_q_idx, n):
        window = [atr[k] for k in range(t - ATR_Q_WINDOW + 1, t + 1)]
        # 区间内均已有效
        atr_q90[t] = linear_quantile(window, ATR_Q_LEVEL)  # type: ignore[arg-type]

    # 4. Wilder ADX(14)
    adx: List[Optional[float]] = [None] * n
    if n > ADX_PERIOD:
        plus_dm: List[float] = [0.0] * n
        minus_dm: List[float] = [0.0] * n
        for t in range(1, n):
            up_move = highs[t] - highs[t - 1]
            down_move = lows[t - 1] - lows[t]
            if up_move > down_move and up_move > 0.0:
                plus_dm[t] = up_move
            if down_move > up_move and down_move > 0.0:
                minus_dm[t] = down_move

        dx: List[Optional[float]] = [None] * n
        sm_tr = sum(tr[1 : ADX_PERIOD + 1]) / ADX_PERIOD
        sm_plus = sum(plus_dm[1 : ADX_PERIOD + 1]) / ADX_PERIOD
        sm_minus = sum(minus_dm[1 : ADX_PERIOD + 1]) / ADX_PERIOD

        for t in range(ADX_PERIOD, n):
            if t > ADX_PERIOD:
                sm_tr = (sm_tr * (ADX_PERIOD - 1) + tr[t]) / ADX_PERIOD
                sm_plus = (sm_plus * (ADX_PERIOD - 1) + plus_dm[t]) / ADX_PERIOD
                sm_minus = (sm_minus * (ADX_PERIOD - 1) + minus_dm[t]) / ADX_PERIOD
            plus_di = (100.0 * sm_plus / sm_tr) if sm_tr > 0.0 else 0.0
            minus_di = (100.0 * sm_minus / sm_tr) if sm_tr > 0.0 else 0.0
            di_sum = plus_di + minus_di
            dx[t] = (100.0 * abs(plus_di - minus_di) / di_sum) if di_sum > 0.0 else 0.0

        first_adx_idx = 2 * ADX_PERIOD - 1
        if n > first_adx_idx:
            dx_seed = [dx[k] for k in range(ADX_PERIOD, first_adx_idx + 1)]
            adx[first_adx_idx] = sum(dx_seed) / ADX_PERIOD  # type: ignore[arg-type]
            for t in range(first_adx_idx + 1, n):
                prev_adx = adx[t - 1]
                cur_dx = dx[t]
                assert prev_adx is not None and cur_dx is not None
                adx[t] = (prev_adx * (ADX_PERIOD - 1) + cur_dx) / ADX_PERIOD

    # 5. EMA(200)（SMA200 初始化，前 199 根样本不足保持 None）
    ema200: List[Optional[float]] = [None] * n
    if n >= EMA_PERIOD:
        alpha = 2.0 / (EMA_PERIOD + 1)
        ema200[EMA_PERIOD - 1] = sum(closes[:EMA_PERIOD]) / EMA_PERIOD
        for t in range(EMA_PERIOD, n):
            prev_ema = ema200[t - 1]
            assert prev_ema is not None
            ema200[t] = alpha * closes[t] + (1.0 - alpha) * prev_ema

    # 6. 前 20 日最高价（严格 shift(1)，不含当日）
    high20_prev: List[Optional[float]] = [None] * n
    for t in range(BREAKOUT_WINDOW, n):
        high20_prev[t] = max(highs[t - BREAKOUT_WINDOW : t])

    # 7. Bollinger Bands(20, 2)（总体标准差 ddof=0，与 TradingView/TA-Lib 一致）
    bb_mid: List[Optional[float]] = [None] * n
    bb_lower: List[Optional[float]] = [None] * n
    for t in range(BB_WINDOW - 1, n):
        window = closes[t - BB_WINDOW + 1 : t + 1]
        mu = sum(window) / BB_WINDOW
        var = sum((x - mu) ** 2 for x in window) / BB_WINDOW
        bb_mid[t] = mu
        bb_lower[t] = mu - BB_NUM_STD * math.sqrt(var)

    # 8. Wilder RSI(14)
    rsi: List[Optional[float]] = [None] * n
    if n > RSI_PERIOD:
        gains: List[float] = [0.0] * n
        losses: List[float] = [0.0] * n
        for t in range(1, n):
            diff = closes[t] - closes[t - 1]
            if diff > 0.0:
                gains[t] = diff
            elif diff < 0.0:
                losses[t] = -diff

        avg_gain = sum(gains[1 : RSI_PERIOD + 1]) / RSI_PERIOD
        avg_loss = sum(losses[1 : RSI_PERIOD + 1]) / RSI_PERIOD
        for t in range(RSI_PERIOD, n):
            if t > RSI_PERIOD:
                avg_gain = (avg_gain * (RSI_PERIOD - 1) + gains[t]) / RSI_PERIOD
                avg_loss = (avg_loss * (RSI_PERIOD - 1) + losses[t]) / RSI_PERIOD
            if avg_loss == 0.0 and avg_gain == 0.0:
                rsi[t] = 50.0
            elif avg_loss == 0.0:
                rsi[t] = 100.0
            else:
                rs = avg_gain / avg_loss
                rsi[t] = 100.0 - 100.0 / (1.0 + rs)

    return {
        "atr": atr,
        "atr_q90": atr_q90,
        "adx": adx,
        "ema200": ema200,
        "high20_prev": high20_prev,
        "bb_mid": bb_mid,
        "bb_lower": bb_lower,
        "rsi": rsi,
    }


def run_strategy(
    dates: List[str],
    highs: List[float],
    lows: List[float],
    closes: List[float],
) -> Tuple[List[int], Dict[str, int]]:
    """逐日执行三状态市场体制切换状态机，返回每日 target(0/1) 及统计信息。"""
    n = len(dates)
    ind = compute_indicators(highs, lows, closes)

    atr = ind["atr"]
    atr_q90 = ind["atr_q90"]
    adx = ind["adx"]
    ema200 = ind["ema200"]
    high20_prev = ind["high20_prev"]
    bb_mid = ind["bb_mid"]
    bb_lower = ind["bb_lower"]
    rsi = ind["rsi"]

    targets: List[int] = [0] * n
    adx_regime: Optional[str] = None  # "TREND" 或 "RANGE"（非 PANIC 时的迟滞状态）

    pos = 0
    entry_mode: Optional[str] = None  # "TREND" 或 "RANGE"
    stop_level: Optional[float] = None

    stats: Dict[str, int] = {
        "warmup_insufficient_days": 0,
        "regime_panic_days": 0,
        "regime_trend_days": 0,
        "regime_range_days": 0,
        "hysteresis_hold_days": 0,
        "entries_total": 0,
        "entries_trend": 0,
        "entries_range": 0,
        "exits_panic": 0,
        "exits_trend_trailing_stop": 0,
        "exits_trend_ema200": 0,
        "exits_range_bb_mid": 0,
        "exits_range_atr_stop": 0,
        "exits_forced_end": 0,
        "hold_days_total": 0,
        "hold_days_trend": 0,
        "hold_days_range": 0,
    }

    for t in range(n):
        date = dates[t]
        c = closes[t]
        in_output = t >= WARMUP_OUTPUT_BARS

        # 持续更新 ADX 迟滞状态（只要 ADX 有效即按当日收盘值因果转移）
        adx_val = adx[t]
        used_hysteresis = False
        if adx_val is not None:
            if adx_val > ADX_TREND_TH:
                adx_regime = "TREND"
            elif adx_val < ADX_RANGE_TH:
                adx_regime = "RANGE"
            else:
                if adx_regime is None:
                    adx_regime = "RANGE"
                else:
                    used_hysteresis = True

        # 任一指标样本不足（尤其是 EMA200 前 199 根），严格空仓写 0
        if (
            atr[t] is None
            or atr_q90[t] is None
            or adx_val is None
            or ema200[t] is None
            or high20_prev[t] is None
            or bb_mid[t] is None
            or bb_lower[t] is None
            or rsi[t] is None
            or adx_regime is None
        ):
            pos = 0
            entry_mode = None
            stop_level = None
            targets[t] = 0
            if in_output:
                stats["warmup_insufficient_days"] += 1
            continue

        atr_t = atr[t]
        atr_q90_t = atr_q90[t]
        ema200_t = ema200[t]
        high20_t = high20_prev[t]
        bb_mid_t = bb_mid[t]
        bb_lower_t = bb_lower[t]
        rsi_t = rsi[t]
        assert (
            atr_t is not None
            and atr_q90_t is not None
            and ema200_t is not None
            and high20_t is not None
            and bb_mid_t is not None
            and bb_lower_t is not None
            and rsi_t is not None
        )

        # 判定当日市场体制
        if atr_t >= atr_q90_t:
            regime = "PANIC"
            if in_output:
                stats["regime_panic_days"] += 1
        else:
            regime = adx_regime
            if in_output:
                if regime == "TREND":
                    stats["regime_trend_days"] += 1
                else:
                    stats["regime_range_days"] += 1
                if used_hysteresis:
                    stats["hysteresis_hold_days"] += 1

        # 期末强制清仓日（仅限 RULES.md 规定的 2026-11-27 与 2026-11-30）
        if date in FORCED_FLAT_DATES:
            if pos == 1 and in_output:
                stats["exits_forced_end"] += 1
            pos = 0
            entry_mode = None
            stop_level = None
            targets[t] = 0
            continue

        # 状态机核心转移逻辑
        if regime == "PANIC":
            if pos == 1 and in_output:
                stats["exits_panic"] += 1
            pos = 0
            entry_mode = None
            stop_level = None
        elif pos == 1:
            assert entry_mode is not None and stop_level is not None
            if entry_mode == "TREND":
                hit_stop = c < stop_level
                hit_ema = c < ema200_t
                if hit_stop or hit_ema:
                    if in_output:
                        if hit_stop:
                            stats["exits_trend_trailing_stop"] += 1
                        else:
                            stats["exits_trend_ema200"] += 1
                    pos = 0
                    entry_mode = None
                    stop_level = None
                else:
                    # 2x ATR 追踪止损线只升不降（棘轮上移）
                    stop_level = max(stop_level, c - ATR_STOP_MULT * atr_t)
            else:  # entry_mode == "RANGE"
                hit_tp = c >= bb_mid_t
                hit_stop = c < stop_level
                if hit_tp or hit_stop:
                    if in_output:
                        if hit_tp:
                            stats["exits_range_bb_mid"] += 1
                        else:
                            stats["exits_range_atr_stop"] += 1
                    pos = 0
                    entry_mode = None
                    stop_level = None
        else:  # pos == 0 且非 PANIC
            if regime == "TREND":
                if c > ema200_t and c > high20_t:
                    pos = 1
                    entry_mode = "TREND"
                    stop_level = c - ATR_STOP_MULT * atr_t
                    if in_output:
                        stats["entries_total"] += 1
                        stats["entries_trend"] += 1
            else:  # regime == "RANGE"
                if c < bb_lower_t and rsi_t < RSI_OVERSOLD:
                    pos = 1
                    entry_mode = "RANGE"
                    stop_level = c - ATR_STOP_MULT * atr_t
                    if in_output:
                        stats["entries_total"] += 1
                        stats["entries_range"] += 1

        targets[t] = pos
        if in_output and pos == 1:
            stats["hold_days_total"] += 1
            if entry_mode == "TREND":
                stats["hold_days_trend"] += 1
            elif entry_mode == "RANGE":
                stats["hold_days_range"] += 1

    return targets, stats


def write_signals_csv(path: Path, dates: List[str], targets: List[int]) -> int:
    """将第 121 根（索引 120）起的信号写入 CSV，返回输出行数。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8", newline="\n") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["date", "target"])
        for t in range(WARMUP_OUTPUT_BARS, len(dates)):
            writer.writerow([dates[t], targets[t]])
            count += 1
    return count


def main(argv: List[str]) -> int:
    if len(argv) != 3:
        sys.stderr.write(f"Usage: {argv[0]} <market_csv> <signals_csv>\n")
        return 1

    market_path = Path(argv[1])
    signals_path = Path(argv[2])

    dates, highs, lows, closes = load_ohlc_csv(market_path)
    targets, _ = run_strategy(dates, highs, lows, closes)
    write_signals_csv(signals_path, dates, targets)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
