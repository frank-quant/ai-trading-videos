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
rank = C.xs_rank((close / close.shift(84) - 1) / vol)
tsE2 = E.tsmom_bars("4h", "E2").reindex(index=rank.index, columns=rank.columns)
ts30 = E.tsmom_bars("4h", "30/5").reindex(index=rank.index, columns=rank.columns)
segs = [("2021", "2021-01-01", "2022-01-01"), ("2022", "2022-01-01", "2023-01-01"),
        ("2023", "2023-01-01", "2024-01-01"), ("2024H1", "2024-01-01", "2024-07-01"),
        ("2024H2", "2024-07-01", "2025-01-01"), ("2025H1", "2025-01-01", "2025-06-30")]


def go(label, sig, gross=0.5, off=0.3):
    gs = pd.Series(np.where(reg.to_numpy(), off, 1.0), index=open_px.index) * gross
    sim = E.simulate_ft(sig, open_px, close, fb, fe, target_gross=gross, max_slots=6,
                        high_px=high, low_px=low, gross_series=gs)
    res = E.eval_ft(sim, label)
    sub = [C.seg_metrics(sim["daily"], pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC"))["sharpe"] for _, a, b in segs]
    print(E.fmt_ft(res) + f" | loss {res['loss']:.2f}")
    print("    sub:", " ".join(f"{nm}={v:.2f}" for (nm, _, _), v in zip(segs, sub)))
    return res


print("=== A single-phase every bar, avoid_flip False vs True ===")
go("A flip", E.make_hyst_signals(rank, 3, 3, 5, 5))
go("A noflip", E.make_hyst_signals(rank, 3, 3, 5, 5, avoid_flip=True))

print("\n=== B two-phase 12h ===")
reb12 = E.rebalance_mask(open_px.index, 720)
for g in [0.5, 0.9]:
    go(f"B 12h g{g}", E.make_hyst_signals(rank, 3, 3, 5, 5, reb=reb12, two_phase=True), gross=g)

print("\n=== C two-phase 24h ===")
reb24 = E.rebalance_mask(open_px.index, 1440)
for g in [0.5, 0.9]:
    go(f"C 24h g{g}", E.make_hyst_signals(rank, 3, 3, 5, 5, reb=reb24, two_phase=True), gross=g)

print("\n=== TSMOM filters ===")
for nm, ts in [("E2", tsE2), ("30/5", ts30)]:
    print("-- A noflip +", nm)
    go(f"A noflip+{nm}", E.make_hyst_signals(rank, 3, 3, 5, 5, avoid_flip=True,
                                              entry_ok_long=ts > 0, entry_ok_short=ts < 0))
    print("-- B 12h g0.5 +", nm)
    go(f"B12 g0.5+{nm}", E.make_hyst_signals(rank, 3, 3, 5, 5, reb=reb12, two_phase=True,
                                             entry_ok_long=ts > 0, entry_ok_short=ts < 0))
    print("-- B 12h g0.9 +", nm)
    go(f"B12 g0.9+{nm}", E.make_hyst_signals(rank, 3, 3, 5, 5, reb=reb12, two_phase=True,
                                             entry_ok_long=ts > 0, entry_ok_short=ts < 0), gross=0.9)
