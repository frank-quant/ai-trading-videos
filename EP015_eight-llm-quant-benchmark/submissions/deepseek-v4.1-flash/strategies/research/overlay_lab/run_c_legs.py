# -*- coding: utf-8 -*-
"""多空腿诊断：多空贡献、只做多/只做空、净敞口倾斜、BTC regime 条件表现。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import pandas as pd
import lab as L
import common as C

d = L.data("4h")
close = d["close"]
base_W, rank = L.baseline_weights(close, 3, 3, 1.0)
hyst_W = L.lazy_weights(rank, 3, 3, 0.10, 0, 1)
rows = []

print("== 基线/滞后带：多空腿贡献（2021-01-01..2025-06-29，年化算术）==")
for name, W in [("base", base_W), ("hyst_b10", hyst_W)]:
    r = L.evaluate(name, W, d=d, legs=True, extra=True)
    print(L.fmt(r))
    print("  legs: long %.1f%%/yr (Sh tr %.2f va %.2f) | short %.1f%%/yr (Sh tr %.2f va %.2f) | to %.0f | nf Sh %.2f/%.2f | gross Sh %.2f/%.2f" % (
        r["long_contrib_yr"] * 100, r["long_sh_train"], r["long_sh_valid"],
        r["short_contrib_yr"] * 100, r["short_sh_train"], r["short_sh_valid"],
        r["to_yr"], r["tr_sh_nf"], r["va_sh_nf"], r["tr_sh_gross"], r["va_sh_gross"]))


def tilt(W, Lshare):
    """把多/空两侧总名义分别缩放至 Lshare 与 1-Lshare（gross=1），保持选股不变。"""
    Wl = W.clip(lower=0) * (Lshare / 0.5)
    Ws = W.clip(upper=0) * ((1.0 - Lshare) / 0.5)
    return Wl + Ws


print("\n== C1: 多空名义倾斜（long gross share L，gross=1；L=0.5 为美元中性）==")
for name, W in [("base", base_W), ("hyst", hyst_W)]:
    for Lshare in [0.0, 0.25, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 1.0]:
        W2 = tilt(W, Lshare)
        r = L.evaluate(f"{name}_L{Lshare:.2f}", W2, d=d)
        rows.append(r)
        # 事后 beta / 与 BTC 相关
        sim = C.evaluate(W2, d["open"], funding=d["fund"])["sim"]
        cd = close.groupby(close.index.floor("D")).last()
        btc = cd["BTC"].pct_change()
        df = pd.concat([sim["daily"].rename("s"), btc.rename("b")], axis=1)
        tr = df.loc["2021-01-01":"2024-06-30"].dropna(); va = df.loc["2024-07-01":"2025-06-29"].dropna()
        b_tr = float(np.cov(tr["s"], tr["b"])[0, 1] / np.var(tr["b"], ddof=1))
        b_va = float(np.cov(va["s"], va["b"])[0, 1] / np.var(va["b"], ddof=1))
        r["beta_tr"] = b_tr; r["beta_va"] = b_va
        print(L.fmt(r), f"| beta {b_tr:+.2f}/{b_va:+.2f} | yearly:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

print("\n== C2: 只做多 / 只做空（各自 gross=1）==")
for name, W in [("base", base_W), ("hyst", hyst_W)]:
    for tag, Ls in [("longonly", 1.0), ("shortonly", 0.0)]:
        W2 = tilt(W, Ls)
        r = L.evaluate(f"{name}_{tag}", W2, d=d, legs=False, extra=True)
        rows.append(r)
        sim = C.evaluate(W2, d["open"], funding=d["fund"])["sim"]
        cd = close.groupby(close.index.floor("D")).last(); btc = cd["BTC"].pct_change()
        df = pd.concat([sim["daily"].rename("s"), btc.rename("b")], axis=1)
        tr = df.loc["2021-01-01":"2024-06-30"].dropna(); va = df.loc["2024-07-01":"2025-06-29"].dropna()
        r["beta_tr"] = float(np.cov(tr["s"], tr["b"])[0, 1] / np.var(tr["b"], ddof=1))
        r["beta_va"] = float(np.cov(va["s"], va["b"])[0, 1] / np.var(va["b"], ddof=1))
        print(L.fmt(r), f"| beta {r['beta_tr']:+.2f}/{r['beta_va']:+.2f} | yearly:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

# ---- regime 条件表现（BTC 200d MA）
close_d = close.groupby(close.index.floor("D")).last()
ma200 = close_d["BTC"].rolling(200).mean()
up = (close_d["BTC"] > ma200).shift(1)
print("\n== C3: BTC 200d 趋势 regime 条件日收益（前一交易日收盘判定）==")
for name, W in [("base", base_W), ("hyst", hyst_W)]:
    daily = C.evaluate(W, d["open"], funding=d["fund"])["sim"]["daily"]
    for reg, mask in [("BTC>MA200", up == True), ("BTC<MA200", up == False)]:
        idx = daily.index.intersection(mask[mask].index)
        s = daily.reindex(idx)
        print(f"  {name:6s} {reg:9s}: days {len(s):4d} | mean {s.mean()*365*100:6.1f}%/yr | vol {s.std()*np.sqrt(365)*100:5.1f}% | Sh {s.mean()/s.std()*np.sqrt(365):5.2f} | MDD {(lambda e:(e/e.cummax()-1).min())((1+s).cumprod())*100:5.1f}%")

# 每年处于 down regime 的天数
print("  down-regime days per year:", {tag: int(((up == False) & (up.index >= pd.Timestamp(a, tz='UTC')) & (up.index < pd.Timestamp(b, tz='UTC'))).sum()) for tag, a, b in L.SEGMENTS})

df = L.save(rows, "exp_c_legs.csv")
print("\nsaved", len(df), "rows")
