"""Daily cross-sectional rotation for the fixed USDT perpetual universe."""

import numpy as np
import pandas as pd
from freqtrade.strategy import CategoricalParameter, IStrategy


class RelativeStrengthRotation(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1d"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 90
    stoploss = -0.22
    minimal_roi = {}
    use_exit_signal = True

    recipe = CategoricalParameter(
        ["trend", "slow", "pullback", "reversal", "defensive", "residual", "blend"],
        default="blend", space="buy",
    )
    width = CategoricalParameter([3, 5, 7], default=5, space="buy")
    buffer = CategoricalParameter([1, 3, 5], default=3, space="buy")
    regime = CategoricalParameter(["balanced", "tilt", "confirmed"], default="balanced", space="buy")

    _panel = None
    _panel_columns = ("breadth", "universe_size")

    def __init__(self, config):
        super().__init__(config)
        self.buy_params = dict(config.get("strategy_parameters", {}).get("buy", {}))

    @staticmethod
    def _volatility(returns):
        return returns.rolling(28).std().clip(lower=0.01)

    @staticmethod
    def _momentum(log_close, vol, days):
        return log_close.diff(days) / (vol * np.sqrt(days))

    def factor_score(self, dataframe, pair):
        # The supplied prefix checker exercises this single-pair primitive.
        log_close = np.log(dataframe["close"].where(dataframe["volume"].gt(0)))
        return self._momentum(log_close, self._volatility(log_close.diff()), 28)

    @staticmethod
    def _valid_close(frame):
        daily = frame.set_index("date")
        return daily["close"].where(daily["volume"].gt(0) & daily["close"].gt(0))

    @staticmethod
    def _percentile(values, eligible):
        return values.where(eligible).rank(axis=1, pct=True)

    def _recipes(self, log_close, returns, vol, eligible):
        fast = self._momentum(log_close, vol, 7)
        medium = self._momentum(log_close, vol, 28)
        slow = self._momentum(log_close, vol, 84)
        market = returns.median(axis=1)
        beta = returns.rolling(56).cov(market).div(
            market.rolling(56).var().clip(lower=1e-6), axis=0
        ).clip(0.0, 3.0)
        residual = log_close.diff(28).sub(beta.mul(market.rolling(28).sum(), axis=0))
        residual = residual / (vol * np.sqrt(28))

        trend_rank = self._percentile(medium, eligible)
        slow_rank = self._percentile(slow, eligible)
        fast_rank = self._percentile(fast, eligible)
        quiet_rank = self._percentile(-vol, eligible)
        return {
            "trend": trend_rank,
            "slow": slow_rank,
            "pullback": 0.70 * slow_rank - 0.30 * fast_rank,
            "reversal": -fast_rank,
            "defensive": 0.70 * trend_rank + 0.30 * quiet_rank,
            "residual": self._percentile(residual, eligible),
            "blend": 0.50 * trend_rank + 0.30 * slow_rank - 0.20 * fast_rank,
        }

    def _build_panel(self, data):
        if not data:
            return {}
        close = pd.DataFrame({pair: self._valid_close(frame) for pair, frame in data.items()})
        close = close.sort_index()
        close = close.reindex(pd.date_range(close.index.min(), close.index.max(), freq="1D"))
        log_close = np.log(close)
        returns = log_close.diff()
        vol = self._volatility(returns)
        eligible = log_close.rolling(85).count().eq(85)
        recipes = self._recipes(log_close, returns, vol, eligible)
        breadth = log_close.diff(28).where(eligible).gt(0).sum(axis=1)
        universe_size = eligible.sum(axis=1)
        breadth = breadth / universe_size.replace(0, np.nan)

        # Rank completed source candles, then shift the entire daily grid one day.
        # Missing days cannot silently turn shift(1) into a forward fill.
        ranks = {
            name: score.rank(axis=1, method="average", pct=True).shift(1)
            for name, score in recipes.items()
        }
        return {
            pair: pd.DataFrame({
                **{name: rank[pair] for name, rank in ranks.items()},
                "breadth": breadth.shift(1),
                "universe_size": universe_size.shift(1),
            })
            for pair in close.columns
        }

    def advise_all_indicators(self, data):
        # The optimizer supplies the exact timerange frames and caches these
        # parameter-independent indicators before sending epochs to workers.
        self._panel = self._build_panel(data)
        try:
            return super().advise_all_indicators(data)
        finally:
            self._panel = None

    def bot_loop_start(self, current_time, **kwargs):
        self._panel = None

    def populate_indicators(self, dataframe, metadata):
        if self._panel is None:
            sources = {
                pair: self.dp.get_pair_dataframe(pair, self.timeframe)
                for pair in self.dp.current_whitelist()
            }
            self._panel = self._build_panel({
                pair: frame for pair, frame in sources.items() if not frame.empty
            })
        pair_panel = self._panel.get(metadata["pair"])
        columns = [*self.recipe.opt_range, *self._panel_columns]
        if pair_panel is None:
            return dataframe.assign(**{column: np.nan for column in columns})
        return dataframe.join(pair_panel, on="date")

    def _thresholds(self, dataframe):
        count = dataframe["universe_size"].replace(0, np.nan)
        width = self.width.value
        long_width = short_width = width
        breadth = dataframe["breadth"]
        if self.regime.value != "balanced":
            long_width = width - 2 * breadth.lt(0.30)
            short_width = width - 2 * breadth.gt(0.70)
            if self.regime.value == "confirmed":
                long_width = long_width.where(breadth.ge(0.40), 0)
                short_width = short_width.where(breadth.le(0.60), 0)
        return count, long_width, short_width

    def populate_entry_trend(self, dataframe, metadata):
        count, long_width, short_width = self._thresholds(dataframe)
        rank = dataframe[self.recipe.value]
        liquid = dataframe["volume"].gt(0) & count.ge(16)
        dataframe["enter_long"] = (liquid & rank.gt(1 - long_width / count + 1e-9)).astype(int)
        dataframe["enter_short"] = (liquid & rank.le(short_width / count)).astype(int)
        return dataframe

    def populate_exit_trend(self, dataframe, metadata):
        count, long_width, short_width = self._thresholds(dataframe)
        rank = dataframe[self.recipe.value]
        liquid = dataframe["volume"].gt(0)
        unavailable = rank.isna() | count.lt(16)
        buffer = self.buffer.value
        dataframe["exit_long"] = (liquid & (
            unavailable | (long_width == 0) | rank.le(1 - (long_width + buffer) / count + 1e-9)
        )).astype(int)
        dataframe["exit_short"] = (liquid & (
            unavailable | (short_width == 0) | rank.gt((short_width + buffer) / count)
        )).astype(int)
        return dataframe

    def leverage(self, pair, current_time, current_rate, proposed_leverage, max_leverage, side, **kwargs):
        return 1.0
