# -*- coding: utf-8 -*-
"""
XSTrendLS —— 横截面中期趋势多空策略（EP013 参赛策略）
=====================================================
策略家族：横截面（cross-sectional）趋势/动量多空，20 个 USDT 永续，4h 周期，1 倍杠杆。

因子（全部只用单币自身 OHLCV 的滚动窗口，天然因果；横截面对齐与 shift(1) 由脚手架完成）：
  1. volmom  = sum(log_ret, L1) / (std(log_ret, L1) * sqrt(L1))
               —— 波动率标准化的 L1 根动量（类似 t 统计量，不同币之间可直接比较）
  2. hpv     = log(close / rolling_max(close, L2)) / (std(log_ret, L2) * sqrt(L2))
               —— 距 L2 根最高点的回撤，以同期波动率为单位（“离高点有多远”的趋势质量度量）
  score = volmom + high_weight * hpv        （越高越看多）

交易规则（继承脚手架）：
  * 每根 4h K 线按 t-1 收盘可知的横截面百分位排名选股：rank ≥ 1-n_long/20 做多，rank ≤ n_short/20 做空；
  * 滞后带 exit_buffer：多头掉出 (long_thr - buffer) 才平，空头升过 (short_thr + buffer) 才平；
  * 最短持仓 min_hold 根 K 线；二者共同控制换手（往返 0.12% 手续费是核心约束）。

仓位（本策略新增，custom_stake_amount）：
  * 目标风险平价式配仓：stake = equity * gross_exposure / (n_long+n_short) * clip(vol_target / 已实现年化波动, w_min, w_max)
  * 波动率用上一根已收盘 K 线之前的 30 日 4h 对数收益计算（因果）。

风险：
  * 固定 1 倍杠杆（leverage() 返回 1.0，来自脚手架，不可改）；
  * 逐仓；单笔灾难止损 stoploss（宽，仅作尾部保护）；无 ROI 退出。
"""
import numpy as np
import pandas as pd
from freqtrade.strategy import IntParameter, DecimalParameter
from cross_sectional_base import CrossSectionalBase


class XSTrendLS(CrossSectionalBase):
    timeframe = "4h"
    BARS_PER_DAY = 6                     # 4h → 每天 6 根
    startup_candle_count = 1500          # ≥ high_days 上限 240 天 × 6 = 1440 根
    can_short = True
    process_only_new_candles = True
    use_exit_signal = True
    exit_profit_only = False
    ignore_roi_if_entry_signal = False
    minimal_roi = {"0": 100}             # 不用 ROI 退出
    stoploss = -0.35                     # 宽止损：只做尾部保护（短端挤压），不是主要退出方式

    # ---------------- 最终选定参数（Hyperopt 第 1 轮 400 epochs 中 loss 最小的 epoch 391，随机种子 42） ----------------
    # 三处保持一致：类默认值、下方 buy_params、strategies/XSTrendLS.json（freqtrade 自动加载）；config.json 的 _final_params 记录同一组值。
    buy_params = {
        "mom_days": 114, "high_days": 201, "high_weight": 0.86,
        "n_long": 7, "n_short": 6, "exit_buffer": 0.32, "min_hold": 14, "max_hold_days": 22,
        "vol_days": 30, "vol_target": 0.8,
    }

    # ---------------- 可优化参数（buy 空间） ----------------
    mom_days = IntParameter(30, 120, default=114, space="buy", optimize=True)         # L1（天）
    high_days = IntParameter(90, 240, default=201, space="buy", optimize=True)       # L2（天）
    high_weight = DecimalParameter(0.5, 2.0, default=0.86, decimals=2, space="buy", optimize=True)
    n_long = IntParameter(3, 7, default=7, space="buy", optimize=True)
    n_short = IntParameter(3, 7, default=6, space="buy", optimize=True)
    exit_buffer = DecimalParameter(0.05, 0.35, default=0.32, decimals=2, space="buy", optimize=True)
    min_hold = IntParameter(0, 36, default=14, space="buy", optimize=True)            # 根 4h K 线
    # 最长持仓（天）：到期按时间平仓；若横截面信号仍在，下一根 K 线会重新开仓。
    # 目的：目标函数按“平仓日”归集盈亏，长时间不实现的浮盈浮亏会让日收益序列成团；定期实现可平滑。0 = 关闭。
    max_hold_days = IntParameter(0, 60, default=22, space="buy", optimize=True)

    # ---------------- 固定参数（记录在 buy 空间但不搜索） ----------------
    vol_days = IntParameter(10, 60, default=30, space="buy", optimize=False)         # 配仓波动率窗口（天）
    vol_target = DecimalParameter(0.30, 1.50, default=0.80, decimals=2, space="buy", optimize=False)  # 目标年化波动
    w_min = 0.5                          # 配仓权重下限
    w_max = 1.5                          # 配仓权重上限
    gross_exposure = 0.90                # 名义总敞口目标（相对权益），留 10% 余量给手续费/浮亏
    use_vol_weight = True                # False 时退化为等权（仅用于对照实验）

    _vol_cache: dict = {}

    # ===================== 因子 =====================
    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        close = pd.to_numeric(df["close"], errors="coerce").astype("float64")
        lr = np.log(close).diff()
        L1 = int(self.mom_days.value) * self.BARS_PER_DAY
        L2 = int(self.high_days.value) * self.BARS_PER_DAY

        sd1 = lr.rolling(L1).std()
        volmom = lr.rolling(L1).sum() / (sd1 * np.sqrt(L1))

        sd2 = lr.rolling(L2).std()
        hpv = np.log(close / close.rolling(L2).max()) / (sd2 * np.sqrt(L2))

        score = volmom + float(self.high_weight.value) * hpv
        score = score.replace([np.inf, -np.inf], np.nan)

        # 配仓用已实现年化波动（同样只用滚动窗口，因果）
        Lv = int(self.vol_days.value) * self.BARS_PER_DAY
        vol = lr.rolling(Lv).std() * np.sqrt(365.0 * self.BARS_PER_DAY)
        type(self)._vol_cache[pair] = pd.Series(vol.to_numpy(), index=pd.DatetimeIndex(df["date"]))
        return score

    # ===================== 配仓 =====================
    def _vol_weight(self, pair: str, current_time) -> float:
        s = type(self)._vol_cache.get(pair)
        if s is None or len(s) == 0:
            return 1.0
        # 只用开盘时刻 current_time 之前已收盘的 K 线（date < current_time）
        i = s.index.searchsorted(current_time, side="left") - 1
        if i < 0:
            return 1.0
        v = float(s.iloc[i])
        if not np.isfinite(v) or v <= 0:
            return 1.0
        return float(np.clip(float(self.vol_target.value) / v, self.w_min, self.w_max))

    def custom_stake_amount(self, pair: str, current_time, current_rate: float,
                            proposed_stake: float, min_stake, max_stake: float,
                            leverage: float, entry_tag, side: str, **kwargs) -> float:
        n_pos = max(int(self.n_long.value) + int(self.n_short.value), 1)
        try:
            equity = float(self.wallets.get_total(self.config["stake_currency"]))
        except Exception:
            equity = float(proposed_stake) * self.config.get("max_open_trades", 20)
        base = equity * self.gross_exposure / n_pos
        stake = base * (self._vol_weight(pair, current_time) if self.use_vol_weight else 1.0)
        if max_stake is not None and max_stake > 0:
            stake = min(stake, float(max_stake))
        if min_stake is not None and stake < float(min_stake):
            stake = float(min_stake)
        return stake

    # ===================== 时间退出 =====================
    def custom_exit(self, pair: str, trade, current_time, current_rate: float,
                    current_profit: float, **kwargs):
        h = int(self.max_hold_days.value)
        if h <= 0:
            return None
        held_days = (current_time - trade.open_date_utc).total_seconds() / 86400.0
        if held_days >= h:
            return "max_hold"
        return None
