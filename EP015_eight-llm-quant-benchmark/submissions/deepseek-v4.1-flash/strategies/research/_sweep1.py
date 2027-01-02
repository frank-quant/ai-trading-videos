import sys, time, itertools
sys.path.insert(0, "strategies/research")
import pandas as pd, numpy as np, common as C, engine as E

o = C.load_ohlcv("4h")
fb_all, fe_all = E.funding_tables("4h")
START = 130
S = slice(START, None)
open_px, high, low, close = o["open"].iloc[S], o["high"].iloc[S], o["low"].iloc[S], o["close"].iloc[S]
fb, fe = fb_all.iloc[S], fe_all.iloc[S]


def make_rank(mom, vol, skip):
    r = close.pct_change()
    v = r.rolling(vol).std()
    score = (close.shift(skip) / close.shift(skip + mom) - 1) / v
    return C.xs_rank(score)


def run(label, rank, n=3, ex=5, off=0.3, gross=0.5, ma=150, conf=3, mode="scale"):
    reg = E.btc_regime("4h", ma, conf).iloc[S]
    sig = E.make_hyst_signals(rank, n, n, ex, ex)
    if mode == "reset":
        sig = E.make_hyst_signals(rank, n, n, ex, ex, regime_off=reg, regime_reset=True)
    gs = pd.Series(np.where(reg.to_numpy(), off, 1.0), index=open_px.index) * gross
    sim = E.simulate_ft(sig, open_px, close, fb, fe, target_gross=gross, max_slots=2 * n,
                        high_px=high, low_px=low, gross_series=gs)
    return E.eval_ft(sim, label)


t0 = time.time()
rows = []
print("== A. mom x vol x skip sweep (n3/ex5/off0.3/ma150/conf3/g0.5) ==")
for mom, vol, skip in itertools.product([42, 60, 72, 84, 96, 108, 126], [60, 90, 120, 150, 180], [0, 2, 4, 6, 8]):
    rank = make_rank(mom, vol, skip)
    r = run(f"m{mom} v{vol} s{skip}", rank)
    rows.append({"mom": mom, "vol": vol, "skip": skip, "tr": r["train"]["ep004_sharpe"], "va": r["valid"]["ep004_sharpe"],
                 "loss": r["loss"], "eqtr": r["train"]["sharpe"], "eqva": r["valid"]["sharpe"],
                 "mdd_tr": r["train"]["max_drawdown"], "mdd_va": r["valid"]["max_drawdown"], "n": r["n_valid"]})
df = pd.DataFrame(rows)
df.to_csv("strategies/research/_sweep1.csv", index=False)
print("top 20 by loss:")
print(df.sort_values("loss").head(20).to_string(index=False))
print(f"done in {time.time()-t0:.0f}s")

print("\n== B. gross sweep on base (n3/ex5/off0.3/ma150/conf3) ==")
rank = make_rank(84, 120, 0)
for g in [0.3, 0.5, 0.7, 0.9]:
    r = run(f"g{g}", rank, gross=g)
    print(E.fmt_ft(r) + f" | loss {r['loss']:.2f}")

print("\n== C. n / exit_top / off_factor / ma / conf on base ==")
rows2 = []
for n, ex, off, ma, conf in itertools.product([2, 3, 4], [4, 5, 6, 7], [0.0, 0.2, 0.3, 0.5, 1.0], [100, 150, 200], [1, 2, 3]):
    if ex < n:
        continue
    r = run(f"n{n} ex{ex} off{off} ma{ma} c{conf}", rank, n=n, ex=ex, off=off, ma=ma, conf=conf)
    rows2.append({"n": n, "ex": ex, "off": off, "ma": ma, "conf": conf, "tr": r["train"]["ep004_sharpe"],
                  "va": r["valid"]["ep004_sharpe"], "loss": r["loss"], "eqtr": r["train"]["sharpe"], "eqva": r["valid"]["sharpe"],
                  "mdd_tr": r["train"]["max_drawdown"], "mdd_va": r["valid"]["max_drawdown"]})
df2 = pd.DataFrame(rows2)
df2.to_csv("strategies/research/_sweep1b.csv", index=False)
print("top 25 by loss:")
print(df2.sort_values("loss").head(25).to_string(index=False))
print(f"total time {time.time()-t0:.0f}s")
