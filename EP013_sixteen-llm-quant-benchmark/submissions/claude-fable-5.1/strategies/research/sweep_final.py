# -*- coding: utf-8 -*-
"""第三轮：贴近 freqtrade+脚手架 的设定——
  * 脚手架 shift(1) + 下根开盘成交 => 信号相对研究框架多延迟 1 根（这里用 extra_lag=1 模拟）
  * 只用单币 OHLCV 可算的因子（volmom / hipos / mom），便于 factor_score 直接通过因果检查
  * 等权 vs 波动率倒数配仓
  * 4h vs 1d
"""
import numpy as np, pandas as pd, sys
sys.path.insert(0, __file__.rsplit("\\", 1)[0])
from common import *

def factors(c, B):
    lr = np.log(c).diff()
    def volmom(Ld):
        L = Ld * B
        return lr.rolling(L).sum() / (lr.rolling(L).std() * np.sqrt(L))
    def hipos(Ld):
        return c / c.rolling(Ld * B).max() - 1
    def mom(Ld):
        return c.pct_change(Ld * B)
    def lopos(Ld):
        return c / c.rolling(Ld * B).min() - 1
    return volmom, hipos, mom, lopos, lr

def rank_avg(*fs): return sum(f.rank(axis=1, pct=True) for f in fs) / len(fs)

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

def simulate2(pos, o, w=None, extra_lag=1, fee=FEE, notional_frac=0.05):
    """pos 在 t 收盘决定；脚手架 shift(1) 让它在 t+1 行出现；freqtrade 在 t+2 开盘成交。
    w: 仓位权重(相对 notional_frac，开仓时锁定)。"""
    pos = pos.shift(1 + extra_lag).fillna(0.0)
    if w is not None:
        w = w.shift(1 + extra_lag)
        # 开仓时锁定权重：仓位不变期间沿用开仓时的权重
        chg = (pos != pos.shift(1))
        wl = w.where(chg).ffill().fillna(1.0)
        pos = pos * wl
    ret = o.shift(-1) / o - 1.0
    pnl = (pos * ret).fillna(0.0) * notional_frac * CAP
    dpos = pos.diff().abs().fillna(pos.abs())
    cost = dpos * notional_frac * CAP * fee
    tot = (pnl - cost).sum(axis=1)
    daily = tot.groupby(tot.index.floor("D")).sum()
    return daily, float(dpos.sum().sum())

for tf, B in [("1d", 1), ("4h", 6)]:
    P = load(tf); c, o = P["close"], P["open"]
    volmom, hipos, mom, lopos, lr = factors(c, B)
    vol = lr.rolling(30 * B).std() * np.sqrt(365 * B)   # 年化波动
    ivw = (0.8 / vol).clip(0.5, 2.0)                     # 目标年化波动 80%，权重限制在 0.5~2 倍
    print(f"\n########## {tf}  (extra_lag=1, 等权)")
    cands = {
        "volmom60+hipos180": rank_avg(volmom(60), hipos(180)),
        "volmom90+hipos180": rank_avg(volmom(90), hipos(180)),
        "volmom60+hipos120": rank_avg(volmom(60), hipos(120)),
        "volmom60+mom120+hipos180": rank_avg(volmom(60), mom(120), hipos(180)),
        "volmom45+volmom120+hipos180": rank_avg(volmom(45), volmom(120), hipos(180)),
        "volmom60+hipos180+lopos180": rank_avg(volmom(60), hipos(180), -lopos(180)),
        "hipos180": hipos(180),
        "volmom90": volmom(90),
        "mom120": mom(120),
    }
    for name, S in cands.items():
        for k, buf in [(5, 0.15), (5, 0.25)]:
            pos = xs_ls_hyst(S, k, buf, 0)
            d, n = simulate2(pos, o); report(f"{tf} {name} k={k} buf={buf}", d, n)
    print(f"########## {tf} volmom60+hipos180  等权 vs 波动率倒数")
    S = cands["volmom60+hipos180"]
    for k, buf, mh in [(4, 0.2, 0), (5, 0.2, 0), (6, 0.2, 0), (5, 0.2, 3 * B), (5, 0.3, 3 * B), (5, 0.1, 3 * B)]:
        pos = xs_ls_hyst(S, k, buf, mh)
        d, n = simulate2(pos, o); report(f"{tf} EW k={k} buf={buf} mh={mh}", d, n)
        d, n = simulate2(pos, o, ivw); report(f"{tf} IVW k={k} buf={buf} mh={mh}", d, n)
