# -*- coding: utf-8 -*-
"""小规模基线：1d/4h 时序动量 sign，等权/逆波动，日/周/月调仓。"""
import os
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T

t0 = time.time()
for tf in ["1d", "4h"]:
    data = T.load(tf)
    bpd = data["bars_per_day"]
    close = data["close"]
    vol = T.random_vol(close, 30 * bpd)
    rules = ["daily", "weekly", "monthly"] if tf == "1d" else ["bar", "daily", "weekly"]
    rows = []
    for N_days in [10, 20, 30, 50, 60, 90, 120, 200]:
        score = T.ts_mom(close, N_days * bpd, skip=0)
        sig = T.sign_signal(score)
        for rule in rules:
            w_eq = T.rebalance(T.equal_weights(sig, gross=1.0), rule)
            for tag, w in [("eq", w_eq)]:
                b = T.basic(w, data)
                b.update({"N": N_days, "rule": rule, "size": tag, "side": "net"})
                rows.append(b)
            w_iv = T.rebalance(T.invvol_weights(sig, vol, gross=1.0), rule)
            b = T.basic(w_iv, data)
            b.update({"N": N_days, "rule": rule, "size": "iv", "side": "net"})
            rows.append(b)
        print(f"[{tf}] N={N_days} done {time.time()-t0:.1f}s", flush=True)
    df = T.concat_rows(rows)
    df.to_csv(os.path.join(T.RESULT_DIR, f"baseline_{tf}.csv"), index=False)
    cols = ["N", "rule", "size", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd",
            "to_year", "n_tr", "n_va", "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]
    pd.set_option("display.width", 260)
    print(f"\n===== {tf} baseline (sorted by loss) =====")
    print(T.top_table(df, "loss", 30, cols))
print(f"\ntotal {time.time()-t0:.1f}s")
