# -*- coding: utf-8 -*-
"""
ResidualMomentumLS —— 横截面「残差动量」多空策略（4h，1x，固定20币）
=====================================================================
信号：每个币相对「20币等权市场」的残差收益在过去 mom_days 天的累计值
      （可选再除以残差波动，即残差动量的「信息比率」版本）。
      残差 = 币种对数收益 - beta * 市场对数收益，beta 用过去 beta_days 天滚动估计。
交易：横截面排名前 n_long 做多、后 n_short 做空；
      滞后带 exit_buffer + 最短持仓 min_hold 控制换手。
因果：
  * 市场收益在时点 t 只用各币第 t 根已收盘K线；beta/残差/累计全部是向后滚动窗口；
  * 脚手架 _build_panel 再统一 shift(1)，第 t 根的决策只用 t-1 收盘时的横截面；
  * Freqtrade 在信号K线收盘后的下一根开盘成交。
"""
import glob
import os

import numpy as np
import pandas as pd
from freqtrade.strategy import BooleanParameter, DecimalParameter, IntParameter

from cross_sectional_base import CrossSectionalBase


class ResidualMomentumLS(CrossSectionalBase):
    timeframe = "4h"
    can_short = True
    process_only_new_candles = True
    # beta 窗口最长 90 天 + 动量窗口最长 40 天，4h 下约 780 根；留余量
    startup_candle_count = 800
    stoploss = -0.50          # 仅作灾难止损（-30%止损在开发期回测中明显有害，见 run.md）
    minimal_roi = {"0": 100}  # 关闭 ROI，完全由排名信号出场
    use_exit_signal = True

    BARS_PER_DAY = 6          # 4h

    # ---------------- 可优化参数（全部在 buy 空间） ----------------
    mom_days = IntParameter(10, 40, default=20, space="buy", optimize=True)
    beta_days = IntParameter(30, 90, default=60, space="buy", optimize=True)
    risk_adj = BooleanParameter(default=False, space="buy", optimize=True)
    n_long = IntParameter(2, 6, default=4, space="buy", optimize=True)
    n_short = IntParameter(2, 6, default=4, space="buy", optimize=True)
    exit_buffer = DecimalParameter(0.0, 0.30, default=0.15, decimals=2, space="buy", optimize=True)
    # 4h 根数：0~42 根 = 0~7 天
    min_hold = IntParameter(0, 42, default=12, space="buy", optimize=True)

    _mkt_cache = {}

    # ---------------- 最终参数：从 config.json 加载 ----------------
    def ft_load_hyper_params(self, hyperopt: bool = False) -> None:
        """普通回测时用 config.json["strategy_parameters"]["ResidualMomentumLS"]["buy"]
        覆盖参数，保证「config 中记录的参数 = 回测实际使用的参数」。
        Hyperopt 模式下不覆盖（由搜索器逐轮赋值）。"""
        super().ft_load_hyper_params(hyperopt)
        if hyperopt:
            return
        sp = (self.config.get("strategy_parameters", {}) or {}).get(type(self).__name__, {})
        buy = sp.get("buy", {}) if isinstance(sp, dict) else {}
        params = self._ft_hyper_params.get("buy", {})
        for name, value in buy.items():
            if name not in params:
                raise ValueError(f"config.json 中的参数 {name} 不是本策略的 buy 参数")
            params[name].value = value
        if buy:
            import logging
            logging.getLogger(__name__).info(
                "ResidualMomentumLS: 已从 config.json 加载最终参数 %s",
                {k: params[k].value for k in sorted(params)})

    # ---------------- 市场（20币等权）对数收益 ----------------
    def _pair_frames(self):
        """优先用 DataProvider（回测/hyperopt）；无 dp 时（因果检查脚本）从数据目录读取。"""
        pairs = self.config.get("exchange", {}).get("pair_whitelist", [])
        frames = {}
        dp = getattr(self, "dp", None)
        if dp is not None:
            for p in dp.current_whitelist():
                d = dp.get_pair_dataframe(p, self.timeframe)
                if d is not None and len(d):
                    frames[p] = d
            return frames
        datadir = str(self.config.get("datadir", "/freqtrade/user_data/data"))
        for p in pairs:
            fn = p.replace("/", "_").replace(":", "_")
            hits = (glob.glob(os.path.join(datadir, "futures", f"{fn}-{self.timeframe}-futures.feather"))
                    or glob.glob(os.path.join(datadir, "**", f"{fn}-{self.timeframe}-futures.feather"),
                                 recursive=True))
            if hits:
                frames[p] = pd.read_feather(hits[0])
        return frames

    def _market_logret(self) -> pd.Series:
        frames = self._pair_frames()
        key = (self.timeframe, tuple(sorted((p, len(d), str(d["date"].iloc[-1])) for p, d in frames.items())))
        cached = type(self)._mkt_cache.get("key")
        if cached == key:
            return type(self)._mkt_cache["mkt"]
        cols = {}
        for p, d in frames.items():
            s = pd.Series(np.log(d["close"].astype("float64").to_numpy()),
                          index=pd.DatetimeIndex(d["date"]))
            cols[p] = s.diff()          # 只用当根与上一根收盘
        mkt = pd.DataFrame(cols).sort_index().mean(axis=1, skipna=True)
        type(self)._mkt_cache = {"key": key, "mkt": mkt}
        return mkt

    # ---------------- 因子 ----------------
    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        bpd = self.BARS_PER_DAY
        L = int(self.mom_days.value) * bpd
        B = int(self.beta_days.value) * bpd
        idx = pd.DatetimeIndex(df["date"])
        r = pd.Series(np.log(df["close"].astype("float64").to_numpy()), index=idx).diff()
        m = self._market_logret().reindex(idx)
        cov = r.rolling(B, min_periods=B).cov(m)
        var = m.rolling(B, min_periods=B).var()
        beta = (cov / var).clip(-1.0, 4.0)
        resid = r - beta * m
        score = resid.rolling(L, min_periods=L).sum()
        if bool(self.risk_adj.value):
            sd = resid.rolling(L, min_periods=L).std()
            score = score / (sd * np.sqrt(L)).replace(0.0, np.nan)
        return pd.Series(score.to_numpy(), index=df.index)

    # 最短持仓不阻挡止损/强平
    def confirm_trade_exit(self, pair, trade, order_type, amount, rate, time_in_force,
                           exit_reason, current_time, **kwargs) -> bool:
        if exit_reason in ("stop_loss", "trailing_stop_loss", "liquidation", "force_exit",
                           "emergency_exit"):
            return True
        return super().confirm_trade_exit(pair, trade, order_type, amount, rate, time_in_force,
                                          exit_reason, current_time, **kwargs)

    def leverage(self, pair, current_time, current_rate, proposed_leverage,
                 max_leverage, side, **kwargs):
        return 1.0
