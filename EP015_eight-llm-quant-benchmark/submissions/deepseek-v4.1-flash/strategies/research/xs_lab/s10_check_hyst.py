# -*- coding: utf-8 -*-
"""对比 make_xs_signals(1ph,无buffer) 与 make_hyst_signals(exit_top=n) 在 engine 中的差异。"""
import os, sys
LAB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LAB)
import numpy as np
import pandas as pd
import xslib as X
import factors as F
import engine as E
import common as C

tf = "4h"
rk = X.cs_rank(F.get_factor(tf, "comp_resid14_carry7_r"))
oo = X.ohlcv(tf)
fb, fe = X.funding(tf), X.funding_exact(tf)
k, n, p = 7, 4, 2
reb = X.schedule_mask(rk.index, tf, k, phase=p)
s1 = E.make_xs_signals(rk, n, n, reb, two_phase=False)
s2 = E.make_hyst_signals(rk, n, n, n, n, reb=reb)
for nm in ["enter_long", "enter_short", "exit_long", "exit_short"]:
    a, b = s1[nm], s2[nm]
    print(nm, "xs", int(a.to_numpy().sum()), "hyst", int(b.to_numpy().sum()),
          "diff", int((a.to_numpy() != b.to_numpy()).sum()))
sim1 = E.simulate_ft(s1, oo["open"], oo["close"], fb, fe, target_gross=0.9, max_slots=2 * n)
sim2 = E.simulate_ft(s2, oo["open"], oo["close"], fb, fe, target_gross=0.9, max_slots=2 * n)
r1, r2 = E.eval_ft(sim1), E.eval_ft(sim2)
print("xs  ", E.fmt_ft(r1))
print("hyst", E.fmt_ft(r2))
print("trades", sim1["n_trades"], sim2["n_trades"])
# 找出第一个不同的 enter/exit 时点
for nm in ["enter_long", "enter_short", "exit_long", "exit_short"]:
    d = np.argwhere(s1[nm].to_numpy() != s2[nm].to_numpy())
    if len(d):
        print(nm, "first diffs (bar, col):", [(str(rk.index[i]), rk.columns[j]) for i, j in d[:8]])
