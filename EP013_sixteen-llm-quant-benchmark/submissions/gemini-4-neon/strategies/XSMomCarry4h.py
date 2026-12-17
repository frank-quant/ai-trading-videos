# -*- coding: utf-8 -*-
"""
XSMomCarry4h: Cross-Sectional Multi-Factor Strategy (Momentum + Breakout + Funding Carry) on 4h.

Three economically grounded, strictly causal alpha pillars:
  1. Risk-adjusted momentum (return / realized volatility)
  2. Donchian range / breakout position
  3. Perpetual funding rate carry (long low/negative funding, short crowded high funding)

Turnover controlled via CrossSectionalBase hysteresis (exit_buffer) and min_hold.
Fixed 1x leverage; catastrophic hard stoploss for tail-risk protection.
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd
from freqtrade.strategy import DecimalParameter, IntParameter

from cross_sectional_base import CrossSectionalBase


class XSMomCarry4h(CrossSectionalBase):
    timeframe = "4h"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 260
    stoploss = -0.25
    minimal_roi = {"0": 100}

    # Cross-sectional breadth & turnover control (override base ranges for 4h)
    # Final selected robust plateau parameters (Hyperopt Epoch 121, seed=42)
    n_long = IntParameter(3, 8, default=8, space="buy", optimize=True)
    n_short = IntParameter(3, 8, default=7, space="buy", optimize=True)
    exit_buffer = DecimalParameter(0.05, 0.35, default=0.14, decimals=2, space="buy", optimize=True)
    min_hold = IntParameter(2, 24, default=14, space="buy", optimize=True)

    # Factor lookback windows (in 4h bars: 6 bars = 1 day)
    mom_bars = IntParameter(36, 210, default=118, space="buy", optimize=True)      # 6d to 35d
    donch_bars = IntParameter(36, 210, default=87, space="buy", optimize=True)     # 6d to 35d
    fund_bars = IntParameter(18, 126, default=74, space="buy", optimize=True)      # 3d to 21d

    # Factor weights (momentum weight = 1.0 fixed as anchor; donch & carry relative weights)
    w_donch = DecimalParameter(0.0, 2.0, default=1.79, decimals=2, space="buy", optimize=True)
    w_carry = DecimalParameter(0.0, 2.0, default=1.88, decimals=2, space="buy", optimize=True)

    buy_params = {
        "donch_bars": 87,
        "exit_buffer": 0.14,
        "fund_bars": 74,
        "min_hold": 14,
        "mom_bars": 118,
        "n_long": 8,
        "n_short": 7,
        "w_carry": 1.88,
        "w_donch": 1.79,
    }

    _funding_cache: dict[str, pd.Series] = {}

    def _load_funding_4h(self, pair: str) -> pd.Series | None:
        if pair in self._funding_cache:
            return self._funding_cache[pair]
        fn = pair.replace("/", "_").replace(":", "_")
        candidates = []
        if hasattr(self, "config") and self.config and self.config.get("datadir"):
            candidates.append(Path(self.config["datadir"]) / "futures" / f"{fn}-1h-funding_rate.feather")
        candidates.append(Path("/freqtrade/user_data/data/binance/futures") / f"{fn}-1h-funding_rate.feather")
        for path in candidates:
            if path.is_file():
                fr = pd.read_feather(path)
                fr["date"] = pd.to_datetime(fr["date"], utc=True)
                s = fr.set_index("date")["open"].sort_index()
                # Strictly causal 4h bin sum: 8h funding at 00:00/08:00/16:00 falls into [t, t+4h)
                s4 = s.resample("4h", label="left", closed="left").sum()
                self._funding_cache[pair] = s4
                return s4
        self._funding_cache[pair] = None
        return None

    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        close = df["close"].astype("float64")
        high = df["high"].astype("float64")
        low = df["low"].astype("float64")
        ret = close.pct_change()

        mw = int(self.mom_bars.value)
        dw = int(self.donch_bars.value)
        fw = int(self.fund_bars.value)

        # 1. Risk-adjusted momentum (dimensionless, clipped)
        vol = ret.rolling(84, min_periods=24).std()  # 14d realized vol
        mom_raw = close.pct_change(mw) / (vol * np.sqrt(mw) + 1e-9)
        f_mom = np.tanh(mom_raw / 2.0)

        # 2. Donchian range position mapped to [-1, 1]
        hh = high.rolling(dw, min_periods=max(12, dw // 2)).max()
        ll = low.rolling(dw, min_periods=max(12, dw // 2)).min()
        f_donch = 2.0 * ((close - ll) / (hh - ll + 1e-9)) - 1.0

        # 3. Funding rate carry (negative cumulative funding -> long low funding, short crowded high funding)
        fr_4h = self._load_funding_4h(pair)
        if fr_4h is not None:
            dt_idx = pd.to_datetime(df["date"], utc=True)
            fr_aligned = pd.Series(
                fr_4h.reindex(dt_idx, fill_value=0.0).to_numpy(dtype="float64"),
                index=df.index,
            )
            # Rolling average 8h-equivalent funding (3 settlements per day = 1 per 2 bars)
            fund_avg = fr_aligned.rolling(fw, min_periods=max(6, fw // 2)).sum() / (fw / 2.0)
            # Typical 8h funding is ~0.0001 (1 bp); scale by 0.0003 and squash via tanh
            f_carry = np.tanh(-fund_avg / 0.0003)
        else:
            f_carry = pd.Series(0.0, index=df.index)

        score = f_mom + float(self.w_donch.value) * f_donch + float(self.w_carry.value) * f_carry
        return pd.Series(score, index=df.index, dtype="float64")
