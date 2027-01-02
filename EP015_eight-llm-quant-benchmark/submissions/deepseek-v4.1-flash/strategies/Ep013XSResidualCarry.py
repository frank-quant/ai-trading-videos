# -*- coding: utf-8 -*-
"""EP013 候选策略 B：4h 横截面 BTC-beta 残差动量 + 资金费率 carry 复合（定期两阶段调仓）。

来源：xs-lab 研究 R2（strategies/research/xs_lab/report.md）：
  因子：r_i,t = close_t/close_{t-1}-1；beta_i,t = rolling_Cov_60d(r_i, r_BTC)/Var_60d(r_BTC)（用 t-1 及之前）；
        resid_i,t = r_i,t - beta_i,t * r_BTC,t；
        RM_i,t = sum_{k=t-17d}^{t-3d} resid_i,k（4h：84 根、skip 18 根）；
        F_i,t = sum_{s in (t-7d, t]} funding_i,s（8h 事件和）；CARRY_i,t = -z_cross_section(F_i,t)；
        s_i,t = (pct_rank(RM_i,t) + pct_rank(CARRY_i,t))/2；
        多空各 n=4，等权；每 3 个 UTC 日调仓（phase=2，锚定 2021-01-01；信号在调仓日 20:00 bar 收盘）。
  两阶段执行：退出信号在调仓日 20:00 bar → 次日 00:00 开盘成交；新仓信号在次日 00:00 bar（沿用 20:00 排名）
        → 次日 04:00 开盘成交；天然先平后开。目标总敞口 0.9（两阶段现金安全），1x、逐仓、fee 6bps、FT 自动计 funding。
  注：本策略为研究候选，是否最终采用以 FT 回测对比为准（见 run.md）。
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

from freqtrade.strategy import (CategoricalParameter, DecimalParameter, IStrategy,
                                IntParameter)
from freqtrade.strategy.parameters import BaseParameter

ANCHOR = pd.Timestamp("2021-01-01 00:00:00", tz="UTC")
BTC_PAIR = "BTC/USDT:USDT"


class Ep013XSResidualCarry(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "4h"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 480

    stoploss = -0.99
    minimal_roi = {"0": 100}
    use_exit_signal = True
    exit_profit_only = False
    ignore_roi_if_entry_signal = False
    position_adjustment_enable = False

    # 可优化参数（buy 空间）
    rm_bars = IntParameter(60, 108, default=84, space="buy", optimize=True)
    rm_skip = IntParameter(12, 24, default=18, space="buy", optimize=True)
    beta_bars = IntParameter(240, 480, default=360, space="buy", optimize=True)
    carry_days = IntParameter(3, 10, default=7, space="buy", optimize=True)
    n_long = IntParameter(3, 5, default=4, space="buy", optimize=True)
    n_short = IntParameter(3, 5, default=4, space="buy", optimize=True)
    reb_days = CategoricalParameter([3, 7], default=3, space="buy", optimize=True)
    # 非优化项：目标总敞口 0.90（两阶段先平后开、现金安全）
    target_gross = DecimalParameter(0.30, 0.95, default=0.90, decimals=2, space="buy", optimize=False)

    _sig_cache = None
    _sig_key = None

    def __init__(self, config: dict) -> None:
        super().__init__(config)
        runmode = str(config.get("runmode", "")).lower()
        if "hyperopt" not in runmode:
            try:
                block = (config.get("strategy_parameters") or {}).get(self.__class__.__name__, {})
            except Exception:
                block = {}
            for key, val in block.items():
                param = getattr(type(self), key, None)
                if isinstance(param, BaseParameter):
                    param.value = val

    def _get_dp(self):
        dp = getattr(self, "dp", None)
        if dp is None:
            from freqtrade.data.dataprovider import DataProvider
            dp = DataProvider(self.config, None, None)
            try:
                self.dp = dp
            except Exception:
                pass
        return dp

    def _pairs(self):
        pairs = list((self.config.get("exchange") or {}).get("pair_whitelist") or [])
        if not pairs:
            pairs = self._get_dp().current_whitelist()
        return pairs

    def _load_funding_events(self, pair: str) -> tuple[np.ndarray, np.ndarray]:
        """读取 funding_rate feather（8h 事件）；优先直接读 data_dev 挂载文件，失败则尝试 dp。"""
        fn = pair.replace("/", "_").replace(":", "_") + "-1h-funding_rate.feather"
        dirs = []
        dd = self.config.get("datadir")
        if dd:
            dirs += [os.path.join(dd, "futures"), dd, os.path.join(os.path.dirname(str(dd)), "futures")]
        ud = self.config.get("user_data_dir")
        if ud:
            dirs += [os.path.join(str(ud), "data", "binance", "futures"),
                     os.path.join(str(ud), "data", "futures")]
        dirs += ["/freqtrade/user_data/data/binance/futures", "/freqtrade/user_data/data/futures"]
        seen = set()
        uniq = []
        for d in dirs:
            if d not in seen:
                seen.add(d)
                uniq.append(d)
        dirs = uniq
        for d in dirs:
            path = os.path.join(d, fn)
            try:
                if os.path.exists(path):
                    f = pd.read_feather(path)
                    ev = pd.to_datetime(f["date"], utc=True)
                    rate = pd.to_numeric(f["open"], errors="coerce").fillna(0.0).to_numpy(dtype="float64")
                    order = np.argsort(ev.to_numpy())
                    return ev.to_numpy()[order].astype("datetime64[ns]"), rate[order]
            except Exception:
                continue
        try:
            f = self._get_dp().get_pair_dataframe(pair, "1h", candle_type="funding_rate")
            ev = pd.to_datetime(f["date"], utc=True)
            rate = pd.to_numeric(f["open"], errors="coerce").fillna(0.0).to_numpy(dtype="float64")
            return ev.to_numpy().astype("datetime64[ns]"), rate
        except Exception:
            return np.array([], dtype="datetime64[ns]"), np.array([], dtype="float64")

    def _build_funding_sum(self, bars: pd.DatetimeIndex, pairs) -> pd.DataFrame:
        days = int(self.carry_days.value)
        lo_dt = (bars - pd.Timedelta(days=days)).to_numpy().astype("datetime64[ns]")
        hi_dt = bars.to_numpy().astype("datetime64[ns]")
        out = {}
        for pair in pairs:
            ev, rate = self._load_funding_events(pair)
            if len(ev) == 0:
                out[pair] = np.zeros(len(bars))
                continue
            cs = np.concatenate([[0.0], np.cumsum(rate)])
            hi = np.searchsorted(ev, hi_dt, side="right")
            lo = np.searchsorted(ev, lo_dt, side="right")
            out[pair] = cs[hi] - cs[lo]
        return pd.DataFrame(out, index=bars)

    def _sig_key_fn(self):
        return (int(self.rm_bars.value), int(self.rm_skip.value), int(self.beta_bars.value),
                int(self.carry_days.value), int(self.n_long.value), int(self.n_short.value),
                int(self.reb_days.value))

    def _build_signals(self) -> dict:
        pairs = self._pairs()
        dp = self._get_dp()
        closes = {}
        for p in pairs:
            d = dp.get_pair_dataframe(p, self.timeframe)
            if d is None or len(d) == 0:
                continue
            closes[p] = pd.Series(pd.to_numeric(d["close"], errors="coerce").to_numpy(dtype="float64"),
                                  index=pd.DatetimeIndex(d["date"]))
        if not closes:
            return {}
        close = pd.DataFrame(closes).sort_index()
        idx = close.index
        pairs = list(close.columns)
        n = len(pairs)
        ret = close.pct_change()
        btc_close = close.get("BTC/USDT:USDT")
        if btc_close is None:
            d = dp.get_pair_dataframe(BTC_PAIR, self.timeframe)
            btc_close = pd.Series(pd.to_numeric(d["close"], errors="coerce").to_numpy(dtype="float64"),
                                  index=pd.DatetimeIndex(d["date"])).reindex(idx)
        r_btc = btc_close.pct_change()
        bw = int(self.beta_bars.value)
        cov = ret.rolling(bw, min_periods=bw).cov(r_btc)
        var = r_btc.rolling(bw, min_periods=bw).var()
        beta = cov.div(var, axis=0).shift(1)
        resid = ret.sub(beta.mul(r_btc, axis=0))
        rm = resid.rolling(int(self.rm_bars.value), min_periods=int(self.rm_bars.value)).sum().shift(int(self.rm_skip.value))
        fund = self._build_funding_sum(idx, pairs)
        fmean = fund.mean(axis=1)
        fstd = fund.std(axis=1).replace(0.0, np.nan)
        carry = -(fund.sub(fmean, axis=0).div(fstd, axis=0))
        rank_rm = rm.rank(axis=1, pct=True)
        rank_carry = carry.rank(axis=1, pct=True)
        score = 0.5 * rank_rm + 0.5 * rank_carry
        rank = score.rank(axis=1, pct=True)
        # 调仓掩码：调仓日 20:00 UTC bar（phase=2: day_index % K == 2）
        day_idx = ((idx.floor("D") - ANCHOR).days).astype("int64")
        k = int(self.reb_days.value)
        reb = pd.Series((idx.hour == 20) & (day_idx % k == 2), index=idx)
        thr_l = 1.0 - int(self.n_long.value) / n
        thr_s = int(self.n_short.value) / n
        r = rank.to_numpy(dtype="float64")
        rebm = reb.to_numpy(dtype=bool)
        tgt_l = r > thr_l
        tgt_s = r <= thr_s
        tgt_l_prev = np.roll(tgt_l, 1, axis=0)
        tgt_s_prev = np.roll(tgt_s, 1, axis=0)
        tgt_l_prev[0, :] = False
        tgt_s_prev[0, :] = False
        reb_prev = np.roll(rebm, 1)
        reb_prev[0] = False
        xl = rebm[:, None] & (~tgt_l)
        xs = rebm[:, None] & (~tgt_s)
        el = reb_prev[:, None] & tgt_l_prev
        es = reb_prev[:, None] & tgt_s_prev
        return {name: pd.DataFrame(arr, index=idx, columns=pairs, dtype=bool)
                for name, arr in {"enter_long": el, "enter_short": es, "exit_long": xl, "exit_short": xs}.items()}

    def _attach(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        key = self._sig_key_fn()
        if self.__class__._sig_cache is None or self.__class__._sig_key != key:
            self.__class__._sig_cache = self._build_signals()
            self.__class__._sig_key = key
        sig = self.__class__._sig_cache
        pair = metadata["pair"]
        dates = pd.DatetimeIndex(dataframe["date"])
        df = dataframe.copy()
        for col in ["enter_long", "enter_short", "exit_long", "exit_short"]:
            if sig and pair in sig[col].columns:
                df[col] = pd.Series(dates.map(sig[col][pair])).fillna(False).astype(int).to_numpy()
            else:
                df[col] = 0
        return df

    def populate_indicators(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        return dataframe

    def populate_entry_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        return self._attach(dataframe, metadata)

    def populate_exit_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        return self._attach(dataframe, metadata)

    def custom_stake_amount(self, pair: str, current_time, current_rate: float,
                            proposed_stake: float, min_stake, max_stake,
                            leverage: float, entry_tag, side: str, **kwargs) -> float:
        k = int(self.n_long.value) + int(self.n_short.value)
        if k <= 0:
            return float(proposed_stake)
        desired = float(proposed_stake) * (20.0 / k) * float(self.target_gross.value)
        return max(0.0, min(desired, float(max_stake)))

    def leverage(self, pair: str, current_time, current_rate: float,
                 proposed_leverage: float, max_leverage: float, side: str,
                 entry_tag=None, **kwargs) -> float:
        return 1.0
