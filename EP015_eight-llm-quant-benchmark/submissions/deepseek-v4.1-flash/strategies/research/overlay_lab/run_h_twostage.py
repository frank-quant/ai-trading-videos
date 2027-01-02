# -*- coding: utf-8 -*-
"""实验H：按当前 Ep013XSVolMomentum 的"先平后开"两阶段时序复算基线与滞后带。

时序（与 Ep013XSVolMomentum 当前实现一致）：
  - 决策 bar r（r % k == phase，r>=120）收盘用 rank[r] 判定；
  - 平仓：r 收盘出 exit 信号 → open[r+1] 成交 → w[r] 剔除；
  - 开仓：r+1 收盘出 enter 信号（用 rank[r]）→ open[r+2] 成交 → w[r+1] 加入。
即新仓比旧仓晚 1 根 bar。仅 k>=3 有意义（12h/24h/48h/72h/168h）。
"""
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
close_d = close.groupby(close.index.floor("D")).last()
btc_d = close_d["BTC"]


def twostage_weights(rank, n_long=3, n_short=3, buffer=0.10, min_hold=0,
                     k=6, phase=0, start=120, gross=1.0):
    R = rank.to_numpy(dtype=float)
    n, m = R.shape
    mask = (np.arange(n) >= start) & (np.arange(n) % k == phase % k)
    long_thr = 1.0 - n_long / m
    short_thr = n_short / m
    long_keep = long_thr - buffer
    short_keep = short_thr + buffer
    wl = gross * 0.5 / n_long
    ws = -gross * 0.5 / n_short
    filled = np.full((n, m), np.nan)
    cur = np.zeros(m)          # 决策时仍持有的仓位（bar r 期间）
    entry = np.full(m, -10**9)
    for r in range(n):
        if mask[r] and np.isfinite(R[r]).sum() >= max(n_long, n_short):
            ri = R[r]
            held_long = cur > 0
            held_short = cur < 0
            held_any = held_long | held_short
            age = r - entry + 1
            keep_long = np.zeros(m, dtype=bool)
            keep_short = np.zeros(m, dtype=bool)
            for j in range(m):
                if held_long[j]:
                    if (np.isfinite(ri[j]) and ri[j] > long_keep) or (age[j] < min_hold):
                        keep_long[j] = True
                elif held_short[j]:
                    if (np.isfinite(ri[j]) and ri[j] <= short_keep + 1e-12) or (age[j] < min_hold):
                        keep_short[j] = True
            # 平仓后的组合（旧仓）：保留者原权重不变，退出者清零
            old_keep = np.zeros(m)
            old_keep[keep_long] = wl
            old_keep[keep_short] = ws
            after_entry = old_keep.copy()
            # 补位：用通过入场阈值、当前未持有的标的填满
            slots_l = n_long - int(keep_long.sum())
            if slots_l > 0:
                cand = [j for j in range(m) if (not held_any[j]) and np.isfinite(ri[j]) and ri[j] > long_thr + 1e-12]
                cand.sort(key=lambda j: -ri[j])
                new_l = cand[:slots_l]
                after_entry[new_l] = wl
            else:
                new_l = []
            slots_s = n_short - int(keep_short.sum())
            if slots_s > 0:
                cand = [j for j in range(m) if (not held_any[j]) and np.isfinite(ri[j]) and ri[j] <= short_thr + 1e-12]
                cand.sort(key=lambda j: ri[j])
                new_s = cand[:slots_s]
                after_entry[new_s] = ws
            else:
                new_s = []
            # 平仓在 open[r+1]：w[r] = old_keep（新仓尚未进）；开仓在 open[r+2]：w[r+1] = after_entry
            filled[r] = old_keep
            if r + 1 < n:
                filled[r + 1] = after_entry
            # 更新持有与入场时点（新仓首根持有 bar 为 r+2）
            for j in new_l + new_s:
                entry[j] = r + 2
            for j in range(m):
                if after_entry[j] == 0:
                    entry[j] = -10**9
            cur = after_entry
    out = pd.DataFrame(filled, index=rank.index, columns=rank.columns)
    return out.ffill().fillna(0.0)


def trend_scale(ma=150, s_dn=0.3, confirm=1):
    ma_s = btc_d.rolling(ma).mean()
    above = btc_d > ma_s
    valid = ma_s.notna()
    up_c = above.rolling(confirm).min().shift(1) == 1
    dn_c = above.rolling(confirm).max().shift(1) == 0
    valid_s = valid.shift(1) & (above.rolling(confirm).count().shift(1) >= confirm)
    s = pd.Series(1.0, index=close_d.index)
    s[up_c & valid_s] = 1.0
    s[dn_c & valid_s] = s_dn
    return s


rows = []
print("== H1: 两阶段时序（与 Ep013 当前实现一致），无 buffer ==")
for k, hours in [(3, 12), (6, 24), (12, 48), (18, 72), (42, 168)]:
    Wb = twostage_weights(rank, 3, 3, buffer=0.0, min_hold=0, k=k, phase=0)
    r = L.evaluate(f"twostage_base_{hours}h", Wb, d=d)
    rows.append(r)
    print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

print("\n== H2: 两阶段时序 + 滞后带 b=0.10（槽位上限）==")
for k, hours in [(3, 12), (6, 24), (12, 48), (18, 72), (42, 168)]:
    for b in [0.05, 0.10, 0.15]:
        Wh = twostage_weights(rank, 3, 3, buffer=b, min_hold=0, k=k, phase=0)
        r = L.evaluate(f"twostage_hyst_b{b:.2f}_{hours}h", Wh, d=d)
        rows.append(r)
        print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

print("\n== H3: 两阶段 + hyst b=0.10 + BTC MA150 趋势降仓（post-hoc 缩放）==")
s = trend_scale(150, 0.3, 1)
for k, hours in [(3, 12), (6, 24), (12, 48), (42, 168)]:
    Wh = twostage_weights(rank, 3, 3, buffer=0.10, min_hold=0, k=k, phase=0)
    Wt = L.apply_daily_scale(Wh, s)
    r = L.evaluate(f"twostage_hyst_b10_trend150_{hours}h", Wt, d=d)
    rows.append(r)
    print(L.fmt(r), "| yr:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

L.save(rows, "exp_h_twostage.csv")
print("\nsaved", len(rows))
