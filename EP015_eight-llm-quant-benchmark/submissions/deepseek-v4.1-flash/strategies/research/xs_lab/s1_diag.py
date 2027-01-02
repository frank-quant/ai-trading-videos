# -*- coding: utf-8 -*-
"""Stage 1：初筛 top 配置的诊断（含 funding、调仓频率、执行滞后、engine.py 事件驱动复核）。"""
import os
import sys
import time
import numpy as np
import pandas as pd

LAB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LAB)
import xslib as X
import common as C
import engine as E

pd.set_option("display.width", 260)
pd.set_option("display.max_columns", 80)

t0 = time.time()
# 0) 校验自研向量化与 common.evaluate 完全一致
o = X.ohlcv("4h")
score = X.score_mom_vol("4h", 14, 0, 20)
rank = X.cs_rank(score)
w = X.target_weights(rank, 4, 4, gross=1.0)
w_sched = X.apply_schedule(w, X.schedule_mask(w.index, "4h", 1))
print("verify_common (daily rebalanced 4h):", X.verify_common(w_sched, "4h"))
print("verify_common (4h all bars):", X.verify_common(w, "4h"))

rows = []
configs = [
    # name, tf, kind, L, skip, vol_adj, n, reb_days (0 = 4h 每根), weighting
    ("1d_mom20v_n4", "1d", "momv", 20, 0, True, 4, 1),
    ("1d_mom14v_n3", "1d", "momv", 14, 0, True, 3, 1),
    ("1d_mom45v_n5", "1d", "momv", 45, 0, True, 5, 1),
    ("1d_mom90_n4", "1d", "mom", 90, 0, False, 4, 1),
    ("4h_mom14v_n3_all", "4h", "momv", 14, 0, True, 3, 0),
    ("4h_mom14v_n4_all", "4h", "momv", 14, 0, True, 4, 0),
    ("4h_mom20v_n4_all", "4h", "momv", 20, 0, True, 4, 0),
    ("4h_mom90_n4_all", "4h", "mom", 90, 0, False, 4, 0),
    ("4h_mom14v_n3_d1", "4h", "momv", 14, 0, True, 3, 1),
    ("4h_mom20v_n4_d1", "4h", "momv", 20, 0, True, 4, 1),
    ("4h_mom90_n4_d1", "4h", "mom", 90, 0, False, 4, 1),
]

for name, tf, kind, L, skip, vadj, n, reb in configs:
    if kind == "momv":
        sc = X.score_mom_vol(tf, L, skip, 20)
    else:
        sc = X.score_mom(tf, L, skip)
    rk = X.cs_rank(sc)
    tgt = X.target_weights(rk, n, n, gross=1.0)
    for reb_k in sorted(set([reb, 1, 7, 14])):
        if reb == 0 and reb_k == 0:
            ww = tgt
            tag = "allbars"
        else:
            if reb == 0:
                continue
            ww = X.apply_schedule(tgt, X.schedule_mask(tgt.index, tf, reb_k))
            tag = f"d{reb_k}"
        for lag in [1, 2]:
            res = X.evaluate(ww, tf, funding_on=True, entry_lag=lag)
            row = X.flatten(res, f"{name}_{tag}_lag{lag}")
            row.update({"tf": tf, "kind": kind, "L": L, "n": n, "reb": tag, "lag": lag})
            rows.append(row)
            ysh = " ".join(f"{row['sh_' + p]:5.2f}" for p in ["2021", "2022", "2023", "2024H1", "2024H2", "2025H1"])
            print(f"{row['name']:34s} trSh {row['tr_sh']:5.2f} vaSh {row['va_sh']:5.2f} "
                  f"trAR {row['tr_ar']*100:6.1f}% vaAR {row['va_ar']*100:6.1f}% vaMDD {row['va_mdd']*100:5.1f}% "
                  f"loss {row['loss']:5.2f} TO {row['to']:5.0f} grossSh {row['sh_gross0_fund0_tr']:4.2f}/{row['sh_gross0_fund0_va']:4.2f} "
                  f"ySh [{ysh}]")

df = pd.DataFrame(rows)
df.to_csv(os.path.join(LAB, "s1_diag.csv"), index=False)
print("\nsaved s1_diag.csv rows", len(df), "elapsed", round(time.time() - t0, 1))

# ---------------- engine.py 事件驱动复核（实现已实现盈亏口径） ----------------
print("\n===== engine.py 复核（target_gross=0.9，逐笔已实现，含 funding/fee） =====")
fb, fe = X.funding("4h"), X.funding_exact("4h")
fb1, fe1 = X.funding("1d"), X.funding_exact("1d")
eng_rows = []
for name, tf, kind, L, skip, vadj, n, reb in configs:
    if reb == 0:
        continue  # 4h 每根调仓不现实，略
    if kind == "momv":
        sc = X.score_mom_vol(tf, L, skip, 20)
    else:
        sc = X.score_mom(tf, L, skip)
    rk = X.cs_rank(sc)
    oo = X.ohlcv(tf)
    for reb_k in [1, 7, 14]:
        for two in [False, True]:
            reb_mask = X.schedule_mask(rk.index, tf, reb_k)
            sim = E.run_xs(rk, oo["open"], oo["close"], n, n,
                           interval_minutes=1440 * reb_k, two_phase=two,
                           target_gross=0.9, fund_bar=fb if tf == "4h" else fb1,
                           fund_exact=fe if tf == "4h" else fe1, reb=reb_mask)
            r = E.eval_ft(sim, f"{name}_d{reb_k}_{'2ph' if two else '1ph'}")
            print(E.fmt_ft(r), "| yearSh",
                  " ".join(f"{C.seg_metrics(sim['daily'], pd.Timestamp(a,tz='UTC'), pd.Timestamp(b,tz='UTC'))['sharpe']:5.2f}"
                           for _, a, b in X.SUBPERIODS))
            er = {"name": r["label"], "tf": tf, "L": L, "n": n, "reb_days": reb_k, "two_phase": two,
                  "tr_sh": r["train"]["sharpe"], "va_sh": r["valid"]["sharpe"], "loss": r["loss"],
                  "tr_ar": r["train"]["ann_return"], "va_ar": r["valid"]["ann_return"],
                  "tr_mdd": r["train"]["max_drawdown"], "va_mdd": r["valid"]["max_drawdown"],
                  "to": r["turnover_per_year"], "n_train": r.get("n_train"), "n_valid": r.get("n_valid")}
            for p, a, b in X.SUBPERIODS:
                m = C.seg_metrics(sim["daily"], pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC"))
                er[f"sh_{p}"] = m.get("sharpe", 0.0)
                er[f"ar_{p}"] = m.get("ann_return", 0.0)
            eng_rows.append(er)
pd.DataFrame(eng_rows).to_csv(os.path.join(LAB, "s1_diag_engine.csv"), index=False)
print("saved s1_diag_engine.csv rows", len(eng_rows), "elapsed", round(time.time() - t0, 1))
