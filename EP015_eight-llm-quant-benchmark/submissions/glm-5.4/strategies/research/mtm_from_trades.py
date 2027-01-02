# -*- coding: utf-8 -*-
"""用 Freqtrade 成交记录重建逐日盯市(MTM) PnL，与“按平仓日归集”的已实现 PnL 对比，
判断已实现夏普与盯市夏普的差距来自口径还是仓位。只读开发数据。
用法: python -I mtm_from_trades.py <data_dev_dir> <backtest.zip>
"""
import io
import json
import sys
import zipfile

import numpy as np
import pandas as pd

DD, ZP = sys.argv[1], sys.argv[2]
CAP = 10000.0
TRAIN_END = pd.Timestamp("2024-07-01", tz="UTC")
VALID_END = pd.Timestamp("2025-06-30", tz="UTC")
START = pd.Timestamp("2021-01-01", tz="UTC")

z = zipfile.ZipFile(ZP)
name = [n for n in z.namelist() if n.endswith(".json") and "config" not in n and "meta" not in n][0]
trades = pd.DataFrame(list(json.loads(z.read(name))["strategy"].values())[0]["trades"])
trades = trades[~trades["is_open"].astype(bool)].copy()
for c in ("open_date", "close_date"):
    trades[c] = pd.to_datetime(trades[c], utc=True)

pairs = trades["pair"].unique()
close = {}
for p in pairs:
    d = pd.read_feather(f"{DD}/binance/futures/{p.replace('/', '_').replace(':', '_')}-1d-futures.feather")
    close[p] = d.set_index("date")["close"]
close = pd.DataFrame(close)

idx = pd.date_range(START, VALID_END - pd.Timedelta(days=1), freq="D", tz="UTC")
mtm = pd.Series(0.0, index=idx)
fund = pd.Series(0.0, index=idx)
for _, t in trades.iterrows():
    c = close[t["pair"]]
    o, cl = t["open_date"], t["close_date"]
    # 持仓期间的每日收盘（open_date 当日开盘建仓，close_date 当日开盘平仓）
    days = idx[(idx > o) & (idx < cl)] if cl > o else idx[:0]
    if len(days):
        prev = c.reindex(days - pd.Timedelta(days=1)).to_numpy()
        cur = c.reindex(days).to_numpy()
        pnl = (cur - prev) * t["amount"] * (-1 if t["is_short"] else 1)
        mtm.loc[days] += pnl
    # 建仓日：open→close ；平仓日：前收盘→open
    d0 = o.normalize()
    if d0 in idx:
        mtm.loc[d0] += (c.reindex([d0]).to_numpy()[0] - t["open_rate"]) * t["amount"] * (-1 if t["is_short"] else 1)
    d1 = cl.normalize()
    if d1 in idx and d1 != d0:
        prev = c.reindex([d1 - pd.Timedelta(days=1)]).to_numpy()[0]
        mtm.loc[d1] += (t["open_rate"] * 0 + (t["close_rate"] - prev)) * t["amount"] * (-1 if t["is_short"] else 1)
    # 资金费按持仓天数均摊
    n = max((cl - o).days, 1)
    days_held = idx[(idx >= o.normalize()) & (idx <= cl.normalize())]
    if len(days_held):
        fund.loc[days_held] += t["funding_fees"] / len(days_held)
    # 手续费：开仓日扣开仓费，平仓日扣平仓费
    fee_open = t["amount"] * t["open_rate"] * t["fee_open"]
    fee_close = t["amount"] * t["close_rate"] * t["fee_close"]
    if d0 in idx:
        mtm.loc[d0] -= fee_open
    if d1 in idx:
        mtm.loc[d1] -= fee_close


def sharpe(s, a, b):
    seg = s[(s.index >= a) & (s.index < b)] / CAP
    return seg.mean() / seg.std() * np.sqrt(365)


realized = pd.Series(0.0, index=idx)
r = trades.groupby(trades["close_date"].dt.floor("D"))["profit_abs"].sum()
realized.loc[r.index] = r.to_numpy()
for nm, a, b in (("TRAIN", START, TRAIN_END), ("VALID", TRAIN_END, VALID_END), ("ALL", START, VALID_END)):
    print(f"{nm}: MTM sharpe={sharpe(mtm + fund, a, b):.3f}  已实现(平仓日) sharpe={sharpe(realized, a, b):.3f}  "
          f"MTM日均值={mtm[(mtm.index>=a)&(mtm.index<b)].mean():.2f} 已实现日均={realized[(realized.index>=a)&(realized.index<b)].mean():.2f}")
print(f"MTM 总和={mtm.sum()+fund.sum():.1f}  已实现总和={realized.sum():.1f}  (差额应≈0)")
