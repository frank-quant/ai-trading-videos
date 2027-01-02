# -*- coding: utf-8 -*-
"""EP013 考场内：把多个回测结果文件汇总成一张对比表（全期口径 + 分段）。"""
from __future__ import annotations

import glob
import json
import os
import sys
import zipfile

import numpy as np
import pandas as pd

TRAIN_START = pd.Timestamp("2021-01-01", tz="UTC")
VALID_START = pd.Timestamp("2024-07-01", tz="UTC")
VALID_END = pd.Timestamp("2025-06-30", tz="UTC")
CAP = 10000.0


def load(path):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        tr = [n for n in names if n.endswith(".json") and "config" not in n][0]
        raw = json.loads(z.read(tr))
    for v in raw.get("strategy", {}).values():
        return pd.DataFrame(v["trades"])


def daily(df, start, end):
    pnl = pd.to_numeric(df["profit_abs"], errors="coerce").fillna(0.0)
    day = pd.to_datetime(df["close_date"], utc=True).dt.floor("D")
    return (pnl.groupby(day).sum() / CAP).reindex(pd.date_range(start, end, freq="D", tz="UTC"),
                                                  fill_value=0.0)


def sharpe(d):
    sd = d.std()
    return float(d.mean() / sd * np.sqrt(365)) if len(d) >= 30 and sd > 0 else np.nan


def mdd(d):
    c = (1 + d).cumprod()
    return float((c / c.cummax() - 1).min())


def main():
    paths = sys.argv[1:] or sorted(
        glob.glob("/freqtrade/user_data/research/bt_tests/*.zip"), key=os.path.getmtime)
    rows = []
    for p in paths:
        df = load(p)
        df["close_date"] = pd.to_datetime(df["close_date"], utc=True)
        cd = df["close_date"]
        tr = df[cd < VALID_START]
        va = df[(cd >= VALID_START) & (cd < VALID_END)]
        d_all = daily(df, TRAIN_START, VALID_END)
        d_tr = daily(tr, TRAIN_START, VALID_START)
        d_va = daily(va, VALID_START, VALID_END)
        rows.append({
            "file": os.path.basename(p)[-28:],
            "trades": len(df),
            "train_sh": sharpe(d_tr),
            "valid_sh": sharpe(d_va),
            "loss": -sharpe(d_va) + 0.5 * max(0.0, sharpe(d_tr) - sharpe(d_va)),
            "full_sh": sharpe(d_all),
            "full_ann": float(d_all.mean() * 365),
            "full_mdd": mdd(d_all),
            "full_calmar": float(d_all.mean() * 365 / abs(mdd(d_all))) if mdd(d_all) else np.nan,
            "sum_sh": sharpe(d_tr) + sharpe(d_va),
        })
    out = pd.DataFrame(rows)
    print(out.to_string(index=False, float_format=lambda x: f"{x:.4f}"))


if __name__ == "__main__":
    main()
