# -*- coding: utf-8 -*-
"""基线核对：4h 20币 vol-adjusted 动量 top3/bottom3，每 bar 调仓，gross=1。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pandas as pd
import lab as L

d = L.data("4h")
close = d["close"]
w, rank = L.baseline_weights(close, n_long=3, n_short=3, gross=1.0)
(L.LAB / "results").mkdir(exist_ok=True)

rows = []
# 0) 不含 funding（对齐 xs_4h.csv 首行），用于验证复现
import common as C
r_nofund = C.evaluate(w, d["open"], fee=0.0006, funding=None)
print("no-funding (should match xs_4h.csv: tr 1.1242, va 1.6294, TO 513.7):")
print("  tr_sh=%.4f va_sh=%.4f loss=%.4f to=%.1f" % (r_nofund["train"]["sharpe"], r_nofund["valid"]["sharpe"], r_nofund["loss"], r_nofund["turnover_per_year"]))

for tag, fund in [("fund_common", "common"), ("fund_lag", "alt")]:
    row = L.evaluate(f"base_{tag}", w, fee=0.0006, funding=fund, d=d, yearly=True, legs=True, extra=True)
    rows.append(row)
    print(L.fmt(row))

# 额外：无手续费、但计 funding；以及全毛收益
row_nf = L.evaluate("base_nofee_fundcommon", w, fee=0.0, funding="common", d=d, yearly=True, legs=False, extra=False)
print(L.fmt(row_nf))
rows.append(row_nf)

df = L.save(rows, "baseline.csv")
print("\ncolumns:", list(df.columns))
print("\nyearly Sharpe / MDD (baseline with funding):")
r = rows[1]
for tag, a, b in L.SEGMENTS:
    print(f"  {tag:6s} Sh={r['sh_'+tag]:5.2f} MDD={r['mdd_'+tag]*100:6.1f}%")

# 诊断：平均持仓数、净敞口、换手、多空腿、BTC beta
sim = C.evaluate(w, d["open"], fee=0.0006, funding=d["fund"])["sim"]
held = sim["held"]
print("\navg gross per bar: %.3f  avg net: %.4f" % (held.abs().sum(axis=1).mean(), held.sum(axis=1).mean()))
print("avg daily turnover: %.3f => cost drag/yr %.1f%%" % (sim["turnover"].groupby(sim["turnover"].index.floor("D")).sum().mean(), sim["cost"].mean() * 365 * 100))
print("avg daily funding: %.5f => drag/yr %.1f%%" % (sim["funding"].mean(), sim["funding"].mean() * 365 * 100))
# 每腿平均 funding
print("long funding drag/yr %.1f%% | short funding contribution/yr %.1f%%" % (
    (held.clip(lower=0) * d["fund"]).sum(axis=1).mean() * 365 * 100,
    (held.clip(upper=0) * d["fund"]).sum(axis=1).mean() * 365 * 100))
# 换手分布
print("turnover per year by segment:")
td = sim["turnover"].groupby(sim["turnover"].index.floor("D")).sum()
for tag, a, b in L.SEGMENTS:
    s = td.loc[a:b]
    print(f"  {tag}: {s.mean()*365:6.1f}")
