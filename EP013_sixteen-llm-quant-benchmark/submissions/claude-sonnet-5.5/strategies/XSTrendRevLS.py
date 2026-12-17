# -*- coding: utf-8 -*-
"""XSTrendRevLS: 4h 横截面「波动率调整动量 + 短期反转」多空策略（基于 CrossSectionalBase）。
score = (1-w)*[ret(mom_window)/vol] - w*[ret(rev_window)/vol]，vol 为 vol_window 根的收益标准差*sqrt(窗口)。
全部只用当根及以前的数据；脚手架 shift(1) 保持不变；杠杆恒为 1。
"""
import pandas as pd
from freqtrade.strategy import IntParameter, DecimalParameter
from cross_sectional_base import CrossSectionalBase


class XSTrendRevLS(CrossSectionalBase):
    timeframe = "4h"
    startup_candle_count = 300

    mom_window = IntParameter(12, 180, default=60, space="buy", optimize=True)   # 4h根: 2天~30天
    rev_window = IntParameter(1, 12, default=3, space="buy", optimize=True)
    rev_weight = DecimalParameter(0.0, 0.6, default=0.2, decimals=2, space="buy", optimize=True)
    vol_window = IntParameter(30, 180, default=90, space="buy", optimize=False)

    n_long = IntParameter(2, 8, default=4, space="buy", optimize=True)
    n_short = IntParameter(2, 8, default=4, space="buy", optimize=True)
    exit_buffer = DecimalParameter(0.0, 0.4, default=0.2, decimals=2, space="buy", optimize=True)
    min_hold = IntParameter(0, 48, default=12, space="buy", optimize=True)

    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        c = df["close"]
        r1 = c.pct_change()
        vol = r1.rolling(self.vol_window.value).std()
        m = self.mom_window.value
        k = self.rev_window.value
        mom = c.pct_change(m) / (vol * (m ** 0.5))
        rev = c.pct_change(k) / (vol * (k ** 0.5))
        w = float(self.rev_weight.value)
        return (1 - w) * mom - w * rev
