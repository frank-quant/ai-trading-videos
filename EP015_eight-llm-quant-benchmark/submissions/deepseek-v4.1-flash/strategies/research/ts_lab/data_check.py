# -*- coding: utf-8 -*-
"""数据边界/完整性审计（只读开发数据）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import pandas as pd
import common as C

root = C.DATA_ROOT
print("DATA_ROOT:", root)
for tf in ["30m", "1h", "4h", "1d"]:
    rows = []
    for p, s in zip(C.PAIRS, C.SHORT):
        path = os.path.join(root, f"{p}-{tf}-futures.feather")
        if not os.path.exists(path):
            print("MISSING", path)
            continue
        d = pd.read_feather(path)
        d["date"] = pd.to_datetime(d["date"], utc=True)
        diffs = d["date"].diff().dropna()
        modal = diffs.mode().iloc[0]
        rows.append((s, len(d), d["date"].min(), d["date"].max(),
                     int((diffs != modal).sum()), float(d[["open", "high", "low", "close"]].isna().mean().mean())))
    df = pd.DataFrame(rows, columns=["sym", "n", "start", "end", "gap_irregular", "nan_frac"])
    print(f"\n== {tf} == n={df['n'].unique()} start={df['start'].min()}->{df['start'].max()} end={df['end'].min()}->{df['end'].max()}")
    print(df.to_string(index=False))

# funding / mark
for kind in ["funding_rate", "mark"]:
    rows = []
    for p, s in zip(C.PAIRS, C.SHORT):
        path = os.path.join(root, f"{p}-1h-{kind}.feather")
        if not os.path.exists(path):
            print("MISSING", path)
            continue
        d = pd.read_feather(path)
        d["date"] = pd.to_datetime(d["date"], utc=True)
        rows.append((s, len(d), d["date"].min(), d["date"].max(), d["date"].diff().mode().iloc[0]))
    df = pd.DataFrame(rows, columns=["sym", "n", "start", "end", "modal_step"])
    print(f"\n== 1h {kind} ==")
    print(df.to_string(index=False))

# tail of 1d / 4h latest dates
for tf in ["1d", "4h"]:
    o = C.load_ohlcv(tf)
    c = o["close"]
    print(f"\n{tf} panel {c.shape}, range {c.index.min()} .. {c.index.max()}, last 3 rows:")
    print(c.tail(3)[["BTC", "ETH", "SOL"]])
