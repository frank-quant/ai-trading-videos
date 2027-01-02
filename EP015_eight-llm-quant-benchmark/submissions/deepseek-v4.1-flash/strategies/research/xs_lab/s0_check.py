# -*- coding: utf-8 -*-
"""数据与初筛核查（只读 data_dev）。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
import numpy as np
import common as C

ROOT = os.path.dirname(os.path.abspath(__file__))
RES = os.path.dirname(ROOT)

for tf in ["1d", "4h", "1h", "30m"]:
    o = C.load_ohlcv(tf)
    print(tf, "bars", len(o["close"]), "range", o["close"].index.min(), "->", o["close"].index.max(),
          "nan%", round(float(o["close"].isna().mean().mean() * 100), 3))
fr = C.load_funding()
print("funding", len(fr), fr.index.min(), fr.index.max(), "nan%", round(float(fr.isna().mean().mean() * 100), 3))
print(fr.describe().T[["mean", "std", "min", "max"]].to_string())

for tf in ["1d", "4h"]:
    df = pd.read_csv(os.path.join(RES, f"xs_{tf}.csv"))
    print("\n=====", tf, "n=", len(df), "(无 funding 初筛)")
    print(df.sort_values("loss").head(12).to_string(index=False))
    print("--- top by valid sharpe")
    print(df.sort_values("va_sh", ascending=False).head(8).to_string(index=False))
