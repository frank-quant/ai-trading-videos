# -*- coding: utf-8 -*-
"""
XSMomCarryVol4h: Cross-Sectional Multi-Factor (Multi-Horizon Risk-Adjusted Momentum +
Donchian Breakout + Perpetual Funding Carry) with Inverse-Volatility Risk Sizing on 4h.

Improvements over XSMomCarry4h:
  1. Dual-horizon risk-adjusted momentum (fast + slow) to reduce single-lookback fragility.
  2. Causal inverse-volatility position sizing (custom_stake_amount) to equalize risk
     across BTC/ETH and high-vol altcoins while respecting 1x leverage and concentration caps.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from freqtrade.strategy import DecimalParameter, IntParameter

from cross_sectional_base import CrossSectionalBase


class XSMomCarryVol4h(CrossSectionalBase):
    timeframe = "4h"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 260
    stoploss = -0.25
    minimal_roi = {"0": 100}

    # Cross-sectional breadth & turnover control
    n_long = IntParameter(2, 8, default=5, space="buy", optimize=True)
    n_short = IntParameter(2, 8, default=5, space="buy", optimize=True)
    exit_buffer = DecimalParameter(0.05, 0.35, default=0.15, decimals=2, space="buy", optimize=True)
    min_hold = IntParameter(2, 24, default=6, space="buy", optimize=True)

    # Multi-factor lookback windows (4h bars; 6 bars = 1 day)
    mom_fast_bars = IntParameter(18, 90, default=42, space="buy", optimize=True)     # 3d to 15d
    mom_slow_bars = IntParameter(84, 210, default=144, space="buy", optimize=True)   # 14d to 35d
    donch_bars = IntParameter(36, 210, default=126, space="buy", optimize=True)      # 6d to 35d
    fund_bars = IntParameter(18, 126, default=42, space="buy", optimize=True)        # 3d to 21d

    # Factor weights (dual-horizon momentum = 1.0 anchor)
    w_donch = DecimalParameter(0.0, 2.0, default=0.8, decimals=2, space="buy", optimize=True)
    w_carry = DecimalParameter(0.0, 2.0, default=0.8, decimals=2, space="buy", optimize=True)

    _funding_cache: dict[str, pd.Series | None] = {}
    _vol_cache: dict[str, pd.Series] = {}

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

        mf = int(self.mom_fast_bars.value)
        ms = int(self.mom_slow_bars.value)
        dw = int(self.donch_bars.value)
        fw = int(self.fund_bars.value)

        # 14d realized volatility (causal)
        vol = ret.rolling(84, min_periods=24).std()

        # 1. Dual-horizon risk-adjusted momentum
        mom_f = np.tanh((close.pct_change(mf) / (vol * np.sqrt(mf) + 1e-9)) / 2.0)
        mom_s = np.tanh((close.pct_change(ms) / (vol * np.sqrt(ms) + 1e-9)) / 2.0)
        f_mom = 0.4 * mom_f + 0.6 * mom_s

        # 2. Donchian range / breakout position in [-1, 1]
        hh = high.rolling(dw, min_periods=max(12, dw // 2)).max()
        ll = low.rolling(dw, min_periods=max(12, dw // 2)).min()
        f_donch = 2.0 * ((close - ll) / (hh - ll + 1e-9)) - 1.0

        # 3. Funding rate carry (long low/negative funding, short crowded high funding)
        fr_4h = self._load_funding_4h(pair)
        if fr_4h is not None:
            dt_idx = pd.to_datetime(df["date"], utc=True)
            fr_aligned = pd.Series(
                fr_4h.reindex(dt_idx, fill_value=0.0).to_numpy(dtype="float64"),
                index=df.index,
            )
            fund_avg = fr_aligned.rolling(fw, min_periods=max(6, fw // 2)).sum() / (fw / 2.0)
            f_carry = np.tanh(-fund_avg / 0.0003)
        else:
            f_carry = pd.Series(0.0, index=df.index)

        score = f_mom + float(self.w_donch.value) * f_donch + float(self.w_carry.value) * f_carry
        return pd.Series(score, index=df.index, dtype="float64")

    def _build_panel(self):
        # Compute causal shifted volatility cache alongside parent's panel (without touching parent's shift(1) logic)
        res = super()._build_panel()
        vol_cols = {}
        for p in self.dp.current_whitelist():
            d = self.dp.get_pair_dataframe(p, self.timeframe)
            if d is None or len(d) == 0:
                continue
            ret = d["close"].astype("float64").pct_change()
            v = ret.rolling(84, min_periods=24).std()
            vol_cols[p] = pd.Series(v.to_numpy(dtype="float64"), index=pd.DatetimeIndex(d["date"]))
        if vol_cols:
            vpanel = pd.DataFrame(vol_cols).sort_index()
            # Inverse-vol relative weight vs cross-sectional median vol, shifted by 1 bar (strictly causal)
            med = vpanel.median(axis=1)
            inv_w = (med.to_numpy()[:, None] / (vpanel.to_numpy() + 1e-9))
            inv_w_df = pd.DataFrame(inv_w, index=vpanel.index, columns=vpanel.columns).clip(0.5, 1.8).shift(1)
            type(self)._vol_cache = {p: inv_w_df[p] for p in inv_w_df.columns}
        return res

    def custom_stake_amount(
        self,
        pair: str,
        current_time,
        current_rate: float,
        proposed_stake: float,
        min_stake: float | None,
        max_stake: float,
        leverage: float,
        entry_tag: str | None,
        side: str,
        **kwargs,
    ) -> float:
        # Target utilization across active slots (n_long + n_short) with inverse-vol scaling
        active_slots = max(int(self.n_long.value) + int(self.n_short.value), 4)
        # Base stake scaled to use ~90% of equity across active_slots (proposed_stake is ~wallet/20)
        scale_util = min(20.0 / active_slots * 0.90, 2.2)
        inv_vol_w = 1.0
        vs = self._vol_cache.get(pair)
        if vs is not None:
            ts = pd.Timestamp(current_time)
            if ts.tzinfo is None:
                ts = ts.tz_localize("UTC")
            val = vs.asof(ts)
            if pd.notna(val) and np.isfinite(val):
                inv_vol_w = float(val)
        stake = proposed_stake * scale_util * inv_vol_w
        # Cap single-position concentration at <= 15% of total wallet
        if self.wallets is not None:
            total_eq = self.wallets.get_total_stake_amount()
            stake = min(stake, total_eq * 0.15)
        stake = min(stake, max_stake)
        if min_stake is not None and stake < min_stake:
            stake = min_stake
        return float(stake)
