# -*- coding: utf-8 -*-
"""相位平滑版本的 gross 归一化对照：把每日目标权重缩放到 Σ|w|=1，验证 Sharpe 近似不变、
AR/MDD/TO 同比例放大（对应“满仓”执行口径）。同时补齐各配置平均 gross。"""
import os
import sys
import importlib
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L
import common as C

R = importlib.import_module("08_robust")
F = R.F
D = importlib.import_module("10_stagger_detail")
S = importlib.import_module("13_short_detail")
WORK = L.WORK


def normalize(w):
    g = w.abs().sum(axis=1).replace(0.0, np.nan)
    return w.div(g, axis=0).fillna(0.0)


def main():
    m = L.Market("1d")
    tv = ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5))
    cases = {
        "S1_blend_c3n8_a0.5_trendvol": D.staggered_weights(m, R.BASES["BL_c3n8_a0.5"], 14, *tv),
        "S2_blend_c3n6_a0.5_trendvol": D.staggered_weights(m, R.BASES["BL_c3n6_a0.5"], 14, *tv),
        "S3_tilt_k5_l0.75_r7_trendvol": D.staggered_weights(m, R.BASES["TILT_L14v_k5_l0.75_r7n5"], 7, *tv),
        "S4_tilt_k5_l1.5_r10_trendvol": D.staggered_weights(m, R.BASES["TILT_L14v_k5_l1.5_r10n5"], 10, *tv),
        "T20_smooth3_none": S.weights_case(m, dict(type="tilt", mom=(20, 0, True), k=7, lam=1.5, every=3, n=5), [0, 1, 2], None),
        "T20_smooth3_trend_vol": S.weights_case(m, dict(type="tilt", mom=(20, 0, True), k=7, lam=1.5, every=3, n=5), [0, 1, 2], tv),
        "T14_smooth3_none": S.weights_case(m, dict(type="tilt", mom=(14, 0, True), k=5, lam=1.0, every=3, n=5), [0, 1, 2], None),
    }
    rows = []
    for name, w in cases.items():
        g = w.abs().sum(axis=1)
        wn = normalize(w)
        r0 = C.evaluate(w, m.open, funding=m.F)
        r1 = C.evaluate(wn, m.open, funding=m.F)
        rows.append({
            "name": name, "avg_gross": float(g.mean()),
            "tr_sh_raw": r0["train"]["sharpe"], "va_sh_raw": r0["valid"]["sharpe"],
            "tr_ar_raw": r0["train"]["ann_return"], "va_ar_raw": r0["valid"]["ann_return"],
            "tr_mdd_raw": r0["train"]["max_drawdown"], "va_mdd_raw": r0["valid"]["max_drawdown"],
            "to_raw": r0["turnover_per_year"],
            "tr_sh_gross1": r1["train"]["sharpe"], "va_sh_gross1": r1["valid"]["sharpe"],
            "tr_ar_gross1": r1["train"]["ann_return"], "va_ar_gross1": r1["valid"]["ann_return"],
            "tr_mdd_gross1": r1["train"]["max_drawdown"], "va_mdd_gross1": r1["valid"]["max_drawdown"],
            "to_gross1": r1["turnover_per_year"],
        })
        wn.to_csv(os.path.join(WORK, f"weights_{name}_gross1.csv"), encoding="utf-8-sig") if name.startswith("S") else None
        print(f"{name:34s} gross {g.mean():.3f} | raw tr/va {r0['train']['sharpe']:.2f}/{r0['valid']['sharpe']:.2f} "
              f"AR {r0['train']['ann_return']*100:.0f}/{r0['valid']['ann_return']*100:.0f}% TO {r0['turnover_per_year']:.1f} | "
              f"gross1 tr/va {r1['train']['sharpe']:.2f}/{r1['valid']['sharpe']:.2f} "
              f"AR {r1['train']['ann_return']*100:.0f}/{r1['valid']['ann_return']*100:.0f}% "
              f"MDD {r1['train']['max_drawdown']*100:.0f}/{r1['valid']['max_drawdown']*100:.0f}% TO {r1['turnover_per_year']:.1f}")
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(WORK, "gross_normalized_check.csv"), index=False, encoding="utf-8-sig")
    print("\nsaved gross_normalized_check.csv")


if __name__ == "__main__":
    main()
