import numpy as np
import pandas as pd
from freqtrade.strategy import DecimalParameter, IntParameter

from cross_sectional_base import CrossSectionalBase


class XSRiskAdjustedMomentum(CrossSectionalBase):
    timeframe = "4h"
    startup_candle_count = 400
    stoploss = -0.20

    n_long = IntParameter(2, 8, default=4, space="buy", optimize=True)
    n_short = IntParameter(2, 8, default=4, space="buy", optimize=True)
    exit_buffer = DecimalParameter(0.05, 0.45, default=0.20, decimals=2,
                                   space="buy", optimize=True)
    min_hold = IntParameter(3, 36, default=12, space="buy", optimize=True)

    fast_window = IntParameter(12, 72, default=36, space="buy", optimize=True)
    slow_window = IntParameter(72, 360, default=180, space="buy", optimize=True)
    reversal_window = IntParameter(3, 18, default=6, space="buy", optimize=True)
    vol_window = IntParameter(18, 90, default=42, space="buy", optimize=True)
    slow_weight = DecimalParameter(0.10, 0.80, default=0.40, decimals=2,
                                   space="buy", optimize=True)
    reversal_weight = DecimalParameter(0.00, 1.00, default=0.25, decimals=2,
                                       space="buy", optimize=True)

    def bot_start(self, **kwargs):
        configured = self.config.get("strategy_parameters", {}).get("buy")
        if configured is not None:
            self.buy_params = configured

    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        log_close = np.log(df["close"].where(df["close"] > 0))
        returns = log_close.diff()
        vol = returns.rolling(self.vol_window.value, min_periods=self.vol_window.value).std()
        vol = vol.clip(lower=1e-6)

        fast = log_close.diff(self.fast_window.value) / np.sqrt(self.fast_window.value)
        slow = log_close.diff(self.slow_window.value) / np.sqrt(self.slow_window.value)
        reversal = log_close.diff(self.reversal_window.value) / np.sqrt(
            self.reversal_window.value
        )
        slow_weight = self.slow_weight.value
        score = (
            (1.0 - slow_weight) * fast
            + slow_weight * slow
            - self.reversal_weight.value * reversal
        ) / vol
        return score.replace([np.inf, -np.inf], np.nan).clip(-20.0, 20.0)
