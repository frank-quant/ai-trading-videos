# -*- coding: utf-8 -*-
"""
XsTrendCarry —— 横截面三因子多空策略（Freqtrade 2026.6）
=========================================================
策略家族：固定 20 币池上的横截面多因子排序，前 n 做多 / 后 n 做空（美元中性），
          1d 周期，滞后带 + 最短持仓控制换手。

因子（t 日收盘可知 → t 日 K 线出信号 → Freqtrade 在 t+1 开盘成交）：
  1. hi   = close / max(high, 250d)                —— 52 周新高距离（锚定效应，长期动量）
  2. bpos = (close - SMA_n) / (sigma_n * close)     —— n 日趋势强度（波动归一的中期动量）
  3. fund = -mean(funding_rate, m 天)               —— 资金费率（多头拥挤度 + 直接 carry）
  三者各自做当日横截面 z-score，按权重加权求和得到综合分，再做当日横截面百分位排名。

因果性保证：
  - 所有因子只用当根及之前的数据；横截面统计只用当日各币的值（无未来横截面、无全样本标准化）。
  - 面板数据按当前 K 线的日期截断（end_date = 当前 dataframe 最后一根 K 线），
    因此在“只给到 t 的截断数据”上得到的 t 日信号与全量数据完全一致。
  - 不使用 shift(-k)、居中窗口或任何未来数据。

仓位：由统一配置决定（stake_amount=unlimited → 每仓 = 总额/20 ≈ 5% 资金，1 倍杠杆），
      多空各 n 个仓位，自然近似美元中性。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from freqtrade.data import history
from freqtrade.enums import CandleType
from freqtrade.exchange import timeframe_to_minutes
from freqtrade.strategy import CategoricalParameter, DecimalParameter, IntParameter, IStrategy


class XsTrendCarry(IStrategy):
    INTERFACE_VERSION = 3

    timeframe = "1d"
    can_short = True
    process_only_new_candles = True
    startup_candle_count = 60          # hi 因子 min_periods=60；更早的 K 线不产生信号
    stoploss = -0.99                   # 关闭止损（仅保留 1 倍逐仓的强平保护，单仓最大亏损=保证金≈5%资金）；
                                       # 实测 -35%/-60% 止损在横截面多空框架下均为净拖累，见 design.md
    minimal_roi = {"0": 100}           # 关闭 ROI 退出
    use_exit_signal = True
    exit_profit_only = False
    ignore_roi_if_entry_signal = True
    position_adjustment_enable = False
    order_types = {
        "entry": "market",
        "exit": "market",
        "stoploss": "market",
        "stoploss_on_exchange": False,
    }

    # ---------------- 可优化参数（题目要求全部放 buy 空间）----------------
    # 默认值 = 最终选定参数（第 2 轮 hyperopt 第 56 次试验，选参规则见 design.md）。
    # 同一组参数也记录在 config.json 的 "strategy_parameters" 中，bot_start() 会读取并覆盖，
    # 保证普通 backtesting 实际加载的与 config.json 记录的一致。
    n_side = IntParameter(3, 4, default=3, space="buy", optimize=True)              # 每边持仓数
    exit_buffer = DecimalParameter(0.06, 0.16, default=0.09, decimals=2,
                                   space="buy", optimize=True)                      # 排名滞后带
    min_hold = IntParameter(0, 3, default=2, space="buy", optimize=True)            # 最短持仓（天）
    w_hi = CategoricalParameter([1.5, 2.0], default=1.5, space="buy", optimize=True)
    w_bpos = CategoricalParameter([0.5, 1.0], default=0.5, space="buy", optimize=True)
    w_fund = CategoricalParameter([0.5, 1.0], default=0.5, space="buy", optimize=True)
    bpos_window = CategoricalParameter([20, 30, 45, 60], default=30, space="buy", optimize=True)
    fund_window = CategoricalParameter([5, 7, 14], default=7, space="buy", optimize=True)

    # ---------------- 固定超参数 ----------------
    HI_WINDOW = 250                    # 52 周新高
    HI_MIN_PERIODS = 60                # 历史不足 250 天时用可得历史（至少 60 天）
    FUND_TF = "1h"                     # 资金费率文件按 1h 标注（实际 8h 一档，极端时段 2h）

    def bot_start(self, **kwargs) -> None:
        """从 config.json 的 strategy_parameters 加载最终参数（若存在），并打印生效值。

        类默认值与 config.json 记录相同；此处在运行时再次应用，使得“config.json 记录的参数”
        与“回测实际使用的参数”可以逐项核对。hyperopt 每个 epoch 会另行覆盖这些值。
        """
        import logging
        log = logging.getLogger(__name__)
        cfg_params = self.config.get("strategy_parameters") or {}
        names = ("n_side", "exit_buffer", "min_hold", "w_hi", "w_bpos", "w_fund",
                 "bpos_window", "fund_window")
        applied = {}
        for name in names:
            if name in cfg_params:
                try:
                    getattr(self, name).value = cfg_params[name]   # 参数对象在类上，直接按名赋值
                    applied[name] = cfg_params[name]
                except Exception as exc:  # 参数值非法时保持默认值并告警
                    log.warning(f"strategy_parameters.{name}={cfg_params[name]!r} 无法应用: {exc}")
        log.info(f"XsTrendCarry config.json 含 strategy_parameters: {'strategy_parameters' in self.config}")
        for name in names:
            log.info(f"XsTrendCarry 生效参数 {name} = {getattr(self, name).value} "
                     f"(config提供={name in applied})")

    # 进程级缓存（hyperopt 每个 worker 进程各自一份）
    _raw_cache: dict = {}        # 原始文件数据，与日期/参数无关
    _panel_cache: dict = {}      # 截断到 end_date 的日频原始面板
    _z_cache: dict = {}          # z-score 因子面板，键含 (end_date, nb, mf)

    # ======================= 数据访问 =======================
    def _candle_type(self) -> CandleType:
        ct = self.config.get("candle_type_def")
        if ct:
            return CandleType.from_string(ct)
        return CandleType.FUTURES if self.config.get("trading_mode") == "futures" else CandleType.SPOT

    def _load_full(self, pair: str, timeframe: str, candle_type: CandleType) -> pd.DataFrame:
        """读取某币某类型数据的完整可用历史（只读配置目录），失败时退回 dataprovider。

        读取完整历史是为了让“按时段单独回测”与“联合回测”的因子取值一致：
        dataprovider 的按需加载只覆盖 回测时段+启动期，会让 250 日高点等长窗口因子在
        单独回测的前几个月退化。读取的数据仍只是考场提供的开发数据。
        """
        key = (pair, timeframe, str(candle_type))
        if key in self._raw_cache:
            return self._raw_cache[key]
        df = None
        try:
            cfg = self.config
            datadir = Path(cfg.get("datadir") or (Path(cfg["user_data_dir"]) / "data"))
            df = history.load_pair_history(
                pair=pair, timeframe=timeframe, datadir=datadir,
                data_format=cfg.get("dataformat_ohlcv", "feather"),
                candle_type=candle_type, fill_up_missing=False,
            )
        except Exception:
            df = None
        if df is None or len(df) == 0:
            dp = getattr(self, "dp", None)
            if dp is not None:
                df = dp.get_pair_dataframe(pair, timeframe, candle_type=candle_type.value)
        if df is None or len(df) == 0:
            raise ValueError(f"无法获取数据: {pair} {timeframe} {candle_type}")
        df = df.copy()
        df["date"] = pd.to_datetime(df["date"], utc=True)
        self._raw_cache[key] = df
        return df

    # ======================= 因子 =======================
    def _pairs(self) -> list:
        """币对池：优先 dataprovider 的白名单；因果检查器等未挂载 dp 的场景回退到配置。"""
        dp = getattr(self, "dp", None)
        if dp is not None:
            try:
                pairs = dp.current_whitelist()
                if pairs:
                    return list(pairs)
            except Exception:
                pass
        return list(self.config.get("pair_whitelist", []))

    def _funding_daily(self, pair: str) -> pd.Series | None:
        """日频资金费率水平：当日各次结算费率的平均值（2h 结算时段不会被求和放大）。"""
        f = self._load_full(pair, self.FUND_TF, CandleType.FUNDING_RATE)
        f = f[["date", "open"]].dropna()
        if f.empty:
            return None
        day = f["date"].dt.floor("D")
        return f.groupby(day)["open"].mean()

    def _raw_panels(self, end_date) -> dict:
        """全池的日频原始面板（截止 end_date），与超参数无关，按 end_date 缓存。"""
        key = end_date
        if key in self._panel_cache:
            return self._panel_cache[key]
        if len(self._panel_cache) > 8:
            self._panel_cache.clear()
        pairs = self._pairs()
        close, high, fund = {}, {}, {}
        for p in pairs:
            d = self._load_full(p, self.timeframe, self._candle_type())
            d = d.loc[d["date"] <= end_date]
            if d.empty:
                continue
            idx = pd.DatetimeIndex(d["date"])
            close[p] = pd.Series(d["close"].to_numpy(dtype="float64"), index=idx)
            high[p] = pd.Series(d["high"].to_numpy(dtype="float64"), index=idx)
            fd = self._funding_daily(p)
            fund[p] = fd.loc[fd.index <= end_date] if fd is not None else None
        panel_close = pd.DataFrame(close).sort_index()
        panel_high = pd.DataFrame(high).sort_index()
        panel_fund = pd.DataFrame({p: s for p, s in fund.items() if s is not None}).sort_index()
        panel_fund = panel_fund.reindex(panel_close.index)
        raw = {
            "hi": panel_close / panel_high.rolling(self.HI_WINDOW, min_periods=self.HI_MIN_PERIODS).max(),
            "close": panel_close,
            "logret": np.log(panel_close).diff(),
            "fund": panel_fund,
        }
        self._panel_cache[key] = raw
        return raw

    @staticmethod
    def _zs(df: pd.DataFrame) -> pd.DataFrame:
        """当日横截面 z-score（只用该行各币的值）。"""
        sd = df.std(axis=1).replace(0.0, np.nan)
        return df.sub(df.mean(axis=1), axis=0).div(sd, axis=0)

    def _factor_panels(self, end_date, nb: int, mf: int) -> dict:
        """z-score 后的三个因子面板，按 (end_date, nb, mf) 缓存；超参变化必定重算。"""
        key = ("z", end_date, nb, mf)
        if key in self._z_cache:
            return self._z_cache[key]
        if len(self._z_cache) > 64:       # 因果检查器会按截断日期不断新建面板，限制缓存体积
            self._z_cache.clear()
        raw = self._raw_panels(end_date)
        close, logret = raw["close"], raw["logret"]
        bpos = (close - close.rolling(nb).mean()) / (logret.rolling(nb).std() * close)
        fund_raw = raw["fund"]
        if fund_raw.shape[1] == 0:
            z_fund = pd.DataFrame(0.0, index=close.index, columns=close.columns)
        else:
            # 资金费因子：做空高费率（拥挤多头），做多低费率；无数据的币视为中性 0
            z_fund = (-self._zs(fund_raw.rolling(mf, min_periods=1).mean())).fillna(0.0)
        z = {"hi": self._zs(raw["hi"]), "bpos": self._zs(bpos), "fund": z_fund}
        self._z_cache[key] = z
        return z

    def _score_rank(self, dataframe: pd.DataFrame) -> pd.DataFrame:
        end_date = dataframe["date"].max()
        z = self._factor_panels(end_date, int(self.bpos_window.value), int(self.fund_window.value))
        wh, wb, wf = float(self.w_hi.value), float(self.w_bpos.value), float(self.w_fund.value)
        score = (wh * z["hi"] + wb * z["bpos"] + wf * z["fund"]) / (wh + wb + wf)
        return score.rank(axis=1, pct=True)

    def _attach(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        dataframe = dataframe.copy()
        if "xs_rank" in dataframe.columns:
            return dataframe
        rank = self._score_rank(dataframe)
        pair = metadata["pair"]
        if pair in rank.columns:
            dataframe["xs_rank"] = dataframe["date"].map(rank[pair]).astype("float64")
        else:
            dataframe["xs_rank"] = np.nan
        return dataframe

    # ======================= Freqtrade 接口 =======================
    def populate_indicators(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        # 故意不在这里算因子：hyperopt(--spaces buy) 只跑一次本函数，参数会静默失效。
        return dataframe

    def _thresholds(self) -> tuple[float, float]:
        n_pool = max(len(self._pairs()), 1)
        n = int(self.n_side.value)
        return 1.0 - n / n_pool, n / n_pool       # 多头进入线（rank > ）、空头进入线（rank <= ）

    def populate_entry_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        dataframe = self._attach(dataframe, metadata)
        long_thr, short_thr = self._thresholds()
        r = dataframe["xs_rank"]
        dataframe["enter_long"] = 0
        dataframe["enter_short"] = 0
        dataframe.loc[r > long_thr, "enter_long"] = 1
        dataframe.loc[r <= short_thr, "enter_short"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        dataframe = self._attach(dataframe, metadata)
        long_thr, short_thr = self._thresholds()
        b = float(self.exit_buffer.value)
        r = dataframe["xs_rank"]
        dataframe["exit_long"] = 0
        dataframe["exit_short"] = 0
        # 滞后带：多头跌出 long_thr - b 才平；空头升过 short_thr + b 才平；排名缺失（无法评估）时平仓
        dataframe.loc[(r < long_thr - b) | r.isna(), "exit_long"] = 1
        dataframe.loc[(r > short_thr + b) | r.isna(), "exit_short"] = 1
        return dataframe

    def confirm_trade_exit(self, pair, trade, order_type, amount, rate, time_in_force,
                           exit_reason, current_time, **kwargs) -> bool:
        # 最短持仓只约束信号退出；止损/强平等风控退出不受限制
        n = int(self.min_hold.value)
        if n <= 0 or exit_reason != "exit_signal":
            return True
        held_min = (current_time - trade.open_date_utc).total_seconds() / 60.0
        return held_min >= n * timeframe_to_minutes(self.timeframe)

    def leverage(self, pair, current_time, current_rate, proposed_leverage,
                 max_leverage, side, **kwargs) -> float:
        return 1.0
