# -*- coding: utf-8 -*-
"""基差 / mark 因子：basis=mark/close-1、basis 动量、mark 相对 close 收益差、mark 自身动量。
1d 与 4h 均测试。"""
import os
import sys
import time
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L

COLS = ["tag", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to", "fee_drag",
        "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]


def run_tf(tf):
    m = L.Market(tf)
    rows = []
    # 1) basis 水平（单日 / 平滑）
    cands = {}
    cands["basis1"] = m.basis
    for k in [3, 7, 14]:
        cands[f"basis_ma{k}"] = m.basis_level(k)
    # 2) basis 变化 / mark-close 收益差 / 累计背离
    cands["basis_chg1"] = m.basis - m.basis.shift(1)
    for k in [1, 3, 5, 10, 14]:
        cands[f"mkcls_ret{k}"] = m.mark_minus_close_ret(k)
        cands[f"div{k}"] = m.basis_divergence(k)
    # 3) mark 自身动量
    for Ld in [7, 14, 20, 60]:
        cands[f"mark_mom{Ld}"] = m.mark_close.shift(0) / m.mark_close.shift(int(round(Ld * m.bpd))) - 1.0

    for name, raw in cands.items():
        for sign in [+1.0, -1.0]:
            score = sign * raw
            for every in [1, 3, 7, 14]:
                for n in [4, 5, 8]:
                    w = L.rebalance(score, every_days=every, n_long=n, n_short=n)
                    rows.append(L.base_row(w, m, f"{name}_s{int(sign)}_r{every}_n{n}",
                                           family="basis", factor=name, sign=sign, every=every, n=n))
        print(f"[{tf}] {name} done")
    if tf == "4h":
        # 高频（每 4h 调仓）基差反转：检验 4h 基差 IC 扣费后是否存活
        for name in ["basis1", "basis_chg1", "mkcls_ret1", "div1"]:
            for sign in [+1.0, -1.0]:
                for n in [8, 10]:
                    w = L.rebalance(sign * cands[name], every_days=1.0 / 6.0, n_long=n, n_short=n)
                    rows.append(L.base_row(w, m, f"FAST_{name}_s{int(sign)}_4h_n{n}",
                                           family="basis_fast", factor=name, sign=sign,
                                           every=1.0 / 6.0, n=n))
    df = L.save_csv(rows, f"basis_{tf}.csv")
    df["avg_sh"] = (df.tr_sh + df.va_sh) / 2
    df["min_sh"] = df[["tr_sh", "va_sh"]].min(axis=1)
    # 去重展示（每个因子取最优符号/参数）
    best = df.loc[df.groupby("factor")["avg_sh"].idxmax()].sort_values("avg_sh", ascending=False)
    print(f"\n===== [{tf}] basis/mark 因子：每个因子最优配置（按 avg train/valid）=====")
    print(best[COLS + ["avg_sh"]].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print(f"\n===== [{tf}] top 15 by loss =====")
    print(df.sort_values("loss")[COLS].head(15).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print(f"\n===== [{tf}] basis 家族均值 =====")
    print(df[df.factor.str.startswith("basis")].groupby("every")[["tr_sh", "va_sh", "loss", "to"]].mean().round(3).to_string())
    return df


if __name__ == "__main__":
    t0 = time.time()
    run_tf("1d")
    run_tf("4h")
    print(f"\ntotal {time.time()-t0:.1f}s")
