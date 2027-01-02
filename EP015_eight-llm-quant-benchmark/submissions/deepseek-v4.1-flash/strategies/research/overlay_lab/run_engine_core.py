# -*- coding: utf-8 -*-
"""engine 口径复核：基线/hyst 单相位与两相位；hyst+regime 的 (a)(b)(c)(d) 实现；
target_gross=0.9/0.5；ft_pair_order=True/False 现金约束。"""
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


def run(name, sig, tg=0.9, pair_order=True, gross_series=None):
    sim = E.simulate_ft(sig, open_px, close, fb, fe, target_gross=tg, max_slots=6,
                        gross_series=gross_series, ft_pair_order=pair_order,
                        high_px=high_px, low_px=low_px)
    row = EO.summarize(sim, name, target_gross=tg, btc_daily=btc_d, gross_series=gross_series)
    row["pair_order"] = pair_order
    rows.append(row)
    print(EO.fmt_row(row), f"| stakeMin {row.get('stake_ratio_min', np.nan):.2f} below95 {row.get('stake_below_95pct', -1)} "
          f"avgPos {row.get('avg_positions', np.nan):.2f} avgGross {row.get('avg_gross_expo', np.nan):.2f}")
    return row


# ---------- 0) 信号一致性校验
print("== 0) 信号一致性：my hyst_signals vs E.make_hyst_signals（单相位 k=1）==")
for N, M in [(3, 3), (3, 5), (3, 6)]:
    a = EO.hyst_signals(rank, 3, 3, M, M, 0, 1, 0, 120, False)
    b = E.make_hyst_signals(rank, 3, 3, M, M)
    diff = sum(int((a[k].to_numpy() != b[k].to_numpy()).sum()) for k in a)
    print(f"  N=3 M={M}: signal diff cells = {diff}")

# ---------- 1) 基线 / hyst：单相位 vs 两相位
print("\n== 1) 基线 vs hyst（target_gross=0.9；ft_pair_order=True/False）==")
sig_base = E.make_hyst_signals(rank, 3, 3, 3, 3)
sig_hyst = E.make_hyst_signals(rank, 3, 3, 5, 5)
for po in [True, False]:
    run(f"base_single_k1_g0.9_po{int(po)}", sig_base, 0.9, po)
    run(f"hyst_b10_single_k1_g0.9_po{int(po)}", sig_hyst, 0.9, po)
run("base_single_k1_g0.5_po1", sig_base, 0.5, True)
run("hyst_b10_single_k1_g0.5_po1", sig_hyst, 0.5, True)

# 定期调仓 24h（两相位，与当前 Ep013 实现一致）与单相位对照
reb24 = E.rebalance_mask(open_px.index, 1440)
sim_base_2p = E.run_xs(rank, open_px, close, 3, 3, 1440, two_phase=True, target_gross=0.9,
                       fund_bar=fb, fund_exact=fe, reb=reb24)
r = EO.summarize(sim_base_2p, "base_two_phase_24h_g0.9", 0.9, btc_daily=btc_d); rows.append(r)
print(EO.fmt_row(r), "| avgPos", round(r.get("avg_positions", np.nan), 2))
sig_h2p = EO.hyst_signals(rank, 3, 3, 5, 5, 0, 6, 0, 120, True)
run("hyst_b10_two_phase_24h_g0.9", sig_h2p, 0.9, True)
sig_h1p = E.make_hyst_signals(rank, 3, 3, 5, 5, reb=reb24)
run("hyst_b10_single_k6_24h_g0.9", sig_h1p, 0.9, True)
# 12h
reb12 = E.rebalance_mask(open_px.index, 720)
sim_base_2p12 = E.run_xs(rank, open_px, close, 3, 3, 720, two_phase=True, target_gross=0.9,
                         fund_bar=fb, fund_exact=fe, reb=reb12)
r = EO.summarize(sim_base_2p12, "base_two_phase_12h_g0.9", 0.9, btc_daily=btc_d); rows.append(r)
print(EO.fmt_row(r), "| avgPos", round(r.get("avg_positions", np.nan), 2))
sig_h2p12 = EO.hyst_signals(rank, 3, 3, 5, 5, 0, 3, 0, 120, True)
run("hyst_b10_two_phase_12h_g0.9", sig_h2p12, 0.9, True)

# ---------- 2) hyst + BTC regime 的四种实现
print("\n== 2) hyst+regime（BTC MA150 confirm3）：(a) 新仓缩 stake / (c) 清仓+按系数重建 / (d) 减槽 / (b) 只平不开 ==")
regime = E.btc_regime("4h", ma=150, confirm=3)
print("regime_off days:", int(regime.sum()), "by year:",
      {tag: int((regime & (regime.index >= pd.Timestamp(a, tz='UTC')) & (regime.index < pd.Timestamp(b, tz='UTC'))).sum())
       for tag, a, b in EO.L_SEGMENTS})


def gross_series(off, factor, tg):
    shift_off = off.shift(1).fillna(False).astype(bool)
    return pd.Series(np.where(shift_off.to_numpy(), tg * factor, tg), index=off.index)


for tg in [0.9, 0.5]:
    for po in [True, False]:
        # (a) new entries scaled, no reset/slots
        gs = gross_series(regime, 0.3, tg)
        run(f"a_scaleNew_f0.3_g{tg}_po{int(po)}", sig_hyst, tg, po, gross_series=gs)
        # (c) reset on regime switch + rebuild scaled (full slots)
        sig_c = E.make_hyst_signals(rank, 3, 3, 5, 5, regime_off=regime,
                                    off_slots_long=None, off_slots_short=None, regime_reset=True)
        run(f"c_resetRebuild_f0.3_g{tg}_po{int(po)}", sig_c, tg, po, gross_series=gs)
        # (d) reduce slots to 1 per side
        sig_d = E.make_hyst_signals(rank, 3, 3, 5, 5, regime_off=regime,
                                    off_slots_long=1, off_slots_short=1, regime_reset=False)
        run(f"d_offSlots1_g{tg}_po{int(po)}", sig_d, tg, po)
        # (c2) reset + 1 slot per side (no gross scaling)
        sig_c2 = E.make_hyst_signals(rank, 3, 3, 5, 5, regime_off=regime,
                                     off_slots_long=1, off_slots_short=1, regime_reset=True)
        run(f"c2_reset_offSlots1_g{tg}_po{int(po)}", sig_c2, tg, po)

# (b) block new entries while risk-off, old positions exit naturally (my state machine)
sig_b = EO.hyst_signals(rank, 3, 3, 5, 5, 0, 1, 0, 120, False, risk_off=regime, risk_mode="block")
for tg in [0.9, 0.5]:
    run(f"b_blockNew_g{tg}", sig_b, tg, True)

# factor grid for (a) and (c): 0.0/0.2/0.3/0.5 (g0.9, po True)
print("\n== 2b) off_factor 网格：g0.9, po=True ==")
for f in [0.0, 0.2, 0.3, 0.5]:
    gs = gross_series(regime, f, 0.9)
    run(f"a_scaleNew_f{f:.1f}", sig_hyst, 0.9, True, gross_series=gs)
    sig_c = E.make_hyst_signals(rank, 3, 3, 5, 5, regime_off=regime, regime_reset=True)
    run(f"c_resetRebuild_f{f:.1f}", sig_c, 0.9, True, gross_series=gs)

L.save(rows, "engine_core.csv")
print("\nsaved", len(rows), "rows")
