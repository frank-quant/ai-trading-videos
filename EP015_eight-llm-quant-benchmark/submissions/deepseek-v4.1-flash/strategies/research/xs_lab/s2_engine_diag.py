# -*- coding: utf-8 -*-
"""engine.py 复核（逐配置 flush，防止长时间无输出）。"""
import os, sys, time
LAB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LAB)
import numpy as np
import pandas as pd
import xslib as X
import common as C
import engine as E

configs = [
    ("1d_mom20v_n4", "1d", "momv", 20, 0, True, 4, 1),
    ("1d_mom14v_n3", "1d", "momv", 14, 0, True, 3, 1),
    ("1d_mom45v_n5", "1d", "momv", 45, 0, True, 5, 1),
    ("1d_mom90_n4", "1d", "mom", 90, 0, False, 4, 1),
    ("4h_mom14v_n3_d1", "4h", "momv", 14, 0, True, 3, 1),
    ("4h_mom20v_n4_d1", "4h", "momv", 20, 0, True, 4, 1),
    ("4h_mom90_n4_d1", "4h", "mom", 90, 0, False, 4, 1),
]
fb, fe = X.funding("4h"), X.funding_exact("4h")
fb1, fe1 = X.funding("1d"), X.funding_exact("1d")
rows = []
t0 = time.time()
for name, tf, kind, L, skip, vadj, n, reb in configs:
    sc = X.score_mom_vol(tf, L, skip, 20) if kind == "momv" else X.score_mom(tf, L, skip)
    rk = X.cs_rank(sc)
    oo = X.ohlcv(tf)
    for reb_k in [1, 7, 14]:
        for two in [False, True]:
            t1 = time.time()
            reb_mask = X.schedule_mask(rk.index, tf, reb_k)
            sim = E.run_xs(rk, oo["open"], oo["close"], n, n,
                           interval_minutes=1440 * reb_k, two_phase=two,
                           target_gross=0.9, fund_bar=fb if tf == "4h" else fb1,
                           fund_exact=fe if tf == "4h" else fe1, reb=reb_mask)
            r = E.eval_ft(sim, f"{name}_d{reb_k}_{'2ph' if two else '1ph'}")
            yr = " ".join(f"{C.seg_metrics(sim['daily'], pd.Timestamp(a, tz='UTC'), pd.Timestamp(b, tz='UTC'))['sharpe']:5.2f}"
                          for _, a, b in X.SUBPERIODS)
            print(E.fmt_ft(r), "| ySh", yr, "| t", round(time.time() - t1, 2), flush=True)
            er = {"name": r["label"], "tf": tf, "L": L, "n": n, "reb_days": reb_k, "two_phase": two,
                  "tr_sh": r["train"]["sharpe"], "va_sh": r["valid"]["sharpe"], "loss": r["loss"],
                  "tr_ar": r["train"]["ann_return"], "va_ar": r["valid"]["ann_return"],
                  "tr_mdd": r["train"]["max_drawdown"], "va_mdd": r["valid"]["max_drawdown"],
                  "to": r["turnover_per_year"], "n_train": r.get("n_train"), "n_valid": r.get("n_valid")}
            for p, a, b in X.SUBPERIODS:
                m = C.seg_metrics(sim["daily"], pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC"))
                er[f"sh_{p}"] = m.get("sharpe", 0.0)
                er[f"ar_{p}"] = m.get("ann_return", 0.0)
            rows.append(er)
pd.DataFrame(rows).to_csv(os.path.join(LAB, "s1_diag_engine.csv"), index=False)
print("saved", len(rows), "elapsed", round(time.time() - t0, 1), flush=True)
