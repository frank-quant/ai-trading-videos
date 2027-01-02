# -*- coding: utf-8 -*-
"""查看扫描结果：按 family 汇总、多空腿、train/valid 相关性。"""
import os
import sys
import numpy as np
import pandas as pd

LAB = os.path.dirname(os.path.abspath(__file__))
pd.set_option("display.width", 300)
pd.set_option("display.max_columns", 100)

tfs = sys.argv[1:] if len(sys.argv) > 1 else ["1d", "4h"]
for tf in tfs:
    p = os.path.join(LAB, f"s3_scan_{tf}.csv")
    if not os.path.exists(p):
        print("missing", p)
        continue
    df = pd.read_csv(p)
    print(f"\n================ {tf}: {len(df)} configs ================")
    for c in ["pos_year", "min_tv", "robust"]:
        if c not in df.columns:
            df[c] = 0
    cols = ["name", "family", "tr_sh", "va_sh", "loss", "to", "sh_2021", "sh_2022", "sh_2023",
            "sh_2024H1", "sh_2024H2", "sh_2025H1", "L_sh_va", "S_sh_va", "pos_year"]
    print("--- top 12 by robust ---")
    print(df.sort_values("robust", ascending=False).head(12)[cols].round(2).to_string(index=False))
    print("--- top 10 by loss ---")
    print(df.sort_values("loss").head(10)[cols].round(2).to_string(index=False))
    print("--- family best by robust ---")
    fam = df.sort_values("robust", ascending=False).drop_duplicates("family")
    print(fam[["family", "name", "tr_sh", "va_sh", "sh_2021", "sh_2022", "sh_2023", "sh_2024H1",
               "sh_2024H2", "sh_2025H1", "L_sh_tr", "L_sh_va", "S_sh_tr", "S_sh_va", "to"]].round(2).to_string(index=False))
    # 家族级：用每个 family 所有配置的中位数看整体信号方向
    print("--- family median (all configs) ---")
    fmed = df.groupby("family").agg(n=("tr_sh", "size"), tr=("tr_sh", "median"), va=("va_sh", "median"),
                                    L_va=("L_sh_va", "median"), S_va=("S_sh_va", "median"),
                                    pos=("pos_year", "mean")).round(2)
    print(fmed.sort_values("va", ascending=False).to_string())
    # train/valid 相关性（所有配置）
    print("corr(train,valid Sharpe) all:", round(df["tr_sh"].corr(df["va_sh"]), 3),
          "spearman:", round(df["tr_sh"].corr(df["va_sh"], method="spearman"), 3))
    # 按 train 选 top20 的 valid 中位数/均值
    top_tr = df.sort_values("tr_sh", ascending=False).head(20)
    print("top20-by-train -> valid median", round(top_tr["va_sh"].median(), 2), "mean", round(top_tr["va_sh"].mean(), 2),
          "min", round(top_tr["va_sh"].min(), 2))
    # 短腿有效性：哪些因子短腿（valid）为正且总 valid 较好
    sub = df[(df["S_sh_va"] > 0) & (df["va_sh"] > 0.8)].sort_values("robust", ascending=False).head(12)
    print("--- short-leg positive (valid>0.8, S_sh_va>0) top robust ---")
    print(sub[cols].round(2).to_string(index=False))
