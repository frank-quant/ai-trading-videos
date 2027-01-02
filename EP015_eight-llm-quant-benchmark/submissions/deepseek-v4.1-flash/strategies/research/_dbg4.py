import sys, time
sys.path.insert(0, "strategies/research")
import pandas as pd, numpy as np, common as C, engine as E
def log(*a): print(*a, flush=True)
o = C.load_ohlcv("4h"); close, open_px = o["close"], o["open"]
r = close.pct_change(); vol = r.rolling(120).std(); score = (close/close.shift(84)-1)/vol
rank = C.xs_rank(score)
log("rank stats", rank.max().max(), rank.notna().sum().sum())
reb = E.rebalance_mask(open_px.index, 1440)
t0=time.time(); tgt_l = rank > 0.85; log("tgt_l", round(time.time()-t0,2), int(tgt_l.sum().sum()))
t0=time.time(); x = tgt_l.shift(1, fill_value=False); log("shift df", round(time.time()-t0,2))
t0=time.time(); y = reb.shift(1, fill_value=False); log("shift series", round(time.time()-t0,2), int(y.sum()))
t0=time.time(); z = x & y; log("and", round(time.time()-t0,2), int(z.sum().sum()))
t0=time.time(); z2 = x & y.to_numpy()[:, None]; log("and numpy", round(time.time()-t0,2), int(z2.sum().sum()))
t0=time.time(); reb2 = reb.reindex(rank.index).fillna(False).astype(bool); log("reindex", round(time.time()-t0,2), int(reb2.sum()))
print(reb.index[:3], rank.index[:3], reb.index.equals(rank.index))
