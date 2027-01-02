# -*- coding: utf-8 -*-
"""
EP013 参赛策略：XSMultifactorLS（横截面多因子多空）
====================================================

策略家族
--------
横截面（cross-sectional）多因子选股 + 非对称多空组合（宽多头 + 小宽度、
带趋势闸门的空头 sleeve），运行在 4h K线上，固定 20 个 USDT 本位永续币对，
1 倍杠杆（leverage() 恒返回 1.0）。

为什么不是简单对称多空：基于真实数据的分桶/分腿诊断发现，复合因子的横截面 Rank IC
在 TRAIN/VALID 均为正且稳定，但「最极端做空桶」（最高波动、最高资金费率、最强逼空
右偏）的等权平均远期收益在 2021/2023/2024 等牛市或反弹段显著为正，导致对称空头腿
亏损。因此多头保持较宽选股，空头只在个股自身处于弱势（低于中期均线或距中期高点
深度回撤）时小宽度参与，以规避逼空尾部、并保留 2022 类熊市的空头收益。

因子（全部只使用当根及之前数据，因果；factor_score 逐币计算）
-----------------------------------------------------------
1. lowvol   低波动：负的已实现波动率（4h 收益滚动标准差，84 根 ≈ 14 天）。
   研究显示该因子在 TRAIN 与 VALID 段横截面 Rank IC 均最强且稳定（约 0.08~0.09 /
   0.075~0.079，预测期 4~7 天）。
2. negfund  负资金费率：负的近期平均资金费率（18 根 4h ≈ 3 天，funding 为 8h 结算，
   按 backward asof 对齐到 4h）。高正费率代表多头拥挤，未来收益偏弱；
   该因子与其余因子相关性接近 0，是主要分散源。
3. reversal 短期反转：负的过去 24 根（≈4 天）收益率；加密市场在 1~7 天维度
   反转效应主导（对应窗口动量 IC 为负）。
4. trend    长周期趋势位置：收盘价 / 过去 252 根（≈42 天）最高价，
   偏好贴近中期高点的强势币，与短期反转在时间尺度上互补。

四个分量都经 tanh/有界单调变换到可比尺度后，按固定权重合成单一「看多分数」。
随后由 CrossSectionalBase 完成：
  - 全池横截面对齐 -> 百分位排名 xs_rank（0..1）；
  - 强制 shift(1)：第 t 根的决策只用 t-1 收盘可知的横截面（防未来函数，锁死）。

组合与换手控制
--------------
- 非对称宽度 n_long / n_short：做多 xs_rank 最高的 n_long 个；做空 xs_rank 最低的
  n_short 个，且必须通过因果「弱势闸门」（close<MA120 或 near_high252<0.85）。
  n_short 搜索下界为 1，因此最终回测必有空单成交；多头宽度更大以利用稳定的多头腿。
- 弱势闸门同样 shift(1)：第 t 根的开空许可只用 t-1 及之前数据，与脚手架 shift 对齐。
- exit_buffer 滞后带：排名跌出「阈值 ± buffer」才平仓，避免阈值附近反复横跳。
- min_hold 最短持仓：仅约束因子信号退出（exit_signal），绝不拦截止损/ROI/强平。
- 个股硬止损设为 -0.99（实质关闭）：实测 15% 紧止损在 4h 加密噪音中被反复触发，
  把因子退出 alpha 全部抵消；尾部风险改由弱势闸门（不做多逼空尾）、非对称小空头、
  最多 20 仓分散与 1 倍杠杆共同控制。

交易成本：每侧 0.06%（fee=0.0006），回测引擎另按真实 funding 数据计入资金费率。
待优化参数全部声明在 buy 空间；随机种子由统一命令固定为 42。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from freqtrade.exchange import timeframe_to_minutes
from freqtrade.strategy import DecimalParameter, IntParameter

from cross_sectional_base import CrossSectionalBase


class XSMultifactorLS(CrossSectionalBase):
    # ===================== 基础运行设置（非规则放松，可按设计覆盖） =====================
    timeframe = "4h"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 400          # > 最长因子窗口 252，保证预热充分
    stoploss = -0.99                    # 全局价格止损关闭：实测 -0.15/-0.40 都会在 4h 高波动
    # 噪音中频繁触发（-0.40 时 72 笔合计 -14850），砍掉大量最终修复/盈利的仓位。
    # 多头退出完全交给因子信号；空头逼空尾部由 custom_exit 的 short_squeeze_cap 精准兜底。
    minimal_roi = {"0": 100}            # 关闭 ROI 退出；退出依靠排名滞后带、min_hold 与空头 custom_exit
    use_exit_signal = True

    # ===================== 组合构建 / 换手控制参数（全部 buy 空间） =====================
    # 默认值已同步为 Hyperopt epoch 373 的最终选中值（与 strategies/XSMultifactorLS.json、
    # config.json._ep013_final 完全一致）；搜索区间保持不变，保证可复现搜索空间。
    # 非对称宽度（覆盖父类同名参数的区间与默认值；阈值仍由父类 _thresholds 读取）
    n_long = IntParameter(3, 10, default=9, space="buy", optimize=True)
    n_short = IntParameter(1, 6, default=6, space="buy", optimize=True)
    # 横截面排名滞后带（百分位）：越大换手越低、信号越钝
    exit_buffer = DecimalParameter(0.05, 0.40, default=0.15, decimals=2,
                                   space="buy", optimize=True)
    # 最短持仓根数（仅对因子信号退出生效）：6 根=1 天，60 根=10 天
    min_hold = IntParameter(6, 60, default=60, space="buy", optimize=True)
    # 空头逼空灾难兜底阈值（正数，比例）：仅对空单生效，浮亏达到 -short_cat 时由
    # custom_exit 强制离场。诊断显示真正的灾难尾部全部是空头逼空（5 笔 -95%~-99%），
    # 而全局止损会误杀大量多头，故做成只作用于空头的可优化保险阈值。
    short_cat = DecimalParameter(0.25, 0.60, default=0.55, decimals=2,
                                 space="buy", optimize=True)

    # ===================== 空头弱势闸门（固定规则，由分腿诊断先验确定） =====================
    GATE_MA_W = 120          # 中期均线：120*4h = 20 天
    GATE_MA_MIN = 60
    GATE_NH_W = 252          # 中期高点窗口：252*4h = 42 天
    GATE_NH_MIN = 126
    GATE_NH_THR = 0.85        # 收盘价/42日最高价 < 0.85（回撤超过约 15%）

    # ===================== 因子固定窗口（由样本内 IC 研究先验确定，不参与搜索） =====================
    VOL_W = 84          # 已实现波动窗口：84*4h = 14 天
    VOL_MIN = 42
    FUND_W = 18         # 平均资金费率窗口：18*4h = 3 天（funding 8h 结算，asof 对齐）
    REV_W = 24          # 短期反转窗口：24*4h = 4 天
    TREND_W = 252       # 趋势高点窗口：252*4h = 42 天
    TREND_MIN = 126

    # ===================== 分量尺度常数（仅用 TRAIN 段横截面分布标定，硬编码、非全样本拟合） =====
    VOL_SCALE = 0.015   # TRAIN 段 4h 收益波动率中位数约 0.0177、横截面均值标准差约 0.0063
    FUND_SCALE = 0.00010  # TRAIN 段 funding 均值典型量级约 1e-4（每 8h）
    REV_SCALE = 0.08    # TRAIN 段 4 天反转分量横截面标准差约 0.068
    TREND_CENTER = 0.82  # nearhigh252 的 TRAIN 中位数约 0.824
    TREND_SCALE = 0.12

    # ===================== 因子合成权重（均衡型；依据 IC 强度与相关性设定） =====================
    W_VOL = 0.40
    W_FUND = 0.30
    W_REV = 0.15
    W_TREND = 0.15

    # funding 数据只读缓存（进程内跨 trial 复用；数据不可变）
    _fund_cache: dict = {}
    _fund_logged: set = set()

    # ------------------------------------------------------------------
    def _funding_path_candidates(self, pair: str) -> list[Path]:
        stem = pair.replace("/", "_").replace(":", "_")
        fname = f"{stem}-1h-funding_rate.feather"
        candidates: list[Path] = []
        try:
            datadir = str(self.config.get("datadir", "") or "")
        except Exception:
            datadir = ""
        if datadir:
            candidates.append(Path(datadir) / "futures" / fname)
            candidates.append(Path(datadir) / fname)
        # 统一镜像内的固定挂载路径（run_freqtrade.py 的挂载方式）
        candidates.append(Path("/freqtrade/user_data/data/binance/futures") / fname)
        return candidates

    def _load_funding(self, pair: str):
        """返回按时间升序的 funding rate Series（索引 UTC）；缺失时返回 None。

        数据文件沿用考场命名：*-1h-funding_rate.feather，实际记录为 8h 一条，
        费率值存于 open 列（与 factor_causality/数据清单一致）。
        """
        if pair in type(self)._fund_cache:
            return type(self)._fund_cache[pair]
        series = None
        used = None
        for path in self._funding_path_candidates(pair):
            try:
                if path.is_file():
                    f = pd.read_feather(path)
                    f["date"] = pd.to_datetime(f["date"], utc=True)
                    series = (f[["date", "open"]]
                              .rename(columns={"open": "fund"})
                              .set_index("date")["fund"]
                              .astype("float64")
                              .sort_index())
                    used = str(path)
                    break
            except Exception:
                series = None
        type(self)._fund_cache[pair] = series
        if pair not in type(self)._fund_logged:
            type(self)._fund_logged.add(pair)
            try:
                import logging
                logging.getLogger(__name__).info(
                    "[XSMultifactorLS] funding %s: %s", pair,
                    used if series is not None else "NOT FOUND -> funding 分量置 0")
            except Exception:
                pass
        return series

    # ------------------------------------------------------------------
    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        """返回每根 K 线的看多分数（越高越看多）。严格因果：仅用 df 当根及之前数据。"""
        close = df["close"].astype("float64")
        high = df["high"].astype("float64")   # noqa: F841（保留以表达因子族可扩展）
        low = df["low"].astype("float64")     # noqa: F841

        # 1) 低波动：波动率越低，得分越高（有界单调）
        ret = close.pct_change()
        vol = ret.rolling(self.VOL_W, min_periods=self.VOL_MIN).std()
        s_vol = 1.0 - np.tanh(vol / self.VOL_SCALE)

        # 2) 负资金费率：近期平均 funding 越低（甚至为负），得分越高
        fund = self._load_funding(pair)
        if fund is not None and len(fund) > 0 and "date" in df.columns:
            dts = pd.DatetimeIndex(df["date"])
            end = dts.max()
            fund_hist = fund.loc[fund.index <= end]   # 关键：截断到本切片末端，杜绝未来 funding
            base = pd.DataFrame({"date": dts})
            ff = fund_hist.rename("fund").reset_index()
            aligned = pd.merge_asof(
                base.sort_values("date"), ff.sort_values("date"),
                on="date", direction="backward")
            fund_aligned = pd.Series(aligned["fund"].to_numpy(dtype="float64"), index=df.index)
            fmean = fund_aligned.rolling(self.FUND_W, min_periods=3).mean()
            s_fund = np.tanh(-fmean / self.FUND_SCALE)
        else:
            s_fund = pd.Series(0.0, index=df.index, dtype="float64")

        # 3) 短期反转：过去 4 天跌得越多，得分越高
        rev = -close.pct_change(self.REV_W)
        s_rev = np.tanh(rev / self.REV_SCALE)

        # 4) 长周期趋势位置：越贴近 42 日高点，得分越高
        rolling_high = close.rolling(self.TREND_W, min_periods=self.TREND_MIN).max()
        near_high = close / rolling_high
        s_trend = np.tanh((near_high - self.TREND_CENTER) / self.TREND_SCALE)

        score = (self.W_VOL * s_vol
                 + self.W_FUND * s_fund
                 + self.W_REV * s_rev
                 + self.W_TREND * s_trend)
        return pd.Series(score.to_numpy(dtype="float64"), index=df.index, dtype="float64")

    # ------------------------------------------------------------------
    def _short_gate(self, dataframe: pd.DataFrame) -> pd.Series:
        """因果空头弱势闸门：close<MA120 或 距42日高点回撤>15%。

        再 shift(1) 一次，与脚手架 xs_rank 内部的 shift(1) 保持同一信息时点：
        第 t 根的开空许可只使用 t-1 及之前的数据。全部为当根及之前的滚动计算。
        """
        close = dataframe["close"].astype("float64")
        ma = close.rolling(self.GATE_MA_W, min_periods=self.GATE_MA_MIN).mean()
        high_max = close.rolling(self.GATE_NH_W, min_periods=self.GATE_NH_MIN).max()
        near_high = close / high_max
        gate = (close < ma) | (near_high < self.GATE_NH_THR)
        return gate.shift(1).fillna(False).astype(bool)

    def populate_entry_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        """覆盖父类入场：沿用已 shift 的 xs_rank 与父类非对称阈值，仅给空头加弱势闸门。

        不改动脚手架 _build_panel 的对齐与 shift(1) 防未来函数逻辑。
        """
        dataframe = self._attach_rank(dataframe, metadata)
        n = max(len(self.dp.current_whitelist()), 1)
        long_thr = 1.0 - (int(self.n_long.value) / n)
        short_thr = int(self.n_short.value) / n

        dataframe["enter_long"] = 0
        dataframe["enter_short"] = 0
        dataframe.loc[dataframe["xs_rank"] >= long_thr, "enter_long"] = 1

        gate = self._short_gate(dataframe)
        short_cond = (dataframe["xs_rank"] <= short_thr) & gate
        dataframe.loc[short_cond, "enter_short"] = 1
        return dataframe

    # ------------------------------------------------------------------
    def custom_exit(self, pair: str, trade, current_time, current_rate,
                    current_profit: float, **kwargs):
        """空头逼空灾难兜底：仅对空单、且浮亏达到 -short_cat 时强制离场。

        多头不使用该规则（多头灾难由分散与因子退出管理；全局止损经实测有害）。
        返回字符串作为 exit_reason；返回 None 表示不触发。
        """
        try:
            if trade.is_short and current_profit <= -float(self.short_cat.value):
                return "short_squeeze_cap"
        except Exception:
            return None
        return None

    def confirm_trade_exit(self, pair, trade, order_type, amount, rate, time_in_force,
                           exit_reason, current_time, **kwargs) -> bool:
        """最短持仓只拦截普通因子信号退出；保护性退出（止损/ROI/强平/custom_exit）放行。"""
        if exit_reason not in ("exit_signal", "sell_signal"):
            return True
        n = int(self.min_hold.value)
        if n <= 0:
            return True
        held_min = (current_time - trade.open_date_utc).total_seconds() / 60.0
        return held_min >= n * timeframe_to_minutes(self.timeframe)
