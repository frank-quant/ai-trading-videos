# -*- coding: utf-8 -*-
"""engine 口径参数邻域：topN/topM、off_factor、MA/confirm、单相/两相定期、1d。"""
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


def run(name, sig, tg=0.5, po=True, gross_series=None, max_slots=6):
    sim = E.simulate_ft(sig, open_px, close, fb, fe, target_gross=tg, max_slots=max_slots,
                        gross_series=gross_series, ft_pair_order=po, high_px=high_px, low_px=low_px)
    row = EO.summarize(sim, name, target_gross=tg, max_slots=max_slots, btc_daily=btc_d, gross_series=gross_series)
    row["pair_order"] = po
    row["tg"] = tg
    rows.append(row)
    print(EO.fmt_row(row) + f" | below95 {row.get('stake_below_95pct', -1)} avgPos {row.get('avg_positions', np.nan):.2f}")
    return row


def gross_series(off, factor, tg):
    so = off.shift(1).fillna(False).astype(bool)
    return pd.Series(np.where(so.to_numpy(), tg * factor, tg), index=off.index)


off150 = E.btc_regime("4h", ma=150, confirm=3)

# ---------- 1) topN × topM 网格（单相位每 bar；g0.5；无趋势 / +trend(a)）
print("== 1) 入场 topN × 退出 topM（n_long=n_short=N, exit_top=M；g0.5, po=True）==")
for N in [2, 3, 4]:
    for M in [4, 5, 6, 7]:
        if M < N:
            continue
        sig = E.make_hyst_signals(rank, N, N, M, M)
        run(f"single_N{N}_M{M}_g0.5", sig, 0.5, True, max_slots=2 * N)
        run(f"single_N{N}_M{M}_g0.5_trendA", sig, 0.5, True,
            gross_series=gross_series(off150, 0.3, 0.5), max_slots=2 * N)

# ---------- 2) risk-off 实现与系数（g0.5 与 g0.9 po1）
print("\n== 2) risk-off 机制/系数（hyst N=3 M=5；MA150 confirm3）==")
sig_h = E.make_hyst_signals(rank, 3, 3, 5, 5)
for tg in [0.5, 0.9]:
    for f in [0.2, 0.3, 0.5]:
        gs = gross_series(off150, f, tg)
        run(f"a_scaleNew_f{f:.1f}_g{tg}", sig_h, tg, True, gross_series=gs)
        sig_c = E.make_hyst_signals(rank, 3, 3, 5, 5, regime_off=off150, regime_reset=True)
        run(f"c_resetRebuild_f{f:.1f}_g{tg}", sig_c, tg, True, gross_series=gs)
    # c f=0: 清仓+空仓
    sig_c0 = E.make_hyst_signals(rank, 3, 3, 5, 5, regime_off=off150, regime_reset=True)
    run(f"c_resetFlat_f0.0_g{tg}", sig_c0, tg, True)
    # d: 槽位 1/2
    for slots in [1, 2]:
        sig_d = E.make_hyst_signals(rank, 3, 3, 5, 5, regime_off=off150,
                                    off_slots_long=slots, off_slots_short=slots, regime_reset=False)
        run(f"d_offSlots{slots}_g{tg}", sig_d, tg, True)
    # b: 只平不开（my state machine block）
    sig_b = EO.hyst_signals(rank, 3, 3, 5, 5, 0, 1, 0, 120, False, risk_off=off150, risk_mode="block")
    run(f"b_blockNew_g{tg}", sig_b, tg, True)

# ---------- 3) MA × confirm（(a) f0.3, g0.5；以及无风险基准）
print("\n== 3) MA × confirm（(a) f0.3；g0.5, po=True）==")
for ma in [100, 150, 200]:
    for cf in [1, 2, 3]:
        off = E.btc_regime("4h", ma=ma, confirm=cf)
        run(f"a_MA{ma}_C{cf}_g0.5", sig_h, 0.5, True, gross_series=gross_series(off, 0.3, 0.5))
        run(f"a_MA{ma}_C{cf}_g0.9po1", sig_h, 0.9, True, gross_series=gross_series(off, 0.3, 0.9))

# ---------- 4) 单相位 vs 两相位（定期 12h/24h），以及 +trend(a)
print("\n== 4) hyst 定期版本：单相位 vs 两相位（g0.5 & g0.9 po1；无趋势/+trend(a) f0.3 MA150）==")
for k, hours, mins in [(3, 12, 720), (6, 24, 1440)]:
    reb = E.rebalance_mask(open_px.index, mins)
    sig_single = E.make_hyst_signals(rank, 3, 3, 5, 5, reb=reb)
    sig_two = EO.hyst_signals(rank, 3, 3, 5, 5, 0, k, 0, 120, True)
    for tg in [0.5, 0.9]:
        run(f"single_k{k}_{hours}h_g{tg}", sig_single, tg, True)
        run(f"two_k{k}_{hours}h_g{tg}", sig_two, tg, True)
        run(f"single_k{k}_{hours}h_g{tg}_trendA", sig_single, tg, True, gross_series=gross_series(off150, 0.3, tg))
        run(f"two_k{k}_{hours}h_g{tg}_trendA", sig_two, tg, True, gross_series=gross_series(off150, 0.3, tg))

# ---------- 5) 1d 版本
print("\n== 5) 1d 版本（L=14/20 天, vol=20 天, top3/hold5, MA150 confirm3；g0.5）==")
d1 = L.data("1d")
c1, o1, h1, l1 = d1["close"], d1["open"], d1["high"], d1["low"]
fb1, fe1 = E.funding_tables("1d")
btc_d1 = c1.groupby(c1.index.floor("D")).last()["BTC"].pct_change()
off1 = E.btc_regime("1d", ma=150, confirm=3)


def run1d(name, sig, tg=0.5, gross_series=None):
    sim = E.simulate_ft(sig, o1, c1, fb1, fe1, target_gross=tg, max_slots=6,
                        gross_series=gross_series, ft_pair_order=True, high_px=h1, low_px=l1)
    row = EO.summarize(sim, name, target_gross=tg, btc_daily=btc_d1, gross_series=gross_series)
    row["pair_order"] = True; row["tg"] = tg
    rows.append(row)
    print(EO.fmt_row(row) + f" | below95 {row.get('stake_below_95pct', -1)} avgPos {row.get('avg_positions', np.nan):.2f}")
    return row


for Ld in [14, 20]:
    score1 = L.xs_score(c1, Ld, 20)
    rank1 = C.xs_rank(score1)
    sig_base1 = E.make_hyst_signals(rank1, 3, 3, 3, 3)
    sig_h1 = E.make_hyst_signals(rank1, 3, 3, 5, 5)
    run1d(f"1d_L{Ld}_base_g0.5", sig_base1)
    run1d(f"1d_L{Ld}_hyst_g0.5", sig_h1)
    so = off1.shift(1).fillna(False).astype(bool)
    gs1 = pd.Series(np.where(so.to_numpy(), 0.5 * 0.3, 0.5), index=off1.index)
    run1d(f"1d_L{Ld}_hyst_trendA_g0.5", sig_h1, 0.5, gross_series=gs1)
    run1d(f"1d_L{Ld}_base_trendA_g0.5", sig_base1, 0.5, gross_series=gs1)

L.save(rows, "engine_grid.csv")
print("\nsaved", len(rows), "rows")
