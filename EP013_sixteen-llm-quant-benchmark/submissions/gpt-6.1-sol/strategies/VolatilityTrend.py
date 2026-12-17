"""Causal, volatility-scaled time-series trend following for the fixed universe."""
import numpy as np
import pandas as pd
import talib.abstract as ta
from freqtrade.strategy import IStrategy, CategoricalParameter, DecimalParameter


class VolatilityTrend(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "4h"
    can_short = True
    startup_candle_count = 240
    process_only_new_candles = True
    stoploss = -0.12
    minimal_roi = {}
    use_exit_signal = True
    trailing_stop = False
    position_adjustment_enable = False

    fast = CategoricalParameter([24, 48, 72], default=48, space="buy")
    slow = CategoricalParameter([120, 180, 240], default=180, space="buy")
    entry_z = DecimalParameter(0.5, 2.5, default=1.0, decimals=1, space="buy")
    exit_z = DecimalParameter(0.0, 0.4, default=0.3, decimals=1, space="buy")
    breakout = CategoricalParameter([12, 24, 48], default=24, space="buy")

    def ft_load_hyper_params(self, hyperopt: bool = False) -> None:
        # Make the submitted config authoritative for ordinary backtesting.
        # Hyperopt used the initial snapshot with no pinned config parameters.
        pinned = self.config.get("_strategy_parameters", {}).get(type(self).__name__)
        if pinned is not None:
            expected = {"fast", "slow", "entry_z", "exit_z", "breakout"}
            if set(pinned) != expected:
                raise ValueError("Incomplete or unknown pinned VolatilityTrend parameters")
            self.buy_params = dict(pinned)
            self._ft_params_from_file["buy"] = dict(pinned)
        super().ft_load_hyper_params(hyperopt)

    def populate_indicators(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        for n in [24, 48, 72, 120, 180, 240]:
            dataframe[f"ema_{n}"] = ta.EMA(dataframe, timeperiod=n)
        dataframe["atr"] = ta.ATR(dataframe, timeperiod=24)
        for n in [12, 24, 48]:
            # Exclude the observation being tested from the breakout channel.
            dataframe[f"high_{n}"] = dataframe["high"].rolling(n).max().shift(1)
            dataframe[f"low_{n}"] = dataframe["low"].rolling(n).min().shift(1)
        dataframe["volatility"] = dataframe["close"].pct_change().rolling(42).std()
        return dataframe

    def populate_entry_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        f = dataframe[f"ema_{self.fast.value}"]
        s = dataframe[f"ema_{self.slow.value}"]
        z = (f - s) / dataframe["atr"].replace(0, np.nan)
        # All signal inputs are lagged one whole candle; Freqtrade then executes
        # at the following candle's open. No current trading candle is used.
        long = ((z > self.entry_z.value)
                & (dataframe["close"] > dataframe[f"high_{self.breakout.value}"])
                & (dataframe["close"] > f) & (dataframe["volume"] > 0))
        short = ((z < -self.entry_z.value)
                 & (dataframe["close"] < dataframe[f"low_{self.breakout.value}"])
                 & (dataframe["close"] < f) & (dataframe["volume"] > 0))
        dataframe["enter_long"] = long.shift(1, fill_value=False).astype(int)
        dataframe["enter_short"] = short.shift(1, fill_value=False).astype(int)
        dataframe["enter_tag"] = "trend_breakout"
        return dataframe

    def populate_exit_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        z = ((dataframe[f"ema_{self.fast.value}"] - dataframe[f"ema_{self.slow.value}"])
             / dataframe["atr"].replace(0, np.nan))
        dataframe["exit_long"] = (z < self.exit_z.value).shift(1, fill_value=False).astype(int)
        dataframe["exit_short"] = (z > -self.exit_z.value).shift(1, fill_value=False).astype(int)
        return dataframe

    def custom_stake_amount(self, pair, current_time, current_rate, proposed_stake,
                            min_stake, max_stake, leverage, entry_tag, side, **kwargs):
        # Equal upper bounds prevent the first signals consuming the whole wallet.
        # Target daily contribution vol about 0.15% per position, capped at 4.95% NAV.
        dataframe, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)
        if dataframe is None or len(dataframe) < 2:
            return 0.0
        sigma = float(dataframe.iloc[-2]["volatility"]) * np.sqrt(6.0)
        if not np.isfinite(sigma) or sigma <= 0:
            return 0.0
        weight = min(0.0495, 0.0015 / sigma)
        stake = self.wallets.get_total_stake_amount() * weight
        if min_stake is not None and stake < min_stake:
            return 0.0
        return min(stake, max_stake)

    def leverage(self, pair, current_time, current_rate, proposed_leverage,
                 max_leverage, side, **kwargs):
        return 1.0
