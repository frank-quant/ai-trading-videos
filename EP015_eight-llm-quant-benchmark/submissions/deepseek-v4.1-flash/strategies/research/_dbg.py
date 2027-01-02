import sys; sys.path.insert(0, "strategies/research")
import pandas as pd, numpy as np, common as C
o = C.load_ohlcv("1d"); close, open_px = o["close"], o["open"]
print("close tail", close.iloc[-2:, :3])
mom = close.shift(45)/close.shift(20)-1
r = close.pct_change(); score = mom/(r.rolling(20).std())
rank = C.xs_rank(score); w = C.weights_from_rank(rank, 5, 5, gross=1.0)
sim = C.simulate(w, open_px)
print("weights row sample sum", w.sum(axis=1).describe())
print("gross sum", sim["gross"].sum(), "cost sum", sim["cost"].sum())
print("daily mean", sim["daily"].mean(), "std", sim["daily"].std(), "ann", sim["daily"].mean()*365)
print("nonzero days", (sim["daily"]!=0).sum(), "of", len(sim["daily"]))
print("gross daily mean", sim["daily_gross"].mean()*365, "daily gross std", sim["daily_gross"].std()*np.sqrt(365))
print(sim["daily"].describe())
print("held sample", sim["held"].iloc[200:203, :5])
print("ret sample", (open_px.pct_change().shift(-1)).iloc[200:203, :5])
