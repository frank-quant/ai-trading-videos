# -*- coding: utf-8 -*-
"""横截面动量/反转初筛（1d 与 4h）。"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
import pandas as pd
import common as C

def run_xs(close, open_px, L, skip=0, n_long=4, n_short=4, vol_adj=False, vol_win=20):
    mom = close.shift(skip) / close.shift(L) - 1.0
    if vol_adj:
        r = close.pct_change()
        vol = r.rolling(vol_win).std()
        score = mom / vol
    else:
        score = mom
    rank = C.xs_rank(score)
    w = C.weights_from_rank(rank, n_long, n_short, gross=1.0)
    return w

def main():
    for tf in ["1d", "4h"]:
        o = C.load_ohlcv(tf)
        close, open_px = o["close"], o["open"]
        per = 1 if tf == "1d" else 6  # bars per day
        rows = []
        for Ldays in [2, 3, 5, 7, 10, 14, 20, 30, 45, 60, 90]:
            L = max(1, Ldays * per)
            for skipdays in [0, 1]:
                if skipdays * per >= L:
                    continue
                for vol_adj in [False, True]:
                    for n in [2, 3, 4, 5]:
                        w = run_xs(close, open_px, L, skip=skipdays * per, n_long=n, n_short=n, vol_adj=vol_adj, vol_win=20 * per)
                        r = C.evaluate(w, open_px)
                        rows.append({"Ldays": Ldays, "skip": skipdays, "vol_adj": vol_adj, "n": n,
                                     "tr_sh": r["train"]["sharpe"], "va_sh": r["valid"]["sharpe"],
                                     "loss": r["loss"], "tr_ar": r["train"]["ann_return"],
                                     "va_ar": r["valid"]["ann_return"], "va_mdd": r["valid"]["max_drawdown"],
                                     "tr_mdd": r["train"]["max_drawdown"], "to": r["turnover_per_year"]})
        df = pd.DataFrame(rows).sort_values("loss")
        print(f"\n===== {tf} XS momentum/reversal top 25 by loss =====")
        print(df.head(25).to_string(index=False))
        print(f"\n===== {tf} top 12 by valid sharpe =====")
        print(df.sort_values("va_sh", ascending=False).head(12).to_string(index=False))
        df.to_csv(os.path.join(os.path.dirname(__file__), f"xs_{tf}.csv"), index=False)

if __name__ == "__main__":
    main()
