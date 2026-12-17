# -*- coding: utf-8 -*-
"""研究用公共函数：只读取开发期数据（< 2025-06-30 UTC），日频夏普口径与 EP004ValidLoss 一致。"""
import glob, os
import numpy as np
import pandas as pd

DATA = r"D:\freqtrade_demo\EP013_env\data_dev\binance\futures"
PAIRS = "BTC ETH SOL BNB XRP DOGE ADA LINK LTC BCH AVAX DOT UNI ATOM NEAR FIL ETC TRX XLM AAVE".split()
TRAIN_START = pd.Timestamp("2021-01-01", tz="UTC")
VALID_START = pd.Timestamp("2024-07-01", tz="UTC")
VALID_END = pd.Timestamp("2025-06-30", tz="UTC")
FEE = 0.0006
CAP = 10000.0


def load(tf="1d", kind="futures"):
    """返回 dict(col -> DataFrame[date x pair])，严格裁剪到开发边界内。"""
    out = {}
    for p in PAIRS:
        f = os.path.join(DATA, f"{p}_USDT_USDT-{tf}-{kind}.feather")
        d = pd.read_feather(f)
        d = d[(d["date"] >= TRAIN_START) & (d["date"] < VALID_END)].set_index("date")
        out[p] = d
    panel = {c: pd.DataFrame({p: out[p][c] for p in PAIRS}).sort_index() for c in ["open", "high", "low", "close", "volume"]}
    return panel


def load_funding():
    out = {}
    for p in PAIRS:
        d = pd.read_feather(os.path.join(DATA, f"{p}_USDT_USDT-1h-funding_rate.feather"))
        d = d[(d["date"] >= TRAIN_START) & (d["date"] < VALID_END)].set_index("date")
        out[p] = d["open"]
    return pd.DataFrame(out).sort_index()


def sharpe_daily(daily: pd.Series, start, end):
    idx = pd.date_range(start, end, freq="D", tz="UTC")
    daily = daily.reindex(idx, fill_value=0.0)
    sd = daily.std()
    if len(daily) < 30 or sd == 0:
        return 0.0
    return float(daily.mean() / sd * np.sqrt(365.0))


def simulate(pos: pd.DataFrame, close: pd.DataFrame, open_: pd.DataFrame, notional_frac=0.05, fee=FEE):
    """pos: 目标仓位(-1/0/+1 或分数)，在 t 根收盘决定，t+1 开盘成交，按 t+1 开盘到 t+2 开盘... 简化：
    用 open[t+1] 成交，持仓收益用 open 到 open 计算（与 freqtrade 下一根开盘成交一致）。
    每个仓位名义 = notional_frac * CAP（不复利）。返回每日 PnL(USDT) 序列(按 UTC 日汇总)、换手统计。"""
    pos = pos.shift(1).fillna(0.0)                     # t 收盘决策 → t+1 开盘持有
    o = open_
    ret = o.shift(-1) / o - 1.0                        # 从 t 开盘持到 t+1 开盘
    pnl = (pos * ret).fillna(0.0) * notional_frac * CAP
    dpos = pos.diff().abs().fillna(pos.abs())
    cost = dpos * notional_frac * CAP * fee
    pnl_total = (pnl - cost).sum(axis=1)
    # 按日汇总（4h/1h 数据时按 UTC 日 floor）
    daily = pnl_total.groupby(pnl_total.index.floor("D")).sum()
    n_changes = float(dpos.sum().sum())
    return daily, n_changes


def report(name, daily, n_changes, n_bars_per_day=1):
    ts = sharpe_daily(daily, TRAIN_START, VALID_START - pd.Timedelta(days=1))
    vs = sharpe_daily(daily, VALID_START, VALID_END - pd.Timedelta(days=1))
    tr = daily[(daily.index >= TRAIN_START) & (daily.index < VALID_START)].sum() / CAP / 3.5
    vr = daily[(daily.index >= VALID_START)].sum() / CAP
    loss = -(vs - 0.5 * max(0, ts - vs))
    print(f"{name:55s} trainSR={ts:6.2f} validSR={vs:6.2f} loss={loss:6.2f} trainAnnRet={tr:6.2f} validRet={vr:6.2f} posChanges={n_changes:8.0f}")
    return ts, vs, loss
