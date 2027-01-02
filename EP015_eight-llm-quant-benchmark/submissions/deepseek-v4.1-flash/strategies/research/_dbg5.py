import sys; sys.path.insert(0, "strategies/research")
import pandas as pd, numpy as np, common as C, engine as E
o = C.load_ohlcv("4h"); close, open_px = o["close"], o["open"]
r = close.pct_change(); vol = r.rolling(120).std(); score = (close/close.shift(84)-1)/vol
rank = C.xs_rank(score)
fb, fe = E.funding_tables("4h")
reb = E.rebalance_mask(open_px.index, 1440)
sig = E.make_xs_signals(rank, 3, 3, reb, two_phase=True)
sim = E.simulate_ft(sig, open_px, close, fb, fe, target_gross=0.9, max_slots=6)
tdf = sim["trades"]
print(tdf.head(12).to_string())
print("stakes", tdf["stake"].describe())
print("equity head/tail", sim["equity"].head(5).tolist(), sim["equity"].tail(5).tolist())
eq = sim["equity"]
dd = eq/eq.cummax()-1
print("maxdd", dd.min(), "at", dd.idxmin())
# concurrent positions from trade intervals
events=[]
for _,t in tdf.iterrows():
    events.append((pd.Timestamp(t["open_date"]), 1)); events.append((pd.Timestamp(t["close_date"]), -1))
ev = pd.DataFrame(events, columns=["d","v"]).sort_values(["d","v"]).groupby("d")["v"].sum().cumsum()
print("max concurrent", ev.max(), "at", ev.idxmax(), "neg?", ev.min())
# trade pnl by side
print(tdf.groupby("side")["profit_abs"].agg(["count","sum","mean"]))
print("largest wins", tdf.nlargest(5,"profit_abs")[["pair","side","open_date","close_date","profit_abs"]].to_string())
print("largest losses", tdf.nsmallest(5,"profit_abs")[["pair","side","open_date","close_date","profit_abs"]].to_string())
