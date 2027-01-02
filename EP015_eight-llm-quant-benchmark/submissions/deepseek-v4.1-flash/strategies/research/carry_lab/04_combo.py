# -*- coding: utf-8 -*-
"""funding × momentum 组合：
A) 两袖组合：w = alpha*w_carry + (1-alpha)*w_mom（各自 gross=1，最终 gross=1）
B) 单分数 tilt：score = rank(mom) - lam * rank(funding)
"""
import os
import sys
import time
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L

COLS = ["tag", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to", "fee_drag",
        "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]

MOM_CFG = {
    "m14r14n4": (14, 0, False, 14, 4),
    "m14r7n4": (14, 0, False, 7, 4),
    "m14r14n5": (14, 0, False, 14, 5),
    "m20r14n5": (20, 0, False, 14, 5),
    "m14s1r14n5": (14, 1, False, 14, 5),
    "m14vr14n4": (14, 0, True, 14, 4),
    "m20vr10n4": (20, 0, True, 10, 4),
    "m10r14n5": (10, 0, False, 14, 5),
    "m7r14n5": (7, 0, False, 14, 5),
}
CARRY_CFG = {
    "c1r7n10": (1, 7, 10),
    "c2r7n6": (2, 7, 6),
    "c3r7n6": (3, 7, 6),
    "c3r7n8": (3, 7, 8),
    "c7r5n6": (7, 5, 6),
    "c5r5n8": (5, 5, 8),
    "c2r14n6": (2, 14, 6),
    "c10r7n5": (10, 7, 5),
}


def mom_weights(m, cfg):
    Ld, sk, va, every, n = cfg
    s = m.mom(Ld, skip_days=sk, vol_adj=va, vol_days=20)
    return L.rebalance(s, every_days=every, n_long=n, n_short=n)


def carry_weights(m, cfg):
    k, every, n = cfg
    s = -m.funding(k, "mean")
    return L.rebalance(s, every_days=every, n_long=n, n_short=n)


def main():
    m = L.Market("1d")
    t0 = time.time()

    # ---------- A. sleeve blend --------------------------------------------
    rowsA = []
    Wm = {name: mom_weights(m, cfg) for name, cfg in MOM_CFG.items()}
    Wc = {name: carry_weights(m, cfg) for name, cfg in CARRY_CFG.items()}
    for mn, wm in Wm.items():
        for cn, wc in Wc.items():
            for alpha in [0.0, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0]:
                w = alpha * wc + (1 - alpha) * wm
                r = L.base_row(w, m, f"blend_{mn}_{cn}_a{alpha:.1f}", family="blend",
                               mom=mn, carry=cn, alpha=alpha)
                rowsA.append(r)
    dA = L.save_csv(rowsA, "combo_blend_1d.csv")
    print(f"[A] blend done {time.time()-t0:.1f}s, {len(dA)} rows")
    print("\n===== blend: top 25 by EP004 loss =====")
    print(dA.sort_values("loss")[COLS].head(25).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    dA["avg_sh"] = (dA.tr_sh + dA.va_sh) / 2
    dA["min_sh"] = dA[["tr_sh", "va_sh"]].min(axis=1)
    print("\n===== blend: top 20 by avg(train,valid) =====")
    print(dA.sort_values("avg_sh", ascending=False)[COLS + ["avg_sh"]].head(20).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== blend: top 15 by min(train,valid) =====")
    print(dA.sort_values("min_sh", ascending=False)[COLS + ["min_sh"]].head(15).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== blend: mean across pairs by alpha =====")
    print(dA.groupby("alpha")[["tr_sh", "va_sh", "loss", "to", "sh_2022", "sh_2023", "sh_2024H1"]].mean().round(3).to_string())

    # ---------- B. single-score rank tilt -----------------------------------
    rowsB = []
    f_cache = {}
    for k in [1, 3, 5, 7, 10]:
        f_cache[k] = m.funding(k, "mean").rank(axis=1, pct=True)
    mom_cache = {}
    for Ld, sk, va in [(14, 0, False), (14, 0, True), (14, 1, False), (20, 0, False),
                       (20, 0, True), (10, 0, False), (7, 0, False)]:
        key = f"L{Ld}s{sk}{'v' if va else ''}"
        mom_cache[key] = m.mom(Ld, skip_days=sk, vol_adj=va, vol_days=20).rank(axis=1, pct=True)
    for mk, rm in mom_cache.items():
        for k in [1, 3, 5, 7, 10]:
            rf = f_cache[k]
            for lam in [0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0]:
                score = rm - lam * rf
                for every in [3, 5, 7, 10, 14]:
                    for n in [4, 5, 6, 8]:
                        w = L.rebalance(score, every_days=every, n_long=n, n_short=n)
                        r = L.base_row(w, m, f"tilt_{mk}_k{k}_l{lam}_r{every}_n{n}",
                                       family="tilt", mom=mk, k=k, lam=lam, every=every, n=n)
                        rowsB.append(r)
        print(f"[B] mom {mk} done {time.time()-t0:.1f}s")
    dB = L.save_csv(rowsB, "combo_tilt_1d.csv")
    print(f"[B] tilt done {time.time()-t0:.1f}s, {len(dB)} rows")
    dB["avg_sh"] = (dB.tr_sh + dB.va_sh) / 2
    dB["min_sh"] = dB[["tr_sh", "va_sh"]].min(axis=1)
    print("\n===== tilt: top 30 by EP004 loss =====")
    print(dB.sort_values("loss")[COLS].head(30).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== tilt: top 25 by avg(train,valid) =====")
    print(dB.sort_values("avg_sh", ascending=False)[COLS + ["avg_sh"]].head(25).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== tilt: top 20 by min(train,valid) =====")
    print(dB.sort_values("min_sh", ascending=False)[COLS + ["min_sh"]].head(20).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== tilt: marginal mean by lam (over all mom/k/r/n) =====")
    print(dB.groupby("lam")[["tr_sh", "va_sh", "loss", "to", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2"]].mean().round(3).to_string())
    print("\n===== tilt: marginal mean by k =====")
    print(dB.groupby("k")[["tr_sh", "va_sh", "loss", "to"]].mean().round(3).to_string())
    print(f"\ntotal {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
