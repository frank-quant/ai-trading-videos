"""
Cross-sectional Donchian channel-position breakout strategy (4h timeframe).

Subclasses CrossSectionalBase. `factor_score` is strictly causal and uses only OHLCV
(close rolling channel position). Ranking, shift(1) protection, hysteresis exits and
min_hold are inherited from the scaffold. Leverage is fixed at 1.0.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from freqtrade.strategy import DecimalParameter, IntParameter
from freqtrade.strategy.parameters import BaseParameter

from cross_sectional_base import CrossSectionalBase


class XSDonchianBreakout(CrossSectionalBase):
    timeframe = "4h"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 200
    stoploss = -0.5
    minimal_roi = {"0": 100}

    n_long = IntParameter(3, 10, default=6, space="buy", optimize=True)
    n_short = IntParameter(3, 10, default=5, space="buy", optimize=True)
    exit_buffer = DecimalParameter(0.10, 0.50, default=0.16, decimals=2, space="buy", optimize=True)
    min_hold = IntParameter(0, 48, default=13, space="buy", optimize=True)
    win_days = IntParameter(8, 30, default=21, space="buy", optimize=True)

    buy_params: dict = {
        "n_long": 6,
        "n_short": 5,
        "exit_buffer": 0.16,
        "min_hold": 13,
        "win_days": 21,
    }

    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        n = int(self.win_days.value) * 6
        lo = df["close"].rolling(n).min()
        hi = df["close"].rolling(n).max()
        denom = (hi - lo).replace(0.0, np.nan)
        return (df["close"] - lo) / denom

    def ft_load_hyper_params(self, hyperopt: bool = False) -> None:
        super().ft_load_hyper_params(hyperopt)
        if not hyperopt:
            cfg_params = self.config.get("strategy_parameters", {}) or {}
            for name, val in cfg_params.items():
                attr = getattr(self, name, None)
                if isinstance(attr, BaseParameter) and attr.space == "buy":
                    attr.value = val

    def leverage(self, pair, current_time, current_rate, proposed_leverage,
                 max_leverage, side, **kwargs):
        return 1.0
