# -*- coding: utf-8 -*-
"""查看 TSMOM 网格中候选的邻域。"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T

pd.set_option("display.width", 320)
df = pd.read_csv(os.path.join(T.RESULT_DIR, "exp2_tsmom_grid.csv"))
cols = ["tf", "N", "skip", "rule", "side", "sizing", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar",
        "tr_mdd", "va_mdd", "to_year", "n_tr", "n_va",
        "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]


def show(title, d, sort="loss", n=30):
    print(f"\n===== {title} =====")
    print(d.sort_values(sort).head(n)[cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"))


d1 = df[df["tf"] == "1d"]
show("1d weekly net eq, N in 20..60", d1[(d1["rule"] == "weekly") & (d1["side"] == "net") & (d1["sizing"] == "eq") & d1["N"].between(20, 60)], n=60)
show("1d weekly net eq all N/skip", d1[(d1["rule"] == "weekly") & (d1["side"] == "net") & (d1["sizing"] == "eq")], n=60)
show("1d weekly eqside eq all N/skip", d1[(d1["rule"] == "weekly") & (d1["side"] == "eqside") & (d1["sizing"] == "eq")], n=60)
show("1d daily net eq all N/skip", d1[(d1["rule"] == "daily") & (d1["side"] == "net") & (d1["sizing"] == "eq")], n=60)
d4 = df[df["tf"] == "4h"]
show("4h bar net eq N=40..100", d4[(d4["rule"] == "bar") & (d4["side"] == "net") & (d4["sizing"] == "eq")], n=40)
show("4h daily net eq N=40..120", d4[(d4["rule"] == "daily") & (d4["side"] == "net") & (d4["sizing"] == "eq")], n=40)

# count configs meeting min-trade thresholds (proxy n_tr>=30, n_va>=50)
ok = df[(df["n_tr"] >= 30) & (df["n_va"] >= 50)]
print("\nconfigs total:", len(df), " with n_tr>=30 & n_va>=50 proxy:", len(ok))
print("1d weekly net eq N=30 skip=5 rows:")
print(df[(df["tf"] == "1d") & (df["N"] == 30) & (df["skip"] == 5) & (df["rule"] == "weekly")][cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
