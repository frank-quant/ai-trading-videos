# -*- coding: utf-8 -*-
"""空头腿条件规则：只在弱市/高波动/资金费率极端时开空（engine 口径，g0.5, po=True）。"""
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
off = E.btc_regime("4h", ma=150, confirm=3)
volhigh = EO.btc_vol_high(close, "4h", thr=0.75)
f3 = d["fund"].rolling(18).sum()          # 过去 3 天资金费率之和（9 个事件）
r_np = rank.to_numpy(dtype="float64")
b3 = np.argsort(np.where(np.isfinite(r_np), r_np, np.nan), axis=1)[:, :3]
f3b = pd.Series(np.take_along_axis(f3.to_numpy(), b3, axis=1).mean(axis=1), index=rank.index)
fund_hi1 = f3b > 0.001
fund_hi2 = f3b > 0.002
print("allow fractions:", {k: round(float(v.mean()), 3) for k, v in {
    "weak": off, "volhigh": volhigh, "fund>0.001": fund_hi1, "fund>0.002": fund_hi2,
    "weak|vol": off | volhigh, "weak|fund1": off | fund_hi1, "weak|fund2": off | fund_hi2}.items()})
print("short-leg PnL by year baseline (hyst g0.5) shown below.")


def run(name, sig, gs=None):
    sim = E.simulate_ft(sig, open_px, close, fb, fe, target_gross=0.5, max_slots=6,
                        gross_series=gs, ft_pair_order=True, high_px=high_px, low_px=low_px)
    row = EO.summarize(sim, name, target_gross=0.5, max_slots=6, btc_daily=btc_d, gross_series=gs)
    rows.append(row)
    print(EO.fmt_row(row))
    print("      beta tr/va %.2f/%.2f | avgGross %.2f | L/S PnL tr %.0f/%.0f va %.0f/%.0f | short PnL 2022 %.0f 2023 %.0f 2024H2 %.0f 2025H1 %.0f" % (
        row.get("beta_train", np.nan), row.get("beta_valid", np.nan), row.get("avg_gross_expo", np.nan),
        row["long_pnl_train"], row["short_pnl_train"], row["long_pnl_valid"], row["short_pnl_valid"],
        row["short_pnl_2022"], row["short_pnl_2023"], row["short_pnl_2024H2"], row["short_pnl_2025H1"]))
    return row


def gs_trend(tg=0.5, f=0.3):
    so = off.shift(1).fillna(False).astype(bool)
    return pd.Series(np.where(so.to_numpy(), tg * f, tg), index=off.index)


print("\n== 无空头条件（基准）==")
sig0 = EO.hyst_signals(rank, 3, 3, 5, 5, 0, 1, 0, 120, False)
run("hyst_base", sig0)
run("hyst_trendA_base", sig0, gs_trend())

rules = {
    "weak_keepOld": (off, False),
    "weak_forceExit": (off, True),
    "vol_forceExit": (volhigh, True),
    "weak|vol_forceExit": (off | volhigh, True),
    "weak|vol_keepOld": (off | volhigh, False),
    "fund1_forceExit": (fund_hi1, True),
    "fund2_forceExit": (fund_hi2, True),
    "weak|fund1_forceExit": (off | fund_hi1, True),
    "weak|fund1_keepOld": (off | fund_hi1, False),
    "weak|fund2_forceExit": (off | fund_hi2, True),
    "weak|fund2_keepOld": (off | fund_hi2, False),
}
print("\n== 空头条件规则（hyst，不叠加 trend）==")
for nm, (allow, fx) in rules.items():
    sig = EO.hyst_signals(rank, 3, 3, 5, 5, 0, 1, 0, 120, False,
                          short_allow=allow, short_force_exit=fx)
    run("hyst_" + nm, sig)

print("\n== 空头条件规则（hyst + trend(a) f0.3）==")
for nm, (allow, fx) in rules.items():
    sig = EO.hyst_signals(rank, 3, 3, 5, 5, 0, 1, 0, 120, False,
                          short_allow=allow, short_force_exit=fx)
    run("hyst_trendA_" + nm, sig, gs_trend())

L.save(rows, "short_rules.csv")
print("\nsaved", len(rows))
