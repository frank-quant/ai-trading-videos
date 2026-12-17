# 对照实验（工作文件）：在 XSTrendLS 基础上只改一项。
from freqtrade.strategy import IntParameter
from XSTrendLS import XSTrendLS


class XSTrendLS_E4_h30(XSTrendLS):
    max_hold_days = IntParameter(0, 60, default=30, space='buy', optimize=True)
