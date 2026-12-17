"""4h cross-sectional breakouts. All signal inputs are lagged one full bar."""
import numpy as np
import pandas as pd
from freqtrade.strategy import IStrategy, IntParameter


class RelativeSwing(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "4h"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 200
    minimal_roi = {}
    stoploss = -0.14
    use_exit_signal = True
    position_adjustment_enable = False

    window = IntParameter(0, 3, default=1, space="buy")
    trend_weight = IntParameter(0, 6, default=1, space="buy")
    tail = IntParameter(1, 4, default=3, space="buy")
    stretch = IntParameter(2, 10, default=7, space="buy")
    release = IntParameter(7, 13, default=11, space="buy")
    windows = (6, 12, 24, 42)

    def leverage(self, pair, current_time, current_rate, proposed_leverage,
                 max_leverage, side, **kwargs):
        return 1.0

    @staticmethod
    def _features(df, length):
        logp = np.log(df["close"].where(df["close"] > 0))
        ret = logp.diff()
        sigma = ret.rolling(120).std().clip(lower=0.006)
        # The long leg of the indicator ends where the shorter one starts.
        trend = (logp.shift(length) - logp.shift(180)) / (sigma * np.sqrt(180 - length))
        move = logp.diff(length) / (sigma * np.sqrt(length))
        active = df["volume"].gt(0).rolling(length).min().eq(1)
        return move.where(active), trend.where(active).clip(-3, 3)

    def factor_score(self, df, pair):
        move, trend = self._features(df, self.windows[self.window.value])
        return move + self.trend_weight.value * 0.2 * trend

    def _make_panel(self):
        raw = {}
        for pair in self.dp.current_whitelist():
            frame = self.dp.get_pair_dataframe(pair=pair, timeframe=self.timeframe)
            if frame is None or frame.empty:
                continue
            raw[pair] = frame.set_index("date")
        result = {pair: pd.DataFrame(index=df.index) for pair, df in raw.items()}
        for i, length in enumerate(self.windows):
            values = {p: self._features(df, length) for p, df in raw.items()}
            moves = pd.DataFrame({p: v[0] for p, v in values.items()}).sort_index()
            trends = pd.DataFrame({p: v[1] for p, v in values.items()}).sort_index()
            for w in range(7):
                scores = moves + 0.2 * w * trends
                ranked = scores.rank(axis=1, method="average", ascending=False)
                ranked = ranked.where(scores.count(axis=1).eq(20), axis=0).shift(1)
                for p in raw:
                    result[p][f"r{i}_{w}"] = ranked[p]
            for p in raw:
                result[p][f"m{i}"] = moves[p].shift(1)
        return result

    def populate_indicators(self, dataframe, metadata):
        # Freqtrade computes indicators once before Hyperopt. No parameter is
        # sampled here. Keep a single instance-local panel for this batch.
        dates = dataframe["date"]
        key = (dates.iloc[0], dates.iloc[-1], len(dates), tuple(self.dp.current_whitelist()))
        if getattr(self, "_panel_key", None) != key:
            self._panel = self._make_panel()
            self._panel_key = key
        features = self._panel[metadata["pair"]].reindex(dates)
        features.index = dataframe.index
        return pd.concat([dataframe, features], axis=1)

    def _rank(self, df):
        return df[f"r{self.window.value}_{self.trend_weight.value}"]

    def populate_entry_trend(self, dataframe, metadata):
        r = self._rank(dataframe)
        m = dataframe[f"m{self.window.value}"]
        k, z = self.tail.value, 0.2 * self.stretch.value
        dataframe["enter_long"] = ((r <= k) & (m >= z)).astype(int)
        dataframe["enter_short"] = ((r >= 21 - k) & (m <= -z)).astype(int)
        return dataframe

    def populate_exit_trend(self, dataframe, metadata):
        r = self._rank(dataframe)
        b = self.release.value
        dataframe["exit_long"] = ((r > b) | r.isna()).astype(int)
        dataframe["exit_short"] = ((r < 21 - b) | r.isna()).astype(int)
        return dataframe

