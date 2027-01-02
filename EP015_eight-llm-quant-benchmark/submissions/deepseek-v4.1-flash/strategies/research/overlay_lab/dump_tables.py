# -*- coding: utf-8 -*-
import pandas as pd
pd.set_option('display.width', 400); pd.set_option('display.max_columns', 200)

ROOT = r"strategies/research/overlay_lab/results/"
cf = pd.read_csv(ROOT + "common_final.csv")
print("COMMON final")
print(cf[["name", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to_yr", "tr_sh_nf", "va_sh_nf"]
         + ["sh_" + t for t in ["2021", "2022", "2023", "2024H1", "2024H2", "2025H1"]]].round(3).to_string(index=False))
print()
g = pd.read_csv(ROOT + "engine_grid.csv")
f2 = pd.read_csv(ROOT + "f2_robust.csv")
al = pd.concat([g, f2], ignore_index=True)
names = ["single_N3_M5_g0.5", "a_scaleNew_f0.2_g0.5", "a_scaleNew_f0.3_g0.5", "a_scaleNew_f0.2_g0.9",
         "a_scaleNew_f0.3_g0.9", "c_resetRebuild_f0.2_g0.5", "c_resetRebuild_f0.3_g0.5",
         "c_resetRebuild_f0.2_g0.9", "c_resetRebuild_f0.3_g0.9", "d_offSlots1_g0.5", "d_offSlots1_g0.9",
         "b_blockNew_g0.5", "b_blockNew_g0.9", "two24_MA150_C3_f0.2_g0.9", "two24_MA150_C3_f0.2_g0.5",
         "two12_MA150_C3_f0.2_g0.9", "two12_MA150_C3_f0.2_g0.5", "single_k3_12h_g0.5_trendA",
         "two_k3_12h_g0.9_trendA"]
cols = ["name", "tr_sh", "va_sh", "loss", "tr_eqsh", "va_eqsh", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to_yr",
        "n_train", "n_valid", "long_pnl_train", "short_pnl_train", "long_pnl_valid", "short_pnl_valid",
        "beta_train", "beta_valid", "stake_below_95pct", "avg_positions", "avg_gross_expo", "win_rate_valid", "pf_valid"]
print("ENGINE candidates")
print(al[al.name.isin(names)][cols].round(3).to_string(index=False))
print()
print("YEARLY EP004 selected:")
for nm in ["a_scaleNew_f0.2_g0.5", "two12_MA150_C3_f0.2_g0.9", "two24_MA150_C3_f0.2_g0.9", "single_N3_M5_g0.5"]:
    r = al[al.name == nm].iloc[0]
    print(nm, " | ".join(str(t) + ":" + format(r["sh_" + t], ".2f") for t in ["2021", "2022", "2023", "2024H1", "2024H2", "2025H1"]),
          "| eqSh", " ".join(format(r["eqsh_" + t], ".2f") for t in ["2021", "2022", "2023", "2024H1", "2024H2", "2025H1"]))
print()
print("topN/topM grid (EP004 tr/va, no trend ; +trendA):")
for N in [2, 3, 4]:
    for M in [4, 5, 6, 7]:
        if M < N:
            continue
        a = al[al.name == "single_N%d_M%d_g0.5" % (N, M)]
        b = al[al.name == "single_N%d_M%d_g0.5_trendA" % (N, M)]
        if len(a) and len(b):
            print("N%dM%d: %.2f/%.2f ; %.2f/%.2f" % (N, M, a.iloc[0].tr_sh, a.iloc[0].va_sh, b.iloc[0].tr_sh, b.iloc[0].va_sh))
print()
print("MA x confirm (a f0.3 g0.5):")
for ma in [100, 150, 200]:
    for cf_ in [1, 2, 3]:
        r = al[al.name == "a_MA%d_C%d_g0.5" % (ma, cf_)].iloc[0]
        print("MA%d C%d: EP004 %.2f/%.2f eqSh %.2f/%.2f MDD %.1f/%.1f" % (
            ma, cf_, r.tr_sh, r.va_sh, r.tr_eqsh, r.va_eqsh, r.tr_mdd * 100, r.va_mdd * 100))
print()
print("off_factor:")
for f in [0.2, 0.3, 0.5]:
    a = al[al.name == "a_scaleNew_f%.1f_g0.5" % f].iloc[0]
    b = al[al.name == "a_scaleNew_f%.1f_g0.9" % f].iloc[0]
    print("f=%.1f: g0.5 %.2f/%.2f ; g0.9 %.2f/%.2f (below95 %d)" % (f, a.tr_sh, a.va_sh, b.tr_sh, b.va_sh, b.stake_below_95pct))
print()
print("1d:")
for nm in ["1d_L14_base_g0.5", "1d_L14_hyst_g0.5", "1d_L14_hyst_trendA_g0.5", "1d_L20_hyst_trendA_g0.5"]:
    r = al[al.name == nm].iloc[0]
    print(nm, "EP004 %.2f/%.2f eqSh %.2f/%.2f MDD %.1f/%.1f TO %.0f" % (
        r.tr_sh, r.va_sh, r.tr_eqsh, r.va_eqsh, r.tr_mdd * 100, r.va_mdd * 100, r.to_yr))
