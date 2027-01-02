# -*- coding: utf-8 -*-
"""EP013 考场内：已有回测结果的分年/分季度稳健性分析（用于自评，不占搜索预算）。"""
from __future__ import annotations

import glob
import json
import os
import sys
import zipfile

import numpy as np
import pandas as pd

TRAIN_START = pd.Timestamp("2021-01-01", tz="UTC")
VALID_END = pd.Timestamp("2025-06-30", tz="UTC")
CAP = 10000.0


def load(path):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        tr = [n for n in names if n.endswith(".json") and "config" not in n][0]
        raw = json.loads(z.read(tr))
    for v in raw.get("strategy", {}).values():
        return pd.DataFrame(v["trades"])


def sharpe(d):
    sd = d.std()
    return float(d.mean() / sd * np.sqrt(365)) if len(d) >= 20 and sd > 0 else np.nan


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else sorted(
        glob.glob("/freqtrade/user_data/backtest_results/backtest-result-*.zip"),
        key=os.path.getmtime)[-1]
    df = load(path)
    print("文件:", os.path.basename(path))
    df["close_date"] = pd.to_datetime(df["close_date"], utc=True)
    df["day"] = df["close_date"].dt.floor("D")
    daily = df.groupby("day")["profit_abs"].sum() / CAP
    daily = daily.reindex(pd.date_range(TRAIN_START, VALID_END, freq="D", tz="UTC"), fill_value=0.0)

    print("\n=== 分年（日收益口径）===")
    for y, g in daily.groupby(daily.index.year):
        print(f"  {y}: 交易日={int((g != 0).sum()):4d} 年化={g.mean()*365:+.3f} "
              f"波动={g.std()*np.sqrt(365):.3f} sharpe={sharpe(g):+.2f} 累计={((1+g).prod()-1):+.3f}")

    print("\n=== 分季度 ===")
    q = daily.groupby(daily.index.to_period("Q"))
    rows = []
    for k, g in q:
        rows.append((str(k), int((g != 0).sum()), g.mean() * 365, g.std() * np.sqrt(365),
                     sharpe(g), float((1 + g).prod() - 1)))
    qdf = pd.DataFrame(rows, columns=["季度", "交易日", "年化", "波动", "sharpe", "季度收益"])
    print(qdf.to_string(index=False, float_format=lambda x: f"{x:+.3f}"))
    neg = (qdf["季度收益"] < 0).sum()
    print(f"\n亏损季度数: {neg} / {len(qdf)}")
    print(f"最差季度: {qdf.loc[qdf['季度收益'].idxmin(), '季度']} "
          f"({qdf['季度收益'].min():+.3f})")

    print("\n=== 滚动 180 天夏普 ===")
    r = daily.rolling(180).mean() / daily.rolling(180).std() * np.sqrt(365)
    r = r.dropna()
    print(f"  最小={r.min():+.2f} @ {r.idxmin().date()}  最大={r.max():+.2f} @ {r.idxmax().date()}")
    print(f"  <0 的比例={float((r < 0).mean()):.3f}  <0.5 的比例={float((r < 0.5).mean()):.3f}")

    print("\n=== 多空分腿（按年）===")
    df["year"] = df["close_date"].dt.year
    piv = df.pivot_table(index="year", columns="is_short", values="profit_abs",
                         aggfunc=["count", "sum"])
    print(piv.to_string(float_format=lambda x: f"{x:+.1f}"))


if __name__ == "__main__":
    main()
