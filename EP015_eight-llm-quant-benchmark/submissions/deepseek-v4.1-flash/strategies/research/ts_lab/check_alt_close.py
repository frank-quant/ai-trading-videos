# -*- coding: utf-8 -*-
"""补算：布林带 / MA交叉 较优候选的平仓日口径，便于报告准确表述。"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T

pd.set_option("display.width", 300)


def boll(tf, N, k, exitmode, rule):
    data = T.load(tf)
    bpd = data["bars_per_day"]
    close = data["close"]
    mid = close.rolling(N * bpd, min_periods=N * bpd).mean()
    sd = close.rolling(N * bpd, min_periods=N * bpd).std()
    z = (close - mid) / sd
    st = T.hysteresis_state(z, enter=k, exit_long=(0.0 if exitmode == "mid" else -k),
                            exit_short=(0.0 if exitmode == "mid" else k))
    w = T.equal_weights(T.rebalance(st, rule), 1.0)
    return w, data


def macross(tf, fast, slow, rule):
    data = T.load(tf)
    bpd = data["bars_per_day"]
    close = data["close"]
    mf = close.rolling(fast * bpd, min_periods=fast * bpd).mean()
    ms = close.rolling(slow * bpd, min_periods=slow * bpd).mean()
    sig = T.sign_signal(mf - ms)
    return T.rebalance(T.equal_weights(sig, 1.0), rule), data


cases = [
    ("boll_1d_30_2.5_week_mid", boll, ("1d", 30, 2.5, "mid", "weekly")),
    ("boll_1d_30_2.5_daily_mid", boll, ("1d", 30, 2.5, "mid", "daily")),
    ("boll_4h_30_3_daily_mid", boll, ("4h", 30, 3.0, "mid", "daily")),
    ("boll_4h_50_3_daily_mid", boll, ("4h", 50, 3.0, "mid", "daily")),
    ("boll_4h_60_2_daily_mid", boll, ("4h", 60, 2.0, "mid", "daily")),
    ("macross_1d_20_60_weekly", macross, ("1d", 20, 60, "weekly")),
    ("macross_4h_20_60_daily", macross, ("4h", 20, 60, "daily")),
]
rows = []
for name, fn, args in cases:
    w, data = fn(*args)
    b = T.basic(w, data)
    tm = T.trade_metrics(w, data, compound=True)
    rows.append({"name": name, "tr_sh": b["tr_sh"], "va_sh": b["va_sh"], "loss": b["loss"],
                 "tr_ar": b["tr_ar"], "va_ar": b["va_ar"], "tr_mdd": b["tr_mdd"], "va_mdd": b["va_mdd"],
                 "to": b["to_year"], "n_tr": tm["n_tr_close"], "n_va": tm["n_va_close"],
                 "tr_sh_close": tm["tr_sh_close"], "va_sh_close": tm["va_sh_close"],
                 "sh_2023": b["sh_2023"], "sh_2024H1": b["sh_2024H1"], "sh_2024H2": b["sh_2024H2"],
                 "sh_2025H1": b["sh_2025H1"]})
df = pd.DataFrame(rows)
df.to_csv(os.path.join(T.RESULT_DIR, "alt_close_check.csv"), index=False)
print(df.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
