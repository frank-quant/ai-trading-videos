# -*- coding: utf-8 -*-
"""common 权重法（MTM 日频）最终候选：含 funding，给出 fee=0 费用前与无 funding 毛 Sharpe。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np
import pandas as pd
import common as C
import engine as E
import lab as L

d = L.data("4h")
close = d["close"]
score = L.xs_score(close, 84, 120)
rank = C.xs_rank(score)
base_W, _ = L.baseline_weights(close, 3, 3, 1.0)
hyst_W = L.lazy_weights(rank, 3, 3, 0.10, 0, 1)
off = E.btc_regime("4h", ma=150, confirm=3)
scale = pd.Series(np.where(off.to_numpy(), 0.3, 1.0), index=close.index)
W_trend = hyst_W.mul(scale, axis=0)
gd = C.simulate(hyst_W, d["open"], fee=0.0, funding=None)["daily"]
W_vt = L.vol_target_weights(W_trend, gd, 0.15, lookback=60, smin=0.25, smax=1.0)
W_tilt = W_trend.clip(lower=0) * (0.55 / 0.5) + W_trend.clip(upper=0) * (0.45 / 0.5)
rows = []
for nm, W in [("base", base_W), ("hyst_b10", hyst_W), ("hyst+trend150c3_dn0.3", W_trend),
              ("hyst+trend+vt0.15", W_vt), ("hyst+trend+L0.55", W_tilt)]:
    r = L.evaluate(nm, W, d=d, extra=True)
    rows.append(r)
    print(L.fmt(r), f"| fee0 Sh {r['tr_sh_nf']:.2f}/{r['va_sh_nf']:.2f} | nofund+fee0 Sh {r['tr_sh_gross']:.2f}/{r['va_sh_gross']:.2f}")
L.save(rows, "common_final.csv")
