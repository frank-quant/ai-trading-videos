# -*- coding: utf-8 -*-
"""Exp5: 其他时序族（MA / MA 交叉 / 唐奇安 / 布林带 / 均线偏离滞后）。"""
import os
import sys
import time
from itertools import product

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T

pd.set_option("display.width", 320)


def add(rows, data, w, tf, family, params, sizing="eq"):
    b = T.basic(w, data)
    b.update({"family": family, "tf": tf, "sizing": sizing, **params})
    rows.append(b)


def main():
    t0 = time.time()
    rows = []
    for tf in ["1d", "4h"]:
        data = T.load(tf)
        bpd = data["bars_per_day"]
        close, high, low = data["close"], data["high"], data["low"]
        rules = ["daily", "weekly"] if tf == "1d" else ["daily", "weekly"]

        # ---- MA: close vs MA(N) ----
        for N_days in [20, 30, 50, 60, 90, 100, 120, 150, 200]:
            ma = close.rolling(N_days * bpd, min_periods=N_days * bpd).mean()
            sig = T.sign_signal(close - ma)
            for rule in rules:
                w = T.rebalance(T.equal_weights(sig, 1.0), rule)
                add(rows, data, w, tf, "ma", {"N": N_days, "skip": 0, "rule": rule, "variant": "close_ma"})
        print(f"[{tf}] MA done {time.time()-t0:.1f}s", flush=True)

        # ---- MA cross ----
        for fast, slow in [(5, 20), (10, 30), (20, 50), (20, 60), (30, 90), (50, 100), (50, 200), (60, 200), (20, 120)]:
            mf = close.rolling(fast * bpd, min_periods=fast * bpd).mean()
            ms = close.rolling(slow * bpd, min_periods=slow * bpd).mean()
            sig = T.sign_signal(mf - ms)
            for rule in rules:
                w = T.rebalance(T.equal_weights(sig, 1.0), rule)
                add(rows, data, w, tf, "ma_cross", {"N": slow, "skip": fast, "rule": rule, "variant": f"{fast}_{slow}"})
        print(f"[{tf}] MA cross done {time.time()-t0:.1f}s", flush=True)

        # ---- Donchian stateful ----
        for n_entry, n_exit in product([10, 20, 30, 40, 55, 60, 90], [5, 10, 20, 30]):
            if n_exit >= n_entry:
                continue
            st = T.donchian_state(high, low, close, n_entry * bpd, n_exit * bpd)
            for rule in ["daily", "weekly"]:
                st_r = st if rule == "daily" else T.rebalance(st, rule)
                w = T.equal_weights(st_r, 1.0)
                add(rows, data, w, tf, "donchian", {"N": n_entry, "skip": n_exit, "rule": rule, "variant": f"{n_entry}_{n_exit}"})
        print(f"[{tf}] Donchian done {time.time()-t0:.1f}s", flush=True)

        # ---- Bollinger (z-score state machine) ----
        for N_days, k, exitmode in product([20, 30, 50, 60], [1.0, 1.5, 2.0, 2.5, 3.0], ["mid", "opp"]):
            mid = close.rolling(N_days * bpd, min_periods=N_days * bpd).mean()
            sd = close.rolling(N_days * bpd, min_periods=N_days * bpd).std()
            z = (close - mid) / sd
            if exitmode == "mid":
                st = T.hysteresis_state(z, enter=k, exit_long=0.0, exit_short=0.0)
            else:
                st = T.hysteresis_state(z, enter=k, exit_long=-k, exit_short=k)
            for rule in ["daily", "weekly"]:
                st_r = st if rule == "daily" else T.rebalance(st, rule)
                w = T.equal_weights(st_r, 1.0)
                add(rows, data, w, tf, "bollinger", {"N": N_days, "skip": k, "rule": rule, "variant": exitmode})
        print(f"[{tf}] Bollinger done {time.time()-t0:.1f}s", flush=True)

        # ---- MA deviation with hysteresis (close/MA-1) ----
        for N_days, th in product([20, 30, 50, 60, 90], [0.0, 0.02, 0.05, 0.08, 0.10]):
            ma = close.rolling(N_days * bpd, min_periods=N_days * bpd).mean()
            score = close / ma - 1.0
            st = T.sign_signal(score) if th == 0 else T.hysteresis_state(score, enter=th, exit_long=0.0, exit_short=0.0)
            for rule in ["daily", "weekly"]:
                st_r = st if rule == "daily" else T.rebalance(st, rule)
                w = T.equal_weights(st_r, 1.0)
                add(rows, data, w, tf, "ma_hyst", {"N": N_days, "skip": th, "rule": rule, "variant": "dev"})
        print(f"[{tf}] MA hyst done {time.time()-t0:.1f}s", flush=True)

    df = T.concat_rows(rows)
    df.to_csv(os.path.join(T.RESULT_DIR, "exp5_families.csv"), index=False)
    print("rows", len(df), f"{time.time()-t0:.1f}s")

    cols = ["family", "tf", "N", "skip", "rule", "variant", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar",
            "tr_mdd", "va_mdd", "to_year", "n_tr", "n_va", "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]
    for fam in ["ma", "ma_cross", "donchian", "bollinger", "ma_hyst"]:
        d = df[df["family"] == fam]
        print(f"\n===== {fam}: top 12 by loss (1d) =====")
        print(T.top_table(d[d["tf"] == "1d"], "loss", 12, cols))
        print(f"\n===== {fam}: top 8 by min(train,valid) (1d) =====")
        d1 = d[d["tf"] == "1d"].assign(bal=d[d["tf"] == "1d"][["tr_sh", "va_sh"]].min(axis=1))
        print(T.top_table(d1, "bal", 8, cols))
    print("\n===== 4h all families top 20 by loss =====")
    print(T.top_table(df[df["tf"] == "4h"], "loss", 20, cols))
    print("\n===== 4h all families top 12 by min(train,valid) =====")
    d4 = df[df["tf"] == "4h"].assign(bal=df[df["tf"] == "4h"][["tr_sh", "va_sh"]].min(axis=1))
    print(T.top_table(d4, "bal", 12, cols))


if __name__ == "__main__":
    main()
