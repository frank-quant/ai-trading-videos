# -*- coding: utf-8 -*-
"""资金费率因子检验：1d 周期，用 t 日之前（含）已结算的资金费率均值做横截面因子（反向：费率高=多头拥挤→看空）。
对齐：资金费率每 8h 结算，日 K 线 t（00:00 开）收盘时刻为 t+1 00:00，其之前最后结算为 t 日 16:00。"""
import numpy as np, pandas as pd, sys
sys.path.insert(0, __file__.rsplit("\\", 1)[0])
from common import *

P = load("1d"); c, o = P["close"], P["open"]
fr = load_funding()                     # 8h 频率
# 对齐到日：取当天 00:00/08:00/16:00 三次结算之和 → 该日 K 线收盘(次日00:00)前已知
frd = fr.groupby(fr.index.floor("D")).sum()
frd = frd.reindex(c.index)

def xs_ls(score, k=5):
    rk = score.rank(axis=1, pct=True)
    pos = pd.DataFrame(0.0, index=score.index, columns=score.columns)
    pos[rk >= 1 - k / 20] = 1.0; pos[rk <= k / 20] = -1.0
    return pos
def run(name, score, k=5):
    daily, nch = simulate(xs_ls(score, k), c, o); return report(name, daily, nch)

for L in [1, 3, 7, 14, 30, 60]:
    run(f"xs_funding_contra L={L}", -frd.rolling(L).mean())
for L in [7, 30]:
    run(f"xs_funding_follow L={L}", frd.rolling(L).mean())
# 与动量组合
lr = np.log(c).diff()
volmom60 = lr.rolling(60).sum() / (lr.rolling(60).std() * np.sqrt(60))
hipos180 = c / c.rolling(180).max() - 1
def rank_avg(*fs): return sum(f.rank(axis=1, pct=True) for f in fs) / len(fs)
run("volmom60+hipos180", rank_avg(volmom60, hipos180))
run("volmom60+hipos180+fundcontra30", rank_avg(volmom60, hipos180, -frd.rolling(30).mean()))
run("volmom60+hipos180+fundcontra7", rank_avg(volmom60, hipos180, -frd.rolling(7).mean()))
# 资金费率作为持仓成本的量级
print("平均日资金费率(多头付出) train/valid:", float(frd[frd.index < VALID_START].mean().mean()), float(frd[frd.index >= VALID_START].mean().mean()))
