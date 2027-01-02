# -*- coding: utf-8 -*-
"""Exp10: 集成信号 (E2/E1 多数投票) + 波动率目标。"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T
import common as C

pd.set_option("display.width", 340)

ENS = {
    "E2": [(28, 4), (28, 5), (28, 6), (30, 5), (32, 5)],
    "E1": [(25, 5), (28, 5), (30, 5), (32, 5), (35, 5)],
    "E4": [(25, 4), (28, 5), (30, 5), (32, 5), (35, 6)],
}


def g_for(kind, w0, data, target, lb):
    if kind == "self":
        return T.vol_target_g(w0, data, target=target, lookback=lb, rule="weekly")
    ret = data["close"].pct_change()
    if kind == "btc":
        v = ret["BTC"].rolling(lb, min_periods=max(10, lb // 2)).std().shift(1) * np.sqrt(365.0)
    elif kind == "market":
        v = ret.mean(axis=1).rolling(lb, min_periods=max(10, lb // 2)).std().shift(1) * np.sqrt(365.0)
    g = (target / v.clip(lower=1e-6)).clip(0.0, 1.0)
    return pd.Series(g.reindex(data["open"].index.floor("D")).fillna(1.0).to_numpy(), index=w0.index)


def main():
    data = T.load("1d")
    close = data["close"]
    rows = []
    for name, pairs in ENS.items():
        vote = sum(np.sign(T.ts_mom(close, n, s)) for n, s in pairs) / len(pairs)
        sig = T.sign_signal(vote)
        w0 = T.equal_weights(sig, 1.0)
        sig_reb = T.rebalance(sig, "weekly")
        for kind, tgt, lb in [("none", None, None), ("market", 0.35, 60), ("self", 0.20, 60),
                              ("btc", 0.30, 30), ("market", 0.40, 60)]:
            if kind == "none":
                w = T.rebalance(w0, "weekly")
            else:
                g = g_for(kind, w0, data, tgt, lb)
                w = T.entry_scaled_weights(sig_reb, g, per_asset=0.05)
            b = T.basic(w, data)
            tm = T.trade_metrics(w, data, compound=True)
            va = b["_daily"].loc[(b["_daily"].index >= C.VALID_START) & (b["_daily"].index < C.VALID_END)]
            exnov = va[~((va.index.year == 2024) & (va.index.month == 11))]
            sh_exnov = float(exnov.mean() / exnov.std() * np.sqrt(365.0)) if exnov.std() > 0 else 0.0
            rows.append({"name": name, "vt": kind if kind == "none" else f"{kind}{tgt:.2f}/{lb}",
                         "tr_sh": b["tr_sh"], "va_sh": b["va_sh"], "loss": b["loss"],
                         "tr_ar": b["tr_ar"], "va_ar": b["va_ar"], "tr_mdd": b["tr_mdd"], "va_mdd": b["va_mdd"],
                         "to": b["to_year"], "avg_gross": b["avg_gross"], "va_exnov": sh_exnov,
                         "tr_sh_close": tm["tr_sh_close"], "va_sh_close": tm["va_sh_close"],
                         "loss_close": tm["loss_close"], "n_va": b["n_va"],
                         "sh_2021": b["sh_2021"], "sh_2022": b["sh_2022"], "sh_2023": b["sh_2023"],
                         "sh_2024H1": b["sh_2024H1"], "sh_2024H2": b["sh_2024H2"], "sh_2025H1": b["sh_2025H1"]})
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(T.RESULT_DIR, "exp10_ensemble_vt.csv"), index=False)
    print(df.sort_values("loss_close").to_string(index=False, float_format=lambda x: f"{x:.3f}"))


if __name__ == "__main__":
    main()
