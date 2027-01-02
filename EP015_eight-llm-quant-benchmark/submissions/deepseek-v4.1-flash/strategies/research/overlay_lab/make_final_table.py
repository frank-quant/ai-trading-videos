# -*- coding: utf-8 -*-
"""汇总最终候选表（common MTM 与 engine FT 口径分开标注）。"""
import pandas as pd
from pathlib import Path

R = Path(__file__).resolve().parent / "results"
common = pd.read_csv(R / "common_final.csv")
core = pd.read_csv(R / "engine_core.csv")
grid = pd.read_csv(R / "engine_grid.csv")
f2 = pd.read_csv(R / "f2_robust.csv")
eng = pd.concat([core, grid, f2], ignore_index=True)

rows = []
sel = {
    "C0_base": ("common", "base"),
    "C1_hyst_b10": ("common", "hyst_b10"),
    "C2_hyst_trend150c3": ("common", "hyst+trend150c3_dn0.3"),
    "C3_hyst_trend_vt15": ("common", "hyst+trend+vt0.15"),
    "C4_hyst_trend_L055": ("common", "hyst+trend+L0.55"),
}
for tag, (_, nm) in sel.items():
    r = common[common.name == nm].iloc[0]
    rows.append({"framework": "common(MTM)", "tag": tag, "source_row": nm, "target_gross": 1.0,
                 "tr_sh": r.tr_sh, "va_sh": r.va_sh, "loss": r.loss,
                 "tr_eqsh": r.tr_sh, "va_eqsh": r.va_sh,
                 "tr_ar": r.tr_ar, "va_ar": r.va_ar, "tr_mdd": r.tr_mdd, "va_mdd": r.va_mdd,
                 "to_yr": r.to_yr, "n_train": None, "n_valid": None,
                 "long_pnl_train": None, "short_pnl_train": None, "long_pnl_valid": None, "short_pnl_valid": None,
                 "below95": None, "fee0_tr_sh": r.get("tr_sh_nf"), "fee0_va_sh": r.get("va_sh_nf")})
esel = {
    "E0_base_g0.5": ("base_single_k1_g0.5_po1", 0.5),
    "E1_hyst_g0.5": ("single_N3_M5_g0.5", 0.5),
    "E2_A_a_f0.2_g0.5": ("a_scaleNew_f0.2_g0.5", 0.5),
    "E3_A_a_f0.3_g0.5": ("a_scaleNew_f0.3_g0.5", 0.5),
    "E4_A_a_f0.2_g0.9": ("a_scaleNew_f0.2_g0.9", 0.9),
    "E5_c_reset_f0.2_g0.5": ("c_resetRebuild_f0.2_g0.5", 0.5),
    "E6_c_reset_f0.3_g0.9": ("c_resetRebuild_f0.3_g0.9", 0.9),
    "E7_d_slots1_g0.5": ("d_offSlots1_g0.5", 0.5),
    "E8_b_block_g0.5": ("b_blockNew_g0.5", 0.5),
    "E9_B_two12_f0.2_g0.9": ("two12_MA150_C3_f0.2_g0.9", 0.9),
    "E10_B_two12_f0.2_g0.5": ("two12_MA150_C3_f0.2_g0.5", 0.5),
    "E11_C_two24_f0.2_g0.9": ("two24_MA150_C3_f0.2_g0.9", 0.9),
    "E12_C_two24_f0.2_g0.5": ("two24_MA150_C3_f0.2_g0.5", 0.5),
    "E13_base_two24_g0.9": ("base_two_phase_24h_g0.9", 0.9),
    "E14_hyst_two24_g0.9": ("hyst_b10_two_phase_24h_g0.9", 0.9),
}
for tag, (nm, tg) in esel.items():
    m = eng[eng.name == nm]
    if not len(m):
        print("missing", nm); continue
    r = m.iloc[0]
    rows.append({"framework": "engine(FT)", "tag": tag, "source_row": nm, "target_gross": tg,
                 "tr_sh": r.tr_sh, "va_sh": r.va_sh, "loss": r.loss,
                 "tr_eqsh": r.tr_eqsh, "va_eqsh": r.va_eqsh,
                 "tr_ar": r.tr_ar, "va_ar": r.va_ar, "tr_mdd": r.tr_mdd, "va_mdd": r.va_mdd,
                 "to_yr": r.to_yr, "n_train": r.n_train, "n_valid": r.n_valid,
                 "long_pnl_train": r.get("long_pnl_train"), "short_pnl_train": r.get("short_pnl_train"),
                 "long_pnl_valid": r.get("long_pnl_valid"), "short_pnl_valid": r.get("short_pnl_valid"),
                 "below95": r.get("stake_below_95pct"), "fee0_tr_sh": None, "fee0_va_sh": None})
out = pd.DataFrame(rows)
out.to_csv(R / "final_candidates.csv", index=False)
print(out[["framework", "tag", "tr_sh", "va_sh", "loss", "tr_eqsh", "va_eqsh", "tr_mdd", "va_mdd", "to_yr", "n_train", "n_valid"]].round(3).to_string(index=False))
print("saved", len(out))
