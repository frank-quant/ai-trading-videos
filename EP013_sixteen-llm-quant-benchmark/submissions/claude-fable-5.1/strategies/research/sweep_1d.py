# -*- coding: utf-8 -*-
"""第一轮研究：1d 周期，多种横截面/时序因子的粗扫。信号用 t 收盘，t+1 开盘成交。"""
import numpy as np, pandas as pd, sys
sys.path.insert(0, __file__.rsplit("\\", 1)[0])
from common import *

P = load("1d")
c, o, h, l, v = P["close"], P["open"], P["high"], P["low"], P["volume"]
r = c.pct_change()
lr = np.log(c).diff()
dv = (c * v)  # 美元成交额
btc = lr["BTC"]

def xs_ls(score, k=5):
    rk = score.rank(axis=1, pct=True)
    n = score.notna().sum(axis=1)
    long_thr = 1 - k / 20; short_thr = k / 20
    pos = pd.DataFrame(0.0, index=score.index, columns=score.columns)
    pos[rk >= long_thr] = 1.0
    pos[rk <= short_thr] = -1.0
    return pos

def ts_pos(score):
    return np.sign(score).fillna(0.0)

def run(name, score, k=5, mode="xs"):
    pos = xs_ls(score, k) if mode == "xs" else ts_pos(score)
    daily, nch = simulate(pos, c, o)
    return report(name, daily, nch)

print("### 横截面动量 (k=5)")
for L in [3, 5, 7, 10, 14, 21, 30, 45, 60, 90, 120, 180]:
    run(f"xs_mom L={L}", c.pct_change(L))
print("### 横截面动量 跳过最近 s 天")
for L, s in [(30, 5), (60, 7), (90, 7), (90, 14), (120, 14), (180, 21), (30, 3), (60, 3)]:
    run(f"xs_mom L={L} skip={s}", c.shift(s).pct_change(L - s))
print("### 横截面短期反转")
for L in [1, 2, 3, 5, 7]:
    run(f"xs_rev L={L}", -c.pct_change(L))
print("### 波动率调整动量 (mom / vol)")
for L in [14, 30, 60, 90]:
    vol = lr.rolling(L).std()
    run(f"xs_volmom L={L}", lr.rolling(L).sum() / (vol * np.sqrt(L)))
print("### 残差动量 (对BTC回归残差累计)")
for L in [30, 60, 90]:
    beta = lr.rolling(90).cov(btc, pairwise=False)
    # 用逐列方式计算 beta
    res = pd.DataFrame(index=lr.index, columns=lr.columns, dtype=float)
    for p in lr.columns:
        cov = lr[p].rolling(90).cov(btc); var = btc.rolling(90).var()
        b = (cov / var)
        res[p] = lr[p] - b.shift(1) * btc
    run(f"xs_resmom L={L}", res.rolling(L).sum())
print("### 低波动 / 高波动")
for L in [30, 60]:
    run(f"xs_lowvol L={L}", -lr.rolling(L).std())
print("### 成交额变化 (volume shock)")
for L in [5, 10, 20]:
    run(f"xs_volshock L={L}", -(dv.rolling(L).mean() / dv.rolling(60).mean()))
print("### 52日/90日 高点距离 (breakout position)")
for L in [30, 60, 90, 180]:
    run(f"xs_hipos L={L}", c / c.rolling(L).max() - 1)
print("### 时序动量 (每币独立，sign)")
for L in [10, 20, 30, 60, 90, 120]:
    run(f"ts_mom L={L}", c.pct_change(L), mode="ts")
print("### 时序 EMA 交叉")
for a, b in [(10, 50), (20, 100), (5, 30), (20, 60)]:
    run(f"ts_ema {a}/{b}", c.ewm(span=a).mean() - c.ewm(span=b).mean(), mode="ts")
