# -*- coding: utf-8 -*-
"""
XSVolAdjMomLS：日线、横截面波动率调整动量的多空策略（基于 CrossSectionalBase 脚手架）。

因子（仅使用 OHLCV，因果）：
    score_t = ( close_t / close_{t-N} - 1 ) / ( std(日收益, N) * sqrt(N) )
  即过去 N 日收益除以同期波动（类似于 N 日夏普）。做多横截面分数最高的 n_long 个币，
  做空分数最低的 n_short 个币。脚手架的 shift(1) 保证 t 时点决策只用 t-1 及之前的信息。
"""
import numpy as np
import pandas as pd
from freqtrade.strategy import IntParameter

from cross_sectional_base import CrossSectionalBase


class XSVolAdjMomLS(CrossSectionalBase):
    timeframe = "1d"
    startup_candle_count = 200

    # 回看窗口（可 hyperopt，buy 空间）
    lookback = IntParameter(20, 120, default=60, space="buy", optimize=True)

    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        n = int(self.lookback.value)
        close = df["close"].astype("float64")
        ret1 = close.pct_change()
        ret_n = close / close.shift(n) - 1.0
        vol = ret1.rolling(n, min_periods=n).std()
        return ret_n / (vol * np.sqrt(n) + 1e-12)
