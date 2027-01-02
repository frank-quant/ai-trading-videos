# -*- coding: utf-8 -*-
"""因子研究第三轮（仅开发数据，只读）：围绕 hi250 + bpos30 + fund7 的参数敏感性，
用于决定哪些参数固定、哪些进入 Hyperopt 搜索空间。

用法: python -I factor_sens.py <data_dev_dir>
"""
import sys
import numpy as np
import pandas as pd

DD = sys.argv[1]
PAIRS = "BTC ETH SOL BNB XRP DOGE ADA LINK LTC BCH AVAX DOT UNI ATOM NEAR FIL ETC TRX XLM AAVE".split()
TRAIN_END = pd.Timestamp("2024-07-01", tz="UTC")
FEE = 0.0006
START = pd.Timestamp("2021-01-01", tz="UTC")


def load_panel(field):
    cols = {}
    for p in PAIRS:
        d = pd.read_feather(f"{DD}/binance/futures/{p}_USDT_USDT-1d-futures.feather")
        cols[p] = d.set_index("date")[field]
    return pd.DataFrame(cols)


close, high, low, open_ = (load_panel(f) for f in ("close", "high", "low", "open"))
logret = np.log(close).diff()
fund = {}
for p in PAIRS:
    f = pd.read_feather(f"{DD}/binance/futures/{p}_USDT_USDT-1h-funding_rate.feather")
    f["date"] = pd.to_datetime(f["date"], utc=True).dt.floor("D")
    fund[p] = f.groupby("date")["open"].sum()
fund = pd.DataFrame(fund).reindex(close.index).fillna(0.0)
r_oo = open_.shift(-1) / open_ - 1
fund_d = fund.shift(-1)
MINP = 60


def zs(df):
    return df.sub(df.mean(axis=1), axis=0).div(df.std(axis=1).replace(0, np.nan), axis=0).fillna(0.0)


def hi_fac(n, minp=MINP):
    return close / high.rolling(n, min_periods=minp).max()


def bpos_fac(n, minp=MINP):
    mp = min(minp, n)
    return (close - close.rolling(n, min_periods=mp).mean()) / (logret.rolling(n, min_periods=mp).std() * close)


def fund_fac(n, minp=MINP):
    return fund.rolling(n, min_periods=1).mean()


def simulate(score, n=5, buf=0.1, hold=0, start=START, vol_exp=0.0, vol_cap=(0.5, 2.0)):
    rank = score.rank(axis=1, pct=True)
    long_in, long_out = 1 - n / 20 + 1e-9, 1 - n / 20 - buf
    short_in, short_out = n / 20 - 1e-9, n / 20 + buf
    W = np.zeros(score.shape)
    cur = np.zeros(len(PAIRS)); age = np.zeros(len(PAIRS))
    rv = rank.to_numpy(); sc = score.to_numpy()
    for t in range(1, len(score)):
        if not np.isfinite(sc[t]).all():
            cur[:] = 0; age[:] = 0
            continue
        r = rv[t]
        for i in range(len(PAIRS)):
            ok = age[i] >= hold
            if cur[i] > 0 and ok and r[i] < long_out:
                cur[i] = 0
            elif cur[i] < 0 and ok and r[i] > short_out:
                cur[i] = 0
            if cur[i] == 0 and r[i] >= long_in:
                cur[i] = 1
            elif cur[i] == 0 and r[i] <= short_in:
                cur[i] = -1
            age[i] = age[i] + 1 if cur[i] != 0 else 0
        W[t] = cur
    W = pd.DataFrame(W, index=score.index, columns=score.columns).replace(0, np.nan)
    if vol_exp > 0:
        iv = logret.rolling(30, min_periods=30).std() ** (-vol_exp)
        iv = iv.div(iv.mean(axis=1), axis=0).clip(*vol_cap)
        W = W * iv
    w = W.fillna(0.0)
    nl = (w > 0).sum(axis=1).replace(0, np.nan)
    ns = (w < 0).sum(axis=1).replace(0, np.nan)
    out = pd.DataFrame(0.0, index=w.index, columns=w.columns)
    pos_mask, neg_mask = w > 0, w < 0
    tmp = w.div(nl, axis=0) * 0.5
    out[pos_mask] = tmp[pos_mask]
    tmp = w.div(ns, axis=0) * 0.5
    out[neg_mask] = tmp[neg_mask]
    w = out.shift(1).fillna(0.0)
    pos = w.reindex(r_oo.index).fillna(0.0)
    pnl = (pos * r_oo).sum(axis=1) - (pos * fund_d).sum(axis=1)
    turn = pos.diff().abs().sum(axis=1).fillna(0.0)
    net = pnl - turn * FEE
    mkt = r_oo.mean(axis=1)

    def stats(seg):
        mk = mkt.reindex(seg.index).fillna(0)
        b = np.polyfit(mk, seg, 1)[0] if seg.std() > 0 else 0
        return seg.mean() / seg.std() * np.sqrt(365) if seg.std() > 0 else np.nan, b
    tr = net[(net.index >= START) & (net.index < TRAIN_END)]
    va = net[net.index >= TRAIN_END]
    al = net[net.index >= START]
    return stats(tr)[0], stats(va)[0], stats(al)[1], turn[turn.index >= START].mean() * 365


def rep(name, score, **kw):
    st, sv, b, t = simulate(score, **kw)
    print(f"{name:40s} S_tr={st:6.2f} S_va={sv:6.2f} beta={b:6.3f} turn={t:5.1f}")


print("=== 1) hi 窗口 / min_periods ===")
for n in (120, 180, 250, 365):
    rep(f"hi{n} (minp={MINP})", zs(hi_fac(n)))
rep("hi250 full(250)", zs(close / high.rolling(250).max()), start=START + pd.Timedelta(days=250))
print("\n=== 2) bpos 窗口 ===")
for n in (20, 30, 40, 60, 90):
    rep(f"bpos{n}", zs(bpos_fac(n)))
print("\n=== 3) fund 窗口 ===")
for n in (3, 5, 7, 14, 30):
    rep(f"-fund{n}", -zs(fund_fac(n)))
print("\n=== 4) 组合权重 (hi250, bpos30, fund7) ===")
zh, zb, zf = zs(hi_fac(250)), zs(bpos_fac(30)), -zs(fund_fac(7))
for wh in (0.5, 1.0, 1.5):
    for wb in (0.5, 1.0, 1.5):
        for wf in (0.0, 0.5, 1.0, 1.5):
            rep(f"w=({wh},{wb},{wf})", (wh * zh + wb * zb + wf * zf) / (wh + wb + wf))
print("\n=== 5) 波动率缩放指数 ===")
base = (zh + zb + zf) / 3
for ve in (0.0, 0.5, 1.0, 1.5):
    rep(f"vol_exp={ve}", base, vol_exp=ve)
rep("vol_exp=1.0 cap(0.33,3)", base, vol_exp=1.0, vol_cap=(0.33, 3.0))
rep("vol_exp=1.0 cap(0.67,1.5)", base, vol_exp=1.0, vol_cap=(0.67, 1.5))
print("\n=== 6) 每边持仓数 / 滞后带（vol_exp=1）===")
for n in (3, 4, 5, 6, 7):
    for buf in (0.0, 0.1, 0.2, 0.3):
        rep(f"n={n} buf={buf}", base, n=n, buf=buf, vol_exp=1.0)
