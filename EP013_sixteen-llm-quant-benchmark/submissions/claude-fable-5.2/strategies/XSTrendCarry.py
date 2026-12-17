# -*- coding: utf-8 -*-
"""
XSTrendCarry —— EP013 参赛策略（横截面 趋势 + 资金费率Carry 多空组合）
=====================================================================
策略家族：20 币横截面多因子，多空对冲（近似市场中性），1h K 线上运行、慢信号低换手。

综合得分 = 三组因子的横截面百分位排名之和（每组内对多个回看窗口取平均，避免押注单一窗口）：
  1) 动量       close[t] / close[t-L] - 1            L ∈ {336, 504, 720, 1080} 小时
  2) 低资金费率 -(过去 L 小时已结算资金费率之和)      L ∈ {72, 168, 336} 小时
  3) 区间位置   (close - L期最低) / (L期最高 - 最低)  L ∈ {504, 720, 1080} 小时

交易规则（带滞后带的名次状态机，控制换手）：
  - 得分名次进入前 n_side 名 → 开多；进入后 n_side 名 → 开空；
  - 多头跌出前 n_side + exit_buffer 名才平仓，空头同理；
  - 只在 hour % rebal_hours == 0 的 K 线上允许产生信号（降低调仓频率）。

因果性：
  - 所有因子只用滚动窗口（当根及之前）；资金费率只用结算时间戳 <= 当根 K 线开盘时间的记录；
  - 横截面排名只在同一时间戳的行内做；
  - 整个面板最后统一 shift(1)：第 t 根 K 线上的信号只依赖 t-1 根收盘时已知的信息，
    Freqtrade 再在 t+1 根开盘成交。

杠杆恒为 1 倍；每笔仓位由统一配置决定（钱包 * 0.99 / 20）。
最终参数记录在 config.json 的 "strategy_params" 中并在启动时加载；类默认值与其保持一致。
"""
import logging

import numpy as np
import pandas as pd
from freqtrade.strategy import CategoricalParameter, DecimalParameter, IntParameter, IStrategy

logger = logging.getLogger(__name__)

MOM_WINDOWS = (336, 504, 720, 1080)     # 小时：2周 / 3周 / 30天 / 45天
FUND_WINDOWS = (72, 168, 336)           # 小时：3天 / 1周 / 2周
RANGE_WINDOWS = (504, 720, 1080)        # 小时：3周 / 30天 / 45天


class XSTrendCarry(IStrategy):
    INTERFACE_VERSION = 3

    timeframe = "1h"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 1400          # >= 最大窗口 1080 * win_scale 上限 1.2，留余量
    minimal_roi = {"0": 100}             # 不用 ROI 退出
    stoploss = -0.99                     # 不设价格止损：每仓约占权益5%、1倍逐仓，退出完全由名次信号决定
                                         # (TRAIN 对比：-50%止损只在2021-05暴跌底部触发并拖累收益，见 design.md)
    use_exit_signal = True
    exit_profit_only = False
    ignore_roi_if_entry_signal = False

    # ---------------- 可优化参数（全部在 buy 空间） ----------------
    # 默认值 = 最终选定参数（Hyperopt 第83轮），与 config.json 的 strategy_params 完全一致。
    # Hyperopt 搜索时的初始默认为 n_side=5, exit_buffer=3, rebal_hours=4, win_scale=1.0, w_fund=1.0, w_range=1.0。
    # 每侧进榜名额：前 n 名做多、后 n 名做空
    n_side = IntParameter(3, 6, default=4, space="buy", optimize=True)
    # 滞后带（名次数）：跌出 n_side + exit_buffer 名才平仓
    exit_buffer = IntParameter(2, 4, default=4, space="buy", optimize=True)
    # 允许产生信号的间隔（小时）
    rebal_hours = CategoricalParameter([2, 4, 8, 12, 24], default=8, space="buy", optimize=True)
    # 全部回看窗口的整体缩放
    win_scale = DecimalParameter(0.6, 1.2, default=1.1, decimals=1, space="buy", optimize=True)
    # 资金费率组、区间位置组相对动量组(=1)的权重
    w_fund = DecimalParameter(0.5, 1.5, default=1.3, decimals=1, space="buy", optimize=True)
    w_range = DecimalParameter(0.5, 1.5, default=0.8, decimals=1, space="buy", optimize=True)

    _panel_cache = None
    _panel_sig = None

    def __init__(self, config: dict) -> None:
        # 最终参数以 config.json 为准：strategy_params.<类名>.buy
        cfg_params = (config.get("strategy_params", {}) or {}).get(type(self).__name__, {})
        if cfg_params.get("buy"):
            self.buy_params = dict(cfg_params["buy"])
            logger.info(f"[XSTrendCarry] 从 config.json 加载 buy 参数: {self.buy_params}")
        super().__init__(config)

    # ====================== 单币因子（纯时序、因果） ======================
    @staticmethod
    def _scaled(windows, k):
        return [max(2, int(round(w * k))) for w in windows]

    def pair_features(self, df: pd.DataFrame, k: float) -> pd.DataFrame:
        """单币 OHLCV 因子原值；全部为向后看的滚动窗口。"""
        c, h, l = df["close"], df["high"], df["low"]
        out = {}
        for w in self._scaled(MOM_WINDOWS, k):
            out[f"mom_{w}"] = c / c.shift(w) - 1.0
        for w in self._scaled(RANGE_WINDOWS, k):
            lo = l.rolling(w).min()
            hi = h.rolling(w).max()
            out[f"rng_{w}"] = (c - lo) / (hi - lo).replace(0.0, np.nan)
        return pd.DataFrame(out, index=df.index)

    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        """供 factor_causality_check.py 使用的单币校验量：所有 OHLCV 因子原值之和。
        任何一个因子若偷看未来，该和在截断数据上都会改变。（横截面与资金费率部分的
        因果性由 logs/research/r05_causality.py 的整条流水线截断测试覆盖。）"""
        return self.pair_features(df, float(self.win_scale.value)).sum(axis=1, skipna=False)

    def _funding_series(self, pair: str, index: pd.DatetimeIndex):
        """已结算资金费率，对齐到 1h K 线开盘时间（结算时刻 == 该K线开盘时刻，收盘时已知）。"""
        try:
            f = self.dp.get_pair_dataframe(pair, "1h", candle_type="funding_rate")
        except Exception as exc:  # 数据缺失时降级为不使用该因子
            logger.warning(f"[XSTrendCarry] {pair} 资金费率读取失败: {exc}")
            return None
        if f is None or len(f) == 0:
            return None
        s = pd.Series(f["open"].to_numpy(dtype="float64"), index=pd.DatetimeIndex(f["date"]))
        s = s[~s.index.duplicated(keep="last")]
        return s.reindex(index).fillna(0.0)

    # ====================== 横截面面板 ======================
    def _build_panel(self) -> dict:
        k = float(self.win_scale.value)
        pairs = self.dp.current_whitelist()
        feats, funds = {}, {}
        for p in pairs:
            d = self.dp.get_pair_dataframe(p, self.timeframe)
            if d is None or len(d) == 0:
                continue
            idx = pd.DatetimeIndex(d["date"])
            pf = self.pair_features(d, k)
            pf.index = idx
            feats[p] = pf
            funds[p] = self._funding_series(p, idx)
        if not feats:
            return {}

        def xs_rank(panel: pd.DataFrame) -> pd.DataFrame:
            # 同一时间戳行内的百分位排名（-0.5..0.5），不跨时间
            return panel.rank(axis=1, pct=True) - 0.5

        def group(names) -> pd.DataFrame:
            acc = None
            for name in names:
                r = xs_rank(pd.DataFrame({p: feats[p][name] for p in feats}).sort_index())
                acc = r if acc is None else acc + r
            return acc / len(names)

        mom = group([f"mom_{w}" for w in self._scaled(MOM_WINDOWS, k)])
        rng = group([f"rng_{w}" for w in self._scaled(RANGE_WINDOWS, k)])
        score = mom + float(self.w_range.value) * rng

        if all(funds.get(p) is not None for p in feats):
            fpanel = pd.DataFrame({p: funds[p] for p in feats}).sort_index()
            acc = None
            for w in self._scaled(FUND_WINDOWS, k):
                r = xs_rank(-fpanel.rolling(w).sum())
                acc = r if acc is None else acc + r
            score = score + float(self.w_fund.value) * (acc / len(FUND_WINDOWS))
        else:
            logger.warning("[XSTrendCarry] 资金费率数据不完整，本次运行不使用资金费率因子")

        n_valid = score.notna().sum(axis=1)
        # 名次：0 = 得分最高。并列时按列顺序决胜，保证确定性。
        pos = (-score).rank(axis=1, method="first") - 1.0
        pos = pos.where(n_valid == len(pairs))          # 横截面不完整的时点不交易
        # 唯一的时间错位：整体 shift(1)，t 行只含 t-1 收盘时可知的横截面
        pos = pos.shift(1)
        return {p: pos[p] for p in pos.columns}

    def _param_signature(self):
        return (float(self.win_scale.value), float(self.w_fund.value), float(self.w_range.value))

    def _attach(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        sig = self._param_signature()
        if type(self)._panel_cache is None or type(self)._panel_sig != sig:
            type(self)._panel_cache = self._build_panel()
            type(self)._panel_sig = sig
        s = type(self)._panel_cache.get(metadata["pair"])
        dataframe = dataframe.copy()
        dataframe["xs_pos"] = np.nan if s is None else dataframe["date"].map(s)
        return dataframe

    # ====================== Freqtrade 接口 ======================
    def populate_indicators(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        # hyperopt(--spaces buy) 不会重跑本函数，因子统一在 populate_entry_trend 里按参数签名构建
        return dataframe

    def populate_entry_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        dataframe = self._attach(dataframe, metadata)
        n_pairs = len(self.dp.current_whitelist())
        n = int(self.n_side.value)
        gate = (dataframe["date"].dt.hour % int(self.rebal_hours.value)) == 0
        pos = dataframe["xs_pos"]
        dataframe["enter_long"] = 0
        dataframe["enter_short"] = 0
        dataframe.loc[gate & (pos < n), ["enter_long", "enter_tag"]] = (1, "xs_top")
        dataframe.loc[gate & (pos >= n_pairs - n), ["enter_short", "enter_tag"]] = (1, "xs_bottom")
        return dataframe

    def populate_exit_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        if "xs_pos" not in dataframe.columns:
            dataframe = self._attach(dataframe, metadata)
        n_pairs = len(self.dp.current_whitelist())
        keep = int(self.n_side.value) + int(self.exit_buffer.value)
        gate = (dataframe["date"].dt.hour % int(self.rebal_hours.value)) == 0
        pos = dataframe["xs_pos"]
        dataframe["exit_long"] = 0
        dataframe["exit_short"] = 0
        dataframe.loc[gate & (pos >= keep), ["exit_long", "exit_tag"]] = (1, "rank_out")
        dataframe.loc[gate & (pos < n_pairs - keep), ["exit_short", "exit_tag"]] = (1, "rank_out")
        return dataframe

    def leverage(self, pair, current_time, current_rate, proposed_leverage, max_leverage,
                 entry_tag, side, **kwargs) -> float:
        return 1.0
