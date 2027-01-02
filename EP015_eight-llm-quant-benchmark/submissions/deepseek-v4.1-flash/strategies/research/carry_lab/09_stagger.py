# -*- coding: utf-8 -*-
"""相位分批（staggered sleeves）：把资金均分到 N 个相位错开的虚拟子组合，每日只让 1 个相位调仓，
消除单一调仓星期几的择时运气。总敞口仍为 1。"""
import os
import sys
import time
import importlib
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L
import common as C

R = importlib.import_module("08_robust")
F = R.F
WORK = L.WORK

CASES = [
    ("BL_c3n6_a0.5", R.BASES["BL_c3n6_a0.5"], 14,
     [("none", None), ("trend", dict(n=200, g=0.3)), ("voltarget", dict(tv=0.6, gmin=0.5)),
      ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5)),
      ("trend_dd_vol", dict(g=0.3, tv=0.6, gmin=0.5))]),
    ("BL_c3n8_a0.5", R.BASES["BL_c3n8_a0.5"], 14,
     [("none", None), ("trend", dict(n=200, g=0.3)), ("voltarget", dict(tv=0.6, gmin=0.5)),
      ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5)),
      ("trend_dd_vol", dict(g=0.3, tv=0.6, gmin=0.5))]),
    ("TILT_L14v_k5_l1.5_r10n5", R.BASES["TILT_L14v_k5_l1.5_r10n5"], 10,
     [("none", None), ("trend", dict(n=200, g=0.3)), ("voltarget", dict(tv=0.6, gmin=0.5)),
      ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5)),
      ("trend_dd_vol", dict(g=0.3, tv=0.6, gmin=0.5))]),
    ("TILT_L14v_k5_l0.75_r7n5", R.BASES["TILT_L14v_k5_l0.75_r7n5"], 7,
     [("none", None), ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5)),
      ("trend_dd_vol", dict(g=0.3, tv=0.6, gmin=0.5))]),
    ("MOM_m14r14n4", dict(type="mom", cfg=(14, 0, False, 14, 4)), 14,
     [("none", None), ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5))]),
    ("CARRY_c3r7n6", dict(type="carry", cfg=(3, 7, 6)), 7,
     [("none", None), ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5))]),
    ("CARRY_c1r7n10", dict(type="carry", cfg=(1, 7, 10)), 7, [("none", None)]),
]


def sh(daily, a, b):
    s = daily.loc[(daily.index >= pd.Timestamp(a, tz="UTC")) & (daily.index < pd.Timestamp(b, tz="UTC"))]
    if len(s) < 30 or s.std() == 0:
        return 0.0
    return float(s.mean() / s.std() * np.sqrt(365))


def main():
    m = L.Market("1d")
    t0 = time.time()
    rows = []
    for name, spec, nphase, ovs in CASES:
        # 预先构造各相位权重
        phase_w = []
        for s in range(nphase):
            w, dates = R.build_shifted(m, spec, shift=s)
            phase_w.append((w, dates))
        for ovname, kw in ovs:
            if ovname == "none":
                w = sum(ws for ws, _ in phase_w) / nphase
            else:
                expo, side = F.overlay(m, ovname, **kw) if kw is not None else (None, None)
                w = sum(F.apply_overlay(ws, ds, expo, side) for ws, ds in phase_w) / nphase
            r = C.evaluate(w, m.open, funding=m.F)
            rH = C.evaluate(w, m.open, funding=m.H)
            rPF = C.evaluate(w, m.open, fee=0.0, funding=m.F)
            daily = r["sim"]["daily"]
            row = {"name": f"{name}__{ovname}", "base": name, "overlay": ovname, "nphase": nphase,
                   "tr_sh": r["train"]["sharpe"], "va_sh": r["valid"]["sharpe"], "loss": r["loss"],
                   "tr_ar": r["train"]["ann_return"], "va_ar": r["valid"]["ann_return"],
                   "tr_mdd": r["train"]["max_drawdown"], "va_mdd": r["valid"]["max_drawdown"],
                   "to": r["turnover_per_year"], "fee_drag": r["turnover_per_year"] * C.FEE,
                   "tr_sh_H": rH["train"]["sharpe"], "va_sh_H": rH["valid"]["sharpe"],
                   "tr_sh_prefee": rPF["train"]["sharpe"], "va_sh_prefee": rPF["valid"]["sharpe"],
                   "sh_2021": sh(daily, "2021-01-01", "2022-01-01"),
                   "sh_2022": sh(daily, "2022-01-01", "2023-01-01"),
                   "sh_2023": sh(daily, "2023-01-01", "2024-01-01"),
                   "sh_2024H1": sh(daily, "2024-01-01", "2024-07-01"),
                   "sh_2024H2": sh(daily, "2024-07-01", "2025-01-01"),
                   "sh_2025H1": sh(daily, "2025-01-01", "2025-06-30"),
                   "avg_positions": float((w.abs() > 1e-12).sum(axis=1).mean()),
                   "max_weight": float(w.abs().max().max())}
            rows.append(row)
            print(f"{row['name']:52s} tr {row['tr_sh']:5.2f} va {row['va_sh']:5.2f} AR {row['tr_ar']*100:5.1f}/{row['va_ar']*100:5.1f}% "
                  f"MDD {row['tr_mdd']*100:5.1f}/{row['va_mdd']*100:5.1f}% TO {row['to']:4.1f} ({time.time()-t0:.1f}s)")
        print()
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(WORK, "stagger_1d.csv"), index=False, encoding="utf-8-sig")
    cols = ["name", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to", "fee_drag",
            "tr_sh_prefee", "va_sh_prefee", "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]
    print("===== STAGGERED TABLE =====")
    print(df[cols].to_string(index=False, float_format=lambda x: f"{x:.2f}"))
    print(f"\ntotal {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
