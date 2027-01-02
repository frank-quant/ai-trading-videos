# -*- coding: utf-8 -*-
"""Exp8: 波动率目标在 N/skip 邻域上的稳健性（1d weekly net eq，entry 缩放）。"""
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T

pd.set_option("display.width", 340)


def make_g(kind, w0, data, target, lb, rule="weekly"):
    if kind == "self":
        return T.vol_target_g(w0, data, target=target, lookback=lb, rule=rule)
    ret = data["close"].pct_change()
    if kind == "btc":
        v = ret["BTC"].rolling(lb, min_periods=max(10, lb // 2)).std().shift(1) * np.sqrt(365.0)
    elif kind == "market":
        v = ret.mean(axis=1).rolling(lb, min_periods=max(10, lb // 2)).std().shift(1) * np.sqrt(365.0)
    elif kind == "avgvol":
        v = (ret.rolling(lb, min_periods=max(10, lb // 2)).std() * np.sqrt(365.0)).mean(axis=1).shift(1)
    else:
        raise ValueError(kind)
    g = (target / v.clip(lower=1e-6)).clip(0.0, 1.0)
    return pd.Series(g.reindex(data["open"].index.floor("D")).fillna(1.0).to_numpy(), index=w0.index)


def main():
    t0 = time.time()
    data = T.load("1d")
    close = data["close"]
    rows = []
    bases = [(28, 4), (28, 5), (30, 5), (30, 6), (32, 5), (32, 7)]
    for N, skip in bases:
        sig = T.sign_signal(T.ts_mom(close, N, skip))
        w0 = T.equal_weights(sig, 1.0)
        sig_reb = T.rebalance(sig, "weekly")
        w_base = T.rebalance(w0, "weekly")
        for kind, target, lb in [("none", None, None)] + [(k, t, l) for k in ["self", "market", "btc"] for t in [0.25, 0.30] for l in [30, 60]]:
            if kind == "none":
                w = w_base
                g = pd.Series(1.0, index=w0.index)
            else:
                g = make_g(kind, w0, data, target, lb)
                w = T.entry_scaled_weights(sig_reb, g, per_asset=0.05)
            b = T.basic(w, data)
            tm = T.trade_metrics(w, data, compound=True)
            rows.append({
                "N": N, "skip": skip, "kind": kind, "target": target, "lb": lb,
                "tr_sh": b["tr_sh"], "va_sh": b["va_sh"], "loss": b["loss"],
                "tr_ar": b["tr_ar"], "va_ar": b["va_ar"], "tr_mdd": b["tr_mdd"], "va_mdd": b["va_mdd"],
                "to": b["to_year"], "avg_gross": b["avg_gross"],
                "tr_sh_close": tm["tr_sh_close"], "va_sh_close": tm["va_sh_close"], "loss_close": tm["loss_close"],
                "sh_2021": b["sh_2021"], "sh_2022": b["sh_2022"], "sh_2023": b["sh_2023"],
                "sh_2024H1": b["sh_2024H1"], "sh_2024H2": b["sh_2024H2"], "sh_2025H1": b["sh_2025H1"],
            })
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(T.RESULT_DIR, "exp8_vt_robust.csv"), index=False)
    print("configs", len(df), f"{time.time()-t0:.1f}s")
    cols = ["N", "skip", "kind", "target", "lb", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd",
            "to", "avg_gross", "tr_sh_close", "va_sh_close", "loss_close",
            "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]
    print(df.sort_values("loss_close").to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== pivot: entry-mode valid close-date Sharpe =====")
    print(df[df["kind"] != "none"].pivot_table(index=["N", "skip"], columns=["kind", "target", "lb"], values="va_sh_close").round(3).to_string())
    print("\n===== pivot: MTM valid Sharpe =====")
    print(df[df["kind"] != "none"].pivot_table(index=["N", "skip"], columns=["kind", "target", "lb"], values="va_sh").round(3).to_string())
    print("\n===== pivot: close-date train Sharpe =====")
    print(df[df["kind"] != "none"].pivot_table(index=["N", "skip"], columns=["kind", "target", "lb"], values="tr_sh_close").round(3).to_string())


if __name__ == "__main__":
    main()
