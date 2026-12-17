# -*- coding: utf-8 -*-
"""
EP013 多因子风险平价与市场广度状态自适应多空策略：RegimeCarryXSRP
====================================================================
核心设计（4h 周期，20 个 USDT 永续合约全池横截面 + 市场广度状态倾斜 + 逆波动率风险平价仓位）：
1. 跳过短期反转的多尺度风险调整动量（Skip-Short Multi-Horizon Information Ratio）：
   个币对数收益除以自身因果波动率（消除高 Beta 币在横截面排序中的伪放大效应，实现隐式 Beta 正交化），
   跳过最近 skip_bars 根 K 线，规避单日追涨杀跌与清算均值回归噪音。
2. 成交量确认的日内主动资金流信息比（Volume-Confirmed Intrabar Flow IR）：
   结合相对放量倍数与 K 线收盘位置（CLV），识别真实主动买盘累积与长上影冲高派发。
3. 上下行波动率非对称质量因子（Upside-Downside Volatility Asymmetry）：
   度量个币中期右偏突破弹性与左尾崩盘风险之差，规避长期高左尾风险弱势币。
4. 自适应尺度永续资金费率反拥挤与套息因子（Self-Normalized Funding Carry）：
   通过因果向后对齐（merge_asof backward）累计资金费率计算 24h 费率流，并以自身 21 日因果均方根自标准化，
   消除 2021 与 2024-2025 资金费率中枢量级漂移，做多低拥挤强势币、做空高正费率拥挤弱势币（顺收资金费率套息）。
5. 20 币横截面市场广度状态自适应配比（Cross-Sectional Market Breadth Regime Tilt）：
   基于 t-1 收盘已知的全池 20 币慢速风险调整趋势均值，平滑调节多空两侧目标席位与风险预算权重：
   牛市广度扩张时增配强势龙头并精简逆势空头；熊市广度收缩时增配空头并精简多头；
   震荡分化市回归严格 1:1 波动率平价市场中性对冲，全天候保持多空双向对冲保护。
6. 换手控制与条件滞留轮换（Turnover Control & Conditional Stale-Buffer Rotation）：
   因子指数平滑 + 排名滞后带（exit_buffer） + 信号最短持仓（min_hold）抑制高频无效换手；
   持仓超过 stale_bars 后，仅当个币已跌出入选阈值（滞留在缓冲区内的钝化仓位）才平仓轮换，对持续领跑的真龙头零换手持有。
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd
from freqtrade.exchange import timeframe_to_minutes
from freqtrade.strategy import DecimalParameter, IntParameter

from cross_sectional_base import CrossSectionalBase


class RegimeCarryXSRP(CrossSectionalBase):
    timeframe = "4h"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 220

    # 仅保留极端黑天鹅灾难止损，避免市场级插针单边打掉对冲腿破坏多空风险对冲结构
    stoploss = -0.50
    minimal_roi = {"0": 100}

    # 固定风控基准常数（减少冗余优化自由度，提升样本外稳健性）
    VOL_REF_DAILY = 0.036
    SQUEEZE_GUARD_Z = 1.50

    # Hyperopt（seed=42, 300 epochs, EP004ValidLoss）选定帕累托最优参数（Epoch 117）
    buy_params = {
        "exit_buffer": 0.30,
        "fast_win": 77,
        "min_hold": 11,
        "n_long": 5,
        "n_short": 3,
        "regime_tilt": 0.39,
        "regime_win": 126,
        "skip_bars": 6,
        "slow_win": 158,
        "smooth_span": 3,
        "stale_bars": 46,
        "w_asym": 0.63,
        "w_carry": 0.83,
        "w_flow": 0.35,
    }

    # ---- 14 个正交可优化参数（全部声明在 buy 空间，默认值与最终选定参数完全一致）----
    n_long = IntParameter(3, 7, default=5, space="buy", optimize=True)
    n_short = IntParameter(3, 7, default=3, space="buy", optimize=True)

    # 换手控制与条件滞留轮换参数
    exit_buffer = DecimalParameter(0.08, 0.32, default=0.30, decimals=2, space="buy", optimize=True)
    min_hold = IntParameter(4, 24, default=11, space="buy", optimize=True)
    stale_bars = IntParameter(42, 180, default=46, space="buy", optimize=True)
    smooth_span = IntParameter(2, 14, default=3, space="buy", optimize=True)

    # 横截面多因子窗口与权重参数
    fast_win = IntParameter(24, 84, default=77, space="buy", optimize=True)
    slow_win = IntParameter(108, 252, default=158, space="buy", optimize=True)
    skip_bars = IntParameter(1, 10, default=6, space="buy", optimize=True)

    w_flow = DecimalParameter(0.0, 1.0, default=0.35, decimals=2, space="buy", optimize=True)
    w_asym = DecimalParameter(0.0, 1.0, default=0.63, decimals=2, space="buy", optimize=True)
    w_carry = DecimalParameter(0.0, 1.0, default=0.83, decimals=2, space="buy", optimize=True)

    # 市场广度状态倾斜参数（regime_tilt=0 退化为纯对称多空对冲）
    regime_win = IntParameter(60, 210, default=126, space="buy", optimize=True)
    regime_tilt = DecimalParameter(0.0, 0.70, default=0.39, decimals=2, space="buy", optimize=True)

    # 进程级只读缓存（严格按数据长度/末位时间戳或参数签名索引，100% 兼容截断因果检查与并行 Hyperopt）
    _funding_cum_cache: Dict[str, Optional[pd.DataFrame]] = {}
    _aligned_carry_cache: Dict[Tuple[str, int, int], pd.Series] = {}
    _aux_cache: Optional[Dict[str, Tuple[pd.Series, pd.Series, pd.Series]]] = None
    _aux_sig = None

    def _load_funding_cum(self, pair: str) -> Optional[pd.DataFrame]:
        """加载单个合约 1h 资金费率并构建因果累计和序列。"""
        if pair in self._funding_cum_cache:
            return self._funding_cum_cache[pair]

        fr_df: Optional[pd.DataFrame] = None
        dp = getattr(self, "dp", None)
        if dp is not None:
            try:
                tmp = dp.get_pair_dataframe(pair, "1h", candle_type="funding_rate")
                if tmp is not None and len(tmp) > 0:
                    fr_df = tmp
            except Exception:
                fr_df = None

        if fr_df is None or len(fr_df) == 0:
            fn = pair.replace("/", "_").replace(":", "_")
            candidates = []
            cfg = getattr(self, "config", None) or {}
            datadir = cfg.get("datadir")
            if datadir:
                p_dir = Path(str(datadir))
                candidates.append(p_dir / "futures" / f"{fn}-1h-funding_rate.feather")
                candidates.append(p_dir / "binance" / "futures" / f"{fn}-1h-funding_rate.feather")
            candidates.append(Path("/freqtrade/user_data/data/binance/futures") / f"{fn}-1h-funding_rate.feather")
            for path in candidates:
                if path.is_file():
                    try:
                        fr_df = pd.read_feather(path)
                        break
                    except Exception:
                        fr_df = None

        if fr_df is None or len(fr_df) == 0 or "date" not in fr_df.columns or "open" not in fr_df.columns:
            type(self)._funding_cum_cache[pair] = None
            return None

        out = pd.DataFrame({
            "date": pd.to_datetime(fr_df["date"], utc=True).dt.as_unit("ns"),
            "fr": pd.to_numeric(fr_df["open"], errors="coerce").fillna(0.0),
        }).sort_values("date").drop_duplicates(subset=["date"], keep="last")
        out["cum_fr"] = out["fr"].cumsum()
        out = out[["date", "cum_fr"]].reset_index(drop=True)
        type(self)._funding_cum_cache[pair] = out
        return out

    def _get_self_norm_carry(self, df: pd.DataFrame, pair: str) -> pd.Series:
        """获取自标准化因果资金费率拥挤度序列（仅依赖 <= t 的结算记录）。"""
        if "date" not in df.columns or len(df) == 0:
            return pd.Series(0.0, index=df.index, dtype="float64")

        last_ts = int(pd.Timestamp(df["date"].iloc[-1]).value)
        cache_key = (pair, len(df), last_ts)
        cached = self._aligned_carry_cache.get(cache_key)
        if cached is not None and len(cached) == len(df):
            return pd.Series(cached.to_numpy(dtype="float64"), index=df.index)

        fr_cum_df = self._load_funding_cum(pair)
        if fr_cum_df is None or len(fr_cum_df) == 0:
            res = pd.Series(0.0, index=df.index, dtype="float64")
            return res

        left_dates = pd.DataFrame({
            "date": pd.to_datetime(df["date"], utc=True).dt.as_unit("ns"),
        })
        merged = pd.merge_asof(
            left_dates,
            fr_cum_df,
            on="date",
            direction="backward",
        )
        cum_s = pd.Series(merged["cum_fr"].to_numpy(dtype="float64"), index=df.index)
        # 过去 24h（6 根 4h）累计资金费率流
        fr_24h = cum_s - cum_s.shift(6)
        # 7 天（42 根 4h）均值除以 21 天（126 根 4h）因果均方根，实现跨年份量级自适应
        fr_mean = fr_24h.rolling(42, min_periods=12).mean()
        fr_rms = np.sqrt(fr_24h.pow(2).rolling(126, min_periods=24).mean()) + 1e-6
        s_carry = (fr_mean / fr_rms).clip(lower=-3.0, upper=3.0).fillna(0.0)

        # 仅缓存全量长度切片避免截断检查占满内存
        if len(self._aligned_carry_cache) < 64:
            type(self)._aligned_carry_cache[cache_key] = s_carry
        return s_carry

    def _causal_series_single(self, df: pd.DataFrame) -> Tuple[pd.Series, pd.Series, pd.Series]:
        """计算单币因果短期冲量比、快慢双窗最大实现波动率及慢速状态趋势比。"""
        close = pd.to_numeric(df["close"], errors="coerce")
        log_close = np.log(close.clip(lower=1e-12))
        ret = log_close.diff()

        vol_slow = np.sqrt(ret.pow(2).rolling(84, min_periods=24).mean()) + 1e-8
        vol_fast = np.sqrt(ret.pow(2).rolling(18, min_periods=6).mean()) + 1e-8
        # 快慢双窗取大：暴跌/闪崩初期立即感知高波动并主动降仓
        eff_bar_vol = np.maximum(vol_slow, 0.85 * vol_fast)
        daily_vol = (eff_bar_vol * np.sqrt(6.0)).clip(lower=0.008, upper=0.25)

        short_ir = log_close.diff(18) / (vol_slow * np.sqrt(18.0))
        r_win = int(self.regime_win.value)
        reg_ir = log_close.diff(r_win) / (vol_slow * np.sqrt(float(r_win)))
        return short_ir, daily_vol, reg_ir

    def factor_score(self, df: pd.DataFrame, pair: str) -> pd.Series:
        """计算单币横截面综合阿尔法得分（严格因果：t 时刻输出仅依赖 <= t 的历史信息）。"""
        close = pd.to_numeric(df["close"], errors="coerce")
        high = pd.to_numeric(df["high"], errors="coerce")
        low = pd.to_numeric(df["low"], errors="coerce")
        vol = pd.to_numeric(df["volume"], errors="coerce").fillna(0.0)

        log_close = np.log(close.clip(lower=1e-12))
        ret = log_close.diff()

        fast_w = int(self.fast_win.value)
        slow_w = max(int(self.slow_win.value), fast_w + 24)
        skip_k = int(self.skip_bars.value)

        bar_vol = np.sqrt(ret.pow(2).rolling(slow_w, min_periods=max(24, fast_w // 2)).mean()) + 1e-8

        # 1. 跳过近期反转窗口的多尺度风险调整动量
        eff_fast = max(fast_w - skip_k, 6)
        eff_slow = max(slow_w - skip_k, 12)
        shifted_log = log_close.shift(skip_k)
        ir_fast = (shifted_log - log_close.shift(fast_w)) / (bar_vol * np.sqrt(float(eff_fast)))
        ir_slow = (shifted_log - log_close.shift(slow_w)) / (bar_vol * np.sqrt(float(eff_slow)))
        s_mom = 0.5 * ir_fast + 0.5 * ir_slow

        # 2. 成交量确认的日内主动资金流信息比
        vol_ma = vol.rolling(120, min_periods=24).mean() + 1e-8
        rel_vol = (vol / vol_ma).clip(lower=0.2, upper=4.0)
        hl_range = (high - low).clip(lower=0.0) + 1e-8 * close
        clv = ((close - low) - (high - close)) / hl_range
        impulse = (ret + 0.35 * clv * bar_vol) * rel_vol
        imp_num = impulse.rolling(fast_w, min_periods=18).sum()
        imp_den = np.sqrt(impulse.pow(2).rolling(fast_w, min_periods=18).sum()) + 1e-8
        s_flow = imp_num / imp_den

        # 3. 上下行波动率非对称质量因子
        up_sq = ret.clip(lower=0.0).pow(2).rolling(slow_w, min_periods=36).mean()
        dn_sq = ret.clip(upper=0.0).pow(2).rolling(slow_w, min_periods=36).mean()
        s_asym = ((np.sqrt(up_sq) - np.sqrt(dn_sq)) / bar_vol) * 3.0

        # 4. 自标准化永续资金费率反拥挤与套息因子
        w_c = float(self.w_carry.value)
        s_carry = self._get_self_norm_carry(df, pair) if w_c > 0.0 else 0.0

        raw_score = (
            s_mom
            + float(self.w_flow.value) * s_flow
            + float(self.w_asym.value) * s_asym
            - w_c * s_carry
        )

        span = int(self.smooth_span.value)
        if span > 1:
            return raw_score.ewm(span=span, adjust=False, min_periods=1).mean()
        return raw_score

    def _ensure_aux_panel(self):
        """构建严格经 shift(1) 防未来函数保护的辅助面板。"""
        sig = self._param_signature()
        if self._aux_cache is not None and self._aux_sig == sig:
            return
        dp = getattr(self, "dp", None)
        if dp is None:
            return
        pairs = dp.current_whitelist()
        sir_cols: Dict[str, pd.Series] = {}
        dvol_cols: Dict[str, pd.Series] = {}
        reg_cols: Dict[str, pd.Series] = {}
        for p in pairs:
            d = dp.get_pair_dataframe(p, self.timeframe)
            if d is None or len(d) == 0:
                continue
            sir, dvol, reg_ir = self._causal_series_single(d)
            idx = pd.DatetimeIndex(d["date"])
            sir_cols[p] = pd.Series(np.asarray(sir, dtype="float64"), index=idx)
            dvol_cols[p] = pd.Series(np.asarray(dvol, dtype="float64"), index=idx)
            reg_cols[p] = pd.Series(np.asarray(reg_ir, dtype="float64"), index=idx)

        if not reg_cols:
            return

        reg_panel = pd.DataFrame(reg_cols).sort_index()
        breadth_tau_s1 = pd.Series(
            np.tanh(reg_panel.mean(axis=1).fillna(0.0) / 1.15),
            index=reg_panel.index,
        ).shift(1)

        aux: Dict[str, Tuple[pd.Series, pd.Series, pd.Series]] = {}
        for p in sir_cols:
            aux[p] = (
                sir_cols[p].shift(1),
                dvol_cols[p].shift(1),
                breadth_tau_s1,
            )
        type(self)._aux_cache = aux
        type(self)._aux_sig = sig

    def _attach_all(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        dataframe = self._attach_rank(dataframe, metadata)
        self._ensure_aux_panel()
        pair = metadata["pair"]
        aux_pair = (self._aux_cache or {}).get(pair)
        if aux_pair is None:
            sir, dvol, reg_ir = self._causal_series_single(dataframe)
            dataframe["short_ir_s1"] = sir.shift(1)
            dataframe["daily_vol_s1"] = dvol.shift(1)
            dataframe["breadth_tau_s1"] = np.tanh(reg_ir.fillna(0.0) / 1.15).shift(1)
        else:
            sir_s, dvol_s, tau_s = aux_pair
            dataframe["short_ir_s1"] = dataframe["date"].map(sir_s)
            dataframe["daily_vol_s1"] = dataframe["date"].map(dvol_s)
            dataframe["breadth_tau_s1"] = dataframe["date"].map(tau_s)

        long_thr, short_thr = self._dynamic_thresholds(dataframe["breadth_tau_s1"])
        dataframe["dyn_long_thr"] = long_thr
        dataframe["dyn_short_thr"] = short_thr
        return dataframe

    def _dynamic_thresholds(self, tau: pd.Series) -> Tuple[pd.Series, pd.Series]:
        n_total = float(max(len(self.dp.current_whitelist()) if getattr(self, "dp", None) else 20, 1))
        tilt = float(self.regime_tilt.value)
        tau_clean = tau.fillna(0.0)

        n_l_eff = (float(self.n_long.value) * (1.0 + 0.55 * tilt * tau_clean)).round().clip(lower=2.0, upper=9.0)
        n_s_eff = (float(self.n_short.value) * (1.0 - 0.55 * tilt * tau_clean)).round().clip(lower=2.0, upper=9.0)

        long_thr = 1.0 - (n_l_eff / n_total)
        short_thr = n_s_eff / n_total
        return long_thr, short_thr

    def populate_entry_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        dataframe = self._attach_all(dataframe, metadata)
        guard = float(self.SQUEEZE_GUARD_Z)

        dataframe["enter_long"] = 0
        dataframe["enter_short"] = 0

        valid_mask = dataframe["xs_rank"].notna() & dataframe["xs_score"].notna()
        long_cond = (
            valid_mask
            & (dataframe["xs_rank"] >= dataframe["dyn_long_thr"])
            & (dataframe["short_ir_s1"].fillna(0.0) >= -guard)
        )
        short_cond = (
            valid_mask
            & (dataframe["xs_rank"] <= dataframe["dyn_short_thr"])
            & (dataframe["short_ir_s1"].fillna(0.0) <= guard)
        )

        dataframe.loc[long_cond, "enter_long"] = 1
        dataframe.loc[short_cond, "enter_short"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        if "xs_rank" not in dataframe.columns or "dyn_long_thr" not in dataframe.columns:
            dataframe = self._attach_all(dataframe, metadata)
        b = float(self.exit_buffer.value)

        dataframe["exit_long"] = 0
        dataframe["exit_short"] = 0
        dataframe.loc[dataframe["xs_rank"] < (dataframe["dyn_long_thr"] - b), "exit_long"] = 1
        dataframe.loc[dataframe["xs_rank"] > (dataframe["dyn_short_thr"] + b), "exit_short"] = 1
        return dataframe

    def custom_exit(self, pair: str, trade, current_time, current_rate: float,
                    current_profit: float, **kwargs) -> Optional[str]:
        """条件滞留轮换：持仓超 stale_bars 且已跌出入选区（仅靠滞后带勉强维持）时退出轮换；真龙头继续零换手持有。"""
        sb = int(self.stale_bars.value)
        if sb <= 0:
            return None
        held_min = (current_time - trade.open_date_utc).total_seconds() / 60.0
        if held_min < sb * timeframe_to_minutes(self.timeframe):
            return None

        dp = getattr(self, "dp", None)
        if dp is not None:
            try:
                df_ana, _ = dp.get_analyzed_dataframe(pair, self.timeframe)
                if df_ana is not None and len(df_ana) > 0:
                    rk = df_ana["xs_rank"].iloc[-1]
                    if np.isfinite(rk):
                        if trade.is_short:
                            st = df_ana["dyn_short_thr"].iloc[-1]
                            if rk > st:
                                return "stale_buffer_rotate"
                        else:
                            lt = df_ana["dyn_long_thr"].iloc[-1]
                            if rk < lt:
                                return "stale_buffer_rotate"
            except Exception:
                pass
        return None

    def confirm_trade_exit(self, pair, trade, order_type, amount, rate, time_in_force,
                           exit_reason, current_time, **kwargs) -> bool:
        if exit_reason and exit_reason != "exit_signal":
            return True
        n = int(self.min_hold.value)
        if n <= 0:
            return True
        held_min = (current_time - trade.open_date_utc).total_seconds() / 60.0
        return held_min >= n * timeframe_to_minutes(self.timeframe)

    def custom_stake_amount(self, pair: str, current_time, current_rate: float,
                            proposed_stake: float, min_stake: Optional[float],
                            max_stake: float, leverage: float, entry_tag: Optional[str],
                            side: str, **kwargs) -> float:
        """基于 t-1 快慢双窗最大波动率与市场广度状态的动态风险平价仓位（严格 <=1x 杠杆）。"""
        wallets = getattr(self, "wallets", None)
        if wallets is not None:
            total_wallet = float(wallets.get_total_stake_amount())
        else:
            total_wallet = float(proposed_stake) * 20.0

        n_active_target = int(self.n_long.value) + int(self.n_short.value)
        base_weight = 0.88 / max(float(n_active_target) + 3.0, 6.0)

        dvol = float(self.VOL_REF_DAILY)
        tau = 0.0
        dp = getattr(self, "dp", None)
        if dp is not None:
            try:
                df_ana, _ = dp.get_analyzed_dataframe(pair, self.timeframe)
                if df_ana is not None and len(df_ana) > 0:
                    if "daily_vol_s1" in df_ana.columns:
                        v = df_ana["daily_vol_s1"].iloc[-1]
                        if np.isfinite(v) and v > 0:
                            dvol = float(v)
                    if "breadth_tau_s1" in df_ana.columns:
                        t_val = df_ana["breadth_tau_s1"].iloc[-1]
                        if np.isfinite(t_val):
                            tau = float(t_val)
            except Exception:
                pass

        vol_scale = float(np.clip(float(self.VOL_REF_DAILY) / max(dvol, 0.008), 0.35, 1.60))
        tilt = float(self.regime_tilt.value)
        if side == "short":
            side_scale = float(np.clip(1.0 - tilt * tau, 0.35, 1.65))
        else:
            side_scale = float(np.clip(1.0 + tilt * tau, 0.35, 1.65))

        stake = total_wallet * base_weight * vol_scale * side_scale
        if min_stake is not None:
            stake = max(stake, float(min_stake))
        return float(min(stake, float(max_stake)))
