import sys, time; sys.path.insert(0, "strategies/research")
import pandas as pd, numpy as np, common as C, engine as E
o = C.load_ohlcv("4h"); close, open_px = o["close"], o["open"]
print("index equal", rank_idx:=close.index.equals(open_px.index), close.index[:2], open_px.columns[:3])
r = close.pct_change(); vol = r.rolling(120).std()
score = (close/close.shift(84)-1)/vol
rank = C.xs_rank(score)
print("rank nonnull", rank.notna().sum().sum(), "tail", rank.iloc[-1, :4].tolist())
reb = E.rebalance_mask(open_px.index, 1440)
print("reb sum", reb.sum(), "first reb", reb[reb].index[:3].tolist())
sig = E.make_xs_signals(rank, 3, 3, reb, two_phase=True)
for k,v in sig.items(): print(k, int(v.fillna(0).sum().sum()))
print("enter_long cols", sig["enter_long"].columns[:3], "index", sig["enter_long"].index[:2])
# check one target day
tgt_l = rank > (1-3/20)
print("tgt_l rows", int(tgt_l.sum().sum()), "first true", tgt_l.stack()[lambda s: s].index[:3].tolist())
