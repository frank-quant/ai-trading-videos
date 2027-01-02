# -*- coding: utf-8 -*-
"""查看 s4_grid 的参数平台与各因子最好结果。"""
import os
import sys
import numpy as np
import pandas as pd

LAB = os.path.dirname(os.path.abspath(__file__))
pd.set_option("display.width", 300)
pd.set_option("display.max_columns", 100)

keys = sys.argv[1:] if len(sys.argv) > 1 else [
    "comp_resid14_carry7_r", "comp_momv20_carry7_r", "resid_L14_s3_b60_va0",
    "momatr_L14_s3_a14", "momv_L5_s1_v60", "mom_L20_s3",
]
for tf in ["1d", "4h"]:
    df = pd.read_csv(os.path.join(LAB, f"s4_grid_{tf}.csv"))
    print(f"\n================ {tf} ================")
    for key in keys:
        sub = df[df["factor"] == key]
        if len(sub) == 0:
            continue
        print(f"\n--- {key} (train Sharpe | valid Sharpe), cols k=1..28 ---")
        for metric in ["tr_sh", "va_sh"]:
            p = sub.pivot_table(index="n", columns="k", values=metric)
            print(metric)
            print(p.round(2).to_string())
        # 参数邻域稳健度：每行 k 与 n 的排名
        print("best by robust:", sub.sort_values("robust", ascending=False).head(3)[["n", "k", "tr_sh", "va_sh", "to", "pos_year"]].round(2).to_dict("records"))
