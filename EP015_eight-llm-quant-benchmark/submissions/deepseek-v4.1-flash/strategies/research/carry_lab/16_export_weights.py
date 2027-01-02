# -*- coding: utf-8 -*-
"""导出报告主推配置的目标权重（index=日期, columns=币种；正=多、负=空，为资金占比），供 lead 移植核对。"""
import os
import sys
import importlib
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L

R = importlib.import_module("08_robust")
F = R.F
D = importlib.import_module("10_stagger_detail")
S = importlib.import_module("13_short_detail")
WORK = L.WORK


def main():
    m = L.Market("1d")
    tv = ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5))
    out = {}
    # S3/S4/S5（相位平滑）
    out["S3_tilt_k5_l0.75_r7_trendvol"] = D.staggered_weights(m, R.BASES["TILT_L14v_k5_l0.75_r7n5"], 7, *tv)
    out["S4_tilt_k5_l1.5_r10_trendvol"] = D.staggered_weights(m, R.BASES["TILT_L14v_k5_l1.5_r10n5"], 10, *tv)
    out["S5_tilt_k5_l1.5_r10_none"] = D.staggered_weights(m, R.BASES["TILT_L14v_k5_l1.5_r10n5"], 10, "none", None)
    # T20 smooth3 / T20g / T14 smooth3（3 日相位平滑）
    T20 = dict(type="tilt", mom=(20, 0, True), k=7, lam=1.5, every=3, n=5)
    T14 = dict(type="tilt", mom=(14, 0, True), k=5, lam=1.0, every=3, n=5)
    out["T20_smooth3_none"] = S.weights_case(m, T20, [0, 1, 2], None)
    out["T20_smooth3_trend_vol"] = S.weights_case(m, T20, [0, 1, 2], tv)
    out["T14_smooth3_none"] = S.weights_case(m, T14, [0, 1, 2], None)
    # 单相位
    for nm, spec in [("F4_blend_c3n6_a0.5_trendvol", dict(type="blend", mom=(14, 0, False, 14, 4), carry=(3, 7, 6), alpha=0.5)),
                     ("F8_tilt_L14v_k5_l1.5_r10n5", dict(type="tilt", mom=(14, 0, True), k=5, lam=1.5, every=10, n=5)),
                     ("F10_tilt_L20v_k7_l1.5_r3n5", dict(type="tilt", mom=(20, 0, True), k=7, lam=1.5, every=3, n=5)),
                     ("F13_carry_k3r7n6", dict(type="carry", cfg=(3, 7, 6))),
                     ("F12_mom14r14n4", dict(type="mom", cfg=(14, 0, False, 14, 4)))]:
        w, dates = R.build_shifted(m, spec, shift=0)
        if "trendvol" in nm:
            expo, side = F.overlay(m, tv[0], **tv[1])
            w = F.apply_overlay(w, dates, expo, side)
        out[nm] = w
    # S1/S3 归一化到 gross=1 的备选（每日缩放；Sharpe 基本不变）
    for nm, src in [("S1_norm", "S1_tilt_k5_l0.75_r7_trendvol"), ("S3_norm", "S3_tilt_k5_l1.5_r10_trendvol")]:
        pass
    for nm in ["S3_tilt_k5_l0.75_r7_trendvol", "S4_tilt_k5_l1.5_r10_trendvol"]:
        w = out[nm]
        g = w.abs().sum(axis=1).replace(0, np.nan)
        out[f"{nm}_gross1"] = w.div(g, axis=0).fillna(0.0)
    for nm, w in out.items():
        w.to_csv(os.path.join(WORK, f"weights_{nm}.csv"), encoding="utf-8-sig")
        g = w.abs().sum(axis=1)
        pos = w.clip(lower=0).sum(axis=1)
        neg = -w.clip(upper=0).sum(axis=1)
        print(f"{nm:36s} rows={len(w)} gross_mean={g.mean():.3f} long={pos.mean():.3f} short={neg.mean():.3f} "
              f"maxw={w.abs().max().max():.3f} first={(g>1e-12).idxmax().date()}")
    print("\nsaved", len(out), "weight files")


if __name__ == "__main__":
    main()
