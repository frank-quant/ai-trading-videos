# -*- coding: utf-8 -*-
"""Exp7: 明星配置 1d TSMOM 30/5 weekly net eq 的止损/移动止损测试（收盘确认、次日开盘执行）。

规则：仅周一收盘调仓可开仓/反手；持仓期间每日收盘检查止损，触发则次日开盘平仓；
被止损后等待下一个调仓日，若信号仍同向再入场（避免止损后立即追回）。
止损类型：trail（收盘价自入场以来最高/最低回撤 s）、fixed（相对入场收盘价 s）、
atr_trail（最高收盘价回撤 k*ATR14，或最低收盘价反弹 k*ATR14）。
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


def tsmom_stop_weights(data, N=30, skip=5, rule="weekly", stop_type="trail", stop=0.15,
                       atr_win=14, atr_k=4.0):
    close, high, low = data["close"], data["high"], data["low"]
    idx = close.index
    sig = T.sign_signal(T.ts_mom(close, N, skip))
    sig_reb = T.rebalance(sig, rule)
    if stop_type == "atr_trail":
        prev_close = close.shift(1)
        tr = np.maximum(np.maximum(high - low, (high - prev_close).abs()), (low - prev_close).abs())
        atr = tr.rolling(atr_win, min_periods=atr_win).mean()
    else:
        atr = None
    if rule == "weekly":
        is_reb = np.asarray((idx.dayofweek == 0) & (idx.hour == 0) & (idx.minute == 0))
    elif rule == "daily":
        is_reb = np.asarray((idx.hour == 0) & (idx.minute == 0))
    else:
        raise ValueError(rule)
    c = close.to_numpy(dtype="float64")
    tgt = sig_reb.to_numpy(dtype="float64")
    a = atr.to_numpy(dtype="float64") if atr is not None else None
    n, m = c.shape
    w = np.zeros((n, m))
    n_stops = 0
    for j in range(m):
        d = 0
        peak = np.nan
        trough = np.nan
        entry_ref = np.nan
        for t in range(n):
            x = c[t, j]
            if np.isnan(x):
                w[t, j] = 0.0
                continue
            if d != 0:
                if d == 1:
                    peak = max(peak, x)
                else:
                    trough = min(trough, x)
                hit = False
                if stop_type == "trail":
                    hit = x < peak * (1.0 - stop) if d == 1 else x > trough * (1.0 + stop)
                elif stop_type == "fixed":
                    hit = x < entry_ref * (1.0 - stop) if d == 1 else x > entry_ref * (1.0 + stop)
                elif stop_type == "atr_trail" and a is not None:
                    if np.isfinite(a[t, j]):
                        hit = x < peak - atr_k * a[t, j] if d == 1 else x > trough + atr_k * a[t, j]
                target_changed = (tgt[t, j] != d)
                if hit or target_changed:
                    if (not hit) and target_changed and is_reb[t] and tgt[t, j] != 0:
                        # 正常调仓反手：同一收盘决策直接换向
                        d = int(tgt[t, j])
                        w[t, j] = d
                        peak = x
                        trough = x
                        entry_ref = x
                    else:
                        if hit:
                            n_stops += 1
                        d = 0
                        w[t, j] = 0.0
                else:
                    w[t, j] = d
            else:
                if is_reb[t] and tgt[t, j] != 0:
                    d = int(tgt[t, j])
                    w[t, j] = d
                    peak = x
                    trough = x
                    entry_ref = x
                else:
                    w[t, j] = 0.0
    return pd.DataFrame(w, index=idx, columns=close.columns), n_stops


def main():
    t0 = time.time()
    data = T.load("1d")
    base = T.rebalance(T.equal_weights(T.sign_signal(T.ts_mom(data["close"], 30, 5)), 1.0), "weekly")
    bb = T.basic(base, data)
    print(f"base: tr {bb['tr_sh']:.3f} va {bb['va_sh']:.3f} | to {bb['to_year']:.1f} | n_va {bb['n_va']} | tr_mdd {bb['tr_mdd']:.3f} va_mdd {bb['va_mdd']:.3f}")

    rows = []

    def add(tag, w, n_stops, mode):
        b = T.basic(w, data)
        tm = T.trade_metrics(w, data, compound=True)
        rows.append({
            "tag": tag, "mode": mode, "tr_sh": b["tr_sh"], "va_sh": b["va_sh"], "loss": b["loss"],
            "tr_ar": b["tr_ar"], "va_ar": b["va_ar"], "tr_mdd": b["tr_mdd"], "va_mdd": b["va_mdd"],
            "to": b["to_year"], "avg_gross": b["avg_gross"], "n_va": b["n_va"], "n_stops": n_stops,
            "tr_sh_close": tm["tr_sh_close"], "va_sh_close": tm["va_sh_close"], "loss_close": tm["loss_close"],
            "sh_2021": b["sh_2021"], "sh_2022": b["sh_2022"], "sh_2023": b["sh_2023"],
            "sh_2024H1": b["sh_2024H1"], "sh_2024H2": b["sh_2024H2"], "sh_2025H1": b["sh_2025H1"],
        })

    # sanity: no stop
    w0, ns = tsmom_stop_weights(data, stop_type="none")
    add("nostop_fixed", w0 / 20.0, ns, "fixed20")
    add("nostop_norm", T.equal_weights(w0, 1.0), ns, "norm")

    for s in [0.08, 0.10, 0.12, 0.15, 0.20, 0.25, 0.30]:
        wf, ns = tsmom_stop_weights(data, stop_type="trail", stop=s)
        add(f"trail{s:.2f}_fixed20", wf / 20.0, ns, "fixed20")
        add(f"trail{s:.2f}_norm", T.equal_weights(wf, 1.0), ns, "norm")
        wfx, ns = tsmom_stop_weights(data, stop_type="fixed", stop=s)
        add(f"fixed{s:.2f}_fixed20", wfx / 20.0, ns, "fixed20")
    for k in [2.0, 3.0, 4.0, 5.0, 6.0, 8.0]:
        wa, ns = tsmom_stop_weights(data, stop_type="atr_trail", atr_k=k)
        add(f"atr{k:.1f}_fixed20", wa / 20.0, ns, "fixed20")
        add(f"atr{k:.1f}_norm", T.equal_weights(wa, 1.0), ns, "norm")

    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(T.RESULT_DIR, "exp7_stops.csv"), index=False)
    cols = ["tag", "mode", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to",
            "avg_gross", "n_va", "n_stops", "tr_sh_close", "va_sh_close", "loss_close",
            "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]
    print("\n===== all stop variants sorted by MTM loss =====")
    print(df.sort_values("loss").head(40)[cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== all stop variants sorted by close-date loss =====")
    print(df.sort_values("loss_close").head(20)[cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print(f"\ntotal {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
