# -*- coding: utf-8 -*-
"""
XSBreakoutFunding —— 横截面「区间突破位置 + 资金费率拥挤度（可选动量修正）」多空策略
================================================================================
设计要点见 design.md。因果性：
  - factor_score 只用当根及之前的 OHLCV；
  - 资金费率按【只向过去 ffill】对齐到策略K线时间，再做当期横截面排名；
  - CrossSectionalBase._build_panel 对全池因子统一 shift(1)，t 时点决策只用 t-1 及之前信息；
  - Freqtrade 在该信号行的开盘价成交，无未来函数。
"""
from pathlib import Path

import numpy as np
import pandas as pd

from freqtrade.exchange import timeframe_to_minutes
from freqtrade.strategy import DecimalParameter, IntParameter
from cross_sectional_base import CrossSectionalBase


class XSBreakoutFunding(CrossSectionalBase):
    # 1d：把双边 12bp 的往返成本摊到足够长的信号生命周期上
    timeframe = "1d"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 200
    stoploss = -0.99                 # 由横截面排名滞后带负责退出，不靠单币止损
    minimal_roi = {"0": 100}        # 关闭 ROI 退出
    use_exit_signal = True
    exit_profit_only = False

    # ---- 选股宽度与换手控制（buy 空间，可 hyperopt）----
    # 第 3 轮起收窄到前 720 轮搜索中稳定出现的参数簇（同一策略、同一 API，仅缩小 buy 空间）
    n_long = IntParameter(7, 10, default=10, space="buy", optimize=True)
    n_short = IntParameter(3, 6, default=4, space="buy", optimize=True)
    exit_buffer = DecimalParameter(0.10, 0.27, default=0.15, decimals=2,
                                   space="buy", optimize=True)
    min_hold = IntParameter(5, 8, default=6, space="buy", optimize=True)

    # ---- 因子参数（buy 空间，可 hyperopt）----
    pos_window = IntParameter(30, 55, default=47, space="buy", optimize=True)
    fund_window = IntParameter(4, 8, default=6, space="buy", optimize=True)
    w_fund = DecimalParameter(0.40, 0.80, default=0.55, decimals=2,
                              space="buy", optimize=True)
    mom_window = IntParameter(16, 26, default=21, space="buy", optimize=True)
    w_mom = DecimalParameter(0.30, 1.20, default=0.95, decimals=2,
                             space="buy", optimize=True)

    # 资金费率面板缓存：只读同一份 immutable 开发数据，构建一次
    _funding_panel = None

    @property
    def buy_params(self) -> dict:
        """让 config.json 的 params.buy 成为最终参数的唯一真源，
        普通 backtesting / hyperopt / causality 都经 Freqtrade 原生 _ft_set_param 加载。"""
        return dict(self.config.get("params", {}).get("buy", {}))

    # ==================== 资金费率数据 ====================
    def _funding_dir(self) -> Path:
        return Path(self.config.get("datadir", "/freqtrade/user_data/data/binance")) / "futures"

    def _load_funding(self, pair: str) -> pd.Series:
        """读 1h-funding_rate 的 open 列（=该 8h 结算点的费率），按时间升序去重。"""
        fn = pair.replace("/", "_").replace(":", "_") + "-1h-funding_rate.feather"
        d = pd.read_feather(self._funding_dir() / fn)
        idx = pd.DatetimeIndex(pd.to_datetime(d["date"], utc=True))
        s = pd.Series(np.asarray(d["open"], dtype="float64"), index=idx)
        s = s[~s.index.duplicated(keep="last")].sort_index()
        return s

    def _get_funding_panel(self) -> pd.DataFrame:
        if XSBreakoutFunding._funding_panel is None:
            pairs = self.config.get("exchange", {}).get("pair_whitelist", [])
            cols = {p: self._load_funding(p) for p in pairs}
            XSBreakoutFunding._funding_panel = pd.DataFrame(cols).sort_index()
        return XSBreakoutFunding._funding_panel

    def _funding_component(self, df: pd.DataFrame, pair: str) -> np.ndarray:
        """当期横截面资金费率拥挤度：高费率（拥挤做多）→ 低分。
        对齐方式：reindex(method='ffill', tolerance=3d) 只取目标时点【之前】最近一次
        8h 费率，绝不引入未来；随后做 K 日均值与当期 20 币横截面百分位排名。
        """
        idx = pd.DatetimeIndex(pd.to_datetime(df["date"], utc=True))
        aligned = self._get_funding_panel().reindex(
            idx, method="ffill", tolerance=pd.Timedelta(days=3))
        ma = aligned.rolling(int(self.fund_window.value), min_periods=1).mean()
        rk = ma.rank(axis=1, pct=True)
        out = (0.5 - rk[pair]) * 2.0
        return np.asarray(out, dtype="float64")

    # ==================== 子类因子 ====================
    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        close = df["close"].astype("float64")
        high = df["high"].astype("float64")
        low = df["low"].astype("float64")

        w = int(self.pos_window.value)
        lo = low.rolling(w, min_periods=max(3, w // 3)).min()
        hi = high.rolling(w, min_periods=max(3, w // 3)).max()
        rng = (hi - lo).replace(0.0, np.nan)
        # 区间突破位置 ∈[0,1] → 居中到 [-1,1]
        pos = ((close - lo) / rng - 0.5) * 2.0

        lr = np.log(close).diff()
        vol = lr.rolling(30, min_periods=20).std()
        m = int(self.mom_window.value)
        mom = (close / close.shift(m) - 1.0) / (vol * np.sqrt(m) + 1e-12)
        mom = mom.clip(-3.0, 3.0) / 3.0

        fund = pd.Series(self._funding_component(df, pair), index=df.index)

        score = (pos + float(self.w_fund.value) * fund
                 + float(self.w_mom.value) * mom)
        return pd.Series(np.asarray(score, dtype="float64"), index=df.index)

    # ==================== 换手/风控 ====================
    def confirm_trade_exit(self, pair, trade, order_type, amount, rate, time_in_force,
                           exit_reason, current_time, **kwargs) -> bool:
        # min_hold 只约束信号驱动的调仓退出，不阻挡止损/强平等保护性退出
        if str(exit_reason).lower() in ("stop_loss", "trailing_stop_loss", "roi",
                                        "liquidation", "force_exit", "partial_exit"):
            return True
        n = int(self.min_hold.value)
        if n <= 0:
            return True
        held_min = (current_time - trade.open_date_utc).total_seconds() / 60.0
        return held_min >= n * timeframe_to_minutes(self.timeframe)
