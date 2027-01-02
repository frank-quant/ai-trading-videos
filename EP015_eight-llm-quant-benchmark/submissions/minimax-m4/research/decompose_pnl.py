# -*- coding: utf-8 -*-
"""EP013 考场内：收益来源拆解（价格 / 手续费 / 资金费），用于设计说明与自评。"""
from __future__ import annotations

import glob
import json
import os
import sys
import zipfile

import pandas as pd

VALID_START = pd.Timestamp("2024-07-01", tz="UTC")
VALID_END = pd.Timestamp("2025-06-30", tz="UTC")


def load(path):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        tr = [n for n in names if n.endswith(".json") and "config" not in n][0]
        raw = json.loads(z.read(tr))
    for v in raw.get("strategy", {}).values():
        return pd.DataFrame(v["trades"])


def fee_amount(seg):
    tot = 0.0
    for _, r in seg.iterrows():
        orders = r.get("orders")
        if isinstance(orders, str):
            orders = json.loads(orders)
        if not orders:
            continue
        rate = float(r.get("fee_open", 0.0))
        for o in orders:
            tot += float(o.get("cost", 0.0)) * rate
    return tot


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else sorted(
        glob.glob("/freqtrade/user_data/backtest_results/backtest-result-*.zip"),
        key=os.path.getmtime)[-1]
    df = load(path)
    print("文件:", os.path.basename(path))
    df["close_date"] = pd.to_datetime(df["close_date"], utc=True)
    for name, seg in (("TRAIN", df[df["close_date"] < VALID_START]),
                      ("VALID", df[(df["close_date"] >= VALID_START) & (df["close_date"] < VALID_END)]),
                      ("ALL", df)):
        if len(seg) == 0:
            continue
        net = seg["profit_abs"].sum()
        fee = fee_amount(seg)
        fund = seg["funding_fees"].sum()
        gross = net + fee - fund
        print(f"\n--- {name} (n={len(seg)}) ---")
        print(f"  净收益      = {net:+10.1f}")
        print(f"  价格毛收益  = {gross:+10.1f}  ({gross/net*100 if net else 0:+.1f}% of net)")
        print(f"  手续费      = {-fee:+10.1f}")
        print(f"  资金费净收入= {fund:+10.1f}")
        for side, sub in seg.groupby("is_short"):
            f = sub["funding_fees"].sum()
            n_ = sub["profit_abs"].sum()
            print(f"    {'空' if side else '多'}头: 净={n_:+9.1f} 资金费={f:+9.1f} 笔数={len(sub)}")


if __name__ == "__main__":
    main()
