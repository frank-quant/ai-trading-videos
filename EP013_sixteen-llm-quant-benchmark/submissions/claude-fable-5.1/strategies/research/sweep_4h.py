# -*- coding: utf-8 -*-
"""4h 周期对照：同样的中期因子（按 6 根=1 天换算），每根 4h 都可调仓，观察换手与夏普。"""
import numpy as np, pandas as pd, sys
sys.path.insert(0, __file__.rsplit("\\", 1)[0])
from common import *

P = load("4h")
c, o = P["close"], P["open"]
lr = np.log(c).diff(); btc = lr["BTC"]
B = 6
def resmom(Ld, bw=90):
    L = Ld * B; w = bw * B
    res = pd.DataFrame(index=lr.index, columns=lr.columns, dtype=float)
    var = btc.rolling(w).var()
    for p in lr.columns:
        b = lr[p].rolling(w).cov(btc) / var
        res[p] = lr[p] - b.shift(1) * btc
    return res.rolling(L).sum()
def volmom(Ld):
    L = Ld * B
    return lr.rolling(L).sum() / (lr.rolling(L).std() * np.sqrt(L))
def hipos(Ld):
    return c / c.rolling(Ld * B).max() - 1
def rank_avg(*fs):
    return sum(f.rank(axis=1, pct=True) for f in fs) / len(fs)

def xs_ls_hyst(score, k=5, buf=0.0, min_hold=0):
    rk = score.rank(axis=1, pct=True).values
    n = score.shape[1]; long_thr = 1 - k / n; short_thr = k / n
    pos = np.zeros_like(rk); hold = np.zeros(n); cur = np.zeros(n)
    for t in range(rk.shape[0]):
        row = rk[t]
        if np.all(np.isnan(row)):
            pos[t] = cur; continue
        for j in range(n):
            x = row[j]
            if np.isnan(x): continue
            if cur[j] == 1:
                hold[j] += 1
                if x < long_thr - buf and hold[j] >= min_hold: cur[j] = 0
            elif cur[j] == -1:
                hold[j] += 1
                if x > short_thr + buf and hold[j] >= min_hold: cur[j] = 0
            if cur[j] == 0:
                if x >= long_thr: cur[j] = 1; hold[j] = 0
                elif x <= short_thr: cur[j] = -1; hold[j] = 0
        pos[t] = cur
    return pd.DataFrame(pos, index=score.index, columns=score.columns)

def run(name, score, k=5, buf=0.0, mh=0):
    pos = xs_ls_hyst(score, k, buf, mh)
    daily, nch = simulate(pos, c, o)
    return report(name, daily, nch)

S = rank_avg(resmom(60), volmom(60), hipos(180))
print("### 4h combo3")
for k in [4, 5, 6]:
    for buf in [0.0, 0.1, 0.2, 0.3]:
        run(f"4h combo3 k={k} buf={buf}", S, k, buf)
for mh in [6, 12, 24]:
    run(f"4h combo3 k=5 buf=0.2 mh={mh}", S, 5, 0.2, mh)
print("### 4h 单因子")
run("4h res60", resmom(60)); run("4h volmom60", volmom(60)); run("4h hipos180", hipos(180))
