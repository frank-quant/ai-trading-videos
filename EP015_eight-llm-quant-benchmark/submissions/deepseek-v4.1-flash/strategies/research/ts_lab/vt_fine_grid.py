# -*- coding: utf-8 -*-
"""波动率目标精细网格（entry 缩放，1d TSMOM 30/5 weekly net eq）。"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T

pd.set_option("display.width", 340)


def g_for(kind, w0, data, target, lb):
    if kind == "self":
        return T.vol_target_g(w0, data, target=target, lookback=lb, rule="weekly")
    ret = data["close"].pct_change()
    if kind == "btc":
        v = ret["BTC"].rolling(lb, min_periods=max(10, lb // 2)).std().shift(1) * np.sqrt(365.0)
    elif kind == "market":
        v = ret.mean(axis=1).rolling(lb, min_periods=max(10, lb // 2)).std().shift(1) * np.sqrt(365.0)
    elif kind == "avgvol":
        v = (ret.rolling(lb, min_periods=max(10, lb // 2)).std() * np.sqrt(365.0)).mean(axis=1).shift(1)
    g = (target / v.clip(lower=1e-6)).clip(0.0, 1.0)
    return pd.Series(g.reindex(data["open"].index.floor("D")).fillna(1.0).to_numpy(), index=w0.index)


def main():
    data = T.load("1d")
    close = data["close"]
    sig = T.sign_signal(T.ts_mom(close, 30, 5))
    w0 = T.equal_weights(sig, 1.0)
    sig_reb = T.rebalance(sig, "weekly")
    grid = {
        "self": [(t, l) for t in [0.20, 0.25, 0.30] for l in [30, 60, 90]],
        "market": [(t, l) for t in [0.30, 0.35, 0.40, 0.45] for l in [30, 60, 90]],
        "btc": [(t, l) for t in [0.25, 0.30, 0.35] for l in [30, 60, 90]],
    }
    rows = []
    for kind, pairs in grid.items():
        for tgt, lb in pairs:
            g = g_for(kind, w0, data, tgt, lb)
            w = T.entry_scaled_weights(sig_reb, g, per_asset=0.05)
            b = T.basic(w, data)
            tm = T.trade_metrics(w, data, compound=True)
            rows.append({"kind": kind, "target": tgt, "lb": lb, "tr_sh": b["tr_sh"], "va_sh": b["va_sh"],
                         "loss": b["loss"], "tr_ar": b["tr_ar"], "va_ar": b["va_ar"],
                         "tr_mdd": b["tr_mdd"], "va_mdd": b["va_mdd"], "to": b["to_year"],
                         "avg_gross": b["avg_gross"], "tr_sh_close": tm["tr_sh_close"],
                         "va_sh_close": tm["va_sh_close"], "loss_close": tm["loss_close"],
                         "sh_2023": b["sh_2023"], "sh_2024H1": b["sh_2024H1"], "sh_2024H2": b["sh_2024H2"],
                         "sh_2025H1": b["sh_2025H1"]})
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(T.RESULT_DIR, "vt_fine_grid.csv"), index=False)
    print(df.sort_values("loss_close").to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== market entry pivot: valid close =====")
    print(df[df["kind"] == "market"].pivot_table(index=["lb"], columns=["target"], values=["va_sh_close", "tr_sh_close", "va_sh", "tr_sh"]).round(3).to_string())
    print("\n===== self entry pivot: valid close =====")
    print(df[df["kind"] == "self"].pivot_table(index=["lb"], columns=["target"], values=["va_sh_close", "tr_sh_close", "va_sh", "tr_sh"]).round(3).to_string())


if __name__ == "__main__":
    main()
