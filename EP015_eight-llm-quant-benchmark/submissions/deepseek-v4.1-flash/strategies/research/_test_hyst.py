import sys, time
sys.path.insert(0, "strategies/research")
import pandas as pd, numpy as np, common as C, engine as E

o = C.load_ohlcv("4h"); close, open_px, high, low = o["close"], o["open"], o["high"], o["low"]
fb, fe = E.funding_tables("4h")
r = close.pct_change(); vol = r.rolling(120).std()
score = (close / close.shift(84) - 1) / vol
rank = C.xs_rank(score)

# 1) scheduled baseline for reference
reb = E.rebalance_mask(open_px.index, 1440)
sig_s = E.make_xs_signals(rank, 3, 3, reb, two_phase=True)
sim = E.simulate_ft(sig_s, open_px, close, fb, fe, target_gross=0.9, max_slots=6, high_px=high, low_px=low)
print(E.fmt_ft(E.eval_ft(sim, "sched 24h n3/3 g0.9")))

# 2) hyst
sig = E.make_hyst_signals(rank, 3, 3, 5, 5)
for gross in [0.9, 0.5]:
    for pair_order in [True, False]:
        sim = E.simulate_ft(sig, open_px, close, fb, fe, target_gross=gross, max_slots=6,
                            high_px=high, low_px=low, ft_pair_order=pair_order)
        res = E.eval_ft(sim, f"hyst3/5 g{gross} po{int(pair_order)}")
        print(E.fmt_ft(res) + f" | finaleq {sim['final_equity']:.0f}")
