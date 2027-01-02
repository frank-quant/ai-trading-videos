import sys, time; sys.path.insert(0, "strategies/research")
import pandas as pd, numpy as np, common as C, engine as E
o = C.load_ohlcv("4h"); close, open_px = o["close"], o["open"]
fb, fe = E.funding_tables("4h")
print("funding loaded", fb.shape, "sum abs", fb.abs().sum().sum())
r = close.pct_change(); vol = r.rolling(120).std()
score = (close/close.shift(84)-1)/vol
rank = C.xs_rank(score)
t0=time.time()
for interval in [1440]:
    for nl in [3]:
        sim = E.run_xs(rank, open_px, close, nl, nl, interval, two_phase=True, fund_bar=fb, fund_exact=fe)
        res = E.eval_ft(sim, f"L84 v120 n{nl}/{nl} {interval}m")
        print(E.fmt_ft(res), "time", round(time.time()-t0,2))
        print({k: round(v,3) for k,v in res["train"].items() if isinstance(v,(int,float))})
        print({k: round(v,3) for k,v in res["valid"].items() if isinstance(v,(int,float))})
        print("final equity", round(sim["final_equity"],1))
        print(sim["trades"].head(3).to_string())
        print("funding total", sim["trades"]["funding"].sum(), "fees", sim["trades"]["fees"].sum())
