# -*- coding: utf-8 -*-
"""Exp6: 波动率目标 overlay 的可实现版本对比（明星配置 1d TSMOM 30/5 weekly net eq）。

g 来源：
  self   : 策略自身过去日频净收益的滚动年化波动（需在策略内复算净值，较复杂）
  btc    : BTC 日收益滚动年化波动（populate_indicators 可直接算）
  market : 20 币等权市场的日收益滚动波动（可由全池 close 计算）
  avgvol : 20 币各自滚动年化波动的均值（横截面平均）
缩放方式：full（每周按 g 重设全部目标权重，需调存量仓位）vs entry（只在开仓时按 g 定仓位，custom_stake 可近似）。
"""
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T
import common as C

pd.set_option("display.width", 340)


def build_g(kind, w0, data, target, lb, rule="weekly"):
    if kind == "self":
        return T.vol_target_g(w0, data, target=target, lookback=lb, rule=rule)
    close = data["close"]
    ret = close.pct_change()
    if kind == "btc":
        v = ret["BTC"].rolling(lb, min_periods=max(10, lb // 2)).std().shift(1) * np.sqrt(365.0)
    elif kind == "market":
        v = ret.mean(axis=1).rolling(lb, min_periods=max(10, lb // 2)).std().shift(1) * np.sqrt(365.0)
    elif kind == "avgvol":
        v = (ret.rolling(lb, min_periods=max(10, lb // 2)).std() * np.sqrt(365.0)).mean(axis=1).shift(1)
    else:
        raise ValueError(kind)
    g = (target / v.clip(lower=1e-6)).clip(lower=0.0, upper=1.0)
    return pd.Series(g.reindex(data["open"].index.floor("D")).fillna(1.0).to_numpy(), index=w0.index)


def main():
    t0 = time.time()
    data = T.load("1d")
    close = data["close"]
    sig = T.sign_signal(T.ts_mom(close, 30, 5))
    w0 = T.equal_weights(sig, 1.0)
    sig_reb = T.rebalance(sig, "weekly")
    rows = []

    def add(tag, kind, target, lb, mode, w, g):
        b = T.basic(w, data)
        tm = T.trade_metrics(w, data, compound=True)
        tfx = T.trade_metrics(w, data, compound=False)
        rows.append({
            "tag": tag, "kind": kind, "target": target, "lb": lb, "mode": mode,
            "tr_sh": b["tr_sh"], "va_sh": b["va_sh"], "loss": b["loss"],
            "tr_ar": b["tr_ar"], "va_ar": b["va_ar"], "tr_mdd": b["tr_mdd"], "va_mdd": b["va_mdd"],
            "to": b["to_year"], "avg_gross": b["avg_gross"], "n_va": b["n_va"],
            "tr_sh_close": tm["tr_sh_close"], "va_sh_close": tm["va_sh_close"], "loss_close": tm["loss_close"],
            "va_sh_close_fix": tfx["va_sh_close"],
            "sh_2021": b["sh_2021"], "sh_2022": b["sh_2022"], "sh_2023": b["sh_2023"],
            "sh_2024H1": b["sh_2024H1"], "sh_2024H2": b["sh_2024H2"], "sh_2025H1": b["sh_2025H1"],
            "mean_g": float(g.mean()),
        })

    # baseline
    w_base = T.rebalance(w0, "weekly")
    add("base", "none", np.nan, np.nan, "none", w_base, pd.Series(1.0, index=w0.index))
    # static scaling control
    for s in [0.3, 0.5, 0.7]:
        add(f"static{s}", "static", s, np.nan, "static", T.rebalance(w0 * s, "weekly"), pd.Series(s, index=w0.index))

    targets = [0.20, 0.25, 0.30, 0.35, 0.40]
    lbs = [30, 60, 90]
    for kind in ["self", "btc", "market", "avgvol"]:
        for tgt in targets:
            for lb in lbs:
                g = build_g(kind, w0, data, tgt, lb)
                w_full = T.rebalance(w0.mul(g, axis=0), "weekly")
                add(f"{kind}{tgt:.2f}/lb{lb}", kind, tgt, lb, "full", w_full, g)
                w_ent = T.entry_scaled_weights(sig_reb, g, per_asset=0.05)
                add(f"{kind}{tgt:.2f}/lb{lb}", kind, tgt, lb, "entry", w_ent, g)
        print(f"{kind} done {time.time()-t0:.1f}s", flush=True)

    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(T.RESULT_DIR, "exp6_voltarget_implem.csv"), index=False)
    print("rows", len(df))

    cols = ["tag", "kind", "mode", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd",
            "to", "avg_gross", "tr_sh_close", "va_sh_close", "loss_close", "va_sh_close_fix",
            "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]
    print("\n===== all configs sorted by MTM loss (top 35) =====")
    print(df.sort_values("loss").head(35)[cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== entry-mode only, top 20 by MTM loss =====")
    print(df[df["mode"] == "entry"].sort_values("loss").head(20)[cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== full-mode only, top 20 by MTM loss =====")
    print(df[df["mode"] == "full"].sort_values("loss").head(20)[cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== top 15 by close-date loss =====")
    print(df.sort_values("loss_close").head(15)[cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    # correlations of g series with self at target 0.30/lb60
    gs = {}
    for kind in ["self", "btc", "market", "avgvol"]:
        gs[kind] = build_g(kind, w0, data, 0.30, 60)
    print("\ng-series mean/corr (target 0.30, lb60):")
    print(pd.DataFrame(gs).corr().round(3).to_string())
    print(pd.DataFrame(gs).mean().round(3).to_string())


if __name__ == "__main__":
    main()
