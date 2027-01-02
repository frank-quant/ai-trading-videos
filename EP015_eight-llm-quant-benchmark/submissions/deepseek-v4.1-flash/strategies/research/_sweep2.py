import sys, itertools
sys.path.insert(0, "strategies/research")
import pandas as pd, numpy as np, common as C, engine as E

o = C.load_ohlcv("4h")
fb_all, fe_all = E.funding_tables("4h")
START = 130
S = slice(START, None)
open_px, high, low, close = o["open"].iloc[S], o["high"].iloc[S], o["low"].iloc[S], o["close"].iloc[S]
fb, fe = fb_all.iloc[S], fe_all.iloc[S]
reg = E.btc_regime("4h", 150, 3).iloc[S]

r = close.pct_change(); vol = r.rolling(120).std()
base_score = (close / close.shift(84) - 1) / vol
rank_m = C.xs_rank(base_score)


def eval_sig(label, rank, gross=0.5, off=0.3, gcoef=None, eok=None, hok=None, eoks=None, hoks=None, n=3, ex=5):
    sig = E.make_hyst_signals(rank, n, n, ex, ex, entry_ok_long=eok, entry_ok_short=eoks,
                              hold_ok_long=hok, hold_ok_short=hoks)
    gs = pd.Series(np.where(reg.to_numpy(), off, 1.0), index=open_px.index) * gross
    if gcoef is not None:
        gs = gs * gcoef
    sim = E.simulate_ft(sig, open_px, close, fb, fe, target_gross=gross, max_slots=2 * n,
                        high_px=high, low_px=low, gross_series=gs)
    res = E.eval_ft(sim, label)
    return res, sim


print("== 1. funding factor overlay: score=rank(mom_vol) - lam*rank(funding) ==")
rows = []
for lam, win in itertools.product([0.0, 0.25, 0.5, 0.75, 1.0, 1.5], [3, 7, 14]):
    fr = E.funding_roll("4h", win).iloc[S]
    rank_f = C.xs_rank(fr)
    rank = C.xs_rank(rank_m - lam * rank_f)
    res, _ = eval_sig(f"lam{lam} w{win}", rank)
    rows.append({"lam": lam, "win": win, "tr": res["train"]["ep004_sharpe"], "va": res["valid"]["ep004_sharpe"],
                 "loss": res["loss"], "eqtr": res["train"]["sharpe"], "eqva": res["valid"]["sharpe"],
                 "mdd_tr": res["train"]["max_drawdown"], "mdd_va": res["valid"]["max_drawdown"]})
df = pd.DataFrame(rows)
print(df.sort_values("loss").to_string(index=False))
df.to_csv("strategies/research/_sweep2_funding.csv", index=False)

print("\n== 2. TSMOM filter ==")
rank0 = rank_m
for preset in ["30/5", "E2"]:
    tsdf = E.tsmom_bars("4h", preset).reindex(index=rank0.index, columns=rank0.columns)
    variants = {
        "filter": dict(eok=tsdf > 0, eoks=tsdf < 0),
        "filter+hold": dict(eok=tsdf > 0, eoks=tsdf < 0, hok=tsdf >= 0, hoks=tsdf <= 0),
        "hold-only": dict(hok=tsdf >= 0, hoks=tsdf <= 0),
    }
    for vn, kw in variants.items():
        res, _ = eval_sig(f"ts{preset} {vn}", rank0, **kw)
        print(E.fmt_ft(res))

print("\n== 3. market vol targeting (entry scaling) ==")
for tv, win in itertools.product([0.25, 0.35, 0.5], [30, 60]):
    g = E.market_vol_target("4h", tv, win).iloc[S]
    res, _ = eval_sig(f"vt tv{tv} w{win}", rank0, gcoef=g)
    print(E.fmt_ft(res) + f" | g mean {g.mean():.2f}")

print("\n== 4. funding best + vol target ==")
fr = E.funding_roll("4h", 7).iloc[S]
rank_f = C.xs_rank(fr)
rank_c = C.xs_rank(rank_m - 0.5 * rank_f)
for tv, win in [(0.35, 60), (0.5, 60), (0.35, 30)]:
    g = E.market_vol_target("4h", tv, win).iloc[S]
    res, _ = eval_sig(f"fund.5+vt{tv}-{win}", rank_c, gcoef=g)
    print(E.fmt_ft(res))
