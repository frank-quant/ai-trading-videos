import sys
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
rank_m = C.xs_rank((close / close.shift(84) - 1) / vol)


def ts_custom(n, sk):
    dclose = C.load_panel("1d", "close")
    tgt = np.sign(dclose.shift(sk) / dclose.shift(n) - 1.0)
    return E.daily_signal_to_bars(tgt, "4h").reindex(index=rank_m.index, columns=rank_m.columns)


def run(label, rank, eok=None, eoks=None, gross=0.5, off=0.3, gcoef=None, n=3, ex=5):
    sig = E.make_hyst_signals(rank, n, n, ex, ex, entry_ok_long=eok, entry_ok_short=eoks)
    gs = pd.Series(np.where(reg.to_numpy(), off, 1.0), index=open_px.index) * gross
    if gcoef is not None:
        gs = gs * gcoef
    sim = E.simulate_ft(sig, open_px, close, fb, fe, target_gross=gross, max_slots=2 * n,
                        high_px=high, low_px=low, gross_series=gs)
    res = E.eval_ft(sim, label)
    segs = [("2021", "2021-01-01", "2022-01-01"), ("2022", "2022-01-01", "2023-01-01"),
            ("2023", "2023-01-01", "2024-01-01"), ("2024H1", "2024-01-01", "2024-07-01"),
            ("2024H2", "2024-07-01", "2025-01-01"), ("2025H1", "2025-01-01", "2025-06-30")]
    sub = [C.seg_metrics(sim["daily"], pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC"))["sharpe"] for _, a, b in segs]
    print(E.fmt_ft(res) + f" | loss {res['loss']:.2f}")
    print("    subperiod EP004:", " ".join(f"{nm}={v:.2f}" for (nm, _, _), v in zip(segs, sub)))
    return res, sim


ts = {nm: ts_custom(n, sk) for nm, (n, sk) in
      {"20/4": (20, 4), "25/4": (25, 4), "30/5": (30, 5), "40/6": (40, 6), "50/8": (50, 8)}.items()}
for nm, preset in [("E2", "E2"), ("30/5", "30/5")]:
    t = E.tsmom_bars("4h", preset).reindex(index=rank_m.index, columns=rank_m.columns)
    ts[nm] = t

print("=== A. base ===")
run("base", rank_m)
print("\n=== B. TSMOM entry filters ===")
for nm in ["20/4", "25/4", "30/5", "40/6", "50/8", "E2"]:
    t = ts[nm]
    run(f"filter {nm}", rank_m, eok=t > 0, eoks=t < 0)

print("\n=== C. TSMOM(30/5) + funding overlay ===")
fr = E.funding_roll("4h", 7).iloc[S]; rank_f = C.xs_rank(fr)
for lam in [0.15, 0.25, 0.35]:
    rank_c = C.xs_rank(rank_m - lam * rank_f)
    run(f"ts30/5 + fund lam{lam}", rank_c, eok=ts["30/5"] > 0, eoks=ts["30/5"] < 0)

print("\n=== D. TSMOM(30/5) + vol target ===")
for tv, win in [(0.35, 30), (0.5, 30), (0.35, 60)]:
    g = E.market_vol_target("4h", tv, win).iloc[S]
    run(f"ts30/5 + vt{tv}/{win}", rank_m, eok=ts["30/5"] > 0, eoks=ts["30/5"] < 0, gcoef=g)

print("\n=== E. TSMOM(30/5) filter with tsmom weight in score? ===")
t30 = ts["30/5"]
rank_t = C.xs_rank(rank_m + 0.0)
# (placeholder) 
