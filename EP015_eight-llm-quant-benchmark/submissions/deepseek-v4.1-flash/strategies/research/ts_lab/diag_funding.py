# -*- coding: utf-8 -*-
"""诊断：funding 单位/重复、TSMOM 净值归因。"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T
import common as C

fr = C.load_funding()
print("funding raw shape", fr.shape)
print(fr.describe().T[["mean", "std", "min", "50%", "max"]].to_string(float_format=lambda x: f"{x:.6f}"))
print("\nmean funding per event by year (bps, 1bp=0.0001):")
print((fr.mean(axis=1).groupby(fr.index.year).mean() * 1e4).to_string())
print("events per year:", fr.groupby(fr.index.year).size().to_dict())
print("any duplicate timestamps per symbol:")
for s in ["SOL", "BTC"]:
    tmp = fr[s].dropna()
    print(s, len(tmp), int(tmp.index.duplicated().sum()), tmp.index.min(), tmp.index.max())

# check SOL extra rows
raw = pd.read_feather(os.path.join(C.DATA_ROOT, "SOL_USDT_USDT-1h-funding_rate.feather"))
raw["date"] = pd.to_datetime(raw["date"], utc=True)
print("\nSOL raw funding rows:", len(raw), "first/last", raw["date"].min(), raw["date"].max())
print(raw.head(8).to_string())
print("steps before 2021-01-02:", raw.loc[raw["date"] < pd.Timestamp("2021-01-02", tz="UTC")].to_string())

for tf in ["1d", "4h"]:
    data = T.load(tf)
    f = data["funding"]
    print(f"\n{tf} funding_at_bars: mean per bar (all syms) {f.values.mean():.8f}; sum events/year: {f.sum(axis=1).groupby(f.index.year).sum().to_dict()}")
    print(f"  mean |funding cost| if gross 1 long: {f.mean(axis=1).mean()*365:.4f} /yr (if one event per day for 1d)")

# attribution for the suspicious config
data = T.load("1d")
close = data["close"]
score = T.ts_mom(close, 60, skip=0)
sig = T.sign_signal(score)
w = T.rebalance(T.equal_weights(sig, 1.0), "daily")
b = T.basic(w, data)
a = T.attribution(b, data)
print("\nN=60 daily eq:")
for k in ["tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to_year", "avg_gross", "avg_long", "avg_short", "avg_net"]:
    print(f"  {k}: {b[k]:.4f}")
for k in ["ann_long_price", "ann_short_price", "ann_long_funding", "ann_short_funding", "ann_long_fee", "ann_short_fee",
          "funding_drag_tr", "funding_drag_va", "fee_drag_tr", "fee_drag_va",
          "long_tr_sh", "short_tr_sh", "long_va_sh", "short_va_sh"]:
    print(f"  {k}: {a[k]:.4f}")

daily = b["_daily"]
print("\nmonthly net return of N=60 daily eq (%):")
m = daily.resample("ME").apply(lambda x: (1 + x).prod() - 1) * 100
print(m.round(2).to_string())
print("\nyearly AR/MDD/Sharpe:")
for name, s, e in T.SEGMENTS:
    sm = C.seg_metrics(daily, s, e)
    print(f"  {name:6s} sh={sm['sharpe']:6.2f} ar={sm['ann_return']*100:7.1f}% mdd={sm['max_drawdown']*100:7.1f}%")
