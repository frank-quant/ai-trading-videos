# -*- coding: utf-8 -*-
"""
XSMomCarry1d: Cross-Sectional Multi-Factor Strategy (Momentum + Breakout + Funding Carry) on 1d.
Lower-frequency comparison candidate against 4h.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from freqtrade.strategy import DecimalParameter, IntParameter

from cross_sectional_base import CrossSectionalBase


class XSMomCarry1d(CrossSectionalBase):
    timeframe = "1d"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 90
    stoploss = -0.25
    minimal_roi = {"0": 100}

    n_long = IntParameter(2, 8, default=5, space="buy", optimize=True)
    n_short = IntParameter(2, 8, default=5, space="buy", optimize=True)
    exit_buffer = DecimalParameter(0.05, 0.35, default=0.15, decimals=2, space="buy", optimize=True)
    min_hold = IntParameter(0, 10, default=2, space="buy", optimize=True)

    mom_bars = IntParameter(7, 45, default=21, space="buy", optimize=True)
    donch_bars = IntParameter(7, 45, default=21, space="buy", optimize=True)
    fund_bars = IntParameter(3, 30, default=14, space="buy", optimize=True)

    w_donch = DecimalParameter(0.0, 2.0, default=0.8, decimals=2, space="buy", optimize=True)
    w_carry = DecimalParameter(0.0, 2.0, default=0.8, decimals=2, space="buy", optimize=True)

    _funding_cache: dict[str, pd.Series | None] = {}

    def _load_funding_1d(self, pair: str) -> pd.Series | None:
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
                s1d = s.resample("1D", label="left", closed="left").sum()
                self._funding_cache[pair] = s1d
                return s1d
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

        vol = ret.rolling(14, min_periods=7).std()
        f_mom = np.tanh((close.pct_change(mw) / (vol * np.sqrt(mw) + 1e-9)) / 2.0)

        hh = high.rolling(dw, min_periods=max(5, dw // 2)).max()
        ll = low.rolling(dw, min_periods=max(5, dw // 2)).min()
        f_donch = 2.0 * ((close - ll) / (hh - ll + 1e-9)) - 1.0

        fr_1d = self._load_funding_1d(pair)
        if fr_1d is not None:
            dt_idx = pd.to_datetime(df["date"], utc=True)
            fr_aligned = pd.Series(
                fr_1d.reindex(dt_idx, fill_value=0.0).to_numpy(dtype="float64"),
                index=df.index,
            )
            fund_avg = fr_aligned.rolling(fw, min_periods=max(2, fw // 2)).sum() / (fw * 3.0)
            f_carry = np.tanh(-fund_avg / 0.0003)
        else:
            f_carry = pd.Series(0.0, index=df.index)

        score = f_mom + float(self.w_donch.value) * f_donch + float(self.w_carry.value) * f_carry
        return pd.Series(score, index=df.index, dtype="float64")
