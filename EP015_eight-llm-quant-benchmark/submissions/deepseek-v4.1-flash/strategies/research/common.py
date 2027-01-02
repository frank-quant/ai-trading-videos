# -*- coding: utf-8 -*-
"""本地向量化研究公共工具（仅用于因子上筛，最终指标以 Freqtrade 回测为准）。

数据仅读取本考场共享开发数据目录 data_dev（只读）。
规则口径对齐 EP004ValidLoss：
  - 按日归集已实现/盯市 PnL，以初始钱包 10000 为分母；
  - 无交易日补 0，年化 sqrt(365)；
  - train: [2021-01-01, 2024-07-01), valid: [2024-07-01, 2025-06-30)。
"""
from __future__ import annotations

import os
import numpy as np
import pandas as pd

DATA_ROOT = os.environ.get(
    "EP_DATA_ROOT", r"D:\freqtrade_demo\EP015_env\data_dev\binance\futures")
PAIRS = [
    "BTC_USDT_USDT", "ETH_USDT_USDT", "SOL_USDT_USDT", "BNB_USDT_USDT",
    "XRP_USDT_USDT", "DOGE_USDT_USDT", "ADA_USDT_USDT", "LINK_USDT_USDT",
    "LTC_USDT_USDT", "BCH_USDT_USDT", "AVAX_USDT_USDT", "DOT_USDT_USDT",
    "UNI_USDT_USDT", "ATOM_USDT_USDT", "NEAR_USDT_USDT", "FIL_USDT_USDT",
    "ETC_USDT_USDT", "TRX_USDT_USDT", "XLM_USDT_USDT", "AAVE_USDT_USDT",
]
SHORT = [p.split("_")[0] for p in PAIRS]
FEE = 0.0006
CAPITAL = 10000.0
TRAIN_START = pd.Timestamp("2021-01-01", tz="UTC")
VALID_START = pd.Timestamp("2024-07-01", tz="UTC")
VALID_END = pd.Timestamp("2025-06-30", tz="UTC")


def _read(name: str, tf: str) -> pd.DataFrame:
    path = os.path.join(DATA_ROOT, f"{name}-{tf}-futures.feather")
    d = pd.read_feather(path)
    d["date"] = pd.to_datetime(d["date"], utc=True)
    return d.set_index("date").sort_index()


def load_panel(tf: str = "4h", field: str = "close") -> pd.DataFrame:
    """返回宽表：index=date，columns=SHORT(币种)。"""
    cols = {}
    for p, s in zip(PAIRS, SHORT):
        d = _read(p, tf)
        cols[s] = d[field].astype("float64")
    panel = pd.DataFrame(cols)
    panel.index = pd.DatetimeIndex(panel.index)
    return panel.sort_index()


def load_ohlcv(tf: str = "4h") -> dict[str, pd.DataFrame]:
    out = {}
    for f in ["open", "high", "low", "close", "volume"]:
        out[f] = load_panel(tf, f)
    return out


def load_funding() -> pd.DataFrame:
    """1h funding_rate，返回按 8h 事件索引的宽表（date 为事件时刻）。"""
    cols = {}
    for p, s in zip(PAIRS, SHORT):
        path = os.path.join(DATA_ROOT, f"{p}-1h-funding_rate.feather")
        d = pd.read_feather(path)
        d["date"] = pd.to_datetime(d["date"], utc=True)
        cols[s] = d.set_index("date")["open"].astype("float64")
    return pd.DataFrame(cols).sort_index()


def load_mark() -> pd.DataFrame:
    cols = {}
    for p, s in zip(PAIRS, SHORT):
        path = os.path.join(DATA_ROOT, f"{p}-1h-mark.feather")
        d = pd.read_feather(path)
        d["date"] = pd.to_datetime(d["date"], utc=True)
        cols[s] = d.set_index("date")["close"].astype("float64")
    return pd.DataFrame(cols).sort_index()


def funding_at_bars(tf: str = "4h") -> pd.DataFrame:
    """把 8h 资金费率事件对齐到 K 线时间戳（因果：只用 (t - 周期, t] 内已发生的事件）。

    对应 Freqtrade 期货回测的持仓资金费：多头付正费率、空头收正费率。
    返回宽表 index=K线时间, columns=SHORT，值为该 bar 起始时刻计入的费率之和。
    """
    fr = load_funding()
    bars = load_panel(tf, "close").index
    step = pd.Timedelta(tf if tf != "1d" else "24h")
    out = pd.DataFrame(0.0, index=bars, columns=fr.columns)
    ev_dates = fr.index.values
    for t in bars:
        lo = t - step
        m = (ev_dates > lo.to_datetime64()) & (ev_dates <= t.to_datetime64())
        if m.any():
            out.loc[t] = fr.loc[m].sum(axis=0).values
    return out


def xs_rank(score: pd.DataFrame) -> pd.DataFrame:
    """横截面百分位排名 0..1（每行内）。"""
    return score.rank(axis=1, pct=True)


def weights_from_rank(rank: pd.DataFrame, n_long: int, n_short: int,
                      gross: float = 1.0, equal_side: bool = True) -> pd.DataFrame:
    """按排名构造目标权重：做多排名最高 n_long 个，做空排名最低 n_short 个。

    gross 为多空两侧合计名义敞口（例如 1.0 表示占用 100% 资金）。
    equal_side=True 时多空各占 gross/2。
    """
    n = rank.shape[1]
    w = pd.DataFrame(0.0, index=rank.index, columns=rank.columns)
    if n_long > 0:
        thr_l = 1.0 - n_long / n
        sel = rank > (thr_l + 1e-12)          # 严格大于，恰好选 n_long 个
        w = w.mask(sel, gross * (0.5 if equal_side else 1.0 * n_long / (n_long + n_short)) / n_long)
    if n_short > 0:
        thr_s = n_short / n
        sel = rank <= (thr_s + 1e-12)         # 恰好选 n_short 个
        w = w.mask(sel, -gross * (0.5 if equal_side else 1.0 * n_short / (n_long + n_short)) / n_short)
    return w


def simulate(weights: pd.DataFrame, open_px: pd.DataFrame, fee: float = FEE,
             capital: float = CAPITAL, entry_lag: int = 1,
             funding: pd.DataFrame | None = None) -> dict:
    """open-to-open 向量化回测。

    weights[t] 为 t 收盘后（信号已知）决定的目标权重，于 open[t+1] 调仓，
    持有到 open[t+2]。entry_lag=1 对应 Freqtrade "下一根开盘成交"。
    funding 为 funding_at_bars() 的结果；给出时按持仓权重计入资金费
    （多头付正费率、空头收正费率）。
    返回逐 bar pnl、日频收益、换手等。
    """
    w = weights.reindex(index=open_px.index, columns=open_px.columns).fillna(0.0)
    px = open_px.copy()
    # 每根 bar 的持仓权重：w[t-1] 在 (t, t+1] 时段生效
    held = w.shift(entry_lag).fillna(0.0)
    ret = px.pct_change().shift(-1)           # 从 t 到 t+1 的 open 收益
    ret = ret.where(px.notna().shift(-1) & px.notna())
    gross_pnl = (held * ret).sum(axis=1, min_count=1).fillna(0.0)
    # 换手：从 held[t-1] 到 held[t] 的权重变化 * 费率（买卖两侧各按成交额收费）
    delta = held.diff().fillna(held.iloc[0] if len(held) else 0.0)
    cost = delta.abs().sum(axis=1) * fee
    fcost = pd.Series(0.0, index=held.index)
    if funding is not None:
        f = funding.reindex(index=held.index, columns=held.columns).fillna(0.0)
        fcost = (held * f).sum(axis=1)
    net = gross_pnl - cost - fcost
    # 权重已是「资金占比」，因此 bar_pnl 即资金收益率；按日汇总即为日收益（无需再除 capital）
    day = net.groupby(net.index.floor("D")).sum()
    idx = pd.date_range(net.index.min().floor("D"), net.index.max().floor("D"), freq="D", tz="UTC")
    daily = day.reindex(idx, fill_value=0.0)
    to = delta.abs().sum(axis=1)
    return {
        "bar_pnl": net, "daily": daily,
        "daily_gross": gross_pnl.groupby(gross_pnl.index.floor("D")).sum(),
        "turnover": to, "held": held, "gross": gross_pnl, "cost": cost,
        "funding": fcost,
    }


def _sharpe(daily: pd.Series, start, end) -> float:
    s = daily.loc[(daily.index >= start) & (daily.index < end)]
    if len(s) < 30 or s.std() == 0 or not np.isfinite(s.std()):
        return 0.0
    return float(s.mean() / s.std() * np.sqrt(365.0))


def seg_metrics(daily: pd.Series, start, end, label: str = "") -> dict:
    s = daily.loc[(daily.index >= start) & (daily.index < end)]
    if len(s) == 0:
        return {"label": label}
    eq = (1.0 + s).cumprod()
    dd = (eq / eq.cummax() - 1.0)
    end_eq = float(max(eq.iloc[-1], 1e-12))
    ann_ret = float(end_eq ** (365.0 / len(s)) - 1.0)
    mean = s.mean()
    std = s.std()
    down = s[s < 0].std()
    sharpe = float(mean / std * np.sqrt(365.0)) if std > 0 else 0.0
    sortino = float(mean / down * np.sqrt(365.0)) if down and down > 0 else 0.0
    mdd = float(dd.min())
    calmar = float(ann_ret / abs(mdd)) if mdd < 0 else 0.0
    return {
        "label": label, "n_days": int(len(s)), "ann_return": ann_ret, "sharpe": sharpe,
        "sortino": sortino, "calmar": calmar, "max_drawdown": mdd,
        "total_return": float(eq.iloc[-1] - 1.0), "vol": float(std * np.sqrt(365.0)),
    }


def evaluate(weights: pd.DataFrame, open_px: pd.DataFrame, fee: float = FEE,
             funding: pd.DataFrame | None = None) -> dict:
    """返回 train/valid 指标与 EP004 风格 loss（日频、sqrt(365) 年化）。"""
    sim = simulate(weights, open_px, fee=fee, funding=funding)
    daily = sim["daily"]
    tr = seg_metrics(daily, TRAIN_START, VALID_START, "train")
    va = seg_metrics(daily, VALID_START, VALID_END, "valid")
    gap = max(0.0, tr["sharpe"] - va["sharpe"])
    loss = -(va["sharpe"] - 0.5 * gap)
    # 年化双边换手（每天 |Δw| 之和，年化）
    yr = (daily.index >= TRAIN_START) & (daily.index < VALID_END)
    turn_daily = sim["turnover"].groupby(sim["turnover"].index.floor("D")).sum().reindex(daily.index, fill_value=0.0)
    to_year = float(turn_daily[yr].mean() * 365.0)
    out = {"train": tr, "valid": va, "loss": loss, "turnover_per_year": to_year,
           "fee": fee, "sim": sim}
    return out


def fmt_res(r: dict, name: str = "") -> str:
    tr, va = r["train"], r["valid"]
    return (f"{name:>32s} | train Sh {tr['sharpe']:6.2f} AR {tr['ann_return']*100:7.1f}% MDD {tr['max_drawdown']*100:6.1f}% "
            f"| valid Sh {va['sharpe']:6.2f} AR {va['ann_return']*100:7.1f}% MDD {va['max_drawdown']*100:6.1f}% "
            f"| loss {r['loss']:6.2f} TO/yr {r['turnover_per_year']:5.1f}")


def hf_to_dates(frame: pd.DataFrame, tf: str) -> pd.DataFrame:
    """把 4h/1d 面板下采样到日频（取每日最后一行）。"""
    return frame.groupby(frame.index.floor("D")).last()
