from freqtrade.strategy import IStrategy, DecimalParameter, IntParameter

class DualTrend( IStrategy ):
    timeframe = '1d'
    can_short = True
    startup_candle_count = 120
    stoploss = -0.25
    minimal_roi = {'0': 100}
    process_only_new_candles = True
    entry_gap = DecimalParameter(0.00, 0.10, default=0.03, decimals=2, space='buy')
    exit_gap = DecimalParameter(-0.04, 0.04, default=0.00, decimals=2, space='buy')
    fast_len = IntParameter(10, 40, default=20, space='buy')
    def populate_indicators(self, dataframe, metadata):
        for n in range(10, 41):
            dataframe[f'ma_{n}'] = dataframe['close'].rolling(n).mean().shift(1)
        dataframe['slow'] = dataframe['close'].rolling(100).mean().shift(1)
        return dataframe
    def populate_entry_trend(self, dataframe, metadata):
        ratio = dataframe[f'ma_{self.fast_len.value}'] / dataframe['slow'] - 1
        dataframe.loc[(ratio > self.entry_gap.value) & (dataframe['volume'] > 0), 'enter_long'] = 1
        dataframe.loc[(ratio < -self.entry_gap.value) & (dataframe['volume'] > 0), 'enter_short'] = 1
        return dataframe
    def populate_exit_trend(self, dataframe, metadata):
        ratio = dataframe[f'ma_{self.fast_len.value}'] / dataframe['slow'] - 1
        dataframe.loc[ratio < self.exit_gap.value, 'exit_long'] = 1
        dataframe.loc[ratio > -self.exit_gap.value, 'exit_short'] = 1
        return dataframe
    def leverage(self, pair, current_time, current_rate, proposed_leverage, max_leverage, side, **kwargs):
        return 1.0
