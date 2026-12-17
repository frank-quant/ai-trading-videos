# 对照实验（工作文件）：H=30 天 + 止损 -0.50
from freqtrade.strategy import IntParameter
from XSTrendLS import XSTrendLS


class XSTrendLS_E5_h30sl50(XSTrendLS):
    stoploss = -0.50
    max_hold_days = IntParameter(0, 60, default=30, space='buy', optimize=True)
