# -*- coding: utf-8 -*-
"""只读核查开发数据的时间边界与完整性（不修改任何数据）。"""
import glob
import json
import os

import pandas as pd

DATA = r"D:\freqtrade_demo\EP015_env\data_dev\binance\futures"
PAIRS = ("BTC ETH SOL BNB XRP DOGE ADA LINK LTC BCH AVAX DOT UNI ATOM NEAR FIL ETC TRX XLM AAVE").split()

rows = []
for s in PAIRS:
    for tf in ("30m", "1h", "4h", "1d"):
        fn = os.path.join(DATA, f"{s}_USDT_USDT-{tf}-futures.feather")
        d = pd.read_feather(fn)
        dates = pd.to_datetime(d["date"], utc=True)
        rows.append({
            "pair": f"{s}/USDT:USDT", "timeframe": tf, "n_rows": len(d),
            "start": str(dates.min()), "end_inclusive": str(dates.max()),
            "n_nan_close": int(d["close"].isna().sum()),
            "n_dup_dates": int(dates.duplicated().sum()),
            "monotonic": bool(dates.is_monotonic_increasing),
        })
    for kind in ("funding_rate", "mark"):
        fn = os.path.join(DATA, f"{s}_USDT_USDT-1h-{kind}.feather")
        d = pd.read_feather(fn)
        dates = pd.to_datetime(d["date"], utc=True)
        rows.append({
            "pair": f"{s}/USDT:USDT", "timeframe": f"1h-{kind}", "n_rows": len(d),
            "start": str(dates.min()), "end_inclusive": str(dates.max()),
            "n_nan_close": None, "n_dup_dates": int(dates.duplicated().sum()),
            "monotonic": bool(dates.is_monotonic_increasing),
        })

out = pd.DataFrame(rows)
print(out.to_string(index=False))
out.to_csv(os.path.join(os.path.dirname(__file__), "data_boundary_check.csv"), index=False)
print("\n列名示例(1d):", list(pd.read_feather(os.path.join(DATA, "BTC_USDT_USDT-1d-futures.feather")).columns))
print("列名示例(funding):", list(pd.read_feather(os.path.join(DATA, "BTC_USDT_USDT-1h-funding_rate.feather")).columns))
