# -*- coding: utf-8 -*-
"""第五轮：目标函数按【平仓日】归集 profit_abs（不是逐日盯市）。持仓越长，实现盈亏越“成团”，日频夏普越低。
检验“最长持仓 H 根后强制平仓并（若信号仍在）重新开仓”对 EP004 口径夏普的影响（含往返手续费）。
4h，因子 = volmom(L1) + w*hpv(L2)（与 XSTrendLS.factor_score 相同），IVW 配仓，extra_lag=1。"""
import numpy as np, pandas as pd, sys
sys.path.insert(0, __file__.rsplit("\\", 1)[0])
from common import *
from sweep_final import xs_ls_hyst

B = 6
P = load("4h"); c, o = P["close"], P["open"]
lr = np.log(c).diff()
vol30 = lr.rolling(30 * B).std() * np.sqrt(365 * B)
ivw = (0.8 / vol30).clip(0.5, 1.5)

def score_fn(L1d, L2d, w=1.0):
    L1, L2 = L1d * B, L2d * B
    vm = lr.rolling(L1).sum() / (lr.rolling(L1).std() * np.sqrt(L1))
    hpv = np.log(c / c.rolling(L2).max()) / (lr.rolling(L2).std() * np.sqrt(L2))
    return vm + w * hpv

def realized(pos, o, w, H=None, extra_lag=1, fee=FEE, frac=0.09, mtm=False):
    """按交易段实现盈亏。pos: t 收盘决策 → shift(1+extra_lag) 后为持仓(开盘持有)。
    H: 最长持仓根数，到期在下一根开盘平仓并(若仍有信号)立即重开。返回按平仓日汇总的日收益(以 CAP 为分母)。"""
    pos = pos.shift(1 + extra_lag).fillna(0.0)
    w = w.shift(1 + extra_lag)
    idx = o.index; n = len(idx)
    daily = {}
    mtm_daily = {}
    ntr = 0; nl = 0; ns = 0
    for col in pos.columns:
        p = pos[col].to_numpy(); oo = o[col].to_numpy(); ww = w[col].to_numpy()
        cur = 0; entry_px = None; entry_i = None; size = 0.0
        for t in range(n):
            # 平仓条件：方向改变/归零，或持仓到期
            if cur != 0:
                held = t - entry_i
                need_close = (p[t] != cur) or (H is not None and held >= H)
                if need_close:
                    pnl = size * cur * (oo[t] / entry_px - 1.0) - size * fee * 2
                    day = idx[t].floor("D")
                    daily[day] = daily.get(day, 0.0) + pnl
                    ntr += 1
                    cur = 0
            if cur == 0 and p[t] != 0 and np.isfinite(oo[t]):
                cur = int(np.sign(p[t])); entry_px = oo[t]; entry_i = t
                wv = ww[t] if np.isfinite(ww[t]) else 1.0
                size = CAP * frac * wv
                if cur > 0: nl += 1
                else: ns += 1
    d = pd.Series(daily).sort_index()
    d = d.groupby(d.index.floor("D")).sum() / CAP
    return d, ntr, nl, ns

def rep(name, d, ntr, nl, ns):
    ts = sharpe_daily(d, TRAIN_START, VALID_START - pd.Timedelta(days=1))
    vs = sharpe_daily(d, VALID_START, VALID_END - pd.Timedelta(days=1))
    vret = d[d.index >= VALID_START].sum(); tret = d[d.index < VALID_START].sum() / 3.5
    loss = -(vs - 0.5 * max(0, ts - vs))
    nv = len(d[d.index >= VALID_START])
    print(f"{name:48s} trainSR={ts:5.2f} validSR={vs:5.2f} loss={loss:6.2f} trainAnn={tret:5.2f} validRet={vret:5.2f} trades={ntr:5d} (L{nl}/S{ns})")

S = score_fn(60, 180, 1.0)
print("### 基准（无最长持仓）")
for k, buf, mh in [(5, 0.2, 6), (5, 0.1, 6), (5, 0.3, 6), (5, 0.2, 0)]:
    pos = xs_ls_hyst(S, k, buf, mh)
    rep(f"k={k} buf={buf} mh={mh} H=None", *realized(pos, o, ivw, None))
print("### 最长持仓 H（天）")
for Hd in [3, 5, 7, 10, 14, 21, 30]:
    for k, buf, mh in [(5, 0.2, 6)]:
        pos = xs_ls_hyst(S, k, buf, mh)
        rep(f"k={k} buf={buf} mh={mh} H={Hd}d", *realized(pos, o, ivw, Hd * B))
print("### H=7d 下的 buf/k")
for k, buf, mh in [(4, 0.2, 6), (6, 0.2, 6), (5, 0.1, 6), (5, 0.3, 6), (5, 0.2, 0), (5, 0.2, 18), (7, 0.2, 6)]:
    pos = xs_ls_hyst(S, k, buf, mh)
    rep(f"k={k} buf={buf} mh={mh} H=7d", *realized(pos, o, ivw, 7 * B))
print("### 其他因子参数, H=7d, k=5 buf=0.2 mh=6")
for L1, L2, w in [(90, 180, 1.0), (60, 240, 1.0), (45, 180, 1.0), (60, 180, 2.0), (60, 180, 0.5), (60, 120, 1.0), (90, 240, 1.0)]:
    pos = xs_ls_hyst(score_fn(L1, L2, w), 5, 0.2, 6)
    rep(f"L1={L1} L2={L2} w={w} H=7d", *realized(pos, o, ivw, 7 * B))
