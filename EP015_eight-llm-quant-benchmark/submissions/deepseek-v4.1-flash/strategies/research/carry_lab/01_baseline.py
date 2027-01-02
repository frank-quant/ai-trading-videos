# -*- coding: utf-8 -*-
"""基线：横截面动量（含/不含 funding、不同调仓周期）参数地图。"""
import os
import sys
import time
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L


def run_tf(tf: str):
    t0 = time.time()
    m = L.Market(tf)
    print(f"[{tf}] loaded {m.n} bars, {m.close.shape[1]} coins in {time.time()-t0:.1f}s; "
          f"funding H sum check vs F.shift: {np.nanmax(np.abs((m.F.shift(-1) - m.H).values)):.2e}")
    rows = []
    for Ldays in [5, 7, 10, 14, 20, 30, 45, 60, 90]:
        for skip in [0, 1]:
            if skip >= Ldays:
                continue
            for vol_adj in [False, True]:
                score = m.mom(Ldays, skip_days=skip, vol_adj=vol_adj, vol_days=20)
                for every in [1, 3, 5, 7, 10, 14]:
                    for n in [3, 4, 5]:
                        w = L.rebalance(score, every_days=every, n_long=n, n_short=n)
                        r = L.base_row(w, m, f"mom{Ldays}_sk{skip}_v{int(vol_adj)}_r{every}_n{n}",
                                       Ldays=Ldays, skip=skip, vol_adj=vol_adj,
                                       every=every, n=n, n_side=n)
                        rows.append(r)
    df = L.save_csv(rows, f"base_xs_mom_{tf}.csv")
    cols = ["tag", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to", "fee_drag"]
    print(f"\n===== [{tf}] baseline XS momentum: top 20 by EP004 loss =====")
    print(df.sort_values("loss")[cols].head(20).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print(f"\n===== [{tf}] top 15 by valid Sharpe =====")
    print(df.sort_values("va_sh", ascending=False)[cols].head(15).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    # 每 every 的最优（按 loss）与平均
    print(f"\n===== [{tf}] best per rebalance every (by loss) =====")
    g = df.sort_values("loss").groupby("every").head(1)
    g = g[["every"] + cols].sort_values("every")
    print(g.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    return df


if __name__ == "__main__":
    t0 = time.time()
    for tf in ["1d", "4h"]:
        run_tf(tf)
    print(f"\ntotal {time.time()-t0:.1f}s")
