# -*- coding: utf-8 -*-
"""Exp4: 稳健性扫描（1d 邻域/星期/k日/BTC 过滤/4h 邻域）。"""
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T


def btc_gate(close: pd.DataFrame, mode: str, win: int) -> tuple[pd.Series, pd.Series] | None:
    """返回 (long_ok, short_ok) 布尔序列；mode 形如 L_ma200 / S_ma200 / R_ma200 / L_mom60 ..."""
    if mode == "none":
        return None
    kind, rest = mode.split("_")
    btc = close["BTC"]
    if rest.startswith("ma"):
        w = int(rest[2:])
        gate = btc > btc.rolling(w, min_periods=w).mean()
    elif rest.startswith("mom"):
        w = int(rest[3:])
        gate = btc / btc.shift(w) - 1.0 > 0
    else:
        raise ValueError(mode)
    gate = gate.fillna(False)
    long_ok = pd.Series(True, index=close.index)
    short_ok = pd.Series(True, index=close.index)
    if kind in ("L", "R"):
        long_ok &= gate
    if kind in ("S", "R"):
        short_ok &= ~gate
    return long_ok, short_ok


def apply_gate(sig: pd.DataFrame, close: pd.DataFrame, mode: str) -> pd.DataFrame:
    if mode == "none":
        return sig
    long_ok, short_ok = btc_gate(close, mode, None)
    lo = long_ok.reindex(sig.index).to_numpy()[:, None]
    so = short_ok.reindex(sig.index).to_numpy()[:, None]
    lm = (sig > 0).to_numpy() & lo
    sm = (sig < 0).to_numpy() & so
    return pd.DataFrame(lm.astype(float) - sm.astype(float), index=sig.index, columns=sig.columns)


def main():
    t0 = time.time()
    rows = []
    # ---------- Part A: 1d N x skip, weekly, net, eq/iv ----------
    data = T.load("1d")
    close = data["close"]
    vol30 = T.random_vol(close, 30)
    vol60 = T.random_vol(close, 60)
    for N in [15, 20, 22, 25, 28, 30, 32, 35, 40, 45, 50, 55, 60]:
        for skip in [2, 3, 4, 5, 6, 7, 8, 10]:
            if skip >= N:
                continue
            sig = T.sign_signal(T.ts_mom(close, N, skip))
            for sizing, vol in [("eq", None), ("iv30", vol30), ("iv60", vol60)]:
                w0 = T.equal_weights(sig, 1.0) if sizing == "eq" else T.invvol_weights(sig, vol, 1.0)
                w = T.rebalance(w0, "weekly")
                b = T.basic(w, data)
                b.update({"family": "tsmom", "N": N, "skip": skip, "rule": "weekly", "sizing": sizing,
                          "filter": "none", "side": "net"})
                rows.append(b)
    dA = T.concat_rows(rows)
    dA.to_csv(os.path.join(T.RESULT_DIR, "exp4_tsmom_1d_neighborhood.csv"), index=False)
    print(f"Part A done {len(dA)} rows {time.time()-t0:.1f}s", flush=True)

    # ---------- Part B: weekday / k-day robustness on star ----------
    rows_b = []
    for N, skip in [(30, 5), (30, 3), (28, 5), (32, 5)]:
        sig = T.sign_signal(T.ts_mom(close, N, skip))
        w0 = T.equal_weights(sig, 1.0)
        for rule in [f"weekly{i}" for i in range(5)] + ["k2", "k3", "k4", "k5", "k7", "k10", "k14", "k21", "monthly"]:
            w = T.rebalance(w0, rule)
            b = T.basic(w, data)
            b.update({"family": "tsmom", "N": N, "skip": skip, "rule": rule, "sizing": "eq",
                      "filter": "none", "side": "net"})
            rows_b.append(b)
    dB = T.concat_rows(rows_b)
    dB.to_csv(os.path.join(T.RESULT_DIR, "exp4_tsmom_rule_robust.csv"), index=False)
    print(f"Part B done {len(dB)} rows {time.time()-t0:.1f}s", flush=True)

    # ---------- Part C: BTC filters ----------
    rows_c = []
    modes = ["none"]
    for kind in ["L", "S", "R"]:
        for w in [50, 100, 200]:
            modes.append(f"{kind}_ma{w}")
        for w in [30, 60, 90]:
            modes.append(f"{kind}_mom{w}")
    for N, skip in [(30, 5), (30, 3), (40, 5), (20, 5), (60, 5)]:
        sig = T.sign_signal(T.ts_mom(close, N, skip))
        for mode in modes:
            sf = apply_gate(sig, close, mode)
            w0 = T.equal_weights(sf, 1.0)
            w = T.rebalance(w0, "weekly")
            b = T.basic(w, data)
            b.update({"family": "tsmom", "N": N, "skip": skip, "rule": "weekly", "sizing": "eq",
                      "filter": mode, "side": "net"})
            rows_c.append(b)
    dC = T.concat_rows(rows_c)
    dC.to_csv(os.path.join(T.RESULT_DIR, "exp4_tsmom_btc_filter.csv"), index=False)
    print(f"Part C done {len(dC)} rows {time.time()-t0:.1f}s", flush=True)

    # ---------- Part D: 4h neighborhood ----------
    data4 = T.load("4h")
    c4 = data4["close"]
    v4 = T.random_vol(c4, 30 * 6)
    rows_d = []
    for N in [40, 50, 60, 70, 80, 90, 100, 120]:
        for skip in [0, 1, 2, 3]:
            sig4 = T.sign_signal(T.ts_mom(c4, N * 6, skip * 6))
            for rule in ["bar", "daily", "weekly"]:
                for sizing in ["eq", "iv30"]:
                    w0 = T.equal_weights(sig4, 1.0) if sizing == "eq" else T.invvol_weights(sig4, v4, 1.0)
                    w = T.rebalance(w0, rule)
                    b = T.basic(w, data4)
                    b.update({"family": "tsmom", "N": N, "skip": skip, "rule": rule, "sizing": sizing,
                              "filter": "none", "side": "net"})
                    rows_d.append(b)
    dD = T.concat_rows(rows_d)
    dD.to_csv(os.path.join(T.RESULT_DIR, "exp4_tsmom_4h_neighborhood.csv"), index=False)
    print(f"Part D done {len(dD)} rows {time.time()-t0:.1f}s", flush=True)
    print("total configs this script:", len(dA) + len(dB) + len(dC) + len(dD))

    pd.set_option("display.width", 320)
    cols = ["tf", "N", "skip", "rule", "sizing", "filter", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar",
            "tr_mdd", "va_mdd", "to_year", "n_tr", "n_va",
            "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]

    print("\n===== A: 1d weekly net eq N x skip (top 30 by loss) =====")
    a = dA[dA["sizing"] == "eq"]
    print(a.sort_values("loss").head(30)[[c for c in cols if c not in ("tf", "rule", "filter", "sizing")]].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== A: same, top 20 by min(train,valid) =====")
    a2 = a.assign(bal=a[["tr_sh", "va_sh"]].min(axis=1))
    print(a2.sort_values("bal", ascending=False).head(20)[["N", "skip", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to_year", "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]].to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    print("\n===== B: rule robustness (N=30 skip=5) =====")
    print(dB[(dB["N"] == 30) & (dB["skip"] == 5)][["rule", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to_year", "n_va", "sh_2024H1", "sh_2024H2", "sh_2025H1"]].sort_values("rule").to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    print("\n===== C: BTC filter top 25 by loss (all N/skip) =====")
    print(dC.sort_values("loss").head(25)[cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== C: BTC filter top 20 by min(train,valid) =====")
    c2 = dC.assign(bal=dC[["tr_sh", "va_sh"]].min(axis=1))
    print(c2.sort_values("bal", ascending=False).head(20)[cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== C: star 30/5 across all filters =====")
    print(dC[(dC["N"] == 30) & (dC["skip"] == 5)][["filter", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to_year", "n_va", "avg_long", "avg_short", "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]].sort_values("loss").to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    print("\n===== D: 4h top 25 by loss =====")
    print(dD.sort_values("loss").head(25)[cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== D: 4h top 20 by min(train,valid) =====")
    d2 = dD.assign(bal=dD[["tr_sh", "va_sh"]].min(axis=1))
    print(d2.sort_values("bal", ascending=False).head(20)[cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"))


if __name__ == "__main__":
    main()
