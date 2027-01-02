# -*- coding: utf-8 -*-
"""carry-lab 研究库：资金费率 / 基差 / 市场状态 + 横截面组合向量化评估。

口径说明
--------
* 价格与费用：直接复用 common.simulate / common.evaluate（open-to-open，t 收盘出信号、
  t+1 开盘调仓、单侧 0.06%）。
* funding 两种对齐（全部因果，只用 t 收盘及之前已发生事件）：
    F = common.funding_at_bars(tf)：bar t 记入 (t-step, t] 内事件（"公共口径"，lead 统一使用）。
    H = 持仓期口径：bar t 记入 (t, t+step] 内事件。w[t] 在 open[t+1] 入场、持有到
        open[t+2]，实际应计 (t+1, t+2] 的事件，即 H[t+1]；等价于向 common.simulate 传 H。
  factor 特征统一用 H 的滚动（t 收盘时 (t, t+step] 内事件已发生，因果）。
* mark：1h mark 的 close 在 t+23h 对应日线 t 的收盘（时间戳为 bar 起点），严格用
  mk[t+step-1h]，并重标 index 为 bar t。basis = mark_close/close - 1。
* 不使用全样本统计、负 shift、居中窗口；所有 rolling 均为向后看。
"""
from __future__ import annotations

import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import common as C

WORK = os.path.dirname(__file__)
TF_STEP = {"1d": pd.Timedelta("24h"), "4h": pd.Timedelta("4h")}
BARS_PER_DAY = {"1d": 1, "4h": 6}


# ----------------------------------------------------------------------------
# 数据装载
# ----------------------------------------------------------------------------
class Market:
    def __init__(self, tf: str):
        assert tf in ("1d", "4h")
        self.tf = tf
        self.step = TF_STEP[tf]
        self.bpd = BARS_PER_DAY[tf]
        o = C.load_ohlcv(tf)
        self.open, self.close = o["open"], o["close"]
        self.high, self.low, self.volume = o["high"], o["low"], o["volume"]
        self.index = self.close.index
        self.n = len(self.index)
        self.cols = list(self.close.columns)
        # 公共 funding 口径（bar 起点前一步）与持仓期口径
        self.F = C.funding_at_bars(tf)
        self.H = self.F.shift(-1).fillna(0.0)
        # mark 对齐
        mk = C.load_mark()
        mc = mk.reindex(self.index + self.step - pd.Timedelta("1h"))
        mc.index = self.index
        self.mark_close = mc.astype("float64")
        self.basis = self.mark_close / self.close - 1.0
        self.mark_ret = self.mark_close.pct_change()
        self.close_ret = self.close.pct_change()
        self.btc = self.close["BTC"]
        self.coin_cols = self.cols

    # ---- 基础收益/动量 -----------------------------------------------------
    def mom(self, days: int, skip_days: int = 0, vol_adj: bool = False,
            vol_days: int = 20) -> pd.DataFrame:
        L = max(1, int(round(days * self.bpd)))
        sk = int(round(skip_days * self.bpd))
        close = self.close
        # skip_days：跳过最近 skip 天（用 close.shift(sk) / close.shift(sk+L) - 1）
        m = close.shift(sk) / close.shift(sk + L) - 1.0
        if vol_adj:
            r = close.pct_change()
            vol = r.rolling(max(2, int(round(vol_days * self.bpd)))).std()
            m = m / vol.replace(0, np.nan)
        return m

    def funding(self, days: int, agg: str = "mean") -> pd.DataFrame:
        """过去 days 天已发生 funding 的（年化）均值，t 收盘可知。

        H 为每根 bar 覆盖的 8h 事件之和；days 天均值 = rolling(bpd*days).sum()/days
        （等价于 8h 事件费率均值 * 3 * 365，年化）。
        agg: mean -> 平均每 8h 费率；sum -> days 天累计；max/min -> 滚动极值。
        """
        w = max(1, int(round(days * self.bpd)))
        h = self.H
        if agg == "mean":
            return h.rolling(w, min_periods=w).sum() / days
        if agg == "sum":
            return h.rolling(w, min_periods=w).sum()
        if agg == "max":
            return h.rolling(w, min_periods=w).max()
        if agg == "min":
            return h.rolling(w, min_periods=w).min()
        if agg == "std":
            return h.rolling(w, min_periods=w).std()
        raise ValueError(agg)

    def funding_change(self, short_days: int, long_days: int) -> pd.DataFrame:
        return self.funding(short_days, "mean") - self.funding(long_days, "mean")

    # ---- 基差特征 ----------------------------------------------------------
    def basis_level(self, days: int = 1) -> pd.DataFrame:
        if days <= 1:
            return self.basis
        return self.basis.rolling(int(round(days * self.bpd)), min_periods=int(round(days * self.bpd))).mean()

    def basis_divergence(self, days: int = 5) -> pd.DataFrame:
        """mark 相对 close 的累计收益差：mark_t/mark_{t-k} / (close_t/close_{t-k}) - 1。"""
        k = max(1, int(round(days * self.bpd)))
        return (self.mark_close / self.mark_close.shift(k)) / (self.close / self.close.shift(k)) - 1.0

    def mark_minus_close_ret(self, days: int = 1) -> pd.DataFrame:
        if days <= 1:
            return self.mark_ret - self.close_ret
        k = max(1, int(round(days * self.bpd)))
        return (self.mark_close / self.mark_close.shift(k) - 1.0) - (self.close / self.close.shift(k) - 1.0)

    # ---- 市场状态（全部在 bar t 收盘可知）---------------------------------
    def regime(self, ma_days: int = 50, vol_days: int = 20, breadth_ma: int = 50,
               fund_days: int = 7, dd_days: int = 180) -> pd.DataFrame:
        bpd = self.bpd
        btc = self.btc
        r = pd.DataFrame(index=self.index)
        r["btc"] = btc
        for n in (20, 50, 100, 200):
            r[f"ma{n}"] = btc.rolling(n * bpd, min_periods=n * bpd).mean()
        r["above_ma"] = btc > r[f"ma{ma_days}"]
        r["btc_ret"] = btc.pct_change()
        r["btc_vol"] = r["btc_ret"].rolling(vol_days * bpd, min_periods=vol_days * bpd).std() * np.sqrt(365.0 * bpd)
        # 市场宽度：20 币中站上自身 MA 的比例
        ma_b = self.close.rolling(breadth_ma * bpd, min_periods=breadth_ma * bpd).mean()
        r["breadth"] = (self.close > ma_b).mean(axis=1)
        r["breadth"] = r["breadth"].where(ma_b.notna().any(axis=1))
        # 全市场 funding 水平（年化）与离散度
        f = self.funding(fund_days, "mean") * 3 * 365.0
        r["fund_mean"] = f.mean(axis=1)
        r["fund_std"] = f.std(axis=1)
        # BTC 距滚动高点回撤
        r["btc_dd"] = btc / btc.rolling(dd_days * bpd, min_periods=dd_days * bpd).max() - 1.0
        return r


# ----------------------------------------------------------------------------
# 权重构造
# ----------------------------------------------------------------------------
def weights_from_score(score: pd.DataFrame, n_long: int, n_short: int,
                       long_gross: float = 0.5, short_gross: float = 0.5) -> pd.DataFrame:
    """t 收盘按 score 横截面排名：做多最高 n_long 个、做空最低 n_short 个。"""
    n = score.shape[1]
    rank = score.rank(axis=1, pct=True)
    w = pd.DataFrame(0.0, index=score.index, columns=score.columns)
    if n_long > 0:
        w = w.mask(rank > (1.0 - n_long / n + 1e-12), long_gross / n_long)
    if n_short > 0:
        w = w.mask(rank <= (n_short / n + 1e-12), -short_gross / n_short)
    return w


def rebalance(score: pd.DataFrame, every_days: int = 1, offset: int | None = None,
              n_long: int = 4, n_short: int = 4, long_gross: float = 0.5,
              short_gross: float = 0.5) -> pd.DataFrame:
    """每 every_days 天调仓一次：只在调仓 bar 打分，其余 bar 沿用上一期权重。

    默认在周期最后一个 bar 调仓（4h 即 20:00，信号收盘为 24:00；1d 即 00:00）。
    """
    idx = score.index
    every = max(1, int(round(every_days * BARS_PER_DAY.get(_infer_tf(idx), 1))))
    if offset is None:
        offset = every - 1
    mask = np.zeros(len(idx), dtype=bool)
    mask[offset::every] = True
    # 全 bar 排名后，只在调仓 bar 保留目标权重；其余 bar 先置 NaN 再 ffill，
    # 这样非调仓 bar 真正沿用上一期目标（注意不能 ffill 0.0）。
    w = weights_from_score(score, n_long, n_short, long_gross, short_gross)
    w.loc[~mask] = np.nan
    w = w.ffill().fillna(0.0)
    return w


def _infer_tf(idx: pd.DatetimeIndex) -> str:
    if len(idx) < 2:
        return "1d"
    d = idx[1] - idx[0]
    return "1d" if d >= pd.Timedelta("24h") else "4h"


def apply_exposure(w: pd.DataFrame, expo: pd.Series | pd.DataFrame,
                   side: str = "both") -> pd.DataFrame:
    """把状态敞口乘到目标权重上。expo[t] 只用 t 收盘及之前信息。

    side: both / long / short；expo 可为 0..1 的连续缩放。
    """
    e = expo.reindex(w.index).fillna(1.0)
    out = w.copy()
    if side in ("both", "long"):
        out = out.where(out <= 0, out.mul(e, axis=0))
    if side in ("both", "short"):
        out = out.where(out >= 0, out.mul(e, axis=0))
    return out


# ----------------------------------------------------------------------------
# 评估
# ----------------------------------------------------------------------------
PERIODS = [
    ("2021", "2021-01-01", "2022-01-01"),
    ("2022", "2022-01-01", "2023-01-01"),
    ("2023", "2023-01-01", "2024-01-01"),
    ("2024H1", "2024-01-01", "2024-07-01"),
    ("2024H2", "2024-07-01", "2025-01-01"),
    ("2025H1", "2025-01-01", "2025-06-30"),
]
_TZ = "UTC"


def _dt(s: str) -> pd.Timestamp:
    return pd.Timestamp(s, tz=_TZ)


def _sh(daily: pd.Series, a: str, b: str) -> float:
    s = daily.loc[(daily.index >= _dt(a)) & (daily.index < _dt(b))]
    if len(s) < 30 or s.std() == 0 or not np.isfinite(s.std()):
        return float("nan")
    return float(s.mean() / s.std() * np.sqrt(365.0))


def evaluate_full(w: pd.DataFrame, m: Market, fee: float = C.FEE,
                  funding_mode: str = "common") -> dict:
    """完整指标：主口径 = common.evaluate（F 对齐）；并返回持仓期 H 口径、零费用等。"""
    fund = m.F if funding_mode == "common" else m.H
    r = C.evaluate(w, m.open, fee=fee, funding=fund)
    daily = r["sim"]["daily"]
    out = {
        "tr_sh": r["train"]["sharpe"], "va_sh": r["valid"]["sharpe"],
        "tr_ar": r["train"]["ann_return"], "va_ar": r["valid"]["ann_return"],
        "tr_mdd": r["train"]["max_drawdown"], "va_mdd": r["valid"]["max_drawdown"],
        "tr_sortino": r["train"]["sortino"], "va_sortino": r["valid"]["sortino"],
        "tr_calmar": r["train"]["calmar"], "va_calmar": r["valid"]["calmar"],
        "loss": r["loss"], "to": r["turnover_per_year"],
        "fee_drag": r["turnover_per_year"] * fee,
    }
    for name, a, b in PERIODS:
        out[f"sh_{name}"] = _sh(daily, a, b)
    # 预计算分年收益/回撤（可选）
    for name, a, b in PERIODS:
        s = daily.loc[(daily.index >= _dt(a)) & (daily.index < _dt(b))]
        if len(s) > 0:
            eq = (1 + s).cumprod()
            out[f"ret_{name}"] = float(eq.iloc[-1] - 1.0)
            out[f"mdd_{name}"] = float((eq / eq.cummax() - 1.0).min())
        else:
            out[f"ret_{name}"] = np.nan
            out[f"mdd_{name}"] = np.nan
    return out


def leg_attribution(w: pd.DataFrame, m: Market, funding_mode: str = "common") -> dict:
    """多空腿与 funding / 价格 / 费用贡献分解（非年化累计值）。"""
    fund = m.F if funding_mode == "common" else m.H
    r = C.evaluate(w, m.open, fee=C.FEE, funding=fund)
    sim = r["sim"]
    held = sim["held"]
    ret = m.open.pct_change().shift(-1)
    ret = ret.where(m.open.notna().shift(-1) & m.open.notna())
    long_px = (held.clip(lower=0) * ret).sum(axis=1).fillna(0)
    short_px = (held.clip(upper=0) * ret).sum(axis=1).fillna(0)
    f = fund.reindex(index=held.index, columns=held.columns).fillna(0.0)
    long_f = (held.clip(lower=0) * f).sum(axis=1)
    short_f = (held.clip(upper=0) * f).sum(axis=1)
    cost = sim["cost"]

    def ann_weighted_ret(series: pd.Series, a, b):
        s = series.loc[(series.index >= _dt(a)) & (series.index < _dt(b))]
        return float(s.sum())

    out = {}
    for seg, a, b in [("tr", "2021-01-01", "2024-07-01"), ("va", "2024-07-01", "2025-06-30")]:
        out[f"{seg}_long_px"] = ann_weighted_ret(long_px, a, b)
        out[f"{seg}_short_px"] = ann_weighted_ret(short_px, a, b)
        out[f"{seg}_long_f"] = ann_weighted_ret(long_f, a, b)
        out[f"{seg}_short_f"] = ann_weighted_ret(short_f, a, b)
        out[f"{seg}_cost"] = ann_weighted_ret(cost, a, b)
        out[f"{seg}_net"] = ann_weighted_ret(sim["bar_pnl"], a, b)
    return out


def base_row(w: pd.DataFrame, m: Market, tag: str, **meta) -> dict:
    r = evaluate_full(w, m)
    r["tag"] = tag
    r.update(meta)
    return r


def save_csv(rows: list[dict], name: str) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(WORK, name), index=False, encoding="utf-8-sig")
    return df


def fmt(df: pd.DataFrame, cols: list[str], n: int = 15) -> str:
    return df[cols].head(n).to_string(index=False, float_format=lambda x: f"{x:.3f}")


MAIN_COLS = ["tag", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to", "fee_drag"]
