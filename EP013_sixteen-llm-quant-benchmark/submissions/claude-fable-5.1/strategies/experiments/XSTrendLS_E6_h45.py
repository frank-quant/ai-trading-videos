# 对照实验（工作文件）：H=45 天
from freqtrade.strategy import IntParameter
from XSTrendLS import XSTrendLS


class XSTrendLS_E6_h45(XSTrendLS):
    max_hold_days = IntParameter(0, 60, default=45, space='buy', optimize=True)
