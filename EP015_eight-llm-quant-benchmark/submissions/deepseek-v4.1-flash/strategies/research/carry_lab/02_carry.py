# -*- coding: utf-8 -*-
"""纯资金费率 carry 因子：横截面做多低费率 / 做空高费率，扫描窗口、调仓、持仓数、符号。"""
import os
import sys
import time
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L

COLS = ["tag", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to", "fee_drag",
        "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]


def run():
    m = L.Market("1d")
    rows = []
    t0 = time.time()

    # ---- A. 纯 carry：score = -funding(k)（做多低费率、做空高费率）----------
    for k in [1, 2, 3, 5, 7, 10, 14, 21, 30]:
        f = m.funding(k, "mean")
        for sign in ([1.0] if k not in (3, 7, 14) else [1.0, -1.0]):
            score = -sign * f          # sign=+1: 多低费率空高费率；-1: 反向
            if sign < 0:
                # 反向因子只跑较少网格
                every_list, n_list = [7, 14], [4, 5]
            else:
                every_list, n_list = [1, 3, 5, 7, 10, 14, 21, 28], [3, 4, 5, 6, 8, 10]
            for every in every_list:
                for n in n_list:
                    w = L.rebalance(score, every_days=every, n_long=n, n_short=n)
                    rows.append(L.base_row(w, m, f"carry_k{k}_s{int(sign)}_r{every}_n{n}",
                                           family="carry", k=k, sign=sign, every=every, n=n))
        print(f"carry k={k} done {time.time()-t0:.1f}s")

    # ---- B. carry 变体：变化率 / 极值 / 稳定性 ------------------------------
    variants = {}
    for k in [1, 3, 7, 14]:
        variants[f"fchange_1_{k}"] = -(m.funding(1, "mean") - m.funding(k, "mean"))
        variants[f"fchange_3_{k}"] = -(m.funding(3, "mean") - m.funding(k, "mean"))
    for k in [3, 7, 14]:
        variants[f"fmax_{k}"] = -m.funding(k, "max")
        variants[f"fmin_{k}"] = -m.funding(k, "min")
        variants[f"fstd_{k}"] = -m.funding(k, "std")
    for name, score in variants.items():
        for every in [3, 7, 14]:
            for n in [4, 5]:
                w = L.rebalance(score, every_days=every, n_long=n, n_short=n)
                rows.append(L.base_row(w, m, f"{name}_r{every}_n{n}", family="carry_var", every=every, n=n))

    # ---- C. 年化 funding 水平（绝对阈值）作为多空条件的过滤 -------------------
    for k in [7, 14]:
        f_ann = m.funding(k, "mean") * 3 * 365.0
        # 只在极端之间做多空：剔除最极端的 2 个（防止 squeeze），做多低费率，做空高费率
        for trim in [0, 1, 2]:
            for every in [7, 14]:
                for n in [4, 5]:
                    # 将最极端 trim 个置 NaN，使其不入选中
                    sc = -f_ann.copy()
                    if trim > 0:
                        hi = f_ann.rank(axis=1, pct=True)
                        sc = sc.mask((hi > 1 - trim / 20) | (hi <= trim / 20), np.nan)
                    w = L.rebalance(sc, every_days=every, n_long=n, n_short=n)
                    rows.append(L.base_row(w, m, f"carrytrim_k{k}_t{trim}_r{every}_n{n}",
                                           family="carry_trim", every=every, n=n, k=k, trim=trim))

    df = L.save_csv(rows, "carry_pure_1d.csv")
    print(f"\n===== [1d] pure carry: top 25 by EP004 loss =====")
    print(df.sort_values("loss")[COLS].head(25).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print(f"\n===== top 20 by train+valid 平均 Sharpe（稳健）=====")
    df["avg_sh"] = (df["tr_sh"] + df["va_sh"]) / 2
    df["min_sh"] = df[["tr_sh", "va_sh"]].min(axis=1)
    print(df.sort_values("avg_sh", ascending=False)[COLS + ["avg_sh"]].head(20).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print(f"\n===== carry 家族按 loss top 12 =====")
    c = df[df.family == "carry"].sort_values("loss")
    print(c[COLS].head(12).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    # funding k 维度平均：看哪个窗口最稳
    print("\n===== carry family: mean train/valid Sharpe by k (sign=+1) =====")
    cc = df[(df.family == "carry") & (df.sign == 1)].groupby("k")[["tr_sh", "va_sh", "loss", "to"]].mean().round(3)
    print(cc.to_string())
    print("\n===== carry family: mean by rebalance every =====")
    print(df[(df.family == "carry") & (df.sign == 1)].groupby("every")[["tr_sh", "va_sh", "loss", "to"]].mean().round(3).to_string())
    print("\n===== sign inversion check (k=7,14, sign +/-1) =====")
    print(df[(df.family == "carry") & (df.k.isin([7, 14]))].groupby(["k", "sign"])[["tr_sh", "va_sh", "loss"]].mean().round(3).to_string())
    print(f"\ntotal {time.time()-t0:.1f}s")


if __name__ == "__main__":
    run()
