# -*- coding: utf-8 -*-
"""两相位 24h hyst+trend 候选的邻域：MA/confirm/factor/target_gross/12h。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np
import pandas as pd
import common as C
import engine as E
import engine_overlay as EO
import lab as L

d = L.data("4h")
close, open_px, high_px, low_px = d["close"], d["open"], d["high"], d["low"]
score = L.xs_score(close, 84, 120)
rank = C.xs_rank(score)
fb, fe = E.funding_tables("4h")
btc_d = close.groupby(close.index.floor("D")).last()["BTC"].pct_change()
rows = []
sig_two24 = EO.hyst_signals(rank, 3, 3, 5, 5, 0, 6, 0, 120, True)
sig_two12 = EO.hyst_signals(rank, 3, 3, 5, 5, 0, 3, 0, 120, True)


def gs(off, tg, f):
    so = off.shift(1).fillna(False).astype(bool)
    return pd.Series(np.where(so.to_numpy(), tg * f, tg), index=open_px.index)


def run(name, sig, tg, off, f, po=True):
    g = gs(off, tg, f)
    sim = E.simulate_ft(sig, open_px, close, fb, fe, target_gross=tg, max_slots=6,
                        gross_series=g, ft_pair_order=po, high_px=high_px, low_px=low_px)
    row = EO.summarize(sim, name, target_gross=tg, btc_daily=btc_d, gross_series=g)
    rows.append(row)
    print(EO.fmt_row(row) + f" | below95 {row.get('stake_below_95pct', -1)} avgPos {row.get('avg_positions', np.nan):.2f} beta {row.get('beta_train', np.nan):.2f}/{row.get('beta_valid', np.nan):.2f}")


print("== 两相位 24h hyst+trend(a)：MA × confirm × factor（g0.9, po=True）==")
for ma in [100, 150, 200]:
    for cf in [1, 3]:
        off = E.btc_regime("4h", ma=ma, confirm=cf)
        for f in [0.2, 0.3, 0.5]:
            run(f"two24_MA{ma}_C{cf}_f{f:.1f}_g0.9", sig_two24, 0.9, off, f)
off150 = E.btc_regime("4h", ma=150, confirm=3)
run("two24_MA150_C3_f0.3_g0.5", sig_two24, 0.5, off150, 0.3)
run("two24_MA150_C3_f0.2_g0.5", sig_two24, 0.5, off150, 0.2)
print("\n== 两相位 12h hyst+trend(a) ==")
for f in [0.2, 0.3]:
    run(f"two12_MA150_C3_f{f:.1f}_g0.9", sig_two12, 0.9, off150, f)
    run(f"two12_MA150_C3_f{f:.1f}_g0.5", sig_two12, 0.5, off150, f)
L.save(rows, "f2_robust.csv")
print("saved", len(rows))
