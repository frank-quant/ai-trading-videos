# -*- coding: utf-8 -*-
"""最终候选的费用敏感度、费用前 Sharpe、funding 影响、持仓统计（engine 口径）。"""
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
off = E.btc_regime("4h", ma=150, confirm=3)
reb12 = E.rebalance_mask(open_px.index, 720)
reb24 = E.rebalance_mask(open_px.index, 1440)


def gs(tg, f=0.3, off_series=None):
    so = (off if off_series is None else off_series).shift(1).fillna(False).astype(bool)
    return pd.Series(np.where(so.to_numpy(), tg * f, tg), index=open_px.index)


# 候选信号与配置
sig_hyst = E.make_hyst_signals(rank, 3, 3, 5, 5)
sig_two24 = EO.hyst_signals(rank, 3, 3, 5, 5, 0, 6, 0, 120, True)
sig_single12 = E.make_hyst_signals(rank, 3, 3, 5, 5, reb=reb12)
sig_base = E.make_hyst_signals(rank, 3, 3, 3, 3)

cands = [
    ("F1_single_k1_hyst_trend_a_f0.3_g0.5", sig_hyst, 0.5, gs(0.5, 0.3)),
    ("F1b_single_k1_hyst_trend_a_f0.2_g0.5", sig_hyst, 0.5, gs(0.5, 0.2)),
    ("F2_two24_hyst_trend_a_f0.3_g0.9", sig_two24, 0.9, gs(0.9, 0.3)),
    ("F2b_two24_hyst_trend_a_f0.3_g0.5", sig_two24, 0.5, gs(0.5, 0.3)),
    ("F3_single12_hyst_trend_a_f0.3_g0.5", sig_single12, 0.5, gs(0.5, 0.3)),
    ("F4_single_k1_hyst_g0.5", sig_hyst, 0.5, None),
    ("F5_base_g0.5", sig_base, 0.5, None),
]
rows = []
for nm, sig, tg, gser in cands:
    for fee in [0.0, 0.0006, 0.0012, 0.0020]:
        sim = E.simulate_ft(sig, open_px, close, fb, fe, fee=fee, target_gross=tg, max_slots=6,
                            gross_series=gser, ft_pair_order=True, high_px=high_px, low_px=low_px)
        row = EO.summarize(sim, nm + f"_fee{fee*1e4:.0f}bps", target_gross=tg, btc_daily=btc_d,
                           gross_series=gser)
        row["fee_bps"] = fee * 1e4
        row["base_name"] = nm
        tdf = sim["trades"]
        if len(tdf):
            row["hold_bars_mean"] = float(tdf["hold_bars"].mean())
            row["hold_bars_median"] = float(tdf["hold_bars"].median())
        rows.append(row)
        print(f"{nm:>42s} fee {fee*1e4:4.0f}bps | EP004 {row['tr_sh']:.2f}/{row['va_sh']:.2f} loss {row['loss']:.2f} "
              f"| eqSh {row['tr_eqsh']:.2f}/{row['va_eqsh']:.2f} AR {row['tr_ar']*100:.1f}/{row['va_ar']*100:.1f}% "
              f"MDD {row['tr_mdd']*100:.1f}/{row['va_mdd']*100:.1f}% TO {row['to_yr']:.1f} n {row['n_train']}/{row['n_valid']}")
    # funding-free 参考
    sim0 = E.simulate_ft(sig, open_px, close, None, None, fee=0.0, target_gross=tg, max_slots=6,
                         gross_series=gser, ft_pair_order=True, high_px=high_px, low_px=low_px)
    row0 = EO.summarize(sim0, nm + "_fee0_nofunding", target_gross=tg, btc_daily=btc_d, gross_series=gser)
    row0["fee_bps"] = 0.0; row0["base_name"] = nm + "_nofund"
    rows.append(row0)
    print(f"{nm:>42s} fee 0 nofund | EP004 {row0['tr_sh']:.2f}/{row0['va_sh']:.2f} | eqSh {row0['tr_eqsh']:.2f}/{row0['va_eqsh']:.2f} "
          f"| funding_total {row0.get('funding_total', np.nan):.0f}")

L.save(rows, "final_robust.csv")
print("\nsaved", len(rows))
