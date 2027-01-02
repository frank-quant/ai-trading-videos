# -*- coding: utf-8 -*-
"""Stage 3b：调仓日相位敏感性 + 滚动 tranche（phase 平均）稳健化。"""
import os
import sys
import time
import numpy as np
import pandas as pd

LAB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LAB)
import xslib as X
import factors as F

pd.set_option("display.width", 300)
pd.set_option("display.max_columns", 100)

CANDS = [
    # 4h
    ("4h", "comp_resid14_carry7_r", 4, 1), ("4h", "comp_resid14_carry7_r", 4, 3),
    ("4h", "comp_resid14_carry7_r", 4, 7), ("4h", "comp_resid14_carry7_r", 5, 7),
    ("4h", "comp_resid14_carry7_r", 6, 7), ("4h", "comp_resid14_carry7_r", 7, 7),
    ("4h", "comp_resid14_carry7_r", 5, 14), ("4h", "comp_resid14_carry7_r", 6, 14),
    ("4h", "comp_resid14_carry7_r", 7, 14),
    ("4h", "comp_momv20_carry7_r", 5, 3), ("4h", "comp_momv20_carry7_r", 6, 3),
    ("4h", "comp_momv20_carry7_r", 7, 3), ("4h", "comp_momv20_carry7_r", 6, 7),
    ("4h", "comp_momv20_carry7_r", 6, 14),
    ("4h", "resid_L14_s3_b60_va0", 6, 7), ("4h", "resid_L14_s3_b60_va0", 7, 14),
    ("4h", "momatr_L14_s3_a14", 5, 14), ("4h", "momv_L5_s1_v60", 5, 21),
    ("4h", "mom_L20_s3", 5, 7), ("4h", "fundcarry_w3", 2, 28),
    # 1d
    ("1d", "comp_resid14_carry7_r", 4, 1), ("1d", "comp_resid14_carry7_r", 4, 3),
    ("1d", "comp_resid14_carry7_r", 4, 7), ("1d", "comp_resid14_carry7_r", 6, 7),
    ("1d", "comp_resid14_carry7_r", 4, 14), ("1d", "comp_resid14_carry7_r", 5, 14),
    ("1d", "comp_resid14_carry7_r", 6, 14), ("1d", "comp_resid14_carry7_r", 7, 14),
    ("1d", "comp_momv20_carry7_r", 6, 3), ("1d", "comp_momv20_carry7_r", 4, 7),
    ("1d", "comp_momv20_carry7_r", 6, 7), ("1d", "comp_momv20_carry7_r", 6, 14),
    ("1d", "resid_L14_s3_b60_va0", 7, 14), ("1d", "momatr_L14_s3_a14", 5, 14),
    ("1d", "momv_L5_s1_v60", 7, 10), ("1d", "mom_L14_s3", 5, 14),
    ("1d", "fundcarry_w14", 7, 1),
]


def main():
    t0 = time.time()
    full = []
    summ = []
    for tf, key, n, k in CANDS:
        score = F.get_factor(tf, key)
        rk = X.cs_rank(score)
        tgt = X.target_weights(rk, n, n, gross=1.0, long_share=0.5, weighting="equal")
        rows = []
        nph = max(1, k)
        for p in range(nph):
            mask = X.schedule_mask(tgt.index, tf, k, phase=p)
            w = X.apply_schedule(tgt, mask)
            res = X.evaluate(w, tf, funding_on=True, entry_lag=1)
            rows.append({"tf": tf, "factor": key, "n": n, "k": k, "phase": p,
                         "tr_sh": res["train"]["sharpe"], "va_sh": res["valid"]["sharpe"],
                         "loss": res["loss"], "to": res["turnover_per_year"]})
        rd = pd.DataFrame(rows)
        full.append(rd)
        p2 = rd.loc[rd["phase"] == 2 % nph]
        p2tr = float(p2["tr_sh"].iloc[0]) if len(p2) else np.nan
        p2va = float(p2["va_sh"].iloc[0]) if len(p2) else np.nan
        # staggered phase-average
        if k >= 2:
            wst = X.apply_schedule_staggered(tgt, tf, k)
            rst = X.evaluate(wst, tf, funding_on=True, entry_lag=1)
            st_tr, st_va, st_loss, st_to = rst["train"]["sharpe"], rst["valid"]["sharpe"], rst["loss"], rst["turnover_per_year"]
        else:
            st_tr, st_va, st_loss, st_to = np.nan, np.nan, np.nan, np.nan
        summ.append({
            "tf": tf, "factor": key, "n": n, "k": k,
            "ph2_tr": p2tr, "ph2_va": p2va,
            "med_tr": rd["tr_sh"].median(), "med_va": rd["va_sh"].median(),
            "min_tr": rd["tr_sh"].min(), "max_tr": rd["tr_sh"].max(),
            "min_va": rd["va_sh"].min(), "max_va": rd["va_sh"].max(),
            "std_va": rd["va_sh"].std(),
            "frac_va_pos": float((rd["va_sh"] > 0).mean()),
            "frac_tr_gt1": float((rd["tr_sh"] > 1.0).mean()),
            "frac_va_gt1": float((rd["va_sh"] > 1.0).mean()),
            "frac_both_gt1": float(((rd["tr_sh"] > 1.0) & (rd["va_sh"] > 1.0)).mean()),
            "stagger_tr": st_tr, "stagger_va": st_va, "stagger_to": st_to,
            "to_ph2": float(p2["to"].iloc[0]) if len(p2) else np.nan,
        })
        print(f"{tf}_{key}_n{n}_d{k}: ph2 {p2tr:.2f}/{p2va:.2f} | phase median {rd['tr_sh'].median():.2f}/{rd['va_sh'].median():.2f} "
              f"| va range [{rd['va_sh'].min():.2f},{rd['va_sh'].max():.2f}] | frac both>1 {((rd['tr_sh'] > 1.0) & (rd['va_sh'] > 1.0)).mean():.2f} "
              f"| staggered {st_tr:.2f}/{st_va:.2f} TO {st_to:.0f} | t {time.time()-t0:.0f}s", flush=True)
    df = pd.concat(full, ignore_index=True)
    df.to_csv(os.path.join(LAB, "s5_phase_raw.csv"), index=False)
    sd = pd.DataFrame(summ)
    sd["min_tv_ph"] = sd[["min_tr", "min_va"]].min(axis=1)
    sd["med_tv"] = sd[["med_tr", "med_va"]].min(axis=1)
    sd.to_csv(os.path.join(LAB, "s5_phase_summary.csv"), index=False)
    print("\n--- sorted by phase-median min(train,valid) ---")
    print(sd.sort_values("med_tv", ascending=False).round(2).to_string(index=False))
    print("\n--- sorted by staggered min(train,valid) ---")
    sd["st_min"] = sd[["stagger_tr", "stagger_va"]].min(axis=1)
    print(sd.sort_values("st_min", ascending=False).round(2).to_string(index=False))


if __name__ == "__main__":
    main()
