import sys
sys.path.insert(0, "strategies/research")
import pandas as pd, numpy as np, common as C, engine as E

o = C.load_ohlcv("4h")
fb_all, fe_all = E.funding_tables("4h")
START = 130
S = slice(START, None)
open_px, high, low, close = o["open"].iloc[S], o["high"].iloc[S], o["low"].iloc[S], o["close"].iloc[S]
fb, fe = fb_all.iloc[S], fe_all.iloc[S]
reg150 = E.btc_regime("4h", 150, 3).iloc[S]
r = close.pct_change(); vol = r.rolling(120).std()
rank_m = C.xs_rank((close / close.shift(84) - 1) / vol)
tsE2 = E.tsmom_bars("4h", "E2").reindex(index=rank_m.index, columns=rank_m.columns)
segs = [("2021", "2021-01-01", "2022-01-01"), ("2022", "2022-01-01", "2023-01-01"),
        ("2023", "2023-01-01", "2024-01-01"), ("2024H1", "2024-01-01", "2024-07-01"),
        ("2024H2", "2024-07-01", "2025-01-01"), ("2025H1", "2025-01-01", "2025-06-30")]


def go(label, off=0.3, gross=0.5, ex=5, n=3, ts=tsE2, ma=150, conf=3):
    reg = E.btc_regime("4h", ma, conf).iloc[S]
    sig = E.make_hyst_signals(rank_m, n, n, ex, ex, entry_ok_long=ts > 0, entry_ok_short=ts < 0)
    gs = pd.Series(np.where(reg.to_numpy(), off, 1.0), index=open_px.index) * gross
    sim = E.simulate_ft(sig, open_px, close, fb, fe, target_gross=gross, max_slots=2 * n,
                        high_px=high, low_px=low, gross_series=gs)
    res = E.eval_ft(sim, label)
    sub = [C.seg_metrics(sim["daily"], pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC"))["sharpe"] for _, a, b in segs]
    print(f"{label:>22s} | EP004 {res['train']['ep004_sharpe']:.2f}/{res['valid']['ep004_sharpe']:.2f} loss {res['loss']:.2f} "
          f"| eqSh {res['train']['sharpe']:.2f}/{res['valid']['sharpe']:.2f} | AR {res['train']['ann_return']*100:.1f}/{res['valid']['ann_return']*100:.1f} "
          f"| MDD {res['train']['max_drawdown']*100:.1f}/{res['valid']['max_drawdown']*100:.1f} | n {res.get('n_train')}/{res.get('n_valid')} | "
          + " ".join(f"{v:.2f}" for v in sub) + f" | min {min(sub):.2f}")
    return res


for off in [0.0, 0.2, 0.25, 0.3, 0.4, 0.5, 1.0]:
    go(f"E2 off{off}", off=off)
print()
for gross in [0.4, 0.5, 0.6, 0.7]:
    go(f"E2 off0.3 g{gross}", off=0.3, gross=gross)
print()
for n, ex in [(2, 5), (3, 4), (3, 5), (3, 6), (4, 5), (4, 6), (2, 4)]:
    go(f"E2 n{n} ex{ex}", n=n, ex=ex)
print()
for ma, conf in [(100, 2), (100, 3), (150, 2), (150, 3), (200, 3), (150, 1)]:
    go(f"E2 ma{ma} c{conf}", ma=ma, conf=conf)
