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
dclose = C.load_panel("1d", "close")


def ts_single(n, sk):
    tgt = np.sign(dclose.shift(sk) / dclose.shift(n) - 1.0)
    return E.daily_signal_to_bars(tgt, "4h").reindex(index=rank_m.index, columns=rank_m.columns)


ts = {f"{n}/{sk}": ts_single(n, sk) for n, sk in [(30, 5), (40, 6), (50, 8), (60, 10), (90, 15), (120, 20)]}
ts["E2"] = E.tsmom_bars("4h", "E2").reindex(index=rank_m.index, columns=rank_m.columns)
segs = [("2021", "2021-01-01", "2022-01-01"), ("2022", "2022-01-01", "2023-01-01"),
        ("2023", "2023-01-01", "2024-01-01"), ("2024H1", "2024-01-01", "2024-07-01"),
        ("2024H2", "2024-07-01", "2025-01-01"), ("2025H1", "2025-01-01", "2025-06-30")]


def go(label, eok, eoks, rank=None, off=0.3, gross=0.5):
    if rank is None:
        rank = rank_m
    sig = E.make_hyst_signals(rank, 3, 3, 5, 5, entry_ok_long=eok, entry_ok_short=eoks)
    gs = pd.Series(np.where(reg.to_numpy(), off, 1.0), index=open_px.index) * gross
    sim = E.simulate_ft(sig, open_px, close, fb, fe, target_gross=gross, max_slots=6,
                        high_px=high, low_px=low, gross_series=gs)
    res = E.eval_ft(sim, label)
    sub = [C.seg_metrics(sim["daily"], pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC"))["sharpe"] for _, a, b in segs]
    print(f"{label:>28s} | EP004 {res['train']['ep004_sharpe']:.2f}/{res['valid']['ep004_sharpe']:.2f} loss {res['loss']:.2f} "
          f"| eqSh {res['train']['sharpe']:.2f}/{res['valid']['sharpe']:.2f} | MDD {res['train']['max_drawdown']*100:.1f}/{res['valid']['max_drawdown']*100:.1f} "
          f"| n {res.get('n_train')}/{res.get('n_valid')} TO {res['train']['turnover_per_year']:.0f}/{res['valid']['turnover_per_year']:.0f} | "
          + " ".join(f"{v:.2f}" for v in sub) + f" | min {min(sub):.2f}")
    return res


print("long filter E2 / 30-5, short filter variants")
for lf in ["E2", "30/5"]:
    for sf in ["E2", "30/5", "40/6", "50/8", "60/10", "90/15", "120/20"]:
        go(f"L={lf} S={sf}", ts[lf] > 0, ts[sf] < 0)
print("\nlong-only reference")
go("L=E2 S=none", ts["E2"] > 0, None)
go("L=30/5 S=none", ts["30/5"] > 0, None)
go("no filter", None, None)
