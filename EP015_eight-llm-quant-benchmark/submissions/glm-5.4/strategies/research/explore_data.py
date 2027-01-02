"""数据探索：各币对各周期时间范围、行数、缺失；funding/mark 格式。只读开发数据。"""
import sys, glob, os
import pandas as pd
import numpy as np
dd = sys.argv[1]
pairs = "BTC ETH SOL BNB XRP DOGE ADA LINK LTC BCH AVAX DOT UNI ATOM NEAR FIL ETC TRX XLM AAVE".split()
def fn(p, tf, kind):
    return f"{dd}/binance/futures/{p}_USDT_USDT-{tf}-{kind}.feather"
print("=== futures OHLCV ===")
for tf in ["1d", "4h", "1h", "30m"]:
    rows = []
    for p in pairs:
        d = pd.read_feather(fn(p, tf, "futures"))
        rows.append((p, len(d), str(d.date.iloc[0])[:16], str(d.date.iloc[-1])[:16], int(d.isna().sum().sum())))
    df = pd.DataFrame(rows, columns=["pair", "n", "start", "end", "na"])
    print(f"--- {tf} ---"); print(df.to_string(index=False))
print("=== funding (1h) ===")
rows = []
for p in pairs:
    d = pd.read_feather(fn(p, "1h", "funding_rate"))
    rows.append((p, len(d), str(d.date.iloc[0])[:16], str(d.date.iloc[-1])[:16], list(d.columns), float(d.open.mean()) if "open" in d else np.nan))
print(pd.DataFrame(rows, columns=["pair", "n", "start", "end", "cols", "mean_open"]).to_string(index=False))
print("=== mark (1h) ===")
d = pd.read_feather(fn("BTC", "1h", "mark"))
print(list(d.columns), len(d), d.date.iloc[0], d.date.iloc[-1]); print(d.head(3).to_string())
print("=== funding sample ===")
d = pd.read_feather(fn("BTC", "1h", "funding_rate")); print(d.head(10).to_string()); print(d.describe().to_string())
print("=== futures 1d sample ===")
d = pd.read_feather(fn("BTC", "1d", "futures")); print(d.head(3).to_string()); print(d.tail(3).to_string())
