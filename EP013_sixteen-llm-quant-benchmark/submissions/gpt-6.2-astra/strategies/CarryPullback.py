import numpy as np
import pandas as pd

from freqtrade.enums import CandleType, RunMode
from freqtrade.strategy import CategoricalParameter, IStrategy


class CarryPullback(IStrategy):
    timeframe = "4h"
    can_short = True
    startup_candle_count = 192
    stoploss = -0.18
    minimal_roi = {}
    position_adjustment_enable = False

    carry_weight = CategoricalParameter([0.50, 0.75, 0.90], default=0.75, space="buy")
    width = CategoricalParameter([3, 4], default=3, space="buy")
    buffer = CategoricalParameter([4, 6], default=4, space="buy")
    countertrend_floor = CategoricalParameter([0.20, 0.50], default=0.50, space="buy")

    def informative_pairs(self):
        return [(pair, "1h", CandleType.FUNDING_RATE) for pair in self.dp.current_whitelist()]

    def factor_score(self, df, pair):
        price = np.log(df["close"].where(df["volume"] > 0))
        risk = price.diff().rolling(126).std().clip(lower=0.003)
        trend = (price.shift(12) - price.shift(180)) / (risk * np.sqrt(168))
        pullback = (price.shift(12) - price) / (risk * np.sqrt(12))
        return 0.55 * trend.clip(-3, 3) + 0.45 * pullback.clip(-3, 3)

    @staticmethod
    def carry_score(rates, dates):
        # Sum actual settlements per UTC day so different funding cadences are comparable.
        events = rates.drop_duplicates("date").set_index("date")["open"].sort_index()
        if events.empty:
            return pd.Series(np.nan, index=dates)
        # Right label is the first instant AFTER the day's events.
        daily = events.resample("1D", closed="left", label="right").sum(min_count=1)
        carry = -daily.rolling(5, min_periods=5).mean()
        return carry.reindex(dates, method="ffill", tolerance=pd.Timedelta(hours=23))

    def _build_ranks(self):
        prices, carries, trends = {}, {}, {}
        for pair in self.dp.current_whitelist():
            candles = self.dp.get_pair_dataframe(pair, self.timeframe)
            rates = self.dp.get_pair_dataframe(pair, "1h", candle_type="funding_rate")
            if candles.empty or rates.empty:
                continue
            dates = pd.DatetimeIndex(candles["date"])
            prices[pair] = pd.Series(self.factor_score(candles, pair).to_numpy(), index=dates)
            carries[pair] = self.carry_score(rates, dates)
            bars = candles.set_index("date")
            close = bars["close"].where(bars["volume"] > 0)
            mean = close.rolling(126).mean()
            trends[pair] = close.gt(mean).where(mean.notna()).astype(float)

        price = pd.DataFrame(prices)
        carry = pd.DataFrame(carries).reindex_like(price)
        eligible = price.notna() & carry.notna()
        price_rank = price.where(eligible).rank(axis=1, pct=True)
        carry_rank = carry.where(eligible).rank(axis=1, pct=True)
        ranks = {}
        for weight in self.carry_weight.range:
            composite = (1 - weight) * price_rank + weight * carry_rank
            # Fixed universe; skip an incomplete cross section. Shift by clock time.
            ranks[weight] = composite.where(eligible.sum(axis=1) == 20, axis=0).rank(
                axis=1, ascending=False, method="average"
            ).shift(freq="4h") if not composite.empty else composite
        trend = pd.DataFrame(trends)
        breadth = trend.mean(axis=1).where(trend.count(axis=1) == 20)
        if not breadth.empty:
            breadth = breadth.shift(freq="4h")
        return ranks, breadth

    def populate_indicators(self, dataframe, metadata):
        # Historical runs share one panel per strategy instance. Refresh on each live pass.
        if getattr(self, "_ranks", None) is None or self.dp.runmode in (RunMode.LIVE, RunMode.DRY_RUN):
            self._ranks, self._breadth = self._build_ranks()
        for weight, panel in self._ranks.items():
            name = f"rank_{weight}"
            pair = metadata["pair"]
            dataframe[name] = dataframe["date"].map(panel[pair]) if pair in panel else np.nan
        dataframe["breadth"] = dataframe["date"].map(self._breadth)
        price = np.log(dataframe["close"].where(dataframe["volume"] > 0))
        dataframe["daily_risk"] = price.diff().rolling(126).std().shift(1) * np.sqrt(6)
        return dataframe

    def populate_entry_trend(self, dataframe, metadata):
        rank = dataframe[f"rank_{self.carry_weight.value}"]
        rebalance = dataframe["date"].dt.hour.isin([0, 12])
        dataframe["enter_long"] = (rebalance & (rank <= self.width.value)).astype(int)
        dataframe["enter_short"] = (rebalance & (rank >= 21 - self.width.value)).astype(int)
        return dataframe

    def populate_exit_trend(self, dataframe, metadata):
        rank = dataframe[f"rank_{self.carry_weight.value}"]
        rebalance = dataframe["date"].dt.hour.isin([0, 12])
        boundary = self.width.value + self.buffer.value
        dataframe["exit_long"] = (rebalance & (rank.isna() | (rank > boundary))).astype(int)
        dataframe["exit_short"] = (rebalance & (rank.isna() | (rank < 21 - boundary))).astype(int)
        return dataframe

    def custom_stake_amount(self, pair, current_time, current_rate, proposed_stake,
                            min_stake, max_stake, leverage, entry_tag, side, **kwargs):
        candles, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)
        if candles.empty:
            return 0.0
        risk = candles["daily_risk"].iat[-1]
        breadth = candles["breadth"].iat[-1]
        if not np.isfinite(risk) or risk <= 0 or not np.isfinite(breadth):
            return 0.0
        support = breadth if side == "long" else 1.0 - breadth
        floor = self.countertrend_floor.value
        regime_size = floor + (1.0 - floor) * min(1.0, 2.0 * support)
        return proposed_stake * min(1.0, 0.035 / risk) * regime_size

    def leverage(self, pair, current_time, current_rate, proposed_leverage, max_leverage, side, **kwargs):
        return 1.0
