# -*- coding: utf-8 -*-
"""EP013 参赛策略：横截面波动率调整动量 + 滞后带槽位轮换 + 时序动量过滤 + BTC 状态降仓。

策略家族：横截面动量（cross-sectional momentum，4h，20 币全池，多空双向）。

一、横截面因子（全部因果，bar t 收盘只用到 t 及之前已收盘信息）：
    score[t] = (close[t-skip] / close[t-skip-mom] - 1) / rolling_std(4h收益, vol_bars)[t]
  剔除最近 skip 根后的 mom 根收益率做波动率标准化；每根 K 线横截面百分位排名 rank∈(0,1]。

二、滞后带 + 固定槽位状态机（离线预计算，纯函数、仅用历史 rank 与日线信号）：
   多头：最多 n_long 个槽位。空槽按 rank 从高到低补入 rank > 1 - n_long/N 的候选；
         已持仓在 rank <= 1 - exit_top_long/N 时退出（exit_top_long 与 n_long 取大）。
   空头：对称，最多 n_short 个槽位；空槽补入 rank <= n_short/N；rank > exit_top_short/N 时退出。
   每根 4h bar 收盘做一次决策；信号在下一根 bar 开盘成交（Freqtrade 标准时序）。
   滞后带（exit_top > n_long）显著降低换手；固定槽位保证每侧持仓数上限，避免 buffer 累积超配；
   FT 允许同 bar 「先平后反手开」，本状态机与之一致（离场币若落入反向 top 可同 bar 反手，引擎已核对）。

三、时序动量（TSMOM）入场过滤（1d，因果）：
   对每个币用日线 close 计算时序动量方向；日线 d 的信号从 d+1 00:00 UTC 起可用，
   4h bar 在 day D 使用截至 D-1 的日线状态。
   ts_mode="E2"：以 (ts_n, ts_skip) 为中心的 5 个邻近子信号
       (n-2,sk-1),(n-2,sk),(n-2,sk+1),(n,sk),(n+2,sk) 的 sign 多数投票；默认 (30,5) →
       (28,4),(28,5),(28,6),(30,5),(32,5)。
   ts_mode="single"：单窗口 sign(close[t-skip]/close[t-n] - 1)。
   ts_mode="none"：不过滤。
   过滤规则：只允许 TSMOM>0 的币进入多头候选、TSMOM<0 的币进入空头候选；已有持仓的退出规则不变。
   作用：让横截面动量方向与时序趋势一致，过滤逆势入场，降低换手并改善多段稳健性。

四、市场状态降仓（BTC 日线趋势）：
   BTC 日线收盘 < MA(btc_ma) 且连续 btc_confirm 个交易日成立 → risk-off（默认 MA150、连续 3 日）。
   日线 d 状态从 d+1 00:00 UTC 起可用；4h bar 在 day D 使用截至 D-1 收盘的日线状态（因果）。
   risk-off 期间仅把「新开仓」名义仓位缩小为 off_factor 倍，旧仓不强制平、自然按规则轮换；
   risk-on 时新仓恢复正常。off_factor=1.0 等价于不过滤。

五、仓位与风险：
   custom_stake_amount 将每笔名义仓位设为 target_gross * 当前权益 / (n_long+n_short)
   （risk-off 时再乘 off_factor），等权、1x 杠杆、逐仓；stoploss=-0.99 作为 1x 下的极端止损封顶
   （空头被逼空时单笔亏损封顶在约 -99% 本金）；不使用 ROI 止盈。
   手续费固定每侧 0.06%（config fee=0.0006）；futures 回测自动按 funding_rate+mark 计资金费。

六、参数：
   10 个可优化参数全部声明在 buy 空间（mom_bars/vol_bars/skip_bars/n_long/n_short/
   exit_top_long/exit_top_short/ts_mode/ts_n/ts_skip）；btc_ma/btc_confirm/off_factor/off_mode/
   target_gross 为先验研究后固定的非优化项（默认 150/3/0.25/scale/0.50）。
   最终参数写入 config.json["strategy_parameters"]["Ep013XSVolMomentum"]，
   普通 backtesting 时在 __init__ 读取覆盖默认值；hyperopt 模式下不覆盖，由优化器逐轮赋值。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from freqtrade.strategy import (CategoricalParameter, DecimalParameter, IStrategy,
                                IntParameter)
from freqtrade.strategy.parameters import BaseParameter

BTC_PAIR = "BTC/USDT:USDT"


class Ep013XSVolMomentum(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "4h"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 130

    stoploss = -0.99
    minimal_roi = {"0": 100}
    use_exit_signal = True
    exit_profit_only = False
    ignore_roi_if_entry_signal = False
    position_adjustment_enable = False

    # ---------------- 可优化参数（buy 空间，10 个） ----------------
    mom_bars = IntParameter(48, 120, default=84, space="buy", optimize=True)
    vol_bars = IntParameter(60, 180, default=120, space="buy", optimize=True)
    skip_bars = IntParameter(0, 6, default=0, space="buy", optimize=True)
    n_long = IntParameter(2, 4, default=3, space="buy", optimize=True)
    n_short = IntParameter(2, 4, default=3, space="buy", optimize=True)
    exit_top_long = IntParameter(4, 7, default=5, space="buy", optimize=True)
    exit_top_short = IntParameter(4, 7, default=5, space="buy", optimize=True)
    # 时序动量入场过滤：none / E2（5 个邻近子信号多数投票）/ single（ts_n, ts_skip 单窗口）
    ts_mode = CategoricalParameter(["none", "E2", "single"], default="E2",
                                   space="buy", optimize=True)
    ts_n = IntParameter(24, 45, default=30, space="buy", optimize=True)
    ts_skip = IntParameter(2, 8, default=5, space="buy", optimize=True)
    # 市场状态参数：先验研究后固定（MA150/连续3日/risk-off 新仓×0.25 均处于平台区），不参与 hyperopt
    btc_ma = CategoricalParameter([100, 150, 200], default=150, space="buy", optimize=False)
    btc_confirm = IntParameter(1, 3, default=3, space="buy", optimize=False)
    off_factor = CategoricalParameter([0.0, 0.2, 0.25, 0.3, 0.5, 1.0], default=0.25,
                                      space="buy", optimize=False)
    off_mode = CategoricalParameter(["reset_scale", "scale"], default="scale",
                                    space="buy", optimize=False)
    # 目标总敞口：非优化项，固定 0.50（保证跨币种同日先开后平时现金充足、状态机与实际持仓一致）
    target_gross = DecimalParameter(0.20, 1.00, default=0.50, decimals=2,
                                    space="buy", optimize=False)

    _sig_cache = None
    _sig_key = None
    _rho_cache = None
    _rho_key = None
    _regime_series = None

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

    # ================= 数据访问 =================
    def _get_dp(self):
        """回测/hyperopt 时 dp 由 Freqtrade 注入；独立因果检查器只加载策略，
        此时按官方模板方式惰性构造 DataProvider，保证同一套信号代码可被审计。"""
        dp = getattr(self, "dp", None)
        if dp is None:
            from freqtrade.data.dataprovider import DataProvider
            dp = DataProvider(self.config, None, None)
            try:
                self.dp = dp
            except Exception:
                pass
        return dp

    # ================= 因子面板 =================
    def _panel_key(self):
        return (int(self.mom_bars.value), int(self.vol_bars.value), int(self.skip_bars.value))

    def _build_rank_panel(self) -> pd.DataFrame:
        # 直接用 config 白名单（与统一配置固定的 20 币一致）；不依赖 pairlist provider，
        # 使独立因果检查器（只加载策略、不启动 bot）也能跑完整 entry/exit 信号。
        pairs = list((self.config.get("exchange") or {}).get("pair_whitelist") or [])
        if not pairs:
            pairs = self._get_dp().current_whitelist()
        mom = int(self.mom_bars.value)
        volw = int(self.vol_bars.value)
        skip = int(self.skip_bars.value)
        cols = {}
        for pair in pairs:
            d = self._get_dp().get_pair_dataframe(pair, self.timeframe)
            if d is None or len(d) == 0:
                continue
            close = pd.to_numeric(d["close"], errors="coerce").astype("float64")
            m = close.shift(skip) / close.shift(skip + mom) - 1.0
            ret = close.pct_change()
            v = ret.rolling(volw).std()
            score = (m / v).replace([np.inf, -np.inf], np.nan)
            cols[pair] = pd.Series(np.asarray(score, dtype="float64"),
                                   index=pd.DatetimeIndex(d["date"]))
        if not cols:
            return pd.DataFrame()
        panel = pd.DataFrame(cols).sort_index()
        return panel.rank(axis=1, pct=True)

    # ================= 市场状态（BTC 日线趋势） =================
    def _regime_key(self):
        return (int(self.btc_ma.value), int(self.btc_confirm.value))

    def _build_regime(self) -> pd.Series:
        ma_n = int(self.btc_ma.value)
        confirm = int(self.btc_confirm.value)
        bars_df = self._get_dp().get_pair_dataframe(BTC_PAIR, self.timeframe)
        if bars_df is None or len(bars_df) == 0:
            return pd.Series(dtype=bool)
        daily = self._get_dp().get_pair_dataframe(BTC_PAIR, "1d")
        close = pd.Series(pd.to_numeric(daily["close"], errors="coerce").to_numpy(dtype="float64"),
                          index=pd.DatetimeIndex(daily["date"]))
        ma = close.rolling(ma_n).mean()
        raw = (close < ma).astype("float64")
        conf = (raw.rolling(confirm).sum() >= confirm - 1e-9)
        conf = conf.fillna(False)
        bars = pd.DatetimeIndex(bars_df["date"])
        # 4h bar 在 day D 使用截至 D-1 收盘的日线状态（D-1 日线收盘于 D 00:00 已知）
        use_day = bars.floor("D") - pd.Timedelta(days=1)
        vals = conf.reindex(use_day).to_numpy()
        return pd.Series(np.asarray(vals, dtype=bool), index=bars)

    # ================= 时序动量入场过滤（1d，因果） =================
    def _tsmom_key(self):
        return (str(self.ts_mode.value), int(self.ts_n.value), int(self.ts_skip.value))

    def _build_tsmom(self, bars: pd.DatetimeIndex, cols) -> pd.DataFrame | None:
        mode = str(self.ts_mode.value)
        if mode == "none":
            return None
        use_day = bars.floor("D") - pd.Timedelta(days=1)
        out = {}
        for pair in cols:
            d = self._get_dp().get_pair_dataframe(pair, "1d")
            if d is None or len(d) == 0:
                out[pair] = np.full(len(bars), np.nan)
                continue
            close = pd.Series(pd.to_numeric(d["close"], errors="coerce").to_numpy(dtype="float64"),
                              index=pd.DatetimeIndex(d["date"]))
            n = int(self.ts_n.value)
            sk = int(self.ts_skip.value)
            if mode == "E2":
                # 以 (ts_n, ts_skip) 为中心的 5 个邻近子信号多数投票（默认 30/5 → (28,4)(28,5)(28,6)(30,5)(32,5)）
                votes = []
                for dn, dsk in [(-2, -1), (-2, 0), (-2, 1), (0, 0), (2, 0)]:
                    nn = max(5, n + dn)
                    kk = max(1, sk + dsk)
                    votes.append(np.sign(close.shift(kk) / close.shift(nn) - 1.0))
                target = np.sign(sum(votes) / len(votes))
            else:
                target = np.sign(close.shift(sk) / close.shift(n) - 1.0)
            out[pair] = target.reindex(use_day).to_numpy(dtype="float64")
        return pd.DataFrame(out, index=bars)

    # ================= 信号状态机 =================
    def _signal_key(self):
        return (self._panel_key(), int(self.n_long.value), int(self.n_short.value),
                int(self.exit_top_long.value), int(self.exit_top_short.value),
                self._regime_key(), float(self.off_factor.value), str(self.off_mode.value),
                self._tsmom_key())

    def _build_signal_panel(self) -> dict:
        ranks = self._build_rank_panel()
        if ranks is None or ranks.empty:
            return {}
        regime_s = self._build_regime()
        idx, cols = ranks.index, ranks.columns
        n = ranks.shape[1]
        r = ranks.to_numpy(dtype="float64")
        T, N = r.shape
        off = regime_s.reindex(idx).fillna(False).to_numpy(dtype=bool) if len(regime_s) else np.zeros(T, dtype=bool)
        tsm = self._build_tsmom(idx, cols)
        eokl = None if tsm is None else (tsm.to_numpy(dtype="float64") > 0.0)
        eoks = None if tsm is None else (tsm.to_numpy(dtype="float64") < 0.0)
        nl = int(self.n_long.value)
        ns = int(self.n_short.value)
        xtl = max(int(self.exit_top_long.value), nl)
        xts = max(int(self.exit_top_short.value), ns)
        off_factor = float(self.off_factor.value)
        mode = str(self.off_mode.value)
        reset_on_switch = (mode == "reset_scale") or (off_factor <= 0.0)
        thr_el = 1.0 - nl / n
        thr_es = ns / n
        thr_xl = 1.0 - xtl / n
        thr_xs = xts / n
        el = np.zeros((T, N), dtype=bool)
        es = np.zeros((T, N), dtype=bool)
        xl = np.zeros((T, N), dtype=bool)
        xs = np.zeros((T, N), dtype=bool)
        held_l: set[int] = set()
        held_s: set[int] = set()
        prev_off: bool | None = None
        for t in range(T):
            cur_off = bool(off[t])
            switched = (prev_off is not None) and (cur_off != prev_off)
            prev_off = cur_off
            if switched and reset_on_switch:
                for j in list(held_l):
                    xl[t, j] = True
                for j in list(held_s):
                    xs[t, j] = True
                held_l.clear()
                held_s.clear()
                continue
            # 当前 regime 下的槽位数（off_factor=0 时 risk-off 空仓）
            if cur_off and off_factor <= 0.0:
                sl, ss = 0, 0
            else:
                sl, ss = nl, ns
            # ---- 多头：先退出，再补槽 ----
            for j in list(held_l):
                if sl <= 0 or not (r[t, j] > thr_xl):
                    xl[t, j] = True
                    held_l.discard(j)
            if len(held_l) < sl:
                cand = [j for j in np.where(r[t] > thr_el)[0]
                        if j not in held_l and (eokl is None or eokl[t, j])]
                cand.sort(key=lambda j: -r[t, j])
                for j in cand[: sl - len(held_l)]:
                    el[t, j] = True
                    held_l.add(j)
            # ---- 空头：先退出，再补槽 ----
            for j in list(held_s):
                if ss <= 0 or not (r[t, j] <= thr_xs):
                    xs[t, j] = True
                    held_s.discard(j)
            if len(held_s) < ss:
                cand = [j for j in np.where(r[t] <= thr_es)[0]
                        if j not in held_s and (eoks is None or eoks[t, j])]
                cand.sort(key=lambda j: r[t, j])
                for j in cand[: ss - len(held_s)]:
                    es[t, j] = True
                    held_s.add(j)
        return {
            "enter_long": pd.DataFrame(el, index=idx, columns=cols, dtype=bool),
            "enter_short": pd.DataFrame(es, index=idx, columns=cols, dtype=bool),
            "exit_long": pd.DataFrame(xl, index=idx, columns=cols, dtype=bool),
            "exit_short": pd.DataFrame(xs, index=idx, columns=cols, dtype=bool),
        }

    def _attach_signals(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        key = self._signal_key()
        if self.__class__._sig_cache is None or self.__class__._sig_key != key:
            self.__class__._sig_cache = self._build_signal_panel()
            self.__class__._sig_key = key
            self.__class__._regime_series = self._build_regime()
        sig = self.__class__._sig_cache
        pair = metadata["pair"]
        dataframe = dataframe.copy()
        dates = pd.DatetimeIndex(dataframe["date"])
        for col in ["enter_long", "enter_short", "exit_long", "exit_short"]:
            if sig and pair in sig[col].columns:
                s = sig[col][pair]
                dataframe[col] = pd.Series(dates.map(s)).fillna(False).astype(int).to_numpy()
            else:
                dataframe[col] = 0
        return dataframe

    # ================= 指标 / 信号 =================
    def populate_indicators(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        # 因子与状态机在 entry 阶段按参数签名重算，避免 hyperopt(--spaces buy) 不重跑 indicators
        return dataframe

    def populate_entry_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        return self._attach_signals(dataframe, metadata)

    def populate_exit_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        return self._attach_signals(dataframe, metadata)

    # ================= 仓位 / 杠杆 =================
    def _regime_off_at(self, current_time) -> bool:
        s = self.__class__._regime_series
        if s is None or len(s) == 0:
            return False
        try:
            ts = pd.Timestamp(current_time)
            if ts.tzinfo is None:
                ts = ts.tz_localize("UTC")
            else:
                ts = ts.tz_convert("UTC")
            pos = s.index.get_indexer([ts], method="ffill")[0]
            if pos < 0:
                return False
            return bool(s.iloc[pos])
        except Exception:
            return False

    def custom_stake_amount(self, pair: str, current_time, current_rate: float,
                            proposed_stake: float, min_stake, max_stake,
                            leverage: float, entry_tag, side: str, **kwargs) -> float:
        k = int(self.n_long.value) + int(self.n_short.value)
        if k <= 0:
            return float(proposed_stake)
        factor = float(self.target_gross.value)
        if self._regime_off_at(current_time):
            factor *= float(self.off_factor.value)
        desired = float(proposed_stake) * (20.0 / k) * factor
        return max(0.0, min(desired, float(max_stake)))

    def leverage(self, pair: str, current_time, current_rate: float,
                 proposed_leverage: float, max_leverage: float, side: str,
                 entry_tag=None, **kwargs) -> float:
        return 1.0
