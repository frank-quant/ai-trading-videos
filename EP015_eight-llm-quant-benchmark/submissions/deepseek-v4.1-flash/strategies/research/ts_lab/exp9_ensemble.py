# -*- coding: utf-8 -*-
"""Exp9: 多窗口 TSMOM 集成（均值分数 / 多数投票）+ 可选市场波动目标。"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T
import common as C

pd.set_option("display.width", 340)

ENSEMBLES = {
    "E1_N25-35_s5": [(n, 5) for n in [25, 28, 30, 32, 35]],
    "E2_28s4-6_30-32s5": [(28, 4), (28, 5), (28, 6), (30, 5), (32, 5)],
    "E3_N20-50_s5": [(n, 5) for n in [20, 25, 30, 40, 50]],
    "E4_mixed_s4-6": [(25, 4), (28, 5), (30, 5), (32, 5), (35, 6)],
    "E5_mixed_skip3-7": [(20, 3), (25, 4), (30, 5), (40, 6), (50, 7)],
    "E6_N20-40_s4-6": [(n, s) for n in [20, 30, 40] for s in [4, 5, 6]],
    "E7_N15-50_s5": [(n, 5) for n in [15, 20, 30, 40, 50]],
    "E8_N25-35_s3-7": [(n, s) for n in [25, 30, 35] for s in [3, 5, 7]],
}
SINGLE = [("single_30_5", [(30, 5)]), ("single_28_5", [(28, 5)]), ("single_32_5", [(32, 5)])]


def market_g(close, target=0.35, lb=60):
    ret = close.pct_change()
    v = ret.mean(axis=1).rolling(lb, min_periods=max(10, lb // 2)).std().shift(1) * np.sqrt(365.0)
    g = (target / v.clip(lower=1e-6)).clip(0.0, 1.0)
    return g.fillna(1.0)


def main():
    data = T.load("1d")
    close = data["close"]
    rows = []
    for name, pairs in SINGLE + list(ENSEMBLES.items()):
        scores = [T.ts_mom(close, n, s) for n, s in pairs]
        signs = [np.sign(x) for x in scores]
        avg_score = sum(scores) / len(scores)
        vote = sum(signs) / len(signs)
        sig_mean = T.sign_signal(avg_score)
        sig_vote = T.sign_signal(vote)
        for variant, sig in [("mean", sig_mean), ("vote", sig_vote)]:
            if len(pairs) == 1 and variant == "vote":
                continue
            w0 = T.equal_weights(sig, 1.0)
            w = T.rebalance(w0, "weekly")
            b = T.basic(w, data)
            tm = T.trade_metrics(w, data, compound=True)
            va = b["_daily"].loc[(b["_daily"].index >= C.VALID_START) & (b["_daily"].index < C.VALID_END)]
            exnov = va[~((va.index.year == 2024) & (va.index.month == 11))].copy()
            sh_exnov = float(exnov.mean() / exnov.std() * np.sqrt(365.0)) if exnov.std() > 0 else 0.0
            rows.append({"name": name, "variant": variant, "tr_sh": b["tr_sh"], "va_sh": b["va_sh"],
                         "loss": b["loss"], "tr_ar": b["tr_ar"], "va_ar": b["va_ar"],
                         "tr_mdd": b["tr_mdd"], "va_mdd": b["va_mdd"], "to": b["to_year"],
                         "avg_gross": b["avg_gross"], "va_exnov": sh_exnov,
                         "tr_sh_close": tm["tr_sh_close"], "va_sh_close": tm["va_sh_close"],
                         "n_va": b["n_va"],
                         "sh_2021": b["sh_2021"], "sh_2022": b["sh_2022"], "sh_2023": b["sh_2023"],
                         "sh_2024H1": b["sh_2024H1"], "sh_2024H2": b["sh_2024H2"], "sh_2025H1": b["sh_2025H1"]})
        # market VT on mean-score signal
        g = market_g(close, 0.35, 60)
        w0 = T.equal_weights(sig_mean, 1.0)
        sig_reb = T.rebalance(sig_mean, "weekly")
        wvt = T.entry_scaled_weights(sig_reb, pd.Series(g.to_numpy(), index=w0.index), per_asset=0.05)
        b = T.basic(wvt, data)
        tm = T.trade_metrics(wvt, data, compound=True)
        va = b["_daily"].loc[(b["_daily"].index >= C.VALID_START) & (b["_daily"].index < C.VALID_END)]
        exnov = va[~((va.index.year == 2024) & (va.index.month == 11))].copy()
        sh_exnov = float(exnov.mean() / exnov.std() * np.sqrt(365.0)) if exnov.std() > 0 else 0.0
        rows.append({"name": name, "variant": "mean+VT35", "tr_sh": b["tr_sh"], "va_sh": b["va_sh"],
                     "loss": b["loss"], "tr_ar": b["tr_ar"], "va_ar": b["va_ar"],
                     "tr_mdd": b["tr_mdd"], "va_mdd": b["va_mdd"], "to": b["to_year"],
                     "avg_gross": b["avg_gross"], "va_exnov": sh_exnov,
                     "tr_sh_close": tm["tr_sh_close"], "va_sh_close": tm["va_sh_close"],
                     "n_va": b["n_va"],
                     "sh_2021": b["sh_2021"], "sh_2022": b["sh_2022"], "sh_2023": b["sh_2023"],
                     "sh_2024H1": b["sh_2024H1"], "sh_2024H2": b["sh_2024H2"], "sh_2025H1": b["sh_2025H1"]})
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(T.RESULT_DIR, "exp9_ensemble.csv"), index=False)
    cols = ["name", "variant", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to",
            "avg_gross", "va_exnov", "tr_sh_close", "va_sh_close", "n_va",
            "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]
    print(df.sort_values("loss").to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== by variant mean =====")
    print(df.groupby("variant")[["tr_sh", "va_sh", "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]].mean().round(3).to_string())


if __name__ == "__main__":
    main()
