# -*- coding: utf-8 -*-
"""Exp3: 候选配置在两种口径下的对比。

口径 A（common.evaluate / MTM）：逐 bar 盯市，日收益 = 当日盯市净损益。
口径 B（trade_sim / 平仓日）：逐笔还原，按平仓日归集 profit_abs/10000，贴近 EP004 实际计算。
同时测试波动率目标：完整 overlay（需调存量仓位）vs 入场缩放（custom_stake 可近似实现）。
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T
import common as C

pd.set_option("display.width", 320)


def make_base(tf, N, skip, side="net", sizing="eq"):
    data = T.load(tf)
    bpd = data["bars_per_day"]
    close = data["close"]
    score = T.ts_mom(close, N * bpd, skip * bpd)
    sig = T.sign_signal(score)
    es = side == "eqside"
    if sizing == "eq":
        w0 = T.equal_weights(sig, 1.0, equal_side=es)
    else:
        w0 = T.invvol_weights(sig, T.random_vol(close, int(sizing[2:]) * bpd), 1.0, equal_side=es)
    return data, close, sig, w0


def row(name, w, data, extra=None):
    b = T.basic(w, data)
    tm = T.trade_metrics(w, data, compound=True)
    tf = T.trade_metrics(w, data, compound=False)
    d = {"name": name, "tr_sh_mtm": b["tr_sh"], "va_sh_mtm": b["va_sh"], "loss_mtm": b["loss"],
         "tr_sh_close": tm["tr_sh_close"], "va_sh_close": tm["va_sh_close"], "loss_close": tm["loss_close"],
         "tr_sh_close_fix": tf["tr_sh_close"], "va_sh_close_fix": tf["va_sh_close"],
         "tr_ar_close": tm["tr_ar_close"], "va_ar_close": tm["va_ar_close"],
         "tr_mdd_close": tm["tr_mdd_close"], "va_mdd_close": tm["va_mdd_close"],
         "tr_ar_mtm": b["tr_ar"], "va_ar_mtm": b["va_ar"], "tr_mdd_mtm": b["tr_mdd"], "va_mdd_mtm": b["va_mdd"],
         "to": b["to_year"], "n_tr": tm["n_tr_close"], "n_va": tm["n_va_close"], "n_out": tm["n_out_close"],
         "win": tm["win_rate_close"], "avg_bp": tm["avg_trade_pnl_bp"], "avg_gross": b["avg_gross"],
         "final_eq": tm["final_equity"]}
    for s, _, _ in T.SEGMENTS:
        d[f"shc_{s}"] = tm[f"shc_{s}"]
    if extra:
        d.update(extra)
    return d


def main():
    rows = []
    specs = [
        ("1d 30/5 weekly net eq", "1d", 30, 5, "weekly", "net", "eq"),
        ("1d 30/5 weekly net iv60", "1d", 30, 5, "weekly", "net", "iv60"),
        ("1d 30/3 weekly net eq", "1d", 30, 3, "weekly", "net", "eq"),
        ("1d 30/1 weekly net eq", "1d", 30, 1, "weekly", "net", "eq"),
        ("1d 40/0 weekly eqside eq", "1d", 40, 0, "weekly", "eqside", "eq"),
        ("1d 20/5 weekly eqside eq", "1d", 20, 5, "weekly", "eqside", "eq"),
        ("1d 60/0 daily net eq", "1d", 60, 0, "daily", "net", "eq"),
        ("1d 30/5 daily net eq", "1d", 30, 5, "daily", "net", "eq"),
        ("1d 30/5 monthly net eq", "1d", 30, 5, "monthly", "net", "eq"),
        ("4h 60/1 bar net iv30", "4h", 60, 1, "bar", "net", "iv30"),
        ("4h 60/1 bar net eq", "4h", 60, 1, "bar", "net", "eq"),
        ("4h 60/0 daily net eq", "4h", 60, 0, "daily", "net", "eq"),
        ("4h 120/0 daily eqside iv30", "4h", 120, 0, "daily", "eqside", "iv30"),
    ]
    wcache = {}
    for name, tf, N, skip, rule, side, sizing in specs:
        data, close, sig, w0 = make_base(tf, N, skip, side=side, sizing=sizing)
        w = T.rebalance(w0, rule)
        rows.append(row(name, w, data))
        wcache[name] = (data, close, sig, w0, rule)

    # 波动率目标：完整 overlay vs 入场缩放
    for name in ["1d 30/5 weekly net eq", "1d 30/3 weekly net eq"]:
        data, close, sig, w0, rule = wcache[name]
        for tgt, lb in [(0.20, 60), (0.25, 60), (0.30, 60), (0.30, 90), (0.40, 60)]:
            g = T.vol_target_g(w0, data, target=tgt, lookback=lb, rule=rule)
            w_full = T.rebalance(w0.mul(g, axis=0), rule)
            rows.append(row(f"{name} | VT{tgt:.2f}/lb{lb} full", w_full, data,
                            {"vt": f"{tgt:.2f}/lb{lb}", "mode": "full"}))
            sig_reb = T.rebalance(sig, rule)
            w_ent = T.entry_scaled_weights(sig_reb, g, per_asset=1.0 / 20)
            rows.append(row(f"{name} | VT{tgt:.2f}/lb{lb} entry", w_ent, data,
                            {"vt": f"{tgt:.2f}/lb{lb}", "mode": "entry"}))

    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(T.RESULT_DIR, "exp3_calibers.csv"), index=False)
    cols = ["name", "tr_sh_mtm", "va_sh_mtm", "loss_mtm", "tr_sh_close", "va_sh_close", "loss_close",
            "tr_sh_close_fix", "va_sh_close_fix",
            "tr_ar_close", "va_ar_close", "tr_mdd_close", "va_mdd_close", "to", "n_tr", "n_va", "win", "final_eq",
            "shc_2021", "shc_2022", "shc_2023", "shc_2024H1", "shc_2024H2", "shc_2025H1"]
    print(df[cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"))


if __name__ == "__main__":
    main()
