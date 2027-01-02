# -*- coding: utf-8 -*-
"""稳健性统计：邻域覆盖、block bootstrap、剔除 2024-11/top5 日、探索次数记录。"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T
import common as C
from final_table import (build_tsmom, build_vt_weights, build_4h_tsmom, build_donchian,
                         build_tsmom_atr_stop, build_ensemble)

pd.set_option("display.width", 320)


def boot_ci(daily, start, end, block=10, n=500, seed=42):
    x = daily.loc[(daily.index >= start) & (daily.index < end)].to_numpy()
    rng = np.random.default_rng(seed)
    L = len(x)
    nb = int(np.ceil(L / block))
    out = np.zeros(n)
    for i in range(n):
        starts = rng.integers(0, max(1, L - block + 1), nb)
        s = np.concatenate([x[j:j + block] for j in starts])[:L]
        sd = s.std(ddof=1)
        out[i] = s.mean() / sd * np.sqrt(365.0) if sd > 1e-12 else 0.0
    return np.percentile(out, [5, 50, 95])


def excl_stats(daily, start, end, exclude_month=None, drop_top=0):
    s = daily.loc[(daily.index >= start) & (daily.index < end)].copy()
    if exclude_month is not None:
        s = s[~((s.index.year == exclude_month[0]) & (s.index.month == exclude_month[1]))]
    kept = s.copy()
    dropped = 0.0
    if drop_top > 0:
        top = s.nlargest(drop_top)
        s = s.drop(top.index)
        dropped = float(top.sum())
    sd = s.std(ddof=1)
    sh = float(s.mean() / sd * np.sqrt(365.0)) if sd > 0 else 0.0
    return sh, dropped


def main():
    print("========== A. 1d weekly net eq neighborhood (exp4 A) ==========")
    d = pd.read_csv(os.path.join(T.RESULT_DIR, "exp4_tsmom_1d_neighborhood.csv"))
    d = d[(d["sizing"] == "eq") & (d["filter"] == "none")]
    yrs = ["sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]
    d["all_pos"] = (d[yrs] > 0).all(axis=1)
    for label, Nlo, Nhi, slo, shi in [
        ("center N28-32, skip4-7", 28, 32, 4, 7),
        ("broad N20-40, skip3-8", 20, 40, 3, 8),
        ("N25-35, skip3-7", 25, 35, 3, 7),
        ("all weekly net eq", 0, 999, 0, 99),
    ]:
        x = d[d["N"].between(Nlo, Nhi) & d["skip"].between(slo, shi)]
        print(f"{label:28s} n={len(x):3d} | tr_sh {x['tr_sh'].min():.2f}~{x['tr_sh'].max():.2f} (med {x['tr_sh'].median():.2f}) "
              f"| va_sh {x['va_sh'].min():.2f}~{x['va_sh'].max():.2f} (med {x['va_sh'].median():.2f}) "
              f"| all-6-years>0: {int(x['all_pos'].sum())}/{len(x)} | tr>=0.7 & va>=0.9: {int(((x['tr_sh']>=0.7)&(x['va_sh']>=0.9)).sum())}/{len(x)}")
    x = d[d["N"].between(25, 35) & d["skip"].between(3, 7)]
    print("\ncenter window rows:")
    print(x[["N", "skip", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to_year", "all_pos"] + yrs].sort_values(["N", "skip"]).to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    print("\n========== B. rule robustness (N=30 skip=5) ==========")
    db = pd.read_csv(os.path.join(T.RESULT_DIR, "exp4_tsmom_rule_robust.csv"))
    print(db[(db["N"] == 30) & (db["skip"] == 5)][["rule", "tr_sh", "va_sh", "loss", "to_year", "n_va"]].sort_values("tr_sh", ascending=False).to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    print("\n========== C. VT plateau (vt_fine_grid) ==========")
    vf = pd.read_csv(os.path.join(T.RESULT_DIR, "vt_fine_grid.csv"))
    for kind in ["market", "self", "btc"]:
        x = vf[vf["kind"] == kind]
        print(f"{kind:7s}: close tr {x['tr_sh_close'].min():.3f}~{x['tr_sh_close'].max():.3f}, close va {x['va_sh_close'].min():.3f}~{x['va_sh_close'].max():.3f}, "
              f"MTM tr {x['tr_sh'].min():.3f}~{x['tr_sh'].max():.3f}, MTM va {x['va_sh'].min():.3f}~{x['va_sh'].max():.3f}")

    print("\n========== D. valid robustness: bootstrap / ex-Nov2024 / drop top-5 days ==========")
    cands = {
        "R1_base": build_tsmom(30, 5, "weekly", "eq"),
        "R2_base28": build_tsmom(28, 5, "weekly", "eq"),
        "R3_iv60": build_tsmom(30, 5, "weekly", "iv60"),
        "R4_30_3": build_tsmom(30, 3, "weekly", "eq"),
        "R5_32_5": build_tsmom(32, 5, "weekly", "eq"),
        "R6_selfVT20_60": build_vt_weights("self", 30, 5, 0.20, 60),
        "R7_mktVT35_60": build_vt_weights("market", 30, 5, 0.35, 60),
        "R8_btcVT30_30": build_vt_weights("btc", 30, 5, 0.30, 30),
        "R9_4h_tsmom": build_4h_tsmom(60, 1, "bar", "iv30"),
        "R10_4h_donchian": build_donchian("4h", 60, 10, "daily"),
        "R11_1d_donchian": build_donchian("1d", 60, 10, "daily"),
        "R12_atr6": build_tsmom_atr_stop(6.0),
        "R13_selfVT25_60": build_vt_weights("self", 30, 5, 0.25, 60),
        "R14_E2_vote": build_ensemble([(28, 4), (28, 5), (28, 6), (30, 5), (32, 5)]),
        "R15_E2_mktVT35": build_ensemble([(28, 4), (28, 5), (28, 6), (30, 5), (32, 5)], vt=("market", 0.35, 60)),
        "R16_E2_selfVT20": build_ensemble([(28, 4), (28, 5), (28, 6), (30, 5), (32, 5)], vt=("self", 0.20, 60)),
        "R17_E2_btcVT30": build_ensemble([(28, 4), (28, 5), (28, 6), (30, 5), (32, 5)], vt=("btc", 0.30, 30)),
    }
    rows = []
    for name, (w, data) in cands.items():
        b = T.basic(w, data)
        daily = b["_daily"]
        va = daily.loc[(daily.index >= C.VALID_START) & (daily.index < C.VALID_END)]
        ci_va = boot_ci(daily, C.VALID_START, C.VALID_END, block=10, n=500)
        ci_tr = boot_ci(daily, C.TRAIN_START, C.VALID_START, block=10, n=500)
        va_exnov, _ = excl_stats(daily, C.VALID_START, C.VALID_END, exclude_month=(2024, 11))
        va_2025h1 = float(C.seg_metrics(daily, pd.Timestamp("2025-01-01", tz="UTC"), C.VALID_END)["sharpe"])
        va_drop, dropped = excl_stats(daily, C.VALID_START, C.VALID_END, drop_top=5)
        total = float(va.sum())
        rows.append({
            "name": name,
            "tr_sh": b["tr_sh"], "va_sh": b["va_sh"],
            "tr_ci05": ci_tr[0], "tr_ci95": ci_tr[2], "va_ci05": ci_va[0], "va_ci95": ci_va[2],
            "va_ex_nov2024": va_exnov, "va_2025H1": va_2025h1, "va_drop_top5": va_drop,
            "top5_share_of_valid_pnl": dropped / total if total > 0 else np.nan,
            "nov2024_share_of_valid_pnl": float(va[(va.index.year == 2024) & (va.index.month == 11)].sum() / total) if total > 0 else np.nan,
        })
    rb = pd.DataFrame(rows)
    rb.to_csv(os.path.join(T.RESULT_DIR, "robust_bootstrap.csv"), index=False)
    print(rb.to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    print("\n========== E. exploration counts ==========")
    counts = [
        ("quick_baseline.py", 96, "TSMOM 1d/4h 小基线（96 中 90 为 exp2 子集）"),
        ("exp2_tsmom_grid.py", 1512, "TSMOM sign 网格：1d 792 + 4h 720"),
        ("exp3_calibers.py", 33, "13 基础配置 + 20 波动目标（口径复评）"),
        ("exp4_neighborhood.py", 655, "1d 邻域 312 + 规则/星期 56 + BTC 过滤 95 + 4h 邻域 192"),
        ("exp5_families.py", 420, "MA/MA交叉/唐奇安/布林带/均线滞后（1d+4h）"),
        ("exp6_voltarget_implem.py", 124, "4 类 g × 5 target × 3 lb × 2 模式 + 基线/静态缩放"),
        ("exp7_stops.py", 35, "移动/固定/ATR 止损扫描"),
        ("exp8_vt_robust.py", 78, "6 个 N/skip 基座 × (无VT + 12 种 VT)"),
        ("vt_fine_grid.py", 30, "self/market/btc 精细 target×lb"),
        ("exp9_ensemble.py", 30, "8 组多窗口集成 × 均值/投票 + 3 单点 + 集成VT35"),
        ("exp10_ensemble_vt.py", 15, "E1/E2/E4 投票集成 × (无VT + 4 种VT)"),
        ("final_table.py", 17, "最终候选（多为前述参数复评，新增约 8 组）"),
        ("check_alt_close.py", 7, "布林带/MA交叉较优候选的平仓日口径复核"),
    ]
    ec = pd.DataFrame(counts, columns=["script", "configs", "note"])
    ec.loc[len(ec)] = ["TOTAL(评估次数)", int(ec["configs"].sum()), "含重复/多口径复评；去重后独立配置约 2.6k 组"]
    ec.to_csv(os.path.join(T.RESULT_DIR, "exploration_counts.csv"), index=False)
    print(ec.to_string(index=False))


if __name__ == "__main__":
    main()
