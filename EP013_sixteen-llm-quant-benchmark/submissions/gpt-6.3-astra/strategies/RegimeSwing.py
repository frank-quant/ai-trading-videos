"""4h cross-sectional breakouts. All signal inputs are lagged one full bar."""
import numpy as np
import pandas as pd
from freqtrade.strategy import IStrategy, IntParameter


class RegimeSwing(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "4h"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 200
    minimal_roi = {}
    stoploss = -0.14
    use_exit_signal = True
    position_adjustment_enable = False

    window = IntParameter(0, 3, default=0, space="buy")
    trend_weight = IntParameter(1, 6, default=1, space="buy")
    tail = IntParameter(2, 4, default=3, space="buy")
    stretch = IntParameter(4, 9, default=8, space="buy")
    release = IntParameter(7, 12, default=7, space="buy")
    market_window = IntParameter(0, 2, default=1, space="buy")
    windows = (6, 12, 18, 24)
    market_windows = (90, 120, 150)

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
        returns = pd.DataFrame({p: f["close"].pct_change(fill_method=None)
                                for p, f in raw.items()}).sort_index()
        market = returns.mean(axis=1).where(returns.count(axis=1).eq(20))
        for j, lookback in enumerate(self.market_windows):
            drift = market.rolling(lookback).sum().shift(1)
            for p in raw:
                result[p][f"market{j}"] = drift
        for i, length in enumerate(self.windows):
            values = {p: self._features(df, length) for p, df in raw.items()}
            moves = pd.DataFrame({p: v[0] for p, v in values.items()}).sort_index()
            trends = pd.DataFrame({p: v[1] for p, v in values.items()}).sort_index()
            for w in range(1, 7):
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
        drift = dataframe[f"market{self.market_window.value}"]
        # Avoid buying into broad downtrends or chasing shorts after a crash.
        dataframe["enter_long"] = ((r <= k) & (m >= z) & (drift >= -0.05)).astype(int)
        dataframe["enter_short"] = ((r >= 21 - k) & (m <= -z) & drift.between(-0.15, 0.05)).astype(int)
        return dataframe

    def populate_exit_trend(self, dataframe, metadata):
        r = self._rank(dataframe)
        b = self.release.value
        dataframe["exit_long"] = ((r > b) | r.isna()).astype(int)
        dataframe["exit_short"] = ((r < 21 - b) | r.isna()).astype(int)
        return dataframe

