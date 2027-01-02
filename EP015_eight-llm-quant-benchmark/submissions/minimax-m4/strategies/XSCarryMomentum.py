# -*- coding: utf-8 -*-
"""
XSCarryMomentum —— 横截面多空：风险调整动量 + 资金费率 carry
================================================================

策略家族：横截面多因子（市场中性多空），在固定 20 个 USDT 永续合约上做多强势、
做空弱势，并用资金费率（funding rate）作为第二个收益来源。

核心假设（全部可由 t-1 及之前的信息推出）：
  1. 风险调整动量：过去 ~15 天相对自身波动率更强势的币，横截面上倾向于继续跑赢。
  2. 资金费率 carry：资金费率持续偏高的币（多头拥挤、做多成本高）横截面上倾向于跑输，
     且做空它可以直接收资金费；反之做多低资金费率的币。

因果保护：
  * 单币因子只用当根及之前的 OHLCV 与「时间戳 <= 当根」的资金费率；
  * 横截面标准化只使用同一时点的 20 个币（不含未来行）；
  * 面板整体 shift(1)：第 t 根 K 线的决策只用 t-1 收盘时可知的横截面。

换手控制：只在决策闸门（gate_bars=6 即每天 00:00 UTC 那根 K 线）上给出进出场信号；
进场用排名阈值，出场用「阈值 ± 滞后带」，并叠加最短持有根数，抑制在阈值附近反复横跳。

仓位与风险：逐仓、1 倍杠杆（leverage() 固定返回 1.0），每笔按「权益 / max_open_trades」
下注，多空两侧名义金额相等 => 组合近似市场中性，单币风险敞口约为权益的 1/20。
"""
from __future__ import annotations

import logging
import os

import numpy as np
import pandas as pd
from freqtrade.exchange import timeframe_to_minutes
from freqtrade.strategy import CategoricalParameter, DecimalParameter, IntParameter
from freqtrade.strategy.parameters import BaseParameter

from cross_sectional_base import CrossSectionalBase

logger = logging.getLogger(__name__)

# 资金费率数据所在的交易所与时间周期（随题提供，1h 存放、实际 8h 结算一次）
FUNDING_EXCHANGE = "binance"
FUNDING_TIMEFRAME = "1h"

# 仅用于 factor_score()（脚手架/因果检查器的单币合成口径）的量纲常数：
# 训练段（2021-01-01 ~ 2024-07-01）横截面离散度的中位数（按 mom_window=126、carry_window=42 估算），
# 只为让两个因子量级可比。真实下单信号在 _build_panel 里用「逐时点横截面 z-score」合成，
# 不依赖这两个常数。
MOM_DISPERSION_TRAIN = 0.1329
CARRY_DISPERSION_TRAIN = 0.000253


class XSCarryMomentum(CrossSectionalBase):
    # ---- 周期与基础设置 ----
    timeframe = "4h"            # 4h K 线 + 决策闸门（默认每天一次）=> 低换手
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 500  # 覆盖最长的因子回看窗（300 根动量 + 120 根波动率）
    stoploss = -0.99            # 组合级风控由排名退出承担；单仓约占权益 1/20 且 1 倍杠杆
    minimal_roi = {"0": 100}    # 关闭 ROI 退出，只用信号出场

    # ---- 固定设计参数（不参与优化，避免把风控口径也拟合掉）----
    VOL_WINDOW = 120            # 波动率窗口：20 天（4h * 6 * 20）
    GATE_ANCHOR_HOUR = 0        # 决策闸门锚定在 00:00 UTC（与资金费结算时点对齐）
    Z_CLIP = 3.0                # 横截面 z-score 的截断阈值，抑制极端资金费率/收益的支配

    # ---- 可优化参数（buy 空间，共 7 个）----
    # 动量回看（4h 根数）：60=10 天 ... 300=50 天；默认 90=15 天（见 design.md §9.7）
    mom_window = IntParameter(60, 300, default=90, space="buy", optimize=True)
    # 资金费率均值窗口（4h 根数）：12=2 天 ... 120=20 天
    carry_window = IntParameter(12, 120, default=42, space="buy", optimize=True)
    # carry 相对动量的权重（动量权重固定为 1.0，因为只用到横截面排名）
    w_carry = DecimalParameter(0.0, 3.0, default=1.0, decimals=2, space="buy", optimize=True)
    # 每侧持仓数量：多空强制对称（美元中性），避免把方向性敞口也拟合进去
    n_pos = IntParameter(2, 8, default=5, space="buy", optimize=True)
    # 换手控制
    exit_buffer = DecimalParameter(0.0, 0.4, default=0.15, decimals=2, space="buy", optimize=True)
    min_hold = IntParameter(0, 36, default=6, space="buy", optimize=True)
    # 决策闸门：每 gate_bars 根 4h K 线才允许进出场（6=每天 1 次，3=每 12h，2=每 8h，1=每根 K 线）
    gate_bars = CategoricalParameter([1, 2, 3, 6], default=6, space="buy", optimize=True)

    # 脚手架基类里的 n_long / n_short 被 n_pos 取代（多空对称），这里声明为普通整数以避免进入搜索空间
    n_long = 5
    n_short = 5

    _funding_cache: dict = {}
    _applied_cfg: dict = {}

    # ------------------------------------------------------------------
    # 参数真正从 config.json 加载（保证「普通 backtesting 加载的 == 记录在案的」）
    # ------------------------------------------------------------------
    def __init__(self, config):
        super().__init__(config)
        self._apply_params_from_config(config.get("ep013_params"))
        # 固定设计参数（止损口径）同样可由 config 覆盖，类默认值即最终取值
        sl = config.get("ep013_stoploss")
        if sl is not None:
            self.stoploss = float(sl)

    def ft_bot_start(self, **kwargs) -> None:
        """在 freqtrade 载入参数文件之后再应用 config.json 里的最终参数。

        注意：`ft_load_hyper_params()` 是在 `ft_bot_start()` 里被调用的，它会把
        `strategies/XSCarryMomentum.json`（若存在）里的参数重新写一遍，
        从而覆盖 `__init__` 里做的覆盖。这里在父类之后执行，保证 config.json 才是最终来源。
        """
        super().ft_bot_start(**kwargs)
        self._apply_params_from_config(self.config.get("ep013_params"))

    def _apply_params_from_config(self, params: dict | None) -> None:
        if not params:
            return
        applied = {}
        for name, value in params.items():
            attr = getattr(type(self), name, None)
            if not isinstance(attr, BaseParameter):
                logger.warning("config 中的 ep013_params.%s 不是可优化参数，已忽略", name)
                continue
            if isinstance(attr, IntParameter):
                attr.value = int(value)
            elif isinstance(attr, DecimalParameter):
                attr.value = float(value)
            else:
                attr.value = value
            applied[name] = attr.value
        type(self)._applied_cfg = applied
        logger.info("已从 config.json 载入参数: %s", applied)

    # ------------------------------------------------------------------
    # 资金费率数据（因果对齐）
    # ------------------------------------------------------------------
    def _funding_datadir(self) -> str:
        datadir = self.config.get("datadir") if isinstance(self.config, dict) else None
        if not datadir:
            datadir = "/freqtrade/user_data/data"
        return str(datadir).rstrip("/")

    def _funding_file(self, pair: str) -> str:
        """定位资金费率文件。datadir 在不同运行模式下可能已含/未含交易所子目录。"""
        base = self._funding_datadir()
        stem = f"{pair.replace('/', '_').replace(':', '_')}-{FUNDING_TIMEFRAME}-funding_rate.feather"
        candidates = [
            f"{base}/{FUNDING_EXCHANGE}/futures/{stem}",
            f"{base}/futures/{stem}",
            f"{base}/{stem}",
        ]
        for fn in candidates:
            if os.path.isfile(fn):
                return fn
        return candidates[0]

    def _funding_series(self, pair: str) -> pd.Series | None:
        """读取随题提供的资金费率序列（时间戳 -> 该次结算的费率）。"""
        cache = type(self)._funding_cache
        if pair in cache:
            return cache[pair]
        fn = self._funding_file(pair)
        try:
            f = pd.read_feather(fn)
            s = pd.Series(f["open"].astype("float64").values, index=pd.DatetimeIndex(f["date"]))
            s = s[~s.index.duplicated(keep="last")].sort_index()
        except Exception as exc:  # 数据缺失时退化，避免整个策略崩溃
            logger.warning("无法读取 %s 的资金费率数据(%s): %s", pair, fn, exc)
            s = None
        cache[pair] = s
        return s

    def _funding_aligned(self, df: pd.DataFrame, pair: str) -> pd.Series:
        """把资金费率对齐到每根 K 线：只取「时间戳 <= 该 K 线」的最近一次费率（因果）。"""
        dates = pd.DatetimeIndex(df["date"])
        fr = self._funding_series(pair)
        if fr is None or len(fr) == 0:
            return pd.Series(np.nan, index=df.index)
        idx = dates.union(fr.index)
        aligned = fr.reindex(idx).sort_index().ffill().reindex(dates)
        return pd.Series(np.asarray(aligned, dtype="float64"), index=df.index)

    # ------------------------------------------------------------------
    # 因子
    # ------------------------------------------------------------------
    def factor_parts(self, df: pd.DataFrame, pair: str) -> pd.DataFrame:
        """单币原始因子（因果）：mom = 风险调整动量；carry = 负的近期资金费率均值。"""
        logc = np.log(df["close"].astype("float64"))
        vol = logc.diff().rolling(self.VOL_WINDOW).std()
        mw = int(self.mom_window.value)
        cw = int(self.carry_window.value)
        mom = (logc - logc.shift(mw)) / vol.replace(0.0, np.nan)
        fund = self._funding_aligned(df, pair)
        carry = -fund.rolling(cw, min_periods=max(2, cw // 4)).mean()
        return pd.DataFrame({"mom": mom, "carry": carry}, index=df.index)

    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        """脚手架/因果检查器使用的单币「看多分数」。

        注意：实际下单用的是 _build_panel 里的横截面 z-score 合成；
        本方法给出的是同一套单币因子的线性合成（未做横截面标准化），
        因果检查器通过它验证单币因子的时间因果性。
        """
        parts = self.factor_parts(df, pair)
        return (parts["mom"] / MOM_DISPERSION_TRAIN
                + float(self.w_carry.value) * parts["carry"] / CARRY_DISPERSION_TRAIN)

    # ------------------------------------------------------------------
    # 横截面面板（保留脚手架强制要求的 shift(1)）
    # ------------------------------------------------------------------
    @classmethod
    def _cross_z(cls, panel: pd.DataFrame) -> pd.DataFrame:
        """逐时点横截面 z-score（只用当日 20 个币，不含未来行），并截断极端值。"""
        mu = panel.mean(axis=1)
        sd = panel.std(axis=1)
        z = panel.sub(mu, axis=0).div(sd.replace(0.0, np.nan), axis=0)
        return z.clip(-cls.Z_CLIP, cls.Z_CLIP)

    def _build_panel(self):
        pairs = self.dp.current_whitelist()
        parts = {}
        for p in pairs:
            d = self.dp.get_pair_dataframe(p, self.timeframe)
            if d is None or len(d) == 0:
                continue
            f = self.factor_parts(d.copy(), p)
            f.index = pd.DatetimeIndex(d["date"])
            parts[p] = f
        if not parts:
            return {}
        idx = pd.DatetimeIndex(sorted(set().union(*[set(f.index) for f in parts.values()])))
        panels = {}
        for col in ("mom", "carry"):
            pan = pd.DataFrame({p: f[col].reindex(idx) for p, f in parts.items()}, index=idx)
            panels[col] = self._cross_z(pan)
        score = panels["mom"] + float(self.w_carry.value) * panels["carry"]
        # 唯一强制的一步：shift(1)，第 t 根的决策只能用 t-1 收盘时可知的横截面
        scores = score.shift(1)
        ranks = score.rank(axis=1, pct=True).shift(1)
        return {p: (scores[p], ranks[p]) for p in score.columns}

    # ------------------------------------------------------------------
    # 进出场：排名阈值 + 每日闸门 + 滞后带
    # ------------------------------------------------------------------
    def _gate(self, dataframe: pd.DataFrame) -> pd.Series:
        """决策闸门：每 gate_bars 根 4h K 线才允许进出场，直接决定换手率。"""
        step = 4 * int(self.gate_bars.value)
        return (dataframe["date"].dt.hour % step) == self.GATE_ANCHOR_HOUR

    def _thresholds(self):
        """多空对称阈值：每侧固定 n_pos 个币，组合美元中性。

        脚手架默认用 1 - k/n 与 k/n 做阈值，在 pct 排名下会取到 k+1 个多头、k 个空头
        （例如 20 币 k=5 时多头 6 个、空头 5 个），略微破坏美元中性。这里取「第 k 名与
        第 k+1 名的中点」作为阈值，保证两侧恰好各 k 个币。
        """
        n = max(len(self.dp.current_whitelist()), 1)
        k = int(self.n_pos.value)
        # 多头取排名 n-k+1..n，空头取排名 1..k；阈值取边界名次的中点，保证两侧恰好各 k 个币
        return (n - k + 0.5) / n, (k + 0.5) / n

    def populate_entry_trend(self, dataframe, metadata):
        dataframe = self._attach_rank(dataframe, metadata)
        long_thr, short_thr = self._thresholds()
        gate = self._gate(dataframe)
        dataframe["enter_long"] = 0
        dataframe["enter_short"] = 0
        dataframe.loc[(dataframe["xs_rank"] >= long_thr) & gate, "enter_long"] = 1
        dataframe.loc[(dataframe["xs_rank"] <= short_thr) & gate, "enter_short"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe, metadata):
        if "xs_rank" not in dataframe.columns:
            dataframe = self._attach_rank(dataframe, metadata)
        long_thr, short_thr = self._thresholds()
        b = float(self.exit_buffer.value)
        gate = self._gate(dataframe)
        rank = dataframe["xs_rank"]
        dataframe["exit_long"] = 0
        dataframe["exit_short"] = 0
        dataframe.loc[((rank < (long_thr - b)) | rank.isna()) & gate, "exit_long"] = 1
        dataframe.loc[((rank > (short_thr + b)) | rank.isna()) & gate, "exit_short"] = 1
        return dataframe

    def confirm_trade_exit(self, pair, trade, order_type, amount, rate, time_in_force,
                           exit_reason, current_time, **kwargs) -> bool:
        # 风控类出场（止损/强平/紧急退出）不受最短持有限制
        reason = str(exit_reason).lower()
        if reason.startswith(("stoploss", "trailing", "liquidation", "emergency", "force")):
            return True
        n = int(self.min_hold.value)
        if n <= 0:
            return True
        held_min = (current_time - trade.open_date_utc).total_seconds() / 60.0
        return held_min >= n * timeframe_to_minutes(self.timeframe)

    def leverage(self, pair, current_time, current_rate, proposed_leverage,
                 max_leverage, side, **kwargs):
        return 1.0
