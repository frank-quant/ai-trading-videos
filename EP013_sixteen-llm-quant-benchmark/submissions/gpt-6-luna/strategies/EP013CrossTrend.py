# -*- coding: utf-8 -*-
"""EP013:低换手、波动率标准化的横截面趋势策略。"""
import numpy as np
import pandas as pd
from freqtrade.strategy import IntParameter

from cross_sectional_base import CrossSectionalBase


class EP013CrossTrend(CrossSectionalBase):
    timeframe = "4h"
    startup_candle_count = 300

    # 中短期与中期趋势共同确认；参数在 entry 阶段计算，适配 buy-space hyperopt。
    fast_window = IntParameter(24, 72, default=42, space="buy", optimize=True)
    slow_window = IntParameter(72, 192, default=126, space="buy", optimize=True)

    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        close = df["close"].astype(float)
        fast = close.pct_change(int(self.fast_window.value))
        slow = close.pct_change(int(self.slow_window.value))
        # 近60根K线的实现波动率进行风险标准化，避免单纯追逐高波动币。
        returns = close.pct_change()
        vol = returns.rolling(60, min_periods=30).std() * np.sqrt(60.0)
        raw = 0.4 * fast + 0.6 * slow
        return raw / vol.replace(0, np.nan)
