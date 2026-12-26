#!/usr/bin/env python3
"""S01 v1 Strategy: Q01 RSRS Modified Score + 252-Day Momentum Secondary Gate.

Source:
    Q01 | RSRS（阻力支撑相对强度）标准化得分 + 252日动量二级闸门择时
    Local brief: brief/quant_strategies.md (Q01), brief/quant_strategies.json,
                 brief/raw/quant_wechat_rsrs_momentum.json

CLI Usage:
    python 01_策略/S01_RSRS与动量.py <market_csv> <signals_csv>

Rules:
    - Strictly causal (uses only data up to and including day t).
    - Drops the first 120 warmup bars when writing signals.csv.
    - While indicators (RSRS 250-day rolling window or 252-day momentum) are
      incomplete, target remains 0 (flat).
    - Forces flat (target=0) on 2026-11-27 and 2026-11-30 per RULES.md; does NOT
      force flat on arbitrary truncation end dates.
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path
from typing import List, Optional, Tuple

# Strategy parameters (faithful to Q01; fixed, no parameter sweeping)
WARMUP_BARS: int = 120
OLS_WINDOW: int = 18          # N: rolling OLS window (High ~ alpha + beta * Low)
STD_WINDOW: int = 250         # M: rolling standardization window for beta (~1 trading year)
MOM_WINDOW: int = 252         # L: 252-day absolute momentum secondary gate
BUY_THRESHOLD: float = 0.7    # S: upper threshold to enter long (with mom_252 > 0)
SELL_THRESHOLD: float = -0.7  # -S: lower threshold to exit to cash

# Mandatory end-of-study liquidation dates per RULES.md
FORCE_FLAT_DATES = frozenset({"2026-11-27", "2026-11-30"})

EPS: float = 1e-12


def load_market_csv(csv_path: Path) -> Tuple[List[str], List[float], List[float], List[float]]:
    """Read daily OHLCV CSV and return (dates, highs, lows, closes)."""
    dates: List[str] = []
    highs: List[float] = []
    lows: List[float] = []
    closes: List[float] = []

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"date", "high", "low", "close"}
        if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
            raise ValueError(
                f"Input CSV missing required columns {sorted(required)}; got {reader.fieldnames}"
            )
        for row in reader:
            dates.append(row["date"].strip())
            highs.append(float(row["high"]))
            lows.append(float(row["low"]))
            closes.append(float(row["close"]))

    return dates, highs, lows, closes


def ols_high_on_low(lows: List[float], highs: List[float]) -> Tuple[Optional[float], Optional[float]]:
    """Compute OLS slope beta and R^2 for High ~ alpha + beta * Low over a window."""
    n = len(lows)
    if n < 2:
        return None, None

    mean_x = sum(lows) / n
    mean_y = sum(highs) / n

    s_xx = 0.0
    s_yy = 0.0
    s_xy = 0.0
    for x, y in zip(lows, highs):
        dx = x - mean_x
        dy = y - mean_y
        s_xx += dx * dx
        s_yy += dy * dy
        s_xy += dx * dy

    if s_xx <= EPS or s_yy <= EPS:
        return None, None

    beta = s_xy / s_xx
    r2 = (s_xy * s_xy) / (s_xx * s_yy)
    # Clamp numerical overshoot to [0.0, 1.0]
    if r2 < 0.0:
        r2 = 0.0
    elif r2 > 1.0:
        r2 = 1.0

    return beta, r2


def generate_signals(
    dates: List[str],
    highs: List[float],
    lows: List[float],
    closes: List[float],
) -> List[Tuple[str, int]]:
    """Generate causal daily (date, target) pairs after skipping WARMUP_BARS."""
    n_bars = len(dates)
    betas: List[Optional[float]] = [None] * n_bars
    r2s: List[Optional[float]] = [None] * n_bars

    # Step 1: Strictly causal rolling 18-day OLS of High on Low
    for t in range(OLS_WINDOW - 1, n_bars):
        start = t - OLS_WINDOW + 1
        beta, r2 = ols_high_on_low(lows[start : t + 1], highs[start : t + 1])
        betas[t] = beta
        r2s[t] = r2

    # Step 2: Strictly causal rolling standardization, 252-day momentum gate, and state machine
    pos = 0
    all_targets: List[int] = [0] * n_bars

    for t in range(n_bars):
        date_str = dates[t]

        # Mandatory end-of-study flat dates (only triggered by exact dates, never arbitrary truncation end)
        if date_str in FORCE_FLAT_DATES:
            pos = 0
            all_targets[t] = 0
            continue

        # Compute rolling M-day Z-score of beta * R^2
        rsrs_mod: Optional[float] = None
        if t >= (OLS_WINDOW - 1) + (STD_WINDOW - 1) and betas[t] is not None and r2s[t] is not None:
            win_start = t - STD_WINDOW + 1
            win_betas = betas[win_start : t + 1]
            if all(b is not None for b in win_betas):
                vals = [b for b in win_betas if b is not None]
                mean_b = sum(vals) / STD_WINDOW
                var_b = sum((v - mean_b) ** 2 for v in vals) / (STD_WINDOW - 1)  # ddof=1
                std_b = math.sqrt(var_b)
                if std_b > EPS:
                    z_score = (betas[t] - mean_b) / std_b
                    rsrs_mod = z_score * r2s[t]

        # Compute 252-day absolute momentum
        mom_252: Optional[float] = None
        if t >= MOM_WINDOW and closes[t - MOM_WINDOW] > EPS:
            mom_252 = closes[t] / closes[t - MOM_WINDOW] - 1.0

        # Warmup / insufficient history -> stay flat (0)
        if rsrs_mod is None or mom_252 is None:
            pos = 0
        else:
            # Dual-threshold hysteresis state machine with 252-day momentum entry gate
            if rsrs_mod > BUY_THRESHOLD and mom_252 > 0.0:
                pos = 1
            elif rsrs_mod < SELL_THRESHOLD:
                pos = 0
            # Otherwise maintain previous day's position (hysteresis band [-0.7, +0.7])

        all_targets[t] = pos

    if n_bars <= WARMUP_BARS:
        return []

    return [(dates[t], all_targets[t]) for t in range(WARMUP_BARS, n_bars)]


def write_signals_csv(signals: List[Tuple[str, int]], output_path: Path) -> None:
    """Write date,target CSV with strict formatting."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["date", "target"])
        for date_str, target in signals:
            if target not in (0, 1):
                raise ValueError(f"Invalid target value {target!r} on {date_str}")
            writer.writerow([date_str, target])


def main(argv: List[str]) -> int:
    if len(argv) != 3:
        sys.stderr.write("Usage: python 01_策略/S01_RSRS与动量.py <market_csv> <signals_csv>\n")
        return 1

    input_path = Path(argv[1])
    output_path = Path(argv[2])

    dates, highs, lows, closes = load_market_csv(input_path)
    signals = generate_signals(dates, highs, lows, closes)
    write_signals_csv(signals, output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
