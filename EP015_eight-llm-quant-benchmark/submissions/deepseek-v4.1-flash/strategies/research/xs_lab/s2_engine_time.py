# -*- coding: utf-8 -*-
"""单次 engine 计时，定位瓶颈。"""
import os, sys, time
LAB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LAB)
import xslib as X
import engine as E
import common as C

t0 = time.time()
o = X.ohlcv("4h")
score = X.score_mom_vol("4h", 20, 0, 20)
rk = X.cs_rank(score)
fb, fe = X.funding("4h"), X.funding_exact("4h")
print("prep", round(time.time() - t0, 2), flush=True)
for k, two in [(1, False), (14, False)]:
    t1 = time.time()
    reb = X.schedule_mask(rk.index, "4h", k)
    print("mask", k, int(reb.sum()), round(time.time() - t1, 2), flush=True)
    sig = E.make_xs_signals(rk, 4, 4, reb, two_phase=two)
    print("signals", round(time.time() - t1, 2), flush=True)
    sim = E.simulate_ft(sig, o["open"], o["close"], fb, fe, fee=C.FEE, target_gross=0.9, max_slots=8)
    print("sim k", k, "trades", sim["n_trades"], "time", round(time.time() - t1, 2), flush=True)
    r = E.eval_ft(sim, f"k{k}")
    print(E.fmt_ft(r), flush=True)
print("total", round(time.time() - t0, 2))
