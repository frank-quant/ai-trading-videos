# -*- coding: utf-8 -*-
"""第四轮：因子必须能在单币 factor_score 内算出（不能横截面排名平均）。
比较：rank-avg(研究上限) vs 单币可算的组合 volmom + λ·(距高点/波动)。4h, extra_lag=1, IVW 配仓。"""
import numpy as np, pandas as pd, sys
sys.path.insert(0, __file__.rsplit("\\", 1)[0])
from common import *
from sweep_final import xs_ls_hyst, simulate2, rank_avg

for tf, B in [("4h", 6), ("1d", 1)]:
    P = load(tf); c, o = P["close"], P["open"]
    lr = np.log(c).diff()
    vol30 = lr.rolling(30 * B).std() * np.sqrt(365 * B)
    ivw = (0.8 / vol30).clip(0.5, 1.5)
    def volmom(Ld):
        L = Ld * B
        return lr.rolling(L).sum() / (lr.rolling(L).std() * np.sqrt(L))
    def hipos(Ld):
        return c / c.rolling(Ld * B).max() - 1
    def hipos_v(Ld):
        L = Ld * B
        return np.log(c / c.rolling(L).max()) / (lr.rolling(L).std() * np.sqrt(L))
    print(f"\n##### {tf}")
    for L1, L2 in [(60, 180), (90, 180), (60, 120), (45, 180), (90, 240), (60, 240)]:
        cands = {
            f"rankavg vm{L1}+hp{L2}": rank_avg(volmom(L1), hipos(L2)),
            f"sum vm{L1}+hpv{L2}": volmom(L1) + hipos_v(L2),
            f"sum vm{L1}+0.5hpv{L2}": volmom(L1) + 0.5 * hipos_v(L2),
            f"sum vm{L1}+2hpv{L2}": volmom(L1) + 2 * hipos_v(L2),
            f"hpv{L2}": hipos_v(L2),
        }
        for name, S in cands.items():
            for k, buf, mh in [(5, 0.2, 6)]:
                pos = xs_ls_hyst(S, k, buf, mh if tf == "4h" else 1)
                d, n = simulate2(pos, o, ivw); report(f"{tf} IVW {name} k={k} buf={buf}", d, n)
