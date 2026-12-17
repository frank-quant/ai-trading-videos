# -*- coding: utf-8 -*-
"""
ArgonXSMultiFactor: Cross-Sectional Risk-Adjusted Multi-Factor Long-Short Strategy
==================================================================================
Inherits from CrossSectionalBase (strictly preserving shift(1) panel alignment and
1.0x isolated futures leverage).

Strategy Family:
  Cross-Sectional Multi-Factor with Volatility-Normalized Position Sizing & Turnover Control

Economic Factors (all computed causally on single-asset 4h OHLCV before cross-sectional ranking):
  1. Risk-Adjusted Medium-Term Momentum (IR_med):
     Cumulative log return over `mom_window` bars divided by realized log-return standard
     deviation over `mom_window` bars. Captures persistent cross-sectional winners/losers
     penalized for excessive return volatility.
  2. Short-Term Overreaction Reversal (ST_rev):
     Negative cumulative log return over `rev_window` bars normalized by medium-term
     realized volatility. Avoids chasing short-term price spikes/Exhaustion candles and
     improves entry timing within medium-term trends.
  3. Volume-Confirmed Trend Impulse (Vol_trend):
     Log ratio of short-term dollar volume MA to medium-term dollar volume MA, multiplied
     by the sign of medium-term momentum. Rewards trends backed by expanding participation.
  4. Upside/Downside Tail Asymmetry (Tail_asym):
     Difference between rolling upside semi-volatility and downside semi-volatility
     normalized by total volatility. Captures directional skewness of recent price action.

Turnover & Risk Controls:
  - `timeframe = "4h"` (6 bars/day): Balances signal responsiveness and transaction cost control
    under the 0.06% per-side fee constraint.
  - `n_long`, `n_short`: Symmetric or asymmetric top/bottom selection from the 20-pair pool.
  - `exit_buffer`: Rank hysteresis zone; positions are only exited when rank deteriorates
    beyond the entry threshold by `exit_buffer`.
  - `min_hold`: Minimum holding duration (in 4h bars) before signal exits are permitted.
  - `max_hold`: Maximum holding duration (in 4h bars) to prevent stale position lock-in and
    periodic mark-to-market realization.
  - `stop_loss_pct`: Causal intrabar/close protective stop loss executed in `custom_exit`.
"""
import numpy as np
import pandas as pd
from freqtrade.exchange import timeframe_to_minutes
from freqtrade.strategy import DecimalParameter, IntParameter
from cross_sectional_base import CrossSectionalBase


class ArgonXSMultiFactor(CrossSectionalBase):
    timeframe = "4h"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 240
    stoploss = -0.99
    minimal_roi = {"0": 100}

    # --- Portfolio Selection & Turnover Control Parameters (all in 'buy' space) ---
    n_long = IntParameter(2, 6, default=4, space="buy", optimize=True)
    n_short = IntParameter(2, 6, default=2, space="buy", optimize=True)
    exit_buffer = DecimalParameter(0.10, 0.35, default=0.10, decimals=2, space="buy", optimize=True)
    min_hold = IntParameter(6, 24, default=21, space="buy", optimize=True)
    max_hold = IntParameter(48, 168, default=164, space="buy", optimize=True)
    stop_loss_pct = DecimalParameter(0.08, 0.30, default=0.13, decimals=2, space="buy", optimize=True)

    # --- Factor Lookback Windows (in 4h bars: 6 bars = 1 day) ---
    mom_window = IntParameter(48, 144, default=115, space="buy", optimize=True)
    rev_window = IntParameter(3, 18, default=5, space="buy", optimize=True)
    vol_fast_window = IntParameter(18, 54, default=38, space="buy", optimize=True)

    # --- Factor Combination Weights ---
    w_rev = DecimalParameter(0.0, 0.50, default=0.33, decimals=2, space="buy", optimize=True)
    w_vol = DecimalParameter(0.0, 0.50, default=0.14, decimals=2, space="buy", optimize=True)
    w_asym = DecimalParameter(0.0, 0.50, default=0.36, decimals=2, space="buy", optimize=True)

    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        close = pd.to_numeric(df["close"], errors="coerce")
        volume = pd.to_numeric(df["volume"], errors="coerce")
        dollar_vol = close * volume

        w_m = int(self.mom_window.value)
        w_r = int(self.rev_window.value)
        w_vf = int(self.vol_fast_window.value)

        log_close = np.log(close.clip(lower=1e-12))
        ret1 = log_close.diff(1)

        # Realized volatility over medium-term window
        vol_m = ret1.rolling(w_m, min_periods=w_m).std() + 1e-8

        # 1. Risk-adjusted medium-term momentum (Information Ratio)
        ir_med = (log_close - log_close.shift(w_m)) / vol_m

        # 2. Short-term overreaction reversal normalized by medium-term volatility
        st_rev = -(log_close - log_close.shift(w_r)) / vol_m

        # 3. Volume-confirmed trend impulse
        dvol_fast = dollar_vol.rolling(w_vf, min_periods=w_vf).mean()
        dvol_slow = dollar_vol.rolling(w_m * 2, min_periods=w_m).mean()
        vol_ratio = np.log((dvol_fast + 1e-8) / (dvol_slow + 1e-8))
        signed_vol = vol_ratio * np.sign(ir_med)

        # 4. Directional semi-volatility asymmetry
        up_ret = ret1.clip(lower=0.0)
        dn_ret = (-ret1).clip(lower=0.0)
        asym = (
            up_ret.rolling(w_m, min_periods=w_m).mean()
            - dn_ret.rolling(w_m, min_periods=w_m).mean()
        ) / vol_m

        score = (
            ir_med
            + float(self.w_rev.value) * st_rev
            + float(self.w_vol.value) * signed_vol
            + float(self.w_asym.value) * asym
        )
        return score

    def populate_exit_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        if "xs_rank" not in dataframe.columns:
            dataframe = self._attach_rank(dataframe, metadata)
        long_thr, short_thr = self._thresholds()
        b = float(self.exit_buffer.value)
        dataframe["exit_long"] = 0
        dataframe["exit_short"] = 0
        dataframe.loc[dataframe["xs_rank"] < (long_thr - b), "exit_long"] = 1
        dataframe.loc[dataframe["xs_rank"] > (short_thr + b), "exit_short"] = 1
        return dataframe

    def custom_exit(self, pair: str, trade, current_time, current_rate: float,
                    current_profit: float, **kwargs):
        sl_thr = -float(self.stop_loss_pct.value)
        if current_profit <= sl_thr:
            return "close_stop_loss"
        max_h = int(self.max_hold.value)
        if max_h > 0:
            held_min = (current_time - trade.open_date_utc).total_seconds() / 60.0
            if held_min >= max_h * timeframe_to_minutes(self.timeframe):
                return "time_limit_exit"
        return None

    def confirm_trade_exit(self, pair, trade, order_type, amount, rate, time_in_force,
                           exit_reason, current_time, **kwargs) -> bool:
        # Always allow protective stoploss, force_exit, or time_limit_exit immediately
        if exit_reason in ("stop_loss", "stoploss", "close_stop_loss", "force_exit", "time_limit_exit", "emergency_exit"):
            return True
        n = int(self.min_hold.value)
        if n <= 0:
            return True
        held_min = (current_time - trade.open_date_utc).total_seconds() / 60.0
        return held_min >= n * timeframe_to_minutes(self.timeframe)
