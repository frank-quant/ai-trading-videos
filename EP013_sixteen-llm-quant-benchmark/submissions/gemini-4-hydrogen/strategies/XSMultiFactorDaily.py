# -*- coding: utf-8 -*-
"""
XSMultiFactorDaily: Cross-Sectional Multi-Factor Long-Short Strategy (1d)
Uses CrossSectionalBase for causal 20-pair alignment and shift(1) protection.
Combines risk-adjusted multi-horizon momentum, trend efficiency ratio,
and short-term reversal, with hysteresis band and minimum holding period
to control turnover and transaction costs.
"""
import numpy as np
import pandas as pd
from freqtrade.strategy import IntParameter, DecimalParameter
from cross_sectional_base import CrossSectionalBase


class XSMultiFactorDaily(CrossSectionalBase):
    timeframe = "1d"
    startup_candle_count = 120

    # Portfolio & turnover controls (final selected params from Hyperopt ep=283)
    n_long = IntParameter(2, 9, default=8, space="buy", optimize=True)
    n_short = IntParameter(2, 9, default=3, space="buy", optimize=True)
    exit_buffer = DecimalParameter(0.05, 0.35, default=0.08, decimals=2, space="buy", optimize=True)
    min_hold = IntParameter(1, 14, default=11, space="buy", optimize=True)

    # Factor horizons & weights (final selected params from Hyperopt ep=283)
    mom_fast = IntParameter(3, 14, default=14, space="buy", optimize=True)
    mom_slow = IntParameter(14, 60, default=59, space="buy", optimize=True)
    rev_window = IntParameter(1, 5, default=2, space="buy", optimize=True)
    w_er = DecimalParameter(0.0, 0.6, default=0.58, decimals=2, space="buy", optimize=True)
    w_rev = DecimalParameter(-0.4, 0.8, default=0.79, decimals=2, space="buy", optimize=True)

    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        close = df["close"].astype(float)
        ret1 = close.pct_change()
        vol = ret1.rolling(21, min_periods=10).std().replace(0.0, np.nan)

        mf = int(self.mom_fast.value)
        ms = int(self.mom_slow.value)
        rv = int(self.rev_window.value)

        # Risk-adjusted multi-horizon momentum
        r_fast = close.pct_change(mf) / (vol * np.sqrt(mf))
        r_slow = close.pct_change(ms) / (vol * np.sqrt(ms))

        # Signed Trend Efficiency Ratio
        net_chg = close - close.shift(mf)
        abs_chg = close.diff().abs().rolling(mf, min_periods=max(2, mf // 2)).sum().replace(0.0, np.nan)
        er = net_chg / abs_chg

        # Short-term reversal
        r_rev = -(close.pct_change(rv) / (vol * np.sqrt(rv)))

        score = 0.40 * r_fast + 0.40 * r_slow + float(self.w_er.value) * er + float(self.w_rev.value) * r_rev
        return score.clip(-5.0, 5.0)
