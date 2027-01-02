# -*- coding: utf-8 -*-
"""决赛选手逐年一致性：按平仓日归集 profit_abs，逐年收益/日夏普/笔数/多空。"""
import glob
import json

import numpy as np
import pandas as pd

CAP = 10000.0
for fp in sorted(glob.glob(r"analysis\finalist_r*_ep*.json")):
    obj = json.load(open(fp, encoding="utf-8"))
    trades = pd.DataFrame(obj["trades"])
    trades = trades[~trades["is_open"].astype(bool)]
    cd = pd.to_datetime(trades["close_date"], utc=True)
    trades["year"] = cd.dt.year
    trades["day"] = cd.dt.floor("D")
    print(f"\n=== r{obj['round']} ep{obj['epoch']} params={obj['params']}")
    rows = []
    for y, g in trades.groupby("year"):
        daily = g.groupby("day")["profit_abs"].sum() / CAP
        idx = pd.date_range(g["day"].min(), g["day"].max(), freq="D", tz="UTC")
        daily = daily.reindex(idx, fill_value=0.0)
        sd = daily.std()
        sharpe = daily.mean() / sd * np.sqrt(365) if sd > 0 else 0.0
        eq = CAP + (daily * CAP).cumsum()
        mdd = (eq / eq.cummax() - 1).min()
        rows.append({
            "year": int(y), "n": len(g),
            "long": int((~g["is_short"].astype(bool)).sum()),
            "short": int(g["is_short"].astype(bool).sum()),
            "profit_abs": round(float(g["profit_abs"].sum()), 1),
            "daily_sharpe": round(float(sharpe), 2),
            "mdd": round(float(mdd), 3),
        })
    print(pd.DataFrame(rows).to_string(index=False))
    neg_years = [r["year"] for r in rows if r["profit_abs"] < 0]
    print(f"亏损年份: {neg_years if neg_years else '无'}")
