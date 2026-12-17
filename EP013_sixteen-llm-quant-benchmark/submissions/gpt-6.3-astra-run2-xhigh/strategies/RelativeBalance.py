"""四小时横截面策略。所有参数在 entry 阶段读取，排名在映射前滞后一根。"""
import numpy as np
import pandas as pd
from freqtrade.strategy import IStrategy, IntParameter


class RelativeBalance(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "4h"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 180
    stoploss = -0.16
    minimal_roi = {}
    use_exit_signal = True
    position_adjustment_enable = False

    days = IntParameter(4, 14, default=9, space="buy")
    location = IntParameter(0, 5, default=0, space="buy")
    risk_weight = IntParameter(0, 5, default=4, space="buy")
    width = IntParameter(2, 4, default=4, space="buy")
    buffer = IntParameter(2, 6, default=5, space="buy")

    def __init__(self, config):
        super().__init__(config)
        selected = config.get("_ep013", {}).get("buy")
        if selected:
            # 原生文件与配置应一致。只设置加载值，不在信号阶段锁死 Hyperopt 参数。
            native = getattr(self, "_ft_params_from_file", {}).get("buy")
            if native and native != selected:
                raise ValueError("RelativeBalance.json 与 config.json 中的 buy 参数不一致")
            self.buy_params = dict(selected)

    def leverage(self, pair, current_time, current_rate, proposed_leverage,
                 max_leverage, side, **kwargs):
        return 1.0

    def factor_score(self, df, pair):
        n = 6 * self.days.value
        p = self.location.value / 5
        log_close = np.log(df["close"])
        direction = np.sign(log_close.diff())
        span = df["high"] - df["low"]
        location = ((2 * df["close"] - df["high"] - df["low"])
                    / span.where(span > 0)).fillna(0)
        bar = (1 - p) * direction + p * 1.7 * location
        trend = (bar.rolling(n).mean() * np.sqrt(n)
                 + .5 * bar.rolling(2*n).mean() * np.sqrt(2*n))
        risk = np.log(df["high"] / df["low"]).rolling(126).mean()
        score = trend - .5 * self.risk_weight.value * np.log(risk.clip(lower=1e-5))
        return score.rolling(6).mean().where(df["volume"] > 0)

    def _build_ranks(self):
        scores = {}
        for pair in self.dp.current_whitelist():
            raw = self.dp.get_pair_dataframe(pair, self.timeframe)
            s = self.factor_score(raw, pair)
            scores[pair] = pd.Series(s.to_numpy(), index=pd.DatetimeIndex(raw["date"]))
        panel = pd.DataFrame(scores).sort_index()
        # 缺任一有效分数时不接纳新仓。按 UTC 时间对齐后整体延迟。
        ranks = panel.rank(axis=1, method="average")
        return ranks.where(panel.notna().all(axis=1), axis=0).shift(1)

    def populate_indicators(self, dataframe, metadata):
        return dataframe

    def populate_entry_trend(self, dataframe, metadata):
        key = (self.days.value, self.location.value, self.risk_weight.value)
        if getattr(self, "_rank_key", None) != key:
            self._ranks = self._build_ranks()
            self._rank_key = key
        r = dataframe["date"].map(self._ranks[metadata["pair"]])
        dataframe["xs_rank"] = r
        refresh = dataframe["date"].dt.hour.mod(12).eq(0)
        dataframe["enter_long"] = (refresh & (r > 20 - self.width.value)).astype(int)
        dataframe["enter_short"] = (refresh & (r <= self.width.value)).astype(int)
        return dataframe

    def populate_exit_trend(self, dataframe, metadata):
        r = dataframe["xs_rank"]
        k = self.width.value + self.buffer.value
        dataframe["exit_long"] = (r.isna() | (r <= 20 - k)).astype(int)
        dataframe["exit_short"] = (r.isna() | (r > k)).astype(int)
        return dataframe
