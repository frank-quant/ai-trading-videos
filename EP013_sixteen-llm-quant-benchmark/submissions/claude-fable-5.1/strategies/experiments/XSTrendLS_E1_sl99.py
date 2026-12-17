# 对照实验（工作文件）：在 XSTrendLS 基础上只改一项。
from freqtrade.strategy import IntParameter
from XSTrendLS import XSTrendLS


class XSTrendLS_E1_sl99(XSTrendLS):
    stoploss = -0.99
