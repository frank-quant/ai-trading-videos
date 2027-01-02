import sys
sys.path.insert(0, "strategies/research")
import pandas as pd, numpy as np, common as C, engine as E

o = C.load_ohlcv("4h")
r = o["close"].pct_change(); vol = r.rolling(120).std()
score = (o["close"] / o["close"].shift(84) - 1) / vol
rank = C.xs_rank(score)
fb, fe = E.funding_tables("4h")
START_BAR = 130
S = slice(START_BAR, None)
open_px, high, low, close = o["open"].iloc[S], o["high"].iloc[S], o["low"].iloc[S], o["close"].iloc[S]
rank = rank.iloc[S]; fb = fb.iloc[S]; fe = fe.iloc[S]


def run(label, sig, gross=0.5, gross_series=None, **kw):
    sim = E.simulate_ft(sig, open_px, close, fb, fe, target_gross=gross, max_slots=6,
                        high_px=high, low_px=low, gross_series=gross_series, **kw)
    res = E.eval_ft(sim, label)
    print(E.fmt_ft(res) + f" | finaleq {sim['final_equity']:.0f}")
    return sim, res


for ma, conf in [(150, 3)]:
    reg = E.btc_regime("4h", ma, conf).iloc[S]
    print(f"regime ma{ma} conf{conf}: off bars {int(reg.sum())}/{len(reg)}")
    base = E.make_hyst_signals(rank, 3, 3, 5, 5)
    run("plain hyst g0.5", base, 0.5)
    gs = pd.Series(np.where(reg.to_numpy(), 0.3, 1.0), index=open_px.index) * 0.5
    run("scale-a off0.3 g0.5", base, 0.5, gross_series=gs)
    sig_r = E.make_hyst_signals(rank, 3, 3, 5, 5, regime_off=reg, regime_reset=True)
    gsr = pd.Series(np.where(reg.to_numpy(), 0.3, 1.0), index=open_px.index) * 0.5
    run("reset-c off0.3 g0.5", sig_r, 0.5, gross_series=gsr)
    run("reset-c off0.3 g0.9", sig_r, 0.9, gross_series=gsr * (0.9 / 0.5))
    run("reset-c off0.0 g0.5", E.make_hyst_signals(rank, 3, 3, 5, 5, regime_off=reg, regime_reset=True), 0.5)
    sig_d = E.make_hyst_signals(rank, 3, 3, 5, 5, regime_off=reg, off_slots_long=1, off_slots_short=1)
    run("slots-d (1/1) g0.5", sig_d, 0.5)
    sig_d2 = E.make_hyst_signals(rank, 3, 3, 5, 5, regime_off=reg, off_slots_long=2, off_slots_short=2)
    run("slots-d (2/2) g0.5", sig_d2, 0.5)
