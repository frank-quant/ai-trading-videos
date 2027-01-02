import sys, time
sys.path.insert(0, "strategies/research")
import pandas as pd, numpy as np, common as C, engine as E


def log(*a):
    print(*a)


t0 = time.time(); o = C.load_ohlcv("4h"); close, open_px = o["close"], o["open"]; log("load", round(time.time() - t0, 2))
t0 = time.time(); r = close.pct_change(); vol = r.rolling(120).std(); score = (close / close.shift(84) - 1) / vol; log("score", round(time.time() - t0, 2))
t0 = time.time(); rank = C.xs_rank(score); log("rank", round(time.time() - t0, 2))
t0 = time.time(); reb = E.rebalance_mask(open_px.index, 1440); log("reb", round(time.time() - t0, 2), int(reb.sum()))
t0 = time.time(); sig = E.make_xs_signals(rank, 3, 3, reb, two_phase=True); log("sig", round(time.time() - t0, 2), {k: int(v.fillna(0).sum().sum()) for k, v in sig.items()})
t0 = time.time(); fb, fe = E.funding_tables("4h"); log("funding_tables", round(time.time() - t0, 2))
t0 = time.time(); sim = E.simulate_ft(sig, open_px, close, fb, fe, target_gross=0.9, max_slots=6); log("simulate", round(time.time() - t0, 2), sim["n_trades"])
t0 = time.time(); res = E.eval_ft(sim, "x"); log("eval", round(time.time() - t0, 2))
log(E.fmt_ft(res))
