# -*- coding: utf-8 -*-
"""
XSMomRev —— 横截面风险调整动量 + 短期反转（多空）
====================================================
家族：横截面多因子排序（CrossSectionalBase 脚手架）。
周期：1d（手续费 0.06%/侧，低换手优先）。

因子（全部因果，只用当根及之前 OHLCV）：
    score = (mom_W - rev_w * ret_R) / (vol_V + eps)
      mom_W = close.pct_change(W)          中期动量（W 日收益）
      ret_R = close.pct_change(R)          短期收益（R 日），以 rev_w 权重做反转倾斜
      vol_V = 日收益的 V 日滚动标准差       已实现波动，用于风险调整
  横截面百分位排名后：排名最高 n_long 做多，最低 n_short 做空。
  换手控制：exit_buffer 滞后带 + min_hold 最短持仓（脚手架机制）。

因果性：factor_score 只用当根及之前数据；横截面对齐与 shift(1) 由脚手架
_build_panel 强制保证（t 根决策只用 t-1 收盘可知的横截面）。
"""
import pandas as pd
from freqtrade.strategy import IntParameter, DecimalParameter
from cross_sectional_base import CrossSectionalBase


class XSMomRev(CrossSectionalBase):
    timeframe = "1d"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 200
    stoploss = -0.99
    minimal_roi = {"0": 100}

    # ---- 因子参数（buy 空间）----
    # 最终选定参数 = 第3轮 ep93（默认值即最终值，参数文件亦同）。
    # 选择依据见 design.md / run.md：双段>=1、多空均衡、无亏损年约束下，
    # 于 loss 噪声带内偏好更高训练夏普与更低换手。
    mom_window = IntParameter(10, 16, default=15, space="buy", optimize=True)
    vol_window = IntParameter(35, 50, default=42, space="buy", optimize=True)
    rev_window = IntParameter(1, 3, default=2, space="buy", optimize=True)
    rev_weight = DecimalParameter(0.4, 1.2, default=0.70, decimals=2,
                                  space="buy", optimize=True)

    # ---- 组合与换手参数（覆盖脚手架默认范围，1d 下按“天”计）----
    n_long = IntParameter(3, 5, default=5, space="buy", optimize=True)
    n_short = IntParameter(3, 5, default=3, space="buy", optimize=True)
    exit_buffer = DecimalParameter(0.0, 0.15, default=0.14, decimals=2,
                                   space="buy", optimize=True)
    min_hold = IntParameter(10, 14, default=14, space="buy", optimize=True)

    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        close = df["close"]
        w = int(self.mom_window.value)
        v = int(self.vol_window.value)
        r = int(self.rev_window.value)
        rw = float(self.rev_weight.value)
        mom = close.pct_change(w)
        ret_short = close.pct_change(r)
        vol = close.pct_change().rolling(v).std()
        return (mom - rw * ret_short) / (vol + 1e-6)
