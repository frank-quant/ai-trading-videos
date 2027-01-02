# -*- coding: utf-8 -*-
"""实验E：滞后带参数网格与邻域、趋势过滤稳健性、组合叠加、1d 泛化。"""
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

# 日频 BTC regime 序列（用于 apply_daily_scale）
close_d = close.groupby(close.index.floor("D")).last()
btc_d = close_d["BTC"]


def make_trend_scale(ma=200, s_up=1.0, s_dn=0.5, s_na=1.0):
    ma_s = btc_d.rolling(ma).mean()
    up = (btc_d > ma_s).shift(1)
    valid = ma_s.shift(1).notna()
    s = pd.Series(s_na, index=close_d.index)
    s[(up == True) & valid] = s_up
    s[(up == False) & valid] = s_dn
    return s


def make_btcvol_scale(thr=0.75, low=0.5, lookback=20):
    v = btc_d.pct_change().rolling(lookback).std().shift(1) * np.sqrt(365.0)
    s = pd.Series(1.0, index=close_d.index)
    s[v > thr] = low
    return s


def tilt(W, Lshare):
    return W.clip(lower=0) * (Lshare / 0.5) + W.clip(upper=0) * ((1.0 - Lshare) / 0.5)


print("== E1: 4h 滞后带网格：n × buffer × k × min_hold（无趋势/无倾斜）==")
for n in [2, 3, 4, 5]:
    for buf in [0.05, 0.10, 0.15, 0.20]:
        for k in [1, 2, 6]:
            mhs = [0] if k == 1 else [0, k, 2 * k]
            for mh in mhs:
                W = L.lazy_weights(rank, n, n, buf, mh, k)
                r = L.evaluate(f"hyst_n{n}_b{buf:.2f}_k{k}_mh{mh}", W, d=d)
                rows.append(r)
                print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

print("\n== E2: 多空数量不对称（k=1, min_hold=0）==")
for nl, ns in [(2, 3), (3, 2), (3, 4), (4, 3), (2, 4), (4, 2), (3, 5), (5, 3), (4, 4)]:
    for buf in [0.10, 0.15]:
        W = L.lazy_weights(rank, nl, ns, buf, 0, 1)
        r = L.evaluate(f"asym_n{nl}_{ns}_b{buf:.2f}", W, d=d)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

print("\n== E3: BTC 200d 趋势过滤稳健性（MA 长度 × 下方缩放 s_dn；base 与 hyst_b10）==")
hyst_W = L.lazy_weights(rank, 3, 3, 0.10, 0, 1)
for ma in [100, 150, 200, 250]:
    for s_dn in [0.2, 0.3, 0.4, 0.5, 0.6, 0.7]:
        s = make_trend_scale(ma=ma, s_up=1.0, s_dn=s_dn)
        W2 = L.apply_daily_scale(hyst_W, s)
        r = L.evaluate(f"hyst_trend_ma{ma}_dn{s_dn:.1f}", W2, d=d)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
for ma in [150, 200, 250]:
    s = make_trend_scale(ma=ma, s_up=1.0, s_dn=0.3)
    r = L.evaluate(f"base_trend_ma{ma}_dn0.3", L.apply_daily_scale(base_W, s), d=d)
    rows.append(r)
    print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

print("\n== E4: 组合叠加（hyst b10 + trend + tilt + vol target / btcvol）==")
s_trend = make_trend_scale(200, 1.0, 0.3)
s_trend5 = make_trend_scale(200, 1.0, 0.5)
s_bvol = make_btcvol_scale(0.75, 0.5)
for b in [0.05, 0.10, 0.15]:
    Wh = L.lazy_weights(rank, 3, 3, b, 0, 1)
    for tname, s in [("trend03", s_trend), ("trend05", s_trend5), ("none", None)]:
        Wt = L.apply_daily_scale(Wh, s) if s is not None else Wh
        for Ls in [0.5, 0.55, 0.60]:
            Wtt = tilt(Wt, Ls)
            r = L.evaluate(f"combo_b{b:.2f}_{tname}_L{Ls:.2f}", Wtt, d=d)
            rows.append(r)
            print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

# 趋势 + BTC vol 双 regime
print("\n== E5: 趋势 × BTC 高波 双 regime ==")
for s_tn, s in [("trend03", s_trend), ("trend05", s_trend5)]:
    s2 = s.copy(); s2[(s_bvol < 1.0)] = np.minimum(s2[(s_bvol < 1.0)], 0.5)
    for b in [0.10, 0.15]:
        Wh = L.lazy_weights(rank, 3, 3, b, 0, 1)
        W2 = L.apply_daily_scale(Wh, s2)
        r = L.evaluate(f"combo_b{b:.2f}_{s_tn}_btcvol", W2, d=d)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

print("\n== E6: 波动率目标 + 趋势（hyst b10, tilt 0.5/0.55）==")
Wh = L.lazy_weights(rank, 3, 3, 0.10, 0, 1)
Wt = L.apply_daily_scale(Wh, s_trend)
gd = C.simulate(Wh, d["open"], fee=0.0, funding=None)["daily"]
for tgt in [0.15, 0.20, 0.25, 0.30, 0.40]:
    for lb in [30, 60]:
        W2 = L.vol_target_weights(Wt, gd, tgt, lookback=lb, smin=0.25, smax=1.0)
        r = L.evaluate(f"hyst_trend_vt{tgt:.2f}_lb{lb}", W2, d=d)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

print("\n== E7: 简单调仓频率 + 趋势（无状态机）==")
for k in [2, 3, 4, 8, 12]:
    Wk = L.apply_rebalance(base_W, k)
    Wt2 = L.apply_daily_scale(Wk, s_trend)
    r = L.evaluate(f"rebal_k{k}_trend03", Wt2, d=d)
    rows.append(r)
    print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

df = L.save(rows, "exp_e_tune.csv")
print("\nsaved", len(df), "rows")

# ---------------- 1d 泛化
print("\n== E8: 1d 基线与叠加（L=14/20 天, vol=20 天, n=3/4）==")
d1 = L.data("1d")
close1 = d1["close"]
rows1 = []
cd1 = close1.groupby(close1.index.floor("D")).last()
btc1 = cd1["BTC"]


def trend1(ma=200, s_dn=0.3):
    ma_s = btc1.rolling(ma).mean()
    up = (btc1 > ma_s).shift(1); valid = ma_s.shift(1).notna()
    s = pd.Series(1.0, index=cd1.index)
    s[(up == False) & valid] = s_dn
    return s


for Ld in [14, 20]:
    score1 = L.xs_score(close1, Ld, 20)
    rank1 = C.xs_rank(score1)
    for n in [3, 4]:
        Wb = C.weights_from_rank(rank1, n, n, 1.0)
        r = L.evaluate(f"1d_L{Ld}_n{n}_base", Wb, d=d1)
        rows1.append(r); print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
        for buf in [0.05, 0.10, 0.15]:
            Wh = L.lazy_weights(rank1, n, n, buf, 0, 1, start=20)
            r = L.evaluate(f"1d_L{Ld}_n{n}_hyst_b{buf:.2f}", Wh, d=d1)
            rows1.append(r); print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
            s1 = trend1(200, 0.4)
            Wt = L.apply_daily_scale(Wh, s1)
            r = L.evaluate(f"1d_L{Ld}_n{n}_hyst_b{buf:.2f}_trend04", Wt, d=d1)
            rows1.append(r); print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
            for Ls in [0.55, 0.6]:
                Wtt = tilt(Wt, Ls)
                r = L.evaluate(f"1d_L{Ld}_n{n}_hyst_b{buf:.2f}_trend04_L{Ls:.2f}", Wtt, d=d1)
                rows1.append(r); print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
L.save(rows1, "exp_e_1d.csv")
