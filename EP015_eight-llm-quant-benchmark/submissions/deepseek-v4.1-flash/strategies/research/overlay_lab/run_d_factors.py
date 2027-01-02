# -*- coding: utf-8 -*-
"""实验D：多空腿另类构造、资金费率/反转/波动率因子叠加、BTC 对冲。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import pandas as pd
import lab as L
import common as C

d = L.data("4h")
close = d["close"]
mom = L.xs_score(close, 84, 120)
mom_rank = C.xs_rank(mom)
mom30 = L.xs_score(close, 180, 120)
mom7 = L.xs_score(close, 42, 120)
ret1d = close / close.shift(6) - 1.0
ret3d = close / close.shift(18) - 1.0
vol20 = close.pct_change().rolling(120).std()
fund3d = d["fund"].rolling(18).sum()
fund1d = d["fund"].rolling(6).sum()
r_mom30 = C.xs_rank(mom30)
r_mom7 = C.xs_rank(mom7)
r_rev1d = C.xs_rank(ret1d)
r_rev3d = C.xs_rank(ret3d)
r_vol = C.xs_rank(vol20)
r_fund = C.xs_rank(fund3d)
r_fund1 = C.xs_rank(fund1d)
r_short_mom = C.xs_rank(-mom)
base_W, _ = L.baseline_weights(close, 3, 3, 1.0)
hyst_W = L.lazy_weights(mom_rank, 3, 3, 0.10, 0, 1)
cd = close.groupby(close.index.floor("D")).last()
btc_d = cd["BTC"].pct_change()
rows = []


def add(name, W, note=""):
    r = L.evaluate(name, W, d=d)
    sim = C.evaluate(W, d["open"], funding=d["fund"])["sim"]
    df = pd.concat([sim["daily"].rename("s"), btc_d.rename("b")], axis=1)
    tr = df.loc["2021-01-01":"2024-06-30"].dropna()
    va = df.loc["2024-07-01":"2025-06-29"].dropna()
    r["beta_tr"] = float(np.cov(tr["s"], tr["b"])[0, 1] / np.var(tr["b"], ddof=1))
    r["beta_va"] = float(np.cov(va["s"], va["b"])[0, 1] / np.var(va["b"], ddof=1))
    r["note"] = note
    rows.append(r)
    print(L.fmt(r), f"| beta {r['beta_tr']:+.2f}/{r['beta_va']:+.2f} | yr:",
          " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
    return r


# 校验：side_weights 复现基线
chk = L.side_weights(mom_rank, r_short_mom, 3, 3, 0.5)
print("side_weights vs base max diff:", float((chk - base_W).abs().sum(axis=1).max()))

print("\n== D0: 基线/滞后带 ==")
add("base", base_W)
add("hyst_b10", hyst_W)

print("\n== D1: 多头 top3 + BTC 空头对冲（总 gross=1；合规性需 lead 判断）==")
for gp, gbtc in [(0.4, 0.6), (0.5, 0.5), (0.6, 0.4), (0.7, 0.3), (0.8, 0.2)]:
    sel = mom_rank > (1.0 - 3 / 20 + 1e-12)
    W = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    W = W.mask(sel, gp / 3.0)
    W["BTC"] = W["BTC"] - gbtc
    add(f"longtop3_{gp:.1f}_btcshort_{gbtc:.1f}", W)

print("\n== D1b: 滞后带多头腿 + BTC 空头对冲 ==")
hlong = hyst_W.clip(lower=0) * 2.0  # gross -> 1.0
for gp, gbtc in [(0.5, 0.5), (0.6, 0.4), (0.7, 0.3)]:
    W = hlong * gp
    W["BTC"] = W["BTC"] - gbtc
    add(f"hystlong_{gp:.1f}_btcshort_{gbtc:.1f}", W)

print("\n== D2: 空头腿另类选股（多头=base top3，多空各 50%）==")
short_variants = {
    "short_base(-mom)": r_short_mom,
    "short_mom30": C.xs_rank(-mom30),
    "short_mom7": C.xs_rank(-mom7),
    "short_rev1d": r_rev1d,
    "short_rev3d": r_rev3d,
    "short_rev1d_weak": C.xs_rank(ret1d.where(mom_rank <= 0.5, np.nan)),
    "short_rev3d_weak": C.xs_rank(ret3d.where(mom_rank <= 0.5, np.nan)),
    "short_fund3d": r_fund,
    "short_fund3d_weak": C.xs_rank(fund3d.where(mom_rank <= 0.5, np.nan)),
    "short_weak+fund": C.xs_rank((1.0 - mom_rank) + r_fund),
    "short_rev1d+fund": C.xs_rank(r_rev1d + r_fund),
    "short_lowvol": C.xs_rank(-vol20),
    "short_highvol": r_vol,
    "short_mom14_30": C.xs_rank(-(mom_rank + r_mom30)),
    "short_mom_filter30": C.xs_rank(-mom.where(r_mom30 <= 0.5, np.nan)),
    "short_mom_excl_surge": C.xs_rank(-mom.where(r_rev1d <= 0.8, np.nan)),
}
for nm, rs in short_variants.items():
    W = L.side_weights(mom_rank, rs, 3, 3, 0.5)
    add(nm, W)

print("\n== D2b: 空头数量（多头 top3 固定，空头 gross=0.5 分散）==")
for ns in [1, 2, 3, 4, 5]:
    W = L.side_weights(mom_rank, r_short_mom, 3, ns, 0.5)
    add(f"short_n{ns}", W)

print("\n== D3: 多头腿另类选股（空头=base bottom3，多空各 50%）==")
long_variants = {
    "long_mom30": C.xs_rank(mom30),
    "long_mom7": C.xs_rank(mom7),
    "long_mom+30": C.xs_rank(mom_rank + r_mom30),
    "long_mom_rev1d_l0.25": C.xs_rank(mom_rank - 0.25 * r_rev1d),
    "long_mom_rev1d_l0.50": C.xs_rank(mom_rank - 0.50 * r_rev1d),
    "long_mom_rev1d_l1.00": C.xs_rank(mom_rank - 1.00 * r_rev1d),
    "long_mom_lowfund_l0.25": C.xs_rank(mom_rank - 0.25 * r_fund),
    "long_mom_lowfund_l0.50": C.xs_rank(mom_rank - 0.50 * r_fund),
    "long_mom_lowfund_l1.00": C.xs_rank(mom_rank - 1.00 * r_fund),
    "long_mom_lowvol_l0.25": C.xs_rank(mom_rank - 0.25 * r_vol),
    "long_mom_lowvol_l0.50": C.xs_rank(mom_rank - 0.50 * r_vol),
    "long_mom_excl_surge": C.xs_rank(mom.where(r_rev1d <= 0.8, np.nan)),
}
for nm, rl in long_variants.items():
    W = L.side_weights(rl, r_short_mom, 3, 3, 0.5)
    add(nm, W)

print("\n== D4: 同一综合分数的多空组合（rank 线性组合，每 bar 调仓）==")
combos = {}
for lam in [0.25, 0.5, 1.0]:
    combos[f"mom_minus_{lam}_rev1d"] = C.xs_rank(mom_rank - lam * r_rev1d)
    combos[f"mom_minus_{lam}_fund"] = C.xs_rank(mom_rank - lam * r_fund)
for lam in [0.25, 0.5]:
    combos[f"mom_minus_{lam}_vol"] = C.xs_rank(mom_rank - lam * r_vol)
combos["mom_plus_mom30"] = C.xs_rank(mom_rank + r_mom30)
combos["mom_plus_0.5rev1d"] = C.xs_rank(mom_rank + 0.5 * r_rev1d)
combos["mom_plus_0.5fund"] = C.xs_rank(mom_rank + 0.5 * r_fund)
for nm, rc in combos.items():
    W = L.side_weights(rc, 1.0 - rc, 3, 3, 0.5)
    add(nm, W)
    W2 = L.lazy_weights(rc, 3, 3, 0.10, 0, 1)
    add(nm + "_hyst", W2)

df = L.save(rows, "exp_d_factors.csv")
print("\nsaved", len(df), "rows")
print("\n== top 25 by loss ==")
print(df.sort_values("loss").head(25)[["name", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to_yr", "beta_tr", "beta_va"]].to_string(index=False))
