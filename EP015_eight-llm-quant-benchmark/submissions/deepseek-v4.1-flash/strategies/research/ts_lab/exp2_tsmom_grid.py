# -*- coding: utf-8 -*-
"""Exp2: 时序动量 sign 系统网格（1d + 4h）。

维度：回看 N、skip、调仓规则、多空配比(net / equal-side)、加权(等权 / 逆波动30d / 逆波动60d)。
信号全部因果：score[t] = close[t-skip]/close[t-N]-1，w[t] 于 open[t+1] 生效（common.simulate）。
"""
import os
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T


def main():
    t0 = time.time()
    rows = []
    for tf in ["1d", "4h"]:
        data = T.load(tf)
        bpd = data["bars_per_day"]
        close = data["close"]
        vols = {"iv30": T.random_vol(close, 30 * bpd), "iv60": T.random_vol(close, 60 * bpd)}
        if tf == "1d":
            Ns = [10, 20, 30, 40, 50, 60, 80, 90, 120, 160, 200]
            skips = [0, 1, 3, 5]
            rules = ["daily", "weekly", "monthly"]
        else:
            Ns = [5, 10, 15, 20, 30, 40, 50, 60, 90, 120]
            skips = [0, 1, 2, 3]
            rules = ["bar", "daily", "weekly"]
        for N in Ns:
            for skip in skips:
                if skip >= N:
                    continue
                score = T.ts_mom(close, N * bpd, skip * bpd)
                sig = T.sign_signal(score)
                for side in ["net", "eqside"]:
                    es = side == "eqside"
                    for sizing in ["eq", "iv30", "iv60"]:
                        if sizing == "eq":
                            w0 = T.equal_weights(sig, gross=1.0, equal_side=es)
                        else:
                            w0 = T.invvol_weights(sig, vols[sizing], gross=1.0, equal_side=es)
                        for rule in rules:
                            w = T.rebalance(w0, rule)
                            b = T.basic(w, data)
                            b.update({"family": "tsmom_sign", "N": N, "skip": skip, "rule": rule,
                                      "side": side, "sizing": sizing})
                            rows.append(b)
            print(f"[{tf}] N={N} cumulative={len(rows)} {time.time()-t0:.1f}s", flush=True)
    df = T.concat_rows(rows)
    out = os.path.join(T.RESULT_DIR, "exp2_tsmom_grid.csv")
    df.to_csv(out, index=False)
    print("saved", out, "rows", len(df), f"{time.time()-t0:.1f}s")

    cols = ["tf", "N", "skip", "rule", "side", "sizing", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar",
            "tr_mdd", "va_mdd", "to_year", "n_tr", "n_va",
            "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]
    pd.set_option("display.width", 300)
    for tf in ["1d", "4h"]:
        d = df[df["tf"] == tf]
        print(f"\n===== {tf}: top 25 by loss =====")
        print(T.top_table(d, "loss", 25, cols))
        print(f"\n===== {tf}: top 15 by min(train,valid) =====")
        d2 = d.assign(bal=d[["tr_sh", "va_sh"]].min(axis=1))
        print(T.top_table(d2, "bal", 15, cols))
        print(f"\n===== {tf}: valid>=0.7 & train>=0.3, top 15 by loss =====")
        d3 = d[(d["va_sh"] >= 0.7) & (d["tr_sh"] >= 0.3)]
        print(T.top_table(d3, "loss", 15, cols) if len(d3) else "  (none)")


if __name__ == "__main__":
    main()
