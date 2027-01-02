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
rank_m = C.xs_rank((close / close.shift(84) - 1) / vol)
tsE2 = E.tsmom_bars("4h", "E2").reindex(index=rank_m.index, columns=rank_m.columns)
ts30 = E.tsmom_bars("4h", "30/5").reindex(index=rank_m.index, columns=rank_m.columns)
segs = [("2021", "2021-01-01", "2022-01-01"), ("2022", "2022-01-01", "2023-01-01"),
        ("2023", "2023-01-01", "2024-01-01"), ("2024H1", "2024-01-01", "2024-07-01"),
        ("2024H2", "2024-07-01", "2025-01-01"), ("2025H1", "2025-01-01", "2025-06-30")]


def go(label, rank, eok=None, eoks=None, gross=0.5, off=0.3, n=3, ex=5, reb=None, two=False):
    sig = E.make_hyst_signals(rank, n, n, ex, ex, entry_ok_long=eok, entry_ok_short=eoks, reb=reb, two_phase=two)
    gs = pd.Series(np.where(reg.to_numpy(), off, 1.0), index=open_px.index) * gross
    sim = E.simulate_ft(sig, open_px, close, fb, fe, target_gross=gross, max_slots=2 * n,
                        high_px=high, low_px=low, gross_series=gs)
    res = E.eval_ft(sim, label)
    sub = [C.seg_metrics(sim["daily"], pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC"))["sharpe"] for _, a, b in segs]
    print(E.fmt_ft(res) + f" | loss {res['loss']:.2f} | minSub {min(sub):.2f}")
    print("    sub:", " ".join(f"{v:.2f}" for v in sub), " | long/short valid pnl:", f"{res['valid'].get('long_pnl',0):.0f}/{res['valid'].get('short_pnl',0):.0f}")
    return res


print("=== 1. TSMOM as score tilt (rank_m + w*ts) ===")
for nm, ts in [("E2", tsE2), ("30/5", ts30)]:
    for w in [0.1, 0.2, 0.3, 0.5, 0.8]:
        rank = C.xs_rank(rank_m + w * ts)
        go(f"tilt {nm} w{w}", rank)

print("\n=== 2. one-sided TSMOM entry filter (A, single-phase) ===")
for nm, ts in [("E2", tsE2), ("30/5", ts30)]:
    go(f"long-only filter {nm}", rank_m, eok=ts > 0)
    go(f"short-only filter {nm}", rank_m, eoks=ts < 0)
    go(f"both filter {nm}", rank_m, eok=ts > 0, eoks=ts < 0)

print("\n=== 3. exit_top variants with E2 filter ===")
for ex in [5, 6, 7]:
    go(f"A+E2 ex{ex}", rank_m, eok=tsE2 > 0, eoks=tsE2 < 0, ex=ex)
for ex in [5, 6]:
    go(f"A+E2 long-only ex{ex}", rank_m, eok=tsE2 > 0, ex=ex)

print("\n=== 4. 12h two-phase + E2 filter + exit_top ===")
reb12 = E.rebalance_mask(open_px.index, 720)
for ex in [5, 6]:
    go(f"B12+E2 ex{ex}", rank_m, eok=tsE2 > 0, eoks=tsE2 < 0, ex=ex, reb=reb12, two=True)
    go(f"B12+E2 long-only ex{ex}", rank_m, eok=tsE2 > 0, ex=ex, reb=reb12, two=True)
