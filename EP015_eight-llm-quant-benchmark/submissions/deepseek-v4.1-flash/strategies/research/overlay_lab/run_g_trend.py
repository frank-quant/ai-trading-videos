# -*- coding: utf-8 -*-
"""实验G：BTC 趋势过滤细化（MA 网格、确认天数、regime 条件表现）与组合稳健性。"""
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
hyst = L.lazy_weights(rank, 3, 3, 0.10, 0, 1)
rows = []
close_d = close.groupby(close.index.floor("D")).last()
btc_d = close_d["BTC"]


def trend_scale(ma=150, s_dn=0.3, confirm=1, s_up=1.0, s_na=1.0):
    ma_s = btc_d.rolling(ma).mean()
    above = (btc_d > ma_s)
    valid = ma_s.notna()
    # confirm=2：连续 2 日收于 MA 上方才算 up；否则 down（严格只用昨日及更早）
    up_confirm = above.rolling(confirm).min().shift(1) == 1
    down_confirm = above.rolling(confirm).max().shift(1) == 0
    valid_s = valid.shift(1) & (above.rolling(confirm).count().shift(1) >= confirm)
    s = pd.Series(s_na, index=close_d.index)
    s[up_confirm & valid_s] = s_up
    s[down_confirm & valid_s] = s_dn
    return s


def bvol_scale(thr=0.75, low=0.5):
    v = btc_d.pct_change().rolling(20).std().shift(1) * np.sqrt(365.0)
    s = pd.Series(1.0, index=close_d.index)
    s[v > thr] = low
    return s


def tilt(W, Ls):
    return W.clip(lower=0) * (Ls / 0.5) + W.clip(upper=0) * ((1.0 - Ls) / 0.5)


def subset_sh(row, a, b):
    return None


print("== G1: MA 网格 × s_dn（hyst b=0.10, k=1；confirm=1）==")
for ma in [100, 110, 120, 130, 140, 150, 160, 180, 200, 220, 250]:
    for s_dn in [0.2, 0.3, 0.4, 0.5]:
        s = trend_scale(ma, s_dn, 1)
        W = L.apply_daily_scale(hyst, s)
        r = L.evaluate(f"hyst_trend_ma{ma}_dn{s_dn:.1f}", W, d=d)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

print("\n== G2: 确认天数 confirm（MA150/MA200, s_dn=0.3）==")
for ma in [150, 200]:
    for conf in [1, 2, 3, 5]:
        s = trend_scale(ma, 0.3, conf)
        W = L.apply_daily_scale(hyst, s)
        r = L.evaluate(f"hyst_trend_ma{ma}_dn0.3_conf{conf}", W, d=d)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

print("\n== G3: regime 条件表现（MA150 / MA200）==")
for ma in [150, 200]:
    s = trend_scale(ma, 0.3, 1)
    down = s == 0.3
    for name, W in [("hyst", hyst)]:
        daily = C.evaluate(W, d["open"], funding=d["fund"])["sim"]["daily"]
        for reg, mask in [("BTC>MA", ~down), ("BTC<MA", down)]:
            idx = daily.index.intersection(mask[mask].index)
            x = daily.reindex(idx)
            print(f"  MA{ma} {reg:7s}: days {len(x):4d} | mean {x.mean()*365*100:5.1f}%/yr | vol {x.std()*np.sqrt(365)*100:5.1f}% | Sh {x.mean()/x.std()*np.sqrt(365):5.2f}")
    print("  down days by year:", {tag: int((down & (down.index >= pd.Timestamp(a, tz='UTC')) & (down.index < pd.Timestamp(b, tz='UTC'))).sum()) for tag, a, b in L.SEGMENTS})

print("\n== G4: MA150 趋势（dn=0.3）上的组合：b × tilt × btcvol × vt ==")
s150 = trend_scale(150, 0.3, 1)
sbv = bvol_scale(0.75, 0.5)
for b in [0.05, 0.10, 0.15]:
    Wh = L.lazy_weights(rank, 3, 3, b, 0, 1)
    Wt = L.apply_daily_scale(Wh, s150)
    for Ls in [0.50, 0.55, 0.60]:
        r = L.evaluate(f"ma150_b{b:.2f}_L{Ls:.2f}", tilt(Wt, Ls), d=d)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
    for tgt in [0.15, 0.20, 0.25, 0.35, 0.40]:
        gd = C.simulate(Wh, d["open"], fee=0.0, funding=None)["daily"]
        W2 = L.vol_target_weights(Wt, gd, tgt, lookback=60, smin=0.25, smax=1.0)
        r = L.evaluate(f"ma150_b{b:.2f}_vt{tgt:.2f}", W2, d=d)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
    W2 = L.apply_daily_scale(Wt, sbv)
    r = L.evaluate(f"ma150_b{b:.2f}_btcvol", W2, d=d)
    rows.append(r)
    print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
    W3 = L.apply_daily_scale(tilt(Wt, 0.55), sbv)
    r = L.evaluate(f"ma150_b{b:.2f}_L0.55_btcvol", W3, d=d)
    rows.append(r)
    print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

print("\n== G5: 1d 泛化（L=14, n=3, hyst b=0.10 + MA150 趋势 + 倾斜）==")
d1 = L.data("1d")
close1 = d1["close"]
cd1 = close1.groupby(close1.index.floor("D")).last()
btc1 = cd1["BTC"]
score1 = L.xs_score(close1, 14, 20)
rank1 = C.xs_rank(score1)
Wh1 = L.lazy_weights(rank1, 3, 3, 0.10, 0, 1, start=20)


def trend1(ma=150, s_dn=0.3):
    ma_s = btc1.rolling(ma).mean()
    up = (btc1 > ma_s).shift(1); valid = ma_s.shift(1).notna()
    s = pd.Series(1.0, index=cd1.index)
    s[(up == False) & valid] = s_dn
    return s


for ma in [150, 200]:
    for s_dn in [0.3, 0.4, 0.5]:
        s = trend1(ma, s_dn)
        Wt = L.apply_daily_scale(Wh1, s)
        r = L.evaluate(f"1d_hyst_b10_trend{ma}_dn{s_dn:.1f}", Wt, d=d1)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
        for Ls in [0.55, 0.60]:
            r = L.evaluate(f"1d_hyst_b10_trend{ma}_dn{s_dn:.1f}_L{Ls:.2f}", tilt(Wt, Ls), d=d1)
            rows.append(r)
            print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

L.save(rows, "exp_g_trend.csv")
print("\nsaved", len(rows))
