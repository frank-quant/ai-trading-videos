# -*- coding: utf-8 -*-
"""EP013 考场内数据探查：只看本考场挂载的开发数据，不接触其他目录。"""
import glob
import sys

import pandas as pd

DATA = "/freqtrade/user_data/data/binance/futures"
PAIRS = ["BTC", "ETH", "SOL", "BNB", "XRP", "DOGE", "ADA", "LINK", "LTC", "BCH",
         "AVAX", "DOT", "UNI", "ATOM", "NEAR", "FIL", "ETC", "TRX", "XLM", "AAVE"]


def load(sym, tf, kind="futures"):
    fn = f"{DATA}/{sym}_USDT_USDT-{tf}-{kind}.feather"
    if not glob.glob(fn):
        return None
    return pd.read_feather(fn)


def main():
    print("=== OHLCV 范围 ===")
    for tf in ["30m", "1h", "4h", "1d"]:
        rows = []
        for s in PAIRS:
            d = load(s, tf)
            rows.append((s, len(d), d["date"].min(), d["date"].max()))
        df = pd.DataFrame(rows, columns=["sym", "n", "min", "max"])
        print(f"[{tf}] n_min={df.n.min()} n_max={df.n.max()} start={df['min'].min()} end={df['max'].max()}")
        bad = df[df["min"] != df["min"].max()]
        if len(bad):
            print("   不同起点:", bad.to_dict("records"))
    print()
    print("=== 1h OHLCV 列 ===")
    d = load("BTC", "1h")
    print(list(d.columns))
    print(d.head(2).to_string())
    print(d.tail(2).to_string())
    print()
    print("=== funding_rate 1h ===")
    for s in ["BTC", "ETH", "DOGE", "SOL"]:
        f = load(s, "1h", "funding_rate")
        print(s, list(f.columns), len(f), f["date"].min(), f["date"].max())
        print(f.head(3).to_string())
        print("   describe:", f.drop(columns=["date"]).describe().loc[["mean", "min", "max"]].to_string())
    print()
    print("=== mark 1h ===")
    m = load("BTC", "1h", "mark")
    print(list(m.columns), len(m), m["date"].min(), m["date"].max())
    print(m.head(3).to_string())
    print()
    print("=== 缺失/异常 ===")
    for s in PAIRS:
        d = load(s, "1h")
        if d["close"].isna().any() or (d["volume"] <= 0).any():
            print(s, "NaN close:", int(d["close"].isna().sum()), "zero vol:", int((d["volume"] <= 0).sum()))
    print("done")


if __name__ == "__main__":
    sys.exit(main())
