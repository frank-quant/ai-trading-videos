# -*- coding: utf-8 -*-
"""实验A：调仓频率、滞后带、最短持有、持仓宽度。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import pandas as pd
import lab as L

d = L.data("4h")
close = d["close"]
base_w, rank = L.baseline_weights(close, n_long=3, n_short=3, gross=1.0)
rows = []

# 稳健性参照：基线（含 funding, common 对齐）
r0 = L.evaluate("base_4h_n3_k1", base_w, d=d, legs=True, extra=True)
rows.append(r0)
print(L.fmt(r0))

print("\n== A1: 仅调仓频率（无 buffer，直接 ffill 目标权重）==")
for k in [1, 2, 3, 4, 6, 8, 12, 18, 24, 42, 84]:
    W = L.apply_rebalance(base_w, k)
    r = L.evaluate(f"rebal_k{k}", W, d=d)
    rows.append(r)
    print(L.fmt(r), "| yearly:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

print("\n== A2: 滞后带 + 最短持有（定时调仓，n=3/3）==")
for k in [1, 6, 12, 42]:
    for buf in [0.0, 0.05, 0.10, 0.15, 0.20, 0.30]:
        for mh in ([0] if k == 1 else [0, k, 2 * k]):
            W = L.lazy_weights(rank, n_long=3, n_short=3, buffer=buf, min_hold=mh, k=k)
            r = L.evaluate(f"lazy_k{k}_b{buf:.2f}_mh{mh}", W, d=d)
            rows.append(r)
            print(L.fmt(r), "| yearly:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

print("\n== A3: 持仓宽度 n_long/n_short（每 bar 调仓，无 buffer）==")
for nl in [2, 3, 4, 5]:
    for ns in [2, 3, 4, 5]:
        W, _ = L.baseline_weights(close, n_long=nl, n_short=ns, gross=1.0)
        r = L.evaluate(f"n{nl}_{ns}_k1", W, d=d)
        rows.append(r)
        print(L.fmt(r), "| yearly:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

df = L.save(rows, "exp_a_rebalance.csv")
print("\nsaved", len(df), "rows")
print("\n== top 15 by loss ==")
print(df.sort_values("loss").head(15)[["name", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to_yr"]].to_string(index=False))
print("\n== top 15 by valid Sharpe ==")
print(df.sort_values("va_sh", ascending=False).head(15)[["name", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to_yr"]].to_string(index=False))
