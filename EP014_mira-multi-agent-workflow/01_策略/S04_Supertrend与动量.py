"""S04/v1 Strategy: Supertrend(ATR=10, Factor=3.0) Trend Gate + 3-Month (63d) Momentum Filter.

Source:
    Q07 | Backtested Supertrend with momentum
    Reddit r/IndiaAlgoTrading (u/ComprehensiveKey6924, 2026-09-08)
    https://www.reddit.com/r/IndiaAlgoTrading/comments/1wanhig/backtested_supertrend_with_momentum/

Usage:
    python 01_策略/S04_Supertrend与动量.py <market_csv> <signals_csv>
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

# Fixed parameters strictly faithful to Q07 (no parameter sweep)
ATR_PERIOD: int = 10
SUPERTREND_FACTOR: float = 3.0
MOMENTUM_WINDOW: int = 63  # ~3 months of trading days
WARMUP_BARS: int = 120
FORCE_FLAT_DATES: frozenset[str] = frozenset({"2026-11-27", "2026-11-30"})


def load_ohlc(csv_path: Path) -> list[tuple[str, float, float, float]]:
    """Read (date, high, low, close) rows from a daily OHLCV CSV file."""
    rows: list[tuple[str, float, float, float]] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"date", "high", "low", "close"}
        if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
            raise ValueError(
                f"Input CSV must contain columns {sorted(required)}, got {reader.fieldnames}"
            )
        for row in reader:
            date_str = row["date"].strip()
            high = float(row["high"])
            low = float(row["low"])
            close = float(row["close"])
            rows.append((date_str, high, low, close))
    return rows


def generate_signals(
    rows: list[tuple[str, float, float, float]],
    atr_period: int = ATR_PERIOD,
    factor: float = SUPERTREND_FACTOR,
    momentum_window: int = MOMENTUM_WINDOW,
    warmup_bars: int = WARMUP_BARS,
    force_flat_dates: frozenset[str] = FORCE_FLAT_DATES,
) -> list[tuple[str, int]]:
    """Compute strictly causal daily signals (date, target) after warmup_bars.

    Single forward pass: at index i, calculations only use bar i and earlier bars
    (<= i), guaranteeing zero look-ahead bias and exact truncation invariance.
    """
    n = len(rows)
    closes: list[float] = [r[3] for r in rows]

    signals: list[tuple[str, int]] = []

    tr_sum = 0.0
    prev_atr: float | None = None
    prev_final_upper: float | None = None
    prev_final_lower: float | None = None
    prev_st_dir: int = 0

    for i in range(n):
        date_str, high, low, close = rows[i]

        # 1. True Range (causal: uses bar i and close[i - 1])
        if i == 0:
            tr = high - low
        else:
            prev_close = closes[i - 1]
            tr = max(
                high - low,
                abs(high - prev_close),
                abs(low - prev_close),
            )

        # 2. Wilder's RMA ATR(atr_period) (causal recursion)
        atr: float | None
        if i < atr_period - 1:
            tr_sum += tr
            atr = None
        elif i == atr_period - 1:
            tr_sum += tr
            atr = tr_sum / atr_period
        else:
            assert prev_atr is not None
            atr = ((atr_period - 1) * prev_atr + tr) / atr_period

        # 3. Supertrend(atr_period, factor) final bands & trend direction (causal recursion)
        final_upper: float | None
        final_lower: float | None
        st_dir: int

        if atr is None or not math.isfinite(atr):
            final_upper = None
            final_lower = None
            st_dir = 0
        else:
            hl2 = 0.5 * (high + low)
            basic_upper = hl2 + factor * atr
            basic_lower = hl2 - factor * atr

            if prev_final_upper is None or prev_final_lower is None:
                # First valid ATR bar
                final_upper = basic_upper
                final_lower = basic_lower
                st_dir = 1 if close >= hl2 else -1
            else:
                prev_close = closes[i - 1]
                # Final upper band ratchets downward while previous close <= prev_final_upper
                if basic_upper < prev_final_upper or prev_close > prev_final_upper:
                    final_upper = basic_upper
                else:
                    final_upper = prev_final_upper

                # Final lower band ratchets upward while previous close >= prev_final_lower
                if basic_lower > prev_final_lower or prev_close < prev_final_lower:
                    final_lower = basic_lower
                else:
                    final_lower = prev_final_lower

                # Trend direction transition based on current close vs active band
                if prev_st_dir == 1:
                    st_dir = -1 if close < final_lower else 1
                else:
                    st_dir = 1 if close > final_upper else -1

        # 4. 3-month (63 trading days) price momentum (causal)
        ret_mom: float | None
        if i < momentum_window:
            ret_mom = None
        else:
            past_close = closes[i - momentum_window]
            if past_close > 0.0 and math.isfinite(past_close) and math.isfinite(close):
                ret_mom = close / past_close - 1.0
            else:
                ret_mom = None

        # 5. Target position decision at day i close (executed next open by backtester)
        if date_str in force_flat_dates:
            target = 0
        elif st_dir == 1 and ret_mom is not None and math.isfinite(ret_mom) and ret_mom > 0.0:
            target = 1
        else:
            target = 0

        # Emit output strictly after warmup period
        if i >= warmup_bars:
            signals.append((date_str, target))

        # Persist strictly causal state to next bar
        prev_atr = atr
        prev_final_upper = final_upper
        prev_final_lower = final_lower
        prev_st_dir = st_dir

    return signals


def write_signals(csv_path: Path, signals: list[tuple[str, int]]) -> None:
    """Write signals to CSV with header `date,target`."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["date", "target"])
        for date_str, target in signals:
            writer.writerow([date_str, target])


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        sys.stderr.write(
            f"Usage: python {argv[0]} <market_csv> <signals_csv>\n"
        )
        return 1

    market_csv = Path(argv[1])
    signals_csv = Path(argv[2])

    rows = load_ohlc(market_csv)
    signals = generate_signals(rows)
    write_signals(signals_csv, signals)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
