# -*- coding: utf-8 -*-
"""第二轮：1d 因子组合（排名平均）、选股宽度 k、滞后带/最短持仓 的影响，以及分年稳健性。"""
import numpy as np, pandas as pd, sys
sys.path.insert(0, __file__.rsplit("\\", 1)[0])
from common import *

P = load("1d")
c, o, h, l, v = P["close"], P["open"], P["high"], P["low"], P["volume"]
lr = np.log(c).diff(); btc = lr["BTC"]

def resmom(L, bw=90):
    res = pd.DataFrame(index=lr.index, columns=lr.columns, dtype=float)
    var = btc.rolling(bw).var()
    for p in lr.columns:
        b = lr[p].rolling(bw).cov(btc) / var
        res[p] = lr[p] - b.shift(1) * btc
    return res.rolling(L).sum()

def volmom(L):
    return lr.rolling(L).sum() / (lr.rolling(L).std() * np.sqrt(L))

def hipos(L):
    return c / c.rolling(L).max() - 1

def mom(L):
    return c.pct_change(L)

def rank_avg(*fs):
    return sum(f.rank(axis=1, pct=True) for f in fs) / len(fs)

def xs_ls_hyst(score, k=5, buf=0.0, min_hold=0):
    """带滞后带的横截面多空：进入 top-k 才开，掉出 (阈值-buf) 才平。逐行状态机。"""
    rk = score.rank(axis=1, pct=True).values
    n = score.shape[1]
    long_thr = 1 - k / n; short_thr = k / n
    pos = np.zeros_like(rk); hold = np.zeros(n)
    cur = np.zeros(n)
    for t in range(rk.shape[0]):
        row = rk[t]
        if np.all(np.isnan(row)):
            pos[t] = cur; continue
        for j in range(n):
            x = row[j]
            if np.isnan(x):
                continue
            if cur[j] == 1:
                hold[j] += 1
                if x < long_thr - buf and hold[j] >= min_hold:
                    cur[j] = 0
            elif cur[j] == -1:
                hold[j] += 1
                if x > short_thr + buf and hold[j] >= min_hold:
                    cur[j] = 0
            if cur[j] == 0:
                if x >= long_thr:
                    cur[j] = 1; hold[j] = 0
                elif x <= short_thr:
                    cur[j] = -1; hold[j] = 0
        pos[t] = cur
    return pd.DataFrame(pos, index=score.index, columns=score.columns)

def run(name, score, k=5, buf=0.0, mh=0):
    pos = xs_ls_hyst(score, k, buf, mh)
    daily, nch = simulate(pos, c, o)
    return report(name, daily, nch)

F = {
 "mom60": mom(60), "mom120": mom(120), "volmom60": volmom(60), "volmom90": volmom(90),
 "res60": resmom(60), "res90": resmom(90), "hipos90": hipos(90), "hipos180": hipos(180), "hipos120": hipos(120),
}
print("### 单因子 k=5 无滞后")
for n_, f in F.items(): run(n_, f)
print("### 组合")
combos = {
 "res60+hipos180": ("res60", "hipos180"),
 "volmom60+hipos180": ("volmom60", "hipos180"),
 "res60+volmom60+hipos180": ("res60", "volmom60", "hipos180"),
 "res90+volmom90+hipos180": ("res90", "volmom90", "hipos180"),
 "res60+volmom90+hipos120": ("res60", "volmom90", "hipos120"),
 "mom60+mom120+hipos180": ("mom60", "mom120", "hipos180"),
 "res60+res90+hipos120+hipos180": ("res60", "res90", "hipos120", "hipos180"),
}
for n_, fs in combos.items():
    run(n_, rank_avg(*[F[x] for x in fs]))
print("### 组合 res60+volmom60+hipos180：k 与滞后带/最短持仓")
S = rank_avg(F["res60"], F["volmom60"], F["hipos180"])
for k in [3, 4, 5, 6, 7]:
    for buf in [0.0, 0.1, 0.2, 0.3]:
        run(f"combo3 k={k} buf={buf}", S, k, buf)
for mh in [2, 5, 10]:
    run(f"combo3 k=5 buf=0.1 mh={mh}", S, 5, 0.1, mh)
print("### 分年夏普 (combo3 k=5 buf=0.1)")
pos = xs_ls_hyst(S, 5, 0.1); daily, _ = simulate(pos, c, o)
for y in range(2021, 2026):
    seg = daily[daily.index.year == y]
    print(y, round(float(seg.mean() / seg.std() * np.sqrt(365)), 2), "ret", round(float(seg.sum() / CAP), 3))
