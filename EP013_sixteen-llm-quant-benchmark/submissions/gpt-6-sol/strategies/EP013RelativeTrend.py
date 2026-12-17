# -*- coding: utf-8 -*-
"""4h cross-sectional risk-adjusted trend with short-term reversal adjustment."""
import numpy as np
import pandas as pd
from freqtrade.strategy import IntParameter, DecimalParameter
from cross_sectional_base import CrossSectionalBase


class EP013RelativeTrend(CrossSectionalBase):
    timeframe = "4h"
    startup_candle_count = 300
    stoploss = -0.25
    minimal_roi = {"0": 100}

    # All tunable parameters are in the required buy space.
    trend_bars = IntParameter(42, 180, default=90, space="buy", optimize=True)
    reversal_weight = DecimalParameter(0.0, 1.0, default=0.35, decimals=2,
                                       space="buy", optimize=True)
    n_long = IntParameter(2, 6, default=4, space="buy", optimize=True)
    n_short = IntParameter(2, 6, default=4, space="buy", optimize=True)
    exit_buffer = DecimalParameter(0.10, 0.35, default=0.20, decimals=2,
                                   space="buy", optimize=True)
    min_hold = IntParameter(6, 36, default=18, space="buy", optimize=True)

    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        close = df["close"]
        log_close = np.log(close)
        ret = log_close.diff()
        # 30 bars of realized volatility; trailing-only, no full-sample fit.
        vol = ret.rolling(30, min_periods=30).std().clip(lower=1e-4)
        medium = (log_close - log_close.shift(self.trend_bars.value)) / (
            vol * np.sqrt(self.trend_bars.value))
        recent = (log_close - log_close.shift(6)) / (vol * np.sqrt(6))
        return medium - float(self.reversal_weight.value) * recent

    def confirm_trade_exit(self, pair, trade, order_type, amount, rate, time_in_force,
                           exit_reason, current_time, **kwargs):
        # Never postpone a protective exit to satisfy a turnover constraint.
        if exit_reason != "exit_signal":
            return True
        return super().confirm_trade_exit(pair, trade, order_type, amount, rate,
                                          time_in_force, exit_reason, current_time,
                                          **kwargs)
