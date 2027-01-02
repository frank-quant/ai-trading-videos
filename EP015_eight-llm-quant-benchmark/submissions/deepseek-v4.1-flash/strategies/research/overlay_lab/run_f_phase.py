# -*- coding: utf-8 -*-
"""实验F：调仓时点相位稳健性；k=2 滞后带 + 趋势/倾斜/波动率组合。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import pandas as pd
import lab as L
import common as C

d = L.data("4h")
close = d["close"]
score = L.xs_score(close, 84, 120)
rank = C.xs_rank(score)
base_W, _ = L.baseline_weights(close, 3, 3, 1.0)
rows = []
close_d = close.groupby(close.index.floor("D")).last()
btc_d = close_d["BTC"]


def trend_scale(ma=200, s_dn=0.3):
    ma_s = btc_d.rolling(ma).mean()
    up = (btc_d > ma_s).shift(1); valid = ma_s.shift(1).notna()
    s = pd.Series(1.0, index=close_d.index)
    s[(up == False) & valid] = s_dn
    return s


def bvol_scale(thr=0.75, low=0.5):
    v = btc_d.pct_change().rolling(20).std().shift(1) * np.sqrt(365.0)
    s = pd.Series(1.0, index=close_d.index)
    s[v > thr] = low
    return s


def tilt(W, Ls):
    return W.clip(lower=0) * (Ls / 0.5) + W.clip(upper=0) * ((1.0 - Ls) / 0.5)


print("== F1: 调仓相位敏感性（base：apply_rebalance；hyst b=0.10：lazy，k=2/3/6 所有相位）==")
for k in [2, 3, 4, 6]:
    for ph in range(k):
        Wb = L.apply_rebalance(base_W, k, phase=ph)
        r = L.evaluate(f"base_k{k}_ph{ph}", Wb, d=d)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
    for ph in range(k):
        Wh = L.lazy_weights(rank, 3, 3, 0.10, 0, k, phase=ph)
        r = L.evaluate(f"hyst_b10_k{k}_ph{ph}", Wh, d=d)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
    for ph in [0, (k - 1)]:
        Wh = L.lazy_weights(rank, 3, 3, 0.05, 0, k, phase=ph)
        r = L.evaluate(f"hyst_b05_k{k}_ph{ph}", Wh, d=d)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

print("\n== F2: hyst(k=2,b=0.10) + 趋势 + 倾斜 + 波动率目标 ==")
Wh2 = L.lazy_weights(rank, 3, 3, 0.10, 0, 2)
s03 = trend_scale(200, 0.3)
s05 = trend_scale(200, 0.5)
sbv = bvol_scale(0.75, 0.5)
for tname, s in [("none", None), ("trend03", s03), ("trend05", s05)]:
    Wt = L.apply_daily_scale(Wh2, s) if s is not None else Wh2
    for Ls in [0.5, 0.55, 0.60]:
        r = L.evaluate(f"hystk2_{tname}_L{Ls:.2f}", tilt(Wt, Ls), d=d)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
    gd = C.simulate(Wh2, d["open"], fee=0.0, funding=None)["daily"]
    for tgt in [0.15, 0.25, 0.35, 0.40]:
        W2 = L.vol_target_weights(Wt, gd, tgt, lookback=60, smin=0.25, smax=1.0)
        r = L.evaluate(f"hystk2_{tname}_vt{tgt:.2f}", W2, d=d)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
    for Ls in [0.55, 0.60]:
        W2 = L.apply_daily_scale(tilt(Wh2, Ls), s) if s is not None else tilt(Wh2, Ls)
        r = L.evaluate(f"hystk2_{tname}_L{Ls:.2f}_btcvol", L.apply_daily_scale(W2, sbv), d=d)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

L.save(rows, "exp_f_phase.csv")
print("\nsaved", len(rows))
