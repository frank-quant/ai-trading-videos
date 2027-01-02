# -*- coding: utf-8 -*-
"""Stage 3a：候选因子的 n × 调仓周期网格（等权、gross=1、多空各50%、phase=2%k）。

因子在信号 bar 收盘确定，下一 bar 开盘执行；每周/双周/四周调仓日锚定周一 00:00 UTC
（4h：周日20:00信号；1d：周日bar信号）。含 fee 与 funding。
"""
import os
import sys
import time
import numpy as np
import pandas as pd

LAB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LAB)
import xslib as X
import factors as F

pd.set_option("display.width", 300)
pd.set_option("display.max_columns", 100)

NS = [2, 3, 4, 5, 6, 7]
KS = [1, 2, 3, 5, 7, 10, 14, 21, 28]
SUBS = ["2021", "2022", "2023", "2024H1", "2024H2", "2025H1"]


def add_scores(df):
    df["pos_year"] = sum((df[f"sh_{p}"] > 0).astype(int) for p in SUBS)
    df["min_tv"] = df[["tr_sh", "va_sh"]].min(axis=1)
    df["robust"] = df["min_tv"] + 0.1 * df["pos_year"]
    return df


def main():
    t0 = time.time()
    for tf in ["1d", "4h"]:
        rows = []
        for key in F.GRID_KEYS:
            fam = F.FACTOR_META[key][0]
            score = F.get_factor(tf, key)
            rk = X.cs_rank(score)
            for n in NS:
                tgt = X.target_weights(rk, n, n, gross=1.0, long_share=0.5, weighting="equal")
                for k in KS:
                    mask = X.schedule_mask(tgt.index, tf, k, phase=2 % k)
                    w = X.apply_schedule(tgt, mask)
                    res = X.evaluate(w, tf, funding_on=True, entry_lag=1)
                    row = X.flatten(res, f"{tf}_{key}_n{n}_d{k}")
                    row.update({"tf": tf, "factor": key, "family": fam, "n": n, "k": k, "phase": 2 % k})
                    rows.append(row)
            print(f"[{tf}] {key} done, configs={len(rows)}, elapsed {time.time()-t0:.0f}s", flush=True)
        df = add_scores(pd.DataFrame(rows))
        df.to_csv(os.path.join(LAB, f"s4_grid_{tf}.csv"), index=False)
        cols = ["name", "family", "tr_sh", "va_sh", "loss", "to", "tr_mdd", "va_mdd",
                "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1",
                "L_sh_va", "S_sh_va", "pos_year"]
        print(f"\n===== {tf}: {len(df)} configs =====")
        print("--- top 25 by robust ---")
        print(df.sort_values("robust", ascending=False).head(25)[cols].round(2).to_string(index=False))
        print("--- top 15 by loss ---")
        print(df.sort_values("loss").head(15)[cols].round(2).to_string(index=False))
        print("--- best per factor by robust ---")
        bf = df.sort_values("robust", ascending=False).drop_duplicates("factor")
        print(bf[["factor", "n", "k", "tr_sh", "va_sh", "loss", "to", "sh_2021", "sh_2022", "sh_2023",
                  "sh_2024H1", "sh_2024H2", "sh_2025H1", "pos_year"]].round(2).to_string(index=False))
        print("elapsed", round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    main()
