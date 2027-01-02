# -*- coding: utf-8 -*-
"""EP013 考场内：提取每个试验的回测指标（回撤/交易数/总收益），辅助最终选参。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
from freqtrade.optimize.hyperopt_tools import HyperoptTools


def main():
    paths = [Path(p) for p in sys.argv[1:]]
    rows = []
    for p in paths:
        if not p.exists():
            continue
        for ep in HyperoptTools.load_filtered_results(p, {})[0]:
            m = ep.get("results_metrics") or {}
            rows.append({
                "src": p.name[-24:],
                "loss": ep.get("loss"),
                "params": ep.get("params_dict", {}),
                "keys": sorted(m.keys())[:6] if not rows else None,
                "max_dd": m.get("max_drawdown_account"),
                "profit_total": m.get("profit_total"),
                "trades": m.get("total_trades"),
                "sharpe": m.get("sharpe"),
                "sortino": m.get("sortino"),
                "calmar": m.get("calmar"),
            })
    df = pd.DataFrame(rows)
    if df.empty:
        print("无数据")
        return
    print("results_metrics 字段样例:", df["keys"].iloc[0])
    df = df.drop(columns=["keys"])
    print(f"试验数={len(df)}")
    print(df.nsmallest(10, "loss").to_string(index=False))


if __name__ == "__main__":
    main()
